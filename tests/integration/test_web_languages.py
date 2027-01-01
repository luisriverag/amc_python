"""Every web page in Spanish and French.

The catalogs here have invented values that start with ``Qx``. A text that is the same on the
English page and on the translated page, and that is not such a value, was forgotten.
"""

import json
import re
from collections import Counter
from dataclasses import replace
from html.parser import HTMLParser

import pytest
from test_access_table import ACCOUNT, png, sign_in, web_server

from amc import __version__, updates
from amc.application import CatalogService
from amc.custom_fields import custom_field_definitions, with_custom_values
from amc.expression_help import FUNCTIONS, OPERATORS
from amc.model import Movie
from amc.supplementary import paste_extras
from amc.texts import find, translate_parts
from amc.web_access import ROUTES, find_route

LANGUAGES = ("es", "fr")
SCRIPT = (
    "(***************************************************\n"
    "Ant Movie Catalog importation script\n\n[Infos]\nAuthors=Qxauthor\nTitle=Qxscript\n"
    "Description=Qxabout\nSite=qx.test\nLanguage=Qxish\nVersion=1.0\nRequires=3.5.0\n"
    "Comments=\nLicense=\nGetInfo=1\nRequiresMovies=1\n\n"
    "[Options]\nQxoption=0|0|0=Qxno|1=Qxyes\nQxnumber=3|3|\n\n"
    "[Parameters]\nQxparam=Qxa|Qxa|Qxparameter\n\n"
    "***************************************************)\n"
)
BODY = "program One;\nbegin SetField(fieldComments, 'Qxdone'); end.\n"
# Texts that are the same in every language: names of programs, formats, codes and examples.
SAME = {
    *("AMC Python", "English", "Español", "Français", "GitHub", "HTML", "SQL", "XML", "CSV"),
    *(
        "SVG",
        "PNG",
        "BMP",
        "WMF",
        "JPEG",
        "ID",
        "IMDb",
        "TMDB",
        "UTC",
        "KB",
        "MB",
        "GB",
        "cp",
        "utf",
        "JSON",
    ),
    *("json", "xml", "csv", "html", "sql", "amc", "MySQL", "MariaDB"),
    *("SQLite", "PostgreSQL", "AMC", "AlloCiné", "DuckDuckGo", "FilmAffinity", "Wikipedia"),
    *("Python",),
}
# Search expressions and column lists are the same in every language.
EXAMPLES = {"title:300,year:80", *(item.example for item in (*OPERATORS, *FUNCTIONS))}
VALUE = re.compile(rf"\S*[Qq]x\S*|{re.escape(ACCOUNT)}|{re.escape(__version__)}")


class Texts(HTMLParser):
    """Collect what people see or hear on a page."""

    ATTRIBUTES = ("aria-label", "placeholder", "title", "alt", "label")

    def __init__(self, page):
        super().__init__()
        self.found = []
        self.inside = []
        self.language = ""
        self.feed(page)

    def handle_starttag(self, tag, attributes):
        values = dict(attributes)
        if tag == "html":
            self.language = values.get("lang", "")
        self.found += [values[name] for name in self.ATTRIBUTES if values.get(name)]
        if tag in {"script", "style", "textarea", "code"}:
            self.inside.append(tag)

    def handle_endtag(self, tag):
        if self.inside and self.inside[-1] == tag:
            self.inside.pop()

    def handle_data(self, data):
        if not self.inside:
            self.found += [line.strip() for line in data.splitlines() if line.strip()]


def words_of(text):
    """Return the words of a text that are not invented and not a file name or address."""
    text = re.sub(
        rf"{VALUE.pattern}|\S+\.(?:json|ifs|png|pas|xml|amc|bak|csv|zip|mkv)\b", " ", text
    )
    return [word for word in re.findall(r"[^\W\d_]{2,}", text) if word not in SAME]


def untranslated(english, page, language):
    """Return the texts of *page* that are still English."""
    before = set(Texts(english).found)
    left = []
    for text in Texts(page).found:
        if text not in before or text in EXAMPLES or not words_of(text):
            continue
        # Some words are the same in both languages. The table says so.
        if find(language, re.sub(r" \(\d+\)$", "", text)) is not None:
            continue
        parts = VALUE.split(text)
        if translate_parts(language, parts, [""] * (len(parts) - 1)) is None:
            left.append(text)
    return left


