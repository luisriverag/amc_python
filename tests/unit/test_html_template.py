import base64
import io
import re
from pathlib import Path

import pytest
from PIL import Image

from amc.catalog import Catalog
from amc.cli import main
from amc.html_template import (
    export_html_template,
    layout_fragment,
    render_full_template,
    render_individual_template,
    template_tags,
)
from amc.model import Movie
from amc.storage import load, save


def test_render_full_template_expands_item_loop_and_general_tags():
    catalog = Catalog(
        [Movie(number=1, title="Alien", year=1979), Movie(number=2, title="Aliens", year=1986)],
        metadata={"amc_xml": {"owner": "Ripley"}},
    )
    template = (
        "<html>$$OWNER_NAME has $$TOTALMOVIES movies:"
        "$$ITEM_BEGIN<p>$$ITEM_NUMBER: $$ITEM_FORMATTEDTITLE ($$ITEM_YEAR)</p>$$ITEM_END"
        "</html>"
    )

    page = render_full_template(catalog, template)

    assert page == (
        "<html>Ripley has 2 movies:<p>1: Alien (1979)</p><p>2: Aliens (1986)</p></html>"
    )


def test_render_full_template_without_item_loop_still_replaces_general_tags():
    catalog = Catalog([Movie(number=1, title="Alien")])
    page = render_full_template(catalog, "<p>$$TOTALMOVIES movie(s)</p>")
    assert page == "<p>1 movie(s)</p>"


def test_render_individual_template_covers_common_movie_tags():
    catalog = Catalog()
    movie = Movie(
        number=7,
        title="Moon",
        original_title="Moon",
        year=2009,
        director="Duncan Jones",
        rating=8.4,
        user_rating=9.0,
        checked=True,
        actors="Sam Rockwell",
        description="Solitude.\nIsolation.",
        picture="posters/moon.jpg",
    )
    template = (
        "$$ITEM_NUMBER|$$ITEM_FORMATTEDTITLE|$$ITEM_YEAR|$$ITEM_DIRECTOR|"
        "$$ITEM_RATING|$$ITEM_RATING10|$$ITEM_APPR10|$$ITEM_USERRATING|"
        "$$ITEM_CHECKED|$$ITEM_ACTORS|$$ITEM_DESCRIPTION|$$ITEM_PICTUREFILENAME|"
        "$$ITEM_PICTURE"
    )

    page = render_individual_template(movie, catalog, template)

    assert page == (
        "7|Moon|2009|Duncan Jones|"
        '8.4|8|<img src="appr10_8.gif" alt="8/10" />|9.0|'
        "x|Sam Rockwell|Solitude.<br>Isolation.|moon.jpg|"
        '<img src="moon.jpg" alt="pic_movie_7" />'
    )


def test_formatted_title_matches_the_genuine_amc_native_and_xml_pair():
    fixtures = Path(__file__).parent.parent / "fixtures" / "amc-4.2.3-beta"
    for extension in ("amc", "xml"):
        catalog = load(fixtures / f"one-movie.{extension}")
        movie = next(iter(catalog))
        assert render_individual_template(movie, catalog, "$$ITEM_FORMATTEDTITLE") == "Café Test"


def test_formatted_title_uses_amc_default_when_no_explicit_title_is_stored():
    movie = Movie(original_title="Original", translated_title="Translation")
    template = "$$ITEM_FORMATTEDTITLE|$$ITEM_FORMATTEDTITLE1|$$ITEM_FORMATTEDTITLE2"
    assert render_individual_template(movie, Catalog(), template) == (
        "Original (Translation)|Original (Translation)|Translation (Original)"
    )


def test_render_individual_template_appreciation_bucket_matches_upstream_ranges():
    """Mirrors export.pas's exact 0..29/30..49/50..69/70..89/90..100 case
    statement on the 0-100 internal rating scale, not an approximation of it."""
    catalog = Catalog()
    cases = [
        (2.9, "0"),
        (3.0, "1"),
        (4.9, "1"),
        (5.0, "2"),
        (6.9, "2"),
        (7.0, "3"),
        (8.9, "3"),
        (9.0, "4"),
        (10.0, "4"),
    ]
    for rating, expected in cases:
        movie = Movie(number=1, title="X", rating=rating)
        page = render_individual_template(movie, catalog, "$$ITEM_RATING4")
        assert page == expected, (rating, page)


