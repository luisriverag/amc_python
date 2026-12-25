"""Random independent edits of two copies, checked against a simple model of a sync.

The model below reads the saved files itself. It shares no code with the sync modules.
Set AMC_SYNC_SEEDS to a number for a longer run.
"""

import base64
import os
import random
from collections import Counter
from dataclasses import replace

import pytest

from amc.application import CatalogService
from amc.catalog import CatalogProperties
from amc.custom_fields import CustomFieldReader, custom_field_definitions, with_custom_values
from amc.identity import KEY, activity
from amc.model import Movie
from amc.storage import load
from amc.supplementary import EXTRA_DETAILS, paste_extras, remove_extras, supplementary_rows
from amc.sync import SyncReview, prepare_copies

SEEDS = range(int(os.environ.get("AMC_SYNC_SEEDS", "6")))
SUFFIXES = [(".json",) * 3, (".amc",) * 3, (".json", ".amc", ".json"), (".amc", ".json", ".amc")]
TEXTS = ("director", "actors", "comments", "url", "country", "media_label", "description")
WORDS = ("Ana", "Été", "O'Neil", "“quoted”", "two\nlines", "a, b", "100 %", "")
MISSING = object()


def picture(rng):
    return base64.b64encode(b"GIF89a" + rng.randbytes(20)).decode()


def new_movie(rng, metadata):
    movie = Movie(
        original_title=f"Film {rng.randrange(10**9)}",
        year=rng.choice([None, 1950, 2001]),
        director=rng.choice(WORDS),
        rating=rng.choice([None, 7.5]),
    )
    movie = with_custom_values(movie, metadata, {"Shelf": rng.choice(["", "A1", "B2"])})
    if rng.random() < 0.3:
        movie = paste_extras(movie, [{"title": "Trailer", "picture_base64": picture(rng)}], xml=0)
    return movie


def edit(rng, service, movie):
    """Change one random thing of a movie."""
    kind = rng.randrange(12)
    number = movie.number
    if kind < 3:
        change = {rng.choice(TEXTS): rng.choice(WORDS)}
        service.replace(number, replace(movie, **change))
    elif kind == 3:
        change = rng.choice(
            [
                {"year": rng.choice([None, 1990])},
                {"rating": rng.choice([None, 0.0, 8.1])},
                {"checked": not movie.checked},
                {"color_tag": rng.randrange(5)},
                {"framerate": rng.choice([None, 23.976, 25.0])},
                {"file_size": rng.choice([None, 700])},
                {"original_title": f"Renamed {rng.randrange(99)}"},
                {"translated_title": rng.choice(["", "Otro título"])},
                {"date": rng.choice(["2020-02-29", "1888-01-01"])},
            ]
        )
        service.replace(number, replace(movie, **change))
    elif kind == 4:
        changes = {rng.choice(["Shelf", "Box"]): rng.choice(["", "C3", "Ñ"])}
        service.replace(number, with_custom_values(movie, service.catalog.metadata, changes))
    elif kind == 5:
        extras = {k: v for k, v in movie.extras.items() if k != "native_picture_base64"}
        link = rng.choice(["", ".gif", "poster.gif"])
        if link == ".gif":
            extras["native_picture_base64"] = picture(rng)
        service.replace(number, replace(movie, picture=link, extras=extras))
    elif kind == 6:
        records = [{"title": rng.choice(WORDS), "category": "Clip", "checked": rng.random() < 0.5}]
        service.replace(number, paste_extras(movie, records, xml=False))
    elif kind == 7 and supplementary_rows(movie):
        service.replace(number, remove_extras(movie, [0]))
    elif kind == 8:
        if movie.borrower:
            service.check_in(number)
        else:
            service.check_out(number, rng.choice(["Sam", "Zoë"]))
            if rng.random() < 0.5:
                service.record_activity([number], "due", "2030-01-02")
    elif kind == 9:
        service.record_activity([number], rng.choice(["favorite", "wishlist"]))
    elif kind == 10:
        service.record_activity([number], "view", f"2020-01-0{rng.randrange(1, 6)}")
    else:
        service.set_profile(number, rng.choice([{"Shelf": "Hall"}, {"Edition": "Uncut"}, {}]))


