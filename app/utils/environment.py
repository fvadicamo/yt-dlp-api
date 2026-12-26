"""Environment handling for external commands."""

import os
from typing import Dict


def subprocess_env() -> Dict[str, str]:
    """Return the environment for an external command, without our own settings.

    yt-dlp, ffmpeg and Node.js need PATH, HOME, proxy and locale variables,
    never the APP_* ones, which include the API keys.

    Returns:
        Copy of the process environment without the APP_* variables.
    """
    return {key: value for key, value in os.environ.items() if not key.upper().startswith("APP_")}
