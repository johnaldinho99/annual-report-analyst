from typer.testing import CliRunner

from analyst import __version__
from analyst.cli import app

runner = CliRunner()


def test_info_shows_version_and_settings():
    result = runner.invoke(app, ["info"])
    assert result.exit_code == 0
    assert f"analyst {__version__}" in result.output
    assert "generation_model" in result.output
