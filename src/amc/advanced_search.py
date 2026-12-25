"""Search a catalog with an expression such as ``[Year] >= 2000 and [Director] <-- "Scott"``.

This module knows the fields of movies. ``expression.py`` reads and runs the language, and
``expression_help.py`` has the lists that people see.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable
from datetime import date
from typing import Any, NamedTuple

from .custom_fields import CustomField, CustomFieldReader, custom_field_definitions
from .expression import Context, Field, Run, close_name, parse
from .expression_help import SEARCH_EXAMPLE as SEARCH_EXAMPLE
from .expression_help import SEARCH_OPERATORS as SEARCH_OPERATORS
from .expression_help import insertion_point as insertion_point
from .expression_values import BLANK, Value, read_day
from .identity import KEY as IDENTITY_KEY
from .insights import FIELDS as PROFILE_FIELDS
from .loans import METADATA_KEY as LOANS_KEY
from .model import _OPTIONAL_INTEGER_FIELDS, _OPTIONAL_NUMBER_FIELDS, Movie
from .presentation import PICTURE_STATUS, picture_status
from .supplementary import EXTRA_DETAILS, extra_picture, supplementary_rows
from .title_display import search_title

Predicate = Callable[[Movie], bool]


class FieldName(NamedTuple):
    """A field for the lists in the help. *group* is empty, Custom, Extras or Collection."""

    label: str
    tag: str
    group: str = ""


def field_tag(name: str) -> str:
    """Return the tag of a movie field as AMC writes it, such as OriginalTitle."""
    return {"url": "URL", "file_size": "Size", "media_count": "Disks"}.get(
        name, name.title().replace("_", "")
    )


def search_fields(metadata: dict[str, object]) -> list[tuple[str, str]]:
    """Return the name and tag of each stored movie field, such as [Year]."""
    movie = sorted(
        ("URL" if name == "url" else name.replace("_", " ").capitalize(), f"[{field_tag(name)}]")
        for name in Movie.__dataclass_fields__
        if name != "extras"
    )
    taken = {tag.casefold() for _, tag in movie}
    custom = {f"[{item.tag}]": item.label for item in custom_field_definitions(metadata)}
    return [*movie, *((name, tag) for tag, name in custom.items() if tag.casefold() not in taken)]


# --- Fields of the movie itself ---------------------------------------------------------------

_MOVIE_FIELDS = {
    **{name.replace("_", ""): name for name in Movie.__dataclass_fields__ if name != "extras"},
    "dateadded": "date",
    "formattedtitle": "shown_title",
    "size": "file_size",
    "disks": "media_count",
}
# AMC keeps these as text. A size can be 700+699, and a frame rate 23,976.
_KEPT_TEXTS = {
    "file_size": ("native_file_size_text", "xml_file_size_text"),
    "framerate": ("native_framerate_text", "xml_framerate_text"),
}


def _movie_field(name: str) -> Field:
    if name == "shown_title":
        return Field(lambda context: search_title(context.movie), "s")
    if name == "title":
        return Field(
            lambda context: (
                context.movie.title
                or context.movie.translated_title
                or context.movie.original_title
            ),
            "s",
        )
    if name == "checked":
        return Field(lambda context: context.movie.checked, "b")
    if name in _KEPT_TEXTS:
        keys = _KEPT_TEXTS[name]

        def kept(context: Context) -> Value:
            movie = context.movie
            value = getattr(movie, name)
            if value is not None:
                return value
            return next((str(text) for key in keys if (text := movie.extras.get(key))), None)

        return Field(kept, "ns")
    if name in {"date", "date_watched"}:

        def day(context: Context) -> Value:
            text = getattr(context.movie, name)
            return read_day(text) or text if text else ""

        return Field(day, "ds")
    kinds = "n" if name in {*_OPTIONAL_INTEGER_FIELDS, *_OPTIONAL_NUMBER_FIELDS, "number"} else "s"
    return Field(lambda context: getattr(context.movie, name), kinds)


# --- Custom fields ----------------------------------------------------------------------------

_REAL_KINDS = {"ftReal", "ftReal1", "ftReal2"}


def _custom_value(field: CustomField) -> Value:
    if not field.value:
        return BLANK if field.kind == "ftInteger" or field.kind in _REAL_KINDS else ""
    try:
        if field.kind == "ftInteger":
            return int(field.value)
        if field.kind in _REAL_KINDS:
            return float(field.value.replace(",", "."))
    except ValueError:
        return field.value
    if field.kind == "ftBoolean" and field.value.casefold() in {"true", "false"}:
        return field.value.casefold() == "true"
    if field.kind == "ftDate":
        return read_day(field.value) or field.value
    return field.value


def _custom_field(metadata: dict[str, object], tag: str, kind: str) -> Field:
    def value(context: Context) -> Value:
        reader = context.data.get("custom")
        if reader is None:
            reader = context.data["custom"] = CustomFieldReader(metadata)
        field = reader.field(context.movie, tag)
        return "" if field is None else _custom_value(field)

    kinds = {"ftInteger": "ns", "ftBoolean": "bs", "ftDate": "ds"}.get(kind, "s")
    return Field(value, "ns" if kind in _REAL_KINDS else kinds)


# --- Extras -----------------------------------------------------------------------------------

_EXTRA_LABELS = {
    "ENumber": "Number",
    "EChecked": "Checked",
    "ETag": "Tag",
    "ETitle": "Title",
    "ECategory": "Category",
    "EURL": "URL",
    "EDescription": "Description",
    "EComments": "Comments",
    "ECreatedBy": "Created by",
    "EPictureStatus": "Picture status",
    "EPicture": "Picture",
}
_EXTRA_TEXTS = {
    "etitle": "title",
    "edescription": "description",
    "epicture": "picture",
    **{tag.casefold(): key for key, (tag, _label) in EXTRA_DETAILS.items()},
}


def _rows(movie: Movie) -> list[tuple[int, Any]]:
    return list(enumerate(supplementary_rows(movie), 1))


def _extra_field(tag: str, catalog_name: str) -> Field | None:
    if tag == "enumber":
        return Field(lambda context: context.row[0], "n", row=True)
    if tag == "echecked":
        return Field(lambda context: context.row[1].checked, "b", row=True)
    if tag == "epicturestatus":

        def status(context: Context) -> Value:
            row = context.row[1]
            embedded = extra_picture(context.movie, row).extras.get("native_picture_base64")
            return PICTURE_STATUS[picture_status(embedded, row.picture, catalog_name)]

        return Field(status, "s", row=True)
    if name := _EXTRA_TEXTS.get(tag):
        return Field(lambda context: getattr(context.row[1], name), "s", row=True)
    return None


# --- Values about a movie ---------------------------------------------------------------------


def _activity(metadata: dict[str, object], context: Context) -> dict[str, Any]:
    """Return favorites, viewings and collection details. Readers' catalogs do not have them."""
    records = context.data.get("activity")
    if records is None:
        entry = metadata.get(IDENTITY_KEY)
        ids = entry.get("ids") if isinstance(entry, dict) else None
        stored = entry.get("activity") if isinstance(entry, dict) else None
        records = context.data["activity"] = (
            {number: stored.get(key) for number, key in ids.items()}
            if isinstance(ids, dict) and isinstance(stored, dict)
            else {}
        )
    found = records.get(str(context.movie.number))
    return found if isinstance(found, dict) else {}


