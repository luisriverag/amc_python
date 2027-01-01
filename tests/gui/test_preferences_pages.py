"""The Preferences window and the choices it changes, on a real display."""

from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest

from amc import gui_preferences, proxy
from amc.catalog import Catalog
from amc.desktop_options import DesktopOptions
from amc.folders import FolderRule, FolderSettings
from amc.gui import CatalogWindow
from amc.gui_folders import pick
from amc.gui_preferences import PAGES, PreferencesWindow, proxy_ready
from amc.gui_statistics import StatisticsWindow
from amc.model import Movie
from amc.preferences import load_preferences
from amc.storage import save


@pytest.fixture
def window(tmp_path: Path):
    try:
        root = tk.Tk()
    except tk.TclError as error:
        pytest.skip(f"no Tk display available: {error}")
    root.geometry("900x600")
    result = CatalogWindow(root, tmp_path / "catalog.json", preferences_path=tmp_path / "p.json")
    yield result
    root.destroy()
    proxy.configure(None)
    proxy.set_password("")


def _page(preferences: PreferencesWindow, title: str):
    index = [kind.title for kind in PAGES].index(title)
    preferences.open(index)
    preferences.dialog.update()
    return preferences.pages[index]


def _use(window: CatalogWindow, **changes: object) -> None:
    window._set_options(**changes)
    window._use_preferences()


def test_every_page_fits_and_can_be_reached_with_the_keyboard(window: CatalogWindow):
    for language in ("en", "es", "fr"):
        window._preferences = replace(window._preferences, language=language)
        preferences = PreferencesWindow(window)
        dialog = preferences.dialog
        dialog.update()
        assert dialog.winfo_reqwidth() <= 1000
        assert dialog.winfo_reqheight() <= 620
        shown = []
        for _ in PAGES:
            dialog.update()
            shown.append([page.frame.winfo_ismapped() for page in preferences.pages].index(1))
            preferences.page_list.focus_force()
            dialog.update()
            preferences.page_list.event_generate("<Control-Next>")
            dialog.update()
        assert shown == list(range(len(PAGES)))
        dialog.destroy()


def test_saving_updates_the_service_and_the_file(window: CatalogWindow, tmp_path: Path):
    preferences = PreferencesWindow(window)
    general = _page(preferences, "General")
    general.limit.set("250")
    general.language.choose("es")
    general.confirm_undo.set(True)
    catalogs = _page(preferences, "Catalogs")
    catalogs.backups.set("4")
    catalogs.start.set("last")
    pictures = _page(preferences, "Movies and pictures")
    pictures.sides[0].set("640")

    with patch.object(gui_preferences.messagebox, "showerror") as showerror:
        preferences.save_button.invoke()

    showerror.assert_not_called()
    assert not preferences.dialog.winfo_exists()
    assert window.service.history_limit == 250
    assert window.service.backup_limit == window._preferences.backup_limit == 4
    assert window.service.picture_job is not None
    assert window.service.picture_job.max_width == 640
    stored = load_preferences(tmp_path / "p.json")
    assert stored.language == "es"
    assert stored.reopen_last
    assert stored.options.confirm_undo
    assert stored.history_limit == 250


@pytest.mark.parametrize(
    ("title", "change"),
    [
        ("General", lambda page: page.limit.set("0")),
        ("Catalogs", lambda page: page.recent.set("many")),
        ("Catalogs", lambda page: page.start.set("chosen")),
        ("Movies and pictures", lambda page: page.sides[1].set("-3")),
        ("Folders", lambda page: page.rows["scripts"][0].choose("fixed")),
        ("Network and scripts", lambda page: page.mode.set("manual")),
    ],
)
def test_a_wrong_value_keeps_the_window_open_and_changes_nothing(
    window: CatalogWindow, title: str, change
):
    before = window._preferences
    preferences = PreferencesWindow(window)
    change(_page(preferences, title))
    preferences.open(1 if title == "General" else 0)

    with patch.object(gui_preferences.messagebox, "showerror") as showerror:
        preferences.save_button.invoke()

    showerror.assert_called_once()
    assert window._preferences == before
    chosen = preferences.page_list.curselection()[0]
    assert PAGES[chosen].title == title
    preferences.dialog.destroy()


