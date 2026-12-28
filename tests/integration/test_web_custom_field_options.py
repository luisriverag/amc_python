"""Web pages for custom field options, definition files and the movie form."""

from __future__ import annotations

import html
import re
from dataclasses import replace

import pytest
from test_web_editor import editor_server, field, login

from amc.application import CatalogService
from amc.custom_fields import (
    custom_field_definitions,
    editable_custom_fields,
    with_custom_values,
)
from amc.model import Movie
from amc.storage import load
from amc.web_edit import movie_revision

PATH = "/manage/custom-fields"


@pytest.fixture(params=["native", "amc_xml"])
def service(tmp_path, request):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title="Alien", director="<Scott>"), Movie(title="Heat")])
    for tag, kind in (("Shelf", "ftList"), ("Both", "ftVirtual")):
        service.add_custom_field_definition(
            namespace=request.param, tag=tag, label=tag, field_type=kind
        )
    shelf, both = custom_field_definitions(service.catalog.metadata)
    service.edit_custom_field_definition(
        shelf,
        label="Shelf",
        choices=("Red", "<Blue>"),
        options=replace(shelf.options, multi_values=True, list_auto_add=True, extension="cm"),
    )
    service.edit_custom_field_definition(
        both,
        label="Both",
        choices=None,
        options=replace(both.options, default_value="[Shelf] / [Director]"),
    )
    movie = with_custom_values(service.catalog.get(1), service.catalog.metadata, {"Shelf": "Red"})
    service.replace(1, movie)
    return service


def _values(service, number=1):
    catalog = load(service.path)
    fields = editable_custom_fields(catalog.get(number), catalog.metadata)
    return {item.tag: item.value for item in fields}


def test_web_saves_custom_field_options(service):
    with editor_server(service) as request:
        cookie, csrf = login(request)
        page = request(PATH, cookie=cookie)[2]
        assert b"name='multi_values' value='1' checked" in page
        assert b"Fields for the template" in page and b"[Director]" in page
        assert b"&lt;Blue&gt;" in page and b"<Blue>" not in page
        form = {
            "csrf": csrf,
            "action": "edit",
            "definition": field(page, "definition"),
            "options": "1",
            "label": "Shelf",
            "choices": "Red",
            "extension": "m",
            "default_value": "Red",
            "media_info": "VideoCodec",
            "multi_values": "1",
            "multi_value_separator": "|",
            "list_sort": "1",
        }
        before = service.path.read_bytes()
        for change in (
            {"multi_value_separator": "ab"},
            {"media_info": "Other"},
            {"definition": "0" * 64},
        ):
            assert request(PATH, cookie=cookie, form={**form, **change})[0] == 422
        assert request(PATH, form=form)[0] in {303, 401, 403}
        assert service.path.read_bytes() == before
        assert request(PATH, cookie=cookie, form=form)[0] == 303
    item = custom_field_definitions(load(service.path).metadata)[0]
    options = item.options
    assert item.choices == ("Red",) and options.multi_value_separator == "|"
    assert (options.extension, options.default_value, options.media_info) == (
        ("m", "Red", "VideoCodec")
    )
    assert options.list_sort and not options.list_auto_add


def test_web_movie_form_suggests_and_adds_custom_values(service):
    with editor_server(service) as request:
        cookie, csrf = login(request)
        page = request("/edit/1", cookie=cookie)[2].decode()
        text = html.unescape(page)
        assert "Shelf (cm)" in text and "Add a value to Shelf" in text
        assert "<datalist id='suggest-custom_0'><option value='Red'>" in page
        assert "<output>Red / &lt;Scott&gt;</output>" in page
        assert "custom_1" not in page
        form = {"csrf": csrf, "custom_0": "Red", "title": "Alien"}
        movie = load(service.path).get(1)
        bad = request(
            "/edit/1",
            cookie=cookie,
            form={**form, "revision": movie_revision(movie), "custom_0_add": "a, b"},
        )
        assert bad[0] == 422 and b"separator" in bad[2] and b"value='a, b'" in bad[2]
        status, _, _ = request(
            "/edit/1",
            cookie=cookie,
            form={**form, "revision": movie_revision(movie), "custom_0_add": "New"},
        )
        assert status == 303 and _values(service) == {"Shelf": "Red, New"}
        assert custom_field_definitions(load(service.path).metadata)[0].choices == (
            ("Red", "<Blue>", "New")
        )
        # Visitors see the filled template.
        assert b"Red, New / &lt;Scott&gt;" in request("/movie/1")[2]
        assert request("/manage/undo", cookie=cookie, form={"csrf": csrf})[0] == 303
        assert _values(service) == {"Shelf": "Red"}
        assert len(custom_field_definitions(load(service.path).metadata)[0].choices) == 2


