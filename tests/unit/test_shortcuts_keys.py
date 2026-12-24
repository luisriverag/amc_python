"""Rules for the keys of the main window."""

from __future__ import annotations

import pytest

from amc.shortcuts import (
    FIND_COMMAND,
    change_keys,
    current_keys,
    event_matches,
    in_list_only,
    key_from_event,
    key_text,
    parse_key,
    restore_command,
    standard_keys,
    stored_keys,
    tk_sequences,
)


@pytest.mark.parametrize("mac", [False, True])
def test_standard_keys_are_valid_and_belong_to_one_command(mac: bool):
    keys = [key for entries in standard_keys(mac).values() for key in entries]
    assert len(keys) == len(set(keys))
    for key in keys:
        assert parse_key(key, mac) == key
    assert current_keys({}, mac) == standard_keys(mac)


def test_command_replaces_control_on_a_mac():
    assert key_text("Mod+Shift+S", mac=True) == "Cmd+Shift+S"
    assert key_text("Mod+Shift+S", mac=False) == "Ctrl+Shift+S"
    assert tk_sequences("Mod+Shift+S", mac=True)[0] == "<Command-Shift-Key-S>"
    assert tk_sequences("Mod+S", mac=False)[0] == "<Control-Key-s>"
    assert key_from_event("k", 8, "darwin") == "Mod+K"
    assert key_from_event("k", 4, "darwin") == "Ctrl+K"
    assert key_from_event("k", 4, "linux") == key_from_event("k", 4, "win32") == "Mod+K"
    assert key_from_event("k", 0x20000, "win32") == key_from_event("k", 8, "linux") == "Alt+K"
    # Num Lock on Windows uses the bit that Alt has on Linux.
    assert key_from_event("F9", 8, "win32") == "F9"
    assert key_from_event("Control_L", 0, "linux") == ""


@pytest.mark.parametrize(
    "key", ["K", "Shift+K", "5", "Home", "PageUp", "Shift+Left", "Alt+F4", "Mod+", "Hyper+K", ""]
)
def test_keys_for_typing_moving_and_the_system_are_refused(key: str):
    with pytest.raises(ValueError):
        parse_key(key, mac=False)


def test_keys_of_text_fields_work_in_the_movie_list_only():
    for key in ("Mod+C", "Mod+A", "Mod+Z", "Delete", "Space", "Mod+Left", "Mod+Alt+K"):
        assert in_list_only(key, mac=False), key
    for key in ("Mod+N", "F9", "Mod+Shift+P", "Alt+K", "Escape", "Mod+PageUp"):
        assert not in_list_only(key, mac=False), key
    # Option types characters on a Mac.
    assert in_list_only("Alt+K", mac=True)


def test_a_key_does_not_react_to_extra_modifiers():
    assert event_matches("Mod+S", 4, mac=False)
    assert not event_matches("Mod+S", 5, mac=False)
    assert not event_matches("F9", 4, mac=False)
    assert event_matches("Mod+5", 5, mac=False)


def test_a_new_key_is_taken_from_the_other_command():
    changed = change_keys({}, "File/Quit", ["Ctrl+N"], mac=False)
    now = current_keys(changed, mac=False)
    assert now["File/Quit"] == ("Mod+N",)
    assert now["Edit/Add Movie"] == ()
    back = restore_command(changed, "Edit/Add Movie", mac=False)
    now = current_keys(back, mac=False)
    assert now["Edit/Add Movie"] == ("Mod+N",)
    assert not now.get("File/Quit")


def test_the_command_finder_always_keeps_a_key():
    with pytest.raises(ValueError, match="needs a key"):
        change_keys({}, FIND_COMMAND, [], mac=False)
    with pytest.raises(ValueError, match="another key first"):
        change_keys({}, "File/Quit", ["Mod+Shift+P"], mac=False)
    # A changed file cannot take the last key either, nor can a quick command.
    stored = stored_keys({"File/Quit": ["Mod+Shift+P"], FIND_COMMAND: []}, mac=False)
    now = current_keys(stored, mac=False, blocked=["Mod+Shift+P"])
    assert now[FIND_COMMAND] == ("Mod+Shift+P",)
    assert not now.get("File/Quit")


@pytest.mark.parametrize(
    "record",
    [
        None,
        [],
        "Mod+K",
        {"Edit/Undo": "Mod+K"},
        {"Edit/Undo": ["K"]},
        {"Edit/Undo": [5]},
        {"Edit/Undo": ["F1", "F2", "F3", "F4"]},
        {"Edit/Undo": ["<Button-1>"]},
    ],
)
def test_bad_stored_keys_give_the_standard_ones(record: object):
    assert current_keys(stored_keys(record, mac=False), mac=False)["Edit/Undo"] == ("Mod+Z",)


def test_a_key_stored_twice_stays_with_the_first_command():
    stored = stored_keys({"Edit/Undo": ["F9"], "Edit/Redo": ["F9"]}, mac=False)
    now = current_keys(stored, mac=False)
    assert now["Edit/Undo"] == ("F9",)
    assert now["Edit/Redo"] == ("Mod+Y",)


def test_a_command_has_at_most_three_keys():
    with pytest.raises(ValueError, match="up to 3"):
        change_keys({}, "File/Quit", ["F2", "F4", "F7", "F8"], mac=False)
