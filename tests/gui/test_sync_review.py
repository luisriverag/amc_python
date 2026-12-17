from unittest.mock import Mock, patch

import pytest

from amc.application import CatalogService
from amc.catalog import Catalog
from amc.model import Movie
from amc.review import compare_window
from amc.storage import load, save


@pytest.mark.parametrize("change", ["different", "duplicate", "stale", "confirmed"])
def test_number_sync_requires_review_before_writing(tmp_path, change):
    target = tmp_path / "target.json"
    source = tmp_path / "source.json"
    app = CatalogService(target)
    app.add(Movie(title="Alien", year=1979))
    if change == "duplicate":
        app.add(Movie(title="Alien", year=1979))
    app.enable_identities()
    title = "Alien" if change in {"duplicate", "stale"} else "Another film"
    save(Catalog([Movie(number=1, title=title, year=1979, director="Scott")]), source)
    parent = Mock(service=app)
    dialog, tree = Mock(), Mock()
    tree.selection.return_value = ("0",)
    original = target.read_bytes()
    with (
        patch("tkinter.filedialog.askopenfilename", return_value=str(source)),
        patch("amc.review.review_table", return_value=(dialog, tree)),
        patch("amc.review.ttk.Button") as button,
        patch("amc.review.messagebox.askyesno", return_value=True),
        patch("amc.review.messagebox.askokcancel", return_value=change == "confirmed") as confirm,
        patch("amc.review.messagebox.showerror") as error,
    ):
        compare_window(parent, False)
        if change == "stale":
            save(Catalog([Movie(number=1, title="Replacement")]), source)
        incoming = source.read_bytes()
        button.call_args.kwargs["command"]()
    assert source.read_bytes() == incoming
    if change == "stale":
        error.assert_called_once()
        assert "changed" in error.call_args.args[1]
    else:
        confirm.assert_called_once()
        assert "Alien" in confirm.call_args.args[1] and title in confirm.call_args.args[1]
    if change == "confirmed":
        assert load(target).get(1).title == title
    else:
        assert target.read_bytes() == original
        parent.refresh.assert_not_called()