def test_recent_catalogs_can_be_cleared_without_deleting_files(
    window: CatalogWindow, tmp_path: Path
):
    other = tmp_path / "other.json"
    save(Catalog(), other)
    window._preferences = replace(window._preferences, recent_catalogs=(str(other),))
    window._refresh_recent_catalogs()
    preferences = PreferencesWindow(window)
    _page(preferences, "Catalogs").clear_button.invoke()
    preferences.save_button.invoke()
    assert window._preferences.recent_catalogs == ()
    assert other.exists()
    assert window.recent_catalog_menu.index("end") == 0


def test_a_password_is_used_but_never_saved(window: CatalogWindow, tmp_path: Path):
    preferences = PreferencesWindow(window)
    page = _page(preferences, "Network and scripts")
    page.mode.set("manual")
    page.host.set("proxy.example")
    page.port.set("3128")
    page.user.set("ann")
    page.password.set("s3cret-word")
    preferences.save_button.invoke()

    assert proxy.current().host == "proxy.example"
    assert proxy.find_password() == "s3cret-word"
    for file in tmp_path.rglob("*"):
        if file.is_file():
            assert b"s3cret-word" not in file.read_bytes()

    # Another server must not get the password of this one.
    preferences = PreferencesWindow(window)
    _page(preferences, "Network and scripts").host.set("other.example")
    preferences.save_button.invoke()
    assert proxy.needs_password()


def test_a_missing_password_is_asked_once(window: CatalogWindow):
    assert proxy_ready(window)
    proxy.configure(proxy.ProxySettings("manual", "proxy.example", 3128, "ann"))
    with patch.object(gui_preferences.simpledialog, "askstring", return_value=None):
        assert not proxy_ready(window)
    with patch.object(gui_preferences.simpledialog, "askstring", return_value="x") as ask:
        assert proxy_ready(window)
        assert proxy_ready(window)
    ask.assert_called_once()


def test_file_windows_start_in_the_last_folder(window: CatalogWindow, tmp_path: Path):
    window._preferences = replace(
        window._preferences, folders=FolderSettings((("scripts", FolderRule("last")),))
    )
    folder = tmp_path / "scripts"
    folder.mkdir()
    asked = []

    def ask(**options: object) -> str:
        asked.append(options.get("initialdir"))
        return str(folder / "a.ifs")

    pick(window, "scripts", ask)
    pick(window, "scripts", ask)
    pick(window, "pictures", ask)
    assert asked == [None, str(folder), None]
    assert load_preferences(tmp_path / "p.json").folders == window._preferences.folders


def _new_movie(window: CatalogWindow) -> int | None:
    with patch.object(window, "_dialog") as dialog:
        window.add()
    return dialog.call_args.args[0].number if dialog.called else None


def test_numbers_of_new_movies(window: CatalogWindow):
    for title in ("One", "Two", "Three"):
        window.service.add(Movie(title=title))
    window.service.remove(2)
    assert _new_movie(window) == 0
    _use(window, first_free_number=True)
    assert _new_movie(window) == 2
    _use(window, ask_number=True, first_free_number=False)
    with patch("amc.gui_commands.ask_number", return_value=(9, False)) as ask:
        assert _new_movie(window) == 9
    assert ask.call_args.kwargs["initialvalue"] == 4
    with patch("amc.gui_commands.ask_number", return_value=None):
        assert _new_movie(window) is None


def test_a_new_movie_can_open_the_script_manager(window: CatalogWindow):
    movie = window.service.add(Movie(title="Moon"))
    window.refresh()
    with patch.object(window, "run_catalog_script") as run:
        window._movie_added(movie.number)
        run.assert_not_called()
        _use(window, script_after_add=True)
        window._movie_added(movie.number)
    run.assert_called_once_with(lookup=True)


