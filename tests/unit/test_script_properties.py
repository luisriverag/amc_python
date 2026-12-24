"""Header edits keep every other byte of a script."""

from dataclasses import replace
from pathlib import Path
from zipfile import ZipFile

import pytest

from amc.script_properties import (
    TEXT_PROPERTIES,
    choices_text,
    edit_properties,
    language_names,
    languages_of,
    make_option,
    make_parameter,
    rewrite_script_header,
    script_languages,
    show_text,
    speaks,
    with_default_values,
)
from amc.scripts import script_metadata

ARCHIVE = Path(__file__).parents[2] / "tools/packaging/extras/amc-4.2.3.3-scripts.zip"
SAMPLE = (
    b"(***\r\n\r\nMade by hand\r\n[Infos]\r\nAuthors=Ren\xe9\r\n Title=Old \r\nX-Note=keep\r\n"
    b"License=a|b|\r\nGetInfo=1\r\n\r\n[Options]\r\nMode=2|1|1=One|2=Two\r\nbroken=x|y\r\n"
    b"Size=3|3\r\n\r\n[Static]\r\nSeen=1\r\n***)\r\nprogram A;\n// \x81 caf\xe9\r\nbegin end.\r\n"
)


def form_values(info):
    """Return what an untouched form would send."""
    return edit_properties(
        info,
        {name: show_text(info, name) for name in TEXT_PROPERTIES},
        {"get_info": info.get_info, "requires_movies": info.requires_movies},
        [make_option(o.name, str(o.default), choices_text(o), o) for o in info.options],
        [make_parameter(p.name, p.default, p.description, p) for p in info.parameters],
    )


def test_original_scripts_survive_untouched_and_changed_forms():
    with ZipFile(ARCHIVE) as archive:
        names = [name for name in archive.namelist() if name.endswith(".ifs")]
        assert len(names) > 100
        for name in names:
            raw = archive.read(name)
            info = script_metadata(raw, name)
            assert form_values(info) == info, name
            assert rewrite_script_header(raw, info) == raw, name
            wanted = edit_properties(
                info,
                {"title": "New", "comments": "one\r\ntwo"},
                {"get_info": not info.get_info},
                [*reversed(info.options), make_option("Added", "2", "1=a\n2=b")],
                [make_parameter("Key", "d", "Text"), *info.parameters],
            )
            result = rewrite_script_header(raw, wanted)
            assert result[result.index(b"*)") :] == raw[raw.index(b"*)") :], name
            assert replace(script_metadata(result, name), metadata_warnings=()) == replace(
                wanted, metadata_warnings=()
            ), name


def test_only_changed_header_lines_are_rewritten():
    info = script_metadata(SAMPLE, "a.ifs")
    assert rewrite_script_header(SAMPLE, form_values(info)) == SAMPLE
    options = [info.options[1], make_option("Mode", "2", "2=Two\n3=Three", info.options[0])]
    wanted = edit_properties(info, {"title": "Zo\xeb"}, {"get_info": False}, options, [])
    assert rewrite_script_header(SAMPLE, wanted) == (
        SAMPLE.replace(b" Title=Old ", b" Title=Zo\xeb")
        .replace(b"GetInfo=1", b"GetInfo=0")
        .replace(b"Mode=2|1|1=One|2=Two", b"Size=3|3", 1)
        .replace(b"broken=x|y\r\nSize=3|3", b"broken=x|y\r\nMode=2|2|2=Two|3=Three")
    )
    # Removing entries leaves the lines the program cannot read.
    empty = rewrite_script_header(SAMPLE, replace(info, options=()))
    assert empty == SAMPLE.replace(b"Mode=2|1|1=One|2=Two\r\n", b"").replace(b"Size=3|3\r\n", b"")


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
@pytest.mark.parametrize("mark", [b"", b"\xef\xbb\xbf"])
def test_missing_sections_and_headers_are_added(newline, mark):
    parameter = make_parameter("Key", "a", "Zażółć")
    body = f"begin{newline}  // Zażółć{newline}end."
    for source in (
        f"(*{newline}[Infos]{newline}Title=T{newline}*){newline}{body}",
        "(*[Infos]" + newline + "Title=T*)" + body,
        body,
    ):
        raw = mark + source.encode()
        info = script_metadata(raw, "a.ifs")
        wanted = edit_properties(info, {"title": "Ł"}, {}, [], [parameter])
        result = rewrite_script_header(raw, wanted)
        assert result.startswith(mark + b"(*") and result.endswith(body.encode())
        assert (b"\r\n" in result) == (newline == "\r\n")
        saved = script_metadata(result, "a.ifs")
        assert (saved.title, saved.parameters, saved.legacy_format) == ("Ł", (parameter,), False)


def test_unsafe_properties_are_refused():
    info = script_metadata(SAMPLE, "a.ifs")
    for texts in ({"title": "end *) begin"}, {"site": "a\nb"}, {"version": "1\x00"}):
        with pytest.raises(ValueError, match="cannot contain|one line"):
            edit_properties(info, texts, {}, info.options, ())
    with pytest.raises(ValueError, match="Windows-1252"):
        rewrite_script_header(SAMPLE, replace(info, title="Łódź"))
    with pytest.raises(ValueError, match="does not end"):
        rewrite_script_header(b"(* open", script_metadata(b"(* open", "a.ifs"))
    with pytest.raises(ValueError, match="different names"):
        edit_properties(info, {}, {}, [*info.options, make_option("MODE", "1", "")], ())
    for name, default, choices in (
        ("", "1", ""),
        ("a=b", "1", ""),
        ("[a", "1", ""),
        ("a", "one", ""),
        ("a", "99999999999", ""),
        ("a", "3", "1=One"),
        ("a", "1", "One"),
        ("a", "1", "1=x|y"),
        ("a", "1", "1=x\n1=y"),
    ):
        with pytest.raises(ValueError):
            make_option(name, default, choices)
    for values in (("", "", ""), ("a|b", "", ""), ("a", "x|y", ""), ("a", "", "x*)")):
        with pytest.raises(ValueError):
            make_parameter(*values)


def test_current_values_follow_a_changed_default():
    option = make_option("Mode", "1", "1=One\n2=Two")
    current = replace(option, value=2)
    assert make_option("Mode", "1", "1=Uno\n2=Dos", current).value == 2
    assert make_option("Mode", "1", "1=One", current).value == 1
    assert make_option("Mode", "2", "1=One\n2=Two", replace(option, value=1)).value == 2


def test_default_values_and_languages(tmp_path):
    info = script_metadata(
        b"(*\n[Infos]\nLanguage=EN, FR\n[Options]\nA=2|1|1=x|2=y\nB=2|9|2=z\n"
        b"[Parameters]\nK=now|before|\n*)",
        "a.ifs",
    )
    restored = with_default_values(info)
    assert [item.value for item in restored.options] == [1, 2]
    assert restored.parameters[0].value == "before"
    assert script_languages(info) == ("EN", "FR")
    (tmp_path / "a.ifs").write_text("(*\n[Infos]\nLanguage=en\n*)")
    (tmp_path / "b.ifs").write_text("begin end.")
    found = languages_of([tmp_path / "a.ifs", tmp_path / "b.ifs", tmp_path / "none.ifs"])
    assert list(found.values()) == [("en",), ("?",), ("?",)]
    assert language_names([("EN", "FR"), ("en",), ("?",), ("CZ",)]) == ("CZ", "EN", "FR", "?")
    assert speaks(("EN", "FR"), "fr") and speaks(("CZ",), "") and not speaks(("CZ",), "EN")
