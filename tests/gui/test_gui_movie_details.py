"""Desktop media, loans and artwork changes through live Tk dialogs."""

import base64
import io
import tkinter as tk
from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image
from test_gui_display import (
    _buttons,
    _descendants,
    _extras_window,
    _open_window,
    _saved_extras,
    _toplevels,
    _treeviews,
    real_root,
)
from test_preferences_pages import _page

from amc.custom_fields import custom_field_definitions, editable_custom_fields
from amc.gui_common import _copy_dib, _copy_mac
from amc.gui_editor import MovieEditor
from amc.gui_extras import ExtraEditor, paste_extra_picture
from amc.gui_pictures import _review_media
from amc.gui_preferences import PreferencesWindow
from amc.media import MediaInfo
from amc.new_records import default_values
from amc.storage import load

__all__ = ["real_root"]


def test_borrower_and_history_are_one_edit(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    for name in ("Maria", "Lee", ""):
        editor = MovieEditor(w, w.service.catalog.get(1), is_new=False)
        editor.field_widgets["borrower"].set(name)
        editor.accept()
        assert load(w.path).get(1).borrower == name
    assert [(e.action, e.borrower) for e in w.service.loan_history()] == [
        ("out", "Maria"),
        ("in", "Maria"),
        ("out", "Lee"),
        ("in", "Lee"),
    ]
    w.service.undo()
    assert w.service.catalog.get(1).borrower == "Lee"
    assert len(w.service.loan_history()) == 3


def test_extra_number_and_clipboard(real_root, tmp_path):
    w = _extras_window(real_root, tmp_path)
    editor = ExtraEditor(w, w.service.catalog.get(1), [0])
    editor.position.set("3")
    editor.accept()
    assert _saved_extras(w) == ["Alpha", "Gamma", "Beta"]
    assert w.selected_extras() == [2]
    prefs = PreferencesWindow(w)
    page = _page(prefs, "Movies and pictures")
    page.sides[0].set("24")
    page.sides[1].set("22")
    page.jpeg.set(False)
    page.extra_sides[0].set("14")
    page.extra_sides[1].set("8")
    page.extra_jpeg.set(True)
    prefs.save_button.invoke()
    w.table.selection_set("1")
    w.show_selected()
    w.extra_list.selection_set("2")
    with (
        patch("PIL.ImageGrab.grabclipboard", return_value=Image.new("RGB", (48, 48))),
        patch("tkinter.messagebox.showerror") as error,
    ):
        paste_extra_picture(w, system=True)
        w.paste_picture(system=True)
        error.assert_not_called()
    stored = load(w.path).get(1).extras
    with Image.open(io.BytesIO(base64.b64decode(stored["native_picture_base64"]))) as poster:
        assert poster.size == (22, 22) and poster.format == "PNG"
    record = stored["native_supplementary_records"][2]
    with Image.open(io.BytesIO(base64.b64decode(record["picture_base64"]))) as extra:
        assert extra.size == (8, 8) and extra.format == "JPEG"


def test_multiline_comments(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.edit_new_record_defaults()
    dialog = _toplevels(real_root)[0]
    for field in _descendants(dialog):
        if isinstance(field, tk.Text):
            field.insert("1.0", "One\nTwo")
    _buttons(dialog)["Save"].invoke()
    defaults = default_values(load(w.path).metadata)
    assert defaults["comments"] == defaults["extra_comments"] == "One\nTwo"


@pytest.mark.parametrize("channels", [True, False])
def test_drop_track_options(real_root, tmp_path, channels):
    w = _open_window(real_root, tmp_path)
    service = w.service
    service.add_custom_field_definition(
        namespace="amc_xml", tag="Tracks", label="Tracks", field_type="ftString"
    )
    field = custom_field_definitions(service.catalog.metadata)[0]
    service.edit_custom_field_definition(
        field,
        label=field.label,
        choices=None,
        options=replace(field.options, media_info="AudioChannels"),
    )
    prefs = PreferencesWindow(w)
    page = _page(prefs, "Drag and drop")
    page.channels.set(channels)
    page.languages.set(False)
    page.subtitles.set(True)
    prefs.save_button.invoke()

    def apply(dialog):
        (table,) = _treeviews(dialog)
        assert not table.exists("languages")
        assert table.exists("custom:Tracks") == channels
        _buttons(dialog)["Apply"].invoke()

    info = MediaInfo(
        "demo.mkv",
        "demo",
        "mkv",
        500,
        audio_format="AAC 5.1",
        audio_codec="AAC",
        audio_channels="5.1",
        languages="English",
        subtitles="French",
    )
    with (
        patch("amc.gui_pictures.inspect_media", return_value=info),
        patch.object(tk.Toplevel, "wait_window", apply),
    ):
        assert _review_media(w, service.catalog.get(1), [tmp_path / "demo.mkv"])
    catalog = load(w.path)
    movie = catalog.get(1)
    assert movie.subtitles == "French" and movie.languages == ""
    assert movie.audio_format == ("AAC 5.1" if channels else "AAC")
    assert editable_custom_fields(movie, catalog.metadata)[0].value == ("5.1" if channels else "")


def test_native_bitmap_backends():
    image = Image.new("RGB", (10, 10))
    api = MagicMock()
    api.kernel32.GlobalAlloc.return_value = 40
    with patch("ctypes.windll", api, create=True), patch("ctypes.memmove") as move:
        assert _copy_dib(32, image)
        api.user32.SetClipboardData.assert_called_once_with(8, 40)
        assert move.call_args.args[1][:4] == b"\x28\x00\x00\x00"
        api.kernel32.GlobalFree.assert_not_called()
        api.user32.OpenClipboard.return_value = 0
        assert not _copy_dib(32, image)
        api.kernel32.GlobalFree.assert_called_once_with(40)

    def copy(command, **kwargs):
        assert command[0] == "/usr/bin/osascript"
        with Image.open(Path(command[-1])) as source:
            assert source.size == (10, 10)
        return MagicMock(returncode=0)

    with patch("subprocess.run", copy):
        assert _copy_mac(image)


def test_xml_paste_uses_linked_picture(real_root, tmp_path):
    from amc.catalog import Catalog
    from amc.gui import CatalogWindow
    from amc.model import Movie
    from amc.storage import save

    catalog = tmp_path / "test.json"
    save(Catalog([Movie(1, title="Example")], metadata={"amc_xml": {}}), catalog)
    window = CatalogWindow(real_root, catalog, preferences_path=tmp_path / "prefs.json")
    window.table.selection_set("1")
    original = io.BytesIO()
    Image.new("RGB", (19, 17)).save(original, "PNG")
    window._picture_clipboard = original.getvalue()
    with patch("tkinter.messagebox.showerror") as error:
        window.paste_picture()
        error.assert_not_called()
    link = load(catalog).get(1).picture
    with Image.open(tmp_path / link) as saved:
        assert saved.size == (19, 17)
