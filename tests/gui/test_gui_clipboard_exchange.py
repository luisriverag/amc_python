"""AMC 4.2 single-record exchange and reviewed multi-movie pastes."""

import ctypes
import struct
from tkinter import ttk
from unittest.mock import MagicMock, patch

import pytest
from test_gui_display import _buttons, _descendants, _open_window, _toplevels, real_root

from amc.custom_fields import editable_custom_fields, with_custom_values
from amc.model import Movie
from amc.movie_clipboard import _read_windows_bytes, expand_links
from amc.native import (
    CLIPBOARD_LIMIT,
    CorruptCatalogError,
    decode_clipboard_movie,
    encode_clipboard_movie,
)
from amc.review import paste_fields_window
from amc.supplementary import paste_extras, supplementary_rows

__all__ = ["real_root"]


def test_standalone_record():
    # AMC 4.2 standalone stream has no catalog header. Each field includes its tag.
    raw = (
        struct.pack("<11i?", 1, 0, 0, -1, -1, -1, -1, -1, -1, -1, 0, False)
        + bytes(16)
        + struct.pack("<i", 4)
        + b"Test"
        + bytes(22 * 4)
        + struct.pack("<ii", 1, 5)
        + b"Shelf"
        + struct.pack("<i", 1)
        + b"A"
        + bytes(4)
    )
    assert encode_clipboard_movie(Movie(1, title="Test"), {"Shelf": "A"}) == raw
    movie = decode_clipboard_movie(raw)
    assert movie.original_title == "Test"
    assert movie.extras["native_custom_values"] == [{"tag": "Shelf", "value": "A"}]
    with pytest.raises(CorruptCatalogError):
        decode_clipboard_movie(raw[:-2])
    with pytest.raises(CorruptCatalogError):
        decode_clipboard_movie(raw[:-22] + struct.pack("<i", 2) + raw[-18:-4] * 2 + bytes(4))


def test_windows_handles():
    win = MagicMock()
    buffer = ctypes.create_string_buffer(b"data")
    kernel = win.kernel32
    kernel.GlobalLock.return_value = ctypes.addressof(buffer)
    kernel.GlobalSize.return_value = 4
    with patch.object(ctypes, "windll", win, create=True):
        assert _read_windows_bytes(9, 11) == b"data"
        kernel.GlobalUnlock.assert_called_once()
        kernel.GlobalSize.return_value = CLIPBOARD_LIMIT + 1
        assert not _read_windows_bytes(9, 11)
        kernel.GlobalLock.assert_called_once()
        assert win.user32.CloseClipboard.call_count == 2


def test_links(tmp_path):
    movie = paste_extras(
        Movie(1, title="Film", picture="cover.jpg"),
        [{"title": "Map", "picture_path": "pics/map.png"}],
        xml=False,
    )
    moved = expand_links(movie, tmp_path)
    assert moved.picture == str(tmp_path / "cover.jpg")
    assert supplementary_rows(moved)[0].picture == str(tmp_path / "pics/map.png")
    assert supplementary_rows(movie)[0].picture == "pics/map.png"


