"""Web pages for custom fields: definitions, options, files and the movie form."""

from __future__ import annotations

import hashlib
import json
import tempfile
from collections.abc import Iterable, Mapping
from dataclasses import asdict, replace
from pathlib import Path

from . import web_html as html
from .application import CatalogService
from .custom_fields import (
    CUSTOM_FIELD_TYPES,
    CustomField,
    CustomFieldDefinition,
    custom_field_definitions,
    list_choices,
    shown_custom_fields,
    template_tags,
)
from .field_definitions import (
    KIND_LABELS,
    DefinitionsPlan,
    export_definitions,
    plan_definitions,
    read_definitions,
)
from .field_options import (
    FLAGS,
    LIST_FLAGS,
    MEDIA_PROPERTIES,
    MULTI_KINDS,
    OPTION_LABELS,
    FieldOptions,
    add_part,
)
from .model import Movie
from .schema_review import current_default
from .web_edit import post_form, suggestion_lists, text_input
from .web_tools import _box, _choice, structure_form
from .web_workflows import UPLOAD_LIMIT, Upload

PATH = "/manage/custom-fields"
_MULTI_FLAGS = ("multi_values", "remove_parentheses", "patch_values")
_LISTED_VALUES = 1000


def definition_revision(definition: CustomFieldDefinition, metadata: dict[str, object]) -> str:
    """Identify all that the form of a definition shows. Older defaults are stored elsewhere."""
    try:
        default = current_default(metadata, definition)
    except ValueError:
        default = ""
    values = [asdict(definition), default]
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def _group(title: str, body: str) -> str:
    return f"<fieldset><legend>{title}</legend>{body}</fieldset>"


def _tag_names(metadata: dict[str, object]) -> list[tuple[str, str]]:
    """Return each template tag with its escaped name."""
    custom = {item.tag.casefold() for item in custom_field_definitions(metadata)}
    return [
        (tag, html.escape(label) if tag.casefold() in custom else html.shown(label))
        for tag, label in template_tags(metadata).items()
    ]


def option_inputs(field: CustomFieldDefinition, metadata: dict[str, object]) -> str:
    """Return the controls for the options that this type can have."""
    options = field.options
    try:
        default = current_default(metadata, field)
    except ValueError as error:
        return f"<p role='alert'>{html.shown(error)}</p>"

    def boxes(names: Iterable[str]) -> str:
        return "".join(_box(name, OPTION_LABELS[name], getattr(options, name)) for name in names)

    virtual = field.kind == "ftVirtual"
    parts = [
        "<input type='hidden' name='options' value='1'>",
        text_input("extension", OPTION_LABELS["extension"], options.extension),
        text_input(
            "default_value", "Template" if virtual else OPTION_LABELS["default_value"], default
        ),
    ]
    if virtual:
        tags = " ".join(
            f"<code title='{label}'>[{html.escape(tag)}]</code>"
            for tag, label in _tag_names(metadata)
        )
        parts.append(f"<details><summary>Fields for the template</summary><p>{tags}</p></details>")
    else:
        names = {options.media_info: html.Value(options.media_info), **MEDIA_PROPERTIES}
        parts.append(_choice("media_info", OPTION_LABELS["media_info"], names, options.media_info))
    if field.kind in MULTI_KINDS:
        separator = text_input("multi_value_separator", "Separator", options.multi_value_separator)
        parts.append(_group("Several values in one field", boxes(_MULTI_FLAGS) + separator))
    if field.kind == "ftList":
        parts.append(
            _group("List", boxes(name for name in LIST_FLAGS if name != "list_auto_complete"))
            + _box(
                "list_auto_complete",
                "Complete while typing",
                options.list_auto_complete,
            )
        )
    parts.append(boxes(["excluded_in_scripts"]))
    return "".join(parts)


def options_from_form(field: CustomFieldDefinition, form: Mapping[str, str]) -> FieldOptions | None:
    """Read the options. A form without them leaves the definition as it is."""
    if form.get("options") != "1":
        return None
    texts = {
        name: form[name]
        for name in ("extension", "default_value", "media_info", "multi_value_separator")
        if name in form
    }
    shown = {"excluded_in_scripts"}
    if field.kind in MULTI_KINDS:
        shown |= set(_MULTI_FLAGS)
    if field.kind == "ftList":
        shown |= set(LIST_FLAGS)
    flags = {name: form.get(name) == "1" for name in FLAGS if name in shown}
    return replace(field.options, **texts, **flags)  # type: ignore[arg-type]


