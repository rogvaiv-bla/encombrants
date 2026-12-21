"""Build a static per-commune 'enc sector' catalog for the front-end.

The Publidata search endpoint returns, alongside any commune query, the SAME
global catalog of sector-level "children" documents (verified: querying Poissy
returns the exact same 4585 children as querying Meulan-en-Yvelines, including
Mantes-la-Ville's own codes). So we only need ONE API call to harvest every
distinct Encombrants (enc) sector for the whole GPSEO territory.

Each child's name looks like "Secteur ENC - MLV.indi.SectB - #144753 (...)",
where the 3-letter prefix (here "MLV") identifies the commune. We derive the
commune_id -> code mapping empirically: for communes where we already found a
single definitive schedule via the municipality centroid (gpseo_encombrants_
summary.json), we match that schedule's opening_hours string against the
sector catalog entries to find which code produced it.

Output: sector_catalog.json, shipped to the front-end (no backend required).
"""

import json
import logging
import re
import unicodedata
from datetime import date, timezone, datetime

from gpseo_encombrants_batch import (
    COMMUNES,
    compute_dates_in_range,
    geocode_commune,
    perform_query,
)
from pipeline_logging import setup_logging

log = logging.getLogger("sector_catalog")

SUMMARY_PATH = "gpseo_encombrants_summary.json"
OUTPUT_PATH = "sector_catalog.json"
OUTPUT_JS = "sector_catalog.js"
# Codes that don't follow the initials / first-3-letters conventions.
# Each alias is still validated against the commune's known dates.
MANUAL_CODE_ALIASES = {
    "les-mureaux": "LMX",
    "vernouillet": "VEN",
}
ANCHOR_COMMUNE = "Poissy"  # any commune works; the catalog is global
# e.g. "Secteur ENC - MLV.coll.C2 - #31611 (2025 Th [4] 05:00-12:00; 2025 Dec 25 off; ...)"
NAME_PATTERN = re.compile(r"^Secteur ENC - ([A-Z]{3})\.(.+?) - #(\d+) \((.*)\)$")
# The catalog writes "Th [4]" with a space; parse_schedule expects "Th[4]" (no space).
WEEKDAY_BRACKET_SPACE = re.compile(r"([A-Za-z]{2}) (\[\d+(?:,\d+)*\])")


