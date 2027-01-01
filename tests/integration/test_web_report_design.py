"""Ordered columns, custom field groups and page breaks in web reports."""

from test_web_editor import editor_server
from test_web_table_browser import catalog_browser as catalog_browser

from amc.application import CatalogService
from amc.custom_fields import with_custom_values
from amc.model import Movie


def test_designed_report_orders_groups_and_custom_values(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title="Zeta", rating=0), Movie(title="Planet"), Movie(title="Amber")])
    service.add_custom_field_definition(
        namespace="native", tag="Shelf", label="Box <name>", field_type="ftString"
    )
    for number, shelf in enumerate(("<Blue>", "Green", "<Blue>"), 1):
        service.replace(
            number,
            with_custom_values(
                service.catalog.get(number), service.catalog.metadata, {"Shelf": shelf}
            ),
        )
    with editor_server(service) as request:
        url = (
            "/print?report_group=custom:Shelf&group_pages=1&point_size=13"
            "&report_field1=rating&report_field2=custom:Shelf&report_field3=title&sort=title"
        )
        status, _, page = request(url)
        assert status == 200
        assert (
            b"<th scope='col'>Rating</th><th scope='col'>Box &lt;name&gt;</th><th scope='col'>Title</th>"
            in page
        )
        assert b"&lt;Blue&gt; (2)" in page and b"Green (1)" in page
        assert b"<Blue>" not in page and b"<td>0" in page
        assert page.index(b">Amber<") < page.index(b">Zeta<") < page.index(b">Planet<")
        assert page.count(b"<tbody class='group-page'>") == 1
        assert b"font-size:13pt" in page
        rtf = request(url + "&format=rtf")[2]
        assert rb"\fs26" in rtf and rtf.count(rb"\pard\page ") == 1
        assert rtf.index(b"Amber") < rtf.index(b"Zeta") < rtf.index(b"Planet")
        assert b"<Blue> (2)" in rtf
        assert b"<h2>#3 Amber</h2>" in request(url + "&layout=cards")[2]
        for query in (
            "point_size=x",
            "point_size=35",
            "report_group=extras",
            "report_field1=custom:missing",
            "report_field1=year&report_field2=year",
        ):
            assert request("/print?" + query)[0] == 422


def test_report_column_order_and_presets_in_browser(catalog_browser, tmp_path):
    browser, base = catalog_browser
    CatalogService(tmp_path / "movies.json").add(Movie(title="A second movie", country="Canada"))
    page = browser.new_page(viewport={"width": 420, "height": 820})
    page.set_default_timeout(6000)
    page.goto(base + "/reports")
    page.locator("[data-report-fields] summary").click()
    page.locator("[name=report_field1]").select_option("country")
    page.locator("[name=report_field2]").select_option("title")
    page.locator("[data-step='-1']").nth(1).click()
    assert page.locator("[name=report_field1]").input_value() == "title"
    page.locator("[name=report_group]").select_option("country")
    page.locator("[name=group_pages]").check()
    page.locator("[data-presets] [data-name]").fill("Locations")
    page.locator("[data-save]").click()
    page.locator("[data-clear-fields]").click()
    assert page.locator("[name=report_field1]").input_value() == ""
    page.locator("[data-load]").click()
    assert page.locator("[name=report_field2]").input_value() == "country"
    page.get_by_text("Preview report", exact=True).click()
    page.locator(".sheet").first.wait_for()
    assert page.locator(".sheet").count() == 2
    assert "Canada (1)" in page.locator(".sheet").last.text_content()
    assert page.locator("thead").first.locator("th").all_text_contents() == [
        "#",
        "Title",
        "Country",
    ]


def test_report_column_styles_and_page_text_are_safe_in_both_formats(tmp_path):
    from urllib.parse import urlencode

    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title=f"Film {number}", year=2015) for number in range(6)])
    with editor_server(service) as request:
        values = {
            "page_header": "<Library>",
            "page_footer": r"{\field TEST}",
            "page_numbers": "1",
            "accent": "navy",
            "report_field1": "title",
            "report_field2": "year",
            "report_field1_width": "7",
            "report_field2_width": "2",
            "report_field2_align": "right",
            "report_field2_label": "<Release>",
        }

        def report(**changes):
            return request("/print?" + urlencode({**values, **changes}))

        status, _, page = report()
        assert status == 200 and b"&lt;Library&gt;" in page and b"&lt;Release&gt;" in page
        assert b"<Release>" not in page and b"data-page-number" in page
        assert b"nth-child(2){width:70.000%}" in page
        assert b"nth-child(3):not([colspan]){text-align:right}" in page
        assert b"#21487d" in page
        assert b"Film 5" in page and b"Film 5" not in report(sample="1")[2]
        status, _, rtf = report(format="rtf")
        assert status == 200
        assert rb"{\header\pard" in rtf and rb"{\footer\pard" in rtf
        assert rb"\{\\field TEST\}" in rtf
        assert rb"\fldinst PAGE" in rtf and rb"\fldinst NUMPAGES" in rtf
        assert rb"\qr <Release>\cell" in rtf and rb"\qr 2015\cell" in rtf
        assert rb"\red33\green72\blue125" in rtf
        for changes in (
            {"accent": "invalid"},
            {"report_field1_align": "bad"},
            {"report_field2_width": "-5"},
        ):
            assert report(**changes)[0] == 422


