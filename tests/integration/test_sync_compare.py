"""What a sync compares, and what every choice does."""

from __future__ import annotations

import base64
from dataclasses import replace

import pytest

from amc.application import CatalogService
from amc.catalog import CatalogProperties
from amc.custom_fields import custom_field_definitions, editable_custom_fields, with_custom_values
from amc.identity import KEY, activity, identity_maps
from amc.loans import history
from amc.model import Movie
from amc.schema_review import plan_field_change
from amc.storage import load
from amc.supplementary import paste_extras, supplementary_rows
from amc.sync import SyncReview, prepare_copies
from amc.sync_review import merged_items, merged_views, shown_changes

FORMATS = [(".json", ".json"), (".amc", ".amc"), (".json", ".amc"), (".amc", ".json")]
GIF = base64.b64encode(b"GIF89a stored").decode()


@pytest.fixture(params=FORMATS, ids=lambda item: "-".join(s[1:] for s in item))
def copies(request, tmp_path):
    """Return a function that makes two copies of a catalog and their common copy."""

    def make(prepare=lambda service: None, count=3):
        paths = [tmp_path / name / f"movies{s}" for name, s in zip("ab", request.param)]
        for path in paths:
            path.parent.mkdir()
        left = CatalogService(paths[0])
        left.save()
        left.add_many([Movie(original_title=f"Film {i}", year=2000) for i in range(1, count + 1)])
        prepare(left)
        base = tmp_path / f"common{request.param[0]}"
        prepare_copies(left, base, paths[1])
        return CatalogService(paths[0]), CatalogService(paths[1]), base

    return make


def compare(left, right, base):
    return SyncReview(CatalogService(left.path), right.path, base, allow_manual=True)


def rows(review):
    return {(row.title, row.field): row for row in review.open_rows}


def add_field(service, tag, kind="ftString", choices=(), label=""):
    service.add_custom_field_definition(
        namespace="native" if service.path.suffix == ".amc" else "amc_xml",
        tag=tag,
        label=label or tag,
        field_type=kind,
    )
    if choices:
        field = find_field(service, tag)
        service.edit_custom_field_definition(field, label=field.label, choices=choices)


def find_field(service, tag):
    fields = custom_field_definitions(service.catalog.metadata)
    return next(field for field in fields if field.tag == tag)


def delete_field(service, tag):
    change = plan_field_change(
        service.catalog, find_field(service, tag), tag=tag, kind="ftString", position=1, remove=True
    )
    service.replace_catalog(change.catalog)


def set_custom(service, number, **values):
    movie = service.catalog.get(number)
    service.replace(number, with_custom_values(movie, service.catalog.metadata, values))


def custom(path, number):
    catalog = load(path)
    fields = editable_custom_fields(catalog.get(number), catalog.metadata)
    return {item.tag: item.value for item in fields}


def test_a_deleted_movie_comes_back_with_everything(copies):
    def prepare(service):
        add_field(service, "Shelf")
        set_custom(service, 2, Shelf="A1")
        movie = replace(service.catalog.get(2), picture=".gif", color_tag=3, comments="Old")
        movie = replace(movie, extras={**movie.extras, "native_picture_base64": GIF})
        extra = {"title": "Trailer", "category": "Clip", "picture_base64": GIF}
        service.replace(2, paste_extras(movie, [extra], xml=False))
        service.check_out(2, "Sam")
        service.record_activity([2], "due", "2030-01-02")
        service.record_activity([2], "view", "2020-01-01")

    left, right, base = copies(prepare)
    movie_id = left.catalog.movie_id(2)
    left.replace(2, replace(left.catalog.get(2), comments="New text"))
    right.remove(2)
    right.renumber(1, order="title")
    review = compare(left, right, base)
    row = rows(review)["Film 2", "Movie"]
    assert row.status == "Deletion conflict" and row.options == ("Keep", "Delete")
    assert row.suggested == "" and row.borrower == "Sam"
    assert shown_changes(row, review.sides) == ["Comments: Old → New text"]
    review.apply({row.key: "Keep"})
    result = load(right.path)
    (movie,) = [movie for movie in result if result.movie_id(movie.number) == movie_id]
    # Number 2 belongs to another movie in this copy now.
    assert movie.number == 3 and result.get(2).original_title == "Film 3"
    assert (movie.comments, movie.color_tag, movie.borrower) == ("New text", 3, "Sam")
    assert movie.extras["native_picture_base64"] == GIF
    assert custom(right.path, 3) == {"Shelf": "A1"}
    (extra,) = supplementary_rows(movie)
    assert (extra.title, extra.category) == ("Trailer", "Clip")
    assert activity(result.metadata, 3) == activity(load(left.path).metadata, 2)
    assert [(e.movie_number, e.borrower) for e in history(result)] == [(3, "Sam")]
    assert not review.again().open_rows


