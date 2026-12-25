"""An export must never replace the catalog that it comes from."""

import base64
import io

import pytest
from PIL import Image

from amc.application import CatalogService
from amc.cli import main
from amc.custom_fields import add_custom_field_definition
from amc.model import Movie


def _service(path):
    stream = io.BytesIO()
    Image.new("RGB", (2, 2), "red").save(stream, "PNG")
    picture = base64.b64encode(stream.getvalue()).decode()
    service = CatalogService(path)
    service.add(Movie(title="A", extras={"native_picture_base64": picture}))
    service.add(Movie(title="B"))
    catalog = service.catalog
    add_custom_field_definition(
        catalog, namespace="native", tag="T", label="T", field_type="ftString"
    )
    service.replace_catalog(catalog)
    return service


@pytest.mark.parametrize("name", ["m.json", "sub/../m.json"])
def test_exports_refuse_the_open_catalog(tmp_path, name):
    service = _service(tmp_path / "m.json")
    (tmp_path / "sub").mkdir()
    target, before = tmp_path / name, service.path.read_bytes()
    one = [service.catalog.get(1)]
    for format in ("json", "xml", "csv", "html", "sql", "amc"):
        with pytest.raises(ValueError, match="open catalog"):
            service.export(target, format=format, movies=one)
    with pytest.raises(ValueError, match="open catalog"):
        service.export_picture(1, target)
    template = tmp_path / "t.html"
    template.write_text("$$ITEM_BEGIN$$ITEM_ORIGINALTITLE$$ITEM_END", encoding="utf-8")
    with pytest.raises(ValueError, match="open catalog"):
        service.export_html_template(target, full_template=template)
    assert service.path.read_bytes() == before


def test_field_definitions_do_not_replace_an_xml_catalog(tmp_path):
    source = _service(tmp_path / "m.json")
    path = tmp_path / "m.xml"
    source.export(path, format="xml")
    before = path.read_bytes()
    assert main(["--catalog", str(path), "custom-fields", "export", str(path)]) != 0
    assert path.read_bytes() == before
    main(["--catalog", str(path), "custom-fields", "export", str(tmp_path / "fields.xml")])
    assert (tmp_path / "fields.xml").exists()