def test_live_report_preserves_width_alignment_and_page_settings(catalog_browser, tmp_path):
    browser, base = catalog_browser
    CatalogService(tmp_path / "movies.json").add(Movie(title="Second", year=2026, country="Canada"))
    page = browser.new_page(viewport={"width": 1280, "height": 920})
    page.set_default_timeout(7000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(base + "/reports")
    preview = page.locator("[data-paper]")
    preview.locator("h1").wait_for()
    page.locator("[name=heading]").fill("Printed reference")
    page.locator("[name=page_header]").fill("My library")
    page.locator("[name=page_footer]").fill("End of sheet")
    page.locator("[name=page_numbers]").check()
    page.locator("[name=report_group]").select_option("country")
    page.locator("[name=group_pages]").check()
    page.locator("[data-report-fields] summary").click()
    page.locator("[name=report_field1]").select_option("year")
    page.locator("[name=report_field1_width]").select_option("2")
    page.locator("[name=report_field1_align]").select_option("right")
    page.locator("[name=report_field1_label]").fill("Released")
    page.locator("[name=report_field2]").select_option("title")
    page.locator("[name=report_field2_width]").select_option("7")
    page.locator("[data-step='-1']").nth(1).click()
    assert page.locator("[name=report_field2_align]").input_value() == "right"
    preview.locator("thead th:last-child").filter(has_text="Released").wait_for()
    assert preview.locator("h1").text_content() == "Printed reference"
    assert preview.locator("header").text_content() == "My library"
    assert preview.locator("td").last.evaluate("e=>getComputedStyle(e).textAlign") == "right"
    assert (
        preview.locator("thead th:nth-child(2)").bounding_box()["width"]
        > preview.locator("thead th:nth-child(3)").bounding_box()["width"] * 2
    )
    page.get_by_text("Preview report", exact=True).click()
    page.wait_for_url("**/print?*")
    page.locator(".sheet").last.wait_for()
    assert page.locator(".sheet header").all_text_contents() == ["My library", "My library"]
    assert page.locator("[data-page-number]").all_text_contents() == ["1 / 2", "2 / 2"]
    page.locator("#preview-bar a").first.click()
    page.wait_for_url("**/reports*")
    assert page.locator("[name=report_field2_label]").input_value() == "Released"
    assert page.locator("[name=page_numbers]").is_checked()
    page.set_viewport_size({"width": 360, "height": 760})
    page.locator("[data-paper] h1").wait_for()
    page.wait_for_function("document.documentElement.scrollWidth <= innerWidth")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors


def test_recover_print_columns_locally(catalog_browser):
    browser, base = catalog_browser
    page = browser.new_page(viewport={"width": 412, "height": 850})
    page.set_default_timeout(6000)
    page.goto(base + "/reports")
    legacy = page.locator("[data-legacy-report]")
    legacy.locator("summary").click()
    legacy.locator("input").set_input_files(
        {
            "name": "legacy.frf",
            "mimeType": "application/octet-stream",
            "buffer": b"\x00[FormattedTitle][label:Year][Year][Disks][Size][Missing]"
            + "[Director]".encode("utf-16le"),
        }
    )
    legacy.locator("button").click()
    assert "Missing" in legacy.locator("output").inner_text()
    assert [page.locator(f"[name=report_field{i}]").input_value() for i in range(1, 6)] == [
        "title",
        "year",
        "media_count",
        "file_size",
        "director",
    ]
    page.locator("[name=typeface]").select_option("serif")
    page.locator("[name=grid_lines]").check()
    page.locator("[name=striped]").check()
    page.get_by_text("Preview report", exact=True).click()
    page.locator(".sheet").first.wait_for()
    assert "Missing" not in page.url and "legacy.frf" not in page.url
    assert "Georgia" in page.locator("body").evaluate("el=>getComputedStyle(el).fontFamily")


def test_report_type_and_rules_in_both_formats(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title="First"), Movie(title="Second")])
    with editor_server(service) as request:
        url = "/print?typeface=mono&grid_lines=1&striped=1&report_field16=title"
        status, _, page = request(url)
        assert status == 200 and b"Courier New" in page and b"nth-of-type(even)" in page
        data = request(url + "&format=rtf")[2]
        assert rb"\fmodern Courier New" in data and rb"\clbrdrt" in data and rb"\clcbpat2" in data
        assert request("/print?typeface=bad")[0] == 422


