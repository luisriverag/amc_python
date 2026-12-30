"""Catalog health scanning and duplicate review on isolated catalog snapshots."""

from __future__ import annotations

import tkinter as tk
from functools import partial
from pathlib import Path
from queue import Empty, Queue
from threading import Event, Thread
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from .errors import CatalogError
from .gui_common import translate_choices
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow
    from .model import Movie
    from .movie_clipboard import PublishedMovie

from .maintenance import PROTECTED, merge_preview, scan_health
from .texts import local_error


def run_scan(parent: CatalogWindow, title: str, work, done) -> None:
    """Only the main thread touches Tk or publishes completed results."""
    dialog = tk.Toplevel(parent)
    dialog.title(title)
    dialog.transient(parent.winfo_toplevel())
    label = ttk.Label(dialog, text="Starting…", padding=14)
    label.pack()
    cancel = Event()
    responses: Queue = Queue()

    def stop():
        cancel.set()
        dialog.destroy()

    dialog.protocol("WM_DELETE_WINDOW", stop)
    ttk.Button(dialog, text="Cancel", command=stop).pack(pady=8)
    dialog.grab_set()

    def worker():
        try:
            result = work(cancel, lambda n: responses.put(("progress", n)))
            responses.put(("done", result))
        except Exception as error:
            responses.put(("error", local_error(parent, error)))

    def poll():
        if cancel.is_set() or not dialog.winfo_exists():
            return
        try:
            while True:
                kind, data = responses.get_nowait()
                if kind == "progress":
                    label.configure(text=local(parent, "Scanned {data:,}").format(data=data))
                    continue
                dialog.destroy()
                if kind == "error":
                    messagebox.showerror(title, data, parent=parent)
                else:
                    done(data)
                return
        except Empty:
            parent.after(60, poll)

    Thread(target=worker, daemon=True).start()
    parent.after(60, poll)


def field_title(owner: tk.Misc, name: str) -> str:
    """Return the translated caption of a movie field. English shows the field name."""
    caption = name.replace("_", " ").capitalize()
    shown = local(owner, caption)
    return name if shown == caption or not name.islower() else shown


def review_table(
    parent: CatalogWindow, title: str, columns: tuple[str, ...], rows
) -> tuple[tk.Toplevel, ttk.Treeview]:
    dialog = tk.Toplevel(parent)
    dialog.title(title)
    dialog.geometry("820x460")
    frame = ttk.Frame(dialog, padding=6)
    frame.pack(fill="both", expand=True)
    tree = ttk.Treeview(frame, columns=columns, show="headings", selectmode="browse")
    scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    tree.pack(fill="both", expand=True)
    for i, name in enumerate(columns):
        tree.heading(name, text=local(parent, name))
        tree.column(name, width=100 if i == 0 else 210)
    names = [i for i, name in enumerate(columns) if name == "Field"]
    for i, row in enumerate(rows):
        cells = list(row)
        for column in names:
            cells[column] = field_title(parent, cells[column])
        tree.insert("", "end", iid=str(i), values=cells)
    dialog.bind("<Escape>", lambda event: dialog.destroy())
    dialog.transient(parent.winfo_toplevel())
    dialog.grab_set()
    return dialog, tree


def health_window(parent: CatalogWindow) -> None:
    catalog = parent.service.catalog
    path = parent.service.path

    def display(rows):
        dialog, tree = review_table(
            parent,
            local(parent, "Catalog Health — {count} findings").format(count=len(rows)),
            ("Movie", "Finding", "Details"),
            [(number, local(parent, finding), details) for number, finding, details in rows],
        )

        def select(event=None):
            if tree.selection():
                number = rows[int(tree.selection()[0])][0]
                dialog.destroy()
                parent.clear_filters()
                if parent.table.exists(str(number)):
                    parent.table.selection_set(str(number))
                    parent.table.see(str(number))

        tree.bind("<Double-1>", select)
        tree.bind("<Return>", select)
        ttk.Button(dialog, text="Show Movie", command=select).pack(side="left", padx=8, pady=8)
        ttk.Button(
            dialog,
            text="Repair Picture Links...",
            command=lambda: (dialog.destroy(), parent.repair_links()),
        ).pack(side="left")
        ttk.Button(dialog, text="Close", command=dialog.destroy).pack(side="right", padx=8)

    run_scan(
        parent,
        local(parent, "Catalog Health"),
        lambda cancel, progress: scan_health(catalog, path, cancel, progress),
        display,
    )


def duplicate_window(parent: CatalogWindow) -> None:
    service = parent.service
    groups = service.duplicate_review_groups()
    if not groups:
        messagebox.showinfo(
            local(parent, "Review Duplicates"), local(parent, "No duplicate groups."), parent=parent
        )
        return
    dialog, tree = review_table(
        parent,
        local(parent, "Review Duplicates"),
        ("Copies", "Title", "Movie numbers"),
        [(len(g), g[0].display_title(), ", ".join(str(m.number) for m in g)) for g in groups],
    )

    def compare(event=None):
        if not tree.selection():
            return
        group = groups[int(tree.selection()[0])]
        key = service.duplicate_group_key(group)
        dialog.destroy()
        numbers = [m.number for m in group]
        fields = [
            f
            for f in group[0].to_dict()
            if f not in PROTECTED and len({getattr(m, f) for m in group}) > 1
        ]
        view, grid = review_table(
            parent, local(parent, "Choose values"), ("Field", "Keep", "Other", "Result"), []
        )
        keep = ttk.Combobox(view, state="readonly", values=numbers, width=7)
        other = ttk.Combobox(view, state="readonly", values=numbers, width=7)
        keep.current(0)
        other.current(1)
        choices: dict[str, int] = {}

        def refresh(event=None):
            if event and event.widget == keep:
                choices.clear()
            left, right = group[keep.current()], group[other.current()]
            result = merge_preview(group, left.number, choices)
            grid.delete(*grid.get_children())
            for field in fields:
                grid.insert(
                    "",
                    "end",
                    iid=field,
                    values=(
                        field_title(view, field),
                        *(getattr(m, field) or "" for m in (left, right, result)),
                    ),
                )

        def choose(source):
            if grid.selection():
                field = grid.selection()[0]
                choices[field] = int(source.get())
                refresh()
                grid.selection_set(field)

        def apply():
            if not messagebox.askyesno(
                local(view, "Merge duplicates"),
                local(
                    view,
                    "Keep #{number} and archive {count} other records? Pictures, Extras, custom values and loan state stay with the retained record.",
                ).format(number=keep.get(), count=len(group) - 1),
                parent=view,
            ):
                return
            try:
                service.review_duplicate_group(key, keep=int(keep.get()), choices=choices)
            except (CatalogError, ValueError, TypeError, OSError) as exc:
                messagebox.showerror(
                    local(view, "Merge duplicates"), local_error(view, exc), parent=view
                )
                return
            view.destroy()
            parent.refresh()

        for name, box in (("Keep", keep), ("Other", other)):
            box.bind("<<ComboboxSelected>>", refresh)
            box.pack(side="left", padx=4)
            ttk.Button(
                view, text=local(view, "Use " + name), command=lambda source=box: choose(source)
            ).pack(side="left")
        ttk.Button(view, text="Merge...", command=apply).pack(side="right", pady=8)
        ttk.Button(view, text="Cancel", command=view.destroy).pack(side="right")
        refresh()

    tree.selection_set("0")
    tree.bind("<Return>", compare)
    tree.bind("<Double-1>", compare)
    ttk.Button(dialog, text="Compare...", command=compare).pack(pady=6)


