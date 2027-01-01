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
function setupScriptProperties(form) {
  function action(box,caption,run) {
    const button=desktopButton(say(caption),run);
    box.append(button);
    return button;
  }
  function values(row) {
    const source=row.querySelector("textarea");
    if (!source) return;
    const field=row.querySelector("[name$='_default']");
    const panel=document.createElement("div");
    panel.className="script-choices";
    const choices=document.createElement("select");
    choices.setAttribute("aria-label",say("Default value"));
    panel.append(choices);
    source.closest("label").after(panel);
    const lines=()=>source.value.split("\n").filter(line=>line.trim());
    const code=line=>line.split("=",1)[0].trim();
    function sync() {
      choices.replaceChildren(...lines().map(line=>new Option(line,code(line))));
      choices.value=field.value;
      const i=choices.selectedIndex;
      up.disabled=i<=0;
      down.disabled=i<0 || i>=choices.length-1;
      remove.disabled=i<0;
    }
    function write(items) {
      source.value=items.join("\n");
      source.dispatchEvent(new Event("input",{bubbles:true}));
    }
    function move(step) {
      const items=lines(), i=choices.selectedIndex;
      const [line]=items.splice(i,1);
      items.splice(i+step,0,line);
      write(items);
    }
    choices.onchange=()=>{field.value=choices.value;sync();};
    action(panel,"Add value",()=>{
      const items=lines(), used=new Set(items.map(code));
      let n=0;
      while (used.has(String(n))) n++;
      items.push(n+"=");
      field.value=String(n);
      write(items);
      source.focus();
      source.setSelectionRange(source.value.length,source.value.length);
    });
    const remove=action(panel,"Remove value",()=>{
      const items=lines(), i=choices.selectedIndex;
      items.splice(i,1);
      field.value=items.length ? code(items[Math.min(i,items.length-1)]) : "0";
      write(items);
    });
    const up=action(panel,"Move up",()=>move(-1));
    const down=action(panel,"Move down",()=>move(1));
    source.addEventListener("input",sync);
    field.addEventListener("input",sync);
    sync();
  }
  for (const kind of ["option","parameter"]) {
    const selector="fieldset[data-property='"+kind+"']";
    const rows=()=>[...form.querySelectorAll(selector)];
    const heading=rows()[0].previousElementSibling;
    const name=row=>row.querySelector("[name$='_name']");
    const order=row=>row.querySelector("[name$='_order']");
    function refresh() {
      const visible=rows().filter(row=>!row.hidden);
      for (const [i,row] of visible.entries()) {
        row.querySelector("[data-up]").disabled=i===0;
        row.querySelector("[data-down]").disabled=i===visible.length-1;
        order(row).value=i+1;
      }
      add.disabled=!rows().some(row=>row.hidden && !name(row).defaultValue);
    }
    const add=action(heading,kind==="option"?"New option":"New parameter",()=>{
      const row=rows().find(item=>item.hidden && !name(item).defaultValue);
      row.hidden=false;
      rows().at(-1).after(row);
      refresh();
      name(row).focus();
    });
    for (const row of rows()) {
      // Keep input names tied to their original indices for hidden parameter defaults.
      row.hidden=!name(row).value;
      const bar=document.createElement("div");
      bar.className="script-row-buttons";
      row.append(bar);
      function move(step) {
        const visible=rows().filter(item=>!item.hidden);
        const other=visible[visible.indexOf(row)+step];
        if (step<0) other.before(row); else other.after(row);
        refresh();
        name(row).focus();
      }
      action(bar,"Move up",()=>move(-1)).dataset.up="";
      action(bar,"Move down",()=>move(1)).dataset.down="";
      action(bar,"Remove",()=>{
        const input=name(row);
        const previous=input.value;
        input.value="";
        if (input.defaultValue) {
          const undo=action(heading,"Restore",()=>{
            input.value=previous;
            row.hidden=false;
            undo.remove();
            refresh();
            input.focus();
          });
          undo.textContent+=" "+(previous||input.defaultValue);
          undo.focus();
        } else {
          for (const field of row.querySelectorAll("textarea,[name$='_description'],[name$='_default']")) {
            field.value=field.defaultValue;
            field.dispatchEvent(new Event("input",{bubbles:true}));
          }
        }
        row.hidden=true;
        refresh();
      });
      values(row);
    }
    refresh();
  }
}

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
