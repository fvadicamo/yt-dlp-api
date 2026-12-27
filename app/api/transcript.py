"""Transcript API endpoint.

Exposes video transcripts (manual subtitles or auto-captions) as timed
segments, plain text, SRT or raw VTT, without downloading any media.
"""

from typing import Any, Dict

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import PlainTextResponse

from app.api.schemas import TranscriptResponse, TranscriptSegmentResponse
from app.core.validation import URLValidator
from app.middleware.auth import require_api_key
from app.providers.exceptions import (
    InvalidURLError,
    ProviderError,
    TranscriptNotFoundError,
    VideoUnavailableError,
)
from app.providers.manager import ProviderManager
from app.utils.transcript import segments_to_srt, segments_to_text

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/api/v1", tags=["video"])

# URL validator instance
url_validator = URLValidator()

# Media types for non-JSON output formats
_MEDIA_TYPES = {
    "text": "text/plain; charset=utf-8",
    "srt": "application/x-subrip",
    "vtt": "text/vtt; charset=utf-8",
}

# Headers that carry the language fields where the body has no fields
LANGUAGE_HEADERS = {
    "X-Transcript-Auto-Translated": "auto_translated",
    "X-Transcript-Video-Language": "video_language",
    "X-Transcript-In-Video-Language": "in_video_language",
}


# Dependency placeholder for provider manager
async def get_provider_manager() -> ProviderManager:
    """Get provider manager instance."""
    raise NotImplementedError("Provider manager dependency not configured")


def _language_headers(transcript: dict) -> Dict[str, str]:
    """Return the language fields as headers, without the unknown ones."""
    headers = {}
    for name, field in LANGUAGE_HEADERS.items():
        value = transcript.get(field)
        if value is not None:
            headers[name] = str(value).lower() if isinstance(value, bool) else value
    return headers


def _render_transcript(fmt: str, transcript: dict) -> Any:
    """Render a provider transcript payload in the requested format."""
    segments = transcript["segments"]

    if fmt != "json":
        if fmt == "text":
            body = segments_to_text(segments)
        elif fmt == "srt":
            body = segments_to_srt(segments)
        else:
            body = transcript["raw_vtt"]
        return PlainTextResponse(
            body, media_type=_MEDIA_TYPES[fmt], headers=_language_headers(transcript)
        )

    return TranscriptResponse(
        video_id=transcript["video_id"],
        lang=transcript["lang"],
        source=transcript["source"],
        auto_translated=transcript.get("auto_translated"),
        video_language=transcript.get("video_language"),
        in_video_language=transcript.get("in_video_language"),
        segment_count=len(segments),
        segments=[
            TranscriptSegmentResponse(start=s.start, end=s.end, text=s.text) for s in segments
        ],
        text=segments_to_text(segments),
    )


@router.get(
    "/transcript",
    response_model=TranscriptResponse,
    dependencies=[Depends(require_api_key)],
    responses={
        200: {
            "description": (
                "Transcript in the requested format. text, srt and vtt carry the language "
                "fields of the JSON in the X-Transcript-Auto-Translated, "
                "X-Transcript-Video-Language and X-Transcript-In-Video-Language headers, "
                "left out when unknown"
            ),
            "content": {
                "application/json": {},
                "text/plain": {},
                "application/x-subrip": {},
                "text/vtt": {},
            },
        },
        400: {"description": "Invalid URL or parameters"},
        404: {"description": "Video not found or no transcript for the language"},
        500: {"description": "Server error"},
    },
)
async def get_transcript(
    url: str = Query(..., description="Video URL"),  # noqa: B008
    lang: str = Query(  # noqa: B008
        "en",
        pattern=r"^[a-zA-Z]{2,3}(-[a-zA-Z0-9]{2,8})?$",
        description="Subtitle language code (e.g. en, it, pt-BR)",
    ),
    source: str = Query(  # noqa: B008
        "any",
        pattern=r"^(any|manual|auto)$",
        description="Transcript source: manual subtitles, auto-captions, or any",
    ),
    fmt: str = Query(  # noqa: B008
        "json",
        pattern=r"^(json|text|srt|vtt)$",
        description="Output format",
    ),
    provider_manager: ProviderManager = Depends(get_provider_manager),  # noqa: B008
) -> Any:
    """
    Get the transcript of a video without downloading media.

    Fetches manual subtitles or auto-generated captions for the requested
    language and returns them as timed segments (json), plain text, SRT,
    or the raw VTT file. The text is always in the requested language: when
    only an automatic translation exists it is returned and marked as such.

    Args:
        url: Video URL
        lang: Subtitle language code
        source: Preferred transcript source
        fmt: Output format
        provider_manager: Provider manager instance

    Returns:
        Transcript in the requested format

    Raises:
        HTTPException: If URL is invalid, video unavailable, or no
            transcript exists for the language
    """
    logger.info("transcript_requested", url=url, lang=lang, source=source, fmt=fmt)

    # Validate URL
    validation = url_validator.validate(url)
    if not validation.is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error_code": "INVALID_URL",
                "message": validation.error_message,
            },
        )

    try:
        provider = provider_manager.get_provider_for_url(url)

        transcript = await provider.get_transcript(url=url, lang=lang, source=source)

        return _render_transcript(fmt, transcript)

    except InvalidURLError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error_code": "INVALID_URL",
                "message": str(e),
            },
        )
    except TranscriptNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error_code": "TRANSCRIPT_NOT_FOUND",
                "message": str(e),
            },
        )
    except VideoUnavailableError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error_code": "VIDEO_UNAVAILABLE",
                "message": str(e),
            },
        )
    except ProviderError as e:
        logger.error("provider_error", url=url, error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "error_code": "PROVIDER_ERROR",
                "message": str(e),
            },
        )
    except Exception as e:
        logger.error("unexpected_error", url=url, error=str(e), exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "error_code": "INTERNAL_ERROR",
                "message": "An unexpected error occurred",
            },
        )
