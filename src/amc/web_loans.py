"""The Loans page of the web server."""

from __future__ import annotations

from collections.abc import Mapping
from urllib.parse import urlencode

from . import web_batch
from . import web_html as html
from .application import CatalogService
from .catalog import sort_movies
from .model import Movie
from .title_display import shown_title
from .web_edit import (
    check_file_mark,
    file_mark,
    form_revision,
    movie_revision,
    post_form,
    text_input,
)
from .web_tools import _box, movie_numbers

_ROWS = 500
_CURRENT = " aria-current='true'"


def _title(movie: Movie) -> str:
    return html.escape(shown_title(movie))


def _group_boxes() -> str:
    return _box("same_label", "Include movies with the same media label") + _box(
        "same_number", "Include movies with the same original number"
    )


def _hidden(borrower: str) -> str:
    return f"<input type='hidden' name='shown' value='{html.escape(borrower, quote=True)}'>"


def _url(**fields: str) -> str:
    values = urlencode({key: value for key, value in fields.items() if value})
    return "/loans" + ("?" + html.escape(values) if values else "")


_COLUMNS = {"number": "#", "title": "Movie", "media_label": "Media label", "borrower": "Borrower"}


def _sorted(movies: list[Movie], order: str) -> list[Movie]:
    field = order.removeprefix("-")
    if field in _COLUMNS:
        return sort_movies(movies, field, reverse=order.startswith("-"))
    return movies


def _heading(state: dict[str, str], pane: str, field: str, label: str) -> str:
    key = f"{pane}_sort"
    order = state[key]
    target = "-" + field if order == field else field
    values = {**state, key: target}
    if pane != "borrower":
        values[f"{pane}_page"] = ""
    direction = "descending" if order.startswith("-") else "ascending"
    active = order.removeprefix("-") == field
    attr = f" aria-sort='{direction}'" if active else ""
    arrow = "▼" if order.startswith("-") else "▲"
    marker = f"<span aria-hidden='true'>{arrow}</span>" if active else ""
    url = f"{_url(**values)}#{pane}-list"
    if pane == "borrower":
        return f"<a href='{url}'{_CURRENT if active else ''}>{label}{marker}</a>"
    return f"<th scope='col'{attr}><a href='{url}'>{label}{marker}</a></th>"


def _headings(state: dict[str, str], pane: str) -> str:
    return "".join(_heading(state, pane, key, label) for key, label in _COLUMNS.items())


