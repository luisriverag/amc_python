"""A script update changes all its files or none, and can be taken back."""

import json
import os
import subprocess
import sys

import pytest

from amc import script_versions
from amc.model import Movie
from amc.script_runtime import preview_catalog_script, save_catalog_script
from amc.script_updates import (
    ChangedFilesError,
    back_differences,
    differences,
    go_back,
    install_update,
    plan_update,
    review_back,
    review_update,
)
from amc.script_versions import VERSIONS, recover
from amc.script_versions import script_versions as older

OLD = b"uses Helper;\nbegin SetField(fieldComments, Text); end."
NEW = b"uses Helper, Extra;\nbegin SetField(fieldComments, Text + More); end."
HELPER = b"unit Helper;\nconst Text='old';\nend."
HELPER2 = b"unit Helper;\nconst Text='new'; Other='x';\nend."
EXTRA = b"unit Extra;\nconst More='+more';\nend."
FEED = {"helper": HELPER2, "extra": EXTRA}


class Killed(BaseException):
    """Stands for a program that stops at once."""


@pytest.fixture
def folder(tmp_path):
    root = tmp_path / "Scripts"
    root.mkdir()
    (root / "a.ifs").write_bytes(OLD)
    (root / "b.ifs").write_bytes(OLD)
    (root / "Helper.pas").write_bytes(HELPER)
    return root


def fetch(name):
    if name not in FEED:
        raise ValueError(f"AMC publisher unit missing or ambiguous: {name}")
    return FEED[name]


def review(folder, payload=NEW, source=fetch, name="a.ifs", **options):
    return review_update(folder / name, folder, payload, source, **options)


def files(folder):
    """Return the scripts and units, without older versions and half-written copies."""
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file() and VERSIONS not in path.parts and path.suffix != ".tmp"
    }


def result(folder, name="a.ifs"):
    return preview_catalog_script(folder / name, Movie(1)).movie.comments


def test_review_shows_units_users_and_origin_without_writing(folder):
    before = files(folder)
    found = review(folder)
    assert found.is_new and found.origin == ("own", "") and len(found.sha256) == 64
    extra, helper = found.units
    assert (extra.name, extra.current, extra.choices) == ("extra", None, ("private", "shared"))
    assert extra.origin == ("missing", "") and extra.filename == "Extra.pas"
    assert helper.users == ("b.ifs",) and helper.filename == "Helper.pas"
    assert helper.choices == ("private", "shared", "keep") and helper.origin[0] == "own"
    texts = dict(differences(found))
    assert list(texts) == ["a.ifs", "Extra.pas", "Helper.pas"]
    assert "-const Text='old';" in texts["Helper.pas"] and "+const More" in texts["Extra.pas"]
    assert files(folder) == before and not (folder / VERSIONS).exists()


def test_private_units_leave_the_other_scripts_alone(folder):
    found = review(folder)
    with pytest.raises(ChangedFilesError) as error:
        install_update(found, {})
    assert error.value.names == ("a.ifs",)
    assert files(folder) == {"a.ifs": OLD, "b.ifs": OLD, "Helper.pas": HELPER}
    install_update(found, {}, replace_changed=True)
    assert (result(folder), result(folder, "b.ifs")) == ("new+more", "old")
    assert files(folder)["Helper.pas"] == HELPER and files(folder)["a.ifs.bak"] == OLD
    # The same revision again has nothing new, and the installed copy is known.
    again = review(folder)
    assert not again.is_new and again.origin[0] == "installed"
    install_update(review(folder, NEW + b" "), {})
    assert result(folder) == "new+more"


def test_shared_units_replace_the_file_and_keep_its_name(folder):
    (folder / "Helper.pas").rename(folder / "HELPER.PAS")
    found = review(folder)
    with pytest.raises(ChangedFilesError) as error:
        install_update(found, {"helper": "shared", "extra": "shared"})
    assert error.value.names == ("HELPER.PAS", "a.ifs")
    install_update(found, {"helper": "shared", "extra": "shared"}, replace_changed=True)
    assert files(folder).keys() == {"a.ifs", "a.ifs.bak", "b.ifs", "HELPER.PAS", "Extra.pas"}
    assert (result(folder), result(folder, "b.ifs")) == ("new+more", "new")


