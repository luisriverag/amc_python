"""Pages and form values of the browser Script Manager."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Collection, Sequence
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlencode

from . import web_html as html
from . import web_picture_settings
from .model import Movie
from .picture_tools import PictureResult
from .script_choices import Choice, keep_choices, keep_previews, script_choices
from .script_pictures import apply_previews
from .script_properties import (
    ENTRY_LIMIT,
    FLAG_PROPERTIES,
    MULTILINE_PROPERTIES,
    NO_LANGUAGE,
    TEXT_PROPERTIES,
    choices_text,
    edit_properties,
    language_names,
    make_option,
    make_parameter,
    read_script,
    rewrite_script_header,
    show_text,
    speaks,
)
from .script_runtime import (
    _pinned_units,
    decode_script_source,
    save_catalog_script,
)
from .scripts import ScriptInfo, ScriptMergePreview, script_metadata, sensitive_parameter
from .web_edit import post_form, suggestion_lists, text_input

if TYPE_CHECKING:
    from .application import CatalogService

BLANK_ROWS = 2
_SHOWN = 1200


def language_label(name: str) -> str:
    """Return the escaped name of a script language."""
    return html.shown("Not stated") if name == NO_LANGUAGE else html.escape(name)


def browse_forms(
    scripts: dict[str, Path],
    selected: str,
    numbers: str,
    wanted: str,
    kept_values: dict[str, str],
    languages: dict[Path, tuple[str, ...]],
) -> str:
    """Return the language filter and the script list. Only listed languages filter."""
    names = language_names(languages.values())
    wanted = next((name for name in names if name.casefold() == wanted.casefold()), "")
    options = "<option value=''>All languages</option>" + "".join(
        f"<option value='{html.escape(name, quote=True)}'{' selected' if name == wanted else ''}>"
        f"{language_label(name)}</option>"
        for name in names
    )
    choices = "".join(
        f"<option value='{html.escape(name, quote=True)}'"
        f"{' selected' if name == selected else ''}>{html.escape(name)}</option>"
        for name, path in scripts.items()
        if speaks(languages[path], wanted) or name == selected
    )
    kept = "".join(
        f"<input type='hidden' name='{name}' value='{html.escape(value, quote=True)}'>"
        for name, value in {"numbers": numbers, **kept_values}.items()
        if value or name == "numbers"
    )
    details = "".join(
        f"<tr><td><a href='{html.escape(script_page(name, numbers=numbers, language=wanted, **kept_values))}'>"
        f"{html.escape(name)}</a></td><td>{', '.join(map(language_label, languages[path]))}</td></tr>"
        for name, path in scripts.items()
        if speaks(languages[path], wanted) or name == selected
    )
    return (
        "<form method='get' action='/manage/scripts' class='script-browse'>"
        f"<label>Script language <select name='language'>{options}</select></label>{kept}"
        "<button>Show scripts</button></form>"
        "<form method='get' action='/manage/scripts' class='script-browse'>"
        f"<label>Script <select name='script'>{choices}</select></label>{kept}"
        f"<input type='hidden' name='language' value='{html.escape(wanted, quote=True)}'>"
        "<button>Open script</button></form>"
        "<details class='script-details'><summary>Detailed list</summary>"
        "<table><thead><tr><th>Script</th><th>Script language</th></tr></thead>"
        f"<tbody>{details}</tbody></table></details>"
    )


def script_page(name: str, **values: str) -> str:
    """Return the address of a script in the browser Script Manager."""
    query = {key: value for key, value in values.items() if value or key == "language"}
    return f"/manage/scripts?{urlencode({'script': name, **query})}"


def protect_fields(
    movie: Movie, preview: ScriptMergePreview, metadata: dict[str, object]
) -> ScriptMergePreview | None:
    """Drop proposed empty values before staging so Apply cannot reintroduce them."""
    chosen = [
        i
        for i, choice in enumerate(script_choices(preview))
        if not choice.before.strip() or choice.after.strip()
    ]
    return keep_choices(movie, preview, chosen, metadata)


def movie_result(heading: str, preview: ScriptMergePreview) -> str:
    """Return one movie of a preview with a check box for it and for each change."""
    number = preview.movie.number

    def value(choice: Choice, text: str) -> str:
        # A picture is described by a text of this program.
        return (html.shown if "picture" in choice.fields[0] else html.escape)(text[:_SHOWN])

    rows = "".join(
        f"<li><label><input type='checkbox' name='change_{number}_{index}' value='1' checked> "
        f"{html.shown(choice.label)}</label>"
        f"<div class='script-values'>Before: {value(choice, choice.before)}<br>"
        f"After: {value(choice, choice.after)}</div></li>"
        for index, choice in enumerate(script_choices(preview))
    )
    return (
        f"{heading}<label><input type='checkbox' name='movie_{number}' value='1' checked> "
        f"Change this movie</label><ul class='script-changes'>{rows}</ul>"
    )


def result_form(token: str, csrf: str, results: Collection[str], extra: str = "") -> str:
    """Return the preview as a form that applies the ticked changes."""
    return post_form(
        "/manage/apply",
        csrf,
        f"<input type='hidden' name='preview' value='{token}'>"
        "<input type='hidden' name='choose' value='1'>"
        "<p>Clear a check box to leave out a movie or a single change.</p>"
        "<button type='button' data-script-check='1'>Check all</button>"
        "<button type='button' data-script-check='0'>Check none</button>"
        f"{''.join(results)}{extra}<button>Apply changes</button>",
        # A long preview has more fields than a URL-encoded form accepts.
        attributes="enctype='multipart/form-data' class='script-preview'",
    )


def _chosen(previews: Sequence[ScriptMergePreview], form: dict[str, str]) -> dict[int, set[int]]:
    """Match the ticked boxes to the staged preview. Unknown boxes are refused."""
    expected = {preview.movie.number: len(script_choices(preview)) for preview in previews}
    if "choose" not in form:
        return {number: set(range(count)) for number, count in expected.items()}
    movies = set()
    changes: dict[int, set[int]] = {}
    for name, value in form.items():
        if name in {"csrf", "preview", "choose", "pictures"} or name in web_picture_settings.FIELDS:
            continue
        found = re.fullmatch(r"movie_([0-9]{1,19})|change_([0-9]{1,19})_([0-9]{1,6})", name)
        if found is None or value != "1":
            raise ValueError("The form does not match the preview. Preview the script again.")
        number = int(found[1] or found[2])
        if number not in expected or (found[3] and int(found[3]) >= expected[number]):
            raise ValueError("The form does not match the preview. Preview the script again.")
        if found[1]:
            movies.add(number)
        else:
            changes.setdefault(number, set()).add(int(found[3]))
    return {number: chosen for number, chosen in changes.items() if number in movies}


def apply_choices(
    service: CatalogService, previews: Sequence[ScriptMergePreview], form: dict[str, str]
) -> PictureResult:
    """Save the ticked changes of a staged preview as one change."""
    kept = keep_previews(
        service.catalog.get, previews, _chosen(previews, form), service.catalog.metadata
    )
    return apply_previews(
        service,
        kept,
        form.get("pictures", "store"),
        settings=web_picture_settings.read_settings(form),
    )


def _row(kind: str, index: int, count: int, fields: str) -> str:
    legend = f"New {kind}" if index >= count else f"{kind.capitalize()} {index + 1}"
    order = text_input(f"{kind}_{index}_order", "Order", index + 1, kind="number")
    return f"<fieldset><legend>{legend}</legend>{fields}{order}</fieldset>"


def properties_page(
    name: str, info: ScriptInfo, revision: str, csrf: str, languages: Sequence[str]
) -> str:
    """Return the form for the header of a script."""
    texts = "".join(
        text_input(
            field,
            label,
            show_text(info, field),
            kind="textarea" if field in MULTILINE_PROPERTIES else "text",
            suggestions="script-languages" if field == "language" else "",
        )
        for field, (_key, label) in TEXT_PROPERTIES.items()
    )
    flags = "".join(
        f"<label><input type='checkbox' name='{field}' value='1'"
        f"{' checked' if getattr(info, field) else ''}> {label}</label>"
        for field, (_key, label) in FLAG_PROPERTIES.items()
    )
    options = ""
    for index in range(len(info.options) + BLANK_ROWS):
        option = info.options[index] if index < len(info.options) else None
        options += _row(
            "option",
            index,
            len(info.options),
            text_input(f"option_{index}_name", "Name", option.name if option else "")
            + text_input(
                f"option_{index}_default",
                "Default value",
                option.default if option else "0",
                kind="number",
            )
            + text_input(
                f"option_{index}_choices",
                "Values, one number=description per line",
                choices_text(option) if option else "",
                kind="textarea",
            ),
        )
    parameters = ""
    for index in range(len(info.parameters) + BLANK_ROWS):
        parameter = info.parameters[index] if index < len(info.parameters) else None
        secret = parameter is not None and sensitive_parameter(parameter.name)
        parameters += _row(
            "parameter",
            index,
            len(info.parameters),
            text_input(f"parameter_{index}_name", "Name", parameter.name if parameter else "")
            + text_input(
                f"parameter_{index}_default",
                "Default value (hidden, leave empty to keep it)"
                if secret and parameter and parameter.default
                else "Default value",
                parameter.default if parameter and not secret else "",
            )
            + text_input(
                f"parameter_{index}_description",
                "Description",
                parameter.description if parameter else "",
            ),
        )
    names = [language for language in languages if language != NO_LANGUAGE]
    return f"<h2>{html.escape(name)}</h2>" + post_form(
        "/manage/scripts/properties",
        csrf,
        suggestion_lists({"script-languages": names})
        + f"<input type='hidden' name='script' value='{html.escape(name, quote=True)}'>"
        f"<input type='hidden' name='revision' value='{revision}'>"
        f"<fieldset><legend>Script</legend>{texts}{flags}</fieldset>"
        "<h3>Options</h3><p>Clear a name to remove an option or parameter. "
        f"Order numbers set the sequence.</p>{options}"
        f"<h3>Parameters</h3>{parameters}<button>Save properties</button>",
        attributes="class='editor-form script-properties' enctype='multipart/form-data'",
    )


def _rows(form: dict[str, str], kind: str, count: int) -> list[tuple[int, dict[str, str]]]:
    """Return the filled rows of a list with their original positions, in the new order."""
    rows = []
    for index in range(min(count, ENTRY_LIMIT) + BLANK_ROWS):
        prefix = f"{kind}_{index}_"
        values = {
            name.removeprefix(prefix): value
            for name, value in form.items()
            if name.startswith(prefix)
        }
        if "name" not in values:
            if index < count:
                raise ValueError("This form is incomplete. Reload it and try again.")
            continue
        if not values["name"].strip():
            if index >= count and any(
                values.get(key, "").strip() for key in ("choices", "description")
            ):
                raise ValueError(f"Give each {kind} a name.")
            continue
        order = values.get("order", "").strip() or str(index + 1)
        if not re.fullmatch(r"-?[0-9]{1,6}", order):
            raise ValueError("Order must be a whole number.")
        rows.append((int(order), index, values))
    return [(index, values) for _order, index, values in sorted(rows, key=lambda row: row[:2])]


def properties_from(info: ScriptInfo, form: dict[str, str]) -> ScriptInfo:
    """Check the properties form and return the wanted properties."""
    if len(info.options) > ENTRY_LIMIT or len(info.parameters) > ENTRY_LIMIT:
        raise ValueError("This script has too many options for the form. Edit its source.")
    texts = {name: form[name] for name in TEXT_PROPERTIES if name in form}
    options = []
    for index, values in _rows(form, "option", len(info.options)):
        option = info.options[index] if index < len(info.options) else None
        options.append(
            make_option(
                values["name"], values.get("default", ""), values.get("choices", ""), option
            )
        )
    parameters = []
    for index, values in _rows(form, "parameter", len(info.parameters)):
        parameter = info.parameters[index] if index < len(info.parameters) else None
        default = values.get("default", "")
        if parameter is not None and not default and sensitive_parameter(parameter.name):
            default = parameter.default
        parameters.append(
            make_parameter(values["name"], default, values.get("description", ""), parameter)
        )
    flags = {name: form.get(name) == "1" for name in FLAG_PROPERTIES}
    return edit_properties(info, texts, flags, options, parameters)


def script_revision(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def save_properties(destination: Path, form: dict[str, str]) -> bool:
    """Rewrite the header of an installed script. Return whether anything changed."""
    raw = read_script(destination)
    if script_revision(raw) != form.get("revision"):
        raise ValueError("The script changed on disk. Reopen it before saving.")
    payload = rewrite_script_header(raw, properties_from(script_metadata(raw, destination), form))
    if payload == raw:
        return False
    # The changed source keeps the companion units of its earlier revision.
    units = _pinned_units(destination, decode_script_source(raw))
    save_catalog_script(destination, payload, pinned_units=units or None)
    return True