def _pager(total: int, state: dict[str, str], pane: str, size: int) -> tuple[int, str]:
    last = max(1, (total + size - 1) // size)
    key = pane + "_page"
    page = state[key]
    here = (
        min(last, max(1, int(page)))
        if page.isascii() and page.isdecimal() and len(page) < 10
        else 1
    )

    def link(target: int, rel: str, label: str) -> str:
        url = _url(**{**state, key: str(target)})
        return f"<a rel='{rel}' href='{url}#{pane}-list'>{label}</a>"

    links = []
    if here > 1:
        links.append(link(here - 1, "prev", "Previous page"))
    links.append(f"<span>{here} / {last}</span>")
    if here < last:
        links.append(link(here + 1, "next", "Next page"))
    return (here - 1) * size, ("<nav>" + " ".join(links) + "</nav>" if last > 1 else "")


def _borrower_url(state: dict[str, str], name: str) -> str:
    return _url(**{**state, "borrower": name, "loan_page": "", "checkin": ""})


def _movie_picker(service: CatalogService, state: dict[str, str]) -> str:
    wanted = state["find"].casefold()
    movies = [
        m
        for m in service.catalog
        if not wanted
        or wanted == str(m.number)
        or wanted in shown_title(m).casefold()
        or wanted in m.media_label.casefold()
    ]
    movies = _sorted(movies, state["movie_sort"])
    start, pager = _pager(len(movies), state, "movie", 100)
    rows = []
    for movie in movies[start : start + 100]:
        if movie.borrower:
            action = f"<a href='{_borrower_url(state, movie.borrower)}'>{html.escape(movie.borrower)}</a>"
        else:
            action = (
                f"<label><input type='checkbox' name='pick_{movie.number}' value='1' form='loan-checkout'>"
                f"<span class='sr-only'>Select {_title(movie)}</span></label>"
            )
        rows.append(
            f"<tr><td>{movie.number}</td><td><a href='/movie/{movie.number}'>{_title(movie)}</a></td>"
            f"<td>{html.escape(movie.media_label)}</td><td>{action}</td></tr>"
        )
    fields = "".join(
        f"<input type='hidden' name='{key}' value='{html.escape(value, quote=True)}'>"
        for key, value in state.items()
        if value and key not in {"find", "movie_page"}
    )
    opened = " open" if wanted or state["movie_page"] != "1" or state["movie_sort"] else ""
    return (
        f"<details id='movie-list' data-page='{start // 100 + 1}' data-pages='{max(1, (len(movies) + 99) // 100)}'{opened}><summary>Find movies</summary>"
        "<form action='/loans#movie-list'>"
        + text_input("find", "Search", state["find"])
        + fields
        + "<button>Search</button></form>"
        + "<div hidden data-loan-keys><button type='button' data-find-step='-1' aria-keyshortcuts='Shift+F3'>Find Previous</button> "
        + "<button type='button' data-find-step='1' aria-keyshortcuts='F3'>Find Next</button> "
        + "<button type='button' data-get-borrower disabled aria-keyshortcuts='Control+g'>Get borrower</button> <output></output></div>"
        + "<p>Select available movies or open a borrower to see their loans.</p>"
        + "<div class='table-scroll'><table><thead><tr>"
        + _headings(state, "movie")
        + "</tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></div>"
        + pager
        + "</details>"
    )


def loans_page(
    service: CatalogService,
    *,
    csrf: str = "",
    borrower: str = "",
    numbers: str = "",
    checkin: str = "",
    page: str = "1",
    movie_page: str = "1",
    find: str = "",
    movie_sort: str = "",
    loan_sort: str = "",
    borrower_sort: str = "name",
    reviewed: list[int] | None = None,
) -> str:
    """Show who has what. Editors also get the forms that change it."""
    state = dict(
        borrower=borrower,
        numbers=numbers,
        checkin=checkin if csrf else "",
        loan_page=page,
        movie_page=movie_page,
        find=find,
        loan_sort=loan_sort,
        movie_sort=movie_sort,
        borrower_sort=borrower_sort,
    )
    counts = service.borrower_counts()
    if borrower_sort in {"count", "-count"}:
        counts.sort(key=lambda pair: pair[1], reverse=borrower_sort == "-count")
    elif borrower_sort == "-name":
        counts.reverse()
    lent = service.movies_lent_to(borrower)
    chosen = set(checkin.split(",")) if csrf and checkin else set()
    if checkin.startswith("review-"):
        chosen = set(map(str, reviewed or []))
    if chosen:
        lent = [movie for movie in lent if str(movie.number) in chosen]
    lent = _sorted(lent, loan_sort)
    start, pager = _pager(len(lent), state, "loan", _ROWS)
    everyone = f"<a href='{_borrower_url(state, '')}'{_CURRENT if not borrower else ''}>Everyone</a> ({sum(count for _, count in counts)})"
    names = "".join(
        f"<li><a href='{_borrower_url(state, name)}'"
        f"{_CURRENT if name.casefold() == borrower.casefold() else ''}>"
        f"{html.escape(name)}</a> ({count})</li>"
        for name, count in counts
    )
    rows = "".join(
        "<tr>"
        + (
            f"<td><label><input type='checkbox' name='in_{movie.number}' "
            f"value='{movie_revision(movie)}'{' checked' if chosen else ''}>"
            f"<span class='sr-only'>Select {_title(movie)}</span></label></td>"
            if csrf
            else ""
        )
        + f"<td>{movie.number}</td><td><a href='/movie/{movie.number}'>{_title(movie)}</a></td>"
        f"<td>{html.escape(movie.media_label)}</td><td><a href='{_borrower_url(state, movie.borrower)}'>{html.escape(movie.borrower)}</a></td></tr>"
        for movie in lent[start : start + _ROWS]
    )
    heading = f"On loan to {html.escape(borrower)}" if borrower else "On loan"
    if chosen:
        heading = "Selected movies on loan"
    body = (
        "<div class='loan-columns'><section id='borrower-list'><h2>Borrowers</h2>"
        "<nav aria-label='Sort by'>"
        + _heading(state, "borrower", "name", "Borrower")
        + _heading(state, "borrower", "count", "On loan")
        + "</nav>"
        + f"<ul><li>{everyone}</li>{names}</ul></section><section id='loan-list'><h2>{heading}</h2>"
    )
    scope = form_revision((csrf, str(service.path), service.file_revision))
    if rows:
        first = "<th scope='col'>Return</th>" if csrf else ""
        table = (
            f"<div class='table-scroll'><table><caption class='sr-only'>{heading}</caption>"
            f"<thead><tr>{first}{_headings(state, 'loan')}</tr></thead>"
            f"<tbody>{rows}</tbody></table></div>"
        )
        table += pager
        if csrf:
            key = form_revision((scope, borrower.casefold(), checkin))
            initial = ",".join(str(m.number) for m in lent) if chosen else ""
            table = post_form(
                "/manage/loans",
                csrf,
                _hidden(borrower)
                + file_mark(service.file_revision)
                + f"<div style='flex-basis:100%;min-width:0'>{table}</div>"
                + _group_boxes()
                + "<button name='action' value='in'>Check in selected movies</button>",
                attributes=f"id='loan-checkin' data-selection='{key}' data-initial='{initial}'",
            )
        body += table
    else:
        body += (
            "<p>No selected movies are on loan.</p>" if chosen else "<p>No movies are on loan.</p>"
        )
    body += "</section></div>"
    if csrf:
        picker = _movie_picker(service, state)
        body += _edit_forms(
            csrf,
            counts,
            borrower,
            ",".join(map(str, reviewed or [])) if numbers.startswith("review-") else numbers,
            file_mark(service.file_revision),
            picker,
            form_revision((scope, numbers)),
            reviewed=numbers.startswith("review-"),
        )
    return f"<div id='loan-workspace' data-max='{web_batch.MAX_MATCHES}'>{body}</div><p><a href='/loan-history'>Loan history</a></p>"


def _edit_forms(
    csrf: str,
    counts: list[tuple[str, int]],
    borrower: str,
    numbers: str,
    mark: str,
    picker: str,
    key: str,
    *,
    reviewed: bool,
) -> str:
    options = "".join(f"<option value='{html.escape(name, quote=True)}'>" for name, _ in counts)
    check_out = post_form(
        "/manage/loans",
        csrf,
        _hidden(borrower)
        + mark
        + text_input("numbers", "Movie numbers, such as 1, 4, 7", numbers)
        + text_input("borrower", "Borrower", borrower, suggestions="loan-borrowers")
        + f"<datalist id='loan-borrowers'>{options}</datalist>"
        + _group_boxes()
        + "<button name='action' value='out'>Check out</button>",
        attributes=f"id='loan-checkout' data-selection='{key}'"
        + (" data-reviewed" if reviewed else ""),
    )
    add = post_form(
        "/manage/loans",
        csrf,
        _hidden(borrower)
        + text_input("name", "Name")
        + "<button name='action' value='add'>Add borrower</button>",
    )
    result = f"<h2>Check out movies</h2>{picker}{check_out}<h2>Add a borrower</h2>{add}"
    count = next((n for name, n in counts if name.casefold() == borrower.casefold()), None)
    if borrower and count is not None:
        confirm = (
            f"Delete this borrower and check in {count} movies" if count else "Delete this borrower"
        )
        result += f"<h2>Delete {html.escape(borrower)}</h2>" + post_form(
            "/manage/loans",
            csrf,
            f"<input type='hidden' name='name' value='{html.escape(borrower, quote=True)}'>{mark}"
            f"<label><input type='checkbox' name='confirm' value='{count}' required> "
            f"{confirm}</label><button name='action' value='remove'>Delete borrower</button>",
        )
    return result


def change_loans(service: CatalogService, form: Mapping[str, str]) -> str:
    """Apply one change from the page. Return the address to show next."""
    action, shown = form.get("action", ""), form.get("shown", "").strip()
    groups = {
        "include_media_label": form.get("same_label") == "1",
        "include_native_number": form.get("same_number") == "1",
    }
    if action in {"out", "remove"}:
        check_file_mark(form, service.file_revision)
    packed = web_batch.packed_selection(service, form) if "picked_numbers" in form else []
    if action == "in":
        names = [name.removeprefix("in_") for name in form if name.startswith("in_")]
        if not names and not packed:
            raise ValueError("Select the movies to check in.")
        returned = packed or movie_numbers(",".join(names))
        if packed:
            available = {m.number for m in service.movies_lent_to(shown)}
            if not available.issuperset(packed):
                raise ValueError("A movie changed. Reload the page and select the movies again.")
        else:
            for number in returned:
                # A number can belong to another movie or borrower since the page was opened.
                movie = service.catalog.get(number)
                if not movie.borrower or form.get(f"in_{number}") not in {
                    "1",
                    movie_revision(movie),
                }:
                    raise ValueError(
                        "A movie changed. Reload the page and select the movies again."
                    )
        service.check_in_many(returned, **groups)
    elif action == "out":
        picks = [name.removeprefix("pick_") for name in form if name.startswith("pick_")]
        numbers = movie_numbers(",".join([form.get("numbers", ""), *picks, *map(str, packed)]))
        if len(numbers) > web_batch.MAX_MATCHES:
            raise ValueError("Too many movies selected.")
        known = {movie.number for movie in service.catalog}
        if missing := [str(number) for number in numbers if number not in known]:
            raise ValueError(f"These movies do not exist: {', '.join(missing[:10])}.")
        shown = form.get("borrower", "").strip()
        service.check_out_many(numbers, shown, **groups)
    elif action == "add":
        shown = service.add_borrower(form.get("name", ""))
    elif action == "remove":
        name = form.get("name", "").strip()
        if form.get("confirm") != str(len(service.movies_lent_to(name)) if name else ""):
            raise ValueError("Confirm the deletion. The number of loans may have changed.")
        try:
            service.remove_borrower(name, return_movies=True)
        except KeyError as error:
            raise ValueError("This borrower no longer exists.") from error
        shown = ""
    else:
        raise ValueError("Choose a loan action.")
    if shown.casefold() not in {name.casefold() for name in service.borrowers()}:
        shown = ""  # A name that is not on the list goes away with its last loan.
    return f"/loans?{urlencode({'borrower': shown})}" if shown else "/loans"


LOAN_CSS = """
.loan-columns {display:grid;grid-template-columns:minmax(14rem,1fr) minmax(0,3fr);gap:1rem}
#movie-list .loan-current td {background:var(--soft);box-shadow:inset 0 -2px var(--accent)}
#movie-list [data-loan-keys] button {margin-top:.4rem}
.loan-columns section,#movie-list {min-width:0;background:var(--paper);padding:.8rem;border:1px solid var(--line);border-radius:.6rem;scroll-margin-top:5rem}
.loan-columns h2 {margin-top:0}
.loan-columns .table-scroll,#movie-list .table-scroll {max-height:22rem}
#borrower-list nav {display:flex;gap:.45rem;flex-wrap:wrap}
#borrower-list nav a {padding:.4rem;border:1px solid var(--line);border-radius:.35rem}
#borrower-list ul {max-height:22rem;overflow:auto;list-style:none;padding:0;margin:.35rem 0}
#borrower-list li {padding:.4rem;border-bottom:1px solid var(--line);overflow-wrap:anywhere}
#borrower-list a[aria-current] {font-weight:700;text-decoration-thickness:.16rem}
.loan-columns th a,#movie-list th a {white-space:nowrap;gap:.25rem}
.loan-columns th[aria-sort],#movie-list th[aria-sort] {box-shadow:inset 0 -3px var(--accent)}
.loan-selection {display:flex;flex-wrap:wrap;gap:.5rem;align-items:center;flex-basis:100%}
.loan-selection output {font-weight:bold}
.loan-selection small {overflow-wrap:anywhere;max-height:4rem;overflow:auto}
@media(max-width:850px) {.loan-columns {grid-template-columns:minmax(0,1fr)} #borrower-list ul {max-height:9rem}}
"""

LOAN_SCRIPT = r"""
function setupLoanForms(root) {
  setupLoanGroups();
  for (const form of root.querySelectorAll("#loan-checkin,#loan-checkout")) {
    const checkout=form.id==="loan-checkout";
    const prefix=checkout?"pick_":"in_";
    const boxes=[...form.elements].filter(el=>el.type==="checkbox" && el.name.startsWith(prefix));
    const key="amc-"+form.id;
    const scope=form.dataset.selection;
    const limit=Number(root.dataset.max);
    // The catalog revision guards every ID, including those outside the current page.
    let ids=(form.dataset.initial||"").split(",");
    if (checkout && form.hasAttribute("data-reviewed")) {
      const field=form.elements.numbers;
      ids=field.defaultValue.split(",");
      if (field.value===field.defaultValue) field.value="";
      field.defaultValue="";
    }
    try {
      const saved=JSON.parse(sessionStorage.getItem(key)||"null");
      if (saved?.scope===scope && Array.isArray(saved.ids)) ids=saved.ids;
    } catch { /* Single page forms work with storage blocked. */ }
    const selected=new Set(ids.filter(id=>/^\d{1,10}$/.test(id)).slice(0,limit));
    const id=box=>box.name.slice(prefix.length);
    const bar=document.createElement("div");
    bar.className="loan-selection";
    const count=document.createElement("output");
    const numbers=document.createElement("small");
    const clear=desktopButton(say("Select none"),()=>{selected.clear();sync();});
    const page=desktopButton(say("Select page"),()=>{
      const next=new Set([...selected,...boxes.map(id)]);
      if (next.size>limit) alert(say("Select up to {count} movies at once.",{count:limit}));
      else for (const number of next) selected.add(number);
      sync();
    });
    bar.append(count,page,clear,numbers);
    form.querySelector("[name=same_label]").closest("label").before(bar);
    function sync() {
      let hidden=selected.size;
      for (const box of boxes) {
        box.checked=selected.has(id(box));
        if (box.checked) hidden--;
      }
      count.textContent=say("{count} selected",{count:selected.size})+
        (hidden?" · "+say("{count} out of view",{count:hidden}):"");
      numbers.textContent=[...selected].map(n=>"#"+n).join(", ");
      page.disabled=boxes.every(box=>box.checked);
      clear.disabled=!selected.size;
      if (!checkout) form.querySelector("button[value=in]").disabled=!selected.size;
      try {
        sessionStorage.setItem(key,JSON.stringify({scope,ids:[...selected]}));
      } catch { /* Single page forms work with storage blocked. */ }
    }
    for (const box of boxes) box.addEventListener("change",()=>{
      if (!box.checked) selected.delete(id(box));
      else if (selected.size<limit) selected.add(id(box));
      else alert(say("Select up to {count} movies at once.",{count:limit}));
      sync();
    });
    form.addEventListener("formdata",event=>{
      for (const box of boxes) event.formData.delete(box.name);
      if (selected.size) event.formData.set("picked_numbers",[...selected].join(","));
    });
    sync();
  }
  // Typed borrower names and numbers stay in memory while this page is open.
  // Refresh only the workspace when a draft would be lost to a GET navigation.
  const checkout=root.querySelector("#loan-checkout");
  if (!checkout) return;
  const fields=checkout.elements;
  const dirty=()=>[fields.borrower,fields.numbers].some(input=>input.value!==input.defaultValue);
  async function visit(url,pickBorrower,step=0) {
    if (root.inert) return;
    root.inert=true;
    root.setAttribute("aria-busy","true");
    try {
      const response=await fetch(url,{redirect:"error"});
      if (!response.ok) throw Error();
      const doc=new DOMParser().parseFromString(await response.text(),"text/html");
      const next=doc.querySelector("#loan-workspace");
      const fresh=next?.querySelector("#loan-checkout")?.elements;
      if (!fresh || fresh.csrf.value!==fields.csrf.value ||
          fresh.catalog_revision.value!==fields.catalog_revision.value) throw Error();
      if (!pickBorrower) fresh.borrower.value=fields.borrower.value;
      fresh.numbers.value=fields.numbers.value;
      if (root.querySelector("#movie-list").open) next.querySelector("#movie-list").open=true;
      root.replaceWith(next);
      setupLoanForms(next);
      history.replaceState(null,"",url);
      const target=next.querySelector(url.hash==="#movie-list"?"#movie-list":
        url.hash==="#borrower-list"?"#borrower-list":"#loan-list");
      target.tabIndex=-1;
      target.focus();
      if (step) target.focusMatch(step>0 ? 0 : -1);
    } catch {
      root.inert=false;
      root.removeAttribute("aria-busy");
      alert(say("Could not save changes"));
    }
  }
  root.addEventListener("click",event=>{
    const link=event.target.closest("a");
    if (!link || link.pathname!=="/loans" || event.defaultPrevented || event.ctrlKey ||
        event.metaKey || event.shiftKey || event.altKey || !dirty()) return;
    event.preventDefault();
    visit(new URL(link.href),!!link.closest("li,tbody"));
  });
  const picker=root.querySelector("#movie-list");
  const search=picker.querySelector("form");
  const query=search.elements.find;
  const borrower=picker.querySelector("[data-get-borrower]");
  const rows=[...picker.querySelectorAll("tbody tr")];
  const title=row=>row.querySelector("a");
  let current=-1;
  function mark(row) {
    rows[current]?.classList.remove("loan-current");
    current=rows.indexOf(row);
    row.classList.add("loan-current");
    borrower.disabled=!row.lastElementChild.querySelector("a");
  }
  picker.addEventListener("focusin",event=>{
    const row=event.target.closest("tbody tr");
    if (row) mark(row);
  });
  picker.addEventListener("click",event=>{
    const row=event.target.closest("tbody tr");
    if (row) mark(row);
  });
  borrower.onclick=()=>{
    const link=rows[current]?.lastElementChild.querySelector("a");
    if (link) visit(new URL(link.href),!dirty());
  };
  function focusMatch(index) {
    if (!rows.length) {
      query.focus();
      picker.querySelector("output").textContent=say("No matches");
      return;
    }
    const row=rows[index<0 ? rows.length-1 : index];
    title(row).focus();
    row.scrollIntoView({block:"nearest"});
  }
  function cycle(step) {
    picker.open=true;
    const index=current<0 ? (step>0 ? 0 : rows.length-1) : current+step;
    const changed=query.value!==query.defaultValue;
    if (!changed && rows[index]) return focusMatch(index);
    const url=new URL(search.action);
    url.search=new URLSearchParams(new FormData(search));
    const total=Number(picker.dataset.pages);
    if (!changed && total<=1) return focusMatch(step>0 ? 0 : -1);
    const position=Number(picker.dataset.page);
    const target=changed ? (step>0 ? 1 : 99999999) : (position-1+step+total)%total+1;
    url.searchParams.set("movie_page",String(target));
    visit(url,false,step);
  }
  picker.focusMatch=focusMatch;
  picker.resetMatch=()=>{
    rows[current]?.classList.remove("loan-current");
    current=-1;
    borrower.disabled=true;
  };
  for (const button of picker.querySelectorAll("[data-find-step]")) {
    button.onclick=()=>cycle(Number(button.dataset.findStep));
  }
  picker.querySelector("[data-loan-keys]").hidden=false;

  search.addEventListener("submit",event=>{
    if (!dirty()) return;
    event.preventDefault();
    const url=new URL(search.action);
    url.search=new URLSearchParams(new FormData(search));
    visit(url,false);
  });
}
const loanRoot=document.querySelector("#loan-workspace");
if (loanRoot) {
  setupLoanForms(loanRoot);
  document.addEventListener("keydown",event=>{
    const picker=document.getElementById("movie-list");
    if (!picker || event.defaultPrevented || event.altKey || document.querySelector("dialog:modal")) return;
    const key=event.key.toLowerCase();
    if ((event.ctrlKey||event.metaKey) && key==="f" && !event.shiftKey) {
      event.preventDefault();
      picker.open=true;
      const query=picker.querySelector("[name=find]");
      picker.resetMatch();
      query.focus();
      query.select();
    } else if (key==="f3" && !event.ctrlKey && !event.metaKey) {
      event.preventDefault();
      picker.querySelector(event.shiftKey?"[data-find-step='-1']":"[data-find-step='1']").click();
    } else if (event.ctrlKey && key==="g" && !event.shiftKey && picker.open) {
      const button=picker.querySelector("[data-get-borrower]");
      if (!button.disabled) {event.preventDefault();button.click();}
    }
  });
}
"""
