import base64
from pathlib import Path

import pytest
from PIL import Image

from amc.library_tools import (
    media_file,
    missing_links,
    picture_image,
    render_report,
    repair_candidates,
)
from amc.model import Movie


def test_printable_reports_are_escaped_scoped_and_translated():
    movies = [
        Movie(number=1, title="<script>Bad</script>", description="A & B", borrower="Test"),
        Movie(number=2, title="Second"),
    ]
    report = render_report(movies, "Loans", "es")
    assert "Préstamos" in report and "Second" not in report and "Test" in report
    assert "<script>" not in report and "&lt;script&gt;" in report
    online = render_report(movies, "Details", "fr", online=True, landscape=True)
    assert "A &amp; B" in online and "size:landscape" in online and "onclick" not in online
    with pytest.raises(ValueError):
        render_report(movies, lang="invalid")


def test_picture_repair_requires_unique_images(tmp_path: Path):
    catalog = tmp_path / "test.amc"
    root = tmp_path / "library"
    root.mkdir()
    movies = [Movie(number=1, picture=r"old\One.PNG"), Movie(number=2, picture="missing.jpg")]
    source = root / "one.png"
    Image.new("RGB", (6, 5), "red").save(source)
    assert missing_links(movies, catalog) == movies
    assert repair_candidates(movies, catalog, root) == {1: source}
    assert picture_image(Movie(picture=str(source)), catalog).size == (6, 5)
    (root / "more").mkdir()
    (root / "more" / source.name).write_bytes(source.read_bytes())
    assert repair_candidates(movies, catalog, root) == {}
    with pytest.raises(ValueError):
        picture_image(movies[1], catalog)


def test_desktop_details_report_embeds_linked_and_extra_artwork(tmp_path):
    art = tmp_path / "Artwork"
    art.mkdir()
    poster = art / "poster.png"
    Image.new("RGB", (240, 160), "red").save(poster)
    original = poster.read_bytes()
    item = Movie(
        title="Example",
        picture=r"Artwork\poster.png",
        extras={
            "native_supplementary_records": [
                {"title": "Cast <photo>", "picture_base64": base64.b64encode(original).decode()},
                {"title": "Missing", "picture_path": "missing.png"},
            ],
            "xml_movie_sections": [
                "<Extras><Extra ETitle='XML picture' EPicture='Artwork/poster.png'/></Extras>"
            ],
        },
    )
    report = render_report([item], "Details", catalog_path=tmp_path / "catalog.amc")
    assert report.count("data:image/png;base64,") == 3
    assert "Cast &lt;photo&gt;" in report and "XML picture" in report
    assert "Artwork" not in report and "missing.png" not in report
    assert poster.read_bytes() == original
    assert "data:image/" not in render_report(
        [item], "Details", catalog_path=tmp_path / "catalog.amc", online=True
    )


def test_open_media_restricts_targets(tmp_path):
    catalog = tmp_path / "movies.json"
    for filename in ("video.mp4", "tool.exe"):
        (tmp_path / filename).touch()
    assert media_file(Movie(file_path="video.mp4"), catalog) == (tmp_path / "video.mp4").resolve()
    for raw in ("tool.exe", "https://example.test/clip.mp4", "//server/public/video.mp4", ""):
        with pytest.raises(ValueError):
            media_file(Movie(file_path=raw), catalog)
