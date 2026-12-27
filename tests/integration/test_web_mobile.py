"""Public offline downloads, private isolation and barcode searches."""

import threading
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer

from test_web_editor import editor_server, login

from amc.application import CatalogService
from amc.model import Movie
from amc.web import CatalogWebState, handler_for


def test_offline_download_and_media_label_search(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="One <script>", description="A & B", media_label="1234567890123"))
    service.add(Movie(title="Other movie", comments="Private note"))
    with ThreadingHTTPServer(
        ("127.0.0.1", 0), handler_for(CatalogWebState(service.path))
    ) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        try:
            connection.request("GET", "/?q=1234567890123&field=media_label")
            page = connection.getresponse().read()
            assert b"One &lt;script&gt;" in page and b"Other movie" not in page
            assert b"scan-barcode" in page and b"/?offline=1" in page
            connection.request("GET", "/?offline=1")
            response = connection.getresponse()
            data = response.read()
            assert (
                response.status == 200 and "attachment" in response.headers["Content-Disposition"]
            )
            assert response.headers["Cache-Control"] == "no-store"
            assert b"One &lt;script&gt;" in data and b"A &amp; B" in data
            assert b"Other movie" in data and b"Private note" not in data
            assert b"<script" not in data and b"default-src 'none'" in data
        finally:
            connection.close()
            server.shutdown()
            thread.join()


def test_authenticated_catalog_has_no_offline_download(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Private movie"))
    with editor_server(service, private=True) as request:
        assert b"Private movie" not in request("/?offline=1")[2]
        cookie, _ = login(request)
        assert b"/?offline=1" not in request("/", cookie=cookie)[2]
        assert request("/?offline=1", cookie=cookie)[0] == 403
