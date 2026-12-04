"""Cooperative cancel for a build: a Token per run, bound to the worker thread. `run()` is a drop-in for subprocess.run whose child
(KiCad, Freerouting, Blender) is killed the moment the token is cancelled; `check()` stops the pipeline between steps."""
from __future__ import annotations

import os
import signal
import subprocess
import threading

_local = threading.local()


class Cancelled(Exception):
    """The user stopped this build."""


class Token:
    def __init__(self) -> None:
        self.cancelled = threading.Event()
        self._procs: set[subprocess.Popen] = set()
        self._lock = threading.Lock()

    def cancel(self) -> None:
        self.cancelled.set()
        with self._lock:
            for p in list(self._procs):
                _kill(p)

    def _add(self, p) -> None:
        with self._lock:
            self._procs.add(p)
        if self.cancelled.is_set():  # cancelled between the check and the start
            _kill(p)

    def _drop(self, p) -> None:
        with self._lock:
            self._procs.discard(p)


def _kill(p: subprocess.Popen) -> None:
    try:
        os.killpg(p.pid, signal.SIGKILL)  # the whole group: Blender and Java spawn helpers
    except (ProcessLookupError, PermissionError):
        pass


def bind(token: Token | None) -> None:
    _local.token = token


def check() -> None:
    t = getattr(_local, "token", None)
    if t and t.cancelled.is_set():
        raise Cancelled()


def run(args, *, capture_output: bool = False, timeout: float | None = None, **kw) -> subprocess.CompletedProcess:
    """subprocess.run, but killable by the bound token. Same return value; TimeoutExpired still raised."""
    check()
    if capture_output:
        kw["stdout"] = kw["stderr"] = subprocess.PIPE
    t = getattr(_local, "token", None)
    p = subprocess.Popen(args, start_new_session=True, **kw)
    t and t._add(p)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill(p)
        p.communicate()
        raise
    except KeyboardInterrupt:  # Ctrl+C in the terminal: the child lives in its own session, so stop it here
        _kill(p)
        raise
    finally:
        t and t._drop(p)
    check()  # killed by a cancel: report that, not a confusing non-zero exit
    return subprocess.CompletedProcess(args, p.returncode, out, err)
