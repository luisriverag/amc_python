"""Default pictures and color tags, sorted imports, copied charts and file details."""

import io
import subprocess
import sys
import threading
import time
from dataclasses import replace
from unittest.mock import patch

import pytest
from PIL import Image
from test_gui_display import (  # noqa: F401
    _buttons,
    _descendants,
    _open_window,
    _toplevels,
    real_root,
)
from test_gui_entry import _rules, fits, open_page

from amc.catalog import Catalog
from amc.charts import render_image
from amc.custom_fields import (
    custom_field_definitions,
    editable_custom_fields,
    with_custom_values,
)
from amc.filename_rules import FilenameRule
from amc.gui_common import copy_png
from amc.gui_import import ImportReview
from amc.gui_statistics import StatisticsWindow
from amc.model import Movie
from amc.preferences import load_preferences
from amc.storage import load
from amc.title_display import STANDARD, use_title_style


@pytest.fixture
def window(real_root, tmp_path):  # noqa: F811
    window = _open_window(real_root, tmp_path)
    yield window
    use_title_style(STANDARD)


def open_dialog(window, title):
    window.update()
    return next(d for d in _toplevels(window.winfo_toplevel()) if d.title() == title)


def test_new_movies_and_extras_start_with_a_picture_and_a_color(window, tmp_path):
    poster = tmp_path / "blank.png"
    Image.new("RGB", (4, 6), "red").save(poster)
    window.edit_new_record_defaults()
    dialog = open_dialog(window, "Default Values")
    fits(dialog)
    color = next(
        box
        for box in _descendants(dialog)
        if box.winfo_class() == "TCombobox" and "Purple" in box.cget("values")
    )
    color.set("Purple")
    browse = [
        button
        for button in _descendants(dialog)
        if button.winfo_class() == "TButton" and button.cget("text") == "Browse"
    ]
    assert len(browse) == 2
    with patch("tkinter.filedialog.askopenfilename", return_value=str(poster)):
        for button in browse:
            button.invoke()
    _buttons(dialog)["Save"].invoke()

    window.add()
    editor = open_dialog(window, "Add movie")
    entry = next(w for w in _descendants(editor) if w.winfo_class() == "TEntry")
    entry.insert(0, "Moon")
    with patch.object(window, "_movie_added"):
        _buttons(editor)["Save"].invoke()
    movie = load(window.path).get(2)
    assert (movie.title, movie.color_tag, movie.picture) == ("Moon", 10, "blank.png")
    assert "native_picture_base64" not in movie.extras

    # A default picture that is gone leaves the field blank.
    poster.unlink()
    window.add()
    editor = open_dialog(window, "Add movie")
    assert not any(
        widget.get() == "blank.png"
        for widget in _descendants(editor)
        if widget.winfo_class() == "TEntry"
    )
    editor.destroy()


def test_import_rows_sort_without_changing_the_import_order(window):
    movies = [
        Movie(number=1, title="Beta", year=2001),
        Movie(number=10, title="alpha"),
        Movie(number=9, title="Gamma", year=1990),
    ]
    review = ImportReview(window, Catalog(movies), {}, None)
    fits(review.dialog)

    def order():
        return [review.table.set(row, "title") for row in review.table.get_children()]

    review.sort_rows("title")
    assert order() == ["alpha", "Beta", "Gamma"]
    assert review.table.heading("title", "text").endswith("▲")
    review.sort_rows("title")
    assert order() == ["Gamma", "Beta", "alpha"]
    review.sort_rows("year")
    assert order() == ["Gamma", "Beta", "alpha"]
    review.sort_rows("year")
    assert order() == ["Beta", "Gamma", "alpha"]
    review.sort_rows("number")
    assert order() == ["Beta", "Gamma", "alpha"]
    review.table.selection_set("2")
    review.toggle_rows()
    assert review.checked == {0, 1}
    review.sort_rows("use")
    assert order()[-1] == "Gamma"
    review.sort_rows("match")
    assert order()[0] == "Beta"
    with patch("tkinter.messagebox.showinfo"):
        review.apply()
    assert [movie.title for movie in load(window.path)] == ["Alien", "Beta", "alpha"]


def test_all_replacements_can_be_removed(window):
    def act(editor):
        editor.rules = [FilenameRule("a", "b"), FilenameRule("b", "c")]
        editor.fill(1)
        _buttons(editor.dialog)["Remove all"].invoke()
        assert not editor.rules and not editor.table.get_children()
        assert editor.entries[0].instate(["disabled"])
        editor.save()

    _rules(window, act)
    assert load_preferences(window.preferences_path).filename_rules == ()


def test_a_media_file_fills_custom_fields_of_a_new_movie(window, tmp_path):
    media = tmp_path / "Alien.1979.mkv"
    media.write_bytes(b"x" * 3000)
    service = window.service
    fields = (("Bytes", "ftInteger", "Size"), ("File", "ftString", "NameExt"))
    for tag, kind, _ in fields:
        service.add_custom_field_definition(
            namespace="amc_xml", tag=tag, label=tag, field_type=kind
        )
    sources = {tag: source for tag, _, source in fields}
    for item in custom_field_definitions(service.catalog.metadata):
        options = replace(item.options, media_info=sources[item.tag])
        service.edit_custom_field_definition(item, label=item.label, choices=None, options=options)
    metadata = service.catalog.metadata
    service.replace(1, with_custom_values(service.catalog.get(1), metadata, {"File": "Mine"}))
    window._preferences = window._preferences.__class__(
        options=window._preferences.options.__class__(file_after_add=True)
    )
    with patch("tkinter.filedialog.askopenfilename", return_value=str(media)):
        window._movie_added(1)
    catalog = load(window.path)
    fields = editable_custom_fields(catalog.get(1), catalog.metadata)
    assert {f.tag: f.value for f in fields} == {"Bytes": "3000", "File": "Mine"}


