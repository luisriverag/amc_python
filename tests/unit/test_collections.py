import pytest

from amc.application import CatalogService
from amc.identity import activity, matches
from amc.model import Movie


@pytest.mark.parametrize("ext", ["amc", "json"])
def test_collections(tmp_path, ext):
    service = CatalogService(tmp_path / f"movies.{ext}")
    service.add(Movie(title="A"))
    service.add(Movie(title="B"))
    for flag in ("favorite", "watchlist", "wishlist"):
        service.record_activity([1], flag)
        assert matches(service.catalog.metadata, 1, flag)
    for day in ("2020-12-31", "2021-01-01"):
        service.record_activity([1], "view", day)
    service.renumber(10)
    service = CatalogService(service.path)
    metadata = service.catalog.metadata
    assert matches(metadata, 10, "rewatched")
    assert not matches(metadata, 10, "watchlist")
    assert matches(metadata, 11, "unwatched")
    assert activity(metadata, 10)["views"] == ["2020-12-31", "2021-01-01"]
    assert "2020-12-31" not in str(service.catalog.subset([service.catalog.get(11)]).metadata)
    service.check_out(10, "Borrower")
    with pytest.raises(ValueError):
        service.record_activity([10, 11], "due", "2020-01-01")
    assert not matches(service.catalog.metadata, 10, "overdue")
    service.record_activity([10], "due", "2020-01-01")
    assert matches(service.catalog.metadata, 10, "overdue")
    service.check_in(10)
    assert not matches(service.catalog.metadata, 10, "due")
    assert len(service.loan_history()) == 2
