"""Desktop entry points for trial catalogs and one-way AMC migration."""

from __future__ import annotations

import io
import tempfile
import tkinter as tk
from functools import partial
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageDraw

from .application import CatalogService
from .custom_fields import with_custom_values
from .errors import CatalogError
from .migration import Preview, common_folders, discover, migrate, preview
from .model import Movie
from .portable import migration_wizard, pack_archive, restore_with_prompt
from .supplementary import new_supplementary_row
from .texts import local_error
from .translations import local


def create_sample(destination: Path) -> Path:
    """Create fresh editable examples and a separate reset archive."""
    if destination.exists() or destination.is_symlink():
        raise ValueError("Choose a new folder for the sample.")
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        stage = Path(temp) / "Sample"
        stage.mkdir()
        service = CatalogService(stage / "Sample.json")
        service.add_many(
            [
                Movie(
                    title="The Last Signal",
                    director="Lina Mora",
                    year=2019,
                    category="Mystery, Drama",
                    checked=True,
                    rating=8.5,
                ),
                Movie(
                    title="Café Meridian",
                    director="Paz Vegares",
                    year=2023,
                    category="Comedy",
                    color_tag=2,
                ),
                Movie(
                    title="Night Ferry",
                    director="Lina Mora",
                    year=2014,
                    category="Drama",
                    media_type="DVD",
                ),
                Movie(
                    title="Night Ferry",
                    director="Lina Mora",
                    year=2014,
                    category="Drama",
                    media_type="Blu-ray",
                ),
                Movie(
                    title="Glass Archipelago", director="Alex Pine", year=2021, category="Adventure"
                ),
            ]
        )
        service.add_custom_field_definition(
            namespace="native", tag="Shelf", label="Shelf", field_type="ftString"
        )
        for number, color in enumerate(("#24435a", "#97451e", "#145552", "#473454"), 1):
            movie = service.catalog.get(number)
            movie = with_custom_values(movie, service.catalog.metadata, {"Shelf": f"A-{number}"})
            if number == 1:
                movie = new_supplementary_row(movie, xml=False).update(
                    movie, "The lighthouse set", "Behind the scenes", None
                )
            service.replace(number, movie)
            image = Image.new("RGB", (240, 360), color)
            draw = ImageDraw.Draw(image)
            draw.ellipse((35, 40, 205, 210), fill="#ffda88")
            for i in range(number + 2):
                draw.line((0, 130 + i * 18, 240, 185 + i * 12), fill=color, width=8)
            draw.text((20, 270), movie.title, fill="white")
            draw.text((20, 300), str(movie.year), fill="white")
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
            service.upload_picture(number, buffer.getvalue(), embed=number != 2)
        service.check_out(3, "Sam Example")
        pack_archive(service.path, stage / "Reset.zip")
        if destination.exists() or destination.is_symlink():
            raise ValueError("Choose a new folder for the sample.")
        stage.rename(destination)
    return destination / "Sample.json"


def _new_folder(parent, name: str) -> Path | None:
    folder = filedialog.askdirectory(
        title=local(parent, "Choose parent folder"), mustexist=True, parent=parent
    )
    if not folder:
        return None
    target = Path(folder) / name
    i = 1
    while target.exists() or target.is_symlink():
        i += 1
        target = Path(folder) / f"{name} {i}"
    return target


def _open_copy(window, path: Path) -> None:
    window._open_catalog_path(str(path))
    if window.path == path:
        window.clear_filters()


def sample(window) -> None:
    target = _new_folder(window, "AMC Sample")
    if target:
        try:
            path = create_sample(target)
        except (CatalogError, OSError, ValueError, TypeError) as error:
            messagebox.showerror(
                local(window, "Sample collection"), local_error(window, error), parent=window
            )
            return
        _open_copy(window, path)


def restore(window) -> None:
    archive = filedialog.askopenfilename(
        parent=window,
        title=local(window, "Open trusted backup"),
        filetypes=[("Portable archive", "*.zip")],
    )
    if not archive:
        return
    target = _new_folder(window, "Restored AMC")
    if target:
        try:
            path = restore_with_prompt(window, Path(archive), target)
            if path is None:
                return
        except (CatalogError, OSError, ValueError, TypeError) as error:
            messagebox.showerror(
                local(window, "Restore"), local_error(window, error), parent=window
            )
            return
        _open_copy(window, path)


