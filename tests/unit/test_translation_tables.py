"""The tables with Spanish and French texts are complete and agree with each other."""

import ast
import errno
import re
from collections import defaultdict
from pathlib import Path

import pytest

import amc
from amc.texts import error_text, find, message, shape, translate
from amc.translations import _COMMANDS, command_label

SOURCE = Path(amc.__file__).parent
TABLES = sorted(SOURCE.glob("translations*.py"))
# Modules for developers and scripts. The command line and the logs are English.
ENGLISH = {"cli.py", "cli_backups.py", "cli_fields.py", "cli_import.py", "cli_scripts.py"}
ENGLISH |= {"cli_sync.py", "mcp_server.py"}
# Messages of the other modules that windows and pages still show in English. Most are about
# damaged files, about the source of a script, or cannot be reached from a window or a page.
# Make this number smaller when you translate more. Never make it larger.
STILL_ENGLISH = 386
# Fixed texts in the modules of the windows that nobody reads as a sentence.
NAMES = re.compile(
    r"Catalog\.Treeview|Treeview\.Heading|Mac Roman|Ant Movie Catalog|Kodi NFO|AMC .*"
    r"|The\.Matrix.*|The Matrix|La matriz|Add Actor Extra\.ifs"
    r"|(New locally|New in incoming|Same size|Changed:|Exported:|Use )"
)


def entries():
    """Yield the file, the line, the key and the versions of every table entry."""
    for path in TABLES:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Dict):
                for key, value in zip(node.keys, node.values):
                    if isinstance(key, ast.Constant):
                        yield path.name, key.lineno, key.value, ast.literal_eval(value)


def test_no_text_is_listed_twice():
    exact, shapes = defaultdict(list), defaultdict(set)
    for name, line, key, versions in entries():
        exact[key.casefold()].append(f"{name}:{line}")
        # Two keys may differ in the name of a value. Then they say the same.
        numbered = versions
        for index, name in enumerate(re.findall(r"\{\w*\}", key)):
            numbered = tuple(text.replace(name, f"<{index}>") for text in numbered)
        shapes[shape(key).casefold()].add(numbered)
    assert len(exact) > 2000
    assert not {key: places for key, places in exact.items() if len(places) > 1}
    assert not {key: found for key, found in shapes.items() if len(found) > 1}


def test_plural_forms_have_a_form_for_one_and_for_many():
    wrong = []
    for key, versions in _COMMANDS.items():
        if re.search(r"\{\w+\} \w+\(s\)", key):
            wrong += [
                (key, text)
                for text in versions
                if not re.search(
                    r"\((?:s|es|n|x|son|ont)\)|: ?\{|^\{\w+\} (?:de|films affichés sur) ", text
                )
            ]
        for text in versions:
            # A number that can be 1 does not go before a plain plural.
            if re.search(r"\{count\} (?:películas|films|extras|suppléments)\b", text) and re.search(
                r"\{count\} \w+\(s\)", key
            ):
                wrong.append((key, text))
    assert not wrong


def test_signs_follow_the_rules_of_each_language():
    wrong = []
    for key, (spanish, french) in _COMMANDS.items():
        if key.endswith("?") and not (spanish.endswith("?") and "¿" in spanish):
            wrong.append(spanish)
        if key.endswith("?") and not french.endswith(" ?"):
            wrong.append(french)
        if key.endswith(".") and " " in key.strip() and not key.endswith(("...", "no.")):
            wrong += [text for text in (spanish, french) if not text.endswith((".", ".»", ".)"))]
        if re.search(
            r"\b(?:Elija|Escriba|Compruebe|Abra|Vuelva|Guarde|Pulse|Añada|Revise|Use)\b", spanish
        ):
            wrong.append(spanish)
    assert not wrong