def test_a_shared_unit_must_not_break_another_script(folder):
    (folder / "b.ifs").write_bytes(b"uses Helper; const Other='mine'; begin end.")
    before = files(folder)
    found = review(folder)
    with pytest.raises(ValueError, match=r"would stop these scripts: b\.ifs"):
        plan_update(found, {"helper": "shared"})
    assert files(folder) == before
    install_update(found, {}, replace_changed=True)
    assert result(folder) == "new+more"


def test_an_old_private_unit_is_kept_or_replaced(folder):
    install_update(review(folder), {}, replace_changed=True)
    newer = {**FEED, "helper": b"unit Helper;\nconst Text='third';\nend."}
    found = review(folder, source=newer.__getitem__)
    (extra, helper) = found.units
    assert helper.private and helper.new and extra.private and extra.new is None
    install_update(review(folder, NEW + b"\n", newer.__getitem__), {"helper": "keep"})
    assert result(folder) == "new+more"
    # Only the unit is new here. The script text stays the same.
    found = review(folder, NEW + b"\n", newer.__getitem__)
    assert found.is_new and [name for name, _ in differences(found)] == ["Helper.pas"]
    install_update(found, {})
    assert result(folder) == "third+more" and result(folder, "b.ifs") == "old"
    versions = older(folder, "a.ifs")
    go_back(folder, "a.ifs", review_back(folder, "a.ifs", versions[0].id))
    assert result(folder) == "new+more"


def test_bad_choices_are_refused(folder):
    found = review(folder)
    for choices in ({"helper": "x"}, {"extra": "keep"}, {"nothing": "keep"}):
        with pytest.raises(ValueError):
            install_update(found, choices, replace_changed=True)
    assert files(folder)["a.ifs"] == OLD


@pytest.mark.parametrize(
    "payload, message",
    [
        (b"", "empty file"),
        (b"  \r\n", "empty file"),
        (b"<!DOCTYPE html><title>Not found</title>", "did not send a script"),
        (b"\xef\xbb\xbf<html><body>404</body></html>", "did not send a script"),
        (NEW[:-6], "expected|unexpected|end"),
        (b"begin \0 end.", "did not send a script"),
        (b"x" * (2 * 1024 * 1024), "size limit"),
        (b"uses Unknown; begin end.", "unknown"),
    ],
)
def test_bad_downloads_change_nothing(folder, payload, message):
    before = files(folder)
    with pytest.raises(ValueError, match=message):
        review(folder, payload)
    assert files(folder) == before and not (folder / VERSIONS).exists()


@pytest.mark.parametrize(
    "unit",
    [b"", b"<html></html>", b"unit Other;\nconst More='x';\nend.", EXTRA[:-4], b"begin end."],
)
def test_wrong_units_change_nothing(folder, unit):
    before = files(folder)
    with pytest.raises(ValueError):
        review(folder, source={**FEED, "extra": unit}.__getitem__)
    assert files(folder) == before
    # A bad copy of a unit that is installed already does not stop the update.
    found = review(folder, source={**FEED, "helper": unit}.__getitem__)
    helper = found.units[1]
    assert helper.new is None and helper.note and helper.choices == ("keep",)
    install_update(found, {}, replace_changed=True)
    assert result(folder) == "old+more"


def test_a_lost_connection_during_a_unit_changes_nothing(folder):
    def lost(name):
        raise OSError("connection lost")

    before = files(folder)
    with pytest.raises(OSError):
        review(folder, source=lost)
    assert files(folder) == before


CHOICES = [{}, {"helper": "shared", "extra": "shared"}]


@pytest.mark.parametrize("error", [OSError("disk full"), Killed()])
@pytest.mark.parametrize("choices", CHOICES)
def test_a_failure_at_each_write_restores_the_old_files(folder, monkeypatch, choices, error):
    found = review(folder)
    before = files(folder)
    write, step = script_versions._put, 0
    while True:
        calls = 0

        def fail(path, data, wanted=step):
            nonlocal calls
            calls += 1
            if calls == wanted + 1:
                raise error
            write(path, data)

        monkeypatch.setattr(script_versions, "_put", fail)
        try:
            install_update(found, choices, replace_changed=True)
        except (OSError, Killed):
            assert files(folder) == before, step
            assert result(folder) == "old" and not older(folder, "a.ifs")
            assert not (folder / VERSIONS / "started.json").exists()
        else:
            break
        step += 1
    # The record, the note, every file and the end of the note.
    assert step >= 6 and result(folder) == "new+more"


