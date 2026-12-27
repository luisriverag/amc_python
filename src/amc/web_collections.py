"""Editor-only activity lists, personal collection profiles and reports."""

from __future__ import annotations

from collections import Counter
from datetime import date
from urllib.parse import parse_qsl, urlencode

from . import web_html as html
from .application import CatalogService
from .catalog import Catalog
from .identity import activity, matches
from .insights import FIELDS, REPORTS, report
from .title_display import shown_title
from .web_edit import check_file_mark, post_form, text_input

_COLLECTIONS = "/manage/collections"
_INSIGHTS = "/manage/insights"
_FLAGS = {"favorite": "Favorites", "watchlist": "Watchlist", "wishlist": "Wishlist"}
_RULES = {
    "": "All movies",
    **_FLAGS,
    "unwatched": "Unwatched",
    "views": "Watched",
    "rewatched": "Rewatched",
    "due": "Loans with dates",
    "overdue": "Overdue",
}
_SIZE = 50


def _selector(name: str, label: str, choices: dict[str, str], selected: str) -> str:
    options = "".join(
        f"<option value='{key}'{' selected' if selected == key else ''}>{html.shown(value)}</option>"
        for key, value in choices.items()
    )
    return f"<label>{html.shown(label)} <select name='{name}'>{options}</select></label>"


