"""The name and the first text of a new script."""

from __future__ import annotations

import re

_NAME_LIMIT = 100
_FORBIDDEN = '<>:"/\\|?*'
_WINDOWS_NAMES = {
    *("CON", "PRN", "AUX", "NUL"),
    *(f"{port}{digit}" for port in ("COM", "LPT") for digit in range(10)),
}


def script_filename(text: str) -> str:
    """Return a safe file name that ends with .ifs, or raise ValueError."""
    name = text.strip()
    if name.casefold().endswith(".ifs"):
        name = name[:-4]
    if not name.strip(". "):
        raise ValueError("Give the script a name.")
    if len(name) > _NAME_LIMIT:
        raise ValueError(f"The name can have {_NAME_LIMIT} characters.")
    if any(char in _FORBIDDEN or not char.isprintable() for char in name):
        raise ValueError(f"The name cannot contain {' '.join(_FORBIDDEN)}")
    if name[0] in ". " or name[-1] in ". ":
        raise ValueError("The name cannot start or end with a dot or a space.")
    if name.split(".")[0].rstrip().upper() in _WINDOWS_NAMES:
        raise ValueError(f"Windows does not allow the name {name}.")
    return f"{name}.ifs"


def new_script(filename: str) -> str:
    """Return a script that does nothing yet, with a complete header."""
    title = filename.removesuffix(".ifs").replace("*)", "")
    program = re.sub(r"\W", "", title, flags=re.ASCII) or "NewScript"
    program = f"Script{program}" if program[0].isdigit() else program
    return f"""(***************************************************

Ant Movie Catalog importation script

[Infos]
Authors=
Title={title}
Description=
Site=
Language=
Version=1.0
Requires=4.2.3
Comments=
License=
GetInfo=0
RequiresMovies=1

[Options]

[Parameters]

***************************************************)

program {program};
begin
  // For example: SetField(fieldComments, GetField(fieldOriginalTitle));
end.
"""
