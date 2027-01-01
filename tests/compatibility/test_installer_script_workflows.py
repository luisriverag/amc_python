"""Verify shipped bytes, with optional coverage of retained installer samples."""

import base64
import csv
import hashlib
import io
import json
import os
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import pytest
from PIL import Image

from amc.application import CatalogService
from amc.custom_fields import editable_custom_fields
from amc.model import Movie
from amc.script_runtime import ScriptCancelled, ScriptSession, _Host, preview_catalog_script
from amc.storage import load

ROOT = Path(__file__).resolve().parents[2]
RECORDINGS = ROOT / "tests/fixtures/script-replays"
PACK = ROOT / "tools/packaging/extras/amc-4.2.3.3-scripts.zip"


@pytest.fixture(scope="module")
def installer_scripts(tmp_path_factory):
    supplied = os.environ.get("AMC_INSTALLER_SCRIPTS_DIR")
    if supplied:
        return Path(supplied)
    directory = tmp_path_factory.mktemp("bundled-scripts")
    with ZipFile(PACK) as archive:
        for name in archive.namelist():
            assert Path(name).name == name
            (directory / name).write_bytes(archive.read(name))
    return directory


def original_script(directory, name):
    path = directory / name
    if not path.is_file():
        pytest.skip("Set AMC_INSTALLER_SCRIPTS_DIR to test files outside the retained bundle")
    with (ROOT / "docs/script-results-v1.tsv").open(encoding="utf-8", newline="") as stream:
        row = next(
            item
            for item in csv.DictReader(stream, delimiter="\t")
            if item["Installer script"] == name
        )
    assert hashlib.sha256(path.read_bytes()).hexdigest() == row["Installer SHA-256"]
    return path


def preview_and_reopen(service, script, expected, **kwargs):
    before_bytes = service.path.read_bytes()
    before = service.catalog.get(1)
    proposal = preview_catalog_script(script, before, metadata=service.catalog.metadata, **kwargs)
    assert proposal.changes and service.path.read_bytes() == before_bytes

    def apply():
        service.apply_script_movies(
            [proposal.movie], script_name=proposal.script_name, source_hash=proposal.source_hash
        )

    with patch.object(service, "_write", side_effect=OSError("test injected save failure")):
        with pytest.raises(OSError, match="test injected save failure"):
            apply()
    assert service.path.read_bytes() == before_bytes and service.catalog.get(1) == before
    apply()
    saved = load(service.path)
    for field, value in expected.items():
        assert getattr(saved.get(1), field) == value
    service.undo()
    assert load(service.path).get(1) == before
    return proposal, saved


@pytest.mark.parametrize(
    ("name", "movie", "args", "expected"),
    [
        (
            "SwapFields.ifs",
            Movie(original_title="Example", director="Director", producer="Producer"),
            {"selected_fields": ("director", "producer")},
            {"director": "Producer", "producer": "Director"},
        ),
        (
            "RemoveBadChars.ifs",
            Movie(original_title="Ex\x7fample", comments="Keep\r\nline"),
            {},
            {"original_title": "Example", "comments": "Keep\r\nline"},
        ),
        (
            "ClearField.ifs",
            Movie(original_title="Example", director="Director", producer="Producer"),
            {
                "choose_tree": lambda _title, _more, labels: next(
                    i for i, label in enumerate(labels) if "/Director" in label
                )
            },
            {"director": "", "producer": "Producer"},
        ),
        (
            "ChangeLetterDrive.ifs",
            Movie(original_title="Example", file_path=r"C:\Media\Movie.mkv"),
            {
                "choose_tree": lambda _title, _more, labels: next(
                    i for i, label in enumerate(labels) if "(FilePath)" in label
                ),
                "inputs": ("e",),
            },
            {"file_path": r"E:\Media\Movie.mkv"},
        ),
        (
            "XMLImport Movies NNov Edition.ifs",
            Movie(original_title="Example", year=1998),
            {
                "file_inputs": {
                    r"..\Catalogs\www.movies.nnov.ru.xml": (
                        b'<AntMovieCatalog><Catalog><Contents><Movie OriginalTitle="Example" '
                        b'TranslatedTitle="Example" Year="2001"/></Contents></Catalog></AntMovieCatalog>'
                    )
                },
                "pick_indices": (0,),
            },
            {"year": 2001},
        ),
        (
            "XMLImport.ifs",
            Movie(original_title="Example", year=1998),
            {
                "inputs": ("source.xml", "Example"),
                "file_inputs": {
                    "source.xml": (
                        b'<AntMovieCatalog><Catalog><Contents><Movie OriginalTitle="Example" '
                        b'TranslatedTitle="Example" Year="2001"/></Contents></Catalog></AntMovieCatalog>'
                    )
                },
                "pick_indices": (0,),
            },
            {"year": 2001},
        ),
        (
            "Abandomoviez.ifs",
            Movie(original_title="Example"),
            {
                "responses": RECORDINGS / "Abandomoviez.ifs.json",
                "pick_indices": (0,),
                "inputs": ("Example", "Example"),
            },
            {
                "original_title": "Example Film",
                "translated_title": "Película Ejemplo",
                "category": "Drama",
                "country": "España",
                "year": 2004,
            },
        ),
        (
            "adictosalcine (ES).ifs",
            Movie(original_title="Example"),
            {
                "responses": RECORDINGS / "adictosalcine (ES).ifs.json",
                "pick_indices": (0,),
                "inputs": ("Example",),
            },
            {
                "original_title": "Example Film",
                "translated_title": "Película Ejemplo",
                "category": "Drama",
                "description": "Descripción ficticia.",
            },
        ),
        (
            "7arte.ifs",
            Movie(original_title="Example"),
            {
                "responses": RECORDINGS / "7arte.ifs.json",
                "pick_indices": (0,),
                "inputs": ("Example",),
            },
            {
                "original_title": "Example Film",
                "translated_title": "Filme Exemplo",
                "actors": "Example Actor",
                "country": "Portugal",
                "year": 2004,
                "length": 92,
            },
        ),
        (
            "dvd-bonus.ifs",
            Movie(original_title="Example", comments="Old"),
            {
                "responses": RECORDINGS / "dvd-bonus.ifs.json",
                "pick_indices": (0,),
                "inputs": ("Example",),
                "options": {"Appends": 0},
            },
            {"comments": "Open the extras menu."},
        ),
        (
            "FilmPub.ifs",
            Movie(original_title="Example"),
            {
                "responses": RECORDINGS / "FilmPub.ifs.json",
                "pick_indices": (0,),
                "inputs": ("Example",),
            },
            {
                "original_title": "Example Film",
                "description": "Synthetic description.",
                "comments": "Extra notes.",
            },
        ),
        (
            "GetEmbeddedTrailerFromYouTube.ifs",
            Movie(original_title="Example"),
            {"responses": RECORDINGS / "GetEmbeddedTrailerFromYouTube.ifs.json"},
            {"url": "https://www.youtube.com/embed/fixture1234"},
        ),
        (
            "Animenewsnetwork.ifs",
            Movie(original_title="Example"),
            {
                "inputs": ("Example",),
                "pick_indices": (0,),
                "responses": RECORDINGS / "Animenewsnetwork.ifs.json",
            },
            {
                "original_title": "Example Series",
                "translated_title": "Série exemple",
                "year": 2004,
                "country": "Japon",
                "length": 288,
                "rating": 8.2,
            },
        ),
    ],
)
def test_original_script_catalog_workflows(
    tmp_path, installer_scripts, name, movie, args, expected
):
    script = original_script(installer_scripts, name)
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(movie)
    preview_and_reopen(service, script, expected, **args)


