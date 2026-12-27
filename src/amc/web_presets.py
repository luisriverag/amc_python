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
  const database = form.querySelector("[data-sqlite]");
  const inspectButton = database.querySelector("[data-inspect]");
  const message = database.querySelector("output");
  const namesList = database.querySelector("datalist");
  const tableName = input("sqlite_table");
  let tables = new Map();
  inspectButton.hidden = false;
  inspectButton.onclick = async () => {
    const file = upload.files[0];
    if (!file) {upload.focus();return;}
    const body = new FormData();
    body.append("csrf", input("csrf").value);
    body.append("inspect_tables", "1");
    body.append("catalog", file);
    inspectButton.disabled = true;
    try {
      const response = await fetch(form.action,{method:"POST",body});
      if (!response.ok) throw Error();
      const result = await response.json();
      if (upload.files[0] !== file) return;
      tables = new Map(Object.entries(result.tables));
      namesList.replaceChildren();
      for (const name of tables.keys()) namesList.append(new Option(name,name));
      if (!tables.has(tableName.value))
        tableName.value = [...tables.keys()].find(name => name.toLowerCase() === "movies")
                        || (tables.size === 1 ? tables.keys().next().value : "");
      showColumns();
      if (!tableName.value) tableName.focus();
    } catch { message.textContent=database.dataset.error; }
    finally { inspectButton.disabled=false; }
  };
  function showColumns() {
    headings=tables.get(tableName.value) || [];
    message.textContent = headings.length ? headings.join(", ") : [...tables.keys()].join(", ");
    recallMap();
  }
  tableName.addEventListener("input",showColumns);
  upload.addEventListener("change", () => {
    tables.clear();
    namesList.replaceChildren();
    message.textContent="";
    tableName.value="";
    database.open=/\.(db3?|sqlite3?)$/i.test(upload.files[0]?.name || "");
  });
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
    recallMap();
  }
  function recallMap() {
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
const previewBar=document.getElementById("preview-bar");
if (previewBar) window.addEventListener("load", () => {
  const part = name => document.getElementById("preview-"+name);
  const download = new URL(location.href);
  download.searchParams.set("format","rtf");
  part("rtf").href = download.href;
  const pages = [];
  function newSheet() {
    const sheet=document.createElement("section");
    sheet.className="sheet";
    document.body.append(sheet);
    pages.push(sheet);
    return sheet;
  }
  document.body.classList.add("preview");
  const first=newSheet();
  const content=document.querySelector(".report-table,main");
  first.append(document.querySelector("h1"), document.querySelector("body > p"), content);
  const table=content.querySelector("table");
  const header=table?.tHead;
  const rows=Array.from(content.querySelectorAll("tbody, article"));
  const css=getComputedStyle(first);
  const height=parseFloat(css.minHeight)-2*parseFloat(css.paddingTop);
  const width=first.offsetWidth;
  const headHeight=header?.getBoundingClientRect().height || 0;
  let used=content.offsetTop-first.offsetTop-parseFloat(css.paddingTop)+headHeight;
  const sizes=rows.map(row=>row.getBoundingClientRect().height);
  let holder=table || content;
  // Measure once, then move whole movies. The heading and images stay with their movie.
  let onPage=0;
  rows.forEach((row,index)=>{
    if (onPage && used+sizes[index]>height) {
      const sheet=newSheet();
      holder=content.cloneNode(false);
      sheet.append(holder);
      if (table) {
        const child=table.cloneNode(false);
        child.append(header.cloneNode(true));
        holder.append(child);
        holder=child;
      }
      onPage=0;
      used=headHeight;
    }
    if (pages.length>1) holder.append(row);
    used+=sizes[index];
    onPage++;
  });
  const page=part("page");
  page.max=String(pages.length);
  part("count").textContent="/ "+pages.length;
  part("paging").hidden=false;
  let current=0, scale=1, fitting=true;
  function show(index) {
    current=Math.min(pages.length-1,Math.max(0,index));
    if (document.activeElement!==page) page.value=String(current+1);
    part("prev").disabled=current===0;
    part("next").disabled=current===pages.length-1;
  }
  function jump(index) {
    show(index);
    page.value=String(current+1);
    window.scrollTo(0,scrollY+pages[current].getBoundingClientRect().top-previewBar.offsetHeight-8);
  }
  function zoom(value) {
    fitting=value===null;
    scale=fitting ? Math.min(1,(document.documentElement.clientWidth-16)/width)
                  : Math.min(2,Math.max(.25,value));
    for (const sheet of pages) sheet.style.zoom=String(scale);
    // Leave enough scroll room for the last sheet to reach the toolbar at low zoom.
    const extra = innerHeight - previewBar.offsetHeight - pages.at(-1).getBoundingClientRect().height;
    document.body.style.setProperty("--preview-tail", Math.max(0,extra)+"px");
    part("scale").textContent=Math.round(scale*100)+"%";
    jump(current);
  }
  document.addEventListener("keydown",event => {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey ||
        event.target.closest("input,textarea,select") || event.defaultPrevented) return;
    const target = {Home:0,End:pages.length-1,PageUp:current-1,PageDown:current+1}[event.key];
    if (typeof target === "number") {
      event.preventDefault();
      jump(target);
    }
  });
  part("prev").onclick=()=>jump(current-1);
  part("next").onclick=()=>jump(current+1);
  page.onchange=()=>jump(Math.round(Number(page.value)||1)-1);
  part("smaller").onclick=()=>zoom(scale-.1);
  part("larger").onclick=()=>zoom(scale+.1);
  part("fit").onclick=()=>zoom(null);
  window.addEventListener("resize",()=>zoom(fitting ? null : scale));
  window.addEventListener("scroll",()=>{
    let low=0, high=pages.length;
    const edge=previewBar.offsetHeight+16;
    while (low+1<high) {
      const mid=(low+high)>>1;
      if (pages[mid].getBoundingClientRect().top<=edge) low=mid;
      else high=mid;
    }
    show(low);
  },{passive:true});
  zoom(null);
});
"""
