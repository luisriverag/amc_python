"""Movies are found by number, and no number may ever make one movie replace another."""

import json
import random

import pytest

from amc.application import CatalogService
from amc.catalog import Catalog
from amc.model import Movie
from amc.storage import load, save


def state(catalog):
    return [(movie.number, movie.title) for movie in catalog]


def make(*numbers):
    return Catalog(Movie(number=n, title=f"T{i}") for i, n in enumerate(numbers))


@pytest.mark.parametrize("kind", ["json", "csv", "xml"])
def test_files_with_repeated_or_missing_numbers_keep_every_movie(tmp_path, kind):
    numbers = [3, 0, 3, 3, 1, 0]
    path = tmp_path / f"movies.{kind}"
    if kind == "json":
        rows = [{"number": n, "title": f"T{i}"} for i, n in enumerate(numbers)]
        text = json.dumps({"movies": rows})
    elif kind == "csv":
        text = "number,title\n" + "".join(f"{n},T{i}\n" for i, n in enumerate(numbers))
    else:
        rows = "".join(
            f'<Movie Number="{n}" OriginalTitle="T{i}" FormattedTitle="T{i}"/>'
            for i, n in enumerate(numbers)
        )
        text = f"<AntMovieCatalog><Catalog><Contents>{rows}</Contents></Catalog></AntMovieCatalog>"
    path.write_text(text, encoding="utf-8")
    catalog = load(path)
    expected = [(3, "T0"), (4, "T1"), (5, "T2"), (6, "T3"), (1, "T4"), (7, "T5")]
    assert state(catalog) == expected
    assert [catalog.get(n).title for n, _ in expected] == [title for _, title in expected]
    save(catalog, tmp_path / "again.json")
    assert state(load(tmp_path / "again.json")) == expected


def test_a_number_changed_from_outside_never_loses_a_movie():
    def changed():
        catalog = make(1, 2, 3)
        next(iter(catalog)).number = 2  # Now two movies have number 2.
        return catalog

    both = [(2, "T0"), (2, "T1"), (3, "T2")]
    assert state(changed()) == both
    for change in (
        lambda c: c.sort("title"),
        lambda c: c.reorder(reversed(list(c))),
        lambda c: c.replace(3, Movie(title="T2")),
        lambda c: c.replace_each({3: Movie(title="T2")}),
        lambda c: c.replace_contents(changed()),
        lambda c: c.merge([]),
        lambda c: c.renumber(),
    ):
        catalog = changed()
        change(catalog)
        assert sorted(movie.title for movie in catalog) == ["T0", "T1", "T2"]
        assert len(catalog) == 3
    catalog = changed()
    catalog.change_numbers({3: 9})
    assert state(catalog) == [(2, "T0"), (2, "T1"), (9, "T2")]
    catalog.change_numbers({9: 3})
    catalog.remove(2)
    assert len(catalog) == 2
    assert catalog.get(2) is not None
    catalog.add(Movie(number=2, title="New"), renumber=False)
    assert [number for number, _ in state(catalog)][-1] == 4


def test_a_number_changed_from_outside_is_found():
    catalog = make(1, 2, 3)
    movie = catalog.get(1)
    movie.number = 8
    assert catalog.get(8) is movie
    with pytest.raises(KeyError):
        catalog.get(1)
    assert catalog.add(Movie(title="New")).number == 9
    # 1 is free again.
    assert catalog.add(Movie(number=1, title="First"), renumber=False).number == 1
    assert catalog.remove(8) is movie
    assert len(catalog) == 4


def test_swapped_and_consecutive_numbers_find_the_right_movie():
    catalog = make(1, 2, 3)
    assert catalog.get(1).title == "T0"
    catalog.change_numbers({1: 2, 2: 1})
    assert state(catalog) == [(2, "T0"), (1, "T1"), (3, "T2")]
    assert (catalog.get(1).title, catalog.get(2).title) == ("T1", "T0")
    catalog.renumber(2)
    assert state(catalog) == [(2, "T0"), (3, "T1"), (4, "T2")]
    assert [catalog.get(n).title for n in (2, 3, 4)] == ["T0", "T1", "T2"]
    with pytest.raises(KeyError):
        catalog.get(1)


