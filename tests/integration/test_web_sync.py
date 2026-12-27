from dataclasses import replace
from io import BytesIO
from zipfile import ZipFile

import pytest
from test_web_editor import editor_server, field, login

from amc.application import CatalogService
from amc.model import Movie
from amc.storage import load
from amc.sync import SyncReview, prepare_copies


@pytest.mark.parametrize("suffix", [".json", ".amc"])
def test_upload_sync_isolated_download(tmp_path, suffix):
    local = CatalogService(tmp_path / ("movies" + suffix))
    local.add(Movie(title="Original"))
    common = tmp_path / ("base" + suffix)
    other = tmp_path / ("copy" + suffix)
    prepare_copies(local, common, other)
    incoming = CatalogService(other)
    incoming.replace(1, replace(incoming.catalog.get(1), director="Incoming <name>"))
    local.replace(1, replace(local.catalog.get(1), director="Local"))
    review = SyncReview(local, other, common)
    (row,) = review.open_rows
    originals = [p.read_bytes() for p in (local.path, other, common)]
    files = {"other": (other.name, originals[1]), "common": (common.name, originals[2])}
    path = "/manage/sync"
    with editor_server(local) as request:
        cookie, csrf = login(request)

        def compare():
            status, _, page = request(
                path, cookie=cookie, form={"csrf": csrf, "action": "upload"}, files=files
            )
            assert status == 200 and b"Incoming &lt;name&gt;" in page
            return {
                "csrf": csrf,
                "action": "download",
                "preview": field(page, "preview"),
                "choice_" + row.key: "Incoming",
            }

        form = compare()
        second, other_csrf = login(request)
        assert request(path, cookie=second, form={**form, "csrf": other_csrf})[0] == 422
        status, headers, data = request(path, cookie=cookie, form=form)
        assert status == 200 and headers["Content-Type"] == "application/zip"
        with ZipFile(BytesIO(data)) as archive:
            assert set(archive.namelist()) == {
                name + suffix for name in ("local", "other", "common")
            }
            for name in archive.namelist():
                copy = tmp_path / ("result-" + name)
                copy.write_bytes(archive.read(name))
                assert load(copy).get(1).director == "Incoming <name>"
        assert request(path, cookie=cookie, form=form)[0] == 422
        assert [p.read_bytes() for p in (local.path, other, common)] == originals
        stale = compare()
        local.add(Movie(title="Another"))
        assert request(path, cookie=cookie, form=stale)[0] == 422
