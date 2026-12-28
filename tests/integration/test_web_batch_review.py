"""Large selection reviews use one signed scope and never mutate on preview."""

from html import unescape

from test_web_editor import editor_server, field, login

from amc.application import CatalogService
from amc.model import Movie
from amc.storage import load
from amc.web_edit import movie_revision


def snapshot(page):
    return {
        key: unescape(field(page, key)) for key in ("numbers", "catalog_revision", "scope_token")
    }


def test_large_filtered_batch_review(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many(
        [Movie(title=f"Film {number}", comments="Old") for number in range(301)]
        + [Movie(title="Outside", comments="Old")]
    )
    with editor_server(service) as request:
        cookie, csrf = login(request)
        page = request("/?q=Film", cookie=cookie)[2]
        assert b"Select all 301 matches" in page
        selection = {
            "csrf": csrf,
            **snapshot(page),
            "action": "review_all",
            "catalog_query": "q=Film",
        }

        def post(**values):
            return request("/manage/batch-edit", cookie=cookie, form={**selection, **values})

        assert post(numbers=selection["numbers"] + ",302")[0] == 422
        status, _, page = post()
        assert status == 200 and b"#301 Film 300" in page and b"Outside" not in page
        fields = {
            "producer": "A & B",
            "media_type": "Blu-ray",
            "certification": "PG",
            "source": "Home",
            "clear_comments": "1",
        }
        assert post(action="preview", comments="Text", **fields)[0] == 422
        status, _, page = post(action="preview", **fields)
        assert status == 200 and b"Apply to 301 movies" in page
        assert load(service.path).get(1).comments == "Old"
        token = field(page, "review_token")
        assert post(action="apply", review_token=token, director="Wrong", **fields)[0] == 422
        status, headers, _ = post(action="apply", review_token=token, **fields)
        assert status == 303 and "q=Film" in headers["Location"]
        assert post()[0] == 422
        saved = load(service.path)
        assert saved.get(302).comments == "Old"
        for number in range(1, 302):
            movie = saved.get(number)
            assert movie.comments == "" and movie.producer == "A & B"
            assert (
                movie.certification == "PG"
                and movie.media_type == "Blu-ray"
                and movie.source == "Home"
            )


def test_selection_removal_is_confirmed_and_refuses_loans(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    one, two, three = service.add_many(
        [Movie(title="One"), Movie(title="Two"), Movie(title="Three", borrower="Pat")]
    )
    with editor_server(service) as request:
        cookie, csrf = login(request)
        select = {
            "csrf": csrf,
            "action": "remove",
            "select_1": movie_revision(one),
            "select_2": movie_revision(two),
        }
        assert (
            request(
                "/manage/selection",
                cookie=cookie,
                form={**select, "select_3": movie_revision(three)},
            )[0]
            == 422
        )
        status, _, page = request("/manage/selection", cookie=cookie, form=select)
        assert status == 200 and b"Confirm removal" in page
        form = {
            "csrf": csrf,
            **snapshot(page),
            "action": "remove",
            "review_token": field(page, "review_token"),
        }

        def remove(**values):
            return request("/manage/batch-edit", cookie=cookie, form={**form, **values})[0]

        assert remove() == 422
        assert remove(confirm="1", numbers="1") == 422
        assert len(load(service.path)) == 3
        assert remove(confirm="1") == 303
        assert [m.title for m in load(service.path)] == ["Three"]


def test_reviewed_inverse_handoff_is_private_and_expires_on_change(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many(
        [Movie(title=f"Film {number}", category="Kept") for number in range(301)]
        + [Movie(title="Outside", category="Excluded")]
    )
    with editor_server(service) as request:
        cookie, csrf = login(request)
        page = request("/?q=Film", cookie=cookie)[2]
        selection = {"csrf": csrf, **snapshot(page), "action": "invert", "exclude": "1,2"}
        status, _, page = request("/manage/batch-edit", cookie=cookie, form=selection)
        assert status == 200 and b"299 selected" in page
        scope = {"csrf": csrf, **snapshot(page)}
        assert scope["numbers"].startswith("3,4,")
        for action, target in (
            ("stats", "/statistics"),
            ("report", "/reports"),
            ("export", "/manage/export"),
        ):
            status, headers, _ = request(
                "/manage/batch-edit", cookie=cookie, form={**scope, "action": action}
            )
            location = headers["Location"]
            assert status == 303 and location.startswith(
                target + "?scope=Selected&numbers=review-299-"
            )
            status, _, data = request(location, cookie=cookie)
            assert status == 200 and b"299 selected" in data
            token = field(data, "numbers")
            if action == "stats":
                csv = location.replace("/statistics?", "/statistics.csv?")
                assert b"Kept" in request(csv, cookie=cookie)[2]
                other, _ = login(request)
                assert request(csv, cookie=other)[0] == 422
            elif action == "report":
                status, _, report = request("/print?scope=Selected&numbers=" + token, cookie=cookie)
                assert status == 200 and b"Film 300" in report and b"Outside" not in report
            else:
                status, _, data = request(
                    target,
                    cookie=cookie,
                    form={"csrf": csrf, "scope": "Selected", "numbers": token, "format": "csv"},
                )
                assert status == 200 and b"Film 300" in data and b"Outside" not in data
        assert (
            request(
                "/manage/batch-edit",
                cookie=cookie,
                form={**scope, "action": "preview", "category": "New"},
            )[0]
            == 200
        )
        service.add(Movie(title="Changed"))
        assert request(csv, cookie=cookie)[0] == 422


def test_loans_pager_and_available_movie_picker(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many(
        [Movie(title=f"Film {n}", borrower="Pat") for n in range(501)] + [Movie(title="Available")]
    )
    with editor_server(service) as request:
        cookie, csrf = login(request)
        page = request("/loans?borrower=Pat", cookie=cookie)[2]
        assert b"loan_page=2" in page and b"in_501" not in page
        page = request("/loans?borrower=Pat&loan_page=2&find=Available", cookie=cookie)[2]
        assert b"in_501" in page and b"pick_502" in page and b"in_1'" not in page
        form = {
            "csrf": csrf,
            "action": "out",
            "borrower": "Pat",
            "pick_502": "1",
            "catalog_revision": field(page, "catalog_revision"),
        }
        assert request("/manage/loans", cookie=cookie, form=form)[0] == 303
        assert load(service.path).get(502).borrower == "Pat"
