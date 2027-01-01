"""Commands shared by the desktop workspace, menus and preview pane."""

from __future__ import annotations

import sqlite3
import sys
import tkinter as tk
from dataclasses import replace
from functools import partial
from importlib.metadata import PackageNotFoundError, version
from tkinter import messagebox
from typing import TYPE_CHECKING

from PIL import __version__ as pillow_version

from .gui_common import _SERVICE_ERRORS
from .gui_extras import _ask_linked_file, _open_link_folder
from .texts import local_error
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow


def component_versions(parent: tk.Tk | tk.Toplevel) -> None:
    components = [
        ("Python", sys.version.split()[0]),
        ("Tk", parent.tk.call("package", "provide", "Tk")),
        ("Tcl", parent.tk.call("info", "patchlevel")),
        ("Pillow", pillow_version),
        ("SQLite", sqlite3.sqlite_version),
    ]
    for package in ("tkinterweb", "tkinterdnd2", "defusedxml", "certifi"):
        try:
            components.append((package, version(package)))
        except PackageNotFoundError:
            continue
    messagebox.showinfo(
        local(parent, "Component versions"),
        "\n".join(f"{key}  {value}" for key, value in components),
        parent=parent,
    )


def link_action(window: CatalogWindow, *, browse: bool, file_path: bool = False) -> None:
    try:
        movie = window._single_movie()
        if not browse:
            _open_link_folder(window, movie.url, window)
            return
        if not window.service.is_writable:
            return
        old = movie.file_path if file_path else movie.url
        link = _ask_linked_file(window, old, window)
        if not link or link == old:
            return
        if old and not messagebox.askyesno(
            local(window, "Choose Linked File…"),
            local(
                window,
                "Replace the existing file path?" if file_path else "Replace the existing URL?",
            )
            + "\n\n"
            + old
            + "\n→ "
            + link,
            parent=window,
        ):
            return
        if window.service.catalog.get(movie.number) != movie:
            raise ValueError("The movie changed. Review the files again.")
        window.service.replace(
            movie.number, replace(movie, file_path=link) if file_path else replace(movie, url=link)
        )
        window.refresh(reveal=movie.number)
        window._report_catalog_action("Movie saved. Undo reverses this change.")
    except _SERVICE_ERRORS as error:
        messagebox.showerror(local(window, "URL"), local_error(window, error), parent=window)


def get_information(window: CatalogWindow) -> None:
    """Start a selected-movie lookup, creating a record first when needed."""
    if window.selected_movies():
        window.run_catalog_script(lookup=True)
    elif window.service.is_writable:
        window.add(get_information=True)


def display_html(window: CatalogWindow) -> None:
    window.layout.set("HTML")
    window._layout_changed()


def preview_menu(window: CatalogWindow) -> None:
    menu = window.html_menu = tk.Menu(window, tearoff=False)
    menu.add_command(
        label=local(window, "Copy"),
        command=lambda: window.html_view.html.selection_manager.copy_selection(),
    )
    menu.add_separator()
    menu.add_command(
        label=local(window, "Edit Preview Template…"),
        command=lambda: window.edit_html_template(current=True),
    )
    menu.add_command(
        label=local(window, "Choose HTML Preview Template..."),
        command=window.choose_html_preview_template,
    )
    menu.add_command(
        label=local(window, "Use Built-in Movie Card"), command=window.use_builtin_html_template
    )

    def popup(event: tk.Event) -> str:
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
        return "break"

    window.html_view.html.bind("<Button-3>", popup)


def save_catalog(window: CatalogWindow) -> None:
    """Explicit Save uses the same revision checks as automatic writes."""
    try:
        window.service.save()
        window._save_preferences()
        window.refresh()
        window._report_catalog_action("Catalog saved.")
    except _SERVICE_ERRORS as error:
        messagebox.showerror(local(window, "Save"), local_error(window, error), parent=window)


