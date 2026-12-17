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

if TYPE_CHECKING:
    from .gui import CatalogWindow

from .maintenance import PROTECTED, merge_preview, scan_health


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
            responses.put(("error", str(error)))

    def poll():
        if cancel.is_set() or not dialog.winfo_exists():
            return
        try:
            while True:
                kind, data = responses.get_nowait()
                if kind == "progress":
                    label.configure(text=f"Scanned {data:,}")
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
        tree.heading(name, text=name)
        tree.column(name, width=100 if i == 0 else 210)
    for i, row in enumerate(rows):
        tree.insert("", "end", iid=str(i), values=row)
    dialog.bind("<Escape>", lambda event: dialog.destroy())
    dialog.transient(parent.winfo_toplevel())
    dialog.grab_set()
    return dialog, tree


def health_window(parent: CatalogWindow) -> None:
    catalog = parent.service.catalog
    path = parent.service.path

    def display(rows):
        dialog, tree = review_table(
            parent, f"Catalog Health — {len(rows)} findings", ("Movie", "Finding", "Details"), rows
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
        "Catalog Health",
        lambda cancel, progress: scan_health(catalog, path, cancel, progress),
        display,
    )


def duplicate_window(parent: CatalogWindow) -> None:
    service = parent.service
    groups = service.duplicate_review_groups()
    if not groups:
        messagebox.showinfo("Review Duplicates", "No duplicate groups.", parent=parent)
        return
    dialog, tree = review_table(
        parent,
        "Review Duplicates",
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
        view, grid = review_table(parent, "Choose values", ("Field", "Keep", "Other", "Result"), [])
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
                    values=(field, *(getattr(m, field) or "" for m in (left, right, result))),
                )

        def choose(source):
            if grid.selection():
                field = grid.selection()[0]
                choices[field] = int(source.get())
                refresh()
                grid.selection_set(field)

        def apply():
            if not messagebox.askyesno(
                "Merge duplicates",
                f"Keep #{keep.get()} and archive {len(group) - 1} other records? Pictures, Extras, custom values and loan state stay with the retained record.",
                parent=view,
            ):
                return
            try:
                service.review_duplicate_group(key, keep=int(keep.get()), choices=choices)
            except (CatalogError, ValueError, TypeError, OSError) as exc:
                messagebox.showerror("Merge duplicates", str(exc), parent=view)
                return
            view.destroy()
            parent.refresh()

        for name, box in (("Keep", keep), ("Other", other)):
            box.bind("<<ComboboxSelected>>", refresh)
            box.pack(side="left", padx=4)
            ttk.Button(view, text="Use " + name, command=lambda source=box: choose(source)).pack(
                side="left"
            )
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
            "Clean Selection", "Select movies in a writable catalog.", parent=parent
        )
        return
    dialog = tk.Toplevel(parent)
    dialog.title("Clean Selection")
    dialog.grab_set()
    ttk.Label(
        dialog, text=f"Apply to {len(movies)} selected movies. First movie is #{movies[0].number}."
    ).pack(padx=10, pady=5)
    fields = tk.Listbox(dialog, selectmode="multiple", exportselection=False, width=42)
    fields.pack()
    fields.insert("end", *TEXT_FIELDS)
    mode = ttk.Combobox(
        dialog, state="readonly", values=("Trim spaces", "Title case", "Replace", "Copy from first")
    )
    mode.current(0)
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
                messagebox.showinfo("Clean Selection", "No changes.", parent=dialog)
                return
            originals = {m.number: m for m in movies}
            rows = [
                (m.number, f, getattr(originals[m.number], f), getattr(m, f))
                for m in updates
                for f in selected
                if getattr(originals[m.number], f) != getattr(m, f)
            ]
            check, _ = review_table(
                parent, "Confirm changes", ("Movie", "Field", "Before", "After"), rows
            )

            def apply():
                try:
                    parent.service.replace_many(updates)
                except (ValueError, OSError, TypeError, CatalogError) as error:
                    messagebox.showerror("Clean Selection", str(error), parent=check)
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
            ttk.Button(check, text=f"Apply to {len(updates)} movies", command=apply).pack(
                side="right"
            )
        except ValueError as exc:
            messagebox.showerror("Clean Selection", str(exc), parent=dialog)

    ttk.Button(dialog, text="Preview", command=preview).pack(pady=6)
    ttk.Button(dialog, text="Cancel", command=dialog.destroy).pack()


def media_window(parent: CatalogWindow) -> None:
    import shutil
    from tkinter import filedialog, simpledialog

    from .rescan import media_scan

    path = filedialog.askdirectory(parent=parent, title="Scan media folder")
    if not path:
        return
    old = simpledialog.askstring(
        "Map media root", "Previous folder on the other computer (optional)", parent=parent
    )
    if old is None:
        return
    probe = shutil.which("ffprobe")
    if probe and not messagebox.askyesno(
        "Media scan", "Inspect new video tracks with local FFprobe?", parent=parent
    ):
        probe = None
    service = parent.service
    catalog = service.catalog

    def display(items):
        dialog, tree = review_table(
            parent,
            f"Media scan — {len(items)} findings",
            ("Action", "Movie", "File"),
            [(item.action, item.number or "New", item.path) for item in items],
        )
        tree.configure(selectmode="extended")
        ttk.Label(
            dialog,
            text="Select Add or Relink rows. Verify Same size matches manually. Ambiguous rows are skipped.",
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
                "Media scan", f"Apply {len(selected)} selected changes?", parent=dialog
            ):
                return
            try:
                service.apply_media_scan(catalog, selected)
            except (ValueError, OSError, TypeError, CatalogError) as error:
                messagebox.showerror("Media scan", str(error), parent=dialog)
                return
            dialog.destroy()
            parent.refresh()

        ttk.Button(dialog, text="Apply Selected", command=apply).pack(side="right", pady=6)
        ttk.Button(dialog, text="Cancel", command=dialog.destroy).pack(side="right")

    run_scan(
        parent,
        "Scan media folder",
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
        text="Viewings by year • "
        + (", ".join(f"{year} ({years[year]})" for year in sorted(years, reverse=True)) or "None"),
        wraplength=460,
    ).pack(anchor="w")
    ttk.Label(
        body, text=f"{len(selected)} selected • Changes enable persistent IDs in this catalog"
    ).pack(anchor="w", pady=6)
    if selected:
        history = tk.Listbox(body, width=65, height=5)
        history.pack(fill="both", expand=True)
        for movie in selected:
            data = activity(catalog.metadata, movie.number)
            views = data.get("views", [])
            status = "Overdue" if matches(catalog.metadata, movie.number, "overdue") else "Due"
            history.insert(
                "end",
                f"{movie.number} • {movie.display_title()} • {len(views)} viewings"
                + (f" • {status} {data['due']}" if data.get("due") else ""),
            )
            for day in sorted(views, reverse=True):
                history.insert("end", f"    {day}")

    def change(action):
        value = ""
        if action in ("view", "due"):
            value = simpledialog.askstring(
                "Viewing date" if action == "view" else "Loan due date",
                "YYYY-MM-DD" + (" (empty clears due date)" if action == "due" else ""),
                initialvalue=date.today().isoformat(),
                parent=dialog,
            )
            if value is None:
                return
        try:
            parent.service.record_activity([m.number for m in selected], action, value)
        except (CatalogError, ValueError, OSError) as exc:
            messagebox.showerror("Smart Collections", str(exc), parent=dialog)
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
            parent.refresh(reveal=int(choice(rows)))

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
