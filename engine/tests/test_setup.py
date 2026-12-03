import hashlib
import os
import stat
import sys
from pathlib import Path

import pytest

from hwagent import config, setup_cmd, tools
from hwagent.setup_cmd import Actions, StepFailed


class FakeUI:
    """Scripted answers. choose() entries are an int index or a substring of the option to pick; text/confirm/secret are values."""
    def __init__(self, *script):
        self.script, self.said = list(script), []

    def say(self, msg=""):
        self.said.append(str(msg))

    def _next(self):
        return self.script.pop(0)

    def choose(self, prompt, options, default=0):
        a = self._next()
        if isinstance(a, int):
            return a
        for i, o in enumerate(options):
            if a.lower() in o.lower():
                return i
        raise AssertionError(f"scripted answer {a!r} matches none of {options}")

    confirm = lambda self, prompt, default=True: self._next()
    text = lambda self, prompt, default="": self._next()
    secret = lambda self, prompt: self._next()

    @property
    def out(self):
        return "\n".join(self.said)


class FakeActions(Actions):
    """Records commands and downloads instead of doing them; `on_run` can pretend a tool got installed."""
    def __init__(self, ui, brew=None, on_run=None):
        super().__init__(ui, False)
        self._brew, self.cmds, self.downloads, self.on_run = brew, [], [], on_run
        self.pages = {}
        self.fail_download = False

    def brew(self):
        return self._brew

    def run(self, cmd, shell=False):
        self.cmds.append(cmd if isinstance(cmd, str) else [str(c) for c in cmd])
        if self.on_run:
            self.on_run(cmd)
        return 0

    def fetch_text(self, url, timeout=20):
        for k, v in self.pages.items():
            if url.startswith(k):
                return v
        raise StepFailed(f"could not reach {url}")

    def download(self, url, dest, sha256=None, size=None):
        self.downloads.append(url)
        if self.fail_download:
            raise StepFailed("the download failed 3 times (offline). Check your internet connection.")
        return dest


def fake_kicad(root: Path, version="10.0.4") -> Path:
    app = root / "KiCad" / "KiCad.app"
    for d in ("Contents/MacOS", "Contents/Frameworks/Python.framework/Versions/Current/bin", "Contents/SharedSupport/symbols", "Contents/SharedSupport/footprints"):
        (app / d).mkdir(parents=True)
    cli = app / "Contents/MacOS/kicad-cli"
    cli.write_text(f"#!/bin/sh\necho {version}\n")
    cli.chmod(cli.stat().st_mode | stat.S_IEXEC)
    (app / "Contents/Frameworks/Python.framework/Versions/Current/bin/python3").write_text("")
    return app


def fake_java(path: Path, version="25.0.5") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'#!/bin/sh\necho \'openjdk version "{version}" 2026-01-01\' >&2\n')
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return path


