"""File name cleanup and the choices of a media import."""

import time
from pathlib import Path

import pytest
from PIL import Image

from amc.application import CatalogService
from amc.custom_fields import shown_custom_fields
from amc.export_settings import make_setting
from amc.filename_rules import (
    STANDARD_RULES,
    FilenameRule,
    check_rules,
    clean_filename,
    format_rules,
    parse_rules,
    read_rules,
    rules_from,
)
from amc.media import movie_from_media
from amc.media_import import (
    STANDARD_MEDIA,
    MediaChoices,
    choices_from_text,
    choices_text,
    find_files,
    finished_movies,
    new_movies,
    parse_depth,
)
from amc.model import Movie
from amc.storage import load


@pytest.mark.parametrize(
    ("name", "title"),
    [
        ("The.Matrix.1999.1080p.BluRay.x264-GRP", "The Matrix"),
        ("Alien_(1979)_[Remastered]", "Alien"),
        ("BladeRunner CD1", "Blade Runner"),
        ("1917", "1917"),
        ("[only brackets]", "[only brackets]"),
    ],
)
def test_the_standard_list_cleans_names(name, title):
    assert clean_filename(name, STANDARD_RULES) == title


def test_rules_run_in_order():
    first, second = FilenameRule("b", "c"), FilenameRule("a", "b")
    assert clean_filename("a", [first, second]) == "b"
    assert clean_filename("a", [second, first]) == "c"


def test_rule_lists_can_be_written_and_read(tmp_path):
    text = format_rules((*STANDARD_RULES, FilenameRule("a=b", "", True)))
    assert text.splitlines()[-1] == r"::>a\x3db="
    assert parse_rules(format_rules(STANDARD_RULES)) == STANDARD_RULES
    path = tmp_path / "rules.txt"
    path.write_bytes("é=e\n::>(a)b=::>$1\n".encode("cp1252"))
    assert read_rules(path) == (FilenameRule("é", "e"), FilenameRule("(a)b", "$1", True))
    path.write_bytes(b"x" * 300_000)
    with pytest.raises(ValueError):
        read_rules(path)


def test_wrong_rules_are_refused():
    for rule in (
        FilenameRule(""),
        FilenameRule("(", "", True),
        FilenameRule("(a)", "$2", True),
        FilenameRule("a\nb"),
        FilenameRule("x" * 257),
    ):
        with pytest.raises(ValueError):
            check_rules([rule])
    for text in ("no equals sign", "=x"):
        with pytest.raises(ValueError):
            parse_rules(text)
    with pytest.raises(ValueError):
        format_rules([FilenameRule("a=b")])
    assert rules_from([{"find": "a", "replace": "b", "pattern": False}, 3, {}]) == (
        FilenameRule("a", "b"),
    )
    assert rules_from(None) == STANDARD_RULES and rules_from([]) == ()


def test_standard_rules_stay_fast_on_a_long_name():
    started = time.monotonic()
    clean_filename("(." * 5000, STANDARD_RULES)
    assert time.monotonic() - started < 2


def test_choices_have_a_checked_text_form():
    chosen = MediaChoices(True, 2, "mkv", True, True, "(cd)", "relative", "skip", ("title",))
    assert choices_from_text(choices_text(chosen)) == chosen
    assert choices_from_text({}) == STANDARD_MEDIA
    for bad in (
        {"depth": "33"},
        {"depth": "-1"},
        {"disk_tag": "("},
        {"disk_tag": ""},
        {"fields": "year"},
        {"fields": ""},
        {"pictures": "steal"},
        {"numbering": "x"},
        {"size_unit": "TB"},
        {"clean_names": "yes"},
    ):
        with pytest.raises(ValueError):
            choices_from_text(bad)
        assert make_setting("media_import", "", bad).values == ()
    assert parse_depth("*") is None


def _folder(tmp_path: Path) -> list[Path]:
    folder = tmp_path / "films"
    folder.mkdir()
    for name in ("Heat.1995.CD1.mkv", "Heat.1995.CD2.mkv", "Alien.mkv"):
        (folder / name).write_bytes(b"x" * 1500)
    Image.new("RGB", (4, 6), "red").save(folder / "Alien.png")
    return find_files(folder, MediaChoices(extensions="mkv"))


def test_files_become_movies_with_the_chosen_fields(tmp_path):
    paths = _folder(tmp_path)
    movies = [movie_from_media(path, extraction="defer") for path in paths]
    choices = MediaChoices(
        clean_names=True,
        merge_parts=True,
        fields=("title", "file_path", "file_size"),
        size_unit="KB",
        extraction="defer",
    )
    alien, heat = finished_movies(paths, movies, choices, STANDARD_RULES)
    assert (alien.title, heat.title) == ("Alien", "Heat")
    assert (alien.file_size, heat.file_size) == (1, 3)
    assert alien.file_path == str(paths[0]) and alien.media_label == alien.media_type == ""
    assert heat.media_count == 2 and heat.extras["media_path"] == str(paths[1])
    plain = finished_movies(paths, movies, STANDARD_MEDIA)
    assert plain == movies


