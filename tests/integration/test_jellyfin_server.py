"""The Jellyfin import against a simulated HTTPS server on this computer."""

import io
import json
import ssl
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from PIL import Image

from amc import connectors
from amc.application import CatalogService
from amc.cli import main
from amc.connectors import jellyfin_movies
from amc.import_plan import ImportPlan

CERTIFICATE = Path(__file__).with_name("local_https.pem")
TOKEN = "test-key-123"
MOVIE = {
    "Id": "a1",
    "Name": "The Glass Harbour",
    "OriginalTitle": "Le Port de verre",
    "Overview": "A quiet town.",
    "ProductionYear": 1987,
    "RunTimeTicks": 61_200_000_000,
    "Genres": ["Drama", "Mystery"],
    "OfficialRating": "PG-13",
    "CommunityRating": 7.6,
    "DateCreated": "2020-01-02T03:04:05.0000000Z",
    "Path": "/films/harbour.mkv",
    "ProviderIds": {"Imdb": "tt0000001", "Tmdb": "77"},
    "People": [
        {"Name": "Anna Lind", "Role": "Marie", "Type": "Actor"},
        {"Name": "Eva Moor", "Type": "Director"},
        {"Name": "Jo Pen", "Type": "Lyricist"},
    ],
    "Studios": [{"Name": "Lantern Films", "Id": "9"}],
    "MediaStreams": [
        {"Type": "Video", "Codec": "hevc", "Width": 3840, "Height": 2160},
        {"Type": "Audio", "Codec": "eac3", "Language": "fra", "Channels": 6},
        {"Type": "Subtitle", "Codec": "srt", "Language": "eng"},
    ],
    "UserData": {"Played": True, "LastPlayedDate": "2021-03-04T20:00:00Z"},
    "ImageTags": {"Primary": "x"},
}


class Server(ThreadingHTTPServer):
    """Answers with *reply*, and remembers the paths and keys of all requests."""

    daemon_threads = True

    def __init__(self, reply):
        self.requests = []
        self.reply = reply
        super().__init__(("localhost", 0), Handler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(CERTIFICATE)
        self.socket = context.wrap_socket(
            self.socket, server_side=True, do_handshake_on_connect=False
        )
        threading.Thread(target=self.serve_forever, args=(0.02,), daemon=True).start()

    @property
    def address(self):
        return f"https://localhost:{self.server_address[1]}"

    def handle_error(self, request, client_address):
        pass  # The client ends some connections on purpose.


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.requests.append((self.path, self.headers.get("Authorization", "")))
        self.server.reply(self)

    def answer(self, data, status=200, **headers):
        raw = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(status)
        for name, value in {"Content-Length": str(len(raw)), **headers}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args):
        pass


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setenv("SSL_CERT_FILE", str(CERTIFICATE))
    started = []

    def start(reply):
        started.append(Server(reply))
        return started[-1]

    yield start
    for item in started:
        item.shutdown()
        item.server_close()


def library(movies):
    def reply(handler):
        url = urlsplit(handler.path)
        if url.path.endswith("/Images/Primary"):
            handler.answer(poster())
            return
        query = parse_qs(url.query)
        start, limit = int(query["StartIndex"][0]), int(query["Limit"][0])
        handler.answer({"Items": movies[start : start + limit], "TotalRecordCount": len(movies)})

    return reply


def poster():
    data = io.BytesIO()
    Image.new("RGB", (20, 30), "red").save(data, "PNG")
    return data.getvalue()


def many(count):
    return [{"Id": str(number), "Name": f"Film {number}"} for number in range(count)]


def test_a_movie_brings_all_its_values(server):
    started = server(library([MOVIE, {"Id": "b2"}]))
    catalog = jellyfin_movies(started.address, TOKEN)
    movie, second = catalog
    assert (movie.title, movie.original_title) == ("The Glass Harbour", "Le Port de verre")
    assert (movie.year, movie.length, movie.rating) == (1987, 102, 7.6)
    assert (movie.category, movie.certification) == ("Drama, Mystery", "PG-13")
    assert (movie.actors, movie.director) == ("Anna Lind (Marie)", "Eva Moor")
    assert (movie.languages, movie.subtitles) == ("French", "English")
    assert (movie.audio_format, movie.resolution) == ("EAC3 5.1", "3840x2160")
    assert (movie.date, movie.date_watched) == ("2020-01-02", "2021-03-04")
    assert movie.url == "https://www.imdb.com/title/tt0000001/"
    assert movie.file_path == "/films/harbour.mkv" and movie.source == "Jellyfin a1"
    assert movie.extras["Lyricist"] == "Jo Pen" and movie.extras["Studio"] == "Lantern Films"
    assert not movie.picture and not second.title
    assert "Movies without a title: 1" in map(str, catalog.notes)
    [(path, authorization)] = started.requests
    assert TOKEN in authorization and TOKEN not in path


