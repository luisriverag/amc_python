"""Every fixed text of the desktop windows has a Spanish and a French version."""

import ast
import re
from pathlib import Path

import amc
from amc.translations import _COMMANDS, _LOOKUP

SOURCE = Path(amc.__file__).parent
OTHER_WINDOWS = {"review.py", "workspace.py", "template_editor.py", "getting_started.py"}
# Calls that show the text of their arguments.
SHOWN = {
    *("local", "say", "_tr", "tr", "title", "heading", "add_tracked", "review_table", "run_scan"),
    *("showerror", "showinfo", "showwarning", "askyesno", "askyesnocancel", "askokcancel"),
    *("askstring", "askinteger", "askdirectory", "askopenfilename", "asksaveasfilename"),
    *("Label", "Button", "LabelFrame", "Checkbutton", "Radiobutton", "note"),
}
OPTIONS = {"text", "label", "title", "prompt", "message"}
# Names, dates and codes that are the same in every language, and keys of columns.
SAME = {
    *("AMC Python", "github.com/luisriverag/amc_python", "YYYY-MM-DD"),
    *("use", "custom_", "default_value", "Use ", "Script "),
}


def translated(text: str) -> bool:
    text = text.casefold()
    return text in _LOOKUP or any(
        text.endswith(end) and text.removesuffix(end) in _LOOKUP for end in ("...", "…", ":")
    )


def shown_texts(tree: ast.AST):
    """Yield the texts and f-strings that windows show."""
    for call in ast.walk(tree):
        if not isinstance(call, ast.Call):
            continue
        name = getattr(call.func, "attr", getattr(call.func, "id", ""))
        if name == "Movie":
            continue  # The movies of the sample catalog.
        values = [item.value for item in call.keywords if item.arg in OPTIONS]
        if name in SHOWN:
            values += call.args
        for value in values:
            if isinstance(value, ast.Call):
                continue
            for item in ast.walk(value):
                if isinstance(item, ast.JoinedStr):
                    yield (
                        item.lineno,
                        "".join(
                            part.value for part in item.values if isinstance(part, ast.Constant)
                        ),
                    )
                elif isinstance(item, ast.Constant) and isinstance(item.value, str):
                    yield item.lineno, item.value


def test_window_texts_have_both_translations():
    missing = []
    for path in sorted(SOURCE.glob("*.py")):
        if not path.name.startswith("gui") and path.name not in OTHER_WINDOWS:
            continue
        for line, text in shown_texts(ast.parse(path.read_text(encoding="utf-8"))):
            if not re.search("[A-Za-z]{3}", text) or text.strip(" —") in SAME:
                continue
            if text not in SAME and not translated(text):
                missing.append(f"{path.name}:{line}: {text!r}")
    assert not missing, "Add these to translations.py:\n" + "\n".join(missing)


def test_translations_keep_the_fields_of_the_text():
    def fields(text: str) -> list[str]:
        return sorted(re.findall(r"\{[^{}]*\}", text))

    for text, versions in _COMMANDS.items():
        assert len(versions) == 2 and all(versions), text
        for version in versions:
            assert fields(version) == fields(text), text
