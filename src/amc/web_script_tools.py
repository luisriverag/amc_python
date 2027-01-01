"""Browser pages for script questions, updates, older versions, locks and new scripts."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qs, urlencode

from . import web_html as html
from . import web_picture_settings
from .identity import KEY, activity
from .model import Movie
from .script_locks import lockable_fields, locked_fields
from .script_new import new_script, script_filename
from .script_pictures import SCRIPT_PICTURES, new_pictures
from .script_questions import Offer, page_address
from .script_runtime import extra_revision, save_catalog_script
from .script_updates import (
    ORIGINS,
    PUBLISHER,
    UNIT_CHOICES,
    BackReview,
    UnitReview,
    UpdateReview,
    back_differences,
    differences,
    go_back,
    install_update,
    review_back,
)
from .script_versions import script_versions
from .scripts import ScriptInfo, ScriptMergePreview
from .web_edit import file_mark, post_form, text_input
from .web_tools import _box, _choice, movie_numbers

if TYPE_CHECKING:
    from .application import CatalogService

SCRIPT_SCOPES = {
    "Selected": "The movie numbers below",
    "Filtered": "Shown movies (the filter of the catalog page)",
    "Checked": "Checked movies",
    "All": "All movies",
}
_RECENT = 8
_SESSIONS = 128
_DIFFERENCE_LIMIT = 200_000
_KINDS = {
    "update": "Before the update from the publisher",
    "back": "Before going back",
    "edit": "Before the last edit",
}


def _hidden(**values: str) -> str:
    return "".join(
        f"<input type='hidden' name='{name}' value='{html.escape(value, quote=True)}'>"
        for name, value in values.items()
    )


# Movies


def scope_fields(scope: str, numbers: str, after: str, catalog_query: str) -> str:
    """Return the choice of movies. *after* is the last movie of the part before."""
    scope = scope if scope in SCRIPT_SCOPES else "Selected"
    note = ""
    if after.isdecimal():
        note = f"<p>This part starts after movie {after}.</p>" + _hidden(after=after)
    return (
        "<label>Movies <select name='scope'>"
        + "".join(
            f"<option value='{key}'{' selected' if key == scope else ''}>{text}</option>"
            for key, text in SCRIPT_SCOPES.items()
        )
        + "</select></label>"
        + text_input("numbers", "Movie numbers (comma-separated)", numbers)
        + _hidden(catalog_query=catalog_query)
        + note
    )


def extra_picker(script: str, language: str, movie: Movie | None) -> tuple[str, str]:
    """Return a separate GET form and check boxes for the preview POST form."""
    lookup = (
        "<form method='get' action='/manage/scripts'>"
        + _hidden(script=script, language=language)
        + text_input("numbers", "Movie number", movie.number if movie else "", kind="number")
        + "<button>Show Extras for this movie</button></form>"
    )
    if movie is None:
        return lookup, ""
    records = movie.extras.get("native_supplementary_records", [])
    if not records:
        return lookup, "<p>No Extras for this script.</p>"
    boxes = "".join(
        _box(
            f"script_extra_{index}",
            f"{index}. {html.escape(str(record.get('title', ''))[:120])} "
            f"({html.escape(str(record.get('category', ''))[:80])})",
        )
        for index, record in enumerate(records, 1)
    )
    return lookup, (
        "<fieldset><legend>Select Extras for this script</legend>"
        + _hidden(extra_revision=extra_revision(movie))
        + boxes
        + "</fieldset>"
    )


def selected_script_extras(
    form: Mapping[str, str], scope: str, movies: Sequence[Movie]
) -> tuple[int, ...]:
    selected = tuple(
        int(key.removeprefix("script_extra_")) - 1
        for key in form
        if key.startswith("script_extra_")
    )
    if selected and (
        scope != "Selected"
        or len(movies) != 1
        or form.get("extra_revision") != extra_revision(movies[0])
    ):
        raise ValueError("Movie selection or Extras changed. Show the Extras again.")
    return selected


def movie_part(movies: Sequence[Movie], after: str, limit: int) -> tuple[list[Movie], int]:
    """Return the next movies by number, and how many come after them."""
    if after and not (after.isascii() and after.isdecimal() and len(after) <= 10):
        raise ValueError("Start the script preview again.")
    left = sorted(movies, key=lambda movie: movie.number)
    if after:
        left = [movie for movie in left if movie.number > int(after)]
    if not left:
        raise ValueError("There are no movies for this choice.")
    return left[:limit], max(0, len(left) - limit)


def next_page(script: str, scope: str, last: int, catalog_query: str) -> str:
    """Return the address for the next part of a long run."""
    values = {"script": script, "scope": scope, "after": str(last)}
    if catalog_query:
        values["catalog_query"] = catalog_query
    return f"/manage/scripts?{urlencode(values)}"


def next_part(address: str, left: int) -> str:
    if not address:
        return ""
    return (
        f"<p><a href='{html.escape(address, quote=True)}'>Leave these movies as they are and "
        f"continue</a> ({left} more). Apply changes also opens the next part.</p>"
    )


def picture_choice(service: CatalogService, previews: Sequence[ScriptMergePreview]) -> str:
    """Return the choice for new pictures, when the preview has any."""
    places = {
        row
        for p in previews
        for _, row in new_pictures(service.catalog.get(p.movie.number), p.movie, p.extra_origins)
    }
    if not places:
        return ""
    return (
        "<p>"
        + _choice("pictures", "New pictures", SCRIPT_PICTURES, "store")
        + "</p>"
        + web_picture_settings.controls("script", None in places, bool(places - {None}))
    )


# Questions


def offer_control(offer: Offer) -> str:
    """Return the entries of a script with headings and the full text of each entry."""
    parts = []
    first = True
    for heading, members in offer.groups():
        entries = ""
        for index in members:
            address = offer.address(index)
            link = html.escape(address)
            if page_address(address):
                link = (
                    f"<a href='{html.escape(page_address(address), quote=True)}' target='_blank' "
                    f"rel='noreferrer noopener'>{link}</a>"
                )
            entries += (
                f"<li><label><input type='radio' name='answer' value='{index}'"
                f"{' checked' if first else ''}> {html.escape(offer[index])}</label>"
                + (f"<div class='script-values'>{link}</div>" if address else "")
                + "</li>"
            )
            first = False
        legend = f"<legend>{html.escape(heading)}</legend>" if heading else ""
        label = "" if heading else " aria-label='Answer'"
        parts.append(
            f"<fieldset class='script-offer'{label}>{legend}"
            f"<ul class='script-changes'>{entries}</ul></fieldset>"
        )
    if offer.more:
        last = len(offer) - 1
        parts.append(
            f"<p><label><input type='radio' name='answer' value='{last}'"
            f"{' checked' if first else ''}> {html.escape(offer[last])}</label></p>"
        )
    return "".join(parts)


# Recent and new scripts


def remember_recent(recent: dict[str, tuple[str, ...]], session: str, name: str) -> None:
    """Keep the last scripts of a session. The list is gone when the server stops."""
    known = tuple(dict.fromkeys((name, *recent.pop(session, ()))))[:_RECENT]
    if len(recent) >= _SESSIONS:
        recent.pop(next(iter(recent)))
    recent[session] = known


def script_sources_page(service: CatalogService, query: str, csrf: str) -> str:
    """Show the most recent script to change each tracked field."""
    catalog = service.catalog
    if KEY not in catalog.metadata:
        return post_form(
            "/manage/script-sources",
            csrf,
            file_mark(service.file_revision)
            + "<label><input type='checkbox' name='enable' value='1' required> "
            "Enable persistent movie IDs in this catalog to record future script changes? This saves the catalog.</label>"
            "<button>Apply</button>",
        )
    params = parse_qs(query)
    numbers = params.get("numbers", [""])[0]
    selected = set(movie_numbers(numbers)) if numbers.strip() else set()
    term = params.get("find", [""])[0].strip()
    folded = term.casefold()
    page = max(1, int(params.get("source_page", ["1"])[0]))
    start = (page - 1) * 100
    controls = (
        "<form action='/manage/script-sources'>"
        + text_input("numbers", "Movie numbers, comma-separated (blank for all)", numbers)
        + text_input("find", "Search", term)
        + "<button>Apply filters</button></form>"
    )
    rows = []
    count = 0
    for movie in catalog:
        if selected and movie.number not in selected:
            continue
        records = activity(catalog.metadata, movie.number).get("script_sources", {})
        for key, record in records.items():
            status = html.translated("Edited" if record.get("edited") else "Applied")
            label = f"#{movie.number} {movie.display_title()}"
            details = [key, record["script"], record["applied"], status, record["sha256"]]
            if folded and not any(folded in value.casefold() for value in [label, *details]):
                continue
            if start <= count < start + 100:
                cells = "".join(f"<td>{html.escape(value)}</td>" for value in details)
                rows.append(
                    f"<tr><th scope='row'><a href='/movie/{movie.number}'>{html.escape(label)}</a></th>{cells}</tr>"
                )
            count += 1
    links = []
    for target, name in [(page - 1, "Previous page"), (page + 1, "Next page")]:
        if target > 0 and (target - 1) * 100 < count:
            url = urlencode({"numbers": numbers, "find": term, "source_page": target})
            links.append(
                f"<a href='/manage/script-sources?{html.escape(url)}'>{html.shown(name)}</a>"
            )
    return (
        controls
        + f"<p role='status'>{html.shown('Script Sources — {count} fields', count=count)}</p>"
        "<div class='table-scroll'><table><thead><tr><th>Movie</th><th>Field</th><th>Script</th>"
        "<th>UTC</th><th>Status</th><th>SHA-256</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div><nav>{' '.join(links)}</nav>"
    )


def manager_tools(names: Sequence[str], scripts: Mapping[str, Path], csrf: str) -> str:
    """Return the links and the form above the script list."""
    links = " · ".join(
        f"<a href='/manage/scripts?{html.escape(urlencode({'script': name}), quote=True)}'>"
        f"{html.escape(name)}</a>"
        for name in names
        if name in scripts
    )
    return (
        (f"<p>Recent scripts: {links}</p>" if links else "")
        + "<p><a href='/manage/scripts/locks'>Lock fields</a></p>"
        + "<details><summary>Open a local script</summary>"
        + post_form(
            "/manage/scripts/new",
            csrf,
            "<label>Script <input type='file' accept='.ifs' name='open_script' required></label>"
            "<button>Upload and open</button>",
            attributes="enctype='multipart/form-data'",
        )
        + "</details><details><summary>New script</summary>"
        + post_form(
            "/manage/scripts/new",
            csrf,
            text_input("name", "File name of the script") + "<button>Make script</button>",
        )
        + "</details>"
    )


def script_compatibility(info: ScriptInfo, operations: set[str], *, live: bool = False) -> str:
    """Show requirements of the selected script without claiming that every branch works."""
    notes = []
    blocked = sorted(operations & {"launch", "addmovie", "newmovie", "deletemovie"})
    if blocked:
        notes.append(
            "<li class='warning'>Unsupported operations <code>"
            + ", ".join(blocked)
            + "</code></li>"
        )
    if operations & {
        "getpage",
        "getpage2",
        "getpage3",
        "getpage4",
        "getpage5",
        "postpage",
        "postpage2",
        "postpage3",
        "getpicture",
        "getpicture2",
        "getpicture3",
        "getextrapicture",
        "getextrapicture2",
    }:
        notes.append(
            "<li>Choose a recording or approve live websites for this preview.</li>"
            if live
            else "<li>Web requests need a response recording, including any pictures.</li>"
        )
    if operations & {
        ".loadfromfile",
        ".savetofile",
        "importpicture",
        "importpicture2",
        "exportpicture",
        "importextrapicture",
        "importextrapicture2",
        "exportextrapicture",
        "copyfile",
        "movefile",
    }:
        notes.append("<li>Choose input files and name any allowed outputs before previewing.</li>")
    if operations & {
        "acceptlicense",
        "showwarning",
        "showconfirmation",
        "input",
        "picktreeexec",
        "picktreeexec2",
        "picktreeexec3",
        "picktreeexec4",
        "picklistexec",
        "picklistexec2",
    }:
        notes.append("<li>Run in the background to answer prompts.</li>")
    if info.metadata_warnings:
        notes.append(
            "<li>Some script settings could not be read. Check the script properties.</li>"
        )
    return (
        "<h3>Script compatibility</h3>"
        "<p>Syntax and shared units checked. Preview to test the operations used by your options.</p>"
        + (f"<ul>{''.join(notes)}</ul>" if notes else "")
    )


def make_script(
    folder: Path,
    form: Mapping[str, str],
    *,
    source: bytes | None = None,
    units: dict[str, str] | None = None,
) -> str:
    """Create a validated new script without replacing any installed script."""
    name = script_filename(form.get("name", ""))
    if any(path.name.casefold() == name.casefold() for path in folder.iterdir()):
        raise ValueError(f"A script with the name {name} already exists.")
    save_catalog_script(
        folder / name,
        new_script(name).encode("utf-8") if source is None else source,
        pinned_units=units,
    )
    return name


# Locks


def locks_page(metadata: dict[str, object], csrf: str) -> str:
    locked = set(locked_fields(metadata))
    boxes = "".join(
        "<li>"
        + _box(
            f"lock_{html.escape(key, quote=True)}",
            f"{html.escape(name)} (custom field)" if custom else html.shown(name),
            key in locked,
        )
        + "</li>"
        for key, name, custom in lockable_fields(metadata)
    )
    return "<p>Scripts cannot change the fields with a check mark.</p>" + post_form(
        "/manage/scripts/locks",
        csrf,
        _hidden(before=",".join(sorted(locked)))
        + "<button type='button' data-script-check='1'>Check all</button>"
        + "<button type='button' data-script-check='0'>Check none</button>"
        + f"<ul class='script-changes'>{boxes}</ul><button>Save locks</button>",
    )


def save_locks(service: CatalogService, form: Mapping[str, str]) -> None:
    now = ",".join(sorted(locked_fields(service.catalog.metadata)))
    if form.get("before") != now:
        raise ValueError("The locks changed after this form was opened. Open it again.")
    service.set_script_locks(
        name.removeprefix("lock_")
        for name, value in form.items()
        if name.startswith("lock_") and value == "1"
    )


# Updates and older versions


def _difference_blocks(found: Sequence[tuple[str, str]]) -> str:
    blocks = []
    for name, text in found:
        shown = text[:_DIFFERENCE_LIMIT]
        rest = "<p>The rest is not shown here.</p>" if len(text) > len(shown) else ""
        lines = "".join(
            f"<ins>{html.escape(line)}\n</ins>"
            if number > 1 and line.startswith("+")
            else f"<del>{html.escape(line)}\n</del>"
            if number > 1 and line.startswith("-")
            else f"{html.escape(line)}\n"
            for number, line in enumerate(shown.splitlines())
        )
        blocks.append(
            f"<details open><summary>{html.escape(name)}</summary>"
            f"<pre class='script-difference'>{lines}</pre>{rest}</details>"
        )
    return "".join(blocks) or "<p>The files have no differences.</p>"


def _origin(origin: tuple[str, str]) -> str:
    text = html.shown(ORIGINS[origin[0]].replace("this computer", "the server"))
    return f"{text}, {html.escape(_time(origin[1]))}" if origin[1] else text


def _time(value: str) -> str:
    return value[:16].replace("T", " ") + " UTC" if value.endswith("+00:00") else value


def _unit_row(unit: UnitReview) -> str:
    users = (
        html.shown("Also used by: {names}", names=", ".join(unit.users))
        if unit.users
        else html.shown("No other script uses it")
    )
    if unit.new is None:
        state = "No change"
        if unit.note:
            state = f"Not checked, the installed copy stays: {html.shown(unit.note)}"
    else:
        choices = {key: UNIT_CHOICES[key] for key in unit.choices}
        state = _choice(f"unit_{unit.name}", "Install", choices, unit.choices[0])
    return (
        f"<fieldset><legend>{html.escape(unit.filename)}</legend>"
        f"<p>{_origin(unit.origin)}. {users}.</p><p>{state}</p></fieldset>"
    )


def update_page(review: UpdateReview, token: str, csrf: str) -> str:
    """Return everything that an update changes, with one button to install it."""
    old, new = review.versions()
    # The folder of the server is not for the page.
    found = [
        (name, text.replace(review.compared_with, review.name, 1))
        for name, text in differences(review)
    ]
    units = "".join(_unit_row(unit) for unit in review.units)
    own = [review.name] if review.origin[0] in {"changed", "own"} else []
    own += [
        unit.filename
        for unit in review.units
        if unit.new is not None and unit.origin[0] in {"changed", "own"}
    ]
    versions = f"<p>Version: {html.escape(old or '–')} → {html.escape(new or '–')}</p>"
    return (
        f"<h2>{html.escape(review.name)}</h2>"
        f"<p role='status'>Publisher revision loaded. Nothing is installed yet.</p>"
        f"<p>From {html.escape(PUBLISHER)}. The copy in use: {_origin(review.origin)}.</p>"
        + (versions if old or new else "")
        + f"<p class='script-values'>Checksum (SHA-256): {review.sha256}</p>"
        + post_form(
            "/manage/scripts/install",
            csrf,
            _hidden(script=review.name, preview=token)
            + (f"<h3>Shared units</h3>{units}" if units else "")
            + (
                "<p>"
                + _box(
                    "replace",
                    "Replace files that were added or changed on the server: "
                    + html.escape(", ".join(own)),
                )
                + "</p>"
                if own
                else ""
            )
            + "<p>Installing does not run the script. All files change together, and the copies "
            "of now are kept as an older version.</p><button>Install update</button>",
        )
        + f"<h3>Differences</h3>{_difference_blocks(found)}"
    )


def install(review: UpdateReview, form: Mapping[str, str]) -> None:
    choices = {
        name.removeprefix("unit_"): value
        for name, value in form.items()
        if name.startswith("unit_")
    }
    install_update(review, choices, replace_changed=form.get("replace") == "1")


def versions_page(
    folder: Path, name: str, chosen: str, csrf: str, stage: Callable[[dict[str, Any]], str]
) -> str:
    """Return the older versions. For the chosen one, show what going back changes."""
    versions = script_versions(folder, name)
    title = f"<h2>{html.escape(name)}</h2>"
    if not versions:
        return f"{title}<p>There is no older version of this script.</p>"
    rows = ""
    for version in versions:
        query = urlencode({"script": name, "version": version.id})
        files = [f.name for f in version.files if not f.name.endswith((".json", ".bak"))]
        kind = _KINDS.get(version.kind, version.kind)
        rows += (
            f"<li><a href='/manage/scripts/versions?{html.escape(query, quote=True)}'"
            f"{' aria-current=true' if version.id == chosen else ''}>"
            f"{html.escape(_time(version.time))}</a> — {html.shown(kind)}: "
            f"{html.escape(', '.join(files))}</li>"
        )
    body = f"{title}<ul>{rows}</ul>"
    if not chosen:
        return body
    review = review_back(folder, name, chosen)
    later = html.escape(", ".join(review.changed_later))
    form = post_form(
        "/manage/scripts/back",
        csrf,
        _hidden(script=name, preview=stage({"review": review}))
        + (
            f"<p>{_box('replace', f'Replace files that changed later: {later}')}</p>"
            if later
            else ""
        )
        + "<button>Go back to this version</button>",
    )
    return (
        f"{body}<h3>Going back makes these changes</h3>{form}"
        f"{_difference_blocks(back_differences(review))}"
    )


def back(folder: Path, name: str, review: BackReview, form: Mapping[str, str]) -> None:
    go_back(folder, name, review, replace_changed=form.get("replace") == "1")


# The native textarea owns the selection, clipboard, undo, IME and form value.
# The separate painted layer is inert, including when editing untrusted HTML.
SOURCE_COLORS = r"""
for (const editor of document.querySelectorAll("textarea.script-source, textarea#template")) {
  const label = editor.closest("label");
  const style = document.createElement("style");
  style.textContent = `
    .source-find {display:flex;flex-wrap:wrap;align-items:center;gap:.45rem;background:var(--soft);border:1px solid var(--line);border-radius:.5rem;padding:.45rem;min-width:0;width:100%;grid-column:1/-1}
    .source-find input[type=search] {flex:1 1 12rem;min-width:0}
    .source-find label {display:flex;align-items:center;gap:.25rem}
    .source-find output {font-variant-numeric:tabular-nums}
    .source-find strong {color:var(--accent);font-size:.92em;margin-left:auto}
    .source-label { display:grid; gap:.3rem; min-width:0; width:100% }
    .source-box { display:flex; position:relative; min-width:0; width:100%; background:#fff;
                  border:1px solid #687c8d; border-radius:.4rem }
    .source-box > span, .source-box > textarea {
      font:normal 14px/21px ui-monospace,Consolas,monospace !important;
      font-variant-ligatures:none !important; letter-spacing:normal; tab-size:4;
      white-space:pre; overflow-wrap:normal; padding:8px; margin:0;
      border:0; border-radius:0; text-align:left; direction:ltr; box-sizing:border-box
    }
    .source-box > span { position:absolute; top:0; pointer-events:none; user-select:none;
                         overflow:hidden; color:#17212b }
    .source-box > .source-lines { left:0; width:var(--gutter); text-align:right;
                                  background:#edf1f5; color:#54677b }
    .source-box > .source-paint { left:var(--gutter) }
    .source-paint::after { content:"\\200b" }
    .source-box > textarea { margin-left:var(--gutter); width:calc(100% - var(--gutter));
                             resize:vertical; overflow:auto; position:relative;
                             background:transparent; color:transparent; caret-color:#17212b }
    .source-box > textarea::selection { background:#bad9f8; color:#17212b }
    .source-box.plain > textarea { background:#fff; color:#17212b }
    .source-box.plain > .source-paint { visibility:hidden }
    .source-comment { color:#456345 }
    .source-string { color:#963520 }
    .source-keyword { color:#254cb1 }
    .source-number { color:#7140a6 }
    html[data-theme=dark] .source-box {background:var(--paper)}
    html[data-theme=dark] .source-box > span {color:var(--ink)}
    html[data-theme=dark] .source-box > .source-lines {background:var(--soft);color:var(--muted)}
    html[data-theme=dark] .source-box > textarea {background:transparent;color:transparent;caret-color:var(--ink)}
    html[data-theme=dark] .source-box.plain > textarea {background:var(--paper);color:var(--ink)}
    html[data-theme=dark] .source-comment {color:#abd89e}
    html[data-theme=dark] .source-string {color:#ffb697}
    html[data-theme=dark] .source-keyword {color:#93bfff}
    html[data-theme=dark] .source-number {color:#d8b3ff}
  `;
  document.head.append(style);
  const bar = document.createElement("div");
  bar.className = "source-find";
  const find = document.createElement("input");
  find.type = "search";
  find.placeholder = texts["Find"];
  find.setAttribute("aria-label",find.placeholder);
  const exact = document.createElement("input");
  exact.type = "checkbox";
  const matchCase = document.createElement("label");
  matchCase.append(exact, texts["Match case"]);
  const count = document.createElement("output");
  const dirty = document.createElement("strong");
  dirty.textContent = texts["Unsaved changes"];
  function direction(step) {
    const button=document.createElement("button");
    button.type="button";
    button.textContent=texts[step>0?"Find Next":"Find Previous"];
    button.onclick=()=>seek(step);
    return button;
  }
  bar.append(find,matchCase,direction(-1),direction(1),count,dirty);
  label.before(bar);
  let matches=[];
  function scan() {
    matches=[];
    if (!find.value) { count.textContent=""; return; }
    const literal=find.value.replace(/[.*+?^${}()|[\]\\]/g,"\\$&");
    const pattern=new RegExp(literal,exact.checked?"gu":"giu");
    for (const result of editor.value.matchAll(pattern)) matches.push(result.index);
    count.textContent=matches.length ? String(matches.length) : texts["No matches"];
  }
  function seek(step) {
    if (!find.value) { find.focus(); return; }
    if (!matches.length) return;
    let i = step>0 ? matches.findIndex(at=>at>=editor.selectionEnd)
                   : matches.findLastIndex(at=>at<editor.selectionStart);
    if (i<0) i=step>0?0:matches.length-1;
    const at=matches[i];
    editor.focus();
    editor.setSelectionRange(at,at+find.value.length);
    const lines=editor.value.slice(0,at).split("\n");
    editor.scrollTop=(lines.length-1)*21-editor.clientHeight/2+16;
    editor.scrollLeft=lines.at(-1).replace(/\t/g,"    ").length*8.43-editor.clientWidth/2;
    count.textContent=(i+1)+" / "+matches.length;
  }
  find.oninput=exact.onchange=scan;
  for (const target of [editor,bar]) target.addEventListener("keydown",event=>{
    if (event.isComposing || event.altKey) return;
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase()==="f") {
      event.preventDefault();
      const selected=editor.value.slice(editor.selectionStart,editor.selectionEnd);
      if (selected && !selected.includes("\n")) find.value=selected;
      scan();
      find.focus();
      find.select();
    } else if (event.key==="F3" || (event.target===find && event.key==="Enter")) {
      event.preventDefault();
      seek(event.shiftKey?-1:1);
    } else if (event.target===find && event.key==="Escape") {
      event.preventDefault();
      editor.focus();
    }
  });
  function warn(event) {
    event.preventDefault();
    event.returnValue="";
  }
  function reflectChanges() {
    dirty.hidden=editor.dataset.draft!=="1" && editor.value===editor.defaultValue;
    if (dirty.hidden) window.removeEventListener("beforeunload",warn);
    else window.addEventListener("beforeunload",warn);
  }
  editor.addEventListener("input",()=>{ reflectChanges(); scan(); });
  window.addEventListener("pageshow",reflectChanges);
  editor.form.addEventListener("submit",event=>{
    if (event.defaultPrevented) return;
    if (event.submitter?.value==="delete" && !dirty.hidden && !confirm(texts["Discard unsaved changes?"])) {
      event.preventDefault();
      return;
    }
    window.removeEventListener("beforeunload",warn);
    // A ZIP download keeps this editor alive.
    if (event.submitter?.value==="archive") setTimeout(reflectChanges,0);
  });
  reflectChanges();
  const toggle = document.createElement("label");
  const enabled = document.createElement("input");
  enabled.type = "checkbox";
  enabled.checked = true;
  toggle.append(enabled, " ", texts["Syntax colors"]);
  label.classList.add("source-label");
  label.after(toggle);
  if (editor.id==="template") {
    const form=editor.form, name=form.elements.namedItem("name");
    const file=document.createElement("input");
    file.type="file";
    file.accept=".tpl,.html,.htm,.txt";
    file.hidden=true;
    const tools=document.createElement("div");
    tools.className="source-find";
    function tool(text,run) {
      const button=document.createElement("button");
      button.type="button";
      button.textContent=texts[text];
      button.onclick=run;
      tools.append(button);
    }
    function detach() {
      form.elements.revision.value="";
      const remove=form.querySelector("button[value=delete]");
      if (remove) remove.remove();
    }
    function replaceTemplate(value,title) {
      if (!dirty.hidden && !confirm(texts["Discard unsaved changes?"])) return;
      detach();
      name.value=title;
      editor.dataset.draft="1";
      editor.value=value;
      editor.setSelectionRange(0,0);
      editor.dispatchEvent(new Event("input",{bubbles:true}));
      editor.focus();
    }
    tool("New template",()=>replaceTemplate("",""));
    tool("Open template",()=>file.click());
    file.onchange=async()=>{
      const selected=file.files[0];
      if (!selected) return;
      file.value="";
      if (selected.size>editor.maxLength*4) return alert(texts["Template file is too large."]);
      try {
        const value=new TextDecoder("utf-8",{fatal:true}).decode(await selected.arrayBuffer());
        if (value.includes("\0")) throw Error();
        if (value.length>editor.maxLength) return alert(texts["Template file is too large."]);
        replaceTemplate(value,selected.name.replace(/\.[^.]*$/,"").slice(0,80));
      } catch {alert(texts["Could not read the file. Choose a UTF-8 text file."]);}
    };
    tool("Save As",()=>{
      const title=prompt(texts["Template name"],name.value);
      if (!title?.trim() || title.trim()===name.value.trim()) return;
      detach();
      name.value=title.trim();
      form.requestSubmit(form.querySelector("button[value=save]"));
    });
    tool("Download template",()=>{
      const link=document.createElement("a");
      link.download=(name.value.trim().replace(/[<>:"/\\|?*\x00-\x1f]/g,"_")||"template")+".tpl";
      link.href=URL.createObjectURL(new Blob([editor.value],{type:"text/plain;charset=utf-8"}));
      link.click();
      setTimeout(()=>URL.revokeObjectURL(link.href),1000);
    });
    tools.append(file);
    bar.before(tools);
  }

  const box = document.createElement("span");
  box.className = "source-box";
  editor.before(box);
  const lines = document.createElement("span");
  lines.className = "source-lines";
  const view = document.createElement("span");
  view.className = "source-paint";
  for (const layer of [lines, view]) layer.setAttribute("aria-hidden", "true");
  box.append(lines, view, editor);
  editor.wrap = "off";
  editor.spellcheck = false;
  editor.autocapitalize = "off";
  const tokens = editor.id === "template"
    ? /(<!--[\s\S]*?(?:-->|$))|(\$\$\w+)|(<\/?[\w:-]+[^<>]*>)/gi
    : /(\/\/.*|\{[^}]*\}?|\(\*[\s\S]*?(?:\*\)|$))|('(?:''|[^'\n])*'?)|\b(begin|end|if|else|then|case|of|for|to|downto|do|while|repeat|until|try|except|finally|function|procedure|program|uses|unit|const|var|true|false|and|or|not|exit|break|continue|type|array|record|div|mod|in|nil)\b|\b\d+(?:\.\d+)?\b/gi;
  const contrast = matchMedia("(forced-colors: active)");
  let composing = false;
  function align() {
    view.style.width = editor.clientWidth + "px";
    view.style.height = lines.style.height = editor.clientHeight + "px";
    view.scrollLeft = editor.scrollLeft;
    view.scrollTop = lines.scrollTop = editor.scrollTop;
  }
  function paint() {
    const source = editor.value;
    const count = source.split("\n").length;
    if (lines.dataset.count !== String(count)) {
      lines.dataset.count = count;
      lines.textContent = Array.from({length:count}, (_, i) => i + 1).join("\n");
      box.style.setProperty("--gutter", (22 + String(count).length * 10) + "px");
    }
    // Fall back to the normal editor for very large scripts and native composition.
    enabled.disabled = contrast.matches || source.length > 250000;
    const plain = composing || enabled.disabled || !enabled.checked;
    box.classList.toggle("plain", plain);
    if (!plain) {
      const content = document.createDocumentFragment();
      let offset = 0;
      for (const match of source.matchAll(tokens)) {
        const span = document.createElement("span");
        span.className = match[1] ? "source-comment" : match[2] ? "source-string"
          : match[3] ? "source-keyword" : "source-number";
        span.textContent = match[0];
        content.append(source.slice(offset, match.index), span);
        offset = match.index + match[0].length;
      }
      content.append(source.slice(offset));
      view.replaceChildren(content);
    }
    align();
  }
  editor.addEventListener("input", paint);
  editor.addEventListener("compositionstart", () => { composing = true; paint(); });
  editor.addEventListener("compositionend", () => { composing = false; paint(); });
  editor.addEventListener("scroll", align);
  enabled.addEventListener("change", paint);
  contrast.addEventListener("change", paint);
  window.addEventListener("pageshow", paint);
  new ResizeObserver(align).observe(editor);
  paint();
}
"""
