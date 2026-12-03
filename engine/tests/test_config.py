import os

from hwagent import config


def test_env_file_is_loaded_without_overriding_and_never_leaks(tmp_path, monkeypatch, capsys):
    f = tmp_path / ".env"
    f.write_text("# comment\nGROQ_API_KEY='sekret-from-file'\nexport GEMINI_API_KEY=\"g-key\"\nEMPTY=\nbad line\nHW_MODEL=groq/x\n")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("HW_MODEL", "already/set")
    assert config.load_env([f]) == [f]
    assert os.environ["GROQ_API_KEY"] == "sekret-from-file" and os.environ["GEMINI_API_KEY"] == "g-key"
    assert os.environ["HW_MODEL"] == "already/set" and "EMPTY" not in os.environ
    assert config.keys_present()["groq"] is True
    assert "sekret" not in capsys.readouterr().out


def test_missing_file_is_fine(tmp_path):
    assert config.load_env([tmp_path / "nope"]) == []


def test_env_file_is_gitignored():
    from pathlib import Path
    gi = (Path(__file__).parent.parent.parent / ".gitignore").read_text().splitlines()
    assert ".env" in gi


def test_nvidias_own_variable_name_works(monkeypatch):
    monkeypatch.delenv("NVIDIA_NIM_API_KEY", raising=False)
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-fakefakefakefake123456")
    config.load_env([])
    assert os.environ["NVIDIA_NIM_API_KEY"] == "nvapi-fakefakefakefake123456" and config.keys_present()["nvidia_nim"]
    monkeypatch.setenv("NVIDIA_NIM_API_KEY", "already-set-fake-value")
    config.load_env([])
    assert os.environ["NVIDIA_NIM_API_KEY"] == "already-set-fake-value"  # an explicit value is never overwritten
