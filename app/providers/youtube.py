"""YouTube provider implementation."""

import asyncio
import json
import os
import re
import subprocess  # nosec B404 - subprocess used for returning CompletedProcess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlsplit

import structlog

from app.core.template import template_processor
from app.models.video import DownloadResult, VideoFormat
from app.providers.base import VideoProvider
from app.providers.exceptions import (
    DownloadError,
    InvalidURLError,
    ProviderError,
    TranscriptNotFoundError,
    VideoUnavailableError,
)
from app.utils.cookies import exec_cookie_copy
from app.utils.environment import subprocess_env, ytdlp_command
from app.utils.transcript import parse_vtt

logger = structlog.get_logger(__name__)

# yt-dlp lists what YouTube recognized from an audio track as "<lang>-orig"
ORIGINAL_SUFFIX = "-orig"

# yt-dlp gives this language_preference to the original audio of a dubbed video
ORIGINAL_LANGUAGE_PREFERENCE = 10


def _is_test_mode() -> bool:
    """Check if test mode is enabled via environment variable."""
    return os.environ.get("APP_TESTING_TEST_MODE", "").lower() in ("true", "1", "yes")


def _find_track(tracks: Dict, lang: str, automatic: bool = False) -> Optional[str]:
    """Return the key of the caption track for a language, None if there is none.

    For automatic captions the recognized speech comes first: on a dubbed video
    "<lang>" can be a translation of another audio track even when "<lang>-orig"
    exists.
    """
    wanted = [f"{lang}{ORIGINAL_SUFFIX}", lang] if automatic else [lang]
    keys = {key.lower(): key for key, formats in tracks.items() if formats}
    return next((keys[name.lower()] for name in wanted if name.lower() in keys), None)


def _track_query(entry: Dict) -> Dict[str, List[str]]:
    """Return the parameters of the address of a caption entry.

    "lang" is the language of the captions that YouTube has, "tlang" the one to
    translate them into.
    """
    return parse_qs(urlsplit(entry.get("url") or "").query)


def _choose_entry(formats: List[Dict], video_language: Optional[str] = None) -> Dict:
    """Return the entry of a caption track to download.

    On a dubbed video a track has one VTT entry per audio track to translate
    from: the original audio comes first. Without one, or if it is unknown, the
    last entry, as for yt-dlp: it can be the translation of a dub.
    """
    entries = [entry for entry in formats if entry.get("ext") == "vtt"] or formats
    if video_language:
        for entry in reversed(entries):
            source = _track_query(entry).get("lang")
            if source and _same_language(source[0], video_language):
                return entry
    return entries[-1]


def _is_translated(entry: Dict) -> Optional[bool]:
    """Tell whether YouTube translates this caption entry, None if unknown."""
    query = _track_query(entry)
    if "tlang" in query:
        return True
    return False if "lang" in query else None


def _video_language(info: Dict) -> Optional[str]:
    """Return the language of the original audio of a video, None if unknown."""
    formats = info.get("formats") or []
    languages = {fmt["language"] for fmt in formats if fmt.get("language")}
    original = {
        fmt["language"]
        for fmt in formats
        if fmt.get("language") and fmt.get("language_preference") == ORIGINAL_LANGUAGE_PREFERENCE
    }
    if len(original or languages) != 1:
        return None
    (language,) = original or languages
    if not original:
        # A single language is the original one, unless YouTube recognized
        # another: then there are audio tracks that the formats do not list
        for track in info.get("automatic_captions") or {}:
            if track.endswith(ORIGINAL_SUFFIX) and not _same_language(track, language):
                return None
    return language if re.fullmatch(r"[A-Za-z0-9-]+", language) else None


def _video_error(error: DownloadError) -> ProviderError:
    """Return the error to raise when the extraction of a video fails."""
    message = str(error)
    if "Video unavailable" in message or "Private video" in message:
        return VideoUnavailableError(f"Video is not accessible: {message}")
    return error


def _same_language(first: str, second: str) -> bool:
    """Compare two language codes without the region or script ("pt-BR", "pt")."""
    return first.split("-")[0].lower() == second.split("-")[0].lower()