def test_original_color_description_writes_a_custom_field(tmp_path, installer_scripts):
    script = original_script(installer_scripts, "ColorTagDesc.ifs")
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="Example", color_tag=5))
    service.add_custom_field_definition(
        namespace="native", tag="ColorTagDesc", label="Color Name", field_type="ftString"
    )
    _, saved = preview_and_reopen(
        service, script, {"color_tag": 5}, parameters={"Color5": "Forest green"}
    )
    assert editable_custom_fields(saved.get(1), saved.metadata)[0].value == "Forest green"


def test_original_change_base_url_confirms_before_applying(tmp_path, installer_scripts):
    script = original_script(installer_scripts, "ChangeBaseURL.ifs")
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="Example", url="http://old.example/movie"))
    alias = r"c:\amc_ChangeBaseURL_batchlog.txt"
    args = {"inputs": ("http://old.example", "http://new.example"), "file_outputs": (alias,)}
    before = service.path.read_bytes()
    declined = preview_catalog_script(script, service.catalog.get(1), decisions=(False,), **args)
    assert not declined.changes and b"cancelled" in dict(declined.exports)[alias]
    assert service.path.read_bytes() == before
    accepted, _ = preview_and_reopen(
        service, script, {"url": "http://new.example/movie"}, decisions=(True,), **args
    )
    assert b"item 1: OK" in dict(accepted.exports)[alias]


