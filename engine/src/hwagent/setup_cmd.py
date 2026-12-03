"""`hw setup`: find what is installed, then fix what is missing. Order: detect -> Homebrew (if present) -> official download, with a
choice of install folder and an "it is somewhere else" option. Every step reports problems in plain words and lets the user retry,
pick another method or skip; nothing here is allowed to crash the run. API-key help lives here too."""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import webbrowser
from pathlib import Path

from . import config, tools
from .ui import UI

UA = {"User-Agent": "hwagent-setup (+https://github.com/)"}
BREW_PATHS = ["/opt/homebrew/bin/brew", "/usr/local/bin/brew"]
HOMEBREW_INSTALL = 'curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh | /bin/bash'
KICAD_PAGE = "https://www.kicad.org/download/macos/"
BLENDER_INDEX = "https://download.blender.org/release/"
ADOPTIUM_JRE = "https://api.adoptium.net/v3/binary/latest/25/ga/mac/aarch64/jre/hotspot/normal/eclipse"
PROVIDERS = {  # key -> (label, env var, sign-up page, example model). Free tiers and model names change: check the provider.
    "groq": ("Groq", "GROQ_API_KEY", "https://console.groq.com/keys", "groq/llama-3.3-70b-versatile"),
    "gemini": ("Google AI Studio (Gemini)", "GEMINI_API_KEY", "https://aistudio.google.com/app/apikey", "gemini/gemini-2.5-flash"),
    "openrouter": ("OpenRouter (free models)", "OPENROUTER_API_KEY", "https://openrouter.ai/keys", "openrouter/meta-llama/llama-3.3-70b-instruct:free"),
    "nvidia": ("NVIDIA NIM", "NVIDIA_NIM_API_KEY", "https://build.nvidia.com/", "nvidia_nim/nvidia/nemotron-3.5-super-vl-120b-a12b"),
}


class StepFailed(Exception):
    """A setup step failed in an explainable way. `message` is shown to the user as is."""


class Actions:
    """Everything that touches the outside world. Tests replace this; --dry-run only prints."""

    def __init__(self, ui: UI, dry_run: bool = False):
        self.ui, self.dry_run = ui, dry_run

    def brew(self) -> str | None:
        return shutil.which("brew") or next((p for p in BREW_PATHS if Path(p).exists()), None)

    def run(self, cmd: str | list, shell: bool = False) -> int:
        self.ui.say("  $ " + (cmd if isinstance(cmd, str) else " ".join(str(c) for c in cmd)))
        if self.dry_run:
            return 0
        try:
            return subprocess.run(cmd, shell=shell).returncode  # output and prompts (e.g. sudo) go straight to the terminal
        except OSError as e:
            raise StepFailed(f"could not start the command: {e}")

    def fetch_text(self, url: str, timeout: int = 20) -> str:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            raise StepFailed(f"could not reach {url} ({type(e).__name__}). Check your internet connection and try again.")

    def download(self, url: str, dest: Path, sha256: str | None = None, size: int | None = None) -> Path:
        self.ui.say(f"  downloading {url}")
        if self.dry_run:
            return dest
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_suffix(dest.suffix + ".part")
        last = ""
        for attempt in range(3):
            try:
                h, got, t0 = hashlib.sha256(), 0, time.time()
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r, open(part, "wb") as f:
                    while chunk := r.read(1 << 20):
                        f.write(chunk)
                        h.update(chunk)
                        got += len(chunk)
                        if time.time() - t0 > 2:
                            print(f"\r  {got / 1e6:.0f} MB", end="", flush=True)
                print()
                if size and got != size:
                    raise StepFailed(f"the download is {got} bytes, expected {size}")
                if sha256 and h.hexdigest() != sha256:
                    part.unlink(missing_ok=True)
                    raise StepFailed("the downloaded file does not match its published checksum: it was NOT used")
                part.replace(dest)
                return dest
            except StepFailed:
                raise
            except Exception as e:
                last = f"{type(e).__name__}: {e}"
                time.sleep(2 * (attempt + 1))
        raise StepFailed(f"the download failed 3 times ({last}). Check your internet connection.")

    def open_url(self, url: str) -> None:
        self.ui.say(f"  opening {url}")
        if not self.dry_run:
            try:
                webbrowser.open(url)
            except Exception:
                pass


