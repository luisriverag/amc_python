"""Read the audio, subtitle and video tracks of Matroska and MP4 files."""

from __future__ import annotations

import struct
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

_LIMIT = 16 * 1024 * 1024
_MAX_ELEMENTS = 4096
_MAX_TRACKS = 200
# English names, with the codes of ISO 639-1 and ISO 639-2.
_LANGUAGES = {
    "Afrikaans": "af afr",
    "Albanian": "sq alb sqi",
    "Arabic": "ar ara",
    "Armenian": "hy arm hye",
    "Basque": "eu baq eus",
    "Bengali": "bn ben",
    "Bosnian": "bs bos",
    "Bulgarian": "bg bul",
    "Cantonese": "yue",
    "Catalan": "ca cat",
    "Chinese": "zh chi zho cmn",
    "Croatian": "hr hrv scr",
    "Czech": "cs cze ces",
    "Danish": "da dan",
    "Dutch": "nl dut nld",
    "English": "en eng",
    "Estonian": "et est",
    "Finnish": "fi fin",
    "French": "fr fre fra",
    "Galician": "gl glg",
    "Georgian": "ka geo kat",
    "German": "de ger deu",
    "Greek": "el gre ell",
    "Hebrew": "he heb iw",
    "Hindi": "hi hin",
    "Hungarian": "hu hun",
    "Icelandic": "is ice isl",
    "Indonesian": "id ind in",
    "Irish": "ga gle",
    "Italian": "it ita",
    "Japanese": "ja jpn",
    "Korean": "ko kor",
    "Latin": "la lat",
    "Latvian": "lv lav",
    "Lithuanian": "lt lit",
    "Macedonian": "mk mac mkd",
    "Malay": "ms may msa",
    "Norwegian": "no nor nb nob nn nno",
    "Persian": "fa per fas",
    "Polish": "pl pol",
    "Portuguese": "pt por",
    "Romanian": "ro rum ron",
    "Russian": "ru rus",
    "Serbian": "sr srp scc",
    "Slovak": "sk slo slk",
    "Slovenian": "sl slv",
    "Spanish": "es spa",
    "Swedish": "sv swe",
    "Tamil": "ta tam",
    "Telugu": "te tel",
    "Thai": "th tha",
    "Turkish": "tr tur",
    "Ukrainian": "uk ukr",
    "Urdu": "ur urd",
    "Vietnamese": "vi vie",
    "Welsh": "cy wel cym",
}
_CODES = {code: name for name, codes in _LANGUAGES.items() for code in codes.split()}
_NO_LANGUAGE = {"", "und", "zxx", "mis", "mul", "qaa"}
# Old QuickTime files number their languages. 0 is English, but also "not set" in many files.
_QUICKTIME = dict(
    enumerate("fr de it nl sv es da pt no he ja ar fi el is".split(), start=1),
)
_CHANNELS = {1: "1.0", 2: "2.0", 3: "2.1", 6: "5.1", 7: "6.1", 8: "7.1"}
_MATROSKA_CODECS = {
    "V_MPEG4/ISO/AVC": "AVC",
    "V_MPEGH/ISO/HEVC": "HEVC",
    "V_MPEG4/ISO/ASP": "MPEG-4",
    "V_MPEG4/ISO/SP": "MPEG-4",
    "V_MPEG2": "MPEG-2",
    "V_MPEG1": "MPEG-1",
    "V_MS/VFW/FOURCC": "VFW",
    "A_AC3": "AC-3",
    "A_EAC3": "E-AC-3",
    "A_DTS": "DTS",
    "A_TRUEHD": "TrueHD",
    "A_MPEG/L3": "MP3",
    "A_MPEG/L2": "MP2",
    "A_VORBIS": "Vorbis",
    "A_OPUS": "Opus",
    "A_FLAC": "FLAC",
    "A_PCM/INT/LIT": "PCM",
    "A_PCM/INT/BIG": "PCM",
}
_MP4_AUDIO = {
    b"mp4a": "AAC",
    b"ac-3": "AC-3",
    b"ec-3": "E-AC-3",
    b"alac": "ALAC",
    b"Opus": "Opus",
    b"fLaC": "FLAC",
    b".mp3": "MP3",
    b"dtsc": "DTS",
    b"dtsh": "DTS",
    b"dtsl": "DTS",
}


