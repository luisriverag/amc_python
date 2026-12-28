from dataclasses import replace
from pathlib import Path
from zipfile import ZipFile

import pytest

from amc.application import CatalogService
from amc.custom_fields import custom_field_definitions, editable_custom_fields
from amc.grouping import group_fields, group_movies
from amc.identity import activity
from amc.model import Movie
from amc.schema_review import plan_field_change
from amc.script_runtime import ScriptCancelled, preview_catalog_script


@pytest.mark.parametrize(
    ("extension", "namespace"), [(".json", "native"), (".json", "amc_xml"), (".amc", "native")]
)
def test_schema_review(tmp_path, extension, namespace):
    service = CatalogService(tmp_path / ("movies" + extension))
    service.add(Movie(number=1, title="First"))
    for name in ("Code", "Detail"):
        service.add_custom_field_definition(
            namespace=namespace, tag=name, label=name, field_type="ftString"
        )

    def plan(**changes):
        source = service.catalog
        return plan_field_change(source, custom_field_definitions(source.metadata)[0], **changes)

    initial = plan(tag="Code", kind="ftString", position=1, fill="42")
    assert initial.filled == 1
    service.replace_catalog(initial.catalog)
    with pytest.raises(ValueError, match="Movie 1"):
        plan(tag="Code", kind="ftBoolean", position=2)
    with pytest.raises(ValueError, match="already exists"):
        plan(tag="Detail", kind="ftString", position=2)
    changed = plan(tag="IDCode", kind="ftInteger", position=2)
    assert changed.populated == 1
    assert custom_field_definitions(service.catalog.metadata)[0].tag == "Code"
    service.replace_catalog(changed.catalog)

    def values():
        catalog = CatalogService(service.path).catalog
        return [(f.tag, f.value) for f in editable_custom_fields(catalog.get(1), catalog.metadata)]

    assert values() == [("Detail", ""), ("IDCode", "42")]
    backup = service.path.parent / ".amc-backups" / service.path.name / ("before-batch" + extension)
    assert custom_field_definitions(CatalogService(backup).catalog.metadata)[0].tag == "Code"
    removed = plan_field_change(
        service.catalog,
        custom_field_definitions(service.catalog.metadata)[1],
        tag="IDCode",
        kind="ftInteger",
        position=2,
        remove=True,
    )
    service.replace_catalog(removed.catalog)
    assert values() == [("Detail", "")]
    service.undo()
    assert values() == [("Detail", ""), ("IDCode", "42")]


@pytest.mark.parametrize("extension", [".json", ".amc"])
def test_script_source_history(tmp_path, extension):
    service = CatalogService(tmp_path / ("movies" + extension))
    service.add(Movie(number=1, title="First"))
    service.enable_identities()
    service.apply_script_movies(
        [replace(service.catalog.get(1), director="A")],
        script_name="Test.ifs",
        source_hash="a" * 64,
    )

    def sources(number):
        return activity(CatalogService(service.path).catalog.metadata, number)["script_sources"]

    assert set(sources(1)) == {"director"}
    service.renumber(5)
    assert sources(5)["director"]["script"] == "Test.ifs"
    service.replace(5, replace(service.catalog.get(5), director="B"))
    assert sources(5)["director"]["edited"]
    service.undo()
    assert "edited" not in sources(5)["director"]