def clean_window(parent: CatalogWindow) -> None:
    from .maintenance import TEXT_FIELDS, clean_values

    movies = parent.selected_movies()
    if not movies or not parent.service.is_writable:
        messagebox.showinfo(
            local(parent, "Clean Selection"),
            local(parent, "Select movies in a writable catalog."),
            parent=parent,
        )
        return
    dialog = tk.Toplevel(parent)
    dialog.title("Clean Selection")
    dialog.grab_set()
    ttk.Label(
        dialog,
        text=local(dialog, "Apply to {count} selected movies. First movie is #{number}.").format(
            count=len(movies), number=movies[0].number
        ),
    ).pack(padx=10, pady=5)
    fields = tk.Listbox(dialog, selectmode="multiple", exportselection=False, width=42)
    fields.pack()
    fields.insert("end", *(field_title(parent, name) for name in TEXT_FIELDS))
    mode = ttk.Combobox(
        dialog,
        state="readonly",
        values=("Trim spaces", "Title case", "Replace", "Regular expression", "Copy from first"),
    )
    mode.current(0)
    modes = tuple(mode["values"])
    translate_choices(dialog, mode)
    mode.pack(pady=5)
    entries = []
    for label in ("Find", "Replace with"):
        ttk.Label(dialog, text=label).pack()
        entry = ttk.Entry(dialog, width=42)
        entry.pack()
        entries.append(entry)

    def preview():
        selected = [TEXT_FIELDS[i] for i in fields.curselection()]
        try:
            updates = clean_values(movies, selected, mode.get(), entries[0].get(), entries[1].get())
            if not updates:
                messagebox.showinfo(
                    local(dialog, "Clean Selection"), local(dialog, "No changes."), parent=dialog
                )
                return
            originals = {m.number: m for m in movies}
            rows = [
                (m.number, f, getattr(originals[m.number], f), getattr(m, f))
                for m in updates
                for f in selected
                if getattr(originals[m.number], f) != getattr(m, f)
            ]
            check, _ = review_table(
                parent,
                local(parent, "Confirm changes"),
                ("Movie", "Field", "Before", "After"),
                rows,
            )

            def apply():
                try:
                    parent.service.replace_many(updates)
                except (ValueError, OSError, TypeError, CatalogError) as error:
                    messagebox.showerror(
                        local(check, "Clean Selection"), local_error(check, error), parent=check
                    )
                    return
                check.destroy()
                dialog.destroy()
                parent.refresh()

            def back():
                check.destroy()
                dialog.grab_set()

            check.protocol("WM_DELETE_WINDOW", back)
            check.bind("<Escape>", lambda event: back())
            ttk.Button(check, text="Cancel", command=back).pack(side="left")
            ttk.Button(
                check,
                text=local(dialog, "Apply to {count} movies").format(count=len(updates)),
                command=apply,
            ).pack(side="right")
        except ValueError as exc:
            messagebox.showerror(
                local(dialog, "Clean Selection"), local_error(dialog, exc), parent=dialog
            )

    def preset(save):
        import json
        from tkinter import filedialog

        from .storage import _atomic_text

        pick = filedialog.asksaveasfilename if save else filedialog.askopenfilename
        target = pick(
            parent=dialog, defaultextension=".cleanup", filetypes=[("Cleanup preset", "*.cleanup")]
        )
        if not target:
            return
        try:
            if (
                Path(target).suffix.lower() != ".cleanup"
                or Path(target).resolve() == parent.path.resolve()
            ):
                raise ValueError("Choose a separate .cleanup file")
            if save:
                with _atomic_text(Path(target)) as stream:
                    json.dump(
                        [
                            [TEXT_FIELDS[i] for i in fields.curselection()],
                            mode.get(),
                            *[e.get() for e in entries],
                        ],
                        stream,
                    )
            else:
                names, action, find, repl = json.loads(Path(target).read_text(encoding="utf-8"))
                if (
                    not isinstance(names, list)
                    or set(names) - set(TEXT_FIELDS)
                    or action not in modes
                    or not all(isinstance(v, str) for v in (find, repl))
                ):
                    raise ValueError("Invalid preset")
                fields.selection_clear(0, "end")
                for name in names:
                    fields.selection_set(TEXT_FIELDS.index(name))
                mode.set(action)
                for entry, value in zip(entries, (find, repl)):
                    entry.delete(0, "end")
                    entry.insert(0, value)
        except (OSError, ValueError, TypeError) as exc:
            messagebox.showerror(
                local(dialog, "Cleanup preset"), local_error(dialog, exc), parent=dialog
            )

    buttons = ttk.Frame(dialog)
    buttons.pack()
    ttk.Button(buttons, text="Load preset", command=lambda: preset(False)).pack(side="left")
    ttk.Button(buttons, text="Save preset", command=lambda: preset(True)).pack(side="left")
    ttk.Button(dialog, text="Preview", command=preview).pack(pady=6)
    ttk.Button(dialog, text="Cancel", command=dialog.destroy).pack()