@pytest.mark.parametrize(
    ("name", "extension"), [("ExportToTxt.ifs", ".txt"), ("ExportPictures.ifs", ".png")]
)
def test_original_export_stages_exact_file_without_catalog_changes(
    tmp_path, installer_scripts, name, extension
):
    script = original_script(installer_scripts, name)
    image = io.BytesIO()
    Image.new("RGB", (4, 3), "red").save(image, "PNG")
    movie = Movie(
        number=1,
        original_title="Example",
        year=2001,
        extras={"native_picture_base64": base64.b64encode(image.getvalue()).decode()},
    )
    alias = f"C:/Virtual/[0001] Example 2001{extension}"
    result = preview_catalog_script(script, movie, inputs=("C:/Virtual",), file_outputs=(alias,))
    assert not result.changes
    payload = dict(result.exports)[alias]
    if extension == ".png":
        assert payload == image.getvalue()
    else:
        assert b"Example" in payload and b"2001" in payload
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("affichescinema.ifs", {"original_title": "Example"}),
        (
            "CinePlayers.ifs",
            {
                "original_title": "Example Film",
                "translated_title": "Example Brazilian",
                "country": "Brasil",
                "year": 2001,
                "length": 96,
            },
        ),
        (
            "Moviecovers (FR).ifs",
            {
                "original_title": "Example Film",
                "translated_title": "Film Exemple",
                "description": "Résumé fictif.",
                "director": "Rémy Daniel",
                "year": 2005,
                "length": 92,
            },
        ),
        ("bing pictures.ifs", {"original_title": "Example"}),
        (
            "Cineteka (PT).ifs",
            {
                "original_title": "Example Film",
                "translated_title": "Filme Exemplo",
                "description": "Exemplo fictício.",
                "country": "Portugal",
                "year": 2004,
                "length": 92,
            },
        ),
        ("Filmposter-archiv (DE).ifs", {"original_title": "Example"}),
        ("Sosatko.cz DVD Obaly.ifs", {"original_title": "Example"}),
        (
            "csfd.cz_sk.ifs",
            {
                "original_title": "Example Film",
                "country": "Slovensko",
                "year": 2004,
                "length": 92,
                "description": "Fiktivný opis.",
            },
        ),
        ("GooglePics.ifs", {"original_title": "Example"}),
        ("MovieGoods.ifs", {"original_title": "Example"}),
        ("Image.be.ifs", {"original_title": "Example Film", "year": 2004}),
        (
            "MaxCaratulas.ifs",
            {
                "original_title": "Example",
                "producer": "http://www.maxcaratulas.net/caratulas/originalimages/fixture.png",
            },
        ),
        ("IMP Awards.ifs", {"original_title": "Example"}),
        (
            "AFdigitale (IT).ifs",
            {"original_title": "Example Film", "director": "Sample Director", "year": 2004},
        ),
        (
            "DVDWorld (BR).ifs",
            {"original_title": "Example Film", "translated_title": "Filme Exemplo", "length": 92},
        ),
        (
            "Em Cena (PT).ifs",
            {
                "original_title": "Example Film",
                "director": "Sample Director",
                "year": 2004,
                "length": 92,
            },
        ),
        (
            "Carteles-Metropoli Global Caratula.ifs",
            {
                "original_title": "Example",
                "url": "http://carteles.metropoliglobal.com/paginas/pgrande.php?id=5",
            },
        ),
        (
            "dvdexpress.cz.ifs",
            {
                "original_title": "Example Film",
                "translated_title": "Film Example",
                "director": "Sample Director",
            },
        ),
        (
            "filmow.ifs",
            {
                "original_title": "Example Film",
                "year": 2004,
                "length": 92,
                "description": "Sinopse fictícia.",
            },
        ),
        (
            "Cinedvd (Br).ifs",
            {"original_title": "Example Film", "translated_title": "Film Example"},
        ),
        (
            "cinefacts.de.ifs",
            {"original_title": "Example Film", "translated_title": "Film Esempio", "year": 2004},
        ),
        (
            "DVDPost (FR).ifs",
            {
                "translated_title": "Film Exemple",
                "director": "Sample Director",
                "year": 2004,
                "length": 92,
            },
        ),
        (
            "TrovaCinema Repubblica.ifs",
            {"original_title": "Example Film", "country": "Italia", "year": 2004, "length": 92},
        ),
        (
            "InterFilmes (Br).ifs",
            {
                "original_title": "Example Film",
                "translated_title": "Filme Exemplo",
                "year": 2004,
                "rating": 8.4,
            },
        ),
        ("CDUniverse.ifs", {"original_title": "Example"}),
        (
            "Cinéstore.ifs",
            {
                "original_title": "Example Film",
                "director": "Sample Director",
                "description": "Résumé fictif.",
            },
        ),
        (
            "dvd.it.ifs",
            {
                "original_title": "Film Esempio",
                "translated_title": "Film Esempio",
                "category": "Dramma",
            },
        ),
        (
            "Cinema - PTGate.ifs",
            {
                "original_title": "Example Film",
                "director": "Sample Director",
                "country": "Portugal",
                "year": 2004,
            },
        ),
        (
            "Cinemacomrapadura.ifs",
            {
                "original_title": "Example Film",
                "translated_title": "Filme Exemplo",
                "description": "Sinopse ficticia.",
                "year": 2004,
            },
        ),
        (
            "Port.hu.ifs",
            {
                "original_title": "Example Film",
                "translated_title": "Film Pelda",
                "year": 2004,
                "length": 92,
            },
        ),
        (
            "Cinemagia.ro.ifs",
            {"original_title": "Example Film", "translated_title": "Film Exemplu", "year": 2004},
        ),
        (
            "Mediadis.ifs",
            {"original_title": "Example Film", "director": "Sample Director", "year": 2004},
        ),
        (
            "Vervideo (Br).ifs",
            {
                "original_title": "Example Film",
                "translated_title": "Filme Exemplo",
                "country": "Brasil",
                "length": 92,
            },
        ),
        (
            "discshop.fi.ifs",
            {
                "original_title": "Example Film",
                "translated_title": "Esimerkkielokuva",
                "year": 2004,
            },
        ),
        (
            "discshop.se.ifs",
            {"original_title": "Example Film", "translated_title": "Exempelfilm", "length": 92},
        ),
        (
            "lovefilm.se.ifs",
            {"original_title": "Example Film", "director": "Sample Director", "length": 92},
        ),
        (
            "dvdinfo (BE).ifs",
            {"original_title": "Example Film", "subtitles": "Nederlands", "rating": 8.0},
        ),
        (
            "BaseCine.ifs",
            {
                "original_title": "Example Film",
                "translated_title": "Película ejemplo",
                "year": 2004,
            },
        ),
        (
            "xpress.hu.ifs",
            {
                "source": "XPress.hu",
                "media_type": "DVD",
                "url": "http://www.xpress.hu/dvd/film.asp?FILMAZ=12",
            },
        ),
        (
            "fdb_cz.ifs",
            {"translated_title": "Ukazkovy film", "year": 2004, "rating": 8.5},
        ),
        (
            "365dni.cz.ifs",
            {"translated_title": "Priklad", "country": "Czechia", "year": 2007, "length": 91},
        ),
        (
            "AnimeNfo.ifs",
            {"original_title": "Second result", "year": 2006, "languages": "Japanese"},
        ),
        (
            "KinoKolo (UA).ifs",
            {"year": 2004, "url": "http://www.kinokolo.ua/cyclopedia/film.php/12"},
        ),
        ("world-art (RU).ifs", {"translated_title": "Primer", "year": 2004}),
        ("DVDSpecial (RU).ifs", {"original_title": "Example Film", "year": 2004}),
        ("dvdnet.ru.ifs", {"original_title": "Example"}),
        ("35mm.it.ifs", {"original_title": "Example", "year": 2004, "length": 90}),
        (
            "Amazon (FR).ifs",
            {
                "translated_title": "Example Edition",
                "actors": "Sample Actor",
                "director": "Sample Director",
                "producer": "Sample Studio",
                "year": 2005,
            },
        ),
        (
            "csfd.cz.ifs",
            {
                "original_title": "Example Film",
                "translated_title": "Ukazka",
                "year": 2004,
                "length": 97,
                "rating": 8.2,
            },
        ),
    ],
)
def test_original_recorded_provider_saves_metadata_and_artwork(
    tmp_path, installer_scripts, name, expected
):
    script = original_script(installer_scripts, name)
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="Example"))
    recording = RECORDINGS / f"{name}.json"
    choices = {"MovieGoods.ifs": (1,), "IMP Awards.ifs": (0, 0, 0), "AnimeNfo.ifs": (1,)}
    _, saved = preview_and_reopen(
        service,
        script,
        expected,
        inputs=("Example", "Example") if name == "BaseCine.ifs" else ("Example",),
        pick_indices=choices.get(name, (0,)),
        responses=recording,
    )
    fixture = json.loads(recording.read_text(encoding="utf-8"))
    expected_picture = next(
        response["picture_base64"] for response in fixture if "picture_base64" in response
    )
    assert saved.get(1).extras["native_picture_base64"] == expected_picture


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("FilmZona.hu.ifs", {"original_title": "Example Film", "year": 2004}),
        ("netpiac.hu.ifs", {"original_title": "Example Film", "year": 2004, "length": 92}),
        ("Kino.dir.bg (BG).ifs", {"translated_title": "Primeren film", "year": 2004}),
        ("Kino.gbg.bg (BG).ifs", {"translated_title": "Primeren film", "year": 2004}),
        ("NasheKino (RU).ifs", {"original_title": "Example Film", "director": "Sample Director"}),
        ("Targumon.ifs", {"original_title": "Example", "translated_title": "Seret Dugma"}),
        (
            "Video Guide (RU) (pic).ifs",
            {"original_title": "Example film", "year": 2004, "director": "Sample Director"},
        ),
        (
            "Stereo.pl.ifs",
            {"original_title": "Example Film", "translated_title": "Film Przyklad", "year": 2004},
        ),
        (
            "OceanDVD (PL) small pic.ifs",
            {"original_title": "Example Film", "translated_title": "Film Przyklad", "year": 2004},
        ),
        (
            "Startrek.ifs",
            {"original_title": "Example Episode", "category": "Star Trek", "year": 2004},
        ),
        (
            "tvtome.ifs",
            {"original_title": "Example Episode", "translated_title": "S01E02", "year": 2004},
        ),
        (
            "Animator (RU).ifs",
            {"original_title": "Example Film", "source": "Sample Studio", "year": 2004},
        ),
        (
            "Oper (RU).ifs",
            {"original_title": "Example Film", "translated_title": "Primer"},
        ),
    ],
)
def test_original_recorded_provider_saves_direct_metadata(
    tmp_path, installer_scripts, name, expected
):
    # Animator writes a Russian label, which the Western text of an .amc file cannot hold.
    suffix = "json" if name == "Animator (RU).ifs" else "amc"
    service = CatalogService(tmp_path / f"catalog.{suffix}")
    service.add(Movie(original_title="Example"))
    choices = {"Startrek.ifs": (0, 0), "Animator (RU).ifs": (0,), "Oper (RU).ifs": (0,)}
    preview_and_reopen(
        service,
        original_script(installer_scripts, name),
        expected,
        inputs=("Example",),
        pick_indices=choices.get(name, ()),
        responses=RECORDINGS / f"{name}.json",
    )


def test_original_bdfci_uses_the_selected_xml_result(tmp_path, installer_scripts):
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="Example"))
    preview_and_reopen(
        service,
        original_script(installer_scripts, "BDFCI (FR).ifs"),
        {
            "original_title": "Second Example",
            "year": 2008,
            "country": "France, Belgique",
            "director": "Claude",
        },
        inputs=("Example",),
        pick_indices=(1,),
        responses=RECORDINGS / "BDFCI (FR).ifs.json",
    )


