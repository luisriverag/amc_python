import base64
from pathlib import Path

import pytest

from amc.catalog import Catalog
from amc.model import Movie
from amc.storage import load, save, save_native, save_xml
from amc.supplementary import (
    copy_extras,
    extra_picture,
    extras_from_files,
    paste_extras,
    remove_extras,
    reorder_extras,
    sorted_extras,
    supplementary_rows,
    update_extras,
)

FIXTURE = Path(__file__).parents[1] / "fixtures" / "amc-4.2.3-expanded"


def movie_with_extras(xml: bool) -> Movie:
    records = [
        {"title": "beta", "category": "Clip"},
        {"title": "", "url": "https://example.test/"},
        {"title": "Alpha", "checked": True},
    ]
    return paste_extras(Movie(1, title="Movie"), records, xml=xml)


def titles(movie: Movie) -> list[str]:
    return [row.title for row in supplementary_rows(movie)]


@pytest.mark.parametrize("xml", [False, True])
def test_several_extras_change_sort_and_disappear_together(xml):
    movie = movie_with_extras(xml)
    assert all((row.fragment is not None) == xml for row in supplementary_rows(movie))

    changed = update_extras(movie, [0, 2], {"category": "Trailer", "checked": True})
    rows = supplementary_rows(changed)
    assert [row.category for row in rows] == ["Trailer", "", "Trailer"]
    assert [row.checked for row in rows] == [True, False, True]
    assert titles(changed) == ["beta", "", "Alpha"]

    order = sorted_extras(supplementary_rows(movie), "title")
    assert titles(reorder_extras(movie, order)) == ["Alpha", "beta", ""]
    order = sorted_extras(supplementary_rows(movie), "title", reverse=True)
    assert titles(reorder_extras(movie, order)) == ["beta", "Alpha", ""]
    order = sorted_extras(supplementary_rows(movie), "checked")
    assert titles(reorder_extras(movie, order))[0] == "Alpha"
    assert titles(remove_extras(movie, [0, 2, 2])) == [""]
    assert titles(movie) == ["beta", "", "Alpha"]


def test_reorder_and_update_reject_unknown_input():
    movie = movie_with_extras(False)
    with pytest.raises(ValueError, match="every Extra once"):
        reorder_extras(movie, [0, 1])
    with pytest.raises(ValueError, match="Unknown Extra fields"):
        update_extras(movie, [0], {"year": "1999"})
    with pytest.raises(ValueError, match="Unknown Extra field"):
        sorted_extras([], "year")
    assert reorder_extras(Movie(1, title="None"), []) == Movie(1, title="None")
    mixed = paste_extras(movie, [{"title": "XML"}], xml=True)
    with pytest.raises(ValueError, match="reopen"):
        reorder_extras(mixed, [3, 2, 1, 0])


@pytest.mark.parametrize("extension", ["amc", "xml", "json"])
def test_copied_extras_keep_pictures_and_values_after_saving(tmp_path, extension):
    source = load(FIXTURE / "expanded.amc").get(1)
    stored = base64.b64encode(b"picture bytes").decode()
    source.extras["native_supplementary_records"][0]["picture_base64"] = stored
    records = copy_extras(source, [0])
    records[0]["title"] = "Changed copy"
    assert supplementary_rows(source)[0].title != "Changed copy"

    target = Catalog([Movie(1, title="Target")])
    if extension != "json":
        target = load(FIXTURE / f"expanded.{extension}")
    before = titles(target.get(1))
    target.replace(1, paste_extras(target.get(1), records, xml=extension == "xml"))
    path = tmp_path / "copy.json"
    save(target, path)
    movie = load(path).get(1)
    assert sorted(titles(movie)) == sorted([*before, "Changed copy"])
    row = next(row for row in supplementary_rows(movie) if row.title == "Changed copy")
    assert extra_picture(movie, row).extras["native_picture_base64"] == stored

    save_native(load(path), tmp_path / "copy.amc")
    assert sorted(titles(load(tmp_path / "copy.amc").get(1))) == sorted([*before, "Changed copy"])


def test_files_become_pictures_or_links(tmp_path):
    catalog = tmp_path / "movies.json"
    (tmp_path / "images").mkdir()
    records = extras_from_files(
        [tmp_path / "images" / "Poster.JPG", tmp_path.parent / "Trailer.mkv"], catalog
    )
    assert records == [
        {"title": "Poster", "picture_path": str(Path("images") / "Poster.JPG")},
        {"title": "Trailer", "url": str((tmp_path.parent / "Trailer.mkv").resolve())},
    ]
    movie = paste_extras(Movie(1, title="Movie"), records, xml=False)
    save_xml(Catalog([movie]), tmp_path / "movies.xml")
    assert titles(load(tmp_path / "movies.xml").get(1)) == ["Poster", "Trailer"]