def test_render_individual_template_blank_rating_leaves_every_rating_tag_empty():
    movie = Movie(number=1, title="Unrated")
    page = render_individual_template(
        movie,
        Catalog(),
        "[$$ITEM_RATING][$$ITEM_RATING4][$$ITEM_RATING10][$$ITEM_APPR10][$$ITEM_APPRECIATION]",
    )
    assert page == "[][][][][]"


def test_render_movie_tags_strips_unimplemented_extra_record_blocks():
    movie = Movie(number=1, title="Alien")
    template = (
        "before$$ITEM_EXTRA_BEGIN(Trailers)stuff about $$ITEM_EXTRA_TITLE$$ITEM_EXTRA_ENDafter"
    )

    page = render_individual_template(movie, Catalog(), template)

    assert page == "beforeafter"


def test_render_movie_tags_reads_custom_field_values_from_extras():
    movie = Movie(number=1, title="Alien", extras={"Format": "Director's Cut"})
    page = render_individual_template(movie, Catalog(), "$$ITEM_CF_FORMAT|$$LABEL_CF_FORMAT")
    assert page == "Director's Cut|Format"


def test_export_html_template_requires_at_least_one_template(tmp_path: Path):
    with pytest.raises(ValueError, match="at least one"):
        export_html_template(Catalog(), tmp_path / "out.html")


def test_export_html_template_writes_full_and_individual_pages_atomically(tmp_path: Path):
    catalog = Catalog([Movie(number=1, title="Alien"), Movie(number=5, title="Aliens")])
    full = tmp_path / "full.html"
    full.write_text("$$ITEM_BEGIN$$ITEM_NUMBER;$$ITEM_END", encoding="utf-8")
    individual = tmp_path / "individual.html"
    individual.write_text("<h1>$$ITEM_FORMATTEDTITLE</h1>", encoding="utf-8")
    destination = tmp_path / "site" / "index.html"

    written = export_html_template(
        catalog,
        destination,
        full_template=full,
        individual_template=individual,
    )

    assert destination.read_text(encoding="utf-8") == "1;5;"
    individual_dir = tmp_path / "site"
    assert (individual_dir / "1.html").read_text(encoding="utf-8") == "<h1>Alien</h1>"
    assert (individual_dir / "5.html").read_text(encoding="utf-8") == "<h1>Aliens</h1>"
    assert set(written) == {
        destination,
        individual_dir / "1.html",
        individual_dir / "5.html",
    }


def test_export_html_template_uses_a_custom_individual_filename_pattern(tmp_path: Path):
    catalog = Catalog([Movie(number=3, title="Alien")])
    individual = tmp_path / "individual.html"
    individual.write_text("$$ITEM_FORMATTEDTITLE", encoding="utf-8")

    written = export_html_template(
        catalog,
        tmp_path / "out.html",
        individual_template=individual,
        individual_dir=tmp_path / "pages",
        individual_filename="movie-{number}.html",
    )

    assert written == [tmp_path / "pages" / "movie-3.html"]
    assert (tmp_path / "pages" / "movie-3.html").exists()


def test_export_html_template_rejects_an_oversized_template(tmp_path: Path):
    catalog = Catalog([Movie(number=1, title="Alien")])
    huge = tmp_path / "huge.html"
    huge.write_text("x" * 10, encoding="utf-8")

    with pytest.raises(ValueError, match="exceeds size limit"):
        export_html_template(
            catalog, tmp_path / "out.html", full_template=huge, max_template_bytes=1
        )


def test_export_html_template_copies_linked_pictures_into_subdirectory(tmp_path: Path):
    catalog_path = tmp_path / "catalog.json"
    source = tmp_path / "covers" / "alien.jpg"
    source.parent.mkdir()
    source.write_bytes(b"jpeg-data")
    catalog = Catalog([Movie(number=1, title="Alien", picture="covers/alien.jpg")])
    template = tmp_path / "template.html"
    template.write_text("$$ITEM_BEGIN$$ITEM_PICTURE$$ITEM_END", encoding="utf-8")

    written = export_html_template(
        catalog,
        tmp_path / "site" / "index.html",
        full_template=template,
        copy_pictures=True,
        picture_directory="images",
        catalog_path=catalog_path,
    )

    picture = tmp_path / "site" / "images" / "alien.jpg"
    assert picture.read_bytes() == b"jpeg-data"
    assert 'src="images/alien.jpg"' in (tmp_path / "site" / "index.html").read_text()
    assert picture in written