def test_adapted_filmweb_cast_description_and_gallery(tmp_path):
    """Use the host StringUtils1 helpers for this path in temporary copies only."""
    from amc.supplementary import supplementary_rows

    fixtures = ROOT / "tests/fixtures/scripts"
    script = tmp_path / "Filmweb (PL).ifs"
    for unit in fixtures.glob("*.pas"):
        (tmp_path / unit.name).write_bytes(unit.read_bytes())
    with ZipFile(PACK) as archive:
        (tmp_path / "BatchCommon7552.pas").write_bytes(
            archive.read("BatchCommon7552.pas").replace(b"StringUtils7552", b"StringUtils1")
        )
    script.write_bytes(
        (fixtures / script.name)
        .read_bytes()
        .replace(
            b"StringUtils7552, BatchCommon7552, ScorEpioNCommonScript",
            b"StringUtils1, BatchCommon7552",
        )
    )
    main, description, poster = json.loads(
        (RECORDINGS / "Filmweb (PL).ifs.json").read_text(encoding="utf-8")
    )
    address = main["url"]
    main["response"] += '<a href="/cast/actors">Cast</a><a href="/photos"><h2>Photos</h2></a>'
    cast = {
        "method": "GET",
        "url": address + "/cast/actors",
        "response": (
            '<div class="filmFullCastSection__list">'
            '<div class="filmFullCastSection__item castRoleListElement">'
            '<div class="castRoleListElement__info"><span data-person-source>Jane Doe</span>'
            "</div></div></div></section>"
        ),
    }
    description["response"] = '<p class="descriptionSection__text--full">A test description.</p>'
    photo = dict(poster, url="https://example.test/still.jpg")
    gallery = {
        "method": "GET",
        "url": address + "/photos",
        "response": '<section class="gallerySection GallerySection"><img data-photo="'
        + photo["url"]
        + '"></section>',
    }
    recording = tmp_path / "responses.json"
    recording.write_text(
        json.dumps([main, cast, description, gallery, photo, poster]), encoding="utf-8"
    )
    service = CatalogService(tmp_path / "catalog.json")
    service.add(Movie(original_title="Example", url=address))
    _, saved = preview_and_reopen(
        service,
        script,
        {"actors": "Jane Doe", "description": "A test description."},
        options={
            "Aktualizacja": 1,
            "CzasTrwaniaFilmu": 1,
            "Komentarze": 0,
            "OpisFilmu": 1,
            "Zdjecia": 1,
        },
        parameters={"IleZdjec": "1"},
        batch_static={"info3.2": "3.2.0"},
        responses=recording,
    )
    (still,) = supplementary_rows(saved.get(1))
    assert still.url == photo["url"] and still.title == "Zdjęcie"
    assert (
        saved.get(1).extras["native_supplementary_records"][0]["picture_base64"]
        == photo["picture_base64"]
    )


def test_original_filmweb_updates_existing_url_with_no_description_available(
    tmp_path, installer_scripts
):
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="Example", url="https://www.filmweb.pl/film/Example-2004-12"))
    recording = RECORDINGS / "Filmweb (PL).ifs.json"
    _, saved = preview_and_reopen(
        service,
        original_script(installer_scripts, "Filmweb (PL).ifs"),
        {"original_title": "Example Film", "year": 2004, "rating": 7.5, "length": 92},
        options={"Aktualizacja": 1, "CzasTrwaniaFilmu": 1, "Komentarze": 0},
        batch_static={"info3.2": "3.2.0"},
        responses=recording,
    )
    fixture = json.loads(recording.read_text(encoding="utf-8"))
    assert saved.get(1).extras["native_picture_base64"] == fixture[2]["picture_base64"]


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("dvdempire.ifs", {"original_title": "Example Film", "year": 2004, "length": 92}),
        (
            "Cineguide_nl.ifs",
            {"original_title": "Example Film", "country": "Belgium", "year": 2004},
        ),
    ],
)
def test_original_provider_requires_its_installer_unit(tmp_path, installer_scripts, name, expected):
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="Example"))
    script = original_script(installer_scripts, name)
    recording = RECORDINGS / f"{name}.json"
    if not (installer_scripts / "StringUtils1.pas").is_file():
        with pytest.raises(ValueError, match=r"stringutils1_version"):
            preview_catalog_script(script, service.catalog.get(1), responses=recording)
        return
    _, saved = preview_and_reopen(
        service,
        script,
        expected,
        inputs=("Example",),
        pick_indices=(0,),
        responses=recording,
    )
    fixture = json.loads(recording.read_text(encoding="utf-8"))
    expected_picture = next(
        entry["picture_base64"] for entry in fixture if "picture_base64" in entry
    )
    assert saved.get(1).extras["native_picture_base64"] == expected_picture


def test_original_cinegr_imports_alternate_title_and_picture(tmp_path, installer_scripts):
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="Example", translated_title="Example"))
    recording = RECORDINGS / "CineGR.ifs.json"
    _, saved = preview_and_reopen(
        service,
        original_script(installer_scripts, "CineGR.ifs"),
        {"original_title": "Example", "translated_title": "Example [Sample adaptation]"},
        options={"GetCinegrPicture": 1},
        responses=recording,
    )
    fixture = json.loads(recording.read_text(encoding="utf-8"))
    assert saved.get(1).extras["native_picture_base64"] == fixture[1]["picture_base64"]


def test_original_fdb_poland_updates_existing_url(tmp_path, installer_scripts):
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="Example", url="http://fdb.pl/film/12-example"))
    preview_and_reopen(
        service,
        original_script(installer_scripts, "fdb.pl.ifs"),
        {"original_title": "Example Film", "year": 2004, "director": "Sample Director"},
        responses=RECORDINGS / "fdb.pl.ifs.json",
    )


def test_original_ofdb_imports_recorded_details_after_simulated_consent(
    tmp_path, installer_scripts
):
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="Example"))
    recording = RECORDINGS / "OFDb (DE).ifs.json"
    _, saved = preview_and_reopen(
        service,
        original_script(installer_scripts, "OFDb (DE).ifs"),
        {"original_title": "Example Film", "translated_title": "Filmbeispiel", "year": 2004},
        decisions=(True,),
        inputs=("Example",),
        responses=recording,
    )
    fixture = json.loads(recording.read_text(encoding="utf-8"))
    assert saved.get(1).extras["native_picture_base64"] == fixture[1]["picture_base64"]


@pytest.mark.parametrize(
    "name",
    [
        "Adult Video Universe.ifs",
        "Animeka (FR).ifs",
        "Cdiscount EAN (FR).ifs",
        "Cinemasie (FR).ifs",
        "DVDFR.ifs",
        "Filmstarts.de.ifs",
        "OFDb (DE).ifs",
        "OFDb - IMDb (DE).ifs",
        "UPDATE_SCRIPTS.ifs",
        "Yusuketeam (FR).ifs",
    ],
)
def test_original_script_declines_license_or_confirmation_without_changes(installer_scripts, name):
    script = original_script(installer_scripts, name)
    prompts = []

    def decline(title, message):
        prompts.append((title, message))
        return False

    original = Movie(number=1, original_title="Example")
    proposal = preview_catalog_script(script, original, inputs=("Example",), confirm=decline)
    assert prompts and any(message for _, message in prompts)
    assert proposal.movie == original and not proposal.changes and not proposal.exports


