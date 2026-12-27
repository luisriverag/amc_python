"""Browser-local CSV maps, export settings and portable print layouts."""

from . import web_html as html
from .web_remember import REMEMBERED, SORT_SETTINGS


def presets(kind: str) -> str:
    allowed = {
        "columns": ("csv_columns",),
        "export": (
            *REMEMBERED["export"],
            "individual",
            "individual_filename",
            "html_source",
            "individual_source",
        ),
        "report": (
            *SORT_SETTINGS,
            "template",
            "lang",
            "layout",
            "heading",
            "covers",
            "omit_year",
            "omit_director",
            "omit_category",
            "omit_borrower",
            "landscape",
            "paper",
            "margin",
        ),
    }
    names = html.escape(" ".join(allowed[kind]))
    return (
        f"<fieldset hidden data-presets='{kind}' data-settings='{names}'><legend>Saved settings</legend>"
        "<label>Name <input maxlength='80' data-name></label>"
        "<button type='button' data-save>Save preset</button>"
        "<label>Saved settings <select data-choices></select></label>"
        "<button type='button' data-load>Load preset</button>"
        "<button type='button' data-delete>Delete</button>"
        "<button type='button' data-download>Download settings</button>"
        "<label>Open settings <input type='file' accept='.json' data-open></label>"
        "<output role='status'></output></fieldset>"
    )


SCRIPT = r"""
for (const panel of document.querySelectorAll("[data-presets]")) {
  const form = panel.closest("form");
  const kind = panel.dataset.presets;
  const key = "amc-presets-v1-" + kind;
  const names = panel.dataset.settings.split(" ");
  const choices = panel.querySelector("[data-choices]");
  const title = panel.querySelector("[data-name]");
  const status = panel.querySelector("output");
  const read = () => {
    try { return new Map(JSON.parse(localStorage.getItem(key) || "[]")); }
    catch { return new Map(); }
  };
  function refresh(selected) {
    choices.replaceChildren();
    for (const name of read().keys()) choices.add(new Option(name,name));
    if (selected) choices.value = selected;
    panel.querySelector("[data-load]").disabled =
      panel.querySelector("[data-delete]").disabled = !choices.value;
  }
  function save(list, name) {
    try {
      localStorage.setItem(key,JSON.stringify([...list]));
      refresh(name);
      status.textContent = say("Settings saved");
    } catch { status.textContent = say("Cannot save settings"); }
  }
  const input = name => form.elements.namedItem(name);
  let headings = [];
  function record() {
    const values = {};
    for (const name of names) {
      const field = input(name);
      if (field) values[name] = field.type === "checkbox" ? field.checked : field.value;
    }
    return {kind, headings, values};
  }
  function load(item) {
    if (item?.kind !== kind || !item.values || typeof item.values !== "object")
      throw Error();
    for (const name of names) {
      const field = input(name), value = item.values[name];
      if (!field) continue;
      if (field.type === "checkbox" && typeof value === "boolean") field.checked = value;
      else if (typeof value === "string" && value.length < 65536) field.value = value;
    }
    status.textContent = say("Settings loaded");
    drawMap();
  }
  panel.hidden = false;
  refresh();
  panel.querySelector("[data-save]").onclick = () => {
    const name=title.value.trim();
    if (!name) { title.focus(); return; }
    save(read().set(name, record()), name);
  };
  panel.querySelector("[data-load]").onclick = () => {
    title.value = choices.value;
    load(read().get(choices.value));
  };
  panel.querySelector("[data-delete]").onclick = () => {
    const list=read();
    list.delete(choices.value);
    save(list);
  };
  panel.querySelector("[data-download]").onclick = () => {
    const link=document.createElement("a");
    link.download=(title.value.trim() || kind) + ".json";
    link.href=URL.createObjectURL(new Blob([JSON.stringify(record())],{type:"application/json"}));
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href),1000);
  };
  panel.querySelector("[data-open]").onchange = async event => {
    const file=event.target.files[0];
    if (!file) return;
    try {
      if (file.size > 256000) throw Error();
      load(JSON.parse(await file.text()));
    } catch { status.textContent=say("Invalid preset"); }
    event.target.value="";
  };
  function drawMap() {
    if (kind !== "columns") return;
    const container=form.querySelector("[data-map]");
    container.replaceChildren();
    const columns=input("csv_columns");
    const saved=new Map(columns.value.split(/\r?\n/).map(line => {
      const equal=line.lastIndexOf("=");
      return [line.slice(0,equal).trim(), line.slice(equal+1).trim()];
    }));
    const list=form.querySelector("#import-targets");
    const known=Array.from(list.options,option=>option.value);
    const clean = s => s.toLowerCase().replace(/[_ ]/g,"");
    const update=() => {
      columns.value=Array.from(container.querySelectorAll("input"),
        (control,i)=>headings[i]+"="+control.value).join("\n");
    };
    for (const name of headings) {
      const label=document.createElement("label"), control=document.createElement("input");
      label.textContent=name+" ";
      control.setAttribute("list",list.id);
      control.placeholder=say("Do not import this field");
      control.value=saved.get(name) ?? known.find(field=>clean(field)===clean(name)) ?? "";
      control.oninput=update;
      label.append(control);
      container.append(label);
    }
  }
  if (kind !== "columns") continue;
  const upload=input("catalog");
  async function inspect() {
    const file=upload.files[0];
    headings=[];
    drawMap();
    if (!file || !/\.(csv|tsv|txt)$/i.test(file.name)) return;
    const sample=await file.slice(0,65536).text();
    if (file!==upload.files[0]) return;
    const line=sample.split(/\r?\n/,1)[0];
    const delimiter=input("delimiter").value.toLowerCase();
    const separator=({comma:",",semicolon:";",tab:"\t"})[delimiter] ||
      (delimiter.length===1 ? delimiter : [",",";","\t","|"].sort((a,b)=>line.split(b).length-line.split(a).length)[0]);
    const quote=input("csv_quote").value;
    let value="", quoted=false;
    const headers=[];
    for (let i=0; i<line.length; i++) {
      if (line[i]===quote) {
        if (quoted && line[i+1]===quote) { value+=quote; i++; }
        else quoted=!quoted;
      } else if (line[i]===separator && !quoted) { headers.push(value.trim()); value=""; }
      else value+=line[i];
    }
    headers.push(value.trim());
    if (quoted || headers.length>200) return;
    headings=input("csv_no_headings").checked ? headers.map((_,i)=>String(i+1)) : headers;
    for (const [name,item] of read()) {
      if (JSON.stringify(item.headings)===JSON.stringify(headings)) {
        choices.value=title.value=name;
        load(item);
        return;
      }
    }
    drawMap();
  }
  for(const name of ["catalog","delimiter","csv_quote","csv_no_headings"])
    input(name).addEventListener("change",inspect);
  input("csv_columns").addEventListener("change",drawMap);
}
"""
