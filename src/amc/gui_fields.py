"""Catalog properties and custom field definitions."""

from __future__ import annotations

import functools
import tkinter as tk
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from .catalog import CatalogProperties
from .custom_fields import CUSTOM_FIELD_TYPES, custom_field_definitions, populated_custom_fields
from .gui_common import _SERVICE_ERRORS, make_modal, suggestion_box
from .new_records import EXTRA_FIELDS, MOVIE_TEXT_FIELDS, default_values
from .suggestions import (
    SUGGESTED_EXTRA_FIELDS,
    SUGGESTED_FIELDS,
    extra_suggestions,
    field_suggestions,
)
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow


def edit_catalog_properties(self: CatalogWindow) -> None:
    properties = self.service.catalog.properties
    editable = self.service.is_writable
    dialog = tk.Toplevel(self)
    dialog.title("Catalog Properties")
    dialog.transient(self.winfo_toplevel())
    dialog.columnconfigure(1, weight=1)
    dialog.rowconfigure(3, weight=1)
    entries = []
    for row, (label, value) in enumerate(
        (("Owner", properties.owner), ("Email", properties.mail), ("Website", properties.site))
    ):
        ttk.Label(dialog, text=label).grid(row=row, column=0, sticky="w", padx=8, pady=4)
        entry = ttk.Entry(dialog, width=48)
        entry.insert(0, value)
        entry.grid(row=row, column=1, sticky="ew", padx=8, pady=4)
        if not editable:
            entry.configure(state="readonly")
        entries.append(entry)
    ttk.Label(dialog, text=local(self, "Description")).grid(
        row=3, column=0, sticky="nw", padx=8, pady=4
    )
    description = tk.Text(dialog, width=48, height=6, wrap="word")
    description.insert("1.0", properties.description)
    description.grid(row=3, column=1, sticky="nsew", padx=8, pady=4)
    if not editable:
        description.configure(state="disabled")

    def save_edit() -> None:
        owner, mail, site = (entry.get() for entry in entries)
        replacement = CatalogProperties(owner, mail, site, description.get("1.0", "end-1c"))
        try:
            if replacement != properties:
                self.service.set_catalog_properties(replacement)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(dialog, "Could not save catalog properties"), str(error), parent=dialog
            )
            return
        self.update_action_states()
        dialog.destroy()

    buttons = ttk.Frame(dialog)
    buttons.grid(row=4, column=0, columnspan=2, sticky="e", padx=8, pady=8)
    close = ttk.Button(buttons, text="Cancel" if editable else "Close", command=dialog.destroy)
    close.pack(side="left")
    if editable:
        ttk.Button(buttons, text="Save", command=save_edit).pack(side="left", padx=(4, 0))
    dialog.bind("<Escape>", lambda _event: dialog.destroy())
    make_modal(dialog, focus=entries[0] if editable else close)


