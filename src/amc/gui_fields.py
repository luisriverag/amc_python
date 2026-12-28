"""Catalog properties and custom field definitions."""

from __future__ import annotations

import codecs
import re
import tkinter as tk
import webbrowser
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING
from urllib.parse import quote, urlsplit

from .catalog import CatalogProperties
from .custom_fields import CUSTOM_FIELD_TYPES
from .dialog_keys import ask_before_close
from .export_settings import (
    XML_COPY_ENCODINGS,
    catalog_xml_encoding,
    find_setting,
    make_setting,
    with_setting,
)
from .gui_common import _IMAGE_FILETYPES, _SERVICE_ERRORS, make_modal, translate_choices
from .gui_folders import pick
from .gui_suggestions import list_box
from .new_records import (
    EXTRA_FIELDS,
    MORE_NUMBER_FIELDS,
    MORE_TEXT_FIELDS,
    MOVIE_TEXT_FIELDS,
    default_values,
)
from .presentation import COLOR_TAGS, file_details
from .supplementary import file_link
from .texts import local_error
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

    def open_contact(mail: bool) -> None:
        value = entries[1 if mail else 2].get().strip()
        try:
            if mail:
                if not re.fullmatch(r"[^@\s]+@[^@\s]+", value):
                    raise ValueError("Check the email address.")
                address = "mailto:" + quote(value, safe="@+.")
            else:
                parsed = urlsplit(value)
                if (
                    parsed.scheme not in {"https", "http"}
                    or not parsed.hostname
                    or parsed.username
                    or any(c.isspace() for c in value)
                ):
                    raise ValueError("Use an HTTP or HTTPS website.")
                address = value
            if not webbrowser.open(address):
                raise OSError(local(dialog, "No web browser opened the address."))
        except _SERVICE_ERRORS as error:
            messagebox.showerror(dialog.title(), local_error(dialog, error), parent=dialog)

    ttk.Button(dialog, text=local(dialog, "Write email"), command=lambda: open_contact(True)).grid(
        row=1, column=2, padx=6
    )
    ttk.Button(
        dialog, text=local(dialog, "Open website"), command=lambda: open_contact(False)
    ).grid(row=2, column=2, padx=6)
    entries[1].bind("<Control-Return>", lambda _: open_contact(True))
    entries[2].bind("<Control-Return>", lambda _: open_contact(False))
    details = file_details(self.service.path, self.service.catalog.metadata)
    details["Folder"] = str(self.service.path.resolve().parent)
    for row, (label, value) in enumerate(details.items(), start=4):
        ttk.Label(dialog, text=local(self, label)).grid(row=row, column=0, sticky="w", padx=8)
        shown = ttk.Entry(dialog, width=48)
        shown.insert(0, value)
        # Read-only, so that the text can still be copied.
        shown.configure(state="readonly")
        shown.grid(row=row, column=1, sticky="ew", padx=8, pady=2)

    def read_properties() -> CatalogProperties:
        owner, mail, site = (entry.get() for entry in entries)
        return CatalogProperties(owner, mail, site, description.get("1.0", "end-1c"))

    def choose_encoding() -> bool:
        value = encoding.get().strip().lower()
        if value not in XML_COPY_ENCODINGS:
            try:
                canonical = codecs.lookup(value).name
                value = next(
                    name for name in XML_COPY_ENCODINGS if codecs.lookup(name).name == canonical
                )
            except (LookupError, ValueError, StopIteration):
                messagebox.showerror(
                    dialog.title(),
                    local(dialog, "Choose an XML encoding from the list."),
                    parent=dialog,
                )
                encoding.focus_set()
                return False
        encoding.set(value)
        return True

    def remember_encoding() -> None:
        prefs = self._preferences
        last = make_setting("xml_copy", "", {"encoding": encoding.get()})
        self._preferences = replace(
            prefs, export_settings=with_setting(prefs.export_settings, last)
        )
        self._save_preferences()

    def save_edit() -> None:
        if not choose_encoding():
            return
        replacement = read_properties()
        try:
            changed_encoding = encoding.get() != initial_encoding
            if replacement != properties or changed_encoding:
                self.service.set_catalog_properties(
                    replacement, xml_encoding=encoding.get() if changed_encoding else None
                )
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(dialog, "Could not save catalog properties"),
                local_error(dialog, error),
                parent=dialog,
            )
            return
        self.update_action_states()
        dialog.destroy()

    def export_copy(draft: bool = False) -> None:
        if not choose_encoding():
            return
        destination = pick(
            self,
            "export",
            filedialog.asksaveasfilename,
            parent=dialog,
            title=local(self, "Export draft XML..." if draft else "Export saved XML..."),
            defaultextension=".xml",
            filetypes=(("AMC XML", "*.xml"),),
        )
        if not destination:
            return
        try:
            if Path(destination).suffix.casefold() != ".xml":
                raise ValueError("Choose an XML file.")
            self.service.export(
                destination,
                format="xml",
                xml_encoding=encoding.get(),
                xml_properties=read_properties() if draft else None,
            )
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self, "Could not export catalog"), local_error(dialog, error), parent=dialog
            )
            return
        remember_encoding()
        messagebox.showinfo(local(self, "Export complete"), destination, parent=dialog)

    export_row = 4 + len(details)
    ttk.Label(dialog, text=local(self, "XML encoding")).grid(
        row=export_row, column=0, sticky="w", padx=8, pady=4
    )
    xml = ttk.Frame(dialog)
    xml.grid(row=export_row, column=1, sticky="ew", padx=8, pady=4)
    encoding = ttk.Combobox(
        xml,
        values=XML_COPY_ENCODINGS,
        state="normal",
        width=14,
    )
    previous = find_setting(self._preferences.export_settings, "xml_copy", "")
    fallback = dict(previous.values).get("encoding", "utf-8") if previous else "utf-8"
    encoding.set(catalog_xml_encoding(self.service.catalog.metadata, fallback))
    initial_encoding = encoding.get()
    encoding.pack(side="left")
    ttk.Button(xml, text=local(self, "Export saved XML..."), command=export_copy).pack(
        side="left", padx=6
    )
    if editable:
        ttk.Button(
            xml, text=local(self, "Export draft XML..."), command=lambda: export_copy(True)
        ).pack(side="left")
    buttons = ttk.Frame(dialog)
    buttons.grid(row=export_row + 1, column=0, columnspan=2, sticky="e", padx=8, pady=8)
    close = ttk.Button(buttons, text="Cancel" if editable else "Close", command=dialog.destroy)
    close.pack(side="left")
    if editable:
        ttk.Button(buttons, text="Save", command=save_edit, default="active").pack(
            side="left", padx=(4, 0)
        )
    ask_before_close(
        self, dialog, state=lambda: (read_properties(), encoding.get() if editable else "")
    )
    make_modal(dialog, focus=entries[0] if editable else close)


