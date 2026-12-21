"""Local server for the Encombrants map, with a "refresh data" endpoint.

    .venv/bin/python server.py            # http://127.0.0.1:8000
    .venv/bin/python server.py --port 8080

Serves the project folder (like `python3 -m http.server`) and adds:
    GET  /api/refresh/status   -> state of the last/current refresh_data.py run
    POST /api/refresh          -> start refresh_data.py ({"streets": true} adds --streets)

LOCAL USE ONLY: it listens on 127.0.0.1 and refuses POSTs whose Origin is not
this server, so another website open in the browser cannot trigger a refresh.
Do not expose it on a network or deploy it as-is.
"""

import argparse
import json
import logging
import os
import subprocess
import sys
import threading
import uuid
from collections import deque
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from pipeline_logging import LOG_FILE, setup_logging

ROOT = Path(__file__).resolve().parent
log = logging.getLogger("server")


class RefreshJob:
    """One refresh_data.py run at a time; output kept in memory for the page."""

    def __init__(self):
        self.lock = threading.Lock()
        self.state = {"running": False, "run_id": None, "started_at": None, "finished_at": None,
                      "exit_code": None, "streets": False, "step": None}
        self.output = deque(maxlen=300)

    def snapshot(self):
        with self.lock:
            return {**self.state, "output": list(self.output), "log_file": str(LOG_FILE.relative_to(ROOT))}

    def start(self, streets):
        with self.lock:
            if self.state["running"]:
                return False
            run_id = uuid.uuid4().hex[:8]
            self.output.clear()
            self.state.update(running=True, run_id=run_id, started_at=_now(), finished_at=None,
                              exit_code=None, streets=streets, step=None)
        threading.Thread(target=self._run, args=(run_id, streets), daemon=True).start()
        return True

    def _run(self, run_id, streets):
        command = [sys.executable, "refresh_data.py"] + (["--streets"] if streets else [])
        env = {**os.environ, "PIPELINE_RUN_ID": run_id, "PYTHONUNBUFFERED": "1"}
        log.info("refresh started from the page: run %s, %s", run_id, " ".join(command))
        exit_code = -1
        try:
            process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                                       stderr=subprocess.STDOUT, text=True, bufsize=1)
            for line in process.stdout:
                line = line.rstrip()
                with self.lock:
                    self.output.append(line)
                    if line.startswith("=== "):
                        self.state["step"] = line[4:]
            exit_code = process.wait()
        except Exception:
            log.exception("could not run refresh_data.py")
            with self.lock:
                self.output.append("!! impossible de lancer refresh_data.py (voir le journal)")
        finally:
            with self.lock:
                self.state.update(running=False, finished_at=_now(), exit_code=exit_code)
            log.log(logging.INFO if exit_code == 0 else logging.ERROR, "refresh run %s finished with exit code %s", run_id, exit_code)


def _now():
    return datetime.now(timezone.utc).isoformat()


JOB = RefreshJob()


class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        # Data files change after a refresh: never let the browser serve stale copies.
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.split("?")[0] == "/api/refresh/status":
            return self._json(200, JOB.snapshot())
        return super().do_GET()

    def do_POST(self):
        if self.path.split("?")[0] != "/api/refresh":
            return self._json(404, {"error": "not found"})
        origin = self.headers.get("Origin")
        allowed = {f"http://{self.headers.get('Host')}"}
        if origin not in allowed:
            log.warning("refused refresh POST from origin %r (host %r)", origin, self.headers.get("Host"))
            return self._json(403, {"error": "origin not allowed"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length) or b"{}") if length else {}
        except (ValueError, json.JSONDecodeError):
            return self._json(400, {"error": "invalid JSON"})
        if not JOB.start(streets=bool(body.get("streets"))):
            return self._json(409, {"error": "a refresh is already running", **JOB.snapshot()})
        return self._json(202, JOB.snapshot())

    def log_message(self, format, *args):
        log.debug("%s %s", self.address_string(), format % args)


def main():
    parser = argparse.ArgumentParser(description="Serve the Encombrants map locally, with a data refresh button.")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    server = ThreadingHTTPServer(("127.0.0.1", args.port), partial(Handler, directory=str(ROOT)))
    print(f"Carte encombrants : http://127.0.0.1:{args.port}/   (Ctrl+C pour arrêter)")
    print(f"Journal : {LOG_FILE}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    setup_logging("server")
    main()
