"""Tests for WebVTT transcript parsing and rendering utilities."""

from pathlib import Path

import pytest

from app.utils.transcript import TranscriptSegment, parse_vtt, segments_to_srt, segments_to_text

CAPTIONS_DIR = Path(__file__).parent.parent / "fixtures" / "captions"

# Read by hand from auto.it.vtt: the timing line above the words, not the
# 10 ms frame that repeats them
AUTO_IT_SEGMENTS = [
    (1.0, 3.0, "il gatto dorme perché"),
    (3.01, 5.5, "fuori piove forte"),
    (9.0, 10.5, ">> davvero?"),
    (12.25, 14.0, "sì, pane & burro"),
]

SIMPLE_VTT = """WEBVTT

00:00:00.000 --> 00:00:02.500
We're no strangers to love

00:00:02.500 --> 00:00:05.000
You know the rules and so do I
"""

VTT_WITH_HOURS_AND_METADATA = """WEBVTT
Kind: captions
Language: en

NOTE This block must be ignored

STYLE
::cue { color: white }

01:02:03.500 --> 01:02:05.250
Deep into the video
"""

# YouTube auto-caption style: word-level tags and rolling duplicate lines
AUTO_CAPTION_VTT = """WEBVTT

00:00:00.000 --> 00:00:01.900
<c>We're</c><00:00:00.500><c> no</c><00:00:00.800><c> strangers</c>

00:00:01.900 --> 00:00:03.500
We're no strangers
to love

00:00:03.500 --> 00:00:05.000
to love
you know the rules
"""


class TestParseVtt:
    """VTT parsing behavior."""

    def test_simple_cues(self):
        """Plain cues parse into ordered timed segments."""
        segments = parse_vtt(SIMPLE_VTT)

        assert len(segments) == 2
        assert segments[0].start == 0.0
        assert segments[0].end == 2.5
        assert segments[0].text == "We're no strangers to love"
        assert segments[1].text == "You know the rules and so do I"

    def test_hours_and_non_cue_blocks(self):
        """Header, NOTE and STYLE blocks are skipped; hour timestamps work."""
        segments = parse_vtt(VTT_WITH_HOURS_AND_METADATA)

        assert len(segments) == 1
        assert segments[0].start == 3723.5  # 1h 2m 3.5s
        assert segments[0].text == "Deep into the video"

    def test_auto_caption_tags_and_dedupe(self):
        """Inline tags are stripped and rolling duplicate lines dropped."""
        segments = parse_vtt(AUTO_CAPTION_VTT)

        texts = [s.text for s in segments]
        assert texts[0] == "We're no strangers"
        # Second cue repeats "We're no strangers" (dropped), adds "to love"
        assert texts[1] == "to love"
        # Third cue repeats "to love" (dropped), adds the new line
        assert texts[2] == "you know the rules"

    def test_empty_content(self):
        """Empty or header-only content yields no segments."""
        assert parse_vtt("") == []
        assert parse_vtt("WEBVTT\n") == []

    def test_cue_with_identifier_line(self):
        """Cues with an identifier line before the timing parse correctly."""
        vtt = "WEBVTT\n\ncue-1\n00:00:01.000 --> 00:00:02.000\nHello there\n"
        segments = parse_vtt(vtt)

        assert len(segments) == 1
        assert segments[0].text == "Hello there"


class TestCaptionFiles:
    """Files with the shape of the YouTube ones."""

    def test_automatic_captions(self):
        """Every line has the time it is spoken at, also before the screen is cleared."""
        content = (CAPTIONS_DIR / "auto.it.vtt").read_text(encoding="utf-8")
        assert "\n \n" in content, "the lines made of one space are gone from the file"

        segments = parse_vtt(content)

        assert [(s.start, s.end, s.text) for s in segments] == AUTO_IT_SEGMENTS
        assert segments_to_srt(segments).startswith(
            "1\n00:00:01,000 --> 00:00:03,000\nil gatto dorme perché\n\n2\n00:00:03,010 -->"
        )

    def test_manual_subtitles(self):
        """Character references are decoded after the tags are removed."""
        content = (CAPTIONS_DIR / "manual.en.vtt").read_text(encoding="utf-8")

        segments = parse_vtt(content)

        assert [(s.start, s.end, s.text) for s in segments] == [
            (0.5, 4.0, "The kettle is on the table, next to the blue cup."),
            (4.0, 8.25, "Tom & Anna say 2 < 3, and <b> is not a tag."),
            (3602.0, 3605.75, "That was all."),
        ]

    @pytest.mark.parametrize("newline", ["\r\n", "\r"])
    def test_other_line_endings(self, newline):
        """The three line endings that WebVTT allows give the same segments."""
        content = (CAPTIONS_DIR / "auto.it.vtt").read_text(encoding="utf-8")

        segments = parse_vtt(content.replace("\n", newline))

        assert [(s.start, s.end, s.text) for s in segments] == AUTO_IT_SEGMENTS

    def test_cues_separated_by_a_line_with_a_space(self):
        """A timing line starts a new cue even without an empty line before it."""
        segments = parse_vtt(SIMPLE_VTT.replace("\n\n", "\n \n"))

        assert [(s.start, s.end) for s in segments] == [(0.0, 2.5), (2.5, 5.0)]

    def test_long_video_and_indented_timing_line(self):
        """Hours can have more than two digits, and spaces can come first."""
        vtt = "WEBVTT\n\n  100:00:01.000 --> 100:00:02.500\nstill here\n"

        assert [(s.start, s.end) for s in parse_vtt(vtt)] == [(360001.0, 360002.5)]

    @pytest.mark.parametrize("start,count", [("02.000", 1), ("01.900", 1), ("02.001", 2)])
    def test_line_spoken_again_after_a_pause(self, start, count):
        """The same line is dropped while it stays on screen, not after a pause."""
        vtt = (
            "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nNo.\n\n"
            f"00:00:{start} --> 00:00:04.000\nNo.\n"
        )

        assert [s.text for s in parse_vtt(vtt)] == ["No."] * count

    def test_encoded_line_break_stays_in_the_segment(self):
        """An encoded line break cannot add a line to the text or a cue to the SRT."""
        vtt = "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\none&#10;&#10;2&#13;two\n"

        assert [s.text for s in parse_vtt(vtt)] == ["one  2 two"]


class TestRenderers:
    """Plain text and SRT rendering."""

    def test_segments_to_text(self):
        """Text output joins segments line by line."""
        segments = [
            TranscriptSegment(start=0.0, end=1.0, text="line one"),
            TranscriptSegment(start=1.0, end=2.0, text="line two"),
        ]

        assert segments_to_text(segments) == "line one\nline two"

    def test_segments_to_srt(self):
        """SRT output numbers cues and uses comma decimal separators."""
        segments = [TranscriptSegment(start=61.5, end=63.25, text="hello")]

        srt = segments_to_srt(segments)

        assert srt == "1\n00:01:01,500 --> 00:01:03,250\nhello\n"

    def test_empty_renderers(self):
        """Empty segment lists render as empty strings."""
        assert segments_to_text([]) == ""
        assert segments_to_srt([]) == ""