def edit_new_record_defaults(
    self: CatalogWindow, *, extra: bool = False, parent: tk.Misc | None = None
) -> None:
    """Edit the values that new movies and Extras start with."""
    if not self.service.is_writable:
        return
    try:
        stored = default_values(self.service.catalog.metadata)
    except ValueError as error:
        messagebox.showerror(local(self, "Default Values"), local_error(self, error), parent=self)
        return
    dialog = tk.Toplevel(parent or self)
    dialog.title(local(self, "Default Values"))
    dialog.transient((parent or self).winfo_toplevel())
    if parent is not None:

        def restore(event: tk.Event) -> None:
            if event.widget is dialog and parent.winfo_exists():
                parent.grab_set()

        dialog.bind("<Destroy>", restore, add="+")
    pages = ttk.Notebook(dialog)
    pages.pack(fill="both", expand=True, padx=8, pady=(8, 0))
    pages.enable_traversal()
    fields: dict[str, ttk.Entry | tk.Text] = {}
    checks: dict[str, tk.BooleanVar] = {}

    def add_picture(group: ttk.Frame, row: int, name: str) -> None:
        def browse() -> None:
            chosen = pick(
                self,
                "pictures",
                filedialog.askopenfilename,
                parent=dialog,
                title=local(self, "Choose poster"),
                filetypes=_IMAGE_FILETYPES,
            )
            if chosen:
                entry.delete(0, "end")
                entry.insert(0, file_link(Path(chosen), self.service.path))

        ttk.Label(group, text=local(self, "Picture")).grid(row=row, column=0, sticky="w", padx=6)
        entry = ttk.Entry(group)
        entry.insert(0, str(stored.get(name, "")))
        entry.grid(row=row, column=1, columnspan=2, sticky="ew", padx=6, pady=3)
        ttk.Button(group, text=local(self, "Browse"), command=browse).grid(
            row=row, column=3, sticky="w", padx=6
        )
        fields[name] = entry

    def add_group(
        title: str,
        names: Sequence[str],
        boxes: Mapping[str, str],
        lists: str = "",
        prefix: str = "",
        picture: bool = True,
    ) -> ttk.Frame:
        group = ttk.Frame(pages, padding=6)
        pages.add(group, text=local(self, title))
        # The fields give way when the labels of a language are long.
        group.columnconfigure((1, 3), weight=1, minsize=100)
        for slot, name in enumerate(names):
            row, column = divmod(slot, 2)
            label = local(self, name.replace("_", " ").title())
            ttk.Label(group, text=label).grid(row=row, column=column * 2, sticky="w", padx=6)
            field: ttk.Entry | tk.Text
            if name == "comments":
                field = tk.Text(group, height=3, width=18, wrap="word", undo=True)
                field.insert("1.0", str(stored.get(prefix + name, "")))
            else:
                field = list_box(self, group, lists + name, width=18)
                field.insert(0, str(stored.get(prefix + name, "")))
            field.grid(row=row, column=column * 2 + 1, sticky="ew", padx=6, pady=3)
            fields[prefix + name] = field
        last = (len(names) + 1) // 2
        for slot, (name, label) in enumerate(boxes.items()):
            checks[name] = tk.BooleanVar(dialog, value=bool(stored.get(name)))
            ttk.Checkbutton(group, text=local(self, label), variable=checks[name]).grid(
                row=last + 1, column=slot * 2, columnspan=2, sticky="w", padx=6
            )
        if picture:
            add_picture(group, last, f"{prefix}picture")
        return group

    movies = add_group(
        "New movies",
        (*MOVIE_TEXT_FIELDS, "media_count", "framerate"),
        {"checked": "Checked", "date_today": "Set the date to today"},
    )
    tags = [local(self, label) for label, _ in COLOR_TAGS]
    ttk.Label(movies, text=local(self, "Color Tag")).grid(row=9, column=0, sticky="w", padx=6)
    color = ttk.Combobox(movies, values=tags, state="readonly", width=18)
    tag = stored.get("color_tag", 0)
    color.current(tag if isinstance(tag, int) and 0 <= tag < len(tags) else 0)
    color.grid(row=9, column=1, sticky="ew", padx=6, pady=3)
    add_group("More movie fields", (*MORE_TEXT_FIELDS, *MORE_NUMBER_FIELDS), {}, picture=False)
    add_group(
        "New Extras",
        EXTRA_FIELDS,
        {"extra_checked": "Checked"},
        "extra:",
        "extra_",
    )

    def accept() -> None:
        form = {
            name: field.get("1.0", "end-1c") if isinstance(field, tk.Text) else field.get()
            for name, field in fields.items()
        }
        form.update({name: "1" for name, value in checks.items() if value.get()})
        form["color_tag"] = str(color.current())
        try:
            self.service.set_new_record_defaults(form)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self, "Default Values"), local_error(dialog, error), parent=dialog
            )
            return
        self.update_action_states()
        dialog.destroy()

    def clear_defaults() -> None:
        extras = pages.index("current") == 2
        for key, field in fields.items():
            if key.startswith("extra_") == extras:
                if isinstance(field, tk.Text):
                    field.delete("1.0", "end")
                else:
                    field.delete(0, "end")
        for key, value in checks.items():
            if key.startswith("extra_") == extras:
                value.set(False)
        if not extras:
            color.current(0)

    buttons = ttk.Frame(dialog)
    buttons.pack(anchor="e", padx=8, pady=8)
    clear = ttk.Button(buttons, command=clear_defaults)
    clear.pack(side="left", padx=(0, 16))

    def caption(event: tk.Event | None = None) -> None:
        clear.configure(
            text=local(
                self,
                "Clear Extra defaults" if pages.index("current") == 2 else "Clear movie defaults",
            )
        )

    pages.bind("<<NotebookTabChanged>>", caption)
    pages.select(2 if extra else 0)
    if parent is not None:
        dialog.title(
            local(self, "Default Values")
            + " · "
            + local(self, "New Extras" if extra else "New movies")
        )
        for index in (0, 1) if extra else (2,):
            pages.hide(index)
        dialog.update_idletasks()
    caption()
    ttk.Button(buttons, text=local(self, "Cancel"), command=dialog.destroy).pack(side="left")
    ttk.Button(buttons, text=local(self, "Save"), command=accept, default="active").pack(
        side="left", padx=(4, 0)
    )
    ask_before_close(self, dialog)
    make_modal(dialog, focus=fields["extra_title" if extra else "category"])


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
    translate_choices(self, kind)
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
                local(dialog, "Could not add custom field"),
                local_error(dialog, error),
                parent=dialog,
            )
            return
        dialog.destroy()
        self.update_action_states()
        self.show_selected()

    buttons = ttk.Frame(dialog)
    buttons.grid(row=4, column=0, columnspan=2, sticky="e", padx=8, pady=8)
    ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="left")
    ttk.Button(buttons, text="Add", command=accept, default="active").pack(side="left", padx=(4, 0))
    ask_before_close(self, dialog)
    make_modal(dialog, focus=fields["Tag"])
