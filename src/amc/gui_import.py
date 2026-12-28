"""Review window for a catalog import."""

from __future__ import annotations

import functools
import tkinter as tk
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from tkinter import font, messagebox, ttk
from typing import TYPE_CHECKING

from .catalog import Catalog
from .csv_custom import CustomColumns, is_custom
from .csv_format import (
    DATE_ORDERS,
    EXTRA_COLUMNS,
    EXTRA_SEPARATOR,
    SEPARATORS,
    CsvFormat,
    check_characters,
    csv_format_from_text,
    date_order,
    extra_label,
    parse_quote,
    parse_separator,
    separator_name,
)
from .csv_sources import CsvGuess
from .export_settings import find_setting, make_setting, matching_map, with_setting
from .gui_common import _SERVICE_ERRORS, make_modal, show_context_help, translate_choices
from .gui_saved_choices import ColumnMapBar, remember_map, saved_map_name
from .import_pictures import IMPORT_PICTURES, ImportPictures
from .import_plan import (
    EXTRAS_EXISTING,
    MATCH_KEYS,
    MODES,
    UPDATE_FIELDS,
    ImportPlan,
    find_matches,
    plan_import,
    update_fields,
)
from .picture_tools import PictureResult
from .texts import local_error
from .title_display import shown_title
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow

# All fields can find the matching movies. The usual ones come first.
_MATCH_LABELS = {label: key for key, label in MATCH_KEYS.items()} | {
    name.replace("_", " ").capitalize(): name
    for name in UPDATE_FIELDS
    if name not in {"url", "checked"}
}
_NOTE_LINES = 4
_IGNORE = "Do not import"
_KEEP = "Keep as extra value"


_ONE_BYTE = {
    "Windows-1252": "cp1252",
    "Windows-1250 (Central Europe)": "cp1250",
    "Windows-1251 (Cyrillic)": "cp1251",
    "Windows-1253 (Greek)": "cp1253",
    "Windows-1254 (Turkish)": "cp1254",
    "ISO 8859-15": "iso8859-15",
    "Mac Roman": "mac-roman",
}
_ENCODINGS = {"UTF-8": "utf-8-sig", "UTF-16": "utf-16", **_ONE_BYTE}
_AUTOMATIC = "Automatic"
# The review can read these files again with another encoding.
XML_ENCODINGS = {_AUTOMATIC: "", **_ENCODINGS}
AMC_ENCODINGS = {_AUTOMATIC: "", **_ONE_BYTE}


@dataclass(frozen=True)
class CsvReading:
    """How to read one CSV file."""

    separator: str
    encoding: str
    format: CsvFormat
    auto_assign: bool = True

    def options(self) -> dict[str, str]:
        return {
            "quote": self.format.quote,
            "extra_separator": self.format.extra_separator,
            "line_break": self.format.line_break or "",
            "headings": str(int(self.format.headings)),
            "auto_assign": str(int(self.auto_assign)),
            "dates": date_order(self.format),
        }

    def remember(self, window: CatalogWindow) -> None:
        """Offer the same choices for the next file."""
        values = self.options()
        preferences = window._preferences
        window._preferences = replace(
            preferences,
            csv_delimiter=separator_name(self.separator),
            csv_encoding=self.encoding,
            export_settings=with_setting(
                preferences.export_settings, make_setting("csv_import", "", values)
            ),
        )
        window._save_preferences()


@dataclass(frozen=True)
class CsvSource:
    window: CatalogWindow
    path: str
    reading: CsvReading

    def __call__(self, columns: dict[str, str]) -> Catalog:
        return self.window.service.prepare_import(
            self.path,
            csv_delimiter=self.reading.separator,
            csv_encoding=self.reading.encoding,
            csv_format=self.reading.format,
            csv_columns=columns,
        )


def _csv_choice(
    window: CatalogWindow, dialog: tk.Misc, row: int, label: str, values: Iterable[str], start: str
) -> ttk.Combobox:
    ttk.Label(dialog, text=local(window, label)).grid(row=row, column=0, sticky="w", padx=12)
    box = ttk.Combobox(dialog, values=tuple(values), width=18)
    box.set(start)
    box.grid(row=row, column=1, sticky="w", padx=(0, 12), pady=3)
    return translate_choices(window, box)


def _csv_options(
    window: CatalogWindow, dialog: tk.Misc, stored: dict[str, str]
) -> Callable[[str, str], CsvReading]:
    choice = functools.partial(_csv_choice, window, dialog)
    quote = choice(
        3, "Quote character", ('"', "'", "`", "None"), stored.get("quote", '"') or "None"
    )
    extras = choice(
        4, "Between Extras", (EXTRA_SEPARATOR, "<&>"), stored.get("extra_separator") or "<+>"
    )
    breaks = choice(5, "Text that stands for a line break", ("", "|", "<br>"), "")
    breaks.set(stored.get("line_break", ""))
    dates = choice(
        6,
        "Dates such as 03/04/2020",
        DATE_ORDERS.values(),
        DATE_ORDERS[stored.get("dates", "auto")],
    )
    dates.configure(state="readonly")
    headings = tk.BooleanVar(dialog, value=stored.get("headings") != "0")
    ttk.Checkbutton(
        dialog, text=local(window, "The first row holds the headings"), variable=headings
    ).grid(row=7, column=0, columnspan=2, sticky="w", padx=12)
    ttk.Label(
        dialog,
        text=local(window, "Without headings, the columns are 1, 2, 3. Choose their fields next."),
        wraplength=420,
    ).grid(row=8, column=0, columnspan=2, sticky="w", padx=12)
    automatic = tk.BooleanVar(dialog, value=stored.get("auto_assign") != "0")
    assign = ttk.Checkbutton(
        dialog, text=local(window, "Assign fields by heading"), variable=automatic
    )
    assign.grid(row=9, column=0, columnspan=2, sticky="w", padx=12)

    def enable_assignment(*args: object) -> None:
        assign.state(["!disabled" if headings.get() else "disabled"])

    headings.trace_add("write", enable_assignment)
    enable_assignment()

    def read(character: str, encoding: str) -> CsvReading:
        check_characters(character, parse_quote(quote.get()))
        order = next(key for key, label in DATE_ORDERS.items() if label == dates.get())
        layout = csv_format_from_text(
            quote.get(), extras.get(), breaks.get(), headings.get(), order
        )
        return CsvReading(character, encoding, layout, automatic.get())

    return read


