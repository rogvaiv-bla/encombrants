"""Regenerate every data file used by index.html, in the right order.

    .venv/bin/python refresh_data.py              # dates only (fast, ~3-5 min)
    .venv/bin/python refresh_data.py --streets    # + street examples for communes missing them (slow)

Steps:
1. gpseo_encombrants_batch.py         -> gpseo_encombrants_summary.json (centroid probe, 73 communes)
2. gpseo_encombrants_retry_missing.py -> same file (street probes for communes without a 'single' ENC)
3. gpseo_encombrants_enrich_sectors.py-> same file (notes for communes that stay sector-only)
4. build_sector_catalog.py            -> sector_catalog.json + sector_catalog.js
5. (--streets) build_sector_street_examples.py for mapped communes that have no examples yet,
   merged into sector_street_examples.json/.js (existing communes are kept).

Street examples hold no dates, so they don't need to be rebuilt on every refresh.
The date window is always today -> 31 Dec of next year; run this at least
every couple of months (and in December, when the next year's rules appear).
"""

import argparse
import json
import logging
import subprocess
import sys
import time
from pathlib import Path

from pipeline_logging import LOG_FILE, RUN_ID, setup_logging

log = logging.getLogger("refresh")

ROOT = Path(__file__).resolve().parent
PY = sys.executable

DATE_STEPS = [
    "gpseo_encombrants_batch.py",
    "gpseo_encombrants_retry_missing.py",
    "gpseo_encombrants_enrich_sectors.py",
    "build_sector_catalog.py",
]


def run(script, *args):
    print(f"\n=== {script} {' '.join(args)}".rstrip(), flush=True)
    log.info("step start: %s %s", script, " ".join(args))
    started = time.perf_counter()
    # children inherit PIPELINE_RUN_ID through the environment -> same run id in the log
    result = subprocess.run([PY, script, *args], cwd=ROOT)
    elapsed = time.perf_counter() - started
    if result.returncode != 0:
        log.error("step FAILED: %s (exit %d after %.1f s)", script, result.returncode, elapsed)
        print(f"\n!! {script} a échoué (code {result.returncode}). Détails : {LOG_FILE} (run {RUN_ID})")
        sys.exit(result.returncode)
    log.info("step done: %s in %.1f s", script, elapsed)


def refresh_street_examples():
    catalog = json.loads((ROOT / "sector_catalog.json").read_text(encoding="utf-8"))
    examples_path = ROOT / "sector_street_examples.json"
    existing = json.loads(examples_path.read_text(encoding="utf-8")) if examples_path.exists() else {"communes": {}}

    missing = sorted(
        commune_id
        for commune_id, code in catalog["commune_codes"].items()
        if code and existing["communes"].get(commune_id, {}).get("code") != code
    )
    if not missing:
        print("\nStreet examples: nothing missing.")
        return

    # build_sector_street_examples.py overwrites its output with ONLY the selected
    # communes, so keep a copy and merge afterwards.
    args = []
    for commune_id in missing:
        args += ["--commune-id", commune_id]
    run("build_sector_street_examples.py", *args)

    fresh = json.loads(examples_path.read_text(encoding="utf-8"))
    merged = dict(existing)
    merged["communes"] = {**existing.get("communes", {}), **fresh.get("communes", {})}
    merged["generated_at"] = fresh.get("generated_at", merged.get("generated_at"))
    examples_path.write_text(json.dumps(merged, indent=2, ensure_ascii=False), encoding="utf-8")
    (ROOT / "sector_street_examples.js").write_text(
        "window.SECTOR_STREET_EXAMPLES = " + json.dumps(merged, ensure_ascii=False) + ";\n", encoding="utf-8"
    )
    print(f"Street examples merged for: {', '.join(missing)}")
    log.info("street examples merged for: %s", ", ".join(missing))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--streets", action="store_true", help="also build street examples for newly mapped communes")
    args = parser.parse_args()

    for script in DATE_STEPS:
        run(script)
    if args.streets:
        refresh_street_examples()
    log.info("refresh complete")
    print(f"\nDone. Reload index.html. Journal : {LOG_FILE} (run {RUN_ID})")


if __name__ == "__main__":
    setup_logging("refresh")
    main()
