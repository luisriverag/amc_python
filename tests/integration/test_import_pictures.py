"""Pictures and Extras in a catalog import."""

import base64
from pathlib import Path

import pytest
from PIL import Image

from amc.application import CatalogService
from amc.catalog import Catalog
from amc.import_pictures import IMPORT_PICTURES, ImportPictures
from amc.import_plan import ImportPlan
from amc.model import Movie
from amc.storage import load, save
from amc.supplementary import supplementary_rows


def _png(path: Path, color: str) -> bytes:
    Image.new("RGB", (4, 6), color).save(path)
    return path.read_bytes()


@pytest.fixture
def setup(tmp_path):
    """Return a catalog and another one with a stored, a linked and two Extra pictures."""
    other = tmp_path / "other"
    other.mkdir()
    stored = _png(other / "stored.png", "red")
    _png(other / "linked.png", "blue")
    _png(other / "extra.png", "green")
    (other / "stored.png").unlink()
    encoded = base64.b64encode(stored).decode("ascii")
    source = other / "source.json"
    save(
        Catalog(
            [
                Movie(
                    number=1,
                    title="Stored",
                    picture=".png",
                    extras={
                        "native_picture_base64": encoded,
                        "native_supplementary_records": [
                            {"title": "Poster", "picture_path": "extra.png"},
                            {
                                "title": "Kept",
                                "picture_path": ".png",
                                "picture_base64": encoded,
                            },
                        ],
                    },
                ),
                Movie(number=2, title="Linked", picture="linked.png"),
                Movie(number=3, title="Gone", picture="gone.png"),
            ]
        ),
        source,
    )
    home = tmp_path / "home"
    home.mkdir()
    service = CatalogService(home / "movies.json")
    service.add(Movie(title="Mine"))
    return service, source


def _files(service) -> set[str]:
    """Return every file except the lock file and the recovery copies."""
    root = service.path.parent
    names = {path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()}
    return {name for name in names if not name.startswith(".") and not name.endswith(".bak")}


def test_plain_import_keeps_working_links_of_movies_and_extras(setup):
    service, source = setup
    incoming = service.prepare_import(source)
    count, result = service.import_with_pictures(incoming, ImportPlan(), ImportPictures())
    assert count == 3 and not result.problems
    root = service.path.parent
    linked = service.catalog.get(3)
    assert (root / linked.picture).resolve() == (source.parent / "linked.png").resolve()
    row = supplementary_rows(service.catalog.get(2))[0]
    assert (root / row.picture).resolve() == (source.parent / "extra.png").resolve()
    assert _files(service) == {"movies.json"}


def test_store_puts_every_picture_in_the_catalog(setup):
    service, source = setup
    incoming = service.prepare_import(source)
    pictures = ImportPictures("store", "store")
    count, result = service.import_with_pictures(incoming, ImportPlan(), pictures)
    assert count == 3 and result.changed == 2
    # The missing file keeps its link and is named by its number in the file.
    assert len(result.problems) == 1 and result.problems[0].startswith("#3 Gone")
    assert service.catalog.get(3).extras["native_picture_base64"]
    records = service.catalog.get(2).extras["native_supplementary_records"]
    assert all(record.get("picture_base64") for record in records)
    assert "gone.png" in service.catalog.get(4).picture
    assert _files(service) == {"movies.json"}
    service.undo()
    assert len(service.catalog) == 1


def test_copies_get_free_names_and_never_replace_files(setup):
    service, source = setup
    root = service.path.parent
    pictures = ImportPictures("catalog_folder", "pictures_folder")
    service.import_with_pictures(service.prepare_import(source), ImportPlan(), pictures)
    first = _files(service)
    contents = {name: (root / name).read_bytes() for name in first - {"movies.json"}}
    assert len(contents) == 4
    service.import_with_pictures(service.prepare_import(source), ImportPlan(), pictures)
    assert _files(service) == first  # The same pictures are used again.
    _png(source.parent / "linked.png", "white")
    service.import_with_pictures(service.prepare_import(source), ImportPlan(), pictures)
    assert len(_files(service) - first) == 1
    assert {name: (root / name).read_bytes() for name in contents} == contents
    for movie in load(service.path):
        if movie.picture and movie.title != "Gone":
            assert (root / movie.picture.replace("\\", "/")).is_file()


def test_the_linked_choice_leaves_stored_pictures_stored(setup):
    service, source = setup
    pictures = ImportPictures("catalog_folder_linked")
    service.import_with_pictures(service.prepare_import(source), ImportPlan(), pictures)
    assert service.catalog.get(2).extras["native_picture_base64"]
    assert len(_files(service)) == 2


def test_links_and_removal(setup):
    service, source = setup
    service.import_with_pictures(
        service.prepare_import(source), ImportPlan(), ImportPictures("absolute", "remove")
    )
    assert Path(service.catalog.get(3).picture) == (source.parent / "linked.png").resolve()
    assert not any(row.picture for row in supplementary_rows(service.catalog.get(2)))
    assert (source.parent / "extra.png").is_file()


