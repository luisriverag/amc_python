"""Classic AMC command paths share action state and customized shortcuts."""

from unittest.mock import patch

from test_gui_display import _menu_labels, _open_window, _press_key, real_root

from amc.desktop_options import DesktopOptions
from amc.gui_shortcuts import command_name, window_keys
from amc.preferences import GuiPreferences, load_preferences, save_preferences
from amc.shortcuts import WINDOW_COMMANDS, owner

__all__ = ["real_root"]


def _classic(root, tmp_path, **options):
    save_preferences(
        GuiPreferences(options=DesktopOptions(classic_amc=True), **options), tmp_path / "prefs.json"
    )
    return _open_window(root, tmp_path)


def _branch(parent, label):
    return parent.nametowidget(parent.entrycget(label, "menu"))


def test_menu_order_popup_and_four_levels(real_root, tmp_path):
    w = _classic(real_root, tmp_path)
    assert _menu_labels(w.menubar) == ["File", "Movie", "Display", "Tools", "Help"]
    movie = _branch(w.menubar, "Movie")
    assert _menu_labels(movie)[:6] == [
        "Add...",
        "Delete",
        "Find...",
        "Random",
        "---",
        "Change number...",
    ]
    assert _menu_labels(w.context_menu)[:5] == [
        "Add...",
        "Delete",
        "Change number...",
        "Get information",
        "Search on internet",
    ]
    assert _menu_labels(_branch(w.context_menu, "Selected movies"))[:2] == ["Check", "Uncheck"]
    assert _menu_labels(_branch(w.context_menu, "Select"))[:4] == [
        "Whole group",
        "---",
        "Checked",
        "Unchecked",
    ]
    for parent, direction in ((w.view_menu, "Down"), (w.context_menu, "Up")):
        fmt = _branch(parent, "Groups formatting")
        fmt.invoke("Numbers in steps of 10")
        rounding = _branch(fmt, "Kind of rounding")
        assert _menu_labels(rounding) == ["Round down", "Round to nearest", "Round up"]
        rounding.invoke("Round " + direction.lower())
        options = load_preferences(w.preferences_path).group_options
        assert options.format == "10" and options.rounding == direction.lower()
        for menu_name in ("Sort by", "Group by"):
            menu = _branch(parent, menu_name)
            menu.tk.call(menu.cget("postcommand"))
            menu.invoke("Year")
        assert w.sort_field == "year" and w.group_field.get() == "Year"
    w.table.selection_remove(*w.table.selection())
    w.update_action_states()
    for menu in (movie, w.context_menu):
        assert menu.entrycget("Delete", "state") == "disabled"
        assert _branch(menu, "Get information").entrycget("From files...", "state") == "disabled"
    movie.invoke("Display extras")
    assert not load_preferences(w.preferences_path).options.classic_extras
    assert not w.extras_dock.frame.winfo_manager()
    assert str(w.extras_dock.content) not in w.details_tabs.tabs()
    movie.invoke("Display extras")
    assert load_preferences(w.preferences_path).options.classic_extras


def test_classic_keys_and_saved_override(real_root, tmp_path):
    w = _classic(real_root, tmp_path, keys=(("Edit/Find", ("F8",)),))
    keys = window_keys(w)
    assert owner("F8", keys) == "Edit/Find"
    assert owner("Mod+N", keys) == "File/New Catalog"
    assert owner("F11", keys) == "View/Stretch List"
    assert owner("F6", keys) == "Movie/Get Information from Script"
    assert owner("F7", keys) == "Movie/Get information/From files"
    assert command_name(w, "Edit/Add Movie") == "Movie → Add"
    assert not {
        name
        for name, bindings in keys.items()
        if bindings and name not in WINDOW_COMMANDS and name not in w._key_entries
    }
    w.table.selection_set("1")
    w.update_action_states()
    with patch("amc.gui_media_import.fill_from_file") as fill:
        _press_key(real_root, w.table, "<F7>")
        fill.assert_called_once_with(w, 1)
    _press_key(real_root, w.table, "<Shift-F4>")
    assert w.layout.get() == "Table"


def test_installed_templates_and_file_path_do_not_replace_url(real_root, tmp_path):
    w = _classic(real_root, tmp_path)
    w.table.selection_set("1")
    w.update_action_states()
    movie = _branch(w.menubar, "Movie")
    with patch("amc.gui_commands._ask_linked_file", return_value="Alien.mkv"):
        _branch(movie, "File Path").invoke("Browse...")
    saved = w.service.catalog.get(1)
    assert saved.file_path == "Alien.mkv" and not saved.url
    folder = tmp_path / "Template"
    folder.mkdir()
    template = folder / "Card.html"
    template.write_text("<p>$$ITEM_TITLE</p>", encoding="utf-8")
    menu = _branch(w.view_menu, "Select HTML")
    menu.tk.call(menu.cget("postcommand"))
    menu.tk.call(menu.cget("postcommand"))
    assert _menu_labels(menu)[2] == "Edit Preview Template..."
    assert _menu_labels(menu)[-1] == "Card.html"
    with patch("amc.gui_commands.display_html") as display:
        menu.invoke("Card.html")
        display.assert_called_once_with(w)
    assert load_preferences(w.preferences_path).html_preview_template == str(template)