_READER = """
import tkinter
root = tkinter.Tk()
print(root.selection_get(selection="CLIPBOARD", type="image/png").encode("latin-1").hex())
"""


def read_clipboard(window) -> Image.Image:
    """Return the picture that another program gets."""
    reader = subprocess.Popen([sys.executable, "-c", _READER], stdout=subprocess.PIPE, text=True)
    output: list[str] = []
    thread = threading.Thread(target=lambda: output.append(reader.communicate()[0]), daemon=True)
    thread.start()
    limit = time.monotonic() + 20
    while thread.is_alive() and time.monotonic() < limit:
        window.update()
        time.sleep(0.005)
    reader.kill()
    image = Image.open(io.BytesIO(bytes.fromhex(output[0])))
    image.load()
    return image


def test_charts_and_small_pictures_reach_other_programs(window):
    if window.tk.call("tk", "windowingsystem") != "x11":
        # The cross-process reader below is X11-specific. Other backends have
        # their own tests without overwriting a developer's OS clipboard.
        pytest.skip("requires X11 clipboard selection")
    statistics = StatisticsWindow(window)
    button = statistics.copy_picture
    assert button.instate(["disabled"])
    statistics.field_list.selection_clear(0, "end")
    statistics.field_list.selection_set(1)
    statistics.show()
    button.invoke()
    assert statistics.status.cget("text") == "Chart copied"
    expected = render_image(statistics.drawing)
    # The main window still has the picture after this window closes.
    statistics.dialog.destroy()
    statistics.draw()  # A late redraw must not fail.
    copied = read_clipboard(window)
    assert copied.convert("RGB").tobytes() == expected.convert("RGB").tobytes()

    small = Image.effect_noise((20, 30), 80)
    data = io.BytesIO()
    small.save(data, format="BMP")
    assert copy_png(window, data.getvalue())
    assert read_clipboard(window).tobytes() == small.tobytes()
    assert not copy_png(window, b"not a picture")


def test_catalog_properties_describe_the_file(window):
    window.edit_catalog_properties()
    dialog = open_dialog(window, "Catalog Properties")
    fits(dialog)
    shown = [w.get() for w in _descendants(dialog) if w.winfo_class() == "TEntry"]
    size = f"{window.path.stat().st_size:,}"
    assert shown[-4:] == ["catalog.json", size, "JSON", str(window.path.parent)]
    dialog.destroy()


def test_custom_title_fields_and_the_guide_are_one_click_away(window):
    preferences, page = open_page(window, "Displayed title")
    assert page.insert_tag.instate(["disabled"])
    page.show.set("template")
    page.preview()
    assert page.insert_tag.instate(["!disabled"])
    page.template_entry.delete(0, "end")
    page.insert_field("Year")
    assert page.template.get() == "[Year]"
    preferences.dialog.destroy()
    help_menu = window.nametowidget(window.menubar.entrycget("Help", "menu"))
    with patch("webbrowser.open") as browser:
        help_menu.invoke("User Guide")
    assert browser.call_args.args[0].endswith("/docs/gui.md")


def test_the_editor_browses_for_the_media_file(window, tmp_path):
    media = tmp_path / "Moon.mkv"
    media.write_bytes(b"x")
    window.add()
    editor = open_dialog(window, "Add movie")
    path = next(
        entry
        for entry in _descendants(editor)
        if entry.winfo_class() == "TEntry" and _browse_beside(entry)
    )
    button = _browse_beside(path)
    for size in ("1000x700", "420x700"):
        editor.geometry(size)
        window.update()
        assert button.winfo_viewable() or button.winfo_ismapped()
        assert button.winfo_x() + button.winfo_width() <= button.master.master.winfo_width()
    with patch("tkinter.filedialog.askopenfilename", return_value=str(media)):
        button.invoke()
    assert path.get() == str(media)
    with patch("tkinter.filedialog.askopenfilename", return_value=""):
        button.invoke()
    assert path.get() == str(media)
    editor.destroy()


def _browse_beside(entry):
    """Return the Choose File button in the same row of the form, but not the picture's."""
    return next(
        (
            widget
            for widget in entry.master.winfo_children()
            if widget.winfo_class() == "TButton" and widget.cget("text") == "Choose File…"
        ),
        None,
    )


def test_a_whole_group_of_movies_can_be_selected(window):
    window.service.add_many(
        [
            Movie(title="Moon", category="Drama, Space"),
            Movie(title="Heat", category="Drama"),
            Movie(title="Solaris", category="Space"),
        ]
    )
    window.refresh()
    menu = window.context_menu
    window.table.selection_set("2")
    window.selection_changed()
    assert menu.entrycget("Select Whole Group", "state") == "disabled"
    window.group_field.set("Category")
    window._change_movie_group_field(None)
    window.table.selection_set("3")
    window.selection_changed()
    menu.invoke("Select Whole Group")
    assert set(window.table.selection()) == {"2", "3"}
    # A movie that is in two groups counts in the group where it was selected.
    space = next(i for i, item in window.table._headings.items() if item.key == "Space")
    window.table.toggle_heading(space)
    window.selection_changed()
    menu.invoke("Select Whole Group")
    assert set(window.table.selection()) == {"2", "4"}
