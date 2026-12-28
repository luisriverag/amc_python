"""Keys, first focus and field names that every desktop window has.

A window can bind these keys itself, and then nothing here changes them.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from tkinterweb import HtmlFrame

from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow

# Return chooses the default button from these. Other controls need the key themselves.
_RETURN_WIDGETS = {"TEntry", "Entry", "TCombobox", "TSpinbox", "TCheckbutton", "TRadiobutton"}


def install(window: CatalogWindow) -> None:
    window.bind_class("Text", "<Tab>", lambda event: _tab(event, forward=True))
    for name in ("<Shift-Tab>", "<ISO_Left_Tab>"):
        try:
            window.bind_class("Text", name, lambda event: _tab(event, forward=False))
        except tk.TclError:
            pass  # Only X11 knows ISO_Left_Tab.
    window.bind_class("TButton", "<Return>", _press)
    if window.tk.call("tk", "windowingsystem") == "x11":
        # Tk uses Control+A for the start of the line here, as Emacs does. Other programs
        # and the movie list select everything with it. Home still goes to the start.
        window.event_delete("<<LineStart>>", "<Control-a>")
        window.event_add("<<SelectAll>>", "<Control-a>")
    window.bind_all("<Escape>", _close, add="+")
    window.bind_all("<Return>", _default, add="+")
    window.bind_all("<F1>", lambda event: _describe(window, event), add="+")
    window.bind_class("Toplevel", "<Map>", _give_focus, add="+")
    window.bind_class("Toplevel", "<Map>", _fit_screen, add="+")


def _fit_screen(event: tk.Event) -> None:
    """Keep a window with large text inside the screen. Its wide fields get smaller."""
    dialog = event.widget
    if not isinstance(dialog, tk.Toplevel) or dialog.wm_overrideredirect():
        return
    # Never drain the idle queue inside Map. It can re-enter focus setup while
    # a native HTML window is still being realized.
    screen = dialog.winfo_screenwidth(), dialog.winfo_screenheight()
    wide = max(dialog.winfo_width(), dialog.winfo_reqwidth()) > screen[0]
    if wide or max(dialog.winfo_height(), dialog.winfo_reqheight()) > screen[1]:
        dialog.maxsize(*screen)
        dialog.geometry("+0+0")


def keep_tab(text: tk.Text) -> None:
    """Let Tab write a tab in this text. Control+Tab still moves on."""
    text.keeps_tab = True  # type: ignore[attr-defined]


def _tab(event: tk.Event, *, forward: bool) -> str | None:
    text = event.widget
    if not isinstance(text, tk.Text):
        return None
    if forward and getattr(text, "keeps_tab", False) and str(text.cget("state")) == "normal":
        text.insert("insert", "\t")
        text.see("insert")
        return "break"
    target = text.tk_focusNext() if forward else text.tk_focusPrev()
    if target is not None:
        target.focus_set()
    return "break"


def _press(event: tk.Event) -> str:
    if isinstance(event.widget, ttk.Button):
        event.widget.invoke()
    return "break"


def _dialog(event: tk.Event) -> tk.Toplevel | None:
    """Return the window of an event, but not the main window or an open list."""
    try:
        found = event.widget.winfo_toplevel()
        return found if isinstance(found, tk.Toplevel) and found.winfo_exists() else None
    except (AttributeError, tk.TclError):
        return None


def close(dialog: tk.Toplevel) -> None:
    """Close a window the way its title bar does, so that it can ask about changes."""
    command = dialog.protocol("WM_DELETE_WINDOW")
    if command:
        dialog.tk.call(command)
    else:
        dialog.destroy()


def ask_before_close(
    window: tk.Misc,
    dialog: tk.Toplevel,
    state: Callable[[], object] | None = None,
    done: Callable[[], object] | None = None,
) -> None:
    """Ask before Escape or the title bar closes a window with changes.

    Without *state*, a change is any other value in a field or box of the window.
    """
    read = state or (lambda: field_values(dialog))
    before = read()

    def leave(_event: tk.Event | None = None) -> str:
        if read() == before or messagebox.askyesno(
            local(window, "Discard changes?"),
            local(window, "Close this window and discard your unsaved changes?"),
            parent=dialog,
        ):
            (done or dialog.destroy)()
        return "break"

    dialog.protocol("WM_DELETE_WINDOW", leave)
    dialog.bind("<Escape>", leave)


def field_values(dialog: tk.Toplevel) -> list[object]:
    values: list[object] = []
    for child in descendants(dialog):
        if isinstance(child, tk.Text):
            values.append(child.get("1.0", "end-1c"))
        elif isinstance(child, ttk.Entry):  # Also a Combobox or Spinbox.
            values.append(child.get())
        elif isinstance(child, (ttk.Checkbutton, ttk.Radiobutton)):
            values.append(child.instate(["selected"]))
        elif isinstance(child, tk.Listbox):
            values.append(child.get(0, "end"))
    return values


def _close(event: tk.Event) -> None:
    dialog = _dialog(event)
    if dialog is not None and not dialog.bind("<Escape>"):
        close(dialog)


def _default(event: tk.Event) -> None:
    dialog = _dialog(event)
    if dialog is None or dialog.bind("<Return>"):
        return
    if event.widget.winfo_class() not in _RETURN_WIDGETS:
        return
    for child in descendants(dialog):
        if isinstance(child, ttk.Button) and str(child.cget("default")) == "active":
            child.invoke()
            return


def _describe(window: CatalogWindow, event: tk.Event) -> None:
    dialog = _dialog(event)
    if dialog is None or dialog.bind("<F1>"):
        return
    messagebox.showinfo(
        local(window, "Keyboard focus"),
        field_label(event.widget)
        or local(window, "Use Tab or Shift+Tab to move between controls."),
        parent=dialog,
    )


def _give_focus(event: tk.Event) -> None:
    dialog = event.widget
    if isinstance(dialog, tk.Toplevel):
        _main(dialog).after_idle(_focus_later, dialog, 10)


def _main(dialog: tk.Toplevel) -> tk.Misc:
    """Return the main window, for calls that may run after the dialog has closed.

    A timer of a closed window stays in Tk, but its command name becomes free. A new
    button can get the same name, and the timer would then press it.
    """
    return dialog.nametowidget(".")


def _focus_later(dialog: tk.Toplevel, tries: int) -> None:
    if dialog.winfo_exists():
        focus_first(dialog, tries)


def _first_control(widget: tk.Misc) -> tk.Misc | None:
    """Walk only Python-owned children, leaving Tkhtml native windows alone."""
    for child in children(widget):
        if isinstance(child, (tk.Toplevel, HtmlFrame)) or not child.winfo_viewable():
            continue
        # Apply the same takefocus policy as Tab, without asking Tk to
        # traverse the entire native window hierarchy on Windows.
        if child.tk.getboolean(child.tk.call("tk::FocusOK", child)):
            return child
        target = _first_control(child)
        if target is not None:
            return target
    return None


def focus_first(dialog: tk.Toplevel, tries: int = 10) -> None:
    """Focus the first control, unless the window has chosen one."""
    try:
        if not dialog.winfo_viewable() or dialog.overrideredirect():
            return
        focus = dialog.focus_get()
        inside = focus is not None and focus.winfo_toplevel() is dialog
        if inside and focus is not dialog:
            return
        if focus is not None and str(focus).startswith(f"{dialog}.") and not inside:
            return  # A window that this one opened has the focus.
        target = _first_control(dialog)
        if target is not None and target is not dialog:
            target.focus_set()
        elif tries and dialog.grab_current() in (None, dialog):
            # The controls are not on the screen yet.
            _main(dialog).after(20, _focus_later, dialog, tries - 1)
    except (KeyError, tk.TclError):
        pass  # The window closed at once, or a list of a field has the focus.


def descendants(widget: tk.Misc) -> list[tk.Misc]:
    """Return the controls of one window, without those of windows that it opened."""
    found: list[tk.Misc] = []
    for child in children(widget):
        if not isinstance(child, tk.Toplevel):
            found += [child, *descendants(child)]
    return found


def children(widget: tk.Misc) -> list[tk.Misc]:
    """Return the controls directly inside a control.

    On Windows, Tk can list a child without a name. tkinter then returns the main window,
    and a search through all levels would never end.
    """
    return [child for child in widget.winfo_children() if child.master is widget]


def _text(widget: tk.Misc) -> str:
    if isinstance(widget, (ttk.Entry, tk.Text, tk.Listbox, ttk.Treeview, tk.Canvas)):
        return ""
    return str(widget.cget("text")).strip() if "text" in widget.keys() else ""


def _label_beside(widget: tk.Misc) -> str:
    """Return the label before a control in its row, or right above it."""
    manager = widget.winfo_manager()
    parent = widget.master
    if parent is None:
        return ""
    if manager == "grid":
        place = widget.grid_info()  # type: ignore[attr-defined]
        row, column = int(place["row"]), int(place["column"])
        same_row, above = [], []
        for item in parent.grid_slaves():
            if not isinstance(item, (ttk.Label, tk.Label)) or not _text(item):
                continue
            info = item.grid_info()
            if int(info["row"]) == row and int(info["column"]) < column:
                same_row.append((int(info["column"]), _text(item)))
            elif int(info["row"]) < row and int(info["column"]) <= column:
                above.append((int(info["row"]), int(info["column"]), _text(item)))
        if same_row:
            return max(same_row)[-1]
        return max(above)[-1] if above and max(above)[0] == row - 1 else ""
    if manager == "pack":
        items = parent.pack_slaves()
        before = items[: items.index(widget)] if widget in items else []
        for item in reversed(before):
            if isinstance(item, (ttk.Label, tk.Label)):
                return _text(item)
            if not isinstance(item, (ttk.Button, ttk.Scrollbar, tk.Scrollbar)):
                return ""
    return ""


def field_label(widget: tk.Misc) -> str:
    """Name a control for people who cannot see the label beside it.

    A control can have its own ``label_text``. Without it, this finds the text of the
    control, the label beside it, the frame around it, or the title of the window.
    """
    current: tk.Misc | None = widget
    while current is not None:
        if own := getattr(current, "label_text", "") or _text(current):
            return own.rstrip(":").strip()
        if isinstance(current, (tk.Toplevel, tk.Tk)):
            return current.title()
        if beside := _label_beside(current):
            return beside.rstrip(":").strip()
        if isinstance(current.master, ttk.Notebook):
            return str(current.master.tab(current, "text"))
        current = current.master
    return ""