# ------------------------------------------------------------------ steps
def _choose_dir(ui: UI, what: str) -> Path:
    i = ui.choose(f"Where should {what} be installed?", ["~/Applications  (no admin password needed)", "/Applications  (may ask for your admin password)", "Another folder..."])
    if i == 0:
        return Path.home() / "Applications"
    if i == 1:
        return Path("/Applications")
    return Path(ui.text("Folder (it will be created if needed)").replace("\\ ", " ").strip("'\" ")).expanduser()


def _locate_existing(ui: UI, name: str) -> bool:
    """The user says it is somewhere else: take a path (drag the app into the terminal), check it, remember it."""
    ui.say(f"Tell me where {tools.LABEL[name]} is. You can drag it from Finder into this window and press Enter.")
    raw = ui.text("Location").replace("\\ ", " ").strip("'\" ")
    if not raw:
        return False
    p = Path(raw).expanduser()
    if not p.exists():
        ui.say(f"  That path does not exist: {p}")
        return False
    tools.remember(name, p)
    f = tools.find(name)
    if f.ok:
        ui.say(f"  OK: {tools.LABEL[name]} {f.version} at {f.path}. Remembered for next time.")
        return True
    ui.say(f"  That location did not work: {f.problem}")
    tools.CONFIG_FILE.exists() and _forget(name)
    return False


def _forget(name: str) -> None:
    data = tools.saved()
    data.pop(name, None)
    try:
        tools.CONFIG_FILE.write_text(__import__("json").dumps(data, indent=1))
    except OSError:
        pass
    tools.refresh()


def _mount_and_copy(act: Actions, dmg: Path, wanted: str, dest_dir: Path) -> Path:
    """Mount a disk image, copy `wanted` (a .app or a folder) into dest_dir, unmount."""
    if act.dry_run:
        act.ui.say(f"  (dry run) would mount {dmg.name} and copy {wanted} to {dest_dir}")
        return dest_dir / wanted
    mnt = Path(tempfile.mkdtemp(prefix="hwagent-dmg-"))
    try:
        if act.run(["hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", str(mnt), str(dmg)]) != 0:
            raise StepFailed("macOS could not open the downloaded disk image. The download may be damaged: try again.")
        src = mnt / wanted
        if not src.exists():
            hit = next(mnt.glob(f"**/{wanted}"), None)
            if not hit:
                raise StepFailed(f"{wanted} was not found inside the disk image (the layout may have changed).")
            src = hit
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / src.name
        if dest.exists():
            raise StepFailed(f"{dest} already exists. Move or delete it, or choose another folder.")
        if act.run(["ditto", str(src), str(dest)]) != 0:
            raise StepFailed(f"copying to {dest_dir} failed. If it is /Applications you may need an admin account: choose ~/Applications instead.")
        return dest
    finally:
        act.run(["hdiutil", "detach", "-quiet", str(mnt)])
        shutil.rmtree(mnt, ignore_errors=True)


def _latest(pattern: str, text: str, major: int) -> str | None:
    vs = sorted({m for m in re.findall(pattern, text)}, key=lambda v: [int(x) for x in v.split(".")])
    vs = [v for v in vs if int(v.split(".")[0]) == major]
    return vs[-1] if vs else None


def install_freerouting(act: Actions) -> None:
    fr = tools.FREEROUTING
    act.download(fr["url"], tools.CACHE_DIR / fr["name"], sha256=fr["sha256"], size=fr["size"])


def install_java_official(act: Actions) -> None:
    tmp = act.download(ADOPTIUM_JRE, tools.CACHE_DIR / "downloads" / "temurin25-jre.tar.gz")
    if act.dry_run:
        return
    target = tools.CACHE_DIR / "jre"
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    try:
        with tarfile.open(tmp) as t:
            t.extractall(target, filter="data")  # blocks path tricks in the archive
    except (tarfile.TarError, OSError) as e:
        raise StepFailed(f"could not unpack Java ({e}). Delete {tmp} and try again.")
    tmp.unlink(missing_ok=True)


