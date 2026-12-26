"""Output containment checked against the real yt-dlp, offline."""

import json
import subprocess
import sys
from pathlib import Path
from typing import List
from unittest.mock import patch

import pytest

from app.providers.youtube import YouTubeProvider


@pytest.fixture
def hostile_info(tmp_path: Path) -> Path:
    """Metadata of a video whose title and channel try to be path components."""
    info = {
        "id": "abc",
        "title": "..",
        "uploader": "",
        "creator": "-",
        "description": "\n_..",
        "artist": ".._\n",
        "genre": "\x01 .\x01.",
        "series": "\U0001f525",
        "uploader_id": "..",
        "channel": "_.._",
        "extractor": "x",
        "extractor_key": "X",
        "webpage_url": "http://127.0.0.1/",
        "formats": [
            {
                "format_id": "1",
                "url": "http://127.0.0.1/v.mp4",
                "ext": "mp4",
                "format_note": "..",
                "language": "\n_..",
            }
        ],
    }
    path = tmp_path / "info.json"
    path.write_text(json.dumps(info))
    return path


@pytest.mark.parametrize(
    "template,expected",
    [
        ("%(title)s/x.%(ext)s", "_/x.mp4"),
        ("%(uploader)s/x.%(ext)s", "_/x.mp4"),
        ("%(uploader_id)s/%(channel)s/x.%(ext)s", "_/_/x.mp4"),
        ("%(description)s/%(artist)s/%(genre)s/x.%(ext)s", "_/_/_/x.mp4"),
        ("%(description)s/%(description)s/tmp/x.%(ext)s", "_/_/tmp/x.mp4"),
        ("%(uploader_id,title|a)s/x.%(ext)s", "_/x.mp4"),
        ("%(nope,title)s/x.%(ext)s", "_/x.mp4"),
        ("%(format_note)s/%(language)s/x.%(ext)s", "_/_/x.mp4"),
        ("%(title)s", "_"),
        ("%(creator)s", "_"),
        ("%(series)s/%(series)s.%(ext)s", "\U0001f525/\U0001f525.mp4"),
        ("by %(title)s/x.%(ext)s", "by ../x.mp4"),
        ("%(id)s/x.%(ext)s", "abc/x.mp4"),
        ("\uff0e\uff0e/x.%(ext)s", "\uff0e\uff0e/x.mp4"),
        ("\u2024\u2024/x.%(ext)s", "\u2024\u2024/x.mp4"),
        ("\ufe52\ufe52/x.%(ext)s", "\ufe52\ufe52/x.mp4"),
        ("%(album)s/x.%(ext)s", "NA/x.mp4"),
        ("yt-dlp.conf", "yt-dlp.conf"),
    ],
)
@pytest.mark.asyncio
async def test_hostile_metadata_stays_inside(
    tmp_path, hostile_info, template, expected, monkeypatch
):
    """The command built by the provider keeps the file in the output directory."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    output_dir = tmp_path / "out"
    output_dir.mkdir()
    # A download can have this name: yt-dlp must not take options from it
    (output_dir / "yt-dlp.conf").write_text("--no-such-option\n")
    provider = YouTubeProvider({"output_dir": str(output_dir)})

    async def run(cmd: List[str], **_: object) -> subprocess.CompletedProcess:
        # Same options, but metadata from the file and no download
        cookies = cmd.index("--cookies")
        command = [sys.executable, "-m", "yt_dlp", "--simulate", *cmd[1:cookies]]
        command += ["--load-info-json", str(hostile_info), *cmd[cookies + 2 : -1]]
        command[command.index("after_move:filepath")] = "filename"
        result = subprocess.run(command, capture_output=True, check=True)
        path = Path(result.stdout.decode().strip())
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
        return result

    with patch.object(provider, "_execute_with_retry", side_effect=run):
        result = await provider.download(
            "https://youtube.com/watch?v=abc", output_template=template
        )
    assert result.file_path == str(output_dir / expected)