def media_window(parent: CatalogWindow) -> None:
    import shutil
    from tkinter import filedialog, simpledialog

    from .rescan import media_scan

    path = filedialog.askdirectory(parent=parent, title=local(parent, "Scan media folder"))
    if not path:
        return
    old = simpledialog.askstring(
        local(parent, "Map media root"),
        local(parent, "Previous folder on the other computer (optional)"),
        parent=parent,
    )
    if old is None:
        return
    probe = shutil.which("ffprobe")
    if probe and not messagebox.askyesno(
        local(parent, "Media scan"),
        local(parent, "Inspect new video tracks with local FFprobe?"),
        parent=parent,
    ):
        probe = None
    service = parent.service
    catalog = service.catalog

    def display(items):
        dialog, tree = review_table(
            parent,
            local(parent, "Media scan — {count} findings").format(count=len(items)),
            ("Action", "Movie", "File"),
            [
                (local(parent, item.action), item.number or local(parent, "New"), item.path)
                for item in items
            ],
        )
        tree.configure(selectmode="extended")
        ttk.Label(
            dialog,
            text=local(
                parent,
                "Select Add or Relink rows. Verify Same size matches manually. Ambiguous rows are skipped.",
            ),
        ).pack()

        def apply():
            selected = [
                items[int(i)]
                for i in tree.selection()
                if items[int(i)].action in ("Add", "Relink", "Same size")
            ]
            if not selected:
                return
            if not messagebox.askyesno(
                local(dialog, "Media scan"),
                local(dialog, "Apply {count} selected changes?").format(count=len(selected)),
                parent=dialog,
            ):
                return
            try:
                service.apply_media_scan(catalog, selected)
            except (ValueError, OSError, TypeError, CatalogError) as error:
                messagebox.showerror(
                    local(dialog, "Media scan"), local_error(dialog, error), parent=dialog
                )
                return
            dialog.destroy()
            parent.refresh()

        ttk.Button(dialog, text="Apply Selected", command=apply).pack(side="right", pady=6)
        ttk.Button(dialog, text="Cancel", command=dialog.destroy).pack(side="right")

    run_scan(
        parent,
        local(parent, "Scan media folder"),
        lambda cancel, progress: media_scan(
            catalog, service.path, Path(path), old, cancel, progress, probe
        ),
        display,
    )


