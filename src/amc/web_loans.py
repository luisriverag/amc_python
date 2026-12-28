"""The Loans page of the web server."""

from __future__ import annotations

from collections.abc import Mapping
from urllib.parse import urlencode

from . import web_html as html
from .application import CatalogService
from .model import Movie
from .title_display import shown_title
from .web_edit import check_file_mark, file_mark, movie_revision, post_form, text_input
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


def loans_page(
    service: CatalogService,
    *,
    csrf: str = "",
    borrower: str = "",
    numbers: str = "",
    checkin: str = "",
) -> str:
    """Show who has what. Editors also get the forms that change it."""
    counts = service.borrower_counts()
    lent = service.movies_lent_to(borrower)
    chosen = set(checkin.split(",")) if csrf and checkin else set()
    if chosen:
        lent = [movie for movie in lent if str(movie.number) in chosen]
    everyone = f"<a href='/loans'>Everyone</a> ({sum(count for _, count in counts)})"
    names = "".join(
        f"<li><a href='/loans?{html.escape(urlencode({'borrower': name}), quote=True)}'"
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
        f"<td>{html.escape(movie.media_label)}</td><td>{html.escape(movie.borrower)}</td></tr>"
        for movie in lent[:_ROWS]
    )
    heading = f"On loan to {html.escape(borrower)}" if borrower else "On loan"
    if chosen:
        heading = "Selected movies on loan"
    body = f"<h2>Borrowers</h2><ul><li>{everyone}</li>{names}</ul><h2>{heading}</h2>"
    if rows:
        first = "<th scope='col'>Return</th>" if csrf else ""
        table = (
            f"<div class='table-scroll'><table><caption class='sr-only'>{heading}</caption>"
            f"<thead><tr>{first}<th scope='col'>#</th><th scope='col'>Movie</th>"
            "<th scope='col'>Media label</th><th scope='col'>Borrower</th></tr></thead>"
            f"<tbody>{rows}</tbody></table></div>"
        )
        if len(lent) > _ROWS:
            table += (
                f"<p>The first {_ROWS} of {len(lent)} loans. Choose a borrower to see less.</p>"
            )
        if csrf:
            table = post_form(
                "/manage/loans",
                csrf,
                _hidden(borrower)
                + f"<div style='flex-basis:100%;min-width:0'>{table}</div>"
                + _group_boxes()
                + "<button name='action' value='in'>Check in selected movies</button>",
            )
        body += table
    else:
        body += (
            "<p>No selected movies are on loan.</p>" if chosen else "<p>No movies are on loan.</p>"
        )
    if csrf:
        body += _edit_forms(csrf, counts, borrower, numbers, file_mark(service.file_revision))
    return body + "<p><a href='/loan-history'>Loan history</a></p>"


def _edit_forms(
    csrf: str, counts: list[tuple[str, int]], borrower: str, numbers: str, mark: str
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
    )
    add = post_form(
        "/manage/loans",
        csrf,
        _hidden(borrower)
        + text_input("name", "Name")
        + "<button name='action' value='add'>Add borrower</button>",
    )
    result = f"<h2>Check out movies</h2>{check_out}<h2>Add a borrower</h2>{add}"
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
    if action == "in":
        names = [name.removeprefix("in_") for name in form if name.startswith("in_")]
        if not names:
            raise ValueError("Select the movies to check in.")
        returned = movie_numbers(",".join(names))
        shown_as = {movie.number: movie_revision(movie) for movie in service.movies_lent_to("")}
        for number in returned:
            # A number can belong to another movie or borrower since the page was opened.
            if form.get(f"in_{number}") not in {"1", shown_as.get(number)}:
                raise ValueError("A movie changed. Reload the page and select the movies again.")
        service.check_in_many(returned, **groups)
    elif action == "out":
        numbers = movie_numbers(form.get("numbers", ""))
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
