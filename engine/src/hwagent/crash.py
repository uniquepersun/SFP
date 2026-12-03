"""Never crash silently. Explain what went wrong, save a REDACTED report, and offer (with explicit consent, in a popup) to open an
email draft to the maintainer. Nothing is ever sent automatically: the user reads the draft and presses send in their own mail app."""
import os
import platform
import re
import subprocess
import sys
import traceback
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from . import __version__, tools, ui

REPORT_EMAIL = "takencashew@gmail.com"  # maintainer address chosen by the project owner
MAILTO_BODY_LIMIT = 1500  # mail clients cut long mailto links; the full report is saved and attached by the user
_SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL", re.I)
_SECRET_TEXT = re.compile(r"(sk-[A-Za-z0-9_\-]{12,}|gsk_[A-Za-z0-9]{12,}|AIza[0-9A-Za-z_\-]{20,}|nvapi-[A-Za-z0-9_\-]{12,}|Bearer\s+[A-Za-z0-9._\-]{12,}|-----BEGIN [A-Z ]*PRIVATE KEY)")
_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")


def redact(text: str) -> str:
    """Remove what must not leave this machine: API keys, secret env values, the user name, the home path, other emails."""
    for k, v in os.environ.items():
        if _SECRET_NAME.search(k) and len(v) >= 8:
            text = text.replace(v, "<redacted>")
    text = _SECRET_TEXT.sub("<redacted>", text)
    home, user = str(Path.home()), Path.home().name
    text = text.replace(home, "~")
    if len(user) >= 3:
        text = re.sub(rf"\b{re.escape(user)}\b", "<user>", text)
    return _EMAIL.sub(lambda m: m.group(0) if m.group(0) == REPORT_EMAIL else "<email>", text)


def system_info() -> str:
    lines = [f"hwagent {__version__}", f"macOS {platform.mac_ver()[0] or platform.platform()} {platform.machine()}", f"python {sys.version.split()[0]}"]
    for name, f in tools.find_all().items():
        lines.append(f"{tools.LABEL[name]}: {'ok' if f.ok else 'PROBLEM: ' + f.problem} {f.version} [{f.source}]")
    return "\n".join(lines)


def build_report(exc: BaseException, argv: list[str]) -> str:
    """The report text. The command's arguments are NOT included (a prompt may be private): only the command name."""
    tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    cmd = argv[1] if len(argv) > 1 else "(none)"
    text = (f"hwagent error report {datetime.now():%Y-%m-%d %H:%M}\ncommand: sfp {cmd}  (arguments omitted for privacy)\n\n"
            f"{system_info()}\n\n{type(exc).__name__}: {exc}\n\n{tb}")
    return redact(text)


def save_report(text: str) -> Path:
    d = tools.CACHE_DIR / "reports"
    try:
        d.mkdir(parents=True, exist_ok=True)
        p = d / f"report-{datetime.now():%Y%m%d-%H%M%S}.txt"
        p.write_text(text)
        p.chmod(0o600)
        return p
    except OSError:  # a read-only cache must not turn one failure into two
        return Path("(could not save the report)")


def mailto_url(subject: str, report: str) -> str:
    body = "Hi, hwagent hit a problem. Details below (redacted automatically). Please attach the saved report file if you can.\n\n" + report
    return f"mailto:{REPORT_EMAIL}?subject={quote(subject)}&body={quote(body[:MAILTO_BODY_LIMIT])}"


def offer_to_send(report_path: Path, report: str, subject: str) -> bool:
    """Popup asking for consent. True only if the user chose to open the email draft (which they still have to send)."""
    msg = (f"Something unexpected went wrong. A report was saved on this Mac:\n{report_path}\n\n"
           "It contains the error, versions of your tools and your macOS version. API keys, your name and your prompt are removed.\n\n"
           f"Do you want to open an email draft to {REPORT_EMAIL}? Nothing is sent until you press Send in your mail app.")
    button, _ = ui.dialog(msg, ["Don't send", "Open email draft"], default="Open email draft", icon="caution")
    if button is None and not ui.gui_available():  # no desktop session: ask in the terminal instead
        if sys.stdin.isatty():
            print(f"\nA redacted report was saved: {report_path}")
            return input(f"Open an email draft to {REPORT_EMAIL}? Nothing is sent until you press Send. [y/N]: ").strip().lower().startswith("y")
        print(f"A redacted report was saved: {report_path}\nYou can email it to {REPORT_EMAIL} if you want help.")
        return False
    return button == "Open email draft"


def open_draft(report_path: Path, report: str, subject: str) -> None:
    for cmd in (["open", mailto_url(subject, report)], ["open", "-R", str(report_path)]):  # draft, then show the file to attach
        try:
            subprocess.run(cmd, timeout=15)
        except (OSError, subprocess.TimeoutExpired):
            pass


def handle_crash(exc: BaseException, argv: list[str]) -> None:
    print(f"\nSorry: SFP hit an unexpected problem ({type(exc).__name__}: {redact(str(exc))[:300]}).", file=sys.stderr)
    print("Nothing was damaged: output files already written are still on disk.", file=sys.stderr)
    report = build_report(exc, argv)
    path = save_report(report)
    try:
        if offer_to_send(path, report, f"hwagent error: {type(exc).__name__}"):
            open_draft(path, report, f"hwagent error: {type(exc).__name__}")
    except Exception:  # the crash handler itself must never crash
        print(f"Report saved at {path}", file=sys.stderr)


def handle_setup_error(e: "tools.SetupError") -> None:
    print(f"\nCannot continue: {e.what}", file=sys.stderr)
    print(f"What to do: {e.fix}", file=sys.stderr)
