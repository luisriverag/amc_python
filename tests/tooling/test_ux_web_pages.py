"""Labels, headings and languages of every web page."""

import json
import re
import runpy
import sys
from contextvars import ContextVar

import pytest

from amc import web_html


@pytest.mark.parametrize("language", ["en", "es", "fr"])
def test_web_pages_have_labels_and_ordered_headings(monkeypatch, capsys, language):
    monkeypatch.setattr(sys, "argv", ["ux_check.py", "--web", "--language", language])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path("tools/ux_check.py", run_name="__main__")
    report = json.loads(capsys.readouterr().out)
    assert report["problems"] == [] and stopped.value.code == 0
    assert report["pages"] >= 40


def test_translated_forms_send_the_same_values(monkeypatch):
    form = (
        "<label>Picture storage <select name='storage'><option>Embedded</option>"
        "<option value='x' selected>Linked</option></select></label>"
        "<button name='action' value='check'>Check</button><b>Tom &amp; Ann</b>"
    )
    assert web_html.finish(form) == form
    monkeypatch.setattr(web_html, "_language", ContextVar("language", default="es"))
    spanish = web_html.finish(form)
    assert "<option value='Embedded'>En el catálogo</option>" in spanish
    assert "<button name='action' value='check'>Marcar</button>" in spanish
    assert "<b>Tom &amp; Ann</b>" in spanish
    assert re.findall("<[a-z]+ name='[a-z]+'", spanish) == re.findall("<[a-z]+ name='[a-z]+'", form)