STOP = """
import json, os, sys
from pathlib import Path
from amc import script_versions, storage
from amc.script_updates import install_update, review_update, review_back, go_back
sys.path.insert(0, {tests!r})
from test_script_updates import FEED, NEW
folder, step, back, choices = Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3], json.loads(sys.argv[4])
calls, publish = 0, storage.replace_and_sync_directory
unlink = Path.unlink

def stop():
    global calls
    calls += 1
    if calls == step:
        os._exit(9)

def replace(source, target):
    stop()
    publish(source, target)
    stop()

def remove(path, missing_ok=False):
    if path.name == "started.json":
        stop()
    unlink(path, missing_ok=missing_ok)

if back:
    found = review_back(folder, "a.ifs", back)
else:
    found = review_update(folder / "a.ifs", folder, NEW, FEED.__getitem__)
storage.replace_and_sync_directory = replace
Path.unlink = remove
if back:
    go_back(folder, "a.ifs", found)
else:
    install_update(found, choices, replace_changed=True)
"""


def stopped(folder, step, back="", choices=""):
    """Run an update in its own program that stops at a step. Return whether it finished."""
    code = STOP.format(tests=os.path.dirname(__file__))
    command = [sys.executable, "-c", code, str(folder), str(step), back, json.dumps(choices or {})]
    done = subprocess.run(command, capture_output=True, text=True, check=False, timeout=60)
    assert done.returncode in (0, 9), done.stderr
    return done.returncode == 0


@pytest.mark.parametrize("choices", CHOICES)
def test_a_program_that_stops_leaves_the_old_version(folder, choices):
    before = files(folder)
    for step in range(1, 40):
        if stopped(folder, step, choices=choices):
            break
        # Each file is whole at every moment, and the next use puts all old files back.
        for name, data in files(folder).items():
            if name in before and not name.startswith("."):
                assert data in {before[name], NEW, HELPER2}
        recover(folder)
        assert files(folder) == before, step
        assert result(folder) == "old" == result(folder, "b.ifs")
        assert recover(folder) == ""
    assert step > 8 and result(folder) == "new+more"
    # Going back can stop at each step too.
    after = files(folder)
    (version,) = older(folder, "a.ifs")
    for step in range(1, 40):
        if stopped(folder, step, version.id):
            break
        recover(folder)
        assert files(folder) == after, step
    assert step > 6 and result(folder) == "old" == result(folder, "b.ifs")


def test_recovery_leaves_a_file_that_someone_edited_afterwards(folder):
    install = {"helper": "shared", "extra": "shared"}
    step = 1
    while not (folder / "Extra.pas").exists():
        assert not stopped(folder, step, choices=install)
        if not (folder / "Extra.pas").exists():
            recover(folder)
        step += 1
    (folder / "Extra.pas").write_bytes(b"unit Extra;\nconst Mine=1;\nend.")
    assert recover(folder) == "a.ifs"
    assert files(folder)["Extra.pas"] == b"unit Extra;\nconst Mine=1;\nend."
    assert files(folder)["a.ifs"] == OLD and files(folder)["Helper.pas"] == HELPER


def test_going_back_restores_script_and_units_and_can_be_undone(folder):
    install_update(review(folder), {"helper": "shared", "extra": "shared"}, replace_changed=True)
    (version,) = older(folder, "a.ifs")
    assert version.kind == "update" and version.source == "update.antp.be"
    found = review_back(folder, "a.ifs", version.id)
    assert {name for name, _ in back_differences(found)} == {"Helper.pas", "Extra.pas", "a.ifs"}
    go_back(folder, "a.ifs", found)
    assert files(folder) == {
        "a.ifs": OLD,
        "b.ifs": OLD,
        "Helper.pas": HELPER,
        "a.ifs.bak": NEW,
    }
    newest = older(folder, "a.ifs")[0]
    assert newest.kind == "back"
    # The old content came from a person, so another update asks again.
    assert review(folder).origin[0] == "own"
    go_back(folder, "a.ifs", review_back(folder, "a.ifs", newest.id))
    assert (result(folder), result(folder, "b.ifs")) == ("new+more", "new")
    assert review(folder).origin[0] == "installed"


