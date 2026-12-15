from pathlib import Path

from amc.cli import main
from amc.model import Movie
from amc.script_runtime import preview_catalog_script
from amc.storage import load

SWAP_FIELDS = Path(__file__).parents[1] / "fixtures" / "script-runtime" / "SwapFields.ifs"


def test_original_swap_fields_script(tmp_path: Path, capsys):
    catalog = tmp_path / "catalog.json"
    assert main(["-c", str(catalog), "add", "Example", "--director", "Director"]) == 0
    before = catalog.read_bytes()
    command = [
        "-c",
        str(catalog),
        "run-script",
        str(SWAP_FIELDS),
        "1",
        "--field",
        "director",
        "--field",
        "producer",
    ]
    assert main(command) == 0
    assert catalog.read_bytes() == before
    assert '"after": "Director"' in capsys.readouterr().out
    assert main([*command, "--apply"]) == 0
    movie = load(catalog).get(1)
    assert (movie.director, movie.producer) == ("", "Director")


def test_unsupported_operation_does_not_save_partial_change(tmp_path: Path, capsys):
    script = tmp_path / "network.ifs"
    script.write_text(
        "begin SetField(fieldDirector, 'Changed'); GetPage('https://example.com'); end.",
        encoding="utf-8",
    )
    catalog = tmp_path / "catalog.json"
    assert main(["-c", str(catalog), "add", "Example", "--director", "Original"]) == 0
    before = catalog.read_bytes()
    assert main(["-c", str(catalog), "run-script", str(script), "1", "--apply"]) == 2
    assert "unsupported AMC script operation: getpage" in capsys.readouterr().err
    assert catalog.read_bytes() == before


def test_amc_numeric_field_constants_and_string_builtins(tmp_path: Path):
    script = tmp_path / "trim.ifs"
    script.write_text("begin SetField(14, UpperCase(Trim(GetField(14)))); end.", encoding="utf-8")
    preview = preview_catalog_script(script, Movie(director="  Example  "))
    assert preview.movie.director == "EXAMPLE"
