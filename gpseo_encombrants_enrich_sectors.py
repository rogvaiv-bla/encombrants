"""Mark still-unresolved communes with an accurate note about why they can't
be resolved generically.

Investigation finding: for these communes, 'enc' (Encombrants) only ever
appears under sectorization == "multiple", even at the commune centroid.
The "multiple" parent object returned by the API groups hundreds of
sub-sector definitions covering the *entire* GPSEO territory (not just this
commune) under a generic "children" list, so there is no reliable way to
derive a commune-wide schedule from it. Only an exact street-numbered address
(as provided by an end user, same as the official GPSEO widget) can resolve
to the correct single sector.
"""

import json
from pipeline_logging import setup_logging

SUMMARY_PATH = "gpseo_encombrants_summary.json"

NOTE = (
    "Encombrants existe uniquement sous forme de services sectorises "
    "(sectorization=multiple) meme au centroide de la commune. Le parent "
    "sectorise renvoye par l'API regroupe des centaines de sous-secteurs "
    "pour tout le territoire GPSEO (pas seulement cette commune), donc il "
    "est impossible d'en deduire un calendrier fiable sans une adresse "
    "exacte (numero de rue) fournie par l'utilisateur, comme le fait le "
    "widget officiel GPSEO."
)


def main():
    with open(SUMMARY_PATH, encoding="utf-8") as fh:
        data = json.load(fh)

    updated = 0
    for record in data["communes"]:
        enc = record.get("encombrants", {})
        if enc.get("found"):
            continue
        enc["resolved_via"] = "sector_only"
        enc["note"] = NOTE
        enc.pop("sector_schedules_seen", None)
        enc.pop("sector_count", None)
        updated += 1
        print(f"{record['name']:<28} -> marked sector_only")

    with open(SUMMARY_PATH, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)

    print(f"\n{updated} commune(s) updated. Fichier: {SUMMARY_PATH}")


if __name__ == "__main__":
    setup_logging("enrich_sectors")
    main()

