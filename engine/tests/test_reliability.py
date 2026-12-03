import subprocess
from pathlib import Path

import pytest

from hwagent import pcb


def _fake_run(java_failures: int, tmp_ses: Path):
    state = {"java": 0}

    def run(cmd, **kw):
        if cmd[0] == "java":
            state["java"] += 1
            if state["java"] <= java_failures:
                return subprocess.CompletedProcess(cmd, 134, "", "# A fatal error has been detected: jc_msgSend")
            tmp_ses.write_text("(session)")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    return run, state


@pytest.fixture
def jar(tmp_path, monkeypatch):
    j = tmp_path / "fr.jar"
    j.write_text("x")
    monkeypatch.setattr(pcb.tools, "freerouting_jar", lambda: j)
    monkeypatch.setattr(pcb.tools, "java", lambda: "java")
    monkeypatch.setattr(pcb.tools, "kicad_python", lambda: "kpython")
    return j


def test_router_crash_is_retried_and_runs_headless(tmp_path, monkeypatch, jar):
    board = tmp_path / "b.kicad_pcb"
    run, state = _fake_run(2, board.with_suffix(".ses"))
    seen = []
    monkeypatch.setattr(pcb.subprocess, "run", lambda cmd, **kw: (seen.append(cmd), run(cmd, **kw))[1])
    pcb.route(board)
    assert state["java"] == 3  # two crashes, then success
    assert all("-Djava.awt.headless=true" in c for c in seen if c[0] == "java")


def test_router_gives_up_with_a_clear_error_after_all_attempts(tmp_path, monkeypatch, jar):
    board = tmp_path / "b.kicad_pcb"
    run, state = _fake_run(99, board.with_suffix(".ses"))
    monkeypatch.setattr(pcb.subprocess, "run", run)
    with pytest.raises(RuntimeError, match="failed 3 times.*jc_msgSend"):
        pcb.route(board)
    assert state["java"] == 3


def test_missing_router_is_an_actionable_error(tmp_path, monkeypatch):
    monkeypatch.setenv("FREEROUTING_JAR", str(tmp_path / "absent.jar"))
    monkeypatch.setenv("HW_CACHE_DIR", str(tmp_path / "empty-cache"))
    monkeypatch.setattr(pcb.tools, "CACHE_DIR", tmp_path / "empty-cache")
    monkeypatch.setattr(pcb.tools, "CONFIG_FILE", tmp_path / "none.json")
    pcb.tools.refresh()
    try:
        with pytest.raises(pcb.tools.SetupError, match="Freerouting") as e:
            pcb.route(tmp_path / "b.kicad_pcb")
        assert "hw setup" in e.value.fix
    finally:
        pcb.tools.refresh()
