"""Browser-local CSV maps, export settings and portable print layouts."""

from . import web_html as html
from .report_design import SLOTS, STYLE_SETTINGS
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
            *SLOTS,
            *STYLE_SETTINGS,
            "point_size",
            "report_group",
            "group_pages",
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
        "<button type='button' data-rename>Rename</button>"
        "<button type='button' data-delete>Delete</button>"
        "<button type='button' data-download>Download settings</button>"
        "<label>Open settings <input type='file' accept='.json' data-open></label>"
        "<output role='status'></output></fieldset>"
    )


REPORT_CSS = """
.report-workbench {display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.1fr);align-items:start;gap:1.25rem}
.report-controls {display:grid;grid-template-columns:minmax(0,1fr);gap:1rem;min-width:0}
.report-controls fieldset,.report-controls .report-sort {background:var(--paper);border:1px solid var(--line);border-radius:.65rem;padding:1rem;margin:0}
.report-controls legend,.report-controls summary {font-weight:650;color:var(--accent)}
.report-controls summary {cursor:pointer}
.report-workbench .report-controls fieldset label {margin:.3rem .6rem .3rem 0}
.report-workbench .report-layout {display:flex;flex-wrap:wrap;gap:.45rem}
.sort-order .sort-row {display:flex;align-items:center;gap:.45rem;flex-wrap:wrap;margin:.35rem 0}
.sort-order .sort-row button {padding:.3rem .6rem}
.report-controls .report-sort fieldset {border:0;padding:.6rem 0 0}
.report-controls [data-report-fields] {padding-block:.6rem}
.report-controls [data-print-slot]:not([hidden]) {padding:.6rem 0;border-top:1px solid var(--line)}
.report-controls [data-print-slot]>div:not([hidden]) {display:flex;flex-wrap:wrap;align-items:center;gap:.25rem}
.report-controls [data-print-slot] button {min-width:2.2rem;padding:.3rem .55rem}
.report-workbench .report-controls [data-print-format] label {display:grid;flex:1 1 5rem;font-size:.86em;gap:.25rem;min-width:0}
.report-controls [data-print-format] :is(input,select) {width:100%;min-width:0;padding:.42rem}
[data-legacy-report] {padding:.6rem 0}
[data-legacy-report] :is(label,output) {display:block;overflow-wrap:anywhere}
[data-legacy-report] textarea {width:100%;font:inherit}
[data-legacy-report] output {padding:.45rem 0}
.report-preview {position:sticky;top:.75rem;min-width:0;display:grid;grid-template-columns:minmax(0,1fr);gap:.75rem}
.report-preview section {min-width:0;padding:.8rem;background:var(--bg);border-radius:.65rem;border:1px solid var(--line)}
.report-preview h2,.report-preview p {margin:0 0 .45rem}
.report-preview h2 {font-size:1.1rem}
.report-preview [data-paper] {contain:inline-size;min-width:0;background:white;color:#162739;max-height:62vh;overflow:auto;box-shadow:0 2px 6px #17354826}
.report-preview [aria-busy=true] [data-paper] {opacity:.65}
.report-preview .report-actions {display:flex;flex-wrap:wrap;gap:.55rem}
@media(max-width:850px) {
 .report-workbench {grid-template-columns:minmax(0,1fr)}
 .report-preview {position:static;grid-row:1}
 .report-preview [data-paper] {max-height:35vh}
 .report-controls {grid-row:2}
}
"""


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
    panel.querySelector("[data-load]").disabled = panel.querySelector("[data-rename]").disabled =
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
    const order=form.querySelector(".sort-order");
    if (order) {
      order.querySelector(".clear-sort").click();
      for (const name of names) if (/^sort[0-9]+$/.test(name) && item.values[name])
        order.expandTo?.(Number(name.slice(4)));
    }
    for (const name of names) {
      const field = input(name), value = item.values[name];
      if (!field) continue;
      if (field.type === "checkbox" && typeof value === "boolean") field.checked = value;
      else if (typeof value === "string" && value.length < 65536) field.value = value;
    }
    if (kind === "report") form.dispatchEvent(new Event("change"));
    status.textContent = say("Settings loaded");
    drawMap();
  }
  panel.hidden = false;
  refresh();
  panel.querySelector("[data-save]").onclick = () => {
    const name=title.value.trim();
    if (!name) { title.focus(); return; }
    const list=read();
    if (list.has(name) && !confirm(say("Replace saved settings?")+" "+name)) return;
    save(list.set(name, record()), name);
  };
  panel.querySelector("[data-rename]").onclick = () => {
    const list=read(), old=choices.value, name=title.value.trim();
    if (!name || name===old) { title.select(); title.focus(); return; }
    if (!list.has(old)) { refresh(); return; }
    if (list.has(name) && !confirm(say("Replace saved settings?")+" "+name)) return;
    list.set(name,list.get(old));
    list.delete(old);
    save(list,name);
  };
  panel.querySelector("[data-load]").onclick = () => {
    title.value = choices.value;
    load(read().get(choices.value));
  };
  panel.querySelector("[data-delete]").onclick = () => {
    const list=read();
    if (!confirm(say("Delete saved settings?")+" "+choices.value)) return;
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
  const source = input("sqlite_source");
  const picked = input("sqlite_columns");
  const columns = database.querySelector("[data-sqlite-pick]");
  const fields = database.querySelector("#sqlite-fields");
  let tables = new Map();
  inspectButton.hidden = false;
  inspectButton.onclick = async () => {
    const file = upload.files[0];
    const named = source?.value || "";
    if (!file && !named) {upload.focus();return;}
    const body = new FormData();
    body.append("csrf", input("csrf").value);
    body.append("inspect_tables", "1");
    if (named) body.append("sqlite_source", named);
    else body.append("catalog", file);
    inspectButton.disabled = true;
    try {
      const response = await fetch(form.action,{method:"POST",body});
      if (!response.ok) throw Error();
      const result = await response.json();
      if (upload.files[0] !== file || (source?.value || "") !== named) return;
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
    const names = tables.get(tableName.value) || [];
    headings=names;
    fields.replaceChildren();
    columns.replaceChildren();
    picked.value="";
    picked.closest("label").hidden=!!names.length;
    for (const control of database.querySelectorAll("input[list=sqlite-fields],input[name^=sqlite_value_]"))
      control.value="";
    message.textContent = names.length ? names.join(", ") : [...tables.keys()].join(", ");
    for (const name of names) {
      fields.append(new Option(name,name));
      const label=document.createElement("label"), box=document.createElement("input");
      box.type="checkbox";
      box.checked=true;
      box.value=name;
      box.onchange=() => {
        headings=Array.from(columns.querySelectorAll(":checked"), field=>field.value);
        if (!headings.length) { box.checked=true; headings=[name]; }
        picked.value=headings.length===names.length ? "" : headings.join("\n");
        drawMap();
        const mapped=form.querySelector("[data-map] input");
        if (mapped && input("csv_columns").value) mapped.dispatchEvent(new Event("input"));
      };
      label.append(box, " ", name);
      columns.append(label);
    }
    recallMap();
  }
  tableName.addEventListener("input",showColumns);
  function resetDatabase() {
    tables.clear();
    namesList.replaceChildren();
    tableName.value="";
    showColumns();
    input("sqlite_limit").value="";
    database.open=!!source?.value || /\.(db3?|sqlite3?)$/i.test(upload.files[0]?.name || "");
  }
  if (source) source.addEventListener("change", () => {
    if (source.value) upload.value="";
    resetDatabase();
  });
  upload.addEventListener("change", () => {
    if (source) source.value="";
    resetDatabase();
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
const fieldsPanel = document.querySelector("[data-report-fields]");
if (fieldsPanel) {
  const form = fieldsPanel.closest("form");
  const slots = Array.from(fieldsPanel.querySelectorAll("[data-print-slot]"));
  const selects = slots.map(slot => slot.querySelector("select"));
  const reset = fieldsPanel.querySelector("[data-clear-fields]");
  reset.hidden = false;
  function refreshFields() {
    const chosen = new Set(selects.map(select => select.value).filter(Boolean));
    const last = selects.reduce((n,select,index)=>select.value ? index : n,-1);
    form.querySelector("[data-report-defaults]").hidden = chosen.size > 0;
    reset.disabled = !chosen.size;
    slots.forEach((slot,index) => {
      slot.hidden = index > last+1;
      const select = selects[index];
      const format = slot.querySelector("[data-print-format]");
      format.hidden = !select.value;
      for (const field of format.querySelectorAll("input,select")) field.disabled = !select.value;
      for (const option of select.options)
        option.disabled = chosen.has(option.value) && option.value !== select.value;
      for (const button of slot.querySelectorAll("[data-step]")) {
        const target = index + Number(button.dataset.step);
        button.hidden = false;
        button.disabled = target<0 || target>last || !select.value;
        button.onclick = () => {
          const other=selects[target];
          const oldControls = slot.querySelectorAll("select,input");
          const newControls = slots[target].querySelectorAll("select,input");
          oldControls.forEach((element,i) => {
            const value=element.value;
            element.value=newControls[i].value;
            newControls[i].value=value;
          });
          form.dispatchEvent(new Event("change"));
          other.focus();
        };
      }
    });
  }
  reset.onclick = () => {
    for (const control of fieldsPanel.querySelectorAll("select,input")) {
      if (control.tagName==="SELECT") control.selectedIndex=0;
      else control.value="";
    }
    form.dispatchEvent(new Event("change"));
    selects[0].focus();
  };
  const legacy=form.querySelector("[data-legacy-report]");
  if (legacy) {
    legacy.hidden=false;
    const file=legacy.querySelector("input"), tags=legacy.querySelector("textarea");
    const status=legacy.querySelector("output"), apply=legacy.querySelector("button");
    const choices=new Map([["formattedtitle","title"],["disks","media_count"],["size","file_size"]]);
    const labels=new Map();
    for (const option of selects[0].options) {
      const field=option.value;
      if (!field) continue;
      labels.set(field,option.textContent);
      const tag=field.startsWith("custom:")?field.slice(7):field.replaceAll("_","");
      if (!choices.has(tag.toLowerCase())) choices.set(tag.toLowerCase(),field);
    }
    let columns=[];
    function inspect() {
      const ignored=new Set(), found=new Set();
      for (const match of tags.value.matchAll(/\[(?:label:)?([^\[\]\r\n]{1,100})\]/gi)) {
        const tag=match[1].trim(), key=choices.get(tag.toLowerCase());
        if (key && (found.has(key) || found.size<selects.length)) found.add(key);
        else if(tag.toLowerCase()!=="number") ignored.add(tag);
      }
      columns=[...found];
      apply.disabled=!columns.length;
      status.textContent=(columns.length ? columns.map(k=>labels.get(k)).join(" · ") : say("No matching fields."))+
        (ignored.size?" — "+say("Skipped")+": "+[...ignored].join(", "):"");
    }
    // Scan only literal field references, never evaluate expressions or send file bytes.
    file.onchange=async()=>{
      const source=file.files[0];
      if (!source) return;
      tags.value="";
      apply.disabled=true;
      if (source.size>4194304) {status.textContent=say("File exceeds 4 MiB.");return;}
      try {
        const bytes=await source.arrayBuffer();
        if (source!==file.files[0]) return;
        const tokens=new Set();
        for (const [encoding,offset] of [["windows-1252",0],["utf-16le",0],["utf-16le",1]]) {
          if (bytes.byteLength<=offset) continue;
          const text=new TextDecoder(encoding).decode(new Uint8Array(bytes,offset));
          for (const match of text.matchAll(/\[(?:label:)?[a-z_][a-z0-9_]{0,99}\]/gi)) {
            tokens.add(match[0]);
            if (tokens.size>=256) break;
          }
        }
        tags.value=[...tokens].join(" ");
        inspect();
      } catch {status.textContent=say("No matching fields.");}
    };
    tags.oninput=inspect;
    apply.onclick=()=>{
      if (!columns.length || (selects.some(s=>s.value) && !confirm(say("Replace report columns?")))) return;
      fieldsPanel.open=true;
      reset.click();
      columns.forEach((key,i)=>selects[i].value=key);
      form.dispatchEvent(new Event("change"));
      selects[0].focus();
    };
  }
  form.addEventListener("change",refreshFields);
  // A return from print preview carries design choices in the fragment, never in storage.
  if (location.hash.startsWith("#design=")) {
    const saved=new URLSearchParams(location.hash.slice(8));
    const controls=form.querySelector("[data-presets]").dataset.settings.split(" ");
    for (const name of [...controls,"scope","numbers"]) {
      const field=form.elements.namedItem(name);
      if (!field || !saved.has(name)) continue;
      if (field.type==="checkbox") field.checked=saved.get(name)==="1";
      else field.value=saved.get(name);
    }
    fieldsPanel.open=selects.some(select=>select.value);
  }
  refreshFields();
  const live=form.querySelector("[data-live-report]");
  live.hidden=false;
  const paper=live.querySelector("[data-paper]");
  const shadow=paper.attachShadow({mode:"open"});
  let timer, controller, urls=[];
  function scalePaper() {
    const sheet=shadow.querySelector(".sheet");
    if (sheet && sheet.offsetWidth) sheet.style.zoom=String(Math.min(1,paper.clientWidth/sheet.offsetWidth));
  }
  new ResizeObserver(scalePaper).observe(paper);
  async function renderSample() {
    const params=new URLSearchParams(new FormData(form));
    params.set("sample","1");
    const request=new AbortController();
    controller=request;
    try {
      const response=await fetch("/print?"+params,{signal:request.signal,cache:"no-store"});
      if (!response.ok || response.redirected) throw Error();
      const raw=await response.text();
      if (request.signal.aborted) return;
      const doc=new DOMParser().parseFromString(raw,"text/html");
      const source=doc.querySelector("body > main,body > .report-table");
      if (!source) throw Error();
      const style=document.createElement("style");
      style.textContent=doc.querySelector("style").textContent
        .replaceAll(":root",".sample").replace(/\bbody\b/g,".sample")
        + ".sample{margin:0}.sheet{margin:0;box-shadow:none}.sheet>*{min-width:0}";
      const wrapper=document.createElement("div"),sheet=document.createElement("section");
      wrapper.className="sample "+doc.body.className;
      sheet.className="sheet";
      wrapper.append(sheet);
      // The report page contains a toolbar and script too. Move only the report content.
      for (const child of doc.body.querySelectorAll(":scope > :is(header,h1,p,main,.report-table,footer)"))
        sheet.append(child);
      for (const url of urls) URL.revokeObjectURL(url);
      urls=[];
      for (const image of sheet.querySelectorAll("img")) {
        const encoded=image.getAttribute("src");
        if (!encoded.startsWith("data:image/jpeg;base64,")) {image.remove(); continue;}
        const bytes=Uint8Array.from(atob(encoded.split(",")[1]),c=>c.charCodeAt(0));
        image.src=URL.createObjectURL(new Blob([bytes],{type:"image/jpeg"}));
        urls.push(image.src);
      }
      shadow.replaceChildren(style,wrapper);
      scalePaper();
      live.querySelector("[role=alert]").hidden=true;
    } catch (error) {
      if (request.signal.aborted) return;
      shadow.replaceChildren();
      live.querySelector("[role=alert]").hidden=false;
    } finally {
      if (!request.signal.aborted) live.setAttribute("aria-busy","false");
    }
  }
  function scheduleSample() {
    controller?.abort();
    clearTimeout(timer);
    live.setAttribute("aria-busy","true");
    timer=setTimeout(renderSample,300);
  }
  form.addEventListener("input",scheduleSample);
  form.addEventListener("change",scheduleSample);
  scheduleSample();
}
const previewBar=document.getElementById("preview-bar");
if (previewBar) window.addEventListener("load", () => {
  const part = name => document.getElementById("preview-"+name);
  const settings = new URL("/reports",location.origin);
  const design=new URLSearchParams(location.search);
  for (const [key,value] of design) {
    if (key.startsWith("query_")) settings.searchParams.set(key.slice(6),value);
    if (key==="numbers") settings.searchParams.set(key,value);
  }
  settings.hash="design="+design;
  previewBar.querySelector("a").href=settings.href;
  const download = new URL(location.href);
  download.searchParams.set("format","rtf");
  part("rtf").href = download.href;
  download.searchParams.set("format","html");
  download.searchParams.set("download","1");
  part("html").href=download.href;
  const topBand=document.querySelector("body > header.page-band");
  const bottomBand=document.querySelector("body > footer.page-band");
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
  if (topBand) first.append(topBand);
  first.append(document.querySelector("h1"), document.querySelector("body > p"), content);
  if (bottomBand) first.append(bottomBand);
  const table=content.querySelector("table");
  const header=table?.tHead;
  const rows=Array.from(content.querySelectorAll("tbody, article"));
  const css=getComputedStyle(first);
  const reservedFooter=bottomBand ? bottomBand.offsetHeight+12 : 0;
  const reservedHeader=topBand ? topBand.offsetHeight+parseFloat(getComputedStyle(topBand).marginBottom) : 0;
  const height=parseFloat(css.minHeight)-2*parseFloat(css.paddingTop)-reservedFooter;
  const width=first.offsetWidth;
  const headHeight=header?.getBoundingClientRect().height || 0;
  let used=content.offsetTop-first.offsetTop-parseFloat(css.paddingTop)+headHeight;
  const sizes=rows.map(row=>row.getBoundingClientRect().height);
  let holder=table || content;
  // Measure once, then move whole movies. The heading and images stay with their movie.
  let onPage=0;
  rows.forEach((row,index)=>{
    if (onPage && (row.classList.contains('group-page') || used+sizes[index]>height)) {
      const sheet=newSheet();
      holder=content.cloneNode(false);
      if (topBand) sheet.append(topBand.cloneNode(true));
      sheet.append(holder);
      if (bottomBand) sheet.append(bottomBand.cloneNode(true));
      if (table) {
        const child=table.cloneNode(false);
        child.append(header.cloneNode(true));
        holder.append(child);
        holder=child;
      }
      onPage=0;
      used=headHeight+reservedHeader;
    }
    if (pages.length>1) holder.append(row);
    used+=sizes[index];
    onPage++;
  });
  pages.forEach((sheet,index)=>{
    const number=sheet.querySelector("[data-page-number]");
    if (number) number.textContent=(index+1)+" / "+pages.length;
  });
  const page=part("page");
  page.max=String(pages.length);
  part("count").textContent="/ "+pages.length;
  part("paging").hidden=false;
  const sheets=document.createElement("div");
  sheets.className="preview-pages";
  document.body.append(sheets);
  for (const sheet of pages) sheets.append(sheet);
  const percent=part("percent");
  const controls=["fit","full","two"];
  let current=0, scale=1, mode="fit";
  const step=()=>mode==="two" ? 2 : 1;
  function show(index) {
    current=Math.min(pages.length-1,Math.max(0,index));
    if (document.activeElement!==page) page.value=String(current+1);
    part("first").disabled=part("prev").disabled=current===0;
    part("last").disabled=part("next").disabled=current===pages.length-1;
  }
  function jump(index) {
    show(index);
    page.value=String(current+1);
    window.scrollTo(0,scrollY+pages[current].getBoundingClientRect().top-previewBar.offsetHeight-8);
  }
  function zoom(value) {
    mode=typeof value==="string" ? value : "";
    const pairs=mode==="two";
    sheets.classList.toggle("pairs",pairs);
    for (const id of controls) part(id).setAttribute("aria-pressed",String(mode===id));
    const fitWidth=(document.documentElement.clientWidth-24)/(width*step());
    const fitHeight=(innerHeight-previewBar.offsetHeight-24)/parseFloat(css.minHeight);
    scale=mode ? Math.max(.05,Math.min(fitWidth, mode==="fit" ? 1 : fitHeight))
               : Math.min(4,Math.max(.25,value));
    for (const sheet of pages) sheet.style.zoom=String(scale);
    const extra=innerHeight-previewBar.offsetHeight-pages.at(-1).getBoundingClientRect().height;
    document.body.style.setProperty("--preview-tail", Math.max(0,extra)+"px");
    percent.value=String(Math.round(scale*100));
    part("scale").textContent=percent.value+"%";
    part("smaller").disabled=scale<=.25;
    part("larger").disabled=scale>=4;
    jump(current);
  }
  document.addEventListener("keydown",event => {
    if (event.altKey || event.metaKey || event.shiftKey ||
        event.target.closest("input,textarea,select") || event.defaultPrevented) return;
    if (event.ctrlKey && ["PageUp","PageDown"].includes(event.key)) {
      event.preventDefault();
      part(event.key==="PageUp" ? "larger" : "smaller").click();
      return;
    }
    const target = {Home:0,End:pages.length-1,PageUp:current-step(),PageDown:current+step()}[event.key];
    if (typeof target === "number") {
      event.preventDefault();
      jump(target);
    }
  });
  part("first").onclick=()=>jump(0);
  part("last").onclick=()=>jump(pages.length-1);
  part("prev").onclick=()=>jump(current-step());
  part("next").onclick=()=>jump(current+step());
  page.onchange=()=>jump(Math.round(Number(page.value)||1)-1);
  percent.onchange=()=>zoom(percent.value ? Number(percent.value)/100 : mode || scale);
  for (const input of [page,percent]) input.onkeydown=e=>{
    if (e.key==="Enter") input.blur();
  };
  part("smaller").onclick=()=>zoom(scale-.1);
  part("larger").onclick=()=>zoom(scale+.1);
  for (const id of controls) part(id).onclick=()=>zoom(id);
  part("refresh").onclick=()=>location.reload();
  window.addEventListener("resize",()=>zoom(mode || scale));
  window.addEventListener("scroll",()=>{
    let low=0, high=Math.ceil(pages.length/step());
    const edge=previewBar.offsetHeight+16;
    while (low+1<high) {
      const mid=(low+high)>>1;
      if (pages[mid*step()].getBoundingClientRect().top<=edge) low=mid;
      else high=mid;
    }
    if (low!==Math.floor(current/step())) show(low*step());
  },{passive:true});
  zoom("fit");
});
"""