@pytest.mark.parametrize(
    ("action", "method"),
    [("edit", "edit"), ("picture", "view_picture"), ("media", "open_media"), ("none", "")],
)
def test_double_click_does_what_was_chosen(window: CatalogWindow, action: str, method: str):
    movie = window.service.add(Movie(title="Moon"))
    window.refresh()
    window.table.selection_set(str(movie.number))
    _use(window, double_click=action)
    names = ("edit", "view_picture", "open_media")
    with (
        patch.object(window, "edit") as edit,
        patch.object(window, "view_picture") as view,
        patch.object(window, "open_media") as media,
    ):
        window._double_click()
    called = [name for name, mock in zip(names, (edit, view, media), strict=True) if mock.called]
    assert called == ([method] if method else [])


def test_questions_before_removing_and_undoing(window: CatalogWindow):
    movie = window.service.add(Movie(title="Moon"))
    window.refresh()
    window.table.selection_set(str(movie.number))
    _use(window, confirm_remove=False, confirm_undo=True)
    with patch("amc.gui.messagebox.askyesno", return_value=False) as ask:
        window.remove()
        ask.assert_not_called()
        assert not list(window.service.catalog)
        window.undo()
        assert not list(window.service.catalog)
        ask.return_value = True
        window.undo()
    assert len(list(window.service.catalog)) == 1


def test_whole_ratings_change_only_what_is_shown(window: CatalogWindow):
    movie = window.service.add(Movie(title="Moon", rating=7.9))
    assert window._shown_rating(movie) == 7.9
    _use(window, whole_ratings=True)
    assert window._shown_rating(movie) == 7
    assert window.service.catalog.get(movie.number).rating == 7.9


def test_statistics_open_with_the_last_choices(window: CatalogWindow):
    window.service.add(Movie(title="Moon", year=2009))
    first = StatisticsWindow(window)
    first.dialog.update()
    assert window._preferences.options == DesktopOptions()
    first.field_list.selection_clear(0, "end")
    first.field_list.selection_set(2)
    first.chart.current(1)
    first.group.set(False)
    first.changed()
    first.dialog.destroy()
    again = StatisticsWindow(window)
    again.dialog.update()
    assert again.field_list.curselection() == (2,)
    assert again.chart.current() == 1
    assert not again.group.get()
    again.dialog.destroy()


def test_natural_sort_preference_refreshes_open_list(window: CatalogWindow, tmp_path: Path):
    from amc.title_display import STANDARD, use_title_style

    window.service.add_many([Movie(title="Episode 10"), Movie(title="Episode 2")])
    window.sort_field = "title"
    window.sort_reverse = False
    window.refresh()
    assert window.table.get_children() == ("1", "2")
    preferences = PreferencesWindow(window)
    titles = _page(preferences, "Displayed title")
    titles.natural_sort.set(True)
    try:
        preferences.save_button.invoke()
        assert window.table.get_children() == ("2", "1")
        assert load_preferences(tmp_path / "p.json").title_style.natural_sort
    finally:
        use_title_style(STANDARD)


def test_star_vintage_in_statistics(window):
    window.service.add_many(
        [Movie(title="A", year=2000, rating=8.5), Movie(title="B", year=2000, rating=8.2)]
    )
    view = StatisticsWindow(window)
    view.dialog.update()
    view.field_list.selection_clear(0, "end")
    view.field_list.selection_set(
        view.field_list.get(0, "end").index("Star Vintage (IMDb rating by year)")
    )
    view.changed()
    assert len(view.drawing.shapes) == 1 and view.rows[1][1] == "2"
    view.group_box.invoke()
    assert len(view.drawing.shapes) == 2
    assert window._preferences.options.chart_field == "star_vintage"
    view.chart.set("Bars")
    view.changed()
    segments = [shape for shape in view.drawing.shapes if shape.hint]
    assert len(segments) == 2 and segments[0].box[2] == segments[1].box[0]
    assert "2000 · 8.2" in segments[0].hint
    view.dialog.destroy()