def definitions_page(service: CatalogService, csrf: str) -> str:
    metadata = service.catalog.metadata
    definitions = custom_field_definitions(metadata)
    entries = []
    for field in definitions:
        revision = definition_revision(field, metadata)
        choices = (
            text_input(
                "choices", "List choices (one per line)", "\n".join(field.choices), kind="textarea"
            )
            if field.choices is not None
            else ""
        )
        form = post_form(
            PATH,
            csrf,
            f"<input type='hidden' name='definition' value='{revision}'>"
            + text_input("label", "Display name", field.label)
            + choices
            + option_inputs(field, metadata)
            + "<button name='action' value='edit'>Save definition</button>",
            attributes="class='editor-form'",
        )
        kind = html.shown(KIND_LABELS.get(field.kind, field.kind))
        origin = "Native" if field.namespace == "native" else "XML"
        entries.append(
            f"<details><summary>{html.escape(field.label)} ({html.escape(field.tag)}, "
            f"{html.shown(origin)}, {kind})</summary>{form}"
            f"{structure_form(csrf, revision, field, metadata)}</details>"
        )
    namespaces = [key for key in ("native", "amc_xml") if key in metadata] or [
        "native" if service.path.suffix.casefold() == ".amc" else "amc_xml"
    ]
    sets = {key: "Native" if key == "native" else "XML" for key in namespaces}
    kinds = {kind: label for label, kind in CUSTOM_FIELD_TYPES.items()}
    add = post_form(
        PATH,
        csrf,
        text_input("tag", "Tag")
        + text_input("label", "Display name")
        + _choice("namespace", "Definition set", sets)
        + _choice("field_type", "Type", kinds)
        + "<button name='action' value='add'>Add custom field</button>",
    )
    files = post_form(
        PATH,
        csrf,
        "<label>Field definitions (XML, AMC or JSON) "
        "<input type='file' name='definitions' accept='.xml,.amc,.json' required></label>"
        "<button name='action' value='import'>Preview import</button>",
        attributes="enctype='multipart/form-data'",
    )
    if definitions:
        files += post_form(
            PATH, csrf, "<button name='action' value='export'>Export definitions</button>"
        ) + post_form(
            PATH, csrf, "<button name='action' value='clear'>Delete all custom fields…</button>"
        )
    return (
        f"{''.join(entries) or '<p>No custom fields.</p>'}<h2>Add custom field</h2>{add}"
        f"<h2>Definition files</h2>{files}"
    )


def plan_upload(service: CatalogService, upload: Upload | None) -> DefinitionsPlan:
    if upload is None or not upload.data:
        raise ValueError("Choose a file with field definitions.")
    with tempfile.TemporaryDirectory(prefix="amc-web-fields-") as directory:
        path = Path(directory) / f"fields{Path(upload.name).suffix.casefold()[:8]}"
        if path.suffix not in {".xml", ".amc", ".json"}:
            raise ValueError("Choose an XML, AMC or JSON file with field definitions.")
        path.write_bytes(upload.data)
        incoming = read_definitions(path, max_bytes=UPLOAD_LIMIT)
    plan = plan_definitions(service.catalog, incoming, service.path)
    if not plan.changed:
        raise ValueError("This catalog already has these definitions.")
    return plan


def definitions_file(service: CatalogService) -> bytes:
    with tempfile.TemporaryDirectory(prefix="amc-web-fields-") as directory:
        path = Path(directory) / "CustomFields.xml"
        export_definitions(service.catalog, path)
        return path.read_bytes()


