"""Batch test: pull 'Encombrants' (and sectorization stats) for all 73 GPSEO communes.

Builds on test_publidata_gpseo.py (same Publidata API flow, instance_id=1294):
1. Geocode the commune name (no exact street address needed) -> lat/lon/address_id
   at municipality level, restricted to Yvelines (INSEE citycode starting with 78).
2. Query WasteCollection schedules for that instance_id + address_id.
3. Split hits by metas.sectorization ("single" vs "multiple"). Only "single" hits
   can be reliably attributed to the whole commune; "multiple" means the commune
   has street/sector-level zoning and a single generic address isn't representative.
4. For the "enc" (Encombrants) waste type found under "single" sectorization,
   expand its opening_hours into concrete dates from today through Dec 31 of
   next year.

Output: gpseo_encombrants_summary.json + a console report.
"""

import logging
import collections
import json
import time
from datetime import date, datetime, timezone



from publidata_schedule import compute_dates_in_range  # re-exported for the other scripts
from pipeline_logging import http_get, setup_logging

log = logging.getLogger("batch")

GEOCODER_URL = "https://api.publidata.io/v2/geocoder"
SEARCH_URL = "https://api.publidata.io/v2/search"
INSTANCE_ID = 1294
YVELINES_PREFIX = "78"

SLEEP_BETWEEN_CALLS = 0.2  # politeness delay between geocoder and search calls
SLEEP_BETWEEN_COMMUNES = 0.3  # politeness delay between communes

OUTPUT_PATH = "gpseo_encombrants_summary.json"

# (svg id, official display name) - extracted from carte-yvelines.svg (73 communes)
COMMUNES = [
    ("villennes", "Villennes-sur-Seine"),
    ("vert", "Vert"),
    ("vernouillet", "Vernouillet"),
    ("verneuil", "Verneuil-sur-Seine"),
    ("vaux", "Vaux-sur-Seine"),
    ("triel", "Triel-sur-Seine"),
    ("tessancourt", "Tessancourt-sur-Aubette"),
    ("soindres", "Soindres"),
    ("st-martin", "St-Martin-La-Garenne"),
    ("sailly", "Sailly"),
    ("rosny", "Rosny-sur-Seine"),
    ("rolleboise", "Rolleboise"),
    ("porcheville", "Porcheville"),
    ("poissy", "Poissy"),
    ("perdreauville", "Perdreauville"),
    ("orgeval", "Orgeval"),
    ("oinville", "Oinville-sur-Montcient"),
    ("nezel", "Nezel"),
    ("mousseaux", "Mousseaux-sur-Seine"),
    ("morainvilliers", "Morainvilliers"),
    ("montalet", "Montalet-le-Bois"),
    ("mezy", "Mézy-sur-Seine"),
    ("mezieres", "Mézières-sur-Seine"),
    ("meulan", "Meulan-en-Yvelines"),
    ("mericourt", "Mericourt"),
    ("medan", "Medan"),
    ("mantes-la-ville", "Mantes-la-Ville"),
    ("mantes-la-jolie", "Mantes-la-Jolie"),
    ("magnanville", "Magnanville"),
    ("limay", "Limay"),
    ("les-mureaux", "Les-Mureaux"),
    ("les-alluets", "Les-Alluets-le-Roi"),
    ("le-tertre", "Le-Tertre-St-Denis"),
    ("lainville", "Lainville-En-Vexin"),
    ("la-falaise", "La Falaise"),
    ("juziers", "Juziers"),
    ("jumeauville", "Jumeauville"),
    ("jouy", "Jouy-Mauvoisin"),
    ("jambville", "Jambville"),
    ("issou", "Issou"),
    ("hargeville", "Hargeville"),
    ("hardricourt", "Hardricourt"),
    ("guitrancourt", "Guitrancourt"),
    ("guerville", "Guerville"),
    ("guernes", "Guernes"),
    ("goussonville", "Goussonville"),
    ("gargenville", "Gargenville"),
    ("gaillon", "Gaillon-sur-Montcient"),
    ("fontenay-st-pere", "Fontenay-St-Père"),
    ("fontenay-mauvoisin", "Fontenay-Mauvoisin"),
    ("follainville", "Follainville-Dennemont"),
    ("flins", "Flins-sur-Seine"),
    ("flacourt", "Flacourt"),
    ("favrieux", "Favrieux"),
    ("evecquemont", "Évecquemont"),
    ("epone", "Épône"),
    ("ecquevilly", "Ecquevilly"),
    ("drocourt", "Drocourt"),
    ("conflans", "Conflans-Ste-Honorine"),
    ("chapet", "Chapet"),
    ("chanteloup", "Chanteloup-les-Vignes"),
    ("carrieres", "Carrières-sous-Poissy"),
    ("buchelay", "Buchelay"),
    ("brueil-vexin", "Brueil-en-Vexin"),
    ("breuil-bois", "Breuil-Bois-Robert"),
    ("bouafle", "Bouafle"),
    ("boinville", "Boinville-en-Mantois"),
    ("aulnay", "Aulnay-sur-Mauldre"),
    ("auffreville", "Auffreville-Brasseuil"),
    ("aubergenville", "Aubergenville"),
    ("arnouville", "Arnouville-lès-Mantes"),
    ("andresy", "Andrésy"),
    ("acheres", "Achères"),
]


