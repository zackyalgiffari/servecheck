import pytest
from test_store_refresh import Fake

from servecheck import cli
from servecheck.config import Settings
from servecheck.prices.store import PriceStore


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    settings = Settings(_env_file=None, data_dir=tmp_path)
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    monkeypatch.setattr(cli, "PROVIDERS", (Fake("a", [1.0]), Fake("b", RuntimeError("down"))))
    return settings


def test_refresh_and_status(isolated, capsys):
    assert cli.main(["prices", "refresh"]) == 0
    out = capsys.readouterr().out
    assert "a          ok" in out and "b          failed" in out
    assert PriceStore(isolated.prices_path).has_offers()
    assert cli.main(["prices", "status"]) == 0
    assert "fresh" in capsys.readouterr().out


def test_refresh_fails_when_nothing_succeeds(isolated):
    assert cli.main(["prices", "refresh", "--provider", "b"]) == 1


def test_refresh_rejects_unknown_provider(isolated, capsys):
    assert cli.main(["prices", "refresh", "--provider", "nope"]) == 2
    assert "unknown provider" in capsys.readouterr().err


def test_providers_lists_requirements(isolated, capsys):
    assert cli.main(["providers"]) == 0
    assert "ready" in capsys.readouterr().out


def test_version(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--version"])
    assert "servecheck" in capsys.readouterr().out
