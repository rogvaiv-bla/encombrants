"""Standalone test script replicating the Publidata FR source logic (GPSEO / infos-dechets.gpseo.fr).

Reference implementation:
hacs_waste_collection_schedule-master/custom_components/waste_collection_schedule/waste_collection_schedule/source/publidata_fr.py

Flow (same as the Home Assistant integration):
1. Geocode the address -> GET https://api.publidata.io/v2/geocoder
   params: q=<address>, citycode=<insee_code>, limit=10, lookup=publidata
   -> gives lat, lon, address_id
2. Query waste collection schedules -> GET https://api.publidata.io/v2/search
   params: size=999, types[]=Platform::Services::WasteCollection,
           collection_modes[]=truck, instances[]=<instance_id>, lat, lon, address_id
3. Sanitize the response: keep hits where metas.sectorization == "single",
   group schedules by metas.garbage_types[0] (omr, emb, enc, dv, verre, bio, sapin, jrm...)
4. Each schedule has an "opening_hours" string (OSM-like syntax) that is turned
   into a dateutil.rrule to compute concrete collection dates.
"""

import json
import sys
from datetime import date, datetime, timezone

from publidata_schedule import compute_dates_in_range
from pipeline_logging import http_get, setup_logging

# --- Test address (from the source's own TEST_CASES: "GPSEO, Mantes la Ville") ---
ADDRESS = "11 rue Jean Moulin"
INSEE_CODE = "78362"
INSTANCE_ID = 1294

GEOCODER_URL = "https://api.publidata.io/v2/geocoder"
SEARCH_URL = "https://api.publidata.io/v2/search"

LABEL_MAP = {
    "omr": "Ordures ménagères",
    "emb": "Emballages",
    "enc": "Encombrants",
    "dv": "Déchets verts",
    "verre": "Verres",
    "bio": "Biodéchets",
    "sapin": "Sapin",
    "jrm": "Papiers / Magazines",
}



def get_address_params(address, insee_code):
    """Step 1: geocode the address to obtain lat/lon/address_id."""
    params = {"q": address, "citycode": insee_code, "limit": 10, "lookup": "publidata"}
    response = http_get(GEOCODER_URL, params=params, timeout=15)
    print(f"[geocoder] GET {response.url}")
    print(f"[geocoder] status: {response.status_code}")

    if response.status_code != 200:
        raise RuntimeError(f"Geocoder error: HTTP {response.status_code} - {response.text}")

    results = response.json()
    if not results:
        raise RuntimeError("Geocoder returned no results for this address/insee_code")

    data = results[0].get("data", {}).get("features", [])
    if not data:
        raise RuntimeError("Geocoder returned no usable features")

    lat, lon = data[0]["geometry"]["coordinates"]
    address_id = data[0]["properties"]["id"]
    print(f"[geocoder] resolved -> lat={lat}, lon={lon}, address_id={address_id}")
    return {"lat": lat, "lon": lon, "address_id": address_id}


def perform_query(instance_id, address_params):
    """Step 2: query the waste collection schedules for this instance + address."""
    params = {
        "size": 999,
        "types[]": "Platform::Services::WasteCollection",
        "collection_modes[]": "truck",
        "instances[]": instance_id,
        **address_params,
    }
    response = http_get(SEARCH_URL, params=params, timeout=15)
    print(f"\n[search] GET {response.url}")
    print(f"[search] status: {response.status_code}")

    if response.status_code != 200:
        raise RuntimeError(f"Search error: HTTP {response.status_code} - {response.text}")

    return response.json()


def sanitize_response(data):
    """Step 3: group schedules by garbage type, same rule as the original source."""
    result = {}
    hits = data.get("hits", {}).get("hits", [])
    if not hits:
        raise RuntimeError("Unexpected response format: no hits found")

    for hit in hits:
        source = hit.get("_source", {})
        if source.get("metas", {}).get("sectorization") == "single":
            garbage_type = source.get("metas", {}).get("garbage_types", [""])[0]
            if garbage_type:
                result.setdefault(garbage_type, {"schedules": []})
                result[garbage_type]["schedules"].extend(source.get("schedules", []))
    return result


# --- opening_hours parsing lives in publidata_schedule.py ---


def build_collection_dates(sanitized_response):
    """Step 4: turn each waste type's schedules into a sorted list of upcoming dates."""
    today = datetime.now(timezone.utc).date()
    range_end = today.replace(year=today.year + 1, month=12, day=31)
    return {
        waste_type: [date.fromisoformat(d) for d in compute_dates_in_range(waste_data["schedules"], today, range_end)]
        for waste_type, waste_data in sanitized_response.items()
    }


def main():
    print("=" * 70)
    print("Test Publidata / GPSEO - dechets.gpseo.fr")
    print(f"Adresse   : {ADDRESS}")
    print(f"Code INSEE: {INSEE_CODE}")
    print(f"Instance  : {INSTANCE_ID}")
    print("=" * 70)

    try:
        address_params = get_address_params(ADDRESS, INSEE_CODE)
        raw_response = perform_query(INSTANCE_ID, address_params)
    except Exception as exc:
        print(f"\n[ERREUR] {exc}")
        sys.exit(1)

    hits = raw_response.get("hits", {}).get("hits", [])
    print(f"\n[search] {len(hits)} hit(s) bruts reçus")

    try:
        sanitized = sanitize_response(raw_response)
    except Exception as exc:
        print(f"\n[ERREUR pendant le nettoyage de la réponse] {exc}")
        print("\nRéponse brute complète :")
        print(json.dumps(raw_response, indent=2, ensure_ascii=False))
        sys.exit(1)

    if not sanitized:
        print("\nAucun type de déchet trouvé (sectorization != 'single' pour tous les hits ?).")
        print("\nRéponse brute complète :")
        print(json.dumps(raw_response, indent=2, ensure_ascii=False))
        sys.exit(0)

    print(f"\nTypes de déchets trouvés : {list(sanitized.keys())}")

    collection_dates = build_collection_dates(sanitized)

    today = datetime.now(timezone.utc).date()

    print("\n" + "=" * 70)
    print("RÉSULTATS PAR TYPE DE DÉCHET")
    print("=" * 70)
    for waste_type, dates in collection_dates.items():
        label = LABEL_MAP.get(waste_type, waste_type)
        upcoming = [d for d in dates if d >= today]
        marker = "  <== ENCOMBRANTS" if waste_type == "enc" else ""
        print(f"\n--- {label} ({waste_type}){marker} ---")
        print(f"  Total dates calculées : {len(dates)}")
        print(f"  Prochaines dates      : {[d.isoformat() for d in upcoming[:10]]}")
        if not upcoming:
            print("  (aucune date future trouvée)")

    if "enc" in sanitized:
        print("\n" + "=" * 70)
        print("DÉTAIL BRUT - ENCOMBRANTS (schedules tels que reçus de l'API)")
        print("=" * 70)
        print(json.dumps(sanitized["enc"], indent=2, ensure_ascii=False))
    else:
        print("\n(!) Aucune donnée 'enc' (encombrants) trouvée pour cette adresse.")

    print("\n" + "=" * 70)
    print("EXTRAIT DE LA RÉPONSE BRUTE (premier hit)")
    print("=" * 70)
    if hits:
        print(json.dumps(hits[0], indent=2, ensure_ascii=False))


if __name__ == "__main__":
    setup_logging("test_publidata")
    main()
