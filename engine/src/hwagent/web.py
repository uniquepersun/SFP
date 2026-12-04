"""The SFP web app: a local server (standard library only) with the interface, a small JSON API, live progress over server-sent events, and
the files of each run. Listens on 127.0.0.1 only. Every failure becomes a message in the UI; nothing here is allowed to crash the server."""
import json
import mimetypes
import socket
import tempfile
import shutil
import zipfile
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from . import cancel, config, converse, pipeline, tools
from .guardrails import Declined

STATIC = Path(__file__).parent / "web"
RUNS: dict[str, "Run"] = {}
ROOT = Path("out") / "web"


VERBOSE = False  # set by serve(): narrate every run in the terminal that started the server
_C = {"g": "\033[92m", "c": "\033[96m", "y": "\033[93m", "r": "\033[91m", "d": "\033[2m", "b": "\033[1m", "0": "\033[0m"}


def say(color: str, text: str) -> None:
    if VERBOSE:
        print(f"{_C['d']}{time.strftime('%H:%M:%S')}{_C['0']} {_C[color]}{text}{_C['0']}", flush=True)


def narrate(rid: str, ev: dict) -> None:
    k, tag = ev["kind"], f"[{rid}]"
    if k == "stage":
        say("g" if ev["state"] == "done" else "c", f"{tag} {ev['id']:<12} {'done  ' + ev.get('detail', '') if ev['state'] == 'done' else 'started'}")
    elif k == "log":
        say("d", f"{tag}   {str(ev['msg']).strip()}")
    elif k == "artifact":
        say("g", f"{tag} + {ev['what']:<9} {ev.get('label') or ev['path']}")
    elif k == "cost":
        b = ev["data"]["bom"]["per_board"]
        say("g", f"{tag} cost: ${b[1]:.2f} per board at 1, ${b[100]:.2f} at 100")
    elif k == "error":
        say("r", f"{tag} ERROR {ev['message']}")
    elif k == "cancelled":
        say("y", f"{tag} cancelled by the user")
    elif k == "done":
        say("g", f"{tag} DONE  {ev['out']}")


class Run:
    def __init__(self, rid: str, out: Path):
        self.id, self.out, self.events, self.done = rid, out, [], False
        self.cv = threading.Condition()
        self.token = cancel.Token()

    def emit(self, kind: str, /, **d) -> None:
        ev = {"kind": kind, "t": round(time.time(), 2), **d}
        with self.cv:
            self.events.append(ev)
            self.cv.notify_all()
        narrate(self.id, ev)
        try:
            (self.out / "events.jsonl").open("a").write(json.dumps(ev, default=str) + "\n")
        except OSError:
            pass

    def work(self, brief: str, gallery: str) -> None:
        cancel.bind(self.token)
        try:
            self.emit("stage", id="architecture", state="start")
            arch, design = pipeline.plan(brief, log=lambda m: self.emit("log", msg=m))
            cancel.check()
            pipeline.build(arch, design, self.out, auto=True, gallery=gallery, route=True, log=lambda m: self.emit("log", msg=m), cost=True, emit=self.emit)
        except cancel.Cancelled:
            self.emit("cancelled")
        except Declined as e:
            self.emit("error", message=e.reason)
        except tools.SetupError as e:
            self.emit("error", message=f"{e.what} {e.fix}")
        except Exception as e:  # shown in the page; the server keeps running
            self.emit("error", message=f"{type(e).__name__}: {str(e)[:300]}")
        finally:
            with self.cv:
                self.done = True
                self.cv.notify_all()