def install_kicad_official(act: Actions, dest_dir: Path) -> None:
    page = act.fetch_text(KICAD_PAGE)
    v = _latest(r"kicad-unified-universal-(\d+\.\d+\.\d+)\.dmg", page, tools.MIN_MAJOR["kicad"])
    if not v:
        act.open_url(KICAD_PAGE)
        raise StepFailed("I could not find a KiCad 10 download on the official page. I opened the page: install KiCad 10 from there, then run `hw setup` again.")
    url = f"https://kicad-downloads.s3.cern.ch/osx/stable/kicad-unified-universal-{v}.dmg"
    act.ui.say("  (KiCad publishes no checksum on its page: the file comes from the official download host over HTTPS.)")
    dmg = act.download(url, tools.CACHE_DIR / "downloads" / f"kicad-{v}.dmg")
    _mount_and_copy(act, dmg, "KiCad", dest_dir)
    if not act.dry_run:
        dmg.unlink(missing_ok=True)


def install_blender_official(act: Actions, dest_dir: Path) -> None:
    idx = act.fetch_text(BLENDER_INDEX)
    minor = sorted({int(m) for m in re.findall(rf"Blender{tools.MIN_MAJOR['blender']}\.(\d+)/", idx)})
    if not minor:
        raise StepFailed("I could not find a Blender 5 release on download.blender.org.")
    folder = f"{BLENDER_INDEX}Blender{tools.MIN_MAJOR['blender']}.{minor[-1]}/"
    listing = act.fetch_text(folder)
    v = _latest(r"blender-(\d+\.\d+\.\d+)-macos-arm64\.dmg", listing, tools.MIN_MAJOR["blender"])
    if not v:
        raise StepFailed("I could not find the Apple Silicon Blender download.")
    name = f"blender-{v}-macos-arm64.dmg"
    sums = act.fetch_text(f"{folder}blender-{v}.sha256")
    digest = next((l.split()[0] for l in sums.splitlines() if name in l), None)
    dmg = act.download(folder + name, tools.CACHE_DIR / "downloads" / name, sha256=digest)
    _mount_and_copy(act, dmg, "Blender.app", dest_dir)
    if not act.dry_run:
        dmg.unlink(missing_ok=True)


def ensure_brew(ui: UI, act: Actions) -> str | None:
    """Homebrew if present; otherwise offer to install it. Returns the brew path or None (user prefers official downloads)."""
    b = act.brew()
    if b:
        return b
    ui.say("\nHomebrew (a package manager that can install these tools) is not installed.")
    i = ui.choose("What would you like to do?", ["Install Homebrew first (official installer; it explains itself and may ask for your admin password)",
                                                   "Don't install Homebrew: download the tools from their official websites"])
    if i == 1:
        return None
    if act.run(HOMEBREW_INSTALL, shell=True) != 0 and not act.dry_run:
        ui.say("  Homebrew's installer did not finish. Continuing with official downloads instead.")
        return None
    return act.brew() or ("/opt/homebrew/bin/brew" if act.dry_run else None)


def _brew_install(act: Actions, brew: str, kind: str, token: str, appdir: Path | None = None) -> None:
    cmd = [brew, "install"] + (["--cask"] if kind == "cask" else []) + [token] + ([f"--appdir={appdir}"] if appdir else [])
    if act.run(cmd) != 0:
        raise StepFailed(f"`brew install {token}` failed. Read the lines above for the reason (often: a Homebrew update is needed, "
                         f"or a password was refused). You can pick another method.")


