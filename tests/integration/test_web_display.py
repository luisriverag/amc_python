"""Display choices, Extras thumbnails, several fields at once and saved templates on the web."""

import base64
import re

import pytest
from test_access_table import READER, png, sign_in, web_server

from amc.application import CatalogService
from amc.catalog import Catalog
from amc.entry_file import EntryFile
from amc.model import Movie
from amc.preferences import GuiPreferences, load_preferences, save_preferences
from amc.storage import load, save
from amc.supplementary import paste_extras, supplementary_rows
from amc.web_display import (
    WEB_EXTRAS,
    WebDisplay,
    display_from,
    extras_view_from,
    stored_display,
    use_display,
)
from amc.web_templates import COUNT_LIMIT, TemplateStore, revision
from amc.web_tools import read_preferences

PICTURE = base64.b64encode(png()).decode()
CLIPS = [
    {"title": "Beta", "category": "Clip, Trailer", "picture_base64": PICTURE, "tag": "2"},
    {"title": "<i>Alpha</i>", "category": "Clip", "tag": "10", "description": "First"},
    {"title": "Gamma", "checked": True},
]


def _path(tmp_path, records=CLIPS):
    movie = paste_extras(Movie(1, title="Rain", color_tag=1, rating=7.8), records, xml=False)
    movies = [movie, Movie(2, title="Sun", color_tag=40), Movie(4, title="Wind")]
    save(Catalog(movies), tmp_path / "movies.json")
    return tmp_path / "movies.json"


def _cookies(headers):
    return "; ".join(item.split(";")[0] for item in headers.get_all("Set-Cookie") or ())


def _field(page, name):
    return re.search(f"name='{name}' value='([^']*)'", page).group(1)


# Choices of a browser


def test_choices_are_checked_and_only_changes_are_stored():
    assert display_from({}) == WebDisplay() and extras_view_from({}) == WEB_EXTRAS
    assert stored_display({}) == {}
    form = {"show_shown": "1", "show_whole": "1", "show_size": "large", "extras_shown": "1"}
    form |= {"extras_order": "title", "extras_descending": "1", "extras_size": "200"}
    stored = stored_display(form)
    assert stored["show_colors"] == "0" and stored["show_whole"] == "1"
    assert display_from(stored) == display_from(form)
    assert extras_view_from(stored) == extras_view_from(form)
    assert extras_view_from(stored).shown_order == (("title", True),)
    for name, value in (
        ("show_colors", "yes"),
        ("show_tag_checks", "2"),
        ("show_limit", "-2"),
        ("show_limit", "1000"),
        ("show_limit", "9" * 5000),
        ("show_size", "huge"),
        ("show_back", "url(x)"),
        ("extras_size", "9"),
        ("extras_size", "9" * 5000),
        ("extras_size", "²"),
        ("extras_group", "number"),
        ("extras_order", "x"),
        ("extras_separator", "<"),
        ("extras_thumbnails", "2"),
    ):
        with pytest.raises(ValueError):
            stored_display({name: value})
        assert read_preferences(f"amc_preferences={name}={value}") == {}
    use_display({"show_size": "bad"})  # Damaged choices give the standard ones.


def test_old_preferences_still_load():
    old = "amc_preferences=layout%3DTable".replace("%3D", "=")
    assert read_preferences(old + "&size=50&sort=title")["size"] == "50"


def test_row_colors_and_sizes_follow_the_browser(tmp_path):
    with web_server(_path(tmp_path)) as (_state, request):
        page = request("/")[2].decode()
        assert "<tr class='tag-1'>" in page and "(Red)" in page
        assert "tag-40'" not in page and "(40)" in page
        assert "<article class='card tag-1'>" in request("/?layout=Posters")[2].decode()
        choices = "&show_stripes=1&show_compact=1&show_size=large&show_back=%23000000"
        status, headers, _ = request(f"/preferences?save=1&show_shown=1{choices}")
        assert status == 303
        cookie = _cookies(headers)
        page = request("/", cookie=cookie)[2].decode()
        assert "<body class='stripes compact no-names posters-large back-000000'>" in page
        assert "class='tag-1'" not in page and "(Red)" not in page
        assert "<body>" in request("/")[2].decode()  # Other visitors see no change.
        assert request("/preferences?save=1&show_size=huge", cookie=cookie)[0] == 422
        form = request("/preferences", cookie=cookie)[2].decode()
        assert "name='show_stripes' value='1' checked" in form
        assert "name='show_colors' value='1'>" in form


