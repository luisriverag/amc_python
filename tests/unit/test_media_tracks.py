"""Languages, subtitles and channels of small handmade video files."""

import struct

import pytest

from amc.media import inspect_media, movie_from_media
from amc.media_tracks import channel_text, language_name, read_matroska


def element(name, data):
    if isinstance(data, int):
        data = data.to_bytes(4, "big")
    elif isinstance(data, str):
        data = data.encode()
    size = (len(data) | 1 << 56).to_bytes(8, "big")
    return bytes.fromhex(name) + size + data


def matroska(*tracks, seconds=90.0):
    info = element("2ad7b1", 1_000_000) + element("4489", struct.pack(">d", seconds * 1000))
    entries = b"".join(element("ae", track) for track in tracks)
    body = element("ec", b"\0" * 50) + element("1549a966", info) + element("1654ae6b", entries)
    # A live recording does not know the size of its segment.
    return element("1a45dfa3", b"") + bytes.fromhex("18538067") + b"\x01" + b"\xff" * 7 + body


VIDEO = (
    element("83", 1)
    + element("86", "V_MPEG4/ISO/AVC")
    + element("23e383", 40_000_000)
    + element("e0", element("b0", 1920) + element("ba", 1080))
)


def sound(language, codec="A_AC3", channels=6, name="22b59c"):
    code = element(name, language) if language else b""
    return element("83", 2) + element("86", codec) + code + element("e1", element("9f", channels))


def subtitle(language):
    return element("83", 17) + element("86", "S_TEXT/UTF8") + element("22b59c", language)


def test_matroska_tracks(tmp_path):
    path = tmp_path / "film.mkv"
    path.write_bytes(
        matroska(
            VIDEO,
            sound("fre"),
            sound("de-AT", "A_DTS", 2, name="22b59d"),
            sound("", "A_AC3", 6),
            subtitle("spa"),
            subtitle("und"),
            subtitle("spa"),
        )
    )
    info = inspect_media(path)
    assert (info.length_seconds, info.resolution, info.framerate) == (90, "1920x1080", 25.0)
    assert info.languages == "French, German, English" and info.subtitles == "Spanish"
    assert info.audio_format == "AC-3 5.1, DTS 2.0"
    assert (info.audio_codec, info.audio_channels) == ("AC-3, DTS", "5.1, 2.0")
    movie = movie_from_media(path)
    assert movie.languages == info.languages and movie.subtitles == "Spanish"


def box(name, data):
    return (len(data) + 8).to_bytes(4, "big") + name + data


def mp4_track(kind, language, codec=b"mp4a", channels=2):
    packed = language
    if isinstance(language, str):
        packed = 0
        for letter in language:
            packed = packed << 5 | ord(letter) - 0x60
    header = box(b"mdhd", bytes(20) + packed.to_bytes(2, "big") + bytes(2))
    handler = box(b"hdlr", bytes(8) + kind + bytes(12))
    entry = box(codec, bytes(16) + channels.to_bytes(2, "big") + bytes(10))
    table = box(b"minf", box(b"stbl", box(b"stsd", bytes(8) + entry)))
    return box(b"trak", box(b"mdia", header + handler + table))


@pytest.mark.parametrize("suffix", [".mp4", ".mov", ".m4v"])
def test_mp4_tracks(tmp_path, suffix):
    path = tmp_path / f"film{suffix}"
    tracks = (
        mp4_track(b"soun", "ita", b"ac-3", 6)
        + mp4_track(b"soun", 0x7FFF)
        + mp4_track(b"soun", 2)
        + mp4_track(b"sbtl", "fin")
        + mp4_track(b"meta", "swe")
    )
    head = box(b"mvhd", bytes(12) + (600).to_bytes(4, "big") + (6000).to_bytes(4, "big"))
    path.write_bytes(box(b"ftyp", b"isom" + bytes(4)) + box(b"moov", head + tracks))
    info = inspect_media(path)
    assert info.languages == "Italian, German" and info.subtitles == "Finnish"
    assert info.audio_format == "AC-3 5.1, AAC 2.0" and info.length_seconds == 10


