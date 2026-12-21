"""Shared logging for the data pipeline (Publidata / GPSEO / IGN scripts).

Every script calls setup_logging("<name>") in its __main__ block. Logs go to:
- logs/pipeline.log  (DEBUG and up, rotating 5 x 2 MB) — the file to read when
  diagnosing a refresh: every API call with status, duration and size, every
  schedule rule that could not be parsed, every exception with traceback;
- the console (WARNING and up by default, so the scripts' own progress output
  stays readable). Set LOG_LEVEL=DEBUG or INFO to see more on the console.

All lines of one refresh_data.py run share the same run id (PIPELINE_RUN_ID),
so `grep <run id> logs/pipeline.log` isolates a single refresh.

Use http_get() instead of requests.get() for every outgoing call.
"""

import logging
import logging.handlers
import os
import sys
import time
import uuid
from pathlib import Path

import requests

LOG_DIR = Path(__file__).resolve().parent / "logs"
LOG_FILE = LOG_DIR / "pipeline.log"
RUN_ID = os.environ.setdefault("PIPELINE_RUN_ID", uuid.uuid4().hex[:8])

_configured = False
http_log = logging.getLogger("http")


class _RunIdFilter(logging.Filter):
    def filter(self, record):
        record.run_id = RUN_ID
        return True


def setup_logging(script_name=None):
    """Configure root logging once per process. Safe to call several times."""
    global _configured
    if _configured:
        return logging.getLogger(script_name or "pipeline")
    _configured = True

    LOG_DIR.mkdir(exist_ok=True)
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)

    file_handler = logging.handlers.RotatingFileHandler(
        LOG_FILE, maxBytes=2_000_000, backupCount=5, encoding="utf-8"
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(
        logging.Formatter("%(asctime)s %(run_id)s %(levelname)-7s %(name)s: %(message)s")
    )
    file_handler.addFilter(_RunIdFilter())

    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setLevel(os.environ.get("LOG_LEVEL", "WARNING").upper())
    console_handler.setFormatter(logging.Formatter("[%(levelname)s] %(name)s: %(message)s"))

    root.addHandler(file_handler)
    root.addHandler(console_handler)
    logging.getLogger("urllib3").setLevel(logging.WARNING)

    def _log_uncaught(exc_type, exc, tb):
        if not issubclass(exc_type, KeyboardInterrupt):
            logging.getLogger(script_name or "pipeline").critical("Uncaught exception", exc_info=(exc_type, exc, tb))
        sys.__excepthook__(exc_type, exc, tb)

    sys.excepthook = _log_uncaught

    logger = logging.getLogger(script_name or "pipeline")
    logger.info("start %s (python %s)", " ".join(sys.argv), sys.version.split()[0])
    return logger


def http_get(url, params=None, timeout=15, **kwargs):
    """requests.get() with logging: status, duration, size; warnings on non-200 and errors."""
    started = time.perf_counter()
    try:
        response = requests.get(url, params=params, timeout=timeout, **kwargs)
    except requests.RequestException as exc:
        http_log.error(
            "GET %s params=%s failed after %.0f ms: %s", url, params, (time.perf_counter() - started) * 1000, exc
        )
        raise
    elapsed_ms = (time.perf_counter() - started) * 1000
    level = logging.DEBUG if response.status_code == 200 else logging.WARNING
    http_log.log(
        level,
        "GET %s -> %s in %.0f ms, %d bytes",
        response.url,
        response.status_code,
        elapsed_ms,
        len(response.content),
    )
    if response.status_code != 200:
        http_log.warning("  body: %s", response.text[:300].replace("\n", " "))
    if elapsed_ms > 10_000:
        http_log.warning("slow request (%.1f s): %s", elapsed_ms / 1000, url)
    return response
