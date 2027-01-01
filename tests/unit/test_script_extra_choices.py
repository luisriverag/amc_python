"""Each Extra that a script adds, removes or changes can be left out."""

import base64
import io
import itertools

import pytest
from PIL import Image

from amc.application import CatalogService
from amc.model import Movie
from amc.picture_tools import PictureJob, preview_pictures
from amc.script_choices import keep_choices, script_choices
from amc.script_pictures import SCRIPT_PICTURES, apply_previews, new_pictures
from amc.script_questions import Offer, page_address
from amc.script_runtime import preview_catalog_script
from amc.storage import load
from amc.supplementary import paste_extras, supplementary_rows

KEY = "native_supplementary_records"


def picture(color):
    data = io.BytesIO()
    Image.new("RGB", (6, 4), color).save(data, "PNG")
    return data.getvalue()


def run(tmp_path, movie, body, **options):
    script = tmp_path / "extras.ifs"
    script.write_text(f"var i: integer; begin {body} end.", encoding="utf-8")
    return preview_catalog_script(script, movie, **options)


def movie_with(*titles):
    records = [{"title": title, "description": "d", "url": "u"} for title in titles]
    return paste_extras(Movie(1, title="One", director="Before"), records, xml=False)


def titles(movie):
    return [record["title"] for record in movie.extras.get(KEY, [])]


def test_extras_are_separate_choices(tmp_path):
    movie = movie_with("A", "B", "C")
    preview = run(
        tmp_path,
        movie,
        "DeleteExtra(1); SetExtraField(0, extraFieldTitle, 'A2'); "
        "SetExtraField(0, extraFieldDescription, 'new'); "
        "i := AddExtra; SetExtraField(i, extraFieldTitle, 'D'); "
        "i := AddExtra; SetExtraField(i, extraFieldTitle, 'E'); SetField(fieldDirector, 'After');",
    )
    choices = script_choices(preview)
    labels = [choice.label for choice in choices]
    assert labels == [
        "Director",
        "Remove Extra 2 “B”",
        "Extra 1 “A”: Title",
        "Extra 1 “A”: Description",
        "Add Extra 3 “D”",
        "Add Extra 4 “E”",
    ]
    before = movie.to_dict()

    def kept(*names):
        result = keep_choices(movie, preview, {labels.index(name) for name in names}, {})
        assert result is not None and movie.to_dict() == before
        return result.movie

    assert titles(kept("Add Extra 4 “E”")) == ["A", "B", "C", "E"]
    assert titles(kept("Remove Extra 2 “B”", "Add Extra 3 “D”")) == ["A", "C", "D"]
    changed = kept("Extra 1 “A”: Description")
    assert changed.extras[KEY][0]["description"] == "new" and titles(changed) == ["A", "B", "C"]
    assert changed.director == "Before"
    assert kept("Director").extras == movie.extras
    # Every choice together is what the script proposed.
    assert kept(*labels) == preview.movie


def test_every_subset_of_extras_matches_a_simple_model(tmp_path):
    movie = movie_with("A", "B")
    preview = run(
        tmp_path,
        movie,
        "DeleteExtra(0); i := AddExtra; SetExtraField(i, extraFieldTitle, 'N'); "
        "SetExtraField(0, extraFieldTitle, 'B2');",
    )
    labels = [choice.label for choice in script_choices(preview)]
    for size in range(1, len(labels) + 1):
        for chosen in itertools.combinations(range(len(labels)), size):
            names = {labels[index] for index in chosen}
            result = keep_choices(movie, preview, chosen, {})
            expected = [] if "Remove Extra 1 “A”" in names else ["A"]
            expected.append("B2" if "Extra 2 “B”: Title" in names else "B")
            expected += ["N"] if "Add Extra 2 “N”" in names else []
            assert titles(result.movie) == expected, names


def test_a_new_order_is_its_own_choice(tmp_path):
    movie = movie_with("A", "B", "C")
    preview = run(
        tmp_path,
        movie,
        "SetExtraField(2, extraFieldNumber, '1'); SetExtraField(0, extraFieldTitle, 'C2');",
    )
    labels = [choice.label for choice in script_choices(preview)]
    assert labels == ["Order of Extras", "Extra 3 “C”: Title"]
    assert titles(keep_choices(movie, preview, {0}, {}).movie) == ["C", "A", "B"]
    assert titles(keep_choices(movie, preview, {1}, {}).movie) == ["A", "B", "C2"]
    assert titles(preview.movie) == ["C2", "A", "B"]


