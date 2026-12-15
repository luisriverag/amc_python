import base64
import io
from pathlib import Path

import pytest
from PIL import Image

from amc.application import CatalogService
from amc.cli import main
from amc.model import Movie
from amc.script_exchange import prepare_script_workspace, preview_script_results
from amc.storage import load, save_native


def test_script_workspace_round_trip_merges_core_pack_changes(tmp_path: Path, capsys):
    catalog = tmp_path / "catalog.json"
    app = CatalogService(catalog)
    movie = app.add(Movie(title="Local title", original_title="Film", extras={"local": True}))
    app.add(Movie(title="Untouched", original_title="Untouched"))
    job = tmp_path / "job"
    assert main(["-c", str(catalog), "prepare-script-run", str(job), str(movie.number)]) == 0
    assert (job / "working.amc").read_bytes() == (job / "baseline.amc").read_bytes()
    assert len(load(job / "working.amc")) == 1

    # Simulate the movie and supplementary records written by the original host.
    native = load(job / "working.amc")
    selected = native.get(movie.number).to_dict()
    selected.update(rating=8.5, director="Script Director")
    image = io.BytesIO()
    Image.new("RGB", (4, 4), "navy").save(image, format="PNG")
    embedded = base64.b64encode(image.getvalue()).decode("ascii")
    selected["extras"]["native_picture_base64"] = embedded
    selected["extras"]["native_supplementary_records"] = [
        {
            "title": "Actor image",
            "tag": "actor",
            "url": "https://example.com/image",
            "picture_base64": embedded,
        }
    ]
    native.replace(movie.number, Movie.from_dict(selected))
    save_native(native, job / "working.amc")

    current = app.catalog.get(movie.number).to_dict()
    current["comments"] = "Edited while AMC was open"
    app.replace(movie.number, Movie.from_dict(current))
    before = catalog.read_bytes()
    capsys.readouterr()
    command = ["-c", str(catalog), "import-script-results", str(job)]
    assert main(command) == 0
    assert catalog.read_bytes() == before
    preview = capsys.readouterr().out
    assert "Script Director" in preview and "extras.native_supplementary_records" in preview
    assert main([*command, "--apply"]) == 0
    saved = load(catalog)
    assert saved.get(movie.number).title == "Local title"
    assert saved.get(movie.number).director == "Script Director"
    assert saved.get(movie.number).comments == "Edited while AMC was open"
    assert saved.get(movie.number).extras["local"] is True
    assert (
        saved.get(movie.number).extras["native_supplementary_records"][0]["title"] == "Actor image"
    )
    assert saved.get(2).title == "Untouched"
    assert preview_script_results(CatalogService(catalog), job) == []


def test_conflicting_script_result_is_rejected(tmp_path: Path):
    app = CatalogService(tmp_path / "catalog.json")
    movie = app.add(Movie(title="Film", original_title="Film", director="Before"))
    workspace = tmp_path / "job"
    working = prepare_script_workspace(app, workspace, [movie.number])
    native = load(working)
    original = native.get(movie.number).to_dict()
    native.replace(movie.number, Movie.from_dict({**original, "director": "From script"}))
    save_native(native, working)
    app.replace(movie.number, Movie.from_dict({**movie.to_dict(), "director": "Local edit"}))
    with pytest.raises(ValueError, match="director changed since workspace creation"):
        preview_script_results(app, workspace)