@pytest.mark.parametrize(
    ("name", "method"),
    [
        ("Adult Video Universe.ifs", "GET"),
        ("Filmstarts.de.ifs", "GET"),
        ("OFDb (DE).ifs", "GET"),
        ("OFDb - IMDb (DE).ifs", "POST"),
        ("UPDATE_SCRIPTS.ifs", "GET"),
    ],
)
def test_bundled_script_simulated_license_acceptance_reaches_offline_request(
    installer_scripts, name, method
):
    """Stop at the first missing replay. No provider or updater is contacted."""
    script = original_script(installer_scripts, name)
    prompts = []

    def accept(title, message):
        prompts.append(title)
        return True

    movie = Movie(number=1, original_title="Example")
    with pytest.raises(ValueError, match=f"no recorded script response for {method} request"):
        preview_catalog_script(
            script, movie, inputs=("Example",), confirm=accept, notify=lambda *_: None
        )
    assert len(prompts) == 1 and prompts[0].startswith("Accept license for ")
    assert movie == Movie(number=1, original_title="Example")


def test_original_xbmc_nfo_stages_plain_text_fields(installer_scripts):
    script = original_script(installer_scripts, "XBMC-nfo.ifs")
    movie = Movie(
        number=1, original_title="Example", year=2020, actors="Sample Actor", category="Drama"
    )
    alias = "C:/Virtual/Example.nfo"
    proposal = preview_catalog_script(script, movie, inputs=("C:/Virtual",), file_outputs=(alias,))
    assert not proposal.changes
    exported = ET.fromstring(dict(proposal.exports)[alias].decode("utf-8-sig"))
    assert exported.tag == "movie"
    assert exported.findtext("title") == "Example"
    assert exported.findtext("year") == "2020"
    assert exported.findtext("actor/name") == "Sample Actor"
    assert exported.findtext("genre") == "Drama"


def test_original_myanimelist_with_explicit_valid_reviews_option(tmp_path, installer_scripts):
    script = original_script(installer_scripts, "MyAnimeList.ifs")
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="Example"))
    _, saved = preview_and_reopen(
        service,
        script,
        {
            "original_title": "Example Anime",
            "translated_title": "Example Series",
            "producer": "Example Studio",
            "year": 2004,
            "description": "Fictional synopsis.",
        },
        inputs=("Example",),
        options={"Reviews": 0},
        responses=RECORDINGS / "MyAnimeList.ifs.json",
    )
    assert saved.get(1).picture


def test_original_mymovies_existing_url_preserves_import_date(tmp_path, installer_scripts):
    script = original_script(installer_scripts, "MyMovies (IT).ifs")
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="Example", url="https://www.mymovies.it/film/2004/example/"))
    before = date.today()
    _, saved = preview_and_reopen(
        service,
        script,
        {"original_title": "Example Film", "translated_title": "Film Esempio"},
        options={"Ricerca da URL": 1},
        responses=RECORDINGS / "MyMovies (IT).ifs.json",
    )
    assert before <= date.fromisoformat(saved.get(1).date) <= date.today()