def build(folder, word="Qx{}"):
    """Make a catalog in which each value comes from *word*."""
    folder.mkdir()
    (folder / "inside.png").write_bytes(png())
    service = CatalogService(folder / "movies.json")
    texts = {
        name: word.format(name)
        for name in (
            *("title", "original_title", "translated_title", "director", "producer", "country"),
            *("category", "actors", "description", "comments", "media_label", "media_type"),
            *("source", "languages", "subtitles", "video_format", "audio_format"),
            *("resolution", "borrower"),
        )
    }
    movie = Movie(
        **texts,
        year=1999,
        length=90,
        rating=7.5,
        user_rating=8.0,
        color_tag=2,
        media_count=1,
        date="2020-01-02",
        date_watched="2021-02-03",
        checked=True,
        url="https://qx.test/film",
        file_path="Qxfolder/Qxfilm.mkv",
        video_bitrate=1000,
        audio_bitrate=128,
        framerate=25.0,
        file_size=700,
        picture="inside.png",
        extras={word.format("Director"): word.format("Year"), "Qxzone": "9"},
    )
    records = [
        {
            "title": word.format("extra"),
            "description": word.format("still"),
            "category": word.format("kind"),
            "url": "https://qx.test/extra",
            "picture_path": "inside.png",
            "checked": True,
        },
        {"title": "", "description": "", "picture_path": "/outside/Qx.png"},
    ]
    service.add(paste_extras(movie, records, xml=False))
    service.add(Movie(title=word.format("second"), picture="/outside/Qxcover.png"))
    service.add(Movie(title=word.format("second")))
    for tag, kind in (
        *(("Qxlist", "ftList"), ("Qxboth", "ftVirtual"), ("Qxflag", "ftBoolean")),
        *(("Qxtext", "ftText"), ("Qxwhole", "ftInteger")),
    ):
        service.add_custom_field_definition(
            namespace="native", tag=tag, label=word.format(tag[2:]), field_type=kind
        )
    first, both, *_ = custom_field_definitions(service.catalog.metadata)
    service.edit_custom_field_definition(
        first,
        label=first.label,
        choices=(word.format("red"), word.format("blue")),
        options=replace(first.options, multi_values=True, extension="qxcm"),
    )
    service.edit_custom_field_definition(
        both,
        label=both.label,
        choices=None,
        options=replace(both.options, default_value="[Qxlist]"),
    )
    values = {"Qxlist": word.format("red"), "Qxflag": "True", "Qxtext": word.format("note")}
    service.replace(1, with_custom_values(service.catalog.get(1), service.catalog.metadata, values))
    service.check_in(1)
    service.check_out(1, word.format("borrower"))
    service.back_up_now()
    return service


def field(page, name):
    found = re.search(rf"name='{name}' value='([^']+)'", page)
    assert found, (name, page[-2000:])
    return found[1]