def test_export_html_template_only_if_missing_preserves_existing_picture(tmp_path: Path):
    source = tmp_path / "alien.jpg"
    source.write_bytes(b"new")
    target = tmp_path / "site" / "pictures" / "alien.jpg"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"old")
    template = tmp_path / "template.html"
    template.write_text("x", encoding="utf-8")

    written = export_html_template(
        Catalog([Movie(number=1, picture="alien.jpg")]),
        tmp_path / "site" / "index.html",
        full_template=template,
        copy_pictures=True,
        pictures_only_if_missing=True,
        catalog_path=tmp_path / "catalog.json",
    )

    assert target.read_bytes() == b"old"
    assert target not in written


def test_export_html_template_names_embedded_picture_and_links_from_individual_dir(tmp_path: Path):
    png = b"\x89PNG\r\n\x1a\ncontent"
    catalog = Catalog(
        [Movie(number=7, extras={"native_picture_base64": base64.b64encode(png).decode()})]
    )
    template = tmp_path / "individual.html"
    template.write_text("$$ITEM_PICTUREFILENAME", encoding="utf-8")
    full_template = tmp_path / "full.html"
    full_template.write_text("$$ITEM_BEGIN$$ITEM_PICTUREFILENAME$$ITEM_END", encoding="utf-8")

    export_html_template(
        catalog,
        tmp_path / "site" / "index.html",
        full_template=full_template,
        individual_template=template,
        individual_dir=tmp_path / "site" / "pages",
        copy_pictures=True,
        catalog_path=tmp_path / "catalog.json",
    )

    assert (tmp_path / "site" / "pictures" / "movie-7.png").read_bytes() == png
    assert (tmp_path / "site" / "index.html").read_text() == "pictures/movie-7.png"
    assert (tmp_path / "site" / "pages" / "7.html").read_text() == "../pictures/movie-7.png"


@pytest.mark.parametrize("directory", ("../pictures", "/pictures", r"C:\pictures", ".", " "))
def test_export_html_template_rejects_unsafe_picture_directory(tmp_path: Path, directory: str):
    template = tmp_path / "template.html"
    template.write_text("x", encoding="utf-8")

    with pytest.raises(ValueError, match="relative"):
        export_html_template(
            Catalog(),
            tmp_path / "index.html",
            full_template=template,
            copy_pictures=True,
            picture_directory=directory,
            catalog_path=tmp_path / "catalog.json",
        )


def test_export_html_template_normalizes_windows_picture_directory(tmp_path: Path):
    source = tmp_path / "alien.jpg"
    source.write_bytes(b"picture")
    template = tmp_path / "template.html"
    template.write_text("$$ITEM_BEGIN$$ITEM_PICTUREFILENAME$$ITEM_END", encoding="utf-8")

    export_html_template(
        Catalog([Movie(number=1, picture="alien.jpg")]),
        tmp_path / "site" / "index.html",
        full_template=template,
        copy_pictures=True,
        picture_directory=r"assets\pictures",
        catalog_path=tmp_path / "catalog.json",
    )

    assert (tmp_path / "site" / "assets" / "pictures" / "alien.jpg").exists()
    assert (tmp_path / "site" / "index.html").read_text() == "assets/pictures/alien.jpg"


def test_export_html_template_does_not_rewrite_an_unresolved_picture(tmp_path: Path):
    template = tmp_path / "template.html"
    template.write_text("$$ITEM_BEGIN$$ITEM_PICTUREFILENAME$$ITEM_END", encoding="utf-8")

    export_html_template(
        Catalog([Movie(number=1, picture="missing.jpg")]),
        tmp_path / "site" / "index.html",
        full_template=template,
        copy_pictures=True,
        catalog_path=tmp_path / "catalog.json",
    )

    assert (tmp_path / "site" / "index.html").read_text() == "missing.jpg"


def test_render_picture_tag_escapes_filename_for_html_attribute():
    page = render_individual_template(
        Movie(number=1, picture='cover "one" & two.jpg'),
        Catalog(),
        "$$ITEM_PICTURE|$$ITEM_PICTUREFILENAME",
    )

    assert page == (
        '<img src="cover &quot;one&quot; &amp; two.jpg" alt="pic_movie_1" />|cover "one" & two.jpg'
    )