def install_tool(name: str, ui: UI, act: Actions, state: dict) -> bool:
    """Offer the ways to get one tool; loop until it works or the user skips. Returns True if it is usable afterwards."""
    label = tools.LABEL[name]
    while True:
        f = tools.find(name)
        if f.ok:
            return True
        brew = state.get("brew") if "brew" in state else None
        options, actions = [], []
        if name == "freerouting":
            options = ["Download it (66 MB, checksum verified)", "I already have it: choose its location", "Skip"]
            actions = ["download", "locate", "skip"]
        else:
            if act.brew() or brew:
                options.append({"java": "Install with Homebrew (brew install openjdk)", "kicad": "Install with Homebrew (brew install --cask kicad)",
                                "blender": "Install with Homebrew (brew install --cask blender)"}[name])
                actions.append("brew")
            else:
                options.append("Install Homebrew first, then use it (recommended on most Macs)")
                actions.append("get_brew")
            options += [{"java": "Download Java 25 from Adoptium (official; no admin password)", "kicad": "Download KiCad 10 from kicad.org (official)",
                         "blender": "Download Blender 5 from blender.org (official)"}[name], f"I already have {label}: choose its location", "Skip"]
            actions += ["official", "locate", "skip"]
        ui.say(f"\n{label} is needed: {f.problem}.")
        a = actions[ui.choose("How do you want to get it?", options)]
        try:
            if a == "skip":
                state.setdefault("skipped", []).append(name)
                return False
            if a == "locate":
                if _locate_existing(ui, name):
                    return True
                continue
            if a == "download":
                install_freerouting(act)
            elif a == "get_brew":
                state["brew"] = ensure_brew(ui, act)
                continue
            elif a == "brew":
                brew = act.brew() or state.get("brew")
                appdir = None
                if name in ("kicad", "blender"):
                    d = _choose_dir(ui, label)
                    appdir = None if d == Path("/Applications") else d
                    if appdir:
                        appdir.mkdir(parents=True, exist_ok=True) if not act.dry_run else None
                _brew_install(act, brew, "formula" if name == "java" else "cask", {"java": "openjdk", "kicad": "kicad", "blender": "blender"}[name], appdir)
                if appdir and not act.dry_run:
                    tools.remember(name, next(iter(appdir.glob("KiCad*")), appdir) if name == "kicad" else appdir / "Blender.app")
            elif a == "official":
                if name == "java":
                    install_java_official(act)
                else:
                    d = _choose_dir(ui, label)
                    (install_kicad_official if name == "kicad" else install_blender_official)(act, d)
                    if not act.dry_run:
                        tools.remember(name, d / ("KiCad" if name == "kicad" else "Blender.app"))
        except StepFailed as e:
            ui.say(f"\n  Problem: {e}")
            continue
        except PermissionError as e:
            ui.say(f"\n  Problem: no permission to write there ({e.filename}). Choose ~/Applications, which needs no admin password.")
            continue
        if act.dry_run:
            ui.say(f"  (dry run) {label} would be installed here.")
            return False
        tools.refresh()
        if tools.find(name).ok:
            ui.say(f"  {label} is ready: {tools.find(name).version}")
            return True
        ui.say(f"  It installed, but I cannot use it yet: {tools.find(name).problem}.")


# ------------------------------------------------------------------ API keys
KEYS_HELP = """
A language model lets the agent understand your idea much better. Without one it still works, using simple keyword rules.
You do NOT need to pay: these providers have free tiers (limits and free model names change, so check their page):"""


def env_path() -> Path:
    return tools.CONFIG_DIR / ".env"


def write_env(var: str, value: str, model: str | None = None, delay: str = "3") -> Path:
    """Add or update KEY=value in the private .env (mode 600). The value is never printed or logged."""
    p = env_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    lines = p.read_text().splitlines() if p.exists() else ["# hwagent keys: private to you. Never share or commit this file."]
    updates = {var: value, **({"HW_MODEL": model} if model else {}), "HW_CALL_DELAY": delay}
    out, seen = [], set()
    for l in lines:
        k = l.split("=", 1)[0].strip().removeprefix("export ").strip()
        if k in updates:
            out.append(f"{k}={updates[k]}")
            seen.add(k)
        else:
            out.append(l)
    out += [f"{k}={v}" for k, v in updates.items() if k not in seen]
    p.write_text("\n".join(out) + "\n")
    p.chmod(0o600)
    return p


