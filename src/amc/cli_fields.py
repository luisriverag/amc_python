"""The ``custom-fields`` command."""

from __future__ import annotations

import argparse
from typing import TYPE_CHECKING

from .application import CatalogService
from .custom_fields import CUSTOM_FIELD_TYPES, custom_field_definitions
from .extra_values import suggested_tag, suggested_type, value_counts
from .field_definitions import (
    KIND_LABELS,
    DefinitionsPlan,
    export_definitions,
    plan_clear,
    plan_definitions,
    read_definitions,
)

if TYPE_CHECKING:
    from argparse import _SubParsersAction


def add_fields_command(commands: _SubParsersAction[argparse.ArgumentParser]) -> None:
    fields = commands.add_parser(
        "custom-fields", help="list, export, import or delete custom field definitions"
    )
    actions = fields.add_subparsers(dest="action", required=True)
    actions.add_parser("list", help="list the custom fields and their types")
    export = actions.add_parser("export", help="write the definitions to an AMC XML file")
    export.add_argument("destination")
    imported = actions.add_parser(
        "import", help="show what a definition file changes, or apply it with --apply"
    )
    imported.add_argument("source")
    actions.add_parser(
        "extra-values", help="list the values that an import kept without a field for them"
    )
    adopt = actions.add_parser("adopt", help="make a custom field of an extra value")
    adopt.add_argument("name", help="the name that extra-values shows")
    adopt.add_argument("--tag", help="the tag of the new field")
    adopt.add_argument("--label", help="the display name of the new field")
    adopt.add_argument(
        "--type",
        dest="kind",
        choices=[label for label in CUSTOM_FIELD_TYPES if label != "Virtual"],
        help="the type of the new field",
    )
    clear = actions.add_parser(
        "clear", help="show what deleting every custom field removes, or do it with --apply"
    )
    for action in (imported, clear):
        action.add_argument("--apply", action="store_true", help="save the change")
        action.add_argument(
            "--delete-values", action="store_true", help="allow a change that deletes values"
        )


def run_fields_command(args: argparse.Namespace, service: CatalogService) -> int:
    if args.action == "list":
        for field in custom_field_definitions(service.catalog.metadata):
            print(f"{field.tag}\t{field.label}\t{KIND_LABELS.get(field.kind, field.kind)}")
    elif args.action == "extra-values":
        for name, count in value_counts(service.catalog, service.catalog.metadata).items():
            print(f"{name}\tmovies: {count}")
    elif args.action == "adopt":
        catalog = service.catalog
        kind = args.kind or suggested_type(args.name, catalog, catalog.metadata)
        tag = args.tag or suggested_tag(args.name, catalog.metadata)
        count = service.extra_value_to_field(
            args.name, tag=tag, label=args.label or args.name, field_type=CUSTOM_FIELD_TYPES[kind]
        )
        print(f"Added the field {tag} ({kind}). Moved the value of {count} movie(s).")
    elif args.action == "export":
        count = export_definitions(service.catalog, args.destination, service.path)
        print(f"Exported {count} field definition(s)")
    elif args.action == "import":
        incoming = read_definitions(args.source)
        _apply(args, service, plan_definitions(service.catalog, incoming, service.path))
    else:
        _apply(args, service, plan_clear(service.catalog))
    return 0


def _apply(args: argparse.Namespace, service: CatalogService, plan: DefinitionsPlan) -> None:
    for change in plan.changes:
        print(
            f"{change.action}\t{change.tag}\tvalues: {change.values}, "
            f"converted: {change.converted}, deleted: {change.lost}"
        )
        for line in (*change.details, *(f"Deleted: {text}" for text in change.examples)):
            print(f"\t{line}")
    if not plan.changed:
        print("This catalog already has these definitions.")
    elif not args.apply:
        print("Nothing was saved. Add --apply to save this change.")
    elif plan.lost and not args.delete_values:
        raise ValueError(
            f"This change deletes {plan.lost} value(s). Add --delete-values to allow it."
        )
    else:
        service.replace_catalog(plan.catalog)
        print("Custom fields saved.")
