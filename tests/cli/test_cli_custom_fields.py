"""The custom-fields command, and custom fields in CSV and media imports."""

from __future__ import annotations

import wave
from dataclasses import replace

import pytest

from amc.application import CatalogService
from amc.cli import main
from amc.custom_fields import (
    custom_field_definitions,
    editable_custom_fields,
    with_custom_values,
)
from amc.model import Movie
from amc.storage import load


def _service(path, *fields):
    service = CatalogService(path)
    service.add(Movie(title="Alien", director="Scott"))
    for tag, kind, options in fields:
        service.add_custom_field_definition(
            namespace="native", tag=tag, label=f"My {tag}", field_type=kind
        )
        field = custom_field_definitions(service.catalog.metadata)[-1]
        service.edit_custom_field_definition(
            field,
            label=field.label,
            choices=field.choices,
            options=replace(field.options, **options),
        )
    return service


def _values(path, number=1):
    catalog = load(path)
    fields = editable_custom_fields(catalog.get(number), catalog.metadata)
    return {item.tag: item.value for item in fields}


def test_custom_fields_command_reviews_before_it_saves(tmp_path, capsys):
    path, exported = tmp_path / "a.json", tmp_path / "fields.xml"
    service = _service(path, ("Shelf", "ftString", {}))
    service.replace(
        1, with_custom_values(service.catalog.get(1), service.catalog.metadata, {"Shelf": "A1"})
    )
    run = ["-c", str(path), "custom-fields"]
    assert main([*run, "list"]) == 0
    assert capsys.readouterr().out == "Shelf\tMy Shelf\tString\n"
    assert main([*run, "export", str(exported)]) == 0
    data = exported.read_bytes().replace(b"ftString", b"ftDate")
    exported.write_bytes(data)
    before = path.read_bytes()
    assert main([*run, "import", str(exported)]) == 0
    output = capsys.readouterr().out
    assert "deleted: 1" in output and "Movie 1: A1" in output and "Nothing was saved" in output
    assert main([*run, "import", str(exported), "--apply"]) != 0
    assert "--delete-values" in capsys.readouterr().err
    assert main([*run, "clear"]) == 0
    assert path.read_bytes() == before
    assert main([*run, "import", str(exported), "--apply", "--delete-values"]) == 0
    assert _values(path) == {"Shelf": ""}
    assert main([*run, "clear", "--apply"]) == 0
    assert not custom_field_definitions(load(path).metadata)
    assert main([*run, "clear"]) != 0


def _csv(tmp_path, text):
    source = tmp_path / "in.csv"
    source.write_text(text, encoding="utf-8")
    return str(source)


def test_csv_import_fills_custom_fields(tmp_path, capsys):
    path = tmp_path / "a.json"
    _service(path, ("Shelf", "ftString", {}), ("Score", "ftReal1", {}), ("Seen", "ftBoolean", {}))
    source = _csv(tmp_path, 'title,shelf,custom:Score,My Seen,Place\nHeat,B2,"7,25",yes,x\n')
    assert main(["-c", str(path), "import", source]) == 0
    assert _values(path, 2) == {"Shelf": "B2", "Score": "7.3", "Seen": "True"}
    assert load(path).get(2).extras["Place"] == "x"
    # A chosen column wins, in any letter case.
    source = _csv(tmp_path, "title,Place\nRan,C3\n")
    assert main(["-c", str(path), "import", source, "--column", "Place=custom:shelf"]) == 0
    assert _values(path, 3)["Shelf"] == "C3"
    before = path.read_bytes()
    for text, column, message in (
        ("title,Score\nRan,1\nBad,high\n", "", "row 3"),
        ("title,Place\nRan,1\n", "Place=custom:Nothing", "custom:Nothing"),
        ("title,Shelf,Place\nRan,1,2\n", "Place=custom:Shelf", "duplicate"),
    ):
        options = ["--column", column] if column else []
        assert main(["-c", str(path), "import", _csv(tmp_path, text), *options]) != 0
        assert message in capsys.readouterr().err
    assert path.read_bytes() == before


@pytest.mark.parametrize("fields", ["", "custom:Shelf"])
def test_csv_update_changes_custom_fields(tmp_path, capsys, fields):
    path = tmp_path / "a.json"
    _service(path, ("Shelf", "ftString", {}), ("Row", "ftString", {}))
    source = _csv(tmp_path, "number,title,director,Shelf\n1,Alien,Other,B2\n")
    command = ["-c", str(path), "import", source, "--collision", "update"]
    assert main([*command, "--fields", fields]) == 0
    assert _values(path) == {"Shelf": "B2", "Row": ""}
    assert load(path).get(1).director == ("Scott" if fields else "Other")
    assert main([*command, "--fields", "custom:Nothing"]) != 0
    assert "custom:nothing" in capsys.readouterr().err


def test_media_import_fills_mapped_custom_fields(tmp_path):
    folder = tmp_path / "Films"
    folder.mkdir()
    for part in (1, 2):
        with wave.open(str(folder / f"Heat.CD{part}.WAV"), "wb") as sound:
            sound.setparams((1, 1, 8000, 0, "NONE", "not compressed"))
            sound.writeframes(b"\0" * 8000)
    path = tmp_path / "a.json"
    mapped = {
        "Folder": ("Folder", "ftString"),
        "Kind": ("ExtWithoutDot", "ftString"),
        "Parts": ("Disks", "ftInteger"),
        "Sizes": ("sizestr", "ftString"),
        "Wrong": ("Name", "ftInteger"),
        "Label": ("VolumeLabel", "ftString"),
    }
    _service(path, *((tag, kind, {}) for tag, (_, kind) in mapped.items()))
    # Files from the original can spell a property in another letter case.
    service = CatalogService(path)
    catalog = service.catalog
    for entry in catalog.metadata["native"]["custom_fields"]:
        entry["media_info"] = mapped[entry["tag"]][0]
    service.replace_catalog(catalog)
    assert main(["-c", str(path), "import-media", str(folder), "--merge-parts"]) == 0
    size = (folder / "Heat.CD1.WAV").stat().st_size
    assert _values(path, 2) == {
        "Folder": "Films",
        "Kind": "wav",
        "Parts": "2",
        "Sizes": f"{size}+{size}",
        "Wrong": "",
        "Label": "",
    }