@pytest.fixture
def staged(tmp_path):
    """A catalog with one old stored picture, and a preview that adds two new ones."""
    service = CatalogService(tmp_path / "movies.json")
    old = base64.b64encode(picture("blue")).decode()
    records = [{"title": "Old", "picture_base64": old}]
    service.add(paste_extras(Movie(title="One"), records, xml=False))
    preview = run(
        tmp_path,
        service.catalog.get(1),
        "ImportPicture('new.png'); i := AddExtra; SetExtraField(i, extraFieldTitle, 'New'); "
        "ImportExtraPicture(i, 'new.png');",
        file_inputs={"new.png": picture("red")},
    )
    return service, preview


@pytest.mark.parametrize("storage", SCRIPT_PICTURES)
def test_new_pictures_go_to_the_chosen_place(staged, storage):
    service, preview = staged
    root = service.path.parent
    assert new_pictures(service.catalog.get(1), preview.movie) == {(1, None), (1, 1)}
    before = service.path.read_bytes()
    result = apply_previews(service, [preview], storage)
    movie = load(service.path).get(1)
    old, new = movie.extras[KEY]
    # The picture that was there already stays where it was.
    assert old == {**old, "picture_base64": base64.b64encode(picture("blue")).decode()}
    folder = root / "movies_pics"
    if storage == "store":
        assert movie.extras["native_picture_base64"] and new["picture_base64"]
        assert not folder.exists() and result.changed == 0
    else:
        assert "native_picture_base64" not in movie.extras and not new.get("picture_base64")
        place = root if storage == "catalog_folder" else folder
        assert result.changed == 2 and not result.problems
        for link in (movie.picture, new["picture_path"]):
            found = place / link.replace("\\", "/").rpartition("/")[2]
            assert found.is_file()
            assert (link == str(found.resolve())) == (storage == "link")
        check = preview_pictures(load(service.path), service.path, [1], PictureJob("store"))
        assert not check.problems
    service.undo()
    assert load(service.path).get(1) == load_bytes(root, before)


def load_bytes(root, data):
    copy = root / "copy.json"
    copy.write_bytes(data)
    return load(copy).get(1)


@pytest.mark.parametrize("storage", ["pictures_folder", "link", "catalog_folder"])
def test_a_failed_save_leaves_no_picture_files(staged, storage, monkeypatch):
    service, preview = staged
    before = service.path.read_bytes()
    files = set(service.path.parent.rglob("*"))

    def fail(*_args, **_options):
        raise OSError("disk full")

    monkeypatch.setattr(service, "apply_script_movies", fail)
    with pytest.raises(OSError, match="disk full"):
        apply_previews(service, [preview], storage)
    assert service.path.read_bytes() == before
    assert set(service.path.parent.rglob("*")) == files


def test_a_left_out_picture_makes_no_file(staged):
    service, preview = staged
    labels = [choice.label for choice in script_choices(preview)]
    wanted = {index for index, label in enumerate(labels) if "Picture" not in label}
    kept = keep_choices(service.catalog.get(1), preview, wanted, {})
    # The added Extra brings its own picture. Only the movie picture is left out.
    result = apply_previews(service, [kept], "pictures_folder")
    assert result.changed == 1 and not load(service.path).get(1).picture
    assert len(list((service.path.parent / "movies_pics").iterdir())) == 1
    with pytest.raises(ValueError, match="how to keep"):
        apply_previews(service, [kept], "remove")
    assert supplementary_rows(load(service.path).get(1))[1].title == "New"