@dataclass(frozen=True)
class Track:
    kind: str  # video, audio or subtitles
    codec: str = ""
    language: str = ""
    channels: int = 0
    resolution: str = ""
    framerate: float | None = None


@dataclass(frozen=True)
class Tracks:
    tracks: tuple[Track, ...] = ()
    seconds: float | None = None

    def of(self, kind: str) -> list[Track]:
        return [track for track in self.tracks if track.kind == kind]

    def languages(self, kind: str) -> str:
        return ", ".join(dict.fromkeys(t.language for t in self.of(kind) if t.language))

    @property
    def codecs(self) -> str:
        return ", ".join(dict.fromkeys(t.codec for t in self.of("audio") if t.codec))

    @property
    def channels(self) -> str:
        shown = (channel_text(track.channels) for track in self.of("audio"))
        return ", ".join(dict.fromkeys(text for text in shown if text))

    @property
    def audio(self) -> str:
        shown = (f"{t.codec} {channel_text(t.channels)}".strip() for t in self.of("audio"))
        return ", ".join(dict.fromkeys(text for text in shown if text))


def language_name(code: str) -> str:
    """Return the English name of a language code. Other text stays as it is."""
    text = code.strip()
    base = text.casefold().replace("_", "-").partition("-")[0]
    return "" if base in _NO_LANGUAGE else _CODES.get(base, text)


def channel_text(count: int) -> str:
    return _CHANNELS.get(count, f"{count} channels") if count > 0 else ""


def _number(data: bytes, position: int, *, marker: bool) -> tuple[int, int]:
    """Read a number of variable size. Element names keep their marker bit."""
    first = data[position]
    length = 9 - first.bit_length()
    if not first or position + length > len(data):
        raise ValueError("invalid Matroska number")
    value = int.from_bytes(data[position : position + length], "big")
    if not marker:
        value &= (1 << 7 * length) - 1
        if value == (1 << 7 * length) - 1:
            value = -1  # The size is not known.
    return value, position + length


def _elements(data: bytes) -> Iterator[tuple[int, bytes]]:
    position = 0
    for _ in range(_MAX_ELEMENTS):
        if position >= len(data):
            return
        name, position = _number(data, position, marker=True)
        size, position = _number(data, position, marker=False)
        end = len(data) if size < 0 else position + size
        if end > len(data):
            raise ValueError("a Matroska element is cut off")
        yield name, data[position:end]
        position = end


def _stream_element(stream: BinaryIO) -> tuple[int, int] | None:
    start = stream.tell()
    head = stream.read(12)
    if len(head) < 2:
        return None
    name, position = _number(head, 0, marker=True)
    size, position = _number(head, position, marker=False)
    stream.seek(start + position)
    return name, size


def _float(data: bytes) -> float:
    formats = {4: ">f", 8: ">d"}
    return struct.unpack(formats[len(data)], data)[0] if len(data) in formats else 0.0


def _text(data: bytes) -> str:
    return data.split(b"\0")[0].decode("utf-8", errors="replace").strip()


def _matroska_track(data: bytes) -> Track | None:
    parts = dict(_elements(data))
    kind = {1: "video", 2: "audio", 17: "subtitles"}.get(
        int.from_bytes(parts.get(0x83, b""), "big")
    )
    if kind is None:
        return None
    codec = _text(parts.get(0x86, b""))
    short = codec.removeprefix("V_").removeprefix("A_").partition("/")[0]
    shown = _MATROSKA_CODECS.get(codec) or _MATROSKA_CODECS.get(codec.partition("/")[0]) or short
    # A track without a language is English, says the format.
    language = _text(parts.get(0x22B59D) or parts.get(0x22B59C) or b"eng")
    resolution, framerate, channels = "", None, 0
    if kind == "video":
        size = dict(_elements(parts.get(0xE0, b"")))
        width, height = (int.from_bytes(size.get(key, b""), "big") for key in (0xB0, 0xBA))
        resolution = f"{width}x{height}" if width and height else ""
        if duration := int.from_bytes(parts.get(0x23E383, b""), "big"):
            framerate = round(1_000_000_000 / duration, 3)
    elif kind == "audio":
        channels = int.from_bytes(dict(_elements(parts.get(0xE1, b""))).get(0x9F, b"\1"), "big")
    return Track(kind, shown, language_name(language), channels, resolution, framerate)