def _generate_query_variants(display_name):
    """Try the official label first, then common abbreviation expansions/spacing."""
    variants = [display_name]
    normalized = display_name.replace("St-", "Saint-").replace("Ste-", "Sainte-")
    if normalized not in variants:
        variants.append(normalized)
    spaced = normalized.replace("-", " ")
    if spaced not in variants:
        variants.append(spaced)
    return variants


def _feature_to_geo(feature, query, fallback=False):
    # Matches the original source's own (lat, lon) = coordinates unpacking order.
    lat, lon = feature["geometry"]["coordinates"]
    props = feature["properties"]
    return {
        "insee": props["citycode"],
        "lat": lat,
        "lon": lon,
        "address_id": props["id"],
        "matched_label": props.get("label"),
        "matched_type": props.get("type"),
        "query_used": query,
        "fallback": fallback,
    }


def geocode_commune(display_name):
    """Resolve a commune name to a Yvelines municipality-level lat/lon/address_id."""
    best_fallback = None
    for query in _generate_query_variants(display_name):
        response = http_get(
            GEOCODER_URL, params={"q": query, "limit": 10, "lookup": "publidata"}, timeout=15
        )
        if response.status_code != 200:
            continue
        results = response.json()
        if not results:
            continue

        features = results[0].get("data", {}).get("features", [])
        yvelines_features = [
            f for f in features if f["properties"].get("citycode", "").startswith(YVELINES_PREFIX)
        ]

        municipality = next(
            (f for f in yvelines_features if f["properties"].get("type") == "municipality"), None
        )
        if municipality:
            return _feature_to_geo(municipality, query)

        if yvelines_features and best_fallback is None:
            best = max(yvelines_features, key=lambda f: f["properties"].get("score", 0))
            best_fallback = (best, query)

    if best_fallback:
        feature, query = best_fallback
        log.warning("geocoder: no municipality match for %r, using best Yvelines result %r",
                    display_name, feature["properties"].get("label"))
        return _feature_to_geo(feature, query, fallback=True)

    raise RuntimeError(f"Aucune correspondance Yvelines (78) trouvée pour '{display_name}'")


def perform_query(lat, lon, address_id):
    params = {
        "size": 999,
        "types[]": "Platform::Services::WasteCollection",
        "collection_modes[]": "truck",
        "instances[]": INSTANCE_ID,
        "lat": lat,
        "lon": lon,
        "address_id": address_id,
    }
    response = http_get(SEARCH_URL, params=params, timeout=15)
    if response.status_code != 200:
        raise RuntimeError(f"search HTTP {response.status_code}: {response.text[:200]}")
    return response.json()


def analyze_hits(raw_response):
    """Split hits by sectorization; group 'single' hits by garbage type (like the original source)."""
    hits = raw_response.get("hits", {}).get("hits", [])
    sector_counts = collections.Counter()
    single_by_type = {}

    for hit in hits:
        source = hit.get("_source", {})
        sectorization = source.get("metas", {}).get("sectorization") or "unknown"
        sector_counts[sectorization] += 1

        if sectorization == "single":
            garbage_type = source.get("metas", {}).get("garbage_types", [""])[0]
            if garbage_type:
                single_by_type.setdefault(garbage_type, {"schedules": []})
                single_by_type[garbage_type]["schedules"].extend(source.get("schedules", []))

    return hits, sector_counts, single_by_type