def ask_csv_reading(
    window: CatalogWindow, name: str, guess: CsvGuess | None = None
) -> CsvReading | None:
    """Ask how to read a CSV file. Returns None when cancelled.

    *guess* is what the file looks like. It comes before the last choices.
    """
    preferences = window._preferences
    last = find_setting(preferences.export_settings, "csv_import", "")
    stored = dict(last.values) if last else {}
    dialog = tk.Toplevel(window)
    dialog.title(local(window, "CSV import"))
    dialog.transient(window.winfo_toplevel())
    ttk.Label(dialog, text=name, wraplength=420).grid(
        row=0, column=0, columnspan=2, sticky="w", padx=12, pady=(12, 6)
    )

    choice = functools.partial(_csv_choice, window, dialog)
    try:
        start = separator_name(parse_separator(preferences.csv_delimiter))
    except ValueError:
        start = "Comma"
    encodings = {key: label for label, key in _ENCODINGS.items()}
    known = encodings.get(preferences.csv_encoding, "UTF-8")
    if guess is not None:
        start = separator_name(guess.separator) if guess.separator else start
        # Nothing in a file tells one single-byte encoding from another.
        if guess.encoding != "cp1252" or known not in _ONE_BYTE:
            known = encodings.get(guess.encoding, "UTF-16")
    separator = choice(1, "Separator", SEPARATORS, start)
    encoding = choice(2, "Text encoding", _ENCODINGS, known)
    encoding.configure(state="readonly")
    read_options = _csv_options(window, dialog, stored)
    chosen: list[CsvReading] = []

    def accept(_event: tk.Event | None = None) -> None:
        try:
            character = parse_separator(separator.get())
            reading = read_options(character, _ENCODINGS[encoding.get()])
        except ValueError as error:
            messagebox.showerror(
                local(window, "CSV import"), local_error(dialog, error), parent=dialog
            )
            return
        chosen.append(reading)
        dialog.destroy()

    buttons = ttk.Frame(dialog)
    buttons.grid(row=10, column=0, columnspan=2, sticky="e", padx=12, pady=12)
    ttk.Button(buttons, text=local(window, "Cancel"), command=dialog.destroy).pack(
        side="left", padx=(0, 4)
    )
    ttk.Button(buttons, text=local(window, "Continue"), command=accept).pack(side="left")
    dialog.bind("<Return>", accept)
    dialog.bind("<Escape>", lambda _event: dialog.destroy())
    make_modal(dialog, focus=separator)
    dialog.wait_window()
    return chosen[0] if chosen else None


def picture_report(window: CatalogWindow, result: PictureResult) -> str:
    """Describe pictures that an import could not change. It is empty when all went well."""
    if not result.problems:
        return ""
    title = local(window, "These pictures kept their link:")
    return "\n\n" + "\n".join((title, *result.problems[:10]))


def fitted_columns(
    columns: Iterable[tuple[str, str]],
    headers: Mapping[str, str],
    metadata: Mapping[str, object] | None = None,
) -> dict[str, str]:
    """Apply a map to the headings of a file. Other headings keep their field.

    A custom field that the catalog does not have becomes an extra value.
    """
    custom = CustomColumns(metadata)
    targets = {heading.casefold(): custom.target(target) for heading, target in columns}
    targets = {
        heading: "extras" if is_custom(target) and target not in custom.fields else target
        for heading, target in targets.items()
    }
    return {heading: targets.get(heading.casefold(), old) for heading, old in headers.items()}


def _mapping_labels(window: CatalogWindow) -> dict[str, str]:
    names = ("number", *UPDATE_FIELDS)
    labels = {name: name.replace("_", " ").capitalize() for name in names}
    labels |= {name: extra_label(name) for name in EXTRA_COLUMNS}
    custom = CustomColumns(window.service.catalog.metadata).fields
    labels |= {name: f"{item.label} [{item.tag}]" for name, item in custom.items()}
    return labels