def test_render_picture_tag_uses_basename_for_windows_link():
    page = render_individual_template(
        Movie(number=1, picture=r"covers\alien.jpg"), Catalog(), "$$ITEM_PICTUREFILENAME"
    )

    assert page == "alien.jpg"


def test_export_html_template_rejects_picture_and_individual_page_collision(tmp_path: Path):
    source = tmp_path / "1.html"
    source.write_bytes(b"picture")
    full = tmp_path / "full-template.html"
    full.write_text("full", encoding="utf-8")
    individual = tmp_path / "individual-template.html"
    individual.write_text("movie", encoding="utf-8")

    with pytest.raises(ValueError, match="collides with HTML output"):
        export_html_template(
            Catalog([Movie(number=1, picture="1.html")]),
            tmp_path / "site" / "index.html",
            full_template=full,
            individual_template=individual,
            individual_dir=tmp_path / "site" / "pictures",
            copy_pictures=True,
            catalog_path=tmp_path / "catalog.json",
        )

    assert not (tmp_path / "site").exists()


def test_export_html_template_rejects_case_only_picture_collision(tmp_path: Path):
    first = tmp_path / "one" / "cover.jpg"
    second = tmp_path / "two" / "COVER.JPG"
    first.parent.mkdir()
    second.parent.mkdir()
    first.write_bytes(b"first")
    second.write_bytes(b"second")
    template = tmp_path / "template.html"
    template.write_text("x", encoding="utf-8")

    with pytest.raises(ValueError, match="picture filename collision"):
        export_html_template(
            Catalog(
                [
                    Movie(number=1, picture="one/cover.jpg"),
                    Movie(number=2, picture="two/COVER.JPG"),
                ]
            ),
            tmp_path / "site" / "index.html",
            full_template=template,
            copy_pictures=True,
            catalog_path=tmp_path / "catalog.json",
        )


def test_cli_export_html_template_writes_full_page(tmp_path: Path, capsys):
    catalog_path = tmp_path / "catalog.json"
    assert main(["-c", str(catalog_path), "add", "Alien", "--year", "1979"]) == 0
    template = tmp_path / "full.html"
    template.write_text(
        "$$ITEM_BEGIN$$ITEM_FORMATTEDTITLE ($$ITEM_YEAR)$$ITEM_END", encoding="utf-8"
    )
    destination = tmp_path / "out" / "index.html"

    assert (
        main(
            [
                "-c",
                str(catalog_path),
                "export-html-template",
                str(destination),
                "--full-template",
                str(template),
            ]
        )
        == 0
    )
    assert "Wrote 1 file(s)" in capsys.readouterr().out
    assert destination.read_text(encoding="utf-8") == "Alien (1979)"
    assert load(catalog_path).get(1).title == "Alien"


def test_print_layout_custom_fields_and_restricted_preview(tmp_path):
    import pytest

    from amc.storage import load
    from amc.template_editor import layout_html, write_html

    catalog = load(Path(__file__).parents[1] / "fixtures/amc-4.2.3-expanded/expanded.amc")
    tag = catalog.metadata["native"]["custom_fields"][0]["tag"]
    source = f'<h2 onclick="bad()">$$ITEM_CF_{tag}</h2><script>bad()</script><img src="bad">'
    page = layout_html(source, catalog, catalog.get(1), landscape=True, margin=10)
    assert "Café" in page and "bad" not in page and "A4 landscape" in page
    assert "$$" not in layout_html("$$ITEM_YEAR", Catalog(), Movie())
    with pytest.raises(ValueError):
        write_html(tmp_path / "live.html", "x", tmp_path / "live.html")


def test_print_all_layout_escapes_contents_and_breaks_pages():
    from amc.template_editor import layout_html

    catalog = Catalog([Movie(number=1, title="First"), Movie(number=2, title="<unsafe>")])
    page = layout_html(
        "<h2>$$ITEM_FORMATTEDTITLE</h2>", catalog, catalog.get(1), whole_catalog=True
    )
    assert page.count("break-before:page") == 1
    assert "<h2>First</h2>" in page and "&lt;unsafe&gt;" in page


