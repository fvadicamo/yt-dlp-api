"""WebVTT transcript parsing and rendering utilities.

Parses subtitle files fetched by yt-dlp (manual subtitles or YouTube
auto-captions) into timed segments, and renders them as plain text or
SRT. Auto-captions use rolling cues where consecutive blocks repeat the
previous line, so parsing deduplicates repeated lines.
"""

import html
import re
from dataclasses import dataclass
from typing import List, Optional

# Cue timing line: "00:00:01.000 --> 00:00:04.000" (hours optional)
_TIMING_RE = re.compile(
    r"\s*(?P<start>(?:\d+:)?\d{2}:\d{2}\.\d{3})\s*-->\s*(?P<end>(?:\d+:)?\d{2}:\d{2}\.\d{3})"
)

# Inline markup: word-level timestamps "<00:00:01.319>" and tags "<c>...</c>"
_INLINE_TAG_RE = re.compile(r"<[^>]+>")


@dataclass
class TranscriptSegment:
    """A single timed transcript segment."""

    start: float  # seconds
    end: float  # seconds
    text: str


def _timestamp_to_seconds(value: str) -> float:
    """Convert a VTT timestamp (HH:MM:SS.mmm or MM:SS.mmm) to seconds."""
    parts = value.split(":")
    seconds = float(parts[-1])
    minutes = int(parts[-2])
    hours = int(parts[-3]) if len(parts) == 3 else 0
    return hours * 3600 + minutes * 60 + seconds


def _seconds_to_srt_timestamp(value: float) -> str:
    """Convert seconds to an SRT timestamp (HH:MM:SS,mmm)."""
    millis = round(value * 1000)
    hours, remainder = divmod(millis, 3600000)
    minutes, remainder = divmod(remainder, 60000)
    seconds, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def _clean_line(raw_line: str) -> str:
    """Return the text of a cue line, without markup and character references."""
    # Decoded after the tags are removed: "&lt;b&gt;" is text, not a tag. A
    # reference can also stand for a line break, which would split the segment
    text = html.unescape(_INLINE_TAG_RE.sub("", raw_line))
    return " ".join(text.splitlines()).replace("\u00a0", " ").strip()


def parse_vtt(content: str) -> List[TranscriptSegment]:
    """Parse WebVTT content into deduplicated transcript segments.

    A cue ends at an empty line or at the next timing line. A line holding a
    single space does not end it: YouTube writes one under the timing line of
    many auto-caption cues, above the words.

    Args:
        content: Raw VTT file content.

    Returns:
        Ordered list of segments with start/end in seconds. Lines already
        emitted by the previous cue (auto-caption rolling window) are
        dropped, unless there is a pause between the two; segments left
        without text are skipped.
    """
    segments: List[TranscriptSegment] = []
    previous_lines: List[str] = []
    previous_end = 0.0
    cue_lines: List[str] = []
    timing: Optional[re.Match[str]] = None

    def close_cue() -> None:
        nonlocal previous_lines, previous_end
        if timing is None:
            return
        start = _timestamp_to_seconds(timing.group("start"))
        # A line that stays on screen has no pause: after one, it is spoken again
        on_screen = previous_lines if start <= previous_end else []
        new_lines = [line for line in cue_lines if line not in on_screen]
        # The full cue text, for the rolling-window dedupe
        previous_lines = list(cue_lines)
        previous_end = _timestamp_to_seconds(timing.group("end"))
        if new_lines:
            segments.append(
                TranscriptSegment(
                    start=start,
                    end=previous_end,
                    text=" ".join(new_lines),
                )
            )

    for line in re.split(r"\r\n|\r|\n", content):
        next_timing = _TIMING_RE.match(line)
        if next_timing or not line:
            close_cue()
            timing, cue_lines = next_timing, []
        elif text := _clean_line(line):
            # Lines outside a cue (header, NOTE, STYLE, cue identifiers) are
            # collected too, and dropped because no timing line precedes them
            cue_lines.append(text)
    close_cue()

    return segments


def segments_to_text(segments: List[TranscriptSegment]) -> str:
    """Render segments as plain text, one segment per line."""
    return "\n".join(segment.text for segment in segments)


def segments_to_srt(segments: List[TranscriptSegment]) -> str:
    """Render segments in SubRip (SRT) format."""
    blocks = []
    for index, segment in enumerate(segments, start=1):
        start = _seconds_to_srt_timestamp(segment.start)
        end = _seconds_to_srt_timestamp(segment.end)
        blocks.append(f"{index}\n{start} --> {end}\n{segment.text}")
    return "\n\n".join(blocks) + ("\n" if blocks else "")
