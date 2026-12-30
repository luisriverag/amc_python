"""Interactive statement stops in the Script Manager's ordinary preview."""

from __future__ import annotations

import re
import tkinter as tk
from collections.abc import Callable
from functools import partial
from pathlib import Path
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText
from typing import TYPE_CHECKING

from .dialog_keys import descendants
from .gui_layout import _wrap_toolbar
from .script_runtime import ScriptCancelled, ScriptSession
from .scripts import sensitive_parameter

if TYPE_CHECKING:
    from .gui_scripts import ScriptManager


def watch_name(code: tk.Text, fallback: str = "") -> str:
    if code.tag_ranges("sel"):
        name = code.get("sel.first", "sel.last")
    else:
        name = fallback.strip() or code.get("insert wordstart", "insert wordend")
    name = name.strip().casefold()
    if not re.fullmatch("[a-z_][a-z0-9_]{0,63}", name) or sensitive_parameter(name):
        return ""
    return name


def classic_debug_buttons(
    bar: ttk.Frame,
    say: Callable[[str], str],
    run: Callable[[], object],
    toggle: Callable[[], object],
    clear: Callable[[], object],
    over: Callable[[], object],
    cursor: Callable[[], object],
    watch: Callable[[], object],
    *,
    stop: Callable[[], object] | None = None,
    evaluate: Callable[[], object] | None = None,
) -> list[tk.Widget]:
    """The editor and paused debugger share AMC's command positions."""

    def action(label: str, callback: Callable[[], object] | None, key: str = "") -> ttk.Button:
        return ttk.Button(
            bar,
            text=say(label) + key,
            command=callback or "",
            width=-3,
            state="normal" if callback else "disabled",
        )

    return [
        action("Run", run, "  F9"),
        action("Stop", stop, "  Ctrl+F2"),
        ttk.Separator(bar, orient="vertical"),
        action("Breakpoint", toggle, "  F5"),
        action("Clear breakpoints", clear),
        action("Step over", over, "  F8"),
        action("Run to cursor", cursor, "  F4"),
        action("Evaluate", evaluate),
        action("Add watch", watch),
        ttk.Separator(bar, orient="vertical"),
    ]


