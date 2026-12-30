import base64
import io
import os
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image

from amc.application import CatalogService
from amc.catalog import Catalog
from amc.cli import main
from amc.model import Movie
from amc.picture_names import PictureNaming
from amc.picture_tools import PictureJob, PictureWorkCancelled, picture_details
from amc.storage import load, save
from amc.supplementary import supplementary_rows


def _image(size=(40, 60), kind="PNG", mode="RGB") -> bytes:
    output = io.BytesIO()
    Image.new(mode, size, "red").save(output, format=kind)
    return output.getvalue()


def _size(data: bytes):
    with Image.open(io.BytesIO(data)) as image:
        return image.format, image.size


@pytest.fixture
def service(tmp_path):
    """Movie 1 stores its picture, 2 and 3 share a link, 4 is broken, 5 has none."""
    home, elsewhere = tmp_path / "home", tmp_path / "else"
    home.mkdir()
    elsewhere.mkdir()
    (elsewhere / "poster.png").write_bytes(_image())
    (home / "extra.png").write_bytes(_image())
    link = str(elsewhere / "poster.png")
    records = [{"title": "Back", "picture_path": "extra.png"}]
    stored = {"native_picture_base64": base64.b64encode(_image()).decode()}
    movies = [
        Movie(1, title='A: "One"?', picture=".png", extras=stored),
        Movie(2, title="Two", picture=link, extras={"native_supplementary_records": records}),
        Movie(3, title="Three", picture=link),
        Movie(4, title="Four", picture="gone/missing.png"),
        Movie(5, title="Five"),
    ]
    save(Catalog(movies), home / "movies.json")
    return CatalogService(home / "movies.json")


def _files(service):
    return {
        str(path.relative_to(service.path.parent)): path.read_bytes()
        for path in service.path.parent.rglob("*")
        if path.is_file() and path.suffix in {".png", ".jpg"}
    }


def test_store_then_extract_keeps_files_and_undoes(service):
    everything, before = range(1, 6), _files(service)
    job = PictureJob("store")
    preview = service.preview_pictures(everything, job)
    result = service.convert_pictures(everything, job)
    assert (preview.changed, preview.unchanged) == (result.changed, result.unchanged) == (3, 1)
    assert preview.problems == result.problems
    assert result.problems == ["#4 Four: The picture file was not found."]
    movie = service.catalog.get(2)
    assert movie.picture == ".png" and movie.extras["native_picture_base64"]
    assert movie.extras["native_supplementary_records"][0]["picture_base64"]
    assert _files(service) == before

    result = service.convert_pictures(everything, PictureJob("pictures_folder"))
    assert result.changed == 4
    names = set(_files(service)) - set(before)
    folder = "movies_pics"
    assert names == {
        os.path.join(folder, n) for n in ("A_ _One_.png", "Two.png", "Three.png", "Back.png")
    }
    assert service.catalog.get(1).picture == "movies_pics/A_ _One_.png"
    assert "native_picture_base64" not in service.catalog.get(1).extras
    service.undo()
    service.undo()
    assert service.catalog.get(2).picture.endswith("poster.png")
    assert load(service.path).get(1).extras["native_picture_base64"]


def test_shared_link_makes_one_copy_with_a_free_name(service):
    (service.path.parent / "POSTER.png").write_bytes(b"mine")
    result = service.convert_pictures([2, 3], PictureJob("catalog_folder", include="movies"))
    assert result.changed == 2
    assert service.catalog.get(2).picture == service.catalog.get(3).picture == "poster_2.png"
    assert (service.path.parent / "POSTER.png").read_bytes() == b"mine"


def test_sources_and_include_limit_the_work(service):
    job = PictureJob("store", frozenset({"copied"}))
    assert service.convert_pictures([1, 2, 3, 4, 5], job).changed == 1
    assert "native_picture_base64" not in service.catalog.get(2).extras
    job = PictureJob("remove", include="extras")
    assert service.convert_pictures([2], job).changed == 1
    assert supplementary_rows(service.catalog.get(2))[0].picture == ""
    assert service.catalog.get(2).picture and (service.path.parent / "extra.png").exists()


def test_links_switch_between_relative_and_absolute(service):
    service.convert_pictures([2], PictureJob("relative"))
    assert service.catalog.get(2).picture == "../else/poster.png"
    service.convert_pictures([2], PictureJob("absolute"))
    movie = service.catalog.get(2)
    assert Path(movie.picture).is_absolute() and Path(movie.picture).is_file()
    assert Path(supplementary_rows(movie)[0].picture).name == "extra.png"


