"""Real-display smoke tests for the desktop GUI.

Unlike the rest of `test_gui.py`, which uses `object.__new__` to bypass
`CatalogWindow.__init__` entirely and mocks every widget, these tests
construct actual Tk widget trees against a real (possibly virtual) X
display. This is the "real-display smoke run" `compatibility.md` and
`PORT_AUDIT.md` previously listed as unavailable in this project's
environment; a virtual framebuffer server (Xvfb) turned out to already be
installed, which makes it possible after all. Run under one, e.g.::

    xvfb-run -a python -m pytest tests/test_gui_display.py

These still cannot verify screen-reader behavior: Tk has no meaningful
AT-SPI bridge on X11 to exercise, and no screen reader is installed here,
so the accessibility-pass gap tracked elsewhere is unaffected by this file.

Every test skips automatically wherever no working Tk display exists (no
`DISPLAY`, no Xvfb, a Windows CI runner without a desktop session): the
`real_root` fixture attempts to create a genuine `tk.Tk()` and calls
`pytest.skip` on failure instead of erroring, so this file is safe to
collect and run anywhere the rest of the suite runs.
"""

from __future__ import annotations

import io
import sys
import tkinter as tk
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from pathlib import Path
from tkinter import ttk
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

import pytest
from PIL import Image

from amc.application import CatalogService
from amc.catalog import Catalog
from amc.gui import CatalogWindow
from amc.gui_editor import _EDIT_FIELD_GROUPS
from amc.gui_pictures import open_crop_dialog
from amc.model import Movie
from amc.preferences import load_preferences
from amc.storage import load, save, save_native, save_xml
from amc.supplementary import extra_picture, supplementary_rows


@pytest.fixture
def real_root():
    try:
        root = tk.Tk()
    except tk.TclError as error:
        pytest.skip(f"no Tk display available: {error}")
    root.geometry("900x600")
    initial_scale = root.tk.call("tk", "scaling")
    yield root
    root.tk.call("tk", "scaling", initial_scale)
    root.destroy()


def _descendants(widget: tk.Misc) -> Iterator[tk.Misc]:
    """Visit each widget path once, including when Windows Tk exposes a cycle."""
    seen = {str(widget)}
    pending = list(reversed(widget.winfo_children()))
    while pending:
        child = pending.pop()
        path = str(child)
        if path in seen:
            continue
        seen.add(path)
        yield child
        pending.extend(reversed(child.winfo_children()))


def _toplevels(widget: tk.Misc) -> list[tk.Toplevel]:
    return [child for child in _descendants(widget) if isinstance(child, tk.Toplevel)]


def _buttons(widget: tk.Misc) -> dict[str, ttk.Button]:
    return {
        child.cget("text"): child for child in _descendants(widget) if isinstance(child, ttk.Button)
    }


def _press_key(root: tk.Tk, widget: tk.Misc, key: str) -> None:
    """Let Windows finish activating the modal before delivering a single key."""
    root.update()
    assert widget.winfo_viewable()
    # A pending activation can move focus back to the owner even after
    # focus_force returns. Retry only focus acquisition, never the command.
    for _ in range(50):
        widget.focus_force()
        root.update()
        if root.focus_get() is widget:
            break
        ready = tk.BooleanVar(root)
        root.after(20, ready.set, True)
        root.wait_variable(ready)
    assert root.focus_get() is widget
    widget.event_generate(key, when="tail")
    root.update()


@pytest.mark.parametrize("scale", [1.25, 1.5])
def test_toolbar_controls_fit_a_narrow_scaled_window(
    real_root: tk.Tk, tmp_path: Path, scale: float
):
    real_root.tk.call("tk", "scaling", scale * 96 / 72)
    window = _open_window(real_root, tmp_path)
    real_root.geometry("760x650")
    real_root.update()

    from tkinter import font

    heading_font = font.nametofont("TkHeadingFont", root=real_root)
    assert window.table.column("number", "width") >= heading_font.measure("Movie number ▼")
    buttons = _buttons(window)
    for label in ("Open", "Restore", "Preferences", "Clear filters", "Add", "Redo"):
        button = buttons[label]
        assert button.winfo_ismapped(), label
        assert button.winfo_width() >= button.winfo_reqwidth(), label
        assert button.winfo_x() + button.winfo_width() <= button.master.winfo_width(), label
        assert button.winfo_y() + button.winfo_height() <= button.master.winfo_height(), label


def _comboboxes(widget: tk.Misc) -> list[ttk.Combobox]:
    return [child for child in _descendants(widget) if isinstance(child, ttk.Combobox)]


def _treeviews(widget: tk.Misc) -> list[ttk.Treeview]:
    return [child for child in _descendants(widget) if isinstance(child, ttk.Treeview)]


def _labeled_widget(container: tk.Misc, label_text: str) -> tk.Widget:
    """Find the field widget paired with a Label with this exact text,
    matching the edit dialog's one-Label-one-field layout without
    depending on field order, count, or which group frame the pair lives
    in. The dialog groups fields into several LabelFrames (each with its
    own independent row numbering) and, in landscape mode, packs more than
    one label/field pair on the same row at different columns — so a pair
    is identified by (immediate parent, row), matching the label to the
    nearest field at a greater column in that same row. A field widget can
    be a plain Entry, a multi-line Text, or (for Picture) a composite
    Frame wrapping an Entry and its buttons — anything grid-managed in
    that row that is not itself a Label is a candidate."""
    labels_by_row: dict[tuple[int, int], list[tuple[int, str]]] = {}
    widgets_by_row: dict[tuple[int, int], list[tuple[int, tk.Widget]]] = {}

    def walk(widget: tk.Misc) -> None:
        for child in widget.winfo_children():
            info = child.grid_info()
            if info:
                key = (id(widget), info["row"])
                if isinstance(child, ttk.Label):
                    labels_by_row.setdefault(key, []).append((info["column"], child.cget("text")))
                else:
                    widgets_by_row.setdefault(key, []).append((info["column"], child))
            walk(child)

    walk(container)
    for key, labels in labels_by_row.items():
        for column, text in labels:
            if text != label_text:
                continue
            candidates = sorted(
                (c for c in widgets_by_row.get(key, []) if c[0] > column), key=lambda c: c[0]
            )
            if candidates:
                return candidates[0][1]
    raise LookupError(f"no field found for label {label_text!r}")


def _labeled_entry(container: tk.Misc, label_text: str) -> ttk.Entry:
    widget = _labeled_widget(container, label_text)
    assert isinstance(widget, ttk.Entry)
    return widget


def _chosen_extra(window: CatalogWindow) -> str:
    """Return the titles of the selected Extras as the list shows them."""
    return ", ".join(str(window.extra_list.set(item, "title")) for item in window.selected_extras())


def _png_bytes(size: tuple[int, int] = (40, 30)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, "red").save(buffer, format="PNG")
    return buffer.getvalue()


def _open_window(real_root: tk.Tk, tmp_path: Path) -> CatalogWindow:
    catalog_path = tmp_path / "catalog.json"
    save(
        Catalog([Movie(number=1, title="Alien", year=1979, director="Scott")]),
        catalog_path,
    )
    window = CatalogWindow(real_root, catalog_path, preferences_path=tmp_path / "prefs.json")
    real_root.update_idletasks()
    real_root.update()
    return window


def _menu_labels(menu: tk.Menu) -> list[str]:
    end = menu.index("end")
    if end is None:
        return []
    return [
        "---" if menu.type(index) == "separator" else menu.entrycget(index, "label")
        for index in range(end + 1)
    ]


def test_script_manager_discovers_updates_and_applies_only_after_preview(
    real_root: tk.Tk, tmp_path: Path, monkeypatch
):
    bundled = tmp_path / "bundled"
    bundled.mkdir()
    monkeypatch.setattr("amc.gui_scripts.BUNDLED_SCRIPTS", bundled)
    (bundled / "maintenance.ifs").write_text(
        "begin SetField(fieldComments, 'Bundled'); end.", encoding="utf-8"
    )
    scripts = tmp_path / "Scripts"
    scripts.mkdir()
    custom = scripts / "custom.ifs"
    custom.write_text("begin SetField(fieldComments, 'Original'); end.", encoding="utf-8")
    window = _open_window(real_root, tmp_path)
    window.table.selection_set(window.table.get_children()[0])
    window.run_catalog_script()
    (dialog,) = _toplevels(real_root)
    picker = next(widget for widget in _descendants(dialog) if isinstance(widget, ttk.Combobox))
    assert picker.cget("values") == ("maintenance.ifs — Bundled", "custom.ifs — Scripts")
    picker.current(1)
    picker.event_generate("<<ComboboxSelected>>")
    real_root.update()
    buttons = _buttons(dialog)
    buttons["Preview"].invoke()
    results = next(widget for widget in _descendants(dialog) if isinstance(widget, tk.Text))
    assert "After: Original" in results.get("1.0", "end")
    assert load(window.path).get(1).comments == ""
    custom.write_text("begin SetField(fieldComments, 'Updated'); end.", encoding="utf-8")
    buttons["Preview"].invoke()
    assert "After: Updated" in results.get("1.0", "end")
    buttons["Apply"].invoke()
    assert load(window.path).get(1).comments == "Updated"