def test_print_catalog_rows_extra_filters_and_embedded_art():
    import io

    from PIL import Image

    from amc.template_editor import layout_html

    pic = io.BytesIO()
    Image.new("RGB", (5, 5)).save(pic, "PNG")
    first = Movie(
        number=1,
        title="First",
        rating=7,
        extras={
            "native_picture_base64": base64.b64encode(pic.getvalue()).decode(),
            "native_supplementary_records": [
                {"title": "Skip", "checked": False, "category": "Bonus"},
                {"title": "Other", "checked": True, "category": "Bonus"},
                {"title": "<Clip> $$ITEM_TITLE", "checked": True, "category": "Bonus; Music"},
            ],
        },
    )
    second = Movie(
        number=2,
        title="Second",
        extras={
            "xml_movie_sections": [
                '<Extras><Extra ETitle="Café" ECategory="Bonus" EChecked="True"/></Extras>'
            ]
        },
    )
    catalog = Catalog([first, second])
    block = (
        "$$ITEM_EXTRA_BEGIN(Bonus,true,2,2)$$ITEM_EXTRA_RECNR $$ITEM_EXTRA_TITLE$$ITEM_EXTRA_END"
    )
    page = layout_html(
        "<h2>$$TOTALMOVIES</h2>$$ITEM_BEGIN<p>$$ITEM_RECNR $$ITEM_FORMATTEDTITLE $$ITEM_PICTURE $$ITEM_APPR10</p>"
        + block
        + "$$ITEM_END",
        catalog,
        first,
        whole_catalog=True,
    )
    assert "<h2>2</h2>" in page and "2 Second" in page
    assert "2 &lt;Clip&gt; &#36;&#36;ITEM_TITLE" in page
    assert "Other" not in page and "Skip" not in page
    assert "data:image/jpeg;base64," in page and "★★★★★★★☆☆☆" in page
    assert render_individual_template(second, catalog, block.replace("2,2", "1,1")) == "1 Café"
    with pytest.raises(ValueError):
        layout_html("$$ITEM_BEGIN", catalog, first)


def test_portable_report_shared_images_and_unnamed_posters(tmp_path):
    from amc.html_template import layout_fragment

    image = tmp_path / "shared.png"
    image.write_bytes(b"shared")
    movies = [Movie(number=i, title=str(i), picture=image.name) for i in (1, 2)]
    for i, payload in enumerate([b"\xff\xd8\xff", b"GIF89a", b"other"], 3):
        movies.append(
            Movie(
                number=i,
                title=str(i),
                extras={"native_picture_base64": base64.b64encode(payload).decode()},
            )
        )
    catalog = Catalog(movies)
    template = tmp_path / "template.html"
    template.write_text("$$ITEM_BEGIN$$ITEM_PICTURE$$ITEM_END")
    target = tmp_path / "index.html"
    with pytest.raises(ValueError, match="catalog_path"):
        export_html_template(catalog, target, full_template=template, copy_pictures=True)
    export_html_template(
        catalog,
        target,
        full_template=template,
        copy_pictures=True,
        catalog_path=tmp_path / "movies.json",
    )
    assert {p.name for p in (tmp_path / "pictures").iterdir()} == {
        "shared.png",
        "movie-3.jpg",
        "movie-4.gif",
        "movie-5.img",
    }
    assert target.read_text().count("shared.png") == 2
    assert (
        layout_fragment("$$ITEM_NBEXTRAS/$$TOTALMOVIES/$$ITEM_CF_NONE", catalog, movies[0])
        == "0/5/"
    )
    with pytest.raises(ValueError, match="collision"):
        export_html_template(
            catalog, tmp_path / "1.html", full_template=template, individual_template=template
        )


@pytest.mark.parametrize("target", ["individual", "full", "print"])
def test_every_insertable_tag_is_filled(target):
    movie = Movie(number=1, title="Alien", color_tag=1, picture="alien.jpg", rating=8.0)
    movie.extras["native_supplementary_records"] = [{"title": "Trailer"}]
    catalog = Catalog([movie])
    markers = {"$$ITEM_BEGIN", "$$ITEM_END", "$$ITEM_EXTRA_BEGIN", "$$ITEM_EXTRA_END"}
    for tag in template_tags():
        if tag in markers:
            continue
        body = f"$$ITEM_EXTRA_BEGIN{tag}$$ITEM_EXTRA_END" if "$$ITEM_EXTRA_" in tag else tag
        if target == "individual":
            page = render_individual_template(movie, catalog, body)
        elif target == "full":
            page = render_full_template(catalog, f"$$ITEM_BEGIN{body}$$ITEM_END")
        else:
            page = layout_fragment(body, catalog, movie)
        assert "$$" not in page, tag