@pytest.mark.parametrize("extension", [".json", ".amc"])
def test_original_anime_import_search_apply_reopen_and_undo(tmp_path, extension):
    root = Path(__file__).resolve().parents[2]
    script = tmp_path / "AnimeNfo.ifs"
    with ZipFile(root / "tools/packaging/extras/amc-4.2.3.3-scripts.zip") as archive:
        script.write_bytes(archive.read(script.name))
    tape = root / "tests/fixtures/script-replays" / (script.name + ".json")
    service = CatalogService(tmp_path / ("movies" + extension))
    added = service.add(Movie(title="Example", year=1999))
    service.set_script_locks(["year"])
    movie = service.catalog.get(added.number)
    baseline = service.path.read_bytes()

    def choose(_title, _more, entries):
        assert entries == ("First result", "Second result")
        return 1

    preview = preview_catalog_script(
        script,
        movie,
        metadata=service.catalog.metadata,
        inputs=("Example",),
        choose_tree=choose,
        responses=tape,
    )
    assert service.path.read_bytes() == baseline
    assert preview.movie.original_title == "Second result"
    assert (preview.movie.year, preview.movie.country) == (1999, "Japan")
    assert preview.movie.extras["native_picture_base64"]
    service.apply_script_movies([preview.movie], script_name=script.name)
    persisted = CatalogService(service.path).catalog.get(movie.number)
    assert (persisted.original_title, persisted.year) == ("Second result", 1999)
    assert (
        persisted.extras["native_picture_base64"] == preview.movie.extras["native_picture_base64"]
    )
    service.undo()
    assert CatalogService(service.path).catalog.get(movie.number).to_dict() == movie.to_dict()


def test_original_365dni_html_details_and_artwork_reopen(tmp_path):
    root = Path(__file__).resolve().parents[2]
    script = tmp_path / "365dni.cz.ifs"
    with ZipFile(root / "tools/packaging/extras/amc-4.2.3.3-scripts.zip") as archive:
        script.write_bytes(archive.read(script.name))
    tape = root / "tests/fixtures/script-replays" / (script.name + ".json")
    service = CatalogService(tmp_path / "movies.amc")
    added = service.add(Movie(title="Example"))
    movie = service.catalog.get(added.number)
    preview = preview_catalog_script(script, movie, inputs=("Example",), responses=tape)
    assert preview.movie.comments == "Synthetic test."
    assert preview.movie.extras["native_picture_base64"]
    service.apply_script_movies([preview.movie], script_name=script.name)
    saved = CatalogService(service.path).catalog.get(movie.number)
    assert (saved.original_title, saved.translated_title, saved.year) == (
        "Example",
        "Priklad",
        2007,
    )
    assert (saved.category, saved.country, saved.length) == ("Drama", "Czechia", 91)
    assert saved.extras["native_picture_base64"] == preview.movie.extras["native_picture_base64"]


def test_grouping_separators():
    movie = Movie(number=1, actors="Doe, Jane; Sam; Sam", category="A;B,C;")
    fields = group_fields({})
    actors = group_movies([movie], {}, fields["Actors"])
    assert {group.key: list(group.movies) for group in actors} == {
        "Doe, Jane": [movie],
        "Sam": [movie],
    }
    categories = group_movies([movie], {}, fields["Category"])
    assert [group.key for group in categories] == ["A", "B", "C"]