PAGES = (
    *("/?q=qx", "/?q=nothing", "/?layout=Details", "/?layout=Posters", "/?layout=HTML"),
    *("/?group=Director", "/?group=Checked&group_collapsed=1", "/?group=custom:Qxlist"),
    *("/?columns=title,checked,color_tag,custom:Qxlist", "/?expression=nonsense", "/?jump=99"),
    *("/?expression=%5BYear%5D+%3E", "/?navigation=jump&jump=99", "/?size=25&sort2=title"),
    # Wrong expressions. What somebody typed stays as it is.
    *("/?expression=%5BQxone%5D+%3D+1", "/?expression=%5BYear%5D+%3E+Qxname"),
    *("/?expression=%22Qxopen", "/?expression=%28%5BYear%5D+%3E+1", "/?expression=Qxf%281%29"),
    *("/?expression=%5BTitle%5D+matches+%22%28Qx%22", "/?expression=%5BYear%5D+Qx+1"),
    *("/?expression=%5BNothing%5D+%3D+1", "/movie/2", "/movie/1?movie_view=template"),
    *("/statistics?by=year", "/statistics?by=checked", "/statistics?by=custom:Qxlist"),
    *("/statistics?by=nothing", "/statistics?by=date&chart=share", "/loans?borrower=Qxborrower"),
    *("/print?scope=Selected&numbers=77", "/print?sort=nothing", "/preferences?save=1&size=7"),
    *("/edit/1/extras?group=tag&show=thumbs", "/edit/1/extras?show=thumbs&select=checked"),
    *("/preferences?save=1&extras_size=7", "/preferences?save=1&show_back=Qx"),
    *("/edit/1/extras?group=category&select=all", "/edit/1/extras/2", "/edit/2/extras"),
    *("/manage/backup?all=1", "/manage/export?numbers=1", "/reports?numbers=1"),
    *("/manage/scripts?script=One.ifs", "/manage/scripts?script=One.ifs&defaults=1"),
    *(
        "/manage/scripts?script=One.ifs&scope=All&after=1",
        "/manage/scripts/properties?script=One.ifs",
    ),
    *("/manage/scripts/edit?script=One.ifs", "/manage/scripts/versions?script=One.ifs"),
    *("/manage/assign-pictures?numbers=1,2", "/manage/assign-pictures?numbers=1,x"),
    *("/manage/lists?list=category", "/manage/lists?list=extra:category"),
    # Error pages of the server itself.
    *("/nothing", "/movie/99", "/?page=x", "/loan-history?history_page=0", "/manage/nothing"),
)
CSV = b"Film name;Year;Shelf;When\nQxone;1999;Qxshelf;Qxsoon\nQxtwo;x;;\n"