def welcome(window) -> None:
    from .gui_common import make_modal

    dialog = tk.Toplevel(window)
    dialog.title(local(window, "Get started"))
    dialog.transient(window.winfo_toplevel())
    body = ttk.Frame(dialog, padding=16)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="AMC Python", font="TkHeadingFont").pack(anchor="w")
    ttk.Label(
        body, text=local(window, "Work locally. Changes save to the open catalog."), wraplength=420
    ).pack(anchor="w", pady=(4, 10))

    def launch(action):
        dialog.destroy()
        action()

    actions = [
        ("Open catalog", window.open_catalog),
        ("Migrate an AMC collection", lambda: assistant(window)),
        ("New Catalog", window.new_catalog),
        ("Explore a sample collection", lambda: sample(window)),
        ("Restore portable backup", lambda: restore(window)),
    ]
    last = window._preferences.last_catalog
    if last and Path(last).is_file() and Path(last) != window.path:
        actions.insert(0, ("Continue", lambda: window._open_catalog_path(last)))
    buttons = []
    for label, action in actions:
        button = ttk.Button(body, text=local(window, label), command=partial(launch, action))
        button.pack(fill="x", pady=3)
        buttons.append(button)
    from .accessibility import legacy_reference
    from .gui_classic import choose
    from .workspace import workspace

    more = ttk.Frame(body)
    for caption, callback in (
        ("Classic AMC...", partial(choose, window)),
        ("Where is this feature?", partial(legacy_reference, window)),
        ("Load Workspace", partial(workspace, window, False)),
        ("Save Workspace", partial(workspace, window, True)),
        ("Portable Collection", partial(migration_wizard, window)),
    ):
        ttk.Button(more, text=local(window, caption), command=partial(launch, callback)).pack(
            fill="x", pady=2
        )
    expanded = tk.BooleanVar(dialog)

    def toggle():
        if expanded.get():
            more.pack(fill="x", after=toggle_button)
        else:
            more.pack_forget()

    toggle_button = ttk.Checkbutton(
        body, text=local(window, "Show more tools"), variable=expanded, command=toggle
    )
    toggle_button.pack(anchor="w", pady=4)
    ttk.Button(body, text=local(window, "Close"), command=dialog.destroy).pack(
        anchor="e", pady=(8, 0)
    )
    dialog.bind("<Escape>", lambda _: dialog.destroy())
    make_modal(dialog, focus=buttons[0])


