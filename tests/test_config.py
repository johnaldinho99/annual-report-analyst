import os
from pathlib import Path

import pytest

from analyst.config import Settings


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """Keep ANALYST_* variables from the developer's shell out of the tests."""
    for key in [k for k in os.environ if k.startswith("ANALYST_")]:
        monkeypatch.delenv(key)


def test_defaults():
    settings = Settings(_env_file=None)
    assert settings.generation_model == "claude-opus-5-5"
    assert settings.raw_dir == Path("data") / "raw"


def test_environment_overrides_defaults(monkeypatch, tmp_path):
    monkeypatch.setenv("ANALYST_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ANALYST_GENERATION_MODEL", "claude-sonnet-5-5")
    settings = Settings(_env_file=None)
    assert settings.index_dir == tmp_path / "index"
    assert settings.generation_model == "claude-sonnet-5-5"


def test_env_file_is_read_and_unrelated_keys_ignored(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("ANALYST_GENERATION_MODEL=claude-haiku-5-5\nANTHROPIC_API_KEY=x\n")
    settings = Settings(_env_file=env_file)
    assert settings.generation_model == "claude-haiku-5-5"