class ColumnMapDialog:
    """Choose the movie field for each heading, or load a saved map."""

    def __init__(self, review: ImportReview, embedded: ttk.Frame | None = None) -> None:
        self.review = review
        window = review.window
        self.dialog = dialog = review.dialog if embedded is not None else tk.Toplevel(review.dialog)
        self.labels = _mapping_labels(window)
        self.targets = {label: name for name, label in self.labels.items()}
        self.targets |= {_IGNORE: "", _KEEP: "extras"}
        self.boxes: dict[str, ttk.Combobox] = {}
        if embedded is not None:
            self._build_boxes(embedded)
            return
        dialog.title(local(window, "CSV Columns"))
        dialog.transient(review.dialog)
        middle = ttk.Frame(dialog)
        middle.pack(side="top", fill="both", expand=True)
        self._build_boxes(middle)
        self.saved = ColumnMapBar(window, dialog, dialog, read=self.columns, apply=self.set_columns)
        self.saved.frame.pack(before=middle, anchor="w", padx=8, pady=(8, 0))
        buttons = ttk.Frame(dialog)
        buttons.pack(side="bottom", anchor="e", padx=8, pady=8)
        if any(review.automatic.values()):
            ttk.Button(
                buttons,
                text=local(window, "Assign fields by heading"),
                command=lambda: self.set_columns(review.automatic),
            ).pack(side="left", padx=4)
        ttk.Button(
            buttons,
            text=local(window, "Clear assignments"),
            command=lambda: self.set_columns(dict.fromkeys(review.headers, "")),
        ).pack(side="left", padx=4)
        ttk.Button(buttons, text=local(window, "Cancel"), command=dialog.destroy).pack(side="left")
        ttk.Button(buttons, text=local(window, "Apply"), command=self.accept).pack(
            side="left", padx=(4, 0)
        )
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        make_modal(dialog, focus=next(iter(self.boxes.values()), None))
        review.dialog.wait_window(dialog)

    def _build_boxes(self, parent: ttk.Frame) -> None:
        canvas = tk.Canvas(parent, highlightthickness=0, width=440, height=340)
        scroll = ttk.Scrollbar(parent, command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        frame = ttk.Frame(canvas, padding=8)
        content = canvas.create_window((0, 0), window=frame, anchor="nw")
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(content, width=event.width))
        frame.columnconfigure(0, weight=1)

        def reveal(event: tk.Event) -> None:
            box = event.widget
            if box.winfo_y() < canvas.canvasy(
                0
            ) or box.winfo_y() + box.winfo_height() > canvas.canvasy(canvas.winfo_height()):
                canvas.yview_moveto(box.winfo_y() / max(1, frame.winfo_height()))

        frame.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
        choices = (_IGNORE, _KEEP, *self.labels.values())
        for row, (header, target) in enumerate(self.review.headers.items()):
            ttk.Label(frame, text=header[:60], width=1).grid(
                row=row, column=0, sticky="ew", padx=(0, 10)
            )
            box = ttk.Combobox(frame, values=choices, state="readonly", width=26)
            box.set(self.label(target))
            box.grid(row=row, column=1, pady=2)
            self.boxes[header] = box
            box.bind("<FocusIn>", reveal)
            box.bind("<Delete>", lambda event: event.widget.set(_IGNORE))
            menu = tk.Menu(box, tearoff=False)
            menu.add_command(
                label=local(self.review.window, "Do not import this field"),
                command=functools.partial(box.set, _IGNORE),
            )

            def popup(event: tk.Event, menu: tk.Menu = menu) -> str:
                event.widget.focus_set()
                menu.tk_popup(
                    event.widget.winfo_rootx(),
                    event.widget.winfo_rooty() + event.widget.winfo_height(),
                )
                return "break"

            box.bind("<Button-3>", popup)
            box.bind("<Shift-F10>", popup)
        scroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

    def label(self, target: str) -> str:
        return self.labels.get(target, _KEEP if target else _IGNORE)

    def columns(self) -> dict[str, str]:
        return {header: self.targets[box.get()] for header, box in self.boxes.items()}

    def set_columns(self, columns: Mapping[str, str]) -> None:
        metadata = self.review.window.service.catalog.metadata
        for header, target in fitted_columns(columns.items(), self.columns(), metadata).items():
            self.boxes[header].set(self.label(target))

    def accept(self) -> None:
        if self.review.use_columns(self.columns(), parent=self.dialog):
            self.dialog.destroy()


def _show_import_preview(
    self: CatalogWindow,
    incoming: Catalog,
    headers: dict[str, str] | None = None,
    reload: Callable[[dict[str, str]], Catalog] | None = None,
    reread: Reread | None = None,
    *,
    automatic: dict[str, str] | None = None,
) -> None:
    ImportReview(self, incoming, headers or {}, reload, reread, automatic=automatic)


@dataclass(frozen=True)
class Reread:
    """Read a file that is not CSV again. *encodings* can be empty."""

    read: Callable[[str], Catalog]
    encodings: Mapping[str, str]