def assistant(window) -> None:
    from .gui_common import make_modal

    dialog = tk.Toplevel(window)
    dialog.title(local(window, "Migrate an AMC collection"))
    dialog.transient(window.winfo_toplevel())
    body = ttk.Frame(dialog, padding=14)
    body.pack(fill="both", expand=True)
    body.columnconfigure(0, weight=1)
    body.rowconfigure(5, weight=1)
    catalogs, installations = discover(common_folders())
    ttk.Label(body, text=local(window, "Original catalog")).grid(row=0, column=0, sticky="w")
    source = ttk.Combobox(body, width=36, values=[str(p) for p in catalogs])
    source.grid(row=1, column=0, sticky="ew", pady=4)
    if window.path.is_file():
        source.set(str(window.path.resolve()))
    elif catalogs:
        source.current(0)
    ttk.Label(
        body,
        text=local(window, "Optional AMC data folder for scripts, templates and display settings"),
        wraplength=min(580, dialog.winfo_screenwidth() - 96),
    ).grid(row=2, column=0, columnspan=2, sticky="w")
    data = ttk.Combobox(body, values=["", *(str(p) for p in installations)])
    data.grid(row=3, column=0, sticky="ew", pady=4)

    def browse():
        path = filedialog.askopenfilename(
            parent=dialog, filetypes=[("Catalogs", "*.amc *.xml *.csv *.json")]
        )
        if path:
            source.set(path)

    def resources():
        path = filedialog.askdirectory(parent=dialog, mustexist=True)
        if path:
            data.set(path)

    controls = []
    for row, fn in [(1, browse), (3, resources)]:
        button = ttk.Button(body, text=local(window, "Browse"), command=fn)
        button.grid(row=row, column=1, padx=(8, 0))
        controls.append(button)
    ttk.Label(
        body,
        text=local(window, "Use trusted local files. The original stays unchanged."),
        wraplength=480,
    ).grid(row=4, columnspan=2, sticky="w", pady=6)
    output = tk.Text(body, height=10, width=48, wrap="word", state="disabled")
    output.grid(row=5, column=0, columnspan=2, sticky="nsew")
    scroll = ttk.Scrollbar(body, orient="vertical", command=output.yview)
    scroll.grid(row=5, column=2, sticky="ns")
    output.configure(yscrollcommand=scroll.set)
    actions = ttk.Frame(body)
    actions.grid(row=6, columnspan=2, sticky="ew", pady=(10, 0))
    plan: Preview | None = None
    busy = False

    def show(message):
        output.configure(state="normal")
        output.delete("1.0", "end")
        output.insert("1.0", message)
        output.configure(state="disabled")

    def close(_event=None):
        if not busy:
            dialog.destroy()

    def run(job):
        nonlocal busy, plan
        if busy:
            return
        plan = None
        busy = True
        show(local(window, "Working…"))
        for control in [*controls, source, data, cancel, inspect, copy]:
            control.configure(state="disabled")
        queue: Queue = Queue()

        def worker():
            try:
                queue.put(job())
            except Exception as error:
                queue.put(error)

        def poll():
            nonlocal busy, plan
            try:
                result = queue.get_nowait()
            except Empty:
                dialog.after(80, poll)
                return
            busy = False
            for control in [*controls, source, data, cancel, inspect]:
                control.configure(state="normal")
            if isinstance(result, Exception):
                show(str(result))
            elif isinstance(result, Preview):
                plan = result
                show(
                    "\n".join(
                        [result.summary, *result.problems, *(str(p) for p in result.resources)]
                    )
                )
                if not result.problems:
                    copy.configure(state="normal")
                    copy.focus_set()
            else:
                dialog.destroy()
                _open_copy(window, result)
                messagebox.showinfo(
                    local(window, "Migration complete"),
                    local(
                        window,
                        "{result}\n\nReport: {path}\n\nTo roll back, reopen the original catalog. Scripts and templates remain separate for review.",
                    ).format(result=result, path=result.parents[1] / "migration.json"),
                    parent=window,
                )

        Thread(target=worker, daemon=True).start()
        dialog.after(80, poll)

    def review():
        path = Path(source_path.get())
        folder = Path(data_path.get()) if data_path.get() else None
        run(lambda: preview(path, folder))

    def apply():
        current = plan
        if not current:
            return
        target = _new_folder(dialog, "AMC Migration")
        if target and messagebox.askokcancel(
            local(window, "Create working copy"), str(target), parent=dialog
        ):
            run(lambda: migrate(current, target))

    def invalidate(*_args):
        nonlocal plan
        plan = None
        copy.configure(state="disabled")
        show("")

    inspect = ttk.Button(actions, text=local(window, "Preview"), command=review)
    inspect.pack(side="left")
    copy = ttk.Button(
        actions, text=local(window, "Create working copy"), state="disabled", command=apply
    )
    copy.pack(side="right")
    cancel = ttk.Button(actions, text=local(window, "Cancel"), command=close)
    cancel.pack(side="right", padx=6)
    source_path = tk.StringVar(dialog, value=source.get())
    data_path = tk.StringVar(dialog)
    source.configure(textvariable=source_path)
    data.configure(textvariable=data_path)
    for var in (source_path, data_path):
        var.trace_add("write", invalidate)
    dialog.protocol("WM_DELETE_WINDOW", close)
    dialog.bind("<Escape>", close)
    # Leave space for window decorations and keep the footer reachable at high DPI.
    dialog.update_idletasks()
    width = min(dialog.winfo_reqwidth(), dialog.winfo_screenwidth() - 64)
    height = min(dialog.winfo_reqheight(), dialog.winfo_screenheight() - 96)
    dialog.geometry(f"{width}x{height}")
    make_modal(dialog, focus=source)
