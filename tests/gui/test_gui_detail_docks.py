"""Protect the Classic AMC layout during resizing and movie navigation."""

from PIL import Image
from test_gui_display import _open_window, real_root

from amc.desktop_options import DesktopOptions
from amc.gui_editor import DetailsEditor
from amc.model import Movie
from amc.preferences import GuiPreferences, save_preferences

__all__ = ["real_root"]


def _classic(root, tmp_path):
    save_preferences(
        GuiPreferences(options=DesktopOptions(classic_amc=True)), tmp_path / "prefs.json"
    )
    window = _open_window(root, tmp_path)
    # Windows Tk otherwise caps client width at the hosted runner's work area.
    root.maxsize(1600, 1000)
    root.geometry("1200x720")
    root.update()
    window.catalog_panes.sashpos(0, 300)
    root.update()
    assert window.details_frame.winfo_width() >= 760
    window._reveal_movie_row("1")
    root.update()
    return window


def test_picture_and_extras_docks(real_root, tmp_path):
    w = _classic(real_root, tmp_path)
    path = tmp_path / "cover.png"
    for width, height in ((450, 900), (900, 450)):
        Image.new("RGB", (width, height), "blue").save(path)
        w.service.set_picture(1, path, embed=True)
        w.show_selected()
        real_root.update()
        assert w.poster.winfo_rooty() >= w.table.winfo_rooty() + w.table.winfo_height()
        fit = w.poster.fitted
        assert fit.width() < w.poster.winfo_width() and fit.height() < w.poster.winfo_height()
        assert abs(fit.width() - fit.height() * width / height) <= 1

    assert w.extra_list.winfo_ismapped() and len(w.details_tabs.tabs()) == 2
    assert w.extra_list.winfo_rootx() >= w.details_tabs.winfo_rootx() + w.details_tabs.winfo_width()
    w.catalog_panes.sashpos(0, w.catalog_panes.winfo_width() - 540)
    real_root.update()
    assert len(w.details_tabs.tabs()) == 3
    w.details_tabs.select(2)
    real_root.update()
    assert w.extra_list.winfo_ismapped()
    w.catalog_panes.sashpos(0, 300)
    real_root.update()
    assert w.extra_list.winfo_ismapped() and w.details_tabs.index("current") == 0
    w.layout.set("Poster")
    w.apply_layout()
    real_root.update()
    assert w.poster.winfo_ismapped() and not w.extra_list.winfo_ismapped()
    w.layout.set("Details")
    w.apply_layout()
    w.service.add(Movie(title="Second"))
    w.refresh(reveal=2)
    w._reveal_movie_row("2")
    real_root.update()
    assert w.poster.fitted is None and w.poster.cget("text")
    assert "Second" in w.overview.title.cget("text")


def test_inline_reflows_without_recreating_draft(real_root, tmp_path):
    w = _classic(real_root, tmp_path)
    w.overview.edit.invoke()
    real_root.update()
    editor = w.grab_current()
    assert isinstance(editor, DetailsEditor)
    year = editor.fields["year"]
    title, rating = editor.fields["translated_title"], editor.fields["rating"]
    assert (
        editor.fields["media_label"].winfo_rooty() < editor.fields["original_title"].winfo_rooty()
    )
    assert editor.fields["director"].winfo_rooty() < year.winfo_rooty()
    assert editor.fields["user_rating"].winfo_rootx() == rating.winfo_rootx()
    assert title.winfo_rooty() == rating.winfo_rooty()
    assert year.winfo_width() < editor.fields["title"].winfo_width()
    assert w.extra_list.winfo_ismapped()
    year.delete(0, "end")
    year.insert(0, "1980")
    w.catalog_panes.sashpos(0, w.catalog_panes.winfo_width() - 310)
    real_root.update()
    assert title.winfo_rooty() < rating.winfo_rooty()
    assert year.get() == "1980"
    w.catalog_panes.sashpos(0, 300)
    real_root.update()
    assert title.winfo_rooty() == rating.winfo_rooty()
    editor.save()
    assert w.service.catalog.get(1).year == 1980
