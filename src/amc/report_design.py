"""Choose report columns and keep every group in the selected movie order."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field

from .custom_fields import CustomFieldReader, custom_field_definitions
from .model import Movie
from .texts import translate
from .title_display import shown_title

SLOTS = tuple(f"report_field{n}" for n in range(1, 17))
FIELDS = {
    name: name.replace("_", " ").capitalize()
    for name in (
        "title",
        "original_title",
        "translated_title",
        "year",
        "director",
        "actors",
        "producer",
        "writer",
        "composer",
        "category",
        "country",
        "length",
        "rating",
        "user_rating",
        "certification",
        "borrower",
        "media_type",
        "media_label",
        "date",
        "date_watched",
        "languages",
        "subtitles",
        "video_format",
        "audio_format",
        "resolution",
        "source",
        "url",
        "file_path",
        "media_count",
        "file_size",
        "framerate",
        "audio_bitrate",
        "video_bitrate",
        "color_tag",
        "checked",
        "description",
        "comments",
    )
}


WIDTHS = {"": "Automatic", "2": "Narrow", "3": "Medium", "5": "Wide", "7": "Very wide"}
ALIGNMENTS = {"left": "Left", "center": "Center", "right": "Right"}
ACCENTS = {"teal": "Teal", "navy": "Navy", "plum": "Plum", "black": "Black"}
COLORS = {"teal": "#176a6a", "navy": "#21487d", "plum": "#783d65", "black": "#202020"}
TYPEFACES = {"sans": "Arial", "serif": "Georgia", "mono": "Courier New"}
STYLE_SETTINGS = (
    "typeface",
    "grid_lines",
    "striped",
    "page_header",
    "page_footer",
    "page_numbers",
    "accent",
    *(key + suffix for key in SLOTS for suffix in ("_label", "_width", "_align")),
)


@dataclass(frozen=True)
class ColumnStyle:
    caption: str = ""
    weight: int = 0
    alignment: str = "left"


@dataclass(frozen=True)
class ReportStyle:
    """Validated presentation settings shared by HTML, the live sample and RTF."""

    header: str = ""
    footer: str = ""
    numbered: bool = False
    accent: str = "teal"
    styles: dict[str, ColumnStyle] = field(default_factory=dict)
    typeface: str = "sans"
    grid_lines: bool = False
    striped: bool = False

    @classmethod
    def from_form(cls, form: Mapping[str, str]) -> ReportStyle:
        accent = form.get("accent", "teal")
        typeface = form.get("typeface", "sans")
        if accent not in ACCENTS or typeface not in TYPEFACES:
            raise ValueError("Invalid report layout or format")
        styles = {}
        for slot in SLOTS:
            if key := form.get(slot):
                width = form.get(slot + "_width", "")
                alignment = form.get(slot + "_align", "left")
                if width not in WIDTHS or alignment not in ALIGNMENTS:
                    raise ValueError("Invalid report layout or format")
                styles[key] = ColumnStyle(
                    form.get(slot + "_label", "").strip()[:80], int(width or 0), alignment
                )
        return cls(
            form.get("page_header", "").strip()[:160],
            form.get("page_footer", "").strip()[:160],
            form.get("page_numbers") == "1",
            accent,
            styles,
            typeface,
            form.get("grid_lines") == "1",
            form.get("striped") == "1",
        )

    def column(self, key: str) -> ColumnStyle:
        return self.styles.get(key, ColumnStyle())

    def weights(self, keys: Iterable[str]) -> list[int]:
        automatic = {"title": 4, "year": 2}
        return [1, *(self.column(key).weight or automatic.get(key, 3) for key in keys)]

    @property
    def color(self) -> str:
        return COLORS[self.accent]

    def table_css(self, keys: list[str]) -> str:
        weights = self.weights(keys)
        css = "table{table-layout:fixed}"
        fallback = {"sans": "sans-serif", "serif": "serif", "mono": "monospace"}[self.typeface]
        css += f"body,body h1,body h2{{font-family:'{TYPEFACES[self.typeface]}',{fallback}}}"
        if self.grid_lines:
            css += "table :is(th,td),main article{border:1px solid #aeb8bf}"
        if self.striped:
            css += (
                "article:nth-of-type(even),tbody:nth-of-type(even){background:#edf2f6;"
                "print-color-adjust:exact;-webkit-print-color-adjust:exact}"
            )
        for index, key in enumerate(["number", *keys], 1):
            width = 100 * weights[index - 1] / sum(weights)
            alignment = self.column(key).alignment
            css += (
                f"table thead th:nth-child({index}){{width:{width:.3f}%}}"
                f"table tr>:nth-child({index}):not([colspan]){{text-align:{alignment}}}"
            )
        return css


@dataclass
class ReportRow:
    movie: Movie
    values: list[str]
    group: str = ""


class ReportDesign:
    def __init__(
        self,
        template: str,
        language: str,
        metadata: dict[str, object],
        columns: tuple[str, ...],
        omit: tuple[str, ...],
        group: str,
        titles: dict[str, str],
    ) -> None:
        labels = {key: translate(language, value) for key, value in FIELDS.items()}
        labels.update(titles)
        labels.update(
            {"custom:" + item.tag: item.label for item in custom_field_definitions(metadata)}
        )
        if (
            len(columns) > len(SLOTS)
            or len(columns) != len(set(columns))
            or any(key not in labels for key in columns)
            or (group and group not in labels)
        ):
            raise ValueError("Choose distinct report fields and a valid group.")
        defaults = ("title", "year", "borrower") if template == "Loans" else tuple(titles)
        keys = columns or tuple(key for key in defaults if key == "title" or key not in omit)
        self.columns = {key: labels[key] for key in keys}
        self.group = group
        self.group_title = labels.get(group, "")
        self.reader = CustomFieldReader(metadata)
        self.template = template

    def _value(self, movie: Movie, key: str) -> str:
        if key == "title":
            return shown_title(movie)
        if key.startswith("custom:"):
            return self.reader.value(movie, key[7:]) or ""
        value = getattr(movie, key)
        return "" if value is None else str(value)

    def rows(self, movies: Iterable[Movie]) -> Iterator[ReportRow]:
        """Keep first-seen group order and the sort order of movies within each group."""
        groups: dict[str, list[Movie]] = {}
        for movie in movies:
            if self.template == "Loans" and not movie.borrower:
                continue
            label = self._value(movie, self.group).strip() if self.group else ""
            groups.setdefault(label, []).append(movie)
        for label, members in groups.items():
            caption = f"{self.group_title} · {label or '—'} ({len(members)})" if self.group else ""
            for movie in members:
                yield ReportRow(movie, [self._value(movie, key) for key in self.columns], caption)
                caption = ""