def edit_new_record_defaults(self: CatalogWindow) -> None:
    """Edit the values that new movies and Extras start with."""
    if not self.service.is_writable:
        return
    try:
        stored = default_values(self.service.catalog.metadata)
    except ValueError as error:
        messagebox.showerror(local(self, "Default Values"), str(error), parent=self)
        return
    dialog = tk.Toplevel(self)
    dialog.title(local(self, "Default Values"))
    dialog.transient(self.winfo_toplevel())
    fields: dict[str, ttk.Entry] = {}
    checks: dict[str, tk.BooleanVar] = {}

    def add_group(
        title: str,
        names: Sequence[str],
        boxes: Mapping[str, str],
        suggest: Callable[[str], Sequence[str]],
        prefix: str = "",
    ) -> None:
        group = ttk.LabelFrame(dialog, text=local(self, title), padding=6)
        group.pack(fill="x", padx=8, pady=6)
        for slot, name in enumerate(names):
            row, column = divmod(slot, 2)
            label = local(self, name.replace("_", " ").title())
            ttk.Label(group, text=label).grid(row=row, column=column * 2, sticky="w", padx=6)
            field = suggestion_box(group, functools.partial(suggest, name), width=26)
            field.insert(0, str(stored.get(prefix + name, "")))
            field.grid(row=row, column=column * 2 + 1, sticky="ew", padx=6, pady=3)
            fields[prefix + name] = field
        last = (len(names) + 1) // 2
        for slot, (name, label) in enumerate(boxes.items()):
            checks[name] = tk.BooleanVar(dialog, value=bool(stored.get(name)))
            ttk.Checkbutton(group, text=local(self, label), variable=checks[name]).grid(
                row=last, column=slot * 2, columnspan=2, sticky="w", padx=6
            )

    movies = self.service.catalog
    add_group(
        "New movies",
        (*MOVIE_TEXT_FIELDS, "media_count", "framerate"),
        {"checked": "Checked", "date_today": "Set the date to today"},
        lambda name: field_suggestions(movies, name) if name in SUGGESTED_FIELDS else [],
    )
    add_group(
        "New Extras",
        EXTRA_FIELDS,
        {"extra_checked": "Checked"},
        lambda name: extra_suggestions(movies, name) if name in SUGGESTED_EXTRA_FIELDS else [],
        "extra_",
    )

    def accept() -> None:
        form = {name: field.get() for name, field in fields.items()}
        form.update({name: "1" for name, value in checks.items() if value.get()})
        try:
            self.service.set_new_record_defaults(form)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(local(self, "Default Values"), str(error), parent=dialog)
            return
        self.update_action_states()
        dialog.destroy()

    buttons = ttk.Frame(dialog)
    buttons.pack(anchor="e", padx=8, pady=8)
    ttk.Button(buttons, text=local(self, "Cancel"), command=dialog.destroy).pack(side="left")
    ttk.Button(buttons, text=local(self, "Save"), command=accept).pack(side="left", padx=(4, 0))
    dialog.bind("<Escape>", lambda _event: dialog.destroy())
    make_modal(dialog, focus=fields["category"])


def add_custom_field_definition(self: CatalogWindow) -> None:
    if not self.service.is_writable:
        return
    dialog = tk.Toplevel(self)
    dialog.title("Add Custom Field")
    dialog.transient(self.winfo_toplevel())
    dialog.columnconfigure(1, weight=1)
    fields: dict[str, ttk.Entry] = {}
    for row, label in enumerate(("Tag", "Display name")):
        ttk.Label(dialog, text=label).grid(row=row, column=0, sticky="w", padx=8, pady=4)
        fields[label] = ttk.Entry(dialog, width=36)
        fields[label].grid(row=row, column=1, sticky="ew", padx=8, pady=4)
    ttk.Label(dialog, text=local(self, "Type")).grid(row=2, column=0, sticky="w", padx=8, pady=4)
    kind = ttk.Combobox(dialog, state="readonly", values=tuple(CUSTOM_FIELD_TYPES))
    kind.current(0)
    kind.grid(row=2, column=1, sticky="ew", padx=8, pady=4)

    names = {"Native": "native", "XML": "amc_xml"}
    metadata = self.service.catalog.metadata
    available = [label for label, namespace in names.items() if namespace in metadata] or [
        "Native" if self.service.path.suffix.casefold() == ".amc" else "XML"
    ]
    namespace = tk.StringVar(dialog, value=available[0])
    if len(available) > 1:
        ttk.Label(dialog, text="Definition set").grid(row=3, column=0, sticky="w", padx=8, pady=4)
        ttk.Combobox(dialog, state="readonly", textvariable=namespace, values=available).grid(
            row=3, column=1, sticky="ew", padx=8, pady=4
        )

    def accept() -> None:
        try:
            self.service.add_custom_field_definition(
                namespace=names[namespace.get()],
                tag=fields["Tag"].get().strip(),
                label=fields["Display name"].get().strip(),
                field_type=CUSTOM_FIELD_TYPES[kind.get()],
            )
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(dialog, "Could not add custom field"), str(error), parent=dialog
            )
            return
        dialog.destroy()
        self.update_action_states()
        self.show_selected()

    buttons = ttk.Frame(dialog)
    buttons.grid(row=4, column=0, columnspan=2, sticky="e", padx=8, pady=8)
    ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="left")
    ttk.Button(buttons, text="Add", command=accept).pack(side="left", padx=(4, 0))
    dialog.bind("<Escape>", lambda _event: dialog.destroy())
    make_modal(dialog, focus=fields["Tag"])