@pytest.mark.parametrize(
    ("name", "response", "message", "outcome", "request_count"),
    [
        ("35mm.it.ifs", "Nessun film trovato.", "title not found", "error", 1),
        ("AFdigitale (IT).ifs", "Nessun elemento trovato", "title not found", "error", 1),
        ("affichescinema.ifs", "", "aucun film", "error", 1),
        (
            "Alapage (Large Pic).ifs",
            "pas trouv&eacute; de r&eacute;ponses",
            "aucun film",
            "error",
            1,
        ),
        ("Allocine (FR).ifs", "", "aucun résultat", "error", 1),
        ("Amazon (large pic).ifs", "", "not found", "error", 1),
        (
            "Americanas (Br).ifs",
            "Não encontrou nenhum resultado.",
            "não foi encontrado",
            "error",
            1,
        ),
        ("berserkme (FR).ifs", "Aucun film trouvé", "aucun film", "error", 1),
        ("CartelMania (ES).ifs", "", "sin resutados", "error", 1),
        ("CinEmotions (FR).ifs", "", "aucun titre", "notice", 1),
        ("Cinefania (ES).ifs", "", "no se ha encontrado", "error", 1),
        ("CinemaMontreal (FR).ifs", "", "aucun titre", "notice", 2),
        ("Cinematografo (IT).ifs", ">0</b> risultati per ricerca", "nessun film", "error", 1),
        (
            "Cineol (+Culturalia) (ES).ifs",
            "No se ha encontrado ningún artículo por título",
            "no se ha encontrado",
            "error",
            1,
        ),
        (
            "Cineteka (PT).ifs",
            "Não foram encontrados registos para a pesquisa efectuada",
            "não foi encontrado",
            "error",
            1,
        ),
        (
            "Clubedevideo (PT).ifs",
            "Não foram encontrados resultados para o seu critério de pesquisa.",
            "não foi encontrado",
            "error",
            1,
        ),
        (
            "Culturalia.ifs",
            "No se ha encontrado ningún artículo por título",
            "no se ha encontrado",
            "error",
            1,
        ),
        (
            "DiscountManga (FR).ifs",
            "Votre recherche n'a donné aucun résultat.",
            "aucun titre",
            "notice",
            1,
        ),
        ("dvd-bonus.ifs", "", "aucun film", "notice", 1),
        ("e-Pipoca (Br).ifs", "Nenhuma ocorrência com a palavra <b>", "não encontrado", "error", 1),
        ("elleu (IT).ifs", "Nessun film trovato", "non trovato", "error", 1),
        (
            "Erreurs de films (FR).ifs",
            "<tr><td colspan=3 align=center>Aucun résultat à votre recherche</td></tr>",
            "",
            "no-op",
            1,
        ),
        (
            "EstoEsCine (ES).ifs",
            "No se ha encontrado ningún resultado",
            "no se ha encontrado",
            "error",
            1,
        ),
        ("FilmUP (IT).ifs", "Nessun documento contiene", "nessun film", "error", 1),
        ("ibs.ifs", "Nessun titolo trovato", "title not found", "error", 1),
        ("Image.be.ifs", "Aucun résultat trouvé", "no movie found", "error", 1),
        (
            "Moviecovers (FR).ifs",
            "il n'y a pas de film correspondant &agrave; ce(s) crit&egrave;re(s) dans <B>MOVIECOVERS</B>",
            "aucun film",
            "error",
            1,
        ),
        (
            "MXP (ES).ifs",
            "La búsqueda que has realizado no ha obtenido ningún resultado.",
            "no se ha obtenido",
            "error",
            1,
        ),
        ("OFLC.ifs", "No matches.<br>", "no movie found", "error", 1),
        ("Serakon (ES).ifs", "", "no se ha encontrado", "error", 1),
        (
            "TerminalVideo.ifs",
            "Non è stato trovato <strong>nessun titolo",
            "nessun film",
            "error",
            1,
        ),
        ("VenAlCine (ES).ifs", "", "no se han encontrado", "error", 1),
        (
            "7arte.ifs",
            "<html><title>Example</title><p>No results</p></html>",
            "não foi encontrado",
            "error",
            3,
        ),
        (
            "All Movie Guide (pic).ifs",
            "<html><title>Example</title><p>No results</p></html>",
            "no movie",
            "error",
            1,
        ),
        (
            "CartelesMix (ES).ifs",
            "<html><title>Example</title><p>No results</p></html>",
            "no encontrado",
            "error",
            2,
        ),
        (
            "CartelesPeliculas (ES).ifs",
            "<html><title>Example</title><p>No results</p></html>",
            "no encontrado",
            "error",
            1,
        ),
        (
            "Cinema - PTGate.ifs",
            "<html><title>Example</title><p>No results</p></html>",
            "não foi encontrado",
            "error",
            1,
        ),
        (
            "Cinemacomrapadura.ifs",
            "<html><title>Example</title><p>No results</p></html>",
            "nothing found",
            "error",
            1,
        ),
        (
            "dvdinfo (BE).ifs",
            "<html><title>Example</title><p>No results</p></html>",
            "nothing found",
            "error",
            1,
        ),
        (
            "Em Cena (PT).ifs",
            "<html><title>Example</title><p>No results</p></html>",
            "não foi encontrado",
            "error",
            1,
        ),
        (
            "film.sarnet.pl.ifs",
            "<html><title>Example</title><p>No results</p></html>",
            "nie znaleziono",
            "error",
            1,
        ),
        (
            "FilmWP (PL).ifs",
            "<html><title>Example</title><p>No results</p></html>",
            "nie znaleziono",
            "error",
            1,
        ),
        (
            "GooglePics.ifs",
            "<html><title>Example</title><p>No results</p></html>",
            "not found",
            "error",
            1,
        ),
        (
            "InfoFilmes (BR).ifs",
            "<html><title>Example</title><p>No results</p></html>",
            "não encontrado",
            "error",
            1,
        ),
        (
            "labutaca.net (ES).ifs",
            "<html><title>Example</title><p>No results</p></html>",
            "no encontrado",
            "error",
            1,
        ),
        (
            "Megafilm (PL).ifs",
            "<html><title>Example</title><p>No results</p></html>",
            "nie znaleziono",
            "error",
            1,
        ),
        (
            "otakuland.cz.ifs",
            "<html><title>Example</title><p>No results</p></html>",
            "no movie",
            "error",
            1,
        ),
        (
            "videoteka.com.pl.ifs",
            "<html><title>Example</title><p>No results</p></html>",
            "nie znaleziono",
            "error",
            3,
        ),
        ("CDiscount (FR).ifs", "<html><title>Aucun résultat</title></html>", "", "empty", 1),
        (
            "Beyazperde.ifs",
            "<title>Example - Beyazperde'de Ara</title>\n"
            '<div class="vpadding10t">\n<h1>Example</h1>\n<div>0 sonu</div>',
            "film bulunamad",
            "error",
            1,
        ),
        ("Animator (RU).ifs", "<html><title>Empty search</title></html>", "", "empty", 1),
        ("Oper (RU).ifs", "<html><title>Empty search</title></html>", "", "empty", 2),
    ],
)
def test_original_script_handles_synthetic_no_match_response(
    tmp_path, installer_scripts, monkeypatch, name, response, message, outcome, request_count
):
    script = original_script(installer_scripts, name)
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="Example"))
    before = service.path.read_bytes()
    movie = service.catalog.get(1)
    requests = []
    notices = []

    def respond(_host, method, _url, _body, _content=""):
        requests.append(method)
        assert len(requests) <= request_count
        return response

    monkeypatch.setattr(_Host, "web_response", respond)
    if outcome == "error":
        # Without a message callback, the first error message ends the run.
        with pytest.raises(ValueError) as error:
            preview_catalog_script(script, movie, inputs=("Example",))
        assert message in str(error.value).casefold()
        requests.clear()
    proposal = preview_catalog_script(script, movie, inputs=("Example",), notify=notices.append)
    # FilmUP stores its search address after reporting that it found nothing.
    allowed = {"url"} if name == "FilmUP (IT).ifs" else set()
    assert {change.field for change in proposal.changes} <= allowed and not proposal.exports
    if outcome in {"notice", "error"}:
        assert any(message in notice.casefold() for notice in notices)
    else:
        # AMC itself reports an empty result list.
        assert notices == ([] if name == "CDiscount (FR).ifs" else ["No movie found!"])
    assert len(requests) == request_count
    assert service.path.read_bytes() == before and service.catalog.get(1) == movie


def test_original_cinefil_cancels_the_search_retry_without_changes(
    tmp_path, installer_scripts, monkeypatch
):
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="Example"))
    before_bytes = service.path.read_bytes()
    movie = service.catalog.get(1)
    queries = []
    answers = iter(("Example", None))

    def empty_result(_host, method, _url, body, _content=""):
        queries.append((method, body))
        return "<h1>Aucune réponse trouvée</h1>"

    monkeypatch.setattr(_Host, "web_response", empty_result)
    with pytest.raises(ScriptCancelled):
        preview_catalog_script(
            original_script(installer_scripts, "Cinefil (FR).ifs"),
            movie,
            options={"Mise à jour du Script": 0},
            prompt_input=lambda *_args: next(answers),
            decisions=(False,),
        )
    assert len(queries) == 1 and queries[0][0] == "POST"
    assert service.path.read_bytes() == before_bytes and service.catalog.get(1) == movie


def test_original_reimport_pictures_embeds_link_and_removes_only_staged_temp(
    tmp_path, installer_scripts
):
    script = original_script(installer_scripts, "ReimportPictures.ifs")
    service = CatalogService(tmp_path / "catalog.amc")
    linked = tmp_path / "poster.png"
    Image.new("RGB", (4, 3), "red").save(linked)
    payload = linked.read_bytes()
    service.add(Movie(original_title="Example", picture="poster.png"))
    _, saved = preview_and_reopen(
        service, script, {"picture": "picture.png"}, file_inputs={"poster.png": payload}
    )
    embedded = saved.get(1)
    assert base64.b64decode(embedded.extras["native_picture_base64"]) == payload

    alias = r"C:\Windows\Temp\__movie-picture-amc-tmp__.png"
    preview = preview_catalog_script(script, embedded, file_outputs=(alias,))
    assert not preview.changes and not preview.exports
    assert linked.read_bytes() == payload


