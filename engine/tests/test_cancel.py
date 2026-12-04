import subprocess
import sys
import threading
import time

import pytest

from hwagent import cancel


def test_run_matches_subprocess_run():
    r = cancel.run([sys.executable, "-c", "print('hi')"], capture_output=True, text=True, timeout=20)
    assert r.returncode == 0 and r.stdout.strip() == "hi"


def test_timeout_still_raises():
    with pytest.raises(subprocess.TimeoutExpired):
        cancel.run([sys.executable, "-c", "import time; time.sleep(30)"], capture_output=True, timeout=0.5)


def test_cancel_kills_a_running_child_quickly():
    tok = cancel.Token()
    cancel.bind(tok)
    try:
        threading.Timer(0.5, tok.cancel).start()
        t0 = time.time()
        with pytest.raises(cancel.Cancelled):
            cancel.run([sys.executable, "-c", "import time; time.sleep(60)"], capture_output=True, timeout=120)
        assert time.time() - t0 < 10
        with pytest.raises(cancel.Cancelled):  # once cancelled, nothing new starts
            cancel.check()
    finally:
        cancel.bind(None)