def test_going_back_asks_about_later_changes(folder):
    install_update(review(folder), {}, replace_changed=True)
    (version,) = older(folder, "a.ifs")
    edited = NEW + b" // mine"
    (folder / "a.ifs").write_bytes(edited)
    assert review(folder).origin[0] == "changed"
    found = review_back(folder, "a.ifs", version.id)
    assert found.changed_later == ("a.ifs",)
    with pytest.raises(ChangedFilesError):
        go_back(folder, "a.ifs", found)
    assert files(folder)["a.ifs"] == edited
    go_back(folder, "a.ifs", found, replace_changed=True)
    assert result(folder) == "old" and files(folder)["a.ifs.bak"] == edited


def test_the_copy_of_the_editor_is_an_older_version(folder):
    save_catalog_script(folder / "a.ifs", OLD + b" ")
    (version,) = older(folder, "a.ifs")
    assert (version.id, version.kind) == ("backup", "edit")
    go_back(folder, "a.ifs", review_back(folder, "a.ifs", "backup"))
    assert files(folder)["a.ifs"] == OLD
    with pytest.raises(ValueError, match="no longer available"):
        review_back(folder, "a.ifs", "20260101T000000000000-00000000")


def test_going_back_to_the_bundled_script_removes_the_copy(tmp_path):
    bundled, mine = tmp_path / "bundled", tmp_path / "Scripts"
    bundled.mkdir()
    (bundled / "a.ifs").write_bytes(OLD)
    (bundled / "Helper.pas").write_bytes(HELPER)
    found = review_update(bundled / "a.ifs", mine, NEW, fetch, bundled=bundled)
    assert found.current is None and found.origin[0] == "bundled"
    assert found.units[1].origin[0] == "bundled"
    install_update(found, {})  # No file of a person changes, so nothing asks.
    assert files(mine).keys() - {"a.ifs"} and files(bundled).keys() == {"a.ifs", "Helper.pas"}
    (version,) = older(mine, "a.ifs")
    go_back(mine, "a.ifs", review_back(mine, "a.ifs", version.id), bundled=bundled)
    assert not (mine / "a.ifs").exists()
    newest = older(mine, "a.ifs")[0]
    go_back(mine, "a.ifs", review_back(mine, "a.ifs", newest.id), bundled=bundled)
    preview = preview_catalog_script(mine / "a.ifs", Movie(1), fallback_units_dir=bundled)
    assert preview.movie.comments == "new+more"


def test_a_file_that_changes_after_the_review_stops_the_update(folder):
    found = review(folder)
    (folder / "a.ifs").write_bytes(OLD + b" // later")
    with pytest.raises(ValueError, match="changed on disk"):
        install_update(found, {}, replace_changed=True)
    assert files(folder)["a.ifs"] == OLD + b" // later"
    assert not (folder / ".amc-script-units").exists()


def test_two_updates_cannot_run_together(folder):
    found = review(folder)
    with script_versions._locked(folder):
        with pytest.raises(ValueError, match="Another script update is running"):
            install_update(found, {}, replace_changed=True)
    assert files(folder)["a.ifs"] == OLD


def test_only_some_versions_are_kept(folder):
    for index in range(script_versions.KEPT + 3):
        found = review(folder, NEW + b" " * index)
        install_update(found, {}, replace_changed=True)
    versions = older(folder, "a.ifs")
    assert len(versions) == script_versions.KEPT
    assert versions[0].id > versions[-1].id


@pytest.mark.parametrize(
    "name",
    ["../b.ifs", "/etc/x.ifs", "sub/a.ifs", "movies.amc", ".amc-script-units/x.json", "c:x.pas"],
)
def test_a_changed_record_cannot_write_elsewhere(folder, name):
    install_update(review(folder), {}, replace_changed=True)
    (version,) = older(folder, "a.ifs")
    path = folder / VERSIONS / f"{version.id}.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    document["files"][0]["name"] = name
    path.write_text(json.dumps(document), encoding="utf-8")
    assert version.id not in [item.id for item in older(folder, "a.ifs")]
    (folder / VERSIONS / "started.json").write_text(
        json.dumps({"record": version.id}), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="cannot be read"):
        recover(folder)


def test_links_are_not_followed(folder, tmp_path):
    outside = tmp_path / "outside.pas"
    outside.write_bytes(HELPER)
    (folder / "Helper.pas").unlink()
    try:
        (folder / "Helper.pas").symlink_to(outside)
    except OSError:
        pytest.skip("no links here")
    found = review(folder)
    with pytest.raises(ValueError):
        install_update(found, {"helper": "shared"}, replace_changed=True)
    assert outside.read_bytes() == HELPER and files(folder)["a.ifs"] == OLD