def test_a_large_library_comes_in_pages(server):
    started = server(library(many(1300)))
    seen = []
    catalog = jellyfin_movies(started.address + "/media/", TOKEN, progress=seen.append)
    assert len(catalog) == 1300 and seen == [250, 500, 750, 1000, 1250, 1300]
    assert all(path.startswith("/media/Items?") for path, _ in started.requests)


@pytest.mark.parametrize("status", [301, 302, 307, 308])
def test_the_key_never_follows_a_redirect(server, status):
    other = server(library([MOVIE]))
    started = server(lambda h: h.answer(b"", status, Location=f"{other.address}/Items"))
    with pytest.raises(ValueError, match="key was not sent there"):
        jellyfin_movies(started.address, TOKEN)
    assert len(started.requests) == 1 and not other.requests


def test_a_certificate_that_is_not_trusted_is_refused(server, monkeypatch):
    started = server(library([MOVIE]))
    monkeypatch.delenv("SSL_CERT_FILE")
    with pytest.raises(ValueError, match="certificate of the server is not trusted"):
        jellyfin_movies(started.address, TOKEN)
    assert not started.requests


def test_a_certificate_for_another_name_is_refused(server):
    started = server(library([MOVIE]))
    with pytest.raises(ValueError, match="certificate of the server is not trusted"):
        jellyfin_movies(started.address.replace("localhost", "127.0.0.1"), TOKEN)
    assert not started.requests


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        (lambda h: h.answer(b"", 401), "refused the API key"),
        (lambda h: h.answer(b"", 403), "refused the API key"),
        (lambda h: h.answer(b"", 404), "no Jellyfin server"),
        (lambda h: h.answer(b"", 500), "HTTP 500"),
        (lambda h: h.answer(b"<html>Sign in</html>"), "not from Jellyfin"),
        (lambda h: h.answer(b'{"Items": [{"Id'), "incomplete"),
        (lambda h: h.answer(b"[" * 100_000), "Jellyfin response"),
        (lambda h: h.answer(b"[]"), "Invalid"),
        (lambda h: h.answer({"Items": [{"Id": 5}], "TotalRecordCount": 1}), "Jellyfin ID"),
        (lambda h: h.answer({"Items": [7], "TotalRecordCount": 1}), "Invalid"),
        (lambda h: h.answer(b"{}", **{"Content-Length": "90"}), "cut off"),
        (lambda h: h.wfile.write(b"nonsense\r\n\r\n"), "Invalid|cut off"),
        (lambda h: h.connection.close(), "Jellyfin|reached"),
    ],
)
def test_bad_answers_have_readable_errors(server, reply, message):
    started = server(reply)
    with pytest.raises(ValueError, match=message) as error:
        jellyfin_movies(started.address, TOKEN)
    assert TOKEN not in str(error.value)


def test_strange_values_in_a_movie_do_not_stop_the_others(server):
    odd = {
        "Id": "o",
        "Name": None,
        "ProductionYear": "soon",
        "CommunityRating": "x",
        "Genres": None,
        "People": [{}],
        "MediaStreams": [{"Type": "Audio", "Channels": "many"}],
        "ProviderIds": {"Imdb": "javascript:x"},
    }
    catalog = jellyfin_movies(server(library([odd, MOVIE])).address, TOKEN)
    first, second = catalog
    assert first.year is None and first.url == "" and first.extras["Year"] == "soon"
    assert second.title == "The Glass Harbour"


def test_silent_and_slow_servers_end(server, monkeypatch):
    stop = threading.Event()
    monkeypatch.setattr(connectors, "_SILENCE", 0.5)
    with pytest.raises(ValueError, match="too long"):
        jellyfin_movies(server(lambda h: stop.wait(10)).address, TOKEN)

    def drip(handler):
        handler.send_response(200)
        handler.send_header("Content-Length", "100000")
        handler.end_headers()
        while not stop.wait(0.05):
            handler.wfile.write(b" ")
            handler.wfile.flush()

    monkeypatch.setattr(connectors, "_ANSWER", 0.6)
    slow = server(drip)
    start = time.monotonic()
    with pytest.raises(ValueError, match="too long"):
        jellyfin_movies(slow.address, TOKEN)
    monkeypatch.setattr(connectors, "_ANSWER", 60)
    cancel = threading.Event()
    threading.Timer(0.4, cancel.set).start()
    with pytest.raises(ValueError, match="Cancelled"):
        jellyfin_movies(slow.address, TOKEN, cancel)
    assert time.monotonic() - start < 8
    stop.set()


def test_no_server_has_a_readable_error():
    with pytest.raises(ValueError, match="could not be reached"):
        jellyfin_movies("https://localhost:1", TOKEN)


@pytest.mark.parametrize(
    "address",
    [
        *("http://localhost", "https://user:pw@localhost", "https://localhost/?a=1", "localhost"),
        *("https://localhost/a b", "https://localhost/\r\nX: y", "https://localhost:port", ""),
    ],
)
def test_bad_addresses_and_keys_are_refused(address):
    with pytest.raises(ValueError):
        jellyfin_movies(address, TOKEN)
    with pytest.raises(ValueError):
        jellyfin_movies("https://localhost", "key\r\nX: y")