def collection_window(parent: CatalogWindow) -> None:
    from collections import Counter
    from datetime import date
    from random import choice
    from tkinter import simpledialog

    from .identity import activity, matches

    dialog = tk.Toplevel(parent)
    dialog.title("Smart Collections")
    dialog.transient(parent.winfo_toplevel())
    body = ttk.Frame(dialog, padding=12)
    body.pack(fill="both", expand=True)
    selected = parent.selected_movies()
    catalog = parent.service.catalog
    years = Counter(
        day[:4]
        for movie in catalog
        for day in activity(catalog.metadata, movie.number).get("views", [])
    )
    ttk.Label(
        body,
        text=local(parent, "Viewings by year • ")
        + (
            ", ".join(f"{year} ({years[year]})" for year in sorted(years, reverse=True))
            or local(parent, "None")
        ),
        wraplength=460,
    ).pack(anchor="w")
    ttk.Label(
        body,
        text=local(
            dialog, "{count} selected • Changes enable persistent IDs in this catalog"
        ).format(count=len(selected)),
    ).pack(anchor="w", pady=6)
    if selected:
        history = tk.Listbox(body, width=65, height=5)
        history.pack(fill="both", expand=True)
        for movie in selected:
            data = activity(catalog.metadata, movie.number)
            views = data.get("views", [])
            overdue = matches(catalog.metadata, movie.number, "overdue")
            status = local(parent, "Overdue" if overdue else "Due")
            history.insert(
                "end",
                f"{movie.number} • {movie.display_title()} • "
                + local(parent, "{count} viewings").format(count=len(views))
                + (f" • {status} {data['due']}" if data.get("due") else ""),
            )
            for day in sorted(views, reverse=True):
                history.insert("end", f"    {day}")

    def change(action):
        value = ""
        if action in ("view", "due"):
            value = simpledialog.askstring(
                local(dialog, "Viewing date")
                if action == "view"
                else local(dialog, "Loan due date"),
                local(dialog, "YYYY-MM-DD (empty clears due date)")
                if action == "due"
                else "YYYY-MM-DD",
                initialvalue=date.today().isoformat(),
                parent=dialog,
            )
            if value is None:
                return
        try:
            parent.service.record_activity([m.number for m in selected], action, value)
        except (CatalogError, ValueError, OSError) as exc:
            messagebox.showerror(
                local(dialog, "Smart Collections"), local_error(dialog, exc), parent=dialog
            )
            return
        dialog.destroy()
        parent.refresh()

    def show(rule):
        dialog.destroy()
        parent.clear_filters()
        parent._collection_rule = rule
        parent.refresh()

    def pick():
        rows = parent.table.get_children()
        if rows:
            dialog.destroy()
            parent._reveal_movie_row(choice(rows))

    actions = ttk.Frame(body)
    actions.pack(fill="x")
    for i, (label, key) in enumerate(
        [
            ("Toggle favorite", "favorite"),
            ("Toggle watchlist", "watchlist"),
            ("Toggle wishlist", "wishlist"),
            ("Log viewing", "view"),
            ("Set due date", "due"),
        ]
    ):
        ttk.Button(
            actions,
            text=label,
            command=partial(change, key),
            state="normal" if selected else "disabled",
        ).grid(row=i // 3, column=i % 3, sticky="ew")
    ttk.Label(body, text="Show movies matching").pack(anchor="w", pady=6)
    filters = ttk.Frame(body)
    filters.pack(fill="x")
    for i, (label, rule) in enumerate(
        [
            ("Favorites", "favorite"),
            ("Watchlist", "watchlist"),
            ("Wishlist", "wishlist"),
            ("Watched", "views"),
            ("Unwatched", "unwatched"),
            ("Rewatched", "rewatched"),
            ("Loans with dates", "due"),
            ("Overdue", "overdue"),
        ]
    ):
        ttk.Button(filters, text=label, command=partial(show, rule)).grid(
            row=i // 3, column=i % 3, sticky="ew"
        )
    ttk.Button(body, text="Pick a random visible movie", command=pick).pack(pady=6)
    dialog.bind("<Escape>", lambda event: dialog.destroy())
    dialog.grab_set()


def _copy_line(movie: Movie) -> str:
    return f"{movie.display_title()} ({movie.year or '?'}) — {movie.director}"


def compare_window(parent: CatalogWindow, history: bool) -> None:
    from tkinter import filedialog, simpledialog

    from .maintenance import apply_differences, differences, uncertain_number_matches
    from .storage import load
    from .write_guard import Revision, revision

    service = parent.service
    title = local(parent, "Selective rollback" if history else "Sync from catalog")
    baseline = service.catalog
    source_path = None
    source_revision: Revision = None
    uncertain = {}
    try:
        if history:
            if not service.history_count:
                raise ValueError("No changes in this session.")
            step = simpledialog.askinteger(
                title,
                local(parent, "Steps back (1 = latest, up to {history_count})").format(
                    history_count=service.history_count
                ),
                parent=parent,
                minvalue=1,
                maxvalue=service.history_count,
                initialvalue=1,
            )
            if step is None:
                return
            rows = service.history_changes(step)
        else:
            source = filedialog.askopenfilename(
                parent=parent, title=title, filetypes=[(local(parent, "Catalogs"), "*.amc *.json")]
            )
            if not source:
                return
            source_path = Path(source)
            source_revision = revision(source_path)
            other = load(source_path)
            if revision(source_path) != source_revision:
                raise ValueError("Source catalog changed. Compare again.")
            rows = differences(baseline, other)
            uncertain = uncertain_number_matches(baseline, other)
            if not all("amc_python_identity" in c.metadata for c in (baseline, other)):
                title += " • " + local(parent, "matched by movie number")
        if not rows:
            raise ValueError("No eligible field differences.")
    except (OSError, CatalogError, ValueError, TypeError) as exc:
        messagebox.showinfo(title, local_error(parent, exc), parent=parent)
        return
    dialog, tree = review_table(parent, title, ("Movie", "Field", "Current", "Proposed"), rows)
    tree.configure(selectmode="extended")

    def apply():
        selected = [rows[int(i)] for i in tree.selection()]
        if not selected or not messagebox.askyesno(
            title,
            local(dialog, "Apply {count} selected field changes?").format(count=len(selected)),
            parent=dialog,
        ):
            return
        try:
            for number in dict.fromkeys(row[0] for row in selected):
                if number not in uncertain:
                    continue
                current, incoming = uncertain[number]
                if not messagebox.askokcancel(
                    title,
                    local(
                        dialog,
                        "Movie #{number} matched by number alone. Check that these are the same copy.\n\nCurrent: {current}\nSource: {source}\n\nUse the selected fields from this source? Cancel stops the entire batch.",
                    ).format(
                        number=number,
                        current=_copy_line(current),
                        source=_copy_line(incoming),
                    ),
                    default="cancel",
                    parent=dialog,
                ):
                    return
            if source_path is not None and revision(source_path) != source_revision:
                raise ValueError("Source catalog changed. Compare again.")
            if service is not parent.service or baseline is not service.catalog:
                raise ValueError("Catalog changed. Compare again.")
            service.replace_many(apply_differences(baseline, selected))
        except (CatalogError, ValueError, OSError, TypeError) as exc:
            messagebox.showerror(title, local_error(dialog, exc), parent=dialog)
            return
        dialog.destroy()
        parent.refresh()

    ttk.Button(dialog, text="Apply selected fields", command=apply).pack(pady=6)


def insights_window(parent: CatalogWindow) -> None:
    from .identity import activity
    from .insights import FIELDS, REPORTS, report

    service = parent.service
    dialog, tree = review_table(
        parent, local(parent, "Collection insights"), ("Movies", "Group", "Distribution"), []
    )
    tree.column("Group", width=350)
    selector = ttk.Combobox(dialog, state="readonly", values=REPORTS)
    selector.current(0)
    translate_choices(parent, selector)
    selector.pack(side="left", padx=6, pady=8)
    totals = ttk.Label(dialog)
    totals.pack(side="left")
    groups: dict[str, list[int]] = {}

    def draw(event=None):
        data, summary = report(service.catalog, selector.get())
        groups.clear()
        tree.delete(*tree.get_children())
        peak = max((len(v) for v in data.values()), default=0)
        for label, numbers in data.items():
            bar = "█" * max(1, round(20 * len(numbers) / peak)) if numbers else ""
            shown = local(parent, label) if selector.get() == "Decade" else label
            item = tree.insert("", "end", values=(len(numbers), shown, bar))
            groups[item] = numbers
        totals.configure(
            text="  ".join(f"{k} {v:.2f}" for k, v in sorted(summary.items())), wraplength=280
        )

    def browse(event=None):
        if not tree.selection():
            return
        numbers = set(groups[tree.selection()[0]])
        if numbers:
            dialog.destroy()
            parent.clear_filters()
            parent._advanced_predicate = lambda m: m.number in numbers
            parent.refresh()

    def edit():
        movie = parent.selected_movies()[0]
        data = activity(service.catalog.metadata, movie.number).get("profile", {})
        form = tk.Toplevel(dialog)
        form.title(movie.display_title())
        form.transient(dialog)
        form.grab_set()
        ttk.Label(
            form, text="Use the same Edition for linked copies. Saving enables persistent IDs."
        ).grid(row=0, columnspan=4, pady=8)
        inputs = {}
        for i, key in enumerate(FIELDS):
            row = i // 2 + 1
            col = 2 * (i % 2)
            ttk.Label(form, text=key).grid(row=row, column=col, sticky="w", padx=6)
            entry = ttk.Entry(form, width=25)
            entry.grid(row=row, column=col + 1, padx=6, pady=4, sticky="ew")
            entry.insert(0, data.get(key, ""))
            inputs[key] = entry
        ttk.Label(
            form,
            text=local(
                parent,
                "Dates YYYY-MM-DD • Currency EUR, USD, … • Alternate titles en=Title; fr=Titre",
            ),
        ).grid(row=9, columnspan=4)

        def save():
            try:
                service.set_profile(movie.number, {k: v.get() for k, v in inputs.items()})
            except (CatalogError, ValueError, OSError) as exc:
                messagebox.showerror(
                    local(form, "Collection details"), local_error(form, exc), parent=form
                )
                return
            form.destroy()
            dialog.grab_set()
            parent.refresh()
            draw()

        ttk.Button(form, text="Save", command=save).grid(row=10, columnspan=4, pady=10)
        form.protocol("WM_DELETE_WINDOW", lambda: (form.destroy(), dialog.grab_set()))

    ttk.Button(
        dialog,
        text="Edit selected movie",
        command=edit,
        state="normal"
        if len(parent.selected_movies()) == 1 and service.is_writable
        else "disabled",
    ).pack(side="right")
    ttk.Button(dialog, text="Show movies", command=browse).pack(side="right")
    selector.bind("<<ComboboxSelected>>", draw)
    tree.bind("<Double-1>", browse)
    tree.bind("<Return>", browse)
    draw()


def script_sources_window(parent: CatalogWindow) -> None:
    from .identity import KEY, activity

    service = parent.service
    if KEY not in service.catalog.metadata:
        if not messagebox.askyesno(
            local(parent, "Script Sources"),
            local(
                parent,
                "Enable persistent movie IDs in this catalog to record future script changes? This saves the catalog.",
            ),
            default="no",
            parent=parent,
        ):
            return
        try:
            service.enable_identities()
        except (CatalogError, ValueError, OSError) as exc:
            messagebox.showerror(
                local(parent, "Script Sources"), local_error(parent, exc), parent=parent
            )
            return
        parent.refresh()
    rows = [
        (
            m.number,
            key,
            record["script"],
            record["applied"],
            local(parent, "Edited" if record.get("edited") else "Applied"),
            record["sha256"],
        )
        for m in parent.selected_movies() or service.catalog
        for key, record in activity(service.catalog.metadata, m.number)
        .get("script_sources", {})
        .items()
    ]
    review_table(
        parent,
        local(parent, "Script Sources — {count} fields").format(count=len(rows)),
        ("Movie", "Field", "Script", "UTC", "Status", "SHA-256"),
        rows,
    )


def structure_window(parent: CatalogWindow, editor: tk.Toplevel, field) -> None:
    from .custom_fields import CUSTOM_FIELD_TYPES, _definitions
    from .field_definitions import KIND_LABELS
    from .gui_common import make_modal
    from .schema_review import current_default, plan_field_change

    source = parent.service.catalog
    try:
        initial = current_default(source.metadata, field)
    except ValueError as exc:
        messagebox.showerror(
            local(parent, "Change Field Structure"), local_error(editor, exc), parent=editor
        )
        return
    definitions = _definitions(source.metadata, field.namespace)
    dialog = tk.Toplevel(editor)
    dialog.title(local(dialog, "Change Field Structure"))
    tag = ttk.Entry(dialog)
    tag.insert(0, field.tag)
    kind = ttk.Combobox(dialog, values=list(CUSTOM_FIELD_TYPES), state="readonly")
    kind.set(KIND_LABELS.get(field.kind, field.kind))
    translate_choices(parent, kind)
    position = ttk.Spinbox(dialog, from_=1, to=len(definitions))
    position.set(str(field.index + 1))
    fill = ttk.Entry(dialog)
    default = ttk.Entry(dialog)
    default.insert(0, initial)
    for i, (label, control) in enumerate(
        (
            ("Tag", tag),
            ("Type", kind),
            ("Position", position),
            ("Fill blanks once", fill),
            ("Default for new movies", default),
        )
    ):
        ttk.Label(dialog, text=local(dialog, label)).grid(
            row=i, column=0, padx=8, pady=4, sticky="w"
        )
        control.grid(row=i, column=1, padx=8, pady=4, sticky="ew")
    remove = tk.BooleanVar(dialog)
    ttk.Checkbutton(
        dialog, text=local(dialog, "Delete field and all values"), variable=remove
    ).grid(row=5, columnspan=2)

    def review_values(changes):
        from .title_display import shown_title

        panel = tk.Toplevel(dialog)
        panel.transient(dialog)
        panel.title(f"{local(panel, 'Review movies')} — {field.tag} ({len(changes)})")
        grid = ttk.Treeview(panel, columns=("Movie", "Before", "After"), show="headings", height=12)
        for name in grid["columns"]:
            grid.heading(name, text=local(panel, name))
        scroll = ttk.Scrollbar(panel, command=grid.yview)
        grid.configure(yscrollcommand=scroll.set)
        grid.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(0, weight=1)
        for number, before, after in changes:
            title = shown_title(source.get(number))
            grid.insert("", "end", values=(f"#{number}  {title}", before, after))

        detail = tk.Text(panel, width=48, height=5, wrap="word", state="disabled", padx=6, pady=4)
        detail.grid(row=1, column=0, sticky="ew")
        detail_scroll = ttk.Scrollbar(panel, command=detail.yview)
        detail_scroll.grid(row=1, column=1, sticky="ns")
        detail.configure(yscrollcommand=detail_scroll.set)

        def describe(event=None):
            if not grid.selection():
                return
            _, before, after = changes[grid.index(grid.selection()[0])]
            detail.configure(state="normal")
            detail.delete("1.0", "end")
            detail.insert(
                "1.0",
                "{}\n{}\n\n{}\n{}".format(
                    local(panel, "Before"), before, local(panel, "After"), after
                ),
            )

            detail.configure(state="disabled")

        grid.configure(selectmode="browse")
        grid.bind("<<TreeviewSelect>>", describe)
        first = grid.get_children()[0]
        grid.selection_set(first)
        grid.focus(first)

        def close(event=None):
            panel.destroy()
            dialog.grab_set()
            review.focus_set()

        ttk.Button(panel, text=local(panel, "Close"), command=close).grid(row=2, sticky="e", pady=6)
        panel.bind("<Escape>", close)
        panel.protocol("WM_DELETE_WINDOW", close)
        make_modal(panel, focus=grid)

    def preview(*, values_only=False):
        try:
            plan = plan_field_change(
                source,
                field,
                tag=tag.get(),
                kind=CUSTOM_FIELD_TYPES.get(kind.get(), kind.get()),
                position=field.index + 1 if remove.get() else int(position.get()),
                fill=fill.get(),
                default=default.get(),
                remove=remove.get(),
            )

            if values_only:
                if plan.changes:
                    review_values(plan.changes)
                else:
                    messagebox.showinfo(
                        local(dialog, "Review movies"), local(dialog, "No changes."), parent=dialog
                    )
                return

            def tr(message, **values):
                return local(dialog, message).format(**values)

            if remove.get():
                lines = [tr("Delete {tag} and its values", tag=field.tag)]
            else:
                lines = [
                    tr(
                        "{old} → {new} ({kind}, position {position})",
                        old=field.tag,
                        new=tag.get(),
                        kind=kind.get(),
                        position=position.get(),
                    ),
                    f"{tr('Default for new movies')}: {default.get() or '—'}",
                ]
                if field.choices and kind.get() != "List":
                    lines.append(tr("List choices removed: {count}", count=len(field.choices)))
            lines.extend(
                (
                    tr("Populated movies: {count}", count=plan.populated),
                    *(
                        [tr("Values that will be deleted: {count}.", count=plan.lost)]
                        * bool(plan.lost)
                    ),
                    tr("Blanks filled: {count}", count=plan.filled),
                    tr("Saved filters and templates are not rewritten. Apply?"),
                )
            )
            if not messagebox.askokcancel(
                local(parent, "Review Field Change"),
                "\n".join(lines),
                parent=dialog,
                default="cancel",
            ):
                return
            if source is not parent.service.catalog:
                raise ValueError("Catalog changed. Reopen this dialog.")
            parent.service.replace_catalog(plan.catalog)
        except (CatalogError, ValueError, OSError) as exc:
            messagebox.showerror(
                local(dialog, "Change Field Structure"), local_error(dialog, exc), parent=dialog
            )
            return
        editor.destroy()
        parent._toggle_custom_columns()

    review = ttk.Button(
        dialog, text=local(dialog, "Review movies"), command=partial(preview, values_only=True)
    )
    review.grid(row=6, column=0, columnspan=2, pady=4)
    ttk.Button(dialog, text=local(dialog, "Cancel"), command=dialog.destroy).grid(
        row=7, column=0, pady=8
    )
    ttk.Button(dialog, text=local(dialog, "Preview…"), command=preview).grid(
        row=7, column=1, pady=8
    )
    dialog.bind("<Escape>", lambda event: dialog.destroy())
    make_modal(dialog, focus=tag)


def _review_paste_movies(
    dialog: tk.Toplevel,
    tree: ttk.Treeview,
    targets: dict[int, Movie],
    rows: list[tuple[int, str, object, object]],
    normal: int,
) -> None:
    """Stage per-movie selections. The parent still owns the single atomic write."""
    from .title_display import shown_title

    by_movie: dict[int, list[str]] = {}
    for i, row in enumerate(rows):
        by_movie.setdefault(row[0], []).append(str(i))
    if not by_movie:
        return
    numbers = [number for number in targets if number in by_movie]
    selected = set(tree.selection())
    panel = tk.Toplevel(dialog)
    panel.transient(dialog)
    panel.title(local(dialog, "Review movies"))
    heading = ttk.Label(panel, padding=8, wraplength=650)
    heading.pack(fill="x")
    bar = ttk.Frame(panel, padding=6)
    bar.pack(side="bottom", fill="x")
    grid = ttk.Treeview(panel, columns=("Field", "Current", "Copied"), show="headings", height=12)
    for name in grid["columns"]:
        grid.heading(name, text=local(dialog, name))
    scroll = ttk.Scrollbar(panel, command=grid.yview)
    scroll.pack(side="right", fill="y")
    grid.configure(yscrollcommand=scroll.set)
    grid.pack(fill="both", expand=True)
    index = 0

    def display() -> None:
        number = numbers[index]
        heading.configure(
            text=f"{index + 1} / {len(numbers)}    #{number}  {shown_title(targets[number])}"
        )
        grid.delete(*grid.get_children())
        for item in by_movie[number]:
            grid.insert("", "end", iid=item, values=tuple(tree.item(item, "values")[1:]))
        grid.selection_set([item for item in by_movie[number] if item in selected])
        grid.focus(by_movie[number][0])
        back.state(["disabled" if not index else "!disabled"])
        remaining.state(["disabled" if index == len(numbers) - 1 else "!disabled"])

    def close() -> None:
        panel.destroy()
        dialog.grab_set()
        tree.focus_set()

    def move(step: int, *, skip: bool = False, repeat: bool = False) -> None:
        nonlocal index
        chosen = () if skip else grid.selection()
        selected.difference_update(by_movie[numbers[index]])
        selected.update(chosen)
        if repeat:
            # Never repeat deletions. The Extras at a given position can differ.
            keys = {rows[int(item)][1] for item in chosen if int(item) < normal}
            for number in numbers[index + 1 :]:
                selected.difference_update(by_movie[number])
                selected.update(
                    item
                    for item in by_movie[number]
                    if int(item) < normal and rows[int(item)][1] in keys
                )
        index += step
        if repeat or index == len(numbers):
            tree.selection_set([item for item in tree.get_children() if item in selected])
            close()
        else:
            display()

    def action(label, command):
        button = ttk.Button(bar, text=local(dialog, label), command=command, width=-1)
        button.pack(side="left", padx=2)
        return button

    back = action("Previous", lambda: move(-1))
    action("Select All", lambda: grid.selection_set(grid.get_children()))
    action("Skip and continue", lambda: move(1, skip=True))
    action("Keep and continue", lambda: move(1))
    remaining = action("Keep remaining movies", lambda: move(1, repeat=True))
    action("Cancel", close)
    panel.bind("<Escape>", lambda _: close())
    panel.protocol("WM_DELETE_WINDOW", close)
    display()
    panel.grab_set()
    grid.focus_set()


def paste_fields_window(
    parent: CatalogWindow, *, external: Movie | None = None, published: PublishedMovie | None = None
) -> None:
    from dataclasses import replace

    from .custom_fields import editable_custom_fields, with_custom_values
    from .maintenance import apply_differences
    from .movie_clipboard import expand_links
    from .supplementary import (
        EXTRA_SORT_FIELDS,
        copy_extras,
        paste_extras,
        remove_extras,
        supplementary_rows,
    )

    if external is not None:
        movie_copy = external
        custom = {
            record["tag"]: record["value"]
            for record in external.extras.get("native_custom_values", [])
        }
    else:
        if published:
            movie_copy, folder, custom = published.movie, published.folder, published.custom
        elif parent._share_movie.get():
            from .movie_clipboard import exchange

            exchange(parent, copy=False)
            return
        elif len(parent._clipboard) == 1:
            movie_copy, folder, custom = (
                parent._clipboard[0],
                parent._clipboard_dir,
                parent._copied_custom,
            )
        else:
            return
        if folder != parent.path.resolve().parent:
            movie_copy = expand_links(movie_copy, folder)
    source = movie_copy.to_dict()
    # AMC starts review on the focused movie, then visits the remaining selection.
    movies = parent.selected_movies()
    focus = parent.table.focus()
    targets = {
        movie.number: movie
        for movie in sorted(movies, key=lambda movie: str(movie.number) != focus)
    }
    metadata = parent.service.catalog.metadata
    records = copy_extras(movie_copy, range(len(supplementary_rows(movie_copy))))
    linked_cover = bool(external and external.picture)
    if external is not None:
        # Never copy filesystem references supplied by the system clipboard.
        # Embedded bytes are validated only if the corresponding row is selected.
        movie_copy = replace(movie_copy, picture="")
        records = [{**record, "picture_path": ""} for record in records]
    rows: list[tuple[int, str, object, object]] = []
    for number, movie in targets.items():
        rows.extend(
            (number, key, getattr(movie, key), value)
            for key, value in source.items()
            if key not in PROTECTED and getattr(movie, key) != value
        )
        if (movie_copy.picture or movie_copy.extras.get("native_picture_base64")) and (
            movie.picture != movie_copy.picture
            or movie.extras.get("native_picture_base64")
            != movie_copy.extras.get("native_picture_base64")
        ):
            rows.append(
                (
                    number,
                    "picture",
                    movie.picture,
                    movie_copy.picture or local(parent, "Stored picture"),
                )
            )
        for field in editable_custom_fields(movie, metadata):
            if field.tag in custom and field.value != custom[field.tag]:
                rows.append((number, "custom:" + field.tag, field.value, custom[field.tag]))
        for index, record in enumerate(records):
            rows.append(
                (number, f"Extra #{index + 1}", "", record.get("title") or record.get("url") or "…")
            )
    # Keep destructive operations out of ordinary bulk selections. A missing
    # cover must not be inferred from a linked file stripped during exchange.
    removals: list[tuple[int, str, object, object]] = []
    for number, movie in targets.items():
        if not (
            linked_cover or movie_copy.picture or movie_copy.extras.get("native_picture_base64")
        ) and (movie.picture or movie.extras.get("native_picture_base64")):
            removals.append(
                (number, "picture", movie.picture or local(parent, "Stored picture"), "")
            )
        for index, extra in enumerate(supplementary_rows(movie)):
            removals.append((number, f"− Extra #{index + 1}", extra.title or extra.url or "…", ""))
    normal = len(rows)
    dialog, tree = review_table(
        parent,
        local(parent, "Paste Selected Fields — {count} differences").format(count=len(rows)),
        ("Movie", "Field", "Current", "Copied"),
        rows,
    )
    tree.configure(selectmode="extended")

    # Remember names only. Never preselect clears, removals or positional Extras.
    remembered = set(parent._preferences.paste_fields)
    remember = tk.BooleanVar(dialog, value=bool(remembered))
    tree.selection_set(
        [
            str(i)
            for i, (_, key, _, value) in enumerate(rows)
            if key in remembered and value not in ("", None) and not key.startswith("Extra #")
        ]
    )
    show_removals = tk.BooleanVar(dialog)
    # AMC keeps a separate field mask for added Extras. Never use a remembered
    # position to select a record in another movie.
    extra_fields = {
        key: tk.BooleanVar(dialog, value=f"extra-skip:{key}" not in remembered)
        for key in EXTRA_SORT_FIELDS
    }

    def extra_values(record):
        selected = dict(record)
        for key, enabled in extra_fields.items():
            if enabled.get():
                continue
            if key == "picture":
                selected.pop("picture_base64", None)
                selected.pop("picture_path", None)
            else:
                selected.pop(key, None)
        return selected

    def refresh_extras():
        included = sum(int(flag.get()) for flag in extra_fields.values())
        extra_button.configure(
            text=f"{local(dialog, 'Extra fields')}  {included}/{len(extra_fields)}"
        )
        for i, (number, name, current, _) in enumerate(rows[:normal]):
            if not name.startswith("Extra #"):
                continue
            record = extra_values(records[int(name[7:]) - 1])
            description = next((str(record[k]) for k in EXTRA_SORT_FIELDS if record.get(k)), "")
            if not description and (record.get("picture_path") or record.get("picture_base64")):
                description = local(dialog, "Picture")
            rows[i] = (number, name, current, description or "—")
            tree.item(str(i), values=rows[i])

    def toggle_removals() -> None:
        if show_removals.get():
            for record in removals:
                tree.insert("", "end", iid=str(len(rows)), values=record)
                rows.append(record)
            tree.see(str(normal))
        else:
            tree.delete(*(str(i) for i in range(normal, len(rows))))
            del rows[normal:]
        dialog.title(
            local(parent, "Paste Selected Fields — {count} differences").format(count=len(rows))
        )

    def choose_local_cover():
        """Resolve a foreign clipboard link by explicit local selection only."""
        import base64
        from tkinter import filedialog

        from .application import _MAX_PICTURE_BYTES
        from .gui_common import _IMAGE_FILETYPES
        from .picture_tools import picture_suffix

        nonlocal movie_copy, normal
        title = local(dialog, "Choose poster")
        chosen = filedialog.askopenfilename(parent=dialog, title=title, filetypes=_IMAGE_FILETYPES)
        if not chosen:
            return
        try:
            with Path(chosen).open("rb") as stream:
                data = stream.read(_MAX_PICTURE_BYTES + 1)
            picture_suffix(data)
        except (OSError, ValueError) as error:
            messagebox.showerror(title, local_error(dialog, error), parent=dialog)
            return
        # Keep the reviewed bytes even if the source changes before confirmation.
        movie_copy = replace(
            movie_copy,
            extras={
                **movie_copy.extras,
                "native_picture_base64": base64.b64encode(data).decode("ascii"),
            },
        )
        removed = show_removals.get()
        selected_removals = [int(i) - normal for i in tree.selection() if int(i) >= normal]
        if removed:
            show_removals.set(False)
            toggle_removals()
        # A previous choice can be replaced. Require selection of the new file.
        previous = [str(i) for i, row in enumerate(rows) if row[1] == "picture"]
        if previous:
            tree.delete(*previous)
            del rows[int(previous[0]) :]
        start = len(rows)
        for number, movie in targets.items():
            current = movie.picture or (
                local(dialog, "Stored picture") if movie.extras.get("native_picture_base64") else ""
            )
            row = (number, "picture", current, Path(chosen).name)
            tree.insert(
                "",
                "end",
                iid=str(len(rows)),
                values=(number, field_title(dialog, "picture"), *row[2:]),
            )
            rows.append(row)
        normal = len(rows)
        if removed:
            show_removals.set(True)
            toggle_removals()
            tree.selection_add([str(normal + i) for i in selected_removals])
        else:
            dialog.title(
                local(parent, "Paste Selected Fields — {count} differences").format(count=normal)
            )
        if targets:
            tree.see(str(start))

    def select_field() -> None:
        chosen = {rows[int(i)][1] for i in tree.selection()}
        tree.selection_set([str(i) for i, row in enumerate(rows) if row[1] in chosen])

    def apply() -> None:
        selected = [rows[int(i)] for i in tree.selection()]
        deleted = sum(int(i) >= normal for i in tree.selection())
        warning = local(dialog, "Replace {count} values, including any selected blanks?").format(
            count=len(selected)
        )
        if deleted:
            warning += "\n" + local(dialog, "Pictures or Extras to remove: {count}").format(
                count=deleted
            )
        if not selected or not messagebox.askokcancel(
            local(dialog, "Paste Selected Fields"),
            warning,
            parent=dialog,
            default="cancel",
        ):
            return
        try:
            standard = []
            changes: dict[int, dict[str, str]] = {}
            additions: dict[int, list[int]] = {}
            deletions: dict[int, list[int]] = {}
            covers: list[int] = []
            for row in selected:
                number, key, _, value = row
                if parent.service.catalog.get(number) != targets[number]:
                    raise ValueError("Fields changed. Review the differences again.")
                if key.startswith("custom:"):
                    changes.setdefault(number, {})[key[7:]] = str(value)
                elif key == "picture":
                    covers.append(number)
                elif key.startswith("− Extra #"):
                    deletions.setdefault(number, []).append(int(key.split("#")[1]) - 1)
                elif key.startswith("Extra #"):
                    additions.setdefault(number, []).append(int(key[7:]) - 1)
                else:
                    standard.append(row)
            changed = {m.number: m for m in apply_differences(parent.service.catalog, standard)}
            for number, fields in changes.items():
                target = changed.get(number, targets[number])
                definitions = {f.tag: f for f in editable_custom_fields(target, metadata)}
                values = {tag: definitions[tag].validate(text) for tag, text in fields.items()}
                changed[number] = with_custom_values(target, metadata, values)
            # A single clipboard image may be selected for many movies. Check
            # and fit each image once, but count every copy toward the limit.
            import base64

            from .native import CLIPBOARD_LIMIT

            remaining = CLIPBOARD_LIMIT
            prepared: dict[tuple[bool, str], tuple[str, str, int]] = {}

            def artwork(encoded: str, path: str, *, extra: bool) -> tuple[str, str]:
                nonlocal remaining
                if external is None or not encoded:
                    return encoded, path
                key = (extra, encoded)
                if key not in prepared:
                    data, suffix = parent.service._checked_upload(
                        base64.b64decode(encoded, validate=True), extra=extra
                    )
                    prepared[key] = (
                        base64.b64encode(data).decode("ascii"),
                        "picture" + suffix,
                        len(data),
                    )
                payload, filename, size = prepared[key]
                remaining -= size
                if remaining < 0:
                    raise ValueError("the combined embedded pictures exceed the byte limit")
                return payload, filename

            for number in covers:
                target = changed.get(number, targets[number])
                extras = dict(target.extras)
                extras.pop("native_picture_base64", None)
                embedded, path = artwork(
                    movie_copy.extras.get("native_picture_base64", ""),
                    movie_copy.picture,
                    extra=False,
                )
                if embedded:
                    extras["native_picture_base64"] = embedded
                changed[number] = replace(target, picture=path, extras=extras)
            for number, indexes in deletions.items():
                changed[number] = remove_extras(changed.get(number, targets[number]), indexes)
            for number, indexes in additions.items():
                selected_records = []
                for i in sorted(indexes):
                    record = extra_values(records[i])
                    if not any(record.values()):
                        raise ValueError(
                            "Select at least one populated field for each copied Extra."
                        )
                    if external is not None and record.get("picture_base64"):
                        payload, path = artwork(str(record["picture_base64"]), "", extra=True)
                        record = {**record, "picture_base64": payload, "picture_path": path}
                    selected_records.append(record)
                changed[number] = paste_extras(
                    changed.get(number, targets[number]),
                    selected_records,
                    xml="amc_xml" in metadata,
                )
            parent.service.replace_many(changed.values())
        except (CatalogError, KeyError, TypeError, ValueError, OSError) as exc:
            messagebox.showerror(
                local(dialog, "Paste Selected Fields"), local_error(dialog, exc), parent=dialog
            )
            return
        # A partial choice in one batch must not silently expand to every movie
        # on the next paste. Preserve choices for fields absent from this review.
        if remember.get():
            picked = set(tree.selection())
            available = {row[1] for row in rows[:normal] if not row[1].startswith("Extra #")}
            omitted = {row[1] for i, row in enumerate(rows[:normal]) if str(i) not in picked}
            settings = (remembered | available) - omitted
            if records:
                for key, enabled in extra_fields.items():
                    tag = "extra-skip:" + key
                    if enabled.get():
                        settings.discard(tag)
                    else:
                        settings.add(tag)
            saved = tuple(sorted(settings))
        else:
            saved = ()
        if saved != parent._preferences.paste_fields:
            parent._preferences = replace(parent._preferences, paste_fields=saved)
            parent._save_preferences()
        dialog.destroy()
        parent.refresh()

    def select_movie() -> None:
        chosen = {rows[int(i)][0] for i in tree.selection()}
        tree.selection_set([str(i) for i, row in enumerate(rows) if row[0] in chosen])

    toolbar = ttk.Frame(dialog)
    toolbar.pack(fill="x", padx=8)
    if len(targets) > 1:
        ttk.Button(
            toolbar,
            text=local(dialog, "Review movies"),
            command=lambda: _review_paste_movies(dialog, tree, targets, rows, normal),
        ).pack(side="left", padx=4)
    if removals:
        ttk.Checkbutton(
            toolbar,
            text=local(dialog, "Include picture and Extra removals"),
            variable=show_removals,
            command=toggle_removals,
        ).pack(side="left")

    if linked_cover and not movie_copy.extras.get("native_picture_base64"):
        local_cover = ttk.Frame(dialog)
        local_cover.pack(fill="x", padx=8, pady=2)
        ttk.Button(
            local_cover, text=local(dialog, "Choose poster"), command=choose_local_cover
        ).pack(side="left")
        ttk.Label(
            local_cover,
            text=local(
                dialog, "The clipboard links to a file. Choose a local picture to embed instead."
            ),
            wraplength=510,
        ).pack(side="left", padx=6)
    choices = ttk.Frame(dialog)
    choices.pack(fill="x", padx=8, pady=2)
    if records:
        extra_button = ttk.Menubutton(choices)
        extra_menu = tk.Menu(extra_button, tearoff=False)
        extra_button.configure(menu=extra_menu)
        extra_button.pack(side="right")
        for key, label in EXTRA_SORT_FIELDS.items():
            extra_menu.add_checkbutton(
                label=local(dialog, label), variable=extra_fields[key], command=refresh_extras
            )
        refresh_extras()
    ttk.Checkbutton(
        choices,
        text=local(dialog, "Remember selected fields for future pastes"),
        variable=remember,
    ).pack(side="left")

    def invert() -> None:
        selected = set(tree.selection())
        tree.selection_set([i for i in tree.get_children() if i not in selected])

    ttk.Button(toolbar, text=local(dialog, "Invert Selection"), command=invert).pack(side="right")
    ttk.Button(
        toolbar,
        text=local(dialog, "Fill empty fields"),
        command=lambda: tree.selection_set(
            [
                str(i)
                for i, (_, key, old, new) in enumerate(rows[:normal])
                if old in ("", None)
                and new not in ("", None)
                and key != "picture"
                and not key.startswith("Extra #")
            ]
        ),
    ).pack(side="right", padx=4)
    actions = ttk.Frame(dialog)
    actions.pack(fill="x", padx=6, pady=6)
    for label, callback in (
        ("Select All", lambda: tree.selection_set(tree.get_children())),
        ("Select matching fields", select_field),
        ("Select whole movie", select_movie),
        ("Clear selection", lambda: tree.selection_remove(*tree.selection())),
    ):
        ttk.Button(actions, text=local(dialog, label), command=callback, width=-5).pack(
            side="left", padx=2
        )
    ttk.Button(actions, text=local(dialog, "Apply Selected"), command=apply).pack(side="right")
    ttk.Button(actions, text=local(dialog, "Cancel"), command=dialog.destroy).pack(
        side="right", padx=4
    )