def test_web_exports_imports_and_clears_custom_fields(service):
    with editor_server(service) as request:
        cookie, csrf = login(request)

        def send(**values):
            return request(PATH, cookie=cookie, form={"csrf": csrf, **values})

        def upload(name, data):
            return request(
                PATH,
                cookie=cookie,
                form={"csrf": csrf, "action": "import"},
                files={"definitions": (name, data)},
            )

        status, headers, exported = send(action="export")
        assert status == 200 and "CustomFields.xml" in headers["Content-Disposition"]
        assert b"<CustomField " in exported and b"<Contents" not in exported
        assert upload("fields.xml", exported)[0] == 422  # Nothing would change.
        for name, data in (("fields.xml", b"<bad"), ("fields.csv", b"a"), ("fields.amc", b"x")):
            status, _, page = upload(name, data)
            assert status == 422 and b"role='alert'" in page

        before = service.path.read_bytes()
        changed = exported.replace(b"ftList", b"ftInteger").replace(b'"Both"', b'"Third"')
        status, _, page = upload("fields.xml", changed)
        text = html.unescape(page.decode())
        assert status == 200 and "Movie 1: Red" in text and "Add" in text and "Keep" in text
        assert service.path.read_bytes() == before
        form = {"csrf": csrf, "preview": field(page, "preview")}
        assert request("/manage/apply", cookie=cookie, form=form)[0] == 422
        form["confirm"] = "1"
        assert request("/manage/apply", cookie=cookie, form=form)[0] == 303
        fields = custom_field_definitions(load(service.path).metadata)
        assert [(f.tag, f.kind) for f in fields] == [
            ("Shelf", "ftInteger"),
            ("Both", "ftVirtual"),
            ("Third", "ftVirtual"),
        ]
        assert _values(service) == {"Shelf": ""}
        request("/manage/undo", cookie=cookie, form={"csrf": csrf})
        assert _values(service) == {"Shelf": "Red"}

        status, _, page = send(action="clear")
        assert status == 200 and re.search(rb"name='confirm'[^>]* required", page)
        form = {"csrf": csrf, "preview": field(page, "preview"), "confirm": "1"}
        assert request("/manage/apply", cookie=cookie, form=form)[0] == 303
        assert not custom_field_definitions(load(service.path).metadata)
        page = request(PATH, cookie=cookie)[2]
        assert b"value='import'" in page and b"value='clear'" not in page


def test_visitors_cannot_use_custom_field_definitions(service):
    with editor_server(service) as request:
        before = service.path.read_bytes()
        assert request(PATH)[0] != 200
        for action in ("export", "clear", "import"):
            assert request(PATH, form={"action": action})[0] != 200
        assert service.path.read_bytes() == before


@pytest.mark.parametrize("mode", ["merge", "replace"])
def test_web_csv_import_fills_custom_fields(service, mode):
    with editor_server(service) as request:
        cookie, csrf = login(request)
        form = {
            "csrf": csrf,
            "mode": mode,
            "csv_columns": "Place=custom:Shelf",
            "csv_encoding": "utf-8",
        }
        files = {"catalog": ("in.csv", b"title,Place\nRan,C3\n")}
        bad = {**form, "csv_columns": "Place=custom:Other"}
        assert request("/manage/import", cookie=cookie, form=bad, files=files)[0] == 422
        status, _, page = request("/manage/import", cookie=cookie, form=form, files=files)
        assert status == 200
        form = {"csrf": csrf, "preview": field(page, "preview")}
        assert request("/manage/apply", cookie=cookie, form=form)[0] == 303
    number = 3 if mode == "merge" else 1
    assert _values(service, number) == {"Shelf": "C3"}
    assert [f.tag for f in custom_field_definitions(load(service.path).metadata)] == [
        "Shelf",
        "Both",
    ]


def test_web_media_import_fills_custom_fields(service, tmp_path):
    root = tmp_path / "media"
    root.mkdir()
    (root / "Heat.mkv").write_bytes(b"0" * 64)
    shelf = custom_field_definitions(service.catalog.metadata)[0]
    service.edit_custom_field_definition(
        shelf,
        label="Shelf",
        choices=shelf.choices,
        options=replace(shelf.options, media_info="NameExt"),
    )
    with editor_server(service, media_root=root) as request:
        cookie, csrf = login(request)
        page = request(
            "/manage/media",
            cookie=cookie,
            form={"csrf": csrf, "folder": ".", "depth": "0", "extraction": "defer"},
        )[2]
        form = {"csrf": csrf, "preview": field(page, "preview")}
        assert request("/manage/apply", cookie=cookie, form=form)[0] == 303
    assert _values(service, 3) == {"Shelf": "Heat.mkv"}


def test_custom_field_completion_is_opt_in(service):
    shelf = custom_field_definitions(service.catalog.metadata)[0]
    service.edit_custom_field_definition(
        shelf,
        label=shelf.label,
        choices=shelf.choices,
        options=replace(shelf.options, list_auto_complete=True),
    )
    with editor_server(service) as request:
        cookie, _ = login(request)
        page = request("/edit/1", cookie=cookie)[2]
        assert b"<datalist id='suggest-custom_0' data-complete>" in page
        assert b"list='suggest-custom_0'" in page
