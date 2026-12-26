"""Environment handling for external commands."""

import os
from pathlib import Path
from typing import Dict, List


def subprocess_env() -> Dict[str, str]:
    """Return the environment for an external command, without our own settings.

    yt-dlp, ffmpeg and Node.js need PATH, HOME, proxy and locale variables,
    never the APP_* ones, which include the API keys.

    Returns:
        Copy of the process environment without the APP_* variables.
    """
    return {key: value for key, value in os.environ.items() if not key.upper().startswith("APP_")}


def ytdlp_config_file() -> Path:
    """Return the yt-dlp configuration file of the user running the service."""
    config_home = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(config_home) / "yt-dlp" / "config"


def ytdlp_command() -> List[str]:
    """Return the start of every yt-dlp command: the program and its configuration.

    On its own yt-dlp also reads a yt-dlp.conf in the download directory, where
    clients choose the file names.

    Returns:
        Command that uses Node.js for the YouTube challenges and reads only the
        file from ytdlp_config_file, if it exists.
    """
    command = ["yt-dlp", "--ignore-config", "--js-runtimes", "node"]
    config_file = os.path.abspath(ytdlp_config_file())
    if os.path.isfile(config_file):
        command += ["--config-locations", config_file]
    return command