def _collection_fields(metadata: dict[str, object], catalog_name: str) -> dict[str, Field]:
    def about(read: Callable[[dict[str, Any]], Value], kinds: str) -> Field:
        return Field(lambda context: read(_activity(metadata, context)), kinds)

    def flag(name: str) -> Field:
        return about(lambda data: bool(data.get(name)), "b")

    def profile(name: str) -> Field:
        def read(data: dict[str, Any]) -> Value:
            text = str((data.get("profile") or {}).get(name) or "")
            if name in {"Price", "Value", "Installment"}:
                try:
                    return (int if name == "Installment" else float)(text) if text else None
                except ValueError:
                    return text
            return read_day(text) or text if name == "Acquired" else text

        kinds = {"Price": "n", "Value": "n", "Installment": "n", "Acquired": "ds"}
        return about(read, kinds.get(name, "s"))

    def loans(context: Context) -> Value:
        counts = context.data.get("loans")
        if counts is None:
            events = metadata.get(LOANS_KEY)
            counts = context.data["loans"] = Counter(
                event.get("movie_number")
                for event in (events if isinstance(events, list) else ())
                if isinstance(event, dict) and event.get("action") == "out"
            )
        return counts[context.movie.number]

    def status(context: Context) -> Value:
        movie = context.movie
        embedded = movie.extras.get("native_picture_base64")
        return PICTURE_STATUS[picture_status(embedded, movie.picture, catalog_name)]

    def views(data: dict[str, Any]) -> list[str]:
        return data.get("views") or []

    def overdue(data: dict[str, Any]) -> bool:
        return bool(data.get("due")) and data["due"] < date.today().isoformat()

    return {
        "nbextras": Field(lambda context: len(context.rows()), "n"),
        "picturestatus": Field(status, "s"),
        "haspicture": Field(
            lambda context: bool(
                context.movie.picture or context.movie.extras.get("native_picture_base64")
            ),
            "b",
        ),
        "loaned": Field(lambda context: bool(context.movie.borrower), "b"),
        "loancount": Field(loans, "n"),
        "favorite": flag("favorite"),
        "watchlist": flag("watchlist"),
        "wishlist": flag("wishlist"),
        "viewings": about(lambda data: len(views(data)), "n"),
        "lastviewed": about(lambda data: read_day(max(views(data), default="")) or "", "ds"),
        "duedate": about(lambda data: read_day(data.get("due") or "") or "", "ds"),
        "overdue": about(overdue, "b"),
        **{name.casefold().replace(" ", ""): profile(name) for name in PROFILE_FIELDS},
    }


