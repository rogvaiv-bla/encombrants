"""Assign sampled streets to official IRIS zones and build neighborhood groups.

This enriches the existing sector street examples without repeating the
Publidata WasteCollection lookup for every street. Publidata's geocoder gives
street coordinates; IGN's IRIS WFS provides the polygon and label used for
the point-in-polygon assignment.
"""

from __future__ import annotations

import json
import logging
import time
import unicodedata
from datetime import datetime, timezone

import requests

from gpseo_encombrants_batch import GEOCODER_URL, SLEEP_BETWEEN_CALLS
from pipeline_logging import http_get, setup_logging

log = logging.getLogger("iris_grouping")

INPUT_PATH = "sector_street_examples.json"
CATALOG_PATH = "sector_catalog.json"
OUTPUT_JSON = "sector_street_examples.json"
OUTPUT_JS = "sector_street_examples.js"
IRIS_WFS_URL = "https://data.geopf.fr/wfs/ows"
IRIS_TYPE_NAME = "STATISTICALUNITS.IRIS:contours_iris"


def fetch_iris_polygons(insee_codes: set[str]) -> dict[str, list[dict]]:
    insee_filter = ",".join(f"'{code}'" for code in sorted(insee_codes))
    response = http_get(
        IRIS_WFS_URL,
        params={
            "service": "WFS",
            "version": "2.0.0",
            "request": "GetFeature",
            "typeNames": IRIS_TYPE_NAME,
            "outputFormat": "application/json",
            "CQL_FILTER": f"code_insee IN ({insee_filter})",
        },
        timeout=60,
    )
    response.raise_for_status()
    payload = response.json()

    by_commune: dict[str, list[dict]] = {}
    for feature in payload.get("features", []):
        code = feature.get("properties", {}).get("code_insee")
        if code:
            by_commune.setdefault(code, []).append(feature)
    return by_commune


def lookup_street_coordinates(address_id: str, street_label: str, insee: str) -> tuple[float, float] | None:
    response = http_get(
        GEOCODER_URL,
        params={
            "q": street_label,
            "citycode": insee,
            "limit": 20,
            "lookup": "publidata",
        },
        timeout=20,
    )
    response.raise_for_status()
    payload = response.json()
    if not payload:
        return None

    features = payload[0].get("data", {}).get("features", [])
    feature = next(
        (
            candidate
            for candidate in features
            if candidate.get("properties", {}).get("id") == address_id
        ),
        None,
    )
    if not feature:
        return None

    coordinates = feature.get("geometry", {}).get("coordinates", [])
    if len(coordinates) < 2:
        return None
    longitude, latitude = coordinates[:2]
    return longitude, latitude


def point_in_ring(longitude: float, latitude: float, ring: list[list[float]]) -> bool:
    inside = False
    previous = ring[-1]
    for current in ring:
        x1, y1 = previous[:2]
        x2, y2 = current[:2]
        if (y1 > latitude) != (y2 > latitude):
            crossing_x = (x2 - x1) * (latitude - y1) / (y2 - y1) + x1
            if longitude < crossing_x:
                inside = not inside
        previous = current
    return inside


def point_in_polygon(longitude: float, latitude: float, polygon: list[list[list[float]]]) -> bool:
    if not polygon or not point_in_ring(longitude, latitude, polygon[0]):
        return False
    return not any(point_in_ring(longitude, latitude, hole) for hole in polygon[1:])


def point_in_iris(longitude: float, latitude: float, feature: dict) -> bool:
    geometry = feature.get("geometry", {})
    coordinates = geometry.get("coordinates", [])
    if geometry.get("type") == "Polygon":
        polygons = [coordinates]
    elif geometry.get("type") == "MultiPolygon":
        polygons = coordinates
    else:
        return False

    return any(point_in_polygon(longitude, latitude, polygon) for polygon in polygons)


def find_iris(longitude: float, latitude: float, polygons: list[dict]) -> dict | None:
    for feature in polygons:
        if point_in_iris(longitude, latitude, feature):
            properties = feature.get("properties", {})
            return {
                "code": properties.get("code_iris"),
                "name": properties.get("nom_iris"),
                "type": "iris",
            }
    return None


def normalize_street_label(label: str) -> str:
    normalized = unicodedata.normalize("NFKD", label.casefold())
    without_accents = "".join(char for char in normalized if not unicodedata.combining(char))
    return " ".join(without_accents.split())