def _strip_accents(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def plausible_codes(display_name):
    """Generate 3-letter code candidates from a commune's name.

    GPSEO mixes two conventions: initials of every word including connectors
    (Mantes-la-Ville -> MLV, Flins-sur-Seine -> FSS, Carrieres-sous-Poissy ->
    CSP) and plain first-3-letters of a single/compound word (Acheres -> ACH,
    Vaux-sur-Seine -> VAU). We generate both so the exact-date match can be
    validated against whichever convention applies.
    """
    words = [w for w in re.split(r"[\s\-']+", _strip_accents(display_name).lower()) if w]
    if not words:
        return set()

    candidates = set()
    candidates.add("".join(words)[:3].upper())
    candidates.add(words[0][:3].upper())
    if len(words) >= 2:
        initials = "".join(w[0] for w in words[:3]).upper()
        if len(initials) == 3:
            candidates.add(initials)
    return candidates


def fetch_global_catalog():
    geo = geocode_commune(ANCHOR_COMMUNE)
    raw = perform_query(geo["lat"], geo["lon"], geo["address_id"])
    hits = raw.get("hits", {}).get("hits", [])

    children_by_id = {}
    for hit in hits:
        source = hit.get("_source", {})
        metas = source.get("metas", {})
        if metas.get("sectorization") != "multiple" or "enc" not in metas.get("garbage_types", []):
            continue
        for child in source.get("children", []):
            children_by_id[child["id"]] = child

    return list(children_by_id.values())


def group_by_code(children):
    """Group child sector definitions by commune code, parsing the schedule
    clauses embedded in the child's 'name' text (the 'schedules' field on
    these child documents is always null; the API only exposes the schedule
    as a semicolon-separated clause list inside the display name).
    """
    by_code = {}
    for child in children:
        match = NAME_PATTERN.match(child.get("name", ""))
        if not match:
            continue
        code, label, child_id, raw_clauses = match.groups()

        schedules = []
        for index, clause in enumerate(part.strip() for part in raw_clauses.split(";")):
            if not clause:
                continue
            clause = WEEKDAY_BRACKET_SPACE.sub(r"\1\2", clause)
            clause = re.sub(r",\s+", ",", clause)  # "Mar, Jun, Sep" -> "Mar,Jun,Sep"
            schedules.append(
                {
                    "id": clause,  # dedupe identical clauses across duplicate child records
                    "start_at": None,
                    "end_at": None,
                    "schedule_type": "closed" if " off" in clause else "regular",
                    "opening_hours": clause,
                }
            )
        if not schedules:
            continue

        bucket = by_code.setdefault(code, {})
        entry = bucket.setdefault(label, {"label": label, "schedules": {}})
        for sched in schedules:
            entry["schedules"][sched["id"]] = sched
    return by_code


def derive_commune_codes(by_code, summary, today, range_end):
    """Match each commune's known centroid date list against the sector catalog.

    The catalog's clause-based opening_hours strings use a different textual
    format than the top-level 'single' schedules (e.g. per-clause year
    prefixes), so we can't compare strings directly. Instead we compute
    concrete dates for both sides and require an EXACT match (not just an
    overlap): many sectors across different communes share the same generic
    quarterly pattern, so a partial-overlap match produces false positives.
    """
    # code -> list of individual sector date-sets (kept separate, not merged,
    # so we can require one specific sector to exactly reproduce the commune).
    code_sector_dates = {
        code: [frozenset(compute_dates_in_range(list(entry["schedules"].values()), today, range_end)) for entry in sectors.values()]
        for code, sectors in by_code.items()
    }

    mapping = {}
    methods = {}
    # Pass 1: exact date match (most reliable).
    for record in summary["communes"]:
        enc = record.get("encombrants", {})
        commune_dates = frozenset(enc.get("dates") or [])
        mapping[record["id"]] = None
        if not commune_dates:
            continue

        matching_codes = {
            code
            for code, sector_sets in code_sector_dates.items()
            if commune_dates in sector_sets
        }
        matching_codes &= plausible_codes(record["name"])
        if len(matching_codes) == 1:
            mapping[record["id"]] = next(iter(matching_codes))
            methods[record["id"]] = "date_match"

    # Pass 2: name-derived code, only if exactly one candidate exists in the
    # catalog AND no other commune already claimed it (MSS = Mézières, not
    # Mousseaux/Mézy; GUE = Guerville, not Guernes).
    claimed = {code for code in mapping.values() if code}
    for record in summary["communes"]:
        if mapping[record["id"]]:
            continue
        candidates = (plausible_codes(record["name"]) & set(by_code)) - claimed
        if len(candidates) == 1:
            code = next(iter(candidates))
            mapping[record["id"]] = code
            methods[record["id"]] = "name_match"
            claimed.add(code)

    # Pass 3: manual aliases for codes that don't follow the naming rules,
    # accepted only if the commune's known dates are covered by that code.
    for commune_id, code in MANUAL_CODE_ALIASES.items():
        if mapping.get(commune_id) or code not in by_code or code in claimed:
            continue
        record = next((r for r in summary["communes"] if r["id"] == commune_id), None)
        known = set((record or {}).get("encombrants", {}).get("dates") or [])
        covered = set().union(*code_sector_dates[code]) if code_sector_dates[code] else set()
        if not known or known <= covered:
            mapping[commune_id] = code
            methods[commune_id] = "manual_alias"
            claimed.add(code)
    return mapping, methods


def main():
    with open(SUMMARY_PATH, encoding="utf-8") as fh:
        summary = json.load(fh)

    print("Fetching global sector catalog (1 API call)...")
    children = fetch_global_catalog()
    print(f"  {len(children)} distinct sector children fetched")

    by_code = group_by_code(children)
    print(f"  grouped into {len(by_code)} commune codes")

    today = date.today()
    range_end = date(today.year + 1, 12, 31)

    commune_codes, code_methods = derive_commune_codes(by_code, summary, today, range_end)
    matched = sum(1 for v in commune_codes.values() if v)
    log.info("catalog: %d children, %d codes, %d/%d communes mapped", len(children), len(by_code), matched, len(commune_codes))
    for commune_id, method in sorted(code_methods.items()):
        log.debug("mapping %s -> %s via %s", commune_id, commune_codes[commune_id], method)
    unmapped_codes = sorted(set(by_code) - {code for code in commune_codes.values() if code})
    if unmapped_codes:
        log.warning("sector codes not linked to any commune: %s", ", ".join(unmapped_codes))
    if len(children) == 0:
        log.error("Publidata returned no ENC sector children: API format changed?")
    print(f"  {matched}/{len(commune_codes)} communes matched to a code")

    catalog = {}
    for code, sectors in by_code.items():
        sector_list = []
        for entry in sectors.values():
            schedules = list(entry["schedules"].values())
            dates = compute_dates_in_range(schedules, today, range_end)
            sector_list.append(
                {
                    "label": entry["label"],
                    "opening_hours": [s["opening_hours"] for s in schedules],
                    "dates": dates,
                }
            )
        for sector in sector_list:
            if not sector["dates"]:
                log.warning("sector %s/%s has no date in window: %s", code, sector["label"], sector["opening_hours"])
        sector_list.sort(key=lambda s: s["label"])
        catalog[code] = sector_list

    # Communes without a sector code but with a commune-wide 'single' ENC
    # schedule (found at the centroid or at a street probe): ship those dates
    # directly so the map is not empty for them.
    commune_schedules = {}
    for record in summary["communes"]:
        enc = record.get("encombrants", {})
        if commune_codes.get(record["id"]) or not enc.get("found"):
            continue
        schedules = enc.get("schedules_raw") or []
        commune_schedules[record["id"]] = {
            "name": record["name"],
            "insee": record.get("insee"),
            "opening_hours": sorted({s.get("opening_hours") for s in schedules if s.get("opening_hours")}),
            "dates": compute_dates_in_range(schedules, today, range_end),
            "resolved_via": enc.get("resolved_via", "centroid"),
            "probe_label": enc.get("probe_label") or record.get("matched_label"),
        }

    output = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "date_range": {"start": today.isoformat(), "end": range_end.isoformat()},
        "communes": {
            record["id"]: {"name": record["name"], "insee": record.get("insee")} for record in summary["communes"]
        },
        "commune_codes": commune_codes,
        "commune_code_methods": code_methods,
        "sectors_by_code": catalog,
        "commune_schedules": commune_schedules,
    }

    with open(OUTPUT_PATH, "w", encoding="utf-8") as fh:
        json.dump(output, fh, indent=2, ensure_ascii=False)
    with open(OUTPUT_JS, "w", encoding="utf-8") as fh:
        fh.write("window.SECTOR_CATALOG = ")
        json.dump(output, fh, ensure_ascii=False)
        fh.write(";\n")
    print(f"Saved: {OUTPUT_JS}")
    print(f"  {len(commune_schedules)} commune(s) with a commune-wide schedule (no sector code)")
    without_data = sorted(set(commune_codes) - {c for c, v in commune_codes.items() if v} - set(commune_schedules))
    log.info("communes with commune-wide schedule: %d; address-only: %d (%s)",
             len(commune_schedules), len(without_data), ", ".join(without_data))

    print(f"\nSaved: {OUTPUT_PATH}")
    print("\nCommunes with a resolved sector code:")
    for commune_id, display_name in COMMUNES:
        code = commune_codes.get(commune_id)
        if code:
            nb_sectors = len(catalog.get(code, []))
            print(f"  {display_name:<28} -> {code} ({nb_sectors} secteur(s), {code_methods.get(commune_id)})")


if __name__ == "__main__":
    setup_logging("sector_catalog")
    main()