def posts(csrf, state, request, cookie):
    """Yield the forms to send, with a name for each answer. Later forms use earlier answers."""
    page = yield "import a file", "/manage/import", {"mode": "merge"}, {"catalog": ("Qx.csv", CSV)}
    yield "import nothing", "/manage/import", {"mode": "merge"}, {}
    yield "import replace", "/manage/import", {"mode": "replace"}, {"catalog": ("Qx.csv", CSV)}
    yield "import damaged", "/manage/import", {"mode": "merge"}, {"catalog": ("Qx.amc", b"Qx")}
    yield "expired preview", "/manage/apply", {"preview": "Qx"}, {}
    yield "media", "/manage/media", {"folder": ".", "depth": "0"}, {}
    yield "media, wrong folder", "/manage/media", {"folder": "../Qx", "depth": "0"}, {}
    yield (
        "media, no files",
        "/manage/media",
        {"folder": ".", "depth": "0", "extensions": "qx"},
        {},
    )
    template = "<p>$$ITEM_ORIGINALTITLE Qx</p>"
    yield "template", "/manage/template", {"number": "1", "template": template}, {}
    saved = {"number": "1", "name": "Qxkept", "action": "save"}
    yield "save template", "/manage/template", saved | {"template": template}, {}
    yield "same template name", "/manage/template", saved | {"template": "Qx"}, {}
    yield "unnamed template", "/manage/template", saved | {"template": "Qx", "name": ""}, {}
    yield "empty template", "/manage/template", saved | {"template": ""}, {}
    yield "no such template", "/manage/template", saved | {"action": "delete", "name": "Qx"}, {}
    yield "no such action", "/manage/template", saved | {"action": "Qx"}, {}
    page = (yield "saved templates", "/manage/template?template=Qxkept", None, None) or ""
    seen = saved | {"action": "delete", "revision": field(page, "revision")}
    yield "delete template", "/manage/template", seen, {}
    yield "bad template", "/manage/template", {"number": "1", "template": "<p>Qx"}, {}
    yield (
        "export preview",
        "/manage/export",
        {"format": "xml", "scope": "All", "preflight": "1"},
        {},
    )
    yield "bad export", "/manage/export", {"format": "csv", "scope": "Selected", "numbers": ""}, {}
    yield (
        "bad numbers",
        "/manage/export",
        {"format": "csv", "scope": "Selected", "numbers": "9"},
        {},
    )
    yield "bad backup name", "/manage/backup", {"name": "/Qx"}, {}
    yield "no confirmation", "/manage/restore", {}, {}
    yield "no movie numbers", "/manage/convert-pictures", {"numbers": "99"}, {}
    pictures = {"numbers": "", "action": "Convert to JPEG or resize", "include": "All pictures"}
    yield "bad picture action", "/manage/convert-pictures", pictures, {}
    pictures = {"action": "Store in the catalog", "include": "Movie and Extra pictures"}
    pictures |= {"numbers": "", "preflight": "1", "source_linked": "1", "source_embedded": "1"}
    yield "picture preview", "/manage/convert-pictures", pictures, {}
    yield "sort extras", "/manage/sort-extras", {"scope": "All", "sort": "title"}, {}
    yield "sort no extras", "/manage/sort-extras", {"scope": "Selected", "numbers": "99"}, {}
    yield "renumber", "/manage/renumber", {"start": "0"}, {}
    yield "old defaults", "/manage/defaults", {"revision": "Qx"}, {}
    yield "old properties", "/manage/properties", {"revision": "Qx"}, {}
    yield "no lists", "/manage/lists", {"list": "Qx", "action": "save"}, {}
    rules = {"action": "test", "rules": "a=b", "example": "Qx.name"}
    yield "test replacements", "/manage/name-rules", rules, {}
    yield "bad replacements", "/manage/name-rules", rules | {"rules": "::>(=Qx"}, {}
    yield "duplicates", "/manage/duplicates", {"action": "Qx"}, {}
    yield "readers", "/manage/readers", {"reader": "Qx", "confirm": "yes"}, {}
    page = (yield "fields", "/manage/custom-fields", None, None) or ""
    definition = field(page, "definition")
    yield "clear fields", "/manage/custom-fields", {"action": "clear"}, {}
    structure = {"action": "structure", "definition": definition, "tag": "Qxnew"}
    structure |= {"field_type": "ftInteger", "position": "1", "fill": "", "default": ""}
    yield "change field", "/manage/custom-fields", structure, {}
    yield "delete field", "/manage/custom-fields", structure | {"remove": "1"}, {}
    yield "bad field place", "/manage/custom-fields", structure | {"position": "Qx"}, {}
    bad = {
        "action": "add",
        "namespace": "native",
        "tag": "Qx 1",
        "label": "",
        "field_type": "ftList",
    }
    yield "bad field", "/manage/custom-fields", bad, {}
    yield "same field", "/manage/custom-fields", bad | {"tag": "Qxlist", "label": "Qx"}, {}
    yield "no definitions", "/manage/custom-fields", {"action": "import"}, {}
    script = {"script": "One.ifs", "numbers": "1", "scope": "Selected"}
    yield "script preview", "/manage/scripts/preview", script, {}
    yield "failed script", "/manage/scripts/preview", script | {"script": "Bad.ifs"}, {}
    yield "no script movies", "/manage/scripts/preview", script | {"numbers": "77"}, {}
    page = yield (
        "script progress",
        "/manage/scripts/preview",
        script
        | {
            "background": "1",
            "script": "Ask.ifs",
        },
        {},
    )
    yield (
        "script stopped",
        "/manage/scripts/progress",
        {"job": field(page, "job"), "cancel": "1"},
        {},
    )
    yield "new script", "/manage/scripts/new", {"name": "One"}, {}
    yield "old locks", "/manage/scripts/locks", {"before": "Qx"}, {}
    loans = {"action": "out", "numbers": "99", "borrower": "Qxborrower"}
    yield "lend a missing movie", "/manage/loans", loans, {}
    yield "lend to nobody", "/manage/loans", loans | {"numbers": "2", "borrower": ""}, {}
    yield "lend a lent movie", "/manage/loans", loans | {"numbers": "1"}, {}
    yield "add no borrower", "/manage/loans", {"action": "add", "name": ""}, {}
    yield "return nothing", "/manage/loans", {"action": "in"}, {}
    yield "movie without title", "/edit/new", {"title": ""}, {}
    yield "wrong year", "/edit/new", {"title": "Qx", "year": "Qx"}, {}
    yield "wrong rating", "/edit/new", {"title": "Qx", "rating": "11"}, {}
    yield "wrong date", "/edit/new", {"title": "Qx", "date_watched": "Qx"}, {}
    yield "movie changed", "/edit/1", {"title": "Qx", "revision": "Qx"}, {}
    yield "movie gone", "/edit/98", {"title": "Qx", "revision": "Qx"}, {}
    page = (yield "editor", "/edit/1", None, None) or ""
    revision = {"revision": field(page, "revision")}
    yield "wrong number", "/edit/1/number", revision | {"number": "2"}, {}
    yield "remove unconfirmed", "/edit/1/remove", revision, {}
    yield (
        "bad picture",
        "/edit/1/picture",
        revision | {"storage": "Embedded"},
        {"picture": ("Qx.png", b"Qx")},
    )
    yield "no extra field", "/edit/1/extras", revision | {"action": "change", "extra-0": "1"}, {}
    value = revision | {"name": "QxDirector", "tag": "Qxone", "label": "Qx", "type": "Integer"}
    yield "value of another type", "/edit/1/extra-values", value, {}
    yield "value without type", "/edit/1/extra-values", value | {"type": "Qx"}, {}
    yield "value that is gone", "/edit/1/extra-values", value | {"name": "Qx"}, {}
    yield "no extra", "/edit/1/extras", revision | {"action": "check"}, {}
    yield (
        "copy to nothing",
        "/edit/1/extras",
        revision
        | {
            "action": "copy",
            "extra-0": "1",
            "target": "Qx",
        },
        {},
    )
    yield "wrong token", "/manage/undo", {"csrf": "wrong"}, {}
    yield "about", "/about", {}, {}
    yield "block a reader", "/manage/readers", {"reader": ACCOUNT, "confirm": "yes"}, {}