def read_matroska(path: Path) -> Tracks:
    """Read an MKV or WebM file. The tracks come before the video data."""
    size = path.stat().st_size
    tracks: list[Track] = []
    seconds = None
    with path.open("rb") as stream:
        head = _stream_element(stream)
        if head is None or head[0] != 0x1A45DFA3 or head[1] < 0:
            raise ValueError("this is not a Matroska file")
        stream.seek(head[1], 1)
        segment = _stream_element(stream)
        if segment is None or segment[0] != 0x18538067:
            raise ValueError("the Matroska file has no segment")
        for _ in range(_MAX_ELEMENTS):
            element = _stream_element(stream)
            if element is None or element[1] < 0 or element[0] == 0x1F43B675:
                break
            name, length = element
            if name in {0x1549A966, 0x1654AE6B}:
                if length > min(size, _LIMIT):
                    raise ValueError("the Matroska details are too large")
                data = stream.read(length)
                if name == 0x1549A966:
                    parts = dict(_elements(data))
                    scale = int.from_bytes(parts.get(0x2AD7B1, b""), "big") or 1_000_000
                    seconds = _float(parts.get(0x4489, b"")) * scale / 1_000_000_000 or None
                else:
                    found = (_matroska_track(d) for n, d in _elements(data) if n == 0xAE)
                    tracks += [track for track in found if track][:_MAX_TRACKS]
            else:
                stream.seek(length, 1)
    if seconds is not None and not 0 < seconds < 10_000_000:
        seconds = None
    return Tracks(tuple(tracks), seconds)


def _boxes(data: bytes) -> Iterator[tuple[bytes, bytes]]:
    position = 0
    while position + 8 <= len(data):
        size = int.from_bytes(data[position : position + 4], "big")
        if size < 8 or position + size > len(data):
            return
        yield data[position + 4 : position + 8], data[position + 8 : position + size]
        position += size


def _box(data: bytes, *names: bytes) -> bytes:
    for name in names:
        data = next((payload for kind, payload in _boxes(data) if kind == name), b"")
    return data


def _mp4_track(track: bytes) -> Track | None:
    media = _box(track, b"mdia")
    kind = {b"soun": "audio", b"subt": "subtitles", b"sbtl": "subtitles", b"text": "subtitles"}.get(
        _box(media, b"hdlr")[8:12]
    )
    if kind is None:
        return None
    header = _box(media, b"mdhd")
    place = 32 if header[:1] == b"\1" else 20
    packed = int.from_bytes(header[place : place + 2], "big")
    letters = [((packed >> shift) & 31) for shift in (10, 5, 0)]
    if packed < 0x400:
        language = _QUICKTIME.get(packed, "")
    else:
        # 0x7FFF means that the language is not known.
        known = all(1 <= letter <= 26 for letter in letters)
        language = "".join(chr(letter + 0x60) for letter in letters) if known else ""
    entry = _box(media, b"minf", b"stbl", b"stsd")[8:]
    codec, channels = "", 0
    if kind == "audio" and len(entry) >= 26:
        codec = _MP4_AUDIO.get(entry[4:8], entry[4:8].decode("latin-1").strip("\0 ").upper())
        channels = int.from_bytes(entry[24:26], "big")
    return Track(kind, codec, language_name(language), channels if channels < 64 else 0)


def read_mp4(movie: bytes) -> Tracks:
    """Read the sound and subtitle tracks from the ``moov`` part of an MP4 file."""
    found = (_mp4_track(payload) for kind, payload in _boxes(movie) if kind == b"trak")
    return Tracks(tuple([track for track in found if track][:_MAX_TRACKS]))
