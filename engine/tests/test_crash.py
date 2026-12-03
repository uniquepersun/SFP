import subprocess
import sys
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import pytest

from hwagent import cli, crash, tools


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setenv("HW_NO_POPUP", "1")  # never open a real window in tests
    return tmp_path


def boom():
    try:
        raise ValueError("bad thing at " + str(Path.home() / "projects" / "x.py"))
    except ValueError as e:
        return e


def test_redaction_removes_keys_user_home_and_other_emails(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_supersecretvalue12345")
    monkeypatch.setenv("SOME_PASSWORD", "hunter2hunter2")
    user = Path.home().name
    raw = (f"key gsk_supersecretvalue12345 pw hunter2hunter2 path {Path.home()}/a/b user {user} mail me@example.com "
           f"ok {crash.REPORT_EMAIL} Bearer abcdefghijklmnop1234 AIzaSyAAAAAAAAAAAAAAAAAAAAAAAAAAA")
    out = crash.redact(raw)
    for leak in ("gsk_supersecret", "hunter2", str(Path.home()), "me@example.com", "Bearer abcdef", "AIzaSyAAAA"):
        assert leak not in out
    assert "~/a/b" in out and crash.REPORT_EMAIL in out  # the maintainer address survives, paths are shortened


def test_report_never_contains_the_prompt_or_secrets(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-abcdefghijklmnop1234")
    e = boom()
    rep = crash.build_report(RuntimeError(f"failed with sk-abcdefghijklmnop1234 and {e}"), ["hw", "design", "MY PRIVATE PROMPT about a secret product"])
    assert "PRIVATE PROMPT" not in rep and "sk-abcdefghijklmnop1234" not in rep
    assert "command: sfp design" in rep and "hwagent" in rep and "macOS" in rep


def test_mailto_is_well_formed_and_truncated():
    url = crash.mailto_url("hwagent error: X", "A" * 9000)
    u = urlparse(url)
    assert u.scheme == "mailto" and u.path == crash.REPORT_EMAIL
    q = parse_qs(u.query)
    assert q["subject"] == ["hwagent error: X"] and len(unquote(url)) < 2200


def test_saved_report_is_private_and_a_readonly_cache_does_not_raise(tmp_path, monkeypatch):
    p = crash.save_report("hello")
    assert p.read_text() == "hello" and oct(p.stat().st_mode)[-3:] == "600"
    ro = tmp_path / "ro"
    ro.write_text("a file, so mkdir under it fails")
    monkeypatch.setattr(tools, "CACHE_DIR", ro)
    assert "could not save" in str(crash.save_report("x"))


def test_nothing_is_opened_unless_the_user_agrees(monkeypatch):
    opened = []
    monkeypatch.setattr(crash.subprocess, "run", lambda cmd, **kw: opened.append(cmd))
    monkeypatch.setattr(crash.ui, "dialog", lambda *a, **k: ("Don't send", ""))
    crash.handle_crash(boom(), ["hw", "design"])
    assert opened == []  # declining sends nothing and opens nothing
    monkeypatch.setattr(crash.ui, "gui_available", lambda: True)
    monkeypatch.setattr(crash.ui, "dialog", lambda *a, **k: ("Open email draft", ""))
    crash.handle_crash(boom(), ["hw", "design"])
    assert opened[0][0] == "open" and opened[0][1].startswith("mailto:" + crash.REPORT_EMAIL) and opened[1][:2] == ["open", "-R"]


def test_no_desktop_session_prints_where_the_report_is(capsys, monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False, raising=False)
    crash.handle_crash(boom(), ["hw", "design"])
    err = capsys.readouterr()
    assert "report was saved" in (err.out + err.err) and crash.REPORT_EMAIL in err.out


def test_the_crash_handler_itself_never_crashes(monkeypatch, capsys):
    monkeypatch.setattr(crash, "offer_to_send", lambda *a: (_ for _ in ()).throw(RuntimeError("popup exploded")))
    crash.handle_crash(boom(), ["hw"])
    assert "Report saved" in capsys.readouterr().err


def test_main_turns_setup_errors_and_crashes_into_messages(monkeypatch, capsys):
    def raises(exc):
        monkeypatch.setattr(cli, "app", lambda: (_ for _ in ()).throw(exc))
    raises(tools.SetupError("KiCad: was not found.", "Run `hw setup`.", "kicad"))
    with pytest.raises(SystemExit) as e:
        cli.main_entry()
    assert e.value.code == 3 and "Run `hw setup`" in capsys.readouterr().err
    raises(KeyboardInterrupt())
    with pytest.raises(SystemExit) as e:
        cli.main_entry()
    assert e.value.code == 130
    raises(RuntimeError("kaboom"))
    with pytest.raises(SystemExit) as e:
        cli.main_entry()
    assert e.value.code == 1 and "unexpected problem" in capsys.readouterr().err


@pytest.mark.skipif(sys.platform != "darwin", reason="the installer is a macOS script (BSD sed)")
def test_installer_shell_redactor_removes_keys_home_user_and_email(tmp_path):
    """Regression: BSD sed has no \\| alternation, which once let an API key through the installer's log."""
    root = Path(__file__).resolve().parents[2] / "install.sh"
    fns = tmp_path / "fns.sh"
    fns.write_text("".join(l for l in root.read_text().splitlines(True) if l.startswith("redact()")))
    secret = "x {h}/p as {u} gsk_abcdefghijklmnop1234 sk-proj-AAAAAAAAAAAAAAAAAAAA AIzaSyAAAAAAAAAAAAAAAAAAAAAAAAAAA nvapi-abcdefghijklmnop12 me@example.com".format(h=Path.home(), u=Path.home().name)
    out = subprocess.run(["/bin/bash", "-c", f". {fns}; redact"], input=secret, capture_output=True, text=True).stdout
    for leak in ("gsk_abc", "sk-proj", "AIzaSy", "nvapi-abc", "me@example.com", str(Path.home())):
        assert leak not in out, leak
