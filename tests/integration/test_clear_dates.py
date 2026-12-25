from dataclasses import replace

import pytest

from amc.application import CatalogService
from amc.model import Movie


@pytest.mark.parametrize("field", ["date", "date_watched"])
@pytest.mark.parametrize("suffix", [".amc", ".json"])
def test_a_date_can_be_cleared(tmp_path, field, suffix):
    path = tmp_path / f"movies{suffix}"
    dates = {"date": "2020-01-02", "date_watched": "2021-03-04"}
    CatalogService(path).add(Movie(title="Film", **dates))
    service = CatalogService(path)
    service.replace(1, replace(service.catalog.get(1), **{field: ""}))
    saved = CatalogService(path).catalog.get(1)
    assert {name: getattr(saved, name) for name in dates} == {**dates, field: ""}