def plan_review(plan: DefinitionsPlan, token: str, csrf: str) -> str:
    """Show each field that changes, and the values that would be lost."""

    rows = []
    for change in plan.changes:
        counts = [html.shown("Values: {count}", count=change.values)]
        if change.converted:
            counts.append(html.shown("converted: {count}", count=change.converted))
        if change.lost:
            counts.append(html.shown("deleted: {count}", count=change.lost))
        lines = [", ".join(counts), *map(html.shown, change.details)]
        lines += [html.shown("Deleted: {text}", text=text) for text in change.examples]
        rows.append(
            f"<li><strong>{html.shown(change.action)}: {html.escape(change.label)}</strong> "
            f"[{html.escape(change.tag)}]<br>{'<br>'.join(lines)}</li>"
        )
    warning = (
        f"<p role='alert'><strong>Values that will be deleted: {plan.lost}.</strong></p>"
        if plan.lost
        else "<p>No stored value is deleted.</p>"
    )
    confirm = (
        "<label><input type='checkbox' name='confirm' value='1' required> "
        "Delete these values</label>"
        if plan.lost
        else ""
    )
    return (
        warning
        + f"<ul>{''.join(rows)}</ul>"
        + "<p>Undo reverses this change.</p>"
        + post_form(
            "/manage/apply",
            csrf,
            f"<input type='hidden' name='preview' value='{token}'>{confirm}"
            "<button>Apply changes</button>",
        )
    )


def fields_revision(fields: Iterable[CustomField]) -> str:
    """Identify the order of the fields, because the names in the movie form count them."""
    names = [(field.tag, field.kind) for field in fields if field.kind != "ftVirtual"]
    return hashlib.sha256(json.dumps(names).encode()).hexdigest()


def movie_inputs(
    movie: Movie,
    metadata: dict[str, object],
    values: Mapping[str, str],
    movies: Iterable[Movie],
) -> str:
    """Return the custom fields of the movie form. The names count the editable fields."""
    fields = shown_custom_fields(movie, metadata)
    known = list_choices(fields, movies, metadata)
    revision = fields_revision(fields)
    if values.get("custom_revision", revision) != revision:
        # The names of this draft belong to other fields now.
        values = {name: text for name, text in values.items() if not name.startswith("custom_")}
    complete: set[str] = set()
    parts, lists, index = [], {}, 0
    for field in fields:
        label = field.label
        if field.options.extension:
            label += f" ({field.options.extension})"
        if field.kind == "ftVirtual":
            parts.append(
                f"<div>{html.escape(label)}<br><output>{html.escape(field.value) or '—'}</output>"
                f"<br><small>Filled from other fields</small></div>"
            )
            continue
        name = f"custom_{index}"
        index += 1
        value = values.get(name, field.value)
        listed = ""
        if field.tag in known:
            listed = f"suggest-{name}"
            if field.options.list_auto_complete:
                complete.add(listed)
            lists[listed] = known[field.tag][:_LISTED_VALUES]
        if field.kind == "ftBoolean":
            choices = dict.fromkeys(("", "True", "False", field.value, value))
            options = "".join(
                f"<option value='{html.escape(choice, quote=True)}'"
                f"{' selected' if choice == value else ''}>"
                f"{html.shown(choice) if choice in ('True', 'False') else html.escape(choice)}</option>"
                for choice in choices
            )
            parts.append(
                f"<label>{html.escape(label)} <select name='{name}'>{options}</select></label>"
            )
            continue
        several = field.options.multi_values
        parts.append(
            text_input(
                name,
                html.Value(label),
                value,
                kind="textarea" if field.kind == "ftText" else "text",
                suggestions="" if several else listed,
            ).replace(
                "<label>",
                f"<label data-media-source='{html.escape(field.options.media_info, quote=True)}'>"
                if field.options.media_info
                else "<label>",
                1,
            )
        )
        if several:
            parts.append(
                text_input(
                    f"{name}_add",
                    html.Value(html.translated("Add a value to {field}", field=field.label)),
                    values.get(f"{name}_add", ""),
                    suggestions=listed,
                )
            )
    if not parts:
        return ""
    parts.append(f"<input type='hidden' name='custom_revision' value='{revision}'>")
    body = "".join(parts) + suggestion_lists(lists, complete)
    return f"<fieldset><legend>Custom fields</legend>{body}</fieldset>"


def posted_value(field: CustomField, value: str, added: str) -> str:
    """Return the new value of a field. Text in the Add box joins the other values."""
    if added.strip() and field.options.multi_values:
        value = add_part(value, added, field.options)
    return field.stored(value)
