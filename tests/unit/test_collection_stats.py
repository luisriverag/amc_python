from __future__ import annotations

import csv
import io
import xml.etree.ElementTree as ET

import pytest
from PIL import Image

from amc.charts import CHARTS, draw_chart, export_bytes, hint_at, render_image, render_svg
from amc.collection_stats import (
    count_by,
    figure_rows,
    find_field,
    general_figures,
    rows_text,
    split_values,
    stat_fields,
    table_rows,
)
from amc.model import Movie

SVG = "{http://www.w3.org/2000/svg}"


def _count(movies, name, metadata=None, **options):
    metadata = metadata or {}
    result = count_by(movies, metadata, find_field(metadata, name), **options)
    return [(row.name(), row.count) for row in result.rows]


def _custom(kind, values, **extra):
    metadata = {"native": {"custom_fields": [{"tag": "Own", "field_type": kind, **extra}]}}
    movies = [
        Movie(extras={"native_custom_values": [{"tag": "Own", "value": value}]}) for value in values
    ]
    return movies, metadata


def test_lists_split_like_the_original():
    assert split_values("Drama, Comedy;War") == ["Drama", "Comedy", "War"]
    assert split_values("Ann (as A, B), Bob") == ["Ann (as A, B)", "Bob"]
    assert split_values("Ann (as A (x), B), Bob (II)", drop_notes=True) == ["Ann", "Bob (II)"]
    assert split_values("Ann (as A, Bob", drop_notes=True) == ["Ann (as A", "Bob"]
    assert split_values("a)b(c, d") == ["a)b(c", "d"]


def test_text_counts_ignore_case_and_count_each_movie_once():
    movies = [
        Movie(category="Drama, drama, Comedy."),
        Movie(category="DRAMA"),
        Movie(category=" , "),
    ]
    assert _count(movies, "category") == [("Drama", 2), ("Comedy", 1), ("No value", 1)]
    assert _count(movies, "title") == [("No value", 3)]
    assert _count([], "category") == []


def test_rare_values_merge_into_others_without_counting_a_movie_twice():
    movies = [Movie(country="USA")] * 60 + [
        Movie(country=f"Place {number}, Town {number}") for number in range(40)
    ]
    rows = _count(movies, "country")
    assert rows[0] == ("USA", 60)
    assert len(rows) == 26
    # 24 of the 80 rare values have their own row: every "Place" up to 24 in order.
    assert rows[-1] == ("Others (56)", 40)
    every = _count(movies, "country", group=False)
    assert len(every) == 81 and "Others" not in {name for name, _ in every}


def test_a_single_rare_value_keeps_its_name():
    movies = [Movie(country=f"Place {number:02}") for number in range(26)]
    assert _count(movies, "country")[-1] == ("Place 25", 1)


def test_numbers_use_the_original_ranges():
    movies = [
        Movie(year=year, length=length, rating=rating)
        for year, length, rating in (
            (1979, 117, 8.5),
            (1986, 137, 10),
            (1987, None, 7),
            (None, 0, None),
        )
    ]
    assert _count(movies, "year") == [
        ("1975 – 1979", 1),
        ("1980 – 1984", 0),
        ("1985 – 1989", 2),
        ("No value", 1),
    ]
    assert _count(movies, "year", group=False) == [
        ("1979", 1),
        ("1986", 1),
        ("1987", 1),
        ("No value", 1),
    ]
    assert _count(movies, "decade", group=False) == [("1970s", 1), ("1980s", 2), ("No value", 1)]
    assert _count(movies, "length") == [
        ("110 – 119", 1),
        ("120 – 129", 0),
        ("130 – 139", 1),
        ("No value", 2),
    ]
    assert _count(movies, "rating") == [
        ("7.0 – 7.9", 1),
        ("8.0 – 8.9", 1),
        ("9.0 – 9.9", 0),
        ("10.0", 1),
        ("No value", 1),
    ]


def test_extreme_numbers_and_dates_keep_the_table_short():
    movies = [Movie(length=1), Movie(length=10**12)]
    assert _count(movies, "length") == [("0 – 9", 1), ("1000000000000 – 1000000000009", 1)]
    movies = [Movie(file_size=size**3) for size in range(1, 400)]
    rows = _count(movies, "file_size")
    assert len(rows) <= 61 and sum(count for _, count in rows) == 399
    movies, metadata = _custom("ftInteger", ["9" * 5000, "-7", "12", "x"])
    assert _count(movies, "Own", metadata)[-1] == ("No value", 2)
    assert _count(movies, "Own", metadata)[0] == ("-10 – -6", 1)
    movies = [Movie(date="0001-01-01"), Movie(date="9999-12-31")]
    assert _count(movies, "date") == [("0001", 1), ("9999", 1)]