def test_an_unchanged_movie_on_loan_is_not_a_plain_deletion(copies):
    left, right, base = copies(lambda service: service.check_out(1, "Sam"))
    right.remove(1)
    right.remove(2)
    left.replace(3, replace(left.catalog.get(3), year=1990))
    review = compare(left, right, base)
    found = rows(review)
    assert found["Film 1", "Movie"].status == "Deletion conflict"
    assert found["Film 1", "Movie"].borrower == "Sam"
    assert found["Film 2", "Movie"].status == "Deleted in incoming"
    # A choice for all movies of one kind leaves the one on loan out.
    bulk = review.choices({"Deletion conflict": "Delete"}, one_sided=True)
    assert found["Film 1", "Movie"].key not in bulk
    assert bulk[found["Film 2", "Movie"].key] == "Delete"
    outcome = review.preview({found["Film 1", "Movie"].key: "Delete"})
    assert any("Warning" in str(line) and "Sam" in str(line) for line in outcome.summary())


def test_a_cleared_date_reaches_an_amc_file(tmp_path):
    left = CatalogService(tmp_path / "a.json")
    left.add(Movie(original_title="One", date="2020-01-01"))
    prepare_copies(left, tmp_path / "common.json", tmp_path / "b.amc")
    left = CatalogService(left.path)
    left.replace(1, replace(left.catalog.get(1), date=""))
    review = SyncReview(left, tmp_path / "b.amc", tmp_path / "common.json")
    review.apply(review.choices(one_sided=True))
    assert load(tmp_path / "b.amc").get(1).date == ""
    assert not review.again().open_rows


def test_new_movies_with_the_same_number_both_stay(copies):
    left, right, base = copies()
    left.add(Movie(original_title="Mine"))
    right.add(Movie(original_title="Theirs"))
    review = compare(left, right, base)
    ids = {k[0]: r.key.split("/")[0] for k, r in rows(review).items()}
    review.apply(review.choices(one_sided=True))
    for path, order in ((left.path, ["Mine", "Theirs"]), (right.path, ["Theirs", "Mine"])):
        catalog = load(path)
        assert [catalog.get(n).original_title for n in (4, 5)] == order
        assert [catalog.movie_id(n) for n in (4, 5)] == [ids[title] for title in order]