def test_ratings_and_free_numbers_follow_the_browser(tmp_path):
    path = _path(tmp_path)
    with web_server(path) as (_state, request):
        assert "<dd>7.8</dd>" in request("/movie/1")[2].decode()
        assert "<dt>Color tag</dt><dd>Red</dd>" in request("/movie/1")[2].decode()
        headers = request("/preferences?save=1&show_whole=1&show_free=1")[1]
        editor = f"{sign_in(request)}; {_cookies(headers)}"
        assert "<dd>7</dd>" in request("/movie/1", cookie=editor)[2].decode()
        page = request("/edit/new", cookie=editor)[2].decode()
        form = {"csrf": _field(page, "csrf"), "title": "Snow"}
        status, headers, _ = request("/edit/new", form=form, cookie=editor)
        assert status == 303 and headers["Location"] == "/edit/3"
        form = {"csrf": _field(page, "csrf"), "title": "Fog"}
        plain = editor.split(";")[0]
        assert request("/edit/new", form=form, cookie=plain)[1]["Location"] == "/edit/5"


# Extras


def test_extras_show_as_thumbnails_with_groups(tmp_path):
    with web_server(_path(tmp_path)) as (_state, request):
        editor = sign_in(request)
        page = request("/edit/1/extras?show=thumbs&group=category", cookie=editor)[2].decode()
        assert page.count("<article class='extra-tile'>") == 3
        assert "<img src='/poster/1/extra/1' alt='Picture for Beta' loading='lazy'>" in page
        assert "&lt;i&gt;Alpha&lt;/i&gt;" in page and "<i>Alpha" not in page
        assert page.count("name='extra-0'") == 1
        assert "<h3>No value (1)</h3>" in page
        # The two groups of an Extra with two categories hold it once in the form.
        choices = "&extras_shown=1&extras_group_multi=1&extras_group=category&extras_thumbnails=1"
        headers = request(f"/preferences?save=1{choices}")[1]
        cookie = f"{editor}; {_cookies(headers)}"
        page = request("/edit/1/extras", cookie=cookie)[2].decode()
        assert page.count("<article class='extra-tile'>") == 4
        assert page.count("name='extra-0'") == 1
        assert "<summary><h3>Trailer</h3></summary>" in page
        assert "<details class='extra-group'><summary>" in page  # Closed at first.
        page = request("/movie/1", cookie=_cookies(headers))[2].decode()
        assert page.count("<article class='extra-tile'>") == 4
        # The shared stylesheet also names the editor's form.
        assert "id='extras-selection'" not in page and "form='extras-selection'" not in page
        page = request("/edit/1/extras?group=&show=list", cookie=cookie)[2].decode()
        assert "<article class='extra-tile'>" not in page


def test_the_order_on_the_screen_leaves_the_catalog_alone(tmp_path):
    path = _path(tmp_path)
    before = path.read_bytes()
    with web_server(path) as (_state, request):
        headers = request("/preferences?save=1&extras_order=title&extras_descending=1")[1]
        page = request("/movie/1", cookie=_cookies(headers))[2].decode()
        page = page.split("<h2>Extras</h2>")[1]
        assert page.index("Gamma") < page.index("Beta") < page.index("Alpha")
    assert path.read_bytes() == before


def test_readers_see_thumbnails_without_private_paths(tmp_path):
    records = [{"title": "Still", "picture_path": "C:\\hidden-folder\\still.png"}]
    with web_server(_path(tmp_path, records), private=True) as (_state, request):
        reader = sign_in(request, READER)
        headers = request("/preferences?save=1&extras_thumbnails=1&extras_info=1", cookie=reader)[1]
        page = request("/movie/1", cookie=f"{reader}; {_cookies(headers)}")[2].decode()
        assert "Still" in page and "hidden-folder" not in page
        assert request("/edit/1/extras?show=thumbs", cookie=reader)[0] in (303, 403)


def test_several_fields_of_several_extras_change_at_once(tmp_path):
    path = _path(tmp_path)
    with web_server(path) as (_state, request):
        editor = sign_in(request)
        page = request("/edit/1/extras", cookie=editor)[2].decode()
        form = {
            "csrf": _field(page, "csrf"),
            "revision": _field(page, "revision"),
            "action": "change",
            "extra-0": "1",
            "extra-2": "1",
            "new_category": "Scene",
            "new_comments": "Two\nlines",
            "new_tag": "not ticked",
            "change_category": "1",
            "change_comments": "1",
            "change_description": "1",
            "new_description": "",
        }

        def send(**changes):
            return request("/edit/1/extras", form={**form, **changes}, cookie=editor)

        assert send(revision="0" * 64)[0] == 422
        nothing = {key: value for key, value in form.items() if not key.startswith("change_")}
        status, _, body = request("/edit/1/extras", form=nothing, cookie=editor)
        assert status == 422 and b"Tick at least one field" in body
        assert request("/edit/1/extras", form=form)[0] in (303, 403)
        status, headers, _ = send(show="thumbs", group="tag")
        assert status == 303 and headers["Location"] == "/edit/1/extras?group=tag&show=thumbs"
        rows = supplementary_rows(load(path).get(1))
        assert [row.category for row in rows] == ["Scene", "Clip", "Scene"]
        assert [row.comments for row in rows] == ["Two\nlines", "", "Two\nlines"]
        assert [row.tag for row in rows] == ["2", "10", ""]
        assert send()[0] == 422  # The movie changed since the form was opened.
        request("/manage/undo", form={"csrf": form["csrf"]}, cookie=editor)
        rows = supplementary_rows(load(path).get(1))
        assert [row.category for row in rows] == ["Clip, Trailer", "Clip", ""]