def test_broken_matroska_files_stay_usable(tmp_path):
    whole = matroska(VIDEO, sound("fre"))
    path = tmp_path / "film.mkv"
    for end in range(0, len(whole), 7):
        path.write_bytes(whole[:end])
        assert inspect_media(path).name == "film"
    huge = element("1a45dfa3", b"") + bytes.fromhex("18538067") + b"\x01" + b"\xff" * 7
    path.write_bytes(huge + bytes.fromhex("1654ae6b") + (1 << 56 | 1 << 40).to_bytes(8, "big"))
    with pytest.raises(ValueError, match="too large"):
        read_matroska(path)
    assert inspect_media(path).languages == ""


def test_names():
    names = [language_name(c) for c in ("ger", "deu", "pt-BR", "UND", "", "xx", "Klingon")]
    assert names == ["German", "German", "Portuguese", "", "", "xx", "Klingon"]
    assert [channel_text(c) for c in (0, 1, 6, 8, 12)] == ["", "1.0", "5.1", "7.1", "12 channels"]


def test_avi_stream_lists(tmp_path):
    def chunk(key, data):
        return key + struct.pack("<I", len(data)) + data + bytes(len(data) % 2)

    def stream(kind, lang, fmt):
        header = chunk(b"strh", kind + bytes(10) + struct.pack("<H", lang) + bytes(40))
        return chunk(b"LIST", b"strl" + header + chunk(b"strf", fmt))

    streams = stream(b"auds", 0x0409, struct.pack("<HH", 0x2000, 6)) + stream(b"txts", 0x040C, b"")
    path = tmp_path / "test.avi"
    path.write_bytes(
        chunk(b"RIFF", b"AVI " + chunk(b"JUNK", b"x") + chunk(b"LIST", b"hdrl" + streams))
    )
    movie = movie_from_media(path)
    assert (movie.languages, movie.subtitles, movie.audio_format) == (
        "English",
        "French",
        "AC-3 5.1",
    )
    path.write_bytes(path.read_bytes()[:-3])
    assert not inspect_media(path).languages


def test_dvd_title_attributes_respect_media_root(tmp_path):
    folder = tmp_path / "VIDEO_TS"
    folder.mkdir()
    video = folder / "VTS_01_1.VOB"
    video.touch()
    data = bytearray(1024)
    data[:12] = b"DVDVIDEO-VTS"
    data[0x203:0x208] = b"\x01\x04\x05es"
    data[0x255:0x25A] = b"\x01\x01\x00fr"
    sidecar = folder / "VTS_01_0.IFO"
    sidecar.write_bytes(data)
    info = inspect_media(video, media_root=folder)
    assert (info.languages, info.subtitles, info.audio_format) == ("Spanish", "French", "AC-3 5.1")
    other = sidecar.rename(tmp_path / "elsewhere.IFO")
    sidecar.symlink_to(other)
    assert not inspect_media(video, media_root=folder).languages


def test_bluray_clip_attributes(tmp_path):
    (tmp_path / "STREAM").mkdir()
    (tmp_path / "CLIPINF").mkdir()
    clip = tmp_path / "STREAM/00001.m2ts"
    clip.touch()
    body = bytes([0, 1]) + bytes(6) + bytes([2, 0])
    body += b"\x11\x00\x05\x81\x31deu\x12\x00\x04\x90ita"
    header = b"HDMV0200" + bytes(4) + (28).to_bytes(4, "big") + bytes(12)
    (tmp_path / "CLIPINF/00001.clpi").write_bytes(header + len(body).to_bytes(4, "big") + body)
    info = inspect_media(clip, media_root=tmp_path)
    assert (info.languages, info.subtitles, info.audio_format) == ("German", "Italian", "AC-3 2.0")
