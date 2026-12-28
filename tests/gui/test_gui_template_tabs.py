"""Desktop template drafts, legacy file tags and independent picture numbering."""

from unittest.mock import patch

from test_gui_display import _buttons, _open_window, _toplevels, real_root  # noqa:F401

from amc.gui_export_html import HtmlTemplateDialog
from amc.gui_picture_files import PictureExporter
from amc.html_template import TemplateDraft
from amc.model import Movie
from amc.supplementary import SupplementaryRow
from amc.template_editor import TemplateEditor, insert_tag

TAGS = (
    "$$FILENAME",
    "$$FILEPATH",
    "$$ITEM_FILEINDIV",
    "$$ITEM_PICTUREFILENAME",
    "$$ITEM_PICTUREFILENAME_NP",
    "$$ITEM_EXTRA_PICFILENAME",
    "$$ITEM_EXTRA_PICFILENAME_NP",
)


def test_file_tags_line_numbers_and_insert(real_root, tmp_path):  # noqa:F811
    window = _open_window(real_root, tmp_path)
    movie = Movie(
        2,
        title="Second",
        picture="posters/cover.png",
        extras={
            "native_supplementary_records": [{"title": "photo", "picture_path": "extras/still.jpg"}]
        },
    )
    editor = TemplateEditor(window, movie)
    source = editor.source
    editor.dialog.update()
    assert editor.lines.find_all()
    assert set(TAGS).issubset(set(editor.picker.cget("values")))
    source.tag_add("sel", "1.0", "1.end")
    insert_tag(source, "$$FILENAME")
    assert source.get("1.0", "1.end") == "$$FILENAME"
    source.edit_undo()
    assert editor.text() == editor.saved
    source.delete("1.0", "end")
    source.insert(
        "1.0", "|".join(TAGS[:5]) + "|$$ITEM_EXTRA_BEGIN" + "|".join(TAGS[5:]) + "$$ITEM_EXTRA_END"
    )
    assert (
        "catalog.json|catalog.json|2.html|cover.png|cover.png|still.jpg|still.jpg"
        in editor.render()
    )
    with patch("tkinter.messagebox.askyesno", return_value=True):
        editor.close()


def test_inline_sources_export_selected_and_both(real_root, tmp_path):  # noqa:F811
    w = _open_window(real_root, tmp_path)
    w.service.add(Movie(title="Second"))
    target = tmp_path / "site" / "index.html"
    full = tmp_path / "list.html"
    full.write_text("$$FILEPATH|$$FILENAME|$$ITEM_BEGIN$$ITEM_FILEINDIV $$ITEM_END")
    dialog = HtmlTemplateDialog(w, str(target))
    dialog.full_template.set(str(full))
    dialog.load_draft(True)
    dialog.individual_filename.set("movie-{number:03d}.html")
    assert "movie-001.html" in dialog.example.cget("text")
    dialog.new_draft(False)
    dialog.drafts[False].insert("end", "!!")
    dialog.include_path.set(True)
    real_root.update()
    with patch("tkinter.messagebox.showinfo"), patch("tkinter.messagebox.showerror") as error:
        dialog.export_tabs(False)
        error.assert_not_called()
        assert not target.exists()
        assert "Alien" in (target.parent / "movie-001.html").read_text()
        assert (target.parent / "movie-002.html").read_text().endswith("!!")
        assert dialog.dialog.winfo_exists()
        dialog.export_tabs(True)
        error.assert_not_called()
        expected = str(w.path.resolve()) + "|catalog.json|movie-001.html movie-002.html "
        assert target.read_text() == expected
    with patch("tkinter.messagebox.askyesno", return_value=False):
        dialog.cancel()
        assert dialog.dialog.winfo_exists()
    with patch("tkinter.filedialog.asksaveasfilename", return_value=str(tmp_path / "one.html")):
        dialog.save_draft(False)
    assert (tmp_path / "one.html").read_text().endswith("!!")
    dialog.cancel()
    assert full.read_text().startswith("$$FILEPATH")
    assert "!!" not in w.preferences_path.read_text()


def test_invalid_pattern_and_original_protection(real_root, tmp_path):  # noqa:F811
    w = _open_window(real_root, tmp_path)
    index = tmp_path / "index.html"
    index.write_text("original")
    dialog = HtmlTemplateDialog(w, str(index))
    dialog.set_draft(True, TemplateDraft("Catalog", index))
    dialog.set_draft(False, TemplateDraft("$$ITEM_YEAR"))
    with patch("tkinter.messagebox.showerror") as error:
        for bad in ("../{number}.html", "{number:999999999d}.html", "{number}.exe"):
            dialog.individual_filename.set(bad)
            dialog.export_tabs(True)
        dialog.individual_filename.set("{number}.html")
        dialog.export_tabs(True)
        assert error.call_count == 4
    assert index.read_text() == "original" and not (tmp_path / "1.html").exists()
    dialog.cancel()


