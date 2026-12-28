"""Custom fields in the movie editor: suggestions, several values and virtual fields."""

from __future__ import annotations

import functools
import tkinter as tk
from collections.abc import Callable, Sequence
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from .custom_fields import CustomField, field_parts, list_choices
from .dialog_keys import ask_before_close
from .field_options import add_part, join_parts, split_parts
from .gui_common import make_modal, suggestion_box
from .translations import local

if TYPE_CHECKING:
    from .gui_editor import MovieEditor


def build_custom_field(editor: MovieEditor, group: ttk.LabelFrame, field: CustomField) -> tk.Widget:
    """Add the row of one field and return the widget that takes its value."""
    options = field.options
    row = ttk.Frame(group)
    row.columnconfigure(1, weight=1)
    label = f"{field.label} (YYYY-MM-DD)" if field.kind == "ftDate" else field.label
    ttk.Label(row, text=label, wraplength=128).grid(row=0, column=0, sticky="nw", padx=8, pady=4)
    if options.extension:
        ttk.Label(row, text=options.extension, wraplength=72).grid(
            row=0, column=2, sticky="nw", pady=4
        )

    # Catalog values need a pass over all movies, so they are read when a list opens.
    @functools.cache
    def known() -> list[str]:
        found = list_choices([field], editor.window.service.catalog, editor.metadata)
        return found.get(field.tag, [])

    widget: tk.Widget
    if field.kind == "ftVirtual":
        text = f"{field.value or '—'}  ({local(editor.dialog, 'Filled from other fields')})"
        widget = ttk.Label(row, text=text, wraplength=480)
        widget.grid(row=0, column=1, sticky="ew", padx=8, pady=4)
        return widget
    if field.kind == "ftText":
        text_box = tk.Text(row, height=3, width=40, wrap="word")
        text_box.insert("1.0", field.value)
        editor.custom_readers[field.tag] = functools.partial(text_box.get, "1.0", "end-1c")
        widget = text_box

        def write(value: str) -> None:
            text_box.delete("1.0", tk.END)
            text_box.insert("1.0", value)
    else:
        variable = tk.StringVar(value=field.value)
        editor.custom_readers[field.tag] = variable.get
        write = variable.set
        if field.kind == "ftBoolean":
            values = tuple(dict.fromkeys(("", "False", "True", field.value)))
            widget = ttk.Combobox(row, textvariable=variable, values=values, state="readonly")
        elif field.kind == "ftList":
            widget = _list_box(row, field, variable, known)
        else:
            widget = ttk.Entry(row, textvariable=variable)
    widget.grid(row=0, column=1, sticky="ew", padx=8, pady=4)
    if options.multi_values:
        ttk.Button(
            row,
            text=local(editor.dialog, "Values…"),
            command=lambda: ValuesDialog(
                editor.dialog, field, editor.custom_readers[field.tag](), known(), write
            ),
        ).grid(row=0, column=3, sticky="nw", padx=(0, 8), pady=4)
    editor.custom_writers[field.tag] = write
    editor.custom_widgets[field.tag] = widget
    return widget


def _list_box(
    row: ttk.Frame, field: CustomField, variable: tk.StringVar, known: Callable[[], list[str]]
) -> ttk.Combobox:
    options = field.options

    def suggest() -> tuple[str, ...]:
        box.typed = variable.get()  # type: ignore[attr-defined]
        current = () if options.multi_values else (field.value,)
        return tuple(dict.fromkeys(("", *known(), *current)))

    box = suggestion_box(row, suggest, textvariable=variable)
    if not options.list_use_catalog_values:
        box.configure(values=suggest())
    if options.multi_values:

        def chosen(_event: tk.Event) -> None:
            part = variable.get()
            if part:
                variable.set(add_part(getattr(box, "typed", ""), part, options))
            box.icursor(tk.END)

        box.bind("<<ComboboxSelected>>", chosen)
    if options.list_auto_complete:
        lengths = {"text": len(variable.get())}

        def released(_event: tk.Event) -> None:
            # Complete only after typing, so that Backspace can still shorten the text.
            grew = len(box.get()) > lengths["text"]
            if grew and not box.selection_present():
                _complete(box, field, known())
            text = box.get()
            selected = len(box.selection_get()) if box.selection_present() else 0
            lengths["text"] = len(text) - selected

        box.bind("<KeyRelease>", released)
    return box


