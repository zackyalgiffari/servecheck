"""Running on the user's own machine: where settings and data live, the .env editor, and `servecheck setup`."""

import os
import stat
import sys
from pathlib import Path

import pytest
from test_store_refresh import Fake

from servecheck import cli, config, envfile
from servecheck.config import Settings, default_data_dir


def test_env_file_is_found_from_any_directory():
    # The repo-root .env comes first and is absolute, so `make dev` (run from backend/) still reads it.
    assert config.ENV_FILES[0] == config.REPO_ROOT / ".env" and config.ENV_FILES[0].is_absolute()
    assert (config.REPO_ROOT / "backend" / "pyproject.toml").is_file()


def test_repo_root_env_is_read_when_running_elsewhere(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    (root / "backend").mkdir(parents=True)
    (root / ".env").write_text("RUNPOD_API_KEY=from-root\nSERVECHECK_PRICE_TTL_HOURS=5\n")
    (root / "backend" / ".env").write_text("SERVECHECK_PRICE_TTL_HOURS=7\n")
    monkeypatch.chdir(root / "backend")
    s = Settings(_env_file=(root / ".env", Path(".env")))
    assert s.runpod_api_key is not None and s.runpod_api_key.get_secret_value() == "from-root"
    assert s.price_ttl_hours == 7  # the working directory's .env wins
    monkeypatch.setenv("SERVECHECK_PRICE_TTL_HOURS", "9")
    assert Settings(_env_file=(root / ".env", Path(".env"))).price_ttl_hours == 9  # the environment wins over both


@pytest.mark.parametrize(
    ("platform", "env", "expected"),
    [
        ("win32", {"LOCALAPPDATA": "C:/Users/me/AppData/Local"}, "C:/Users/me/AppData/Local/servecheck"),
        ("darwin", {}, "~/Library/Caches/servecheck"),
        ("linux", {"XDG_CACHE_HOME": "/xdg"}, "/xdg/servecheck"),
        ("linux", {}, "~/.cache/servecheck"),
    ],
)
def test_default_data_dir(monkeypatch, platform, env, expected):
    monkeypatch.setattr(sys, "platform", platform)
    for var in ("LOCALAPPDATA", "XDG_CACHE_HOME"):
        monkeypatch.delenv(var, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    assert default_data_dir() == Path(expected).expanduser()


# .env editing -------------------------------------------------------------------------------------------------------


def test_envfile_keeps_comments_and_unrelated_lines(tmp_path):
    path = tmp_path / ".env"
    path.write_text("# my settings\nSERVECHECK_LOG_LEVEL=DEBUG\n\nRUNPOD_API_KEY=old  # inline note\nHF_TOKEN=gone\n")
    envfile.update(path, {"RUNPOD_API_KEY": "new", "HF_TOKEN": None, "GCP_API_KEY": "with space #and hash"})
    text = path.read_text()
    assert text.startswith("# my settings\nSERVECHECK_LOG_LEVEL=DEBUG\n\nRUNPOD_API_KEY=new\n")
    assert "HF_TOKEN" not in text
    assert envfile.read(path) == {
        "SERVECHECK_LOG_LEVEL": "DEBUG",
        "RUNPOD_API_KEY": "new",
        "GCP_API_KEY": "with space #and hash",
    }


def test_envfile_round_trips_awkward_values(tmp_path):
    path = tmp_path / ".env"
    value = 'a"b\\c d'
    envfile.update(path, {"X": value})
    assert envfile.read(path)["X"] == value
    # pydantic-settings reads it back the same way.
    assert Settings(_env_file=path, data_dir=tmp_path).model_config is not None
    path.write_text("export HF_TOKEN='single quoted'\n# RUNPOD_API_KEY=commented\n")
    assert envfile.read(path) == {"HF_TOKEN": "single quoted"}


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")
def test_envfile_is_private(tmp_path):
    path = tmp_path / ".env"
    envfile.update(path, {"RUNPOD_API_KEY": "k"})
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600


def test_envfile_values_reach_settings(tmp_path):
    path = tmp_path / ".env"
    envfile.update(path, {"RUNPOD_API_KEY": 'k"ey with space', "SERVECHECK_AWS_ENABLED": "true"})
    s = Settings(_env_file=path, data_dir=tmp_path)
    assert s.runpod_api_key is not None and s.runpod_api_key.get_secret_value() == 'k"ey with space'
    assert s.aws_enabled is True


# servecheck setup -------------------------------------------------------------------------------------------------


@pytest.fixture
def setup_env(tmp_path, monkeypatch):
    """Isolated setup: answers come from `answers`, prices from fake providers, HF checks from a stub."""
    env = tmp_path / ".env"
    answers: dict[str, str] = {}
    monkeypatch.setattr(cli, "ENV_FILES", (tmp_path / "repo-root.env",))  # keep a real repo .env out
    monkeypatch.setattr(cli, "getpass", lambda prompt: answers.get(prompt.split(" ")[0], ""))
    monkeypatch.setattr("builtins.input", lambda prompt: answers.get("AWS", ""))
    monkeypatch.setattr(cli, "check_hf_token", lambda token: "valid" if token == "hf_good" else "rejected")
    monkeypatch.setenv("SERVECHECK_DATA_DIR", str(tmp_path / "data"))
    for var in ("HF_TOKEN", "RUNPOD_API_KEY", "LAMBDA_API_KEY", "GCP_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    return env, answers


def test_setup_saves_and_checks_keys(setup_env, monkeypatch, capsys):
    env, answers = setup_env
    runpod = Fake("runpod", [2.0], needs=None)
    keyless = Fake("azure", [1.0])
    monkeypatch.setattr(cli, "PROVIDERS", (keyless, runpod))
    answers.update({"RUNPOD_API_KEY": "rp-secret-123", "HF_TOKEN": "hf_good"})
    assert cli.main(["setup", "--env-file", str(env)]) == 0
    out = capsys.readouterr().out
    assert envfile.read(env) == {"RUNPOD_API_KEY": "rp-secret-123", "HF_TOKEN": "hf_good"}
    assert "rp-secret-123" not in out and "hf_good" not in out
    assert "HF_TOKEN: valid" in out and "runpod     ok" in out
    assert keyless.calls == 0  # only keyed providers are checked


def test_setup_reports_a_rejected_key_without_printing_it(setup_env, monkeypatch, capsys):
    import httpx

    env, answers = setup_env
    request = httpx.Request("GET", "https://api.runpod.io/v2/catalog/gpus")
    denied = httpx.HTTPStatusError("401", request=request, response=httpx.Response(401, request=request))
    monkeypatch.setattr(cli, "PROVIDERS", (Fake("runpod", denied),))
    answers["RUNPOD_API_KEY"] = "rp-wrong-456"
    assert cli.main(["setup", "--env-file", str(env)]) == 1
    out = capsys.readouterr().out
    assert "HTTP 401 from api.runpod.io" in out and "rp-wrong-456" not in out


def test_setup_keeps_removes_and_toggles_aws(setup_env, monkeypatch, capsys):
    env, answers = setup_env
    monkeypatch.setattr(cli, "PROVIDERS", ())
    env.write_text("HF_TOKEN=hf_good\nLAMBDA_API_KEY=old\n")
    answers.update({"LAMBDA_API_KEY": "-", "AWS": "y"})
    assert cli.main(["setup", "--env-file", str(env)]) == 0
    assert envfile.read(env) == {"HF_TOKEN": "hf_good", "SERVECHECK_AWS_ENABLED": "true"}
    answers.clear()
    answers["AWS"] = "n"
    cli.main(["setup", "--env-file", str(env)])
    assert envfile.read(env) == {"HF_TOKEN": "hf_good"}
    answers.clear()
    capsys.readouterr()
    cli.main(["setup", "--env-file", str(env)])
    assert "Nothing changed" in capsys.readouterr().out


# servecheck serve ---------------------------------------------------------------------------------------------------


def test_serve_warns_off_loopback_and_opens_browser(monkeypatch, capsys):
    import uvicorn

    ran, opened = [], []
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: ran.append(kw))

    class InstantTimer:
        def __init__(self, delay, fn, args=()):
            self.fn, self.args = fn, args

        def start(self):
            self.fn(*self.args)

    monkeypatch.setattr(cli.threading, "Timer", InstantTimer)
    monkeypatch.setattr(cli.webbrowser, "open", opened.append)

    assert cli.main(["serve", "--port", "8123", "--open"]) == 0
    err = capsys.readouterr().err
    assert ran == [{"host": "127.0.0.1", "port": 8123, "log_config": None}] and opened == ["http://127.0.0.1:8123/"]
    assert "Warning" not in err and "not built" in err

    cli.main(["serve", "--host", "0.0.0.0"])  # noqa: S104 - testing the warning
    assert "Warning: listening on 0.0.0.0" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("answer", "verdict"),
    [(200, "valid"), (401, "rejected by Hugging Face; check the token"), (503, "could not be checked (HTTP 503)")],
)
def test_check_hf_token(monkeypatch, answer, verdict):
    import httpx

    seen = {}

    def fake_get(url, headers, timeout):
        seen.update(headers)
        return httpx.Response(answer)

    monkeypatch.setattr(httpx, "get", fake_get)
    assert cli.check_hf_token("hf_x") == verdict
    assert seen["Authorization"] == "Bearer hf_x"


def test_check_hf_token_offline(monkeypatch):
    import httpx

    def offline(*a, **k):
        raise httpx.ConnectError("no network")

    monkeypatch.setattr(httpx, "get", offline)
    assert cli.check_hf_token("hf_x") == "could not be checked (ConnectError)"
