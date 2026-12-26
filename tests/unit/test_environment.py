"""Tests for the environment given to external commands."""

from unittest.mock import AsyncMock, patch

import pytest

from app.api.health import _check_youtube_connectivity
from app.core.checks import check_ytdlp
from app.utils.environment import subprocess_env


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