def test_independent_picture_number_padding(real_root, tmp_path):  # noqa:F811
    window = _open_window(real_root, tmp_path)
    ui = PictureExporter(window)
    fields = ui.names
    fields.zeros.set(True)
    fields.extra_zeros.set(False)
    options = fields.values()
    row = SupplementaryRow("Picture", "", "", 0)

    def stem():
        return fields.read().stem(
            Movie(4, title="Movie"),
            row,
            1,
            original="a",
            catalog="a",
            export="b",
            last_movie=300,
            last_extra=12,
            metadata={},
        )

    assert stem() == "004_1"
    fields.apply({**options, "zeros": "0", "extra_zeros": "1"})
    assert stem() == "4_01"
    del options["extra_zeros"]
    fields.apply(options)
    assert stem() == "004_01"


def test_editor_exports_unsaved_movie_page(real_root, tmp_path):  # noqa:F811
    window = _open_window(real_root, tmp_path)
    editor = TemplateEditor(window, Movie(1, title="Alien"))
    editor.source.delete("1.0", "end")
    editor.source.insert("1.0", "Unsaved $$ITEM_NUMBER")
    target = tmp_path / "output" / "index.html"
    with patch("tkinter.filedialog.asksaveasfilename", return_value=str(target)):
        editor.export_site()
    site = next(t for t in _toplevels(real_root) if t.title() == "Export HTML template")
    with patch("tkinter.messagebox.showinfo"), patch("tkinter.messagebox.showerror") as error:
        _buttons(site)["Export..."].invoke()
        error.assert_not_called()
    page = target.with_name("1.html")
    assert page.read_text() == "Unsaved 1"
    assert not target.exists()
    assert editor.text() == "Unsaved $$ITEM_NUMBER"
    with patch("tkinter.messagebox.askyesno", return_value=True):
        editor.close()


def test_separate_extra_picture_limits(real_root, tmp_path):  # noqa:F811
    import base64

    from PIL import Image
    from test_gui_display import _png_bytes

    w = _open_window(real_root, tmp_path)
    sample = _png_bytes((100, 100))
    (tmp_path / "poster.png").write_bytes(sample)
    picture = {
        "title": "Still",
        "picture_path": ".png",
        "picture_base64": base64.b64encode(sample).decode(),
    }
    w.service.add(
        Movie(
            title="Second", picture="poster.png", extras={"native_supplementary_records": [picture]}
        )
    )
    template = tmp_path / "source.html"
    template.write_text(
        "$$ITEM_BEGIN$$ITEM_PICTURE$$ITEM_EXTRA_BEGIN$$ITEM_EXTRA_PICTURE$$ITEM_EXTRA_END$$ITEM_END"
    )
    target = tmp_path / "site" / "list.html"
    dialog = HtmlTemplateDialog(w, str(target))
    dialog.full_template.set(str(template))
    dialog.copy_pictures.set(True)
    dialog.extra_pictures.set(True)
    dialog.max_width.set("60")
    assert dialog.extra_limits() is None
    dialog.extra_height.set("25")
    settings = dialog.values()
    dialog.extra_height.set("")
    dialog.apply(settings)
    assert dialog.extra_limits() == (None, 25)
    with patch("tkinter.messagebox.showinfo"), patch("tkinter.messagebox.showerror") as error:
        dialog.accept()
        error.assert_not_called()
    with (
        Image.open(target.parent / "pictures" / "poster.png") as poster,
        Image.open(target.parent / "pictures" / "movie-2-extra-1.png") as extra,
    ):
        assert poster.size == (60, 60) and extra.size == (25, 25)
    assert (tmp_path / "poster.png").read_bytes() == sample


def test_html_export_actions_at_large_scale(real_root, tmp_path):  # noqa:F811
    import tkinter as tk

    real_root.tk.call("tk", "scaling", 2 * 96 / 72)
    w = _open_window(real_root, tmp_path)
    dialog = HtmlTemplateDialog(w, str(tmp_path / "index.html")).dialog
    dialog.geometry("900x600")
    real_root.update()
    canvas = next(c for c in dialog.winfo_children() if isinstance(c, tk.Canvas))
    assert canvas.yview()[1] < 1 and canvas.xview()[1] < 1
    for label in ("Export...", "Cancel", "Help"):
        button = _buttons(dialog)[label]
        assert button.winfo_ismapped()
        assert (
            button.winfo_rooty() + button.winfo_height()
            <= dialog.winfo_rooty() + dialog.winfo_height()
        )