def test_script_manager_previews_batch_and_undoes_it_in_one_step(
    real_root: tk.Tk, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    scripts = tmp_path / "bundled"
    scripts.mkdir()
    monkeypatch.setattr("amc.gui_scripts.BUNDLED_SCRIPTS", scripts)
    (scripts / "batch.ifs").write_text(
        "begin SetField(fieldComments, 'Reviewed'); end.", encoding="utf-8"
    )
    window = _open_window(real_root, tmp_path)
    window.service.add(Movie(title="Arrival"))
    window.service.add(Movie(title="Moon"))
    window.refresh()
    window.table.selection_set("1", "3")
    window.run_catalog_script()
    dialog = _toplevels(real_root)[0]
    buttons = _buttons(dialog)
    buttons["Preview"].invoke()
    results = next(widget for widget in _descendants(dialog) if isinstance(widget, tk.Text))
    assert "2 to change · 0 unchanged · 0 failed" in results.get("1.0", "end")
    assert [movie.comments for movie in load(window.path)] == ["", "", ""]
    buttons["Apply"].invoke()
    assert [movie.comments for movie in load(window.path)] == ["Reviewed", "", "Reviewed"]
    assert "Updated 2 of 2 selected." in window.status.cget("text")
    window.service.undo()
    assert [movie.comments for movie in load(window.path)] == ["", "", ""]


def test_script_editor_installs_user_copy_and_preserves_backup_on_update(
    real_root: tk.Tk, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    bundled = tmp_path / "bundled"
    bundled.mkdir()
    monkeypatch.setattr("amc.gui_scripts.BUNDLED_SCRIPTS", bundled)
    original = b"begin SetField(fieldComments, 'Bundled'); end."
    edited = "begin SetField(fieldComments, 'Edited'); end."
    updated = b"uses Helper; begin SetField(fieldComments, RevisionText); end."
    companion = b"unit Helper; const RevisionText='Updated'; end."
    filename = "sample.ifs"
    (bundled / filename).write_bytes(original)
    window = _open_window(real_root, tmp_path)
    window.table.selection_set("1")
    window.run_catalog_script()
    manager = _toplevels(real_root)[0]
    _buttons(manager)["Edit Script…"].invoke()
    editor = next(
        dialog for dialog in _toplevels(real_root) if dialog.title().startswith("Edit Script")
    )
    code = next(widget for widget in _descendants(editor) if isinstance(widget, tk.Text))
    code.delete("1.0", "end")
    code.insert("1.0", edited)
    _buttons(editor)["Save User Copy"].invoke()
    user_script = tmp_path / "Scripts" / filename
    assert user_script.read_text(encoding="utf-8") == edited
    assert (bundled / filename).read_bytes() == original

    def review(dialog):
        diff = next(item for item in dialog.winfo_children() if isinstance(item, tk.Text))
        assert "-" + edited in diff.get("1.0", "end")
        assert "+" + updated.decode() in diff.get("1.0", "end")
        _buttons(dialog)[decision].invoke()

    decision = "Cancel"
    with (
        patch.object(tk.Toplevel, "wait_window", review),
        patch("amc.gui_scripts.download_script_update", return_value=updated),
        patch("amc.gui_scripts.PublisherUnits.download", return_value=companion),
        patch("amc.gui.messagebox.askyesno", return_value=True),
    ):
        _buttons(manager)["Check for Update…"].invoke()
    assert user_script.read_text(encoding="utf-8") == edited
    assert not (user_script.parent / ".amc-script-units").exists()
    decision = "Install Script Revision"
    with (
        patch.object(tk.Toplevel, "wait_window", review),
        patch("amc.gui_scripts.download_script_update", return_value=updated) as download,
        patch("amc.gui_scripts.PublisherUnits.download", return_value=companion) as unit_download,
        patch("amc.gui.messagebox.askyesno", return_value=True),
    ):
        _buttons(manager)["Check for Update…"].invoke()
    download.assert_called_once_with(filename)
    unit_download.assert_called_once_with("helper")
    assert user_script.read_bytes() == updated
    from amc.script_runtime import preview_catalog_script

    assert preview_catalog_script(user_script, Movie()).movie.comments == "Updated"
    assert user_script.with_suffix(".ifs.bak").read_text(encoding="utf-8") == edited
    with (
        patch("amc.gui_scripts.download_script_update", return_value=b"begin broken("),
        patch("amc.gui.messagebox.askyesno", return_value=True),
        patch("amc.gui.messagebox.showerror") as error,
    ):
        _buttons(manager)["Check for Update…"].invoke()
    error.assert_called_once()
    assert user_script.read_bytes() == updated
    assert user_script.with_suffix(".ifs.bak").read_text(encoding="utf-8") == edited

    _buttons(manager)["Edit Script…"].invoke()
    editor = next(d for d in _toplevels(real_root) if d.title().startswith("Edit Script"))
    code = next(widget for widget in _descendants(editor) if isinstance(widget, tk.Text))
    code.insert("end", " ")
    with patch("amc.gui.messagebox.showerror") as show_error:
        _buttons(editor)["Save Script"].invoke()
    show_error.assert_not_called()
    assert user_script.read_bytes() == updated + b" "


def test_script_manager_cancel_button_discards_pending_preview(
    real_root: tk.Tk, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    scripts = tmp_path / "bundled"
    scripts.mkdir()
    monkeypatch.setattr("amc.gui_scripts.BUNDLED_SCRIPTS", scripts)
    (scripts / "batch.ifs").write_text(
        "begin SetField(fieldComments, 'Reviewed'); end.", encoding="utf-8"
    )
    window = _open_window(real_root, tmp_path)
    window.table.selection_set("1")
    window.run_catalog_script()
    manager = _toplevels(real_root)[0]
    manager.after(0, lambda: _buttons(manager)["Cancel Preview"].invoke())
    _buttons(manager)["Preview"].invoke()
    results = next(widget for widget in _descendants(manager) if isinstance(widget, tk.Text))
    assert "Preview cancelled." in results.get("1.0", "end")
    assert _buttons(manager)["Apply"].instate(["disabled"])
    assert load(window.path).get(1).comments == ""


def test_recent_catalogs_reopen_and_clear(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    initial = window.path
    alternate = tmp_path / "other.json"
    save(Catalog([Movie(title="Moon")]), alternate)
    with patch("amc.gui.filedialog.askopenfilename", side_effect=[str(alternate), str(initial)]):
        window.open_catalog()
        window.open_catalog()
    assert _menu_labels(window.recent_catalog_menu)[:2] == [str(initial), str(alternate)]
    window.recent_catalog_menu.invoke(1)
    assert window.path == alternate
    assert _menu_labels(window.recent_catalog_menu)[:2] == [str(alternate), str(initial)]
    window.destroy()

    reopened = CatalogWindow(real_root, initial, preferences_path=tmp_path / "prefs.json")
    assert _menu_labels(reopened.recent_catalog_menu)[:2] == [str(alternate), str(initial)]
    reopened.recent_catalog_menu.invoke("Clear Recent Catalogs")
    assert _menu_labels(reopened.recent_catalog_menu) == ["No recent catalogs"]
    assert alternate.exists()


def test_movie_navigation_respects_visible_results(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    window.service.add(Movie(title="Arrival"))
    window.service.add(Movie(title="Moon"))
    window.refresh()
    with patch("tkinter.simpledialog.askinteger", return_value=2):
        window.go_to_movie_number()
    assert window.table.selection() == ("2",)
    window.search_text.set("Moon")
    with (
        patch("tkinter.simpledialog.askinteger", return_value=2),
        patch("amc.gui.messagebox.showinfo") as info,
    ):
        window.go_to_movie_number()
    info.assert_called_once()
    window.select_random_movie()
    assert window.table.selection() == ("3",)
    window.search_text.set("Arrival")
    window.select_current_results()
    window.set_selection_checked(True)
    assert [movie.checked for movie in window.service.catalog] == [False, True, False]
    window.set_selection_checked(False)
    assert not any(movie.checked for movie in window.service.catalog)


def test_main_window_renders_with_expected_controls(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)

    assert window.winfo_viewable()
    assert len(window.table.get_children()) == 1
    assert set(window.action_buttons) >= {
        "Add",
        "Edit",
        "Remove",
        "Set Pictures",
        "Assign Pictures",
        "Clear Pictures",
        "Undo",
        "Redo",
    }


def test_main_window_displays_linked_poster_from_amc_named_subfolder(
    real_root: tk.Tk, tmp_path: Path
):
    catalog_path = tmp_path / "RPlex_Mov.amc"
    # JSON is used only to construct the window cheaply; picture resolution is
    # driven by the catalog path and stored Movie value exactly as for native AMC.
    catalog_path.write_text(
        '{"version":1,"movies":[{"number":10,"title":"Life Itself",'
        '"picture":"RPlex_Mov.amc_pics\\\\RPlex_Mov_10.jpg"}]}',
        encoding="utf-8",
    )
    poster = tmp_path / "RPlex_Mov.amc_pics" / "RPlex_Mov_10.jpg"
    poster.parent.mkdir()
    Image.new("RGB", (40, 60), "red").save(poster)

    window = CatalogWindow(real_root, catalog_path, preferences_path=tmp_path / "prefs.json")
    window.table.selection_set("10")
    window.selection_changed()
    real_root.update_idletasks()

    assert window.poster_image is not None
    assert window.poster.cget("text") == ""


def test_html_layout_maps_a_real_tkinterweb_widget_and_renders_the_selection(
    real_root: tk.Tk, tmp_path: Path
):
    """Proves the real reason for adopting tkinterweb (ADR-0009): a genuine
    HtmlFrame constructs and packs correctly inside this app's own real
    widget tree under Xvfb, and switching to the HTML layout renders the
    selected movie through the chosen Individual template end to end. Only
    the final `load_html` browser-render call is spied, so the rendering
    pipeline in between (`amc.html_template.render_individual_template`)
    still runs for real."""
    template = tmp_path / "individual.html"
    template.write_text(
        "<html><body><h1>$$ITEM_FORMATTEDTITLE</h1></body></html>", encoding="utf-8"
    )
    window = _open_window(real_root, tmp_path)
    window.table.selection_set(window.table.get_children()[0])
    window.html_preview_template = str(template)

    with patch.object(window.html_view, "load_html") as load_html:
        window.layout.set("HTML")
        window._layout_changed()
        real_root.update()

    assert window.html_view.winfo_ismapped()
    rendered = load_html.call_args.args[0]
    assert "Alien" in rendered

    with patch.object(window.html_view, "load_html") as load_html:
        window.use_builtin_html_template()
        assert "<article" in load_html.call_args.args[0]
        assert "Alien" in load_html.call_args.args[0]


def test_main_window_toolbar_only_shows_the_tightest_edit_loop(real_root: tk.Tk, tmp_path: Path):
    """Every action still exists (test_main_window_renders_with_expected_controls,
    and the menu bar below), but the visible toolbar row is limited to the
    add/edit/remove/toggle/undo/redo loop, not all 16 actions at once."""
    window = _open_window(real_root, tmp_path)

    visible = [
        button.cget("text") for button in window.action_buttons.values() if button.winfo_ismapped()
    ]
    assert set(visible) == {"Add", "Edit", "Remove", "Toggle Checked", "Undo", "Redo"}


@pytest.mark.parametrize("extension", ["amc", "xml"])
def test_edit_catalog_properties_preserves_imported_metadata(
    real_root: tk.Tk, tmp_path: Path, extension: str
):
    fixture = Path(__file__).parents[1] / "fixtures" / "amc-4.2.3-expanded"
    source = fixture / f"expanded.{extension}"
    path = tmp_path / "working.json"
    original = load(source)
    save(original, path)
    window = CatalogWindow(real_root, path, preferences_path=tmp_path / "prefs.json")
    file_menu = real_root.nametowidget(window.menubar.entrycget(0, "menu"))
    file_menu.invoke(_menu_labels(file_menu).index("Catalog Properties..."))
    dialog = next(item for item in _toplevels(real_root) if item.title() == "Catalog Properties")

    owner = _labeled_entry(dialog, "Owner")
    assert owner.get() == original.properties.owner
    for label, value in (
        ("Owner", "Café Archive"),
        ("Email", "owner@example.test"),
        ("Website", "https://example.test"),
    ):
        entry = _labeled_entry(dialog, label)
        entry.delete(0, tk.END)
        entry.insert(0, value)
    description = _labeled_widget(dialog, "Description")
    assert isinstance(description, tk.Text)
    description.delete("1.0", tk.END)
    description.insert("1.0", "Private collection\nFilm club")
    _buttons(dialog)["Save"].invoke()

    updated = load(path)
    namespace = "native" if extension == "amc" else "amc_xml"
    assert (
        updated.metadata[namespace]["custom_fields"]
        == original.metadata[namespace]["custom_fields"]
    )
    assert updated.get(1) == original.get(1)
    assert updated.properties.owner == "Café Archive"
    native = tmp_path / "export.amc"
    xml = tmp_path / "export.xml"
    save_native(updated, native)
    save_xml(updated, xml)
    assert load(native).properties == load(xml).properties == updated.properties

    window.undo()
    assert load(path).properties == original.properties
    window.redo()
    assert load(path).properties == updated.properties


@pytest.mark.parametrize("extension", ["amc", "xml"])
def test_edit_custom_definition_preserves_tags_and_imported_movie_values(
    real_root: tk.Tk, tmp_path: Path, extension: str
):
    fixture = Path(__file__).parents[1] / "fixtures" / "amc-4.2.3-expanded"
    original = load(fixture / f"expanded.{extension}")
    path = tmp_path / "working.json"
    save(original, path)
    window = CatalogWindow(real_root, path, preferences_path=tmp_path / "prefs.json")
    window.table.selection_set("1")
    real_root.update()
    file_menu = real_root.nametowidget(window.menubar.entrycget(0, "menu"))
    file_menu.invoke(_menu_labels(file_menu).index("Custom Field Definitions..."))
    dialog = next(
        item for item in _toplevels(real_root) if item.title() == "Custom Field Definitions"
    )
    name = _labeled_entry(dialog, "Display name")
    choices = _labeled_widget(dialog, "List choices\n(one per line)")
    assert isinstance(choices, tk.Text)
    assert name.get() == "Review choice"
    assert choices.get("1.0", "end-1c") == "First\nSecond\nCafé"
    name.delete(0, tk.END)
    name.insert(0, "Review status")
    choices.delete("1.0", tk.END)
    choices.insert("1.0", "Second\nFirst\nNew")
    _buttons(dialog)["Save"].invoke()
    real_root.update()

    updated = load(path)
    namespace = "native" if extension == "amc" else "amc_xml"
    definitions = updated.metadata[namespace]["custom_fields"]
    original_definitions = original.metadata[namespace]["custom_fields"]
    assert definitions == [
        {
            **original_definitions[0],
            "name": "Review status",
            "list_values": ["Second", "First", "New"],
        },
        *original_definitions[1:],
    ]
    assert [movie.to_dict() for movie in updated] == [movie.to_dict() for movie in original]

    window.edit()
    editor = next(item for item in _toplevels(real_root) if item.title() == "Edit movie")
    dropdown = _labeled_widget(editor, "Review status")
    assert isinstance(dropdown, ttk.Combobox)
    assert dropdown.get() == "Café"
    assert tuple(dropdown.cget("values")) == ("", "Second", "First", "New", "Café")
    _buttons(editor)["Cancel"].invoke()

    native, xml = tmp_path / "export.amc", tmp_path / "export.xml"
    save_native(updated, native)
    save_xml(updated, xml)
    for exported, key in ((native, "native"), (xml, "amc_xml")):
        field = load(exported).metadata[key]["custom_fields"][0]
        assert field["tag"] == original_definitions[0]["tag"]
        assert field["name"] == "Review status"
        assert field["list_values"] == ["Second", "First", "New"]
    window.undo()
    assert load(path).metadata == original.metadata


@pytest.mark.parametrize("extension", ["amc", "xml"])
def test_add_custom_field_preserves_existing_values_and_exports(
    real_root: tk.Tk, tmp_path: Path, extension: str
):
    fixture = Path(__file__).parents[1] / "fixtures" / "amc-4.2.3-expanded"
    original = load(fixture / f"expanded.{extension}")
    path = tmp_path / "working.json"
    save(original, path)
    window = CatalogWindow(real_root, path, preferences_path=tmp_path / "prefs.json")
    window.table.selection_set("1")
    real_root.update()
    file_menu = real_root.nametowidget(window.menubar.entrycget(0, "menu"))
    file_menu.invoke(_menu_labels(file_menu).index("Add Custom Field..."))
    dialog = next(item for item in _toplevels(real_root) if item.title() == "Add Custom Field")
    _labeled_entry(dialog, "Tag").insert(0, "ShelfNumber")
    _labeled_entry(dialog, "Display name").insert(0, "Shelf number")
    kind = _labeled_widget(dialog, "Type")
    assert isinstance(kind, ttk.Combobox)
    kind.set("Integer")
    _buttons(dialog)["Add"].invoke()
    real_root.update()

    added = load(path)
    namespace = "native" if extension == "amc" else "amc_xml"
    definitions = added.metadata[namespace]["custom_fields"]
    assert definitions[:-1] == original.metadata[namespace]["custom_fields"]
    assert definitions[-1] == {
        "tag": "ShelfNumber",
        "name": "Shelf number",
        "field_type": "ftInteger",
    }
    window.edit()
    edit = next(item for item in _toplevels(real_root) if item.title() == "Edit movie")
    _labeled_entry(edit, "Shelf number").insert(0, "42")
    _buttons(edit)["Save"].invoke()
    saved = load(path)
    native = tmp_path / "export.amc"
    xml = tmp_path / "export.xml"
    save_native(saved, native)
    save_xml(saved, xml)

    for exported in (native, xml):
        definition = load(exported).metadata["native" if exported == native else "amc_xml"][
            "custom_fields"
        ][-1]
        assert definition["tag"] == "ShelfNumber"
    native_movie = load(native).get(1)
    original_native = load(fixture / "expanded.amc").get(1)
    assert native_movie.extras["native_custom_values"] == [
        *original_native.extras["native_custom_values"],
        {"tag": "ShelfNumber", "value": "42"},
    ]
    section = ET.parse(xml).find(".//Movie[@Number='1']/CustomFields")
    assert section is not None and section.get("ShelfNumber") == "42"

    window.undo()
    assert load(path).metadata == added.metadata
    window.undo()
    assert load(path).metadata == original.metadata


def test_catalog_properties_are_viewable_in_read_only_import(real_root: tk.Tk, tmp_path: Path):
    fixture = Path(__file__).parents[1] / "fixtures" / "amc-4.2.3-expanded" / "expanded.xml"
    window = CatalogWindow(real_root, fixture, preferences_path=tmp_path / "prefs.json")
    window.edit_catalog_properties()
    dialog = next(item for item in _toplevels(real_root) if item.title() == "Catalog Properties")
    assert _labeled_entry(dialog, "Owner").instate(["readonly"])
    assert "Save" not in _buttons(dialog)
    _buttons(dialog)["Close"].invoke()


def test_main_window_has_a_grouped_menu_bar(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)

    menubar = window.menubar
    top_level = [menubar.entrycget(i, "label") for i in range(menubar.index("end") + 1)]
    assert top_level == ["File", "Edit", "Movie", "Tools", "View", "Help"]

    file_menu = real_root.nametowidget(menubar.entrycget(0, "menu"))
    assert "Open Catalog..." in _menu_labels(file_menu)
    assert "Export HTML Template..." in _menu_labels(file_menu)
    assert "Exit" in _menu_labels(file_menu)

    movie_menu = real_root.nametowidget(menubar.entrycget(2, "menu"))
    assert {"Loan Out...", "Set Pictures...", "Renumber"} <= set(_menu_labels(movie_menu))

    tools_menu = real_root.nametowidget(menubar.entrycget(3, "menu"))
    assert _menu_labels(tools_menu) == [
        "Statistics...",
        "Collection Insights...",
        "Rescan Media...",
        "Smart Collections...",
        "Script Sources...",
        "Selective Rollback...",
        "Sync from Catalog...",
        "Three-Way Sync...",
        "Clean Selection...",
        "Duplicates...",
        "Review Duplicates...",
        "Catalog Health...",
        "---",
        "Choose HTML Preview Template...",
        "Use Built-in Movie Card",
    ]


def test_movie_columns_menu_preserves_selection_and_saves_visibility(
    real_root: tk.Tk, tmp_path: Path
):
    from amc.preferences import load_preferences

    window = _open_window(real_root, tmp_path)
    window.table.selection_set(window.table.get_children()[0])
    selected_rows = window.table.selection()
    view_menu = real_root.nametowidget(window.menubar.entrycget("View", "menu"))
    columns_menu = real_root.nametowidget(view_menu.entrycget("Movie Columns", "menu"))

    columns_menu.invoke("Director")

    assert "director" not in window.table["displaycolumns"]
    assert window.table.selection() == selected_rows
    assert load_preferences(window.preferences_path).hidden_movie_columns == ("director",)

    columns_menu.invoke("Director")

    assert "director" in window.table["displaycolumns"]
    assert load_preferences(window.preferences_path).hidden_movie_columns == ()


def test_catalog_split_resizes_movie_list_and_preserves_selection(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    window.table.selection_set("1")
    panes = window.catalog_panes
    before = window.table.winfo_height()
    window.view_menu.invoke("Give Preview More Space")
    real_root.update()

    assert window.table.winfo_height() < before
    assert window.table.selection() == ("1",)

    window.layout.set("Table")
    window.apply_layout()
    real_root.update()

    assert len(panes.panes()) == 1
    assert window.view_menu.entrycget("Give Preview More Space", "state") == "disabled"
    assert window.table.winfo_height() > before
    assert window.table.selection() == ("1",)

    window.layout.set("Details")
    window.apply_layout()
    real_root.update()

    assert panes.panes()[-1] == str(window.details_frame)
    assert window.view_menu.entrycget("Give Preview More Space", "state") == "normal"
    assert window.details_tabs.winfo_ismapped()
    assert window.table.selection() == ("1",)


def test_desktop_column_layout_reopens_with_saved_settings(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    window.view_menu.invoke("Arrange Movie Columns...")
    dialog = next(item for item in _toplevels(real_root) if item.title() == "Arrange movie columns")
    _buttons(dialog)["Move down"].invoke()
    _buttons(dialog)["Apply"].invoke()
    window.table.column("year", width=104)
    window._resizing_movie_column = True
    window._finish_movie_column_resize(tk.Event())
    window.sort("year")
    window.sort("year")
    window.destroy()

    reopened = CatalogWindow(
        real_root, tmp_path / "catalog.json", preferences_path=tmp_path / "prefs.json"
    )
    real_root.update()
    assert tuple(reopened.table["displaycolumns"])[:2] == ("title", "number")
    assert reopened.table.column("year", "width") == 104
    assert reopened.table.heading("year", "text") == "Year ▼"


def test_compact_toolbar_keeps_file_actions_and_reopens_compact(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    window.view_menu.invoke("Show File Toolbar")
    real_root.update()
    assert not window.file_toolbar.winfo_ismapped()
    file_menu = real_root.nametowidget(window.menubar.entrycget("File", "menu"))
    assert "Open Catalog..." in _menu_labels(file_menu)
    assert window.search_entry.winfo_ismapped()
    window.destroy()

    reopened = CatalogWindow(
        real_root, tmp_path / "catalog.json", preferences_path=tmp_path / "prefs.json"
    )
    real_root.update()
    assert not reopened.file_toolbar.winfo_ismapped()
    reopened.view_menu.invoke("Show File Toolbar")
    real_root.update()
    assert reopened.file_toolbar.winfo_ismapped()


def test_desktop_toolbars_and_status_toggle_independently_and_reopen(
    real_root: tk.Tk, tmp_path: Path
):
    window = _open_window(real_root, tmp_path)
    window.details_tabs.select(2)
    real_root.update()
    assert window.action_buttons["Add"].cget("image")
    assert window.add_extra_button.cget("image")
    assert window.extras_toolbar.winfo_ismapped()
    assert not window.picture_toolbar.winfo_ismapped()

    for label in (
        "Show Picture Toolbar",
        "Show Movie Toolbar",
        "Show Extras Toolbar",
        "Show Status Bar",
    ):
        window.view_menu.invoke(label)
    real_root.update()
    assert window.picture_toolbar.winfo_ismapped()
    assert window.action_buttons["Set Pictures"].cget("image")
    assert not window.movie_toolbar.winfo_ismapped()
    assert not window.extras_toolbar.winfo_ismapped()
    assert not window.status.winfo_ismapped()
    assert window.file_toolbar.winfo_ismapped()
    window.destroy()

    reopened = CatalogWindow(
        real_root, tmp_path / "catalog.json", preferences_path=tmp_path / "prefs.json"
    )
    reopened.details_tabs.select(2)
    real_root.update()
    assert reopened.picture_toolbar.winfo_ismapped()
    assert not reopened.movie_toolbar.winfo_ismapped()
    assert not reopened.extras_toolbar.winfo_ismapped()
    assert not reopened.status.winfo_ismapped()


def test_toolbar_customization_and_icon_theme_persist(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    window.view_menu.invoke("Customize Toolbars...")
    dialog = _toplevels(real_root)[0]
    area, available = _comboboxes(dialog)
    area.set("Movie")
    area.event_generate("<<ComboboxSelected>>")
    _buttons(dialog)["Move down"].invoke()
    _buttons(dialog)["Remove"].invoke()
    available.set("Loan Out")
    _buttons(dialog)["Add"].invoke()
    _buttons(dialog)["Apply"].invoke()
    theme = real_root.nametowidget(window.view_menu.entrycget("Toolbar Icon Theme", "menu"))
    theme.invoke("Text only")
    real_root.update()
    assert not window.action_buttons["Add"].winfo_ismapped()
    assert window.action_buttons["Loan Out"].winfo_ismapped()
    assert not window.action_buttons["Edit"].cget("image")
    window.destroy()

    reopened = CatalogWindow(
        real_root, tmp_path / "catalog.json", preferences_path=tmp_path / "prefs.json"
    )
    real_root.update()
    assert not reopened.action_buttons["Add"].winfo_ismapped()
    assert reopened.action_buttons["Loan Out"].winfo_ismapped()
    assert reopened.icon_theme.get() == "Text only"
    theme = real_root.nametowidget(reopened.view_menu.entrycget("Toolbar Icon Theme", "menu"))
    theme.invoke("Color")
    assert reopened.action_buttons["Edit"].cget("image")


def test_thumbnail_layout_filters_paginates_and_keeps_movie_selection(
    real_root: tk.Tk, tmp_path: Path
):
    window = _open_window(real_root, tmp_path)
    window.service.add_many(Movie(title=f"Movie {number:02}") for number in range(2, 27))
    poster = tmp_path / "linked.png"
    poster.write_bytes(_png_bytes())
    window.service.set_picture(1, poster)
    window.service.upload_picture(2, _png_bytes(), embed=True)
    window.layout.set("Thumbnails")
    window._layout_changed()
    window.refresh()
    real_root.update()
    assert window.thumbnail_view.winfo_ismapped()
    assert not window.table.winfo_ismapped()
    assert len(window._thumbnail_buttons) == 24
    assert window._thumbnail_buttons["1"].cget("text") == "Alien"
    assert window._thumbnail_buttons["2"].cget("text") == "Movie 02"
    assert "No poster" in window._thumbnail_buttons["3"].cget("text")
    window.thumbnail_canvas.yview_moveto(0.5)
    real_root.update()
    offset = window.thumbnail_canvas.yview()[0]
    assert offset > 0
    window._thumbnail_buttons["13"].invoke()
    window.set_selection_checked(True)
    real_root.update()
    assert window.thumbnail_canvas.yview()[0] == pytest.approx(offset, abs=0.01)
    window.undo()
    real_root.update()
    assert window.thumbnail_canvas.yview()[0] == pytest.approx(offset, abs=0.01)
    window.thumbnail_next.invoke()
    assert window.thumbnail_canvas.yview()[0] == 0
    assert list(window._thumbnail_buttons) == ["25", "26"]
    window._thumbnail_buttons["26"].invoke()
    assert window.selected().number == 26

    window.search_text.set("Movie 26")
    assert list(window._thumbnail_buttons) == ["26"]
    window.layout.set("Details")
    window._layout_changed()
    assert window.table.selection() == ("26",)


def test_native_color_tags_and_grid_settings(real_root: tk.Tk, tmp_path: Path):
    path = tmp_path / "movies.amc"
    service = CatalogService(path)
    service.add(Movie(title="Alien"))
    service.add(Movie(title="Moon"))
    window = CatalogWindow(real_root, path, preferences_path=tmp_path / "prefs.json")
    window.table.selection_set("1", "2")
    window.set_selection_color_tag(1)
    assert [movie.color_tag for movie in load(path)] == [1, 1]
    assert window.table.item("1", "tags") == ("color-1",)
    window.view_menu.invoke("Grid Settings...")
    dialog = _toplevels(real_root)[0]
    density, size = _comboboxes(dialog)
    density.set("Spacious")
    size.set("Large")
    checkbox = next(
        widget for widget in _descendants(dialog) if isinstance(widget, ttk.Checkbutton)
    )
    checkbox.invoke()
    _buttons(dialog)["Apply"].invoke()
    assert window.table.item("1", "tags") == ""
    assert window._preferences.thumbnail_size == "Large"
    assert window._preferences.grid_density == "Spacious"
    window.service.undo()
    assert [movie.color_tag for movie in load(path)] == [0, 0]


def test_multi_field_sort_persists_without_reordering_the_catalog(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    window.service.add(Movie(title="Zeta", year=2009))
    window.service.add(Movie(title="Alpha", year=2009))
    window.refresh()
    window.view_menu.invoke("Sort Movies...")
    dialog = _toplevels(real_root)[0]
    primary, secondary, _ = _comboboxes(dialog)
    primary.set("Year")
    checkboxes = [widget for widget in _descendants(dialog) if isinstance(widget, ttk.Checkbutton)]
    checkboxes[0].invoke()
    secondary.set("Title")
    _buttons(dialog)["Apply"].invoke()
    assert window.table.get_children() == ("3", "2", "1")
    assert [movie.number for movie in load(window.path)] == [1, 2, 3]
    window.destroy()
    reopened = CatalogWindow(
        real_root, tmp_path / "catalog.json", preferences_path=tmp_path / "prefs.json"
    )
    assert reopened.table.get_children() == ("3", "2", "1")


def test_grouped_browsing_counts_multivalue_categories_within_search(
    real_root: tk.Tk, tmp_path: Path
):
    window = _open_window(real_root, tmp_path)
    window.service.replace(1, Movie(title="Alien", category="Sci-fi, Horror, Sci-fi"))
    window.service.add(Movie(title="Arrival", category="Sci-fi"))
    window.service.add(Movie(title="Moon"))
    window.refresh()
    window.table.selection_set("1")

    window.group_field_picker.set("Category")
    window.group_field_picker.event_generate("<<ComboboxSelected>>")
    assert tuple(window.group_picker["values"]) == (
        "All groups (3)",
        "Horror (1)",
        "Sci-fi (2)",
        "(No value) (1)",
    )
    window.group_picker.current(2)
    window.group_picker.event_generate("<<ComboboxSelected>>")
    assert window.table.get_children() == ("1", "2")
    assert window.table.selection() == ("1",)

    window.search_text.set("Moon")
    assert window.group_picker.get() == "Sci-fi (0)"
    assert window.table.get_children() == ()

    window.clear_filters()
    assert window.table.get_children() == ("1", "2", "3")
    assert window.group_field.get() == "None"


@pytest.mark.parametrize(
    ("field", "group"), [("Director", "Scott"), ("Year", "1979"), ("Borrower", "Sam")]
)
def test_grouped_browsing_respects_view_filter(
    real_root: tk.Tk, tmp_path: Path, field: str, group: str
):
    window = _open_window(real_root, tmp_path)
    window.service.replace(1, Movie(title="Alien", year=1979, director="Scott", borrower="Sam"))
    window.service.add(Movie(title="Moon", year=2009))
    window.view_filter.set("Loaned")
    window.group_field_picker.set(field)
    window.group_field_picker.event_generate("<<ComboboxSelected>>")
    assert tuple(window.group_picker["values"]) == ("All groups (1)", f"{group} (1)")
    window.group_picker.current(1)
    window.group_picker.event_generate("<<ComboboxSelected>>")
    assert window.table.get_children() == ("1",)


def test_menu_bar_disabled_state_tracks_selection_like_the_toolbar(
    real_root: tk.Tk, tmp_path: Path
):
    window = _open_window(real_root, tmp_path)
    edit_menu = real_root.nametowidget(window.menubar.entrycget(1, "menu"))
    remove_index = next(
        i
        for i in range(edit_menu.index("end") + 1)
        if edit_menu.type(i) != "separator" and edit_menu.entrycget(i, "label") == "Remove Movie"
    )
    assert edit_menu.entrycget(remove_index, "state") == "disabled"

    window.selected_movies = lambda: [next(iter(window.service.catalog))]
    window.selection_changed()

    assert edit_menu.entrycget(remove_index, "state") == "normal"
    assert str(window.action_buttons["Remove"].cget("state")) == "normal"


def test_menu_command_opens_the_add_movie_dialog(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    edit_menu = real_root.nametowidget(window.menubar.entrycget(1, "menu"))
    add_index = next(
        i
        for i in range(edit_menu.index("end") + 1)
        if edit_menu.type(i) != "separator" and edit_menu.entrycget(i, "label") == "Add Movie"
    )

    edit_menu.invoke(add_index)
    real_root.update_idletasks()
    real_root.update()

    dialogs = [item for item in _toplevels(real_root) if item.title() == "Add movie"]
    assert len(dialogs) == 1
    dialogs[0].destroy()


def test_search_shortcuts_move_focus_between_search_and_table(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    window.table.focus_force()
    real_root.update()

    window.table.event_generate("<Control-f>")
    real_root.update()
    assert real_root.focus_get() == window.search_entry

    window.search_text.set("Alien")
    window.search_entry.event_generate("<Escape>")
    real_root.update()
    assert real_root.focus_get() == window.table
    assert window.search_text.get() == ""


@pytest.mark.parametrize("filter_active", [False, True])
def test_saving_an_edit_preserves_the_visible_row_and_scroll(
    real_root: tk.Tk, tmp_path: Path, filter_active: bool
):
    path = tmp_path / "movies.json"
    save(Catalog([Movie(number=i, title=f"Movie {i}") for i in range(1, 81)]), path)
    window = CatalogWindow(real_root, path, preferences_path=tmp_path / "preferences.json")
    window.layout.set("Table")
    window.apply_layout()
    real_root.update()
    if filter_active:
        window.search_text.set("Movie")
        real_root.update()
    # Leave one row above the target regardless of toolbar and font sizes.
    window.table.yview(window.table.index("50") - 1)
    window.table.selection_set("50")
    real_root.update()
    position = window.table.yview()[0]
    assert position > 0 and window.table.bbox("50")

    window.edit()
    dialog = next(item for item in _toplevels(real_root) if item.title() == "Edit movie")
    title = _labeled_entry(dialog, "Title")
    title.delete(0, tk.END)
    title.insert(0, "Renamed title")
    _buttons(dialog)["Save"].invoke()
    real_root.update()

    assert load(path).get(50).title == "Renamed title"
    if filter_active:
        assert window.search_text.get() == "Movie"
        assert not window.table.exists("50")
        assert window.table.selection() == ()
    else:
        assert window.table.selection() == ("50",)
        assert window.table.bbox("50")
    assert window.table.yview()[0] == pytest.approx(position, abs=1 / 79)


@pytest.mark.parametrize("extension", ["amc", "xml"])
def test_details_tabs_display_migrated_data(real_root: tk.Tk, tmp_path: Path, extension: str):
    fixture = Path(__file__).parents[1] / "fixtures" / "amc-4.2.3-expanded"
    path = tmp_path / "movies.json"
    save(load(fixture / f"expanded.{extension}"), path)
    window = CatalogWindow(real_root, path, preferences_path=tmp_path / "prefs.json")
    window.layout.set("Details")
    window.apply_layout()
    window.table.selection_set("1")
    real_root.update()

    assert [window.details_tabs.tab(tab, "text") for tab in window.details_tabs.tabs()] == [
        "Overview",
        "Custom Fields",
        "Extras",
    ]
    assert "Review choice: Café" in window.custom_details.get("1.0", "end-1c")
    extras = window.extra_details.get("1.0", "end-1c")
    assert "Bonus clip" in extras and "Supplementary fixture" in extras and ".png" in extras
    assert str(window.extra_details.cget("state")) == "disabled"


@pytest.mark.parametrize("extension", ["amc", "xml"])
def test_edit_extra_preserves_picture_and_record_order(
    real_root: tk.Tk, tmp_path: Path, extension: str
):
    fixture = Path(__file__).parents[1] / "fixtures" / "amc-4.2.3-expanded"
    catalog = load(fixture / f"expanded.{extension}")
    movie = catalog.get(1)
    if extension == "amc":
        records = movie.extras["native_supplementary_records"]
        records.insert(0, {**records[0], "title": "First record"})
    else:
        sections = movie.extras["xml_movie_sections"]
        for index, fragment in enumerate(sections):
            section = ET.fromstring(fragment)
            if section.tag == "Extras":
                original = section.find("Extra")
                assert original is not None
                section.insert(
                    0, ET.Element("Extra", {**original.attrib, "ETitle": "First record"})
                )
                sections[index] = ET.tostring(section, encoding="unicode")
                break

    path = tmp_path / "movies.json"
    baseline = tmp_path / "before.amc"
    exported = tmp_path / "after.amc"
    save(catalog, path)
    save_native(catalog, baseline)
    before = load(baseline).get(1).extras["native_supplementary_records"]
    assert [record["title"] for record in before] == ["First record", "Bonus clip"]
    assert before[1]["picture_path"].endswith(".png")

    window = CatalogWindow(real_root, path, preferences_path=tmp_path / "prefs.json")
    window.layout.set("Details")
    window.apply_layout()
    window.table.selection_set("1")
    real_root.update()
    window.extra_list.selection_set("1")
    real_root.update()

    window.edit_extra_button.invoke()
    dialog = next(
        item for item in _toplevels(real_root) if item.title() == "Edit supplementary record"
    )
    title = _labeled_entry(dialog, "Title")
    title.delete(0, tk.END)
    title.insert(0, "Renamed bonus")
    description = _labeled_widget(dialog, "Description")
    assert isinstance(description, tk.Text)
    description.delete("1.0", tk.END)
    description.insert("1.0", "First line\nSecond line")
    details = {"category": "Video", "url": "https://example.test/", "tag": "clip"}
    for label, value in zip(("Category", "URL", "Tag"), details.values(), strict=True):
        entry = _labeled_entry(dialog, label)
        entry.delete(0, tk.END)
        entry.insert(0, value)
    comments = _labeled_widget(dialog, "Comments")
    assert isinstance(comments, tk.Text)
    comments.delete("1.0", tk.END)
    comments.insert("1.0", "Reviewed")
    toggle = next(w for w in _descendants(dialog) if isinstance(w, ttk.Checkbutton))
    toggle.invoke()
    _buttons(dialog)["Save"].invoke()
    real_root.update()

    assert _chosen_extra(window) == "2. Renamed bonus"
    save_native(load(path), exported)
    after = load(exported).get(1).extras["native_supplementary_records"]
    assert after == [
        before[0],
        {
            **before[1],
            **details,
            "title": "Renamed bonus",
            "description": "First line\nSecond line",
            "comments": "Reviewed",
            "checked": not before[1]["checked"],
        },
    ]


@pytest.mark.parametrize("source", ["amc", "xml", "json"])
def test_manage_supplementary_records(
    real_root: tk.Tk, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, source: str
):
    fixture = Path(__file__).parents[1] / "fixtures" / "amc-4.2.3-expanded"
    path = tmp_path / "movies.json"
    catalog = (
        Catalog([Movie(1, title="Movie")])
        if source == "json"
        else load(fixture / f"expanded.{source}")
    )
    save(catalog, path)
    window = CatalogWindow(real_root, path, preferences_path=tmp_path / "prefs.json")
    window.layout.set("Details")
    window.apply_layout()
    window.table.selection_set("1")
    real_root.update()
    assert window.edit_extra_button.instate(["disabled"]) == (source == "json")

    window.add_extra_button.invoke()
    dialog = next(
        item for item in _toplevels(real_root) if item.title() == "Add supplementary record"
    )
    _labeled_entry(dialog, "Title").insert(0, "New extra")
    _labeled_entry(dialog, "Picture path").insert(0, "images/new.png")
    _buttons(dialog)["Save"].invoke()
    real_root.update()
    assert _chosen_extra(window).endswith("New extra")
    if source != "json":
        assert window.move_extra_up.instate(["!disabled"])
        window.move_extra_up.invoke()
        real_root.update()
        assert _chosen_extra(window) == "1. New extra"
        assert window.move_extra_up.instate(["disabled"])
        assert window.move_extra_down.instate(["!disabled"])

    xml_path = tmp_path / "export.xml"
    save_xml(load(path), xml_path)
    records = ET.parse(xml_path).findall("./Catalog/Contents/Movie[@Number='1']/Extras/Extra")
    assert [(node.get("ETitle"), node.get("EPicture")) for node in records][:1] == [
        ("New extra", "images/new.png"),
    ]
    assert len(records) == (1 if source == "json" else 2)

    window.edit_extra_button.invoke()
    dialog = next(
        item for item in _toplevels(real_root) if item.title() == "Edit supplementary record"
    )
    _buttons(dialog)["Clear"].invoke()
    _buttons(dialog)["Save"].invoke()
    real_root.update()
    save_xml(load(path), xml_path)
    updated = ET.parse(xml_path).find("./Catalog/Contents/Movie[@Number='1']/Extras/Extra")
    assert updated is not None and updated.get("EPicture") is None

    monkeypatch.setattr("amc.gui.messagebox.askyesno", lambda *args, **kwargs: False)
    window.remove_extra_button.invoke()
    assert _chosen_extra(window) == "1. New extra"
    monkeypatch.setattr("amc.gui.messagebox.askyesno", lambda *args, **kwargs: True)
    window.remove_extra_button.invoke()
    real_root.update()
    assert _chosen_extra(window) == ("" if source == "json" else "1. Bonus clip")
    native_path = tmp_path / "export.amc"
    save_native(load(path), native_path)
    remaining = load(native_path).get(1).extras.get("native_supplementary_records", [])
    assert [record["title"] for record in remaining] == ([] if source == "json" else ["Bonus clip"])


def test_edit_watched_date_validates_and_exports(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    window.table.selection_set("1")
    real_root.update()
    window.edit()
    dialog = next(item for item in _toplevels(real_root) if item.title() == "Edit movie")
    entry = _labeled_entry(dialog, "Date Watched")
    entry.insert(0, "2024-02-30")
    _buttons(dialog)["Save"].invoke()
    assert any(
        isinstance(widget, ttk.Label) and widget.cget("text") == "Date watched must use YYYY-MM-DD"
        for widget in entry.master.winfo_children()
    )
    assert entry.get() == "2024-02-30"

    entry.delete(0, tk.END)
    entry.insert(0, "2024-02-29")
    _buttons(dialog)["Save"].invoke()
    real_root.update()
    catalog = load(window.service.path)
    native = tmp_path / "watched.amc"
    xml = tmp_path / "watched.xml"
    save_native(catalog, native)
    save_xml(catalog, xml)
    assert load(native).get(1).date_watched == load(xml).get(1).date_watched == "2024-02-29"

    window.edit()
    dialog = next(item for item in _toplevels(real_root) if item.title() == "Edit movie")
    _labeled_entry(dialog, "Date Watched").delete(0, tk.END)
    _buttons(dialog)["Save"].invoke()
    assert load(window.service.path).get(1).date_watched == ""


def test_clear_filters_and_cancel_edit(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    window.search_text.set("not a movie")
    window.search_field.set("Title")
    window.search_whole_field.set(True)
    window.search_reverse.set(True)
    window.view_filter.set("Checked")
    _buttons(window)["Clear filters"].invoke()
    assert window.table.get_children() == ("1",)
    assert window.view_filter.get() == "All"
    assert not (
        window.search_text.get() or window.search_whole_field.get() or window.search_reverse.get()
    )
    window.table.selection_set("1")
    original = window.service.path.read_bytes()
    window.edit()
    dialog = next(item for item in _toplevels(real_root) if item.title() == "Edit movie")
    _labeled_entry(dialog, "Title").insert(0, "Changed ")
    with patch("amc.gui.messagebox.askyesno", side_effect=[False, True]) as confirm:
        _buttons(dialog)["Cancel"].invoke()
        assert dialog.winfo_exists()
        assert _labeled_entry(dialog, "Title").get() == "Changed Alien"
        _buttons(dialog)["Cancel"].invoke()
    assert confirm.call_count == 2
    assert not dialog.winfo_exists()
    assert window.service.path.read_bytes() == original


def test_import_and_export_catalog_dialogs_roundtrip_xml(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    source = tmp_path / "source.xml"
    source.write_text(
        '<AntMovieCatalog><Catalog><Contents><Movie Number="2" OriginalTitle="Moon"/>'
        "</Contents></Catalog></AntMovieCatalog>",
        encoding="utf-8",
    )
    destination = tmp_path / "export.xml"
    with (
        patch("amc.gui.filedialog.askopenfilename", return_value=str(source)),
        patch("amc.gui.messagebox.showinfo"),
    ):
        window.import_catalog()
        dialog = next(
            item for item in _toplevels(real_root) if item.title() == "Review catalog import"
        )
        _buttons(dialog)["Import"].invoke()
    assert window.service.catalog.get(2).original_title == "Moon"

    with (
        patch("amc.gui.filedialog.asksaveasfilename", return_value=str(destination)),
        patch("amc.gui.messagebox.showinfo"),
    ):
        window.export_catalog()
        dialog = next(item for item in _toplevels(real_root) if item.title() == "Export options")
        assert dialog.grab_current() == dialog
        _buttons(dialog)["Preview Export"].invoke()
        assert not destination.exists()
        _buttons(dialog)["Export..."].invoke()

    assert not dialog.winfo_exists()
    assert real_root.grab_current() is None
    assert load(destination).get(2).original_title == "Moon"


@pytest.mark.parametrize(
    ("policy", "counts", "expected"),
    [
        ("Keep both (renumber incoming)", "Add 1  ·  Replace 0  ·  Skip 0", ["Alien", "Moon"]),
        ("Skip incoming duplicates", "Add 0  ·  Replace 0  ·  Skip 1", ["Alien"]),
        ("Replace existing movies", "Add 0  ·  Replace 1  ·  Skip 0", ["Moon"]),
    ],
)
def test_import_preview_cancel_and_confirm(
    real_root: tk.Tk, tmp_path: Path, policy: str, counts: str, expected: list[str]
):
    window = _open_window(real_root, tmp_path)
    before = window.service.path.read_bytes()
    incoming = Catalog([Movie(number=1, title="Moon")])
    window._show_import_preview(incoming)
    dialog = _toplevels(real_root)[0]
    _buttons(dialog)["Cancel"].invoke()
    assert window.service.path.read_bytes() == before

    window._show_import_preview(incoming)
    dialog = _toplevels(real_root)[0]
    widgets = list(_descendants(dialog))
    next(widget for widget in widgets if isinstance(widget, ttk.Combobox)).set(policy)
    assert any(
        isinstance(widget, ttk.Label) and widget.cget("text") == counts for widget in widgets
    )
    assert window.service.path.read_bytes() == before
    with patch("amc.gui.messagebox.showinfo"):
        _buttons(dialog)["Import"].invoke()
    assert [movie.title for movie in load(window.service.path)] == expected


def test_context_menu_state_tracks_the_edit_menu_together(real_root: tk.Tk, tmp_path: Path):
    """The context menu and the Edit menu both track the "Remove" action
    name in `_menu_entries` now; selecting a movie must gray both out in
    lockstep, not just whichever menu happens to be open."""
    window = _open_window(real_root, tmp_path)
    edit_menu = real_root.nametowidget(window.menubar.entrycget(1, "menu"))

    def _index(menu: tk.Menu, label: str) -> int:
        return next(
            i
            for i in range(menu.index("end") + 1)
            if menu.type(i) != "separator" and menu.entrycget(i, "label") == label
        )

    edit_remove = _index(edit_menu, "Remove Movie")
    context_remove = _index(window.context_menu, "Remove Movie")
    assert edit_menu.entrycget(edit_remove, "state") == "disabled"
    assert window.context_menu.entrycget(context_remove, "state") == "disabled"

    window.selected_movies = lambda: [next(iter(window.service.catalog))]
    window.selection_changed()

    assert edit_menu.entrycget(edit_remove, "state") == "normal"
    assert window.context_menu.entrycget(context_remove, "state") == "normal"


def _right_click(window: CatalogWindow, root: tk.Tk, x: int, y: int) -> None:
    if sys.platform == "win32":
        # Tk's Windows native popup enters a modal loop that needs real input.
        # Test the event binding and menu dispatch without entering that loop.
        with patch.object(window.context_menu, "tk_popup") as popup:
            window.table.event_generate("<Button-3>", x=x, y=y)
            popup.assert_called_once()
    else:
        window.table.event_generate("<Button-3>", x=x, y=y)
        root.update_idletasks()
        root.update()
        window.context_menu.unpost()


def test_right_click_selects_the_row_and_opens_the_edit_dialog(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    assert window.table.selection() == ()

    bbox = window.table.bbox("1")
    assert bbox, "the single seeded row must be visible to click on"
    x, y = bbox[0] + bbox[2] // 2, bbox[1] + bbox[3] // 2
    _right_click(window, real_root, x, y)

    assert window.table.selection() == ("1",)

    def _index(menu: tk.Menu, label: str) -> int:
        return next(
            i
            for i in range(menu.index("end") + 1)
            if menu.type(i) != "separator" and menu.entrycget(i, "label") == label
        )

    window.context_menu.invoke(_index(window.context_menu, "Edit Movie"))
    real_root.update_idletasks()
    real_root.update()

    dialogs = [item for item in _toplevels(real_root) if item.title() == "Edit movie"]
    assert len(dialogs) == 1
    dialogs[0].destroy()


def test_right_click_on_empty_space_does_not_change_the_selection(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    window.table.selection_set("1")
    real_root.update_idletasks()
    real_root.update()

    _right_click(window, real_root, 5, window.table.winfo_height() - 2)

    assert window.table.selection() == ("1",)


def test_preferences_dialog_opens_over_a_real_window(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)

    window.open_preferences()
    real_root.update_idletasks()
    real_root.update()
    dialogs = [item for item in _toplevels(real_root) if item.title() == "Preferences"]

    assert len(dialogs) == 1
    assert dialogs[0].winfo_viewable()
    dialogs[0].destroy()


def test_about_dialog_opens_over_a_real_window(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)

    window.show_about()
    real_root.update_idletasks()
    real_root.update()
    dialogs = [item for item in _toplevels(real_root) if item.title() == "About AMC Python"]

    assert len(dialogs) == 1
    assert dialogs[0].winfo_viewable()
    with patch("tkinter.messagebox.showinfo") as info:
        _buttons(dialogs[0])["Help"].invoke()
        info.assert_called_once()
    dialogs[0].destroy()


def test_assign_pictures_dialog_renders_a_row_per_selected_movie(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    window.selected_movies = lambda: [
        Movie(number=1, title="Alien"),
        Movie(number=2, title="Aliens"),
    ]

    window.assign_pictures()
    real_root.update_idletasks()
    real_root.update()
    dialogs = [item for item in _toplevels(real_root) if item.title() == "Assign pictures"]

    assert len(dialogs) == 1
    assert dialogs[0].winfo_viewable()
    dialogs[0].destroy()


def test_assign_one_picture_retries_and_undoes_one_batch(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    window.service.add(Movie(number=2, title="Aliens"))
    window.selected_movies = lambda: list(window.service.catalog)
    before = window.service.path.read_bytes()
    picture = tmp_path / "cover.png"
    picture.write_bytes(_png_bytes())
    window.assign_pictures()
    dialog = next(item for item in _toplevels(real_root) if item.title() == "Assign pictures")
    buttons = _buttons(dialog)
    with patch("amc.gui.filedialog.askopenfilename", return_value=str(picture)):
        buttons["Browse"].invoke()
    with (
        patch.object(window.service, "_write", side_effect=OSError("disk full")),
        patch("amc.gui.messagebox.showerror") as error,
    ):
        buttons["Apply"].invoke()
    error.assert_called_once()
    assert dialog.winfo_exists() and window.service.path.read_bytes() == before
    buttons["Apply"].invoke()
    assert not dialog.winfo_exists()
    assert "Updated 1 of 2 selected." in window._action_result
    assert "Undo reverses the entire batch." in window._action_result
    assert sum(bool(movie.picture) for movie in window.service.catalog) == 1
    window.service.undo()
    assert window.service.path.read_bytes() == before


def test_import_media_dialog_inspects_and_adds_a_real_file(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    media = tmp_path / "clip.mkv"
    media.write_bytes(b"fake media bytes")

    with patch("amc.gui.messagebox.showinfo") as showinfo:
        window._import_media_paths([media])
    real_root.update_idletasks()
    real_root.update()

    assert len(window.table.get_children()) == 2
    showinfo.assert_called_once()


def test_edit_dialog_renders_every_field_group(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    movie = next(iter(window.service.catalog))

    window._dialog(movie, is_new=False)
    real_root.update_idletasks()
    real_root.update()
    dialogs = [item for item in _toplevels(real_root) if item.title() == "Edit movie"]

    assert len(dialogs) == 1
    buttons = _buttons(dialogs[0])
    assert {"Save", "Browse", "Crop", "Clear"} <= set(buttons)
    dialogs[0].destroy()


def test_crop_dialog_drag_select_and_apply_reports_the_selected_box(
    real_root: tk.Tk,
):
    """End-to-end interactive smoke test: drag a selection over a real decoded
    image and click Apply Crop, the same gesture a user performs, then check
    the callback receives the box the drag actually produced."""
    applied: list[tuple[int, int, int, int]] = []

    open_crop_dialog(real_root, _png_bytes(), on_apply=applied.append)
    real_root.update_idletasks()
    real_root.update()
    dialog = [item for item in _toplevels(real_root) if item.title() == "Crop picture"][0]
    canvas = next(child for child in dialog.winfo_children() if isinstance(child, tk.Canvas))

    canvas.event_generate("<ButtonPress-1>", x=2, y=2)
    canvas.event_generate("<B1-Motion>", x=20, y=15)
    real_root.update()
    _buttons(dialog)["Apply Crop"].invoke()
    real_root.update()

    assert applied == [(2, 2, 20, 15)]
    assert not dialog.winfo_exists()


def test_crop_dialog_cancel_closes_without_applying(real_root: tk.Tk):
    applied: list[tuple[int, int, int, int]] = []

    open_crop_dialog(real_root, _png_bytes(), on_apply=applied.append)
    real_root.update_idletasks()
    real_root.update()
    dialog = [item for item in _toplevels(real_root) if item.title() == "Crop picture"][0]

    _buttons(dialog)["Cancel"].invoke()
    real_root.update()

    assert applied == []
    assert not dialog.winfo_exists()


def test_loan_out_dialog_checks_out_a_real_movie(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    movie = next(iter(window.service.catalog))
    window.selected_movies = lambda: [movie]

    window.loan_out()
    real_root.update_idletasks()
    real_root.update()
    dialog = [item for item in _toplevels(real_root) if item.title() == "Check out movie"][0]
    _comboboxes(dialog)[0].set("Ripley")
    _buttons(dialog)["Check Out"].invoke()
    real_root.update()

    assert not dialog.winfo_exists()
    assert window.service.catalog.get(movie.number).borrower == "Ripley"


def test_loan_in_checks_in_a_real_loaned_movie(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    movie = next(iter(window.service.catalog))
    window.service.check_out(movie.number, "Ripley")
    window.selected_movies = lambda: [window.service.catalog.get(movie.number)]

    window.loan_in()
    real_root.update_idletasks()
    real_root.update()

    assert window.service.catalog.get(movie.number).borrower == ""


def test_update_from_imdb_dialog_previews_then_applies_a_real_change(
    real_root: tk.Tk, tmp_path: Path
):
    window = _open_window(real_root, tmp_path)
    movie = next(iter(window.service.catalog))
    window.table.selection_set(str(movie.number))
    real_root.update_idletasks()
    real_root.update()

    with patch(
        "amc.gui_transfer.fetch_omdb_record",
        return_value={
            "Response": "True",
            "Title": "Alien",
            "Director": "Ridley Scott",
            "imdbID": "tt0078748",
        },
    ) as fetch:
        window.update_from_imdb()
        real_root.update_idletasks()
        real_root.update()
        dialog = [item for item in _toplevels(real_root) if item.title() == "Update from IMDb"][0]
        _labeled_entry(dialog, "IMDb ID (optional)").insert(0, "tt0078748")
        _buttons(dialog)["Fetch Preview"].invoke()
        real_root.update()
        fetch.assert_called_once()
        assert fetch.call_args.kwargs["imdb_id"] == "tt0078748"

        _buttons(dialog)["Apply"].invoke()
        real_root.update()

    assert not dialog.winfo_exists()
    updated = window.service.catalog.get(movie.number)
    assert updated.director == "Ridley Scott"
    assert updated.url == "https://www.imdb.com/title/tt0078748/"


def test_update_from_imdb_dialog_reports_a_lookup_failure_without_closing(
    real_root: tk.Tk, tmp_path: Path
):
    window = _open_window(real_root, tmp_path)
    movie = next(iter(window.service.catalog))
    window.table.selection_set(str(movie.number))
    real_root.update_idletasks()
    real_root.update()

    with (
        patch("amc.gui_transfer.fetch_omdb_record", side_effect=OSError("OMDb request failed")),
        patch("amc.gui.messagebox.showerror") as showerror,
    ):
        window.update_from_imdb()
        real_root.update_idletasks()
        real_root.update()
        dialog = [item for item in _toplevels(real_root) if item.title() == "Update from IMDb"][0]
        _buttons(dialog)["Fetch Preview"].invoke()
        real_root.update()

    showerror.assert_called_once()
    assert dialog.winfo_exists()
    assert str(_buttons(dialog)["Apply"].cget("state")) == "disabled"
    dialog.destroy()


def test_set_pictures_embeds_a_real_image_for_selected_movies(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    movie = next(iter(window.service.catalog))
    window.selected_movies = lambda: [movie]
    picture = tmp_path / "cover.png"
    picture.write_bytes(_png_bytes())

    with (
        patch("amc.gui.filedialog.askopenfilename", return_value=str(picture)),
        patch("amc.gui_pictures.ask_storage", return_value="store"),
    ):
        window.set_pictures()
    real_root.update_idletasks()
    real_root.update()

    updated = window.service.catalog.get(movie.number)
    assert updated.extras.get("native_picture_base64")


def test_clear_pictures_removes_a_real_picture_after_confirmation(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    movie = next(iter(window.service.catalog))
    picture = tmp_path / "cover.png"
    picture.write_bytes(_png_bytes())
    window.service.set_picture(movie.number, picture, embed=True)
    window.selected_movies = lambda: [window.service.catalog.get(movie.number)]

    with patch("amc.gui.messagebox.askyesno", return_value=True):
        window.clear_pictures()
    real_root.update_idletasks()
    real_root.update()

    updated = window.service.catalog.get(movie.number)
    assert not updated.extras.get("native_picture_base64")
    assert updated.picture == ""


def _table_rows(table: ttk.Treeview) -> list[tuple[str, ...]]:
    return [tuple(map(str, table.item(row, "values"))) for row in table.get_children()]


def _choose(box: ttk.Combobox, start: str) -> None:
    box.set(next(value for value in box.cget("values") if value.startswith(start)))
    box.event_generate("<<ComboboxSelected>>")


def test_statistics_dialog_shows_a_computed_summary(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)

    window.show_statistics()

    (dialog,) = _toplevels(real_root)
    assert dialog.title() == "Catalog statistics"
    (table,) = _treeviews(dialog)
    rows = _table_rows(table)
    assert ("Movies", "1") in rows
    assert ("Duplicate groups", "0") in rows
    assert ("Earliest year", "1979") in rows
    canvas = next(item for item in _descendants(dialog) if isinstance(item, tk.Canvas))
    assert not canvas.winfo_ismapped()
    _buttons(dialog)["Close"].invoke()
    assert not _toplevels(real_root)


def test_statistics_window_draws_saves_and_copies_a_chart(real_root: tk.Tk, tmp_path: Path):
    from amc.gui_statistics import StatisticsWindow

    window = _open_window(real_root, tmp_path)
    window.service.add_many(
        [
            Movie(title="Aliens", year=1986, category="Action, Horror", checked=True),
            Movie(title="Moon", year=2009, category="Drama", date="2024-03-01"),
        ]
    )
    window.service.catalog.metadata["native"] = {
        "custom_fields": [{"tag": "Shelf", "name": "Shelf", "field_type": "ftString"}]
    }
    window.service.catalog.get(3).extras["native_custom_values"] = [{"tag": "Shelf", "value": "A1"}]
    window.refresh()
    view = StatisticsWindow(window)
    real_root.update()
    (table,) = _treeviews(view.dialog)

    def count_by(name: str) -> list[tuple[str, ...]]:
        view.field_list.selection_clear(0, "end")
        view.field_list.selection_set(view.field_list.get(0, "end").index(name))
        view.field_list.event_generate("<<ListboxSelect>>")
        real_root.update()
        return _table_rows(table)

    assert count_by("Category") == [
        ("Action", "1", "33.3%"),
        ("Drama", "1", "33.3%"),
        ("Horror", "1", "33.3%"),
        ("No value", "1", "33.3%"),
    ]
    assert view.canvas.winfo_ismapped() and view.canvas.find_all()
    # Moving over a bar describes it.
    box = next(shape.area for shape in view.drawing.shapes if shape.hint)
    view.point(SimpleNamespace(x=box[0] + 20, y=box[1] + 5))
    assert view.status.cget("text") == "Action: 1 movies, 33.3%"
    _choose(view.scope, "Checked")
    assert _table_rows(table) == [("Action", "1", "100.0%"), ("Horror", "1", "100.0%")]
    _choose(view.scope, "All")
    assert ("A1", "1", "33.3%") in count_by("Shelf (Custom)")
    assert view.months_box.instate(["disabled"]) and view.group_box.instate(["!disabled"])
    count_by("Date")
    assert view.months_box.instate(["!disabled"]) and view.group_box.instate(["disabled"])
    assert count_by("Decade")[0][0] == "1970s"
    old_width = view.drawing.width
    # Smaller, because a window cannot be wider than some test screens.
    view.dialog.geometry("820x600")
    for _ in range(40):
        real_root.update()
        if view.drawing.width < old_width:
            break
        real_root.after(25)
    assert view.drawing.width < old_width

    for suffix, start in ((".png", b"\x89PNG"), (".svg", b"<svg"), (".csv", b"\xef\xbb\xbfDecade")):
        target = tmp_path / f"chart{suffix}"
        with patch("amc.gui_statistics.filedialog.asksaveasfilename", return_value=str(target)):
            _buttons(view.dialog)["Save As..."].invoke()
        assert target.read_bytes().startswith(start)
    before = window.path.read_bytes()
    for name in ("chart.invalid", window.path.name):
        with (
            patch(
                "amc.gui_statistics.filedialog.asksaveasfilename",
                return_value=str(tmp_path / name),
            ),
            patch("amc.gui_statistics.messagebox.showerror") as error,
        ):
            view.save()
        error.assert_called_once()
    assert window.path.read_bytes() == before and not (tmp_path / "chart.invalid").exists()

    _buttons(view.dialog)["Copy"].invoke()
    assert real_root.clipboard_get().splitlines()[:2] == [
        "Decade\tMovies\tShare of movies",
        "1970s\t1\t33.3%",
    ]


def test_duplicates_dialog_lists_matching_title_year_groups(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    window.service.add(Movie(number=2, title="Alien", year=1979, director="Someone Else"))

    with patch("amc.gui.messagebox.showinfo") as showinfo:
        window.show_duplicates()

    showinfo.assert_called_once()
    title, message = showinfo.call_args.args
    assert title == "Duplicate movies"
    assert "#1 Alien (1979)" in message
    assert "#2 Alien (1979)" in message


def test_duplicates_dialog_reports_none_found_when_the_catalog_has_no_duplicates(
    real_root: tk.Tk, tmp_path: Path
):
    window = _open_window(real_root, tmp_path)

    with patch("amc.gui.messagebox.showinfo") as showinfo:
        window.show_duplicates()

    title, message = showinfo.call_args.args
    assert title == "Duplicate movies"
    assert "No duplicate" in message


def test_loan_history_dialog_shows_a_real_checkout_event(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    movie = next(iter(window.service.catalog))
    window.service.check_out(movie.number, "Ada")

    window.show_loan_history()
    real_root.update_idletasks()
    real_root.update()

    dialog = [item for item in _toplevels(real_root) if item.title() == "Loan history"][0]
    table = _treeviews(dialog)[0]
    rows = [table.item(iid)["values"] for iid in table.get_children()]

    assert len(rows) == 1
    assert rows[0][1] == "Checked out"
    assert rows[0][3] == movie.display_title()
    assert rows[0][4] == "Ada"
    dialog.destroy()


def test_loan_history_dialog_reports_none_recorded_in_the_status_bar(
    real_root: tk.Tk, tmp_path: Path
):
    window = _open_window(real_root, tmp_path)

    window.show_loan_history()
    real_root.update_idletasks()
    real_root.update()

    dialog = [item for item in _toplevels(real_root) if item.title() == "Loan history"][0]
    assert _treeviews(dialog)[0].get_children() == ()
    assert "No loan history" in window.status.cget("text")
    dialog.destroy()


def test_search_bar_field_scope_whole_field_and_reverse_filter_the_real_table(
    real_root: tk.Tk, tmp_path: Path
):
    window = _open_window(real_root, tmp_path)
    window.service.add(Movie(number=2, title="Aliens", director="Scott"))
    window.refresh()
    real_root.update()
    assert len(window.table.get_children()) == 2

    window.search_field.set("Director")
    window.search_text.set("scott")
    real_root.update()
    assert {window.table.item(iid)["values"][0] for iid in window.table.get_children()} == {1, 2}

    window.search_field.set("Title")
    real_root.update()
    assert len(window.table.get_children()) == 0

    window.search_whole_field.set(True)
    window.search_text.set("Aliens")
    real_root.update()
    assert [window.table.item(iid)["values"][0] for iid in window.table.get_children()] == [2]

    window.search_reverse.set(True)
    real_root.update()
    assert [window.table.item(iid)["values"][0] for iid in window.table.get_children()] == [1]


def test_table_sort_click_reorders_rows_and_marks_the_heading(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    window.service.add(Movie(number=2, title="Before Alien", year=1975))
    window.refresh()

    window.sort("title")
    real_root.update_idletasks()
    real_root.update()

    ascending = [window.table.item(iid)["values"][1] for iid in window.table.get_children()]
    assert ascending == sorted(ascending)
    assert window.table.heading("title")["text"].endswith("▲")

    window.sort("title")
    real_root.update()

    descending = [window.table.item(iid)["values"][1] for iid in window.table.get_children()]
    assert descending == list(reversed(ascending))
    assert window.table.heading("title")["text"].endswith("▼")


def test_previous_next_movie_navigation_steps_the_real_table_selection(
    real_root: tk.Tk, tmp_path: Path
):
    window = _open_window(real_root, tmp_path)
    window.service.add(Movie(number=2, title="Before Alien", year=1975))
    window.refresh()
    real_root.update()
    rows = window.table.get_children()
    assert len(rows) == 2

    window.select_next()
    real_root.update()
    assert window.table.selection() == (rows[0],)

    window.select_next()
    real_root.update()
    assert window.table.selection() == (rows[1],)

    window.select_next()
    real_root.update()
    assert window.table.selection() == ()

    window.select_previous()
    real_root.update()
    assert window.table.selection() == (rows[-1],)


@pytest.mark.parametrize("extension", ["amc", "xml"])
def test_edit_dialog_updates_retained_custom_values(
    real_root: tk.Tk, tmp_path: Path, extension: str
):
    fixture = Path(__file__).parents[1] / "fixtures" / "amc-4.2.3-remaining-types"
    catalog_path = tmp_path / "working.json"
    save(load(fixture / f"remaining-types.{extension}"), catalog_path)
    window = CatalogWindow(real_root, catalog_path, preferences_path=tmp_path / "prefs.json")
    real_root.update()
    window._dialog(window.service.catalog.get(1), is_new=False)
    dialog = next(item for item in _toplevels(real_root) if item.title() == "Edit movie")
    integer = _labeled_entry(dialog, "Integer sample")
    assert integer.get() == "-7"
    integer.delete(0, tk.END)
    integer.insert(0, "invalid")
    _buttons(dialog)["Save"].invoke()
    assert any(
        isinstance(widget, ttk.Label)
        and widget.cget("text") == "Integer sample requires a valid integer value."
        for widget in integer.master.winfo_children()
    )
    assert dialog.winfo_exists()
    integer.delete(0, tk.END)
    integer.insert(0, "42")
    _buttons(dialog)["Save"].invoke()
    assert not dialog.winfo_exists()

    target = tmp_path / "edited.amc"
    save_native(load(catalog_path), target)
    values = load(target).get(1).extras["native_custom_values"]
    assert values == [
        {"tag": "SampleInteger", "value": "42"},
        {"tag": "SampleReal", "value": "12.375"},
        {"tag": "SampleString", "value": "Café & tea"},
        {"tag": "SampleUrl", "value": "https://example.test/film"},
    ]


def test_edit_dialog_rejects_an_out_of_range_rating_without_closing(
    real_root: tk.Tk, tmp_path: Path
):
    window = _open_window(real_root, tmp_path)
    movie = next(iter(window.service.catalog))

    window._dialog(movie, is_new=False)
    real_root.update_idletasks()
    real_root.update()
    dialog = [item for item in _toplevels(real_root) if item.title() == "Edit movie"][0]
    rating_entry = _labeled_entry(dialog, "Rating")
    rating_entry.delete(0, tk.END)
    rating_entry.insert(0, "15")

    dialog.focus_force()
    _buttons(dialog)["Save"].invoke()
    real_root.update()

    assert dialog.focus_get() == rating_entry
    assert any(
        isinstance(widget, ttk.Label) and widget.cget("text") == "rating must be between 0 and 10"
        for widget in rating_entry.master.winfo_children()
    )
    assert dialog.winfo_exists()
    assert window.service.catalog.get(movie.number).rating == movie.rating
    dialog.destroy()


def test_edit_dialog_rejects_a_non_integer_year_without_closing(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    movie = next(iter(window.service.catalog))

    window._dialog(movie, is_new=False)
    real_root.update_idletasks()
    real_root.update()
    dialog = [item for item in _toplevels(real_root) if item.title() == "Edit movie"][0]
    year_entry = _labeled_entry(dialog, "Year")
    year_entry.delete(0, tk.END)
    year_entry.insert(0, "not-a-year")

    dialog.focus_force()
    _buttons(dialog)["Save"].invoke()
    real_root.update()

    assert dialog.focus_get() == year_entry
    assert any(
        isinstance(widget, ttk.Label) and widget.cget("text") == "year must be an integer"
        for widget in year_entry.master.winfo_children()
    )
    assert dialog.winfo_exists()
    assert window.service.catalog.get(movie.number).year == movie.year
    dialog.destroy()


def test_edit_dialog_rejects_a_missing_title_without_closing(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    movie = next(iter(window.service.catalog))

    window._dialog(movie, is_new=False)
    real_root.update_idletasks()
    real_root.update()
    dialog = [item for item in _toplevels(real_root) if item.title() == "Edit movie"][0]
    title_entry = _labeled_entry(dialog, "Title")
    title_entry.delete(0, tk.END)

    dialog.focus_force()
    _buttons(dialog)["Save"].invoke()
    real_root.update()

    assert dialog.focus_get() == title_entry
    assert any(
        isinstance(widget, ttk.Label) and widget.cget("text") == "A title is required."
        for widget in title_entry.master.winfo_children()
    )
    assert dialog.winfo_exists()
    assert window.service.catalog.get(movie.number).title == movie.title
    dialog.destroy()


def test_edit_dialog_focuses_invalid_custom_field_without_discarding_other_edits(
    real_root: tk.Tk, tmp_path: Path
):
    path = tmp_path / "movies.json"
    catalog = Catalog(
        [Movie(number=1, title="Movie")],
        metadata={
            "native": {
                "custom_fields": [
                    {"tag": "Shelf", "name": "Shelf number", "field_type": "ftInteger"}
                ]
            }
        },
    )
    save(catalog, path)
    window = CatalogWindow(real_root, path, preferences_path=tmp_path / "prefs.json")
    window._dialog(catalog.get(1), is_new=False)
    dialog = next(item for item in _toplevels(real_root) if item.title() == "Edit movie")
    dialog.focus_force()
    real_root.update()
    title = _labeled_entry(dialog, "Title")
    title.delete(0, tk.END)
    title.insert(0, "Renamed movie")
    shelf = _labeled_entry(dialog, "Shelf number")
    shelf.insert(0, "invalid")
    _buttons(dialog)["Save"].invoke()
    real_root.update()

    assert dialog.focus_get() == shelf
    assert title.get() == "Renamed movie"
    assert any(
        isinstance(widget, ttk.Label)
        and widget.cget("text") == "Shelf number requires a valid integer value."
        for widget in shelf.master.winfo_children()
    )
    assert load(path).get(1).title == "Movie"

    shelf.delete(0, tk.END)
    shelf.insert(0, "12")
    _buttons(dialog)["Save"].invoke()
    assert load(path).get(1).title == "Renamed movie"
    assert load(path).get(1).extras["Shelf"] == "12"


def test_edit_dialog_scrolls_to_the_focused_field(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    window._dialog(next(iter(window.service.catalog)), is_new=False)
    dialog = next(item for item in _toplevels(real_root) if item.title() == "Edit movie")
    dialog.geometry("550x280")
    real_root.update()
    canvas = next(widget for widget in dialog.winfo_children() if isinstance(widget, tk.Canvas))
    distant = _labeled_entry(dialog, "Framerate")
    assert distant.winfo_rooty() >= canvas.winfo_rooty() + canvas.winfo_height()

    # Xvfb has no window manager to assign keyboard focus to the dialog.
    distant.focus_force()
    real_root.update()

    assert dialog.focus_get() == distant
    assert canvas.yview()[0] > 0
    assert canvas.winfo_rooty() <= distant.winfo_rooty()
    assert (
        distant.winfo_rooty() + distant.winfo_height()
        <= canvas.winfo_rooty() + canvas.winfo_height()
    )


def _label_frames(widget: tk.Misc) -> dict[str, ttk.LabelFrame]:
    """Recursively collect every ttk.LabelFrame under *widget*, keyed by its title."""
    found: dict[str, ttk.LabelFrame] = {}
    for child in widget.winfo_children():
        if isinstance(child, ttk.LabelFrame):
            found[child.cget("text")] = child
        found.update(_label_frames(child))
    return found


def test_edit_dialog_groups_fields_into_named_sections(real_root: tk.Tk, tmp_path: Path):
    """The edit dialog groups its ~30 fields into named LabelFrame
    sections (Movie, Classification, ...) instead of one flat
    list, matching upstream AMC's own grouped layout. Every field must be
    reachable within its declared group, regardless of row-pairing mode."""
    window = _open_window(real_root, tmp_path)
    movie = next(iter(window.service.catalog))

    window._dialog(movie, is_new=False)
    real_root.update_idletasks()
    real_root.update()
    dialog = [item for item in _toplevels(real_root) if item.title() == "Edit movie"][0]

    frames = _label_frames(dialog)
    assert set(frames) == {title for title, _rows in _EDIT_FIELD_GROUPS}
    for group_title, group_rows in _EDIT_FIELD_GROUPS:
        frame = frames[group_title]
        for row_fields in group_rows:
            for name in row_fields:
                label_text = name.replace("_", " ").title()
                assert _labeled_widget(frame, label_text) is not None

    dialog.destroy()


def test_movie_editor_section_jump_keeps_unsaved_fields(real_root: tk.Tk, tmp_path: Path):
    window = _open_window(real_root, tmp_path)
    window._dialog(window.service.catalog.get(1), is_new=False)
    dialog = _toplevels(real_root)[0]
    title = _labeled_entry(dialog, "Title")
    title.insert(0, "New ")
    navigation = next(
        widget
        for widget in _descendants(dialog)
        if isinstance(widget, ttk.Menubutton) and widget.cget("text") == "Go to section"
    )
    menu = dialog.nametowidget(navigation.cget("menu"))
    canvas = next(widget for widget in dialog.winfo_children() if isinstance(widget, tk.Canvas))
    menu.invoke("Pictures")
    real_root.update()
    assert canvas.yview()[0] > 0
    menu.invoke("Movie")
    real_root.update()
    assert title.get() == "New Alien"
    with patch("amc.gui.messagebox.askyesno", return_value=True):
        _buttons(dialog)["Cancel"].invoke()
    assert window.service.catalog.get(1).title == "Alien"


def test_movie_editor_navigation_uses_results_and_protects_unsaved_edits(real_root, tmp_path):
    window = _open_window(real_root, tmp_path)
    window.service.add_many([Movie(title="Alien Z"), Movie(title="Moon"), Movie(title="Alien B")])
    window.sort_field = "title"
    window.sort_reverse = True
    window.search_text.set("Alien")
    window.refresh()
    assert window.table.get_children() == ("2", "4", "1")
    window.table.selection_set("2")
    window.edit()
    dialog = _toplevels(real_root)[0]
    buttons = _buttons(dialog)
    assert buttons["Previous"].instate(["disabled"])
    title = _labeled_entry(dialog, "Title")
    title.delete(0, "end")
    with patch("amc.gui.messagebox.askyesnocancel", side_effect=[None, True, True, False]):
        buttons["Next"].invoke()
        assert dialog.winfo_exists()
        buttons["Next"].invoke()
        assert dialog.winfo_exists()
        title.insert(0, "Renamed")
        buttons["Next"].invoke()
        assert not dialog.winfo_exists()
        middle = _toplevels(real_root)[0]
        assert _labeled_entry(middle, "Title").get() == "Alien B"
        _labeled_entry(middle, "Title").insert(0, "Discard ")
        _buttons(middle)["Next"].invoke()
    assert _labeled_entry(_toplevels(real_root)[0], "Title").get() == "Alien"
    assert window.table.focus() == "1"
    assert load(window.path).get(2).title == "Renamed"
    assert load(window.path).get(4).title == "Alien B"


def test_advanced_search_combines_with_basic_search_and_can_be_cleared(
    real_root: tk.Tk, tmp_path: Path
):
    window = _open_window(real_root, tmp_path)
    window.service.add(Movie(title="Arrival", year=2016))
    window.service.add(Movie(title="Moon", year=2009))
    window.refresh()
    window.open_advanced_search()
    dialog = _toplevels(real_root)[0]
    expression = next(widget for widget in _descendants(dialog) if isinstance(widget, ttk.Entry))
    expression.insert(0, '[Year] >= 2000 and not [Title] = "Moon"')
    _buttons(dialog)["Apply"].invoke()
    assert window.table.get_children() == ("2",)
    window.search_text.set("Alien")
    assert window.table.get_children() == ()
    window.clear_filters()
    assert window.table.get_children() == ("1", "2", "3")


def test_edit_dialog_packs_paired_fields_side_by_side_when_wide(real_root: tk.Tk, tmp_path: Path):
    """In a wide (landscape) window, a multi-field row like Year/Rating
    packs its fields side by side: same grid row, increasing column."""
    window = _open_window(real_root, tmp_path)
    movie = next(iter(window.service.catalog))

    window._dialog(movie, is_new=False)
    real_root.update_idletasks()
    real_root.update()
    dialog = [item for item in _toplevels(real_root) if item.title() == "Edit movie"][0]
    dialog.geometry("900x700")
    real_root.update_idletasks()
    real_root.update()

    frames = _label_frames(dialog)
    movie_group = frames["Movie"]
    year_entry = _labeled_entry(movie_group, "Year")
    rating_entry = _labeled_entry(movie_group, "Rating")

    assert year_entry.grid_info()["row"] == rating_entry.grid_info()["row"]
    assert year_entry.grid_info()["column"] < rating_entry.grid_info()["column"]

    dialog.destroy()


def test_edit_dialog_stacks_every_field_on_its_own_row_when_narrow(
    real_root: tk.Tk, tmp_path: Path
):
    """In a narrow (portrait) window, fields that would otherwise be
    paired instead each get their own row, one field per line, so nothing
    is clipped or squeezed."""
    window = _open_window(real_root, tmp_path)
    movie = next(iter(window.service.catalog))

    window._dialog(movie, is_new=False)
    real_root.update_idletasks()
    real_root.update()
    dialog = [item for item in _toplevels(real_root) if item.title() == "Edit movie"][0]
    dialog.geometry("380x700")
    real_root.update_idletasks()
    real_root.update()

    frames = _label_frames(dialog)
    movie_group = frames["Movie"]
    year_entry = _labeled_entry(movie_group, "Year")
    rating_entry = _labeled_entry(movie_group, "Rating")

    assert year_entry.grid_info()["column"] == rating_entry.grid_info()["column"]
    assert year_entry.grid_info()["row"] != rating_entry.grid_info()["row"]

    dialog.destroy()


def test_edit_dialog_scrollbar_has_no_gap_from_its_canvas(real_root: tk.Tk, tmp_path: Path):
    """The scrollbar shares its grid column with the wider Save button
    (a different row), so it must stick to the canvas's edge explicitly —
    without that, it centers in the wider column and floats away from the
    content it scrolls."""
    window = _open_window(real_root, tmp_path)
    movie = next(iter(window.service.catalog))

    window._dialog(movie, is_new=False)
    real_root.update_idletasks()
    real_root.update()
    dialog = [item for item in _toplevels(real_root) if item.title() == "Edit movie"][0]
    dialog.geometry("900x700")
    real_root.update_idletasks()
    real_root.update()

    canvas = next(c for c in dialog.winfo_children() if isinstance(c, tk.Canvas))
    scrollbar = next(c for c in dialog.winfo_children() if isinstance(c, ttk.Scrollbar))

    assert scrollbar.winfo_x() == canvas.winfo_x() + canvas.winfo_width()

    dialog.destroy()


def test_result_shortcuts_do_not_modify_movies_in_search(real_root, tmp_path):
    window = _open_window(real_root, tmp_path)
    window.service.add_many([Movie(title="Alien 2", checked=True), Movie(title="Moon")])
    window.search_text.set("Alien")
    window.table.focus_force()
    real_root.update()
    window.table.event_generate("<Control-a>")
    real_root.update()
    assert window.table.selection() == ("1", "2")
    assert "2 selected" in window.status.cget("text")
    window.search_entry.focus_force()
    window.search_entry.icursor("end")
    real_root.update()
    with patch("amc.gui.messagebox.askyesno", return_value=False) as confirm:
        for key in ("space", "Delete", "Control-z"):
            window.search_entry.event_generate(f"<{key}>")
            real_root.update()
        confirm.assert_not_called()
    assert [m.checked for m in window.service.catalog] == [False, True, False]
    window.select_results("checked")
    assert window.table.selection() == ("2",)
    window.select_results("invert")
    assert window.table.selection() == ("1",)
    window.select_results("none")
    assert not window.table.selection()


def test_movie_clipboard_and_bulk_edit(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.service.add(Movie(title="Moon"))
    w.refresh()
    w.select_current_results()
    w.copy_movies()
    w.paste_movies()
    assert [m.title for m in w.service.catalog] == ["Alien", "Moon"] * 2
    assert w.table.selection() == ("3", "4")
    w.edit_selection()
    dialog = next(d for d in _toplevels(real_root) if d.title() == "Edit Selected Movies")
    _labeled_entry(dialog, "Value").insert(0, "Drama")
    _buttons(dialog)["Apply"].invoke()
    assert [m.category for m in w.service.catalog] == ["", "", "Drama", "Drama"]
    w.undo()
    assert not any(m.category for m in w.service.catalog)
    w.undo()
    assert len(w.service.catalog) == 2


def test_batch_preview_clear_retry_and_focus(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.service.add(Movie(title="Moon", category="Drama"))
    w.refresh()
    w.select_current_results()
    w.table.focus("2")
    before = w.service.path.read_bytes()
    w.edit_selection()
    dialog = next(d for d in _toplevels(real_root) if d.title() == "Edit Selected Movies")
    entry = _labeled_entry(dialog, "Value")
    submit = _buttons(dialog)["Apply"]
    assert submit.instate(["disabled"])
    entry.insert(0, "Drama")
    assert any(
        isinstance(c, ttk.Label) and c.cget("text") == "Selected 2 · Will change 1"
        for c in _descendants(dialog)
    )
    clear = next(c for c in _descendants(dialog) if isinstance(c, ttk.Checkbutton))
    clear.invoke()
    assert entry.instate(["disabled"]) and submit.cget("text") == "Clear"
    field = _labeled_widget(dialog, "Field")
    field.set("Director")
    field.event_generate("<<ComboboxSelected>>")
    real_root.update()
    assert entry.instate(["!disabled"]) and submit.cget("text") == "Apply"
    entry.delete(0, "end")
    assert submit.instate(["disabled"])
    clear.invoke()
    with (
        patch.object(CatalogService, "_write", side_effect=OSError("disk full")),
        patch("amc.gui.messagebox.showerror") as error,
    ):
        submit.invoke()
        error.assert_called_once()
    assert w.service.path.read_bytes() == before and dialog.winfo_exists()
    assert w.service.catalog.get(1).director == "Scott"
    assert any(
        "Retry or cancel" in str(widget.cget("text"))
        for widget in _descendants(dialog)
        if isinstance(widget, ttk.Label)
    )
    submit.invoke()
    real_root.update()
    assert load(w.service.path).get(1).director == ""
    assert w.table.selection() == ("1", "2") and w.table.focus() == "2"
    assert "Updated 1 of 2 selected." in w.status.cget("text")
    assert "Undo reverses" in w.status.cget("text")
    w.undo()
    assert "Updated 1" not in w.status.cget("text")
    assert load(w.service.path).get(1).director == "Scott"
    assert w.table.focus() == "2"


def test_batch_no_change_and_cancel(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.select_current_results()
    w.edit_selection()
    dialog = next(d for d in _toplevels(real_root) if d.title() == "Edit Selected Movies")
    entry = _labeled_entry(dialog, "Value")
    entry.insert(0, "   ")
    assert _buttons(dialog)["Apply"].instate(["disabled"])
    field = _labeled_widget(dialog, "Field")
    field.set("Director")
    field.event_generate("<<ComboboxSelected>>")
    entry.delete(0, "end")
    entry.insert(0, "Scott")
    assert _buttons(dialog)["Apply"].instate(["disabled"])
    entry.insert("end", "x")
    assert _buttons(dialog)["Apply"].instate(["!disabled"])
    _buttons(dialog)["Cancel"].invoke()
    assert not w.service.can_undo and load(w.service.path).get(1).director == "Scott"


def test_catalog_creation_saved_filter_and_grid(real_root, tmp_path):
    window = _open_window(real_root, tmp_path)
    window.search_text.set("Alien")
    window.view_filter.set("Missing rating")
    with patch("tkinter.simpledialog.askstring", return_value="Unrated"):
        window._save_filter()
    window.clear_filters()
    window._list_filters()
    window._search_menu.invoke("Unrated")
    assert window.search_text.get() == "Alien" and window.view_filter.get() == "Missing rating"
    window._fit_columns()
    window.view_menu.invoke("Show Custom Fields")
    path = tmp_path / "new.amc"
    with patch("amc.gui.filedialog.asksaveasfilename", return_value=str(path)):
        window.new_catalog()
    assert len(load(path)) == 0
    assert window.service.path == path and window.service.file_revision is not None
    assert len(load(tmp_path / "catalog.json")) == 1


def test_picture_clipboard_viewer_and_print_preview(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.service.upload_picture(1, _png_bytes(), embed=True)
    w.service.add(Movie(title="Arrival"))
    w.refresh()
    w.table.selection_set("1")
    w.copy_picture()
    w.table.selection_set("2")
    w.selection_changed()
    w.context_menu.invoke("Paste Picture")
    assert w.service.catalog.get(2).extras["native_picture_base64"]
    w.view_picture()
    real_root.update()
    viewer = next(d for d in _toplevels(real_root) if d.title() == "Arrival")
    for label in ("Rotate", "Fit", "+", "−", "100%"):
        _buttons(viewer)[label].invoke()
    viewer.destroy()
    w.print_preview()
    dialog = next(d for d in _toplevels(real_root) if d.title() == "Print Preview")
    target = tmp_path / "report.html"
    with (
        patch("amc.gui.filedialog.asksaveasfilename", return_value=str(target)),
        patch("amc.gui.webbrowser.open") as browser,
    ):
        _buttons(dialog)["Save and Preview"].invoke()
    browser.assert_called_once_with(target.resolve().as_uri())
    assert "Arrival" in target.read_text(encoding="utf-8")


def test_print_presets_save_reopen_apply_and_remove(real_root, tmp_path):
    from amc.preferences import PrintPreset, load_preferences

    window = _open_window(real_root, tmp_path)
    window.print_preview()
    dialog = _toplevels(real_root)[0]
    for label, value in (("Paper", "Letter"), ("Orientation", "Landscape"), ("Margin (mm)", "20")):
        _labeled_widget(dialog, label).set(value)
    with patch("tkinter.simpledialog.askstring", return_value="Booklet"):
        _buttons(dialog)["Save Print Preset"].invoke()
    saved = (PrintPreset("Booklet", "Letter", True, 20),)
    assert load_preferences(window.preferences_path).print_presets == saved
    dialog.destroy()
    window._preferences = load_preferences(window.preferences_path)
    window.print_preview()
    dialog = _toplevels(real_root)[0]
    picker = _labeled_widget(dialog, "Print preset")
    picker.set("Booklet")
    picker.event_generate("<<ComboboxSelected>>")
    assert _labeled_widget(dialog, "Paper").get() == "Letter"
    assert _labeled_widget(dialog, "Orientation").get() == "Landscape"
    assert _labeled_widget(dialog, "Margin (mm)").get() == "20"
    with (
        patch("tkinter.simpledialog.askstring", return_value="booklet"),
        patch("amc.gui.messagebox.askyesno", return_value=False),
    ):
        _buttons(dialog)["Save Print Preset"].invoke()
    assert load_preferences(window.preferences_path).print_presets == saved
    with (
        patch("amc.gui.messagebox.askyesno", return_value=True),
        patch("amc.gui_print.save_preferences", side_effect=OSError("read-only")),
        patch("amc.gui.messagebox.showerror") as error,
    ):
        _buttons(dialog)["Remove Print Preset"].invoke()
    error.assert_called_once()
    assert picker.get() == "Booklet"
    assert window._preferences.print_presets == saved
    with patch("amc.gui.messagebox.askyesno", return_value=True):
        _buttons(dialog)["Remove Print Preset"].invoke()
    assert not load_preferences(window.preferences_path).print_presets
    assert not picker.get()


def test_copy_links_tracks_single_selection_in_both_menus(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.service.replace(
        1, Movie(title="Alien", url="https://example.org/1", file_path=r"D:\My Films\Alien.mkv")
    )
    w.service.add(Movie(title="Moon"))
    w.refresh(reveal=1)
    w.table.selection_set("1")
    w.selection_changed()
    for label, expected in [
        ("Copy URL", "https://example.org/1"),
        ("Copy File Path", r"D:\My Films\Alien.mkv"),
    ]:
        assert len(w._menu_entries[label]) == 2
        for menu, index in w._menu_entries[label]:
            menu.invoke(index)
            assert w.clipboard_get() == expected
    for selection in [("2",), ("1", "2"), ()]:
        w.table.selection_set(selection)
        w.selection_changed()
        for label in ("Copy URL", "Copy File Path"):
            assert all(
                menu.entrycget(i, "state") == "disabled" for menu, i in w._menu_entries[label]
            )


def test_picture_file_clipboard_cancel_and_undo(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    image = tmp_path / "photo.png"
    image.write_bytes(_png_bytes())
    w.table.selection_set("1")
    with (
        patch("amc.gui_pictures.ImageGrab.grabclipboard", return_value=[str(image)]),
        patch("amc.gui_pictures.ask_storage", side_effect=[None, "store"]),
    ):
        w.paste_picture(system=True)
        assert not w.service.catalog.get(1).extras
        w.paste_picture(system=True)
    assert w.service.catalog.get(1).extras["native_picture_base64"]
    w.undo()
    assert not w.service.catalog.get(1).extras


def test_group_loan_cancel_apply_undo(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.service.replace(1, Movie(title="Alien", media_label="Disc"))
    w.service.add(Movie(title="Aliens", media_label="Disc"))
    w.refresh(reveal=1)
    w.table.selection_set("1")
    for action in ("Cancel", "Check Out"):
        w.loan_out()
        dialog = next(d for d in _toplevels(real_root) if d.title() == "Check out movie")
        _comboboxes(dialog)[0].set("Sam")
        next(c for c in _descendants(dialog) if isinstance(c, ttk.Checkbutton)).invoke()
        assert any(
            c.cget("text") == "Selected 1 · Loan includes 2"
            for c in _descendants(dialog)
            if isinstance(c, ttk.Label)
        )
        _buttons(dialog)[action].invoke()
        if action == "Cancel":
            assert not any(m.borrower for m in w.service.catalog)
    assert [m.borrower for m in w.service.catalog] == ["Sam", "Sam"]
    assert "Loan includes 2" in w.status.cget("text")
    w.undo()
    assert not any(m.borrower for m in w.service.catalog)


def test_html_template_editor_save_reopen_print_preserves_catalog(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.service.replace(1, Movie(title="Café <Life> & Co"))
    original = w.path.read_bytes()
    w.edit_html_template()
    dialog = next(d for d in _toplevels(real_root) if d.title() == "HTML Template Editor")
    editor = next(c for c in _descendants(dialog) if type(c) is tk.Text)
    editor.delete("1.0", "end")
    _buttons(dialog)["Insert Field"].invoke()
    real_root.update()
    template = tmp_path / "layout.html"
    output = tmp_path / "print.html"
    with (
        patch(
            "amc.template_editor.filedialog.asksaveasfilename",
            side_effect=[str(template), str(output)],
        ),
        patch("amc.template_editor.filedialog.askopenfilename", return_value=str(template)),
        patch("amc.template_editor.webbrowser.open") as browser,
    ):
        _buttons(dialog)["Save As..."].invoke()
        assert template.read_text() == "$$ITEM_FORMATTEDTITLE"
        _buttons(dialog)["Open..."].invoke()
        _buttons(dialog)["Save and Preview"].invoke()
        browser.assert_called_once()
        assert "Café &lt;Life&gt; &amp; Co" in output.read_text(encoding="utf-8")
    _buttons(dialog)["Close"].invoke()
    assert original == w.path.read_bytes()


def test_review_health_and_duplicate_commit(real_root, tmp_path):
    import time

    from amc.review import duplicate_window, health_window

    w = _open_window(real_root, tmp_path)
    w.service.add(Movie(title="Alien", year=1979, director="Ridley Scott"))
    health_window(w)
    end = time.monotonic() + 10
    while time.monotonic() < end:
        real_root.update()
        windows = [d for d in _toplevels(real_root) if d.title().startswith("Catalog Health —")]
        if windows:
            break
        time.sleep(0.02)
    assert windows
    tree = next(c for c in _descendants(windows[0]) if isinstance(c, ttk.Treeview))
    tree.selection_set("0")
    _buttons(windows[0])["Show Movie"].invoke()
    duplicate_window(w)
    review = next(d for d in _toplevels(real_root) if d.title() == "Review Duplicates")
    _buttons(review)["Compare..."].invoke()
    dialog = next(d for d in _toplevels(real_root) if d.title() == "Choose values")
    tree = next(c for c in _descendants(dialog) if isinstance(c, ttk.Treeview))
    tree.selection_set("director")
    _buttons(dialog)["Use Other"].invoke()
    with patch("amc.review.messagebox.askyesno", side_effect=[False, True]):
        _buttons(dialog)["Merge..."].invoke()
        assert len(w.service.catalog) == 2
        _buttons(dialog)["Merge..."].invoke()
    assert w.service.catalog.get(1).director == "Ridley Scott"
    assert len(w.service.catalog) == 1


def test_cleanup_preview_cancel_and_undo(real_root, tmp_path):
    from amc.review import clean_window

    w = _open_window(real_root, tmp_path)
    w.service.add(Movie(title="Moon", director="  Jones   "))
    w.refresh()
    w.select_current_results()
    clean_window(w)
    d = next(item for item in _toplevels(real_root) if item.title() == "Clean Selection")
    next(c for c in _descendants(d) if isinstance(c, tk.Listbox)).selection_set(0)
    for action in ("Cancel", "Apply to 1 movies"):
        _buttons(d)["Preview"].invoke()
        check = next(item for item in _toplevels(real_root) if item.title() == "Confirm changes")
        _buttons(check)[action].invoke()
    assert w.service.catalog.get(2).director == "Jones"
    w.undo()
    assert w.service.catalog.get(2).director == "  Jones   "


def test_media_scan_confirms_new_file(real_root, tmp_path):
    import time

    from amc.review import media_window

    w = _open_window(real_root, tmp_path)
    (tmp_path / "New.mkv").write_bytes(b"demo")
    with (
        patch("tkinter.filedialog.askdirectory", return_value=str(tmp_path)),
        patch("tkinter.simpledialog.askstring", return_value=""),
        patch("shutil.which", return_value=None),
    ):
        media_window(w)
    end = time.monotonic() + 12
    while time.monotonic() < end:
        real_root.update()
        windows = [d for d in _toplevels(real_root) if d.title().startswith("Media scan —")]
        if windows:
            break
        time.sleep(0.02)
    assert windows
    tree = next(c for c in _descendants(windows[0]) if isinstance(c, ttk.Treeview))
    tree.selection_set("0")
    with patch("amc.review.messagebox.askyesno", return_value=True):
        _buttons(windows[0])["Apply Selected"].invoke()
    assert w.service.catalog.get(2).file_path == str(tmp_path / "New.mkv")


def test_keyboard_palette_and_focus_labels(real_root, tmp_path):
    from dataclasses import replace

    from amc.accessibility import palette

    window = _open_window(real_root, tmp_path)
    window.search_entry.focus_force()
    real_root.update()
    assert "Search catalog" in real_root.title()
    window.search_entry.event_generate("<F6>")
    real_root.update()
    assert real_root.focus_get() is window.table
    assert real_root.title().endswith(" — Movies")
    window.action_buttons["Add"].focus_force()
    real_root.update()
    assert real_root.focus_get() is window.action_buttons["Add"]
    assert real_root.title().endswith(" — Add Movie")
    window.table.selection_set("1")
    real_root.update()
    window.action_buttons["Edit"].focus_force()
    real_root.update()
    assert real_root.focus_get() is window.action_buttons["Edit"]
    assert real_root.title().endswith(" — Edit Movie")
    palette(window)
    real_root.update()
    dialog = next(top for top in _toplevels(real_root) if top.title() == "Find a command")
    entry = next(w for w in dialog.winfo_children() if isinstance(w, ttk.Entry))
    results = next(w for w in dialog.winfo_children() if isinstance(w, tk.Listbox))
    entry.insert(0, "tools collections")
    assert results.size() == 1
    assert "Smart Collections" in results.get(0)
    dialog.destroy()
    for language, search, movies, add in (
        ("es", "Buscar en el catálogo", "Películas", "Añadir película"),
        ("fr", "Chercher dans le catalogue", "Films", "Ajouter un film"),
    ):
        window._preferences = replace(window._preferences, language=language)
        for control, label in (
            (window.search_entry, search),
            (window.table, movies),
            (window.action_buttons["Add"], add),
        ):
            control.focus_force()
            real_root.update()
            assert real_root.title().endswith(f" — {label}")


def test_workspace_theme_and_shortcuts(real_root, tmp_path, monkeypatch):
    from amc.workspace import customize, workspace

    window = _open_window(real_root, tmp_path)
    customize(window)
    real_root.update()
    top = next(d for d in _toplevels(real_root) if d.title() == "Workspace")
    controls = top.winfo_children()[0].winfo_children()
    boxes = [w for w in controls if isinstance(w, ttk.Combobox)]
    boxes[0].set("Dark")
    boxes[1].set("Statistics")
    next(w for w in controls if isinstance(w, ttk.Button) and w.cget("text") == "Apply").invoke()
    assert window.quick_menu.entrycget(0, "label") == "Statistics"
    target = tmp_path / "view.workspace"
    monkeypatch.setattr("tkinter.filedialog.asksaveasfilename", lambda **kw: str(target))
    monkeypatch.setattr("tkinter.filedialog.askopenfilename", lambda **kw: str(target))
    workspace(window, True)
    window.layout.set("Table")
    workspace(window, False)
    assert window.layout.get() == "Details"
    assert window._preferences.desktop_theme == "Dark"
    assert window.extra_details.cget("background") == window.details.cget("background")
    assert str(window.table.tag_configure("stripe", "background")) == "#20394e"
    style = ttk.Style(window)
    assert int(style.lookup("Catalog.Treeview", "rowheight")) >= window._grid_font.metrics(
        "linespace"
    )
    assert window.service.recent_edits() == []


@pytest.mark.parametrize(
    "language,translated", [("es", "Espacio de trabajo"), ("fr", "Espace de travail")]
)
def test_localized_workspace(real_root, tmp_path, language, translated):
    from amc.preferences import GuiPreferences, save_preferences
    from amc.workspace import customize

    save_preferences(GuiPreferences(language=language), tmp_path / "prefs.json")
    window = _open_window(real_root, tmp_path)
    customize(window)
    real_root.update()
    assert translated in [top.title() for top in _toplevels(real_root)]


def test_workspace_excludes_private_data_and_sync_preview(real_root, tmp_path, monkeypatch):
    from amc.preferences import GuiPreferences
    from amc.review import compare_window, insights_window
    from amc.translations import local
    from amc.workspace import snapshot

    prefs = GuiPreferences(
        last_catalog="private", player="private", search_history=("private",), csv_delimiter="tab"
    )
    saved = snapshot(prefs, GuiPreferences())
    assert "private" not in repr(saved) and saved.csv_delimiter == "tab"
    window = _open_window(real_root, tmp_path)
    assert local(window, "Save") == "Save"
    window.service.set_profile(1, {"Franchise": "Set", "Installment": "3"})
    window.refresh(reveal=1)
    insights_window(window)
    real_root.update()
    top = next(d for d in _toplevels(real_root) if d.title() == "Collection insights")
    box = next(w for w in top.winfo_children() if isinstance(w, ttk.Combobox))
    box.set("Franchise")
    box.event_generate("<<ComboboxSelected>>")
    real_root.update()
    top.destroy()
    other = tmp_path / "second.json"
    save(Catalog([Movie(number=1, title="Other")]), other)
    monkeypatch.setattr("tkinter.filedialog.askopenfilename", lambda **kw: str(other))
    compare_window(window, False)
    real_root.update()
    top = next(d for d in _toplevels(real_root) if d.title().startswith("Sync from"))
    top.destroy()
    assert window.service.catalog.get(1).title == "Alien"


def test_paste_selected_fields_and_script_sources(real_root, tmp_path):
    from amc.review import paste_fields_window, script_sources_window

    w = _open_window(real_root, tmp_path)
    w.table.selection_set("1")
    w._clipboard = [
        Movie(number=2, title="Other", director="Changed", borrower="Loan", checked=True)
    ]
    paste_fields_window(w)
    dialog = next(d for d in _toplevels(real_root) if d.title().startswith("Paste Selected"))
    tree = next(c for c in _descendants(dialog) if isinstance(c, ttk.Treeview))
    fields = {tree.item(i, "values")[1]: i for i in tree.get_children()}
    assert "borrower" not in fields and "checked" not in fields
    tree.selection_set(fields["director"])
    with patch("amc.review.messagebox.askokcancel", side_effect=[False, True]):
        _buttons(dialog)["Apply Selected"].invoke()
        assert w.service.catalog.get(1).director == "Scott"
        _buttons(dialog)["Apply Selected"].invoke()
    assert w.service.catalog.get(1).director == "Changed"
    assert w.service.catalog.get(1).title == "Alien"
    w.service.undo()
    assert w.service.catalog.get(1).director == "Scott"
    with patch("amc.review.messagebox.askyesno", return_value=True):
        script_sources_window(w)
    dialog = next(d for d in _toplevels(real_root) if d.title().startswith("Script Sources"))
    dialog.destroy()


def test_structure_preview_cancel_then_apply(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.service.add_custom_field_definition(
        namespace="native", tag="Shelf", label="Shelf", field_type="ftString"
    )
    w.edit_custom_field_definitions()
    editor = next(d for d in _toplevels(real_root) if "Structure…" in _buttons(d))
    _buttons(editor)["Structure…"].invoke()
    dialog = next(d for d in editor.winfo_children() if isinstance(d, tk.Toplevel))
    inputs = [c for c in dialog.winfo_children() if type(c) is ttk.Entry]
    inputs[0].delete(0, "end")
    inputs[0].insert(0, "Location")
    inputs[1].insert(0, "A")
    inputs[2].insert(0, "B")
    before = w.path.read_bytes()
    with patch("amc.review.messagebox.askokcancel", side_effect=[False, True]):
        _buttons(dialog)["Preview…"].invoke()
        assert w.path.read_bytes() == before
        _buttons(dialog)["Preview…"].invoke()
    assert load(w.path).get(1).extras["Location"] == "A"
    with patch.object(w, "_dialog") as editor_form:
        w.add()
    assert editor_form.call_args.args[0].extras["Location"] == "B"


def test_custom_column_sorts_numbers_with_missing_last_and_preserves_storage(real_root, tmp_path):
    from amc.custom_fields import with_custom_values

    window = _open_window(real_root, tmp_path)
    service = window.service
    service.add_custom_field_definition(
        namespace="native", tag="Shelf", label="Shelf", field_type="ftInteger"
    )
    for value in ("10", "2", "bad"):
        service.add(
            with_custom_values(Movie(title=value), service.catalog.metadata, {"Shelf": value})
        )
    before = service.path.read_bytes()
    window._show_custom.set(True)
    window._toggle_custom_columns()
    window.sort("custom_Shelf")
    assert window.table.get_children() == ("3", "2", "4", "1")
    window.sort("custom_Shelf")
    assert window.table.get_children() == ("2", "3", "4", "1")
    window.view_menu.invoke("Sort Movies...")
    dialog = _toplevels(real_root)[0]
    assert _comboboxes(dialog)[0].get() == "Shelf [Shelf]"
    _buttons(dialog)["Apply"].invoke()
    window.destroy()
    reopened = CatalogWindow(real_root, service.path, preferences_path=tmp_path / "prefs.json")
    assert reopened.table.get_children() == ("2", "3", "4", "1")
    assert service.path.read_bytes() == before


@pytest.mark.parametrize("error", [ImportError, TypeError])
def test_photo_preserves_color_and_transparency_without_pillow_bridge(real_root, error):
    from amc.gui_common import _tk_photo

    image = Image.new("RGBA", (2, 1))
    image.putpixel((0, 0), (12, 34, 56, 255))
    with patch("amc.gui.ImageTk.PhotoImage", side_effect=error):
        photo = _tk_photo(image, master=real_root)
    assert photo.get(0, 0) == (12, 34, 56)
    assert photo.transparency_get(1, 0)


def test_filter_disclosure_and_single_refresh_reset(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    assert not w.group_picker.winfo_ismapped()
    _buttons(w)["More filters"].invoke()
    real_root.update()
    assert w.group_picker.winfo_ismapped()
    w.search_field.set("Title")
    w.search_whole_field.set(True)
    _buttons(w)["Fewer filters"].invoke()
    real_root.update()
    assert not w.group_picker.winfo_ismapped()
    assert w.filter_summary.cget("text") == "Active options 2"
    w.search_text.set("missing")
    assert w.filter_summary.cget("text") == "No matches"
    with patch.object(w, "refresh", wraps=w.refresh) as refresh:
        w.clear_filters()
        refresh.assert_called_once()
    assert w.table.get_children() == ("1",)
    assert w.filter_summary.cget("text") == ""


def test_find_movie_field_restores_grab_and_draft(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.table.selection_set("1")
    w.edit()
    editor = next(d for d in _toplevels(real_root) if d.title() == "Edit movie")
    title = _labeled_entry(editor, "Title")
    title.insert("end", " draft")
    title.focus_force()
    real_root.update()
    title.event_generate("<Control-f>")
    real_root.update()
    picker = next(d for d in _toplevels(real_root) if d.title() == "Find a field")
    query = next(c for c in picker.winfo_children() if isinstance(c, ttk.Entry))
    query.focus_force()
    query.insert(0, "watched date")
    real_root.update()
    query.event_generate("<Return>")
    real_root.update()
    assert not picker.winfo_exists()
    assert editor.grab_current() is editor
    assert real_root.focus_get() is _labeled_entry(editor, "Date Watched")
    assert title.get() == "Alien draft"
    _buttons(editor)["Find a field"].invoke()
    picker = next(d for d in _toplevels(real_root) if d.title() == "Find a field")
    picker.focus_force()
    real_root.update()
    picker.event_generate("<Escape>")
    real_root.update()
    assert editor.grab_current() is editor and title.get() == "Alien draft"
    assert load(w.service.path).get(1).title == "Alien"


def test_legacy_terms_and_first_steps(real_root, tmp_path):
    from amc.accessibility import palette

    window = _open_window(real_root, tmp_path)
    file_menu = real_root.nametowidget(window.menubar.entrycget("File", "menu"))
    file_menu.invoke("Get started...")
    dialog = _toplevels(real_root)[0]
    original = window.path.read_bytes()
    with patch("amc.getting_started.filedialog.askdirectory", return_value=""):
        _buttons(dialog)["Explore a sample collection"].invoke()
    assert window.path.read_bytes() == original
    window.table.selection_set("1")
    real_root.update()
    palette(window)
    dialog = _toplevels(real_root)[0]
    entry = next(w for w in dialog.winfo_children() if isinstance(w, ttk.Entry))
    results = next(w for w in dialog.winfo_children() if isinstance(w, tk.Listbox))
    for query, target in [
        ("from script", "Get Information from Script"),
        ("scripting", "AMC Script Manager"),
        ("manage fields", "Add Custom Field"),
        ("grid fields", "Arrange Movie Columns"),
        ("stretch list", "Stretch List"),
    ]:
        entry.delete(0, tk.END)
        entry.insert(0, query)
        assert any(target in row for row in results.get(0, "end"))
    dialog.destroy()
    help_menu = real_root.nametowidget(window.menubar.entrycget("Help", "menu"))
    help_menu.invoke("Where is this feature?")
    _buttons(_toplevels(real_root)[0])["Close"].invoke()


def test_migration_assistant_invalidates_preview_and_opens_verified_copy(real_root, tmp_path):
    from time import monotonic, sleep

    from amc.getting_started import assistant

    window = _open_window(real_root, tmp_path)
    source = window.path
    original = source.read_bytes()
    with patch("amc.getting_started.common_folders", return_value=(tmp_path,)):
        assistant(window)
    dialog = _toplevels(real_root)[0]
    buttons = _buttons(dialog)
    copy = buttons["Create working copy"]
    assert copy.instate(["disabled"])

    def wait_for(condition):
        deadline = monotonic() + 15
        while not condition():
            assert monotonic() < deadline
            real_root.update()
            sleep(0.01)

    buttons["Preview"].invoke()
    wait_for(lambda: copy.instate(["!disabled"]))
    _comboboxes(dialog)[0].set("")
    assert copy.instate(["disabled"])
    _comboboxes(dialog)[0].set(str(source))
    buttons["Preview"].invoke()
    wait_for(lambda: copy.instate(["!disabled"]))
    with (
        patch("amc.getting_started.filedialog.askdirectory", return_value=str(tmp_path)),
        patch("amc.getting_started.messagebox.askokcancel", return_value=True),
        patch("amc.getting_started.messagebox.showinfo") as info,
    ):
        copy.invoke()
        wait_for(lambda: not dialog.winfo_exists())
        info.assert_called_once()
    assert window.path == tmp_path / "AMC Migration" / "Collection" / "catalog.json"
    assert window.service.catalog.get(1).title == "Alien"
    assert source.read_bytes() == original


def test_snapshot_and_portable_recovery(real_root, tmp_path):
    from amc.portable import migration_wizard

    w = _open_window(real_root, tmp_path)
    source = w.path
    original = source.read_bytes()
    archive = tmp_path / "backup.zip"
    with (
        patch("tkinter.messagebox.askyesnocancel", side_effect=[None, True, True, False, False]),
        patch("tkinter.messagebox.askokcancel", side_effect=[False, True]),
        patch("tkinter.messagebox.showinfo") as info,
        patch("tkinter.messagebox.showerror") as error,
        patch("tkinter.filedialog.askopenfilenames", return_value=()),
        patch("tkinter.filedialog.asksaveasfilename", return_value=str(archive)),
        patch("tkinter.filedialog.askopenfilename", return_value=str(archive)),
        patch("tkinter.filedialog.askdirectory", return_value=str(tmp_path)),
        patch("tkinter.simpledialog.askstring", side_effect=["..", "Restored"]),
    ):
        migration_wizard(w)
        migration_wizard(w)
        assert not archive.exists()
        migration_wizard(w)
        info.assert_called_once()
        migration_wizard(w)
        error.assert_called_once()
        assert w.path == source
        migration_wizard(w)
    assert w.path == tmp_path / "Restored" / "catalog.json"
    assert load(w.path).get(1).title == "Alien"
    recovered = tmp_path / "Recovered.json"
    with (
        patch(
            "tkinter.filedialog.askopenfilename",
            side_effect=["", str(tmp_path / "gone.json"), *[str(source)] * 3],
        ),
        patch(
            "tkinter.filedialog.asksaveasfilename", side_effect=["", str(source), str(recovered)]
        ),
        patch("tkinter.messagebox.showerror") as error,
    ):
        for _ in range(4):
            w.recover_snapshot()
        assert error.call_count == 2 and not recovered.exists()
        w.recover_snapshot()
    assert w.path == recovered and load(recovered).get(1).title == "Alien"
    assert source.read_bytes() == original


def test_sample_restore_and_more_tools(real_root, tmp_path):
    from amc.getting_started import restore, welcome

    w = _open_window(real_root, tmp_path)
    original = w.path
    welcome(w)
    dialog = _toplevels(real_root)[0]
    more = next(c for c in _descendants(dialog) if isinstance(c, ttk.Checkbutton))
    for visible in (True, False):
        more.invoke()
        real_root.update()
        assert bool(_buttons(dialog)["Load Workspace"].winfo_ismapped()) is visible
    with patch("tkinter.filedialog.askdirectory", return_value=str(tmp_path)):
        (tmp_path / "AMC Sample").mkdir()
        _buttons(dialog)["Explore a sample collection"].invoke()
        assert w.path == tmp_path / "AMC Sample 2" / "Sample.json"
        archive = w.path.parent / "Reset.zip"
        with (
            patch(
                "tkinter.filedialog.askopenfilename", side_effect=["", str(original), str(archive)]
            ),
            patch("tkinter.messagebox.showerror") as error,
        ):
            restore(w)
            restore(w)
            error.assert_called_once()
            assert w.path.name == "Sample.json"
            restore(w)
    assert w.path == tmp_path / "Restored AMC" / "catalog.json" and len(load(w.path)) == 5
    assert load(original).get(1).title == "Alien"


def _start_sync(real_root, window, *paths):
    """Choose the other copy and the common copy, and compare. Return the open dialogs."""
    from amc.gui_sync import sync_window

    with patch("tkinter.filedialog.askopenfilename", side_effect=[str(path) for path in paths]):
        sync_window(window)
        for button in _descendants(_toplevels(real_root)[0]):
            if isinstance(button, ttk.Button) and button.cget("text") == "Browse...":
                button.invoke()
    _buttons(_toplevels(real_root)[0])["Compare"].invoke()
    return _toplevels(real_root)


def _finish_sync(real_root, dialog):
    """Synchronize, and close the last window without a new common copy."""
    _buttons(dialog)["Synchronize..."].invoke()
    _buttons(_toplevels(dialog)[0])["Synchronize"].invoke()
    (finished,) = _toplevels(real_root)
    with patch("tkinter.messagebox.askyesno", return_value=True):
        _buttons(finished)["Close"].invoke()


def test_sync_conflict_cancellation_confirmation_and_reopen(real_root, tmp_path):
    from dataclasses import replace

    from amc.gui_sync import sync_window

    w = _open_window(real_root, tmp_path)
    w.service.enable_identities()
    base = tmp_path / "base.json"
    other = tmp_path / "other.json"
    for path in [base, other]:
        path.write_bytes(w.path.read_bytes())
    right = CatalogService(other)
    right.replace(1, replace(right.catalog.get(1), title="New", year=1980))
    w.service.replace(1, replace(w.service.catalog.get(1), title="Local", producer="Test"))
    original = (w.path.read_bytes(), other.read_bytes())
    with patch("tkinter.messagebox.showinfo") as info:
        sync_window(w)
        (start,) = _toplevels(real_root)
        _buttons(start)["Compare"].invoke()
        info.assert_called_once()
        _buttons(start)["Close"].invoke()
        assert not _toplevels(real_root)
    with patch("tkinter.messagebox.showerror") as error:
        (dialog,) = _start_sync(real_root, w, other, base)
        buttons = _buttons(dialog)
        tree = next(c for c in _descendants(dialog) if isinstance(c, ttk.Treeview))
        fields = {tree.set(row, "field"): row for row in tree.get_children()}
        assert set(fields) == {"Title", "Year", "Producer"}
        # Nothing is chosen at first, also not the changes of one copy.
        assert {tree.set(row, "choice") for row in fields.values()} == {"—"}
        assert buttons["Synchronize..."].instate(["disabled"])
        buttons["Choose All One-Sided Changes"].invoke()
        assert tree.set(fields["Title"], "choice") == "—"
        tree.selection_set(fields["Title"])
        buttons["Use Other Copy"].invoke()
        assert tree.set(fields["Title"], "choice") == "Other copy"
        buttons["Synchronize..."].invoke()
        (summary,) = _toplevels(dialog)
        _buttons(summary)["Cancel"].invoke()
        assert (w.path.read_bytes(), other.read_bytes()) == original
        _finish_sync(real_root, dialog)
        error.assert_not_called()
    for path in (w.path, other):
        movie = load(path).get(1)
        assert (movie.title, movie.year, movie.producer) == ("New", 1980, "Test")
    assert load(base).get(1).title == "Alien"


def test_three_way_sync_confirms_deletion_before_writing(real_root, tmp_path):
    window = _open_window(real_root, tmp_path)
    window.service.add(Movie(title="Remove example"))
    window.service.enable_identities()
    base = tmp_path / "base.json"
    other = tmp_path / "other.json"
    for path in (base, other):
        path.write_bytes(window.path.read_bytes())
    CatalogService(other).remove(2)
    original = window.path.read_bytes()
    (dialog,) = _start_sync(real_root, window, other, base)
    buttons = _buttons(dialog)
    tree = next(widget for widget in _descendants(dialog) if isinstance(widget, ttk.Treeview))
    (row,) = tree.get_children()
    assert tree.set(row, "status") == "Deleted in other copy"
    # Choosing all changes at once asks about the deletion. Cancel leaves it open.
    with patch("tkinter.messagebox.askokcancel", side_effect=[False, True]) as confirm:
        buttons["Choose All One-Sided Changes"].invoke()
        assert tree.set(row, "choice") == "—"
        buttons["Choose All One-Sided Changes"].invoke()
    assert "1 deletion(s)" in confirm.call_args.args[1]
    assert tree.set(row, "choice") == "Delete"
    buttons["Synchronize..."].invoke()
    (summary,) = _toplevels(dialog)
    text = next(widget for widget in _descendants(summary) if isinstance(widget, tk.Text))
    assert "1 movie(s) deleted" in text.get("1.0", "end")
    _buttons(summary)["Cancel"].invoke()
    assert window.path.read_bytes() == original
    _finish_sync(real_root, dialog)
    assert len(load(window.path)) == 1
    assert len(load(base)) == 2


def test_three_way_sync_manually_pairs_and_reviews_fields(real_root, tmp_path):
    window = _open_window(real_root, tmp_path)
    window.service.enable_identities()
    base = CatalogService(tmp_path / "base.json")
    other = CatalogService(tmp_path / "other.json")
    base.add(Movie(title="Alien", year=1979, director="Scott"))
    other.add(Movie(title="Alien", year=1980, director="Scott"))
    base.enable_identities()
    other.enable_identities()
    original = window.path.read_bytes()
    (dialog,) = _start_sync(real_root, window, other.path, base.path)
    tree = next(widget for widget in _descendants(dialog) if isinstance(widget, ttk.Treeview))
    buttons = _buttons(dialog)

    def statuses():
        return {tree.set(row, "status") for row in tree.get_children()}

    buttons["Pair Movies..."].invoke()
    (pairs,) = _toplevels(dialog)
    _buttons(pairs)["Cancel"].invoke()
    assert statuses() == {"New in this copy", "New in other copy"}
    buttons["Pair Movies..."].invoke()
    (pairs,) = _toplevels(dialog)
    with patch("tkinter.messagebox.showinfo") as info:
        _buttons(pairs)["Pair"].invoke()
        info.assert_called_once()
    for table in _treeviews(pairs):
        table.selection_set("1")
    _buttons(pairs)["Pair"].invoke()
    fields = {tree.set(row, "field"): row for row in tree.get_children()}
    assert set(fields) == {"Year", "Same movie"} and statuses() == {
        "Changed in other copy",
        "Can be combined",
    }
    assert window.path.read_bytes() == original
    tree.selection_set(fields["Year"])
    buttons["Use Other Copy"].invoke()
    _finish_sync(real_root, dialog)
    assert load(window.path).get(1).year == 1980


def test_collection_activity_insights_and_filters(real_root, tmp_path):
    from amc.identity import activity
    from amc.review import collection_window, insights_window

    w = _open_window(real_root, tmp_path)

    def open_collection():
        w.table.selection_set("1")
        collection_window(w)
        return _buttons(_toplevels(real_root)[0])

    buttons = open_collection()
    with (
        patch("tkinter.simpledialog.askstring", side_effect=[None, "invalid", "2025-01-02"]),
        patch("tkinter.messagebox.showerror") as error,
    ):
        for _ in range(3):
            buttons["Log viewing"].invoke()
        error.assert_called_once()
    assert activity(load(w.path).metadata, 1)["views"] == ["2025-01-02"]
    open_collection()["Toggle favorite"].invoke()
    open_collection()["Favorites"].invoke()
    assert w._collection_rule == "favorite" and w.table.get_children() == ("1",)
    w.table.selection_remove("1")
    collection_window(w)
    _buttons(_toplevels(real_root)[0])["Pick a random visible movie"].invoke()
    assert w.table.selection() == ("1",) and w.table.focus() == "1"
    insights_window(w)
    dialog = _toplevels(real_root)[0]
    _buttons(dialog)["Edit selected movie"].invoke()
    form = _toplevels(dialog)[0]
    _labeled_entry(form, "Shelf").insert(0, "South")
    price = _labeled_entry(form, "Price")
    price.insert(0, "oops")
    with patch("tkinter.messagebox.showerror") as error:
        _buttons(form)["Save"].invoke()
        error.assert_called_once()
    price.delete(0, "end")
    _buttons(form)["Save"].invoke()
    assert activity(load(w.path).metadata, 1)["profile"]["Shelf"] == "South"
    tree = next(c for c in _descendants(dialog) if isinstance(c, ttk.Treeview))
    tree.selection_set(tree.get_children()[0])
    _buttons(dialog)["Show movies"].invoke()
    assert w.table.get_children() == ("1",) and not dialog.winfo_exists()


def test_cleanup_preset_rejects_invalid_input_without_overwriting_catalog(real_root, tmp_path):
    from amc.review import clean_window

    w = _open_window(real_root, tmp_path)
    w.table.selection_set("1")
    original = w.path.read_bytes()
    clean_window(w)
    dialog = _toplevels(real_root)[0]
    buttons = _buttons(dialog)
    fields = next(c for c in _descendants(dialog) if isinstance(c, tk.Listbox))
    fields.selection_set(0)
    mode = _comboboxes(dialog)[0]
    mode.set("Replace")
    entries = [c for c in _descendants(dialog) if isinstance(c, ttk.Entry) and c is not mode]
    entries[0].insert(0, "Alien")
    preset = tmp_path / "example.cleanup"
    with (
        patch("tkinter.filedialog.asksaveasfilename", side_effect=["", str(w.path), str(preset)]),
        patch("tkinter.filedialog.askopenfilename", return_value=str(preset)),
        patch("tkinter.messagebox.showerror") as error,
    ):
        for _ in range(3):
            buttons["Save preset"].invoke()
        error.assert_called_once()
        fields.selection_clear(0, "end")
        mode.current(0)
        entries[0].delete(0, "end")
        buttons["Load preset"].invoke()
        assert (
            fields.curselection() == (0,)
            and mode.get() == "Replace"
            and entries[0].get() == "Alien"
        )
        preset.write_text('[["oops"],"Replace","",""]')
        buttons["Load preset"].invoke()
        assert error.call_count == 2
    assert w.path.read_bytes() == original


def test_repair_ambiguous_links_drop_and_export(real_root, tmp_path):
    from dataclasses import replace
    from types import SimpleNamespace

    w = _open_window(real_root, tmp_path)
    w.table.selection_set("1")
    poster = tmp_path / "poster.png"
    poster.write_bytes(_png_bytes())
    original = w.path.read_bytes()
    with (
        patch(
            "tkinter.filedialog.askdirectory",
            side_effect=["", str(tmp_path), str(tmp_path), str(tmp_path)],
        ),
        patch("tkinter.messagebox.askyesno", side_effect=[False, True]),
        patch("amc.gui_pictures.ask_storage", side_effect=[None, "store"]),
        patch("tkinter.messagebox.showinfo") as info,
        patch("tkinter.messagebox.showerror") as error,
    ):
        w.repair_links()
        w.service.replace(1, replace(w.service.catalog.get(1), picture="gone/poster.png"))
        duplicate = tmp_path / "sub" / poster.name
        duplicate.parent.mkdir()
        duplicate.write_bytes(poster.read_bytes())
        w.repair_links()
        w.repair_links()
        assert info.call_count == 2
        duplicate.unlink()
        w.repair_links()
        assert load(w.path).get(1).picture == "gone/poster.png"
        w.repair_links()
        assert (tmp_path / load(w.path).get(1).picture).resolve() == poster
        event = SimpleNamespace(widget=w, data=())
        assert w._drop_picture(event) == "refuse_drop"
        event.data = (str(w.path),)
        assert w._drop_picture(event) == "refuse_drop"
        event.data = (str(poster),)
        assert w._drop_picture(event) == "refuse_drop"
        assert w._drop_picture(event) == "copy"
        assert load(w.path).get(1).extras["native_picture_base64"]
        export = tmp_path / "export.png"
        nfo = tmp_path / "movie.nfo"
        with patch(
            "tkinter.filedialog.asksaveasfilename",
            side_effect=["", str(w.path), str(export), "", str(w.path), str(nfo)],
        ):
            for _ in range(3):
                w.export_artwork()
            for _ in range(3):
                w.export_nfo()
        assert error.call_count == 3
        assert export.read_bytes() == poster.read_bytes()
        assert "Alien" in nfo.read_text(encoding="utf-8")
        assert w.path.read_bytes() != original and load(w.path).get(1).title == "Alien"


def test_media_player_confirmation_and_failure(real_root, tmp_path):
    from dataclasses import replace

    w = _open_window(real_root, tmp_path)
    w.table.selection_set("1")
    video = tmp_path / "movie file.mp4"
    video.touch()
    player = tmp_path / "Example Player"
    with (
        patch("tkinter.messagebox.askyesnocancel", side_effect=[None, True, True, False]),
        patch("tkinter.filedialog.askopenfilename", side_effect=["", str(player)]),
        patch("tkinter.messagebox.askyesno", side_effect=[False, True, True]),
        patch("tkinter.messagebox.showerror") as error,
        patch("subprocess.Popen") as launch,
    ):
        w.open_media(False)
        for _ in range(3):
            w.choose_player()
        w.service.replace(1, replace(w.service.catalog.get(1), file_path=video.name))
        w.open_media(False)
        w.open_media(False)
        launch.assert_not_called()
        assert error.call_count == 2
        player.touch()
        w.open_media(False)
        launch.assert_called_once_with([str(player), str(video.resolve())])
        w.choose_player()
        assert not w._preferences.player


def test_csv_import_cancel_invalid_settings_and_cut_failure(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    original = w.path.read_bytes()
    csv = tmp_path / "films.csv"
    csv.write_bytes("Number;Title\n2;Café\n".encode("cp1252"))

    def answer(button: str, **values: str) -> None:
        dialog = next(item for item in _toplevels(real_root) if item.title() == "CSV import")
        for label, value in values.items():
            _labeled_widget(dialog, label.replace("_", " ")).set(value)
        _buttons(dialog)[button].invoke()

    def refused_then_cancelled(**values: str) -> None:
        answer("Continue", **values)
        answer("Cancel")

    with (
        patch("tkinter.filedialog.askopenfilename", return_value=str(csv)),
        patch("tkinter.messagebox.showerror") as error,
        patch.object(w, "_show_import_preview") as preview,
    ):
        for step, expected in (
            (lambda: answer("Cancel"), 0),
            (lambda: refused_then_cancelled(Separator="pipe"), 1),
            (lambda: refused_then_cancelled(Separator="'", Quote_character="'"), 2),
            # The file is not UTF-8.
            (lambda: answer("Continue", Separator="Semicolon", Text_encoding="UTF-8"), 3),
        ):
            real_root.after(50, step)
            w.import_catalog()
            assert error.call_count == expected
            preview.assert_not_called()
            assert w._preferences.csv_encoding == "utf-8-sig"
        real_root.after(
            50, lambda: answer("Continue", Separator="Semicolon", Text_encoding="Windows-1252")
        )
        w.import_catalog()
        assert error.call_count == 3
        preview.assert_called_once()
        assert w._preferences.csv_encoding == "cp1252" and w.path.read_bytes() == original
    w.table.selection_set("1")
    with (
        patch("tkinter.messagebox.askyesno", side_effect=[False, True, True]),
        patch("tkinter.messagebox.showerror") as error,
    ):
        w.cut_movies()
        with patch.object(w.service, "remove_many", side_effect=OSError("disk full")):
            w.cut_movies()
        error.assert_called_once()
        assert w.path.read_bytes() == original and not w._clipboard
        w.cut_movies()
    assert not len(load(w.path))
    w.paste_movies()
    assert next(iter(load(w.path))).title == "Alien"


def test_workspace_drag_recent_and_damaged_file(real_root, tmp_path):
    from amc.workspace import customize, recent, workspace

    w = _open_window(real_root, tmp_path)
    customize(w)
    real_root.update()
    dialog = _toplevels(real_root)[0]
    fields = next(c for c in _descendants(dialog) if isinstance(c, tk.Listbox))
    first = fields.get(0)

    def drag(a, b):
        fields.event_generate("<Button-1>", x=5, y=fields.bbox(a)[1] + 2)
        fields.event_generate("<ButtonRelease-1>", x=5, y=fields.bbox(b)[1] + 2)

    fields.selection_clear(0, "end")
    drag(0, 0)
    drag(0, 0)
    with patch("tkinter.messagebox.showwarning") as warn:
        _buttons(dialog)["Apply"].invoke()
        warn.assert_called_once()
    drag(0, 1)
    _buttons(dialog)["Apply"].invoke()
    assert w._preferences.detail_fields == (first,)
    bad = tmp_path / "bad.workspace"
    bad.write_text("{}")
    with (
        patch("tkinter.filedialog.askopenfilename", side_effect=["", str(w.path), str(bad)]),
        patch("tkinter.messagebox.showerror") as error,
    ):
        for _ in range(3):
            workspace(w, False)
        assert error.call_count == 2 and w._preferences.detail_fields == (first,)
    w.service.add(Movie(title="Second"))
    w.search_text.set("Alien")
    w.refresh()
    assert not w.table.exists("2")
    recent(w)
    dialog = _toplevels(real_root)[0]
    tree = next(c for c in _descendants(dialog) if isinstance(c, ttk.Treeview))
    tree.selection_set("0")
    _buttons(dialog)["Show movie"].invoke()
    assert w.table.selection() == ("2",)


def test_poster_visual_regression_linked_embedded_and_missing(real_root, tmp_path):
    """Compare actual Tk pixel colors and aspect ratio across storage modes."""
    from dataclasses import replace

    w = _open_window(real_root, tmp_path)
    poster = tmp_path / "two-tone.png"
    image = Image.new("RGB", (640, 360), "#335577")
    image.paste("#ccaa44", (320, 0, 640, 360))
    image.save(poster)
    for embed in (False, True):
        w.service.set_picture(1, poster, embed=embed)
        w._show_poster(w.service.catalog.get(1))
        real_root.update()
        photo = w.poster_image
        assert (photo.width(), photo.height()) == (320, 180)
        assert tuple(real_root.tk.call(str(photo), "get", 50, 90)) == (51, 85, 119)
        assert tuple(real_root.tk.call(str(photo), "get", 270, 90)) == (204, 170, 68)
    w._show_poster(replace(w.service.catalog.get(1), extras={}, picture="gone.png"))
    assert w.poster_image is None and "gone.png" in w.poster.cget("text")


@pytest.mark.parametrize("scale", [1.0, 1.5])
def test_welcome_actions_fit_without_overlap(real_root, tmp_path, scale):
    from amc.getting_started import welcome

    real_root.tk.call("tk", "scaling", scale * 96 / 72)
    w = _open_window(real_root, tmp_path)
    welcome(w)
    dialog = _toplevels(real_root)[0]
    more = next(c for c in _descendants(dialog) if isinstance(c, ttk.Checkbutton))
    more.invoke()
    real_root.update()
    controls = sorted([more, *_buttons(dialog).values()], key=lambda c: c.winfo_rooty())
    bottom = dialog.winfo_rooty()
    for control in controls:
        assert control.winfo_ismapped()
        assert control.winfo_width() >= control.winfo_reqwidth()
        assert control.winfo_rooty() >= bottom, control.cget("text")
        bottom = control.winfo_rooty() + control.winfo_height()
    assert bottom <= dialog.winfo_rooty() + dialog.winfo_height()


def test_offline_update_messages_and_browser_fallback(real_root, tmp_path):
    from amc import updates

    w = _open_window(real_root, tmp_path)
    release = updates.AvailableUpdate("v2", "https://example.org/release", None)
    package = updates.AvailableUpdate(
        "v2", "https://example.org/release", "https://example.org/download"
    )
    with (
        patch(
            "amc.gui.updates.check_for_update",
            side_effect=[None, updates.UpdateCheckError("offline"), release, package, release],
        ) as check,
        patch("amc.gui.Thread") as thread,
        patch.object(w, "after") as schedule,
        patch("tkinter.messagebox.askyesno", side_effect=[False, True, True, True]),
        patch("tkinter.messagebox.showinfo") as info,
        patch("tkinter.messagebox.showwarning") as warn,
        patch("amc.gui.webbrowser.open", side_effect=[OSError("browser"), True, False]) as browser,
    ):
        for _ in range(5):
            w.check_for_updates()
            w.check_for_updates()
            finish = schedule.call_args.args[1]
            finish()
            assert w._checking_updates
            thread.call_args.kwargs["target"]()
            finish()
            assert not w._checking_updates
        assert check.call_count == thread.call_count == 5
        info.assert_called_once()
        assert warn.call_count == 2
        assert [c.args[0] for c in browser.call_args_list] == [
            release.release_url,
            package.download_url,
            release.release_url,
        ]


def test_title_jump_check_and_column_drag_preserve_selected_row(real_root, tmp_path):
    from types import SimpleNamespace

    w = _open_window(real_root, tmp_path)
    w.service.add(Movie(title="Avatar"))
    w.refresh()
    assert w._type_title(SimpleNamespace(state=4, char="A")) is None
    with patch("amc.gui_menus.time.monotonic", side_effect=[10, 10.3, 12, 15]):
        for key, number in [("A", "1"), ("v", "2"), ("z", "2"), ("a", "1")]:
            w._type_title(SimpleNamespace(state=0, char=key))
            assert w.table.selection() == (number,)
    w._check_results(True)
    w._check_results(True)
    assert all(m.checked for m in load(w.path))
    event = SimpleNamespace(x=1, y=5)
    with (
        patch.object(w.table, "identify_region", return_value="cell"),
        patch.object(w.table, "identify_row", return_value="2"),
        patch.object(w, "_column_at", return_value="checked"),
    ):
        assert w._start_movie_column_resize(event) == "break"
    assert not load(w.path).get(2).checked
    initial = w._preferences.movie_column_order
    with (
        patch.object(w.table, "identify_region", return_value="heading"),
        patch.object(w, "_column_at", side_effect=initial[:2]),
    ):
        w._start_movie_column_resize(event)
        w._finish_movie_column_resize(event)
    assert w._preferences.movie_column_order[:2] == initial[:2][::-1]
    w.table.selection_set("1")
    w.set_selection_color_tag(2)
    w.set_selection_color_tag(2)
    assert load(w.path).get(1).color_tag == 2


def test_system_image_variants_and_saved_search_history(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.table.selection_set("1")
    original = w.path.read_bytes()
    with (
        patch(
            "amc.gui_pictures.ImageGrab.grabclipboard",
            side_effect=[None, [str(w.path)], Image.new("RGB", (4, 3), "red")],
        ),
        patch("tkinter.messagebox.showerror") as error,
    ):
        w.paste_picture()
        w.paste_picture(system=True)
        w.paste_picture(system=True)
        assert error.call_count == 3 and w.path.read_bytes() == original
        w.paste_picture(system=True)
        assert load(w.path).get(1).extras["native_picture_base64"]
    w.search_text.set("Alien")
    w._remember_search()
    w._remember_search()
    with patch("tkinter.simpledialog.askstring", side_effect=[" ", "Science fiction"]):
        w._save_filter()
        w._save_filter()
    w._list_filters()
    assert "Science fiction" in _menu_labels(w._search_menu)
    with patch("tkinter.messagebox.askyesno", side_effect=[False, True]):
        w._clear_history()
        assert w._preferences.search_history == ("Alien",)
        w._clear_history()
    assert not w._preferences.search_history and not w._preferences.saved_filters


def test_migration_browse_invalid_source_and_cancel(real_root, tmp_path):
    from time import monotonic, sleep

    from amc.getting_started import assistant

    w = _open_window(real_root, tmp_path)
    with patch("amc.getting_started.common_folders", return_value=()):
        assistant(w)
    dialog = _toplevels(real_root)[0]
    buttons = _buttons(dialog)
    pick = [
        c for c in _descendants(dialog) if isinstance(c, ttk.Button) and c.cget("text") == "Browse"
    ]
    with (
        patch("tkinter.filedialog.askopenfilename", return_value=str(tmp_path)),
        patch("tkinter.filedialog.askdirectory", return_value=str(tmp_path)),
    ):
        for button in pick:
            button.invoke()
    assert [box.get() for box in _comboboxes(dialog)] == [str(tmp_path)] * 2
    buttons["Preview"].invoke()
    deadline = monotonic() + 15
    while buttons["Preview"].instate(["disabled"]):
        assert monotonic() < deadline
        real_root.update()
        sleep(0.01)
    text = next(c for c in _descendants(dialog) if isinstance(c, tk.Text))
    assert "Choose an AMC" in text.get("1.0", "end")
    assert buttons["Create working copy"].instate(["disabled"])
    buttons["Cancel"].invoke()
    assert not dialog.winfo_exists() and w.path == tmp_path / "catalog.json"


def _answer_pickers(choose):
    """Answer each choice window of a script. *choose* gets the entries and returns one.

    Windows for text keep the text that the script suggests.
    """

    def answer(dialog):
        if not _treeviews(dialog):
            _buttons(dialog)["OK"].invoke()
            return
        table = _treeviews(dialog)[0]
        rows = [row for top in table.get_children() for row in (top, *table.get_children(top))]
        labels = {table.item(row, "text"): row for row in rows if not row.startswith("h")}
        chosen = choose(list(labels))
        if chosen is None:
            dialog.destroy()
            return
        if chosen:
            table.selection_set(labels[chosen])
        dialog.update()
        _buttons(dialog)["OK"].invoke()

    return patch.object(tk.Toplevel, "wait_window", answer)


def test_script_folder_options_lock_and_offline_preview(real_root, tmp_path, monkeypatch):
    folder = tmp_path / "Legacy"
    folder.mkdir()
    monkeypatch.setattr("amc.gui_scripts.BUNDLED_SCRIPTS", folder)
    w = _open_window(real_root, tmp_path)
    w.table.selection_set("1")
    w.run_catalog_script()
    dialog = _toplevels(real_root)[0]
    buttons = _buttons(dialog)
    result = next(c for c in _descendants(dialog) if isinstance(c, tk.Text))
    with (
        patch("tkinter.filedialog.askdirectory", side_effect=["", str(folder), str(folder)]),
        patch("tkinter.messagebox.showinfo") as info,
    ):
        buttons["Open Folder…"].invoke()
        buttons["Open Folder…"].invoke()
        info.assert_called_once()
        script = folder / "Example.ifs"
        script.write_text("""(*
[Infos]
Title=Example
[Options]
Count=1|1|1=One|2=Two
[Parameters]
Actor=Default name|Default name|Sample
*)
begin SetField(fieldComments, GetParam('Actor') + IntToStr(GetOption('Count'))); end.""")
        buttons["Open Folder…"].invoke()
    with pytest.raises(ValueError, match="Unknown script fields: wrong"):
        w.service.set_script_locks(["wrong"])
    buttons["Lock Fields…"].invoke()
    locks = next(d for d in _toplevels(dialog) if d.title() == "Catalog script locks")
    table = _treeviews(locks)[0]
    table.focus("director")
    table.selection_set("director")
    assert table.set("director", "use") == "☐"
    _press_key(real_root, table, "<space>")
    assert table.set("director", "use") == "☑"
    with (
        patch.object(w.service, "set_script_locks", side_effect=ValueError("not saved")),
        patch("tkinter.messagebox.showerror") as error,
    ):
        _buttons(locks)["Save Locks"].invoke()
        error.assert_called_once()
    _buttons(locks)["Save Locks"].invoke()
    assert load(w.path).metadata["script_field_locks"] == ["director"]
    remember = next(
        c
        for c in _descendants(dialog)
        if isinstance(c, ttk.Checkbutton) and c.cget("text") == "Remember options"
    )
    remember.invoke()
    with (
        _answer_pickers(lambda labels: answers.pop(0)),
        patch("tkinter.simpledialog.askstring", side_effect=[None, "Example"]),
    ):
        answers = [None, "Two", "Two"]
        for _ in range(3):
            buttons["Preview"].invoke()
        assert "Example2" in result.get("1.0", "end")
    assert not load(w.path).get(1).comments
    tape = tmp_path / "recorded.json"
    tape.write_text("[]")
    with (
        patch("tkinter.filedialog.askopenfilename", side_effect=[str(script), str(tape)]),
        patch("tkinter.simpledialog.askstring", return_value="example.org"),
        patch("tkinter.messagebox.askyesno", return_value=False) as confirm,
        patch("socket.socket.connect", side_effect=AssertionError("unexpected network")) as execute,
    ):
        buttons["Open Script…"].invoke()
        buttons["Open Recording…"].invoke()
        buttons["Live HTTPS…"].invoke()
        buttons["Preview"].invoke()
        assert "Clear the recording" in result.get("1.0", "end")
        buttons["Clear"].invoke()
        buttons["Preview"].invoke()
        confirm.assert_called_once()
        execute.assert_not_called()


def test_selective_history_rollback_persists_only_selected_change(real_root, tmp_path):
    from dataclasses import replace

    from amc.review import compare_window

    w = _open_window(real_root, tmp_path)
    with patch("tkinter.messagebox.showinfo") as info:
        compare_window(w, True)
        info.assert_called_once()
    w.service.enable_identities()
    w.service.replace(1, replace(w.service.catalog.get(1), title="Revised", year=1981))
    with patch("tkinter.simpledialog.askinteger", side_effect=[None, 1]):
        compare_window(w, True)
        assert not _toplevels(real_root)
        compare_window(w, True)
    dialog = _toplevels(real_root)[0]
    tree = _treeviews(dialog)[0]
    tree.selection_set(next(i for i in tree.get_children() if tree.set(i, "Field") == "year"))
    with patch("tkinter.messagebox.askyesno", side_effect=[False, True]):
        apply = _buttons(dialog)["Apply selected fields"]
        apply.invoke()
        assert load(w.path).get(1).year == 1981
        apply.invoke()
    result = load(w.path).get(1)
    assert (result.title, result.year) == ("Revised", 1979)


def test_template_editor_cancel_and_print_collision_preserve_draft(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.edit_html_template()
    dialog = _toplevels(real_root)[0]
    editor = next(c for c in _descendants(dialog) if type(c) is tk.Text)
    buttons = _buttons(dialog)
    template = tmp_path / "print.html"
    template.write_text("Original")
    editor.insert("end", "Draft")
    with (
        patch("tkinter.messagebox.askyesno", side_effect=[False, True, True, True]),
        patch("tkinter.messagebox.showerror") as error,
        patch(
            "tkinter.filedialog.askopenfilename",
            side_effect=["", str(tmp_path / "missing.html"), str(template)],
        ),
        patch("tkinter.filedialog.asksaveasfilename", side_effect=["", str(template)]),
        patch("amc.template_editor.webbrowser.open") as browser,
    ):
        for _ in range(3):
            buttons["Open..."].invoke()
            assert editor.get("1.0", "end-1c").endswith("Draft")
        buttons["Open..."].invoke()
        assert editor.get("1.0", "end-1c") == "Original"
        buttons["Save As..."].invoke()
        buttons["Save and Preview"].invoke()
        assert error.call_count == 2
        browser.assert_not_called()
    assert template.read_text() == "Original"
    buttons["Close"].invoke()


def test_cancelled_and_failed_scans_never_publish(real_root, tmp_path):
    from threading import Event
    from time import monotonic, sleep

    from amc.review import run_scan

    w = _open_window(real_root, tmp_path)
    original = w.path.read_bytes()
    cancelled = Event()
    published = []

    def pause(cancel, progress):
        if cancel.wait(10):
            cancelled.set()
        return "late"

    def fail(cancel, progress):
        progress(5)
        raise OSError("read failed")

    run_scan(w, "Scan", pause, published.append)
    _buttons(_toplevels(real_root)[0])["Cancel"].invoke()
    assert cancelled.wait(5)
    with patch("tkinter.messagebox.showerror") as error:
        run_scan(w, "Scan", fail, published.append)
        deadline = monotonic() + 15
        while not error.called:
            assert monotonic() < deadline
            real_root.update()
            sleep(0.02)
        assert "read failed" in error.call_args.args
    assert published == [] and w.path.read_bytes() == original


def test_editor_picture_draft_and_crop_cancel_preserve_original(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.table.selection_set("1")
    original = w.path.read_bytes()
    w.edit()
    dialog = _toplevels(real_root)[0]
    buttons = _buttons(dialog)
    poster = tmp_path / "test.png"
    poster.write_bytes(_png_bytes())
    with (
        patch("tkinter.filedialog.askopenfilename", side_effect=["", str(w.path), str(poster)]),
        patch("tkinter.messagebox.showerror") as error,
        patch("amc.gui_editor.open_crop_dialog") as crop,
    ):
        buttons["Clear"].invoke()
        buttons["Crop"].invoke()
        for _ in range(3):
            buttons["Browse"].invoke()
        assert error.call_count == 2
        buttons["Crop"].invoke()
        crop.call_args.kwargs["on_apply"]((0, 0, 10, 10))
        buttons["Crop"].invoke()
        with Image.open(io.BytesIO(crop.call_args.args[1])) as image:
            assert image.size == (10, 10)
        buttons["Clear"].invoke()
    with patch("tkinter.messagebox.askyesno", return_value=True):
        buttons["Cancel"].invoke()
    assert w.path.read_bytes() == original


def test_grid_settings_validation_and_focus_help(real_root, tmp_path):
    from amc.accessibility import describe

    w = _open_window(real_root, tmp_path)
    with patch.object(real_root, "focus_get", side_effect=[w.table, _buttons(w)["Open"], w]):
        assert describe(real_root, {w.table: "Movies"}) == "Movies"
        assert describe(real_root, {}) == "Open"
        assert "Shift+Tab" in describe(real_root, {})
    w._grid_settings_dialog()
    dialog = _toplevels(real_root)[0]
    size = next(c for c in _descendants(dialog) if isinstance(c, ttk.Spinbox))
    with patch("tkinter.messagebox.showerror") as error:
        size.set("5")
        _buttons(dialog)["Apply"].invoke()
        error.assert_called_once()
        size.set("14")
        _buttons(dialog)["Apply"].invoke()
    assert w._preferences.grid_font_size == 14


def test_three_way_sync_no_changes_and_unmatched_movie(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    base = tmp_path / "base.json"
    right = tmp_path / "right.json"
    with (
        patch("tkinter.messagebox.showinfo") as info,
        patch("tkinter.messagebox.showerror") as error,
    ):
        (start,) = _start_sync(real_root, w, right, base)
        error.assert_called_once()
        start.destroy()
        w.service.enable_identities()
        for path in (base, right):
            path.write_bytes(w.path.read_bytes())
        (start,) = _start_sync(real_root, w, right, base)
        info.assert_called_once()
        assert "nothing to synchronize" in info.call_args.args[1]
        start.destroy()
        CatalogService(right).add(Movie(title="Other"))
        (dialog,) = _start_sync(real_root, w, right, base)
        tree = _treeviews(dialog)[0]
        tree.selection_set(tree.get_children())
        # A new movie has no value to choose from, and nothing happens without a choice.
        _buttons(dialog)["Use Other Copy"].invoke()
        assert "does not fit" in info.call_args.args[1]
        assert _buttons(dialog)["Synchronize..."].instate(["disabled"])
        _buttons(dialog)["Close"].invoke()
        assert len(load(w.path)) == 1 and len(load(right)) == 2


def test_catalog_views_survive_switch_and_restart(real_root, tmp_path):
    from dataclasses import replace

    from amc.preferences import load_preferences

    window = _open_window(real_root, tmp_path)
    first, second = window.path, tmp_path / "Second.json"
    window.service.add_many([Movie(title=f"Alien {i}") for i in range(80)])
    window.refresh()
    save(Catalog([Movie(number=1, title="Other")]), second)
    window._preferences = replace(window._preferences, remember_views=True)
    window._load_filter("Alien", "Title", "All", False, False, '[Title] <-- "Alien"', "None", None)
    window.details_tabs.select(1)
    window.catalog_panes.sashpos(0, 170)
    real_root.update()
    window.table.selection_set("41", "42")
    window.table.focus("42")
    window.table.yview_moveto(0.45)
    real_root.update()
    scroll = window.table.yview()[0]
    divider = window.catalog_panes.sashpos(0) / window.catalog_panes.winfo_height()
    window._open_catalog_path(str(second))
    real_root.update()
    assert window.search_text.get() == "" and not window.table.selection()
    assert window.table.get_children() == ("1",)
    window.layout.set("Table")
    window.apply_layout()
    window.search_text.set("Other")
    window._open_catalog_path(str(first))
    real_root.update()
    assert window.table.selection() == ("41", "42")
    assert window.table.focus() == "42"
    assert window.details_tabs.index("current") == 1
    assert window._advanced_search == '[Title] <-- "Alien"'
    assert window.search_text.get() == "Alien"
    assert window.catalog_panes.sashpos(0) / window.catalog_panes.winfo_height() == pytest.approx(
        divider, abs=0.02
    )
    assert window.table.yview()[0] == pytest.approx(scroll, abs=0.02)
    prefs = window.preferences_path
    assert len(load_preferences(prefs).catalog_views) == 2
    window.destroy()
    reopened = CatalogWindow(real_root, second, preferences_path=prefs)
    real_root.update()
    assert reopened.layout.get() == "Table"
    assert reopened.search_text.get() == "Other"
    reopened._reset_catalog_layout()
    assert reopened.layout.get() == "Details"
    assert reopened.search_text.get() == "Other"
    reopened._forget_recent(str(first.resolve()))
    assert [v.path for v in load_preferences(prefs).catalog_views] == [str(second.resolve())]
    reopened._clear_recent_catalogs()
    assert not load_preferences(prefs).catalog_views


def test_catalog_view_bad_filter_and_removed_selection(real_root, tmp_path):
    from dataclasses import replace

    from amc.preferences import CatalogView

    w = _open_window(real_root, tmp_path)
    for record in ("{", '["","Alien","All fields","All",false,false,"(","None",null]'):
        v = CatalogView(str(w.path.resolve()), "Thumbnails", record, (999,), 999, 0, 9, 0, 9)
        w._preferences = replace(w._preferences, remember_views=True, catalog_views=(v,))
        assert w._restore_view()
        assert not w.table.selection() and w.table.get_children() == ("1",)
        assert w._thumbnail_page == 0
    w._remember_view()
    assert len(w._preferences.catalog_views) == 1
    with patch("tkinter.messagebox.askyesno", return_value=True):
        w._clear_history()
    assert not w._preferences.catalog_views


@pytest.mark.parametrize("language", ["en", "es", "fr"])
def test_migration_large_text_keeps_footer_visible(real_root, tmp_path, language):
    from dataclasses import replace

    from amc.getting_started import assistant

    real_root.tk.call("tk", "scaling", 2 * 96 / 72)
    w = _open_window(real_root, tmp_path)
    w._preferences = replace(w._preferences, language=language)
    with patch("amc.getting_started.common_folders", return_value=()):
        assistant(w)
    dialog = _toplevels(real_root)[0]
    real_root.update()
    assert dialog.winfo_width() <= real_root.winfo_screenwidth() - 64
    assert dialog.winfo_height() <= real_root.winfo_screenheight() - 96
    actions = [x for x in _descendants(dialog) if isinstance(x, ttk.Button)]
    assert len(actions) == 5
    for b in actions:
        assert b.winfo_ismapped() and b.winfo_width() >= b.winfo_reqwidth()
        assert b.winfo_rootx() + b.winfo_width() <= dialog.winfo_rootx() + dialog.winfo_width()
        assert b.winfo_rooty() + b.winfo_height() <= dialog.winfo_rooty() + dialog.winfo_height()
    dialog.focus_force()
    real_root.update()
    dialog.event_generate("<Escape>")
    real_root.update()
    assert not dialog.winfo_exists()


def test_double_scale_return_opens_selected_movie(real_root, tmp_path):
    real_root.tk.call("tk", "scaling", 2 * 96 / 72)
    w = _open_window(real_root, tmp_path)
    w.search_entry.focus_force()
    w.search_text.set("Alien")
    real_root.update()
    w.search_entry.event_generate("<Return>")
    real_root.update()
    assert w.table.winfo_ismapped()
    assert w.table.bbox("1")
    assert real_root.focus_get() is w.table
    w.table.event_generate("<Return>")
    real_root.update()
    title = real_root.focus_get()
    assert isinstance(title, ttk.Entry) and title.get() == "Alien"


@pytest.mark.parametrize("remember", [False, True])
@pytest.mark.parametrize("identified", [False, True])
def test_reopen_after_renumber_never_selects_reused_number(tmp_path, remember, identified):
    from amc.preferences import GuiPreferences, save_preferences

    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(str(exc))
    path = tmp_path / "movies.json"
    pref = tmp_path / "prefs.json"
    service = CatalogService(path)
    service.add_many([Movie(title="Moon"), Movie(title="Alien")])
    if identified:
        service.enable_identities()
    save_preferences(GuiPreferences(remember_views=remember), pref)
    w = CatalogWindow(root, path, preferences_path=pref)
    root.update()
    w.table.selection_set("2")
    w.table.focus("2")
    w._on_close()
    service.renumber(2)
    root = tk.Tk()
    try:
        w = CatalogWindow(root, path, preferences_path=pref)
        root.update()
        assert w.table.selection() == (("3",) if identified else ())
        if identified:
            assert w.selected().title == "Alien" and w.table.focus() == "3"
        else:
            assert not w.table.focus()
    finally:
        root.destroy()


def test_selection_identity_reload_move_replace_and_partial_batch(real_root, tmp_path):
    from dataclasses import replace

    w = _open_window(real_root, tmp_path)
    w._preferences = replace(w._preferences, remember_views=True)
    w.service.add(Movie(title="Moon"))
    w.service.enable_identities()
    w.refresh()
    first = w.path
    second = tmp_path / "other.json"
    save(Catalog([Movie(number=1, title="Other")]), second)
    w.table.selection_set("1", "2")
    w.table.focus("2")
    external = CatalogService(first)
    external.renumber(3)
    w.reload_catalog()
    real_root.update()
    assert w.table.selection() == ("3", "4") and w.table.focus() == "4"
    w.renumber()
    [dialog] = [item for item in _toplevels(real_root) if item.title() == "Renumber movies"]
    _buttons(dialog)["Renumber"].invoke()
    real_root.update()
    assert w.table.selection() == ("1", "2") and w.table.focus() == "2"
    w._open_catalog_path(str(second))
    CatalogService(first).remove(1)
    w._open_catalog_path(str(first))
    assert not w.table.selection() and not w.table.focus()
    w.table.selection_set("2")
    w.search_text.set("Moon")
    w._open_catalog_path(str(second))
    moved = first.with_name("Moved.json")
    first.rename(moved)
    # The earlier versions beside the moved file are offered together with the reason.
    with patch("tkinter.messagebox.askyesno", return_value=False) as error:
        w._open_catalog_path(str(first))
        error.assert_called_once()
        assert "Could not open catalog" in error.call_args.args[0]
    assert w.path == second
    w._open_catalog_path(str(moved))
    assert not w.table.selection() and not w.search_text.get()
    replacement = CatalogService(first)
    replacement.add_many([Movie(title="Different"), Movie(title="Moon")])
    replacement.enable_identities()
    w._open_catalog_path(str(first))
    assert not w.table.selection() and not w.table.focus()


@pytest.mark.parametrize("language", ["en", "es", "fr"])
def test_large_dialog_commands_are_reachable(real_root, tmp_path, language):
    from amc.accessibility import legacy_reference
    from amc.preferences import GuiPreferences, save_preferences

    real_root.tk.call("tk", "scaling", 2 * 96 / 72)
    pref = tmp_path / "prefs.json"
    save_preferences(GuiPreferences(language=language), pref)
    w = CatalogWindow(real_root, tmp_path / "movies.json", preferences_path=pref)
    w.service.add(Movie(title="Movie"))
    w.refresh()
    w.table.selection_set("1")
    real_root.update()
    for open_dialog in (
        w.show_loan_history,
        w.run_catalog_script,
        lambda: legacy_reference(w),
        w.edit_selection,
    ):
        open_dialog()
        real_root.update()
        dialog = _toplevels(real_root)[0]
        dialog.geometry(f"{min(960, dialog.winfo_width())}x{min(680, dialog.winfo_height())}")
        real_root.update()
        buttons = _buttons(dialog)
        assert buttons
        for button in buttons.values():
            assert button.winfo_ismapped(), button.cget("text")
            assert button.winfo_width() >= button.winfo_reqwidth() - 2
            assert (
                button.winfo_rootx() + button.winfo_width()
                <= dialog.winfo_rootx() + dialog.winfo_width()
            )
            assert (
                button.winfo_rooty() + button.winfo_height()
                <= dialog.winfo_rooty() + dialog.winfo_height()
            )
        if canvas := next((x for x in dialog.winfo_children() if isinstance(x, tk.Canvas)), None):
            from time import monotonic

            dialog.geometry("960x360")
            # Finish geometry changes before moving focus. A late Map/FocusIn
            # can otherwise return it to the dialog's default button on X11.
            deadline = monotonic() + 2
            while dialog.winfo_height() > 360:
                real_root.update()
                assert monotonic() < deadline
            dialog.focus_force()
            real_root.update()
            while dialog.focus_get() is not dialog:
                assert monotonic() < deadline, dialog.focus_get()
                dialog.focus_force()
                real_root.update()
            assert canvas.yview()[1] < 1
            dialog.event_generate("<Next>")
            real_root.update()
            assert canvas.yview()[0] > 0
        dialog.destroy()


@pytest.mark.parametrize(
    ("language", "title", "year", "save_label", "invalid", "saved"),
    [
        ("es", "Título", "Año", "Guardar", "El campo Año", "Película guardada."),
        ("fr", "Titre", "Année", "Enregistrer", "Le champ Année", "Film enregistré."),
    ],
)
def test_movie_save_feedback_and_validation_are_localized(
    real_root, tmp_path, language, title, year, save_label, invalid, saved
):
    from dataclasses import replace

    window = _open_window(real_root, tmp_path)
    window._preferences = replace(window._preferences, language=language)
    window._dialog(window.service.catalog.get(1), is_new=False)
    dialog = _toplevels(real_root)[0]
    _labeled_entry(dialog, title).insert(0, "New ")
    entry = _labeled_entry(dialog, year)
    entry.delete(0, "end")
    entry.insert(0, "bad year")
    _buttons(dialog)[save_label].invoke()
    assert any(
        str(label.cget("text")).startswith(invalid)
        for label in _descendants(dialog)
        if isinstance(label, ttk.Label)
    )
    assert _labeled_entry(dialog, title).get() == "New Alien"
    entry.delete(0, "end")
    entry.insert(0, "1980")
    _buttons(dialog)[save_label].invoke()
    assert saved in window.status.cget("text")
    assert load(window.path).get(1).title == "New Alien"
    window.undo()
    assert load(window.path).get(1).title == "Alien"

    backup = tmp_path / "verified-backup.json"
    with (
        patch("amc.gui.filedialog.asksaveasfilename", return_value=str(backup)),
        patch("amc.gui.messagebox.showinfo") as info,
    ):
        window.backup_catalog()
    assert str(backup) in info.call_args.args[1] and str(backup) in window.status.cget("text")
    assert backup.read_bytes() == window.path.read_bytes()


@pytest.mark.parametrize(
    ("script_name", "recording_name", "field", "expected"),
    [
        ("ClearField.ifs", None, "director", ""),
        ("Cinéstore.ifs", "Cinéstore.ifs.json", "director", "Sample Director"),
        ("discshop.se.ifs", "discshop.se.ifs.json", "translated_title", "Exempelfilm"),
    ],
)
def test_desktop_manager_previews_and_applies_original_bundled_script(
    real_root, tmp_path, monkeypatch, script_name, recording_name, field, expected
):
    repository = Path(__file__).resolve().parents[2]
    scripts = tmp_path / "bundled"
    scripts.mkdir()
    with ZipFile(repository / "tools/packaging/extras/amc-4.2.3.3-scripts.zip") as archive:
        (scripts / script_name).write_bytes(archive.read(script_name))
    monkeypatch.setattr("amc.gui_scripts.BUNDLED_SCRIPTS", scripts)
    path = tmp_path / "catalog.amc"
    CatalogService(path).add(Movie(original_title="Example", director="Original Director"))
    window = CatalogWindow(real_root, path, preferences_path=tmp_path / "prefs.json")
    window.table.selection_set("1")
    window.run_catalog_script()
    manager = next(
        dialog for dialog in _toplevels(real_root) if dialog.title() == "AMC Script Manager"
    )
    buttons = _buttons(manager)
    assert _comboboxes(manager)[0].get() == f"{script_name} — Bundled"

    if recording_name:
        recording = repository / "tests/fixtures/script-replays" / recording_name
        with patch("tkinter.filedialog.askopenfilename", return_value=str(recording)):
            buttons["Open Recording…"].invoke()

    def choose(labels):
        return next((label for label in labels if "/Director" in label), "")

    with (
        _answer_pickers(choose),
        patch("tkinter.simpledialog.askstring", side_effect=lambda *a, **k: k.get("initialvalue")),
    ):
        before = path.read_bytes()
        buttons["Preview"].invoke()
    assert path.read_bytes() == before and not buttons["Apply"].instate(("disabled",))
    with (
        patch.object(window.service, "_write", side_effect=OSError("test injected save failure")),
        patch("tkinter.messagebox.showerror") as show_error,
    ):
        buttons["Apply"].invoke()
    show_error.assert_called_once()
    assert path.read_bytes() == before and not buttons["Apply"].instate(("disabled",))
    buttons["Apply"].invoke()
    assert getattr(load(path).get(1), field) == expected
    window.service.undo()
    assert load(path).get(1).director == "Original Director"
    assert load(path).get(1).original_title == "Example"
    assert load(path).get(1).translated_title == ""


def test_desktop_script_batch_uses_approved_files_and_renumbers(real_root, tmp_path, monkeypatch):
    scripts = tmp_path / "bundled"
    scripts.mkdir()
    (scripts / "batch.ifs").write_text(
        "var seen: integer; log: TStringList; begin "
        "if seen = 0 then begin log := TStringList.Create; log.LoadFromFile('list.txt'); end; "
        "seen := seen + 1; ShowMessage('Movie ' + IntToStr(seen)); "
        "SetField(fieldNumber, IntToStr(seen + 4)); "
        "log.Add(GetField(fieldOriginalTitle)); log.SaveToFile('out.txt'); end.",
        encoding="utf-8",
    )
    monkeypatch.setattr("amc.gui_scripts.BUNDLED_SCRIPTS", scripts)
    source = tmp_path / "list.txt"
    source.write_bytes(b"start\r\n")
    path = tmp_path / "catalog.amc"
    service = CatalogService(path)
    service.add(Movie(original_title="One"))
    service.add(Movie(original_title="Two"))
    window = CatalogWindow(real_root, path, preferences_path=tmp_path / "prefs.json")
    window.table.selection_set("1", "2")
    window.run_catalog_script()
    manager = next(d for d in _toplevels(real_root) if d.title() == "AMC Script Manager")
    buttons = _buttons(manager)

    buttons["Script Files…"].invoke()
    dialog = next(d for d in _toplevels(manager) if d.title() == "Script Files")
    controls = _buttons(dialog)
    with (
        patch("tkinter.filedialog.askopenfilename", return_value=str(source)),
        patch("tkinter.simpledialog.askstring", return_value="list.txt"),
    ):
        controls["Add File…"].invoke()

    def texts(widget):
        found = [widget] if widget.winfo_class() == "Text" else []
        return found + [text for child in widget.winfo_children() for text in texts(child)]

    texts(dialog)[0].insert("1.0", "out.txt")
    controls["Use These Files"].invoke()

    before = path.read_bytes()
    shown = []

    def answer(button):
        def press(message):
            shown.append(texts(message)[0].get("1.0", "end-1c"))
            _buttons(message)[button].invoke()

        return patch.object(tk.Toplevel, "wait_window", press)

    with answer("Stop the Run"):
        buttons["Preview"].invoke()
    assert shown == ["Movie 1"]
    assert buttons["Apply"].instate(("disabled",))
    shown.clear()
    with answer("OK"):
        buttons["Preview"].invoke()
    assert shown == ["Movie 1", "Movie 2"] and path.read_bytes() == before

    archive = tmp_path / "files.zip"
    with patch("tkinter.filedialog.asksaveasfilename", return_value=str(archive)):
        buttons["Save Files…"].invoke()
    assert ZipFile(archive).read("out.txt") == b"start\r\nOne\r\nTwo\r\n"
    with patch("tkinter.messagebox.showinfo"):
        buttons["Apply"].invoke()
    assert [(m.number, m.original_title) for m in load(path)] == [(5, "One"), (6, "Two")]
    assert window.table.selection() == ("5", "6")


def _extras_window(real_root: tk.Tk, tmp_path: Path, xml: bool = False) -> CatalogWindow:
    from amc.supplementary import paste_extras

    records = [
        {"title": "Beta", "url": "https://example.test/clip"},
        {"title": "Alpha", "category": "Clip", "checked": True},
        {"title": "Gamma", "url": "file://elsewhere"},
    ]
    movies = [Movie(1, title="One"), Movie(2, title="Two")]
    movies[0] = paste_extras(movies[0], records, xml=xml)
    path = tmp_path / "movies.json"
    save(Catalog(movies, metadata={"amc_xml": {}} if xml else {}), path)
    window = CatalogWindow(real_root, path, preferences_path=tmp_path / "prefs.json")
    window.layout.set("Details")
    window.apply_layout()
    window.table.selection_set("1")
    real_root.update()
    return window


def _saved_extras(window: CatalogWindow, number: int = 1) -> list[str]:
    from amc.supplementary import supplementary_rows

    return [row.title for row in supplementary_rows(load(window.path).get(number))]


@pytest.mark.parametrize("xml", [False, True])
def test_extras_list_edits_sorts_copies_and_removes_a_selection(real_root, tmp_path, xml):
    from amc.supplementary import supplementary_rows

    window = _extras_window(real_root, tmp_path, xml)
    window.extra_list.selection_set("0", "2")
    real_root.update()
    assert "Beta" in window.extra_details.get("1.0", "end")
    assert "Alpha" not in window.extra_details.get("1.0", "end")

    window.edit_extra()
    dialog = next(item for item in _toplevels(real_root) if item.title() == "Edit 2 Extras")
    boxes = {w.cget("text"): w for w in _descendants(dialog) if isinstance(w, ttk.Checkbutton)}
    boxes["Category"].invoke()
    category = next(
        w
        for w in _descendants(dialog)
        if isinstance(w, ttk.Entry) and w.grid_info()["row"] == boxes["Category"].grid_info()["row"]
    )
    category.insert(0, "Trailer")
    _buttons(dialog)["Save"].invoke()
    real_root.update()
    rows = supplementary_rows(load(window.path).get(1))
    assert [(r.title, r.category) for r in rows] == [
        ("Beta", "Trailer"),
        ("Alpha", "Clip"),
        ("Gamma", "Trailer"),
    ]
    assert window.selected_extras() == [0, 2]

    window.toggle_extras()
    assert all(row.checked for row in supplementary_rows(load(window.path).get(1)))
    window.sort_extras("title")
    assert _saved_extras(window) == ["Alpha", "Beta", "Gamma"]
    assert _chosen_extra(window) == "2. Beta, 3. Gamma"
    window.move_extra(-1)
    assert _saved_extras(window) == ["Beta", "Gamma", "Alpha"]
    assert window.move_extra_up.instate(["disabled"])

    window.copy_extra()
    window.table.selection_set("2")
    real_root.update()
    window.paste_extra()
    assert _saved_extras(window, 2) == ["Beta", "Gamma"]
    assert window.selected_extras() == [0, 1]
    with patch("amc.gui.messagebox.askyesno", return_value=True) as ask:
        window.remove_extra()
    assert "2 Extras" in ask.call_args.args[1]
    assert _saved_extras(window, 2) == []
    window.undo()
    assert _saved_extras(window, 2) == ["Beta", "Gamma"]


def test_extras_import_files_and_open_links_and_pictures(real_root, tmp_path):
    window = _extras_window(real_root, tmp_path)
    image, notes = tmp_path / "scan.png", tmp_path / "notes.txt"
    image.write_bytes(_png_bytes())
    notes.write_text("notes")
    with patch("amc.gui.filedialog.askopenfilenames", return_value=(str(image), str(notes))):
        window.import_extra_files()
    assert _saved_extras(window)[3:] == ["scan", "notes"]
    assert window.selected_extras() == [3, 4]

    def choose(index: int) -> dict[str, str]:
        window.extra_list.selection_set(str(index))
        real_root.update()
        window.extra_menu.tk.call(*window.extra_menu.tk.splitlist(window.extra_menu["postcommand"]))
        return {
            str(menu.entrycget(entry, "label")): str(menu.entrycget(entry, "state"))
            for menu, entry, _needs in window._extra_menu_needs
        }

    states = choose(0)
    assert states["Open Link"] == "normal" and states["View Picture..."] == "disabled"
    with patch("amc.gui_extras.webbrowser.open", return_value=True) as opened:
        window.open_extra_link()
    opened.assert_called_once_with("https://example.test/clip")
    window.copy_extra_link()
    assert window.clipboard_get() == "https://example.test/clip"

    choose(2)
    with patch("amc.gui.messagebox.showerror") as error, patch("subprocess.Popen") as run:
        window.open_extra_link()
    error.assert_called_once()
    choose(4)
    with (
        patch("amc.gui.messagebox.askyesno", return_value=False),
        patch("subprocess.Popen") as run,
    ):
        window.open_extra_link()
    run.assert_not_called()

    assert choose(3)["View Picture..."] == "normal"
    window.view_extra_picture()
    real_root.update()
    viewer = next(item for item in _toplevels(real_root) if item.title() == "scan")
    viewer.destroy()
    copy = tmp_path / "copy.jpg"
    with patch("amc.gui.filedialog.asksaveasfilename", return_value=str(copy)):
        window.save_extra_picture()
    with Image.open(copy) as saved:
        assert saved.format == "JPEG" and saved.size == (40, 30)
    window.copy_extra_picture()
    assert choose(0)["Paste Picture"] == "normal"
    window.paste_extra_picture()
    record = load(window.path).get(1).extras["native_supplementary_records"][0]
    assert record["picture_base64"] and record["picture_path"] == ".png"


def test_extra_editor_moves_between_records_and_protects_drafts(real_root, tmp_path):
    window = _extras_window(real_root, tmp_path)
    window.edit_extra()

    def editor() -> tk.Toplevel:
        real_root.update()
        return next(
            item for item in _toplevels(real_root) if item.title() == "Edit supplementary record"
        )

    dialog = editor()
    assert _buttons(dialog)["Previous"].instate(["disabled"])
    _labeled_entry(dialog, "Title").insert(0, "New ")
    with patch("amc.gui.messagebox.askyesnocancel", return_value=None):
        _buttons(dialog)["Next"].invoke()
    assert dialog.winfo_exists()
    with patch("amc.gui.messagebox.askyesnocancel", return_value=True):
        _buttons(dialog)["Next"].invoke()
    assert _saved_extras(window)[0] == "New Beta"
    dialog = editor()
    title = _labeled_entry(dialog, "Title")
    assert title.get() == "Alpha"
    title.insert(0, "Draft ")
    with patch("amc.gui.messagebox.askyesno", return_value=False):
        _buttons(dialog)["Cancel"].invoke()
    assert dialog.winfo_exists()
    with patch("amc.gui.messagebox.askyesno", return_value=True):
        _buttons(dialog)["Cancel"].invoke()
    assert not dialog.winfo_exists()
    assert _saved_extras(window)[1] == "Alpha"


def test_movie_form_suggests_values_and_ignores_the_wheel(real_root, tmp_path):
    path = tmp_path / "movies.json"
    save(Catalog([Movie(1, title="One", country="Spain"), Movie(2, title="Two")]), path)
    window = CatalogWindow(real_root, path, preferences_path=tmp_path / "prefs.json")
    window.table.selection_set("2")
    real_root.update()
    window.edit()
    real_root.update()
    dialog = next(item for item in _toplevels(real_root) if item.title() == "Edit movie")
    country = _labeled_entry(dialog, "Country")
    assert isinstance(country, ttk.Combobox)
    country.tk.call(*country.tk.splitlist(country["postcommand"]))
    assert country["values"] == ("Spain",)
    country.event_generate("<Button-5>")
    real_root.update()
    assert country.get() == ""
    country.insert(0, "New Zealand")
    _buttons(dialog)["Save"].invoke()
    assert load(path).get(2).country == "New Zealand"


def test_change_number_moves_swaps_and_undoes(real_root, tmp_path):
    path = tmp_path / "movies.json"
    save(Catalog([Movie(1, title="One"), Movie(2, title="Two")]), path)
    window = CatalogWindow(real_root, path, preferences_path=tmp_path / "prefs.json")
    window.table.selection_set("1")
    real_root.update()

    def numbers() -> dict[str, int]:
        return {movie.title: movie.number for movie in load(path)}

    with patch("amc.gui_commands.ask_number", return_value=None):
        window.change_number()
    assert numbers() == {"One": 1, "Two": 2}
    with patch("amc.gui_commands.ask_number", return_value=(2, False)):
        window.change_number()
    assert numbers() == {"One": 2, "Two": 1}
    assert window.selected().title == "One"
    with patch("amc.gui_commands.ask_number", return_value=(9, False)):
        window.change_number()
    assert numbers() == {"One": 9, "Two": 1}
    window.undo()
    assert numbers() == {"One": 2, "Two": 1}


def test_default_values_prefill_the_add_forms(real_root, tmp_path):
    window = _extras_window(real_root, tmp_path)
    window.edit_new_record_defaults()
    real_root.update()
    dialog = next(item for item in _toplevels(real_root) if item.title() == "Default Values")
    pages = next(w for w in _descendants(dialog) if isinstance(w, ttk.Notebook))
    assert [pages.tab(tab, "text") for tab in pages.tabs()] == [
        "New movies",
        "More movie fields",
        "New Extras",
    ]
    groups = [dialog.nametowidget(pages.tabs()[index]) for index in (0, 2)]
    _labeled_entry(groups[0], "Country").insert(0, "Spain")
    count = _labeled_entry(groups[0], "Media Count")
    count.insert(0, "many")
    _labeled_entry(groups[1], "Tag").insert(0, "clip")
    with patch("amc.gui.messagebox.showerror") as error:
        _buttons(dialog)["Save"].invoke()
    error.assert_called_once()
    assert dialog.winfo_exists()
    count.delete(0, "end")
    _buttons(dialog)["Save"].invoke()
    assert not dialog.winfo_exists()

    window.add()
    real_root.update()
    form = next(item for item in _toplevels(real_root) if item.title() == "Add movie")
    assert _labeled_entry(form, "Country").get() == "Spain"
    _buttons(form)["Cancel"].invoke()
    window.add_extra()
    real_root.update()
    form = next(
        item for item in _toplevels(real_root) if item.title() == "Add supplementary record"
    )
    assert _labeled_entry(form, "Tag").get() == "clip"
    _buttons(form)["Save"].invoke()
    assert load(window.path).get(1).extras["native_supplementary_records"][-1]["tag"] == "clip"


def test_csv_export_uses_the_chosen_columns(real_root, tmp_path):
    path, target = tmp_path / "movies.json", tmp_path / "out.csv"
    save(Catalog([Movie(1, title="One")]), path)
    window = CatalogWindow(real_root, path, preferences_path=tmp_path / "prefs.json")
    window._export_with_scope(str(target), "csv", destination_exists=False)
    real_root.update()
    dialog = next(item for item in _toplevels(real_root) if item.title() == "Export options")

    def choose() -> None:
        columns = next(item for item in _toplevels(real_root) if item.title() == "CSV Columns")
        table = next(w for w in _descendants(columns) if isinstance(w, ttk.Treeview))
        buttons = _buttons(columns)
        buttons["Check none"].invoke()
        with patch("amc.gui.messagebox.showerror") as error:
            buttons["Apply"].invoke()
        error.assert_called_once()
        for name in ("number", "title"):
            table.focus(name)
            buttons["Check"].invoke()
        buttons["Move up"].invoke()
        buttons["Apply"].invoke()

    dialog.after(50, choose)
    _buttons(dialog)["Columns..."].invoke()
    with patch("amc.gui.messagebox.showinfo"):
        _buttons(dialog)["Export..."].invoke()
    assert target.read_text(encoding="utf-8-sig").splitlines() == ["title,number", "One,1"]


def test_import_review_chooses_rows_matching_fields_and_columns(real_root, tmp_path):
    path, source = tmp_path / "movies.json", tmp_path / "films.csv"
    save(Catalog([Movie(1, title="One", year=2000), Movie(2, title="Two", year=2001)]), path)
    source.write_text(
        "Number,Name,Year,Director,Country\n7,Two,2001,Someone,Spain\n8,New,2002,,\n9,Extra,,,\n"
    )
    window = CatalogWindow(real_root, path, preferences_path=tmp_path / "prefs.json")
    real_root.after(
        50,
        lambda: _buttons(
            next(item for item in _toplevels(real_root) if item.title() == "CSV import")
        )["Continue"].invoke(),
    )
    with patch("amc.gui.filedialog.askopenfilename", return_value=str(source)):
        window.import_catalog()
    real_root.update()
    dialog = next(item for item in _toplevels(real_root) if item.title() == "Review catalog import")

    def choose() -> None:
        columns = next(item for item in _toplevels(real_root) if item.title() == "CSV Columns")
        boxes = [w for w in _descendants(columns) if isinstance(w, ttk.Combobox)]
        boxes[1].set("Title")
        _buttons(columns)["Apply"].invoke()

    dialog.after(50, choose)
    _buttons(dialog)["Columns..."].invoke()
    table = next(w for w in _descendants(dialog) if isinstance(w, ttk.Treeview))
    assert table.set("0", "title") == "Two" and table.set("0", "match") == ""

    policy, match = [w for w in _descendants(dialog) if isinstance(w, ttk.Combobox)][:2]
    match.set("Title and year")
    assert str(table.set("0", "match")) == "2"

    def shown() -> str:
        return " ".join(
            str(w.cget("text")) for w in _descendants(dialog) if isinstance(w, ttk.Label)
        )

    policy.set("Update existing movies only")
    assert "Add 0  ·  Update 1  ·  Skip 2" in shown()
    policy.set("Update existing and add new")
    table.selection_set("2")
    table.focus_force()
    table.event_generate("<space>")
    real_root.update()
    assert "Add 1  ·  Update 1  ·  Skip 0" in shown()
    fields = next(w for w in _descendants(dialog) if isinstance(w, tk.Listbox))
    fields.selection_clear(0, "end")
    fields.event_generate("<<ListboxSelect>>")
    real_root.update()
    assert _buttons(dialog)["Import"].instate(["disabled"])
    fields.selection_set([fields.get(i) for i in range(fields.size())].index("Director"))
    fields.event_generate("<<ListboxSelect>>")
    real_root.update()
    with patch("amc.gui.messagebox.showinfo"):
        _buttons(dialog)["Import"].invoke()
    saved = load(path)
    assert [m.title for m in saved] == ["One", "Two", "New"]
    assert (saved.get(2).director, saved.get(2).country) == ("Someone", "")
    window.undo()
    assert len(load(path)) == 2 and load(path).get(2).director == ""


def test_sql_export_uses_the_chosen_tables_and_columns(real_root, tmp_path):
    path, target = tmp_path / "movies.json", tmp_path / "out.sql"
    save(Catalog([Movie(1, title="One", year=2000)]), path)
    window = CatalogWindow(real_root, path, preferences_path=tmp_path / "prefs.json")
    window._export_with_scope(str(target), "sql", destination_exists=False)
    dialog = next(item for item in _toplevels(real_root) if item.title() == "Export options")
    assert "Preview Export" not in _buttons(dialog)

    def choose() -> None:
        columns = next(item for item in _toplevels(real_root) if item.title() == "SQL Columns")
        _buttons(columns)["Check none"].invoke()
        table = next(w for w in _descendants(columns) if isinstance(w, ttk.Treeview))
        table.focus("title")
        _buttons(columns)["Check"].invoke()
        _buttons(columns)["Apply"].invoke()

    dialog.after(50, choose)
    _buttons(dialog)["Columns..."].invoke()
    entry = next(w for w in _descendants(dialog) if type(w) is ttk.Entry)
    boxes = {str(w.cget("text")): w for w in _descendants(dialog) if isinstance(w, ttk.Checkbutton)}
    entry.delete(0, "end")
    entry.insert(0, "my films")
    with patch("amc.gui.messagebox.showerror") as failed:
        _buttons(dialog)["Export..."].invoke()
    assert failed.called and not target.exists()
    entry.delete(0, "end")
    entry.insert(0, "films")
    boxes["Update existing rows"].invoke()
    boxes["Include Extras"].invoke()
    with patch("amc.gui.messagebox.showinfo"):
        _buttons(dialog)["Export..."].invoke()
    assert target.read_text() == "UPDATE films SET FORMATTEDTITLE = 'One' WHERE NUM = 1;\n"


def test_picture_manager_previews_stops_and_applies(real_root, tmp_path):
    path = tmp_path / "movies.json"
    Image.new("RGB", (40, 60), "red").save(tmp_path / "poster.png")
    movies = [Movie(1, title="One", picture="poster.png"), Movie(2, title="Two", picture="no.png")]
    save(Catalog(movies), path)
    window = CatalogWindow(real_root, path, preferences_path=tmp_path / "prefs.json")
    window.manage_pictures()
    dialog = next(item for item in _toplevels(real_root) if item.title() == "Manage Pictures")

    def shown() -> str:
        return " ".join(
            str(w.cget("text")) for w in _descendants(dialog) if isinstance(w, ttk.Label)
        )

    boxes = [w for w in _descendants(dialog) if isinstance(w, ttk.Combobox)]
    width = next(w for w in _descendants(dialog) if type(w) is ttk.Entry)
    assert width.instate(["disabled"])
    _buttons(dialog)["Preview"].invoke()
    assert "To change: 1" in shown() and "#2 Two: The picture file was not found." in shown()
    with patch("amc.gui.messagebox.askyesno", return_value=False):
        _buttons(dialog)["Apply"].invoke()
    assert load(path).get(1).picture == "poster.png"

    def press_cancel(*_args, **_options) -> bool:
        dialog.after_idle(_buttons(dialog)["Cancel"].invoke)
        return True

    with patch("amc.gui.messagebox.askyesno", side_effect=press_cancel):
        _buttons(dialog)["Apply"].invoke()
    assert "Nothing was changed" in shown() and load(path).get(1).picture == "poster.png"
    boxes[0].set("Resize or convert pictures")
    boxes[0].event_generate("<<ComboboxSelected>>")
    real_root.update()
    width.insert(0, "wide")
    with patch("amc.gui.messagebox.showerror") as failed:
        _buttons(dialog)["Apply"].invoke()
    assert failed.called
    width.delete(0, "end")
    width.insert(0, "20")
    with patch("amc.gui.messagebox.askyesno", return_value=True):
        _buttons(dialog)["Apply"].invoke()
    assert "Changed: 1" in shown() and load(path).get(1).picture == "poster.jpg"
    _buttons(dialog)["Close"].invoke()
    window.table.selection_set("1")
    window.view_picture()
    viewer = next(item for item in _toplevels(real_root) if item.title() == "One")
    assert any(
        "20 × 30  ·  JPEG" in str(w.cget("text"))
        for w in _descendants(viewer)
        if isinstance(w, ttk.Label)
    )


def test_export_copies_pictures_beside_the_export(real_root, tmp_path):
    home, target = tmp_path / "home", tmp_path / "out" / "films.xml"
    home.mkdir()
    Image.new("RGB", (4, 6), "red").save(home / "poster.png")
    movies = [Movie(1, title="One", picture="poster.png"), Movie(2, title="Two", picture="no.png")]
    save(Catalog(movies), home / "movies.json")
    window = CatalogWindow(real_root, home / "movies.json", preferences_path=tmp_path / "p.json")
    window._export_with_scope(str(target), "xml", destination_exists=False)
    dialog = next(item for item in _toplevels(real_root) if item.title() == "Export options")
    boxes = [w for w in _descendants(dialog) if isinstance(w, ttk.Combobox)]
    action = next(box for box in boxes if box.get() == "Keep pictures as they are")
    assert "Store pictures in the catalog" not in action.cget("values")
    action.set("Copy pictures to the pictures folder")
    action.event_generate("<<ComboboxSelected>>")
    real_root.update()
    with patch("amc.gui.messagebox.showinfo") as shown:
        _buttons(dialog)["Preview Export"].invoke()
        assert "Pictures: To change: 1" in shown.call_args.args[1]
        _buttons(dialog)["Export..."].invoke()
    assert "#2 Two: The picture file was not found." in shown.call_args.args[1]
    assert (target.parent / "films_pics" / "poster.png").is_file()
    assert load(target).get(1).picture == "films_pics/poster.png"


def test_new_pictures_can_be_copied_and_the_choice_is_remembered(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    other = tmp_path / "other"
    other.mkdir()
    (other / "cover.png").write_bytes(_png_bytes())
    w.table.selection_set("1")

    def answer(*buttons: str, choose: str = "") -> None:
        dialog = next(item for item in _toplevels(real_root) if item.title() == "Set Picture")
        if choose:
            radios = [x for x in _descendants(dialog) if isinstance(x, ttk.Radiobutton)]
            next(x for x in radios if x.cget("text") == choose).invoke()
        for name in buttons:
            _buttons(dialog)[name].invoke()

    event = SimpleNamespace(widget=w, data=(str(other / "cover.png"),))
    real_root.after(50, lambda: answer("Cancel"))
    assert w._drop_picture(event) == "refuse_drop" and not w.service.catalog.get(1).picture

    def copy_without_asking_again() -> None:
        dialog = next(item for item in _toplevels(real_root) if item.title() == "Set Picture")
        checks = [x for x in _descendants(dialog) if isinstance(x, ttk.Checkbutton)]
        checks[0].invoke()
        answer("Set Picture", choose="Copy to the pictures folder")

    real_root.after(50, copy_without_asking_again)
    assert w._drop_picture(event) == "copy"
    link = w.service.catalog.get(1).picture
    assert link.endswith("_pics/cover.png") and (tmp_path / link).is_file()
    # The next drop uses the same choice without a question.
    assert w._drop_picture(event) == "copy"
    assert w.service.catalog.get(1).picture == link
    assert not w._preferences.ask_picture_storage
    assert load_preferences(w.preferences_path).picture_storage == "pictures_folder"


def test_movie_and_extra_editors_copy_or_store_pictures(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    other = tmp_path / "other"
    other.mkdir()
    (other / "cover.png").write_bytes(_png_bytes())
    chosen = patch("tkinter.filedialog.askopenfilename", return_value=str(other / "cover.png"))
    w.table.selection_set("1")
    w.selection_changed()
    w.edit()
    dialog = _toplevels(real_root)[-1]
    boxes = [x for x in _descendants(dialog) if isinstance(x, ttk.Combobox)]
    storage = next(x for x in boxes if x.get() == "Link to the file")
    with chosen:
        _buttons(dialog)["Browse"].invoke()
    storage.set("Copy to the catalog folder")
    with (
        patch.object(w.service, "replace", side_effect=OSError("disk full")),
        patch("tkinter.messagebox.showerror"),
    ):
        _buttons(dialog)["Save"].invoke()
    assert not (tmp_path / "cover.png").exists()
    _buttons(dialog)["Save"].invoke()
    assert w.service.catalog.get(1).picture == "cover.png" and (tmp_path / "cover.png").is_file()

    for kind, expected in (("store", ".png"), ("pictures_folder", "_pics/cover.png")):
        w.table.selection_set("1")
        w.selection_changed()
        w.add_extra()
        dialog = _toplevels(real_root)[-1]
        with chosen, patch("amc.gui_extras.ask_storage", return_value=kind):
            _buttons(dialog)["Browse…"].invoke()
        _buttons(dialog)["Save"].invoke()
        movie = w.service.catalog.get(1)
        row = supplementary_rows(movie)[-1]
        assert row.picture.endswith(expected)
        assert bool(extra_picture(movie, row).extras) == (kind == "store")


def test_rename_and_export_pictures_from_the_desktop(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    (tmp_path / "poster.png").write_bytes(_png_bytes())
    w.service.set_picture(1, "poster.png")
    w.manage_pictures()
    dialog = _toplevels(real_root)[-1]
    boxes = [x for x in _descendants(dialog) if isinstance(x, ttk.Combobox)]
    title = next(x for x in boxes if x.get() == "Movie number")
    assert title.instate(["disabled"])
    boxes[0].set("Give copied pictures new names")
    boxes[0].event_generate("<<ComboboxSelected>>")
    real_root.update()
    assert title.instate(["!disabled"])
    title.set("Title")
    with patch("tkinter.messagebox.askyesno", return_value=True):
        _buttons(dialog)["Apply"].invoke()
    name = w.service.catalog.get(1).display_title() + ".png"
    assert w.service.catalog.get(1).picture == name and (tmp_path / name).is_file()
    _buttons(dialog)["Close"].invoke()

    w.export_pictures()
    dialog = _toplevels(real_root)[-1]
    out = tmp_path / "art"
    out.mkdir()
    boxes = [x for x in _descendants(dialog) if isinstance(x, ttk.Combobox)]
    next(x for x in boxes if "Folder name" in x.cget("values")).set("Folder name")
    with patch("tkinter.filedialog.askdirectory", side_effect=["", str(out)]):
        _buttons(dialog)["Export..."].invoke()
        _buttons(dialog)["Export..."].invoke()
    assert [path.name for path in out.iterdir()] == ["art_1.png"]
    _buttons(dialog)["Close"].invoke()


def test_loans_window_lends_returns_and_edits_borrowers(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.service.replace(1, Movie(title="Alien", media_label="Box"))
    w.service.add_many([Movie(title="Aliens", media_label="Box"), Movie(title="Brazil")])
    w.refresh(reveal=1)
    w.table.selection_set("1")
    w.manage_loans()
    dialog = next(d for d in _toplevels(real_root) if d.title() == "Loans")
    movies, names, lent = [c for c in _descendants(dialog) if isinstance(c, ttk.Treeview)]
    buttons = _buttons(dialog)
    label_box, number_box = [c for c in _descendants(dialog) if isinstance(c, ttk.Checkbutton)]

    def state(name):
        return str(buttons[name].cget("state"))

    def borrower(text):
        row = next(r for r in names.get_children() if names.set(r, "name") == text)
        names.selection_set(row)
        real_root.update()

    assert movies.selection() == ("1",)
    assert state("Check Out") == state("Delete") == state("Check In") == "disabled"
    with patch("amc.gui_loan_manager.simpledialog.askstring", return_value="Pat"):
        buttons["Add..."].invoke()
    real_root.update()
    assert w.service.borrowers() == ["Pat"] and state("Check Out") == "normal"
    with (
        patch("amc.gui_loan_manager.simpledialog.askstring", return_value="pat"),
        patch("amc.gui_loan_manager.messagebox.showerror") as error,
    ):
        buttons["Add..."].invoke()
    error.assert_called_once()

    label_box.invoke()
    buttons["Check Out"].invoke()
    real_root.update()
    assert [m.borrower for m in w.service.catalog] == ["Pat", "Pat", ""]
    assert lent.get_children() == ("1", "2") and w._preferences.loan_same_label
    assert w.table.exists("1") and movies.set("1", "borrower") == "Pat"

    # Find narrows the list, and a movie leads to its borrower.
    entry = next(c for c in _descendants(dialog) if type(c) is ttk.Entry)
    entry.insert(0, "alien")
    real_root.update()
    assert movies.get_children() == ("1", "2")
    borrower("Everyone")
    assert state("Delete") == "disabled" and lent.get_children() == ("1", "2")
    movies.selection_set("2")
    real_root.update()
    buttons["Show Borrower"].invoke()
    real_root.update()
    assert names.set(names.selection()[0], "name") == "Pat"

    # Headings sort, and a second click reverses.
    entry.delete(0, "end")
    for expected in (("1", "2", "3"), ("3", "2", "1")):
        real_root.tk.call(*real_root.tk.splitlist(movies.heading("title", "command")))
        assert movies.get_children() == expected

    label_box.invoke()
    lent.selection_set("1")
    real_root.update()
    buttons["Check In"].invoke()
    real_root.update()
    assert [m.borrower for m in w.service.catalog] == ["", "Pat", ""]
    assert not w._preferences.loan_same_label

    with patch("amc.gui_loan_manager.messagebox.askokcancel", side_effect=[False, True]) as ask:
        buttons["Delete"].invoke()
        assert w.service.catalog.get(2).borrower == "Pat"
        buttons["Delete"].invoke()
    assert "check in the 1 movies" in ask.call_args.args[1]
    real_root.update()
    assert w.service.borrowers() == [] and not any(m.borrower for m in w.service.catalog)
    dialog.destroy()
    w.undo()
    assert w.service.borrowers() == ["Pat"]


def test_loan_choices_apply_to_the_next_return(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.service.replace(1, Movie(title="Alien", media_label="Box"))
    w.service.add(Movie(title="Aliens", media_label="Box"))
    w.refresh(reveal=1)
    w.table.selection_set("1")
    w.loan_out()
    dialog = next(d for d in _toplevels(real_root) if d.title() == "Check out movie")
    _comboboxes(dialog)[0].set("Sam")
    next(c for c in _descendants(dialog) if isinstance(c, ttk.Checkbutton)).invoke()
    _buttons(dialog)["Check Out"].invoke()
    w.table.selection_set("1")
    w.loan_in()
    assert not any(m.borrower for m in w.service.catalog)
    assert "Returned 2" in w.status.cget("text")


def _template_editor(window: CatalogWindow, root: tk.Tk):
    window.edit_html_template()
    dialog = next(d for d in _toplevels(root) if d.title() == "HTML Template Editor")
    source = next(c for c in _descendants(dialog) if type(c) is tk.Text)
    recent = next(c for c in _descendants(dialog) if isinstance(c, ttk.Menubutton))
    return dialog, source, dialog.nametowidget(recent.cget("menu"))


def test_template_editor_new_save_and_recent_templates(real_root, tmp_path):
    window = _open_window(real_root, tmp_path)
    dialog, source, menu = _template_editor(window, real_root)
    start = source.get("1.0", "end-1c")
    buttons = _buttons(dialog)
    menu.tk.call(menu.cget("postcommand"))
    assert _menu_labels(menu) == ["No recent templates"]
    first, second = tmp_path / "first.html", tmp_path / "second.html"
    second.write_bytes(b"<p>two</p>\r\n<p>x</p>\r\n")
    with (
        patch("amc.template_editor.filedialog.asksaveasfilename", return_value=str(first)) as ask,
        patch("amc.template_editor.filedialog.askopenfilename", return_value=str(second)),
        patch("amc.template_editor.messagebox.askyesno", return_value=False) as question,
    ):
        source.insert("end", "one")
        buttons["Save"].invoke()
        assert first.read_text(encoding="utf-8") == start + "one" and ask.call_count == 1
        # Save now writes to the same file without a question.
        source.insert("end", " more")
        buttons["Save"].invoke()
        assert first.read_text(encoding="utf-8") == start + "one more" and ask.call_count == 1
        buttons["Open..."].invoke()
        source.insert("end", "end")
        buttons["Save"].invoke()
        assert second.read_bytes() == b"<p>two</p>\r\n<p>x</p>\r\nend"
        question.assert_not_called()

        # New, Recent and Close ask before a change is lost. "No" keeps the text.
        source.insert("end", "draft")
        labels = [c for c in _descendants(dialog) if isinstance(c, ttk.Label)]
        for _ in range(100):
            real_root.update()
            if any("Unsaved changes" in str(c.cget("text")) for c in labels):
                break
            real_root.after(25)
        else:
            pytest.fail("the editor does not show unsaved changes")
        menu.tk.call(menu.cget("postcommand"))
        assert _menu_labels(menu)[:2] == [str(second), str(first)]
        buttons["New"].invoke()
        menu.invoke(1)
        buttons["Close"].invoke()
        assert question.call_count == 3 and dialog.winfo_exists()
        assert source.get("1.0", "end-1c").endswith("draft")
        question.return_value = True
        menu.invoke(1)
        assert source.get("1.0", "end-1c") == start + "one more"
        buttons["New"].invoke()
        assert source.get("1.0", "end-1c") == start
        # A new template asks for a file again, and Cancel keeps it unsaved.
        ask.return_value = ""
        source.insert("end", "x")
        buttons["Save"].invoke()
        assert ask.call_count == 2 and first.read_text(encoding="utf-8") == start + "one more"
        buttons["Close"].invoke()
    assert not dialog.winfo_exists()

    # The list survives a restart, and files that are gone leave it.
    assert load_preferences(tmp_path / "prefs.json").recent_templates == (str(first), str(second))
    first.unlink()
    dialog, _source, menu = _template_editor(window, real_root)
    menu.tk.call(menu.cget("postcommand"))
    assert _menu_labels(menu)[0] == str(second) and str(first) not in _menu_labels(menu)
    menu.invoke("Clear Recent Templates")
    assert load_preferences(tmp_path / "prefs.json").recent_templates == ()
    dialog.destroy()


def test_template_editor_keys_and_errors(real_root, tmp_path):
    window = _open_window(real_root, tmp_path)
    dialog, source, _menu = _template_editor(window, real_root)
    target = tmp_path / "layout.html"
    # Windows gives no focus to a window that is not shown yet.
    for _ in range(100):
        real_root.update()
        if real_root.focus_get() is source:
            break
        source.focus_force()
        real_root.after(25)
    assert source.winfo_ismapped() and source.winfo_width() > 200, (
        f"text: {source.winfo_geometry()}, mapped {source.winfo_ismapped()}; "
        f"window: {dialog.winfo_geometry()}, {dialog.state()}"
    )
    assert real_root.focus_get() is source, f"grab: {real_root.grab_current()}"
    before = source.get("1.0", "end-1c")
    with patch("amc.template_editor.filedialog.asksaveasfilename", return_value=str(target)) as ask:
        source.event_generate("<Control-s>")
        source.event_generate("<Control-Shift-S>")
        real_root.update()
        focus = f"focus: {real_root.focus_get()}, bound: {source.bind()}"
        assert ask.call_count == 2, focus
        assert target.read_text(encoding="utf-8") == before
    with patch("amc.template_editor.filedialog.askopenfilename", return_value="") as choose:
        source.event_generate("<Control-o>")
        real_root.update()
        choose.assert_called_once()
    # The text box would add a line for this key.
    assert source.get("1.0", "end-1c") == before
    original = window.path.read_bytes()
    with (
        patch("amc.template_editor.filedialog.asksaveasfilename", return_value=str(window.path)),
        patch("amc.template_editor.messagebox.showerror") as error,
    ):
        _buttons(dialog)["Save As..."].invoke()
        error.assert_called_once()
    assert window.path.read_bytes() == original
    # An error leaves the open template and its file alone.
    source.insert("end", "z")
    _buttons(dialog)["Save"].invoke()
    assert target.read_text(encoding="utf-8") == before + "z"
    dialog.destroy()


def test_recent_templates_are_bounded(real_root, tmp_path):
    from amc.preferences import RECENT_TEMPLATE_LIMIT
    from amc.template_files import recent_templates, remember_templates

    window = _open_window(real_root, tmp_path)
    paths = [tmp_path / f"{index}.html" for index in range(RECENT_TEMPLATE_LIMIT + 3)]
    for path in paths:
        path.write_text("x")
        remember_templates(window, path)
    remember_templates(window, paths[-2], tmp_path / "missing.html")
    kept = recent_templates(window)
    assert len(kept) == RECENT_TEMPLATE_LIMIT
    assert kept[:2] == (str(paths[-2]), str(paths[-1]))


def test_html_template_export_offers_recent_templates_and_sizes(real_root, tmp_path):
    window = _open_window(real_root, tmp_path)
    Image.new("RGB", (200, 100), "red").save(tmp_path / "cover.png")
    window.service.replace(1, Movie(title="Alien", picture="cover.png"))
    template = tmp_path / "t.html"
    template.write_text("$$ITEM_BEGIN$$ITEM_PICTURE$$ITEM_END")
    out = tmp_path / "site" / "index.html"

    def export(width: str, height: str, chosen: str = "") -> tuple[tuple[str, ...], str]:
        window._export_html_template(str(out))
        dialog = next(d for d in _toplevels(real_root) if d.title() == "Export HTML template")
        # The dialog starts with the last choices. Go back to the standard ones.
        saved = next(
            c
            for c in _descendants(dialog)
            if isinstance(c, ttk.Combobox) and "Standard settings" in c.cget("values")
        )
        saved.current(0)
        saved.event_generate("<<ComboboxSelected>>")
        real_root.update()
        full = next(c for c in _descendants(dialog) if isinstance(c, ttk.Combobox))
        offered = tuple(full.cget("values"))
        full.set(chosen or offered[0])
        sizes = [c for c in _descendants(dialog) if type(c) is ttk.Entry and c.cget("width") == 7]
        assert len(sizes) == 4 and all(size.instate(["disabled"]) for size in sizes)
        next(
            c
            for c in _descendants(dialog)
            if isinstance(c, ttk.Checkbutton) and c.cget("text") == "Copy pictures"
        ).invoke()
        assert all(size.instate(["disabled"]) for size in sizes[2:])
        for size, value in zip(sizes[:2], (width, height), strict=True):
            size.insert(0, value)
        with (
            patch("amc.gui_transfer.messagebox.showerror") as error,
            patch("amc.gui_transfer.messagebox.showinfo"),
            patch("tkinter.messagebox.askyesno", return_value=True) as ask,
        ):
            _buttons(dialog)["Export..."].invoke()
        # Another size replaces the picture of the last export, after a question.
        assert ask.call_count == (width == "20")
        assert not ask.called or "cover.png" in ask.call_args.args[1]
        message = error.call_args.args[1] if error.called else ""
        if message:
            dialog.destroy()
        return offered, message

    assert export("wide", "", str(template)) == ((), "Enter picture sizes as whole numbers.")
    assert export("", "50", str(template)) == ((), "")
    with Image.open(out.parent / "pictures" / "cover.png") as copy:
        assert copy.size == (100, 50)
    assert export("20", "")[0] == (str(template),)
    with Image.open(out.parent / "pictures" / "cover.png") as copy:
        assert copy.size == (20, 10)
    with Image.open(tmp_path / "cover.png") as original:
        assert original.size == (200, 100)


def _script_manager(real_root, tmp_path, monkeypatch, sources, movies=()):
    """Open the Script Manager with user scripts, and select every movie."""
    bundled = tmp_path / "bundled"
    bundled.mkdir()
    monkeypatch.setattr("amc.gui_scripts.BUNDLED_SCRIPTS", bundled)
    folder = tmp_path / "Scripts"
    folder.mkdir()
    for name, source in sources.items():
        (folder / name).write_bytes(source)
    window = _open_window(real_root, tmp_path)
    for movie in movies:
        window.service.add(movie)
    window.refresh()
    window.table.selection_set(window.table.get_children())
    window.run_catalog_script()
    return window, _toplevels(real_root)[0]


def test_script_preview_leaves_out_movies_and_changes(real_root, tmp_path, monkeypatch):
    script = (
        b"begin SetField(fieldDirector, 'After'); SetField(fieldYear, '2001'); "
        b"SetField(fieldComments, 'Note'); end."
    )
    movies = [Movie(title="Arrival"), Movie(title="Moon")]
    window, dialog = _script_manager(
        real_root, tmp_path, monkeypatch, {"fields.ifs": script}, movies
    )
    assert not _treeviews(dialog)
    _buttons(dialog)["Preview"].invoke()
    real_root.update()
    buttons = _buttons(dialog)
    (table,) = _treeviews(dialog)
    assert table.winfo_ismapped() and table.get_children() == ("1", "2", "3")
    rows = {table.item(row, "text"): row for row in table.get_children("1")}
    assert set(rows) == {"Director", "Year", "Comments"}
    assert table.set(rows["Director"], "before") == "Scott"

    # A click in the first column clears one change.
    table.see(rows["Year"])
    real_root.update()
    x, y, width, height = table.bbox(rows["Year"], "use")
    table.event_generate("<ButtonRelease-1>", x=x + width // 2, y=y + height // 2)
    real_root.update()
    assert table.set(rows["Year"], "use") == "☐" and table.set("1", "use") == "–"
    # Space on a movie leaves the whole movie out.
    table.selection_set("2")
    table.focus_force()
    table.focus("2")
    real_root.update()
    table.event_generate("<space>")
    real_root.update()
    assert table.set("2", "use") == "☐"
    assert all(table.set(row, "use") == "☐" for row in table.get_children("2"))

    buttons["Check none"].invoke()
    assert buttons["Apply"].instate(("disabled",))
    buttons["Check all"].invoke()
    assert not buttons["Apply"].instate(("disabled",))
    table.selection_set(rows["Year"], "2")
    table.event_generate("<space>")
    real_root.update()
    buttons["Apply"].invoke()
    assert [(m.year, m.director, m.comments) for m in load(window.path)] == [
        (1979, "After", "Note"),
        (None, "", ""),
        (2001, "After", "Note"),
    ]
    assert "Updated 2 of 3 selected." in window.status.cget("text")
    window.service.undo()
    assert [(m.year, m.director, m.comments) for m in load(window.path)] == [
        (1979, "Scott", ""),
        (None, "", ""),
        (None, "", ""),
    ]


def test_script_preview_choices_fit_a_small_scaled_window(real_root, tmp_path, monkeypatch):
    real_root.tk.call("tk", "scaling", 2 * 96 / 72)
    script = b"begin SetField(fieldDirector, 'After'); end."
    window, dialog = _script_manager(real_root, tmp_path, monkeypatch, {"a.ifs": script})
    _buttons(dialog)["Preview"].invoke()
    dialog.geometry(f"{min(960, dialog.winfo_width())}x680")
    real_root.update()
    for label, button in _buttons(dialog).items():
        assert button.winfo_ismapped(), label
        bottom = button.winfo_rooty() + button.winfo_height()
        assert bottom <= dialog.winfo_rooty() + dialog.winfo_height(), label
        assert bottom <= button.master.winfo_rooty() + button.master.winfo_height(), label
    # A new preview or script replaces the earlier choices.
    _buttons(dialog)["Preview"].invoke()
    assert len(_treeviews(dialog)) == 1
    _comboboxes(dialog)[0].event_generate("<<ComboboxSelected>>")
    real_root.update()
    assert not _treeviews(dialog) and _buttons(dialog)["Apply"].instate(("disabled",))
    assert load(window.path).get(1).director == "Scott"


def test_script_language_filter_is_remembered(real_root, tmp_path, monkeypatch):
    from amc.preferences import load_preferences

    header = "(*\n[Infos]\nLanguage={}\n*)\nbegin end."
    sources = {
        "a.ifs": header.format("EN,FR").encode(),
        "b.ifs": header.format("CZ").encode(),
        "c.ifs": b"begin end.",
    }
    window, dialog = _script_manager(real_root, tmp_path, monkeypatch, sources)
    scripts, languages = _comboboxes(dialog)[:2]
    assert languages.cget("values") == ("All languages", "CZ", "EN", "FR", "Not stated")
    scripts.current(1)
    scripts.event_generate("<<ComboboxSelected>>")
    languages.set("CZ")
    languages.event_generate("<<ComboboxSelected>>")
    real_root.update()
    assert scripts.cget("values") == ("b.ifs — Scripts",)
    languages.set("Not stated")
    languages.event_generate("<<ComboboxSelected>>")
    real_root.update()
    assert scripts.get() == "c.ifs — Scripts"
    languages.set("FR")
    languages.event_generate("<<ComboboxSelected>>")
    real_root.update()
    assert load_preferences(tmp_path / "prefs.json").script_language == "FR"
    dialog.destroy()

    window.run_catalog_script()
    dialog = _toplevels(real_root)[0]
    scripts, languages = _comboboxes(dialog)[:2]
    assert languages.get() == "FR" and scripts.cget("values") == ("a.ifs — Scripts",)
    # A script that was just opened is shown even when the filter would hide it.
    with patch("tkinter.filedialog.askopenfilename", return_value=str(tmp_path / "Scripts/b.ifs")):
        _buttons(dialog)["Open Script…"].invoke()
    assert languages.get() == "All languages" and scripts.get() == "b.ifs — Scripts"


def test_script_editor_finds_text(real_root, tmp_path, monkeypatch):
    source = b"begin\n  alpha := 1;\n  Beta := 2;\n  ALPHA := 3;\nend."
    _window, dialog = _script_manager(real_root, tmp_path, monkeypatch, {"a.ifs": source})
    _buttons(dialog)["Edit Script…"].invoke()
    editor = next(d for d in _toplevels(real_root) if d.title().startswith("Edit Script"))
    code = next(c for c in _descendants(editor) if isinstance(c, tk.Text))
    box = next(c for c in _descendants(editor) if type(c) is ttk.Entry)
    status = [c for c in _descendants(editor) if isinstance(c, ttk.Label)][-1]

    def selected():
        return str(code.tag_ranges("sel")[0])

    real_root.update()
    code.focus_force()
    real_root.update()
    code.event_generate("<Control-f>")
    real_root.update()
    assert real_root.focus_get() is box
    box.insert(0, "alpha")
    box.event_generate("<Return>")
    real_root.update()
    assert selected() == "2.2"
    box.event_generate("<F3>")
    real_root.update()
    assert selected() == "4.2"
    box.event_generate("<F3>")
    real_root.update()
    assert selected() == "2.2" and "Continued" in str(status.cget("text"))
    code.event_generate("<Shift-F3>")
    real_root.update()
    assert selected() == "4.2"
    match_case = next(c for c in _descendants(editor) if isinstance(c, ttk.Checkbutton))
    match_case.invoke()
    _buttons(editor)["Find Next"].invoke()
    assert selected() == "2.2"
    _buttons(editor)["Find Next"].invoke()
    assert selected() == "2.2"
    code.tag_remove("sel", "1.0", "end")
    code.tag_add("sel", "3.2", "3.6")
    code.event_generate("<Control-f>")
    real_root.update()
    assert box.get() == "Beta"
    box.delete(0, "end")
    box.insert(0, "nowhere")
    box.event_generate("<Return>")
    real_root.update()
    assert str(status.cget("text")) == "No matches" and selected() == "3.2"
    # Escape in the search box returns to the text and keeps the editor open.
    box.focus_force()
    real_root.update()
    box.event_generate("<Escape>")
    real_root.update()
    assert editor.winfo_exists() and real_root.focus_get() is code
    assert code.get("1.0", "end-1c").encode() == source


def test_script_properties_form_changes_only_the_header(real_root, tmp_path, monkeypatch):
    source = (
        b"(*\r\n[Infos]\r\nTitle=Caf\xe9\r\nLanguage=FR\r\nX-Note=keep\r\nComments=a|b\r\n"
        b"[Options]\r\nMode=1|1|1=One|2=Two\r\nDeep=0|0|0=No|1=Yes\r\n*)\r\nbegin { \x81 }\nend."
    )
    _window, manager = _script_manager(real_root, tmp_path, monkeypatch, {"a.ifs": source})
    path = tmp_path / "Scripts" / "a.ifs"

    def open_form():
        _buttons(manager)["Properties…"].invoke()
        return next(d for d in _toplevels(manager) if d.title().startswith("Script Properties"))

    form = open_form()
    _buttons(form)["Save Script"].invoke()
    assert not form.winfo_exists() and path.read_bytes() == source
    assert not path.with_suffix(".ifs.bak").exists()

    form = open_form()
    title = _labeled_entry(form, "Title")
    comments = _labeled_widget(form, "Comments")
    assert isinstance(comments, tk.Text) and comments.get("1.0", "end-1c") == "a\nb"
    title.delete(0, "end")
    title.insert(0, "End *) here")
    with patch("tkinter.messagebox.showerror") as error:
        _buttons(form)["Save Script"].invoke()
    assert "cannot contain *)" in error.call_args.args[1] and form.winfo_exists()
    with patch("tkinter.messagebox.askyesno", return_value=False) as ask:
        _buttons(form)["Cancel"].invoke()
    ask.assert_called_once()
    title.delete(0, "end")
    title.insert(0, "Outil")
    comments.insert("end", "\nc")

    options = _treeviews(form)[0]
    tab = options.master
    options.selection_set("1")
    _buttons(tab)["Move Up"].invoke()
    assert options.set("0", "name") == "Deep" and options.selection() == ("0",)
    _buttons(tab)["Add…"].invoke()
    entry = next(d for d in _toplevels(form) if d.title() == "Script Option")
    _labeled_entry(entry, "Name").insert(0, "mode")
    values = _labeled_widget(entry, "Values")
    assert isinstance(values, tk.Text)
    values.insert("1.0", "0=Off\n5=On")
    with patch("tkinter.messagebox.showerror") as error:
        _buttons(entry)["OK"].invoke()
    assert "already named" in error.call_args.args[1]
    name = _labeled_entry(entry, "Name")
    name.delete(0, "end")
    name.insert(0, "Extra")
    _buttons(entry)["OK"].invoke()
    assert [options.set(row, "name") for row in options.get_children()] == ["Deep", "Extra", "Mode"]
    options.selection_set("2")
    _buttons(tab)["Remove"].invoke()
    parameters = _treeviews(form)[1]
    _buttons(parameters.master)["Add…"].invoke()
    entry = next(d for d in _toplevels(form) if d.title() == "Script Parameter")
    _labeled_entry(entry, "Name").insert(0, "Token")
    _labeled_entry(entry, "Default value").insert(0, "secret")
    _buttons(entry)["OK"].invoke()
    assert parameters.set("0", "default") == "••••"
    _buttons(form)["Save Script"].invoke()
    assert not form.winfo_exists()
    assert path.read_bytes() == source.replace(b"Title=Caf\xe9", b"Title=Outil").replace(
        b"Comments=a|b", b"Comments=a|b|c"
    ).replace(
        b"Mode=1|1|1=One|2=Two\r\nDeep=0|0|0=No|1=Yes\r\n*)",
        b"Deep=0|0|0=No|1=Yes\r\nExtra=0|0|0=Off|5=On\r\n"
        b"[Parameters]\r\nToken=secret|secret|\r\n\r\n*)",
    )
    assert path.with_suffix(".ifs.bak").read_bytes() == source


def test_script_default_values_replace_file_and_remembered_values(real_root, tmp_path, monkeypatch):
    source = (
        b"(*\n[Options]\nMode=2|1|1=One|2=Two|3=Three\n[Parameters]\nWho=now|before|\n*)\n"
        b"begin SetField(fieldComments, GetParam('Who') + IntToStr(GetOption('Mode'))); end."
    )
    _window, manager = _script_manager(real_root, tmp_path, monkeypatch, {"a.ifs": source})
    buttons = _buttons(manager)
    result = next(c for c in _descendants(manager) if isinstance(c, tk.Text))
    remember = next(
        c
        for c in _descendants(manager)
        if isinstance(c, ttk.Checkbutton) and c.cget("text") == "Remember options"
    )
    remember.invoke()

    def preview(answer=None):
        def option(dialog):
            table = _treeviews(dialog)[0]
            shown.append(table.index(table.selection()[0]) + 1)
            if answer:
                table.selection_set(table.get_children()[answer - 1])
            dialog.update()
            _buttons(dialog)["OK"].invoke()

        shown = []
        with (
            patch.object(tk.Toplevel, "wait_window", option),
            patch("tkinter.simpledialog.askstring", side_effect=lambda *a, **k: k["initialvalue"]),
        ):
            buttons["Preview"].invoke()
        return shown, result.get("1.0", "end")

    shown, text = preview(3)
    assert shown == [2] and "After: now3" in text
    assert preview()[0] == [3]
    buttons["Default Values"].invoke()
    assert "Default values restored." in result.get("1.0", "end")
    assert "Option Mode = 1" in result.get("1.0", "end")
    shown, text = preview()
    assert shown == [1] and "After: before1" in text
    assert (tmp_path / "Scripts" / "a.ifs").read_bytes() == source


def test_script_editor_asks_before_discarding_edits(real_root, tmp_path, monkeypatch):
    _window, dialog = _script_manager(real_root, tmp_path, monkeypatch, {"a.ifs": b"begin end."})

    def open_editor():
        _buttons(dialog)["Edit Script…"].invoke()
        return next(d for d in _toplevels(real_root) if d.title().startswith("Edit Script"))

    with patch(
        "amc.gui_script_windows.messagebox.askyesno", side_effect=[False, False, True]
    ) as ask:
        editor = open_editor()
        _buttons(editor)["Cancel"].invoke()
        assert not editor.winfo_exists()
        ask.assert_not_called()  # Nothing was changed.

        editor = open_editor()
        next(c for c in _descendants(editor) if isinstance(c, tk.Text)).insert("1.0", "// x\n")
        _buttons(editor)["Cancel"].invoke()
        real_root.tk.call(*real_root.tk.splitlist(editor.protocol("WM_DELETE_WINDOW")))
        assert editor.winfo_exists() and ask.call_count == 2
        _buttons(editor)["Cancel"].invoke()
        assert not editor.winfo_exists()


def test_undo_and_redo_keep_a_reordered_filtered_movie_visible(real_root, tmp_path):
    path = tmp_path / "movies.json"
    save(Catalog([Movie(number=i, title=f"Movie {i:03}") for i in range(1, 81)]), path)
    window = CatalogWindow(real_root, path, preferences_path=tmp_path / "preferences.json")
    window.layout.set("Table")
    window.apply_layout()
    window.search_text.set("Movie")
    window.sort("title")
    real_root.update()
    window.table.selection_set("2")
    window.table.focus("2")
    window.service.replace(2, Movie(number=2, title="Movie Z"))
    window.refresh(reveal=2)
    real_root.update()
    assert window.table.bbox("2")
    with patch("amc.gui.messagebox.askyesno", return_value=True):
        for action, index in ((window.undo, 1), (window.redo, 79)):
            action()
            real_root.update()
            assert window.search_text.get() == "Movie"
            assert window.table.index("2") == index
            assert window.table.selection() == ("2",)
            assert window.table.focus() == "2"
            assert window.table.bbox("2")

        # A deliberate scroll away from the focused row takes precedence.
        window.table.yview_moveto(0.5)
        real_root.update()
        offset = window.table.yview()[0]
        assert not window.table.bbox("2")
        window.undo()
        real_root.update()
        assert window.table.selection() == ("2",)
        assert window.table.yview()[0] == pytest.approx(offset, abs=1 / 80)
