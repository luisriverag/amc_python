"""Every message and list of search expressions exists in Spanish and French."""

import ast
from pathlib import Path

import amc
from amc.advanced_search import expression_fields
from amc.expression_help import EXAMPLES, FUNCTIONS, OPERATORS
from amc.translations import _LOOKUP, command_label
from amc.translations_search import SEARCH_TEXTS

SOURCE = Path(amc.__file__).parent


def messages() -> set[str]:
    """Return the texts of every SearchError in the source."""
    found = set()
    for name in ("expression.py", "expression_tokens.py"):
        tree = ast.parse((SOURCE / name).read_text(encoding="utf-8"))
        for function in ast.walk(tree):
            if not isinstance(function, ast.FunctionDef):
                continue
            texts = {
                item.value
                for item in ast.walk(function)
                if isinstance(item, ast.Constant) and isinstance(item.value, str)
            }
            raises = [
                call.args[0]
                for call in ast.walk(function)
                if isinstance(call, ast.Call) and getattr(call.func, "id", "") == "SearchError"
            ]
            for first in raises:
                if isinstance(first, ast.Constant):
                    found.add(first.value)
                else:  # The function chose one of its own texts before.
                    found |= {text for text in texts if text.endswith((".", "?")) and " " in text}
    return found


def test_messages_are_translated():
    found = messages()
    assert len(found) > 25
    assert not [text for text in found if text.casefold() not in _LOOKUP]
    assert "(Character {position})" in SEARCH_TEXTS


def test_lists_are_translated():
    names = {item.label for item in (*OPERATORS, *FUNCTIONS)}
    names |= {meaning for _expression, meaning in EXAMPLES}
    names |= {"Examples", "Fields", "Operators", "Functions", "Field names and operators"}
    for field in expression_fields({}):
        names |= {field.label, field.group or "Fields"}
    assert not sorted(name for name in names if name.casefold() not in _LOOKUP)


def test_a_message_in_each_language():
    from amc.advanced_search import compile_search
    from amc.expression_tokens import SearchError

    try:
        compile_search("[Yeer] > 2000", {})
    except SearchError as error:
        assert str(error) == "Unknown search field [Yeer]. Did you mean [Year]? (Character 1)"
        spanish = error.text(lambda text: command_label("es", text))
        assert spanish.endswith("¿Querías decir [Year]? (Carácter 1)")
        french = error.text(lambda text: command_label("fr", text))
        assert french.endswith("Vouliez-vous dire [Year] ? (Caractère 1)")
    else:
        raise AssertionError("an unknown field was accepted")
