"""Build per-sector street examples to make sector names understandable in UI.

For each commune that already has a resolved 3-letter sector code in
sector_catalog.json, this script:
1) collects many street-level geocoder candidates inside the commune,
2) queries Publidata WasteCollection for each candidate point,
3) identifies which ENC sector label is returned for that street,
4) stores sample street labels per sector.

Output:
- sector_street_examples.json
- sector_street_examples.js (window.SECTOR_STREET_EXAMPLES = ...)
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import time
from datetime import datetime, timezone

import requests

from gpseo_encombrants_batch import COMMUNES, GEOCODER_URL, SLEEP_BETWEEN_CALLS, perform_query
from pipeline_logging import http_get, setup_logging

log = logging.getLogger("street_examples")

CATALOG_PATH = "sector_catalog.json"
SUMMARY_PATH = "gpseo_encombrants_summary.json"
OUTPUT_JSON = "sector_street_examples.json"
OUTPUT_JS = "sector_street_examples.js"
IRIS_WFS_URL = "https://data.geopf.fr/wfs/ows"
IRIS_TYPE_NAME = "STATISTICALUNITS.IRIS:contours_iris"

MAX_POINTS_PER_COMMUNE = 40
MAX_EXAMPLES_PER_SECTOR = 5

DEFAULT_STREET_QUERIES = [
    "{name}",
    "rue",
    "avenue",
    "boulevard",
]

ENC_SECTOR_PATTERN = re.compile(r"^Secteur ENC - ([A-Z]{3})\.(.+?) - #")


def load_inputs():
    with open(CATALOG_PATH, encoding="utf-8") as fh:
        catalog = json.load(fh)
    with open(SUMMARY_PATH, encoding="utf-8") as fh:
        summary = json.load(fh)
    return catalog, summary


def fetch_iris_polygons(insee_codes: set[str]) -> dict[str, list[dict]]:
    if not insee_codes:
        return {}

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
        properties = feature.get("properties", {})
        commune_code = properties.get("code_insee")
        if commune_code:
            by_commune.setdefault(commune_code, []).append(feature)
    return by_commune


def _point_in_ring(longitude: float, latitude: float, ring: list[list[float]]) -> bool:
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


def point_in_feature(longitude: float, latitude: float, feature: dict) -> bool:
    geometry = feature.get("geometry", {})
    geometry_type = geometry.get("type")
    coordinates = geometry.get("coordinates", [])

    if geometry_type == "Polygon":
        polygons = [coordinates]
    elif geometry_type == "MultiPolygon":
        polygons = coordinates
    else:
        return False

    for polygon in polygons:
        if not polygon or not _point_in_ring(longitude, latitude, polygon[0]):
            continue
        if any(_point_in_ring(longitude, latitude, hole) for hole in polygon[1:]):
            continue
        return True
    return False


def find_iris(longitude: float, latitude: float, features: list[dict]) -> dict | None:
    for feature in features:
        if point_in_feature(longitude, latitude, feature):
            properties = feature.get("properties", {})
            return {
                "code": properties.get("code_iris"),
                "name": properties.get("nom_iris"),
                "type": "iris",
            }
    return None


def gather_points(display_name: str, insee: str, queries: list[str], max_points: int) -> list[dict]:
    by_id: dict[str, dict] = {}

    for raw_query in queries:
        query = raw_query.format(name=display_name)
        try:
            response = http_get(
                GEOCODER_URL,
                params={"q": query, "citycode": insee, "limit": 50, "lookup": "publidata"},
                timeout=15,
            )
        except requests.RequestException:
            log.warning("street query %r failed for %s", query, display_name, exc_info=True)
            time.sleep(SLEEP_BETWEEN_CALLS)
            continue

        if response.status_code != 200:
            time.sleep(SLEEP_BETWEEN_CALLS)
            continue

        payload = response.json()
        if not payload:
            time.sleep(SLEEP_BETWEEN_CALLS)
            continue

        features = payload[0].get("data", {}).get("features", [])
        for feature in features:
            props = feature.get("properties", {})
            if props.get("citycode") != insee:
                continue
            if props.get("type") != "street":
                continue
            address_id = props.get("id")
            if not address_id:
                continue
            by_id.setdefault(address_id, feature)

        time.sleep(SLEEP_BETWEEN_CALLS)

    points = sorted(by_id.values(), key=lambda f: f.get("properties", {}).get("score", 0), reverse=True)
    return points[:max_points]


def resolve_sector_for_point(feature: dict, expected_code: str) -> str | None:
    props = feature.get("properties", {})
    coords = feature.get("geometry", {}).get("coordinates")
    if not coords or len(coords) < 2:
        return None

    lat, lon = coords  # keep same ordering used by existing scripts/source
    address_id = props.get("id")
    if not address_id:
        return None

    try:
        raw = perform_query(lat, lon, address_id)
    except Exception:
        log.warning("sector lookup failed for address_id=%s", address_id, exc_info=True)
        return None

    hits = raw.get("hits", {}).get("hits", [])
    for hit in hits:
        source = hit.get("_source", {})
        metas = source.get("metas", {})
        if metas.get("sectorization") != "single":
            continue
        if "enc" not in metas.get("garbage_types", []):
            continue
        match = ENC_SECTOR_PATTERN.match(source.get("name", ""))
        if not match:
            continue
        code, sector_label = match.groups()
        if code == expected_code:
            return sector_label
    return None


def build_examples(
    target_communes: set[str] | None = None,
    max_points: int = MAX_POINTS_PER_COMMUNE,
    queries: list[str] | None = None,
):
    catalog, summary = load_inputs()
    insee_by_id = {item["id"]: item["insee"] for item in summary["communes"]}
    name_by_id = {commune_id: name for commune_id, name in COMMUNES}

    by_commune = {}

    mapped = {k: v for k, v in catalog["commune_codes"].items() if v}
    if target_communes:
        mapped = {k: v for k, v in mapped.items() if k in target_communes}
    print(f"Communes with resolved code (selection): {len(mapped)}", flush=True)

    if not queries:
        queries = list(DEFAULT_STREET_QUERIES)

    iris_by_commune = fetch_iris_polygons(set(insee_by_id.values()))

    for idx, (commune_id, code) in enumerate(sorted(mapped.items()), start=1):
        display_name = name_by_id[commune_id]
        insee = insee_by_id[commune_id]
        sector_defs = catalog["sectors_by_code"].get(code, [])
        expected_labels = {entry["label"] for entry in sector_defs}

        points = gather_points(display_name, insee, queries=queries, max_points=max_points)
        samples: dict[str, list[dict]] = {label: [] for label in expected_labels}
        tested = 0

        for feature in points:
            tested += 1
            sector_label = resolve_sector_for_point(feature, code)
            if not sector_label or sector_label not in samples:
                time.sleep(SLEEP_BETWEEN_CALLS)
                continue

            street_label = feature.get("properties", {}).get("label")
            address_id = feature.get("properties", {}).get("id")
            if not street_label or not address_id:
                time.sleep(SLEEP_BETWEEN_CALLS)
                continue

            coordinates = feature.get("geometry", {}).get("coordinates", [])
            if len(coordinates) < 2:
                time.sleep(SLEEP_BETWEEN_CALLS)
                continue
            longitude, latitude = coordinates[:2]
            iris = find_iris(longitude, latitude, iris_by_commune.get(insee, []))

            existing_ids = {entry["address_id"] for entry in samples[sector_label]}
            if address_id not in existing_ids and len(samples[sector_label]) < MAX_EXAMPLES_PER_SECTOR:
                samples[sector_label].append(
                    {
                        "street_label": street_label,
                        "address_id": address_id,
                        "coordinates": [longitude, latitude],
                        "neighborhood": iris,
                    }
                )

            if all(len(samples[label]) >= 1 for label in expected_labels):
                # every sector has at least one concrete street example
                break

            time.sleep(SLEEP_BETWEEN_CALLS)

        resolved = sum(1 for label in expected_labels if samples[label])
        neighborhoods: dict[str, dict] = {}
        for sector_label, streets in samples.items():
            for street in streets:
                neighborhood = street.get("neighborhood")
                if not neighborhood:
                    neighborhood = {"code": None, "name": "Quartier non identifié", "type": "unassigned"}
                neighborhood_id = neighborhood.get("code") or "unassigned"
                group = neighborhoods.setdefault(
                    neighborhood_id,
                    {
                        "name": neighborhood["name"],
                        "type": neighborhood["type"],
                        "sectors": {},
                    },
                )
                sector_group = group["sectors"].setdefault(sector_label, [])
                if all(existing["address_id"] != street["address_id"] for existing in sector_group):
                    sector_group.append(
                        {
                            "street_label": street["street_label"],
                            "address_id": street["address_id"],
                        }
                    )

        assigned_sector_labels = {
            sector_label
            for neighborhood in neighborhoods.values()
            for sector_label in neighborhood["sectors"]
        }
        unassigned_sectors = expected_labels - assigned_sector_labels
        if unassigned_sectors:
            neighborhoods["unassigned"] = {
                "name": "Secteurs sans rue repère",
                "type": "unassigned",
                "sectors": {label: [] for label in sorted(unassigned_sectors)},
            }

        print(
            f"[{idx:>2}/{len(mapped)}] {display_name:<28} {code} "
            f"sectors {resolved}/{len(expected_labels)} via {tested} street(s)"
        , flush=True)

        by_commune[commune_id] = {
            "commune_name": display_name,
            "insee": insee,
            "code": code,
            "tested_streets": tested,
            "sector_count": len(expected_labels),
            "sector_resolved_count": resolved,
            "sectors": samples,
            "neighborhoods": neighborhoods,
        }

    output = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "neighborhood_source": "IGN/INSEE Contours IRIS (WFS); street points from Publidata geocoder",
        "max_points_per_commune": max_points,
        "max_examples_per_sector": MAX_EXAMPLES_PER_SECTOR,
        "communes": by_commune,
    }
    return output


def parse_args():
    parser = argparse.ArgumentParser(description="Build GPSEO sector street examples")
    parser.add_argument(
        "--commune-id",
        action="append",
        dest="commune_ids",
        help="Limit processing to one or more commune ids (can be repeated)",
    )
    parser.add_argument(
        "--max-points",
        type=int,
        default=MAX_POINTS_PER_COMMUNE,
        help=f"Maximum street points tested per commune (default: {MAX_POINTS_PER_COMMUNE})",
    )
    parser.add_argument(
        "--extra-query",
        action="append",
        default=[],
        help="Additional geocoder query token (repeatable), e.g. --extra-query chemin",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    target_communes = set(args.commune_ids) if args.commune_ids else None

    queries = list(DEFAULT_STREET_QUERIES) + args.extra_query
    output = build_examples(target_communes=target_communes, max_points=args.max_points, queries=queries)

    with open(OUTPUT_JSON, "w", encoding="utf-8") as fh:
        json.dump(output, fh, indent=2, ensure_ascii=False)

    with open(OUTPUT_JS, "w", encoding="utf-8") as fh:
        fh.write("window.SECTOR_STREET_EXAMPLES = ")
        json.dump(output, fh, ensure_ascii=False)
        fh.write(";\n")

    print(f"\nSaved: {OUTPUT_JSON}")
    print(f"Saved: {OUTPUT_JS}")


if __name__ == "__main__":
    setup_logging("street_examples")
    main()