@pytest.mark.parametrize("ext", [".amc", ".json"])
@pytest.mark.parametrize("filename", ["SwapFields.ifs", "XMLImport.ifs", "Add Actor Extra.ifs"])
def test_v1_local_script_workflow_and_failed_write_recovery(tmp_path, monkeypatch, ext, filename):
    root = Path(__file__).resolve().parents[2] / "tools/packaging/extras"
    script = tmp_path / filename
    if filename == "Add Actor Extra.ifs":
        script.write_bytes((root / filename).read_bytes())
    else:
        with ZipFile(root / "amc-4.2.3.3-scripts.zip") as archive:
            script.write_bytes(archive.read(filename))
    service = CatalogService(tmp_path / ("catalog" + ext))
    initial = service.add(
        Movie(title="Example", year=1998, director="Director", producer="Producer")
    )
    movie = service.catalog.get(initial.number)
    before = service.path.read_bytes()
    options = {
        "SwapFields.ifs": {"selected_fields": ("director", "producer")},
        "XMLImport.ifs": {
            "inputs": ("source.xml", "Example"),
            "pick_indices": (0,),
            "file_inputs": {
                "source.xml": (
                    b'<AntMovieCatalog><Catalog><Contents><Movie OriginalTitle="Example" '
                    b'TranslatedTitle="Example" Year="2001"/></Contents></Catalog></AntMovieCatalog>'
                )
            },
        },
        "Add Actor Extra.ifs": {"parameters": {"Actor": "Example Actor", "Role": "Example Role"}},
    }
    proposal = preview_catalog_script(script, movie, **options[filename])
    assert proposal.changes and service.path.read_bytes() == before

    def fail(_catalog):
        raise OSError("test interrupted save")

    with monkeypatch.context() as patch:
        patch.setattr(service, "_write", fail)
        with pytest.raises(OSError, match="interrupted save"):
            service.apply_script_movies([proposal.movie], script_name=filename)
    assert service.path.read_bytes() == before and not service.can_redo
    service.apply_script_movies([proposal.movie], script_name=filename)
    reopened = CatalogService(service.path).catalog.get(movie.number)
    if filename == "SwapFields.ifs":
        assert (reopened.director, reopened.producer) == ("Producer", "Director")
    elif filename == "XMLImport.ifs":
        assert reopened.year == 2001
    else:
        (extra,) = reopened.extras["native_supplementary_records"]
        assert (extra["title"], extra["description"]) == ("Example Actor", "Example Role")
    service.undo()
    assert CatalogService(service.path).catalog.get(movie.number) == movie


def test_original_bdfci_xml_search_choice_cancellation_and_apply(tmp_path):
    root = Path(__file__).resolve().parents[2]
    script = tmp_path / "BDFCI (FR).ifs"
    with ZipFile(root / "tools/packaging/extras/amc-4.2.3.3-scripts.zip") as archive:
        script.write_bytes(archive.read(script.name))
    tape = root / "tests/fixtures/script-replays" / (script.name + ".json")
    service = CatalogService(tmp_path / "movies.amc")
    added = service.add(Movie(title="Example"))
    movie = service.catalog.get(added.number)
    before = service.path.read_bytes()

    def preview(choose_tree):
        return preview_catalog_script(
            script, movie, inputs=("Example",), choose_tree=choose_tree, responses=tape
        )

    with pytest.raises(ScriptCancelled):
        preview(lambda *_: None)
    assert service.path.read_bytes() == before

    def choose(_title, _more, entries):
        assert entries == ("Premier exemple (First Example)", "Deuxième exemple (Second Example)")
        return 1

    proposal = preview(choose)
    assert service.path.read_bytes() == before
    service.apply_script_movies([proposal.movie], script_name=script.name)
    saved = CatalogService(service.path).catalog.get(movie.number)
    assert (saved.original_title, saved.translated_title, saved.year) == (
        "Second Example",
        "Deuxième exemple",
        2008,
    )
    assert (saved.actors, saved.director, saved.country, saved.category) == (
        "Camille",
        "Claude",
        "France, Belgique",
        "Drame, Comédie",
    )
    service.undo()
    assert CatalogService(service.path).catalog.get(movie.number) == movie


