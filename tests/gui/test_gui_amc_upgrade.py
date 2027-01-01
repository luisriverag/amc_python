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
    assert all(c.instate(["disabled"]) for c in manager.size_labels)
    manager.scope.current(0)
    manager.review_button.invoke()
    dialog = w.grab_current()
    assert dialog is not manager.dialog
    names = next(c for c in _descendants(dialog) if isinstance(c, tk.Text))
    assert len(names.get("1.0", "end-1c").splitlines()) == 5
    assert w.service.catalog.get(5).picture == "cover5.png"
    _buttons(dialog)["Close"].invoke()
    assert w.grab_current() is manager.dialog
    manager.action.set(next(label for label, key in manager.actions.items() if key == "resize"))
    manager.action_changed()
    assert all(c.instate(["!disabled"]) for c in manager.size_labels)
    manager.close()


def test_preferences_groups_and_addresses(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    prefs = PreferencesWindow(w)
    group = _page(prefs, "Group Options").editor
    group.field.set("Year")
    group.checks["by_count"].set(True)
    sites = _page(prefs, "Search Addresses").editor
    sites.name.set("Example")
    sites.address.set("bad")
    before = w._preferences
    with patch("tkinter.messagebox.showerror") as warning:
        prefs.accept()
        warning.assert_called_once()
    assert w._preferences == before and w._group_name() == "None"
    sites.address.set("https://example.org/?q=%s")
    prefs.accept()
    saved = load_preferences(tmp_path / "prefs.json")
    assert w._group_name() == "Year" and saved.group_options.by_count
    assert saved.search_sites[0].name == "Example"
    prefs = PreferencesWindow(w)
    _page(prefs, "Search Addresses").editor.reset()
    _page(prefs, "Group Options").editor.field.set("None")
    prefs.dialog.destroy()
    assert w._preferences.search_sites[0].name == "Example" and w._group_name() == "Year"


def test_docked_artwork_and_navigation(real_root, tmp_path):
    from amc.model import Movie
    from amc.picture_tools import STORAGE

    w = _open_window(real_root, tmp_path)
    w.service.add(Movie(title="Aliens"))
    w._set_options(inline_edit=True)
    w.layout.set("Details")
    w.apply_layout()
    w.refresh(reveal=1)
    w._reveal_movie_row("1")
    real_root.update()
    w.edit()
    editor = w.grab_current()
    assert isinstance(editor, DetailsEditor)
    file = tmp_path / "cover.png"
    Image.new("RGB", (5, 5), "red").save(file)
    with patch("tkinter.filedialog.askopenfilename", return_value=str(file)):
        editor.choose_picture()
    editor.storage.current(tuple(STORAGE).index("pictures_folder"))
    editor.fields["title"].insert("end", " II")
    with patch("tkinter.messagebox.askyesnocancel", return_value=None):
        editor.move("Next")
    assert w.grab_current() is editor and not w.service.catalog.get(1).picture
    with patch("tkinter.messagebox.askyesnocancel", return_value=True):
        editor.move("Next")
    assert (
        w.service.catalog.get(1).title == "Alien II"
        and (tmp_path / w.service.catalog.get(1).picture).is_file()
    )
    new = w.grab_current()
    assert isinstance(new, DetailsEditor) and new.movie.number == 2
    new.fields["title"].insert("end", " ignored")
    with patch("tkinter.messagebox.askyesnocancel", return_value=False):
        new.move("Prior")
    assert w.service.catalog.get(2).title == "Aliens"
    current = w.grab_current()
    assert isinstance(current, DetailsEditor) and current.movie.number == 1
    current.clear_picture()
    current.save()
    assert not w.service.catalog.get(1).picture
    w.service.undo()
    assert w.service.catalog.get(1).picture
    w.service.undo()
    assert w.service.catalog.get(1).title == "Alien" and not w.service.catalog.get(1).picture


def test_shared_copies_rename_as_one(real_root, tmp_path):
    from amc.gui_pictures import PictureManager
    from amc.model import Movie

    w = _open_window(real_root, tmp_path)
    file = tmp_path / "shared.png"
    Image.new("RGB", (5, 5), "blue").save(file)
    w.service.set_picture(1, file.name)
    records = [{"title": "Actor", "picture_path": file.name}]
    w.service.add(
        Movie(
            title="Second",
            picture="unrelated.png",
            extras={"native_supplementary_records": records},
        )
    )
    w.refresh(reveal=1)
    w._reveal_movie_row("1")
    manager = PictureManager(w)
    manager.action.set("Give copied pictures new names")
    manager.action_changed()
    manager.scope.current(1)
    manager.include.current(1)
    assert manager.preview().changed == 1
    manager.shared_box.invoke()
    assert manager.preview().changed == 2
    with patch("tkinter.messagebox.askyesno", return_value=True):
        manager.apply()
    manager.close()
    movie = w.service.catalog.get(2)
    assert movie.picture == "unrelated.png"
    assert (
        movie.extras["native_supplementary_records"][0]["picture_path"]
        == w.service.catalog.get(1).picture
        != "shared.png"
    )
    w.service.undo()
    assert (
        w.service.catalog.get(2).extras["native_supplementary_records"][0]["picture_path"]
        == "shared.png"
    )


def test_export_defaults_preserve_named_choices(real_root, tmp_path):
    from dataclasses import replace

    from amc.export_settings import find_setting, make_setting

    w = _open_window(real_root, tmp_path)
    preset = make_setting("sql", "Archive", {"date_format": "yyyymmdd"})
    current = make_setting("sql", "", {"movies_table": "titles"})
    w._preferences = replace(w._preferences, export_settings=(preset, current))
    prefs = PreferencesWindow(w)
    page = _page(prefs, "Export")
    page.remember_name.set(True)
    page.line_break.set("<br />")
    page.copy_pictures.set(True)
    page.date_format.set("dd/mm/yyyy")
    prefs.accept()
    saved = load_preferences(tmp_path / "prefs.json")
    assert saved.options.remember_export_name
    assert find_setting(saved.export_settings, "sql", "Archive") == preset
    values = dict(find_setting(saved.export_settings, "sql", "").values)
    assert values["date_format"] == "dd/mm/yyyy" and values["movies_table"] == "titles"
    html = dict(find_setting(saved.export_settings, "html_template", "").values)
    assert html["copy_pictures"] == "1" and html["line_break"] == "<br />"


def test_click_movie_during_draft(real_root, tmp_path):
    from amc.model import Movie

    w = _open_window(real_root, tmp_path)
    for title in ("Aliens", "Alien 3"):
        w.service.add(Movie(title=title))
    w._set_options(inline_edit=True)
    w.layout.set("Details")
    w.apply_layout()
    w.refresh(reveal=1)
    w._reveal_movie_row("1")
    real_root.update()
    w.edit()
    real_root.update()
    editor = w.grab_current()
    assert isinstance(editor, DetailsEditor)
    editor.fields["title"].insert("end", " I")

    def click(number):
        x, y, width, height = w.table.bbox(str(number), "#1")
        editor.event_generate(
            "<ButtonRelease-1>",
            x=w.table.winfo_rootx() + x + width // 2 - editor.winfo_rootx(),
            y=w.table.winfo_rooty() + y + height // 2 - editor.winfo_rooty(),
        )
        real_root.update()

    with patch("tkinter.messagebox.askyesnocancel", return_value=None) as prompt:
        click(1)
        prompt.assert_not_called()
        click(3)
        prompt.assert_called_once()
    assert w.grab_current() is editor and w.table.selection() == ("1",)
    with patch("tkinter.messagebox.askyesnocancel", return_value=True):
        click(3)
    assert w.grab_current().movie.number == 3 and w.service.catalog.get(1).title == "Alien I"
    w.grab_current().cancel()


def test_rename_checks_confirmed_names_before_saving(real_root, tmp_path):
    from amc.gui_pictures import PictureManager

    w = _open_window(real_root, tmp_path)
    original = tmp_path / "shared.PNG"
    Image.new("RGB", (4, 5), "green").save(original)
    w.service.set_picture(1, original.name)
    manager = PictureManager(w)
    manager.action.set("Give copied pictures new names")
    manager.action_changed()
    plan = manager.preview()
    assert plan.renamed == [(original.name, "1.PNG")]
    occupied = tmp_path / "1.PNG"
    occupied.write_bytes(b"added since preview")
    with (
        patch("tkinter.messagebox.askyesno", return_value=True) as confirm,
        patch("tkinter.messagebox.showerror") as warning,
    ):
        manager.apply()
        assert "shared.PNG → 1.PNG" in confirm.call_args.args[1]
        assert "Picture names changed" in warning.call_args.args[1]
    assert occupied.read_bytes() == b"added since preview"
    assert w.service.catalog.get(1).picture == original.name
    assert not (tmp_path / "1_2.PNG").exists()
    assert manager.preview().renamed == [(original.name, "1_2.PNG")]
    with patch("tkinter.messagebox.askyesno", return_value=True):
        manager.apply()
    assert w.service.catalog.get(1).picture == "1_2.PNG"
    assert manager.preview().changed == 0
    manager.close()
    w.service.undo()
    assert w.service.catalog.get(1).picture == original.name
    assert original.is_file()
