"""CSV files as different programs write them. All movies and people here are invented."""

import pytest

from amc.csv_format import csv_format_from_text
from amc.csv_sources import inspect_csv
from amc.storage import csv_headers, load


def read(tmp_path, text, encoding="utf-8", name="list.csv", **options):
    path = tmp_path / name
    path.write_bytes(text if isinstance(text, bytes) else text.encode(encoding))
    return load(path, csv_encoding="auto", csv_delimiter="auto", **options)


def notes(catalog) -> str:
    return "\n".join(map(str, catalog.notes))


def test_letterboxd_files(tmp_path):
    diary = read(
        tmp_path,
        "Date,Name,Year,Letterboxd URI,Rating,Rewatch,Review,Tags,Watched Date\r\n"
        "2020-01-02,The Glass Harbour,1987,https://example.org/a,3.5,Yes,"
        '"Fine.\n\nSaid ""wow"".","a, b",2020-01-01\r\n',
    )
    (movie,) = diary
    assert (movie.title, movie.year, movie.user_rating) == ("The Glass Harbour", 1987, 7)
    assert movie.rating is None and movie.url == "https://example.org/a"
    assert (movie.date, movie.date_watched) == ("2020-01-02", "2020-01-01")
    assert movie.comments == 'Fine.\n\nSaid "wow".'
    assert movie.extras == {"Rewatch": "Yes", "Tags": "a, b"}
    assert "those of Letterboxd" in notes(diary) and "Name → title" in notes(diary)

    listed = read(
        tmp_path,
        "Letterboxd list export v7\nDate,Name,Tags,URL,Description\n"
        "2020-01-02,My list,,https://example.org/l,Best ones\n\n"
        "Position,Name,Year,URL,Description\n1,Rain,2001,https://example.org/r,Wet\n",
    )
    (movie,) = listed
    assert (movie.title, movie.comments, movie.extras) == ("Rain", "Wet", {"Position": "1"})
    assert "My list" in notes(listed) and "Best ones" in notes(listed)


@pytest.mark.parametrize("encoding", ["utf-8", "cp1252"])
def test_imdb_files(tmp_path, encoding):
    (movie, series) = read(
        tmp_path,
        "Position,Const,Created,Modified,Description,Title,Original Title,URL,Title Type,"
        "IMDb Rating,Runtime (mins),Year,Genres,Num Votes,Release Date,Directors,Your Rating\n"
        "1,tt0000001,2020-01-02,2020-01-03,my note,Été,Le Port,https://example.org/1,Movie,"
        '7.6,102,1987,"Drama, Mystery",1234,1987-06-12,Eva Moor,8\n'
        "2,tt0000002,2020-01-02,,,Tales,,https://example.org/2,TV Series,,,1999,Drama,,,,\n",
        encoding,
    )
    assert (movie.title, movie.original_title, movie.comments) == ("Été", "Le Port", "my note")
    assert (movie.rating, movie.user_rating, movie.length) == (7.6, 8, 102)
    assert (movie.category, movie.director) == ("Drama, Mystery", "Eva Moor")
    assert movie.extras["Const"] == "tt0000001" and movie.extras["Num Votes"] == "1234"
    assert series.extras["Title Type"] == "TV Series" and series.length is None


def test_movie_collector_file(tmp_path):
    (movie,) = read(
        tmp_path,
        '"Index","Title","Movie Release Year","Running Time","Format","Genres","Audience Rating",'
        '"Added Date","Purchase Price","Actor","My Rating","Loaned To"\r\n'
        '"5","Rain","2001","1h 42min","Blu-ray","Drama; Mystery","PG-13","Jan 02, 2020",'
        '"$9.99","Anna Lind; Bo Ryd","8","Lee Holt"\r\n',
    )
    assert (movie.number, movie.year, movie.length, movie.media_type) == (5, 2001, 102, "Blu-ray")
    assert (movie.certification, movie.date, movie.borrower) == ("PG-13", "2020-01-02", "Lee Holt")
    assert movie.actors == "Anna Lind; Bo Ryd" and movie.user_rating == 8
    assert movie.extras == {"Purchase Price": "$9.99"}


