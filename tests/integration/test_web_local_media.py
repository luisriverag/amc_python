"""Movie playback uses an approved server path or a browser-local file."""

import shutil
import subprocess

import pytest
from test_access_table import sign_in, web_server

from amc.application import CatalogService
from amc.model import Movie


def test_local_media_uses_only_visible_media_paths(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many(
        [
            Movie(title="Private", extras={"media_path": "private.mp4"}),
            Movie(title="Script", file_path="code.js"),
            Movie(title="Remote", file_path="https://example.test/film.mp4"),
            Movie(title="Film", file_path="John's <Movie>.mp4"),
        ]
    )
    with web_server(service.path) as (_, request):
        for number in range(1, 4):
            page = request(f"/movie/{number}")[2]
            assert b"id='local-media'" not in page and b"private.mp4" not in page
        status, headers, page = request("/movie/4?movie_view=template")
        assert status == 200 and "media-src blob: 'self';" in headers["Content-Security-Policy"]
        assert b"data-path='John&#x27;s &lt;Movie&gt;.mp4'" in page
        assert request("/media/4")[0] == 404


@pytest.mark.skipif(
    not shutil.which("chromium") or not shutil.which("ffmpeg"),
    reason="requires Chromium and FFmpeg",
)
def test_folder_media_selection_stays_local_and_requires_play(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add(
        Movie(title="Film", url="https://example.com/film", file_path=r"C:\Media\A\film.webm")
    )
    root = tmp_path / "videos"
    for folder in ("A", "B"):
        (root / folder).mkdir(parents=True)
    clip = root / "A" / "film.webm"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=black:s=32x32:d=2",
            "-c:v",
            "libvpx",
            "-threads",
            "1",
            str(clip),
        ],
        check=True,
    )
    service.add(Movie(title="Server clip", file_path="videos/A/film.webm"))
    (root / "B" / "film.webm").write_bytes(b"not media")
    # Keep both directory selections stable while Chromium enumerates them.
    # Moving the active clip can race a pending read from the blob player.
    ambiguous = tmp_path / "ambiguous"
    for folder_name in ("B", "C"):
        (ambiguous / folder_name).mkdir(parents=True)
        (ambiguous / folder_name / "film.webm").write_bytes(b"not media")
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 360, "height": 780})
        page.set_default_timeout(5000)
        page.goto(base + "/movie/1")
        page.context.grant_permissions(["clipboard-read", "clipboard-write"])
        page.get_by_text("Copy URL", exact=True).click()
        page.get_by_text("Copied", exact=True).wait_for()
        assert page.evaluate("navigator.clipboard.readText()") == "https://example.com/film"
        panel = page.locator("#local-media")
        page.locator("#play-movie").click()
        requests = []
        page.on("request", lambda req: requests.append(req) if req.method != "GET" else None)
        single = panel.locator("#local-file")
        single.set_input_files(service.path)
        status = panel.locator("[role=status]")
        playwright.expect(status).to_contain_text("No matching filename")
        folder = panel.locator("#local-folder")
        playwright.expect(folder).to_be_visible()
        folder.set_input_files(root)
        video = panel.locator("video")
        playwright.expect(status).to_contain_text("A/film.webm")
        playwright.expect(video).to_be_visible()
        page.wait_for_function("""() => {
          const player = document.querySelector("#local-media video");
          if (player.error) throw new Error(player.error.message || "Video metadata unavailable");
          return player.readyState >= player.HAVE_METADATA;
        }""")
        assert video.evaluate("el => el.controls && el.paused && el.src.startsWith('blob:')")
        video.evaluate("el => el.play()")
        assert video.evaluate("el => !el.paused")
        panel.locator("button").click()
        playwright.expect(video).to_be_hidden()
        assert video.get_attribute("src") is None
        page.locator("#play-movie").click()
        playwright.expect(folder).to_have_value("")
        folder.set_input_files(ambiguous)
        playwright.expect(status).to_contain_text("Several files match")
        assert video.is_hidden() and not requests
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/movie/1?movie_view=template")
        assert page.locator("#play-movie + a[rel=next]").count() == 1
        assert page.locator("summary", has_text="Play Media").count() == 0
        page.locator("#play-movie").click()
        playwright.expect(status).to_contain_text("cannot play")
        panel.get_by_text("Edit file path").click()
        playwright.expect(page.locator("input[name=file_path]")).to_be_focused()
        page.goto(base + "/movie/2")
        page.locator("#play-movie").click()
        page.wait_for_function('() => document.querySelector("#local-media video").currentTime > 0')
        assert panel.get_by_text("Edit file path").is_hidden()
        page.keyboard.press("Escape")
        playwright.expect(panel).to_be_hidden()
        assert video.get_attribute("src") is None
        page.goto(base + "/edit/new")
        requests.clear()
        info = page.locator(".media-info")
        info.locator("summary").click()
        info.get_by_label("Read duration", exact=False).check()
        info.locator("input[type=file]").set_input_files(clip)
        info.locator("button").click()
        playwright.expect(page.locator("[name=resolution]")).to_have_value("32x32")
        assert page.locator("[name=length]").input_value() == "1"
        assert not requests
        browser.close()


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_local_media_browse_uses_only_filename(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Film", url="file:///private/My%20Film.mp4"))
    clip = tmp_path / "example.webm"
    clip.write_bytes(b"private media contents")
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        body = request("/movie/1")[2]
        assert b"data-path='My Film.mp4'" in body and b"/private/" not in body
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_default_timeout(5000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/edit/1")
        for name in ("url", "file_path"):
            field = page.locator(f".editor-form [name={name}]")
            picker = field.locator("xpath=../following-sibling::label[1]/input[@type='file']")
            assert picker.get_attribute("name") is None
            picker.set_input_files(clip)
            assert field.input_value() == "example.webm"
        with page.expect_request(lambda r: r.method == "POST") as posted:
            page.locator(".editor-actions button:not([type=button])").first.click()
        assert "private media contents" not in posted.value.post_data
        assert str(tmp_path) not in posted.value.post_data
        browser.close()


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_local_track_fields_and_size_string(tmp_path):
    from dataclasses import replace

    from amc.custom_fields import custom_field_definitions
    from amc.storage import load

    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Original", subtitles="Italian", languages="French"))
    for tag, key in [("Channels", "AudioChannels"), ("Sizes", "SizeStr")]:
        service.add_custom_field_definition(
            namespace="native", tag=tag, label=tag, field_type="ftString"
        )
        item = next(f for f in custom_field_definitions(service.catalog.metadata) if f.tag == tag)
        service.edit_custom_field_definition(
            item, label=tag, choices=item.choices, options=replace(item.options, media_info=key)
        )

    def box(name, data):
        return (len(data) + 8).to_bytes(4, "big") + name + data

    def track(kind, lang):
        packed = sum((ord(c) - 96) << shift for c, shift in zip(lang, (10, 5, 0), strict=True))
        header = box(b"mdhd", bytes(20) + packed.to_bytes(2, "big") + bytes(2))
        handler = box(b"hdlr", bytes(8) + kind + bytes(12))
        sample = box(b"ac-3", bytes(16) + b"\x00\x06" + bytes(10))
        table = box(b"minf", box(b"stbl", box(b"stsd", bytes(8) + sample)))
        return box(b"trak", box(b"mdia", header + handler + table))

    clip = tmp_path / "Movie.mp4"
    clip.write_bytes(
        box(b"ftyp", b"isom" + bytes(4))
        + box(b"mdat", bytes(1024))
        + box(b"moov", track(b"soun", "eng") + track(b"sbtl", "spa"))
    )
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_default_timeout(6000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/edit/1")
        requests = []
        page.on("request", lambda r: requests.append(r) if r.method != "GET" else None)
        panel = page.locator(".media-info")
        panel.locator("summary").click()
        panel.get_by_label("Read duration", exact=False).check()
        panel.get_by_label("Replace existing values").check()
        panel.get_by_label("Clear missing track and video details").check()
        panel.get_by_label("Title", exact=True).uncheck()
        picker = panel.locator("input[type=file]")
        picker.set_input_files(clip)
        panel.locator("button").click()
        playwright.expect(page.locator("[name=languages]")).to_have_value("English")
        assert page.locator("[name=title]").input_value() == "Original"
        assert page.locator("[name=subtitles]").input_value() == "Spanish"
        assert page.locator("[name=audio_format]").input_value() == "AC-3 5.1"
        assert page.locator("[name=custom_0]").input_value() == "5.1"
        panel.locator("summary").click()
        clip.write_bytes(box(b"moov", track(b"soun", "deu")))
        picker.set_input_files(clip)
        panel.locator("button").click()
        playwright.expect(page.locator("[name=languages]")).to_have_value("German")
        assert page.locator("[name=subtitles]").input_value() == ""
        panel.locator("summary").click()
        clip2 = tmp_path / "Part.mp4"
        clip2.write_bytes(b"abc")
        picker.set_input_files([clip, clip2])
        panel.locator("button").click()
        expected = str(clip.stat().st_size) + "+3"
        assert page.locator("[name=custom_1]").input_value() == expected
        assert not requests
        with page.expect_navigation():
            page.locator(".editor-actions button:not([type=button])").click()
        movie = load(service.path).get(1)
        assert movie.extras["Sizes"] == expected and movie.extras["Channels"] == "5.1"
        browser.close()


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_local_avi_and_matroska_tracks_and_url_command(tmp_path):
    import struct

    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Film", url="https://example.test/film"))

    def element(identifier, payload):
        return bytes.fromhex(identifier) + bytes([128 + len(payload)]) + payload

    audio = (
        element("83", b"\x02")
        + element("86", b"A_OPUS")
        + element("22b59c", b"deu")
        + element("e1", element("9f", b"\x02"))
    )
    sub = element("83", b"\x11") + element("22b59c", b"fra")
    mkv = element("1a45dfa3", b"") + element(
        "18538067", element("1654ae6b", element("ae", audio) + element("ae", sub))
    )

    def chunk(identifier, payload):
        return identifier + struct.pack("<I", len(payload)) + payload + bytes(len(payload) % 2)

    stream = chunk(b"strh", b"auds" + bytes(10) + struct.pack("<H", 0x0409))
    stream += chunk(b"strf", struct.pack("<HH", 0x2000, 6))
    avi = chunk(b"RIFF", b"AVI " + chunk(b"LIST", b"hdrl" + chunk(b"LIST", b"strl" + stream)))
    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_default_timeout(6000)
        page.goto(base + "/")
        page.locator(".command-bar summary", has_text="Movie").click()
        page.locator(".command-bar details[open] button", has_text="Movie URL and files").click()
        page.wait_for_url("**#movie-url")
        assert "movie_view=template" not in page.url
        assert page.locator("#movie-url:focus").get_attribute("href") == "https://example.test/film"
        read = "bytes => localTracks(new File([new Uint8Array(bytes)], 'film'))"
        tracks = page.evaluate(read, list(mkv))
        assert tracks["languages"] == "German" and tracks["subtitles"] == "French"
        assert tracks["audio_format"] == "Opus 2.0"
        tracks = page.evaluate(read, list(avi))
        assert tracks["languages"] == "English" and tracks["audio_format"] == "AC-3 5.1"
        assert page.evaluate(read, list(avi[:-2])) == {}
        browser.close()


@pytest.mark.skipif(not shutil.which("chromium"), reason="requires system Chromium")
def test_local_track_seeks_and_companion_subtitles(tmp_path):
    """Padding before tracks must not consume the read budget or hide valid metadata."""
    playwright = pytest.importorskip("playwright.sync_api")
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Original"))
    padding = 9 * 1024 * 1024

    def box(name, data):
        return (8 + len(data)).to_bytes(4, "big") + name + data

    def track(kind, language):
        header = box(b"hdlr", bytes(8) + kind)
        tag = box(b"elng", bytes(4) + language + b"\x00")
        return box(b"trak", box(b"mdia", header + tag))

    mp4 = tmp_path / "Film.mp4"
    entries = track(b"soun", b"de-AT") + track(b"sbtl", b"fr")
    with mp4.open("wb") as stream:
        stream.write((padding + 16 + len(entries)).to_bytes(4, "big") + b"moov")
        stream.write((padding + 8).to_bytes(4, "big") + b"free")
        stream.seek(padding, 1)
        stream.write(entries)

    def element(identifier, payload):
        return bytes.fromhex(identifier) + bytes([128 + len(payload)]) + payload

    mkv = tmp_path / "Film.mkv"
    audio = element("83", b"\x02") + element("22b59d", b"es-MX")
    sub = element("83", b"\x11") + element("22b59c", b"ita")
    with mkv.open("wb") as stream:
        stream.write(element("1a45dfa3", b"") + bytes.fromhex("18538067ffec"))
        stream.write((padding | 1 << 28).to_bytes(4, "big"))
        stream.seek(padding, 1)
        stream.write(element("1654ae6b", element("ae", audio) + element("ae", sub)))

    def chunk(key, payload):
        return key + len(payload).to_bytes(4, "little") + payload + bytes(len(payload) % 2)

    avi = tmp_path / "Film.avi"
    stream_header = chunk(b"strh", b"txts" + bytes(12)) + chunk(b"strn", b"French")
    header = chunk(b"LIST", b"hdrl" + chunk(b"LIST", b"strl" + stream_header))
    with avi.open("wb") as stream:
        stream.write(b"RIFF" + (padding + 12 + len(header)).to_bytes(4, "little") + b"AVI ")
        stream.write(b"JUNK" + padding.to_bytes(4, "little"))
        stream.seek(padding, 1)
        stream.write(header)

    with web_server(service.path) as (_, request), playwright.sync_playwright() as driver:
        base = f"http://127.0.0.1:{request.port}"
        browser = driver.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_default_timeout(8000)
        page.goto(base + "/login")
        page.locator("[name=secret]").fill("test-editor-secret")
        page.locator("[name=secret]").press("Enter")
        page.wait_for_url(base + "/")
        page.goto(base + "/edit/new")
        panel = page.locator(".media-info")
        panel.locator("summary").click()
        picker = panel.locator("input[type=file]")
        requests = []
        page.on("request", lambda r: requests.append(r) if r.method != "GET" else None)
        for file, languages, subtitles in [
            (mp4, "German", "French"),
            (mkv, "Spanish", "Italian"),
            (avi, None, "French"),
        ]:
            picker.set_input_files(file)
            result = picker.evaluate("""async input => {
              const file=input.files[0];
              let bytes=0;
              const data=await localTracks({name:file.name,size:file.size,slice(start,end){
                bytes+=end-start;
                return file.slice(start,end);
              }});
              return {bytes,data};
            }""")
            assert result["bytes"] < 1024
            assert result["data"].get("languages") == languages
            assert result["data"]["subtitles"] == subtitles
        subtitles = []
        for name in (
            "Film.fr.vtt",
            "Film.pt-BR.forced.srt",
            "film.English.sdh.ass",
            "Other.de.srt",
        ):
            companion = tmp_path / name
            companion.write_text("Contents must not count towards movie size.")
            subtitles.append(companion)
        picker.set_input_files(subtitles)
        assert panel.locator("button").is_disabled()
        picker.set_input_files([*subtitles, mp4])
        assert "other.de.srt" in panel.inner_text().lower()
        panel.get_by_label("Read duration", exact=False).check()
        panel.locator("button").click()
        playwright.expect(page.locator("[name=languages]")).to_have_value("German")
        assert page.locator("[name=subtitles]").input_value() == "French, Portuguese, English"
        assert page.locator("[name=media_count]").input_value() == "1"
        assert page.locator("[name=file_size]").input_value() == str(mp4.stat().st_size)
        assert page.locator("[name=file_path]").input_value() == "Film.mp4"
        assert not requests
        browser.close()


def test_saved_video_supports_seeking_and_stays_inside_media_root(tmp_path):
    root = tmp_path / "videos"
    root.mkdir()
    video = root / "clip.mp4"
    video.write_bytes(b"0123456789")
    (tmp_path / "outside.mp4").write_bytes(b"outside")
    (root / ".hidden.mp4").write_bytes(b"hidden")
    (root / "data.json").write_bytes(b"data")
    service = CatalogService(tmp_path / "movies.json")
    paths = [
        "videos/clip.mp4",
        "outside.mp4",
        "videos/../outside.mp4",
        "videos/.hidden.mp4",
        "videos/data.json",
        str(video),
    ]
    service.add_many([Movie(title=str(index), file_path=name) for index, name in enumerate(paths)])
    with web_server(service.path, media_root=root) as (_, request):
        cookie = sign_in(request)

        def play(number=1, **headers):
            return request(f"/edit/{number}/play", cookie=cookie, **headers)

        assert request("/edit/1/play")[0] == 403
        assert play(6)[2] == video.read_bytes()
        status, headers, body = play(Range="bytes=2-4")
        assert (status, headers["Content-Range"], headers["Content-Type"], body) == (
            206,
            "bytes 2-4/10",
            "video/mp4",
            b"234",
        )
        assert play(Range="bytes=-2")[2] == b"89"
        assert play(Range="bytes=8-")[2] == b"89"
        assert play(Range="bytes=10-")[0] == 416
        for number in range(2, 6):
            assert play(number)[0] == 404