def edit_custom_field_definitions(self: CatalogWindow) -> None:
    if not self.service.is_writable:
        return
    definitions = custom_field_definitions(self.service.catalog.metadata)
    if not definitions:
        return
    dialog = tk.Toplevel(self)
    dialog.title("Custom Field Definitions")
    dialog.transient(self.winfo_toplevel())
    dialog.columnconfigure(1, weight=1)
    dialog.rowconfigure(2, weight=1)

    ttk.Label(dialog, text="Field").grid(row=0, column=0, sticky="w", padx=8, pady=4)
    namespaces = {"native": "Native", "amc_xml": "XML"}
    picker = ttk.Combobox(
        dialog,
        state="readonly",
        width=44,
        values=[
            f"{item.label} ({item.tag}, {namespaces[item.namespace]} #{item.index + 1})"
            for item in definitions
        ],
    )
    picker.grid(row=0, column=1, sticky="ew", padx=8, pady=4)
    ttk.Label(dialog, text="Display name").grid(row=1, column=0, sticky="w", padx=8, pady=4)
    name = ttk.Entry(dialog)
    name.grid(row=1, column=1, sticky="ew", padx=8, pady=4)
    choices_label = ttk.Label(dialog, text=local(self, "List choices\n(one per line)"))
    choices_label.grid(row=2, column=0, sticky="nw", padx=8, pady=4)
    choices = tk.Text(dialog, width=44, height=8, wrap="none")
    choices.grid(row=2, column=1, sticky="nsew", padx=8, pady=4)

    counts = Counter(
        key
        for movie in self.service.catalog
        for key in populated_custom_fields(movie, self.service.catalog.metadata)
    )
    usage = ttk.Label(dialog)
    usage.grid(row=3, column=0, columnspan=2, sticky="w", padx=8)
    active_index = 0

    def show_definition(_event: tk.Event | None = None) -> None:
        nonlocal active_index
        selected = picker.current()
        previous = definitions[active_index]
        if selected != active_index and (
            name.get() != previous.label
            or choices.get("1.0", "end-1c") != "\n".join(previous.choices or ())
        ):
            if not messagebox.askyesno(
                local(dialog, "Discard changes?"),
                local(dialog, "Discard unsaved changes to this field?"),
                parent=dialog,
            ):
                picker.current(active_index)
                return
        active_index = selected
        definition = definitions[active_index]
        populated = counts[definition.namespace, definition.tag]
        usage.configure(
            text=f"Movies with a value — {populated}. Editing the label keeps the stored tag."
        )
        name.delete(0, tk.END)
        name.insert(0, definition.label)
        choices.configure(state="normal")
        choices.delete("1.0", tk.END)
        if definition.choices is not None:
            choices.insert("1.0", "\n".join(definition.choices))
        else:
            choices.configure(state="disabled")

    def save_edit() -> None:
        definition = definitions[picker.current()]
        label = name.get()
        updated_choices = definition.choices
        if updated_choices is not None:
            text = choices.get("1.0", "end-1c")
            if text != "\n".join(updated_choices):
                updated_choices = tuple(text.split("\n")) if text else ()
        try:
            if label != definition.label or updated_choices != definition.choices:
                self.service.edit_custom_field_definition(
                    definition, label=label, choices=updated_choices
                )
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(dialog, "Could not save custom field"), str(error), parent=dialog
            )
            return
        self.update_action_states()
        self.show_selected()
        dialog.destroy()

    buttons = ttk.Frame(dialog)
    buttons.grid(row=4, column=0, columnspan=2, sticky="e", padx=8, pady=8)
    ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="left")
    ttk.Button(buttons, text="Save", command=save_edit).pack(side="left", padx=(4, 0))
    from .review import structure_window

    def structure():
        field = definitions[active_index]
        if name.get() != field.label or choices.get("1.0", "end-1c") != "\n".join(
            field.choices or ()
        ):
            messagebox.showinfo(
                "Change Field Structure",
                local(self, "Save or revert the name and list choices first."),
                parent=dialog,
            )
            return
        structure_window(self, dialog, field)

    ttk.Button(buttons, text=local(dialog, "Structure…"), command=structure).pack(
        side="left", padx=4
    )
    picker.bind("<<ComboboxSelected>>", show_definition)
    picker.current(0)
    show_definition()
    dialog.bind("<Escape>", lambda _event: dialog.destroy())
    make_modal(dialog, focus=picker)
