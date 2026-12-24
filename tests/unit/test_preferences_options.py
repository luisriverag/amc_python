"""Stored choices of the Preferences window, folders and new catalogs."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from PIL import Image

from amc.application import CatalogService
from amc.catalog import Catalog
from amc.custom_fields import custom_field_definitions
from amc.desktop_options import DesktopOptions
from amc.folders import FolderRule, FolderSettings, remember, start_folder
from amc.model import Movie
from amc.new_catalogs import startup_path, with_fields_of
from amc.picture_tools import PictureJob
from amc.preferences import GuiPreferences, load_preferences, save_preferences
from amc.proxy import ProxySettings
from amc.storage import load, save, save_native, save_xml


def test_all_choices_survive_saving(tmp_path: Path):
    path = tmp_path / "preferences.json"
    preferences = GuiPreferences(
        recent_catalogs=("a", "b"),
        options=DesktopOptions(start_with="empty", recent_catalogs=12, picture_width=300),
        folders=FolderSettings((("scripts", FolderRule("fixed", "/x", "/y")),), True),
        proxy=ProxySettings("manual", "proxy.example", 3128, "ann"),
        keys=(("Edit/Undo", ("F9",)), ("Edit/Redo", ())),
    )
    save_preferences(preferences, path)
    assert load_preferences(path) == preferences


def test_old_and_damaged_files_give_the_values_used_before(tmp_path: Path):
    path = tmp_path / "preferences.json"
    header = {"format": "amc-python-gui-preferences", "version": 1}
    path.write_text(json.dumps(header), encoding="utf-8")
    assert load_preferences(path).options == DesktopOptions()
    path.write_text(
        json.dumps(
            {
                **header,
                "language": "es",
                "options": {
                    "recent_catalogs": -1,
                    "confirm_remove": "no",
                    "double_click": "explode",
                    "picture_width": True,
                    "confirm_undo": True,
                },
                "folders": {"rules": {"scripts": {"mode": "fixed"}, "other": {}}},
                "proxy": {"mode": "manual", "host": "bad host/", "port": 1},
                "keys": {"Edit/Undo": ["K"]},
            }
        ),
        encoding="utf-8",
    )
    loaded = load_preferences(path)
    assert loaded.language == "es"
    assert loaded.options == DesktopOptions(confirm_undo=True)
    assert start_folder(loaded.folders, "scripts") == ""
    assert loaded.proxy == ProxySettings()
    assert loaded.keys == ()


def test_a_lower_number_of_recent_catalogs_shortens_only_the_list(tmp_path: Path):
    files = [tmp_path / f"{number}.json" for number in range(3)]
    for file in files:
        save(Catalog(), file)
    path = tmp_path / "preferences.json"
    save_preferences(
        GuiPreferences(
            recent_catalogs=tuple(map(str, files)), options=DesktopOptions(recent_catalogs=1)
        ),
        path,
    )
    assert load_preferences(path).recent_catalogs == (str(files[0]),)
    assert all(file.exists() for file in files)


def test_folders_remember_the_last_one_and_survive_a_missing_one(tmp_path: Path):
    settings = FolderSettings((("scripts", FolderRule("last")),))
    chosen = tmp_path / "scripts"
    chosen.mkdir()
    settings = remember(settings, "scripts", chosen / "a.ifs")
    assert start_folder(settings, "scripts") == str(chosen)
    assert start_folder(settings, "pictures") == ""
    assert remember(settings, "pictures", chosen) == settings
    chosen.rmdir()
    assert start_folder(settings, "scripts") == ""


def test_startup_choices_fall_back_to_the_standard_catalog(tmp_path: Path):
    standard, other = tmp_path / "catalog.amc", tmp_path / "other.json"
    save(Catalog(), other)

    def start(**changes: object) -> Path:
        return startup_path(
            GuiPreferences(
                last_catalog=str(other),
                options=DesktopOptions(**changes),  # type: ignore[arg-type]
            ),
            standard,
        )

    assert start() == standard
    assert start(start_with="last") == other
    assert start(start_with="chosen", start_catalog=str(other)) == other
    assert start(start_with="chosen", start_catalog=str(tmp_path / "gone.json")) == standard
    empty = start(start_with="empty")
    assert empty == tmp_path / "New catalog 1.amc"
    empty.write_bytes(b"")
    assert start(start_with="empty") == tmp_path / "New catalog 2.amc"


@pytest.mark.parametrize("source", [".amc", ".json", ".xml"])
@pytest.mark.parametrize("target", [".amc", ".json"])
def test_a_new_catalog_copies_fields_but_no_movies(tmp_path: Path, source: str, target: str):
    old, new = tmp_path / f"old{source}", tmp_path / f"new{target}"
    save(Catalog(), tmp_path / "start.json")
    namespace = "amc_xml" if source == ".xml" else "native"
    service = CatalogService(tmp_path / "start.json")
    service.add_custom_field_definition(
        namespace=namespace, tag="Shelf", label="Shelf", field_type="ftString"
    )
    service.add(Movie(title="Alien"))
    {".amc": save_native, ".json": save, ".xml": save_xml}[source](service.catalog, old)

    result = CatalogService(new)
    result.catalog = with_fields_of(old, new)
    result.save()

    stored = load(new)
    assert not list(stored)
    assert [field.tag for field in custom_field_definitions(stored.metadata)] == ["Shelf"]
    # The copied field takes values, also after the catalog is opened again.
    again = CatalogService(new)
    again.add(Movie(title="Moon"))
    assert [field.tag for field in custom_field_definitions(load(new).metadata)] == ["Shelf"]


def test_a_new_movie_can_have_a_chosen_number(tmp_path: Path):
    service = CatalogService(tmp_path / "catalog.json")
    service.add(Movie(title="One"))
    assert service.add(Movie(title="Five"), number=5).number == 5
    with pytest.raises(ValueError, match="Another movie"):
        service.add(Movie(title="Again"), number=5)
    for wrong in (0, -1, True):
        with pytest.raises(ValueError):
            service.add(Movie(title="Wrong"), number=wrong)
    assert service.add(Movie(title="Next")).number == 6
    service.undo()
    service.undo()
    assert [movie.number for movie in service.catalog] == [1]


def _picture() -> bytes:
    stream = io.BytesIO()
    Image.new("RGB", (400, 200), "red").save(stream, "PNG")
    return stream.getvalue()


def test_new_pictures_follow_the_size_limit(tmp_path: Path):
    service = CatalogService(tmp_path / "catalog.json")
    assert service.fitted_picture(_picture()) == _picture()
    service.picture_job = PictureJob("resize", max_width=100, jpeg=True)
    with Image.open(io.BytesIO(service.fitted_picture(_picture()))) as image:
        assert image.size == (100, 50)
        assert image.format == "JPEG"
    assert service.fitted_picture(b"not a picture") == b"not a picture"


def test_a_stored_poster_is_resized_and_a_link_is_not_changed(tmp_path: Path):
    source = tmp_path / "poster.png"
    source.write_bytes(_picture())
    service = CatalogService(tmp_path / "catalog.json")
    service.picture_job = PictureJob("resize", max_width=100, jpeg=False)
    for title in ("Stored", "Linked"):
        service.add(Movie(title=title))
    service.set_picture(1, source, embed=True)
    service.set_picture(2, source, embed=False)
    pictures = tmp_path / "picture"
    service.export_picture(1, pictures)
    data = pictures.read_bytes()
    with Image.open(io.BytesIO(data)) as image:
        assert image.size == (100, 50)
    assert source.read_bytes() == _picture()