def test_pairs_with_retired_ids_custom_fields_and_undo(copies):
    left, right, base = copies(lambda service: add_field(service, "Shelf"))
    twin = {"original_title": "Alien", "year": 1979}
    left.add_many([Movie(**twin, director="A"), Movie(**twin, director="B")])
    (group,) = left.catalog.duplicates()
    left.review_duplicate_group(left.duplicate_group_key(group), keep=5)
    set_custom(left, 5, Shelf="A1")
    right.add(Movie(**twin, url="https://example.test/alien"))
    right.add(Movie(original_title="Other"))
    set_custom(right, 4, Shelf="B2")
    review = compare(left, right, base)
    mine = next(movie.number for movie in left.catalog if movie.original_title == "Alien")
    (suggestion,) = review.suggestions()
    assert (suggestion.base, suggestion.left, suggestion.right) == (None, mine, 4)
    assert suggestion.reason == "The same title and year" and not review.pairs
    before = review.open_rows
    review.pair_movies(None, mine, 4)
    assert review.pairs == [(None, mine, 4)] and not review.suggestions()
    with pytest.raises(ValueError, match="already in a manual pair"):
        review.pair_movies(None, mine, 5)
    with pytest.raises(ValueError, match="known movie identity"):
        review.pair_movies(None, 1, 5)
    assert rows(review)["Alien", "custom:shelf"].status == "Conflict"
    review.unpair(mine)
    assert review.open_rows == before
    review.pair_movies(None, mine, 4)
    found = rows(review)
    ids = left.catalog.movie_id(mine), right.catalog.movie_id(4)
    aliases = identity_maps(left.catalog.metadata)[1]
    review.apply(
        {
            found["Alien", "movie_id"].key: "Both",
            found["Alien", "custom:shelf"].key: "Incoming",
            found["Alien", "url"].key: "Incoming",
            found["Alien", "director"].key: "Local",
        }
    )
    for path, number in ((left.path, mine), (right.path, 4)):
        catalog = load(path)
        movie = catalog.get(number)
        assert catalog.movie_id(number) == ids[0]
        assert identity_maps(catalog.metadata)[1][ids[1]] == ids[0]
        assert movie.url and movie.director == left.catalog.get(mine).director
        assert custom(path, number)["Shelf"] == "B2"
    assert aliases.keys() <= identity_maps(load(left.path).metadata)[1].keys()
    # The next review knows the movie without a pair.
    assert {title for title, _ in rows(compare(left, right, base))} <= {"Other", ""}


def test_settings_of_the_catalog_and_custom_fields(copies):
    def prepare(service):
        add_field(service, "Shelf", "ftList", ("A", "B"))
        add_field(service, "Old")
        set_custom(service, 1, Old="value", Shelf="A")
        service.add_borrower("Ana")

    left, right, base = copies(prepare)
    left.set_catalog_properties(CatalogProperties(owner="Us", site="https://a.test"))
    right.set_catalog_properties(CatalogProperties(owner="Them"))
    for service, choice in ((left, "C"), (right, "D")):
        field = find_field(service, "Shelf")
        service.edit_custom_field_definition(
            field, label=field.label, choices=(*field.choices, choice)
        )
    add_field(left, "Mine", label="My field")
    set_custom(left, 3, Mine="kept")
    delete_field(right, "Old")
    left.add_borrower("Bob")
    right.add_borrower("Cid")
    review = compare(left, right, base)
    status = {field: row.status for (_, field), row in rows(review).items()}
    assert status == {
        "catalog:owner": "Conflict",
        "catalog:site": "Local",
        "field:shelf": "Combine",
        "field:old": "Incoming",
        "field:mine": "Local",
        "borrowers": "Combine",
    }
    assert rows(review)["", "field:old"].values == 1
    choices = review.choices({"Conflict": "Incoming"}, one_sided=True)
    review.apply(choices)
    for path in (left.path, right.path):
        catalog = load(path)
        assert catalog.properties.owner == "Them"
        fields = {f.tag: f for f in custom_field_definitions(catalog.metadata)}
        assert set(fields) == {"Shelf", "Mine"}
        assert fields["Shelf"].choices == ("A", "B", "C", "D")
        assert custom(path, 3)["Mine"] == "kept"
        assert dict(CatalogService(path).borrower_counts()).keys() >= {"Ana", "Bob", "Cid"}
    assert not review.again().open_rows


def test_a_deleted_custom_field_can_come_back_with_its_values(copies):
    def prepare(service):
        add_field(service, "Old")
        set_custom(service, 1, Old="value")

    left, right, base = copies(prepare)
    delete_field(right, "Old")
    review = compare(left, right, base)
    (row,) = review.open_rows
    review.apply({row.key: "Local"})
    assert custom(right.path, 1) == {"Old": "value"}
    assert not review.again().open_rows