def _page(total: int, params: dict[str, str], path: str) -> tuple[slice, str]:
    last = max(1, (total + _SIZE - 1) // _SIZE)
    page = max(1, min(last, int(params.get("part", "1"))))
    links = []
    for target, label in [(page - 1, "Previous"), (page + 1, "Next")]:
        if 1 <= target <= last:
            query = html.escape(urlencode({**params, "part": str(target)}))
            links.append(f"<a href='{path}?{query}'>{html.shown(label)}</a>")
    return slice(
        (page - 1) * _SIZE, page * _SIZE
    ), f"<p>{page} / {last} · {total} {' '.join(links)}</p>"


def _filters(params: dict[str, str]) -> dict[str, str]:
    if params.get("number"):
        return {"number": str(int(params["number"]))}
    if params.get("rule", "") not in _RULES:
        raise ValueError("Unknown activity")
    return {key: params[key] for key in ("rule", "search", "part") if params.get(key)}


def collections_page(catalog: Catalog, query: str, csrf: str, mark: str) -> str:
    params = _filters(dict(parse_qsl(query)))
    rule = params.get("rule", "")
    search = params.get("search", "")
    body = (
        f"<form action='{_COLLECTIONS}' class='editor-form'>"
        + _selector("rule", "Smart Collections", _RULES, rule)
        + text_input("search", "Search", search, kind="search")
        + "<button>Show results</button></form>"
        + f"<p><a href='{_INSIGHTS}'>Collection Insights</a></p>"
    )
    single = "number" in params
    movies = (
        [catalog.get(int(params["number"]))]
        if single
        else [
            movie
            for movie in catalog
            if (not rule or matches(catalog.metadata, movie.number, rule))
            and (not search or search.casefold() in shown_title(movie).casefold())
        ]
    )
    if not movies:
        return body + "<p>No movies to display</p>"
    years = Counter(
        day[:4]
        for movie in movies
        for day in activity(catalog.metadata, movie.number).get("views", [])
    )
    if years:
        body += (
            "<p><strong>Views by year</strong> "
            + " · ".join(
                f"{html.escape(year)} ({years[year]})" for year in sorted(years, reverse=True)
            )
            + "</p>"
        )
    window, pager = _page(len(movies), params, _COLLECTIONS)
    rows = []
    for movie in movies[window]:
        n = movie.number
        data = activity(catalog.metadata, n)
        flags = " · ".join(html.shown(label) for key, label in _FLAGS.items() if data.get(key))
        views = [html.escape(day) for day in sorted(data.get("views", []), reverse=True)]
        history = (
            f"<details><summary>{len(views)} · {views[0]}</summary>{', '.join(views)}</details>"
            if views
            else "0"
        )
        due = html.escape(data.get("due", ""))
        if matches(catalog.metadata, n, "overdue"):
            due += " <strong>Overdue</strong>"
        rows.append(
            f"<tr><td><label><input type='checkbox' name='pick_{n}' value='1'{' checked' if single else ''}>"
            f"#{n} {html.escape(shown_title(movie))}</label></td><td>{flags}</td><td>{history}</td>"
            f"<td>{html.escape(movie.borrower or '')} {due}</td>"
            f"<td><a href='/movie/{n}'>Movie</a> · <a href='{_INSIGHTS}?number={n}'>Collection details</a></td></tr>"
        )
    context = "".join(
        f"<input type='hidden' name='{key}' value='{html.escape(value)}'>"
        for key, value in params.items()
    )
    table = (
        "<div class='table-scroll'><table><thead><tr><th>Movie</th><th>Smart Collections</th>"
        "<th>Viewing history</th><th>Loan due date</th><th>Collection details</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )
    # Pressing Enter in a date field must not implicitly toggle favorites.
    controls = (
        "<button hidden disabled></button>"
        "<p>Changes enable persistent IDs in this catalog.</p>"
        "<button name='action' value='favorite'>Toggle favorite</button>"
        "<button name='action' value='watchlist'>Toggle watchlist</button>"
        "<button name='action' value='wishlist'>Toggle wishlist</button>"
        "<fieldset><legend>Viewing history</legend>"
        + text_input("viewing", "Viewing date", date.today().isoformat(), kind="date")
        + "<button name='action' value='view'>Log viewing</button></fieldset>"
        "<fieldset><legend>Loans with dates</legend>"
        + text_input("due_date", "Loan due date", kind="date")
        + "<button name='action' value='due'>Set due date</button>"
        "<button name='action' value='clear_due'>Clear due date</button></fieldset>"
    )
    return body + pager + post_form(_COLLECTIONS, csrf, mark + context + table + controls)


def insights_page(catalog: Catalog, query: str, csrf: str, mark: str) -> str:
    params = dict(parse_qsl(query))
    field = params.get("report", "Decade")
    if field not in REPORTS:
        raise ValueError("Unknown report")
    if params.get("number"):
        movie = catalog.get(int(params["number"]))
        n = movie.number
        profile = activity(catalog.metadata, n).get("profile", {})
        kinds = {"Review": "textarea", "Acquired": "date"}
        fields = "".join(
            text_input(f"profile_{key}", key, profile.get(key, ""), kind=kinds.get(key, "text"))
            for key in FIELDS
        )
        body = (
            f"<h2><a href='/movie/{n}'>#{n} {html.escape(shown_title(movie))}</a></h2>"
            f"<p><a href='{_INSIGHTS}?report={html.escape(field)}'>Collection Insights</a> · "
            f"<a href='{_COLLECTIONS}?number={n}'>Smart Collections</a></p>"
            "<p>Use the same Edition for linked copies. Saving enables persistent IDs.</p>"
        )
        return body + post_form(
            _INSIGHTS,
            csrf,
            mark + f"<input type='hidden' name='number' value='{n}'>"
            f"<input type='hidden' name='report' value='{html.escape(field)}'>"
            + fields
            + "<button>Save</button>",
            attributes="class='editor-form'",
        )
    groups, totals = report(catalog, field)
    body = (
        f"<form action='{_INSIGHTS}' class='editor-form'>"
        + _selector("report", "Report", {key: key for key in REPORTS}, field)
        + "<button>Show results</button></form>"
        f"<p><a href='{_COLLECTIONS}'>Smart Collections</a></p>"
        f"<form action='{_INSIGHTS}'>"
        + text_input("number", "Movie number", inputmode="numeric")
        + "<button>Collection details</button></form>"
    )
    for key, amount in sorted(totals.items()):
        label, currency = key.split()
        body += f"<p><strong>{html.shown(label)}</strong> {amount:.2f} {html.escape(currency)}</p>"
    if not groups:
        return body + "<p>No movies to display</p>"
    items = list(groups.items())
    paging = {"report": field, "part": params.get("part", "1")}
    if params.get("group_index"):
        index = int(params["group_index"])
        if not 1 <= index <= len(items):
            raise ValueError("Unknown report")
        label, numbers = items[index - 1]
        paging["group_index"] = str(index)
        window, pager = _page(len(numbers), paging, _INSIGHTS)
        links = _movie_links(catalog, field, numbers[window])
        return body + f"<h2>{html.escape(label)}</h2>{pager}<ul>{links}</ul>"
    window, pager = _page(len(items), paging, _INSIGHTS)
    body += pager
    for index, (label, numbers) in enumerate(items[window], start=window.start + 1):
        title = html.escape(label)
        if not numbers:
            body += f"<p>{title}</p>"
        elif len(numbers) > _SIZE:
            query = html.escape(urlencode({"report": field, "group_index": index}))
            body += f"<p><a href='{_INSIGHTS}?{query}'>{title} ({len(numbers)})</a></p>"
        else:
            links = _movie_links(catalog, field, numbers)
            body += (
                f"<details><summary>{title} ({len(numbers)})</summary><ul>{links}</ul></details>"
            )
    return body


def _movie_links(catalog: Catalog, field: str, numbers: list[int]) -> str:
    return "".join(
        f"<li><a href='{_INSIGHTS}?number={n}&amp;report={html.escape(field)}'>"
        f"#{n} {html.escape(shown_title(catalog.get(n)))}</a></li>"
        for n in numbers
    )


def save(service: CatalogService, path: str, form: dict[str, str]) -> str:
    check_file_mark({"catalog_revision": form.get("catalog_revision", "")}, service.file_revision)
    if path == _INSIGHTS:
        n = int(form.get("number", ""))
        field = form.get("report", "Decade")
        if field not in REPORTS or not all("profile_" + key in form for key in FIELDS):
            raise ValueError("Invalid collection details")
        service.set_profile(n, {key: form["profile_" + key] for key in FIELDS})
        return path + "?" + urlencode({"number": n, "report": field})
    params = _filters(form)
    numbers = [
        int(key[5:]) for key, value in form.items() if key.startswith("pick_") and value == "1"
    ]
    if "number" in params and numbers != [int(params["number"])]:
        raise ValueError("Select movies first.")
    action = form.get("action", "")
    value = ""
    if action in ("view", "due"):
        value = form.get("viewing" if action == "view" else "due_date", "")
        if not value:
            raise ValueError("Enter a date.")
    if action == "clear_due":
        action = "due"
    service.record_activity(numbers, action, value)
    return path + ("?" + urlencode(params) if params else "")
