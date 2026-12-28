"""Integrity checks for catalog exchange and externally persisted loan history."""

from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest

from amc.application import CatalogService
from amc.catalog import Catalog
from amc.loans import append_event, append_legacy_history
from amc.model import Movie
from amc.native import decode_clipboard_movie, encode_clipboard_movie
from amc.supplementary import supplementary_rows


@pytest.mark.parametrize("suffix", [".json", ".amc"])
def test_log_only_local_loan_transactions(tmp_path: Path, suffix: str) -> None:
    service = CatalogService(tmp_path / ("movies" + suffix))
    log = tmp_path / "history.tsv"
    service.loan_listener = lambda old, new: append_legacy_history(old, new, log, service.path)
    imported = Catalog([Movie(1, title="Imported")])
    append_event(imported, imported.get(1), action="out", borrower="Imported name")
    service.replace_catalog(imported)
    assert service.loan_history()[0].borrower == "Imported name"
    assert not log.exists()
    with patch.object(service, "_write", side_effect=OSError("disk full")), pytest.raises(OSError):
        service.check_out(1, "Failed")
    assert not log.exists()
    service.check_out(1, "Local")
    service.check_in(1)
    service.add(Movie(title="Second", borrower="Ana"), track_loan=True)
    service.replace(2, replace(service.catalog.get(2), borrower="Leo"), track_loan=True)
    service.remove_borrower("Leo", return_movies=True)
    service.undo()
    service.redo()
    rows = [row.split("\t") for row in log.read_text().splitlines()[1:]]
    assert [(row[2], row[-1]) for row in rows] == [
        ("Out", "Local"),
        ("In", "Local"),
        ("Out", "Ana"),
        ("In", "Ana"),
        ("Out", "Leo"),
        ("In", "Leo"),
    ]


def test_xml_and_native_extra_links_stay_with_source(tmp_path: Path) -> None:
    pytest.importorskip("tkinter")
    from amc.movie_clipboard import expand_links

    fragment = '<Extras><Extra ETitle="A" EPicture="pics/a.jpg" Other="preserve"/></Extras>'
    source = Movie(
        2,
        title="Film",
        extras={
            "xml_movie_sections": [fragment],
            "native_supplementary_records": [
                {"title": "B", "picture_path": "embedded.png", "picture_base64": "YQ=="}
            ],
        },
    )
    copied = expand_links(source, tmp_path)
    assert [r.picture for r in supplementary_rows(copied)] == [
        "embedded.png",
        str(tmp_path / "pics" / "a.jpg"),
    ]
    assert 'Other="preserve"' in copied.extras["xml_movie_sections"][0]
    assert source.extras["xml_movie_sections"] == [fragment]
    standalone = expand_links(source, tmp_path, standalone=True)
    assert len(supplementary_rows(standalone)) == 2
    decoded = decode_clipboard_movie(
        encode_clipboard_movie(standalone, {}, encoding="utf-8"), encoding="utf-8"
    )
    assert [r.picture for r in supplementary_rows(decoded)] == [
        "embedded.png",
        str(tmp_path / "pics" / "a.jpg"),
    ]


def test_standalone_number_follows_renumbering() -> None:
    catalog = Catalog([Movie(3, title="Film", extras={"native_movie_number": 3})])
    catalog.change_numbers({3: 8})
    movie = catalog.get(8)
    restored = decode_clipboard_movie(encode_clipboard_movie(movie, {}))
    assert restored.number == 8
    assert movie.extras["native_movie_number"] == 3
