"""Find KiCad, Blender, Java and Freerouting on this Mac, wherever they were installed, and check their versions.
One place: every other module asks here. Order of search: environment override, saved choice, standard folders,
Spotlight (by bundle id, so a custom location is found), Homebrew, PATH. Nothing here installs anything (see setup_cmd)."""
import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

CONFIG_DIR = Path(os.environ.get("HW_CONFIG_DIR") or Path.home() / ".config" / "hwagent")
CACHE_DIR = Path(os.environ.get("HW_CACHE_DIR") or Path.home() / ".cache" / "hwagent")
CONFIG_FILE = CONFIG_DIR / "tools.json"
MIN_MAJOR = {"kicad": 10, "blender": 5, "java": 25}  # what was tested: KiCad 10.0, Blender 5.2, Java 25
TESTED_MAJOR = {"kicad": 10, "blender": 5, "java": 27}  # newer majors are accepted with a warning
FREEROUTING = {"version": "2.6.0", "size": 66225929, "name": "freerouting-2.6.0.jar",
               "sha256": "a2929fe37767a71d119f52ac99a1615a9aa2b0538742fa514ddafd72a7785729",
               "url": "https://github.com/freerouting/freerouting/releases/download/v2.6.0/freerouting-2.6.0.jar"}
BUNDLE_ID = {"kicad": "org.kicad.kicad", "blender": "org.blenderfoundation.blender"}
LABEL = {"kicad": "KiCad", "blender": "Blender", "java": "Java", "freerouting": "Freerouting router"}


class SetupError(Exception):
    """A tool is missing, too old or broken. `what` says what, `fix` says how to resolve it (shown to the user as is)."""

    def __init__(self, what: str, fix: str, tool: str = ""):
        super().__init__(what)
        self.what, self.fix, self.tool = what, fix, tool


@dataclass
class Found:
    name: str
    ok: bool = False
    path: Path | None = None  # the app bundle / java binary / jar
    version: str = ""
    source: str = ""  # where the search found it
    problem: str = ""  # why it is not ok (missing, too old, broken)
    warning: str = ""
    extra: dict = field(default_factory=dict)  # kicad: cli, python, symbols, footprints; blender: exe


def run(cmd: list, timeout: float = 20) -> tuple[int, str]:
    """Run a command, never raising: (return code, combined output). 127 means it could not be started."""
    try:
        r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, "timed out"
    except OSError as e:
        return 127, str(e)


def saved() -> dict:
    try:
        return json.loads(CONFIG_FILE.read_text())
    except (OSError, ValueError):
        return {}


def remember(name: str, path: str | Path) -> None:
    """Save a location the user chose, so it is used from now on. Best effort: a read-only home must not crash anything."""
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        data = saved()
        data[name] = str(path)
        CONFIG_FILE.write_text(json.dumps(data, indent=1))
    except OSError:
        pass
    refresh()


def _major(text: str) -> int | None:
    m = re.search(r"(\d+)\.(\d+)", text) or re.search(r"(\d+)", text)
    return int(m.group(1)) if m else None


def _spotlight(bundle_id: str) -> list[Path]:
    rc, out = run(["mdfind", f"kMDItemCFBundleIdentifier == '{bundle_id}'"], 15)
    return [Path(p) for p in out.splitlines() if p.endswith(".app")] if rc == 0 else []


def _app_candidates(name: str, env: str, standard: list[str]) -> list[tuple[Path, str]]:
    cands: list[tuple[Path, str]] = []
    if os.environ.get(env):
        cands.append((Path(os.environ[env]).expanduser(), f"${env}"))
    if saved().get(name):
        cands.append((Path(saved()[name]), "saved choice"))
    cands += [(Path(p).expanduser(), "standard folder") for p in standard]
    cands += [(p, "Spotlight") for p in _spotlight(BUNDLE_ID[name])]
    return cands


def _normalise_app(p: Path, exe_rel: str) -> Path | None:
    """Accept the .app, the folder holding it (KiCad installs as KiCad/KiCad.app), or the executable itself."""
    for cand in (p, p / (p.name + ".app"), *(p.glob("*.app") if p.is_dir() else [])):
        if (cand / exe_rel).exists():
            return cand
    if p.name in ("kicad-cli", "Blender") and p.exists():
        for up in p.parents:
            if up.suffix == ".app":
                return up
    return None


def _version_note(name: str, ver_text: str) -> tuple[bool, str, str]:
    """-> (ok, problem, warning) for a version string."""
    major = _major(ver_text)
    if major is None:
        return False, f"could not read the version ({ver_text[:60]!r})", ""
    if major < MIN_MAJOR[name]:
        return False, f"version {ver_text} is older than the required {MIN_MAJOR[name]}", ""
    warn = f"version {ver_text} is newer than the tested {TESTED_MAJOR[name]}.x: it may work, it is not verified" if major > TESTED_MAJOR[name] else ""
    return True, "", warn


def _find_kicad() -> Found:
    f, best = Found("kicad"), None
    for p, src in _app_candidates("kicad", "HW_KICAD_APP", ["/Applications/KiCad/KiCad.app", "~/Applications/KiCad/KiCad.app", "/Applications/KiCad.app"]):
        app = _normalise_app(p, "Contents/MacOS/kicad-cli")
        if not app:
            continue
        cli = app / "Contents/MacOS/kicad-cli"
        rc, out = run([cli, "version"])
        ok, problem, warn = _version_note("kicad", out) if rc == 0 else (False, f"kicad-cli would not run: {out[:80]}", "")
        pys = [app / "Contents/Frameworks/Python.framework/Versions/Current/bin/python3",
               *sorted((app / "Contents/Frameworks/Python.framework/Versions").glob("*/bin/python3"))]
        py = next((x for x in pys if x.exists()), None)
        share = app / "Contents/SharedSupport"
        if ok and not (py and (share / "symbols").is_dir() and (share / "footprints").is_dir()):
            ok, problem = False, "this KiCad install is incomplete (no bundled Python or libraries)"
        cand = Found("kicad", ok, app, out.splitlines()[0] if out else "", src, problem, warn,
                     {"cli": str(cli), "python": str(py or ""), "symbols": str(share / "symbols"), "footprints": str(share / "footprints")})
        if ok:
            return cand
        best = best or cand
    return best or Found("kicad", problem="KiCad was not found")