def sectorization_status(sector_counts):
    has_single = sector_counts.get("single", 0) > 0
    has_multiple = sector_counts.get("multiple", 0) > 0
    if has_single and has_multiple:
        return "both"
    if has_single:
        return "single"
    if has_multiple:
        return "multiple"
    return "none"


def process_commune(commune_id, display_name, today, range_end):
    record = {"id": commune_id, "name": display_name, "error": None}

    geo = geocode_commune(display_name)
    time.sleep(SLEEP_BETWEEN_CALLS)
    raw = perform_query(geo["lat"], geo["lon"], geo["address_id"])
    hits, sector_counts, single_by_type = analyze_hits(raw)

    record.update(
        {
            "insee": geo["insee"],
            "matched_label": geo["matched_label"],
            "matched_type": geo["matched_type"],
            "query_used": geo["query_used"],
            "geocoder_fallback": geo["fallback"],
            "hits_total": len(hits),
            "sector_counts": dict(sector_counts),
            "sectorization_status": sectorization_status(sector_counts),
            "waste_types_single": sorted(single_by_type.keys()),
        }
    )

    enc_data = single_by_type.get("enc")
    if enc_data:
        dates = compute_dates_in_range(enc_data["schedules"], today, range_end)
        record["encombrants"] = {
            "found": True,
            "schedules_raw": enc_data["schedules"],
            "dates": dates,
            "dates_count": len(dates),
        }
    else:
        record["encombrants"] = {"found": False}

    return record


def main():
    today = date.today()
    range_end = date(today.year + 1, 12, 31)

    print("=" * 70)
    print(f"GPSEO batch - Encombrants sur {len(COMMUNES)} communes (instance {INSTANCE_ID})")
    print(f"Fenetre de dates : {today.isoformat()} -> {range_end.isoformat()}")
    print("=" * 70)

    summary = []
    single_only = 0
    has_multiple = 0
    with_encombrants = 0
    errors = 0

    for index, (commune_id, display_name) in enumerate(COMMUNES, start=1):
        try:
            record = process_commune(commune_id, display_name, today, range_end)
            status = record["sectorization_status"]
            if status == "single":
                single_only += 1
            if status in ("multiple", "both"):
                has_multiple += 1
            if record["encombrants"]["found"]:
                with_encombrants += 1
            outcome = f"OK ({status}, {record['hits_total']} hits)"
        except Exception as exc:
            errors += 1
            log.exception("commune %s (%s) failed", commune_id, display_name)
            record = {"id": commune_id, "name": display_name, "error": str(exc)}
            outcome = f"ERREUR: {exc}"

        summary.append(record)
        print(f"[{index:>2}/{len(COMMUNES)}] {display_name:<28} -> {outcome}")
        time.sleep(SLEEP_BETWEEN_COMMUNES)

    with open(OUTPUT_PATH, "w", encoding="utf-8") as fh:
        json.dump(
            {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "instance_id": INSTANCE_ID,
                "date_range": {"start": today.isoformat(), "end": range_end.isoformat()},
                "communes": summary,
            },
            fh,
            indent=2,
            ensure_ascii=False,
        )

    print("\n" + "=" * 70)
    print("RAPPORT FINAL")
    print("=" * 70)
    print(f"Total communes traitees                  : {len(COMMUNES)}")
    print(f"  - sectorization 100% 'single'           : {single_only}")
    print(f"  - avec au moins un secteur 'multiple'    : {has_multiple}")
    print(f"  - avec donnees Encombrants (enc)         : {with_encombrants}")
    print(f"  - en erreur                              : {errors}")
    print(f"\nFichier genere : {OUTPUT_PATH}")

    if with_encombrants:
        print("\nCommunes avec donnees 'Encombrants' :")
        for record in summary:
            enc = record.get("encombrants", {})
            if enc.get("found"):
                print(f"  - {record['name']:<28} ({record['insee']}) : {enc['dates_count']} date(s)")


if __name__ == "__main__":
    setup_logging("batch")
    main()
