"""Personal collection data, separate from a movie's provider fields."""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date
from decimal import Decimal

from .catalog import Catalog
from .identity import activity

FIELDS = (
    "Edition",
    "Copy type",
    "Shelf",
    "Box",
    "Franchise",
    "Installment",
    "Box set",
    "Alternate titles",
    "Acquired",
    "Seller",
    "Price",
    "Value",
    "Currency",
    "Review",
)
REPORTS = ("Decade", "Country", "Actors", "Director", "Purchases", "Missing installments", *FIELDS)


def validate_profile(profile: dict) -> dict[str, str]:
    if (
        not isinstance(profile, dict)
        or set(profile) - set(FIELDS)
        or not all(isinstance(v, str) for v in profile.values())
    ):
        raise ValueError("Invalid collection details")
    result = {k: v.strip() for k, v in profile.items() if v.strip()}
    if "Acquired" in result:
        result["Acquired"] = date.fromisoformat(result["Acquired"]).isoformat()
    if "Installment" in result and (
        not re.fullmatch("[1-9][0-9]{0,3}", result["Installment"]) or "Franchise" not in result
    ):
        raise ValueError("Enter a franchise and an installment from 1 to 9999")
    for key in ("Price", "Value"):
        if key in result:
            if not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,2})?", result[key]) or not re.fullmatch(
                "[A-Za-z]{3}", result.get("Currency", "")
            ):
                raise ValueError("Enter an amount like 12.50 and a currency like EUR.")
            result["Currency"] = result["Currency"].upper()
    return result


def report(catalog: Catalog, field: str) -> tuple[dict[str, list[int]], dict[str, Decimal]]:
    if field not in REPORTS:
        raise ValueError("Unknown report")
    groups: dict[str, list[int]] = defaultdict(list)
    totals: dict[str, Decimal] = defaultdict(Decimal)
    seen: dict[str, set[int]] = defaultdict(set)
    for movie in catalog:
        profile = validate_profile(activity(catalog.metadata, movie.number).get("profile", {}))
        for key in ("Price", "Value"):
            if key in profile:
                totals[key + " " + profile["Currency"]] += Decimal(profile[key])
        if field == "Missing installments":
            if "Installment" in profile:
                seen[profile["Franchise"]].add(int(profile["Installment"]))
            continue
        if field == "Decade":
            labels = [f"{movie.year // 10 * 10}s"] if movie.year else []
        elif field in ("Country", "Actors", "Director"):
            labels = re.split("[,;\n]", getattr(movie, field.lower()))
        elif field == "Purchases":
            labels = [
                " • ".join(
                    profile[k] for k in ("Acquired", "Seller", "Price", "Currency") if k in profile
                )
            ]
        elif field in ("Price", "Value") and field in profile:
            labels = [profile[field] + " " + profile["Currency"]]
        elif field == "Alternate titles":
            labels = profile.get(field, "").split(";")
        else:
            labels = [profile.get(field, "")]
        for label in dict.fromkeys(v.strip() for v in labels if v.strip()):
            groups[label].append(movie.number)
    for franchise, parts in seen.items():
        missing = sorted(set(range(1, max(parts))) - parts)
        if missing:
            groups[franchise + " • " + ", ".join(map(str, missing))] = []
    return dict(sorted(groups.items())), dict(totals)
