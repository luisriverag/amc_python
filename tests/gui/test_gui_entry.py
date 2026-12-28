"""Windows for titles, suggestion lists, media import, import pictures and renumbering."""

import tkinter as tk
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

import pytest
from PIL import Image
from test_gui_display import (
    _buttons,
    _comboboxes,
    _descendants,
    _open_window,
    real_root,  # noqa: F401
)

from amc.catalog import Catalog
from amc.export_settings import find_setting
from amc.filename_rules import STANDARD_RULES, FilenameRule
from amc.gui_import import ImportReview, ask_csv_reading
from amc.gui_media_import import MediaImportDialog, RuleEditor
from amc.gui_preferences import PAGES, PreferencesWindow
from amc.gui_titles import RenumberDialog
from amc.model import Movie
from amc.preferences import load_preferences
from amc.storage import load
from amc.suggestion_lists import SuggestionList
from amc.supplementary import supplementary_rows
from amc.title_display import STANDARD, use_title_style


@pytest.fixture
def window(real_root, tmp_path):  # noqa: F811
    window = _open_window(real_root, tmp_path)
    window.service.add_many(
        [
            Movie(title="The Matrix", translated_title="Matrica", country="USA", year=1999),
            Movie(title="Heat", country="France", year=1995),
        ]
    )
    window.refresh()
    window.update()
    yield window
    use_title_style(STANDARD)


def shown(window):
    return [window.table.set(item, "title") for item in window.table.get_children()]


def fits(dialog):
    dialog.update()
    assert dialog.winfo_viewable()
    assert dialog.winfo_width() <= 1024 and dialog.winfo_height() <= 768


def choose(box: ttk.Combobox, text: str) -> None:
    assert text in box.cget("values")
    box.set(text)
    box.event_generate("<<ComboboxSelected>>")
    box.update()


@contextmanager
def error():
    with patch("tkinter.messagebox.showerror") as show:
        yield show
    show.assert_called_once()


def open_page(window, title):
    preferences = PreferencesWindow(window, title)
    fits(preferences.dialog)
    return preferences, preferences.pages[[kind.title for kind in PAGES].index(title)]


def test_title_page_changes_what_is_shown_but_not_the_movies(window):
    before = window.path.read_bytes()
    window.sort_field = "title"
    window.table.selection_set("2")
    window.update()
    preferences, dialog = open_page(window, "Displayed title")
    assert dialog.example.cget("text") == "The Matrix"
    assert dialog.template_entry.instate(["disabled"])
    choose(dialog.article, "Show them at the end")
    assert dialog.example.cget("text") == "Matrix, The"
    dialog.words.set("it's")
    assert "single word" in dialog.example.cget("text")
    with error():
        preferences.accept()
    dialog.words.set("The")
    preferences.accept()
    window.update()
    assert shown(window) == ["Alien", "Heat", "Matrix, The"]
    assert window.table.selection() == ("2",)

    preferences, dialog = open_page(window, "Displayed title")
    choose(dialog.show, "Custom title")
    dialog.template.set("[TranslatedTitle] ([Year])")
    preferences.accept()
    assert "Matrica (1999)" in shown(window)
    assert window.path.read_bytes() == before
    assert load_preferences(window.preferences_path).title_style.show == "template"
    preferences, dialog = open_page(window, "Displayed title")
    choose(dialog.show, "Title, or the translated title")
    choose(dialog.article, "Keep them")
    preferences.accept()
    assert "The Matrix" in shown(window)


