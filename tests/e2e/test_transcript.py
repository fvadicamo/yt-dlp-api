"""E2E tests for the transcript endpoint in test mode.

The mock yt-dlp executor serves demo captions: dQw4w9WgXcQ has manual
subtitles and auto-captions, jNQXAC9IVRw only auto-captions. Both videos
are in English, and French exists only as an automatic translation.
"""

import json

import pytest

from app.testing.mock_ytdlp import MockYtdlpExecutor


class TestTranscriptWorkflow:
    """Complete transcript retrieval through the API surface."""

    def test_transcript_json(self, e2e_client, auth_headers, demo_video_url):
        """Manual subtitles returned as JSON segments."""
        response = e2e_client.get(
            "/api/v1/transcript",
            params={"url": demo_video_url},
            headers=auth_headers,
        )

        assert response.status_code == 200
        data = response.json()
        assert data["video_id"] == "dQw4w9WgXcQ"
        assert data["lang"] == "en"
        assert data["source"] == "manual"
        assert data["segment_count"] == 3
        assert data["segments"][0]["text"] == "We're no strangers to love"
        assert "full commitment" in data["text"]

    def test_transcript_auto_fallback(self, e2e_client, auth_headers, short_video_url):
        """Video without manual subs falls back to auto-captions."""
        response = e2e_client.get(
            "/api/v1/transcript",
            params={"url": short_video_url},
            headers=auth_headers,
        )

        assert response.status_code == 200
        assert response.json()["source"] == "auto"

    def test_transcript_text_format(self, e2e_client, auth_headers, demo_video_url):
        """Plain text output is line-per-segment."""
        response = e2e_client.get(
            "/api/v1/transcript",
            params={"url": demo_video_url, "fmt": "text"},
            headers=auth_headers,
        )

        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/plain")
        lines = response.text.split("\n")
        assert len(lines) == 3
        assert lines[0] == "We're no strangers to love"

    def test_transcript_srt_format(self, e2e_client, auth_headers, demo_video_url):
        """SRT output uses numbered cues with comma separators."""
        response = e2e_client.get(
            "/api/v1/transcript",
            params={"url": demo_video_url, "fmt": "srt"},
            headers=auth_headers,
        )

        assert response.status_code == 200
        assert response.text.startswith("1\n00:00:00,000 --> 00:00:02,500")

    def test_transcript_missing_language(self, e2e_client, auth_headers, demo_video_url):
        """Languages without captions return 404 TRANSCRIPT_NOT_FOUND."""
        response = e2e_client.get(
            "/api/v1/transcript",
            params={"url": demo_video_url, "lang": "it"},
            headers=auth_headers,
        )

        assert response.status_code == 404
        assert response.json()["detail"]["error_code"] == "TRANSCRIPT_NOT_FOUND"

    def test_transcript_manual_only_missing(self, e2e_client, auth_headers, short_video_url):
        """source=manual on an auto-only video returns 404."""
        response = e2e_client.get(
            "/api/v1/transcript",
            params={"url": short_video_url, "source": "manual"},
            headers=auth_headers,
        )

        assert response.status_code == 404

    def test_transcript_requires_auth(self, e2e_client, demo_video_url):
        """Transcript endpoint rejects unauthenticated requests."""
        response = e2e_client.get("/api/v1/transcript", params={"url": demo_video_url})

        assert response.status_code == 401

    def test_transcript_translation_is_marked(self, e2e_client, auth_headers, demo_video_url):
        """A language that exists only as a translation is served and marked."""
        response = e2e_client.get(
            "/api/v1/transcript",
            params={"url": demo_video_url, "lang": "fr"},
            headers=auth_headers,
        )

        assert response.status_code == 200
        data = response.json()
        assert data["lang"] == "fr"
        assert data["auto_translated"] is True
        assert data["video_language"] == "en"
        assert data["in_video_language"] is False
        assert data["text"] == "Bonjour et bienvenue"

    @pytest.mark.parametrize("fmt", ["text", "srt", "vtt"])
    def test_transcript_translation_headers(self, e2e_client, auth_headers, demo_video_url, fmt):
        """Formats without fields carry the same information in the headers."""
        response = e2e_client.get(
            "/api/v1/transcript",
            params={"url": demo_video_url, "lang": "fr", "source": "auto", "fmt": fmt},
            headers={**auth_headers, "Origin": "https://example.com"},
        )

        assert response.status_code == 200
        assert response.headers["X-Transcript-Auto-Translated"] == "true"
        assert response.headers["X-Transcript-Video-Language"] == "en"
        assert response.headers["X-Transcript-In-Video-Language"] == "false"
        assert "X-Transcript-Auto-Translated" in response.headers["access-control-expose-headers"]

    def test_info_automatic_captions(self, e2e_client, auth_headers, demo_video_url):
        """Video info lists automatic captions apart from the manual subtitles."""
        response = e2e_client.get(
            "/api/v1/info",
            params={"url": demo_video_url, "include_subtitles": True},
            headers=auth_headers,
        )

        data = response.json()
        assert data["subtitles"] == [{"language": "en", "format": "vtt", "auto_generated": False}]
        assert data["automatic_captions"] == [
            {"language": "en", "auto_translated": False},
            {"language": "fr", "auto_translated": True},
        ]


@pytest.mark.parametrize("track,files", [("en", ["transcript.en.vtt"]), ("fr", [])])
@pytest.mark.asyncio
async def test_mock_writes_only_the_listed_tracks(tmp_path, track, files):
    """The mock takes the tracks from the metadata file of the command."""
    info = tmp_path / "info.json"
    info.write_text(json.dumps({"subtitles": {"en": [{"url": "https://example.com/?lang=en"}]}}))
    paths = tmp_path / "out"
    paths.mkdir()
    command = ["yt-dlp", "--load-info-json", str(info), "--write-subs"]

    await MockYtdlpExecutor().execute([*command, "--sub-langs", track, "--paths", str(paths)])

    assert [file.name for file in paths.iterdir()] == files
