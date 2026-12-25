"""The desktop window for custom field definitions and all their options."""

from __future__ import annotations

import tkinter as tk
from collections import Counter
from dataclasses import replace
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING

from .custom_fields import (
    custom_field_definitions,
    populated_custom_fields,
    template_tags,
)
from .dialog_keys import ask_before_close
from .field_definitions import (
    KIND_LABELS,
    DefinitionsPlan,
    export_definitions,
    plan_clear,
    plan_definitions,
    read_definitions,
)
from .field_options import (
    LIST_FLAGS,
    MEDIA_PROPERTIES,
    MULTI_KINDS,
    OPTION_LABELS,
    VALUE_SEPARATORS,
    FieldOptions,
)
from .gui_common import _SERVICE_ERRORS, make_modal
from .gui_folders import pick
from .schema_review import current_default
from .texts import local_error
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow

_MULTI_FLAGS = ("multi_values", "remove_parentheses", "patch_values")
_DEFINITION_FILES = "*.xml *.amc *.json"
_NAMESPACES = {"native": "Native", "amc_xml": "XML"}


def edit_custom_field_definitions(self: CatalogWindow) -> None:
    if self.service.is_writable:
        FieldDefinitionsDialog(self)


class FieldDefinitionsDialog:
    def __init__(self, window: CatalogWindow) -> None:
        self.window = window
        self.catalog = window.service.catalog
        self.definitions = custom_field_definitions(self.catalog.metadata)
        self.active = 0
        self.dialog = dialog = tk.Toplevel(window)
        dialog.title("Custom Field Definitions")
        dialog.transient(window.winfo_toplevel())
        dialog.columnconfigure(0, weight=1)
        dialog.rowconfigure(0, weight=1)
        body = ttk.Frame(dialog)
        body.grid(row=0, column=0, sticky="nsew")
        body.columnconfigure(1, weight=1)
        body.rowconfigure(6, weight=1)
        self._build_values(body)
        self._build_options(body)
        self.usage = ttk.Label(body, wraplength=780)
        self.usage.grid(row=7, column=0, columnspan=3, sticky="w", padx=8)
        self._build_buttons()
        if self.definitions:
            self.picker.current(0)
            self.load()
        else:
            self.usage.configure(
                text=self.say("No custom fields. Add one, or import definitions from a file.")
            )
            for widget in self._controls:
                widget["state"] = "disabled"
        ask_before_close(window, dialog, self.is_changed)
        make_modal(dialog, focus=self.picker)

    def say(self, text: str) -> str:
        return local(self.dialog, text)

    def _row(self, body: ttk.Frame, row: int, label: str, widget: tk.Widget) -> ttk.Label:
        caption = ttk.Label(body, text=self.say(label))
        caption.grid(row=row, column=0, sticky="nw", padx=8, pady=4)
        widget.grid(row=row, column=1, sticky="ew", padx=8, pady=4)
        self._controls.append(widget)
        return caption

    def _build_values(self, body: ttk.Frame) -> None:
        self._controls: list[tk.Widget] = []
        self.picker = ttk.Combobox(
            body,
            state="readonly",
            width=32,
            values=[
                f"{item.label} ({item.tag}, {self.say(_NAMESPACES[item.namespace])} #{item.index + 1})"
                for item in self.definitions
            ],
        )
        self._row(body, 0, "Field", self.picker)
        self.picker.bind("<<ComboboxSelected>>", self.select)
        self.name = ttk.Entry(body)
        self._row(body, 1, "Display name", self.name)
        self.kind = ttk.Label(body)
        self._row(body, 2, "Type", self.kind)
        self._controls.pop()
        self.extension = ttk.Entry(body)
        self._row(body, 3, OPTION_LABELS["extension"], self.extension)
        holder = ttk.Frame(body)
        holder.columnconfigure(0, weight=1)
        self.default = ttk.Entry(holder)
        self.default.grid(row=0, column=0, sticky="ew")
        self.insert_tag = ttk.Menubutton(holder, text=self.say("Insert field"))
        menu = tk.Menu(self.insert_tag, tearoff=False)
        for index, (tag, label) in enumerate(template_tags(self.catalog.metadata).items()):
            menu.add_command(
                label=self.say(label),
                columnbreak=index > 0 and index % 20 == 0,
                command=lambda tag=tag: self.default.insert(tk.INSERT, f"[{tag}]"),  # type: ignore[misc]
            )
        self.insert_tag.configure(menu=menu)
        self.default_label = self._row(body, 4, OPTION_LABELS["default_value"], holder)
        self._controls[-1] = self.default
        self.media_names = {self.say(text): name for name, text in MEDIA_PROPERTIES.items()}
        self.media = ttk.Combobox(body, state="readonly", values=list(self.media_names))
        self._row(body, 5, OPTION_LABELS["media_info"], self.media)
        self.choices = tk.Text(body, width=30, height=8, wrap="none")
        self._row(body, 6, "List choices\n(one per line)", self.choices)
        self.choices.grid_configure(sticky="nsew")

    def _build_options(self, body: ttk.Frame) -> None:
        side = ttk.Frame(body)
        side.grid(row=0, column=2, rowspan=7, sticky="nsew", padx=(0, 8), pady=4)
        self.flags: dict[str, tk.BooleanVar] = {}
        self.boxes: dict[str, ttk.Checkbutton] = {}

        def group(title: str, names: tuple[str, ...]) -> ttk.LabelFrame:
            frame = ttk.LabelFrame(side, text=self.say(title), padding=6)
            frame.pack(fill="x", pady=(0, 8))
            for name in names:
                self.flags[name] = tk.BooleanVar(self.dialog)
                box = ttk.Checkbutton(
                    frame,
                    text=self.say(OPTION_LABELS[name]),
                    variable=self.flags[name],
                    command=self.update_states,
                )
                box.pack(anchor="w")
                self.boxes[name] = box
                self._controls.append(box)
            return frame

        multi = group("Several values in one field", _MULTI_FLAGS)
        row = ttk.Frame(multi)
        row.pack(anchor="w", pady=(4, 0))
        ttk.Label(row, text=self.say("Separator")).pack(side="left")
        self.separator = ttk.Combobox(row, width=4, values=VALUE_SEPARATORS)
        self.separator.pack(side="left", padx=6)
        self._controls.append(self.separator)
        group("List", ("list_use_catalog_values", "list_auto_add", "list_sort"))
        group("Typing", ("list_auto_complete",))
        group("Scripts", ("excluded_in_scripts",))

    def _build_buttons(self) -> None:
        buttons = ttk.Frame(self.dialog)
        buttons.grid(row=1, column=0, sticky="ew", padx=8, pady=8)
        left = [
            ("Import…", self.import_file, True),
            ("Export…", self.export_file, bool(self.definitions)),
            ("Delete all…", self.clear, bool(self.definitions)),
        ]
        for text, command, enabled in left:
            ttk.Button(
                buttons,
                text=self.say(text),
                command=command,
                state="normal" if enabled else "disabled",
            ).pack(side="left", padx=(0, 4))
        right = [
            ("Save", self.save),
            ("Cancel", self.dialog.destroy),
            ("Structure…", self.structure),
        ]
        for text, command in right:
            button = ttk.Button(buttons, text=self.say(text), command=command)
            button.pack(side="right", padx=(4, 0))
            if text != "Cancel" and not self.definitions:
                button.configure(state="disabled")

    def load(self) -> None:
        """Show the active definition."""
        field = self.definitions[self.active]
        try:
            default = current_default(self.catalog.metadata, field)
        except ValueError:
            default = field.options.default_value
        self.shown = replace(field.options, default_value=default)
        count = Counter(
            key
            for movie in self.catalog
            for key in populated_custom_fields(movie, self.catalog.metadata)
        )[field.namespace, field.tag]
        self.usage.configure(
            text=self.say(
                "Movies with a value — {count}. Editing the label keeps the stored tag."
            ).format(count=count)
        )
        self.kind.configure(text=self.say(KIND_LABELS.get(field.kind, field.kind)))
        for widget, text in (
            (self.name, field.label),
            (self.extension, self.shown.extension),
            (self.default, default),
        ):
            widget.configure(state="normal")
            widget.delete(0, tk.END)
            widget.insert(0, text)
        labels = {name: label for label, name in self.media_names.items()}
        self.media.set(labels.get(self.shown.media_info, self.shown.media_info))
        self.separator.set(self.shown.multi_value_separator)
        for name, variable in self.flags.items():
            variable.set(getattr(self.shown, name))
        self.choices.configure(state="normal")
        self.choices.delete("1.0", tk.END)
        self.choices.insert("1.0", "\n".join(field.choices or ()))
        virtual = field.kind == "ftVirtual"
        self.default_label.configure(
            text=self.say("Template" if virtual else OPTION_LABELS["default_value"])
        )
        if virtual:
            self.insert_tag.grid(row=0, column=1, padx=(4, 0))
        else:
            self.insert_tag.grid_remove()
        self.update_states()

    def update_states(self) -> None:
        """Turn off the options that this type cannot have."""
        field = self.definitions[self.active]
        listed = field.kind == "ftList"
        multi = field.kind in MULTI_KINDS
        catalog_values = self.flags["list_use_catalog_values"].get()

        def state(enabled: bool) -> str:
            return "normal" if enabled else "disabled"

        for name in _MULTI_FLAGS:
            on = multi and (name == "multi_values" or self.flags["multi_values"].get())
            self.boxes[name].configure(state=state(on))
        self.separator.configure(state=state(multi and self.flags["multi_values"].get()))
        for name in LIST_FLAGS:
            on = listed and not (name == "list_auto_add" and catalog_values)
            self.boxes[name].configure(state=state(on))
        self.media.configure(state="disabled" if field.kind == "ftVirtual" else "readonly")
        self.choices["state"] = state(field.choices is not None and not catalog_values)

    def options(self) -> FieldOptions:
        media = self.media.get()
        return FieldOptions(
            extension=self.extension.get(),
            default_value=self.default.get(),
            media_info=self.media_names.get(media, media),
            multi_value_separator=self.separator.get(),
            **{name: variable.get() for name, variable in self.flags.items()},
        )

    def edited_choices(self) -> tuple[str, ...] | None:
        choices = self.definitions[self.active].choices
        text = self.choices.get("1.0", "end-1c")
        if choices is None or text == "\n".join(choices):
            return choices
        return tuple(text.split("\n")) if text else ()

    def is_changed(self) -> bool:
        if not self.definitions:
            return False
        field = self.definitions[self.active]
        return (
            self.name.get() != field.label
            or self.edited_choices() != field.choices
            or self.options() != self.shown
        )

    def select(self, _event: tk.Event | None = None) -> None:
        selected = self.picker.current()
        if selected == self.active:
            return
        if self.is_changed() and not messagebox.askyesno(
            self.say("Discard changes?"),
            self.say("Discard unsaved changes to this field?"),
            parent=self.dialog,
        ):
            self.picker.current(self.active)
            return
        self.active = selected
        self.load()

    def finish(self) -> None:
        self.window.update_action_states()
        self.window._toggle_custom_columns()
        self.window.show_selected()
        self.dialog.destroy()

    def save(self) -> None:
        field = self.definitions[self.active]
        try:
            if self.is_changed():
                options = self.options()
                self.window.service.edit_custom_field_definition(
                    field,
                    label=self.name.get(),
                    choices=self.edited_choices(),
                    options=options if options != self.shown else None,
                )
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                self.say("Could not save custom field"),
                local_error(self.dialog, error),
                parent=self.dialog,
            )
            return
        self.finish()

    def _is_saved(self, title: str) -> bool:
        if self.is_changed():
            messagebox.showinfo(
                self.say(title),
                self.say("Save or revert your changes to this field first."),
                parent=self.dialog,
            )
            return False
        return True

    def structure(self) -> None:
        from .review import structure_window

        if self._is_saved("Change Field Structure"):
            structure_window(self.window, self.dialog, self.definitions[self.active])

    def export_file(self) -> None:
        title = self.say("Export field definitions")
        name = pick(
            self.window,
            "export",
            filedialog.asksaveasfilename,
            parent=self.dialog,
            title=title,
            initialfile="CustomFields.xml",
            defaultextension=".xml",
            filetypes=[("XML", "*.xml")],
        )
        if not name:
            return
        try:
            count = export_definitions(self.catalog, name, self.window.path)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(title, local_error(self.dialog, error), parent=self.dialog)
            return
        self.usage.configure(
            text=self.say("Field definitions exported: {count}.").format(count=count)
        )

    def import_file(self) -> None:
        title = self.say("Import field definitions")
        if not self._is_saved("Import field definitions"):
            return
        name = pick(
            self.window,
            "import",
            filedialog.askopenfilename,
            parent=self.dialog,
            title=title,
            filetypes=[(self.say("Field definitions"), _DEFINITION_FILES)],
        )
        if not name:
            return
        try:
            plan = plan_definitions(
                self.catalog, read_definitions(Path(name)), self.window.service.path
            )
        except _SERVICE_ERRORS as error:
            messagebox.showerror(title, local_error(self.dialog, error), parent=self.dialog)
            return
        if not plan.changed:
            messagebox.showinfo(
                title, self.say("This catalog already has these definitions."), parent=self.dialog
            )
            return
        DefinitionsReview(self, plan, title)

    def clear(self) -> None:
        if not self._is_saved("Delete all custom fields"):
            return
        title = self.say("Delete all custom fields")
        try:
            plan = plan_clear(self.catalog)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(title, local_error(self.dialog, error), parent=self.dialog)
            return
        DefinitionsReview(self, plan, title)


