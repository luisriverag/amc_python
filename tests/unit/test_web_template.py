"""The web template preview shows lists and pictures, and never passes markup through."""

import base64
import random
import re
from html.parser import HTMLParser

import pytest

from amc.catalog import Catalog
from amc.model import Movie
from amc.web_template import MOVIE_LIMIT, PICTURE_LIMIT, preview_template

HOSTILE = "\"'><script>alert(1)</script><img src=x onerror='y'>$$ITEM_PICTURE</div>$$ITEM_END"
TAGS = "h2 h3 h4 p strong em b i ul ol li dl dt dd article section div span table thead tbody tr th td".split()


class Checked(HTMLParser):
    """Fail on any tag, attribute or nesting that the preview must not emit."""

    def __init__(self, page):
        super().__init__()
        self.stack, self.images = [], []
        self.feed(page)
        self.close()
        assert self.stack == [], page

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            values = dict(attrs)
            assert list(values) == ["src", "alt"], attrs
            assert re.fullmatch(r"/poster/\d+(/extra/\d+)?", values["src"]), attrs
            self.images.append(values["src"])
        elif tag != "br":
            assert tag in TAGS, tag
            # Only the stars of a rating have an attribute.
            assert not attrs or (tag == "span" and re.fullmatch(r"\d+/\d+", attrs[0][1])), attrs
            self.stack.append(tag)

    def handle_endtag(self, tag):
        assert self.stack and self.stack.pop() == tag

    def handle_comment(self, data):
        raise AssertionError(data)

    handle_decl = handle_pi = unknown_decl = handle_comment


def _hostile(number, extras=2):
    records = [
        {"title": HOSTILE, "picture_path": HOSTILE, "category": HOSTILE, "url": "javascript:x"}
        for _ in range(extras)
    ]
    return Movie(
        number,
        title=HOSTILE,
        director=HOSTILE,
        description=HOSTILE,
        picture=HOSTILE,
        url="javascript:alert(1)",
        rating=7,
        extras={"native_supplementary_records": records},
    )


def test_movie_list_repeats_and_starts_at_the_chosen_movie():
    catalog = Catalog([Movie(n, title=f"Film {n}") for n in range(1, 40)])
    source = "<h2>$$TOTALMOVIES</h2><ul>$$ITEM_BEGIN<li>$$ITEM_RECNR:$$ITEM_FORMATTEDTITLE</li>$$ITEM_END</ul><p>End</p>"
    page = preview_template(catalog, catalog.get(3), source)
    Checked(page)
    assert page.startswith("<h2>39</h2><ul><li>3:Film 3</li><li>4:Film 4</li>")
    assert page.count("<li>") == MOVIE_LIMIT
    assert page.endswith(f"</ul><p>End</p><p>The preview shows {MOVIE_LIMIT} of 39 movies.</p>")
    small = Catalog([Movie(1, title="A"), Movie(2, title="B")])
    assert preview_template(small, small.get(1), "$$ITEM_BEGIN$$ITEM_NUMBER,$$ITEM_END") == "1,2,"


def test_extra_lists_and_pictures_use_only_server_links():
    catalog = Catalog([_hostile(1), _hostile(2)])
    source = (
        "$$ITEM_BEGIN<div>$$ITEM_PICTURE $$ITEM_PICTURE_NP $$ITEM_APPR10"
        "$$ITEM_EXTRA_BEGIN<p>$$ITEM_EXTRA_PICTURE$$ITEM_EXTRA_TITLE $$ITEM_EXTRA_PICFILENAME</p>"
        "$$ITEM_EXTRA_END</div>$$ITEM_END"
    )
    asked = []

    def served(movie, extra):
        asked.append((movie.number, extra))
        return extra != 2

    page = preview_template(catalog, catalog.get(1), source, served=served)
    assert Checked(page).images == [
        *("/poster/1", "/poster/1", "/poster/1/extra/1"),
        *("/poster/2", "/poster/2", "/poster/2/extra/1"),
    ]
    # Each picture is checked once.
    assert sorted(asked) == [(n, e) for n in (1, 2) for e in (0, 1, 2)]
    # Without a server check there are no pictures, and no picture tag from a file name.
    assert Checked(preview_template(catalog, catalog.get(1), source)).images == []


def test_pictures_are_limited():
    catalog = Catalog([_hostile(1, extras=PICTURE_LIMIT + 5)])
    source = "$$ITEM_EXTRA_BEGIN$$ITEM_EXTRA_PICTURE$$ITEM_EXTRA_END"
    page = preview_template(catalog, catalog.get(1), source, served=lambda *_: True)
    assert len(Checked(page).images) == PICTURE_LIMIT and "up to 100 pictures" in page