@pytest.mark.parametrize(
    ("name", "movie_url", "expected_title", "expected_translated"),
    [
        (
            "KultVideo (IT).ifs",
            "https://www.kultvideo.com/article.aspx?film=5",
            "Example Film",
            "Film Esempio",
        ),
        (
            "MoviePlayer (IT).ifs",
            "https://www.movieplayer.it/film/esempio_5/",
            "Example Film",
            "Film Esempio",
        ),
        (
            "NientePopcorn (IT).ifs",
            "https://www.nientepopcorn.it/film/esempio/",
            "Example Film",
            "Film Esempio",
        ),
        (
            "filmscoop.it.ifs",
            "https://www.filmscoop.it/film_al_cinema/esempio.asp",
            "Example film",
            "Film esempio",
        ),
        (
            "Film.tv.it.ifs",
            "https://www.film.tv.it/film/5/esempio/",
            "Example film",
            "Film Esempio",
        ),
        (
            "Comingsoon.it.ifs",
            "https://www.comingsoon.it/film/esempio/5/scheda/",
            "Example Film",
            "Film Esempio",
        ),
    ],
)
def test_original_italian_provider_loads_existing_url(
    tmp_path, installer_scripts, name, movie_url, expected_title, expected_translated
):
    script = original_script(installer_scripts, name)
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="Example", url=movie_url))
    preview_and_reopen(
        service,
        script,
        {"original_title": expected_title, "translated_title": expected_translated, "year": 2004},
        options={"Ricerca da URL": 1},
        responses=RECORDINGS / f"{name}.json",
    )


def test_original_update_fields_copies_into_an_empty_title_after_confirmation(
    tmp_path, installer_scripts
):
    name = "Update Fields (FR-US).ifs"
    script = original_script(installer_scripts, name)
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="Example Film"))
    original = service.catalog.get(1)

    def choose(_title, _message, labels):
        return next(i for i, label in enumerate(labels) if "Copy Title If Empty Title" in label)

    declined = preview_catalog_script(script, original, choose_tree=choose, decisions=(False,))
    assert declined.movie == original and not declined.changes
    preview_and_reopen(
        service, script, {"translated_title": "Example Film"}, choose_tree=choose, decisions=(True,)
    )


@pytest.mark.parametrize(
    ("name", "movie_url", "options", "fields"),
    [
        (
            "IMDB.ifs",
            "https://www.imdb.com/title/tt1234567/",
            {
                "BatchMode": 2,
                "TranslatedTitle": 0,
                "CommentType": 3,
                "ImageKind": 0,
                "UserRatings": 0,
            },
            {"original_title": "Example Film", "year": 2004, "length": 92},
        ),
        (
            "auto.imdb.com.ifs",
            "http://imdb.com/title/tt1234567",
            {"BatchMode": 3, "DescriptionSelection": 0},
            {"original_title": "Example Film", "year": 2004},
        ),
    ],
)
def test_original_imdb_title_imports_with_existing_url(
    tmp_path, installer_scripts, name, movie_url, options, fields
):
    script = original_script(installer_scripts, name)
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="Example", url=movie_url))
    preview_and_reopen(
        service, script, fields, options=options, responses=RECORDINGS / f"{name}.json"
    )


def test_original_imdb_actor_images_adds_record_and_embedded_image(tmp_path, installer_scripts):
    script = original_script(installer_scripts, "IMDB (Actor images).ifs")
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="Example", url="https://www.imdb.com/title/tt1234567/"))
    recording = RECORDINGS / "IMDB (Actor images).ifs.json"
    _, saved = preview_and_reopen(
        service,
        script,
        {"original_title": "Example"},
        options={"BatchMode": 2, "NumberOfActors": 1, "ImageLayout": 1},
        responses=recording,
    )
    (actor,) = saved.get(1).extras["native_supplementary_records"]
    replies = json.loads(recording.read_text(encoding="utf-8"))
    assert actor["category"] == "Actors"
    assert actor["title"] == "Sample Actor" and actor["description"] == "Example Role"
    assert actor["url"] == "nm1234567" and actor["picture_base64"] == replies[1]["picture_base64"]


def test_original_imdb_alt_replays_title_and_credits_graphql(tmp_path, installer_scripts):
    script = original_script(installer_scripts, "IMDB_ALT.ifs")
    imdb_id = "tt1234567"
    source_lines = script.read_bytes().decode("cp1252").splitlines()
    title = {
        "titleText": {"text": "Film Example", "isOriginalTitle": False},
        "originalTitleText": {"text": "Example Film"},
        "releaseYear": {"year": 2004},
        "runtime": {"seconds": 5520},
        "ratingsSummary": {"aggregateRating": 8.4},
    }
    credits = {"edges": [{"node": {"name": {"nameText": {"text": "Sample Actor"}}}}]}
    entries = []
    for query_name, result in (("Query_ID", title), ("Query_actors", {"credits": credits})):
        line = next(line for line in source_lines if line.lstrip().startswith(query_name + " ="))
        body = line.split("'", 2)[1]
        body = body.replace("replace_imdbid", imdb_id).replace("replace_max_actors", "10")
        entries.append(
            {
                "method": "POST",
                "url": "https://api.graphql.imdb.com",
                "body": body,
                "response": json.dumps({"data": {"title": result}}, separators=(",", ":")),
            }
        )
    recording = tmp_path / "imdb-alt.json"
    recording.write_text(json.dumps(entries), encoding="utf-8")
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="Example", url=f"https://www.imdb.com/title/{imdb_id}/"))
    preview_and_reopen(
        service,
        script,
        {
            "original_title": "Example Film",
            "translated_title": "Film Example",
            "year": 2004,
            "length": 92,
            "rating": 8.4,
            "actors": "Sample Actor",
        },
        options={"BatchMode": 2, "ImageSize": 0},
        responses=recording,
    )


def test_original_dvdfr_imports_recorded_disc_after_simulated_consent(tmp_path, installer_scripts):
    script = original_script(installer_scripts, "DVDFR.ifs")
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="Example", media_type="DVD"))
    _, saved = preview_and_reopen(
        service,
        script,
        {
            "original_title": "Example Film",
            "translated_title": "Film Exemple",
            "director": "Sample Director",
            "year": 2004,
            "length": 92,
            "media_count": 1,
        },
        inputs=("Example",),
        pick_indices=(0,),
        decisions=(True,),
        responses=RECORDINGS / "DVDFR.ifs.json",
    )
    assert saved.get(1).picture and "zone 2" in saved.get(1).comments


def test_original_tmdb_imports_metadata_and_multiple_artworks_offline(tmp_path, installer_scripts):
    script = original_script(installer_scripts, "TMdb.ifs")
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="Example"))
    _, saved = preview_and_reopen(
        service,
        script,
        {
            "original_title": "Example Film",
            "translated_title": "Film Exemple",
            "director": "Sample Director",
            "actors": "Sample Actor (Example Role)",
            "year": 2004,
            "length": 92,
            "rating": 8.4,
        },
        pick_indices=(0,),
        parameters={
            "API Token": "fixture-only",
            "Filtrage des Genres": "0",
            "Number of poster": "2",
            "Number of backdrop": "1",
        },
        responses=RECORDINGS / "TMdb.ifs.json",
    )
    movie = saved.get(1)
    assert movie.picture and movie.extras["native_picture_base64"]
    extras = movie.extras["native_supplementary_records"]
    assert {extra["category"] for extra in extras} == {"Poster", "Backdrop"}
    assert all(extra["picture_base64"] for extra in extras)