@pytest.fixture
def clean_mac(tmp_path, monkeypatch):
    """A Mac with none of the tools: no standard folders, no Spotlight, no java_home, an empty cache and config."""
    monkeypatch.setattr(tools, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(tools, "CONFIG_DIR", tmp_path / "config")
    monkeypatch.setattr(tools, "CONFIG_FILE", tmp_path / "config" / "tools.json")
    orig_app, orig_java = tools._app_candidates, tools._java_candidates
    monkeypatch.setattr(tools, "_app_candidates", lambda name, env, std: [c for c in orig_app(name, env, []) if c[1] != "Spotlight"])
    monkeypatch.setattr(tools, "_java_candidates", lambda: [c for c in orig_java() if c[1] in ("$HW_JAVA", "saved choice", "installed by hw setup")])
    for v in ("HW_KICAD_APP", "HW_BLENDER_APP", "HW_JAVA", "FREEROUTING_JAR"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("HW_NO_POPUP", "1")
    monkeypatch.setattr(sys.modules["platform"], "machine", lambda: "arm64")
    tools.refresh()
    yield tmp_path
    tools.refresh()


# ---------------------------------------------------------------- detection
def test_nothing_installed_is_reported_not_raised(clean_mac):
    found = tools.find_all()
    assert not any(f.ok for f in found.values()) and all(f.problem for f in found.values())
    with pytest.raises(tools.SetupError) as e:
        tools.kicad_cli()
    assert "hw setup" in e.value.fix and "KiCad" in e.value.what


def test_kicad_found_by_env_app_folder_or_executable(clean_mac, monkeypatch):
    app = fake_kicad(clean_mac / "somewhere else")
    for loc in (app, app.parent, app / "Contents/MacOS/kicad-cli"):
        monkeypatch.setenv("HW_KICAD_APP", str(loc))
        tools.refresh()
        f = tools.find("kicad")
        assert f.ok and f.path == app and f.version == "10.0.4" and f.source == "$HW_KICAD_APP", loc


def test_old_and_new_kicad_versions(clean_mac, monkeypatch):
    monkeypatch.setenv("HW_KICAD_APP", str(fake_kicad(clean_mac / "old", "9.0.2")))
    tools.refresh()
    f = tools.find("kicad")
    assert not f.ok and "older than the required 10" in f.problem
    monkeypatch.setenv("HW_KICAD_APP", str(fake_kicad(clean_mac / "new", "11.0.0")))
    tools.refresh()
    f = tools.find("kicad")
    assert f.ok and "not verified" in f.warning  # newer than tested: allowed, with a note


def test_incomplete_kicad_install_is_caught(clean_mac, monkeypatch):
    app = fake_kicad(clean_mac / "half")
    (app / "Contents/Frameworks/Python.framework/Versions/Current/bin/python3").unlink()
    monkeypatch.setenv("HW_KICAD_APP", str(app))
    tools.refresh()
    assert not tools.find("kicad").ok and "incomplete" in tools.find("kicad").problem


def test_java_version_rules_and_the_macos_stub(clean_mac, monkeypatch):
    monkeypatch.setenv("HW_JAVA", str(fake_java(clean_mac / "j21" / "bin" / "java", "21.0.1")))
    tools.refresh()
    assert not tools.find("java").ok and "older than the required 25" in tools.find("java").problem
    monkeypatch.setenv("HW_JAVA", str(fake_java(clean_mac / "j27" / "bin" / "java", "27.0.1")))
    tools.refresh()
    assert tools.find("java").ok
    stub = clean_mac / "stub" / "java"
    stub.parent.mkdir()
    stub.write_text("#!/bin/sh\necho 'Unable to locate a Java Runtime.' >&2\nexit 1\n")
    stub.chmod(0o755)
    monkeypatch.setenv("HW_JAVA", str(stub))
    tools.refresh()
    assert not tools.find("java").ok  # the stub that macOS ships is not treated as Java


def test_truncated_router_jar_is_rejected(clean_mac, monkeypatch):
    jar = clean_mac / "fr.jar"
    jar.write_bytes(b"x" * 1000)
    monkeypatch.setenv("FREEROUTING_JAR", str(jar))
    tools.refresh()
    assert not tools.find("freerouting").ok and "truncated" in tools.find("freerouting").problem


def test_a_remembered_location_survives_and_a_readonly_home_does_not_crash(clean_mac, monkeypatch):
    app = fake_kicad(clean_mac / "chosen")
    tools.remember("kicad", app)
    assert tools.find("kicad").ok and tools.find("kicad").source == "saved choice"
    blocker = clean_mac / "blocker"
    blocker.write_text("file")
    monkeypatch.setattr(tools, "CONFIG_DIR", blocker)
    monkeypatch.setattr(tools, "CONFIG_FILE", blocker / "tools.json")
    tools.remember("kicad", app)  # cannot write: must not raise


# ---------------------------------------------------------------- setup flows
def test_homebrew_present_installs_java_with_brew_and_downloads_the_router(clean_mac):
    ui = FakeUI("Install with Homebrew", "Download it", "Skip")
    act = FakeActions(ui, brew="/opt/homebrew/bin/brew", on_run=lambda cmd: fake_java(tools.CACHE_DIR / "jre" / "x" / "bin" / "java"))  # brew "installs" Java
    assert setup_cmd.install_tool("java", ui, act, {}) is True
    assert act.cmds[0] == ["/opt/homebrew/bin/brew", "install", "openjdk"]
    # the fake download writes no file, so the router is still unusable: the flow says so and lets the user skip
    assert setup_cmd.install_tool("freerouting", ui, act, {}) is False
    assert act.downloads == [tools.FREEROUTING["url"]] and "cannot use it yet" in ui.out


def test_brew_cask_uses_the_chosen_install_folder(clean_mac):
    ui = FakeUI("Install with Homebrew", "~/Applications", "skip")
    act = FakeActions(ui, brew="/opt/homebrew/bin/brew")
    setup_cmd.install_tool("kicad", ui, act, {})
    assert act.cmds[0][:4] == ["/opt/homebrew/bin/brew", "install", "--cask", "kicad"]
    assert act.cmds[0][4] == f"--appdir={Path.home() / 'Applications'}"
    ui2 = FakeUI("Install with Homebrew", 1, "skip")  # index 1 = /Applications (a substring would also match ~/Applications)
    act2 = FakeActions(ui2, brew="/opt/homebrew/bin/brew")
    setup_cmd.install_tool("blender", ui2, act2, {})
    assert act2.cmds[0] == ["/opt/homebrew/bin/brew", "install", "--cask", "blender"]  # default folder: no flag


def test_no_homebrew_offers_to_install_it_or_use_official_downloads(clean_mac):
    ui = FakeUI("Install Homebrew first", "Don't install Homebrew", "Download KiCad", "~/Applications", "skip")
    act = FakeActions(ui, brew=None)
    act.pages = {setup_cmd.KICAD_PAGE: 'x https://kicad-downloads.s3.cern.ch/osx/stable/kicad-unified-universal-10.0.8.dmg y'}
    mounted = []
    setup_cmd._mount_and_copy = lambda a, dmg, wanted, dest: mounted.append((dmg.name, wanted, dest))  # no real disk images in tests
    setup_cmd.install_tool("kicad", ui, act, {})
    assert act.cmds == [] or "install.sh" not in str(act.cmds)  # Homebrew was NOT installed: the user declined
    assert act.downloads == ["https://kicad-downloads.s3.cern.ch/osx/stable/kicad-unified-universal-10.0.8.dmg"]
    assert mounted == [("kicad-10.0.8.dmg", "KiCad", Path.home() / "Applications")]


def test_homebrew_can_be_installed_first(clean_mac):
    ui = FakeUI("Install Homebrew first", "Install Homebrew first (official", "skip")
    act = FakeActions(ui, brew=None)
    setup_cmd.install_tool("java", ui, act, {})
    assert any("Homebrew/install/HEAD/install.sh" in str(c) for c in act.cmds)


def test_a_tool_somewhere_else_can_be_located_and_is_remembered(clean_mac):
    app = fake_kicad(clean_mac / "My Apps")
    ui = FakeUI("I already have", f"{str(app).replace(' ', chr(92) + ' ')}")  # as pasted by dragging into a terminal
    assert setup_cmd.install_tool("kicad", ui, FakeActions(ui, brew=None), {}) is True
    assert tools.saved()["kicad"] == str(app) and tools.find("kicad").ok


def test_a_wrong_location_is_explained_and_the_flow_continues(clean_mac):
    bad = fake_kicad(clean_mac / "old", "9.0.0")
    ui = FakeUI("I already have", str(bad), "skip")
    assert setup_cmd.install_tool("kicad", ui, FakeActions(ui, brew=None), {}) is False
    assert "older than the required 10" in ui.out and "kicad" not in tools.saved()  # a rejected choice is not remembered


def test_a_failed_download_explains_and_never_crashes(clean_mac):
    ui = FakeUI("Download it", "Skip")
    act = FakeActions(ui)
    act.fail_download = True
    assert setup_cmd.install_tool("freerouting", ui, act, {}) is False
    assert "Problem: the download failed 3 times" in ui.out and "internet" in ui.out


def test_run_setup_returns_nonzero_when_things_are_skipped(clean_mac):
    ui = FakeUI("Skip", "Skip", "Skip", "Skip", False)  # java, router, kicad, blender, no key help
    assert setup_cmd.run_setup(ui, FakeActions(ui)) == 1
    assert "still missing" in ui.out


def test_intel_mac_is_warned_not_silently_accepted(clean_mac, monkeypatch):
    monkeypatch.setattr(sys.modules["platform"], "machine", lambda: "x86_64")
    ui = FakeUI(False)
    assert setup_cmd.run_setup(ui, FakeActions(ui)) == 1


def test_dry_run_touches_nothing(clean_mac, monkeypatch):
    real_run = setup_cmd.subprocess.run
    read_only = ("mdfind", "java", "kicad-cli", "Blender", "java_home")  # detection only reads versions

    def guarded(cmd, *a, **k):
        if Path(str(cmd[0] if isinstance(cmd, list) else cmd)).name not in read_only:
            pytest.fail(f"a command ran during a dry run: {cmd}")
        return real_run(cmd, *a, **k)
    monkeypatch.setattr(setup_cmd.subprocess, "run", guarded)
    monkeypatch.setattr(setup_cmd.urllib.request, "urlopen", lambda *a, **k: pytest.fail("the network was used"))
    monkeypatch.setattr(setup_cmd.webbrowser, "open", lambda *a: pytest.fail("a browser was opened"))
    ui = FakeUI("Install with Homebrew", "Download it", "Install with Homebrew", 0, "Install with Homebrew", 0, False)
    act = Actions(ui, dry_run=True)
    act.brew = lambda: "/opt/homebrew/bin/brew"
    setup_cmd.run_setup(ui, act)
    assert not (tools.CACHE_DIR).exists() and not tools.CONFIG_FILE.exists() and "$ /opt/homebrew/bin/brew install openjdk" in ui.out


# ---------------------------------------------------------------- downloads
def test_checksum_mismatch_is_refused(tmp_path, monkeypatch):
    src = tmp_path / "payload.bin"
    src.write_bytes(b"hello world" * 100)
    act = Actions(FakeUI())
    with pytest.raises(StepFailed, match="does not match its published checksum"):
        act.download(src.as_uri(), tmp_path / "out" / "f.bin", sha256="0" * 64)
    assert not (tmp_path / "out" / "f.bin").exists() and not list((tmp_path / "out").glob("*.part"))
    good = hashlib.sha256(src.read_bytes()).hexdigest()
    assert act.download(src.as_uri(), tmp_path / "out" / "f.bin", sha256=good, size=1100).read_bytes() == src.read_bytes()


def test_truncated_download_is_refused(tmp_path):
    src = tmp_path / "p.bin"
    src.write_bytes(b"x" * 10)
    with pytest.raises(StepFailed, match="expected 99"):
        Actions(FakeUI()).download(src.as_uri(), tmp_path / "o.bin", size=99)


def test_pinned_router_checksum_matches_the_jar_we_tested():
    jar = Path.home() / ".cache/hwagent" / tools.FREEROUTING["name"]
    if not jar.exists():
        pytest.skip("jar not present")
    assert hashlib.sha256(jar.read_bytes()).hexdigest() == tools.FREEROUTING["sha256"]


# ---------------------------------------------------------------- API keys
def test_key_is_saved_privately_never_printed_and_tested(clean_mac, monkeypatch, capsys):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("HW_MODEL", raising=False)
    from hwagent import llm
    monkeypatch.setattr(llm, "complete", lambda *a, **k: type("R", (), {"choices": [type("C", (), {"message": type("M", (), {"content": "OK"})()})()]})())
    ui = FakeUI("Groq", False, "gsk_thisisafakekey1234567890")
    assert setup_cmd.setup_keys(ui, FakeActions(ui)) is True
    env = tools.CONFIG_DIR / ".env"
    text = env.read_text()
    assert "GROQ_API_KEY=gsk_thisisafakekey1234567890" in text and "HW_MODEL=groq/llama" in text and "HW_CALL_DELAY=3" in text
    assert oct(env.stat().st_mode)[-3:] == "600"
    assert "gsk_thisisafake" not in ui.out + capsys.readouterr().out
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert config.load_env([env]) == [env] and os.environ["GROQ_API_KEY"].startswith("gsk_")  # the loader reads what setup wrote


def test_existing_env_lines_are_updated_not_duplicated(clean_mac):
    p = setup_cmd.write_env("GROQ_API_KEY", "old-key-123456", "groq/x")
    setup_cmd.write_env("GROQ_API_KEY", "new-key-654321", "groq/x")
    lines = p.read_text().splitlines()
    assert sum(l.startswith("GROQ_API_KEY=") for l in lines) == 1 and "GROQ_API_KEY=new-key-654321" in lines


def test_a_failing_key_is_explained_without_leaking_it(clean_mac, monkeypatch):
    from hwagent import llm
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(llm, "complete", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("401 invalid key gsk_leakleakleakleak123456")))
    ui = FakeUI("Gemini", False, "AIzaSyFAKEFAKEFAKEFAKEFAKEFAKE12345", False)
    assert setup_cmd.setup_keys(ui, FakeActions(ui)) is False
    assert "test failed" in ui.out and "gsk_leakleak" not in ui.out and "typo" in ui.out


def test_skipping_keys_explains_the_rule_based_mode(clean_mac):
    ui = FakeUI(len(setup_cmd.PROVIDERS))
    assert setup_cmd.setup_keys(ui, FakeActions(ui)) is False
    assert ".env.example" in ui.out


def test_preflight_reports_everything_missing_in_one_message(clean_mac):
    with pytest.raises(tools.SetupError) as e:
        tools.preflight("kicad", "java", "freerouting", "blender")
    m = e.value.what
    assert all(w in m for w in ("KiCad", "Java", "Freerouting", "Blender")) and "hw setup" in e.value.fix
    tools.preflight()  # nothing required: fine


def test_commands_check_their_tools_before_doing_work(clean_mac, tmp_path):
    from typer.testing import CliRunner
    from hwagent import cli
    r = CliRunner().invoke(cli.app, ["design", "an esp32 sensor", "--out", str(tmp_path / "o")])
    assert isinstance(r.exception, tools.SetupError) and "Missing or unusable" in str(r.exception)
    assert not (tmp_path / "o").exists()  # nothing was created before the check
