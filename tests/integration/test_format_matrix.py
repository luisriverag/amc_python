"""Measure one field at a time through the same save paths used by collectors."""

from dataclasses import fields
from pathlib import Path
from tempfile import TemporaryDirectory

from amc.application import CatalogService
from amc.catalog import Catalog
from amc.errors import CatalogError
from amc.model import Movie
from amc.portable import pack_archive, restore_archive
from amc.storage import load, save_working_catalog

MATRIX = Path(__file__).parents[2] / "docs/data-formats/field-matrix.tsv"
FORMATS = ("json", "working", "amc", "xml", "csv", "portable")


def measure(folder, field, fmt):
    directory = folder / field.name / fmt
    directory.mkdir(parents=True)
    values = {
        "number": 7,
        "date": "2024-01-02",
        "date_watched": "2024-01-03",
        "picture": "cover.png",
        "extras": {"UnknownTag": "Café"},
        "year": 2005,
        "color_tag": 2,
        "length": 100,
        "checked": True,
    }
    expected = values.get(
        field.name, 5.5 if "float" in field.type else 2 if "int" in field.type else "Café"
    )
    movie = Movie(**{"number": 7, field.name: expected})
    (directory / "cover.png").write_bytes(b"fixture")
    service = CatalogService(directory / "source.json")
    service.replace_catalog(Catalog([movie]))
    before = service.path.read_bytes()
    target = directory / ("result." + fmt)
    try:
        if fmt == "portable":
            archive = directory / "backup.zip"
            pack_archive(service.path, archive)
            target = restore_archive(archive, directory / "restored")
        elif fmt == "working":
            target = directory / "work.amc"
            save_working_catalog(service.catalog, target)
        else:
            service.export(target, format=fmt)
        reopened = next(iter(load(target)))
    except (ValueError, TypeError, CatalogError):
        return "rejected"
    finally:
        assert before == service.path.read_bytes()
    actual = getattr(reopened, field.name)
    if field.name == "extras":
        return "opaque" if actual.get("UnknownTag") == "Café" else "omitted"
    if field.name == "title" and reopened.display_title() == expected and not actual:
        return "converted"
    if field.name == "picture" and fmt == "portable":
        assert (target.parent / actual).read_bytes() == b"fixture"
    if expected == actual:
        return "typed"
    return "omitted" if actual in (None, "") else "converted"


def matrix(directory):
    lines = ["\t".join(("field", *FORMATS))]
    for field in fields(Movie):
        lines.append("\t".join([field.name, *(measure(directory, field, fmt) for fmt in FORMATS)]))
    return "\n".join(lines) + "\n"


def test_field_directions(tmp_path):
    assert matrix(tmp_path) == MATRIX.read_text(encoding="utf-8")


if __name__ == "__main__":
    with TemporaryDirectory() as root:
        MATRIX.write_text(matrix(Path(root)), encoding="utf-8")


def test_preflight_leaves_output_and_personal_data_private(tmp_path, capsys):
    from amc.cli import main

    service = CatalogService(tmp_path / "source.json")
    service.add(Movie(title="Private title", borrower="Private person", checked=True))
    service.enable_identities()
    source = service.path.read_bytes()
    for fmt in ("csv", "amc", "xml"):
        target = tmp_path / ("existing." + fmt)
        target.write_bytes(b"untouched")
        assert (
            main(
                [
                    "-c",
                    str(service.path),
                    "export-" + fmt,
                    str(target),
                    "--scope",
                    "checked",
                    "--preflight",
                ]
            )
            == 0
        )
        report = capsys.readouterr().out
        assert "Private" not in report and "amc_python_identity" in report
        if fmt == "amc":
            assert "Converted title" in report
        assert target.read_bytes() == b"untouched"
        assert service.path.read_bytes() == source