def stretch_list(window: CatalogWindow) -> None:
    panes = window.catalog_panes
    if window.stretched.get() and len(panes.panes()) > 1:
        window.saved_sash = panes.sashpos(0)
    window.apply_layout()
    if not window.stretched.get() and len(panes.panes()) > 1 and window.saved_sash:
        window.update_idletasks()
        panes.sashpos(0, window.saved_sash)
        window._keep_results_visible()


def float_picture(window: CatalogWindow) -> None:
    """Move the selection-following poster out of the details pane."""
    if window.undocked.get():
        window.picture_visible.set(True)
    if window.floating_picture is not None:
        window.floating_picture.destroy()
        window.floating_picture = None
    if window.undocked.get() and window.picture_visible.get():
        panel = tk.Toplevel(window)
        panel.transient(window.winfo_toplevel())
        panel.geometry("340x450")
        panel.minsize(120, 120)
        window.floating_picture = panel
        window.floating_label = tk.Label(panel, anchor="center")
        window.floating_label.pack(fill="both", expand=True)
        window.floating_label.bind("<Double-1>", lambda _: window.view_picture())

        def dock() -> None:
            window.undocked.set(False)
            float_picture(window)

        panel.protocol("WM_DELETE_WINDOW", dock)
        panel.bind("<Escape>", lambda _: dock())
    window.apply_layout()


def toggle_picture(window: CatalogWindow) -> None:
    if window.picture_visible.get():
        window.stretched.set(False)
    else:
        window.undocked.set(False)
    float_picture(window)