def test_duplicates_are_left_out_by_file_or_title(tmp_path):
    paths = _folder(tmp_path)
    movies = [movie_from_media(path, extraction="skip") for path in paths]
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="old", file_path="films/Alien.mkv"))
    service.add(Movie(title="heat.1995.cd1"))
    for mode, titles in (
        ("add", ["Alien", "Heat.1995.CD1", "Heat.1995.CD2"]),
        ("file", ["Heat.1995.CD1", "Heat.1995.CD2"]),
        ("title", ["Alien", "Heat.1995.CD2"]),
    ):
        kept, left = new_movies(service.catalog, service.path, movies, mode)
        assert [movie.title for movie in kept] == titles and left == 3 - len(titles)


def test_numbers_can_fill_gaps_in_one_undo_step(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title=name) for name in "abcd"])
    service.remove(2)
    movies = [Movie(title="x"), Movie(title="y")]
    assert service.import_media(movies, MediaChoices(numbering="gaps"))[:2] == (2, 0)
    assert {m.number: m.title for m in service.catalog if m.title in "xy"} == {2: "x", 5: "y"}
    service.undo()
    assert len(service.catalog) == 3
    service.import_media(movies, STANDARD_MEDIA)
    assert [m.number for m in service.catalog][-2:] == [5, 6]


@pytest.mark.parametrize(
    ("action", "link"),
    [
        ("relative", "films/Alien.png"),
        ("catalog_folder", "Alien.png"),
        ("pictures_folder", "movies"),
    ],
)
def test_pictures_next_to_files_can_be_copied(tmp_path, action, link):
    paths = _folder(tmp_path)
    service = CatalogService(tmp_path / "movies.json")
    choices = MediaChoices(pictures=action)
    movies = [movie_from_media(path) for path in paths]
    count, _, result = service.import_media(finished_movies(paths, movies, choices), choices)
    assert count == 3 and result.changed == 1 and not result.problems
    picture = load(service.path).get(1).picture
    assert picture.replace("\\", "/").startswith(link)
    assert (tmp_path / picture).is_file() and (tmp_path / "films/Alien.png").is_file()


def test_a_failed_media_import_leaves_no_files(tmp_path, monkeypatch):
    paths = _folder(tmp_path)
    service = CatalogService(tmp_path / "movies.json")
    choices = MediaChoices(pictures="catalog_folder")
    movies = finished_movies(paths, [movie_from_media(path) for path in paths], choices)
    before = sorted(tmp_path.rglob("*"))

    def fail(*_args, **_options):
        raise OSError("disk full")

    monkeypatch.setattr(service, "add_many", fail)
    with pytest.raises(OSError):
        service.import_media(movies, choices)
    assert sorted(tmp_path.rglob("*")) == before


def test_a_folder_that_is_gone_is_reported(tmp_path):
    with pytest.raises(ValueError):
        find_files(tmp_path / "gone", STANDARD_MEDIA)


def test_custom_fields_get_file_properties_that_the_movie_fields_leave_out(tmp_path):
    metadata = {
        "native": {
            "custom_fields": [
                {"tag": "Size", "name": "Size", "field_type": "ftInteger", "media_info": "Size"},
                {
                    "tag": "Clean",
                    "name": "Clean",
                    "field_type": "ftString",
                    "media_info": "NameFiltered",
                },
            ]
        }
    }
    path = tmp_path / "Alien.1979.mkv"
    path.write_bytes(b"12345")
    movie = Movie(title="Alien.1979", file_size=5, extras={"media_path": str(path)})
    choices = MediaChoices(fields=("title",), clean_names=True)
    rules = (FilenameRule(".", " "),)
    [result] = finished_movies([path], [movie], choices, rules, metadata)
    assert result.title == "Alien 1979" and result.file_size is None
    values = {item.tag: item.value for item in shown_custom_fields(result, metadata)}
    assert values == {"Size": "5", "Clean": "Alien 1979"}


@pytest.mark.parametrize("action", ["store", "relative", "catalog_folder"])
def test_web_media_pictures_as_extras(tmp_path, action):
    from amc.supplementary import extra_picture, supplementary_rows
    from amc.web_workflows import discover_movies, media_choices, media_form

    _folder(tmp_path)
    service = CatalogService(tmp_path / "movies.json")
    form = {"pictures": action, "pictures_as_extras": "1", "folder": "films"}
    assert "name='pictures_as_extras' value='1' checked" in media_form("csrf", form)
    movies = discover_movies(tmp_path, form)
    count, _, result = service.import_media(movies, media_choices(form))
    assert count == 3 and not result.problems
    movie = load(service.path).get(1)
    assert not movie.picture
    (row,) = supplementary_rows(movie)
    assert row.title == "Alien"
    if action == "store":
        assert extra_picture(movie, row).extras["native_picture_base64"]
    else:
        assert (tmp_path / row.picture).is_file()
    service.undo()
    assert not len(service.catalog)