class Debugger:
    """One paused batch. Execution stays on Tk's thread and owns no extra permissions."""

    def __init__(self, manager: ScriptManager, session: ScriptSession, path: Path) -> None:
        self.manager = manager
        self.editor = manager.debug_editor
        self.session = session
        self.path = path
        self.step = not manager.debug_run
        self.depth: int | None = None
        self.cursor = ("", manager.debug_cursor)
        self.unit = ""
        self.stops = manager.unit_stops.setdefault(path, {})
        self.stops[""] = manager.breakpoints.setdefault(path, set())
        self.watches = manager.watches.setdefault(path, [])
        self.dialog: tk.Toplevel | None = None
        self.number = 0

    def build(self) -> None:
        say = self.manager.say
        if self.editor is None:
            window = tk.Toplevel(self.manager.dialog)
            window.transient(self.manager.dialog)
            window.title(f"{say('Debugger')} — {self.path.name}")
            window.maxsize(
                max(480, window.winfo_screenwidth() - 48),
                max(380, window.winfo_screenheight() - 80),
            )
            dialog = ttk.Frame(window)
            dialog.pack(fill="both", expand=True)
        else:
            window = self.editor.dialog
            tabs = self.editor.tabs
            dialog = ttk.Frame(tabs, name="debugger")
            tabs.add(dialog, text=say("Debugger"))
            tabs.select(dialog)
            for page in (self.editor.page, self.editor.scripts):
                tabs.tab(page, state="disabled")
            window.tk.call(window, "configure", "-menu", "")
        self.dialog = window
        self.panel = dialog
        dialog.columnconfigure(0, weight=1)
        dialog.rowconfigure(2, weight=1)
        self.location = tk.StringVar(dialog)
        self.action = tk.StringVar(dialog)
        self.feedback = tk.StringVar(dialog)
        self.name = tk.StringVar(dialog)
        bar = ttk.Frame(dialog)
        bar.grid(row=0, column=0, sticky="ew", padx=8, pady=6, columnspan=2)
        if self.manager.window.classic:
            controls = classic_debug_buttons(
                bar,
                say,
                partial(self.action.set, "run"),
                self.toggle,
                self.clear,
                partial(self.action.set, "over"),
                partial(self.action.set, "cursor"),
                partial(self.inspect, True, at_cursor=True),
                stop=partial(self.action.set, "stop"),
                evaluate=partial(self.inspect, at_cursor=True, expanded=True),
            )
            controls.append(
                ttk.Button(
                    bar, text=say("Step"), command=partial(self.action.set, "step"), width=-3
                )
            )
            self.arrange = _wrap_toolbar(bar, controls)
        else:
            self.arrange = _wrap_toolbar(
                bar,
                [
                    *[
                        ttk.Button(
                            bar, text=say(label) + shortcut, command=partial(self.action.set, cmd)
                        )
                        for label, shortcut, cmd in (
                            ("Run", "  F9", "run"),
                            ("Step", "", "step"),
                            ("Step over", "  F8", "over"),
                            ("Run to cursor", "  F4", "cursor"),
                            ("Stop", "  Ctrl+F2", "stop"),
                        )
                    ],
                    ttk.Button(bar, text=say("Breakpoint") + "  F5", command=self.toggle),
                    ttk.Button(bar, text=say("Clear breakpoints"), command=self.clear),
                ],
            )
        ttk.Label(dialog, textvariable=self.location, anchor="w").grid(
            row=1, column=0, sticky="ew", padx=8, columnspan=2
        )
        self.code = tk.Text(
            dialog, width=88, height=18, wrap="none", font="TkFixedFont", exportselection=False
        )
        self.code.grid(row=2, column=0, sticky="nsew", padx=(8, 0), pady=(4, 0))
        scroll = ttk.Scrollbar(dialog, command=self.code.yview)
        scroll.grid(row=2, column=1, sticky="ns")
        horizontal = ttk.Scrollbar(dialog, orient="horizontal", command=self.code.xview)
        horizontal.grid(row=3, column=0, sticky="ew", padx=(8, 0))
        self.code.configure(yscrollcommand=scroll.set, xscrollcommand=horizontal.set)
        self.code.tag_configure("current", background="#ffedac", foreground="#26221a")
        self.code.tag_configure("stop", background="#952629", foreground="white")
        self.code.bind("<Button-1>", self.click_gutter)
        self.code.bind("<Double-Button-1>", self.keep_stop)
        self.show_source("")
        self.code_menu = tk.Menu(self.code, tearoff=False)
        self.code_menu.add_command(
            label=say("Evaluate"),
            accelerator="Ctrl+F7",
            command=lambda: self.inspect(expanded=True),
        )
        self.code_menu.add_command(
            label=say("Add watch"), accelerator="Ctrl+F5", command=lambda: self.inspect(True)
        )
        self.code_menu.add_separator()
        self.code_menu.add_command(
            label=say("Step"), accelerator="F7", command=lambda: self.action.set("step")
        )
        self.code_menu.add_command(
            label=say("Step over"), accelerator="F8", command=lambda: self.action.set("over")
        )
        self.code_menu.add_command(
            label=say("Run to cursor"), accelerator="F4", command=lambda: self.action.set("cursor")
        )
        self.code_menu.add_command(label=say("Breakpoint"), accelerator="F5", command=self.toggle)
        self.code_menu.add_command(label=say("Clear breakpoints"), command=self.clear)
        self.code.bind("<Button-3>", self.menu)
        watchbar = ttk.Frame(dialog)
        watchbar.grid(row=4, column=0, columnspan=2, sticky="ew", padx=8, pady=6)
        name = ttk.Entry(watchbar, textvariable=self.name, width=20)
        name.bind("<Return>", lambda _: self.inspect())
        self.arrange_watches = _wrap_toolbar(
            watchbar,
            [
                ttk.Label(watchbar, text=say("Variable")),
                name,
                ttk.Button(watchbar, text=say("Evaluate"), command=self.inspect),
                ttk.Button(watchbar, text=say("Add watch"), command=lambda: self.inspect(True)),
                ttk.Button(watchbar, text=say("Remove"), command=lambda: self.remove(False)),
                ttk.Button(watchbar, text=say("Clear list"), command=lambda: self.remove(True)),
            ],
        )
        self.table = ttk.Treeview(dialog, columns=("name", "value"), show="headings", height=4)
        for name_id in self.watches:
            self.table.insert("", "end", iid=name_id, values=(name_id, "—"))
        self.table.heading("name", text=say("Watches"), anchor="w")
        self.table.heading("value", text=say("Value"), anchor="w")
        self.table.column("name", width=175, stretch=False)
        self.table.grid(row=5, column=0, sticky="ew", padx=(8, 0))
        table_scroll = self.table_scroll = ttk.Scrollbar(dialog, command=self.table.yview)
        table_scroll.grid(row=5, column=1, sticky="ns")
        self.table.configure(yscrollcommand=table_scroll.set)
        self.watch_visibility()
        self.table.bind("<Delete>", lambda _: self.remove(False))
        self.table.bind("<Return>", lambda _: self.open_watch())
        self.table.bind("<Double-Button-1>", lambda _: self.open_watch())
        self.watch_menu = tk.Menu(self.table, tearoff=False)
        self.watch_menu.add_command(
            label=say("Remove"), accelerator="Del", command=lambda: self.remove(False)
        )
        self.watch_menu.add_command(label=say("Clear list"), command=lambda: self.remove(True))
        self.table.bind("<Button-3>", self.menu)
        ttk.Label(dialog, textvariable=self.feedback, anchor="w", width=1).grid(
            row=6, column=0, columnspan=2, sticky="ew", padx=8, pady=6
        )
        for key, cmd in (
            ("F9", "run"),
            ("F8", "over"),
            ("F7", "step"),
            ("F4", "cursor"),
            ("Control-F2", "stop"),
            ("Escape", "stop"),
        ):
            dialog.bind(f"<{key}>", partial(self.resume, cmd))
        dialog.bind("<F1>", lambda _: self.manager.guide("follow-an-execution"))
        dialog.bind("<F5>", lambda _: self.toggle())
        dialog.bind("<Control-F5>", lambda e: self.inspect(True, at_cursor=e.widget is self.code))
        dialog.bind(
            "<Control-F7>", lambda e: self.inspect(at_cursor=e.widget is self.code, expanded=True)
        )
        # Dispatch the keys of the active debugger panel instead of the editor's
        # save, run and tab commands. The source and undo stack stay untouched.
        for child in descendants(dialog):
            child.bindtags(
                tuple(str(dialog) if tag == str(window) else tag for tag in child.bindtags())
            )
        # Register on the temporary panel so closing a draft preview releases
        # the debugger and the session instead of retaining them in the editor.
        self.previous_close = window.protocol("WM_DELETE_WINDOW")
        stop = dialog.register(lambda: self.action.set("stop"))
        window.tk.call("wm", "protocol", window, "WM_DELETE_WINDOW", stop)

    def menu(self, event: tk.Event) -> str:
        if event.widget is self.table:
            menu = self.watch_menu
            row = self.table.identify_row(event.y)
            if row and row not in self.table.selection():
                self.table.selection_set(row)
            menu.entryconfigure(0, state="normal" if self.table.selection() else "disabled")
            menu.entryconfigure(1, state="normal" if self.table.get_children() else "disabled")
        else:
            menu = self.code_menu
            index = self.code.index(f"@{event.x},{event.y}")
            self.code.mark_set("insert", index)
            if "sel" not in self.code.tag_names(index):
                self.code.tag_remove("sel", "1.0", "end")
                if int(index.split(".")[1]) >= 7:
                    self.code.tag_add("sel", index + " wordstart", index + " wordend")
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
            event.widget.winfo_toplevel().grab_set()
        return "break"

    def resume(self, cmd: str, _event: tk.Event) -> None:
        self.action.set(cmd)

    @property
    def lines(self) -> set[int]:
        return self.stops.setdefault(self.unit, set())

    def show_source(self, unit: str) -> None:
        self.unit = unit
        source = self.session.source_for(unit).split("\n")
        self.code.configure(state="normal")
        self.code.delete("1.0", "end")
        self.code.insert(
            "1.0", "\n".join(f"{n:>5}  {line.rstrip(chr(13))}" for n, line in enumerate(source, 1))
        )
        self.code.configure(state="disabled")
        for line in self.lines:
            if line <= len(source):
                self.code.tag_add("stop", f"{line}.0", f"{line}.5")

    def keep_stop(self, event: tk.Event) -> str | None:
        pos = self.code.index(f"@{event.x},{event.y}")
        return "break" if int(pos.split(".")[1]) < 6 else None

    def click_gutter(self, event: tk.Event) -> str | None:
        pos = self.code.index(f"@{event.x},{event.y}")
        if int(pos.split(".")[1]) < 6:
            self.code.mark_set("insert", pos)
            self.toggle()
            return "break"
        return None

    def current_line(self) -> int:
        return int(self.code.index("insert").split(".")[0])

    def toggle(self) -> None:
        line = self.current_line()
        if line in self.lines:
            self.lines.remove(line)
            self.code.tag_remove("stop", f"{line}.0", f"{line}.5")
        else:
            self.lines.add(line)
            self.code.tag_add("stop", f"{line}.0", f"{line}.5")

    def clear(self) -> None:
        for stops in self.stops.values():
            stops.clear()
        self.code.tag_remove("stop", "1.0", "end")

    def read(self, name: str) -> str:
        value = self.session.inspect_variable(name, pascal=True)
        return "?" if value is None else value

    def open_watch(self) -> None:
        if selection := self.table.selection():
            self.show_value(selection[0])

    def show_value(self, name: str) -> None:
        """Show long and multiline scalar values without invoking any script code."""
        parent = self.dialog
        assert parent is not None
        value = self.session.inspect_variable(name, expanded=True, pascal=True)
        window = tk.Toplevel(parent)
        window.transient(parent)
        window.title(self.manager.say("Evaluate") + " — " + name)
        text = ScrolledText(window, width=65, height=12, wrap="word")
        text.pack(fill="both", expand=True, padx=8, pady=8)
        text.insert("1.0", "?" if value is None else value)
        text.configure(state="disabled")

        def close() -> None:
            window.destroy()
            parent.grab_set()
            self.code.focus_set()

        ttk.Button(window, text=self.manager.say("Close"), command=close).pack(pady=(0, 8))
        window.protocol("WM_DELETE_WINDOW", close)
        window.bind("<Escape>", lambda _: close())
        window.grab_set()
        text.focus_set()

    def inspect(
        self, add: bool = False, *, at_cursor: bool = False, expanded: bool = False
    ) -> None:
        name = watch_name(self.code, "" if at_cursor else self.name.get())
        self.code.tag_remove("sel", "1.0", "end")
        if not name:
            self.feedback.set(self.manager.say("Use non-sensitive variable names only."))
            return
        self.name.set(name)
        value = self.read(name)
        self.feedback.set(f"{name} = {value}")
        if expanded:
            self.show_value(name)
        if add and not self.table.exists(name):
            if len(self.table.get_children()) >= 24:
                self.feedback.set(self.manager.say("Use up to 24 watches."))
                return
            self.table.insert("", "end", iid=name, values=(name, value))
            self.watches.append(name)
            self.watch_visibility()
            self.table.selection_set(name)
            self.table.see(name)

    def watch_visibility(self) -> None:
        for control in (self.table, self.table_scroll):
            if self.watches:
                control.grid()
            else:
                control.grid_remove()

    def remove(self, all_rows: bool) -> None:
        self.table.delete(*(self.table.get_children() if all_rows else self.table.selection()))
        self.watches[:] = self.table.get_children()
        self.watch_visibility()
        self.feedback.set("")

    def trace(self, unit: str, line: int, token: str) -> None:
        hit = (unit, line) == self.cursor or line in self.stops.get(unit, ())
        over = self.depth is not None and self.session.call_depth <= self.depth
        if not (self.step or over or hit):
            return
        if (unit, line) == self.cursor:
            self.cursor = ("", 0)
        if self.dialog is None:
            self.build()
        dialog = self.dialog
        assert dialog is not None
        self.location.set(f"#{self.number}  ·  {unit or self.path.name}:{line}  ·  {token[:90]}")
        self.code.tag_remove("current", "1.0", "end")
        if self.unit != unit:
            self.show_source(unit)
        self.code.tag_add("current", f"{line}.5", f"{line}.end")
        self.code.mark_set("insert", f"{line}.7")
        self.code.see("insert")
        for name in self.table.get_children():
            self.table.set(name, "value", self.read(name))
        self.feedback.set(
            self.manager.say(
                "Unsaved preview" if self.manager.draft else "Preview uses the saved script."
            )
        )
        dialog.deiconify()
        dialog.update_idletasks()
        self.arrange()
        self.arrange_watches()
        dialog.grab_set()
        self.code.focus_set()
        dialog.wait_variable(self.action)
        cmd = self.action.get()
        dialog.withdraw()
        self.manager.take_grab()
        if cmd == "stop":
            raise ScriptCancelled()
        self.step = cmd == "step"
        self.depth = self.session.call_depth if cmd == "over" else None
        if cmd == "cursor":
            self.cursor = self.unit, self.current_line()

    def close(self) -> None:
        if self.dialog is not None:
            if self.editor is None:
                self.dialog.destroy()
            else:
                tabs = self.editor.tabs
                for page in (self.editor.page, self.editor.scripts):
                    tabs.tab(page, state="normal")
                tabs.select(self.editor.page)
                self.panel.destroy()
                self.dialog.configure(menu=self.editor.menu)
                self.dialog.tk.call(
                    "wm", "protocol", self.dialog, "WM_DELETE_WINDOW", self.previous_close
                )
            self.manager.take_grab()
        self.session.trace = None
