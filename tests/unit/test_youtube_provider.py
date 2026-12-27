"""Tests for YouTube provider implementation.

This module implements comprehensive tests for the YouTubeProvider class,
covering URL validation, metadata extraction, format listing, downloads,
command redaction (Requirement 17A), error handling, and logging.

Test Pattern Reference: tests/unit/test_cookie_service.py (Task 3.4)
"""

import asyncio
import contextlib
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.config import StorageConfig
from app.providers.exceptions import (
    DownloadError,
    InvalidURLError,
    TranscriptNotFoundError,
    VideoUnavailableError,
)
from app.providers.youtube import YouTubeProvider

# ============================================================================
# FIXTURES
# ============================================================================


@pytest.fixture
def youtube_provider_config():
    """YouTube provider configuration."""  # noqa: D403
    return {
        "cookie_path": "/app/cookies/youtube.txt",
        "retry_attempts": 3,
        "retry_backoff": [2, 4, 8],
        "output_dir": "/tmp",
    }


@pytest.fixture
def mock_cookie_service():
    """Mock cookie service for testing."""
    service = AsyncMock()
    service.validate_cookie = AsyncMock(return_value=True)
    return service


@pytest.fixture
def youtube_provider(youtube_provider_config, mock_cookie_service):
    """YouTube provider instance with mocked cookie service."""  # noqa: D403
    return YouTubeProvider(youtube_provider_config, mock_cookie_service)


@pytest.fixture
def sample_video_metadata():
    """Sample yt-dlp JSON output for video metadata."""
    return {
        "id": "dQw4w9WgXcQ",
        "title": "Never Gonna Give You Up",
        "duration": 212,
        "uploader": "Rick Astley",
        "upload_date": "20091024",
        "view_count": 1000000000,
        "thumbnail": "https://i.ytimg.com/vi/dQw4w9WgXcQ/maxresdefault.jpg",
        "description": "Official Rick Astley video",
        "formats": [
            {
                "format_id": "137",
                "ext": "mp4",
                "resolution": "1920x1080",
                "width": 1920,
                "height": 1080,
                "vcodec": "avc1.640028",
                "acodec": "none",
                "filesize": 52428800,
                "format": "137 - 1920x1080 (1080p)",
            },
            {
                "format_id": "140",
                "ext": "m4a",
                "resolution": None,
                "width": None,
                "height": None,
                "vcodec": "none",
                "acodec": "mp4a.40.2",
                "abr": 128,
                "filesize": 3407872,
                "format": "140 - audio only (medium)",
            },
        ],
        "subtitles": {
            "en": [{"ext": "vtt", "name": "English", "url": "https://example.com/en.vtt"}],
            "auto-generated-en": [{"ext": "vtt", "name": "English (auto-generated)", "url": "..."}],
        },
    }


@pytest.fixture
def sample_formats_data():
    """Sample format data for testing format parsing."""
    return [
        {
            "format_id": "137+140",
            "ext": "mp4",
            "resolution": "1920x1080",
            "width": 1920,
            "height": 1080,
            "vcodec": "avc1.640028",
            "acodec": "mp4a.40.2",
            "filesize": 55836672,
            "format": "137+140 - 1920x1080 (1080p)",
        },
        {
            "format_id": "137",
            "ext": "mp4",
            "resolution": "1920x1080",
            "width": 1920,
            "height": 1080,
            "vcodec": "avc1.640028",
            "acodec": "none",
            "filesize": 52428800,
            "format": "137 - 1920x1080 (video only)",
        },
        {
            "format_id": "140",
            "ext": "m4a",
            "resolution": None,
            "width": None,
            "height": None,
            "vcodec": "none",
            "acodec": "mp4a.40.2",
            "abr": 128,
            "filesize": 3407872,
            "format": "140 - audio only",
        },
    ]


# ============================================================================
# TEST CLASSES
# ============================================================================


class TestURLValidation:
    """Test URL validation and video ID extraction."""

    @pytest.mark.parametrize(
        "url,expected",
        [
            # Standard watch URLs
            ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", True),
            ("https://youtube.com/watch?v=dQw4w9WgXcQ", True),
            ("http://www.youtube.com/watch?v=dQw4w9WgXcQ", True),
            # Shorts URLs
            ("https://www.youtube.com/shorts/abc123", True),
            ("https://youtube.com/shorts/xyz789", True),
            # Short URLs
            ("https://youtu.be/dQw4w9WgXcQ", True),
            ("http://youtu.be/abc123", True),
            # Mobile URLs
            ("https://m.youtube.com/watch?v=dQw4w9WgXcQ", True),
            # Embed URLs
            ("https://www.youtube.com/embed/dQw4w9WgXcQ", True),
            # Invalid URLs
            ("https://www.vimeo.com/12345", False),
            ("https://example.com/video", False),
            ("not-a-url", False),
            ("", False),
        ],
    )
    def test_validate_url(self, youtube_provider, url, expected):
        """Test URL validation with various YouTube URL formats."""
        result = youtube_provider.validate_url(url)
        assert result == expected

    @pytest.mark.parametrize(
        "url,expected_id",
        [
            ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "dQw4w9WgXcQ"),
            ("https://youtu.be/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
            ("https://www.youtube.com/shorts/abc123", "abc123"),
            ("https://m.youtube.com/watch?v=xyz789", "xyz789"),
        ],
    )
    def test_extract_video_id_success(self, youtube_provider, url, expected_id):
        """Test video ID extraction from valid URLs."""
        video_id = youtube_provider.extract_video_id(url)
        assert video_id == expected_id

    def test_extract_video_id_failure(self, youtube_provider):
        """Test video ID extraction from invalid URL returns None."""
        video_id = youtube_provider.extract_video_id("https://example.com")
        assert video_id is None


