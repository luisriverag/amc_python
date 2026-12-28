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