def test_dates_count_by_month_with_optional_empty_months():
    movies = [Movie(date="2023-12-05"), Movie(date="2024-02-01"), Movie(date="soon")]
    assert _count(movies, "date") == [
        ("2023-12", 1),
        ("2024-01", 0),
        ("2024-02", 1),
        ("No value", 1),
    ]
    assert _count(movies, "date", empty_months=False) == [
        ("2023-12", 1),
        ("2024-02", 1),
        ("No value", 1),
    ]
    movies = [Movie(date=f"{year}-05-01") for year in (2000, 2001, 2012)]
    assert _count(movies, "date")[:3] == [("2000", 1), ("2001", 1), ("2002", 0)]


def test_custom_and_extra_fields():
    movies, metadata = _custom(
        "ftString",
        ["a (x)/b", "b"],
        name="My field",
        multi_values=True,
        multi_value_separator="/",
        remove_parentheses=True,
    )
    assert _count(movies, "custom:Own", metadata) == [("b", 2), ("a", 1)]
    assert _count(movies, "my field", metadata) == [("b", 2), ("a", 1)]
    movies, metadata = _custom("ftBoolean", ["True", "False", ""])
    assert _count(movies, "Own", metadata) == [("No", 1), ("Yes", 1), ("No value", 1)]
    movies, metadata = _custom("ftReal", ["1,5", "2.25"])
    assert _count(movies, "Own", metadata) == [("1.0 – 1.9", 1), ("2.0 – 2.9", 1)]
    movies, metadata = _custom("ftDate", ["2024-01-31"])
    assert _count(movies, "Own", metadata) == [("2024-01", 1)]
    assert stat_fields(_custom("ftVirtual", [])[1])["custom:Own"].kind == "text"
    records = [{"title": "Trailer", "category": "Video"}, {"title": "Cut", "category": "Video"}]
    movies = [Movie(extras={"native_supplementary_records": records}), Movie()]
    assert _count(movies, "extra:category") == [("Video", 1), ("No value", 1)]
    assert _count(movies, "extras_count") == [("0", 1), ("1", 0), ("2", 1)]


def test_every_field_can_be_counted_and_drawn():
    movies = [Movie(number=1, title="A", color_tag=1, framerate=23.976, checked=True), Movie()]
    for field in stat_fields({}).values():
        breakdown = count_by(movies, {}, field)
        for kind in CHARTS:
            ET.fromstring(render_svg(draw_chart(breakdown, kind)))
    assert _count(movies, "color_tag") == [("Red", 1), ("No value", 1)]
    assert _count(movies, "checked") == [("No", 1), ("Yes", 1)]
    assert _count(movies, "framerate") == [("23.976", 1), ("No value", 1)]


def test_unknown_choices_have_a_readable_error():
    with pytest.raises(ValueError, match="Unknown statistics field: 'comments'"):
        find_field({}, "comments")
    breakdown = count_by([Movie()], {}, find_field({}, "Media type"))
    with pytest.raises(ValueError, match="Unknown chart: 'pie'"):
        draw_chart(breakdown, "pie")
    with pytest.raises(ValueError, match="ends in .svg, .png or .csv"):
        export_bytes(breakdown, ".bmp")


def test_general_figures_match_the_original_window():
    movies = [
        Movie(number=1, title="A", length=1500, media_count=2, file_size=700),
        Movie(number=2, title="a", length=60, extras={"native_file_size_text": "700+650"}),
        Movie(number=3, title="B"),
    ]
    rows = dict(figure_rows(general_figures(movies)))
    assert rows["Movies"] == "3"
    assert rows["Average length"] == "780.0 minutes"
    assert rows["Total length"] == "1 days 2 hours 0 minutes"
    assert rows["Total size of movie files"] == "2,050"
    assert rows["Total number of discs"] == "2"
    assert rows["Duplicate groups"] == "1"
    assert dict(figure_rows(general_figures([])))["Average length"] == "—"


def _names(count):
    return count_by(
        [Movie(country=f"Place {number:03}") for number in range(count)],
        {},
        find_field({}, "country"),
        group=False,
    )


def test_svg_escapes_text_and_describes_the_chart():
    name = "<script>alert('x')</script> & \"q\" \x00\x1b\ud800\ufffe"
    breakdown = count_by([Movie(country=name)], {}, find_field({}, "country"))
    for kind in CHARTS:
        svg = render_svg(draw_chart(breakdown, kind, source="<cat>.xml"))
        assert "<script" not in svg and "\x00" not in svg
        svg.encode("utf-8")
        root = ET.fromstring(svg)
        assert root.get("role") == "img"
        ids = {item.get("id") for item in root}
        assert set(root.get("aria-labelledby").split()) <= ids
        assert root.find(f"{SVG}title").text == "Movies — Country"
        assert "<cat>.xml" in root.find(f"{SVG}desc").text
        assert "alert('x')" in root.find(f".//{SVG}g/{SVG}title").text