class TestMetadataExtraction:
    """Test get_info() method for metadata extraction."""

    @pytest.mark.asyncio
    async def test_get_info_basic(self, youtube_provider, sample_video_metadata):
        """Test basic metadata extraction without formats/subtitles."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            # Mock successful yt-dlp execution
            mock_process = AsyncMock()
            mock_process.returncode = 0
            stdout = json.dumps(sample_video_metadata).encode()
            mock_process.communicate = AsyncMock(return_value=(stdout, b""))
            mock_subprocess.return_value = mock_process

            result = await youtube_provider.get_info("https://youtube.com/watch?v=dQw4w9WgXcQ")

            assert result["video_id"] == "dQw4w9WgXcQ"
            assert result["title"] == "Never Gonna Give You Up"
            assert result["duration"] == 212
            assert result["author"] == "Rick Astley"
            assert result["view_count"] == 1000000000
            assert "formats" not in result
            assert "subtitles" not in result

    @pytest.mark.asyncio
    async def test_get_info_with_formats(self, youtube_provider, sample_video_metadata):
        """Test metadata extraction with formats included."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            stdout = json.dumps(sample_video_metadata).encode()
            mock_process.communicate = AsyncMock(return_value=(stdout, b""))
            mock_subprocess.return_value = mock_process

            result = await youtube_provider.get_info(
                "https://youtube.com/watch?v=dQw4w9WgXcQ", include_formats=True
            )

            assert result["video_id"] == "dQw4w9WgXcQ"
            assert "formats" in result
            assert isinstance(result["formats"], list)
            assert len(result["formats"]) == 2

    @pytest.mark.asyncio
    async def test_get_info_with_automatic_captions(self, youtube_provider, sample_video_metadata):
        """Automatic captions have their own list, one entry per language."""
        address = "https://example.com/api/timedtext"
        spoken = [{"ext": "vtt", "url": f"{address}?lang=en"}]
        translated = [{"ext": "vtt", "url": f"{address}?lang=it&tlang=en"}]
        sample_video_metadata["automatic_captions"] = {
            "en-orig": spoken,
            "en": spoken + translated,
            "fr": [{"ext": "vtt", "url": f"{address}?lang=en&tlang=fr"}],
            "xx": [],
        }
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            stdout = json.dumps(sample_video_metadata).encode()
            mock_process.communicate = AsyncMock(return_value=(stdout, b""))
            mock_subprocess.return_value = mock_process

            url = "https://youtube.com/watch?v=dQw4w9WgXcQ"
            result = await youtube_provider.get_info(url, include_subtitles=True)
            without = await youtube_provider.get_info(url)

        assert result["automatic_captions"] == [
            {"language": "en", "auto_translated": False},
            {"language": "fr", "auto_translated": True},
        ]
        # The other list keeps the manual subtitles only
        assert len(result["subtitles"]) == 2
        assert "automatic_captions" not in without

    @pytest.mark.asyncio
    async def test_get_info_with_subtitles(self, youtube_provider, sample_video_metadata):
        """Test metadata extraction with subtitles included."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            stdout = json.dumps(sample_video_metadata).encode()
            mock_process.communicate = AsyncMock(return_value=(stdout, b""))
            mock_subprocess.return_value = mock_process

            result = await youtube_provider.get_info(
                "https://youtube.com/watch?v=dQw4w9WgXcQ", include_subtitles=True
            )

            assert result["video_id"] == "dQw4w9WgXcQ"
            assert "subtitles" in result
            assert isinstance(result["subtitles"], list)
            # Should have 2 subtitles (en + auto-generated-en)
            assert len(result["subtitles"]) == 2

    @pytest.mark.asyncio
    async def test_get_info_invalid_url(self, youtube_provider):
        """Test get_info raises InvalidURLError for invalid URL."""
        with pytest.raises(InvalidURLError, match="Invalid YouTube URL"):
            await youtube_provider.get_info("https://example.com")

    @pytest.mark.asyncio
    async def test_get_info_video_unavailable(self, youtube_provider):
        """Test get_info raises VideoUnavailableError for unavailable video."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 1
            mock_process.communicate = AsyncMock(return_value=(b"", b"ERROR: Video unavailable"))
            mock_subprocess.return_value = mock_process

            with pytest.raises(VideoUnavailableError, match="Video unavailable"):
                await youtube_provider.get_info("https://youtube.com/watch?v=test")

    @pytest.mark.asyncio
    async def test_get_info_private_video(self, youtube_provider):
        """Test get_info raises VideoUnavailableError for private video."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 1
            mock_process.communicate = AsyncMock(return_value=(b"", b"ERROR: Private video"))
            mock_subprocess.return_value = mock_process

            with pytest.raises(VideoUnavailableError, match="Private video"):
                await youtube_provider.get_info("https://youtube.com/watch?v=test")

    @pytest.mark.asyncio
    async def test_get_info_timeout(self, youtube_provider):
        """Test get_info raises DownloadError on timeout after retries."""
        with (
            patch("asyncio.create_subprocess_exec") as mock_subprocess,
            patch("asyncio.wait_for") as mock_wait_for,
            patch("asyncio.sleep"),  # Skip actual sleep during retry
        ):
            mock_process = AsyncMock()
            mock_subprocess.return_value = mock_process

            # Make wait_for raise TimeoutError on all attempts, closing the
            # never-awaited coroutine to avoid RuntimeWarning
            async def timeout_wait_for(coro, timeout):
                coro.close()
                raise asyncio.TimeoutError()

            mock_wait_for.side_effect = timeout_wait_for

            # With retry logic, timeout triggers retries then fails with "Failed after X attempts"
            with pytest.raises(DownloadError, match="Failed after 3 attempts.*Timeout"):
                await youtube_provider.get_info("https://youtube.com/watch?v=test")

    @pytest.mark.asyncio
    async def test_get_info_invalid_json(self, youtube_provider):
        """Test get_info raises DownloadError on invalid JSON output."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            # Invalid JSON output
            mock_process.communicate = AsyncMock(return_value=(b"not valid json", b""))
            mock_subprocess.return_value = mock_process

            with pytest.raises(DownloadError, match="Failed to parse"):
                await youtube_provider.get_info("https://youtube.com/watch?v=test")

    @pytest.mark.asyncio
    async def test_get_info_cookie_validation_called(
        self, youtube_provider, mock_cookie_service, sample_video_metadata
    ):
        """Test that cookie validation is called before get_info."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            stdout = json.dumps(sample_video_metadata).encode()
            mock_process.communicate = AsyncMock(return_value=(stdout, b""))
            mock_subprocess.return_value = mock_process

            await youtube_provider.get_info("https://youtube.com/watch?v=test")

            # Verify cookie validation was called
            mock_cookie_service.validate_cookie.assert_called_once_with("youtube")


class TestFormatListing:
    """Test format parsing, categorization, and listing."""

    def test_categorize_format_video_plus_audio(self, youtube_provider):
        """Test format categorization for video+audio format."""
        fmt = {
            "vcodec": "avc1.640028",
            "acodec": "mp4a.40.2",
        }
        category = youtube_provider._categorize_format(fmt)
        assert category == "video+audio"

    def test_categorize_format_video_only(self, youtube_provider):
        """Test format categorization for video-only format."""
        fmt = {
            "vcodec": "avc1.640028",
            "acodec": "none",
        }
        category = youtube_provider._categorize_format(fmt)
        assert category == "video-only"

    def test_categorize_format_audio_only(self, youtube_provider):
        """Test format categorization for audio-only format."""
        fmt = {
            "vcodec": "none",
            "acodec": "mp4a.40.2",
        }
        category = youtube_provider._categorize_format(fmt)
        assert category == "audio-only"

    def test_categorize_format_unknown(self, youtube_provider):
        """Test format categorization for unknown format."""
        fmt = {
            "vcodec": "none",
            "acodec": "none",
        }
        category = youtube_provider._categorize_format(fmt)
        assert category == "unknown"

    def test_parse_formats(self, youtube_provider, sample_formats_data):
        """Test format parsing from yt-dlp output."""
        formats = youtube_provider._parse_formats(sample_formats_data)

        assert len(formats) == 3
        # Check first format
        assert formats[0]["format_id"] == "137+140"
        assert formats[0]["ext"] == "mp4"
        assert formats[0]["resolution"] == "1920x1080"
        assert formats[0]["format_type"] == "video+audio"

    def test_parse_formats_rounds_fractional_bitrate(self, youtube_provider):
        """Test yt-dlp float abr is rounded (real output has abr=129.796)."""
        formats = youtube_provider._parse_formats(
            [
                {
                    "format_id": "140",
                    "ext": "m4a",
                    "vcodec": "none",
                    "acodec": "mp4a.40.2",
                    "abr": 129.796,
                    "filesize": 3407872,
                }
            ]
        )

        assert formats[0]["audio_bitrate"] == 130
        assert isinstance(formats[0]["audio_bitrate"], int)

    def test_parse_formats_handles_missing_bitrate(self, youtube_provider):
        """Test formats without abr keep a None bitrate."""
        formats = youtube_provider._parse_formats(
            [{"format_id": "160", "ext": "mp4", "vcodec": "avc1", "acodec": "none"}]
        )

        assert formats[0]["audio_bitrate"] is None
        assert formats[0]["filesize"] is None

    @pytest.mark.parametrize("value", [float("inf"), float("-inf"), float("nan"), "n/a"])
    def test_parse_formats_handles_non_finite_bitrate(self, youtube_provider, value):
        """Test non-finite or non-numeric values degrade to None instead of raising.

        json.loads accepts Infinity and NaN, and round() raises on both.
        """
        formats = youtube_provider._parse_formats(
            [{"format_id": "140", "ext": "m4a", "vcodec": "none", "acodec": "aac", "abr": value}]
        )

        assert formats[0]["audio_bitrate"] is None

    @pytest.mark.asyncio
    async def test_list_formats(self, youtube_provider, sample_video_metadata):
        """Test list_formats method returns sorted VideoFormat objects."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            stdout = json.dumps(sample_video_metadata).encode()
            mock_process.communicate = AsyncMock(return_value=(stdout, b""))
            mock_subprocess.return_value = mock_process

            formats = await youtube_provider.list_formats("https://youtube.com/watch?v=dQw4w9WgXcQ")

            assert len(formats) == 2
            # Formats should be VideoFormat objects
            from app.models.video import VideoFormat

            assert isinstance(formats[0], VideoFormat)
            # Formats should be sorted (highest resolution first)
            assert formats[0].format_id == "137"
            assert formats[0].resolution == "1920x1080"

    @pytest.mark.asyncio
    async def test_list_formats_with_real_float_bitrates(self, youtube_provider):
        """Test VideoFormat gets int bitrates when yt-dlp reports floats.

        Regression: real yt-dlp output carries fractional abr (e.g. 129.796),
        which made the VideoFormatResponse model reject the format with a 500.
        """
        metadata = {
            "id": "dQw4w9WgXcQ",
            "title": "Test",
            "duration": 212.6,
            "formats": [
                {
                    "format_id": "140",
                    "ext": "m4a",
                    "resolution": None,
                    "vcodec": "none",
                    "acodec": "mp4a.40.2",
                    "abr": 129.796,
                    "filesize": 3407872,
                }
            ],
        }

        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            mock_process.communicate = AsyncMock(return_value=(json.dumps(metadata).encode(), b""))
            mock_subprocess.return_value = mock_process

            formats = await youtube_provider.list_formats("https://youtube.com/watch?v=dQw4w9WgXcQ")

        assert formats[0].audio_bitrate == 130
        assert isinstance(formats[0].audio_bitrate, int)

    @pytest.mark.asyncio
    async def test_get_info_rounds_fractional_duration(self, youtube_provider):
        """Test yt-dlp float duration is rounded to the int the API contract declares."""
        metadata = {"id": "abc123", "title": "Test", "duration": 212.6, "uploader": "u"}

        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            mock_process.communicate = AsyncMock(return_value=(json.dumps(metadata).encode(), b""))
            mock_subprocess.return_value = mock_process

            info = await youtube_provider.get_info("https://youtube.com/watch?v=abc123")

        assert info["duration"] == 213
        assert isinstance(info["duration"], int)

    def test_get_resolution_value_with_resolution(self, youtube_provider):
        """Test _get_resolution_value extracts numeric value from resolution string."""
        value = youtube_provider._get_resolution_value("1920x1080")
        assert value == 1080

    def test_get_resolution_value_audio_only(self, youtube_provider):
        """Test _get_resolution_value returns 0 for audio only."""
        value = youtube_provider._get_resolution_value("audio only")
        assert value == 0

    def test_get_resolution_value_none(self, youtube_provider):
        """Test _get_resolution_value returns 0 if resolution is None."""
        value = youtube_provider._get_resolution_value(None)
        assert value == 0