def test_suggestion_editor_changes_a_list(window):
    before = window.path.read_bytes()
    preferences, editor = open_page(window, "Suggestion lists")
    choose(editor.field, "Country")
    assert editor.values.get(0, "end") == ("France", "USA")
    buttons = _buttons(editor.frame)
    assert buttons["Add..."].instate(["disabled"])
    editor.flags["use_catalog"].set(False)
    editor.change_options()
    assert editor.values.get(0, "end") == ()
    with patch("tkinter.simpledialog.askstring", side_effect=["Peru", " Chile ", "Italy"]):
        for _ in range(3):
            buttons["Add..."].invoke()
    buttons["Add from Catalog"].invoke()
    assert editor.values.get(0, "end") == ("Chile", "France", "Italy", "Peru", "USA")
    editor.show(["Italy"])
    with patch("tkinter.simpledialog.askstring", return_value="Italia"):
        buttons["Rename..."].invoke()
    editor.show(["USA", "France"])
    buttons["Remove"].invoke()
    editor.flags["sort"].set(False)
    editor.change_options()
    assert editor.values.get(0, "end") == ("Peru", "Chile", "Italia")
    editor.show(["Italia"])
    buttons["Move up"].invoke()
    with patch("tkinter.simpledialog.askstring", return_value="x" * 300), error():
        buttons["Add..."].invoke()
    buttons["Use These Options for All Lists"].invoke()
    choose(editor.field, "Extra: Tag")
    assert not editor.flags["use_catalog"].get()
    editor.reset()
    assert editor.flags["use_catalog"].get()
    preferences.accept()
    lists = load_preferences(window.preferences_path).suggestion_lists
    assert lists.get("country").values == ("Peru", "Italia", "Chile")
    assert lists.get("extra:tag") == SuggestionList()
    assert window.path.read_bytes() == before


def test_a_movie_form_uses_and_extends_its_list(window):
    lists = window._preferences.suggestion_lists.with_list(
        "country", SuggestionList(("Peru", "Portugal"), False, auto_add=True, auto_complete=True)
    )
    window._preferences = replace(window._preferences, suggestion_lists=lists)
    window._dialog(window.service.catalog.get(1), is_new=False)
    [dialog] = [w for w in window.winfo_children() if isinstance(w, tk.Toplevel)]
    dialog.focus_force()
    dialog.update()
    box = next(
        box
        for box in _comboboxes(dialog)
        if (box.tk.call(box.cget("postcommand")) or True)
        and box.cget("values") == ("Peru", "Portugal")
    )
    box.focus_force()
    box.update()
    box.delete(0, "end")
    box.event_generate("<Key>", keysym="p")
    window.update()
    assert box.get() == "peru" and box.selection_get() == "eru"
    box.delete(0, "end")
    box.insert(0, "Spain")
    _buttons(dialog)["Save"].invoke()
    window.update()
    assert window.service.catalog.get(1).country == "Spain"
    stored = load_preferences(window.preferences_path).suggestion_lists.get("country")
    assert stored.values == ("Peru", "Portugal", "Spain")


@pytest.fixture
def films(tmp_path) -> Path:
    folder = tmp_path / "films"
    (folder / "deep").mkdir(parents=True)
    for name in ("Alien.1979.720p.mkv", "deep/Moon.2009.mkv", "notes.txt"):
        (folder / name).write_bytes(b"x" * 3000)
    Image.new("RGB", (4, 6), "red").save(folder / "Alien.1979.720p.png")
    return folder


def test_media_import_uses_and_remembers_its_choices(window, films):
    dialog = MediaImportDialog(window)
    fits(dialog.dialog)
    with error():
        dialog.accept()
    with patch("tkinter.filedialog.askdirectory", return_value=str(films)):
        dialog.browse_folder.invoke()
    assert dialog.depth.instate(["disabled"])
    dialog.flags["recursive"].set(True)
    dialog.flags["clean_names"].set(True)
    assert dialog.depth.instate(["!disabled"])
    dialog.use_common()
    choose(dialog.boxes["pictures"][0], "Copy to the catalog folder")
    choose(dialog.boxes["duplicates"][0], "Skip titles that the catalog already has")
    dialog.fields["media_label"].set(False)
    dialog.fields["file_path"].set(True)
    dialog.depth.insert(0, "x")
    with error():
        dialog.accept()
    dialog.depth.delete(0, "end")
    dialog.accept()
    request = dialog.request
    assert [path.name for path in request.paths] == ["Alien.1979.720p.mkv", "Moon.2009.mkv"]
    with patch("tkinter.messagebox.showinfo") as info:
        window._import_media_paths(request.paths, request.choices)
    assert "Imported 1 media file(s)." in info.call_args.args[1]
    assert "Left out as duplicates: 1." in info.call_args.args[1]
    moon = load(window.path).get(4)
    assert (moon.title, moon.media_label) == ("Moon", "")
    assert moon.file_path.endswith("Moon.2009.mkv")

    again = MediaImportDialog(window)
    assert again.folder.get() == str(films) and again.flags["recursive"].get()
    assert not again.fields["media_label"].get()
    again.dialog.destroy()
    films.rename(films.with_name("moved"))
    window._preferences = load_preferences(window.preferences_path)
    gone = MediaImportDialog(window)
    assert gone.folder.get() == "" and "films" in gone.saved.note.cget("text")
    assert gone.flags["clean_names"].get()
    gone.folder.set(str(films))
    with error():
        gone.accept()
    assert gone.request is None
    gone.dialog.destroy()