def _complete(box: ttk.Combobox, field: CustomField, known: Sequence[str]) -> None:
    """Complete the value that is being typed. The added text stays selected."""
    text = box.get()
    if box.index(tk.INSERT) != len(text):
        return
    start = text
    if field.options.multi_values:
        start = text.rpartition(field.options.multi_value_separator)[2].lstrip()
    match = next((v for v in known if v.casefold().startswith(start.casefold())), "")
    if start and len(match) > len(start):
        box.insert(tk.END, match[len(start) :])
        box.selection_range(len(text), tk.END)
        box.icursor(len(text))


class ValuesDialog:
    """Edit the values of one field, one on each line."""

    def __init__(
        self,
        parent: tk.Toplevel,
        field: CustomField,
        value: str,
        known: Sequence[str],
        write: Callable[[str], None],
    ) -> None:
        self.field = field
        self.write = write
        self.dialog = dialog = tk.Toplevel(parent)
        dialog.title(field.label)
        dialog.transient(parent)
        for column in (0, 1):
            dialog.columnconfigure(column, weight=1)
        dialog.rowconfigure(1, weight=1)
        ttk.Label(dialog, text=local(dialog, "One value on each line")).grid(
            row=0, column=0, sticky="w", padx=8, pady=(8, 2)
        )
        self.lines = tk.Text(dialog, width=32, height=12, wrap="none")
        self.lines.grid(row=1, column=0, sticky="nsew", padx=8)
        self.lines.insert("1.0", "\n".join(field_parts(field, value)))
        self.known = tk.Listbox(dialog, width=28, height=12, selectmode="extended")
        if known:
            ttk.Label(dialog, text=local(dialog, "Known values")).grid(
                row=0, column=1, sticky="w", padx=8, pady=(8, 2)
            )
            self.known.grid(row=1, column=1, sticky="nsew", padx=8)
            self.known.insert(tk.END, *known)
            self.known.bind("<Double-Button-1>", lambda _event: self.add())
            self.known.bind("<Return>", lambda _event: self.add())
            ttk.Button(dialog, text=local(dialog, "Add to the values"), command=self.add).grid(
                row=2, column=1, sticky="w", padx=8, pady=4
            )
        buttons = ttk.Frame(dialog)
        buttons.grid(row=3, column=0, columnspan=2, sticky="e", padx=8, pady=8)
        ttk.Button(buttons, text=local(dialog, "Cancel"), command=self.close).pack(side="left")
        ttk.Button(buttons, text=local(dialog, "OK"), command=self.accept).pack(
            side="left", padx=(4, 0)
        )
        ask_before_close(dialog, dialog, self.values, self.close)
        make_modal(dialog, focus=self.lines)

    def values(self) -> list[str]:
        lines = (" ".join(line.split()) for line in self.lines.get("1.0", "end-1c").split("\n"))
        found: dict[str, str] = {}
        for line in lines:
            if line:
                found.setdefault(line.casefold(), line)
        return list(found.values())

    def add(self) -> None:
        present = self.values()
        folded = {value.casefold() for value in present}
        chosen = [self.known.get(index) for index in self.known.curselection()]
        present += [value for value in chosen if value.casefold() not in folded]
        self.lines.delete("1.0", tk.END)
        self.lines.insert("1.0", "\n".join(present))

    def accept(self) -> None:
        options = self.field.options
        separator = options.multi_value_separator
        values = self.values()
        text = join_parts(values, separator)
        if split_parts(text, separator, options.patch_values) != values:
            message = local(self.dialog, "A value cannot contain the separator {separator}")
            messagebox.showerror(
                self.field.label, message.format(separator=separator), parent=self.dialog
            )
            return
        if values != field_parts(self.field, self.field.value):
            self.write(text)
        else:
            # The same values keep the text that the catalog has.
            self.write(self.field.value)
        self.close()

    def close(self) -> None:
        parent = self.dialog.master
        self.dialog.destroy()
        if isinstance(parent, tk.Toplevel):
            parent.grab_set()