# Templates


def _send(request, cookie, csrf, **values):
    form = {"csrf": csrf, "number": "1", "template": "<h2>$$ITEM_YEAR</h2>", **values}
    status, _, page = request("/manage/template", form=form, cookie=cookie)
    return status, page.decode()


@pytest.mark.parametrize("kept", [True, False])
def test_templates_are_saved_for_editors(tmp_path, kept):
    path, file = _path(tmp_path), tmp_path / "lists.json"
    with web_server(path, lists=file if kept else None) as (state, request):
        editor = sign_in(request)
        page = request("/manage/template", cookie=editor)[2].decode()
        assert "data-insert='$$ITEM_CF_" not in page and "data-insert='$$ITEM_YEAR'" in page
        assert "No saved templates." in page
        csrf = _field(page, "csrf")
        status, page = _send(request, editor, csrf, action="save", name="My <card>")
        assert status == 200 and "Template saved." in page
        page = request("/manage/template?template=My+%3Ccard%3E", cookie=editor)[2].decode()
        assert "&lt;h2&gt;$$ITEM_YEAR&lt;/h2&gt;" in page and "My <card>" not in page
        seen = _field(page, "revision")
        assert seen == revision("<h2>$$ITEM_YEAR</h2>")
        # Another text needs the form of the saved one.
        values = {"action": "save", "name": "My <card>", "template": "<p>Other</p>"}
        status, page = _send(request, editor, csrf, **values)
        assert status == 422 and "&lt;p&gt;Other&lt;/p&gt;" in page
        assert _send(request, editor, csrf, **values, revision=seen)[0] == 200
        assert _send(request, editor, csrf, action="save", name="")[0] == 422
        assert _send(request, editor, csrf, action="delete", name="none")[0] == 422
        other = sign_in(request)
        page = request("/manage/template", cookie=other)[2].decode()
        assert ("My &lt;card&gt;" in page) is kept
        status, page = _send(
            request,
            editor,
            csrf,
            action="delete",
            name="My <card>",
            revision=revision("<p>Other</p>"),
        )
        assert status == 200 and "Template deleted." in page
        assert state.templates.all(editor) == {}


def test_a_mistake_in_a_template_keeps_the_text(tmp_path):
    with web_server(_path(tmp_path)) as (_state, request):
        editor = sign_in(request)
        csrf = _field(request("/manage/template", cookie=editor)[2].decode(), "csrf")
        status, page = _send(request, editor, csrf, template="<b>Half", number="4")
        assert status == 422 and "&lt;b&gt;Half" in page and "value='4'" in page
        assert _send(request, editor, csrf, action="other")[0] == 422


def test_saved_templates_survive_desktop_preferences_and_damage(tmp_path):
    file = tmp_path / "preferences.json"
    store = TemplateStore(EntryFile(file))
    store.change("s", "Card", "<p>x</p>")
    save_preferences(GuiPreferences(), file)
    assert store.all("s") == {"Card": "<p>x</p>"}
    assert load_preferences(file) == GuiPreferences()
    file.write_text('{"web_templates": {"a": 1, "": "x", "b": "y"}}', encoding="utf-8")
    assert store.all("s") == {"b": "y"}
    file.write_text("{", encoding="utf-8")
    assert store.all("s") == {}
    session = TemplateStore(EntryFile())
    for number in range(COUNT_LIMIT):
        session.change("s", f"t{number}", "x")
    with pytest.raises(ValueError, match="Delete one"):
        session.change("s", "more", "x")
    assert session.all("other") == {}


def test_the_service_has_no_display_choice_in_the_catalog(tmp_path):
    service = CatalogService(_path(tmp_path))
    assert not any("display" in key for key in service.catalog.metadata)


def test_zero_removes_grid_limit_for_this_browser_only(tmp_path):
    path = tmp_path / "long.json"
    title = "Full title " * 22 + "last"
    save(Catalog([Movie(1, title="Long", original_title=title, comments="<b>" + "X" * 250)]), path)
    before = path.read_bytes()
    with web_server(path) as (_state, request):
        query = "/?columns=title,original_title,comments"
        for limit in (0, 4):
            cookie = _cookies(request(f"/preferences?save=1&show_limit={limit}")[1])
            page = request(query, cookie=cookie)[2].decode()
            assert title in page
            assert ("&lt;b&gt;" + "X" * 250 if limit == 0 else "&lt;b&gt;…") in page
        assert b"X" * 250 not in request(query)[2]
    assert path.read_bytes() == before
