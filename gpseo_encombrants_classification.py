"""Classify every commune by how 'enc' (Encombrants) collection is organized:

- "uniforme"   : only sectorization=single hits for enc -> one date pattern for
                 the whole commune, any address works.
- "mixte"      : both single AND multiple hits exist for enc -> a default
                 commune-wide schedule exists, but some streets/sectors have
                 their own exception schedule. Testing a few addresses helps
                 catch those exceptions.
- "sectorise"  : only sectorization=multiple hits for enc -> no commune-wide
                 schedule at all, an exact address is required to know the date.
- "aucune"     : no 'enc' hits found at all near the commune centroid.

Reuses geocode_commune/perform_query/analyze_hits from gpseo_encombrants_batch.py.
Writes gpseo_encombrants_classification.json.
"""

import json
import time

from gpseo_encombrants_batch import (
    COMMUNES,
    SLEEP_BETWEEN_CALLS,
    SLEEP_BETWEEN_COMMUNES,
    geocode_commune,
    perform_query,
)
from pipeline_logging import setup_logging

OUTPUT_PATH = "gpseo_encombrants_classification.json"


def classify_enc(raw_response):
    hits = raw_response.get("hits", {}).get("hits", [])
    single_hits = []
    multiple_hits = []

    for hit in hits:
        source = hit.get("_source", {})
        metas = source.get("metas", {})
        if "enc" not in metas.get("garbage_types", []):
            continue
        entry = {"name": source.get("name"), "opening_hours": source.get("opening_hours")}
        if metas.get("sectorization") == "single":
            single_hits.append(entry)
        elif metas.get("sectorization") == "multiple":
            multiple_hits.append(entry)

    if single_hits and multiple_hits:
        classification = "mixte"
    elif single_hits:
        classification = "uniforme"
    elif multiple_hits:
        classification = "sectorise"
    else:
        classification = "aucune"

    return classification, single_hits, multiple_hits


def main():
    print("=" * 70)
    print(f"Classification Encombrants - {len(COMMUNES)} communes GPSEO")
    print("=" * 70)

    results = []
    counts = {"uniforme": 0, "mixte": 0, "sectorise": 0, "aucune": 0, "erreur": 0}

    for index, (commune_id, display_name) in enumerate(COMMUNES, start=1):
        try:
            geo = geocode_commune(display_name)
            time.sleep(SLEEP_BETWEEN_CALLS)
            raw = perform_query(geo["lat"], geo["lon"], geo["address_id"])
            classification, single_hits, multiple_hits = classify_enc(raw)
            counts[classification] += 1
            record = {
                "id": commune_id,
                "name": display_name,
                "insee": geo["insee"],
                "classification": classification,
                "enc_single_services": single_hits,
                "enc_multiple_services_count": len(multiple_hits),
                "error": None,
            }
            outcome = classification
        except Exception as exc:
            counts["erreur"] += 1
            record = {"id": commune_id, "name": display_name, "error": str(exc)}
            outcome = f"ERREUR: {exc}"

        results.append(record)
        print(f"[{index:>2}/{len(COMMUNES)}] {display_name:<28} -> {outcome}")
        time.sleep(SLEEP_BETWEEN_COMMUNES)

    with open(OUTPUT_PATH, "w", encoding="utf-8") as fh:
        json.dump({"communes": results}, fh, indent=2, ensure_ascii=False)

    print("\n" + "=" * 70)
    print("RESUME")
    print("=" * 70)
    print(f"Uniforme (une seule date pour toute la commune) : {counts['uniforme']}")
    print(f"Mixte (date par defaut + exceptions sectorisees) : {counts['mixte']}")
    print(f"Sectorise (adresse exacte obligatoire)            : {counts['sectorise']}")
    print(f"Aucune donnee enc trouvee                         : {counts['aucune']}")
    print(f"Erreurs                                           : {counts['erreur']}")
    print(f"\nFichier genere : {OUTPUT_PATH}")

    for label in ("uniforme", "mixte", "sectorise", "aucune"):
        names = [r["name"] for r in results if r.get("classification") == label]
        if names:
            print(f"\n--- {label.upper()} ({len(names)}) ---")
            for name in names:
                print(f"  - {name}")


if __name__ == "__main__":
    setup_logging("classification")
    main()
