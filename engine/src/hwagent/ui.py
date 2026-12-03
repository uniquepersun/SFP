"""Small interaction layer: terminal prompts plus native macOS popups (AppleScript). Popups are used where a window helps
(pasting an API key, an error report); everything has a terminal fallback so it also works over SSH or in CI."""
import getpass
import os
import subprocess
import sys


def gui_available() -> bool:
    """Native popups need a logged-in desktop session and osascript; not over SSH, not in CI, not when disabled."""
    return (sys.platform == "darwin" and not os.environ.get("HW_NO_POPUP") and not os.environ.get("CI")
            and not os.environ.get("SSH_CONNECTION") and sys.stdin.isatty())


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


def dialog(message: str, buttons: list[str], title: str = "Idea-to-Hardware Agent", default: str | None = None,
           icon: str = "note", answer: str | None = None, hidden: bool = False) -> tuple[str | None, str]:
    """Show a native dialog. -> (button pressed or None if cancelled/unavailable, text entered)."""
    if not gui_available():
        return None, ""
    script = f'display dialog "{_esc(message)}" with title "{_esc(title)}" buttons {{{", ".join(chr(34) + _esc(b) + chr(34) for b in buttons)}}}'
    if default:
        script += f' default button "{_esc(default)}"'
    if answer is not None:
        script += f' default answer "{_esc(answer)}"' + (" with hidden answer" if hidden else "")
    script += f" with icon {icon}"
    try:
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.TimeoutExpired):
        return None, ""
    if r.returncode != 0:  # the user pressed Cancel / Escape (AppleScript error -128)
        return None, ""
    out = r.stdout.strip()
    button = out.split("button returned:")[1].split(", text returned:")[0] if "button returned:" in out else None
    text = out.split("text returned:")[1] if "text returned:" in out else ""
    return button, text


def _input(prompt: str) -> str:
    """input() that treats end-of-input (no keyboard, piped, CI) as 'accept the default' instead of crashing."""
    try:
        return input(prompt)
    except EOFError:
        print()
        return ""


class UI:
    """Terminal interaction. Subclassed by tests with scripted answers."""

    def say(self, msg: str = "") -> None:
        print(msg)

    def choose(self, prompt: str, options: list[str], default: int = 0) -> int:
        self.say(prompt)
        for i, o in enumerate(options, 1):
            self.say(f"  {i}) {o}")
        while True:
            raw = _input(f"Choose 1-{len(options)} [{default + 1}]: ").strip()
            if not raw:
                return default
            if raw.isdigit() and 1 <= int(raw) <= len(options):
                return int(raw) - 1
            self.say("  Please type one of the numbers shown.")

    def confirm(self, prompt: str, default: bool = True) -> bool:
        raw = _input(f"{prompt} [{'Y/n' if default else 'y/N'}]: ").strip().lower()
        return default if not raw else raw.startswith("y")

    def text(self, prompt: str, default: str = "") -> str:
        raw = _input(f"{prompt}{f' [{default}]' if default else ''}: ").strip()
        return raw or default

    def secret(self, prompt: str) -> str:
        """Ask for a secret (API key): a hidden-input popup when possible, a hidden terminal prompt otherwise."""
        button, value = dialog(prompt, ["Cancel", "OK"], default="OK", answer="", hidden=True)
        if button == "OK":
            return value.strip()
        if gui_available() and button is None:  # cancelled in the popup: do not fall through to a second prompt
            return ""
        return getpass.getpass(f"{prompt} (input hidden, Enter to skip): ").strip()