def test_spreadsheet_habits(tmp_path):
    german = read(
        tmp_path,
        "Titel;Jahr;Dauer;Bewertung;Datum;Regal\r\n"
        "Der gläserne Hafen;1987;102 Min.;7,5;31.12.2020;Größe\r\n;;;;;\r\n",
        "cp1252",
    )
    (movie,) = german
    assert (movie.title, movie.year, movie.length) == ("Der gläserne Hafen", 1987, 102)
    assert (movie.rating, movie.date, movie.extras) == (7.5, "2020-12-31", {"Regal": "Größe"})
    assert "Rows without text: 1" in notes(german)
    (movie,) = read(tmp_path, "sep=;\r\nTitle;Rating\r\nRain;75%\r\n", "utf-8-sig")
    assert (movie.title, movie.rating) == ("Rain", 7.5)
    (movie,) = read(tmp_path, "Title\tLength\r\nÉté\t1:42\r\n", "utf-16")
    assert (movie.title, movie.length) == ("Été", 102)
    (movie,) = read(tmp_path, 'Title|Shelf\nRain|="0123"\n', name="list.txt")
    assert movie.extras == {"Shelf": "0123"}


def test_values_that_do_not_fit_are_kept_and_named(tmp_path):
    catalog = read(
        tmp_path,
        "Title,Year,Rating,,Length,Date,Checked\n"
        'A,1987,4/5,extra,"1,234",03/04/2020,x\nB,N/A,very good,,PT1H42M,0000-00-00,no\n'
        "C,soon,85%,,,yesterday,\n",
    )
    first, second, third = catalog
    assert (first.year, first.rating, first.length, first.checked) == (1987, 8, 1234, True)
    assert first.extras == {"Column 4": "extra"}
    assert second.extras == {"Rating": "very good"} and second.length == 102
    assert third.extras == {"Year": "soon", "Date": "yesterday"} and third.rating == 8.5
    assert "yesterday" in notes(catalog) and "very good" in notes(catalog)
    assert "day, month and year" in notes(catalog)


def test_order_of_dates(tmp_path):
    text = "Title,Date\nA,03/04/2020\nB,{}\n"

    def first(other, **options):
        return next(iter(read(tmp_path, text.format(other), **options))).date

    assert first("25/04/2020") == "2020-04-03"
    assert first("04/25/2020") == "2020-03-04"
    assert first("", csv_format=csv_format_from_text(dates="month")) == "2020-03-04"
    with pytest.raises(ValueError):
        csv_format_from_text(dates="year")


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b'Title,Notes\nA,"never ends\nB,C\n', "ends inside quotes"),
        (b"Title,Notes\nA,b,c\n", "more values than headers"),
        (b"Title,Title\nA,B\n", "duplicate CSV header"),
        (b"Letterboxd list export v7\nDate,Name\n", "no row with headings"),
    ],
)
def test_broken_csv_files_have_readable_errors(tmp_path, data, message):
    with pytest.raises(ValueError, match=message):
        read(tmp_path, data)


def test_a_wrong_encoding_is_explained(tmp_path):
    path = tmp_path / "list.csv"
    path.write_bytes("Title\nÉté\n".encode("cp1252"))
    with pytest.raises(ValueError, match="text encoding utf-8"):
        load(path, csv_encoding="utf-8")
    with pytest.raises(ValueError, match="not known"):
        load(path, csv_encoding="nothing")
    (movie,) = load(path, csv_encoding="cp1252")
    assert movie.title == "Été"


def test_empty_files_have_no_movies(tmp_path):
    for data in ("", "Title,Year\n", "\n\n"):
        assert len(read(tmp_path, data)) == 0


def test_the_file_is_recognized_before_it_is_read(tmp_path):
    path = tmp_path / "list.csv"
    path.write_text('Title;Notes\nRain;"a, b, c"\nSun;"d, e, f"\n', encoding="utf-8")
    assert inspect_csv(path).separator == ";"
    path.write_text("Title\nRain\nSun\n", encoding="utf-8")
    assert inspect_csv(path).separator == ""
    path.write_text("Name,Rating,Release Year\nRain,8,2001\n", encoding="utf-8")
    # The columns stay in the order of the file.
    assert list(csv_headers(path, encoding="utf-8", delimiter=",").items()) == [
        *(("Name", "title"), ("Rating", "rating"), ("Release Year", "year"))
    ]
