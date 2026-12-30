"""Keys of the main window: standard keys, checks, conflicts and stored changes.

A key is text such as ``Mod+Shift+S``. ``Mod`` is Command on a Mac and Control elsewhere,
so one preferences file works on every system. A command is named after its menu entry in
English, for example ``Edit/Undo``.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Iterable, Mapping, Sequence

Keys = tuple[str, ...]
Overrides = Mapping[str, Keys]

MAC = sys.platform == "darwin"
MODIFIERS = ("Mod", "Ctrl", "Alt", "Shift")
KEY_LIMIT = 3
_FUNCTION = re.compile(r"F(?:[1-9]|1[0-9]|2[0-4])")
# Our name, the Tk name and the text in menus.
_NAMED = {
    "Space": ("space", "Space"),
    "Delete": ("Delete", "Delete"),
    "Insert": ("Insert", "Insert"),
    "Backspace": ("BackSpace", "Backspace"),
    "Escape": ("Escape", "Esc"),
    "Enter": ("Return", "Enter"),
    "Home": ("Home", "Home"),
    "End": ("End", "End"),
    "PageUp": ("Prior", "PageUp"),
    "PageDown": ("Next", "PageDown"),
    "Left": ("Left", "Left"),
    "Right": ("Right", "Right"),
    "Up": ("Up", "Up"),
    "Down": ("Down", "Down"),
    "Comma": ("comma", ","),
    "Period": ("period", "."),
    "Minus": ("minus", "-"),
    "Plus": ("plus", "+"),
    "Equal": ("equal", "="),
    "Slash": ("slash", "/"),
}
_BY_TK = {tk: name for name, (tk, _) in _NAMED.items()}
_TYPED = {"Space", "Comma", "Period", "Minus", "Plus", "Equal", "Slash"}
_EDITING = {"Delete", "Insert", "Backspace", "Home", "End", "Left", "Right", "Up", "Down", "Enter"}
# Text fields use these letters with Control or Command.
_FIELD_LETTERS = set("ABCDEHKTUVXYZ")

FIND_COMMAND = "Help/Find a Command"
# Without this command a person could lose the way back to the others.
ESSENTIAL = (FIND_COMMAND,)
# Commands that have no menu entry. The main window supplies what they do.
WINDOW_COMMANDS = {
    "Window/Describe the focused control": "Describe the focused control",
    "Window/Move between search and movies": "Move between search and movies",
    "Window/Full screen": "Full screen",
    "Window/Advanced Search": "Advanced Search",
    "Window/Clear Filters": "Clear Filters",
    "Window/Layout: Table": "Table",
    "Window/Layout: Details": "Details",
    "Window/Layout: Poster": "Poster",
    "Window/Layout: HTML": "HTML",
    "Window/Layout: Thumbnails": "Thumbnails",
}


def standard_keys(mac: bool = MAC, *, classic: bool = False) -> dict[str, Keys]:
    """Return the keys that commands have before anyone changes them."""
    keys: dict[str, Keys] = {
        "File/Open Catalog": ("Mod+O",),
        "File/Save": ("Mod+S",),
        "View/Stretch List": ("Mod+F11",),
        "Movie/Picture/Show Picture": ("Shift+F12",),
        "Movie/Picture/Undock Picture": ("Shift+F11",),
        "File/Save As": ("Mod+Shift+S",),
        "File/Reload": ("F5",),
        "File/Print Preview": ("Mod+P",),
        "File/HTML Template Editor": ("Mod+F12",),
        "Movie/AMC Script Manager": ("Shift+F6",),
        "Movie/Get Information from Script": ("Mod+F6",),
        # Command+M minimizes the window on a Mac.
        "File/Import Media": ("Ctrl+M" if mac else "Mod+M",),
        "Edit/Add Movie": ("Mod+N",),
        "Edit/Remove Movie": ("Delete",),
        "Edit/Undo": ("Mod+Z",),
        "Edit/Redo": ("Mod+Y",),
        "Edit/Toggle Checked": ("Space",),
        "Edit/Select All": ("Mod+A",),
        "Edit/Copy Movies": ("Mod+C", "Mod+Shift+C"),
        "Edit/Cut Movies": ("Mod+X",),
        "Edit/Paste Movies": ("Mod+V",),
        "Edit/Paste Selected Fields": ("Mod+Shift+V",),
        "Edit/Duplicate Movies": ("Mod+D",),
        "Edit/Find Next": ("F3",),
        "Edit/Find Previous": ("Shift+F3",),
        "Edit/Find": ("Mod+F",),
        "Edit/Clear Search": ("Escape",),
        "Movie/Previous Movie": ("Mod+PageUp",),
        "Movie/Next Movie": ("Mod+PageDown",),
        "Movie/Open URL": ("Mod+U",),
        FIND_COMMAND: ("Mod+Shift+P",),
        "Window/Describe the focused control": ("F1",),
        "Window/Move between search and movies": ("F6",),
        "Window/Full screen": ("F11",),
    }
    if mac:
        keys["File/Preferences"] = ("Mod+Comma",)
        keys["Edit/Find Next"] = ("F3", "Mod+G")
        keys["Edit/Redo"] = ("Mod+Y", "Mod+Shift+Z")
    if classic:
        # Keep the canonical command IDs when Classic moves or renames an item.
        keys.update(
            {
                "File/New Catalog": ("Mod+N",),
                "File/Import wizard": ("Mod+I",),
                "File/Export": ("Mod+E",),
                "File/Catalog Properties": ("Alt+Enter",),
                "File/Preferences": ("F10", "Mod+Comma") if mac else ("F10",),
                "File/Import Media": (),
                "Edit/Add Movie": ("Alt+Insert",),
                "Edit/Remove Movie": ("Alt+Delete",),
                "Edit/Paste Movies": ("Mod+Shift+V", "Mod+V"),
                "Edit/Paste Selected Fields": (),
                "Edit/Undo": ("Mod+Shift+Z", "Mod+Z") if not mac else ("Mod+Z",),
                "Movie/Random Movie": ("F8",),
                "Movie/Change Number": ("F2",),
                "Movie/Set Pictures": ("Shift+F7",),
                "Movie/Display extras": ("Mod+Shift+F12",),
                "Movie/Open Linked Folder": ("Mod+Shift+U",),
                "Movie/Play Media": ("Ctrl+M" if mac else "Mod+M",),
                "Movie/Show Media Folder": ("Mod+Shift+M",),
                "Movie/Get information/From files": ("F7",),
                "Movie/Get Information from Script": ("F6", "Mod+F6"),
                "Movie/Loans": ("F9",),
                "View/Stretch List": ("F11",),
                "Help/User Guide": ("F1",),
                "Window/Layout: Table": ("Shift+F4",),
                "Window/Layout: Thumbnails": ("F4",),
                "Window/Layout: HTML": ("F12",),
                "Window/Full screen": ("Mod+F11",),
                "Window/Describe the focused control": ("Shift+F1",),
                "Window/Move between search and movies": ("Alt+F6",),
            }
        )
    return keys


def _split(key: str) -> tuple[set[str], str]:
    *modifiers, name = key.split("+")
    return set(modifiers), name


def parse_key(text: str, mac: bool = MAC) -> str:
    """Return the usual spelling of a key, or raise ValueError when nobody may use it."""
    parts = [part.strip() for part in text.split("+")]
    names = {"ctrl": "Ctrl", "control": "Ctrl", "alt": "Alt", "option": "Alt", "shift": "Shift"}
    names |= {"mod": "Mod", "cmd": "Mod", "command": "Mod"}
    modifiers = set()
    for part in parts[:-1]:
        if part.casefold() not in names:
            raise ValueError("This key cannot be used.")
        modifiers.add(names[part.casefold()])
    if not mac and "Ctrl" in modifiers:
        modifiers = modifiers - {"Ctrl"} | {"Mod"}
    name = parts[-1]
    if len(name) == 1 and name.isascii() and name.isalnum():
        name = name.upper()
    elif _FUNCTION.fullmatch(name.upper()):
        name = name.upper()
    else:
        known = {label.casefold(): label for label in _NAMED}
        if name.casefold() not in known:
            raise ValueError("This key cannot be used.")
        name = known[name.casefold()]
    key = "+".join([*(item for item in MODIFIERS if item in modifiers), name])
    _check(modifiers, name, mac)
    return key


def _check(modifiers: set[str], name: str, mac: bool) -> None:
    function = bool(_FUNCTION.fullmatch(name))
    typed = len(name) == 1 or name in _TYPED
    if not modifiers - {"Shift"} and typed and name != "Space":
        raise ValueError("Add Ctrl or Alt. Letters and digits alone are for typing.")
    if not modifiers and name in {"Enter", "Home", "End", "Left", "Right", "Up", "Down"}:
        raise ValueError("This key already moves in the movie list.")
    if not modifiers and name in {"PageUp", "PageDown"}:
        raise ValueError("This key already moves in the movie list.")
    if "Shift" in modifiers and not function and typed and not name.isalpha():
        raise ValueError("Use Shift only with letters and with keys such as F3 or Delete.")
    if modifiers == {"Shift"} and name in {"Left", "Right", "Up", "Down", "Home", "End", "Space"}:
        raise ValueError("This key already selects in the movie list.")
    reserved = (
        {("Mod", "Q"), ("Mod", "H"), ("Mod", "M"), ("Mod", "Space"), ("Mod", "W")}
        if mac
        else {("Alt", "F4"), ("Alt", "Space"), ("Mod", "Escape"), ("Alt", "Escape")}
    )
    if len(modifiers) == 1 and (next(iter(modifiers)), name) in reserved:
        raise ValueError("The system uses this key.")
    if not mac and modifiers == {"Mod", "Alt"} and name == "Delete":
        raise ValueError("The system uses this key.")


def in_list_only(key: str, mac: bool = MAC) -> bool:
    """Tell whether a text field may need this key, so it works in the movie list only."""
    modifiers, name = _split(key)
    if _FUNCTION.fullmatch(name) or name in {"Escape", "PageUp", "PageDown"}:
        return False
    if name in _EDITING or name == "Space" or not modifiers:
        return True
    typed = len(name) == 1 or name in _TYPED
    if typed and "Alt" in modifiers:
        # Option types characters on a Mac. Control+Alt is AltGr on many PC keyboards.
        return "Mod" not in modifiers if mac else "Mod" in modifiers
    return name in _FIELD_LETTERS and "Shift" not in modifiers


def key_text(key: str, mac: bool = MAC) -> str:
    """Return a key as menus show it."""
    modifiers, name = _split(key)
    labels = {"Mod": "Cmd" if mac else "Ctrl", "Ctrl": "Ctrl", "Alt": "Option" if mac else "Alt"}
    shown = [labels.get(item, item) for item in MODIFIERS if item in modifiers]
    return "+".join([*shown, _NAMED[name][1] if name in _NAMED else name])


def tk_sequences(key: str, mac: bool = MAC) -> list[str]:
    """Return the Tk event names of a key. Letters also work with Caps Lock."""
    modifiers, name = _split(key)
    labels = {
        "Mod": "Command" if mac else "Control",
        "Ctrl": "Control",
        "Alt": "Option" if mac else "Alt",
        "Shift": "Shift",
    }
    prefix = "".join(f"{labels[item]}-" for item in MODIFIERS if item in modifiers)
    names = [_NAMED[name][0] if name in _NAMED else name]
    if len(name) == 1 and name.isalpha():
        names = [name.upper(), name.lower()] if "Shift" in modifiers else [name.lower(), name]
    return [f"<{prefix}Key-{item}>" for item in names]


def event_matches(key: str, state: int, mac: bool = MAC) -> bool:
    """Check Shift and Control, because Tk also reports a key with extra modifiers."""
    modifiers, name = _split(key)
    control = "Ctrl" in modifiers or ("Mod" in modifiers and not mac)
    if bool(state & 4) != control:
        return False
    # Some keyboards need Shift to type a digit or a sign.
    needs_shift = (len(name) == 1 and name.isdigit()) or name in _TYPED
    return needs_shift or bool(state & 1) == ("Shift" in modifiers)


def key_from_event(keysym: str, state: int, platform: str = sys.platform) -> str:
    """Read the key that a person pressed. Return "" while only a modifier is down."""
    if re.fullmatch(r"(?:Shift|Control|Alt|Meta|Super|Hyper|Option|Command|Win)_[LR]", keysym):
        return ""
    if keysym in {"Caps_Lock", "Num_Lock", "ISO_Level3_Shift", "Mode_switch", "Shift_Lock"}:
        return ""
    mac = platform == "darwin"
    parts = ["Ctrl"] if state & 4 else []
    if mac:
        parts += ["Mod"] if state & 8 else []
        parts += ["Alt"] if state & 16 else []
    elif state & (0x20000 if platform == "win32" else 8):
        parts.append("Alt")
    name = _BY_TK.get(keysym, keysym)
    # Some keyboards need Shift to type a digit or a sign.
    if state & 1 and not (name.isdigit() or name in _TYPED):
        parts.append("Shift")
    return parse_key("+".join([*parts, name]), mac)


def stored_keys(record: object, mac: bool = MAC) -> dict[str, Keys]:
    """Read changed keys from the preferences file.

    A command with an unusable or repeated key falls back to its standard keys.
    """
    changed: dict[str, Keys] = {}
    used: set[str] = set()
    for command, entries in record.items() if isinstance(record, Mapping) else ():
        if not isinstance(command, str) or len(command) > 200 or not isinstance(entries, list):
            continue
        if len(entries) > KEY_LIMIT or not all(isinstance(entry, str) for entry in entries):
            continue
        try:
            keys = tuple(dict.fromkeys(parse_key(entry, mac) for entry in entries))
        except ValueError:
            continue
        if used & set(keys) or (command in ESSENTIAL and not keys):
            continue
        used |= set(keys)
        changed[command] = keys
    return changed


def current_keys(
    changed: Overrides, mac: bool = MAC, blocked: Iterable[str] = (), *, classic: bool = False
) -> dict:
    """Return the keys of every command that has one. No key belongs to two commands.

    A changed key wins over a standard one. Keys in *blocked* are used elsewhere.
    """
    standard = standard_keys(mac, classic=classic)
    keys = {command: changed.get(command, entries) for command, entries in standard.items()}
    keys |= {command: entries for command, entries in changed.items() if command not in keys}
    taken = {key for entries in changed.values() for key in entries}
    result: dict[str, Keys] = {}
    owned: set[str] = set()
    for command in ESSENTIAL:
        kept = tuple(key for key in keys[command] if command in changed or key not in taken)
        # Never leave an essential command without a key.
        result[command] = tuple(key for key in kept or standard[command] if key not in owned)
        owned |= set(result[command])
    owned |= set(blocked)
    for command, entries in sorted(keys.items(), key=lambda item: item[0] not in changed):
        if command not in ESSENTIAL:
            result[command] = tuple(key for key in entries if key not in owned)
            owned |= set(result[command])
    return result


def owner(key: str, keys: Overrides) -> str:
    """Return the command that has this key now, or ""."""
    return next((command for command, entries in keys.items() if key in entries), "")


def change_keys(
    changed: Overrides, command: str, keys: Sequence[str], mac: bool = MAC, *, classic: bool = False
) -> dict:
    """Give a command new keys, and take them from the commands that had them."""
    wanted = tuple(dict.fromkeys(parse_key(key, mac) for key in keys))
    if len(wanted) > KEY_LIMIT:
        raise ValueError(f"A command can have up to {KEY_LIMIT} keys.")
    now = current_keys(changed, mac, classic=classic)
    if not wanted and command in ESSENTIAL:
        raise ValueError("This command needs a key, because it finds all the others.")
    result = dict(changed)
    for other, entries in now.items():
        if other == command or not set(entries) & set(wanted):
            continue
        left = tuple(key for key in entries if key not in wanted)
        if other in ESSENTIAL and not left:
            raise ValueError("Give “Find a Command” another key first.")
        result[other] = left
    result[command] = wanted
    standard = standard_keys(mac, classic=classic)
    return {name: entries for name, entries in result.items() if entries != standard.get(name, ())}


def restore_command(
    changed: Overrides, command: str, mac: bool = MAC, *, classic: bool = False
) -> dict:
    """Give a command its standard keys back, also when another command has them now."""
    return change_keys(
        changed, command, standard_keys(mac, classic=classic).get(command, ()), mac, classic=classic
    )