def test_desktop_reads_downloaded_report(catalog_browser, tmp_path):
    import pytest

    pytest.importorskip("tkinter")
    from amc.gui_report_layout import read_layout

    browser, base = catalog_browser
    page = browser.new_page()
    page.goto(base + "/reports")
    page.locator("[data-report-fields] summary").click()
    page.locator("[name=report_field1]").select_option("country")
    page.locator("[name=report_group]").select_option("country")
    page.locator("[name=group_pages]").check()
    page.locator("[name=layout][value=cards]").check()
    target = tmp_path / "layout.json"
    with page.expect_download() as download:
        page.locator("[data-presets] [data-download]").click()
    download.value.save_as(target)
    values = read_layout(target, ["country"])
    assert values["report_field1"] == values["report_group"] == "country"
    assert values["layout"] == "cards" and values["group_pages"] == "1"


def test_selected_cards_print_in_grayscale_with_long_fields_and_missing_cover(
    catalog_browser, tmp_path
):
    import io

    from PIL import Image

    browser, base = catalog_browser
    service = CatalogService(tmp_path / "movies.json")
    title = "Long" * 60
    service.add_many(
        [
            Movie(title=title, country="Canada", picture="missing.jpg"),
            Movie(title="Second", country="France"),
        ]
    )
    service.add_custom_field_definition(
        namespace="native", tag="Shelf", label="Shelf", field_type="ftString"
    )
    for number in (2, 3):
        service.replace(
            number,
            with_custom_values(
                service.catalog.get(number), service.catalog.metadata, {"Shelf": f"Rack {number}"}
            ),
        )
    before = service.path.read_bytes()
    page = browser.new_page(viewport={"width": 560, "height": 800})
    page.emulate_media(media="print")
    page.goto(
        base + "/print?scope=Selected&numbers=2,3&layout=cards&paper=A5&covers=1"
        "&report_field1=custom:Shelf&report_group=country&group_pages=1"
    )
    page.locator(".sheet").first.wait_for(timeout=8000)
    assert page.locator(".sheet").count() == 2
    assert page.locator("article h2").all_text_contents() == [f"#2 {title}", "#3 Second"]
    assert page.locator("article dd").all_text_contents() == ["Rack 2", "Rack 3"]
    assert page.locator("article img").count() == 0
    assert page.locator("article h2").first.evaluate("el => el.scrollWidth <= el.clientWidth")
    page.add_style_tag(content="body { filter: grayscale(1) }")
    image = Image.open(io.BytesIO(page.locator("article").first.screenshot())).convert("RGB")
    assert len(set(image.getextrema())) == 1 and image.getextrema()[0][0] < 128
    assert page.pdf(prefer_css_page_size=True).startswith(b"%PDF-")
    assert service.path.read_bytes() == before


def test_amc_preview_views_keys_and_html_export(catalog_browser, tmp_path):
    browser, base = catalog_browser
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title=f"Film {i}", country=f"Place {i}") for i in range(1, 6)])
    page = browser.new_page(viewport={"width": 1200, "height": 850})
    page.set_default_timeout(5000)
    page.goto(
        base
        + "/print?layout=cards&scope=Selected&numbers=2,3,4,5,6&report_group=country&group_pages=1"
    )
    sheets = page.locator(".sheet")
    assert sheets.count() == 5

    def click(name):
        page.locator("#preview-" + name).click()

    number = page.locator("#preview-page")
    click("next")
    assert number.input_value() == "2"
    click("prev")
    assert number.input_value() == "1"
    click("full")
    assert sheets.first.bounding_box()["height"] < 850
    click("two")
    first, second = [sheets.nth(i).bounding_box() for i in (0, 1)]
    assert first["y"] == second["y"] and first["x"] + first["width"] <= second["x"]
    click("next")
    assert number.input_value() == "3"
    click("last")
    assert number.input_value() == "5"
    page.keyboard.press("Control+Home")
    assert number.input_value() == "1"
    page.keyboard.press("Control+End")
    assert number.input_value() == "5"
    click("first")
    zoom = page.locator("#preview-percent")
    zoom.fill("320")
    zoom.press("Enter")
    assert zoom.input_value() == "320"
    click("larger")
    assert zoom.input_value() == "330"
    click("smaller")
    assert zoom.input_value() == "320"
    click("fit")
    assert zoom.input_value() == "100"
    with page.expect_download() as save:
        click("html")
    report = save.value.path().read_text(encoding="utf-8")
    assert "preview-bar" not in report and "catalog-keys.js" not in report
    assert "An example movie" not in report and "Film 5" in report
    with page.expect_navigation():
        click("refresh")
    assert sheets.count() == 5
    click("two")
    page.emulate_media(media="print")
    assert not page.locator("#preview-bar").is_visible()
    assert sheets.nth(1).bounding_box()["y"] > sheets.first.bounding_box()["y"]