def setup_keys(ui: UI, act: Actions) -> bool:
    """Walk the user through adding a key. Returns True if a key was saved and works."""
    ui.say(KEYS_HELP)
    for k, (label, var, url, model) in PROVIDERS.items():
        ui.say(f"  - {label}: get a key at {url}")
    opts = [p[0] for p in PROVIDERS.values()] + ["Skip for now (SFP needs a key to run: `sfp setup --keys` adds one later)"]
    i = ui.choose("\nWhich provider do you want to set up?", opts, default=len(opts) - 1)
    if i == len(PROVIDERS):
        ui.say("Skipped. You can run `hw setup --keys` any time. The file .env.example in the project lists every variable.")
        return False
    label, var, url, model = list(PROVIDERS.values())[i]
    if ui.confirm(f"Open {url} in your browser to create a free key?", True):
        act.open_url(url)
    while True:
        key = ui.secret(f"Paste your {label} API key (it is hidden, saved only on this Mac, and never printed):")
        if not key:
            ui.say("No key entered: skipped.")
            return False
        if act.dry_run:
            ui.say(f"  (dry run) would save {var} to {env_path()} (permissions 600)")
            return True
        path = write_env(var, key, model)
        os.environ[var] = key  # also for the check below
        os.environ.setdefault("HW_MODEL", model)
        ui.say(f"  Saved to {path} (readable only by you). Testing it...")
        try:
            from . import llm
            r = llm.complete("intent", [{"role": "user", "content": "Reply with the single word OK."}], max_tokens=8)
            ui.say(f"  It works: the model answered {r.choices[0].message.content.strip()[:20]!r}.")
            return True
        except Exception as e:
            ui.say(f"  The key was saved but the test failed ({type(e).__name__}). Common reasons: a typo in the key, the free quota "
                   f"is used up, or no internet. The error was: {config_safe(str(e))[:200]}")
            if not ui.confirm("Try pasting the key again?", True):
                return False


def config_safe(text: str) -> str:
    from .crash import redact
    return redact(text)


# ------------------------------------------------------------------ main flow
def run_setup(ui: UI, act: Actions, keys_only: bool = False) -> int:
    """Returns 0 if everything needed is ready, 1 if something was skipped or failed."""
    ui.say("SFP: setup\n")
    if sys.platform != "darwin":
        ui.say("This setup is for macOS. On other systems install KiCad 10, Blender 5, Java 25 and the Freerouting jar yourself, then run `hw doctor`.")
        return 1
    import platform
    if platform.machine() != "arm64" and not ui.confirm("This Mac is not Apple Silicon. The project is only tested on Apple Silicon (Intel may work but is untested). Continue?", False):
        return 1
    state: dict = {}
    if not keys_only:
        report = tools.find_all()
        ui.say("What I found on this Mac:")
        for n, f in report.items():
            ui.say(f"  {'OK  ' if f.ok else 'MISSING'} {tools.LABEL[n]:20} {f.version or '':14} {f.path or f.problem}")
        for n in ("java", "freerouting", "kicad", "blender"):
            if not report[n].ok:
                install_tool(n, ui, act, state)
    ok_tools = all(tools.find(n).ok for n in tools.LABEL) if not act.dry_run else True
    if not config.keys_present() or not any(config.keys_present().values()):
        if ui.confirm("\nDo you want help adding a language-model API key now?", True):
            setup_keys(ui, act)
    ui.say("\nFinal check:")
    for n, f in tools.find_all().items():
        ui.say(f"  {'OK  ' if f.ok else 'NOT READY'} {tools.LABEL[n]:20} {f.version or f.problem}")
    done = ok_tools and all(tools.find(n).ok for n in tools.LABEL)
    ui.say("\nAll set. Run  sfp  to open the app, or  sfp design  in the terminal." if done else
           "\nSome tools are still missing (skipped or failed). `hw design` will tell you exactly which. Run `hw setup` again any time.")
    return 0 if done else 1
