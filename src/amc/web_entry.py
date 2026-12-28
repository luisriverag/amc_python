"""Web pages for suggestion lists, file name replacements and the displayed title."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import fields, replace
from urllib.parse import urlencode

from . import web_html as html
from .catalog import Catalog
from .custom_fields import custom_field_definitions
from .entry_file import EntryFile
from .filename_rules import STANDARD_RULES, clean_filename, format_rules, parse_rules
from .model import Movie
from .suggestion_lists import (
    LIST_NAMES,
    STANDARD_LIST,
    SuggestionList,
    catalog_values,
    clean_values,
)
from .title_display import (
    ARTICLE_CHOICES,
    DEFAULT_ARTICLES,
    STANDARD,
    TITLE_CHOICES,
    TitleStyle,
    article_words,
    check_style,
)
from .web_edit import post_form, text_input

_OPTIONS = {
    "use_catalog": "Use the values from the catalog",
    "auto_add": "Add new values when a movie is saved",
    "sort": "Sort the list",
    "auto_complete": "Complete while typing",
}
_NO_FILE = (
    "<p>This server does not keep its own lists. Start it with <code>--lists FILE</code> to change"
    " them here.</p>"
)
_EXAMPLE = "The.Matrix.1999.1080p.BluRay.x264"
# The names of the title settings in the preferences cookie.
TITLE_KEYS = ("title_show", "title_articles", "title_words", "title_template", "natural_sort")


def list_revision(value: object) -> str:
    return hashlib.sha256(repr(value).encode()).hexdigest()


def _hidden(name: str, value: str) -> str:
    return f"<input type='hidden' name='{name}' value='{html.escape(value, quote=True)}'>"


def _check_revision(form: Mapping[str, str], value: object) -> None:
    if form.get("revision") != list_revision(value):
        raise ValueError("This list changed after the form was opened. Open it and try again.")


def _label(name: str) -> str:
    return ("Extra: " if name.startswith("extra:") else "") + LIST_NAMES[name]


def lists_page(file: EntryFile, catalog: Catalog, csrf: str, name: str = "") -> str:
    """Return the editor for one suggestion list."""
    name = name if name in LIST_NAMES else next(iter(LIST_NAMES))
    chosen = file.lists().get(name)
    options = "".join(
        f"<option value='{html.escape(key, quote=True)}'{' selected' if key == name else ''}>"
        f"{html.shown(_label(key))}</option>"
        for key in LIST_NAMES
    )
    picker = (
        "<form action='/manage/lists' class='workflow-form'>"
        f"<label>Field <select name='list'>{options}</select></label>"
        "<button>Open list</button></form>"
    )
    heading = f"<h2>{html.shown(_label(name))}</h2>"
    used = catalog_values(catalog, name)
    shown = "".join(f"<li>{html.escape(value)}</li>" for value in used)
    catalog_part = (
        f"<details><summary>Values in the catalog ({len(used)})</summary><ul>{shown}</ul></details>"
    )
    if file.path is None:
        return picker + heading + _NO_FILE + catalog_part
    ticks = "".join(
        f"<label><input type='checkbox' name='{key}' value='1'"
        f"{' checked' if getattr(chosen, key) else ''}> {label}</label>"
        for key, label in _OPTIONS.items()
    )
    form = post_form(
        "/manage/lists",
        csrf,
        _hidden("list", name)
        + _hidden("revision", list_revision(chosen))
        + ticks
        + "<p>Your own list is used when the first option is off. It never changes a movie.</p>"
        + "<fieldset hidden data-list-editor><legend>List values</legend>"
        "<select multiple size='8' aria-label='List values' style='width:100%'></select>"
        "<div><label>Value <input maxlength='256'></label>"
        "<button type='button' data-step='add'>Add</button>"
        "<button type='button' data-step='rename'>Rename</button>"
        "<button type='button' data-step='remove'>Remove</button>"
        "<button type='button' data-step='up'>Move up</button>"
        "<button type='button' data-step='down'>Move down</button>"
        "<p>Turn off Sort the list to use manual order.</p></div></fieldset>"
        "<details><summary>Edit as text</summary>"
        + text_input("values", "Values, one per line", "\n".join(chosen.values), kind="textarea")
        + "</details><div><button name='action' value='save'>Save list</button> "
        "<button name='action' value='catalog'>Save and add the values from the catalog</button> "
        "<button name='action' value='all'>Save and use these options for all lists</button> "
        "<button name='action' value='reset'>Reset this list</button></div>",
        attributes="class='editor-form suggestions-form'",
    )
    return picker + heading + form + catalog_part


def save_list(file: EntryFile, catalog: Catalog, form: Mapping[str, str]) -> str:
    """Save one list and return the page to open."""
    name, action = form.get("list", ""), form.get("action", "")
    if name not in LIST_NAMES or action not in {"save", "catalog", "all", "reset"}:
        raise ValueError("Choose one of the listed fields.")
    lists = file.lists()
    _check_revision(form, lists.get(name))
    if action == "reset":
        chosen = STANDARD_LIST
    else:
        values = clean_values(form.get("values", "").splitlines())
        if action == "catalog":
            values = clean_values((*values, *catalog_values(catalog, name)))
        options = {key: form.get(key) == "1" for key in _OPTIONS}
        chosen = SuggestionList(values, **options)
    lists = lists.with_list(name, chosen)
    if action == "all":
        for other in LIST_NAMES:
            old = lists.get(other)
            lists = lists.with_list(other, replace(chosen, values=old.values))
    file.save_lists(lists)
    return "/manage/lists?" + urlencode({"list": name})


def rules_page(file: EntryFile, csrf: str, form: Mapping[str, str] | None = None) -> str:
    """Return the editor for file name replacements. *form* holds a test."""
    rules, message = file.rules(), ""
    example = form.get("example", "") if form else _EXAMPLE
    try:
        text = format_rules(rules)
    except ValueError as error:
        text, message = "", f"<p role='alert'>{html.shown(error)}</p>"
    if form:
        text = form.get("rules", "")
        try:
            result = clean_filename(example, parse_rules(text))
            message = f"<p role='status'>Result: {html.escape(result)}</p>"
        except ValueError as error:
            message = f"<p role='alert'>{html.shown(error)}</p>"
    save = (
        "<button name='action' value='save'>Save replacements</button> "
        "<button name='action' value='reset'>Use the standard list</button>"
        if file.path is not None
        else ""
    )
    return (
        "<p>A media import can turn file names into titles. Each line replaces text, from top to "
        "bottom, as <code>find=replace</code>. A line that starts with <code>::&gt;</code> is a "
        "regular expression. A name that would become blank stays as it is.</p>"
        + message
        + post_form(
            "/manage/name-rules",
            csrf,
            _hidden("revision", (form or {}).get("revision") or list_revision(rules))
            + text_input("rules", "Replacements", text, kind="textarea").replace(
                "rows='4'", "rows='16' spellcheck='false'"
            )
            + text_input("example", "Test name", example)
            + f"<div><button name='action' value='test'>Test</button> {save}</div>",
            attributes="class='editor-form'",
        )
        + ("" if file.path is not None else _NO_FILE)
    )


def save_rules(file: EntryFile, form: Mapping[str, str]) -> None:
    _check_revision(form, file.rules())
    file.save_rules(
        STANDARD_RULES if form.get("action") == "reset" else parse_rules(form.get("rules", ""))
    )


def title_values(values: Mapping[str, str]) -> dict[str, str]:
    """Check the title settings of a form. Return only what differs from the standard."""
    style = check_style(
        TitleStyle(
            values.get("title_show", ""),
            values.get("title_articles", ""),
            article_words(values.get("title_words", " ".join(DEFAULT_ARTICLES))),
            values.get("title_template", "").strip(),
            values.get("natural_sort") == "1",
        )
    )
    standard = {
        "title_show": "",
        "title_articles": "",
        "title_words": " ".join(DEFAULT_ARTICLES),
        "title_template": "",
        "natural_sort": "0",
    }
    chosen = {
        "title_show": style.show,
        "title_articles": style.articles,
        "title_words": " ".join(style.words),
        "title_template": style.template,
        "natural_sort": "1" if style.natural_sort else "0",
    }
    return {key: value for key, value in chosen.items() if value != standard[key]}


def title_style_from(preferences: Mapping[str, str]) -> TitleStyle:
    """Return the style in stored preferences, which were checked before."""
    if not any(key in preferences for key in TITLE_KEYS):
        return STANDARD
    return TitleStyle(
        preferences.get("title_show", ""),
        preferences.get("title_articles", ""),
        article_words(preferences.get("title_words", " ".join(DEFAULT_ARTICLES))),
        preferences.get("title_template", ""),
        preferences.get("natural_sort") == "1",
    )


def title_fields(preferences: Mapping[str, str], metadata: dict[str, object]) -> str:
    """Return the part of the preferences page about titles."""

    def choice(name: str, label: str, choices: Mapping[str, str]) -> str:
        options = "".join(
            f"<option value='{key}'{' selected' if key == preferences.get(name, '') else ''}>"
            f"{html.shown(text)}</option>"
            for key, text in choices.items()
        )
        return f"<label>{label} <select name='{name}'>{options}</select></label>"

    tags = [
        (
            "".join(w.capitalize() for w in field.name.split("_")),
            html.shown(field.name.replace("_", " ").capitalize()),
        )
        for field in fields(Movie)
        if field.name != "extras"
    ]
    tags.extend(
        (field.tag, html.escape(field.label or field.tag))
        for field in custom_field_definitions(metadata)
        if field.kind != "ftVirtual"
    )
    picker = "".join(f"<option value='{html.escape(tag)}'>{label}</option>" for tag, label in tags)
    return (
        "<fieldset><legend>Displayed title</legend>"
        + choice("title_show", "Show", TITLE_CHOICES)
        + text_input(
            "title_template",
            "Custom title, such as [OriginalTitle] - [Year]",
            preferences.get("title_template", ""),
        )
        + f"<select id='insert-title-field' hidden aria-label='Insert Field'><option value=''>Insert Field</option>{picker}</select>"
        + choice("title_articles", "Articles at the start", ARTICLE_CHOICES)
        + text_input(
            "title_words",
            "Articles, separated by spaces",
            preferences.get("title_words", " ".join(DEFAULT_ARTICLES)),
        )
        + "</fieldset>"
    )


LIST_SCRIPT = r"""
document.addEventListener("input",event=>{
  const field=event.target;
  if (event.inputType!=="insertText" || event.isComposing || !field.list?.hasAttribute("data-complete")
      || !field.value || field.selectionStart!==field.value.length) return;
  const prefix=field.value.toLocaleLowerCase();
  const match=Array.from(field.list.options).find(o=>o.value.toLocaleLowerCase().startsWith(prefix));
  if (match && match.value.length>field.value.length) {
    const start=field.value.length;
    field.value=match.value;
    field.setSelectionRange(start,field.value.length);
  }
},true);
for (const panel of document.querySelectorAll("[data-list-editor]")) {
  const raw=panel.closest("form").elements.values;
  const list=panel.querySelector("select"), entry=panel.querySelector("input");
  const selected=()=>Array.from(list.selectedOptions);
  function refresh() {
    list.replaceChildren();
    for (const value of raw.value.split("\n").map(v=>v.trim()).filter(Boolean))
      list.add(new Option(value,value));
    update();
  }
  function update(){
    const items=selected();
    entry.value=items.length===1 ? items[0].value : "";
    for(const button of panel.querySelectorAll("button"))
      button.disabled=button.dataset.step==="rename" ? items.length!==1 :
        button.dataset.step!=="add" && !items.length;
  }
  panel.hidden=false;
  refresh();
  raw.addEventListener("change",refresh);
  list.onchange=update;
  entry.oninput=()=>entry.setCustomValidity("");
  entry.onkeydown=e=>{
    if(e.key==="Enter"){e.preventDefault();panel.querySelector("[data-step=add]").click();}
  };
  panel.onclick=e=>{
    const action=e.target.dataset.step;
    if(!action) return;
    const items=selected(), value=entry.value.trim();
    if(action==="add" || action==="rename"){
      if (!value || Array.from(list.options).some(o=>
          (action==="add" || !o.selected) && o.value.toLowerCase()===value.toLowerCase())){
        entry.setCustomValidity(say("Enter a new value."));
        entry.reportValidity();
        entry.setCustomValidity("");
        return;
      }
      if(action==="add"){
        list.selectedIndex=-1;
        list.add(new Option(value,value,false,true));
      } else items[0].text=items[0].value=value;
    } else if(action==="remove") items.forEach(item=>item.remove());
    else {
      const up=action==="up";
      for(const item of up?items:items.reverse()){
        const adjacent=up?item.previousElementSibling:item.nextElementSibling;
        if(adjacent && !adjacent.selected) {
          if(up) adjacent.before(item); else adjacent.after(item);
          item.selected=true;
        }
      }
    }
    raw.value=Array.from(list.options,o=>o.value).join("\n");
    raw.dispatchEvent(new Event("input",{bubbles:true}));
    update();
    selected()[0]?.scrollIntoView({block:"nearest"});
    if(action==="add"){entry.value="";entry.focus();}
  };
}
"""

LIST_CSS = """
.suggestions-form {gap:.6rem}
.suggestions-form fieldset[data-list-editor]:not([hidden]) {grid-template-columns:repeat(auto-fit,minmax(min(100%,20rem),1fr));align-items:start}
[data-list-editor] select {padding:.3rem}
[data-list-editor] option {padding:.35rem .5rem}
[data-list-editor]>div,.suggestions-form>div {display:flex;flex-wrap:wrap;gap:.5rem;align-items:center}
[data-list-editor] label {flex-basis:100%}
[data-list-editor] button {min-height:44px}
[data-list-editor] p {font-size:.9em;margin:.5rem 0}
.suggestions-form [value=save] {color:white;background:var(--accent)}
"""
