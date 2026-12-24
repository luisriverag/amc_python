import json

import pytest

from amc.export_settings import (
    find_setting,
    make_map,
    make_setting,
    maps_from,
    maps_records,
    matching_map,
    renamed,
    settings_from,
    settings_records,
    with_map,
    with_setting,
)
from amc.preferences import GuiPreferences, load_preferences, save_preferences


def test_settings_are_saved_renamed_and_loaded(tmp_path):
    last = make_setting("csv", "", {"scope": "checked", "sort": "title", "separator": "|"})
    named = make_setting("csv", "Loans", {"scope": "all", "quote": "'"})
    settings = with_setting(with_setting((), last), named)
    settings = with_setting(settings, make_setting("csv", "loans", {"scope": "visible"}))
    assert len(settings) == 2
    assert dict(find_setting(settings, "csv", "LOANS").values)["scope"] == "visible"
    assert find_setting(settings, "sql", "loans") is None
    maps = with_map((), make_map("Films", {"Film name": "title", "Skip": ""}))
    path = tmp_path / "preferences.json"
    save_preferences(GuiPreferences(export_settings=settings, column_maps=maps), path)
    stored = load_preferences(path)
    assert stored.export_settings == settings and stored.column_maps == maps
    assert renamed(maps[0], "Other").name == "Other"


def test_damaged_settings_are_ignored(tmp_path):
    good = settings_records((make_setting("sql", "Mine", {"scope": "all"}),))
    bad = [
        *(None, 1, {"kind": "nope", "name": "x", "values": {}}),
        {"kind": "csv", "name": "x" * 100, "values": {}},
        {"kind": "csv", "name": "z", "values": []},
    ]
    assert [item.name for item in settings_from([*bad, *good])] == ["Mine"]
    # A damaged value is left out, and the rest of the setting still works.
    values = {"separator": "||", "scope": 5, "titles": "0", "sort": "a,a"}
    (setting,) = settings_from([{"kind": "csv", "name": "x", "values": values}])
    assert dict(setting.values) == {"titles": "0"}
    assert settings_from("x") == () and maps_from({"a": 1}) == ()
    path = tmp_path / "preferences.json"
    path.write_text(json.dumps({"export_settings": bad, "column_maps": [[], {"name": "x"}]}))
    assert load_preferences(path).export_settings == ()
    assert load_preferences(path).column_maps == ()


def test_no_setting_can_name_a_destination():
    for kind in ("csv", "html_template", "pictures"):
        for key in ("destination", "path", "individual_dir"):
            assert make_setting(kind, "x", {key: "/tmp/other.json"}).values == ()


def test_number_of_settings_is_limited():
    settings = ()
    with pytest.raises(ValueError):
        for number in range(100):
            settings = with_setting(settings, make_setting("csv", f"n{number}", {"scope": "all"}))
    maps = ()
    for number in range(30):
        maps = with_map(maps, make_map("", {f"Heading {number}": "title"}))
    assert len(maps) == 10


def test_maps_match_the_same_headings_only():
    named = make_map("Films", {"Film": "title", "When": "year"})
    maps = with_map((), named)
    assert matching_map(maps, ["film", "WHEN"]) == named
    assert matching_map(maps, ["film"]) is None
    assert maps_from(maps_records(maps)) == maps
    with pytest.raises(ValueError):
        make_map("Bad", {"Film": "borrower_id"})