_ABOUT_LABELS = {
    "NbExtras": "Number of Extras",
    "PictureStatus": "Picture status",
    "HasPicture": "Has a picture",
    "Loaned": "On loan",
    "LoanCount": "Number of loans",
}
_COLLECTION_LABELS = {
    "Favorite": "Favorite",
    "Watchlist": "Watchlist",
    "Wishlist": "Wishlist",
    "Viewings": "Number of viewings",
    "LastViewed": "Last viewing",
    "DueDate": "Loan due date",
    "Overdue": "Overdue",
    **{name.title().replace(" ", ""): name for name in PROFILE_FIELDS},
}


def expression_fields(metadata: dict[str, object]) -> list[FieldName]:
    """Return every field that an expression can use.

    A catalog can have a custom field with the name of a field of the program, such as Favorite.
    Then [Favorite] is the custom field, as it was before, and [@Favorite] is the other one.
    """
    custom = {
        item.tag.casefold(): FieldName(item.label, f"[{item.tag}]", "Custom")
        for item in custom_field_definitions(metadata)
        if item.tag.casefold().replace("_", "") not in _MOVIE_FIELDS
    }

    def free(labels: dict[str, str], group: str = "") -> list[FieldName]:
        return [
            FieldName(label, f"[{'@' * (tag.casefold() in custom)}{tag}]", group)
            for tag, label in labels.items()
        ]

    stored = {f"[{item.tag}]" for item in custom_field_definitions(metadata)}
    movie = [
        FieldName(label, tag)
        for label, tag in search_fields(metadata)
        if tag not in stored or tag[1:-1].casefold() not in custom
    ]
    return [
        *sorted([*movie, *free(_ABOUT_LABELS)], key=lambda item: item.label.casefold()),
        *custom.values(),
        *free(_EXTRA_LABELS, "Extras"),
        *free(_COLLECTION_LABELS, "Collection"),
    ]


class Search:
    """A compiled expression. Call it with one movie, or use :meth:`filter` for many.

    It keeps the metadata it was made with. Make a new one after a change of the catalog.
    """

    def __init__(
        self, expression: str, metadata: dict[str, object], *, catalog_name: str = ""
    ) -> None:
        self.expression = expression.strip()
        self.metadata = metadata
        self.catalog_name = catalog_name
        tags = {
            item.tag.casefold(): (item.tag, item.kind)
            for item in custom_field_definitions(metadata)
        }
        added = _collection_fields(metadata, catalog_name)

        def find(name: str) -> Field | None:
            key = name.casefold()
            short = key.replace("_", "").replace(" ", "")
            if known := _MOVIE_FIELDS.get(short):
                return _movie_field(known)
            if key in tags:
                return _custom_field(metadata, *tags[key])
            short = short.removeprefix("@")
            return added.get(short) or _extra_field(short, catalog_name)

        def suggest(name: str) -> str:
            return close_name(name, (item.tag[1:-1] for item in expression_fields(metadata)))

        self._new = lambda: Context(find, suggest, _rows)
        self._single = self._new()
        self._single.start()
        self._test: Run = parse(self.expression, self._single)

    def __call__(self, movie: Movie) -> bool:
        self._single.start()
        self._single.show(movie)
        return self._test(self._single)

    def filter(self, movies: Iterable[Movie]) -> list[Movie]:
        """Return the movies that match. Stop with a SearchError when it takes too long."""
        context = self._new()
        context.start()
        found = []
        for movie in movies:
            context.show(movie)
            if self._test(context):
                found.append(movie)
        return found


def compile_search(
    expression: str, metadata: dict[str, object], *, catalog_name: str = ""
) -> Search:
    """Read an expression. Raise a ValueError that says what is wrong and where."""
    return Search(expression, metadata, catalog_name=catalog_name)


def search_movies(
    movies: Iterable[Movie],
    expression: str,
    metadata: dict[str, object],
    *,
    catalog_name: str = "",
) -> list[Movie]:
    """Return the movies that match an expression. Empty text matches all of them."""
    if not expression.strip():
        return list(movies)
    return compile_search(expression, metadata, catalog_name=catalog_name).filter(movies)