def ask_number(
    window: CatalogWindow, *, initialvalue: int, current: int | None = None
) -> tuple[int, bool] | tuple[int, bool, int] | None:
    """Choose a free number or an explicit collision policy, before writing anything."""
    from tkinter import ttk

    from .gui_common import make_modal
    from .title_display import shown_title

    used = {m.number: m for m in window.service.catalog}
    dialog = tk.Toplevel(window)
    dialog.transient(window.winfo_toplevel())
    dialog.title(local(window, "Change Number" if current else "Add movie"))
    body = ttk.Frame(dialog, padding=12)
    body.pack(fill="both", expand=True)
    value = tk.StringVar(dialog, str(initialvalue))
    automatic = tk.BooleanVar(dialog)
    shift = tk.StringVar(dialog)
    result: tuple[int, bool] | tuple[int, bool, int] | None = None

    maximum = 2147483647
    suggested = max(used, default=0) + 1
    if window._preferences.options.first_free_number or suggested > maximum:
        suggested = next(i for i in range(1, len(used) + 2) if i not in used)
    destination = tk.StringVar(dialog, str(suggested))

    def next_gap(start: int, step: int) -> int:
        number = start + step
        while 0 < number <= maximum and number in used:
            number += step
        return number if 0 < number <= maximum else start

    def free_after(number: int) -> int:
        # Keep identifiers unique. At the end of the range wrap to the first gap.
        following = next_gap(number, 1)
        return following if following != number else next_gap(0, 1)

    def jump(step: int) -> str:
        target = destination if shift.get() == "move" and dialog.focus_get() is alternate else value
        try:
            start = int(target.get())
        except ValueError:
            start = suggested
        target.set(str(next_gap(start, step)))
        return "break"

    def free() -> None:
        # When displacing a movie, keep the requested number intact.
        if shift.get() == "move":
            destination.set(str(suggested))
            control = alternate
        else:
            value.set(str(suggested))
            control = field
        control.focus_set()
        control.selection_range(0, tk.END)

    if current:
        ttk.Label(body, text=shown_title(used[current]), wraplength=390).grid(
            row=0, columnspan=3, sticky="w", pady=(0, 8)
        )
    number_label = local(window, "New number")
    ttk.Label(body, text=number_label, underline=number_label.lower().find("n")).grid(
        row=1, column=0, sticky="w"
    )
    field = ttk.Spinbox(body, from_=1, to=2147483647, textvariable=value, width=12)
    field.grid(row=1, column=1, padx=6)
    ttk.Button(body, text=local(window, "Find free number"), command=free).grid(row=1, column=2)
    hint = ttk.Label(body, wraplength=390)
    hint.grid(row=2, columnspan=3, pady=8, sticky="w")
    options = ttk.LabelFrame(body, padding=(6, 2))
    options.grid(row=3, columnspan=3, sticky="ew")
    choices = [
        ("free", "Keep the existing movie and use the next free number"),
        ("move", "Give the other movie a free number"),
        ("shift", "Shift numbers to the next free number"),
    ]
    if current:
        choices.insert(0, ("swap", "Swap numbers"))
    else:
        ttk.Checkbutton(
            body, text=local(window, "Use automatic numbering next time"), variable=automatic
        ).grid(row=6, columnspan=3, sticky="w")
    # Keep AMC's Alt+A/G/S access keys. Accepting a conflict uses the next
    # free number here because movie numbers also identify loans and edits.
    shortcuts = {"free": "a", "move": "g", "shift": "s", "swap": "w"}
    buttons: dict[str, ttk.Radiobutton] = {}
    for key, label in choices:
        text = local(window, label)
        buttons[key] = ttk.Radiobutton(
            options,
            text=text,
            variable=shift,
            value=key,
            underline=text.lower().find(shortcuts[key]),
        )
        buttons[key].pack(anchor="w")

    alternate = ttk.Spinbox(body, from_=1, to=maximum, textvariable=destination, width=12)
    alternate.grid(row=4, columnspan=3, sticky="w", padx=20)
    changes = ttk.Label(body, wraplength=390)
    changes.grid(row=5, columnspan=3, sticky="w", pady=4)

    def accept() -> None:
        nonlocal result
        if ok.instate(["disabled"]):
            return
        if shift.get() == "free":
            result = (free_after(int(value.get())), False)
        elif shift.get() == "move":
            result = (int(value.get()), False, int(destination.get()))
        else:
            result = (int(value.get()), shift.get() == "shift")
        if automatic.get():
            window._set_options(ask_number=False)
        dialog.destroy()

    actions = ttk.Frame(body)
    actions.grid(row=7, columnspan=3, sticky="e", pady=(10, 0))
    ttk.Button(actions, text=local(window, "Cancel"), command=dialog.destroy).pack(
        side="left", padx=6
    )
    ok = ttk.Button(actions, text=local(window, "OK"), command=accept)
    ok.pack(side="left")

    def preview_shift() -> None:
        start = int(value.get())
        panel = tk.Toplevel(dialog)
        panel.transient(dialog)
        panel.title(local(window, "Shift numbers to the next free number"))
        table = ttk.Treeview(
            panel, columns=("Current", "New number", "Title"), show="headings", height=10
        )
        for key in table["columns"]:
            table.heading(key, text=local(window, key))
            table.column(key, width=300 if key == "Title" else 110)
        table.pack(fill="both", expand=True, padx=6, pady=6)
        controls = ttk.Frame(panel)
        controls.pack(fill="x", padx=6, pady=6)
        offset = 0

        def page(delta: int) -> None:
            nonlocal offset
            offset += delta
            table.delete(*table.get_children())
            for number in range(start + offset, min(stop, start + offset + 10)):
                table.insert("", "end", values=(number, number + 1, shown_title(used[number])))
            previous.state(["disabled" if offset == 0 else "!disabled"])
            following.state(["disabled" if start + offset + 10 >= stop else "!disabled"])

        def close() -> None:
            panel.destroy()
            dialog.grab_set()
            field.focus_set()

        previous = ttk.Button(controls, text=local(window, "Previous"), command=lambda: page(-10))
        following = ttk.Button(controls, text=local(window, "Next"), command=lambda: page(10))
        previous.pack(side="left")
        following.pack(side="left")
        ttk.Button(controls, text=local(window, "Close"), command=close).pack(side="right")
        panel.protocol("WM_DELETE_WINDOW", close)
        panel.bind("<Escape>", lambda _: close())
        page(0)
        make_modal(panel, focus=table)

    stop = 0
    preview = ttk.Button(actions, text=local(window, "Preview"), command=preview_shift)

    def validate(*args: object) -> None:
        nonlocal stop
        preview.pack_forget()
        try:
            number = int(value.get())
        except ValueError:
            number = 0
        collision = number in used and number != current
        hint.configure(
            text=(local(window, "Another movie has this number.") + " " + shown_title(used[number]))
            if collision
            else ""
        )
        # Leave the choices in place while the spinbox is changing, just as
        # in AMC's number dialog. A free number clears every previous choice.
        for button in buttons.values():
            button.state(["!disabled" if collision else "disabled"])
        allowed = 0 < number <= maximum and (not collision or bool(shift.get()))
        alternate.grid_remove()
        rows = []

        def move(old: int, new: int) -> None:
            title = shown_title(used[old]).replace("\n", " ")
            rows.append(f"#{old} → #{new}  {title[:48]}")

        if number != current and allowed:
            if shift.get() == "free":
                replacement = free_after(number)
                if current:
                    move(current, replacement)
                else:
                    rows.append(f"{local(window, 'New number')}  #{replacement}")
            elif current:
                move(current, number)
            if current and shift.get() == "swap":
                move(number, current)
            elif shift.get() == "move":
                alternate.grid()
                try:
                    other = int(destination.get())
                except ValueError:
                    other = 0
                allowed = 0 < other <= maximum and other not in used
                if allowed:
                    move(number, other)
                elif other in used:
                    rows.append(local(window, "Another movie has this number."))
            elif shift.get() == "shift":
                target = number
                while target in used and target != current:
                    if target - number < 4:
                        move(target, target + 1)
                    target += 1
                if target - number > 4:
                    rows.append(
                        local(window, "Shift {count} movies to the next free number.").format(
                            count=target - number
                        )
                    )
                    move(target - 1, target)
                allowed = target <= maximum
                if allowed and target - number > 4:
                    stop = target
                    preview.pack(side="left", before=ok)
        changes.configure(text="\n".join(rows))
        ok.configure(state="normal" if allowed else "disabled")

    for control in (field, alternate):
        control.bind("<Control-Up>", lambda _: jump(1))
        control.bind("<Control-Down>", lambda _: jump(-1))
    ttk.Label(body, text=local(window, "Ctrl+↑ / Ctrl+↓   Next / previous free number")).grid(
        row=8, columnspan=3, sticky="w"
    )

    def find_free(_event: tk.Event) -> str:
        free()
        return "break"

    def select_number(_event: tk.Event) -> str:
        field.focus_set()
        field.selection_range(0, tk.END)
        return "break"

    def resolve(key: str, _event: tk.Event) -> str:
        button = buttons[key]
        if button.instate(["!disabled"]):
            button.invoke()
            if key == "move":
                alternate.focus_set()
                alternate.selection_range(0, tk.END)
            else:
                button.focus_set()
        return "break"

    def next_choice(index: int, step: int, _event: tk.Event) -> str:
        # A Delphi radio group treats arrow keys as a change of choice.
        button = list(buttons.values())[(index + step) % len(buttons)]
        if button.instate(["!disabled"]):
            button.invoke()
            button.focus_set()
        return "break"

    for index, (key, button) in enumerate(buttons.items()):
        dialog.bind(f"<Alt-{shortcuts[key]}>", partial(resolve, key))
        for arrow, step in (("Up", -1), ("Left", -1), ("Down", 1), ("Right", 1)):
            button.bind(f"<{arrow}>", partial(next_choice, index, step))
    dialog.bind("<Alt-n>", select_number)
    dialog.bind("<Control-f>", find_free)
    destination.trace_add("write", validate)
    value.trace_add("write", lambda *_: shift.set(""))
    shift.trace_add("write", validate)
    validate()
    dialog.bind("<Escape>", lambda _: dialog.destroy())
    dialog.bind("<Return>", lambda _: accept())
    make_modal(dialog, focus=field)
    field.selection_range(0, tk.END)
    dialog.wait_window()
    return result