def _find_blender() -> Found:
    best = None
    for p, src in _app_candidates("blender", "HW_BLENDER_APP", ["/Applications/Blender.app", "~/Applications/Blender.app"]):
        app = _normalise_app(p, "Contents/MacOS/Blender")
        if not app:
            continue
        exe = app / "Contents/MacOS/Blender"
        rc, out = run([exe, "--version"], 40)
        ok, problem, warn = _version_note("blender", out) if rc == 0 else (False, f"Blender would not run: {out[:80]}", "")
        cand = Found("blender", ok, app, out.splitlines()[0].replace("Blender ", "") if out else "", src, problem, warn, {"exe": str(exe)})
        if ok:
            return cand
        best = best or cand
    return best or Found("blender", problem="Blender was not found")


def _java_candidates() -> list[tuple[Path, str]]:
    c: list[tuple[Path, str]] = []
    if os.environ.get("HW_JAVA"):
        c.append((Path(os.environ["HW_JAVA"]).expanduser(), "$HW_JAVA"))
    if saved().get("java"):
        c.append((Path(saved()["java"]), "saved choice"))
    c += [(p, "installed by hw setup") for p in sorted((CACHE_DIR / "jre").glob("**/bin/java"))]
    rc, home = run(["/usr/libexec/java_home", "-v", "25+"])
    if rc == 0 and home:
        c.append((Path(home.splitlines()[-1]) / "bin/java", "macOS java_home"))
    c += [(Path(p) / "bin/java", "Homebrew") for p in ("/opt/homebrew/opt/openjdk", "/opt/homebrew/opt/openjdk@25")]
    for d in os.environ.get("PATH", "").split(":"):
        if d and (Path(d) / "java").exists():
            c.append((Path(d) / "java", "PATH"))
    return c


def _find_java() -> Found:
    best = None
    for p, src in _java_candidates():
        p = p / "bin/java" if p.is_dir() else p
        if not p.exists():
            continue
        rc, out = run([p, "-version"])  # the /usr/bin/java stub exits non-zero when no Java is installed
        m = re.search(r'version "([\d._]+)', out)
        if rc != 0 or not m:
            continue
        ok, problem, warn = _version_note("java", m.group(1))
        cand = Found("java", ok, p, m.group(1), src, problem, warn)
        if ok:
            return cand
        best = best or cand
    return best or Found("java", problem="no usable Java was found")


def _find_freerouting() -> Found:
    cands = []
    if os.environ.get("FREEROUTING_JAR"):
        cands.append((Path(os.environ["FREEROUTING_JAR"]).expanduser(), "$FREEROUTING_JAR"))
    if saved().get("freerouting"):
        cands.append((Path(saved()["freerouting"]), "saved choice"))
    cands.append((CACHE_DIR / FREEROUTING["name"], "installed by hw setup"))
    for p, src in cands:
        if p.is_file():
            if p.stat().st_size < 1_000_000:  # truncated download
                return Found("freerouting", False, p, "", src, f"{p.name} looks truncated ({p.stat().st_size} bytes)")
            return Found("freerouting", True, p, FREEROUTING["version"], src)
    return Found("freerouting", problem="the Freerouting jar was not found")


_FINDERS = {"kicad": _find_kicad, "blender": _find_blender, "java": _find_java, "freerouting": _find_freerouting}
_cache: dict[str, Found] = {}


def refresh() -> None:
    _cache.clear()


def find(name: str) -> Found:
    if name not in _cache:
        try:
            _cache[name] = _FINDERS[name]()
        except Exception as e:  # detection must never crash the caller
            _cache[name] = Found(name, problem=f"detection failed: {type(e).__name__}: {e}")
    return _cache[name]


def find_all() -> dict[str, Found]:
    return {n: find(n) for n in _FINDERS}


def available(*names: str) -> bool:
    return all(find(n).ok for n in names)


def require(name: str) -> Found:
    f = find(name)
    if not f.ok:
        raise SetupError(f"{LABEL[name]}: {f.problem}.", f"Run `hw setup` (or set {_ENV[name]} to its location).", name)
    return f


_ENV = {"kicad": "HW_KICAD_APP", "blender": "HW_BLENDER_APP", "java": "HW_JAVA", "freerouting": "FREEROUTING_JAR"}


def kicad_cli() -> str:
    return require("kicad").extra["cli"]


def kicad_python() -> str:
    return require("kicad").extra["python"]


def kicad_symbols() -> Path:
    return Path(require("kicad").extra["symbols"])


def kicad_footprints() -> Path:
    return Path(require("kicad").extra["footprints"])


def blender() -> str:
    return require("blender").extra["exe"]


def java() -> str:
    return str(require("java").path)


def freerouting_jar() -> Path:
    return require("freerouting").path


def preflight(*names: str) -> None:
    """Check several tools at once so the user gets ONE message listing everything that is missing, before any work starts."""
    bad = [find(n) for n in names if not find(n).ok]
    if bad:
        what = "; ".join(f"{LABEL[f.name]}: {f.problem}" for f in bad)
        raise SetupError(f"Missing or unusable: {what}.", "Run `hw setup`: it finds, installs or locates them for you. `hw doctor` shows the details.", bad[0].name)