def test_selected_fields_and_extras(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    service = w.service
    service.add_custom_field_definition(
        namespace="native", tag="Shelf", label="Shelf", field_type="ftString"
    )
    source = with_custom_values(service.catalog.get(1), service.catalog.metadata, {"Shelf": "A"})
    service.replace(1, paste_extras(source, [{"title": "Map"}], xml=False))
    service.add_many([Movie(title="B"), Movie(title="C")])
    w.refresh()
    w.table.selection_set("1")
    w.selection_changed()
    w.copy_movies()
    w.table.selection_set("2", "3")
    w.selection_changed()
    paste_fields_window(w)
    real_root.update()
    dialog = _toplevels(w)[-1]
    tree = next(t for t in _descendants(dialog) if isinstance(t, ttk.Treeview))
    tree.selection_set(
        [
            i
            for i in tree.get_children()
            if tree.item(i, "values")[0] == "2"
            and tree.item(i, "values")[1] in ("custom:Shelf", "Extra #1")
        ]
    )
    _buttons(dialog)["Select matching fields"].invoke()
    assert len(tree.selection()) == 4
    with (
        patch("tkinter.messagebox.askokcancel", return_value=True),
        patch("tkinter.messagebox.showerror") as error,
    ):
        _buttons(dialog)["Apply Selected"].invoke()
        error.assert_not_called()
    for number in (2, 3):
        target = service.catalog.get(number)
        assert editable_custom_fields(target, service.catalog.metadata)[0].value == "A"
        assert supplementary_rows(target)[0].title == "Map"
        assert target.title in ("B", "C")
    service.undo()
    assert not supplementary_rows(service.catalog.get(2))
    assert not supplementary_rows(service.catalog.get(3))


def test_external_paste_preserves_private_copy_and_protected_fields(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.table.selection_set("1")
    w.selection_changed()
    w.copy_movies()
    private = w._clipboard[0]
    movie = paste_extras(
        Movie(
            8,
            title="External",
            director="Director",
            borrower="Reader",
            checked=True,
            picture="poster.jpg",
        ),
        [{"title": "External extra", "picture_path": "remote.jpg"}],
        xml=False,
    )
    paste_fields_window(w, external=decode_clipboard_movie(encode_clipboard_movie(movie, {})))
    dialog = _toplevels(w)[-1]
    tree = next(t for t in _descendants(dialog) if isinstance(t, ttk.Treeview))
    fields = {tree.item(i, "values")[1]: i for i in tree.get_children()}
    assert {"number", "checked", "borrower", "picture", "extras"}.isdisjoint(fields)
    tree.selection_set(fields["director"], fields["Extra #1"])
    with (
        patch("tkinter.messagebox.askokcancel", return_value=True),
        patch("tkinter.messagebox.showerror") as error,
    ):
        _buttons(dialog)["Apply Selected"].invoke()
        error.assert_not_called()
    target = w.service.catalog.get(1)
    assert target.director == "Director"
    assert not supplementary_rows(target)[0].picture
    assert target.title == private.title and target.borrower == private.borrower
    assert w._clipboard == [private]


def test_system_artwork_is_checked_and_rebased(real_root, tmp_path):
    from base64 import b64encode
    from io import BytesIO

    from PIL import Image

    w = _open_window(real_root, tmp_path)
    w.table.selection_set("1")
    stream = BytesIO()
    Image.new("RGB", (4, 3), "blue").save(stream, "PNG")
    encoded = b64encode(stream.getvalue()).decode("ascii")
    source = paste_extras(
        Movie(8, title="New", picture="../bad", extras={"native_picture_base64": encoded}),
        [{"title": "Map", "picture_path": "../remote", "picture_base64": encoded}],
        xml=False,
    )
    paste_fields_window(w, external=source)
    panel = _toplevels(w)[-1]
    tree = next(c for c in _descendants(panel) if isinstance(c, ttk.Treeview))
    tree.selection_set(tree.get_children()[0])
    _buttons(panel)["Select whole movie"].invoke()
    assert len(tree.selection()) == len(tree.get_children())
    with (
        patch("tkinter.messagebox.askokcancel", return_value=True),
        patch("tkinter.messagebox.showerror") as error,
    ):
        _buttons(panel)["Apply Selected"].invoke()
        error.assert_not_called()
    target = w.service.catalog.get(1)
    assert target.picture == "picture.png"
    assert target.extras["native_picture_base64"] == encoded
    extra = target.extras["native_supplementary_records"][0]
    assert extra["picture_base64"] == encoded and extra["picture_path"] == "picture.png"
    w.service.undo()
    assert not supplementary_rows(w.service.catalog.get(1))


def test_review_replace_extras_and_remove_cover(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    target = paste_extras(
        Movie(1, title="Target", picture="old.jpg"), [{"title": "Old"}], xml=False
    )
    w.service.replace(1, target)
    w.refresh()
    w.table.selection_set("1")
    source = paste_extras(Movie(2, title="Source", director="Lee"), [{"title": "New"}], xml=False)
    paste_fields_window(w, external=source)
    dialog = _toplevels(w)[-1]
    tree = next(c for c in _descendants(dialog) if isinstance(c, ttk.Treeview))
    toggle = next(c for c in _descendants(dialog) if isinstance(c, ttk.Checkbutton))
    buttons = _buttons(dialog)
    buttons["Fill empty fields"].invoke()
    assert [tree.item(i, "values")[1] for i in tree.selection()] == ["director"]
    buttons["Invert Selection"].invoke()
    assert all(tree.item(i, "values")[1] != "director" for i in tree.selection())
    original = tree.get_children()
    toggle.invoke()
    assert len(tree.get_children()) == len(original) + 2
    toggle.invoke()
    assert tree.get_children() == original
    toggle.invoke()
    buttons["Select All"].invoke()
    with (
        patch("tkinter.messagebox.askokcancel", return_value=True) as confirm,
        patch("tkinter.messagebox.showerror") as error,
    ):
        buttons["Apply Selected"].invoke()
        error.assert_not_called()
        assert "remove: 2" in confirm.call_args.args[1]
    updated = w.service.catalog.get(1)
    assert not updated.picture and updated.title == "Source"
    assert [e.title for e in supplementary_rows(updated)] == ["New"]
    w.service.undo()
    assert w.service.catalog.get(1) == target


def test_shared_copy_keeps_own_links_only(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.service.replace(1, Movie(1, title="Source", picture="poster.jpg"))
    w.service.add(Movie(title="Destination"))
    w.refresh()
    w.table.selection_set("1")
    w._share_movie.set(True)
    with (
        patch.object(ctypes, "windll", MagicMock(), create=True),
        patch("amc.movie_clipboard._copy_windows_bytes", return_value=True) as publish,
        patch(
            "amc.movie_clipboard.encode_clipboard_movie",
            side_effect=lambda m, f, _: encode_clipboard_movie(m, f),
        ),
        patch(
            "amc.movie_clipboard.decode_clipboard_movie",
            side_effect=lambda data, _: decode_clipboard_movie(data),
        ),
        patch("amc.movie_clipboard._read_windows_bytes") as read,
    ):
        w.copy_movies()
        read.return_value = publish.call_args.args[-1] + bytes(3)
        assert decode_clipboard_movie(read.return_value).picture == str(
            tmp_path.resolve() / "poster.jpg"
        )
        w.table.selection_set("2")
        for own in (True, False):
            if not own:
                read.return_value = encode_clipboard_movie(
                    Movie(1, title="Other", picture="foreign.jpg"), {}
                )
            paste_fields_window(w)
            dialog = _toplevels(w)[-1]
            tree = next(c for c in _descendants(dialog) if isinstance(c, ttk.Treeview))
            fields = {
                tree.item(i, "values")[1]: tree.item(i, "values")[3] for i in tree.get_children()
            }
            assert fields.get("picture") == ("poster.jpg" if own else None)
            dialog.destroy()


def test_per_movie_review_and_repeat(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.service.add_many([Movie(title="B"), Movie(title="C"), Movie(title="D")])
    w.refresh()
    w.table.selection_set("2", "3", "4")
    paste_fields_window(w, external=Movie(5, title="Other", director="Lee"))
    dialog = _toplevels(w)[-1]
    tree = next(c for c in _descendants(dialog) if isinstance(c, ttk.Treeview))
    review = _buttons(dialog)["Review movies"]
    review.invoke()
    panel = dialog.grab_current()
    buttons = _buttons(panel)
    buttons["Select All"].invoke()
    buttons["Cancel"].invoke()
    assert not tree.selection()
    review.invoke()
    panel = dialog.grab_current()
    buttons = _buttons(panel)
    buttons["Skip and continue"].invoke()
    fields = next(c for c in _descendants(panel) if isinstance(c, ttk.Treeview))
    fields.selection_set(
        next(i for i in fields.get_children() if fields.item(i, "values")[0] == "director")
    )
    buttons["Previous"].invoke()
    buttons["Keep and continue"].invoke()
    buttons["Keep remaining movies"].invoke()
    assert len(tree.selection()) == 2 and not w.service.catalog.get(3).director
    with patch("tkinter.messagebox.askokcancel", return_value=True):
        _buttons(dialog)["Apply Selected"].invoke()
    assert [w.service.catalog.get(n).director for n in (2, 3, 4)] == ["", "Lee", "Lee"]
    w.service.undo()
    assert not w.service.catalog.get(3).director


def test_exchange_toolbar_menu(real_root, tmp_path):
    from amc.movie_clipboard import bind_exchange_menu

    w = _open_window(real_root, tmp_path)
    button = w.action_buttons["Copy Movies"]
    if not hasattr(ctypes, "windll"):
        bind_exchange_menu(w, button)
    menu = next(c for c in button.winfo_children() if c.winfo_class() == "Menu")
    with patch("amc.movie_clipboard.exchange") as exchange:
        menu.invoke(0)
        exchange.assert_called_once_with(w, copy=True)
        menu.invoke(1)
        exchange.assert_called_with(w, copy=False)
    assert not w._share_movie.get()
    menu.invoke(3)
    assert w._share_movie.get()


def test_copy_current_from_selection(real_root, tmp_path):
    w = _open_window(real_root, tmp_path)
    w.service.add(Movie(title="Arrival", picture="cover.jpg"))
    w.refresh()
    w.table.selection_set("1", "2")
    w.table.focus("2")
    w._share_movie.set(True)
    with (
        patch.object(ctypes, "windll", MagicMock(), create=True),
        patch("amc.movie_clipboard._copy_windows_bytes", return_value=True) as publish,
        patch(
            "amc.movie_clipboard.encode_clipboard_movie",
            side_effect=lambda m, f, _: encode_clipboard_movie(m, f),
        ),
        patch("tkinter.messagebox.askokcancel", return_value=False) as confirm,
    ):
        w.copy_movies()
        assert "#2" in confirm.call_args.args[1] and "Arrival" in confirm.call_args.args[1]
        publish.assert_not_called()
        confirm.return_value = True
        w.copy_movies()
        assert decode_clipboard_movie(publish.call_args.args[-1]).original_title == "Arrival"
        assert [m.title for m in w._clipboard] == ["Alien", "Arrival"]
        assert w._share_movie.get()
        w.table.selection_set("1")
        with patch(
            "amc.movie_clipboard._read_windows_bytes", return_value=publish.call_args.args[-1]
        ):
            paste_fields_window(w)
        tree = next(c for c in _descendants(_toplevels(w)[-1]) if isinstance(c, ttk.Treeview))
        assert any(tree.item(i, "values")[3] == "cover.jpg" for i in tree.get_children())
        assert len(w._clipboard) == 2


def test_remember_paste_fields(real_root, tmp_path):
    from amc.preferences import load_preferences

    w = _open_window(real_root, tmp_path)
    w.service.add(Movie(title="Other", director="Lee", year=1990))
    w.refresh()
    w.table.selection_set("1", "2")

    def review(source):
        paste_fields_window(w, external=source)
        dialog = _toplevels(w)[-1]
        tree = next(c for c in _descendants(dialog) if isinstance(c, ttk.Treeview))
        remember = next(
            c
            for c in _descendants(dialog)
            if isinstance(c, ttk.Checkbutton) and "Remember" in str(c["text"])
        )
        return dialog, tree, remember

    dialog, tree, remember = review(Movie(9, title="New", director="A", year=2020))
    remember.invoke()
    # Only the director is selected across both rows.
    tree.selection_set(
        [
            i
            for i in tree.get_children()
            if tree.item(i, "values")[1] == "director"
            or tuple(tree.item(i, "values")[:2]) == ("1", "year")
        ]
    )
    with patch("tkinter.messagebox.askokcancel", return_value=True):
        _buttons(dialog)["Apply Selected"].invoke()
    assert load_preferences(w.preferences_path).paste_fields == ("director",)
    w.table.selection_set("1", "2")
    dialog, tree, remember = review(Movie(9, title="Another", year=1998))
    assert not tree.selection()
    dialog.destroy()
    dialog, tree, remember = review(Movie(9, title="Another", director="B", year=1998))
    assert [tree.item(i, "values")[1] for i in tree.selection()] == ["director", "director"]
    remember.invoke()
    with patch("tkinter.messagebox.askokcancel", return_value=True):
        _buttons(dialog)["Apply Selected"].invoke()
    assert not load_preferences(w.preferences_path).paste_fields


@pytest.mark.parametrize("mode,expected", [("move", [3, 2, 1]), ("shift", [2, 3, 1])])
def test_add_number_conflict(real_root, tmp_path, mode, expected):
    from amc.storage import load

    w = _open_window(real_root, tmp_path)
    w.service.add(Movie(title="B"))
    w.service.enable_identities()
    original = w.service.catalog.movie_id(1)
    w.refresh()
    w._set_options(ask_number=True)

    def choose():
        dialog = _toplevels(real_root)[0]
        try:
            field = next(c for c in _descendants(dialog) if isinstance(c, ttk.Spinbox))
            field.set("1")
            assert _buttons(dialog)["OK"].instate(["disabled"])
            next(
                c
                for c in _descendants(dialog)
                if isinstance(c, ttk.Radiobutton) and str(c["value"]) == mode
            ).invoke()
            _buttons(dialog)["OK"].invoke()
        finally:
            if dialog.winfo_exists():
                dialog.destroy()

    for save in (False, True):
        w.after(60, choose)
        w.add()
        editor = _toplevels(real_root)[0]
        assert [m.number for m in load(w.path)] == [1, 2]
        if not save:
            editor.destroy()
            continue
        entry = next(c for c in _descendants(editor) if c.winfo_class() == "TEntry")
        entry.insert(0, "Added")
        with patch.object(w, "_movie_added"):
            _buttons(editor)["Save"].invoke()
    catalog = load(w.path)
    assert [m.number for m in catalog] == expected
    assert catalog.movie_id(expected[0]) == original
    assert catalog.get(1).title == "Added"
    w.service.undo()
    assert [m.number for m in load(w.path)] == [1, 2]
    assert w.service.catalog.movie_id(1) == original


def test_choose_extra_fields_and_focus_first(real_root, tmp_path):
    from amc.supplementary import EXTRA_SORT_FIELDS

    w = _open_window(real_root, tmp_path)
    w.service.add(Movie(title="B"))
    w.refresh()
    w.table.selection_set("1", "2")
    w.table.focus("2")
    source = paste_extras(
        Movie(3, title="C"),
        [{"title": "Map", "comments": "Ignore", "category": "Maps", "picture_base64": "broken"}],
        xml=False,
    )

    def review():
        paste_fields_window(w, external=source)
        dialog = _toplevels(w)[-1]
        tree = next(c for c in _descendants(dialog) if isinstance(c, ttk.Treeview))
        button = next(c for c in _descendants(dialog) if isinstance(c, ttk.Menubutton))
        return dialog, tree, button

    dialog, tree, button = review()
    assert tree.item("0", "values")[0] == "2"
    menu = button.winfo_children()[0]
    for key in ("comments", "picture"):
        menu.invoke(tuple(EXTRA_SORT_FIELDS).index(key))
    next(
        c
        for c in _descendants(dialog)
        if isinstance(c, ttk.Checkbutton) and "Remember" in str(c["text"])
    ).invoke()
    tree.selection_set([i for i in tree.get_children() if tree.item(i, "values")[1] == "Extra #1"])
    with (
        patch("tkinter.messagebox.askokcancel", return_value=True),
        patch("tkinter.messagebox.showerror") as error,
    ):
        _buttons(dialog)["Apply Selected"].invoke()
        error.assert_not_called()
    for movie in w.service.catalog:
        [row] = supplementary_rows(movie)
        assert row.title == "Map" and row.category == "Maps"
        assert not row.comments and not row.picture
        assert not movie.extras["native_supplementary_records"][0].get("picture_base64")
    w.table.selection_set("1")
    dialog, tree, button = review()
    assert "7/9" in button.cget("text") and not tree.selection()
    dialog.destroy()
    w.service.undo()
    assert all(not supplementary_rows(m) for m in w.service.catalog)


def test_number_collision_keep_occupied(real_root, tmp_path):
    from amc.gui_commands import ask_number

    w = _open_window(real_root, tmp_path)
    w.service.add(Movie(title="B"), number=2)
    w.service.add(Movie(title="D"), number=4)
    w.service.add(Movie(title="Last"), number=2147483647)
    w.refresh()

    def choose():
        dialog = _toplevels(w)[0]
        try:
            next(
                c
                for c in _descendants(dialog)
                if isinstance(c, ttk.Radiobutton) and str(c["value"]) == "free"
            ).invoke()
            _buttons(dialog)["OK"].invoke()
        finally:
            if dialog.winfo_exists():
                dialog.destroy()

    for number, expected in ((2, 3), (4, 5), (2147483647, 3)):
        w.after(60, choose)
        assert ask_number(w, initialvalue=number) == (expected, False)
    w.table.selection_set("1")

    def change():
        dialog = _toplevels(w)[0]
        next(c for c in _descendants(dialog) if isinstance(c, ttk.Spinbox)).set("4")
        choose()

    w.after(60, change)
    w.change_number()
    assert w.service.catalog.get(5).title == "Alien" and w.service.catalog.get(4).title == "D"
    w.service.undo()
    assert w.service.catalog.get(1).title == "Alien"


def test_external_link_chooses_local_cover(real_root, tmp_path):
    from PIL import Image

    w = _open_window(real_root, tmp_path)
    w.service.replace(1, paste_extras(w.service.catalog.get(1), [{"title": "Map"}], xml=False))
    w.refresh()
    w.table.selection_set("1")
    paste_fields_window(w, external=Movie(2, title="Clip", picture=r"\\server\private\image.png"))
    dialog = _toplevels(w)[-1]
    tree = next(c for c in _descendants(dialog) if isinstance(c, ttk.Treeview))
    next(
        c
        for c in _descendants(dialog)
        if isinstance(c, ttk.Checkbutton) and "removals" in c.cget("text")
    ).invoke()
    tree.selection_set(tree.get_children()[-1])
    path = tmp_path / "local.png"
    Image.new("RGB", (5, 5), "red").save(path)
    with patch("tkinter.filedialog.askopenfilename", return_value=str(path)) as choose:
        _buttons(dialog)["Choose poster"].invoke()
        assert "initialdir" not in choose.call_args.kwargs
        assert "initialfile" not in choose.call_args.kwargs
        assert tree.item(tree.selection()[0], "values")[1] == "− Extra #1"
        tree.selection_set(
            next(i for i in tree.get_children() if tree.item(i, "values")[1] == "picture")
        )
        _buttons(dialog)["Choose poster"].invoke()
        assert not tree.selection()
    path.unlink()
    tree.selection_set(
        next(i for i in tree.get_children() if tree.item(i, "values")[1] == "picture")
    )
    with (
        patch("tkinter.messagebox.askokcancel", return_value=True),
        patch("tkinter.messagebox.showerror") as error,
    ):
        _buttons(dialog)["Apply Selected"].invoke()
        error.assert_not_called()
    target = w.service.catalog.get(1)
    assert target.picture == "picture.png" and target.extras["native_picture_base64"]
    assert supplementary_rows(target)[0].title == "Map"
    w.service.undo()
    assert not w.service.catalog.get(1).picture


def test_number_conflict_access_keys(real_root, tmp_path):
    from amc.gui_commands import ask_number

    window = _open_window(real_root, tmp_path)
    window.service.add(Movie(title="B"), number=2)
    window.refresh()
    results = []

    def choose():
        dialog = _toplevels(window)[0]
        try:
            widgets = list(_descendants(dialog))
            field, other = (c for c in widgets if isinstance(c, ttk.Spinbox))
            choices = [c for c in widgets if isinstance(c, ttk.Radiobutton)]
            field.focus_force()
            real_root.update()
            assert all(c.winfo_ismapped() and c.instate(["disabled"]) for c in choices)
            field.event_generate("<Alt-g>")
            assert not other.winfo_ismapped()
            field.set("2")
            ok = _buttons(dialog)["OK"]
            assert ok.instate(["disabled"])
            for key in ("s", "w", "g"):
                field.event_generate(f"<Alt-{key}>")
                real_root.update()
                results.append(next(str(c["value"]) for c in choices if c.instate(["selected"])))
                assert ok.instate(["!disabled"])
            assert other.selection_present()
            other.event_generate("<Alt-n>")
            assert field.selection_present()
            field.set("3")
            assert all(c.instate(["disabled", "!selected"]) for c in choices)
            field.set("2")
            assert ok.instate(["disabled"])
            field.event_generate("<Alt-a>")
            real_root.update()
            choices[1].event_generate("<Left>")
            real_root.update()
            assert choices[0].instate(["selected"])
            choices[0].event_generate("<Right>")
            real_root.update()
            assert choices[1].instate(["selected"])
            ok.invoke()
        finally:
            if dialog.winfo_exists():
                dialog.destroy()

    window.after(100, choose)
    assert ask_number(window, initialvalue=1, current=1) == (3, False)
    assert results == ["shift", "swap", "move"]