def multipart(form, files):
    parts = [
        f'--qx\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        for name, value in form.items()
    ]
    parts += [
        f'--qx\r\nContent-Disposition: form-data; name="{name}"; filename="{file}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n".encode()
        + data
        + b"\r\n"
        for name, (file, data) in files.items()
    ]
    return b"".join(parts) + b"--qx--\r\n"


def all_pages(folder, language, *, word="Qx{}", forms=True):
    """Open every page and send every form. Return the pages by name."""
    service = build(folder, word)
    scripts = folder / "Scripts"
    scripts.mkdir()
    (scripts / "One.ifs").write_text(SCRIPT + BODY, encoding="utf-8")
    (scripts / "Bad.ifs").write_text("begin Qxmissing; end.", encoding="utf-8")
    ask = "program Ask; var a: string; begin Input('Qxask', 'Qxwhat', a); end."
    (scripts / "Ask.ifs").write_text(ask, encoding="utf-8")
    (folder / "Media").mkdir()
    (folder / "Media" / "Qxnew.mkv").write_bytes(b"qx")
    pages = {}
    options = {"scripts_dir": scripts, "media_root": folder / "Media"}
    with web_server(service.path, share_origin="https://movies.example", **options) as (
        state,
        request,
    ):
        editor = sign_in(request)
        csrf = state.auth.csrf(editor.partition("=")[2])

        def get(path, cookie):
            _, headers, body = request(path, cookie=cookie, Accept_Language=language)
            if headers.get_content_type() == "text/html":
                pages[f"{'editor' if cookie else 'guest'} {path}"] = body.decode("utf-8")
            return body.decode("utf-8", "replace")

        csrf_form = {"csrf": csrf, "number": "1", "template": "Qx", "action": "save"}
        request("/manage/template", cookie=editor, form=csrf_form | {"name": word.format("Movie")})
        chosen = "extras_thumbnails=1&extras_group=category&extras_order=title"
        chosen += "&show_size=large&show_whole=1&show_free=1"
        _, headers, _ = request(f"/preferences?save=1&{chosen}")
        choices = "; ".join(item.split(";")[0] for item in headers.get_all("Set-Cookie"))
        for path in ("/", "/movie/1", "/movie/2", "/preferences", "/edit/1/extras"):
            _, _, body = request(path, cookie=f"{editor}; {choices}", Accept_Language=language)
            pages[f"other display {path}"] = body.decode("utf-8")
        assert "extra-tile" in pages["other display /movie/1"]
        # The table lists every address, so a new page is tested without a change here.
        paths = [
            re.sub(r"\{\w+\}", "1", route.path)
            for route in ROUTES
            if route.method == "GET" and not route.path.startswith("/api/")
        ]
        for path in (*paths, *PAGES):
            if path in {"/manage/backup/download", "/manage/restore"}:
                name = next(iter(folder.rglob("*.json.bak*")), None) or next(
                    item for item in folder.rglob("*.json") if item != service.path
                )
                path += f"?copy=named:{name.name}"
            get(path, editor)
            if find_route("GET", path.partition("?")[0]) and not path.startswith(
                ("/manage", "/edit")
            ):
                get(path, "")
        for path in ("/edit/1", "/manage"):
            get(path, "")
        status, _, body = request("/login", form={"secret": "x"}, Accept_Language=language)
        assert status == 403
        pages["wrong secret"] = body.decode("utf-8")
        if not forms:
            return pages
        steps = posts(csrf, state, request, editor)
        answer = None
        while True:
            try:
                name, path, form, files = steps.send(answer)
            except StopIteration:
                break
            if form is None:
                answer = get(path, editor)
                continue
            form = {"csrf": csrf, **form}
            status, headers, body = request(
                path,
                cookie=editor,
                body=multipart(form, files),
                Content_Type="multipart/form-data; boundary=qx",
                Accept_Language=language,
            )
            answer = body.decode("utf-8")
            assert status != 500, (name, answer)
            if headers.get_content_type() == "text/html":
                pages[f"form: {name}"] = answer
        ended = {"csrf": "0" * 64, "title": "Qx"}
        _, _, body = request(
            "/edit/new", form=ended, Accept_Language=language, Sec_Fetch_Site="same-origin"
        )
        pages["session ended"] = body.decode("utf-8")
        page = get("/catalog-keys.js", editor)
        texts = json.JSONDecoder().raw_decode(page.partition("const texts = ")[2])[0]
        pages["script"] = "".join(f"<p>{text}</p>" for text in texts.values())
    return pages