def test_tags_that_begin_with_another_tag_keep_their_own_value():
    movie = Movie(number=1, title="Alien", color_tag=1, picture="C:\\art\\alien.jpg")
    page = render_individual_template(
        movie, Catalog([movie]), "$$ITEM_PICTURESTATUS|$$LABEL_PICTURESTATUS|$$ITEM_COLORHTML"
    )
    assert page == "5 - External picture with absolute link|Picture status|#ed1c24"


def test_owner_tags_use_properties_of_native_catalogs():
    catalog = Catalog(metadata={"native": {"owner": "Ripley", "mail": "r@example.test"}})
    assert render_full_template(catalog, "$$OWNER_NAME $$OWNER_MAIL") == "Ripley r@example.test"


def test_extra_pictures_are_copied_and_named(tmp_path):
    def image(color: str) -> bytes:
        output = io.BytesIO()
        Image.new("RGB", (4, 4), color).save(output, format="PNG")
        return output.getvalue()

    for folder, color in (("a", "red"), ("b", "blue")):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "cover.png").write_bytes(image(color))
    stored = base64.b64encode(image("green")).decode()
    records = [
        {"title": "A", "picture_path": "a\\cover.png"},
        {"title": "B", "picture_path": "b\\cover.png"},
        {"title": "C", "picture_path": ".png", "picture_base64": stored},
        {"title": "D"},
    ]
    catalog = Catalog([Movie(7, title="One", extras={"native_supplementary_records": records})])
    template = tmp_path / "t.html"
    template.write_text(
        "$$ITEM_BEGIN$$ITEM_EXTRA_BEGIN$$ITEM_EXTRA_PICFILENAME|$$ITEM_EXTRA_PICTURE|"
        "$$ITEM_EXTRA_PICSTATUS\n$$ITEM_EXTRA_END$$ITEM_END"
    )
    out = tmp_path / "site" / "index.html"
    options = {"full_template": template, "catalog_path": tmp_path / "m.json"}
    export_html_template(catalog, out, copy_pictures=True, extra_pictures=True, **options)
    lines = out.read_text().splitlines()
    assert lines[0] == (
        'pictures/cover.png|<img src="pictures/cover.png" alt="pic_extra_7_1" />|'
        "4 - External picture with relative link"
    )
    assert lines[1].startswith("pictures/movie-7-extra-2-cover.png|")
    assert lines[2].startswith("pictures/movie-7-extra-3.png|") and "1 - Picture stored" in lines[2]
    assert lines[3] == "||6 - No picture"
    names = {path.name for path in (out.parent / "pictures").iterdir()}
    assert names == {"cover.png", "movie-7-extra-2-cover.png", "movie-7-extra-3.png"}
    with pytest.raises(ValueError):
        export_html_template(catalog, out, extra_pictures=True, **options)


def test_extra_picture_names_are_escaped():
    records = [{"title": "A", "picture_path": '"><script>$$ITEM_TITLE.png'}]
    movie = Movie(1, title="One", extras={"native_supplementary_records": records})
    body = "$$ITEM_EXTRA_BEGIN$$ITEM_EXTRA_PICTURE$$ITEM_EXTRA_PICFILENAME$$ITEM_EXTRA_END"
    page = render_individual_template(movie, Catalog([movie]), body)
    assert "<script>" not in page and "$$" not in page


def _picture(size: tuple[int, int], kind: str = "PNG", **options) -> bytes:
    output = io.BytesIO()
    Image.new("RGB", size, "red").save(output, format=kind, **options)
    return output.getvalue()


def _size(path: Path) -> tuple[int, int]:
    with Image.open(path) as image:
        return image.size