def test_media_import_of_single_files_ignores_folder_choices(window, films):
    dialog = MediaImportDialog(window)
    files = [str(films / "Alien.1979.720p.mkv")]
    with patch("tkinter.filedialog.askopenfilenames", return_value=files):
        _buttons(dialog.dialog)["Choose Files..."].invoke()
    assert dialog.recursive.instate(["disabled"]) and dialog.folder.get() == "1 file(s) chosen"
    dialog.accept()
    assert dialog.request.paths == [Path(files[0])]
    saved = find_setting(window._preferences.export_settings, "media_import", "")
    assert dict(saved.values)["folder"] == ""


def test_an_empty_folder_keeps_the_dialog_open(window, tmp_path):
    (tmp_path / "empty").mkdir()
    dialog = MediaImportDialog(window)
    dialog.folder.set(str(tmp_path / "empty"))
    with patch("tkinter.messagebox.showinfo") as info:
        dialog.accept()
    info.assert_called_once()
    assert dialog.request is None and dialog.dialog.winfo_exists()
    dialog.dialog.destroy()


def _rules(window, act):
    """Open the editor and call *act* with it. The constructor waits for the window."""
    parent = tk.Toplevel(window)
    parent.update()
    failures = []

    def run():
        editor = opened[0]
        try:
            act(editor)
        except BaseException as problem:
            failures.append(problem)
        finally:
            if editor.dialog.winfo_exists():
                editor.dialog.destroy()

    opened = []
    fill = RuleEditor.fill

    def first_fill(editor, select):
        fill(editor, select)
        if not opened:
            opened.append(editor)
            window.after(100, run)

    with patch.object(RuleEditor, "fill", first_fill):
        RuleEditor(window, parent)
    parent.destroy()
    if failures:
        raise failures[0]


def test_replacements_can_be_edited_ordered_and_tested(window, tmp_path):
    def act(editor):
        fits(editor.dialog)
        assert editor.result.cget("text") == "The Matrix"
        editor.rules = [FilenameRule("b", "c")]
        editor.fill(0)
        editor.example.set("a")
        editor.add()
        editor.find.set("a")
        editor.replacement.set("b")
        assert editor.result.cget("text") == "b"
        editor.move(-1)
        assert editor.result.cget("text") == "c"
        editor.pattern.set(True)
        editor.find.set("(")
        assert "not valid" in editor.result.cget("text")
        with error():
            editor.save()
        editor.find.set("a")
        path = tmp_path / "rules.txt"
        with patch("tkinter.filedialog.asksaveasfilename", return_value=str(path)):
            editor.save_list()
        editor.remove()
        editor.reset()
        assert tuple(editor.rules) == STANDARD_RULES
        with patch("tkinter.filedialog.askopenfilename", return_value=str(path)):
            editor.open_list()
        editor.save()

    _rules(window, act)
    expected = (FilenameRule("a", "b", True), FilenameRule("b", "c"))
    assert load_preferences(window.preferences_path).filename_rules == expected


def test_import_review_places_pictures_and_remembers_the_choice(window, tmp_path):
    picture = tmp_path / "elsewhere" / "poster.png"
    picture.parent.mkdir()
    Image.new("RGB", (4, 6), "red").save(picture)
    records = {"native_supplementary_records": [{"title": "Extra", "picture_path": str(picture)}]}
    movies = [Movie(number=1, extras=records), Movie(number=9, title="Moon", picture=str(picture))]

    def review():
        return ImportReview(window, Catalog(Movie.from_dict(m.to_dict()) for m in movies), {}, None)

    dialog = review()
    fits(dialog.dialog)
    existing = dialog.choices["extras_existing"][0]
    assert str(existing.cget("state")) == "disabled"
    choose(dialog.policy_box, "Update existing and add new")
    assert str(existing.cget("state")) == "readonly"
    choose(existing, "Add the new ones")
    choose(dialog.choices["pictures"][0], "Copy to the catalog folder")
    choose(dialog.choices["extra_pictures"][0], "Store in the catalog")
    with patch("tkinter.messagebox.showinfo") as info:
        dialog.apply()
    assert info.call_args.args[1] == "Imported 2 movie(s)."
    saved = load(window.path)
    assert (tmp_path / saved.get(9).picture).is_file()
    [row] = supplementary_rows(saved.get(1))
    assert row.title == "Extra"
    [record] = saved.get(1).extras["native_supplementary_records"]
    assert record["picture_base64"]

    again = review()
    assert again.choice("pictures") == "catalog_folder"
    picture.unlink()
    (tmp_path / saved.get(9).picture).unlink()
    choose(again.policy_box, "Keep both (renumber incoming)")
    with patch("tkinter.messagebox.showinfo") as info:
        again.apply()
    assert "These pictures kept their link:" in info.call_args.args[1]