def snapshot(path):
    """Read a catalog into plain values. This is the model of one copy."""
    catalog = load(path)
    reader = CustomFieldReader(catalog.metadata)
    movies = {}
    for movie in catalog:
        values = {name: value for name, value in movie.to_dict().items() if name != "extras"}
        del values["number"], values["title"]
        values["original_title"] = movie.original_title or (
            "" if movie.translated_title else movie.title
        )
        values["color_tag"] = movie.color_tag or 0
        values["picture"] = movie.picture, movie.extras.get("native_picture_base64", "")
        for item in reader.fields(movie):
            values[f"custom:{item.tag.casefold()}"] = item.value
        records = movie.extras.get("native_supplementary_records", [])
        values["extras"] = [
            (
                *(row.title, row.description, row.picture, row.checked),
                *(getattr(row, key) for key in EXTRA_DETAILS),
                records[row.index].get("picture_base64", ""),
            )
            for row in supplementary_rows(movie)
        ]
        stored = activity(catalog.metadata, movie.number)
        values["borrower"] = movie.borrower, stored.get("due", "")
        values["views"] = sorted(stored.get("views", []))
        for name in ("favorite", "wishlist", "watchlist"):
            values[name] = bool(stored.get(name))
        for name in ("Shelf", "Edition"):
            values[f"details:{name}"] = stored.get("profile", {}).get(name, "")
        movies[catalog.movie_id(movie.number)] = values
    events = catalog.metadata.get("amc_python_loan_history", [])
    return {
        "movies": movies,
        "numbers": {catalog.movie_id(m.number): m.number for m in catalog},
        "events": Counter((e["timestamp"], e["action"], e["borrower"]) for e in events),
        "owner": catalog.properties.owner,
        "fields": {d.tag.casefold(): d.label for d in custom_field_definitions(catalog.metadata)},
        "aliases": dict(catalog.metadata[KEY]["merged"]),
    }


def expected_rows(base, left, right):
    """Say which rows a complete review has."""
    rows = {}
    old, ours, theirs = (copy["movies"] for copy in (base, left, right))
    for key in ours.keys() | theirs.keys():
        a, b, c = ours.get(key), theirs.get(key), old.get(key)
        if a is None or b is None:
            alive, side = (a, "in incoming") if a else (b, "locally")
            if c is None:
                rows[key, "Movie"] = "New locally" if a else "New in incoming"
            elif (
                alive == c and not alive["borrower"][0] and not merged_into(key, base, left, right)
            ):
                rows[key, "Movie"] = f"Deleted {side}"
            else:
                rows[key, "Movie"] = "Deletion conflict"
            continue
        for field in a:
            x, y, z = a[field], b[field], c[field] if c else MISSING
            if x == y:
                continue
            if z is MISSING or z not in (x, y):
                rows[key, field] = "Combine" if field == "views" else "Conflict"
            else:
                rows[key, field] = "Incoming" if x == z else "Local"
    return rows


def merged_into(key, base, left, right):
    """Tell whether the surviving copy took over another movie since the common copy."""
    side = left if key in left["movies"] else right
    return sum(v == key for v in side["aliases"].values()) > sum(
        v == key for v in base["aliases"].values()
    )


