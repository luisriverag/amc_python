"""Titles, media import, picture choices and renumbering on the command line."""

import pytest
from PIL import Image

from amc import Catalog, Movie
from amc.cli import main
from amc.storage import load, save
from amc.title_display import STANDARD, use_title_style


@pytest.fixture
def catalog(tmp_path):
    path = tmp_path / "movies.json"
    movies = [
        Movie(number=1, title="The Matrix", translated_title="Matrica", year=1999),
        Movie(number=2, title="Heat", year=1995),
    ]
    save(Catalog(movies), path)
    yield path
    use_title_style(STANDARD)


@pytest.fixture
def films(tmp_path):
    folder = tmp_path / "films"
    folder.mkdir()
    for name in ("Alien.1979.720p.mkv", "Heat.mkv"):
        (folder / name).write_bytes(b"x" * 3000)
    Image.new("RGB", (4, 6), "red").save(folder / "Heat.png")
    return folder


def run(catalog, *arguments):
    return main(["-c", str(catalog), *map(str, arguments)])


def test_titles_and_articles(catalog, capsys):
    assert run(catalog, "--show-title", "translated", "list") == 0
    assert "Matrica" in capsys.readouterr().out
    assert run(catalog, "--articles", "end", "list") == 0
    assert "Matrix, The" in capsys.readouterr().out
    template = ("--show-title-template", "[Title] ([Year])")
    assert run(catalog, *template, "list") == 0
    assert "Heat (1995)" in capsys.readouterr().out
    # The next command starts with the standard titles again.
    assert run(catalog, "list") == 0
    assert "The Matrix" in capsys.readouterr().out
    assert run(catalog, "--show-title", "label", *template, "list") == 2
    assert run(catalog, "--article-words", "a b'c", "list") == 2
    assert capsys.readouterr().err.count("amc: ") == 2


def test_media_import_choices(catalog, films, capsys):
    arguments = [
        *("import-media", films, "--extensions", "mkv", "--clean-names", "--extract", "defer"),
        *("--fill", "title,file_path,file_size", "--size-unit", "KB"),
        *("--duplicates", "title", "--import-pictures", "catalog-folder"),
    ]
    assert run(catalog, *arguments) == 0
    assert capsys.readouterr().out.splitlines() == [
        "Imported 1 media file(s)",
        "Left out 1 duplicate(s)",
    ]
    alien = load(catalog).get(3)
    assert (alien.title, alien.file_size, alien.media_label) == ("Alien", 3, "")
    assert alien.file_path.endswith("Alien.1979.720p.mkv")
    # The file is in the catalog now, so nothing is added.
    assert run(catalog, "import-media", films / "Alien.1979.720p.mkv", "--duplicates", "file") == 0
    assert len(load(catalog)) == 3
    before = catalog.read_bytes()
    for bad in (
        ("--fill", "year"),
        ("--name-rules", films / "gone.txt"),
        ("--clean-names", "--title-filter-regex", "x"),
    ):
        assert run(catalog, "import-media", films, "--extensions", "mkv", *bad) == 2
    assert catalog.read_bytes() == before


def test_media_import_uses_a_rule_file_and_free_numbers(catalog, films, tmp_path):
    rules = tmp_path / "rules.txt"
    rules.write_text("::>\\..*=\n", encoding="utf-8")
    save(Catalog([Movie(number=2, title="Two")]), catalog)
    arguments = ("--extensions", "mkv", "--name-rules", rules, "--numbers", "gaps")
    copies = ("--import-pictures", "pictures-folder")
    assert run(catalog, "import-media", films, *arguments, *copies) == 0
    movies = {movie.number: movie for movie in load(catalog)}
    assert {number: movie.title for number, movie in movies.items()} == {
        **{1: "Alien", 2: "Two", 3: "Heat"}
    }
    assert (tmp_path / movies[3].picture.replace("\\", "/")).is_file()


def test_catalog_import_places_pictures_and_extras(catalog, films, tmp_path, capsys):
    source = films / "source.json"
    records = [{"title": "Extra", "picture_path": "Heat.png"}]
    save(
        Catalog(
            [
                Movie(
                    number=5,
                    title="New",
                    picture="Heat.png",
                    extras={"native_supplementary_records": records},
                ),
                Movie(number=6, title="Gone", picture="gone.png"),
            ]
        ),
        source,
    )
    assert run(catalog, "import", source, "--pictures", "store", "--no-extras") == 0
    output = capsys.readouterr()
    assert "Imported 2 movie(s)" in output.out and "\n#6 Gone" in output.err
    movie = next(m for m in load(catalog) if m.title == "New")
    assert movie.extras["native_picture_base64"]
    assert "native_supplementary_records" not in movie.extras or not movie.extras.get(
        "native_supplementary_records"
    )
    before = catalog.read_bytes()
    collision = ("--collision", "error", "--pictures", "catalog-folder")
    assert run(catalog, "import", source, *collision) == 2
    assert run(catalog, "import", source, "--existing-extras", "add") == 2
    assert catalog.read_bytes() == before and not (tmp_path / "Heat.png").exists()


def test_csv_without_headings(catalog, tmp_path):
    source = tmp_path / "list.csv"
    source.write_text("Alien,1979\nMoon,2009\n", encoding="utf-8")
    columns = ("--column", "1=title", "--column", "2=year")
    assert run(catalog, "import", source, "--csv-no-headings", *columns) == 0
    assert [(m.title, m.year) for m in load(catalog)][2:] == [("Alien", 1979), ("Moon", 2009)]


def test_renumber_by_several_fields(catalog, capsys):
    assert run(catalog, "renumber", "--order", "year:desc,title", "--start", "10") == 0
    assert [(m.number, m.title) for m in load(catalog)] == [(10, "The Matrix"), (11, "Heat")]
    assert run(catalog, "renumber", "--order", "custom:gone") == 2


@pytest.mark.parametrize("mode", ["link", "embed", "relative", "catalog-folder", "pictures-folder"])
def test_import_picture_as_extra_is_repeatable(catalog, films, mode):
    from amc.supplementary import supplementary_rows

    args = ("import-media", films / "Heat.mkv", "--pictures-as-extras", "--duplicates", "file")
    original = catalog.read_bytes()
    assert run(catalog, *args) == 2
    assert catalog.read_bytes() == original
    for _ in range(2):
        assert run(catalog, *args, "--import-pictures", mode) == 0
    movies = list(load(catalog))
    assert len(movies) == 3
    assert not movies[-1].picture
    (extra,) = supplementary_rows(movies[-1])
    assert extra.title == "Heat"
    if mode != "embed":
        assert (catalog.parent / extra.picture).read_bytes() == (films / "Heat.png").read_bytes()