def test_resize_converts_without_touching_the_original(service):
    original = service.path.parent.parent / "else" / "poster.png"
    before = original.read_bytes()
    result = service.convert_pictures([1, 2, 3], PictureJob("resize", max_height=30))
    assert result.changed == 4
    data = base64.b64decode(service.catalog.get(1).extras["native_picture_base64"])
    assert _size(data) == ("JPEG", (20, 30)) and service.catalog.get(1).picture == ".jpg"
    assert service.catalog.get(2).picture == "movies_pics/poster.jpg"
    assert _size((service.path.parent / "movies_pics/poster.jpg").read_bytes())[1] == (20, 30)
    assert original.read_bytes() == before
    again = service.convert_pictures([1, 2, 3], PictureJob("resize", max_height=30))
    assert (again.changed, again.unchanged) == (0, 4)
    assert service.history_count == 1


def test_resize_can_keep_the_format_and_flattens_transparency(service):
    clear = base64.b64encode(_image(mode="RGBA")).decode()
    service.replace_many([Movie(5, title="Five", extras={"native_picture_base64": clear})])
    service.convert_pictures([5], PictureJob("resize", max_width=20, jpeg=False))
    data = base64.b64decode(service.catalog.get(5).extras["native_picture_base64"])
    assert _size(data) == ("PNG", (20, 30))
    service.convert_pictures([5], PictureJob("resize"))
    assert service.catalog.get(5).picture == ".jpg"


@pytest.mark.parametrize("stop", ["cancel", "save"])
def test_stopping_or_failing_leaves_nothing_behind(service, stop, monkeypatch):
    before, saved = _files(service), service.path.read_bytes()
    progress = (lambda done, _total: done < 2) if stop == "cancel" else None
    if stop == "save":
        monkeypatch.setattr(
            service, "_write", lambda _catalog: (_ for _ in ()).throw(OSError("full"))
        )
    with pytest.raises(PictureWorkCancelled if stop == "cancel" else OSError):
        service.convert_pictures(range(1, 6), PictureJob("pictures_folder"), progress)
    assert _files(service) == before and service.path.read_bytes() == saved
    assert not (service.path.parent / "movies_pics").exists()


def test_new_files_stay_when_the_save_reached_the_disk(service, monkeypatch):
    write = service._write

    def late(catalog):
        write(catalog)
        raise OSError("directory sync failed")

    monkeypatch.setattr(service, "_write", late)
    with pytest.raises(OSError):
        service.convert_pictures([1], PictureJob("pictures_folder"))
    link = load(service.path).get(1).picture
    assert (service.path.parent / link).is_file()


def test_native_catalogs_use_the_original_folder_link(service, tmp_path):
    path = tmp_path / "films.amc"
    service.export(path, format="amc", movies=[service.catalog.get(1)])
    native = CatalogService(path)
    native.convert_pictures([1], PictureJob("pictures_folder"))
    assert load(path).get(1).picture == "films_pics\\A_ _One_.png"
    assert native.preview_pictures([1], PictureJob("pictures_folder")).unchanged == 1
    native.convert_pictures([1], PictureJob("store"))
    assert load(path).get(1).extras["native_picture_base64"]


def test_xml_extras_can_be_copied_but_not_stored(tmp_path):
    (tmp_path / "far").mkdir()
    (tmp_path / "far" / "x.png").write_bytes(_image())
    section = '<Extras><Extra ETitle="Back" EPicture="far/x.png" EFuture="keep" /></Extras>'
    save(
        Catalog([Movie(1, title="One", extras={"xml_movie_sections": [section]})]),
        tmp_path / "m.json",
    )
    service = CatalogService(tmp_path / "m.json")
    assert "only link" in service.convert_pictures([1], PictureJob("store")).problems[0]
    assert service.convert_pictures([1], PictureJob("catalog_folder")).changed == 1
    assert supplementary_rows(service.catalog.get(1))[0].picture == "x.png"
    assert "EFuture" in service.catalog.get(1).extras["xml_movie_sections"][0]