def test_undo_and_redo_bring_every_movie_back(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title=name) for name in "ABCD"])
    states = [state(service.catalog)]
    for change in (
        lambda: service.change_number(1, 2, swap=True),
        lambda: service.renumber(10, order="title:desc"),
        lambda: service.remove_many([10, 12]),
        lambda: service.merge(make(11, 11, 0), collision="renumber"),
        lambda: service.merge(make(11, 11), collision="replace"),
        lambda: service.add_many([Movie(title="E"), Movie(title="F")], fill_gaps=True),
    ):
        change()
        states.append(state(service.catalog))
        assert state(load(service.path)) == states[-1]
    for expected in reversed(states[:-1]):
        service.undo()
        assert state(service.catalog) == expected
    for expected in states[1:]:
        service.redo()
        assert state(service.catalog) == expected
        assert all(service.catalog.get(n).title == title for n, title in expected)


class PlainCatalog:
    """The rules for numbers, written as simply as possible on a plain list."""

    def __init__(self):
        self.rows = []

    def next(self):
        return max((n for n, _ in self.rows), default=0) + 1

    def add(self, number, title, renumber):
        if renumber or number <= 0 or number in {n for n, _ in self.rows}:
            number = self.next()
        self.rows.append((number, title))

    def merge(self, items, collision):
        used = {n for n, _ in self.rows}
        for number, title in items:
            twice = number > 0 and number in used
            if twice and collision == "skip":
                continue
            if twice and collision == "replace":
                self.rows = [row for row in self.rows if row[0] != number]
            elif number <= 0 or twice:
                number = max(used, default=0) + 1
            self.rows.append((number, title))
            used.add(number)


@pytest.mark.parametrize("seed", range(20))
def test_mixed_changes_follow_the_plain_rules(seed):
    chance = random.Random(seed)
    catalog, plain = Catalog(), PlainCatalog()
    for step in range(120):
        numbers = [n for n, _ in plain.rows]
        action = chance.choice(["add", "add", "merge", "remove", "replace", "swap", "sort"])
        if action == "add":
            number, renumber = chance.randrange(12), chance.random() < 0.3
            catalog.add(Movie(number=number, title=f"{step}"), renumber=renumber)
            plain.add(number, f"{step}", renumber)
        elif action == "merge":
            items = [(chance.randrange(15), f"{step}.{i}") for i in range(3)]
            collision = chance.choice(["skip", "replace", "renumber"])
            incoming = [Movie(number=n, title=t) for n, t in items]
            catalog.merge(incoming, collision=collision)
            plain.merge(items, collision)
        elif action == "sort":
            catalog.sort("number")
            plain.rows.sort()
        elif len(numbers) > 1:
            first, second = chance.sample(numbers, 2)
            if action == "remove":
                catalog.remove(first)
                plain.rows = [row for row in plain.rows if row[0] != first]
            elif action == "replace":
                catalog.replace(first, Movie(number=second, title=f"{step}"))
                plain.rows = [(n, f"{step}") if n == first else (n, t) for n, t in plain.rows]
            else:
                catalog.change_numbers({first: second, second: first})
                swap = {first: second, second: first}
                plain.rows = [(swap.get(n, n), t) for n, t in plain.rows]
        assert state(catalog) == plain.rows
        assert all(catalog.get(n).title == title for n, title in plain.rows)


def test_work_on_many_movies_does_not_read_the_whole_catalog_each_time(monkeypatch):
    catalog = make(*range(1, 501))
    catalog.get(1)
    passes = 0
    values = Catalog.__iter__

    def counted(self):
        nonlocal passes
        passes += 1
        return values(self)

    monkeypatch.setattr(Catalog, "__iter__", counted)
    keys = catalog._keys
    for number in range(1, 501):
        catalog.replace(number, catalog.get(number))
    for number in range(1, 500, 2):
        catalog.remove(number)
    assert catalog._keys is keys  # The list of numbers was never read again.
    assert passes == 0


def test_add_cannot_displace_to_an_occupied_number_or_shift_past_limit(tmp_path):
    service = CatalogService(tmp_path / "movies.json")
    service.add_many([Movie(title="First"), Movie(title="Second")])
    service.add(Movie(title="Last"), number=2147483647)
    before = state(service.catalog)
    for policy in (
        {"number": 1},
        {"number": 1, "displace_to": 1},
        {"number": 1, "displace_to": 2},
        {"number": 1, "displace_to": 3, "shift": True},
        {"number": 2147483647, "shift": True},
        {"shift": True},
    ):
        with pytest.raises(ValueError):
            service.add(Movie(title="New"), **policy)
        assert state(service.catalog) == before == state(load(service.path))
    service.undo()
    assert state(service.catalog) == before[:-1]