@pytest.fixture
def no_update(monkeypatch):
    monkeypatch.setattr(updates, "check_for_update", lambda version: None)


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_page_is_translated(tmp_path, no_update, language):
    english = all_pages(tmp_path / "en", "en")
    pages = all_pages(tmp_path / language, language)
    assert pages.keys() == english.keys() and len(pages) > 150
    missing = {}
    for name, page in pages.items():
        assert not re.search("[\ufdd0-\ufdd3]", page), name
        if name != "script":
            assert Texts(page).language == language, name
            assert Texts(english[name]).language in {"en", ""}, name
        for text in untranslated(english[name], page, language):
            missing.setdefault(text, name)
    listed = "\n".join(f"{name}: {text!r}" for text, name in missing.items())
    assert not missing, f"Add these to the tables of texts:\n{listed}"


@pytest.mark.parametrize("language", LANGUAGES)
def test_values_of_the_catalog_are_never_translated(tmp_path, no_update, language):
    """A director with the name ``Director`` keeps that name. So do titles, lists and loans."""
    pages = all_pages(tmp_path / "words", language, word="{}", forms=False)
    marked = all_pages(tmp_path / "marked", language, word="Zz{}", forms=False)
    assert pages.keys() == marked.keys()

    def texts(page):
        # Checksums, times and sizes of files differ between two catalogs.
        return Counter(re.sub(r"\d+|[0-9a-f]{16,}", "", text) for text in Texts(page).found)

    changed = {}
    for name, page in marked.items():
        expected = texts(page.replace("Zz", "").replace("zz", ""))
        found = texts(pages[name])
        if found != expected:
            changed[name] = (found - expected, expected - found)
    assert not changed


def test_a_wrong_expression_stays_as_it_was_typed(tmp_path):
    """Names such as ``Fields`` and ``Year`` in an expression are texts of the program too."""
    service = build(tmp_path / "words")
    with web_server(service.path) as (_state, request):
        page = request("/?expression=%5BFields%5D+%3D+%22Year%22", Accept_Language="fr")[2]
    problem = re.search(r"<p class='warning search-problem'.*?</p>", page.decode("utf-8"))[0]
    assert "Champ de recherche inconnu : [Fields]. (Caractère 1)" in problem
    assert "<mark>[Fields]</mark> = &quot;Year&quot;</code>" in problem