def test_unsafe_and_unsupported_pictures_are_reported(service):
    folder = service.path.parent
    (folder / "text.png").write_text("not a picture")
    service.replace_many([Movie(5, title="Five", picture="text.png")])
    result = service.convert_pictures(
        [2, 5], PictureJob("store", include="movies", inside_only=True)
    )
    assert result.changed == 0
    assert "outside the catalog folder" in result.problems[0]
    assert "not a supported image" in result.problems[1]
    for job in (
        PictureJob("nope"),
        PictureJob("store", frozenset()),
        PictureJob("store", include="x"),
        PictureJob("resize", max_width=0),
        PictureJob("resize", jpeg=False),
    ):
        with pytest.raises(ValueError):
            service.preview_pictures([1], job)


def test_details_and_command_line(service, capsys):
    movie = service.catalog.get(2)
    assert picture_details(movie, service.path).startswith("40 × 60  ·  PNG  ·  1 KB  ·  ")
    assert picture_details(service.catalog.get(1), service.path).endswith("Stored in the catalog")
    command = ["-c", str(service.path), "convert-pictures", "store", "--number", "2"]
    before = service.path.read_bytes()
    assert main([*command, "--preview"]) == 0
    assert service.path.read_bytes() == before and "To change: 2" in capsys.readouterr().out
    assert main([*command, "--source", "linked"]) == 0
    assert "Changed: 1" in capsys.readouterr().out
    assert load(service.path).get(2).extras["native_picture_base64"]
    assert main(["-c", str(service.path), "convert-pictures", "resize", "--keep-format"]) != 0


def test_exports_copy_store_or_leave_out_pictures(service, tmp_path):
    before, saved = _files(service), service.path.read_bytes()
    out = tmp_path / "out"
    target = out / "films.amc"
    job = PictureJob("pictures_folder")
    result = service.export(target, format="amc", pictures=job)
    assert result.changed == 4 and result.problems[0].startswith("#4 Four")
    exported = load(target)
    assert exported.get(2).picture == exported.get(3).picture == "films_pics\\poster.png"
    assert exported.get(4).picture == "gone/missing.png"
    names = {path.name for path in (out / "films_pics").iterdir()}
    assert names == {"A_ _One_.png", "poster.png", "extra.png"}
    # A second export shares the identical files.
    service.export(target, format="amc", pictures=job)
    assert {path.name for path in (out / "films_pics").iterdir()} == names

    service.export(out / "stored.json", format="json", pictures=PictureJob("store"))
    stored = load(out / "stored.json").get(2)
    assert stored.extras["native_picture_base64"]
    assert stored.extras["native_supplementary_records"][0]["picture_base64"]
    service.export(out / "a.xml", format="xml", pictures=PictureJob("catalog_folder"))
    assert (out / load(out / "a.xml").get(1).picture).is_file()
    only_stored = PictureJob("remove", frozenset({"stored"}), "movies")
    service.export(
        out / "b.csv", format="csv", pictures=only_stored, movies=[service.catalog.get(1)]
    )
    assert load(out / "b.csv").get(1).picture == ""
    assert _files(service) == before and service.path.read_bytes() == saved
    assert not service.can_undo

    report = service.preview_export(format="amc", pictures=job)
    assert "Pictures: To change: 4" in report and "#4 Four" in report
    for kind, bad in (("xml", PictureJob("store")), ("amc", PictureJob("resize"))):
        with pytest.raises(ValueError):
            service.export(out / "no", format=kind, pictures=bad)


def test_failed_export_removes_its_new_pictures(service, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "films.csv").mkdir()
    with pytest.raises(OSError):
        service.export(out / "films.csv", format="csv", pictures=PictureJob("pictures_folder"))
    assert [path.name for path in out.iterdir()] == ["films.csv"]


def test_command_line_export_copies_pictures(service, tmp_path, capsys):
    target = tmp_path / "out" / "films.sql"
    command = ["-c", str(service.path), "export-sql", str(target), "--pictures", "catalog-folder"]
    assert main([*command, "--picture-include", "movies"]) == 0
    captured = capsys.readouterr()
    assert "Changed: 3" in captured.out and "#4 Four" in captured.err
    assert "'poster.png'" in target.read_text() and (target.parent / "poster.png").is_file()


def test_a_folder_that_cannot_be_written_stops_the_export(service, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "films_pics").write_text("a file, not a folder")
    with pytest.raises(OSError):
        service.export(out / "films.amc", format="amc", pictures=PictureJob("pictures_folder"))
    assert not (out / "films.amc").exists()