def test_loans_flags_and_extras_of_both_copies(copies):
    left, right, base = copies()
    left.check_out(1, "Sam")
    right.check_out(2, "Zoë")
    for service, title in ((left, "One"), (right, "Two")):
        movie = service.catalog.get(3)
        service.replace(3, paste_extras(movie, [{"title": title}], xml=False))
        service.record_activity([3], "view", f"2020-01-0{len(title)}")
    right.record_activity([3], "favorite")
    review = compare(left, right, base)
    found = rows(review)
    assert found["Film 1", "borrower"].status == "Local"
    assert found["Film 3", "extras"].options == ("Local", "Incoming", "Both")
    assert found["Film 3", "favorite"].status == "Incoming"
    review.apply(
        {**review.choices(one_sided=True), found["Film 3", "extras"].key: "Both"},
    )
    for path in (left.path, right.path):
        catalog = load(path)
        assert [catalog.get(n).borrower for n in (1, 2)] == ["Sam", "Zoë"]
        assert sorted(r.title for r in supplementary_rows(catalog.get(3))) == ["One", "Two"]
        assert {event.borrower for event in history(catalog)} == {"Sam", "Zoë"}
        assert activity(catalog.metadata, 3)["favorite"]
    assert not review.again().open_rows


def test_what_is_not_compared_is_said(tmp_path):
    left = CatalogService(tmp_path / "a.json")
    left.add_many([Movie(original_title="One"), Movie(original_title="Two")])
    prepare_copies(left, tmp_path / "common.json", tmp_path / "b.amc")
    left = CatalogService(left.path)
    movie = left.catalog.get(1)
    left.replace(1, replace(movie, extras={**movie.extras, "plot_url": "https://x.test"}))
    left.add(Movie(original_title="Three", extras={"plot_url": "https://y.test"}))
    review = compare(left, CatalogService(tmp_path / "b.amc"), tmp_path / "common.json")
    text = "\n".join(map(str, review.notes()))
    assert "no place for some values of 1 movie(s): Extra value plot_url" in text
    assert "Movie numbers" in text and "Pictures and media files on disk" in text
    (row,) = review.open_rows
    outcome = review.preview({row.key: "Copy"})
    assert any("b.amc has no place" in str(line) for line in outcome.summary())
    review.apply({row.key: "Copy"})
    assert load(left.path).get(3).extras["plot_url"] == "https://y.test"
    assert load(tmp_path / "b.amc").get(3).original_title == "Three"


def test_each_choice_must_fit_its_row(copies):
    left, right, base = copies()
    left.replace(1, replace(left.catalog.get(1), director="Ana"))
    before = left.path.read_bytes(), right.path.read_bytes()
    review = compare(left, right, base)
    (row,) = review.open_rows
    for choices, message in (
        ({row.key: "Incoming"}, "eligible field"),
        ({"nothing": "Local"}, "existing synchronization row"),
        ({9: "Local"}, "existing synchronization row"),
        ({}, "Choose fields"),
    ):
        with pytest.raises(ValueError, match=message):
            review.apply(choices)
    assert (left.path.read_bytes(), right.path.read_bytes()) == before


def test_prepared_copies_have_the_same_ids(tmp_path):
    left = CatalogService(tmp_path / "a.json")
    left.add(Movie(original_title="One", director="Ana"))
    assert KEY not in left.catalog.metadata
    assert not prepare_copies(left, tmp_path / "c.amc", tmp_path / "b.amc")
    ids = {load(tmp_path / name).movie_id(1) for name in ("a.json", "b.amc", "c.amc")}
    assert len(ids) == 1
    letters = CatalogService(tmp_path / "x.json")
    letters.add(Movie(original_title="黒澤"))
    with pytest.raises(ValueError, match="Western European letters"):
        prepare_copies(letters, tmp_path / "y.json", tmp_path / "z.amc")
    assert not (tmp_path / "y.json").exists()


def test_lists_with_one_origin_are_combined():
    assert merged_items("abc", "acx", "abcy") == list("acxy")
    assert merged_views(["1", "2"], ["1", "2", "3"], ["2", "3", "4"]) == ["2", "3", "4"]
    assert merged_views(["1"], ["1", "1"], ["1", "1"]) == ["1", "1"]