def build_neighborhood_groups(commune: dict, sector_labels: set[str]) -> dict[str, dict]:
    groups: dict[str, dict] = {}
    for sector_label, examples in commune.get("sectors", {}).items():
        for example in examples:
            neighborhood = example.get("neighborhood") or {
                "code": None,
                "name": "Quartier non identifié",
                "type": "unassigned",
            }
            group_id = neighborhood.get("code") or "unassigned"
            group = groups.setdefault(
                group_id,
                {
                    "name": neighborhood["name"],
                    "type": neighborhood["type"],
                    "sectors": {},
                },
            )
            sector_examples = group["sectors"].setdefault(sector_label, [])
            normalized_label = normalize_street_label(example["street_label"])
            if all(
                normalize_street_label(item["street_label"]) != normalized_label
                for item in sector_examples
            ):
                sector_examples.append(
                    {
                        "street_label": example["street_label"],
                        "address_id": example["address_id"],
                    }
                )

    grouped_sectors = {
        label for group in groups.values() for label in group.get("sectors", {})
    }
    unassigned = sector_labels - grouped_sectors
    if unassigned:
        groups["unassigned"] = {
            "name": "Secteurs sans rue repère",
            "type": "unassigned",
            "sectors": {label: [] for label in sorted(unassigned)},
        }
    return groups


def main() -> None:
    with open(INPUT_PATH, encoding="utf-8") as fh:
        dataset = json.load(fh)
    with open(CATALOG_PATH, encoding="utf-8") as fh:
        catalog = json.load(fh)

    insee_codes = {commune["insee"] for commune in dataset["communes"].values()}
    print(f"Downloading IRIS boundaries for {len(insee_codes)} communes...", flush=True)
    iris_by_commune = fetch_iris_polygons(insee_codes)

    lookup_cache: dict[tuple[str, str], tuple[float, float] | None] = {}
    lookup_failures = 0
    assigned_points = 0
    total_points = 0

    for commune_id, commune in dataset["communes"].items():
        insee = commune["insee"]
        polygons = iris_by_commune.get(insee, [])

        for examples in commune.get("sectors", {}).values():
            for example in examples:
                total_points += 1
                key = (insee, example["address_id"])
                if key not in lookup_cache:
                    try:
                        lookup_cache[key] = lookup_street_coordinates(
                            example["address_id"], example["street_label"], insee
                        )
                    except requests.RequestException as exc:
                        log.warning("geocoder error for %s: %s", example["street_label"], exc)
                        print(
                            f"Geocoder error for {example['street_label']}: {exc}",
                            flush=True,
                        )
                        lookup_cache[key] = None
                    time.sleep(SLEEP_BETWEEN_CALLS)

                coordinates = lookup_cache[key]
                if coordinates is None:
                    lookup_failures += 1
                    example["coordinates"] = None
                    example["neighborhood"] = None
                    continue

                longitude, latitude = coordinates
                example["coordinates"] = [longitude, latitude]
                example["neighborhood"] = find_iris(longitude, latitude, polygons)
                if example["neighborhood"]:
                    assigned_points += 1

        code = commune.get("code")
        sector_labels = {
            sector["label"] for sector in catalog["sectors_by_code"].get(code, [])
        }
        commune["neighborhoods"] = build_neighborhood_groups(commune, sector_labels)

    dataset["generated_at"] = datetime.now(timezone.utc).isoformat()
    dataset["neighborhood_source"] = (
        "IGN/INSEE Contours IRIS WFS; street coordinates from Publidata geocoder"
    )

    with open(OUTPUT_JSON, "w", encoding="utf-8") as fh:
        json.dump(dataset, fh, indent=2, ensure_ascii=False)
    with open(OUTPUT_JS, "w", encoding="utf-8") as fh:
        fh.write("window.SECTOR_STREET_EXAMPLES = ")
        json.dump(dataset, fh, ensure_ascii=False)
        fh.write(";\n")

    print(f"Assigned street points to IRIS: {assigned_points}/{total_points}")
    print(f"Street coordinate lookups without a match: {lookup_failures}")
    print(f"Saved: {OUTPUT_JSON}")
    print(f"Saved: {OUTPUT_JS}")


if __name__ == "__main__":
    setup_logging("iris_grouping")
    main()
