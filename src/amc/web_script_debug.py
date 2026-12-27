"""Private, read-only inspection at script statement boundaries."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Mapping

from . import web_html as html
from .script_runtime import ScriptSession
from .scripts import sensitive_parameter
from .web_edit import text_input


@dataclass
class DebugSettings:
    lines: tuple[int, ...] = ()
    watches: tuple[str, ...] = ()
    cursor: int = 0

    @classmethod
    def read(cls, form: Mapping[str, str]) -> DebugSettings:
        def parts(key: str) -> tuple[str, ...]:
            values = tuple(dict.fromkeys(form.get(key, "").casefold().replace(",", " ").split()))
            if len(values) > 24:
                raise ValueError("Use up to 24 breakpoints or watches.")
            return values

        lines = parts("breakpoints")
        cursor = form.get("cursor", "").strip()
        names = parts("watches")
        if any(
            not re.fullmatch("[1-9][0-9]{0,5}", n) for n in (*lines, *([cursor] if cursor else []))
        ):
            raise ValueError("Enter positive line numbers.")
        if any(
            not re.fullmatch("[a-z_][a-z0-9_]{0,63}", n) or sensitive_parameter(n) for n in names
        ):
            raise ValueError("Use non-sensitive variable names only.")
        return cls(tuple(map(int, lines)), names, int(cursor or 0))

    def fields(self, session: ScriptSession | None = None) -> str:
        items = ""
        for name in self.watches:
            value = session.inspect_variable(name) if session else None
            items += (
                f"<li><code>{html.escape(name)} = {html.escape(value if value is not None else '—')}</code> "
                f"<button type='button' data-remove-watch='{name}'>Remove</button></li>"
            )
        return (
            "<fieldset class='debug-settings'><legend>Debugger</legend>"
            + text_input("breakpoints", "Breakpoints", ", ".join(map(str, self.lines)))
            + "<button type='button' data-clear='breakpoints'>Clear breakpoints</button>"
            + text_input("cursor", "Run to line", self.cursor or "", inputmode="numeric")
            + text_input("watches", "Watches", ", ".join(self.watches))
            + "<button type='button' data-clear='watches'>Clear list</button>"
            + f"<ul>{items}</ul>"
            + "<label>Variable <input class='watch-name'></label>"
            + "<button type='button' class='watch-add'>Add watch</button></fieldset>"
        )


SCRIPT_CONTROLS = r"""
for (const button of document.querySelectorAll("[data-script-check]")) {
  button.onclick = () => {
    for (const box of button.form.querySelectorAll("input[type=checkbox]:enabled"))
      box.checked = button.dataset.scriptCheck === "1";
  };
}
for (const panel of document.querySelectorAll(".debug-settings")) {
  const watches = panel.querySelector("[name=watches]");
  const input = panel.querySelector(".watch-name");
  function list() { return watches.value.toLowerCase().split(/[,\s]+/).filter(Boolean); }
  panel.querySelector(".watch-add").onclick = () => {
    watches.value = [...new Set([...list(), input.value.trim().toLowerCase()])].filter(Boolean).join(", ");
    input.value = "";
  };
  for (const button of panel.querySelectorAll("[data-clear]")) button.onclick = () => {
    panel.querySelector("[name="+button.dataset.clear+"]").value = "";
    if (button.dataset.clear === "watches") panel.querySelector("ul").replaceChildren();
  };
  for (const button of panel.querySelectorAll("[data-remove-watch]")) button.onclick = () => {
    watches.value = list().filter(name => name !== button.dataset.removeWatch).join(", ");
    button.closest("li").remove();
  };
}
for (const editor of document.querySelectorAll("textarea.script-source")) {
  const form = editor.form;
  const line = () => editor.value.slice(0,editor.selectionStart).split("\n").length;
  const run = form.querySelector(".cursor-run");
  editor.addEventListener("input", () => { run.disabled = editor.value !== editor.defaultValue; });
  run.onclick = () => {
    const target = new URL("/manage/scripts", location.href);
    target.searchParams.set("script",form.elements.script.value);
    target.searchParams.set("cursor",line());
    location.assign(target);
  };
  form.querySelector(".script-copy").onclick = async () => {
    try { await navigator.clipboard.writeText(editor.value); }
    catch { editor.focus(); editor.select(); form.querySelector(".clipboard-help").hidden = false; }
  };
  form.querySelector(".script-paste").onclick = async () => {
    try {
      const text = await navigator.clipboard.readText();
      if (!text) return;
      editor.focus();
      editor.select();
      editor.setRangeText(text,0,editor.value.length,"end");
      editor.dispatchEvent(new Event("input",{bubbles:true}));
    } catch { editor.focus(); editor.select(); form.querySelector(".clipboard-help").hidden = false; }
  };
}
"""