def test_original_movieposterdb_embeds_recorded_cover_by_imdb_id(tmp_path, installer_scripts):
    script = original_script(installer_scripts, "MoviePosterDB.ifs")
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="Example", url="https://www.imdb.com/title/tt1234567/"))
    recording = RECORDINGS / "MoviePosterDB.ifs.json"
    _, saved = preview_and_reopen(service, script, {"picture": "picture.png"}, responses=recording)
    fixture = json.loads(recording.read_text(encoding="utf-8"))
    assert saved.get(1).extras["native_picture_base64"] == fixture[-1]["picture_base64"]


def test_original_all_movie_guide_reads_direct_title_and_embeds_cover(tmp_path, installer_scripts):
    script = original_script(installer_scripts, "All Movie Guide (pic).ifs")
    url = "https://www.allmovie.com/movie/example"
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="Example", url=url))
    _, saved = preview_and_reopen(
        service,
        script,
        {
            "original_title": "Example Film",
            "year": 2004,
            "length": 92,
            "rating": 8.4,
            "director": "Sample Director",
        },
        options={"BatchMode": 1},
        responses=RECORDINGS / "All Movie Guide (pic).ifs.json",
    )
    assert saved.get(1).picture
    assert "A fictional film." in saved.get(1).description


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        (
            "Cine5x (ES).ifs",
            {"original_title": "Example Film", "translated_title": "Película Ejemplo"},
        ),
        ("HKcinemagic.ifs", {"original_title": "Example Film", "year": 2004}),
    ],
)
def test_hash_bound_temporary_revision_replays_and_saves(
    tmp_path, installer_scripts, name, expected
):
    from runpy import run_path

    script = original_script(installer_scripts, name)
    recipes = json.loads((ROOT / "tools/script-revisions.json").read_text(encoding="utf-8"))
    revision = tmp_path / name
    revise = run_path(str(ROOT / "tools/audit_scripts.py"))["revise"]
    revise(script, revision, recipes[name])
    assert revision.read_bytes() != script.read_bytes()
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="Example"))
    preview_and_reopen(
        service,
        revision,
        expected,
        units_dir=installer_scripts,
        inputs=("Example",),
        pick_indices=(0,),
        responses=RECORDINGS / f"{name}.json",
    )


def preview_original_batch(service, script, **kwargs):
    session = ScriptSession(repeat_answers=False)
    movies = list(service.catalog)
    previews = [
        preview_catalog_script(
            script,
            movie,
            session=session,
            iteration=index,
            iteration_count=len(movies),
            metadata=service.catalog.metadata,
            catalog_name=service.path.name,
            **kwargs,
        )
        for index, movie in enumerate(movies)
    ]
    return session, previews


def test_original_renumber_asks_once_and_numbers_the_whole_batch(tmp_path, installer_scripts):
    service = CatalogService(tmp_path / "catalog.amc")
    for title in ("One", "Two", "Three"):
        service.add(Movie(original_title=title))
    service.enable_identities()
    identities = [service.catalog.movie_id(number) for number in (1, 2, 3)]
    script = original_script(installer_scripts, "Renumber.ifs")
    session, previews = preview_original_batch(service, script, inputs=("2",))
    numbers = session.new_numbers(previews)
    assert numbers == {1: 2, 2: 3, 3: 4}
    service.apply_script_movies(
        [preview.movie for preview in previews], script_name=script.name, numbers=numbers
    )
    assert [(m.number, m.original_title) for m in load(service.path)] == [
        (2, "One"),
        (3, "Two"),
        (4, "Three"),
    ]
    assert [service.catalog.movie_id(number) for number in (2, 3, 4)] == identities


def test_original_find_duplicates_compares_the_whole_batch(tmp_path, installer_scripts):
    service = CatalogService(tmp_path / "catalog.amc")
    for title in ("Alien", "Heat", "ALIEN"):
        service.add(Movie(original_title=title))
    before = service.path.read_bytes()
    session, previews = preview_original_batch(
        service,
        original_script(installer_scripts, "Find Duplicates.ifs"),
        inputs=("duplicates.txt",),
        file_outputs=("duplicates.txt",),
    )
    assert session.exports == (("duplicates.txt", b"alien | \r\n"),)
    assert not any(preview.changes for preview in previews)
    assert service.path.read_bytes() == before


def test_original_filmaffinity_reads_a_page_without_launching_curl(
    tmp_path, installer_scripts, monkeypatch
):
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="https://www.filmaffinity.com/es/film5.html"))
    page = (
        '<link rel="canonical" href="https://www.filmaffinity.com/es/film5.html">\n'
        '<h1 id="main-title">\n<span itemprop="name">Película Ejemplo</span>\n</h1>\n'
        '<div id="movie-rat-avg" itemprop="ratingValue">\n7,5\n</div>\n'
        "<dt>Título original</dt>\n<dd>Example Film</dd>\n"
        '<dt>Año</dt>\n<dd itemprop="datePublished">2004</dd>\n'
        "<dt>Sinopsis</dt>\n<dd>Una historia. (FILMAFFINITY)</dd>\n"
    )
    requests = []

    def respond(_host, method, url, _body, _content=""):
        requests.append((method, url))
        return page

    monkeypatch.setattr(_Host, "web_response", respond)
    preview_and_reopen(
        service,
        original_script(installer_scripts, "FilmAffinity (ES).ifs"),
        {
            "original_title": "Example Film",
            "translated_title": "Película Ejemplo",
            "year": 2004,
            "rating": 7.5,
            "description": "Una historia.",
        },
        options={"DontAsk": 1},
    )
    assert requests == [("GET", "https://www.filmaffinity.com/es/film5.html")]


def test_original_moveextras_copies_only_to_approved_files(tmp_path, installer_scripts):
    service = CatalogService(tmp_path / "films.amc")
    image = io.BytesIO()
    Image.new("RGB", (4, 3), "red").save(image, format="PNG")
    service.add(
        Movie(
            original_title="Example", translated_title="Example", picture="films.amc_pics\\old.png"
        )
    )
    pictures = "C:\\AMC\\Catalogs\\films.amc_pics\\"
    target = pictures + "00001\\00001.png"
    preview = preview_catalog_script(
        original_script(installer_scripts, "Moveextras.ifs"),
        service.catalog.get(1),
        options={"ID": 0, "SeparatePosters": 0},
        catalog_name="films.amc",
        file_inputs={pictures + "old.png": image.getvalue()},
        file_outputs=(target,),
    )
    assert preview.exports == ((target, image.getvalue()),)
    assert [change.field for change in preview.changes] == [
        "picture",
        "extras.native_picture_base64",
    ]