class ImportReview:
    """Choose rows, matching and fields.

    *reload* reads a CSV file with other columns, and *reread* any other file.
    """

    def __init__(
        self,
        window: CatalogWindow,
        incoming: Catalog,
        headers: dict[str, str],
        reload: Callable[[dict[str, str]], Catalog] | None,
        reread: Reread | None = None,
        *,
        query: bool = False,
        automatic: dict[str, str] | None = None,
    ) -> None:
        self.query = query
        stored_import = find_setting(window._preferences.export_settings, "catalog_import", "")
        self.fit_on_reload = tk.BooleanVar(
            window, value=bool(stored_import and dict(stored_import.values).get("auto_size") == "1")
        )
        self.applied = False
        self.window = window
        self.reread = reread
        self.incoming = incoming
        self.headers = headers
        self.automatic = headers if automatic is None else automatic
        self.reload = reload
        self.dialog = tk.Toplevel(window)
        self.dialog.title(local(self.window, "Review catalog import"))
        self.dialog.transient(window.winfo_toplevel())
        self.body = ttk.Frame(self.dialog, padding=12)
        self.body.pack(fill="both", expand=True)
        self.body.columnconfigure(1, weight=1)
        self.body.rowconfigure(4, weight=1)
        self.counts = ttk.Label(self.body)
        self.counts.grid(row=0, column=0, columnspan=3, sticky="w")
        self._build_choices()
        self._build_rows()
        self._build_fields()
        self._build_pictures()
        self._build_notes()
        self._build_buttons()
        self._suggest_map()
        self.fill_rows()
        self.show_notes()
        self.dialog.bind("<Escape>", lambda _event: self.dialog.destroy())
        make_modal(self.dialog, focus=self.policy_box)

    def _build_choices(self) -> None:
        self.policy = tk.StringVar(self.dialog, value=MODES["renumber"])
        self.match = tk.StringVar(self.dialog, value=MATCH_KEYS["number"])
        self.match_labels = dict(_MATCH_LABELS)
        self.keep_blank = tk.BooleanVar(self.dialog, value=True)
        ttk.Label(self.body, text=local(self.window, "Matching movies")).grid(
            row=1, column=0, sticky="w", pady=(8, 0)
        )
        policy_row = ttk.Frame(self.body)
        policy_row.grid(row=1, column=1, sticky="w", padx=6, pady=(8, 0))
        self.policy_box = ttk.Combobox(
            policy_row,
            textvariable=self.policy,
            values=tuple(MODES.values()),
            state="readonly",
            width=34,
        )
        translate_choices(self.window, self.policy_box, self.policy)
        self.policy_box.pack(side="left")
        self.allow_duplicates = tk.BooleanVar(self.dialog)
        self.duplicates = ttk.Checkbutton(
            policy_row,
            text=local(self.window, "Allow duplicates"),
            variable=self.allow_duplicates,
            command=lambda: self.policy.set(
                MODES["renumber" if self.allow_duplicates.get() else "skip"]
            ),
        )
        self.duplicates.pack(side="left", padx=6)
        ttk.Label(self.body, text=local(self.window, "Match by")).grid(row=2, column=0, sticky="w")
        # A custom field of the catalog has its own name in every language.
        custom = CustomColumns(self.window.service.catalog.metadata).fields
        self.match_labels |= {f"{item.label} [{item.tag}]": key for key, item in custom.items()}
        match = ttk.Combobox(
            self.body,
            textvariable=self.match,
            values=tuple(self.match_labels),
            state="readonly",
            width=34,
        )
        translate_choices(self.window, match, self.match).grid(
            row=2, column=1, sticky="w", padx=6, pady=4
        )

    def _build_rows(self) -> None:
        holder = ttk.Frame(self.body)
        holder.grid(row=4, column=0, columnspan=2, sticky="nsew", pady=(6, 0))
        columns: list[tuple[str, str, int]] = [
            ("use", "☑", 34),
            ("number", "Number", 70),
            ("title", "Title", 260),
            ("year", "Year", 60),
            ("match", "Matches", 80),
        ]
        self.original_widths = {key: width for key, _, width in columns}
        self.headings: dict[str, str] = {}
        self.sorted_by = ("", False)
        self.table = ttk.Treeview(
            holder,
            columns=[key for key, _, _ in columns],
            show="headings",
            height=10,
            selectmode="extended",
            style="Catalog.Treeview",
        )
        for key, label, width in columns:
            self.headings[key] = local(self.window, label)
            self.table.heading(
                key, text=self.headings[key], command=functools.partial(self.sort_rows, key)
            )
            self.table.column(key, width=width, stretch=key == "title")
        self._build_row_tools(holder)
        horizontal = ttk.Scrollbar(holder, orient="horizontal", command=self.table.xview)
        horizontal.pack(side="bottom", fill="x")
        self.table.configure(xscrollcommand=horizontal.set)
        scroll = ttk.Scrollbar(holder, command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(side="left", fill="both", expand=True)
        self.table.bind("<space>", self.toggle_rows)
        self.table.bind("<ButtonRelease-1>", self.click_row)
        self.row_menu = tk.Menu(self.table, tearoff=False)
        for label, check in (("Check existing movies", True), ("Uncheck existing movies", False)):
            self.row_menu.add_command(
                label=local(self.window, label),
                command=functools.partial(self.mark_existing, check),
            )

        self.row_menu.add_separator()
        for policy in ("renumber", "skip"):
            self.row_menu.add_radiobutton(
                label=local(self.window, MODES[policy]), value=MODES[policy], variable=self.policy
            )

        def popup(event: tk.Event) -> str:
            self.row_menu.tk_popup(event.x_root, event.y_root)
            return "break"

        self.table.bind("<Button-3>", popup)
        self.table.bind("<Shift-F10>", popup)
        self.table.bind("<Control-e>", lambda _: self.mark_existing(True))
        self.table.bind("<Control-Shift-E>", lambda _: self.mark_existing(False))
        if self.reload is not None:
            self.row_menu.add_separator()
            self.row_menu.add_command(
                label=local(self.window, "Columns..."), command=self.choose_columns
            )

    def mark_existing(self, checked: bool) -> str:
        matched = {i for i, n in enumerate(self.matches) if n}
        self.set_checked(self.checked | matched if checked else self.checked - matched)
        return "break"

    def _reader_controls(self, holder: ttk.Frame, source: CsvSource) -> None:
        """Reparse in the preview, retaining assignments by heading when possible."""
        from pathlib import Path
        from tkinter import filedialog

        from .storage import csv_headers, reads_as_csv

        bar = ttk.Frame(holder)
        bar.pack(side="top", anchor="w", pady=(0, 5))
        ttk.Label(bar, text=local(self.window, "Separator")).pack(side="left")
        separator = ttk.Combobox(bar, values=tuple(SEPARATORS), width=10)
        separator.set(separator_name(source.reading.separator))
        translate_choices(self.window, separator).pack(side="left", padx=4)
        encoding = ttk.Combobox(bar, values=tuple(_ENCODINGS), state="readonly", width=18)
        encoding.current(
            tuple(_ENCODINGS.values()).index(
                "utf-8-sig" if source.reading.encoding == "utf-8" else source.reading.encoding
            )
        )
        translate_choices(self.window, encoding).pack(side="left", padx=4)

        def reread(
            current: CsvReading | None = None, mapping: dict[str, str] | None = None, path: str = ""
        ) -> bool:
            assert isinstance(self.reload, CsvSource)
            try:
                if current is None:
                    current = replace(
                        self.reload.reading,
                        separator=parse_separator(separator.get()),
                        encoding=_ENCODINGS[encoding.get()],
                    )
                check_characters(current.separator, current.format.quote)
                path = path or self.reload.path
                if not reads_as_csv(path):
                    raise ValueError("Choose a CSV, TSV or text file.")
                columns = csv_headers(
                    path,
                    encoding=current.encoding,
                    delimiter=current.separator,
                    quote=current.format.quote,
                    metadata=self.window.service.catalog.metadata,
                    headings=current.format.headings,
                )
                loader = replace(self.reload, reading=current, path=path)
                mapped = {
                    name: (mapping if mapping is not None else self.headers).get(
                        name, field if current.auto_assign else ""
                    )
                    for name, field in columns.items()
                }
                movies = loader(mapped)
            except _SERVICE_ERRORS as exc:
                messagebox.showerror(
                    local(self.window, "Could not import catalog"),
                    local_error(self.dialog, exc),
                    parent=self.dialog,
                )
                return False
            current.remember(self.window)
            if tuple(mapped) == tuple(self.headers):
                self.headers = mapped
                self.sync_mapping()
                self.saved.show()
                self.reload = loader
                self.automatic = columns
                self.show_file(movies)
                self.dialog.title(
                    local(self.window, "Review catalog import") + " — " + Path(path).name
                )
            else:
                # The column and saved-map controls depend on the exact heading set.
                fresh = ImportReview(self.window, movies, mapped, loader, automatic=columns)
                fresh.policy.set(self.policy.get())
                fresh.match.set(self.match.get())
                self.dialog.destroy()

            return True

        def configure() -> None:
            assert isinstance(self.reload, CsvSource)
            self.body.pack_forget()
            page = ttk.Frame(self.dialog, padding=10)
            page.pack(fill="both", expand=True)
            path = tk.StringVar(page, value=self.reload.path)
            file_bar = ttk.Frame(page)
            file_bar.pack(fill="x", pady=5)

            def browse() -> None:
                selected = filedialog.askopenfilename(
                    parent=self.dialog,
                    initialdir=str(Path(path.get()).parent),
                    filetypes=[(local(self.window, "CSV files"), "*.csv *.tsv *.txt")],
                )
                if selected:
                    path.set(selected)

            ttk.Entry(file_bar, textvariable=path, state="readonly").pack(
                side="left", fill="x", expand=True
            )
            ttk.Button(file_bar, text=local(self.window, "Browse"), command=browse).pack(
                side="right", padx=4
            )
            tabs = ttk.Notebook(page)
            tabs.pack(fill="both", expand=True)
            settings = ttk.Frame(tabs, padding=8)
            grid = ttk.Frame(tabs)
            tabs.add(settings, text=local(self.window, "CSV import"))
            tabs.add(grid, text=local(self.window, "CSV Columns"))
            delimiter = _csv_choice(
                self.window, settings, 1, "Separator", SEPARATORS, separator.get()
            )
            charset = _csv_choice(
                self.window, settings, 2, "Text encoding", _ENCODINGS, encoding.get()
            )
            charset.configure(state="readonly")
            read = _csv_options(self.window, settings, self.reload.reading.options())
            mapping = ColumnMapDialog(self, grid)
            buttons = ttk.Frame(page)
            buttons.pack(fill="x", pady=6)

            def close() -> None:
                page.destroy()
                self.body.pack(fill="both", expand=True)
                self.dialog.bind("<Escape>", lambda _: self.dialog.destroy())

            def apply() -> None:
                assert isinstance(self.reload, CsvSource)
                try:
                    current = read(parse_separator(delimiter.get()), _ENCODINGS[charset.get()])
                except ValueError as error:
                    messagebox.showerror(
                        local(self.window, "CSV import"),
                        local_error(self.dialog, error),
                        parent=self.dialog,
                    )
                    return
                fields = mapping.columns()
                if (
                    current.auto_assign != self.reload.reading.auto_assign
                    or current.format.headings != self.reload.reading.format.headings
                ):
                    fields = {}
                if reread(current, fields, path.get()) and self.dialog.winfo_exists():
                    separator.set(delimiter.get())
                    encoding.set(charset.get())
                    close()

            ttk.Button(
                buttons,
                text=local(self.window, "Clear assignments"),
                command=lambda: mapping.set_columns(dict.fromkeys(self.headers, "")),
            ).pack(side="left")
            ttk.Button(buttons, text=local(self.window, "Apply"), command=apply).pack(side="right")
            ttk.Button(buttons, text=local(self.window, "Cancel"), command=close).pack(
                side="right", padx=4
            )
            self.dialog.bind("<Escape>", lambda _: close())
            delimiter.focus_set()

        ttk.Button(bar, text=local(self.window, "CSV import"), command=configure, width=-1).pack(
            side="left", padx=4
        )
        ttk.Button(bar, text=local(self.window, "Read again"), command=reread, width=-1).pack(
            side="left"
        )

    def _inline_mapping(self, holder: ttk.Frame) -> None:
        def use_saved(mapping: Mapping[str, str]) -> None:
            columns = fitted_columns(
                mapping.items(), self.headers, self.window.service.catalog.metadata
            )
            if columns != self.headers and not self.use_columns(columns, parent=self.dialog):
                self.saved.show()

        if isinstance(self.reload, CsvSource):
            self._reader_controls(holder, self.reload)
        self.saved = ColumnMapBar(
            self.window, self.dialog, holder, read=lambda: dict(self.headers), apply=use_saved
        )
        self.saved.box.configure(width=17)
        for button in self.saved.buttons:
            button.configure(width=-1)
        self.saved.frame.pack(side="top", anchor="w", pady=(0, 5))
        bar = ttk.Frame(holder)
        bar.pack(side="top", anchor="w", pady=(0, 5))
        self.heading = ttk.Combobox(bar, state="readonly", values=tuple(self.headers), width=20)
        self.heading.pack(side="left")
        self.heading.current(0)
        ttk.Label(bar, text=" → ").pack(side="left")
        labels = _mapping_labels(self.window)
        targets = ["", "extras", *labels]
        self.destination = ttk.Combobox(
            bar,
            state="readonly",
            width=23,
            values=[local(self.window, _IGNORE), local(self.window, _KEEP), *labels.values()],
        )
        self.destination.pack(side="left")

        def sync(*_args: object) -> None:
            key = self.headers.get(self.heading.get(), "")
            self.destination.current(targets.index(key) if key in targets else 0)

        self.sync_mapping = sync
        self.heading.bind("<<ComboboxSelected>>", sync)
        sync()

        def apply() -> None:
            proposed = {**self.headers, self.heading.get(): targets[self.destination.current()]}
            if self.use_columns(proposed, parent=self.dialog):
                self.saved.show()
            sync()

        ttk.Button(bar, text=local(self.window, "Assign field"), command=apply).pack(
            side="left", padx=6
        )

    def _build_row_tools(self, holder: ttk.Frame) -> None:
        if self.headers and self.reload is not None:
            self._inline_mapping(holder)
        tools = ttk.Frame(holder)
        tools.pack(side="top", anchor="w", pady=(0, 5))
        self.filter_text = tk.StringVar(self.dialog)
        ttk.Label(tools, text=local(self.window, "Filter rows")).pack(side="left")
        query = ttk.Entry(tools, textvariable=self.filter_text, width=15)
        query.pack(side="left", padx=4)
        query.bind("<Return>", lambda _event: self.check_rows("text"))
        for label, action in (
            ("Check matches", lambda: self.check_rows("text")),
            ("Existing only", lambda: self.check_rows("existing")),
        ):
            ttk.Button(tools, text=local(self.window, label), command=action).pack(
                side="left", padx=(4, 0)
            )

        ttk.Checkbutton(
            tools,
            text=local(self.window, "Auto size columns"),
            variable=self.fit_on_reload,
            command=self.resize,
        ).pack(side="left", padx=4)

    def resize(self) -> None:
        if self.fit_on_reload.get():
            self.fit_columns()
        else:
            for key, width in self.original_widths.items():
                self.table.column(key, width=width, stretch=key == "title")

    def fit_columns(self) -> None:
        """Fit each column to its heading and displayed values within a readable maximum."""
        style = ttk.Style(self.dialog)
        face = font.Font(
            self.dialog, font=style.lookup("Catalog.Treeview", "font") or "TkDefaultFont"
        )
        header = font.Font(
            self.dialog, font=style.lookup("Treeview.Heading", "font") or "TkHeadingFont"
        )
        widths = {name: header.measure(label + " ▼") + 18 for name, label in self.headings.items()}
        for item in self.table.get_children():
            for name, value in zip(self.headings, self.table.item(item, "values"), strict=True):
                if widths[name] < 560:
                    widths[name] = min(560, max(widths[name], face.measure(str(value)[:180]) + 20))
        for name, width in widths.items():
            self.table.column(name, width=width, stretch=False)

    def _build_fields(self) -> None:
        self.fields_group = ttk.LabelFrame(
            self.body, text=local(self.window, "Fields to update"), padding=6
        )
        self.fields_group.grid(row=1, column=2, rowspan=4, sticky="nsew", padx=(10, 0))
        self.fields = tk.Listbox(
            self.fields_group, selectmode="multiple", exportselection=False, width=22
        )
        self.fill_fields()
        scroll = ttk.Scrollbar(self.fields_group, command=self.fields.yview)
        self.fields.configure(yscrollcommand=scroll.set)
        self.blank_check = ttk.Checkbutton(
            self.fields_group,
            text=local(self.window, "Ignore blank values"),
            variable=self.keep_blank,
            command=self.update_counts,
        )
        self.blank_check.pack(side="bottom", anchor="w")
        scroll.pack(side="right", fill="y")
        self.fields.pack(side="left", fill="both", expand=True)
        self.fields.bind("<<ListboxSelect>>", lambda _event: self.update_counts())

    def fill_fields(self) -> None:
        """List the movie fields, and the custom fields that the file has values for."""
        self.names = update_fields(self.window.service.catalog, self.incoming)
        custom = CustomColumns(self.window.service.catalog.metadata).fields
        self.fields.configure(state="normal")
        self.fields.delete(0, "end")
        for name in self.names:
            label = (
                f"{custom[name].label} [{custom[name].tag}]"
                if name in custom
                else local(self.window, name.replace("_", " ").capitalize())
            )
            self.fields.insert("end", label)
        self.fields.selection_set(0, "end")

    def _build_pictures(self) -> None:
        """Offer what happens to pictures and Extras. It starts with the last choices."""
        window = self.window
        last = find_setting(window._preferences.export_settings, "catalog_import", "")
        stored = dict(last.values) if last else {}
        group = ttk.LabelFrame(self.body, text=local(window, "Pictures and Extras"), padding=6)
        group.grid(row=6, column=0, columnspan=3, sticky="ew", pady=(8, 0))
        self.choices: dict[str, tuple[ttk.Combobox, dict[str, str]]] = {}
        for index, (name, label, options) in enumerate(
            (
                ("pictures", "Movie pictures", IMPORT_PICTURES),
                ("extra_pictures", "Extra pictures", IMPORT_PICTURES),
                ("extras_existing", "Extras of existing movies", EXTRAS_EXISTING),
            )
        ):
            texts = {local(window, text): key for key, text in options.items()}
            ttk.Label(group, text=local(window, label)).grid(row=index, column=0, sticky="w")
            box = ttk.Combobox(group, values=tuple(texts), state="readonly", width=54)
            box.set(next(text for text, key in texts.items() if key == stored.get(name, "")))
            box.grid(row=index, column=1, sticky="w", padx=8, pady=2)
            box.bind("<<ComboboxSelected>>", lambda _event: self.update_counts())
            self.choices[name] = (box, texts)
        self.extras_new = tk.BooleanVar(self.dialog, value=stored.get("extras_new") != "0")
        ttk.Checkbutton(
            group, text=local(window, "Import the Extras of new movies"), variable=self.extras_new
        ).grid(row=3, column=0, columnspan=2, sticky="w")

    def _build_notes(self) -> None:
        """Say what has no place. The list takes no room when there is nothing to say."""
        self.notes_group = ttk.LabelFrame(
            self.body, text=local(self.window, "Notes about this file"), padding=6
        )
        self.notes = tk.Text(
            self.notes_group,
            height=2,
            width=60,
            wrap="word",
            state="disabled",
            relief="flat",
            font="TkDefaultFont",
        )
        scroll = ttk.Scrollbar(self.notes_group, command=self.notes.yview)
        self.notes.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.notes.pack(side="left", fill="both", expand=True)

    def show_notes(self) -> None:
        lines = [
            "• " + local(self.window, note.text).format(**dict(note.values))
            for note in self.incoming.notes
        ]
        if not lines:
            self.notes_group.grid_remove()
            return
        self.notes.configure(state="normal", height=min(_NOTE_LINES, len(lines) + 1))
        self.notes.delete("1.0", "end")
        self.notes.insert("1.0", "\n".join(lines))
        self.notes.configure(state="disabled")
        self.notes_group.grid(row=5, column=0, columnspan=3, sticky="ew", pady=(8, 0))

    def choice(self, name: str) -> str:
        box, texts = self.choices[name]
        return texts[box.get()]

    def _remember_choices(self) -> None:
        values = {name: self.choice(name) for name in self.choices}
        values["extras_new"] = str(int(self.extras_new.get()))
        values["auto_size"] = str(int(self.fit_on_reload.get()))
        preferences = self.window._preferences
        settings = with_setting(
            preferences.export_settings, make_setting("catalog_import", "", values)
        )
        if settings != preferences.export_settings:
            self.window._preferences = replace(preferences, export_settings=settings)
            self.window._save_preferences()

    def _build_buttons(self) -> None:
        actions = ttk.Frame(self.body)
        actions.grid(row=7, column=0, columnspan=3, sticky="ew", pady=(12, 0))
        for label, wanted in (("Check all", "all"), ("Check none", "none"), ("New only", "new")):
            ttk.Button(
                actions,
                text=local(self.window, label),
                command=lambda wanted=wanted: self.check_rows(wanted),  # type: ignore[misc]
            ).pack(side="left", padx=(0, 4))
        if self.reload is not None:
            ttk.Button(
                actions, text=local(self.window, "Columns..."), command=self.choose_columns
            ).pack(side="left", padx=(0, 4))
        self.encoding: ttk.Combobox | None = None
        if self.reread is not None and self.reread.encodings:
            ttk.Label(actions, text=local(self.window, "Text encoding")).pack(side="left")
            box = ttk.Combobox(
                actions, values=tuple(self.reread.encodings), state="readonly", width=16
            )
            box.set(_AUTOMATIC)
            self.encoding = translate_choices(self.window, box)
            box.pack(side="left", padx=4)
            box.bind("<<ComboboxSelected>>", lambda _event: self.read_again())
        if not self.query and (self.reload is not None or self.reread is not None):
            ttk.Button(actions, text=local(self.window, "Reload"), command=self.read_again).pack(
                side="left"
            )
        ttk.Button(actions, text=local(self.window, "Cancel"), command=self.dialog.destroy).pack(
            side="right"
        )
        self.accept = ttk.Button(actions, text=local(self.window, "Import"), command=self.apply)
        self.accept.pack(side="right", padx=(0, 6))
        ttk.Button(
            actions,
            text=local(self.window, "Help"),
            width=-4,
            command=lambda: show_context_help(self.dialog, "Review catalog import"),
        ).pack(side="right", padx=4)
        if not self.query and (self.reload or self.reread):
            self.dialog.bind("<F5>", lambda _: self.read_again())
        self.policy.trace_add("write", self.update_counts)
        self.match.trace_add("write", lambda *_args: self.show_matches())

    def fill_rows(self) -> None:
        self.filter_text.set("")
        self.checked = set(range(len(self.incoming)))
        self.table.delete(*self.table.get_children())
        self.show_sorting("", False)
        for index, movie in enumerate(self.incoming):
            values = ("☑", movie.number or "", shown_title(movie), movie.year or "", "")
            self.table.insert("", "end", iid=str(index), values=values)
        self.show_matches()

    def match_key(self) -> str:
        return self.match_labels[self.match.get()]

    def mode(self) -> str:
        return next(key for key, label in MODES.items() if label == self.policy.get())

    def show_matches(self) -> None:
        self.matches = find_matches(self.window.service.catalog, self.incoming, self.match_key())
        for index, number in enumerate(self.matches):
            self.table.set(str(index), "match", number or "")
        if self.fit_on_reload.get():
            self.fit_columns()
        self.update_counts()

    def plan(self) -> ImportPlan:
        mode = self.mode()
        chosen = tuple(self.names[index] for index in self.fields.curselection())
        return ImportPlan(
            mode,
            self.match_key(),
            None if len(self.checked) == len(self.incoming) else frozenset(self.checked),
            chosen if mode.startswith("update") else self.names,
            self.keep_blank.get(),
            self.extras_new.get(),
            self.choice("extras_existing") if mode.startswith("update") else "",
        )

    def update_counts(self, *_args: str) -> None:
        self.allow_duplicates.set(self.mode() == "renumber")
        self.duplicates.state(["!disabled" if self.mode() in ("renumber", "skip") else "disabled"])
        if self.headers and not any(self.headers.values()):
            self.counts.configure(text=local(self.window, "Choose columns to import."))
            self.accept.state(["disabled"])
            return
        updating = self.mode().startswith("update")
        # A disabled Listbox still reports its selection.
        self.fields.configure(state="normal" if updating else "disabled")
        self.blank_check.state(["!disabled" if updating else "disabled"])
        existing = self.choices["extras_existing"][0]
        existing.configure(state="readonly" if updating else "disabled")
        try:
            result = plan_import(self.window.service.catalog, self.incoming, self.plan())
        except ValueError as error:
            self.counts.configure(text=local_error(self.dialog, error))
            self.accept.state(["disabled"])
            return
        verb = "Update" if updating else "Replace"
        counts = [("Add", len(result.added)), (verb, len(result.changed)), ("Skip", result.skipped)]
        if result.unchanged:
            counts.append(("Unchanged", result.unchanged))
        say = functools.partial(local, self.window)
        self.counts.configure(text="  ·  ".join(f"{say(word)} {count}" for word, count in counts))
        self.accept.state(["!disabled" if result.added or result.changed else "disabled"])

    def sort_rows(self, column: str) -> None:
        """Sort the list, or turn it around. The movies are still imported in file order."""
        reverse = self.sorted_by == (column, False)
        self.show_sorting(column, reverse)
        movies = list(self.incoming)

        def key(item: str) -> str | int:
            index = int(item)
            if column == "use":
                return 0 if index in self.checked else 1
            if column == "title":
                return shown_title(movies[index]).casefold()
            return int(self.table.set(item, column) or 0)

        rows = self.table.get_children()
        blank = [] if column == "use" else [row for row in rows if not self.table.set(row, column)]
        blanks = set(blank)
        found = sorted((row for row in rows if row not in blanks), key=key, reverse=reverse)
        self.table.set_children("", *found, *blank)

    def show_sorting(self, column: str, reverse: bool) -> None:
        self.sorted_by = (column, reverse)
        for name, text in self.headings.items():
            arrow = (" ▼" if reverse else " ▲") if name == column else ""
            self.table.heading(name, text=text + arrow)

    def set_checked(self, indexes: set[int]) -> None:
        for index in self.checked ^ indexes:
            self.table.set(str(index), "use", "☑" if index in indexes else "☐")
        self.checked = indexes
        self.update_counts()

    def check_rows(self, wanted: str) -> None:
        if wanted == "text":
            term = self.filter_text.get().strip().casefold()
            selected = {
                int(item)
                for item in self.table.get_children()
                if any(
                    term in str(value).casefold() for value in self.table.item(item, "values")[1:]
                )
            }
            self.set_checked(selected)
            if selected:
                self.table.see(str(min(selected)))
            return
        self.set_checked(
            {
                index
                for index, number in enumerate(self.matches)
                if wanted == "all"
                or (wanted == "new" and not number)
                or (wanted == "existing" and number)
            }
        )

    def toggle_rows(self, _event: tk.Event | None = None) -> str:
        chosen = {int(item) for item in self.table.selection()}
        if chosen:
            self.set_checked(
                self.checked - chosen if chosen <= self.checked else self.checked | chosen
            )
        return "break"

    def click_row(self, event: tk.Event) -> None:
        row = self.table.identify_row(event.y)
        if row and self.table.identify_column(event.x) == "#1":
            self.set_checked(self.checked ^ {int(row)})

    def choose_columns(self) -> None:
        """Choose the movie field for each CSV column, then read the file again."""
        ColumnMapDialog(self)
        if self.dialog.winfo_exists():
            self.dialog.grab_set()

    def use_columns(self, headers: dict[str, str], *, parent: tk.Toplevel) -> bool:
        """Read the file again with other columns. Report a problem and return False."""
        assert self.reload is not None
        try:
            incoming = self.reload(headers)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self.window, "Could not import catalog"),
                local_error(parent, error),
                parent=parent,
            )
            return False
        self.headers = headers
        if hasattr(self, "sync_mapping"):
            self.sync_mapping()
        self.show_file(incoming)
        return True

    def show_file(self, incoming: Catalog) -> None:
        self.incoming = incoming
        self.fill_fields()
        self.fill_rows()
        self.show_notes()

    def read_again(self) -> None:
        """Read the file again, for example after a change in the other program."""
        if self.reload is not None:
            self.use_columns(self.headers, parent=self.dialog)
            return
        if self.reread is None:
            return
        chosen = self.reread.encodings[self.encoding.get()] if self.encoding else ""
        try:
            incoming = self.reread.read(chosen)
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self.window, "Could not import catalog"),
                local_error(self.dialog, error),
                parent=self.dialog,
            )
            return
        self.show_file(incoming)

    def _suggest_map(self) -> None:
        """Offer the saved map for these headings when it differs from the automatic one."""
        found = matching_map(self.window._preferences.column_maps, self.headers)
        if self.reload is None or found is None:
            return
        metadata = self.window.service.catalog.metadata
        columns = fitted_columns(found.columns, self.headers, metadata)
        if columns == self.headers:
            return
        row = ttk.Frame(self.body)
        row.grid(row=3, column=0, columnspan=2, sticky="w")
        name = saved_map_name(self.window, found)
        text = local(self.window, "Saved columns fit this file: {name}").format(
            name=name or local(self.window, "Last used")
        )
        ttk.Label(row, text=text).pack(side="left", padx=(0, 6))

        def use() -> None:
            if self.use_columns(columns, parent=self.dialog):
                row.destroy()

        ttk.Button(row, text=local(self.window, "Use saved columns"), command=use).pack(side="left")

    def apply(self) -> None:
        try:
            pictures = ImportPictures(self.choice("pictures"), self.choice("extra_pictures"))
            count, result = self.window.service.import_with_pictures(
                self.incoming, self.plan(), pictures, metadata="add"
            )
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self.dialog, "Could not import catalog"),
                local_error(self.dialog, error),
                parent=self.dialog,
            )
            return
        if self.reload is not None and (
            self.headers != self.automatic
            or matching_map(self.window._preferences.column_maps, self.headers)
        ):
            remember_map(self.window, self.headers)
        self._remember_choices()
        self.applied = True
        self.dialog.destroy()
        self.window.refresh()
        messagebox.showinfo(
            local(self.window, "Import complete"),
            local(self.window, "Imported {count} movie(s).").format(count=count)
            + picture_report(self.window, result),
            parent=self.window,
        )