@pytest.mark.parametrize("extras", ["", "pictures_folder"])
def test_a_failed_import_leaves_no_files(setup, monkeypatch, extras):
    service, source = setup
    incoming = service.prepare_import(source)
    before = _files(service)

    def fail(*_args, **_options):
        raise OSError("disk full")

    monkeypatch.setattr(service, "apply_import", fail)
    with pytest.raises(OSError):
        service.import_with_pictures(
            incoming, ImportPlan(), ImportPictures("catalog_folder", extras)
        )
    assert _files(service) == before
    assert len(service.catalog) == 1


def test_only_pictures_of_used_rows_are_copied(setup):
    service, source = setup
    pictures = ImportPictures("catalog_folder", "catalog_folder")
    plan = ImportPlan("skip", "number", frozenset({0, 1}))
    # Movie 1 exists, so its row is skipped.
    assert service.import_with_pictures(service.prepare_import(source), plan, pictures)[0] == 1
    assert len(_files(service)) == 2
    plan = ImportPlan("update", "number", None, ("director",))
    service.import_with_pictures(service.prepare_import(source), plan, pictures)
    assert len(_files(service)) == 2


def test_replacing_a_catalog_can_store_its_pictures(setup):
    service, source = setup
    result = service.replace_catalog(service.prepare_import(source), ImportPictures("store"))
    assert result.changed == 1 and len(service.catalog) == 3
    assert service.catalog.get(2).extras["native_picture_base64"]


def test_extras_of_new_and_existing_movies(tmp_path):
    def movie(*titles, **values):
        records = [{"title": title} for title in titles]
        return Movie(extras={"native_supplementary_records": records}, **values)

    def titles(number):
        return [row.title for row in supplementary_rows(service.catalog.get(number))]

    service = CatalogService(tmp_path / "movies.json")
    service.add(movie("Old", title="Mine"))
    incoming = Catalog([movie("Old", "New", number=1), movie("Third", number=2, title="B")])
    keep = ImportPictures()
    service.import_with_pictures(incoming, ImportPlan("update_add", extras_new=False), keep)
    assert titles(1) == ["Old"] and titles(2) == []
    service.import_with_pictures(incoming, ImportPlan("update", extras_existing="add"), keep)
    service.import_with_pictures(incoming, ImportPlan("update", extras_existing="add"), keep)
    assert titles(1) == ["Old", "New"] and titles(2) == ["Third"]
    alone = Catalog([movie("Only", number=1), Movie(number=2)])
    service.import_with_pictures(alone, ImportPlan("update", extras_existing="replace"), keep)
    # A movie without Extras in the file keeps its own.
    assert titles(1) == ["Only"] and titles(2) == ["Third"]


def test_wrong_choices_are_refused():
    assert "store" in IMPORT_PICTURES
    with pytest.raises(ValueError):
        ImportPictures("move")
    with pytest.raises(ValueError):
        ImportPlan(extras_existing="maybe")


@pytest.mark.parametrize("quote", ['"', ""])
def test_csv_without_headings_uses_numbered_columns(tmp_path, quote):
    from amc.csv_format import CsvFormat
    from amc.storage import csv_headers, load_csv

    path = tmp_path / "list.csv"
    path.write_text("Alien,1979,x\nHeat,1995\n", encoding="utf-8")
    layout = CsvFormat(quote=quote, headings=False)
    assert csv_headers(path, encoding="utf-8", delimiter=",", quote=quote, headings=False) == {
        **{"1": "", "2": "", "3": ""}
    }
    movies = list(load_csv(path, layout=layout, columns={"1": "title", "2": "year"}))
    assert [(m.title, m.year, m.extras) for m in movies] == [
        ("Alien", 1979, {}),
        ("Heat", 1995, {}),
    ]
    kept = load_csv(path, layout=layout, columns={"1": "title", "3": "extras"})
    assert kept.get(1).extras == {"3": "x"}
    with pytest.raises(ValueError, match="no column 9"):
        load_csv(path, layout=layout, columns={"9": "title"})
    path.write_text("", encoding="utf-8")
    assert len(load_csv(path, layout=layout)) == 0


def test_renumber_by_several_fields(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many(
        [Movie(title="B", year=2000), Movie(title="A", year=2000), Movie(title="C", year=2001)]
    )
    service.renumber(5, order="year:desc,title")
    assert [(m.number, m.title) for m in service.catalog] == [(5, "C"), (6, "A"), (7, "B")]
    for bad in ("nope", "title,title", "a,b,c,d", "custom:gone"):
        with pytest.raises(ValueError):
            service.renumber(order=bad)
    service.undo()
    assert [m.title for m in service.catalog] == ["B", "A", "C"]