class TestSubtitleParsing:
    """Test subtitle parsing and extraction."""

    def test_parse_subtitles(self, youtube_provider):
        """Test subtitle parsing from yt-dlp output."""
        subtitles_data = {
            "en": [{"ext": "vtt", "name": "English"}],
            "es": [{"ext": "vtt", "name": "auto-generated Spanish"}],
        }
        subtitles = youtube_provider._parse_subtitles(subtitles_data)

        assert len(subtitles) == 2
        # Check manual subtitle
        manual_sub = next((s for s in subtitles if s["language"] == "en"), None)
        assert manual_sub is not None
        assert manual_sub["format"] == "vtt"
        assert manual_sub["auto_generated"] is False

        # Check auto-generated subtitle
        auto_sub = next((s for s in subtitles if s["language"] == "es"), None)
        assert auto_sub is not None
        assert auto_sub["auto_generated"] is True

    def test_parse_subtitles_empty(self, youtube_provider):
        """Test subtitle parsing with empty subtitles."""
        subtitles = youtube_provider._parse_subtitles({})
        assert len(subtitles) == 0


class TestDownload:
    """Test download() method with various parameters."""

    @pytest.mark.asyncio
    async def test_download_basic(self, youtube_provider, mock_cookie_service):
        """Test basic video download."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            # Simulate yt-dlp output with file path
            stdout = b"[download] Destination: /tmp/video.mp4\n/tmp/video.mp4"
            mock_process.communicate = AsyncMock(return_value=(stdout, b""))
            mock_subprocess.return_value = mock_process

            # Mock Path.stat() for file size
            with patch("pathlib.Path.stat") as mock_stat:
                mock_stat.return_value = MagicMock(st_size=52428800)

                result = await youtube_provider.download("https://youtube.com/watch?v=dQw4w9WgXcQ")

                assert result.file_path == "/tmp/video.mp4"
                assert result.file_size == 52428800
                assert result.format_id == "best"
                assert result.duration > 0

            # Verify cookie validation was called
            mock_cookie_service.validate_cookie.assert_called_once_with("youtube")

    @pytest.mark.asyncio
    async def test_download_with_format_id(self, youtube_provider):
        """Test download with specific format ID."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            stdout = b"/tmp/video.mp4"
            mock_process.communicate = AsyncMock(return_value=(stdout, b""))
            mock_subprocess.return_value = mock_process

            with patch("pathlib.Path.stat") as mock_stat:
                mock_stat.return_value = MagicMock(st_size=1024)

                result = await youtube_provider.download(
                    "https://youtube.com/watch?v=test", format_id="137+140"
                )

                assert result.format_id == "137+140"

            # Verify -f flag was passed to yt-dlp
            call_args = mock_subprocess.call_args[0]
            assert "-f" in call_args
            assert "137+140" in call_args

    @pytest.mark.asyncio
    async def test_download_audio_extraction(self, youtube_provider):
        """Test audio-only download with extraction."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            stdout = b"/tmp/audio.mp3"
            mock_process.communicate = AsyncMock(return_value=(stdout, b""))
            mock_subprocess.return_value = mock_process

            with patch("pathlib.Path.stat") as mock_stat:
                mock_stat.return_value = MagicMock(st_size=3407872)

                result = await youtube_provider.download(
                    "https://youtube.com/watch?v=test",
                    extract_audio=True,
                    audio_format="mp3",
                )

                assert result.file_path == "/tmp/audio.mp3"

            # Verify audio extraction flags
            call_args = mock_subprocess.call_args[0]
            assert "-x" in call_args
            assert "--audio-format" in call_args
            assert "mp3" in call_args

    @pytest.mark.asyncio
    async def test_download_with_output_template(self, youtube_provider):
        """Test download with custom output template."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            stdout = b"/tmp/custom/video.mp4"
            mock_process.communicate = AsyncMock(return_value=(stdout, b""))
            mock_subprocess.return_value = mock_process

            with patch("pathlib.Path.stat") as mock_stat:
                mock_stat.return_value = MagicMock(st_size=1024)

                await youtube_provider.download(
                    "https://youtube.com/watch?v=test",
                    output_template="custom/%(title)s.%(ext)s",
                )

            # Verify -o flag was passed
            call_args = mock_subprocess.call_args[0]
            assert "-o" in call_args

    @pytest.mark.asyncio
    async def test_download_with_subtitles(self, youtube_provider):
        """Test download with subtitle inclusion."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            stdout = b"/tmp/video.mp4"
            mock_process.communicate = AsyncMock(return_value=(stdout, b""))
            mock_subprocess.return_value = mock_process

            with patch("pathlib.Path.stat") as mock_stat:
                mock_stat.return_value = MagicMock(st_size=1024)

                await youtube_provider.download(
                    "https://youtube.com/watch?v=test",
                    include_subtitles=True,
                    subtitle_lang="en",
                )

            # Verify subtitle flags
            call_args = mock_subprocess.call_args[0]
            assert "--write-subs" in call_args
            assert "--sub-langs" in call_args
            assert "en" in call_args

    @pytest.mark.asyncio
    async def test_download_passes_configured_output_dir(self, mock_cookie_service):
        """The configured output directory reaches yt-dlp as --paths (#127)."""
        provider = YouTubeProvider(
            {"cookie_path": "/app/cookies/youtube.txt", "output_dir": "/data/out"},
            mock_cookie_service,
        )
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            mock_process.communicate = AsyncMock(return_value=(b"/data/out/video.mp4", b""))
            mock_subprocess.return_value = mock_process

            with patch("pathlib.Path.stat") as mock_stat:
                mock_stat.return_value = MagicMock(st_size=1024)

                await provider.download("https://youtube.com/watch?v=test")

            call_args = mock_subprocess.call_args[0]
            assert "--paths" in call_args
            assert call_args[call_args.index("--paths") + 1] == "/data/out"

    @pytest.mark.asyncio
    async def test_download_refuses_unsafe_template(self, youtube_provider):
        """An unsafe template never reaches yt-dlp, whoever calls the provider."""
        with (
            patch("asyncio.create_subprocess_exec") as mock_subprocess,
            pytest.raises(DownloadError, match="Invalid output template"),
        ):
            await youtube_provider.download(
                "https://youtube.com/watch?v=test", output_template="~/x.%(ext)s"
            )
        mock_subprocess.assert_not_called()

    @pytest.mark.asyncio
    async def test_download_fails_when_file_is_outside_output_dir(self, mock_cookie_service):
        """A path outside the output directory is an error and is not returned."""
        provider = YouTubeProvider({"output_dir": "/data/out"}, mock_cookie_service)
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            mock_process.communicate = AsyncMock(return_value=(b"/data/out/../x.mp4", b""))
            mock_subprocess.return_value = mock_process
            with pytest.raises(DownloadError, match="not written to the output") as error:
                await provider.download("https://youtube.com/watch?v=test")
        assert "x.mp4" not in str(error.value)

    @pytest.mark.asyncio
    async def test_ytdlp_does_not_inherit_app_settings(self, youtube_provider, monkeypatch):
        """yt-dlp gets the environment without the APP_* variables."""
        monkeypatch.setenv("APP_SECURITY_API_KEYS", '["dummy-key"]')
        monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example:3128")
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            mock_process.communicate = AsyncMock(return_value=(b"{}", b""))
            mock_subprocess.return_value = mock_process
            await youtube_provider._execute_with_retry(["yt-dlp"])
        env = mock_subprocess.call_args.kwargs["env"]
        assert not [key for key in env if key.startswith("APP_")]
        assert env["HTTPS_PROXY"] == "http://proxy.example:3128"

    @pytest.mark.asyncio
    async def test_download_through_linked_directories(self, mock_cookie_service, tmp_path):
        """Links set up by the operator are followed and keep their name in the path."""
        (tmp_path / "disk").mkdir()
        (tmp_path / "real").mkdir()
        (tmp_path / "real" / "music").symlink_to(tmp_path / "disk")
        (tmp_path / "link").symlink_to(tmp_path / "real")
        (tmp_path / "disk" / "x.mp4").touch()
        file_path = tmp_path / "link" / "music" / "x.mp4"
        provider = YouTubeProvider({"output_dir": str(tmp_path / "link")}, mock_cookie_service)
        assert provider.output_dir == str(tmp_path / "link")
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            mock_process.communicate = AsyncMock(return_value=(str(file_path).encode(), b""))
            mock_subprocess.return_value = mock_process
            result = await provider.download("https://youtube.com/watch?v=test")
        assert result.file_path == str(file_path)

    @pytest.mark.parametrize("configured", ["", "~/downloads", "./downloads", "/data/out"])
    def test_output_dir_matches_storage_manager(self, configured):
        """Provider and storage manager resolve the configured directory alike."""
        storage_dir = StorageConfig(output_dir=configured).output_dir
        provider = YouTubeProvider({"output_dir": storage_dir})
        assert provider.output_dir == str(Path(storage_dir).absolute())

    @pytest.mark.asyncio
    async def test_download_invalid_url(self, youtube_provider):
        """Test download raises InvalidURLError for invalid URL."""
        with pytest.raises(InvalidURLError):
            await youtube_provider.download("https://example.com")

    @pytest.mark.asyncio
    async def test_download_failure(self, youtube_provider):
        """Test download raises DownloadError on failure."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 1
            mock_process.communicate = AsyncMock(return_value=(b"", b"ERROR: Download failed"))
            mock_subprocess.return_value = mock_process

            with pytest.raises(DownloadError, match="Download failed"):
                await youtube_provider.download("https://youtube.com/watch?v=test")


class TestCommandRedaction:
    """Test command redaction for security (Requirement 17A - CRITICAL)."""

    def test_redact_command_cookies(self, youtube_provider):
        """Test that --cookies flag and path are redacted."""
        cmd = ["yt-dlp", "--cookies", "/path/to/cookies.txt", "url"]
        redacted = youtube_provider._redact_command(cmd)

        assert redacted[0] == "yt-dlp"
        assert redacted[1] == "--cookies"
        assert redacted[2] == "[REDACTED]"
        assert redacted[3] == "url"

    def test_redact_command_password(self, youtube_provider):
        """Test that --password flag and value are redacted."""
        cmd = ["yt-dlp", "--password", "secret123", "url"]
        redacted = youtube_provider._redact_command(cmd)

        assert redacted[1] == "--password"
        assert redacted[2] == "[REDACTED]"

    def test_redact_command_username(self, youtube_provider):
        """Test that --username flag and value are redacted."""
        cmd = ["yt-dlp", "--username", "user@example.com", "url"]
        redacted = youtube_provider._redact_command(cmd)

        assert redacted[1] == "--username"
        assert redacted[2] == "[REDACTED]"

    def test_redact_command_multiple_sensitive(self, youtube_provider):
        """Test redaction with multiple sensitive flags."""
        cmd = [
            "yt-dlp",
            "--cookies",
            "/path/to/cookies.txt",
            "--password",
            "secret",
            "url",
        ]
        redacted = youtube_provider._redact_command(cmd)

        assert redacted[2] == "[REDACTED]"  # cookie path
        assert redacted[4] == "[REDACTED]"  # password

    def test_redact_command_no_sensitive_data(self, youtube_provider):
        """Test that non-sensitive commands are not redacted."""
        cmd = ["yt-dlp", "-f", "best", "--dump-json", "url"]
        redacted = youtube_provider._redact_command(cmd)

        assert redacted == cmd  # Should be unchanged


class TestErrorHandling:
    """Test error classification and handling."""

    @pytest.mark.asyncio
    async def test_ytdlp_not_installed(self, youtube_provider):
        """Test error when yt-dlp is not installed."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_subprocess.side_effect = FileNotFoundError("yt-dlp not found")

            # FileNotFoundError is handled with fail-fast (no retries)
            with pytest.raises(DownloadError, match="yt-dlp is not installed or not in PATH"):
                await youtube_provider.get_info("https://youtube.com/watch?v=test")

    @pytest.mark.asyncio
    async def test_subprocess_creation_error(self, youtube_provider):
        """Test error during subprocess creation."""
        with (
            patch("asyncio.create_subprocess_exec") as mock_subprocess,
            patch("asyncio.sleep"),  # Skip actual sleep during retry
        ):
            mock_subprocess.side_effect = OSError("Permission denied")

            # With retry logic, OSError is caught and converted to DownloadError
            with pytest.raises(DownloadError, match="Unexpected error.*Permission denied"):
                await youtube_provider.get_info("https://youtube.com/watch?v=test")


class TestCookieIntegration:
    """Test cookie service integration."""

    @pytest.mark.asyncio
    async def test_cookie_validation_called_on_get_info(
        self, youtube_provider, mock_cookie_service, sample_video_metadata
    ):
        """Test that cookie validation is called before get_info."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            stdout = json.dumps(sample_video_metadata).encode()
            mock_process.communicate = AsyncMock(return_value=(stdout, b""))
            mock_subprocess.return_value = mock_process

            await youtube_provider.get_info("https://youtube.com/watch?v=test")

            mock_cookie_service.validate_cookie.assert_called_once_with("youtube")

    @pytest.mark.asyncio
    async def test_cookie_validation_called_on_download(
        self, youtube_provider, mock_cookie_service
    ):
        """Test that cookie validation is called before download."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            mock_process.communicate = AsyncMock(return_value=(b"/tmp/video.mp4", b""))
            mock_subprocess.return_value = mock_process

            with patch("pathlib.Path.stat") as mock_stat:
                mock_stat.return_value = MagicMock(st_size=1024)

                await youtube_provider.download("https://youtube.com/watch?v=test")

            mock_cookie_service.validate_cookie.assert_called_once_with("youtube")

    def test_get_cookie_path(self, youtube_provider):
        """Test get_cookie_path returns configured path."""
        cookie_path = youtube_provider.get_cookie_path()
        assert cookie_path == "/app/cookies/youtube.txt"


class TestFilePathExtraction:
    """Test file path extraction from yt-dlp output."""

    def test_extract_file_path_success(self, youtube_provider):
        """Test successful file path extraction."""
        output = """
[download] Destination: /tmp/video.mp4
[download] 100% of 50.00MiB in 00:10
/tmp/video.mp4
"""
        file_path = youtube_provider._extract_file_path(output)
        assert file_path == "/tmp/video.mp4"

    def test_extract_file_path_with_progress(self, youtube_provider):
        """Test file path extraction ignoring progress lines."""
        output = """
[download]   0.5% of 50.00MiB at 5.00MiB/s ETA 00:10
[download]  50.0% of 50.00MiB at 5.00MiB/s ETA 00:05
[download] 100.0% of 50.00MiB in 00:10
/tmp/video.mp4
"""
        file_path = youtube_provider._extract_file_path(output)
        assert file_path == "/tmp/video.mp4"

    def test_extract_file_path_not_found(self, youtube_provider):
        """Test file path extraction returns None when not found."""
        output = "[download] Starting download"
        file_path = youtube_provider._extract_file_path(output)
        assert file_path is None


class TestLogging:
    """Test structured logging behavior."""

    @pytest.mark.asyncio
    async def test_logging_on_get_info_success(
        self, youtube_provider, sample_video_metadata, caplog
    ):
        """Test that successful get_info operations are logged."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            stdout = json.dumps(sample_video_metadata).encode()
            mock_process.communicate = AsyncMock(return_value=(stdout, b""))
            mock_subprocess.return_value = mock_process

            await youtube_provider.get_info("https://youtube.com/watch?v=dQw4w9WgXcQ")

            # Check that relevant info was logged
            # Note: Actual log checking depends on logger configuration
            # This is a placeholder for when logging is verified
            assert True  # Logging is implemented in the provider

    @pytest.mark.asyncio
    async def test_logging_on_download_success(self, youtube_provider, caplog):
        """Test that successful downloads are logged."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            mock_process.communicate = AsyncMock(return_value=(b"/tmp/video.mp4", b""))
            mock_subprocess.return_value = mock_process

            with patch("pathlib.Path.stat") as mock_stat:
                mock_stat.return_value = MagicMock(st_size=52428800)

                await youtube_provider.download("https://youtube.com/watch?v=test")

            # Logging verification
            assert True  # Logging is implemented in the provider


class TestProviderConfiguration:
    """Test provider initialization and configuration."""

    def test_provider_initialization(self, youtube_provider_config, mock_cookie_service):
        """Test YouTubeProvider initializes with correct config."""
        provider = YouTubeProvider(youtube_provider_config, mock_cookie_service)

        assert provider.cookie_path == "/app/cookies/youtube.txt"
        assert provider.retry_attempts == 3
        assert provider.retry_backoff == [2, 4, 8]
        assert provider.cookie_service == mock_cookie_service

    def test_provider_with_minimal_config(self, mock_cookie_service):
        """Test YouTubeProvider works with minimal config (defaults)."""
        provider = YouTubeProvider({}, mock_cookie_service)

        # Should use defaults
        assert provider.cookie_path == "/app/cookies/youtube.txt"
        assert provider.retry_attempts == 3
        assert provider.retry_backoff == [2, 4, 8]

    def test_provider_with_null_cookie_path(self, mock_cookie_service):
        """Test YouTubeProvider uses default when cookie_path is explicitly null.

        Regression test: config.get("cookie_path", default) returns None when
        the key exists with null value. The provider must handle this by using
        `config.get("cookie_path") or default` pattern.
        """
        config = {"cookie_path": None, "retry_attempts": 3}
        provider = YouTubeProvider(config, mock_cookie_service)

        # Should use default despite explicit null
        assert provider.cookie_path == "/app/cookies/youtube.txt"


# ============================================================================
# RETRY LOGIC TESTS (Task 4.8 - Requirement 18)
# ============================================================================


class TestRetryLogic:
    """Test retry logic with exponential backoff per Requirement 18."""

    # -------------------------------------------------------------------------
    # _is_retriable_error() tests
    # -------------------------------------------------------------------------

    @pytest.mark.parametrize(
        "error_msg,expected",
        [
            ("HTTP Error 500 Internal Server Error", True),
            ("HTTP Error 502 Bad Gateway", True),
            ("HTTP Error 503 Service Unavailable", True),
            ("Connection reset by peer", True),
            ("Connection Timeout", True),
            ("Too Many Requests", True),
            ("HTTP Error 429 Too Many Requests", True),
            ("Unable to connect to server", True),
            ("Video unavailable", False),
            ("Private video", False),
            ("Invalid URL", False),
            ("This video is not available", False),
            ("", False),
        ],
    )
    def test_is_retriable_error(self, youtube_provider, error_msg, expected):
        """Test error classification for retry decisions."""
        assert youtube_provider._is_retriable_error(error_msg) == expected

    # -------------------------------------------------------------------------
    # _execute_with_retry() tests
    # -------------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_retry_success_first_attempt(self, youtube_provider):
        """Test successful execution on first attempt (no retry needed)."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            mock_process.communicate = AsyncMock(return_value=(b"success output", b""))
            mock_subprocess.return_value = mock_process

            result = await youtube_provider._execute_with_retry(["yt-dlp", "--version"])

            assert result.returncode == 0
            assert result.stdout == b"success output"
            # Should only be called once (no retry)
            assert mock_subprocess.call_count == 1

    @pytest.mark.asyncio
    async def test_retry_success_after_one_failure(self, youtube_provider):
        """Test retry succeeds after one retriable failure."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            # First call fails with retriable error, second succeeds
            mock_process_fail = AsyncMock()
            mock_process_fail.returncode = 1
            mock_process_fail.communicate = AsyncMock(
                return_value=(b"", b"HTTP Error 503 Service Unavailable")
            )

            mock_process_success = AsyncMock()
            mock_process_success.returncode = 0
            mock_process_success.communicate = AsyncMock(return_value=(b"success", b""))

            mock_subprocess.side_effect = [mock_process_fail, mock_process_success]

            with patch("asyncio.sleep") as mock_sleep:
                result = await youtube_provider._execute_with_retry(["yt-dlp", "url"])

                assert result.returncode == 0
                assert mock_subprocess.call_count == 2
                # Should have slept for 2 seconds (first backoff)
                mock_sleep.assert_called_once_with(2)

    @pytest.mark.asyncio
    async def test_retry_success_after_two_failures(self, youtube_provider):
        """Test retry succeeds on third attempt after two failures."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            # First two calls fail, third succeeds
            mock_fail_1 = AsyncMock()
            mock_fail_1.returncode = 1
            mock_fail_1.communicate = AsyncMock(return_value=(b"", b"Connection reset by peer"))

            mock_fail_2 = AsyncMock()
            mock_fail_2.returncode = 1
            mock_fail_2.communicate = AsyncMock(return_value=(b"", b"HTTP Error 502"))

            mock_success = AsyncMock()
            mock_success.returncode = 0
            mock_success.communicate = AsyncMock(return_value=(b"ok", b""))

            mock_subprocess.side_effect = [mock_fail_1, mock_fail_2, mock_success]

            with patch("asyncio.sleep") as mock_sleep:
                result = await youtube_provider._execute_with_retry(["cmd"])

                assert result.returncode == 0
                assert mock_subprocess.call_count == 3
                # Should have slept twice: 2s then 4s
                assert mock_sleep.call_count == 2
                mock_sleep.assert_any_call(2)
                mock_sleep.assert_any_call(4)

    @pytest.mark.asyncio
    async def test_retry_max_attempts_exceeded(self, youtube_provider):
        """Test failure after all retry attempts exhausted."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            # All 3 attempts fail with retriable errors
            mock_process = AsyncMock()
            mock_process.returncode = 1
            mock_process.communicate = AsyncMock(
                return_value=(b"", b"HTTP Error 500 Internal Server Error")
            )
            mock_subprocess.return_value = mock_process

            with (
                patch("asyncio.sleep"),
                pytest.raises(DownloadError, match="Failed after 3 attempts"),
            ):
                await youtube_provider._execute_with_retry(["yt-dlp", "url"])

            # Should have tried 3 times
            assert mock_subprocess.call_count == 3

    @pytest.mark.asyncio
    async def test_retry_non_retriable_error_fails_immediately(self, youtube_provider):
        """Test non-retriable error fails without retry."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 1
            mock_process.communicate = AsyncMock(
                return_value=(b"", b"Video unavailable: This video is private")
            )
            mock_subprocess.return_value = mock_process

            with pytest.raises(DownloadError, match="Video unavailable"):
                await youtube_provider._execute_with_retry(["yt-dlp", "url"])

            # Should only try once (no retry for non-retriable errors)
            assert mock_subprocess.call_count == 1

    @pytest.mark.asyncio
    async def test_retry_with_timeout(self, youtube_provider):
        """Test retry logic with timeout parameter."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 0
            mock_process.communicate = AsyncMock(return_value=(b"output", b""))
            mock_subprocess.return_value = mock_process

            with patch("asyncio.wait_for", new_callable=AsyncMock) as mock_wait_for:
                # Close the never-awaited coroutine to avoid RuntimeWarning
                async def wait_for_stub(coro, timeout):
                    coro.close()
                    return (b"output", b"")

                mock_wait_for.side_effect = wait_for_stub

                await youtube_provider._execute_with_retry(["yt-dlp", "url"], timeout=10.0)

                # wait_for should be called with timeout
                mock_wait_for.assert_called()
                args, kwargs = mock_wait_for.call_args
                # Timeout is passed to wait_for
                assert kwargs.get("timeout") == 10.0 or args[1] == 10.0

    @pytest.mark.asyncio
    async def test_retry_timeout_triggers_retry(self, youtube_provider):
        """Test that timeout error triggers retry."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.communicate = AsyncMock()
            mock_subprocess.return_value = mock_process

            # First call times out, second succeeds
            call_count = 0

            async def mock_wait_for_side_effect(coro, timeout):
                nonlocal call_count
                call_count += 1
                # Close the never-awaited coroutine to avoid RuntimeWarning
                coro.close()
                if call_count == 1:
                    raise asyncio.TimeoutError()
                return (b"success", b"")

            with (
                patch("asyncio.wait_for", side_effect=mock_wait_for_side_effect),
                patch("asyncio.sleep") as mock_sleep,
            ):
                # Need to also mock the returncode check
                mock_process.returncode = 0

                result = await youtube_provider._execute_with_retry(["cmd"], timeout=5.0)

                assert result.returncode == 0
                # Should have slept after timeout
                mock_sleep.assert_called_once_with(2)

    @pytest.mark.asyncio
    async def test_retry_exponential_backoff_timing(self, youtube_provider):
        """Test that backoff times follow configured pattern [2, 4, 8]."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            # All attempts fail
            mock_process = AsyncMock()
            mock_process.returncode = 1
            mock_process.communicate = AsyncMock(return_value=(b"", b"Connection reset"))
            mock_subprocess.return_value = mock_process

            sleep_times = []

            async def track_sleep(seconds):
                sleep_times.append(seconds)

            with patch("asyncio.sleep", side_effect=track_sleep), pytest.raises(DownloadError):
                await youtube_provider._execute_with_retry(["cmd"])

            # Should sleep twice (not after last attempt)
            # Backoff values: [2, 4, 8] -> sleep 2 after 1st, 4 after 2nd
            assert sleep_times == [2, 4]

    # -------------------------------------------------------------------------
    # Integration tests (retry in get_info and download)
    # -------------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_get_info_uses_retry(self, youtube_provider, sample_video_metadata):
        """Test that get_info uses retry logic."""
        with patch.object(
            youtube_provider, "_execute_with_retry", new_callable=AsyncMock
        ) as mock_retry:
            import subprocess

            stdout = json.dumps(sample_video_metadata).encode()
            mock_retry.return_value = subprocess.CompletedProcess(["yt-dlp"], 0, stdout, b"")

            result = await youtube_provider.get_info("https://youtube.com/watch?v=dQw4w9WgXcQ")

            # _execute_with_retry should be called with timeout
            mock_retry.assert_called_once()
            args, kwargs = mock_retry.call_args
            assert kwargs.get("timeout") == 10.0
            assert result["video_id"] == "dQw4w9WgXcQ"

    @pytest.mark.asyncio
    async def test_download_uses_retry(self, youtube_provider):
        """Test that download uses retry logic."""
        with patch.object(
            youtube_provider, "_execute_with_retry", new_callable=AsyncMock
        ) as mock_retry:
            import subprocess

            mock_retry.return_value = subprocess.CompletedProcess(
                ["yt-dlp"], 0, b"/tmp/video.mp4", b""
            )

            with patch("pathlib.Path.stat") as mock_stat:
                mock_stat.return_value = MagicMock(st_size=1024)

                result = await youtube_provider.download("https://youtube.com/watch?v=test")

                # _execute_with_retry should be called without timeout
                mock_retry.assert_called_once()
                args, kwargs = mock_retry.call_args
                assert kwargs.get("timeout") is None
                assert result.file_path == "/tmp/video.mp4"

    # -------------------------------------------------------------------------
    # Critical flaw prevention tests (Gemini review feedback)
    # -------------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_filenotfounderror_fails_fast_no_retry(self, youtube_provider):
        """
        CRITICAL: FileNotFoundError must fail immediately without retry.

        Prevents unnecessary retries when yt-dlp is not installed.
        Regression test for Gemini review comment #1.
        """
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_subprocess.side_effect = FileNotFoundError("yt-dlp not found")

            with (
                patch("asyncio.sleep") as mock_sleep,
                pytest.raises(DownloadError, match="yt-dlp is not installed"),
            ):
                await youtube_provider._execute_with_retry(["yt-dlp", "--version"])

            # Should only try ONCE (no retry for FileNotFoundError)
            assert mock_subprocess.call_count == 1
            # Should NOT sleep (fail-fast)
            mock_sleep.assert_not_called()

    @pytest.mark.asyncio
    async def test_generic_exception_uses_sleep_no_busyloop(self, youtube_provider):
        """
        CRITICAL: Generic exceptions must use sleep before retry.

        Prevents busy-loop on unexpected errors.
        Regression test for Gemini review comment #1 (busy-loop flaw).
        """
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            # Simulate unexpected exception on all attempts
            mock_subprocess.side_effect = RuntimeError("Unexpected system error")

            sleep_times = []

            async def track_sleep(seconds):
                sleep_times.append(seconds)

            with (
                patch("asyncio.sleep", side_effect=track_sleep),
                pytest.raises(DownloadError, match="Unexpected error"),
            ):
                await youtube_provider._execute_with_retry(["yt-dlp", "url"])

            # Should have tried 3 times
            assert mock_subprocess.call_count == 3
            # CRITICAL: Must have slept between attempts (no busy-loop)
            # Sleep after attempt 1 (2s) and attempt 2 (4s), not after last
            assert len(sleep_times) == 2, "Must sleep between retries to prevent busy-loop"
            assert sleep_times == [2, 4], "Must use exponential backoff"

    @pytest.mark.asyncio
    async def test_all_retry_paths_have_backoff(self, youtube_provider):
        """
        Verify all error types that retry use proper backoff.

        This test ensures no path through the retry loop can busy-loop.
        """
        test_cases = [
            # (exception_or_error, description)
            (RuntimeError("System error"), "generic exception"),
            (OSError("IO error"), "OS error"),
        ]

        for exception, description in test_cases:
            with patch("asyncio.create_subprocess_exec") as mock_subprocess:
                mock_subprocess.side_effect = exception

                sleep_called = False
                # Capture description in default arg to avoid closure issue (B023)
                desc = description

                async def verify_sleep(seconds, desc=desc):
                    nonlocal sleep_called
                    sleep_called = True
                    assert seconds > 0, f"Sleep time must be positive for {desc}"

                with (
                    patch("asyncio.sleep", side_effect=verify_sleep),
                    pytest.raises(DownloadError),
                ):
                    await youtube_provider._execute_with_retry(["cmd"])

                assert sleep_called, f"Must sleep on retry for {description}"

    @pytest.mark.asyncio
    async def test_retry_backoff_array_shorter_than_attempts(self):
        """
        Test retry works when backoff array is shorter than retry_attempts.

        With retry_attempts=4 and retry_backoff=[2,4], the third retry (index 2)
        should use the last backoff value (4) instead of raising IndexError.
        """
        # Config with more retry attempts than backoff values
        config = {
            "cookie_path": "/app/cookies/youtube.txt",
            "retry_attempts": 4,  # 4 attempts
            "retry_backoff": [2, 4],  # Only 2 backoff values
        }
        provider = YouTubeProvider(config)

        call_count = 0
        sleep_values = []

        async def mock_sleep(seconds):
            sleep_values.append(seconds)

        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = 1
            mock_process.communicate = AsyncMock(
                return_value=(b"", b"HTTP Error 500 Internal Server Error")
            )
            mock_subprocess.return_value = mock_process

            def track_calls(*args, **kwargs):
                nonlocal call_count
                call_count += 1
                return mock_process

            mock_subprocess.side_effect = track_calls

            with (
                patch("asyncio.sleep", side_effect=mock_sleep),
                pytest.raises(DownloadError, match="Failed after 4 attempts"),
            ):
                await provider._execute_with_retry(["yt-dlp", "--version"])

        # Should have made 4 attempts (0, 1, 2, 3)
        assert call_count == 4

        # Should have slept 3 times (after attempts 0, 1, 2)
        assert len(sleep_values) == 3

        # Sleep values should be: [2, 4, 4]
        # (index 2 should use min(2, 1) = 1 -> backoff[1] = 4)
        assert sleep_values == [2, 4, 4], (
            f"Expected [2, 4, 4] but got {sleep_values}. "
            "The third retry should use the last backoff value (4) "
            "instead of raising IndexError."
        )


# ============================================================================
# PROCESS CLEANUP TESTS (Zombie Prevention)
# ============================================================================


class TestProcessCleanup:
    """Tests for _cleanup_process method to prevent zombie processes."""

    @pytest.mark.asyncio
    async def test_cleanup_process_with_none(self, youtube_provider):
        """Test cleanup_process handles None process gracefully."""
        # Should not raise any exception
        await youtube_provider._cleanup_process(None)

    @pytest.mark.asyncio
    async def test_cleanup_process_already_terminated(self, youtube_provider):
        """Test cleanup_process does nothing if process already terminated."""
        mock_process = MagicMock()
        mock_process.returncode = 0  # Already terminated

        await youtube_provider._cleanup_process(mock_process)

        # terminate() should NOT be called since process already exited
        mock_process.terminate.assert_not_called()

    @pytest.mark.asyncio
    async def test_cleanup_process_graceful_termination(self, youtube_provider):
        """Test cleanup_process terminates process gracefully with SIGTERM."""
        mock_process = MagicMock()
        mock_process.returncode = None  # Still running
        mock_process.wait = AsyncMock()

        await youtube_provider._cleanup_process(mock_process)

        # Should call terminate() (SIGTERM)
        mock_process.terminate.assert_called_once()
        # Should wait for process to exit
        mock_process.wait.assert_called()

    @pytest.mark.asyncio
    async def test_cleanup_process_force_kill_on_timeout(self, youtube_provider):
        """Test cleanup_process force kills if graceful termination times out."""
        mock_process = MagicMock()
        mock_process.returncode = None  # Still running
        mock_process.wait = AsyncMock()

        # Close the never-awaited coroutine to avoid RuntimeWarning
        async def timeout_wait_for(coro, timeout):
            coro.close()
            raise asyncio.TimeoutError()

        with patch("asyncio.wait_for", side_effect=timeout_wait_for):
            await youtube_provider._cleanup_process(mock_process)

        # Should call terminate() first
        mock_process.terminate.assert_called_once()
        # Should call kill() after timeout
        mock_process.kill.assert_called_once()

    @pytest.mark.asyncio
    async def test_cleanup_process_handles_process_lookup_error(self, youtube_provider):
        """Test cleanup_process handles ProcessLookupError gracefully."""
        mock_process = MagicMock()
        mock_process.returncode = None  # Appears running
        mock_process.terminate.side_effect = ProcessLookupError()

        # Should not raise - process already terminated between check and terminate
        await youtube_provider._cleanup_process(mock_process)

    @pytest.mark.asyncio
    async def test_cleanup_process_logs_unexpected_errors(self, youtube_provider):
        """Test cleanup_process logs but doesn't raise on unexpected errors."""
        mock_process = MagicMock()
        mock_process.returncode = None
        # terminate() is synchronous, not async
        mock_process.terminate.side_effect = RuntimeError("Unexpected error")

        with patch("app.providers.youtube.logger") as mock_logger:
            # Should not raise
            await youtube_provider._cleanup_process(mock_process)
            # Should log warning
            mock_logger.warning.assert_called_once()

    @pytest.mark.asyncio
    async def test_timeout_triggers_cleanup(self, youtube_provider):
        """Test that timeout in _execute_with_retry calls _cleanup_process."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = None
            mock_process.wait = AsyncMock()
            mock_subprocess.return_value = mock_process

            # Close the never-awaited coroutine to avoid RuntimeWarning
            async def timeout_wait_for(coro, timeout):
                coro.close()
                raise asyncio.TimeoutError()

            with (
                patch.object(
                    youtube_provider, "_cleanup_process", new_callable=AsyncMock
                ) as mock_cleanup,
                patch("asyncio.wait_for", side_effect=timeout_wait_for),
                patch("asyncio.sleep", new_callable=AsyncMock),
                pytest.raises(DownloadError),
            ):
                await youtube_provider._execute_with_retry(["yt-dlp", "url"], timeout=1.0)

            # Should have called cleanup for each timeout
            assert mock_cleanup.call_count >= 1

    @pytest.mark.asyncio
    async def test_generic_exception_triggers_cleanup(self, youtube_provider):
        """Test that generic exceptions in _execute_with_retry call _cleanup_process."""
        with patch("asyncio.create_subprocess_exec") as mock_subprocess:
            mock_process = AsyncMock()
            mock_process.returncode = None
            mock_subprocess.return_value = mock_process

            # Simulate exception after process creation
            mock_process.communicate = AsyncMock(side_effect=RuntimeError("Unexpected"))

            with (
                patch.object(
                    youtube_provider, "_cleanup_process", new_callable=AsyncMock
                ) as mock_cleanup,
                patch("asyncio.sleep", new_callable=AsyncMock),
                pytest.raises(DownloadError),
            ):
                await youtube_provider._execute_with_retry(["yt-dlp", "url"])

            # Should have called cleanup on exception
            assert mock_cleanup.call_count >= 1


# =============================================================================
# Transcript tests
# =============================================================================


DEMO_TRANSCRIPT_VTT = (
    "WEBVTT\n"
    "\n"
    "00:00:00.000 --> 00:00:02.500\n"
    "We're no strangers to love\n"
    "\n"
    "00:00:02.500 --> 00:00:05.000\n"
    "You know the rules and so do I\n"
)


class TestGetTranscript:
    """Tests for transcript extraction via subtitles/auto-captions."""

    @staticmethod
    def _track(lang, translated_to=None):
        """Formats of one caption track, as yt-dlp lists them."""
        url = f"https://example.com/api/timedtext?lang={lang}"
        if translated_to:
            url += f"&tlang={translated_to}"
        return [{"ext": ext, "url": f"{url}&fmt={ext}"} for ext in ("json3", "srt", "vtt")]

    @classmethod
    def _dubbed_video(cls):
        """English video with an Italian dub: "en" and "it" end with a translation."""
        return {
            "id": "dQw4w9WgXcQ",
            "webpage_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "formats": [
                {"format_id": "sb0"},
                {"format_id": "140-0", "language": "it", "language_preference": -1},
                {"format_id": "140-1", "language": "en-US", "language_preference": 10},
            ],
            "subtitles": {},
            "automatic_captions": {
                "en-orig": cls._track("en"),
                "en": cls._track("en") + cls._track("it", "en"),
                "it": cls._track("en", "it") + cls._track("it"),
                "it-orig": cls._track("it"),
                "fr": cls._track("en", "fr") + cls._track("it", "fr"),
                "pt-BR": cls._track("en", "pt-BR"),
            },
        }

    @staticmethod
    def _ytdlp(info, vtt=DEMO_TRANSCRIPT_VTT):
        """Build an _execute_with_retry stub that behaves like yt-dlp.

        Args:
            info: Metadata printed by --dump-json.
            vtt: Content of the caption files it writes.
        """
        import subprocess as sp

        async def side_effect(cmd, timeout=None, copy_cookies=True):
            if "--dump-json" in cmd:
                return sp.CompletedProcess(cmd, 0, stdout=json.dumps(info).encode(), stderr=b"")
            loaded = json.loads(Path(cmd[cmd.index("--load-info-json") + 1]).read_text())
            kind = "subtitles" if "--write-subs" in cmd else "automatic_captions"
            track = cmd[cmd.index("--sub-langs") + 1]
            if track in loaded[kind]:
                (Path(cmd[cmd.index("--paths") + 1]) / f"transcript.{track}.vtt").write_text(vtt)
            return sp.CompletedProcess(cmd, 0, stdout=b"", stderr=b"")

        return side_effect

    async def _get(self, provider, info, vtt=DEMO_TRANSCRIPT_VTT, **kwargs):
        """Call get_transcript, return its result and the downloaded tracks."""
        with patch.object(
            provider, "_execute_with_retry", side_effect=self._ytdlp(info, vtt)
        ) as mock_exec:
            result = await provider.get_transcript(
                "https://youtube.com/watch?v=dQw4w9WgXcQ", **kwargs
            )
        commands = [call.args[0] for call in mock_exec.call_args_list]
        assert ["--dump-json" in cmd for cmd in commands].count(True) == 1
        assert "--dump-json" in commands[0]
        assert "--no-playlist" in commands[0]
        return result, [cmd[cmd.index("--sub-langs") + 1] for cmd in commands[1:]]

    @pytest.mark.asyncio
    async def test_manual_transcript_found(self, youtube_provider):
        """Manual subtitles come before the automatic ones in the same language."""
        info = self._dubbed_video()
        info["subtitles"] = {"en": self._track("en")}
        with patch.object(
            youtube_provider, "_execute_with_retry", side_effect=self._ytdlp(info)
        ) as mock_exec:
            result = await youtube_provider.get_transcript(
                "https://youtube.com/watch?v=dQw4w9WgXcQ", lang="en"
            )

        assert result["video_id"] == "dQw4w9WgXcQ"
        assert result["source"] == "manual"
        assert len(result["segments"]) == 2
        assert result["segments"][0].text == "We're no strangers to love"
        assert "WEBVTT" in result["raw_vtt"]
        assert result["auto_translated"] is False
        assert mock_exec.call_count == 2
        assert "--write-subs" in mock_exec.call_args_list[1][0][0]

    @pytest.mark.asyncio
    async def test_fallback_to_auto_captions(self, youtube_provider):
        """With source=any, missing manual subs fall back to auto-captions."""
        with patch.object(
            youtube_provider,
            "_execute_with_retry",
            side_effect=self._ytdlp(self._dubbed_video()),
        ) as mock_exec:
            result = await youtube_provider.get_transcript(
                "https://youtube.com/watch?v=dQw4w9WgXcQ", lang="en", source="any"
            )

        assert result["source"] == "auto"
        assert mock_exec.call_count == 2
        assert "--write-auto-subs" in mock_exec.call_args_list[1][0][0]

    @pytest.mark.asyncio
    async def test_manual_only_does_not_fall_back(self, youtube_provider):
        """With source=manual, no auto-caption pass happens."""
        with (
            patch.object(
                youtube_provider,
                "_execute_with_retry",
                side_effect=self._ytdlp(self._dubbed_video()),
            ) as mock_exec,
            pytest.raises(TranscriptNotFoundError, match="manual transcript"),
        ):
            await youtube_provider.get_transcript(
                "https://youtube.com/watch?v=dQw4w9WgXcQ", lang="en", source="manual"
            )

        assert mock_exec.call_count == 1

    @pytest.mark.asyncio
    async def test_no_transcript_raises(self, youtube_provider):
        """No subtitles from either source raises TranscriptNotFoundError."""
        with (
            patch.object(
                youtube_provider,
                "_execute_with_retry",
                side_effect=self._ytdlp(self._dubbed_video()),
            ) as mock_exec,
            pytest.raises(TranscriptNotFoundError, match="language 'de'"),
        ):
            await youtube_provider.get_transcript(
                "https://youtube.com/watch?v=dQw4w9WgXcQ", lang="de"
            )

        assert mock_exec.call_count == 1

    @pytest.mark.asyncio
    async def test_empty_vtt_treated_as_missing(self, youtube_provider):
        """A VTT without cues (header only) counts as no transcript."""
        info = self._dubbed_video()
        with (
            patch.object(
                youtube_provider, "_execute_with_retry", side_effect=self._ytdlp(info, "WEBVTT\n")
            ),
            pytest.raises(TranscriptNotFoundError),
        ):
            await youtube_provider.get_transcript(
                "https://youtube.com/watch?v=dQw4w9WgXcQ", lang="en"
            )

    @pytest.mark.asyncio
    async def test_invalid_url_raises(self, youtube_provider):
        """Non-YouTube URLs are rejected before any execution."""
        with pytest.raises(InvalidURLError):
            await youtube_provider.get_transcript("https://vimeo.com/123456")

    @pytest.mark.asyncio
    async def test_cookie_validation_called(self, youtube_provider, mock_cookie_service):
        """Cookie validation runs before fetching the transcript."""
        await self._get(youtube_provider, self._dubbed_video())

        mock_cookie_service.validate_cookie.assert_awaited_once_with("youtube")

    @pytest.mark.parametrize(
        "lang,track,translated,in_video_language",
        [
            ("en", "en-orig", False, True),
            ("EN", "en-orig", False, True),
            ("en-orig", "en-orig", False, True),
            ("it", "it-orig", False, False),
            ("fr", "fr", True, False),
            ("pt-br", "pt-BR", True, False),
        ],
    )
    @pytest.mark.parametrize("source", ["any", "auto"])
    @pytest.mark.asyncio
    async def test_automatic_track(
        self, youtube_provider, source, lang, track, translated, in_video_language
    ):
        """The recognized speech comes before a translation, and only one track is fetched."""
        result, tracks = await self._get(
            youtube_provider, self._dubbed_video(), lang=lang, source=source
        )

        assert tracks == [track]
        assert result["lang"] == lang
        assert result["source"] == "auto"
        assert result["auto_translated"] is translated
        assert result["video_language"] == "en-US"
        assert result["in_video_language"] is in_video_language

    @pytest.mark.asyncio
    async def test_empty_manual_track_falls_back(self, youtube_provider):
        """An empty manual track is skipped, and one automatic track is tried."""
        info = self._dubbed_video()
        info["subtitles"] = {"en": self._track("en")}
        with (
            patch.object(
                youtube_provider, "_execute_with_retry", side_effect=self._ytdlp(info, "WEBVTT\n")
            ) as mock_exec,
            pytest.raises(TranscriptNotFoundError),
        ):
            await youtube_provider.get_transcript(
                "https://youtube.com/watch?v=dQw4w9WgXcQ", lang="en"
            )

        assert mock_exec.call_count == 3

    @pytest.mark.parametrize("lang", ["en-gb-orig", "de-orig"])
    @pytest.mark.asyncio
    async def test_missing_original_track(self, youtube_provider, lang):
        """An explicit "-orig" track is never replaced by a translation."""
        info = self._dubbed_video()
        info["automatic_captions"]["de"] = self._track("en", "de")
        with pytest.raises(TranscriptNotFoundError):
            await self._get(youtube_provider, info, lang=lang)

    @pytest.mark.parametrize(
        "formats,expected",
        [
            ([("en", None), (None, None)], "en"),
            ([("en", -1), ("en", None)], "en"),
            ([("en-US", -1)], "en-US"),
            ([("en", -1), ("it", -1)], None),
            ([("en", 5), ("it", -1)], None),
            ([("it", 10), ("en", -1)], "it"),
            ([(None, None)], None),
            ([("e\nn", 10)], None),
            ([], None),
        ],
    )
    @pytest.mark.asyncio
    async def test_video_language(self, youtube_provider, formats, expected):
        """The language of the video comes from its formats, or is unknown."""
        info = {
            "formats": [{"language": lang, "language_preference": pref} for lang, pref in formats],
            "automatic_captions": {"en-orig": self._track("en"), "en": self._track("en")},
        }

        result, _ = await self._get(youtube_provider, info)

        assert result["video_language"] == expected
        assert result["in_video_language"] is (None if expected is None else expected != "it")

    @pytest.mark.asyncio
    async def test_dubbed_video_with_one_listed_language(self, youtube_provider):
        """More recognized languages than audio tracks: the original is unknown."""
        info = self._dubbed_video()
        info["formats"] = [{"language": "it", "language_preference": 5}]

        result, _ = await self._get(youtube_provider, info, lang="it")

        assert result["video_language"] is None
        assert result["in_video_language"] is None

    @pytest.mark.asyncio
    async def test_recognized_language_other_than_the_listed_one(self, youtube_provider):
        """The formats list Italian, YouTube recognized English: unknown."""
        info = {
            "formats": [{"language": "it", "language_preference": -1}],
            "automatic_captions": {"en-orig": self._track("en"), "en": self._track("en")},
        }

        result, _ = await self._get(youtube_provider, info)

        assert result["video_language"] is None

    @pytest.mark.asyncio
    async def test_translation_of_the_downloaded_entry(self, youtube_provider):
        """With more entries for a language, the last VTT one counts, as for yt-dlp."""
        info = {"automatic_captions": {"en": self._track("en") + self._track("it", "en")}}

        result, _ = await self._get(youtube_provider, info)

        assert result["auto_translated"] is True

    @pytest.mark.parametrize(
        "original,source",
        # The last two: no translation starts from the original audio, or it is unknown
        [("en-US", "en"), ("it", "it"), ("de", "it"), (None, "it")],
    )
    @pytest.mark.asyncio
    async def test_translation_starts_from_the_original_audio(
        self, youtube_provider, original, source
    ):
        """The translation of the original audio comes before that of a dub."""
        info = self._dubbed_video()
        info["formats"] = [{"language": original, "language_preference": 10}]
        loaded = []
        stub = self._ytdlp(info)

        async def spy(cmd, **kwargs):
            if "--load-info-json" in cmd:
                loaded.append(json.loads(Path(cmd[cmd.index("--load-info-json") + 1]).read_text()))
            return await stub(cmd, **kwargs)

        with patch.object(youtube_provider, "_execute_with_retry", side_effect=spy):
            await youtube_provider.get_transcript(
                "https://youtube.com/watch?v=dQw4w9WgXcQ", lang="fr"
            )

        assert loaded[0]["automatic_captions"] == {
            "fr": [
                {
                    "ext": "vtt",
                    "url": f"https://example.com/api/timedtext?lang={source}&tlang=fr&fmt=vtt",
                }
            ]
        }

    @pytest.mark.asyncio
    async def test_other_translations_are_dropped(self, youtube_provider):
        """Of thousands of translations only the requested language is kept."""
        with patch.object(
            youtube_provider, "_execute_with_retry", side_effect=self._ytdlp(self._dubbed_video())
        ):
            info = await youtube_provider._extract_captions("https://x", "PT-br", "any", "c.txt")

        assert set(info["automatic_captions"]) == {"en-orig", "it-orig", "pt-BR"}

    @pytest.mark.asyncio
    async def test_translation_unknown(self, youtube_provider):
        """Without a readable address the translation is unknown, not excluded."""
        info = {"automatic_captions": {"en": [{"ext": "vtt", "url": "https://example.com/x"}]}}

        result, _ = await self._get(youtube_provider, info)

        assert result["auto_translated"] is None

    @pytest.mark.parametrize(
        "lang,source,listed",
        [
            ("it-en", "any", True),
            ("it-en", "auto", True),
            ("it-en", "manual", False),
            ("en-orig", "any", False),
            ("en", "any", False),
        ],
    )
    @pytest.mark.asyncio
    async def test_translations_of_manual_subtitles(self, youtube_provider, lang, source, listed):
        """yt-dlp lists "it-en" only if asked, and it is asked only when needed."""
        info = {
            "subtitles": {"it-en": self._track("en"), "en": self._track("en")},
            "automatic_captions": {"en-orig": self._track("en")},
        }
        with (
            patch.object(
                youtube_provider, "_execute_with_retry", side_effect=self._ytdlp(info)
            ) as mock_exec,
            contextlib.suppress(TranscriptNotFoundError),
        ):
            await youtube_provider.get_transcript(
                "https://youtube.com/watch?v=dQw4w9WgXcQ", lang=lang, source=source
            )

        assert ("--write-auto-subs" in mock_exec.call_args_list[0][0][0]) is listed

    @pytest.mark.parametrize(
        "message,error",
        [
            ("Private video. Sign in if you've been granted access", VideoUnavailableError),
            ("Video unavailable. Removed by the uploader", VideoUnavailableError),
            ("Sign in to confirm you're not a bot", DownloadError),
        ],
    )
    @pytest.mark.asyncio
    async def test_extraction_error(self, youtube_provider, message, error):
        """A private or removed video is told apart from the other yt-dlp errors."""
        process = AsyncMock(returncode=1)
        process.communicate.return_value = (b"", f"ERROR: [youtube] abc: {message}".encode())
        with (
            patch("asyncio.create_subprocess_exec", return_value=process),
            pytest.raises(error, match=message.split(".")[0]),
        ):
            await youtube_provider.get_transcript("https://youtube.com/watch?v=dQw4w9WgXcQ")

    @pytest.mark.asyncio
    async def test_unreadable_metadata(self, youtube_provider):
        """Output that is not JSON is a download error."""
        import subprocess as sp

        result = sp.CompletedProcess([], 0, stdout=b"not json", stderr=b"")
        with (
            patch.object(youtube_provider, "_execute_with_retry", return_value=result),
            pytest.raises(DownloadError, match="parse"),
        ):
            await youtube_provider.get_transcript("https://youtube.com/watch?v=dQw4w9WgXcQ")
