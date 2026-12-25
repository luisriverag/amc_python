"""A failed save is explained in the language of the window or page."""

import errno
from pathlib import Path

import pytest

from amc.texts import error_text
from amc.write_guard import explain

STATES = (
    "",
    "No backup was made.",
    "Nothing was restored.",
    "The last saved file is unchanged.",
    "The file may already have the new version. Reload it to see.",
)


@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("code", [errno.ENOSPC, errno.EACCES, errno.ENOENT, errno.EMFILE])
def test_the_whole_explanation_is_translated(state, code):
    problem = explain(OSError(code, "System words"), Path("My films.v2.json"), state=state)
    text = str(problem)
    assert error_text("en", problem) == text
    for language, start in (("es", "No se pudo guardar"), ("fr", "Impossible d’enregistrer")):
        found = error_text(language, problem)
        assert found.startswith(f"{start} My films.v2.json. ")
        assert "(System words)" in found
        for english in (*filter(None, STATES), "The disk", "The folder", "The file", "The system"):
            assert english not in found