def raised_texts(node):
    """Return the messages of a raised error, with ``7`` for each value."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.JoinedStr):
        return [
            "".join(
                part.value
                if isinstance(part, ast.Constant)
                else "'7'"
                if part.conversion == ord("r")
                else "7"
                for part in node.values
            )
        ]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return [a + b for a in raised_texts(node.left) for b in raised_texts(node.right)]
    if isinstance(node, ast.IfExp):
        return raised_texts(node.body) + raised_texts(node.orelse)
    return ["7"]


def english_errors():
    """Return the error messages without a translation, by module."""
    left = defaultdict(set)
    for path in sorted(SOURCE.glob("*.py")):
        if path.name in ENGLISH:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not (isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call)):
                continue
            name = getattr(node.exc.func, "id", getattr(node.exc.func, "attr", ""))
            if name in {"SystemExit", "AssertionError", "RuntimeError"} or not node.exc.args:
                continue
            for text in raised_texts(node.exc.args[0]):
                words = re.sub(r"\W|\d|_", "", text)
                if len(words) > 3 and message("es", text) == text:
                    left[path.name].add(text)
    return left


def test_the_number_of_english_errors_does_not_grow():
    left = english_errors()
    listed = "\n".join(f"{name}: {text}" for name, texts in left.items() for text in sorted(texts))
    count = sum(map(len, left.values()))
    assert count <= STILL_ENGLISH, f"Translate the new messages:\n{listed}"
    assert count == STILL_ENGLISH, f"Good. Now write STILL_ENGLISH = {count}"


def test_sentences_in_window_modules_are_translated():
    """Also find texts that reach ``local`` through a variable or a table."""
    missing = []
    for path in sorted(SOURCE.glob("gui*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
                continue
            text = node.value
            if not re.match(r"([A-Z][a-z]+[ .…:]|\{\w+\} .*[a-z]{4})", text) or NAMES.fullmatch(
                text
            ):
                continue
            if isinstance(parents[node], (ast.Expr, ast.JoinedStr)):
                continue  # A docstring, or a part of a longer text.
            above = node
            while above in parents and not isinstance(above, ast.Raise):
                above = parents[above]
            if isinstance(above, ast.Raise):
                continue  # Counted above.
            if find("es", text) is None and find("es", shape(text)) is None:
                missing.append(f"{path.name}:{node.lineno}: {text!r}")
    assert not missing, "Add these to the tables of texts:\n" + "\n".join(missing)


@pytest.mark.parametrize(
    ("text", "spanish", "french"),
    [
        ("Loaned to Ann", "Prestada a Ann", "Prêté à Ann"),
        (
            "Movie 7 already uses that number.",
            "La película 7 ya usa ese número.",
            "Le film 7 utilise déjà ce numéro.",
        ),
        # A value that is a sentence itself is translated. A name is not.
        (
            "Movie 3: Use True or False.",
            "Película 3: Usa True (verdadero) o False (falso).",
            "Film 3 : Utilisez True (vrai) ou False (faux).",
        ),
        (
            "borrower already exists: Title",
            "El prestatario ya existe: Title",
            "L’emprunteur existe déjà : Title",
        ),
        (
            "#4 Alien: Covenant: The picture is too large.",
            "#4 Alien: Covenant: La imagen es demasiado grande.",
            "#4 Alien: Covenant: L’image est trop grande.",
        ),
        ("Something new and unknown", "Something new and unknown", "Something new and unknown"),
        ("", "", ""),
    ],
)
def test_finished_messages_are_found_in_the_tables(text, spanish, french):
    assert message("es", text) == spanish
    assert message("fr", text) == french
    assert message("en", text) == text


def test_errors_of_the_computer_have_a_readable_text():
    error = FileNotFoundError(errno.ENOENT, "No such file or directory", "/x/movies.json")
    assert error_text("es", error) == "El archivo o la carpeta no existe.\n/x/movies.json"
    assert error_text("en", error) == str(error)
    # A KeyError puts quotes around its text.
    assert error_text("fr", KeyError("Select one movie.")) == "Sélectionnez un film."


def test_values_are_never_read_as_fields():
    assert translate("es", "Loaned to {name}", name="{0} {name}") == "Prestada a {0} {name}"
    assert message("fr", "borrower already exists: {name} {0}").endswith(": {name} {0}")


def test_a_decade_has_a_name_in_each_language():
    assert command_label("es", "1990s") == "Años 1990"
    assert command_label("fr", "1990s") == "Années 1990"
    assert command_label("en", "1990s") == "1990s"