def test_posters_are_checked_and_stored(server, tmp_path):
    good, normal = {**MOVIE, "Id": "a/../1"}, library([])

    def reply(handler):
        if "Images" not in handler.path:
            library([good, {**MOVIE, "Id": "b"}, {**MOVIE, "Id": "c"}])(handler)
        elif "/b/" in handler.path:
            handler.answer(b"<svg onload='x'/>")
        elif "/c/" in handler.path:
            handler.answer(b"", 404)
        else:
            normal(handler)

    started = server(reply)
    service = CatalogService(tmp_path / "movies.amc")
    incoming = service.for_review(jellyfin_movies(started.address, TOKEN, pictures=True))
    assert "Pictures that could not be read (2)" in "\n".join(map(str, incoming.notes))
    assert any(path.startswith("/Items/a%2F..%2F1/Images/Primary") for path, _ in started.requests)
    assert service.apply_import(incoming, ImportPlan(), metadata="add") == 3
    first, second, _ = CatalogService(service.path).catalog
    assert first.extras["native_picture_base64"] and not second.picture
    service.undo()
    assert not len(service.catalog)


def test_command_line_previews_before_it_saves(server, tmp_path, monkeypatch, capsys):
    started = server(library([MOVIE]))
    path = tmp_path / "movies.json"
    monkeypatch.setenv("JELLYFIN_API_KEY", TOKEN)
    command = ["-c", str(path), "import-jellyfin", started.address]
    assert main(command) == 0
    output = capsys.readouterr()
    assert "Add\t1\tThe Glass Harbour" in output.out and "Nothing was saved" in output.out
    assert "Kept as extra values" in output.err and not path.exists()
    assert main([*command, "--apply"]) == 0
    assert CatalogService(path).catalog.get(1).title == "The Glass Harbour"
    monkeypatch.delenv("JELLYFIN_API_KEY")
    before = path.read_bytes()
    assert main([*command, "--apply"]) != 0
    assert "JELLYFIN_API_KEY" in capsys.readouterr().err and path.read_bytes() == before


def test_repeat_jellyfin_import_matches_source_after_reordering(server, tmp_path):
    movies = [MOVIE, {"Id": "b2", "Name": MOVIE["Name"]}]
    started = server(library(movies))
    service = CatalogService(tmp_path / "movies.json")

    def apply(mode):
        incoming = service.for_review(jellyfin_movies(started.address, TOKEN))
        return service.apply_import(incoming, ImportPlan(mode, "source"), metadata="add")

    assert apply("skip") == 2
    movies.reverse()
    movies[0]["Name"] = "Restored edition"
    assert apply("skip") == 0
    assert apply("update_add") == 1
    assert apply("update_add") == 0
    assert [(m.number, m.source, m.title) for m in CatalogService(service.path).catalog] == [
        (1, "Jellyfin a1", MOVIE["Name"]),
        (2, "Jellyfin b2", "Restored edition"),
    ]


@pytest.mark.parametrize("key", ["A1", " a1 ", "  "])
def test_jellyfin_rejects_ids_that_collide_in_source_matching(server, key):
    started = server(library([MOVIE, {"Id": key, "Name": "Duplicate"}]))
    with pytest.raises(ValueError, match="Jellyfin ID"):
        jellyfin_movies(started.address, TOKEN)


@pytest.mark.parametrize("total", [0, -1, True, 1.5, 100001])
def test_jellyfin_invalid_totals_never_publish_a_partial_library(server, total):
    started = server(lambda h: h.answer({"Items": [MOVIE], "TotalRecordCount": total}))
    with pytest.raises(ValueError, match="Invalid Jellyfin response|collection exceeds"):
        jellyfin_movies(started.address, TOKEN)
    assert len(started.requests) == 1


def test_jellyfin_library_shrinking_during_paging_requires_a_retry(server):
    pages = iter(
        [
            {"Items": [MOVIE], "TotalRecordCount": 2},
            {"Items": [], "TotalRecordCount": 1},
        ]
    )
    started = server(lambda h: h.answer(next(pages)))
    with pytest.raises(ValueError, match="Incomplete Jellyfin result"):
        jellyfin_movies(started.address, TOKEN)


def test_poster_budget_applies_before_keeping_the_last_picture(server, monkeypatch):
    monkeypatch.setattr(connectors, "_ALL_PICTURES", len(poster()) + 1)
    started = server(library([MOVIE, {**MOVIE, "Id": "b"}]))
    first, second = jellyfin_movies(started.address, TOKEN, pictures=True)
    assert first.picture and not second.picture
    assert "native_picture_base64" not in second.extras


@pytest.mark.parametrize("pictures", [False, True])
def test_cancel_after_final_progress_discards_preview(server, pictures):
    started = server(library([MOVIE]))
    cancel = threading.Event()
    updates = []

    def progress(count):
        updates.append(count)
        if len(updates) == 1 + int(pictures):
            cancel.set()

    with pytest.raises(ValueError, match="Cancelled"):
        jellyfin_movies(started.address, TOKEN, cancel, pictures=pictures, progress=progress)