@pytest.mark.parametrize("ext", [".amc", ".json"])
def test_three_way_sync(tmp_path, monkeypatch, ext):
    from amc import sync
    from amc.storage import copy_catalog
    from amc.sync import SyncReview

    base = CatalogService(tmp_path / ("base" + ext))
    base.add(Movie(title="Original", number=1))
    base.enable_identities()
    a, b = (tmp_path / (name + ext) for name in ("left", "right"))
    for path in (a, b):
        copy_catalog(base.path, path)
    left, right = CatalogService(a), CatalogService(b)
    right.renumber(5)
    left.replace(
        1, replace(left.catalog.get(1), director="Left", producer="First", category="Same")
    )
    right.replace(5, replace(right.catalog.get(5), year=2000, producer="Second", category="Same"))
    plan = SyncReview(left, b, base.path)
    assert {r.status for r in plan.rows} == {"Local", "Incoming", "Conflict", "Identical"}
    choices = {
        i: "Incoming" if r.status == "Conflict" else r.status
        for i, r in enumerate(plan.rows)
        if r.status != "Identical"
    }
    before = a.read_bytes(), b.read_bytes()
    install = sync.replace_and_sync_directory

    def fail(source, destination):
        if destination == b:
            raise OSError("second failed")
        install(source, destination)

    with monkeypatch.context() as patch:
        patch.setattr(sync, "replace_and_sync_directory", fail)
        with pytest.raises(OSError, match="second failed"):
            plan.apply(choices)
    assert before == (a.read_bytes(), b.read_bytes())
    with pytest.raises(ValueError, match="changed"):
        plan.apply(choices)
    backups = SyncReview(left, b, base.path).apply(choices)
    assert tuple(p.read_bytes() for p in backups) == before
    assert left.catalog.get(1).producer == "Second"
    assert left.catalog.get(1).year == 2000
    assert CatalogService(b).catalog.get(5).director == "Left"
    assert all(r.status == "Identical" for r in SyncReview(left, b, base.path).rows)


@pytest.mark.parametrize("ext", [".amc", ".json"])
def test_three_way_sync_propagates_only_explicit_unchanged_deletions(tmp_path, monkeypatch, ext):
    from amc import sync
    from amc.storage import copy_catalog
    from amc.sync import SyncReview

    base = CatalogService(tmp_path / ("base" + ext))
    for title in ("Anchor", "Local deletion", "Incoming deletion", "Changed", "Deleted twice"):
        base.add(Movie(title=title))
    base.enable_identities()
    a, b = (tmp_path / (name + ext) for name in ("left", "right"))
    for path in (a, b):
        copy_catalog(base.path, path)
    left, right = CatalogService(a), CatalogService(b)
    left.remove(2)
    right.remove(3)
    right.remove(4)
    left.replace(4, replace(left.catalog.get(4), borrower="Sam"))
    left.remove(5)
    right.remove(5)
    before = (a.read_bytes(), b.read_bytes(), base.path.read_bytes())
    plan = SyncReview(left, b, base.path)
    indices = {row.status: index for index, row in enumerate(plan.rows)}
    assert set(indices) == {"Deleted locally", "Deleted in incoming", "Deletion conflict"}
    with pytest.raises(ValueError, match="cannot override"):
        plan.pair_movies(1, 3, 2)
    with pytest.raises(ValueError, match="eligible field"):
        plan.apply({indices["Deletion conflict"]: "Incoming"})
    with pytest.raises(ValueError, match="existing synchronization row"):
        plan.apply({-1: "Incoming"})
    assert (a.read_bytes(), b.read_bytes(), base.path.read_bytes()) == before
    choices = {indices["Deleted locally"]: "Delete", indices["Deleted in incoming"]: "Delete"}
    install = sync.replace_and_sync_directory

    def fail(source, destination):
        if destination == b:
            raise OSError("second failed")
        install(source, destination)

    with monkeypatch.context() as patch:
        patch.setattr(sync, "replace_and_sync_directory", fail)
        with pytest.raises(OSError, match="second failed"):
            plan.apply(choices)
    assert (a.read_bytes(), b.read_bytes(), base.path.read_bytes()) == before
    backups = SyncReview(left, b, base.path).apply(choices)
    assert tuple(path.read_bytes() for path in backups) == before[:2]
    assert [movie.number for movie in left.catalog] == [1, 4]
    assert [movie.number for movie in CatalogService(b).catalog] == [1]
    assert left.catalog.get(4).borrower == "Sam"
    assert base.path.read_bytes() == before[2]
    assert [row.status for row in SyncReview(left, b, base.path).rows] == ["Deletion conflict"]


