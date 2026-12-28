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


def test_script_picture_defaults(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    prefs = PreferencesWindow(w)
    page = _page(prefs, "Script pictures")
    for group in (page.movies, page.extras):
        assert group.full_path.instate(["disabled"])
        assert not group.full_path.winfo_manager()
    page.movies.choose("catalog_folder")
    page.full_paths.set(True)
    page.extras.full_path.invoke()
    page.full_paths.set(False)
    assert page.full_paths.get() and page.extras.value() == "link"
    prefs.accept()
    saved = load_preferences(tmp_path / "prefs.json").options
    assert (saved.script_pictures, saved.script_extra_pictures) == ("catalog_folder", "link")
    prefs = PreferencesWindow(w)
    page = _page(prefs, "Script pictures")
    assert page.full_paths.get() and page.extras.full_path.winfo_ismapped()
    page.extras.choose("store")
    page.full_paths.set(False)
    assert not page.movies.full_path.winfo_manager()
    prefs.accept()


def test_inline_sections_and_handoff(real_root, tmp_path):
    from dataclasses import replace

    from amc.gui_editor import MovieEditor

    w = _open_window(real_root, tmp_path)
    w.service.add_custom_field_definition(
        namespace="native", tag="Shelf", label="Shelf", field_type="ftInteger"
    )
    movie = replace(
        w.service.catalog.get(1), rating=7.6, comments="  unchanged  ", picture="original.png"
    )
    w.service.replace(1, movie)
    w._set_options(whole_ratings=True)
    w.layout.set("Details")
    w.apply_layout()
    w.refresh(reveal=1)
    real_root.update()
    editor = DetailsEditor(w, movie)
    assert editor.fields["rating"].get() == "7"
    editor.fields["video_bitrate"].insert(0, "2500")
    editor.fields["framerate"].insert(0, "23.976")
    editor.notes["description"].insert("1.0", "Line 1\nLine 2")
    editor.checked.set(True)
    editor.custom["Shelf"].insert(0, "bad")
    with patch("tkinter.messagebox.showerror") as invalid:
        editor.save()
        invalid.assert_called_once()
    assert w.service.catalog.get(1) == movie
    editor.custom["Shelf"].delete(0, "end")
    editor.custom["Shelf"].insert(0, "17")
    editor.save()
    saved = w.service.catalog.get(1)
    assert saved.checked and saved.extras["Shelf"] == "17"
    assert (
        saved.rating == 7.6
        and saved.comments == "  unchanged  "
        and saved.picture == "original.png"
    )
    assert (
        saved.video_bitrate == 2500
        and saved.framerate == 23.976
        and saved.description == "Line 1\nLine 2"
    )
    w.service.undo()
    assert w.service.catalog.get(1) == movie
    editor = DetailsEditor(w, movie)
    editor.custom["Shelf"].insert(0, "9")
    editor.notes["description"].insert("1.0", "Draft\ntext")
    editor.checked.set(True)
    full = MovieEditor(w, movie, is_new=False)
    with patch("amc.gui_editor.MovieEditor", return_value=full):
        editor.expand()
    assert full.custom_readers["Shelf"]() == "9" and full.checked.get()
    assert full.multiline_widgets["description"].get("1.0", "end-1c") == "Draft\ntext"
    full.dialog.destroy()


def test_review_all_copied_names(real_root, tmp_path):
    import tkinter as tk

    from test_gui_display import _buttons, _descendants

    from amc.gui_pictures import PictureManager
    from amc.model import Movie

    w = _open_window(real_root, tmp_path)
    for n in range(1, 6):
        name = f"cover{n}.png"
        Image.new("RGB", (2, 2), (n, 0, 0)).save(tmp_path / name)
        if n > 1:
            w.service.add(Movie(title=f"Movie {n}"))
        w.service.set_picture(n, name)
    w.refresh()
    manager = PictureManager(w)
    manager.action.set("Give copied pictures new names")
    manager.action_changed()
    manager.scope.current(0)
    manager.review_button.invoke()
    dialog = w.grab_current()
    assert dialog is not manager.dialog
    names = next(c for c in _descendants(dialog) if isinstance(c, tk.Text))
    assert len(names.get("1.0", "end-1c").splitlines()) == 5
    assert w.service.catalog.get(5).picture == "cover5.png"
    _buttons(dialog)["Close"].invoke()
    assert w.grab_current() is manager.dialog
    manager.close()
