"""The catalog's everyday controls stay accessible without expanding advanced settings."""

from amc.application import CatalogService
from amc.model import Movie
from amc.web import render_catalog


def test_catalog_quick_filters_preserve_advanced_choices(tmp_path):
    service = CatalogService(tmp_path / "catalog.json")
    service.add(Movie(title="Example", category="Drama", year=2025))
    page = render_catalog(
        service,
        sort="year",
        descending=True,
        group="Category",
        group_value="Category:Drama",
        secondary_sort=(("title", True),),
        page_size=25,
        columns=("title", "category"),
        navigation="random",
    )
    form = page.split("<form class='catalog-filters'", 1)[1].split("</form>", 1)[0]
    quick, advanced = form.split("<details class='catalog-more-filters'><summary>More filters", 1)
    assert "name='sort'" in quick and "value='year' selected" in quick
    assert "name='desc' value='1' checked" in quick
    assert "name='group'" in quick and "value='Category:Drama' selected" in quick
    assert "name='navigation' value='random'" in quick
    assert "name='sort2'" in advanced and "name='desc2' value='1' checked" in advanced
    assert "name='sort5'" in advanced and "name='order' value='title,category'" in advanced
    assert "name='jump'" in advanced
    assert "autofocus" in page