def test_offers_have_headings_and_addresses(tmp_path):
    seen = []

    def choose(title, message, labels):
        seen.append((title, message, labels))
        return 1

    body = (
        "PickTreeClear; PickTreeTitle('Movies'); PickTreeAdd('Exact', ''); "
        "PickTreeAdd('Beta', 'https://b.test/'); PickTreeAdd('Alpha', 'https://a.test/'); "
        "PickTreeAdd('Empty', ''); PickTreeMoreLink('next'); {}PickTreeExec(a);"
    )
    script = tmp_path / "pick.ifs"
    for sort in ("", "PickTreeSort; "):
        script.write_text(f"var a: string; begin {body.format(sort)} end.", encoding="utf-8")
        preview_catalog_script(script, Movie(1), choose_tree=choose)
    title, message, offer = seen[0]
    assert (title, message, offer) == ("Movies", "", ("Beta", "Alpha", "More results…"))
    assert offer.kind == "tree" and offer.more and offer.heading(0) == "Exact"
    assert offer.address(1) == "https://a.test/" and offer.address(2) == ""
    assert list(offer.groups()) == [("Exact", (0, 1)), ("Empty", ())]
    assert list(seen[1][2].groups()) == [("Empty", ()), ("Exact", (0, 1))]
    assert list(seen[1][2]) == ["Alpha", "Beta", "More results…"]


def test_sorted_root_choices_and_clear(tmp_path):
    seen = []
    script = tmp_path / "pick.ifs"
    script.write_text(
        "var a: string; begin PickTreeClear; PickTreeAdd('Middle', 'm'); "
        "PickTreeAdd('Alpha', ''); PickTreeAdd('First', 'f'); PickTreeAdd('Zulu', ''); "
        "PickTreeSort; PickTreeExec(a); PickTreeClear; PickTreeAdd('Zulu', ''); "
        "PickTreeAdd('Last', 'l'); PickTreeAdd('Alpha', ''); PickTreeExec(a); end.",
        encoding="utf-8",
    )

    def choose(title, message, labels):
        seen.append(labels)
        return 0

    preview_catalog_script(script, Movie(1), choose_tree=choose)
    assert list(seen[0].groups()) == [("Alpha", (0,)), ("", (1,)), ("Zulu", ())]
    assert seen[0].address(1) == "m"
    assert list(seen[1].groups()) == [("Zulu", (0,)), ("Alpha", ())]


def test_groups_follow_a_sorted_list():
    offer = Offer("cab", headings=["Z", "Y"], places=[1, 1, 0], addresses="123")
    assert list(offer.groups()) == [("Y", (0, 1)), ("Z", (2,))]
    assert list(Offer(["x"]).groups()) == [("", (0,))] and Offer(["x"]).heading(0) == ""


@pytest.mark.parametrize(
    "address, opens",
    [
        ("https://example.test/title?id=1", True),
        (" http://example.test ", True),
        ("tt0078748", False),
        ("file:///etc/passwd", False),
        ("javascript:alert(1)", False),
        ("https://good.test@evil.test/", False),
        ("https://[bad", False),
        ("https://example.test/a b", False),
        ("https:///x", False),
    ],
)
def test_only_web_pages_can_be_opened(address, opens):
    assert bool(page_address(address)) is opens


def test_review_again_after_excluding_empty_fields(tmp_path):
    from amc.web_scripts import protect_fields

    movie = movie_with("A", "B")
    preview = run(
        tmp_path,
        movie,
        "DeleteExtra(1); SetExtraField(0, extraFieldTitle, 'New'); SetField(fieldDirector, '');",
    )
    filtered = protect_fields(movie, preview, {})
    assert filtered is not None
    assert [choice.label for choice in script_choices(filtered)] == ["Extra 1 “A”: Title"]
    assert titles(filtered.movie) == ["New", "B"] and filtered.movie.director == "Before"


def test_separate_extra_picture_policy(staged, monkeypatch):
    service, preview = staged
    before = service.path.read_bytes()
    with monkeypatch.context() as changes:

        def fail(*args, **kwargs):
            raise OSError("disk full")

        changes.setattr(service, "apply_script_movies", fail)
        files = set(service.path.parent.rglob("*"))
        with pytest.raises(OSError):
            apply_previews(service, [preview], "catalog_folder", extra_storage="link")
        assert files == set(service.path.parent.rglob("*"))
    apply_previews(service, [preview], "store", extra_storage="link")
    movie = service.catalog.get(1)
    assert movie.extras["native_picture_base64"]
    assert movie.extras[KEY][1]["picture_path"].startswith(str(service.path.parent))
    service.undo()
    assert load(service.path).get(1) == load_bytes(service.path.parent, before)