@pytest.mark.parametrize(
    "source",
    [
        "<p onclick='x'>$$ITEM_BEGIN$$ITEM_END</p>",
        "<script>x</script>",
        "<style>p{}</style>",
        "<a>x</a>",
        "<img src='/poster/1'>",
        "<!-- x -->",
        "<p ",
        # Each list must be balanced by itself, because it can repeat or be empty.
        "<p>$$ITEM_BEGIN</p>$$ITEM_END",
        "$$ITEM_BEGIN<p>$$ITEM_END</p>",
        "<div>$$ITEM_BEGIN</div><div>$$ITEM_END</div>",
        "<p>$$ITEM_EXTRA_BEGIN</p>$$ITEM_EXTRA_END",
        "<p>&#36;$ITEM_EXTRA_BEGIN</p>$$ITEM_EXTRA_END",
        "$$ITEM_BEGIN",
        "$$ITEM_END",
        "$$ITEM_BEGIN$$ITEM_BEGIN$$ITEM_END$$ITEM_END",
        "$$ITEM_BEGIN$$ITEM_END$$ITEM_BEGIN$$ITEM_END",
        "$$ITEM_EXTRA_BEGIN$$ITEM_BEGIN$$ITEM_END$$ITEM_EXTRA_END",
        "$$ITEM_BEGIN$$ITEM_END$$ITEM_EXTRA_BEGIN$$ITEM_EXTRA_END",
        # Brackets cannot hide a tag or another marker.
        "$$ITEM_EXTRA_BEGIN(<b>)</b>$$ITEM_EXTRA_END",
        "<p>$$ITEM_EXTRA_BEGIN($$ITEM_EXTRA_END)</p>$$ITEM_EXTRA_BEGIN$$ITEM_EXTRA_END",
        "$$ITEM_EXTRA_BEGIN(a,b,c)x$$ITEM_EXTRA_END",
        "$$ITEM_EXTRA_BEGIN(,,x,y)x$$ITEM_EXTRA_END",
        "&#36;&#36;" * 65,
    ],
)
def test_unsafe_or_unbalanced_templates_are_refused(source):
    catalog = Catalog([_hostile(1)])
    with pytest.raises(ValueError) as caught:
        preview_template(catalog, catalog.get(1), source, served=lambda *_: True)
    assert "invalid literal" not in str(caught.value)


def test_random_templates_never_emit_attributes_or_scripts():
    pieces = [
        *(f"<{end}{tag}>" for tag in ("p", "b", "ul", "li", "td") for end in ("", "/")),
        *("$$ITEM_BEGIN", "$$ITEM_END", "$$ITEM_EXTRA_BEGIN", "$$ITEM_EXTRA_END"),
        *("$$ITEM_PICTURE", "$$ITEM_EXTRA_PICTURE", "$$ITEM_EXTRA_TITLE", "$$ITEM_DIRECTOR"),
        *("$$ITEM_EXTRA_PICFILENAME", "$$ITEM_URL", "$$ITEM_APPR4", "$$OWNER_NAME", "$$FILENAME"),
        *("(1,", ")", "(,,1,1)", "&lt;script&gt;", "&#36;", "$", "<br>", "' onclick='x", '"'),
        *("<script>", "<img src=x>", "<p id='a'>", "&#60;img src=x onerror=y&#62;"),
    ]
    catalogs = [
        Catalog([_hostile(1, 0), _hostile(2, 3)], metadata={"native": {"owner": HOSTILE}}),
        Catalog([_hostile(1, 1)]),
    ]
    chance = random.Random(11)
    accepted = 0
    for _ in range(6000):
        parts = [chance.choice(pieces) for _ in range(chance.randint(1, 6))]
        # Wrap some of the pieces so that more templates are accepted.
        for before, after in (
            ("$$ITEM_EXTRA_BEGIN", "$$ITEM_EXTRA_END"),
            ("<p>", "</p>"),
            ("$$ITEM_BEGIN", "$$ITEM_END"),
        ):
            if chance.random() < 0.5:
                cut = sorted(chance.randint(0, len(parts)) for _ in range(2))
                parts = [
                    *parts[: cut[0]],
                    before,
                    *parts[cut[0] : cut[1]],
                    after,
                    *parts[cut[1] :],
                ]
        catalog = chance.choice(catalogs)
        try:
            page = preview_template(catalog, catalog.get(1), "".join(parts), served=lambda *_: True)
        except ValueError:
            continue
        accepted += 1
        Checked(page)
    assert accepted > 500


def test_preview_size_is_limited():
    big = Movie(1, title="Big", description="x" * 400_000)
    catalog = Catalog([big])
    with pytest.raises(ValueError, match="too large"):
        preview_template(catalog, big, "$$ITEM_BEGIN" + "$$ITEM_DESCRIPTION" * 30 + "$$ITEM_END")


def test_stored_pictures_are_not_embedded():
    movie = Movie(1, extras={"native_picture_base64": base64.b64encode(b"x").decode()})
    assert preview_template(Catalog([movie]), movie, "a$$ITEM_PICTURE") == "a"
