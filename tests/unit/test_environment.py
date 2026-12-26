"""Tests for the environment given to external commands."""

import contextlib
from unittest.mock import AsyncMock, patch

import pytest

from app.api.health import _check_youtube_connectivity
from app.core.checks import check_ytdlp
from app.providers.exceptions import ProviderError
from app.providers.youtube import YouTubeProvider
from app.services.cookie_service import CookieService
from app.utils.environment import subprocess_env, ytdlp_command


def test_app_settings_removed(monkeypatch):
    """APP_* variables are dropped in any case, the others are kept."""
    monkeypatch.setenv("APP_SECURITY_API_KEYS", '["dummy-key"]')
    monkeypatch.setenv("app_webhooks_secret", "dummy-secret")
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example:3128")
    env = subprocess_env()
    assert not [key for key in env if key.upper().startswith("APP_")]
    assert env["HTTPS_PROXY"] == "http://proxy.example:3128"


@pytest.mark.parametrize("check", [_check_youtube_connectivity, check_ytdlp])
@pytest.mark.asyncio
async def test_checks_do_not_pass_app_settings(check, monkeypatch):
    """The health and startup checks run yt-dlp without our settings."""
    monkeypatch.setenv("APP_SECURITY_API_KEYS", '["dummy-key"]')
    with patch("asyncio.create_subprocess_exec") as mock_subprocess:
        mock_process = AsyncMock()
        mock_process.returncode = 0
        mock_process.communicate = AsyncMock(return_value=(b"2026.12.12", b""))
        mock_subprocess.return_value = mock_process
        await check()
    assert "APP_SECURITY_API_KEYS" not in mock_subprocess.call_args.kwargs["env"]
    assert "--ignore-config" in mock_subprocess.call_args.args


def test_ytdlp_reads_only_the_service_configuration(monkeypatch, tmp_path):
    """The user's configuration file is passed by path, when it exists."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    prefix = ["yt-dlp", "--ignore-config", "--js-runtimes", "node"]
    assert ytdlp_command() == prefix
    (tmp_path / "yt-dlp").mkdir()
    config_file = tmp_path / "yt-dlp" / "config"
    config_file.write_text("--js-runtimes node\n")
    assert ytdlp_command() == [*prefix, "--config-locations", str(config_file)]


@pytest.mark.asyncio
async def test_provider_commands_ignore_other_configurations(monkeypatch, tmp_path):
    """Metadata, transcript and cookie commands start like the download one."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    cookie_file = tmp_path / "cookies.txt"
    cookie_file.write_text("# Netscape HTTP Cookie File\n")
    url = "https://www.youtube.com/watch?v=jNQXAC9IVRw"
    provider = YouTubeProvider({"cookie_path": str(cookie_file)})
    cookies = CookieService({"providers": {"youtube": {"cookie_path": str(cookie_file)}}})
    calls = [
        lambda: provider.get_info(url),
        lambda: provider.get_transcript(url, lang="en"),
        lambda: cookies._test_youtube_authentication(),
    ]
    for call in calls:
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            mock_process.communicate = AsyncMock(return_value=(b"{}", b""))
            mock_subprocess.return_value = mock_process
            with contextlib.suppress(ProviderError):
                await call()
        assert mock_subprocess.call_args.args[:4] == tuple(ytdlp_command())
