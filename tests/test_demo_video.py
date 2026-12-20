"""Read only the fixed-format metadata of the two published FFmpeg assets."""
from pathlib import Path
import re
from struct import unpack_from

import pytest


ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demo"
FILMS = [
    ("v0.9", "walkthrough", 110, 19),
    ("agent", "agent", 54, 11),
]


def boxes(data):
    """These small MP4s have ordinary 32-bit box sizes and no trailing padding."""
    offset = 0
    while offset < len(data):
        size, kind = unpack_from(">I4s", data, offset)
        assert 8 <= size <= len(data) - offset
        yield kind, data[offset + 8:offset + size]
        offset += size


def child(parent, name):
    payload, = (body for kind, body in boxes(parent) if kind == name)
    return payload


@pytest.mark.parametrize("suffix,base,seconds,count", FILMS)
def test_published_film_has_one_silent_full_hd_video_track(suffix, base, seconds, count):
    data = memoryview((DEMO / f"margin-sentinel-{suffix}.mp4").read_bytes())
    kinds = [key for key, _ in boxes(data)]
    assert kinds[0] == b"ftyp" and kinds.index(b"moov") < kinds.index(b"mdat")
    # Unpacking exactly one trak catches added audio, even on a muted player.
    media = child(child(child(data, b"moov"), b"trak"), b"mdia")
    assert child(media, b"hdlr")[8:12] == b"vide"
    header = child(media, b"mdhd")
    assert header[0] == 0
    scale, duration = unpack_from(">II", header, 12)
    assert scale > 0 and duration == seconds * scale
    table = child(child(media, b"minf"), b"stbl")
    desc = child(child(table, b"stsd")[8:], b"avc1")
    assert unpack_from(">HH", desc, 24) == (1920, 1080)
    assert unpack_from(">I", child(table, b"stsz"), 8)[0] == 25 * seconds
    entries, frames, delta = unpack_from(">III", child(table, b"stts"), 4)
    assert (entries, frames, delta * 25) == (1, 25 * seconds, scale)
    assert (DEMO / f"{base}-cover.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def stamp(value):
    match = re.fullmatch(r"00:([0-5]\d):([0-5]\d),000", value)
    assert match
    minute, second = map(int, match.groups())
    return minute * 60 + second


@pytest.mark.parametrize("suffix,base,seconds,count", FILMS)
def test_chinese_subtitles_cover_entire_film(suffix, base, seconds, count):
    blocks = (DEMO / f"{base}.srt").read_text(encoding="utf-8-sig").strip().split("\n\n")
    assert len(blocks) == count
    elapsed = 0
    for number, block in enumerate(blocks, start=1):
        label, timing, sentence = block.splitlines()
        begin, end = map(stamp, timing.split(" --> "))
        assert int(label) == number
        assert elapsed == begin < end
        assert re.search("[一-龥]", sentence)
        elapsed = end
    assert elapsed == seconds