@pytest.mark.parametrize("ext", [".amc", ".json"])
def test_three_way_manual_pair_is_review_only_and_preserves_ids(tmp_path, ext):
    from amc.sync import SyncReview

    left, right, base = (
        CatalogService(tmp_path / (name + ext)) for name in ("left", "right", "base")
    )
    left.add(Movie(title="Example", year=1990, checked=True))
    right.add(Movie(title="Example", year=2000, director="Incoming"))
    base.add(Movie(number=1, title="Example", year=1990))
    left.renumber(3)
    right.renumber(8)
    for service in (left, right, base):
        service.enable_identities()
    before = tuple(s.path.read_bytes() for s in (left, right, base))
    ids = tuple(s.catalog.movie_id(n) for s, n in ((left, 3), (right, 8), (base, 1)))
    plan = SyncReview(left, right.path, base.path, allow_manual=True)
    assert plan.can_pair and [r.status for r in plan.rows] == ["New locally", "New in incoming"]
    plan.pair_movies(1, 3, 8)
    assert not plan.can_pair
    with pytest.raises(ValueError, match="already in a manual pair"):
        plan.pair_movies(1, 3, 8)
    assert tuple(s.path.read_bytes() for s in (left, right, base)) == before
    director = next(i for i, row in enumerate(plan.rows) if row.field == "director")
    plan.apply({director: "Incoming"})
    assert left.catalog.get(3).director == "Incoming"
    assert left.catalog.get(3).year == 1990 and left.catalog.get(3).checked
    assert right.path.read_bytes() == before[1] and base.path.read_bytes() == before[2]
    assert (
        tuple(
            CatalogService(s.path).catalog.movie_id(n)
            for s, n in ((left, 3), (right, 8), (base, 1))
        )
        == ids
    )


def test_duplicate_merge_carries_selected_source(tmp_path):
    service = CatalogService(tmp_path / "copies.json")
    service.add_many([Movie(title="Same", year=2000), Movie(title="Same", year=2000)])
    service.enable_identities()
    service.apply_script_movies(
        [replace(service.catalog.get(2), director="Changed")],
        script_name="sample.ifs",
        source_hash="c" * 64,
    )
    key = service.duplicate_group_key(list(service.catalog))
    service.review_duplicate_group(key, keep=1, choices={"director": 2})
    assert (
        activity(CatalogService(service.path).catalog.metadata, 1)["script_sources"]["director"][
            "script"
        ]
        == "sample.ifs"
    )
    service.undo()
    assert "script_sources" not in activity(service.catalog.metadata, 1)


@pytest.mark.parametrize("ext", [".amc", ".xml"])
def test_original_custom_field_and_extras_after_conversion(tmp_path, ext):
    from pathlib import Path

    from amc.storage import load, save_working_catalog, save_xml
    from amc.supplementary import supplementary_rows

    source = Path(__file__).parents[1] / "fixtures" / "amc-4.2.3-expanded" / ("expanded" + ext)
    original = load(source)
    field = custom_field_definitions(original.metadata)[0]
    for kind in ("ftList", "ftString"):
        plan = plan_field_change(original, field, tag="NewTag", kind=kind, position=1)
        target = tmp_path / (kind + ext)
        (save_xml if ext == ".xml" else save_working_catalog)(plan.catalog, target)
        reopened = load(target)
        definition = custom_field_definitions(reopened.metadata)[0]
        assert definition.tag == "NewTag"
        assert definition.choices == (field.choices if kind == "ftList" else None)
        first = reopened.get(1)
        assert editable_custom_fields(first, reopened.metadata)[0].value == "Café"
        assert supplementary_rows(first) == supplementary_rows(original.get(1))