def test_charts_stay_inside_their_limits():
    bars = draw_chart(_names(300), "bars", width=700)
    assert bars.width == 700 and "First 100 of 300 rows" in bars.description
    assert sum(bool(shape.hint) for shape in bars.shapes) == 100
    share = draw_chart(_names(300), "share")
    assert sum(bool(shape.hint) for shape in share.shapes) == 6
    assert "Others (295): 295" in [shape.hint for shape in share.shapes]
    for kind in ("bars", "columns", "share"):
        for count in (1, 7, 60):
            drawing = draw_chart(_names(count), kind)
            for shape in drawing.shapes:
                left, top, right, bottom = shape.box
                assert 0 <= left <= right <= drawing.width
                assert 0 <= top <= bottom <= drawing.height
            assert all(0 <= word.x <= drawing.width for word in drawing.words)


def test_png_shows_the_bars_and_hints_find_them():
    breakdown = count_by(
        [Movie(country="Россия"), Movie(country="Россия"), Movie()], {}, find_field({}, "country")
    )
    drawing = draw_chart(breakdown)
    with Image.open(io.BytesIO(export_bytes(breakdown, ".PNG"))) as image:
        assert image.size == (2 * drawing.width, 2 * drawing.height)
    bar = next(shape for shape in drawing.shapes if shape.hint)
    middle = round((bar.box[0] + bar.box[2]) / 2), round((bar.box[1] + bar.box[3]) / 2)
    assert render_image(drawing).getpixel(middle) == (0x25, 0x7D, 0xE0)
    assert hint_at(drawing, *middle) == "Россия: 2 movies, 66.7%"
    assert hint_at(drawing, 5, 5) == ""


def test_empty_choice_draws_a_message():
    drawing = draw_chart(count_by([], {}, find_field({}, "year")))
    assert "No values to show." in [word.text for word in drawing.words]


def test_numbers_export_as_csv_and_text():
    breakdown = count_by([Movie(country='A "b", c'), Movie()], {}, find_field({}, "media_type"))
    data = export_bytes(breakdown, ".csv").decode("utf-8-sig")
    assert list(csv.reader(io.StringIO(data))) == [
        ["Media type", "Movies", "Share of movies"],
        ["No value", "2", "100.0%"],
    ]
    breakdown = count_by([Movie(title="A\tB")], {}, find_field({}, "title"))
    assert rows_text(table_rows(breakdown)).splitlines()[1] == "A B\t1\t100.0%"


def test_star_vintage():
    movies = [
        Movie(year=1999, rating=8.1, user_rating=2),
        Movie(year=1999, rating=8.4),
        Movie(year=1999, rating=8.1),
        Movie(year=2001, rating=10),
        Movie(year=2001, user_rating=8),
        Movie(rating=7),
    ]
    field = find_field({}, "Star Vintage")
    result = count_by(movies, {}, field)
    assert [(r.name(), r.count) for r in result.rows] == [
        ("1999 · 8–8.9", 3),
        ("2001 · 10", 1),
        ("No value", 2),
    ]
    exact = count_by(movies, {}, field, group=False)
    assert [(r.name(), r.count) for r in exact.rows[:2]] == [("1999 · 8.1", 2), ("1999 · 8.4", 1)]
    drawing = draw_chart(exact)
    bars = draw_chart(exact, "bars", legend=False)
    newest, first, second = bars.shapes
    assert first.box[2] == second.box[0]
    assert newest.box[1] < first.box[1] == second.box[1]
    assert second.box[2] - second.box[0] == pytest.approx(newest.box[2] - newest.box[0])
    assert first.box[2] - first.box[0] == pytest.approx(2 * (second.box[2] - second.box[0]))
    assert first.hint == "1999 · 8.1: 2" and newest.hint == "2001 · 10: 1"
    assert first.color == second.color != newest.color  # Both decimal scores belong to band 8.
    assert "2001 · 10" in hint_at(bars, 80, 87)
    assert len(drawing.shapes) == 6
    assert "1999 · 8.1" in hint_at(drawing, 80, 87)
    for ext in (".svg", ".png", ".csv"):
        assert export_bytes(exact, ext)


def test_vintage_bars_show_a_century_of_distributions():
    movies = [
        Movie(year=year, rating=score) for year in range(1925, 2025) for score in range(1, 11)
    ]
    data = count_by(movies, {}, find_field({}, "Star Vintage"))
    drawing = draw_chart(data, "bars")
    bars = [shape for shape in drawing.shapes if shape.hint]
    assert len(bars) == 1000
    assert bars[0].hint == "2024 · 1–1.9: 1"
    assert bars[-1].hint == "1925 · 10: 1"
    assert len({bar.box[1] for bar in bars}) == 100
    assert len({bar.color for bar in bars}) == 10
    assert all(bar.hint.endswith(": 1") for bar in bars)
    assert bars[9].box[2] == bars[-1].box[2]
    assert render_image(drawing).size == (drawing.width, drawing.height)
