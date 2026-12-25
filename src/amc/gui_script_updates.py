"""Windows to review a script update and to go back to an older version."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from .gui_common import _SERVICE_ERRORS, BUNDLED_SCRIPTS, make_modal
from .script_updates import (
    ORIGINS,
    PUBLISHER,
    UNIT_CHOICES,
    ChangedFilesError,
    UnitReview,
    UpdateReview,
    back_differences,
    differences,
    go_back,
    install_update,
    plan_update,
    review_back,
    review_update,
)
from .script_versions import Version, script_versions
from .texts import local_error
from .translations import local

if TYPE_CHECKING:
    from .gui import CatalogWindow
    from .gui_scripts import ScriptManager

_KINDS = {
    "update": "Before the update from the publisher",
    "back": "Before going back",
    "edit": "Before the last edit",
}


def _day(time: str) -> str:
    try:
        return f"{datetime.fromisoformat(time).astimezone():%Y-%m-%d %H:%M}"
    except (OSError, OverflowError, ValueError):
        return time


def _origin(window: CatalogWindow, origin: tuple[str, str]) -> str:
    text = local(window, ORIGINS[origin[0]])
    return f"{text}, {_day(origin[1])}" if origin[1] else text


class _Differences:
    """A text with the differences of several files. A list beside it jumps to a file."""

    def __init__(self, dialog: tk.Toplevel, window: CatalogWindow, height: int) -> None:
        self.box = tk.Text(dialog, width=84, height=height, wrap="none")
        self.scroll = ttk.Scrollbar(dialog, command=self.box.yview)
        self.across = ttk.Scrollbar(dialog, orient="horizontal", command=self.box.xview)
        self.box.configure(yscrollcommand=self.scroll.set, xscrollcommand=self.across.set)
        for tag, background in (("add", "#dff3df"), ("remove", "#f9dede"), ("file", "#dde6f5")):
            self.box.tag_configure(tag, background=background, foreground="#1a1a1a")
        self.box.tag_raise("sel")
        self.none = local(window, "The files have no differences.")

    def grid(self, row: int) -> None:
        self.box.grid(row=row, column=0, sticky="nsew", padx=(8, 0))
        self.scroll.grid(row=row, column=1, sticky="ns", padx=(0, 8))
        self.across.grid(row=row + 1, column=0, sticky="ew", padx=(8, 0))

    def show(self, found: Sequence[tuple[str, str]]) -> None:
        self.box.configure(state="normal")
        self.box.delete("1.0", "end")
        for name, text in found:
            self.box.mark_set(f"file {name}", "end-1c")
            self.box.mark_gravity(f"file {name}", "left")
            for line in text.splitlines():
                tag = "file" if line.startswith(("--- ", "+++ ", "@@")) else ""
                tag = tag or {"+": "add", "-": "remove"}.get(line[:1], "")
                self.box.insert("end", line + "\n", tag)
            self.box.insert("end", "\n")
        if not found:
            self.box.insert("end", self.none)
        self.box.configure(state="disabled")

    def jump(self, name: str) -> None:
        if f"file {name}" in self.box.mark_names():
            self.box.see("end")
            self.box.see(f"file {name}")


class UpdateWindow:
    """Show what an update changes. Nothing is written before Install."""

    def __init__(self, window: CatalogWindow, parent: tk.Toplevel, review: UpdateReview) -> None:
        self.window, self.review = window, review
        self.answer: tuple[dict[str, str], bool] | None = None
        self.dialog = tk.Toplevel(parent)
        self.dialog.title(local(window, "Install Script Revision"))
        self.dialog.transient(parent)
        self.dialog.columnconfigure(0, weight=1)
        self.dialog.rowconfigure(2, weight=1)
        self._build_summary()
        self.boxes: dict[str, tuple[ttk.Combobox, tuple[str, ...]]] = {}
        if review.units:
            self._build_units()
        self.text = _Differences(self.dialog, window, 14 if review.units else 20)
        self.text.grid(2)
        self.text.show(differences(review))
        buttons = ttk.Frame(self.dialog, padding=8)
        buttons.grid(row=4, column=0, columnspan=2, sticky="ew")
        self.cancel = ttk.Button(buttons, text=local(window, "Cancel"), command=self.dialog.destroy)
        self.cancel.pack(side="right", padx=(6, 0))
        ttk.Button(
            buttons, text=local(window, "Install Script Revision"), command=self.accept
        ).pack(side="right")

    def say(self, text: str, **values: object) -> str:
        return local(self.window, text).format(**values)

    def _build_summary(self) -> None:
        review = self.review
        old, new = review.versions()
        lines = [
            self.say("{name} from {source}", name=review.name, source=PUBLISHER)
            + (f"  ·  {old or '–'} → {new or '–'}" if old or new else ""),
            self.say("The copy in use: {origin}", origin=_origin(self.window, review.origin)),
            self.say("Checksum (SHA-256): {sum}", sum=review.sha256[:16] + "…"),
            self.say(
                "Installing does not run the script or allow web access. All files change "
                "together, and you can go back with Previous Versions."
            ),
        ]
        ttk.Label(
            self.dialog, text="\n".join(lines), wraplength=720, justify="left", padding=8
        ).grid(row=0, column=0, columnspan=2, sticky="ew")

    def _build_units(self) -> None:
        frame = ttk.LabelFrame(self.dialog, text=local(self.window, "Shared units"), padding=6)
        frame.grid(row=1, column=0, columnspan=2, sticky="ew", padx=8, pady=(0, 6))
        frame.columnconfigure(1, weight=1)
        changed = [unit for unit in self.review.units if unit.new is not None]
        row = 0
        for unit in changed:
            button = ttk.Button(
                frame,
                text=unit.filename,
                command=lambda name=unit.filename: self.text.jump(name),  # type: ignore[misc]
            )
            button.grid(row=row, column=0, sticky="nw", padx=(0, 8), pady=2)
            ttk.Label(frame, text=self._unit_text(unit), wraplength=400, justify="left").grid(
                row=row, column=1, sticky="ew", pady=2
            )
            labels = [local(self.window, UNIT_CHOICES[key]) for key in unit.choices]
            box = ttk.Combobox(frame, values=labels, state="readonly", width=36)
            box.current(0)
            box.label_text = unit.filename  # type: ignore[attr-defined]
            box.grid(row=row, column=2, sticky="ne", padx=(8, 0), pady=2)
            self.boxes[unit.name] = (box, unit.choices)
            row += 1
        rest = [unit for unit in self.review.units if unit.new is None]
        for note in dict.fromkeys(unit.note for unit in rest):
            names = ", ".join(unit.filename for unit in rest if unit.note == note)
            text = (
                self.say("Not checked, the installed copy stays: {names}", names=names)
                + f" ({note})"
                if note
                else self.say("No change: {names}", names=names)
            )
            ttk.Label(frame, text=text, wraplength=700, justify="left").grid(
                row=row, column=0, columnspan=3, sticky="w", pady=2
            )
            row += 1

    def _unit_text(self, unit: UnitReview) -> str:
        lines = [_origin(self.window, unit.origin)]
        if unit.private:
            lines.append(local(self.window, "Used only by this script"))
        if unit.users:
            names = ", ".join(unit.users[:4])
            if len(unit.users) > 4:
                names += self.say(" and {count} more", count=len(unit.users) - 4)
            lines.append(self.say("Also used by: {names}", names=names))
        else:
            lines.append(local(self.window, "No other script uses it"))
        return "\n".join(lines)

    def choices(self) -> dict[str, str]:
        return {name: keys[box.current()] for name, (box, keys) in self.boxes.items()}

    def accept(self) -> None:
        """Check the choices, and ask before a file with changes of a person goes away."""
        choices = self.choices()
        try:
            own = [item.name for item in plan_update(self.review, choices) if item.before_own]
        except _SERVICE_ERRORS as error:
            _problem(self.window, self.dialog, error)
            return
        if own and not ask_changed(self.window, self.dialog, own):
            return
        self.answer = choices, bool(own)
        self.dialog.destroy()

    def ask(self) -> tuple[dict[str, str], bool] | None:
        """Return the choices for the units and the consent, or None."""
        self.dialog.bind("<Escape>", lambda _event: self.dialog.destroy())
        make_modal(self.dialog, focus=self.cancel)
        self.dialog.wait_window()
        return self.answer


def _problem(window: CatalogWindow, parent: tk.Misc, error: BaseException) -> None:
    messagebox.showerror(
        local(window, "Could not install script update"), local_error(parent, error), parent=parent
    )


def ask_changed(window: CatalogWindow, parent: tk.Misc, names: Sequence[str]) -> bool:
    return messagebox.askyesno(
        local(window, "Replace changed files"),
        local(
            window,
            "These files were added or changed on this computer:\n{names}\n\n"
            "Replace them? The copies you have now are kept as an older version.",
        ).format(names="\n".join(names)),
        parent=parent,
    )


def check_for_update(
    manager: ScriptManager,
    path: Path,
    download: Callable[[str], bytes],
    fetch_unit: Callable[[str], bytes],
) -> Path | None:
    """Download, review and install an update. Return the installed script."""
    window, folder = manager.window, manager.user_scripts
    try:
        payload = download(path.name)
        review = review_update(path, folder, payload, fetch_unit, bundled=BUNDLED_SCRIPTS)
        if not review.is_new:
            manager.show(local(window, "The publisher's copy matches the local script."))
            return None
        answer = UpdateWindow(window, manager.dialog, review).ask()
        manager.take_grab()
        if answer is None:
            return None
        install_update(review, answer[0], replace_changed=answer[1])
    except _SERVICE_ERRORS as error:
        _problem(window, manager.dialog, error)
        return None
    return folder / path.name


class VersionsWindow:
    """List the older versions of a script and go back to one of them."""

    def __init__(self, manager: ScriptManager, name: str, versions: list[Version]) -> None:
        self.manager, self.window = manager, manager.window
        self.name, self.versions = name, versions
        self.dialog = tk.Toplevel(manager.dialog)
        self.dialog.title(f"{local(self.window, 'Previous Versions')} — {name}")
        self.dialog.transient(manager.dialog)
        self.dialog.columnconfigure(0, weight=1)
        self.dialog.rowconfigure(2, weight=1)
        self.table = ttk.Treeview(
            self.dialog,
            columns=("time", "kind", "files"),
            show="headings",
            selectmode="browse",
            height=6,
            style="Catalog.Treeview",
        )
        for key, label, width in (
            ("time", "Date", 140),
            ("kind", "Version", 260),
            ("files", "Files", 280),
        ):
            self.table.heading(key, text=local(self.window, label), anchor="w")
            self.table.column(key, width=width, stretch=key == "files")
        self.table.grid(row=0, column=0, sticky="ew", padx=(8, 0), pady=(8, 4))
        scroll = ttk.Scrollbar(self.dialog, command=self.table.yview)
        scroll.grid(row=0, column=1, sticky="ns", padx=(0, 8), pady=(8, 4))
        self.table.configure(yscrollcommand=scroll.set)
        ttk.Label(self.dialog, text=local(self.window, "Going back makes these changes:")).grid(
            row=1, column=0, sticky="w", padx=8
        )
        self.text = _Differences(self.dialog, self.window, 14)
        self.text.grid(2)
        buttons = ttk.Frame(self.dialog, padding=8)
        buttons.grid(row=4, column=0, columnspan=2, sticky="ew")
        ttk.Button(buttons, text=local(self.window, "Close"), command=self.close).pack(
            side="right", padx=(6, 0)
        )
        self.back = ttk.Button(
            buttons, text=local(self.window, "Go Back to This Version"), command=self.accept
        )
        self.back.pack(side="right")
        for index, version in enumerate(versions):
            files = [f.name for f in version.files if not f.name.endswith((".json", ".bak"))]
            kind = local(self.window, _KINDS.get(version.kind, version.kind))
            self.table.insert(
                "", "end", iid=str(index), values=(_day(version.time), kind, ", ".join(files))
            )
        self.table.bind("<<TreeviewSelect>>", self.show)
        self.dialog.protocol("WM_DELETE_WINDOW", self.close)
        self.dialog.bind("<Escape>", lambda _event: self.close())
        self.table.selection_set("0")
        self.table.focus("0")
        make_modal(self.dialog, focus=self.table)

    def close(self) -> None:
        self.dialog.destroy()
        self.manager.take_grab()

    def chosen(self) -> Version | None:
        rows = self.table.selection()
        return self.versions[int(rows[0])] if rows else None

    def show(self, _event: tk.Event | None = None) -> None:
        version = self.chosen()
        self.back.state(["disabled"])
        if version is None:
            return
        try:
            review = review_back(self.manager.user_scripts, self.name, version.id)
        except _SERVICE_ERRORS as error:
            self.text.show([("", local_error(self.window, error))])
            return
        self.text.show(back_differences(review))
        self.back.state(["!disabled"])

    def accept(self) -> None:
        version = self.chosen()
        if version is None:
            return
        folder = self.manager.user_scripts
        agreed = False
        try:
            review = review_back(folder, self.name, version.id)
            while True:
                try:
                    go_back(
                        folder,
                        self.name,
                        review,
                        bundled=BUNDLED_SCRIPTS,
                        replace_changed=agreed,
                    )
                    break
                except ChangedFilesError as error:
                    agreed = ask_changed(self.window, self.dialog, error.names)
                    if not agreed:
                        return
        except _SERVICE_ERRORS as error:
            messagebox.showerror(
                local(self.window, "Could not go back"),
                local_error(self.dialog, error),
                parent=self.dialog,
            )
            return
        self.close()
        self.manager.files_changed(self.name)


def show_versions(manager: ScriptManager, name: str) -> None:
    """Open the list of older versions, or say that there are none."""
    versions = script_versions(manager.user_scripts, name)
    if versions:
        VersionsWindow(manager, name, versions)
        return
    messagebox.showinfo(
        local(manager.window, "Previous Versions"),
        local(manager.window, "There is no older version of {name}.").format(name=name),
        parent=manager.dialog,
    )