@pytest.mark.parametrize("ext", [".json", ".amc"])
def test_defaults_only_prefill_new_forms_and_follow_rename(tmp_path, ext):
    from amc.schema_review import new_movie

    service = CatalogService(tmp_path / ("defaults" + ext))
    service.add_custom_field_definition(
        namespace="native", tag="Shelf", label="Shelf", field_type="ftInteger"
    )

    def update(**kw):
        src = service.catalog
        return plan_field_change(
            src, custom_field_definitions(src.metadata)[0], kind="ftInteger", position=1, **kw
        )

    with pytest.raises(ValueError):
        update(tag="Shelf", default="bad")
    service.replace_catalog(update(tag="Shelf", default="7").catalog)
    service.add(Movie(title="Imported"))
    assert not editable_custom_fields(service.catalog.get(1), service.catalog.metadata)[0].value
    service.replace_catalog(update(tag="Room").catalog)
    metadata = CatalogService(service.path).catalog.metadata
    assert editable_custom_fields(new_movie(metadata), metadata)[0].value == "7"
    service.replace_catalog(update(tag="Room", remove=True).catalog)
    assert new_movie(service.catalog.metadata) == Movie()


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("365dni.cz.ifs", "Example"),
        ("AnimeNfo.ifs", "Second result"),
        ("Animenewsnetwork.ifs", "Another Example"),
        ("BDFCI (FR).ifs", "Second Example"),
        ("Cinemagia.ro.ifs", "Example Film"),
        ("Cinéstore.ifs", "Example Film"),
    ],
)
def test_provider_interrupted_native_replacement_with_linked_extra(
    tmp_path, monkeypatch, filename, expected
):
    """Retry after file serialization, with genuine AMC records and offline script replies."""
    from shutil import copytree

    from amc import native
    from amc.supplementary import supplementary_rows

    root = Path(__file__).resolve().parents[2]
    fixtures = root / "tests" / "fixtures"
    folder = copytree(fixtures / "amc-4.2.3-expanded", tmp_path / "working")
    path = folder / "expanded.amc"
    script = tmp_path / filename
    with ZipFile(root / "tools/packaging/extras/amc-4.2.3.3-scripts.zip") as archive:
        script.write_bytes(archive.read(filename))
    service = CatalogService(path)
    service.enable_identities()
    service.set_script_locks(["picture", "year"])
    baseline = path.read_bytes()
    movie = service.catalog.get(1)
    (extra,) = supplementary_rows(movie)
    assert movie.picture and extra.picture
    pictures = {
        folder / name: (folder / name).read_bytes() for name in (movie.picture, extra.picture)
    }
    preview = preview_catalog_script(
        script,
        movie,
        metadata=service.catalog.metadata,
        inputs=("Example",),
        choose_tree=lambda *_: 1,
        responses=fixtures / "script-replays" / (filename + ".json"),
    )
    assert path.read_bytes() == baseline
    assert preview.movie.original_title == expected
    install = native.replace_and_sync_directory

    def interrupt(source, destination):
        if destination == path:
            assert source.stat().st_size > 0
            raise OSError("replacement interrupted")
        install(source, destination)

    with monkeypatch.context() as patch:
        patch.setattr(native, "replace_and_sync_directory", interrupt)
        with pytest.raises(OSError, match="replacement interrupted"):
            service.apply_script_movies([preview.movie], script_name=filename)
    assert path.read_bytes() == baseline
    assert not service.dirty and service.catalog.get(1) == movie
    service.apply_script_movies([preview.movie], script_name=filename)
    saved = CatalogService(path).catalog.get(1)
    assert saved.original_title == expected
    assert (saved.picture, saved.year) == (movie.picture, movie.year)
    assert supplementary_rows(saved) == [extra]
    assert saved.extras["native_custom_values"] == movie.extras["native_custom_values"]
    assert all(p.read_bytes() == body for p, body in pictures.items())
    service.undo()
    assert CatalogService(path).catalog.get(1) == movie
    assert all(p.read_bytes() == body for p, body in pictures.items())