def test_csv_reading_can_have_no_headings(window, tmp_path):
    def answer():
        [dialog] = [w for w in window.winfo_children() if isinstance(w, tk.Toplevel)]
        fits(dialog)
        [box] = [
            w
            for w in _descendants(dialog)
            if isinstance(w, ttk.Checkbutton)
            and w.cget("text") == "The first row holds the headings"
        ]
        box.invoke()
        _buttons(dialog)["Continue"].invoke()

    window.after(100, answer)
    chosen = ask_csv_reading(window, "list.csv")
    assert not chosen.format.headings
    chosen.remember(window)
    path = tmp_path / "list.csv"
    path.write_text("Moon,2009\n", encoding="utf-8")
    with (
        patch("tkinter.filedialog.askopenfilename", return_value=str(path)),
        patch("amc.gui_transfer.ask_csv_reading", return_value=chosen),
        patch.object(window, "_show_import_preview") as preview,
    ):
        window.import_catalog()
    _, headers, reload = preview.call_args.args
    assert headers == {"1": "", "2": ""}
    [movie] = reload({"1": "title", "2": "year"})
    assert (movie.title, movie.year) == ("Moon", 2009)


def test_renumber_dialog_sorts_by_several_fields_and_remembers(window):
    dialog = RenumberDialog(window)
    fits(dialog.dialog)
    (first, down), (second, _), _ = dialog.controls
    choose(first, "Year")
    choose(second, "Year")
    with error():
        dialog.run()
    choose(second, "Title")
    down.set(True)
    dialog.start.delete(0, "end")
    dialog.start.insert(0, "ten")
    with error():
        dialog.run()
    dialog.start.delete(0, "end")
    dialog.start.insert(0, "10")
    dialog.run()
    assert [(m.number, m.title) for m in load(window.path)] == [
        *((10, "The Matrix"), (11, "Heat"), (12, "Alien")),
    ]
    again = RenumberDialog(window)
    assert [box.get() for box, _ in again.controls] == ["Year", "Title", "None"]
    assert again.controls[0][1].get()
    again.dialog.destroy()
    window.service.undo()
    assert [m.number for m in window.service.catalog] == [1, 2, 3]


def test_a_new_movie_can_be_filled_from_a_media_file(window, films):
    preferences, page = open_page(window, "Media files")
    page.after_add.set(True)
    preferences.accept()
    assert load_preferences(window.preferences_path).options.file_after_add
    media = str(films / "Alien.1979.720p.mkv")
    window.service.add(Movie(title="My title", media_type="Disc"))
    with patch("tkinter.filedialog.askopenfilename", return_value=""):
        window._movie_added(4)
    assert "media_path" not in load(window.path).get(4).extras
    with patch("tkinter.filedialog.askopenfilename", return_value=media):
        window._movie_added(4)
    movie = load(window.path).get(4)
    assert (movie.title, movie.media_type, movie.file_size) == ("My title", "Disc", 3000)
    assert movie.media_label == "Alien.1979.720p.mkv" and not movie.picture
    window.service.undo()
    assert load(window.path).get(4).file_size is None
    with patch("tkinter.filedialog.askopenfilename", return_value=media + ".gone"), error():
        window._movie_added(4)


def test_the_media_page_opens_the_replacements(window):
    preferences, page = open_page(window, "Media files")
    with patch("amc.gui_media_import.RuleEditor") as editor:
        _buttons(page.frame)["Edit Replacements..."].invoke()
    editor.assert_called_once_with(window, preferences.dialog)
    preferences.dialog.destroy()
