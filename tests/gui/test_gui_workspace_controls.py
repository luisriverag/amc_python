"""Desktop command routing and portable print layouts."""

import json
import tkinter as tk
from unittest.mock import patch

import pytest
from test_gui_display import (  # noqa:F401
    _buttons,
    _descendants,
    _labeled_entry,
    _labeled_widget,
    _open_window,
    _toplevels,
    real_root,
)

from amc.gui_report_layout import read_layout


def test_movie_commands(real_root, tmp_path):  # noqa:F811
    w = _open_window(real_root, tmp_path)
    w.table.selection_set("1")
    w.selection_changed()
    real_root.update()
    path = tmp_path / "trailer.mp4"
    path.touch()
    with patch("tkinter.filedialog.askopenfilename", return_value=str(path)):
        w.context_menu.invoke("Choose Linked File...")
    assert w.service.catalog.get(1).url == path.name
    with (
        patch("amc.gui_extras.open_with_default") as opened,
        patch("amc.gui_extras.sys.platform", "linux"),
    ):
        w.context_menu.invoke("Open Linked Folder")
        opened.assert_called_once_with(tmp_path)
    with (
        patch("tkinter.filedialog.askopenfilename", return_value=str(tmp_path / "other.mp4")),
        patch("tkinter.messagebox.askyesno", return_value=False),
    ):
        w.context_menu.invoke("Choose Linked File...")
    assert w.service.catalog.get(1).url == path.name
    with patch.object(w, "run_catalog_script") as script:
        w.context_menu.invoke("Get Information from Script...")
        script.assert_called_once()
    w.undo()
    assert not w.service.catalog.get(1).url
    w.show_about()
    with patch("tkinter.messagebox.showinfo") as info:
        _buttons(_toplevels(real_root)[0])["Component versions"].invoke()
        assert "SQLite" in info.call_args.args[1]


def test_workspace_toolbar(real_root, tmp_path):  # noqa:F811
    w = _open_window(real_root, tmp_path)
    buttons = w._toolbar_controls["File"]
    assert {
        "Get Information",
        "HTML Template Editor",
        "Choose Linked File",
        "AMC Script Manager",
        "Print Preview",
        "Custom Field Definitions",
    } <= buttons.keys()
    buttons["HTML"].invoke()
    assert w.layout.get() == "HTML"
    path = tmp_path / "custom.html"
    path.write_text("<p>Test preview</p>")
    w.html_preview_template = str(path)
    w.view_menu.invoke("Edit Preview Template...")
    assert any(
        isinstance(c, tk.Text) and "Test preview" in c.get("1.0", "end")
        for c in _descendants(_toplevels(real_root)[0])
    )


def test_report_transfer(real_root, tmp_path):  # noqa:F811
    w = _open_window(real_root, tmp_path)
    w.print_preview()
    dialog = _toplevels(real_root)[0]
    buttons = _buttons(dialog)
    buttons["Add"].invoke()
    buttons["Format…"].invoke()
    panel = _toplevels(dialog)[0]
    _labeled_widget(panel, "Column heading").insert(0, "Film")
    _buttons(panel)["Apply"].invoke()
    buttons["Report designer"].invoke()
    panel = _toplevels(dialog)[0]
    _buttons(panel)["Apply"].invoke()
    target = tmp_path / "layout.json"
    with (
        patch("tkinter.filedialog.asksaveasfilename", return_value=str(target)),
        patch("tkinter.filedialog.askopenfilename", return_value=str(target)),
        patch("tkinter.messagebox.showerror") as error,
    ):
        buttons["Save layout"].invoke()
        error.assert_not_called()
        data = json.loads(target.read_text())
        assert data["values"]["report_field1_label"] == "Film"
        data["values"].update(
            report_field1="director",
            report_field1_align="right",
            report_field1_width="7",
            page_header="Library",
            layout="cards",
        )
        target.write_text(json.dumps(data))
        buttons["Load layout"].invoke()
        error.assert_not_called()
        assert _labeled_widget(dialog, "Page header").get() == "Library"
        buttons["Save layout"].invoke()
        saved = json.loads(target.read_text())["values"]
        for key in ("report_field1", "report_field1_align", "report_field1_width", "layout"):
            assert saved[key] == data["values"][key]
        target.write_text(
            '{"kind":"report","values":{"report_field1":"custom:missing","page_header":"wrong"}}'
        )
        buttons["Load layout"].invoke()
        error.assert_called_once()
        assert _labeled_widget(dialog, "Page header").get() == "Library"


@pytest.mark.parametrize(
    "values",
    [
        {"layout": []},
        {"report_field1": "nope"},
        {"covers": "1"},
        {"heading": "\ud800"},
        {"page_footer": "x" * 140000},
    ],
)
def test_bad_layout(tmp_path, values):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(dict(kind="report", values=values)))
    with pytest.raises(ValueError):
        read_layout(path, ["title"])


def test_lookup_after_add(real_root, tmp_path):  # noqa:F811
    w = _open_window(real_root, tmp_path)
    w.table.selection_remove(*w.table.selection())
    w.selection_changed()
    real_root.update()
    with patch.object(w, "run_catalog_script") as script:
        w.context_menu.invoke("Get Information from Script...")
        dialog = _toplevels(real_root)[0]
        script.assert_not_called()
        _labeled_entry(dialog, "Title").insert(0, "Beta")
        _buttons(dialog)["Save"].invoke()
        script.assert_called_once()
        assert [movie.title for movie in w.selected_movies()] == ["Beta"]


def test_print_output_buttons_stay_visible(real_root, tmp_path):  # noqa:F811
    real_root.tk.call("tk", "scaling", 2 * 96 / 72)
    w = _open_window(real_root, tmp_path)
    w.print_preview()
    dialog = _toplevels(real_root)[0]
    dialog.geometry("900x600")
    real_root.update()
    for name in ("Save and Preview", "Export to RTF"):
        button = _buttons(dialog)[name]
        assert button.winfo_ismapped()
        assert button.winfo_rooty() + button.winfo_height() <= dialog.winfo_rooty() + 600
    canvas = next(c for c in _descendants(dialog) if isinstance(c, tk.Canvas))
    assert canvas.yview()[1] < 1
    _buttons(dialog)["Format…"].focus_force()
    real_root.update()
    assert canvas.yview()[0] > 0