class YouTubeProvider(VideoProvider):
    """YouTube video provider implementation."""

    # URL patterns for YouTube videos
    URL_PATTERNS = [
        r"(?:https?://)?(?:www\.)?youtube\.com/watch\?v=[\w-]+",
        r"(?:https?://)?(?:www\.)?youtube\.com/shorts/[\w-]+",
        r"(?:https?://)?(?:www\.)?youtube\.com/embed/[\w-]+",
        r"(?:https?://)?youtu\.be/[\w-]+",
        r"(?:https?://)?m\.youtube\.com/watch\?v=[\w-]+",
    ]

    # Pattern to extract video ID
    VIDEO_ID_PATTERN = r"(?:v=|shorts/|embed/|youtu\.be/)([\w-]+)"

    def __init__(self, config: dict, cookie_service: Optional[Any] = None):
        """
        Initialize YouTube provider.

        Args:
            config: Provider configuration dictionary
            cookie_service: Optional CookieService instance for validation
        """
        self.config = config
        self.cookie_path: str = config.get("cookie_path") or "/app/cookies/youtube.txt"
        self.retry_attempts: int = config.get("retry_attempts", 3)
        self.retry_backoff: list = config.get("retry_backoff", [2, 4, 8])
        # Absolute, so that yt-dlp and the storage manager agree on the directory:
        # yt-dlp would expand a leading "~" that the storage manager does not
        self.output_dir: str = os.path.abspath(config.get("output_dir") or "/app/downloads")
        self.cookie_service = cookie_service

        # Capture test mode at construction time (env var may not be visible in async context)
        self._test_mode = _is_test_mode()
        logger.info(
            "youtube_provider_test_mode_check",
            test_mode=self._test_mode,
            env_value=os.environ.get("APP_TESTING_TEST_MODE"),
        )

        logger.info(
            "YouTube provider initialized",
            cookie_path=self.cookie_path,
            retry_attempts=self.retry_attempts,
        )

    def validate_url(self, url: str) -> bool:
        """
        Validate if URL is a valid YouTube URL.

        Args:
            url: URL to validate

        Returns:
            True if URL is valid YouTube URL, False otherwise
        """
        if not url:
            return False

        # Check against all URL patterns
        for pattern in self.URL_PATTERNS:
            if re.match(pattern, url, re.IGNORECASE):
                logger.debug("URL validated", url=url, pattern=pattern)
                return True

        return False

    def extract_video_id(self, url: str) -> Optional[str]:
        """
        Extract video ID from YouTube URL.

        Args:
            url: YouTube URL

        Returns:
            Video ID if found, None otherwise
        """
        match = re.search(self.VIDEO_ID_PATTERN, url)
        if match:
            video_id = match.group(1)
            logger.debug("Video ID extracted", url=url, video_id=video_id)
            return video_id

        logger.warning("Could not extract video ID", url=url)
        return None

    async def get_info(  # noqa: C901
        self, url: str, include_formats: bool = False, include_subtitles: bool = False
    ) -> Dict:
        """
        Extract video metadata.

        Args:
            url: YouTube video URL
            include_formats: Whether to include format list
            include_subtitles: Whether to include subtitle list

        Returns:
            Dictionary containing video information

        Raises:
            InvalidURLError: If URL is invalid
            VideoUnavailableError: If video is not accessible
        """
        if not self.validate_url(url):
            raise InvalidURLError(f"Invalid YouTube URL: {url}")

        video_id = self.extract_video_id(url)
        if not video_id:
            raise InvalidURLError(f"Could not extract video ID from URL: {url}")

        # Validate cookie before execution
        if self.cookie_service:
            await self.cookie_service.validate_cookie("youtube")

        logger.info(
            "Getting video info",
            url=url,
            video_id=video_id,
            include_formats=include_formats,
            include_subtitles=include_subtitles,
        )

        # Build yt-dlp command
        cmd = [
            *ytdlp_command(),
            "--dump-json",
            "--no-download",
            "--cookies",
            self.cookie_path,
        ]

        if not include_formats:
            cmd.append("--skip-download")

        cmd.append(url)

        try:
            # Execute with retry logic and 10-second timeout per attempt
            result = await self._execute_with_retry(cmd, timeout=10.0)
            stdout = result.stdout

            # Parse JSON output
            info = json.loads(stdout.decode())

            # Transform to our format
            video_info: Dict = {
                "video_id": info.get("id", video_id),
                "title": info.get("title", ""),
                "duration": self._to_int(info.get("duration")) or 0,
                "author": info.get("uploader", ""),
                "upload_date": info.get("upload_date", ""),
                "view_count": info.get("view_count", 0),
                "thumbnail_url": info.get("thumbnail", ""),
                "description": info.get("description", ""),
            }

            # Add formats if requested
            if include_formats and "formats" in info:
                video_info["formats"] = self._parse_formats(info["formats"])

            # Add subtitles if requested
            if include_subtitles and "subtitles" in info:
                video_info["subtitles"] = self._parse_subtitles(info.get("subtitles", {}))
            if include_subtitles and "automatic_captions" in info:
                video_info["automatic_captions"] = self._parse_automatic_captions(
                    info["automatic_captions"] or {}
                )

            logger.info("Video info extracted successfully", video_id=video_id)
            return video_info

        except DownloadError as e:
            raise _video_error(e)
        except json.JSONDecodeError as e:
            logger.error("Failed to parse yt-dlp output", error=str(e))
            raise DownloadError(f"Failed to parse video info: {str(e)}")

    @staticmethod
    def _to_int(value: Any) -> Optional[int]:
        """Round a yt-dlp numeric field to int (abr and duration come as floats)."""
        if value is None:
            return None
        try:
            # OverflowError: round(inf); ValueError: round(nan). json.loads accepts both.
            return round(float(value))
        except (TypeError, ValueError, OverflowError):
            return None

    def _parse_formats(self, formats: List[Dict]) -> List[Dict]:
        """
        Parse format information from yt-dlp output.

        Args:
            formats: List of format dictionaries from yt-dlp

        Returns:
            List of parsed format dictionaries
        """
        parsed_formats = []

        for fmt in formats:
            format_dict = {
                "format_id": fmt.get("format_id", ""),
                "ext": fmt.get("ext", ""),
                "resolution": fmt.get("resolution"),
                "audio_bitrate": self._to_int(fmt.get("abr")),
                "video_codec": fmt.get("vcodec"),
                "audio_codec": fmt.get("acodec"),
                "filesize": self._to_int(fmt.get("filesize")),
                "format_type": self._categorize_format(fmt),
            }
            parsed_formats.append(format_dict)

        return parsed_formats

    def _categorize_format(self, fmt: Dict) -> str:
        """
        Categorize format as video+audio, video-only, or audio-only.

        Args:
            fmt: Format dictionary from yt-dlp

        Returns:
            Format type string
        """
        has_video = fmt.get("vcodec") not in [None, "none"]
        has_audio = fmt.get("acodec") not in [None, "none"]

        if has_video and has_audio:
            return "video+audio"
        elif has_video:
            return "video-only"
        elif has_audio:
            return "audio-only"
        else:
            return "unknown"

    def _parse_subtitles(self, subtitles: Dict) -> List[Dict]:
        """
        Parse subtitle information from yt-dlp output.

        Args:
            subtitles: Subtitle dictionary from yt-dlp

        Returns:
            List of parsed subtitle dictionaries
        """
        parsed_subtitles = []

        for lang, sub_list in subtitles.items():
            for sub in sub_list:
                subtitle_dict = {
                    "language": lang,
                    "format": sub.get("ext", ""),
                    "auto_generated": sub.get("name", "").startswith("auto-generated"),
                }
                parsed_subtitles.append(subtitle_dict)

        return parsed_subtitles

    def _parse_automatic_captions(self, captions: Dict) -> List[Dict]:
        """
        List the automatic captions, one entry per language.

        Args:
            captions: Automatic captions dictionary from yt-dlp

        Returns:
            List of languages, each telling whether it is a translation
        """
        languages = dict.fromkeys(track.removesuffix(ORIGINAL_SUFFIX) for track in captions)
        parsed_captions = []
        for lang in languages:
            track = _find_track(captions, lang, automatic=True)
            if track is not None:
                parsed_captions.append(
                    {
                        "language": lang,
                        "auto_translated": _is_translated(_choose_entry(captions[track])),
                    }
                )
        return parsed_captions

    async def list_formats(self, url: str) -> List[VideoFormat]:
        """
        List all available formats.

        Args:
            url: YouTube video URL

        Returns:
            List of available formats sorted by quality

        Raises:
            InvalidURLError: If URL is invalid
            VideoUnavailableError: If video is not accessible
        """
        if not self.validate_url(url):
            raise InvalidURLError(f"Invalid YouTube URL: {url}")

        video_id = self.extract_video_id(url)
        if not video_id:
            raise InvalidURLError(f"Could not extract video ID from URL: {url}")

        logger.info("Listing formats", url=url, video_id=video_id)

        # Get video info with formats
        info = await self.get_info(url, include_formats=True, include_subtitles=False)

        # Extract and convert formats
        formats_data = info.get("formats", [])
        formats = []

        for fmt_dict in formats_data:
            video_format = VideoFormat(
                format_id=fmt_dict["format_id"],
                ext=fmt_dict["ext"],
                resolution=fmt_dict.get("resolution"),
                audio_bitrate=fmt_dict.get("audio_bitrate"),
                video_codec=fmt_dict.get("video_codec"),
                audio_codec=fmt_dict.get("audio_codec"),
                filesize=fmt_dict.get("filesize"),
                format_type=fmt_dict["format_type"],
            )
            formats.append(video_format)

        # Sort by quality (highest to lowest)
        # Priority: resolution > filesize > format_id
        formats.sort(
            key=lambda f: (self._get_resolution_value(f.resolution), f.filesize or 0, f.format_id),
            reverse=True,
        )

        logger.info("Formats listed", video_id=video_id, count=len(formats))
        return formats

    def _get_resolution_value(self, resolution: Optional[str]) -> int:
        """
        Extract numeric value from resolution string for sorting.

        Args:
            resolution: Resolution string (e.g., "1920x1080", "audio only")

        Returns:
            Numeric value for sorting (height in pixels)
        """
        if not resolution:
            return 0

        # Handle "audio only" case
        if "audio" in resolution.lower():
            return 0

        # Extract height from resolution (e.g., "1920x1080" -> 1080)
        match = re.search(r"(\d+)x(\d+)", resolution)
        if match:
            return int(match.group(2))  # Return height

        # Try to extract any number
        match = re.search(r"(\d+)", resolution)
        if match:
            return int(match.group(1))

        return 0

    async def get_transcript(self, url: str, lang: str = "en", source: str = "any") -> Dict:
        """
        Fetch the transcript of a video from its subtitles or auto-captions.

        Extracts the video once, chooses the track for the language and
        downloads only that one, preferring manual subtitles and falling back
        to auto-generated captions when source is "any". A track in another
        language is never returned in its place.

        Args:
            url: YouTube video URL
            lang: Subtitle language code (e.g. "en", "it")
            source: "manual", "auto", or "any" (manual first, then auto)

        Returns:
            Dictionary with video_id, lang, source, segments (list of
            TranscriptSegment), raw_vtt content, and three values that are None
            when unknown: auto_translated, video_language, in_video_language.

        Raises:
            InvalidURLError: If URL is invalid
            VideoUnavailableError: If video is not accessible
            TranscriptNotFoundError: If no transcript exists for the language
            DownloadError: If yt-dlp fails
        """
        if not self.validate_url(url):
            raise InvalidURLError(f"Invalid YouTube URL: {url}")

        video_id = self.extract_video_id(url)
        if not video_id:
            raise InvalidURLError(f"Could not extract video ID from URL: {url}")

        # Validate cookie before execution
        if self.cookie_service:
            await self.cookie_service.validate_cookie("youtube")

        logger.info(
            "Getting transcript",
            url=url,
            video_id=video_id,
            lang=lang,
            source=source,
        )

        attempts = ["manual", "auto"] if source == "any" else [source]
        # One cookie file for the two commands: YouTube can refuse a track asked
        # without the cookies that it set during the extraction
        with (
            tempfile.TemporaryDirectory(prefix="transcript-") as tmpdir,
            exec_cookie_copy(["--cookies", self.cookie_path]) as (_, cookie_file),
        ):
            info = await self._extract_captions(url, lang, source, cookie_file)
            video_language = _video_language(info)

            for attempt_source in attempts:
                kind = "subtitles" if attempt_source == "manual" else "automatic_captions"
                tracks = info.get(kind) or {}
                track = _find_track(tracks, lang, automatic=attempt_source == "auto")
                if track is None:
                    continue

                entry = _choose_entry(tracks[track], video_language)
                content = await self._fetch_track(
                    info, kind, {track: [entry]}, Path(tmpdir) / kind, cookie_file
                )
                segments = parse_vtt(content)
                if not segments:
                    # Empty track: try the next source
                    continue

                logger.info(
                    "transcript_retrieved",
                    video_id=video_id,
                    lang=lang,
                    source=attempt_source,
                    track=track,
                    segment_count=len(segments),
                )
                return {
                    "video_id": video_id,
                    "lang": lang,
                    "source": attempt_source,
                    "auto_translated": _is_translated(entry),
                    "video_language": video_language,
                    "in_video_language": (
                        _same_language(lang, video_language) if video_language else None
                    ),
                    "segments": segments,
                    "raw_vtt": content,
                }

        wanted = "transcript" if source == "any" else f"{source} transcript"
        raise TranscriptNotFoundError(f"No {wanted} available for language '{lang}'")

    async def _extract_captions(self, url: str, lang: str, source: str, cookie_file: str) -> Dict:
        """
        Extract the video metadata, with the caption tracks for a language.

        Args:
            url: YouTube video URL
            lang: Requested language code
            source: "manual", "auto", or "any"
            cookie_file: Writable cookie file of this request

        Returns:
            yt-dlp metadata of the video. The automatic captions are only those
            in the language and the recognized speech of the audio tracks

        Raises:
            VideoUnavailableError: If video is not accessible
            DownloadError: If yt-dlp fails or its output cannot be parsed
        """
        # A URL with a playlist prints one JSON per video, and the request is for one
        cmd = [*ytdlp_command(), "--dump-json", "--skip-download", "--no-playlist"]
        # Translations of the manual subtitles ("it-en": Italian from English) are
        # listed only on request: on a video with many subtitles they are thousands
        if source != "manual" and "-" in lang and not lang.lower().endswith(ORIGINAL_SUFFIX):
            cmd.append("--write-auto-subs")
        cmd += ["--cookies", cookie_file, url]

        try:
            result = await self._execute_with_retry(cmd, timeout=30.0, copy_cookies=False)
            info: Dict = json.loads(result.stdout.decode())
        except DownloadError as e:
            raise _video_error(e)
        except json.JSONDecodeError as e:
            logger.error("Failed to parse yt-dlp output", error=str(e))
            raise DownloadError(f"Failed to parse video info: {str(e)}")

        # A dubbed video lists thousands of translations: 11 MB of JSON, not to be
        # kept while the track downloads
        captions = info.get("automatic_captions") or {}
        info["automatic_captions"] = {
            track: formats
            for track, formats in captions.items()
            if track.lower() == lang.lower() or track.endswith(ORIGINAL_SUFFIX)
        }
        return info

    async def _fetch_track(
        self, info: Dict, kind: str, track: Dict, directory: Path, cookie_file: str
    ) -> str:
        """
        Download one caption track of an already extracted video.

        Args:
            info: yt-dlp metadata of the video
            kind: "subtitles" or "automatic_captions"
            track: The track to download, as an item of info[kind]
            directory: Directory to create for the files of this download
            cookie_file: Cookie file left by the extraction

        Returns:
            Raw VTT content, empty if yt-dlp wrote no VTT file

        Raises:
            DownloadError: If yt-dlp fails
        """
        directory.mkdir()
        # Without webpage_url yt-dlp cannot extract the video again on its own when
        # the track fails, which would double the requests after an HTTP 429
        reduced = {key: value for key, value in info.items() if key != "webpage_url"}
        reduced.update({"subtitles": {}, "automatic_captions": {}})
        reduced[kind] = track
        info_file = directory / "info.json"
        info_file.write_text(json.dumps(reduced), encoding="utf-8")

        cmd = [
            *ytdlp_command(),
            "--load-info-json",
            str(info_file),
            # Without it, and without webpage_url, a refused track gives no message
            "--abort-on-error",
            "--skip-download",
            "--write-subs" if kind == "subtitles" else "--write-auto-subs",
            "--sub-langs",
            *track,
            "--sub-format",
            "vtt",
            "--paths",
            str(directory),
            "--output",
            "transcript.%(ext)s",
            "--cookies",
            cookie_file,
        ]
        await self._execute_with_retry(cmd, timeout=30.0, copy_cookies=False)

        # The file lands as transcript.<track>.vtt
        for vtt_file in directory.glob("transcript*.vtt"):
            return vtt_file.read_text(encoding="utf-8", errors="replace")
        return ""

    async def download(  # noqa: C901
        self,
        url: str,
        format_id: Optional[str] = None,
        output_template: Optional[str] = None,
        extract_audio: bool = False,
        audio_format: Optional[str] = None,
        include_subtitles: bool = False,
        subtitle_lang: Optional[str] = None,
    ) -> DownloadResult:
        """
        Download video/audio.

        Args:
            url: YouTube video URL
            format_id: Specific format to download
            output_template: Custom output filename template
            extract_audio: Whether to extract audio only
            audio_format: Audio format (mp3, m4a, wav, opus)
            include_subtitles: Whether to download subtitles
            subtitle_lang: Subtitle language code

        Returns:
            Download result with file path and metadata

        Raises:
            InvalidURLError: If URL is invalid
            DownloadError: If download fails
        """
        if not self.validate_url(url):
            raise InvalidURLError(f"Invalid YouTube URL: {url}")

        video_id = self.extract_video_id(url)
        if not video_id:
            raise InvalidURLError(f"Could not extract video ID from URL: {url}")

        # Validate cookie before execution
        if self.cookie_service:
            await self.cookie_service.validate_cookie("youtube")

        logger.info(
            "Starting download",
            url=url,
            video_id=video_id,
            format_id=format_id,
            extract_audio=extract_audio,
            audio_format=audio_format,
        )

        # Build yt-dlp command
        cmd = [
            *ytdlp_command(),
            "--cookies",
            self.cookie_path,
            "--print",
            "after_move:filepath",  # Print final file path
            # Without --paths yt-dlp writes relative to the process working
            # directory, not to the configured output directory (#127)
            "--paths",
            self.output_dir,
        ]

        # Format selection
        if format_id:
            cmd.extend(["-f", format_id])

        # Audio extraction
        if extract_audio:
            cmd.extend(["-x", "--audio-format", audio_format or "mp3"])
            if audio_format in ["mp3", "m4a"]:
                cmd.extend(["--audio-quality", "0"])  # Best quality

        # Output template
        if output_template:
            template = template_processor.validate_template(output_template)
            if not template.is_valid or not template.processed_path:
                raise DownloadError(f"Invalid output template: {template.error_message}")
            # Values made of these characters are not directory or file names: yt-dlp
            # strips some of them, so that "\n_.." would become "..". Replaced at the
            # "video" stage, after the fields of the chosen format are merged in
            for field in template_processor.bare_fields(template.processed_path):
                cmd.extend(
                    ["--replace-in-metadata", f"video:{field}", r"^[\s\x00-\x1f\x7f._-]*$", "_"]
                )
            cmd.extend(["-o", template.processed_path])

        # Subtitles
        if include_subtitles:
            cmd.append("--write-subs")
            if subtitle_lang:
                cmd.extend(["--sub-langs", subtitle_lang])

        cmd.append(url)

        # Log command with redaction (Req 17A)
        logger.debug("Executing yt-dlp", command=self._redact_command(cmd))

        start_time = asyncio.get_event_loop().time()

        # Execute command with retry logic (no timeout for downloads)
        # _execute_with_retry handles FileNotFoundError and raises DownloadError
        result = await self._execute_with_retry(cmd)
        stdout = result.stdout
        stderr = result.stderr

        # Log execution results (Req 17A)
        logger.debug(
            "yt-dlp execution completed",
            command=self._redact_command(cmd),
            exit_code=result.returncode,
            stdout_lines=len(stdout.decode().split("\n")) if stdout else 0,
            stderr_preview=stderr.decode()[:500] if stderr else None,
        )

        # Extract file path from output
        file_path = self._extract_file_path(stdout.decode())
        if not file_path:
            raise DownloadError("Could not determine output file path")
        # Not resolved: a link inside the output directory is a choice of the operator
        if not Path(os.path.abspath(file_path)).is_relative_to(self.output_dir):
            logger.error("Download outside the output directory", file_path=file_path)
            raise DownloadError("The file was not written to the output directory")

        # Get file size
        file_size = Path(file_path).stat().st_size
        duration = asyncio.get_event_loop().time() - start_time

        logger.info(
            "Download completed",
            video_id=video_id,
            file_path=file_path,
            file_size=file_size,
            duration=duration,
        )

        return DownloadResult(
            file_path=file_path,
            file_size=file_size,
            duration=duration,
            format_id=format_id or "best",
        )

    def _redact_command(self, cmd: List[str]) -> List[str]:
        """
        Redact sensitive information from command.

        Args:
            cmd: Command list

        Returns:
            Redacted command list
        """
        redacted = []
        skip_next = False

        for arg in cmd:
            if skip_next:
                redacted.append("[REDACTED]")
                skip_next = False
            elif arg in ["--cookies", "--password", "--username"]:
                redacted.append(arg)
                skip_next = True
            else:
                redacted.append(arg)

        return redacted

    def _extract_file_path(self, output: str) -> Optional[str]:
        """
        Extract file path from yt-dlp output.

        Args:
            output: yt-dlp stdout

        Returns:
            File path if found, None otherwise
        """
        lines = output.strip().split("\n")

        # Look for the filepath line (printed by --print after_move:filepath)
        for line in reversed(lines):
            line = line.strip()
            if line and not line.startswith("["):
                # This should be the file path
                return line

        return None

    def _is_retriable_error(self, error_msg: str) -> bool:
        """
        Determine if error should trigger retry per Requirement 18.

        Args:
            error_msg: Error message from yt-dlp stderr

        Returns:
            True if error is retriable, False otherwise
        """
        retriable_patterns = [
            "HTTP Error 5",  # Server errors (5xx)
            "Connection reset",  # Network issues
            "Timeout",  # Request timeout
            "Too Many Requests",  # Rate limiting (429)
            "HTTP Error 429",  # Rate limiting explicit
            "Unable to connect",  # Connection failed
        ]
        return any(pattern in error_msg for pattern in retriable_patterns)

    async def _execute_with_retry(  # noqa: C901
        self,
        cmd: List[str],
        timeout: Optional[float] = None,
        copy_cookies: bool = True,
    ) -> subprocess.CompletedProcess:
        """
        Execute command with retry logic per Requirement 18.

        Implements exponential backoff with configurable retry attempts.
        Distinguishes between retriable errors (network, 5xx) and
        non-retriable errors (private video, invalid URL).

        In test mode (APP_TESTING_TEST_MODE=true), uses MockYtdlpExecutor
        instead of real yt-dlp commands.

        Args:
            cmd: Command to execute as list of strings
            timeout: Optional timeout in seconds for each attempt
            copy_cookies: False when the cookie file of the command is already
                a private copy

        Returns:
            CompletedProcess with stdout and stderr

        Raises:
            DownloadError: If all retry attempts fail or non-retriable error occurs
        """
        # Check if test mode is enabled (captured at construction time)
        logger.debug("_execute_with_retry: self._test_mode=%s", self._test_mode)
        if self._test_mode:
            from app.testing.mock_ytdlp import MockYtdlpExecutor

            logger.info("test_mode_execute", cmd=cmd)
            executor = MockYtdlpExecutor()
            result = await executor.execute(cmd, timeout)
            return subprocess.CompletedProcess(cmd, result.returncode, result.stdout, result.stderr)

        if not copy_cookies:
            return await self._execute_attempts(cmd, timeout)

        # Real executions run against a private writable cookie copy:
        # yt-dlp rewrites the jar on exit and the configured file may live
        # on a read-only mount (BUG-002)
        with exec_cookie_copy(cmd) as exec_cmd:
            return await self._execute_attempts(exec_cmd, timeout)

    async def _execute_attempts(  # noqa: C901
        self,
        cmd: List[str],
        timeout: Optional[float] = None,
    ) -> subprocess.CompletedProcess:
        """Run the retry loop for a prepared yt-dlp command.

        Args:
            cmd: Command to execute as list of strings
            timeout: Optional timeout in seconds for each attempt

        Returns:
            CompletedProcess with stdout and stderr

        Raises:
            DownloadError: If all retry attempts fail or a non-retriable
                error occurs
        """
        last_error: Optional[str] = None
        process: Optional[asyncio.subprocess.Process] = None

        for attempt in range(self.retry_attempts):
            try:
                process = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    env=subprocess_env(),
                )

                if timeout:
                    stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
                else:
                    stdout, stderr = await process.communicate()

                if process.returncode == 0:
                    return subprocess.CompletedProcess(cmd, process.returncode, stdout, stderr)

                # Non-zero return code - check if retriable
                error_msg = stderr.decode() if stderr else "Unknown error"

                if not self._is_retriable_error(error_msg):
                    # Non-retriable error - fail immediately
                    raise DownloadError(error_msg)

                last_error = error_msg

                # Retry with backoff if not last attempt
                if attempt < self.retry_attempts - 1:
                    backoff_index = min(attempt, len(self.retry_backoff) - 1)
                    wait_time = self.retry_backoff[backoff_index]
                    logger.warning(
                        "Retrying after retriable error",
                        attempt=attempt + 1,
                        max_attempts=self.retry_attempts,
                        wait_seconds=wait_time,
                        error=error_msg[:200],
                    )
                    await asyncio.sleep(wait_time)

            except asyncio.TimeoutError:
                last_error = f"Timeout after {timeout}s"
                # CRITICAL: Terminate process to avoid zombies
                await self._cleanup_process(process)
                logger.warning(
                    "Timeout during command execution",
                    attempt=attempt + 1,
                    max_attempts=self.retry_attempts,
                    timeout=timeout,
                )
                # Timeout is retriable - continue to next attempt
                if attempt < self.retry_attempts - 1:
                    backoff_index = min(attempt, len(self.retry_backoff) - 1)
                    wait_time = self.retry_backoff[backoff_index]
                    await asyncio.sleep(wait_time)

            except DownloadError:
                # Re-raise non-retriable errors immediately
                raise

            except FileNotFoundError:
                # yt-dlp not installed - fail immediately, don't retry
                logger.error("yt-dlp not found, ensure it is installed and in PATH")
                raise DownloadError("yt-dlp is not installed or not in PATH")

            except Exception as e:
                last_error = str(e)
                # Cleanup process in case of unexpected errors
                await self._cleanup_process(process)
                if attempt == self.retry_attempts - 1:
                    raise DownloadError(f"Unexpected error: {last_error}")
                # Sleep before retry to avoid busy-loop
                backoff_index = min(attempt, len(self.retry_backoff) - 1)
                wait_time = self.retry_backoff[backoff_index]
                await asyncio.sleep(wait_time)

        raise DownloadError(f"Failed after {self.retry_attempts} attempts: {last_error}")

    async def _cleanup_process(self, process: Optional[asyncio.subprocess.Process]) -> None:
        """
        Safely terminate and cleanup a subprocess to avoid zombies.

        This method ensures proper cleanup of subprocess resources by:
        1. Checking if process exists and is still running
        2. Attempting graceful termination with SIGTERM
        3. Forcefully killing with SIGKILL if process doesn't respond
        4. Waiting for process exit to collect exit status (prevents zombies)

        Args:
            process: The subprocess to cleanup, or None if not created
        """
        if process is None:
            return

        if process.returncode is not None:
            # Process already terminated
            return

        try:
            # Try graceful termination first (SIGTERM)
            process.terminate()
            try:
                # Give process 5 seconds to terminate gracefully
                await asyncio.wait_for(process.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                # Process didn't respond to SIGTERM, force kill (SIGKILL)
                process.kill()
                await process.wait()
        except ProcessLookupError:
            # Process already terminated between check and terminate
            pass
        except Exception as e:
            # Log but don't raise - cleanup should not fail the main operation
            logger.warning("Error during process cleanup", error=str(e))

    def get_cookie_path(self) -> Optional[str]:
        """
        Get YouTube cookie file path.

        Returns:
            Path to cookie file
        """
        return self.cookie_path
