#!/bin/bash
# Idea-to-Hardware Agent: installer for macOS on Apple Silicon.
#   ./install.sh            install everything that is missing, step by step (asks before each thing)
#   ./install.sh --dry-run  show what would be done, change nothing
# Written for the bash 3.2 that ships with macOS. If a step fails it explains, saves a log and offers (never sends) an email draft.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
REPORT_EMAIL="takencashew@gmail.com"
LOG="$(mktemp -t hwagent-install).log"
DRY=0
for a in "$@"; do [ "$a" = "--dry-run" ] && DRY=1; done
trap 'echo; echo "Cancelled. Nothing is half-installed that you cannot re-run: just run ./install.sh again."; exit 130' INT

say() { printf '%s\n' "$*"; }
ask() { local r; printf '%s [y/N]: ' "$1"; read -r r || r=n; case "$r" in y|Y|yes|YES) return 0 ;; *) return 1 ;; esac; }

urlencode() { LC_ALL=C tr '\n' '\001' | LC_ALL=C sed -e 's/%/%25/g' -e 's/ /%20/g' -e 's/&/%26/g' -e 's/?/%3F/g' -e 's/#/%23/g' -e 's/"/%22/g' -e 's/+/%2B/g' -e 's/=/%3D/g' -e 's/\x01/%0A/g'; }

redact() { sed -E -e "s|$HOME|~|g" -e "s|$USER|<user>|g" -e 's/(sk-|gsk_|AIza|nvapi-|Bearer )[A-Za-z0-9._-]{12,}/<redacted>/g' -e 's/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/<email>/g'; }

fail() {  # fail "what went wrong" "what to try"
  say ""; say "Problem: $1"; say "What to try: $2"
  { echo "hwagent installer log"; sw_vers 2>/dev/null; uname -m; echo "step: $1"; echo; tail -n 40 "$LOG" 2>/dev/null; } | redact > "$LOG.report"
  say "A redacted log was saved: $LOG.report (no passwords or API keys, your user name removed)."
  if [ -t 0 ] && command -v osascript >/dev/null 2>&1 && [ -z "${CI:-}" ] && [ -z "${SSH_CONNECTION:-}" ]; then
    local btn
    btn=$(osascript -e "display dialog \"The installer hit a problem:\\n\\n$1\\n\\nA redacted log was saved. Open an email draft to $REPORT_EMAIL? Nothing is sent until you press Send in your mail app.\" with title \"Idea-to-Hardware Agent\" buttons {\"Don't send\", \"Open email draft\"} default button \"Open email draft\" with icon caution" 2>/dev/null) || btn=""
    case "$btn" in *"Open email draft"*)
      local body; body="$(printf 'Installer problem: %s\n\nPlease attach: %s\n\n%s' "$1" "$LOG.report" "$(head -c 900 "$LOG.report")" | urlencode)"
      open "mailto:$REPORT_EMAIL?subject=hwagent%20installer%20problem&body=$body" 2>/dev/null
      open -R "$LOG.report" 2>/dev/null ;;
    esac
  else
    say "If you want help, email that file to $REPORT_EMAIL."
  fi
  exit 1
}

say "Idea-to-Hardware Agent: installer"; say ""
[ "$(uname -s)" = "Darwin" ] || fail "This installer is for macOS only." "On other systems install KiCad 10, Blender 5, Java 25 and Freerouting yourself (see README), then run: uv run hw doctor"
if [ "$(uname -m)" != "arm64" ]; then
  say "This Mac is not Apple Silicon. The project is only tested on Apple Silicon: it may work on Intel but that is untested."
  ask "Continue anyway?" || { say "Stopped."; exit 1; }
fi

# 1) uv (the Python tool manager that installs Python and the project's packages)
UV="$(command -v uv || true)"
for p in "$HOME/.local/bin/uv" /opt/homebrew/bin/uv /usr/local/bin/uv; do [ -z "$UV" ] && [ -x "$p" ] && UV="$p"; done
if [ -z "$UV" ]; then
  say "uv (a Python package manager) is needed and was not found."
  BREW="$(command -v brew || true)"; [ -z "$BREW" ] && [ -x /opt/homebrew/bin/brew ] && BREW=/opt/homebrew/bin/brew
  if [ "$DRY" = 1 ]; then say "(dry run) would install uv"; UV=uv
  elif [ -n "$BREW" ] && ask "Install it with Homebrew (brew install uv)?"; then
    "$BREW" install uv >>"$LOG" 2>&1 || fail "'brew install uv' failed." "Run 'brew update' and try again, or choose the official installer next time."
    UV="$(command -v uv || echo /opt/homebrew/bin/uv)"
  elif ask "Install it with its official installer (downloads and runs a script from astral.sh)?"; then
    curl -LsSf https://astral.sh/uv/install.sh 2>>"$LOG" | sh >>"$LOG" 2>&1 || fail "The uv installer failed (internet connection?)." "Check your internet connection and run ./install.sh again."
    UV="$HOME/.local/bin/uv"
  else
    fail "uv is required." "Install it from https://docs.astral.sh/uv/ and run ./install.sh again."
  fi
  [ -x "$UV" ] || [ "$DRY" = 1 ] || fail "uv installed but could not be found." "Open a new Terminal window and run ./install.sh again."
fi
say "uv: $UV"

# 2) the project's Python packages (downloads Python 3.12+ if needed)
if [ "$DRY" = 1 ]; then say "(dry run) would run: uv sync in $HERE/engine"
else
  say "Installing the project's Python packages (first time: a few minutes)..."
  ( cd "$HERE/engine" && "$UV" sync >>"$LOG" 2>&1 ) || fail "Installing the Python packages failed." "Check your internet connection and free disk space, then run ./install.sh again."
fi

# 3) the CAD tools (KiCad, Blender, Java, router) and API-key help: the interactive part lives in 'hw setup'
say ""; say "Now checking the other tools (KiCad, Blender, Java, the router) and your API key..."
( cd "$HERE/engine" && "$UV" run hw setup $( [ "$DRY" = 1 ] && echo --dry-run ) )
RC=$?
say ""
if [ "$RC" = 0 ]; then say "Done. Try:  ./hw design \"A USB-powered ESP32 sensor with a green LED\" --auto"
else say "Setup finished with items still missing (see above). Run ./install.sh or ./hw setup again any time; ./hw doctor shows the state."; fi
exit 0
