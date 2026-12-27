"""Collection changes through the authenticated HTTP handler."""

from test_web_editor import editor_server, field, login

from amc.application import CatalogService
from amc.identity import activity
from amc.insights import FIELDS
from amc.model import Movie
from amc.storage import load

LIST = "/manage/collections"
REPORT = "/manage/insights"


def test_activity_and_loan_changes(tmp_path):
    service = CatalogService(tmp_path / "movies.amc")
    service.add(Movie(title="Heat", borrower="Pat"))
    service.add(Movie(title="Other"))
    with editor_server(service) as request:
        cookie, csrf = login(request)

        def submit(action, **extra):
            page = request(LIST, cookie=cookie)[2]
            form = dict(
                csrf=csrf,
                catalog_revision=field(page, "catalog_revision"),
                action=action,
                pick_1="1",
            )
            return request(LIST, cookie=cookie, form={**form, **extra})[0]

        assert submit("watchlist", pick_2="1") == 303
        assert submit("favorite") == 303
        assert submit("wishlist") == 303
        assert submit("view", viewing="2999-01-01") == 422
        assert submit("view", viewing="2021-12-01") == 303
        assert submit("view", viewing="2022-01-01") == 303
        page = request(LIST + "?rule=watchlist", cookie=cookie)[2]
        assert b"Other" in page and b"Heat" not in page
        page = request(LIST + "?rule=rewatched", cookie=cookie)[2]
        assert b"2021 (1)" in page and b"2022-01-01" in page and b"Other" not in page
        assert submit("due", due_date="2020-01-01", pick_2="1") == 422
        assert "due" not in activity(load(service.path).metadata, 1)
        assert submit("due", due_date="2020-01-01") == 303
        assert b"Heat" in request(LIST + "?rule=overdue", cookie=cookie)[2]
        assert submit("clear_due") == 303
        data = activity(load(service.path).metadata, 1)
        assert data["favorite"] and data["wishlist"] and "due" not in data
        assert data["views"] == ["2021-12-01", "2022-01-01"]


def test_private_profile_reports_and_stale_forms(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add(Movie(title="Heat"))
    with editor_server(service) as request:
        cookie, csrf = login(request)
        path = REPORT + "?number=1"
        page = request(path, cookie=cookie)[2]
        form = {"profile_" + key: "" for key in FIELDS}
        form.update(
            csrf=csrf,
            number="1",
            profile_Edition="Blu-ray",
            profile_Shelf="Archive",
            profile_Review="<private>",
            profile_Price="15.99",
            profile_Currency="eur",
            profile_Franchise="Series",
            profile_Installment="3",
        )
        assert request(REPORT, cookie=cookie, form=form)[0] == 422
        form["catalog_revision"] = field(page, "catalog_revision")
        assert request(REPORT, cookie=cookie, form={**form, "csrf": "wrong"})[0] == 403
        assert request(REPORT, cookie=cookie, form={**form, "profile_Price": "-1"})[0] == 422
        assert request(REPORT, cookie=cookie, form=form)[0] == 303
        assert request(REPORT, cookie=cookie, form=form)[0] == 422
        assert (
            request(LIST, cookie=cookie, form={**form, "pick_1": "1", "action": "favorite"})[0]
            == 422
        )
        page = request(REPORT + "?report=Shelf", cookie=cookie)[2]
        assert b"Archive (1)" in page and b"15.99 EUR" in page
        assert b"1, 2" in request(REPORT + "?report=Missing+installments", cookie=cookie)[2]
        assert b"&lt;private&gt;" in request(path, cookie=cookie)[2]
        assert b"private&gt;" not in request("/movie/1")[2]
        assert b"/manage/collections?number=1" in request("/movie/1", cookie=cookie)[2]
        assert b"/manage/collections?number=1" not in request("/movie/1")[2]
        assert request(REPORT)[0] != 200
        assert request(LIST)[0] != 200
        assert activity(load(service.path).metadata, 1)["profile"]["Edition"] == "Blu-ray"


def test_large_report_group_paginates_without_putting_private_label_in_link(tmp_path):
    from amc.catalog import Catalog

    service = CatalogService(tmp_path / "movies.json")
    service.replace_catalog(
        Catalog(Movie(title=f"Film {n}", director="Many Films") for n in range(1, 52))
    )
    with editor_server(service) as request:
        cookie, _ = login(request)
        path = REPORT + "?report=Director"
        page = request(path, cookie=cookie)[2]
        assert b"Many Films (51)" in page and b"report=Director&amp;group_index=1" in page
        assert b"Film 51" not in page
        page = request(path + "&group_index=1", cookie=cookie)[2]
        assert b"Film 50" in page and b"Film 51" not in page
        assert b"report=Director&amp;part=2&amp;group_index=1" in page
        page = request(path + "&group_index=1&part=2", cookie=cookie)[2]
        assert b"Film 51" in page and b"Film 50" not in page