def _picture_catalog(folder: Path) -> tuple[Catalog, Path, dict[Path, bytes]]:
    """Return a catalog with a linked, a stored, an animated and a damaged picture."""
    art = folder / "art"
    art.mkdir(parents=True)
    frames = [Image.new("RGB", (60, 60), color) for color in ("red", "blue")]
    (art / "big.png").write_bytes(_picture((200, 100)))
    (art / "small.jpg").write_bytes(_picture((20, 10), "JPEG"))
    frames[0].save(art / "moving.gif", save_all=True, append_images=frames[1:])
    (art / "bad.jpg").write_bytes(b"not a picture")
    stored = base64.b64encode(_picture((100, 200), "JPEG")).decode()
    records = [{"title": "Still", "picture_path": ".jpg", "picture_base64": stored}]
    catalog = Catalog(
        [
            Movie(1, title="Big", picture="art/big.png"),
            Movie(2, title="Small", picture="art/small.jpg"),
            Movie(3, title="Moving", picture="art/moving.gif"),
            Movie(4, title="Bad", picture="art/bad.jpg"),
            Movie(5, title="Extra", extras={"native_supplementary_records": records}),
        ]
    )
    template = folder / "t.html"
    template.write_text(
        "$$ITEM_BEGIN$$ITEM_PICTURE$$ITEM_EXTRA_BEGIN$$ITEM_EXTRA_PICTURE$$ITEM_EXTRA_END$$ITEM_END"
    )
    return catalog, template, {path: path.read_bytes() for path in art.iterdir()}


def test_copied_pictures_can_be_smaller_and_the_originals_stay(tmp_path):
    catalog, template, originals = _picture_catalog(tmp_path)
    out = tmp_path / "site" / "index.html"
    problems: list[str] = []
    export_html_template(
        catalog,
        out,
        full_template=template,
        catalog_path=tmp_path / "m.json",
        copy_pictures=True,
        extra_pictures=True,
        max_width=50,
        unresized=problems,
    )
    copies = out.parent / "pictures"
    assert _size(copies / "big.png") == (50, 25)
    assert _size(copies / "movie-5-extra-1.jpg") == (50, 100)
    # A picture that fits, moves or cannot be read is copied as it is.
    for name in ("small.jpg", "moving.gif", "bad.jpg"):
        assert (copies / name).read_bytes() == originals[tmp_path / "art" / name]
    assert [text.split(":")[0] for text in problems] == ["movie-3", "movie-4"]
    assert 'src="pictures/big.png"' in out.read_text()
    assert {path: path.read_bytes() for path in originals} == originals


def test_html_export_never_replaces_the_catalogs_own_pictures(tmp_path):
    catalog, template, originals = _picture_catalog(tmp_path)
    options = {
        "full_template": template,
        "catalog_path": tmp_path / "m.json",
        "copy_pictures": True,
        "picture_directory": "art",
    }
    out = tmp_path / "index.html"
    with pytest.raises(ValueError, match="own picture big.png"):
        export_html_template(catalog, out, max_height=20, **options)
    # A copy of another movie is refused too, also when its owner is not exported.
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / "big.png").write_bytes(_picture((9, 9)))
    other = Movie(9, title="Other", picture="other/big.png")
    with pytest.raises(ValueError, match="own picture"):
        export_html_template(Catalog([other]), out, all_movies=[*catalog, other], **options)
    assert not out.exists()
    # The same files at their own size are not a change.
    export_html_template(catalog, out, **options)
    assert {path: path.read_bytes() for path in originals} == originals
    # A second export may replace the copies of the first.
    options["picture_directory"] = "copies"
    for width in (40, 30):
        export_html_template(catalog, out, max_width=width, all_movies=catalog, **options)
        assert _size(tmp_path / "copies" / "big.png")[0] == width


@pytest.mark.parametrize(
    "options",
    [
        {"copy_pictures": True, "max_width": 0},
        {"copy_pictures": True, "max_height": 20_001},
        {"max_width": 100},
    ],
)
def test_html_export_checks_picture_sizes(tmp_path, options):
    catalog, template, _originals = _picture_catalog(tmp_path)
    out = tmp_path / "site" / "index.html"
    with pytest.raises(ValueError):
        export_html_template(
            catalog, out, full_template=template, catalog_path=tmp_path / "m.json", **options
        )
    assert not out.parent.exists()


def test_cli_resizes_copied_pictures(tmp_path, capsys):
    catalog, template, originals = _picture_catalog(tmp_path)
    path = tmp_path / "m.json"
    save(catalog, path)
    command = ["-c", str(path), "export-html-template", str(tmp_path / "site" / "index.html")]
    command += ["--full-template", str(template), "--max-height", "40"]
    assert main(command) != 0
    assert "when they are copied" in capsys.readouterr().err
    assert main([*command, "--copy-pictures"]) == 0
    assert "Animated pictures are not resized" in capsys.readouterr().err
    assert _size(tmp_path / "site" / "pictures" / "big.png") == (80, 40)
    assert {path: path.read_bytes() for path in originals} == originals


