"""Tab state, portable report bands, and catalog-specific XML settings."""

from struct import pack
from tkinter import ttk
from unittest.mock import patch

import pytest
from test_gui_display import (
    _buttons,
    _descendants,
    _labeled_widget,
    _open_window,
    _toplevels,
    real_root,
)

from amc.application import CatalogService
from amc.gui_export_html import HtmlTemplateDialog
from amc.html_template import TemplateDraft
from amc.model import Movie
from amc.report_recovery import recover_report
from amc.storage import load

__all__ = ["real_root"]


def test_format_tabs_and_catalog_encoding(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.edit_catalog_properties()
    properties = _toplevels(real_root)[0]
    chooser = next(c for c in _descendants(properties) if isinstance(c, ttk.Combobox))
    chooser.set("latin1")
    _labeled_widget(properties, "Owner").insert(0, "Café")
    _buttons(properties)["Save"].invoke()
    target = tmp_path / "export.xml"
    site = HtmlTemplateDialog(w, str(tmp_path / "main.html"))
    site.set_draft(True, TemplateDraft("Catalog"))
    for name in ("csv", "json", "sql", "amc", "xml"):
        site.formats.select(site.panels[name])
        real_root.update()
        assert site.exports[name].scope.get() == site.scope.get()
    assert site.exports["xml"].xml_encoding.get() == "iso-8859-1"
    with (
        patch("tkinter.filedialog.asksaveasfilename", return_value=str(target)),
        patch("tkinter.messagebox.showinfo"),
        patch("tkinter.messagebox.showerror") as error,
    ):
        _buttons(site.dialog)["Export..."].invoke()
        error.assert_not_called()
    assert b"Caf\xe9" in target.read_bytes()
    assert load(target).properties.owner == "Café"
    site.formats.select(site.body)
    real_root.update()
    assert site.text(True) == "Catalog" and not (tmp_path / "main.html").exists()


@pytest.mark.parametrize("ext", ["amc", "json"])
def test_encoding_upgrade_roundtrip(tmp_path, ext):
    from amc.export_settings import catalog_xml_encoding

    path = tmp_path / ("movies." + ext)
    service = CatalogService(path)
    service.add(Movie(title="Film"))
    original = service.catalog.get(1)
    properties = service.catalog.properties
    assert catalog_xml_encoding(service.catalog.metadata) == "utf-8"
    service.set_catalog_properties(properties, xml_encoding="iso-8859-1")
    assert catalog_xml_encoding(load(path).metadata) == "iso-8859-1"
    service.undo()
    assert catalog_xml_encoding(load(path).metadata) == "utf-8"
    service.redo()
    fresh = CatalogService(path)
    assert catalog_xml_encoding(fresh.catalog.metadata) == "iso-8859-1"
    assert fresh.catalog.get(1) == original
    before = path.read_bytes()
    with pytest.raises(ValueError):
        fresh.set_catalog_properties(properties, xml_encoding="bad-codec")
    assert path.read_bytes() == before


def test_band_recovery_and_staging(real_root, tmp_path):
    def string(data):
        return pack("<H", len(data)) + data + b"\0"

    def view(y, text, kind=None):
        band = kind is not None
        record = (
            bytes([2 if band else 0, 0])
            + string(b"Band1" if band else b"Memo1")
            + pack("<4iHH18x", 10, y, 150, 20, 2, kind if band else 15)
            + string(b"")
            + b"\x01\0"
            + string(text)
            + bytes(3)
            + pack("<H", 1)
        )
        if not band:
            record += string(b"Arial") + pack("<i6xH14x", 12, 0) + string(b"")
        return record

    path = tmp_path / "bands.frf"
    path.write_bytes(
        b"\x17"
        + bytes(4)
        + string(b"printer")
        + b"\xff"
        + pack("<i24xB12x", 9, 0)
        + view(2, b"Film club")
        + view(22, b"Library")
        + view(42, b"Feature")
        + view(62, b"[FormattedTitle]")
        + view(82, b"Review [PAGE#]")
        + view(0, b"", 0)
        + view(20, b"", 2)
        + view(40, b"", 4)
        + view(60, b"", 5)
        + view(80, b"", 3)
        + view(100, b"[Year]", 16)
        + b"\xfe"
    )
    recovered = recover_report(path, ["title", "year"])
    assert recovered.columns == ["title"] and recovered.styles["title"].caption == "Feature"
    assert recovered.group == "year" and recovered.group_pages
    assert recovered.grid and recovered.numbered
    assert recovered.bands == dict(heading="Film club", header="Library", footer="Review")
    w = _open_window(real_root, tmp_path)
    w.print_preview()
    dialog = _toplevels(real_root)[0]
    with (
        patch("tkinter.filedialog.askopenfilename", return_value=str(path)),
        patch("tkinter.messagebox.askyesno", return_value=True),
    ):
        _buttons(dialog)["Load layout"].invoke()
    assert _labeled_widget(dialog, "Group by").get() == "Year"
    for action in ("Cancel", "Apply"):
        _buttons(dialog)["Report designer"].invoke()
        designer = _toplevels(dialog)[0]
        heading = next(
            c for c in _descendants(designer) if isinstance(c, ttk.Entry) and c.get() == "Film club"
        )
        assert heading.get() == "Film club"
        heading.insert("end", " edited")
        _buttons(designer)[action].invoke()
        assert _labeled_widget(dialog, "Heading").get() == (
            "Film club" if action == "Cancel" else "Film club edited"
        )


def test_preview_page_jump(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.service.add_many([Movie(title="Film") for _ in range(120)])
    w.print_preview()
    dialog = _toplevels(real_root)[0]
    _buttons(dialog)["Preview"].invoke()
    viewer = _toplevels(dialog)[0]
    jump = next(c for c in _descendants(viewer) if isinstance(c, ttk.Spinbox))
    jump.set("999")
    jump.tk.call(jump.cget("command"))
    assert _buttons(viewer)["Last"].instate(["disabled"])
    jump.set("1")
    jump.tk.call(jump.cget("command"))
    assert _buttons(viewer)["First"].instate(["disabled"])


def test_original_amc_catalog_encoding_preserves_records(tmp_path):
    import shutil
    from pathlib import Path

    from amc.export_settings import catalog_xml_encoding

    fixtures = Path(__file__).parents[1] / "fixtures"
    originals = sorted(fixtures.glob("amc-4.2.3-*/*.amc"))
    assert originals
    for original in originals:
        copy = tmp_path / original.parent.name / original.name
        copy.parent.mkdir(exist_ok=True)
        shutil.copyfile(original, copy)
        service = CatalogService(copy)
        before = service.catalog
        service.set_catalog_properties(before.properties, xml_encoding="iso-8859-1")
        reopened = load(copy)
        assert catalog_xml_encoding(reopened.metadata) == "iso-8859-1"
        assert list(reopened) == list(before)
        assert reopened.properties == before.properties
        assert (
            reopened.metadata["native"]["custom_fields"]
            == before.metadata["native"]["custom_fields"]
        )