def load_run(out: Path) -> Run:
    r = Run(out.name + "-" + uuid.uuid4().hex[:4], out)
    f = out / "events.jsonl"
    if f.exists():
        r.events = [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
    r.done = True
    RUNS[r.id] = r
    return r


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # quiet
        pass

    def _json(self, obj, code=200):
        b = json.dumps(obj, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _file(self, p: Path):
        if not p.is_file():
            return self._json({"error": "not found"}, 404)
        b = p.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(str(p))[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        path = unquote(urlparse(self.path).path)
        if path == "/":
            return self._file(STATIC / "index.html")
        if path.startswith("/web/"):
            f = (STATIC / path[5:]).resolve()
            return self._file(f) if f.is_relative_to(STATIC.resolve()) else self._json({"error": "forbidden"}, 403)
        if path == "/api/state":
            keys = config.keys_present()
            return self._json({"model_ready": any(keys.values()), "tools": {n: f.ok for n, f in tools.find_all().items()}, "stages": pipeline.STAGES})
        if path.startswith("/api/download/"):
            rid = path.removeprefix("/api/download/")
            run = RUNS.get(rid)
            if not run:
                return self._json({"error": "unknown run"}, 404)
            if not any(event["kind"] == "done" for event in run.events):
                return self._json({"error": "build incomplete"}, 409)
            with tempfile.TemporaryFile() as archive:
                with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
                    for pattern in ("*.kicad_sch", "*.kicad_pcb", "*.kicad_pro", "*.design.json", "architecture.json",
                                    "*.step", "*.stl", "report.md", "view/*", "renders/index.html", "renders/*/*.png"):
                        for item in sorted(run.out.glob(pattern)):
                            if item.is_file() and item.resolve().is_relative_to(run.out.resolve()):
                                bundle.write(item, item.relative_to(run.out))
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", f'attachment; filename="sfp-{rid}.zip"')
                self.send_header("Content-Length", str(archive.tell()))
                self.end_headers()
                archive.seek(0)
                shutil.copyfileobj(archive, self.wfile)
            return
        if path.startswith("/api/events/"):
            return self._sse(path.rsplit("/", 1)[1])
        if path.startswith("/runs/"):
            _, _, rid, *rest = path.split("/")
            run = RUNS.get(rid)
            if not run:
                return self._json({"error": "unknown run"}, 404)
            f = (run.out / "/".join(rest)).resolve()
            return self._file(f) if f.is_relative_to(run.out.resolve()) else self._json({"error": "forbidden"}, 403)
        self._json({"error": "not found"}, 404)

    def _sse(self, rid: str):
        run = RUNS.get(rid)
        if not run:
            return self._json({"error": "unknown run"}, 404)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        i = 0
        try:
            while True:
                with run.cv:
                    run.cv.wait_for(lambda: i < len(run.events) or run.done, timeout=15)
                    batch, finished = run.events[i:], run.done and i >= len(run.events)
                for ev in batch:
                    self.wfile.write(f"data: {json.dumps(ev, default=str)}\n\n".encode())
                i += len(batch)
                if finished:
                    self.wfile.write(b"event: end\ndata: {}\n\n")
                    self.wfile.flush()
                    return
                self.wfile.write(b": keepalive\n\n" if not batch else b"")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            return

    def do_POST(self):
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except ValueError:
            return self._json({"error": "bad request"}, 400)
        path = urlparse(self.path).path
        try:
            if path == "/api/clarify":
                say("d", f"clarify: {len(body.get('history') or [])} message(s), asking the model what it still needs")
                return self._json(converse.clarify(body.get("history") or []))
            if path == "/api/cancel":
                run = RUNS.get(str(body.get("run", "")))
                if not run or run.done:
                    return self._json({"cancelled": False})
                say("y", f"[{run.id}] cancel requested")
                run.token.cancel()
                return self._json({"cancelled": True})
            if path == "/api/start":
                rid = time.strftime("%H%M%S-") + uuid.uuid4().hex[:4]
                say("b", f"[{rid}] new build: {str(body.get('brief', ''))[:200]}")
                out = ROOT / rid
                out.mkdir(parents=True, exist_ok=True)
                run = RUNS[rid] = Run(rid, out)
                threading.Thread(target=run.work, args=(str(body.get("brief", ""))[:2000], "full" if body.get("gallery") == "full" else "quick"), daemon=True).start()
                return self._json({"run": rid})
        except Declined as e:
            return self._json({"declined": e.reason})
        except tools.SetupError as e:
            return self._json({"error": f"{e.what} {e.fix}"})
        except Exception as e:
            return self._json({"error": f"{type(e).__name__}: {str(e)[:200]}"})
        self._json({"error": "not found"}, 404)


def _free_port(start: int) -> int:
    for p in range(start, start + 20):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p))  # binding is the real test: a stopped server still owns its port
                return p
            except OSError:
                continue
    raise RuntimeError(f"no free port between {start} and {start + 19}; close the other SFP window or pass --port")


def serve(port: int = 8765, open_browser: bool = True, open_run: Path | None = None) -> None:
    global VERBOSE
    VERBOSE = True
    ROOT.mkdir(parents=True, exist_ok=True)
    for d in sorted(ROOT.iterdir()):  # finished runs reopen after a restart
        f = d / "events.jsonl"
        if f.exists() and d.name not in RUNS:
            r = RUNS[d.name] = Run(d.name, d)
            r.events = [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
            r.done = True
    port = _free_port(port)
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/" + (f"#run={load_run(open_run).id}" if open_run else "")
    print(f"SFP is running at {url}  (press Ctrl+C to stop)", flush=True)
    say("d", "every build is narrated here as it happens; the browser shows the same thing live")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        srv.server_close()
