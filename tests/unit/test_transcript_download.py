"""Download of one caption track checked against the real yt-dlp, on a local server."""

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Iterator, List, Optional, Tuple
from unittest.mock import AsyncMock, patch

import pytest

from app.providers.exceptions import DownloadError
from app.providers.youtube import YouTubeProvider

VTT = (Path(__file__).parent.parent / "fixtures" / "captions" / "auto.it.vtt").read_bytes()


@pytest.fixture
def cookies() -> List[Optional[str]]:
    """Cookies that came with each request to the local server."""
    return []


@pytest.fixture
def server(
    monkeypatch: pytest.MonkeyPatch, cookies: List[Optional[str]]
) -> Iterator[Tuple[str, List[str]]]:
    """Local HTTP server, with the list of the paths it was asked for."""
    requests: List[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            requests.append(self.path)
            cookies.append(self.headers.get("Cookie"))
            self.send_response(429 if "lang=xx" in self.path else 200)
            if self.path == "/v.mp4":
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Set-Cookie", "visitor=1; Path=/")
            self.end_headers()
            self.wfile.write(VTT)

        do_HEAD = do_GET  # noqa: N815

        def log_message(self, *args: object) -> None:
            pass

    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}", requests
    httpd.shutdown()
    httpd.server_close()


def video(address: str) -> dict:
    """Metadata of a video whose captions are on the local server."""

    def track(query: str) -> List[dict]:
        return [{"ext": ext, "url": f"{address}/t?{query}&fmt={ext}"} for ext in ("srt", "vtt")]

    return {
        "id": "abc",
        "title": "x",
        "extractor": "x",
        "extractor_key": "X",
        "webpage_url": f"{address}/watch",
        "formats": [{"format_id": "1", "url": f"{address}/v.mp4", "ext": "mp4", "language": "it"}],
        "subtitles": {"en": track("lang=en")},
        "automatic_captions": {
            "it-orig": track("lang=it"),
            "it": track("lang=en&tlang=it"),
            "xx-orig": track("lang=xx"),
        },
    }


@pytest.fixture
def provider(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> YouTubeProvider:
    """Provider that reads no yt-dlp configuration and does not retry."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    return YouTubeProvider({"cookie_path": str(tmp_path / "none.txt"), "retry_attempts": 1})


@pytest.mark.parametrize(
    "lang,request_path",
    [("it", "/t?lang=it&fmt=vtt"), ("en", "/t?lang=en&fmt=vtt")],
)
@pytest.mark.asyncio
async def test_one_request_for_the_chosen_track(provider, server, lang, request_path):
    """yt-dlp asks only for the chosen track and the file comes back unchanged."""
    address, requests = server
    with patch.object(provider, "_extract_captions", AsyncMock(return_value=video(address))):
        result = await provider.get_transcript("https://youtu.be/abc", lang=lang)

    assert requests == [request_path]
    assert result["raw_vtt"].encode() == VTT


@pytest.mark.asyncio
async def test_refused_track_does_not_extract_again(provider, server):
    """A track refused by the server costs one request, and the error says why."""
    address, requests = server
    with (
        patch.object(provider, "_extract_captions", AsyncMock(return_value=video(address))),
        pytest.raises(DownloadError, match="Unable to download video subtitles.*429"),
    ):
        await provider.get_transcript("https://youtu.be/abc", lang="xx")

    assert requests == ["/t?lang=xx&fmt=vtt"]


@pytest.mark.asyncio
async def test_track_is_asked_with_the_cookies_of_the_extraction(
    provider, server, cookies, tmp_path
):
    """Both commands are one session, and the configured cookie file is not written."""
    address, requests = server
    configured = tmp_path / "cookies.txt"
    configured.write_text("# Netscape HTTP Cookie File\n")
    provider.cookie_path = str(configured)
    extract = provider._extract_captions

    async def extract_local_file(url: str, *args: str) -> dict:
        await extract(f"{address}/v.mp4", *args)
        return video(address)

    with patch.object(provider, "_extract_captions", side_effect=extract_local_file):
        await provider.get_transcript("https://youtu.be/abc", lang="it")

    assert requests[-1] == "/t?lang=it&fmt=vtt"
    assert cookies[-1] == "visitor=1"
    assert configured.read_text() == "# Netscape HTTP Cookie File\n"
