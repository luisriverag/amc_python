"""Existing preferences, original AMC artwork and inline movie editing."""

import json
from unittest.mock import patch

from PIL import Image
from test_gui_display import _open_window, real_root
from test_preferences_pages import _page

from amc import proxy
from amc.gui_editor import DetailsEditor
from amc.gui_preferences import PreferencesWindow
from amc.preferences import load_preferences

__all__ = ["real_root"]


def test_upgrade_pictures(real_root, tmp_path):
    path = tmp_path / "prefs.json"
    path.write_text(
        json.dumps(
            {
                "format": "amc-python-gui-preferences",
                "version": 1,
                "options": {"script_pictures": "link", "icon_folder": str(tmp_path)},
            }
        )
    )
    w = _open_window(real_root, tmp_path)
    prefs = PreferencesWindow(w)
    page = _page(prefs, "Script pictures")
    assert page.movies.value() == "link" and page.extras.value() == ""
    page.extras.choose("store")
    strip = Image.new("RGB", (16 * 10, 16), "magenta")
    strip.paste("red", (16 * 8, 0, 16 * 9, 16))
    strip.save(tmp_path / "classic.bmp")
    _page(prefs, "Movie list").bitmap.set(str(tmp_path / "classic.bmp"))
    prefs.accept()
    settings = load_preferences(path).options
    assert settings.script_pictures == "link" and settings.script_extra_pictures == "store"
    assert settings.icon_folder == str(tmp_path)
    assert tuple(w.tk.call(str(w._toolbar_icons["Add"]), "get", 3, 3)) == (255, 0, 0)


def test_edit_in_details(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    prefs = PreferencesWindow(w)
    _page(prefs, "Movie list").inline_edit.set(True)
    prefs.accept()
    w.layout.set("Details")
    w.apply_layout()
    w._reveal_movie_row("1")
    real_root.update()
    w.edit()
    editor = w.grab_current()
    assert isinstance(editor, DetailsEditor)
    editor.fields["borrower"].insert(0, "Ada")
    editor.fields["title"].insert("end", " II")
    editor.save()
    assert (
        w.service.catalog.get(1).title == "Alien II"
        and w.service.loan_history()[-1].borrower == "Ada"
    )
    w.service.undo()
    assert w.service.catalog.get(1).title == "Alien"


def test_scoped_keyring(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    prefs = PreferencesWindow(w)
    page = _page(prefs, "Network and scripts")
    page.mode.set("manual")
    page.user.set("user")
    page.port.set("8080")
    page.host.set("host")
    page.password.set("sample")
    page.remember.set(True)
    try:
        with patch("amc.scripts.system_keyring") as ring:
            prefs.accept()
            ring.return_value.set_password.assert_called_once_with(
                "amc-python", "proxy/host:8080/user", "sample"
            )
            assert "sample" not in w.preferences_path.read_text()
            proxy.set_password("")
            ring.return_value.get_password.return_value = "sample"
            assert proxy.find_password() == "sample"
            ring.return_value.get_password.assert_called_once_with(
                "amc-python", "proxy/host:8080/user"
            )
    finally:
        proxy.configure(None)
        proxy.set_password("")