def test_picture_names_follow_the_original_rules():
    names = {"original": "scan", "catalog": "films", "export": "out", "metadata": {}}
    movie = Movie(7, title="One", media_label="DVD 3")
    row = supplementary_rows(
        replace(movie, extras={"native_supplementary_records": [{"title": "Still", "tag": "s"}]})
    )[0]

    def name(naming: PictureNaming, extra=None) -> str:
        return naming.stem(movie, extra, 2, last_movie=120, last_extra=10, **names)

    assert name(PictureNaming()) == "7"
    assert name(PictureNaming(leading_zeros=True), row) == "007_02"
    assert name(PictureNaming("catalog", "title", "title", "-", " "), row) == "films-One Still"
    assert name(PictureNaming("export", "media_label")) == "out_DVD 3"
    # Extra parts do not apply to current names, and a prefix is not repeated.
    assert name(PictureNaming(movie="original"), row) == "scan"
    assert name(PictureNaming("export", "", "")) == "out_untitled"
    assert name(PictureNaming(movie="custom:shelf")) == "untitled"
    with pytest.raises(ValueError):
        PictureNaming(movie="director")


def test_planned_picture_names_match_apply_without_writing(service):
    from amc.picture_tools import preview_picture_names

    service.convert_pictures([2, 3], PictureJob("catalog_folder", include="movies"))
    (service.path.parent / "movies_2.png").write_bytes(b"occupied")
    job = PictureJob("rename", naming=PictureNaming("catalog"))
    files, saved = _files(service), service.path.read_bytes()
    plan = preview_picture_names(service.catalog, service.path, [2, 3], job)
    assert _files(service) == files and service.path.read_bytes() == saved
    assert len(plan.renamed) == 2 and plan.changed == 3
    assert plan.renamed[0][1] == "movies_2_2.png"
    assert service.convert_pictures([2, 3], job).renamed == plan.renamed


def test_copied_pictures_get_new_names_and_undo_restores_them(service):
    service.convert_pictures([2, 3], PictureJob("catalog_folder", include="movies"))
    before, link = _files(service), service.catalog.get(2).picture
    job = PictureJob("rename", naming=PictureNaming("catalog"))
    assert service.preview_pictures([1, 2, 3, 4], job).changed == 3
    result = service.convert_pictures([1, 2, 3, 4], job)
    assert result.changed == 3
    assert (link, service.catalog.get(2).picture) in result.renamed
    # Two movies share the picture, and keep sharing it.
    assert service.catalog.get(2).picture == service.catalog.get(3).picture
    assert service.catalog.get(2).picture.endswith("_2.png")
    assert before.items() <= _files(service).items()
    again = service.convert_pictures([2], job)
    assert again.changed == 0 and again.unchanged == 2
    service.undo()
    assert service.catalog.get(2).picture == link


def test_export_pictures_names_each_file_and_replaces_nothing(service, tmp_path):
    out, saved = tmp_path / "art", service.path.read_bytes()
    out.mkdir()
    (out / "art_1.png").write_bytes(b"mine")
    naming = PictureNaming("export")
    result = service.export_pictures(out, [1, 2, 3, 4], naming=naming)
    assert result.changed == 4 and len(result.problems) == 1
    names = {path.name for path in out.iterdir()}
    assert {"art_1.png", "art_1_2.png", "art_2.png", "art_3.png"} <= names and len(names) == 5
    assert (out / "art_1.png").read_bytes() == b"mine"
    assert service.path.read_bytes() == saved and not service.can_undo
    service.export_pictures(out, [1, 2, 3, 4], naming=naming)
    assert {path.name for path in out.iterdir()} == names

    empty = tmp_path / "none"
    with pytest.raises(PictureWorkCancelled):
        service.export_pictures(empty, [1, 2], progress=lambda done, _total: done < 1)
    assert not list(empty.iterdir())


