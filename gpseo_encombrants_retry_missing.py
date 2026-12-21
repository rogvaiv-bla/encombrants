"""Retry pass for communes where the municipality-centroid probe found no
single-sectorization 'enc' (Encombrants) schedule.

Reuses the same API flow as gpseo_encombrants_batch.py, but instead of a single
municipality-level point, it tries several street-level points inside the
commune (returned by the same geocoder query) until it finds a schedule whose
sectorization is "single". If none of the probes yield a "single" schedule,
the commune's Encombrants collection is genuinely split by sector/street, and
we keep the raw "multiple" schedules found as informative (non-authoritative)
data instead of a single commune-wide date list.

Updates gpseo_encombrants_summary.json in place.
"""

import json
import logging
import time
from datetime import date, datetime, timezone

from gpseo_encombrants_batch import (
    GEOCODER_URL,
    SLEEP_BETWEEN_CALLS,
    _generate_query_variants,
    analyze_hits,
    compute_dates_in_range,
    perform_query,
)
from pipeline_logging import http_get, setup_logging

log = logging.getLogger("retry_missing")

SUMMARY_PATH = "gpseo_encombrants_summary.json"
MAX_PROBE_POINTS = 8


def gather_probe_points(display_name, required_insee, exclude_ids, max_points=MAX_PROBE_POINTS):
    """Collect extra street-level candidate points strictly inside the target commune.

    Filtering only by the Yvelines department prefix ('78') is not enough: a
    street can be named after a neighboring commune (e.g. "Rue de Guitrancourt"
    physically located in Limay), which would silently attribute another
    commune's schedule to the wrong one. We require an exact citycode match.
    """
    seen = {}
    for query in _generate_query_variants(display_name):
        response = http_get(
            GEOCODER_URL, params={"q": query, "limit": 20, "lookup": "publidata"}, timeout=15
        )
        if response.status_code != 200:
            continue
        results = response.json()
        if not results:
            continue
        for feature in results[0].get("data", {}).get("features", []):
            props = feature["properties"]
            citycode = props.get("citycode", "")
            address_id = props.get("id")
            if citycode != required_insee or not address_id:
                continue
            if address_id in exclude_ids or address_id in seen:
                continue
            seen[address_id] = feature
        time.sleep(SLEEP_BETWEEN_CALLS)

    ordered = sorted(seen.values(), key=lambda f: f["properties"].get("score", 0), reverse=True)
    return ordered[:max_points]


def probe_for_single_enc(display_name, required_insee, exclude_address_id, today, range_end):
    """Try several street-level points until a 'single' sectorization enc schedule is found."""
    exclude_ids = {exclude_address_id} if exclude_address_id else set()
    candidates = gather_probe_points(display_name, required_insee, exclude_ids=exclude_ids)
    multiple_schedules_seen = {}
    probes_tried = 0

    for feature in candidates:
        probes_tried += 1
        props = feature["properties"]
        lat, lon = feature["geometry"]["coordinates"]  # same (mis)labeled order as the source

        try:
            raw = perform_query(lat, lon, props["id"])
        except Exception:
            log.warning("probe failed for %s (%s)", props.get("label"), props.get("id"), exc_info=True)
            time.sleep(SLEEP_BETWEEN_CALLS)
            continue

        hits, _sector_counts, single_by_type = analyze_hits(raw)

        for hit in hits:
            source = hit.get("_source", {})
            metas = source.get("metas", {})
            if metas.get("sectorization") == "multiple" and "enc" in metas.get("garbage_types", []):
                for sched in source.get("schedules", []):
                    multiple_schedules_seen[sched["id"]] = sched

        enc_data = single_by_type.get("enc")
        if enc_data:
            dates = compute_dates_in_range(enc_data["schedules"], today, range_end)
            return {
                "found": True,
                "resolved_via": "street_probe",
                "probe_label": props.get("label"),
                "probe_address_id": props["id"],
                "probe_attempts": probes_tried,
                "schedules_raw": enc_data["schedules"],
                "dates": dates,
                "dates_count": len(dates),
            }

        time.sleep(SLEEP_BETWEEN_CALLS)

    return {
        "found": False,
        "resolved_via": "not_found",
        "probe_attempts": probes_tried,
        "sector_schedules_seen": list(multiple_schedules_seen.values()),
        "sector_count": len(multiple_schedules_seen),
    }


def main():
    with open(SUMMARY_PATH, encoding="utf-8") as fh:
        data = json.load(fh)

    today = date.fromisoformat(data["date_range"]["start"])
    range_end = date.fromisoformat(data["date_range"]["end"])

    missing = [c for c in data["communes"] if not c.get("encombrants", {}).get("found")]
    print("=" * 70)
    print(f"Retry cible : {len(missing)} commune(s) sans donnees 'enc' (single)")
    print("=" * 70)

    resolved = 0
    still_missing = 0

    for index, record in enumerate(missing, start=1):
        name = record["name"]
        result = probe_for_single_enc(
            name, record["insee"], exclude_address_id=None, today=today, range_end=range_end
        )

        record["encombrants_previous_attempt"] = record.get("encombrants")
        record["encombrants"] = result

        if result["found"]:
            resolved += 1
            print(
                f"[{index}/{len(missing)}] {name:<28} -> RESOLU via {result['probe_label']!r} "
                f"({result['dates_count']} date(s), {result['probe_attempts']} sonde(s))"
            )
        else:
            still_missing += 1
            print(
                f"[{index}/{len(missing)}] {name:<28} -> toujours sectorise "
                f"({result['probe_attempts']} sonde(s), {result['sector_count']} horaire(s) 'multiple' vus)"
            )

        time.sleep(SLEEP_BETWEEN_CALLS)

    data["updated_at"] = datetime.now(timezone.utc).isoformat()
    with open(SUMMARY_PATH, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)

    print("\n" + "=" * 70)
    print("RAPPORT RETRY")
    print("=" * 70)
    print(f"Communes retentees        : {len(missing)}")
    print(f"  - resolues (single trouve) : {resolved}")
    print(f"  - toujours sectorisees     : {still_missing}")
    print(f"\nFichier mis a jour : {SUMMARY_PATH}")

    if still_missing:
        print("\nCommunes toujours sans date unique (necessitent l'adresse exacte) :")
        for record in missing:
            enc = record["encombrants"]
            if not enc["found"]:
                print(f"  - {record['name']} : {enc['sector_count']} horaire(s) 'multiple' distinct(s)")
                for sched in enc["sector_schedules_seen"]:
                    print(f"      * {sched.get('opening_hours')!r} (id={sched.get('id')})")


if __name__ == "__main__":
    setup_logging("retry_missing")
    main()
