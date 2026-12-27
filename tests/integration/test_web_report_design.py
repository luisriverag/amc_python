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