@pytest.mark.parametrize("storage", ["store", "catalog_folder", "pictures_folder", "relative"])
def test_set_picture_storage(service, tmp_path, storage):
    other = tmp_path / "elsewhere"
    other.mkdir()
    Image.new("RGB", (6, 6), "blue").save(other / "new.png")
    crop = None if storage == "relative" else (0, 0, 2, 2)
    movie = service.set_picture(1, other / "new.png", storage=storage, crop=crop)
    expected = {
        "store": "new.png",
        "catalog_folder": "new.png",
        "pictures_folder": f"{service.path.stem}_pics/new.png",
        "relative": Path(os.path.relpath(other / "new.png", service.path.parent)).as_posix(),
    }
    assert movie.picture == expected[storage]
    assert ("native_picture_base64" in movie.extras) == (storage == "store")
    if storage != "store":
        with Image.open(service.path.parent / movie.picture) as image:
            assert image.size == ((6, 6) if crop is None else (2, 2))


def test_failed_save_removes_a_copied_picture(service, tmp_path):
    Image.new("RGB", (6, 6), "blue").save(tmp_path / "fresh.png")
    before = _files(service)
    with patch.object(service, "_persist", side_effect=OSError("disk full")):
        for storage in ("catalog_folder", "pictures_folder"):
            with pytest.raises(OSError):
                service.set_picture(1, tmp_path / "fresh.png", storage=storage)
    with pytest.raises(ValueError):
        service.set_picture(1, tmp_path / "fresh.png", storage="elsewhere")
    with pytest.raises(ValueError):
        service.set_picture(1, service.path, storage="catalog_folder")
    assert _files(service) == before


def test_command_line_names_and_storage(service, tmp_path, capsys):
    catalog = ["-c", str(service.path)]
    out = tmp_path / "art"
    options = ["--include", "movies", "--movie-name", "title", "--name-prefix", "catalog"]
    assert main([*catalog, "export-pictures", str(out), "--number", "2", *options]) == 0
    assert "Exported: 1" in capsys.readouterr().out
    title = service.catalog.get(2).display_title()
    assert [path.name for path in out.iterdir()] == [f"{service.path.stem}_{title}.png"]
    Image.new("RGB", (6, 6), "blue").save(tmp_path / "fresh.png")
    source = str(tmp_path / "fresh.png")
    assert main([*catalog, "picture-set", "1", source, "--storage", "pictures-folder"]) == 0
    assert load(service.path).get(1).picture.endswith("_pics/fresh.png")
    assert main([*catalog, "convert-pictures", "rename", "--number", "1"]) == 0
    assert load(service.path).get(1).picture.endswith("_pics/1.png")


def test_shared_rename_accepts_windows_and_posix_links(tmp_path):
    from amc.picture_tools import convert_pictures, preview_picture_names, shared_rename_scope

    folder = tmp_path / "movies_pics"
    folder.mkdir()
    (folder / "shared.png").write_bytes(_image())
    path = tmp_path / "movies.amc"
    catalog = Catalog(
        [
            Movie(number=1, title="First", picture=r"movies_pics\shared.png"),
            Movie(number=2, title="Second", picture="movies_pics/shared.png"),
        ]
    )
    numbers, job = shared_rename_scope(catalog, path, [2], PictureJob("rename"))
    assert numbers == [2, 1]
    planned = preview_picture_names(catalog, path, numbers, job)
    assert planned.changed == 2 and len(planned.renamed) == 1
    changed = []
    actual = convert_pictures(catalog, path, numbers, job, changed.extend)
    assert actual.renamed == planned.renamed
    assert changed[0].picture == changed[1].picture == actual.renamed[0][1]
    assert (folder / "shared.png").is_file()


def test_shared_rename_matches_case_without_merging_distinct_files(tmp_path):
    from amc.picture_tools import convert_pictures, shared_rename_scope

    folder = tmp_path / "movies_pics"
    folder.mkdir()
    original = folder / "cover.png"
    original.write_bytes(_image())
    path = tmp_path / "movies.amc"
    catalog = Catalog(
        [
            Movie(number=1, title="First", picture=r"movies_pics\cover.png"),
            Movie(number=2, title="Second", picture="movies_pics/COVER.PNG"),
        ]
    )
    numbers, job = shared_rename_scope(catalog, path, [1], PictureJob("rename"))
    assert numbers == [1, 2]
    changed = []
    actual = convert_pictures(catalog, path, numbers, job, changed.extend)
    assert actual.changed == 2 and len(actual.renamed) == 1
    assert changed[0].picture == changed[1].picture
    assert original.is_file()
    alternate = folder / "COVER.PNG"
    if not alternate.exists():
        alternate.write_bytes(_image((70, 30)))
        numbers, _ = shared_rename_scope(catalog, path, [1], PictureJob("rename"))
        assert numbers == [1]