def test_template_that_is_not_utf8_gives_a_readable_error(tmp_path):
    template = tmp_path / "t.html"
    template.write_bytes("Café".encode("cp1252"))
    with pytest.raises(ValueError, match="not UTF-8"):
        export_html_template(Catalog(), tmp_path / "out.html", full_template=template)


def test_print_layout_shows_stored_extra_pictures_only(tmp_path):
    from amc.template_editor import layout_html

    stored = base64.b64encode(_picture((900, 900))).decode()
    records = [
        {"title": "Stored", "picture_path": ".png", "picture_base64": stored},
        {"title": "Linked", "picture_path": '"><script>.png'},
        {"title": "Bad", "picture_path": ".png", "picture_base64": "eA=="},
    ]
    movie = Movie(1, title="One", extras={"native_supplementary_records": records})
    source = "$$ITEM_EXTRA_BEGIN<p>$$ITEM_EXTRA_TITLE$$ITEM_EXTRA_PICTURE</p>$$ITEM_EXTRA_END"
    page = layout_html(source, Catalog([movie]), movie)
    assert page.count("<img ") == 1 and "<script>" not in page
    data = re.search(r'<p>Stored<img alt="Extra" src="data:image/jpeg;base64,([^"]+)">', page)
    with Image.open(io.BytesIO(base64.b64decode(data[1]))) as image:
        assert max(image.size) <= 320
    assert "<p>Linked</p><p>Bad</p>" in page
    assert layout_html(source.replace("PICTURE", "PICTURE_NP"), Catalog([movie]), movie) == page


def test_native_custom_tags_match_the_print_preview_and_preserve_the_source(tmp_path):
    from amc.template_editor import layout_html

    path = Path(__file__).parents[1] / "fixtures/amc-4.2.3-expanded/expanded.amc"
    catalog = load(path)
    source = b"\xef\xbb\xbf$$ITEM_BEGIN<p>$$LABEL_CF_ReviewChoice: $$ITEM_CF_ReviewChoice</p>$$ITEM_END\r\n"
    template = tmp_path / "old.htm"
    template.write_bytes(source)
    output = tmp_path / "out.html"
    export_html_template(catalog, output, full_template=template)
    expected = "<p>Review choice: Café</p>"
    assert expected in output.read_text(encoding="utf-8")
    assert expected in layout_html(source.decode("utf-8-sig"), catalog, catalog.get(1))
    assert template.read_bytes() == source


def test_overlapping_custom_tags_and_literal_tokens_in_movie_values():
    movie = Movie(
        number=1,
        title="Literal $$ITEM_YEAR",
        year=1999,
        extras={"cut": "$$ITEM_CF_cut_name", "cut_name": "A", "cut-name.v2": "B"},
    )
    template = (
        "$$ITEM_FORMATTEDTITLE|$$ITEM_CF_cut|$$ITEM_CF_cut_name|$$ITEM_CF_cut-name.v2.|"
        "$$LABEL_CF_cut|$$LABEL_CF_cut_name"
    )
    assert render_individual_template(movie, Catalog([movie]), template) == (
        "Literal $$ITEM_YEAR|$$ITEM_CF_cut_name|A|B.|Cut|Cut Name"
    )


def test_print_preview_scopes_long_titles_missing_art_and_page_breaks():
    from amc.template_editor import layout_html

    title = "É" * 250 + "<fin>"
    first = Movie(number=23, title=title, picture="missing.jpg")
    second = Movie(number=87, title="Other")
    catalog = Catalog([first, second])
    source = "<h2>$$ITEM_NUMBER</h2><pre>$$ITEM_FORMATTEDTITLE</pre>$$ITEM_PICTURE"
    single = layout_html(source, catalog, first, paper="A5", landscape=True, margin=10)
    assert "size:A5 landscape;margin:10mm" in single and "overflow-wrap:anywhere" in single
    assert "white-space:pre-wrap" in single and "É" * 250 + "&lt;fin&gt;" in single
    assert "<img" not in single and "missing.jpg" not in single
    assert "<h2>23</h2>" in single and "Other" not in single and "break-before:page" not in single
    both = layout_html(source, catalog, first, whole_catalog=True)
    assert both.index("<h2>23</h2>") < both.index("break-before:page") < both.index("<h2>87</h2>")
    assert first.title == title and first.picture == "missing.jpg"