def expected_views(old, ours, theirs):
    result = []
    for day in {*old, *ours, *theirs}:
        n, a, b = (views.count(day) for views in (old, ours, theirs))
        result += [day] * (b if a == n else a if b == n else max(a, b))
    return sorted(result)


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("suffixes", SUFFIXES, ids=lambda item: "-".join(s[1:] for s in item))
def test_random_edits_match_a_simple_model(tmp_path, suffixes, seed):
    rng = random.Random(f"{seed}{suffixes}")
    folders = [tmp_path / name for name in ("desktop", "laptop", "common")]
    for folder in folders:
        folder.mkdir()
        (folder / "poster.gif").write_bytes(b"GIF89a")
    left_path, right_path, base_path = (
        folder / f"movies{suffix}" for folder, suffix in zip(folders, suffixes)
    )
    left = CatalogService(left_path)
    left.save()
    left.set_catalog_properties(CatalogProperties(owner="Me"))
    space = "native" if left_path.suffix == ".amc" else "amc_xml"
    for tag in ("Shelf", "Box"):
        left.add_custom_field_definition(
            namespace=space, tag=tag, label=f"{tag} name", field_type="ftString"
        )
    metadata = left.catalog.metadata
    left.add_many([new_movie(rng, metadata) for _ in range(14)])
    prepare_copies(left, base_path, right_path)
    right = CatalogService(right_path)
    if rng.random() < 0.5:
        right.renumber(rng.choice([1, 40]), order="year")
    for service in (left, right):
        for _ in range(rng.randrange(25)):
            edit(rng, service, rng.choice(list(service.catalog)))
        service.remove_many([m.number for m in service.catalog if rng.random() < 0.2])
        service.add_many(
            [new_movie(rng, service.catalog.metadata) for _ in range(rng.randrange(4))]
        )
        if rng.random() < 0.3:
            service.set_catalog_properties(CatalogProperties(owner=rng.choice(["Me", "Us", "You"])))
        if rng.random() < 0.3:
            first, second = list(service.catalog)[:2]
            same = {"original_title": "Twin", "translated_title": "", "title": "", "year": 1999}
            twins = [replace(movie, **same, borrower="") for movie in (first, second)]
            service.replace_many(twins)
            (group,) = [g for g in service.catalog.duplicates() if g[0].year == 1999]
            service.review_duplicate_group(service.duplicate_group_key(group), keep=second.number)

    common, ours, theirs = (snapshot(path) for path in (base_path, left_path, right_path))
    left = CatalogService(left_path)
    review = SyncReview(left, right_path, base_path)
    wanted = expected_rows(common, ours, theirs)
    found = {tuple(row.key.split("/", 1)): row for row in review.open_rows if row.left or row.right}
    assert {key: row.status for key, row in found.items()} == wanted

    choices = {key: rng.choice(row.options) for key, row in found.items() if rng.random() < 0.8}
    settings = {
        row.key: rng.choice(row.options) for row in review.open_rows if not (row.left or row.right)
    }
    results = [dict(ours["movies"]), dict(theirs["movies"])]
    for (key, field), choice in choices.items():
        a, b = (copy["movies"].get(key) for copy in (ours, theirs))
        if field == "Movie":
            for result in results:
                if choice == "Delete":
                    result.pop(key, None)
                else:
                    result[key] = a or b
            continue
        if choice != "Both":
            value = (a if choice == "Local" else b)[field]
        elif field == "views":
            old = common["movies"].get(key, {}).get(field, [])
            value = expected_views(old, a[field], b[field])
        else:
            old = common["movies"][key][field] if key in common["movies"] else []
            value = [x for x in a[field] if x in b[field] or x not in old]
            value += [x for x in b[field] if x not in a[field] and x not in old]
        for result in results:
            result[key] = {**result[key], field: value}
    named = {"/".join(key): choice for key, choice in choices.items()} | settings
    if not named:
        return
    before = left_path.read_bytes(), right_path.read_bytes()
    assert not review.problems(named)
    backups = review.apply(named)
    assert (backups[0].read_bytes(), backups[1].read_bytes()) == before

    after = snapshot(left_path), snapshot(right_path)
    for copy, result, was in zip(after, results, (ours, theirs)):
        assert copy["movies"] == result
        # Movies that stay keep their number, and every ID and number is there once.
        assert all(copy["numbers"][k] == n for k, n in was["numbers"].items() if k in result)
        assert len(set(copy["numbers"].values())) == len(result)
        assert not copy["aliases"].keys() & result.keys()
    assert left.catalog.metadata[KEY] == load(left_path).metadata[KEY]
    if "catalog/loan_history" in settings:
        assert after[0]["events"] == after[1]["events"] == ours["events"] | theirs["events"]
    if "catalog/catalog:owner" in settings:
        winner = ours if settings["catalog/catalog:owner"] == "Local" else theirs
        assert after[0]["owner"] == after[1]["owner"] == winner["owner"]

    # What is left is exactly what had no choice, also with the new common copy.
    rest = {key: status for key, status in wanted.items() if key not in choices}
    again = review.again()
    seen = {tuple(r.key.split("/", 1)): r.status for r in again.open_rows if r.left or r.right}
    assert seen == rest
    review.save_common_copy()
    final = SyncReview(CatalogService(left_path), right_path, base_path, allow_manual=True)
    seen = {tuple(r.key.split("/", 1)): r.status for r in final.open_rows if r.left or r.right}
    assert seen == rest
    merged = snapshot(base_path)["movies"]
    for key in after[0]["movies"].keys() & after[1]["movies"].keys():
        a, b = after[0]["movies"][key], after[1]["movies"][key]
        for field in a if key in merged else ():
            if a[field] == b[field]:
                assert merged[key][field] == a[field]
    review.undo()
    assert (left_path.read_bytes(), right_path.read_bytes()) == before
    assert snapshot(base_path) == common
