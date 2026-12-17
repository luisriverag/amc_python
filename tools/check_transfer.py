"""Exchange independent portable archives between CI runners."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from amc.application import CatalogService
from amc.model import Movie
from amc.portable import pack_archive, restore_archive
from amc.storage import load


def produce(root: Path, destination: Path) -> None:
    service = CatalogService(root / "films.json")
    for folder in ("Café", "Films"):
        (root / folder).mkdir()
        (root / folder / "Cover.PNG").write_bytes(folder.encode())
    template = root / "résumé.html"
    template.write_text("Résumé", encoding="utf-8")
    service.add(
        Movie(
            title="Cinéstore",
            picture="Café/Cover.PNG",
            extras={"native_supplementary_records": [{"picture_path": "Films/Cover.PNG"}]},
        )
    )
    service.add(Movie(title="Embedded", extras={"native_picture_base64": "YWJj"}))
    service.enable_identities()
    pack_archive(service.path, destination, (template,))


def verify(root: Path, archive: Path) -> None:
    target = root / "restored"
    catalog = load(restore_archive(archive, target))
    assert len(catalog) == 2 and catalog.movie_id(1) != catalog.movie_id(2)
    movie = catalog.get(1)
    assert movie.title == "Cinéstore"
    assert (target / movie.picture).read_bytes() == "Café".encode()
    assert (
        target / movie.extras["native_supplementary_records"][0]["picture_path"]
    ).read_bytes() == b"Films"
    assert catalog.get(2).extras["native_picture_base64"] == "YWJj"
    assert (target / "templates/1.html").read_text(encoding="utf-8") == "Résumé"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=["produce", "verify"])
    parser.add_argument("archives", type=Path, nargs="+")
    args = parser.parse_args()
    for path in args.archives:
        with TemporaryDirectory() as directory:
            print(args.task, path)
            (produce if args.task == "produce" else verify)(Path(directory), path)