class DefinitionsReview:
    """Show what an import or a deletion changes, before one save applies it."""

    def __init__(self, owner: FieldDefinitionsDialog, plan: DefinitionsPlan, title: str) -> None:
        self.owner = owner
        self.plan = plan
        self.dialog = dialog = tk.Toplevel(owner.dialog)
        dialog.title(title)
        dialog.transient(owner.dialog)
        dialog.geometry("820x420")
        dialog.columnconfigure(0, weight=1)
        dialog.rowconfigure(1, weight=1)
        say = self.say = owner.say
        lost = plan.lost
        ttk.Label(
            dialog,
            wraplength=780,
            text=(
                say("Values that will be deleted: {count}.").format(count=lost)
                if lost
                else say("No stored value is deleted.")
            )
            + " "
            + say("Undo reverses this change."),
        ).grid(row=0, column=0, sticky="w", padx=8, pady=8)
        frame = ttk.Frame(dialog)
        frame.grid(row=1, column=0, sticky="nsew", padx=8)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        columns = {
            "action": ("Action", 80),
            "field": ("Field", 230),
            "values": ("Values", 60),
            "converted": ("Converted", 80),
            "lost": ("Deleted", 70),
            "details": ("Details", 270),
        }
        self.table = ttk.Treeview(frame, columns=list(columns), show="headings")
        for name, (label, width) in columns.items():
            self.table.heading(name, text=say(label), anchor="w")
            self.table.column(name, width=width, stretch=name == "details")
        self.table.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(frame, command=self.table.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.table.configure(yscrollcommand=scroll.set)
        for change in plan.changes:
            details = [*change.details, *(f"{say('Deleted')}: {row}" for row in change.examples)]
            self.table.insert(
                "",
                "end",
                values=(
                    say(change.action),
                    f"{change.label} [{change.tag}]",
                    change.values,
                    change.converted,
                    change.lost,
                    details[0] if details else "",
                ),
            )
            for line in details[1:]:
                self.table.insert("", "end", values=("", "", "", "", "", line))
        buttons = ttk.Frame(dialog)
        buttons.grid(row=2, column=0, sticky="ew", padx=8, pady=8)
        cancel = ttk.Button(buttons, text=say("Cancel"), command=dialog.destroy)
        self.accept_button = ttk.Button(buttons, text=say("Apply changes"), command=self.apply)
        self.accept_button.pack(side="right", padx=(4, 0))
        cancel.pack(side="right")
        self.confirm = tk.BooleanVar(dialog, value=not lost)
        if lost:
            ttk.Checkbutton(
                buttons,
                text=say("Delete these values"),
                variable=self.confirm,
                command=self.update_state,
            ).pack(side="left")
        self.update_state()
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        make_modal(dialog, focus=cancel)

    def update_state(self) -> None:
        self.accept_button.configure(state="normal" if self.confirm.get() else "disabled")

    def apply(self) -> None:
        window = self.owner.window
        try:
            if window.service.catalog is not self.owner.catalog:
                raise ValueError("Catalog changed. Reopen this dialog.")
            window.service.replace_catalog(self.plan.catalog)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                self.dialog.title(), local_error(self.dialog, error), parent=self.dialog
            )
            return
        self.dialog.destroy()
        self.owner.finish()
        window._report_catalog_action("Custom fields saved. Undo reverses this change.")
