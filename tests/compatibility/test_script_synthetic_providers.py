"""Run original installer scripts against small invented pages.

Every page here was written by hand to fit the parsing of the script. None comes from
the website, so these tests say nothing about the live site of today.
"""

import csv
import hashlib
import json
import os
import re
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import pytest

from amc.application import CatalogService
from amc.model import Movie
from amc.script_runtime import preview_catalog_script
from amc.storage import load

ROOT = Path(__file__).resolve().parents[2]
RECORDINGS = ROOT / "tests/fixtures/script-replays"
PACK = ROOT / "tools/packaging/extras/amc-4.2.3.3-scripts.zip"
# Script, run arguments, and the fields that the script fills in.
CASES = [
    (
        "AnimeFrozen.ifs",
        {},
        {
            "url": "http://www.frozen-layer.com/animes/7-ejemplo",
            "original_title": "Ejemplo animado",
            "translated_title": "Example",
            "description": "Una sinopsis inventada & corta.",
            "year": 2004,
            "director": "Serie",
            "media_count": 12,
            "producer": "Estudio Muestra",
            "source": "Aventura, Comedia",
            "comments": "Ana: Muy buena.",
        },
    ),
    (
        "blockbuster.com.mx.ifs",
        {},
        {
            "url": "http://www.blockbuster.com.mx/BBFILMDesc.asp?Page=8001&nParam1=7",
            "translated_title": "Película de prueba",
            "original_title": "Example Film",
            "producer": "Estudio Muestra",
            "year": 2004,
            "length": 95,
            "director": "Ana Muestra",
            "actors": "Luis Muestra",
            "country": "México",
            "category": "Drama",
            "description": "Una historia inventada.",
        },
    ),
    ("Caratulin.ifs", {}, {"url": "http://www.caratulin.com/cine/details.php?image_id=7"}),
    (
        "cineman.ru.ifs",
        {},
        {
            "url": "http://www.cineman.ru/cgi/film.pl?id=7",
            "year": 2004,
            "translated_title": "Пробный фильм",
            "original_title": "Example Film",
            "director": "Анна Пример",
            "actors": "Борис Образец, Вера Образец",
            "country": "Россия",
            "category": "драма",
            "description": "Придуманное описание.",
            "length": 90,
        },
    ),
    (
        "datacd.ru.ifs",
        {},
        {
            "url": "http://www.datacd.ru/about.php?id=7",
            "translated_title": "Пробный фильм",
            "original_title": "Example Film",
            "year": 2004,
            "director": "Анна Пример",
            "producer": "Глеб Проба",
            "category": "драма",
            "length": 90,
            "country": "Россия",
            "actors": " Борис Образец ",
            "description": " Придуманное описание. ",
        },
    ),
    (
        "DVD-film-shop.ru.ifs",
        {},
        {
            "url": "http://dvd-film-shop.ru/dvd/7/page.html",
            "translated_title": "Пробный фильм",
            "original_title": "Example Film",
            "description": "Придуманное описание.",
            "category": "драма",
            "languages": "русский, английский",
            "subtitles": "русские",
            "producer": "Пример Фильм",
            "year": 2004,
            "length": 90,
            "country": "Россия",
            "director": "Анна Пример",
            "actors": "Борис Образец, Вера Образец",
            "comments": "Сценарий: Глеб Проба",
        },
    ),
    (
        "elleu (IT).ifs",
        {},
        {
            "translated_title": "Film di prova",
            "original_title": "Film di prova",
            "actors": "Carla Esempio",
            "director": "Anna Prova",
            "category": "Commedia",
            "length": 95,
            "year": 2004,
            "description": "Una trama inventata.",
        },
    ),
    (
        "Exler (RU).ifs",
        {"pick_indices": (0, 1)},
        {
            "url": "http://www.exler.ru/films/film7.htm",
            "category": "Комедия",
            "translated_title": "Пробный фильм",
            "original_title": "Example & Film",
            "director": "Анна Пример",
            "actors": "Борис Образец",
            "country": "Россия",
            "year": 2004,
            "length": 90,
            "comments": 'Рецензия Алекса Экслера на фильм:\r\n\r\n Придуманный отзыв. "Да"\r\n',
        },
    ),
    (
        "FilmAffinity (ES).ifs",
        {},
        {
            "url": "https://www.filmaffinity.com/es/film7.html",
            "translated_title": "Película de prueba",
            "rating": 7.5,
            "original_title": "Example Film",
            "year": 2004,
            "length": 95,
            "country": "México",
            "director": "Ana Muestra",
            "writer": "Eva Guión",
            "actors": "Íñigo Muestra, Sara Muestra",
            "composer": "Nuria Compás",
            "producer": "Producciones Muestra",
            "category": "Drama, Comedia",
            "description": "Una historia inventada en una pequeña ciudad.",
        },
    ),
    (
        "Friends-forum.com (RU) (pic).ifs",
        {},
        {
            "url": "http://www.friends-forum.com/modules.php?name=Movie_News&sid=7",
            "translated_title": "Пробный фильм",
            "original_title": "Example Film",
            "year": 2004,
            "category": "драма",
            "director": "Анна Пример",
            "actors": "Борис Образец",
            "description": "Придуманное описание.",
            "producer": "Россия",
            "languages": "русский",
            "comments": "нет",
            "rating": 8.0,
        },
    ),
    (
        "HurtomCom (UA).ifs",
        {"inputs": ("Пробний фільм",)},
        {
            "year": 2004,
            "original_title": "Пробний фільм",
            "media_type": "DVDRip",
            "director": "Ганна Приклад",
            "country": "Україна",
            "category": "драма",
            "length": 95,
            "url": "http://www.hurtom.com/torrents/forum/viewtopic.php?t=7",
            "description": "Вигаданий опис.",
            "actors": "Іван Зразок, Єва Зразок",
            "producer": "Леся Проба (сценарист)",
        },
    ),
    (
        "IMDB.ifs",
        {},
        {
            "url": "https://www.imdb.com/title/tt0000007",
            "original_title": "Example Film",
            "year": 2004,
            "director": "Ann Sample",
            "actors": "Sam Sample ... Hero\r\nSue Sample",
            "composer": "Cora Sample",
            "country": "Canada, France",
            "category": "Drama, Comedy",
            "audio_format": "Stereo",
            "languages": "English, French",
            "description": "An invented tagline.\r\n\r\nAn invented story & a café.",
            "video_format": "1.85:1",
            "length": 95,
            "producer": "Paul Sample",
            "writer": "Will Sample",
            "rating": 7.5,
            "translated_title": "The Sample Film",
            "comments": "Nice (by viewer on 1 Jan 2004)\r\n\r\nAn invented review."
            "\r\nSecond line.\r\n\r\nUser Rating: 7.5 out of 10  (with 12 votes)",
            "certification": "PG",
        },
    ),
    ("IndexDVD (ES).ifs", {}, {}),
    (
        "jadedvideo.ifs",
        {},
        {
            "url": "http://jadedvideo.com/search_result.asp?PRODUCT_ID=ABC123",
            "original_title": "Example Film ",
            "producer": "Sample Studio",
            "actors": "Ann Sample, Bob Sample",
        },
    ),
    (
        "John Silver (RU).ifs",
        {"pick_indices": (0, 1)},
        {
            "url": "http://www.kino.orc.ru/js/review/7.shtml",
            "translated_title": "Пробный фильм",
            "original_title": "",
            "director": "Анна Пример",
            "actors": "Борис Образец, Вера Образец",
            "length": 90,
            "year": 2004,
            "rating": 8.0,
            "comments": "Рецензия Джона Сильвера на фильм: Придуманный отзыв.",
        },
    ),
    (
        "kfilmu.net (CZ).ifs",
        {},
        {
            "translated_title": "Ukázkový film",
            "original_title": "Example Film",
            "director": "Jiří Příklad",
            "producer": "Vzorový Distributor",
            "length": 95,
            "category": "Komedie / Drama",
            "actors": "Žofie Ukázková, Řehoř Vzor",
            "country": "Česko",
            "year": 2004,
            "url": "http://film.kfilmu.net/filmy.php?tema=premiery&akce=podrobnosti&film="
            "filmy.php?tema=premiery&akce=podrobnosti&film=7",
        },
    ),
    (
        "KinoExpert (RU).ifs",
        {},
        {
            "url": "http://www.kinoexpert.ru/index.asp?comm=4&num=7#1",
            "original_title": "Example Film",
            "translated_title": "Пробный фильм",
            "country": "Россия",
            "year": 2004,
            "actors": "Борис Образец, Вера Образец",
            "director": "Анна Пример",
            "comments": "Придуманная заметка.",
            "description": "Придуманное описание.",
            "category": "драма",
            "length": 90,
        },
    ),
    (
        "KultVideo (IT).ifs",
        {"pick_indices": (1,)},
        {
            "translated_title": "Film Di Prova",
            "original_title": "Example Film",
            "description": "Una città inventata.",
            "comments": "Una nota inventata.",
            "country": "Italia",
            "year": 2004,
            "category": "Commedia",
            "length": 95,
            "producer": "Produttore: Studio Prova",
            "director": "Anna Prova",
            "actors": "Carla Esempio, Bruno Esempio",
            "url": "http://www.kultvideo.com/film/7?x=1",
        },
    ),
    (
        "Linkara (ES).ifs",
        {},
        {
            "url": "http://cine.linkara.com/pelicula/7",
            "translated_title": "Año de prueba",
            "original_title": "Example Film",
            "year": 2004,
            "country": "USA",
            "rating": 7.0,
            "director": "Ana Muestra",
            "actors": "Luis Muestra, Eva Muestra",
            "description": "Una historia inventada.",
        },
    ),
    (
        "Mange Distribution (FR).ifs",
        {},
        {
            "url": "http://www.manga-distribution.com/md/index.php?script=produit&ref=7",
            "translated_title": "Film d'essai",
            "category": "Mangas",
            "length": 95,
            "comments": "Une note inventée.",
            "description": "Une histoire inventée.",
        },
    ),
    (
        "SDG (ES).ifs",
        {},
        {
            "url": "http://www.sdg-es.org/foro/sdge.php?do=verelink&id=7",
            "translated_title": "Detalles del Elink Película de ejemplo",
            "description": "Una historia inventada",
            "director": "Ana Muestra",
            "actors": "Luis Muestra, Eva Muestra",
            "category": "Comedia",
            "length": 95,
            "country": "España",
            "year": 2004,
        },
    ),
    (
        "StopKlatka (PL).ifs",
        {},
        {
            "original_title": "Example Film",
            "translated_title": "Próbny film",
            "year": 2004,
            "country": "Polska/Czechy",
            "director": "Żaneta Wzór",
            "category": "komedia",
            "url": "http://www.stopklatka.pl/film/film.asp?fi=7",
            "description": "Zmyślona treść.",
            "actors": "Łucja Próba, Jan Wzór",
        },
    ),
    (
        "tvcom.ifs",
        {"inputs": ("Sample Show", "Example")},
        {
            "url": "http://www.tv.com/sample-show/episode/8.html",
            "year": 2004,
            "comments": "Production Code: X123",
            "rating": 8.5,
            "producer": "Writer: Ann Writer",
            "director": "Dan Director",
            "description": "An invented story.",
            "actors": "Sam Star, Sue Star\r\nGuest stars: Guy Guest",
        },
    ),
    (
        "wuz.it.ifs",
        {},
        {
            "url": "http://www.wuz.it/video/7",
            "translated_title": "Film di prova: perché",
            "original_title": "Example Film",
            "director": "Anna Prova",
            "actors": "Bruno Esempio, Carla Esempio",
            "category": "Commedia",
            "year": 2004,
            "country": "Italia",
            "length": 95,
            "media_count": 2,
            "video_format": "Dvd singolo lato",
            "resolution": "16:9",
            "languages": "Italiano",
            "subtitles": "Inglese",
            "description": "Una trama inventata.",
        },
    ),
]


@pytest.fixture(scope="module")
def scripts(tmp_path_factory):
    supplied = os.environ.get("AMC_INSTALLER_SCRIPTS_DIR")
    if supplied:
        return Path(supplied)
    directory = tmp_path_factory.mktemp("synthetic-provider-scripts")
    with ZipFile(PACK) as archive:
        for name in archive.namelist():
            assert Path(name).name == name
            (directory / name).write_bytes(archive.read(name))
    return directory


def ledger():
    with (ROOT / "docs/script-results-v1.tsv").open(encoding="utf-8", newline="") as stream:
        return {row["Installer script"]: row for row in csv.DictReader(stream, delimiter="\t")}


@pytest.mark.parametrize("name", [case[0] for case in CASES])
def test_invented_pages_are_marked_as_synthetic(name):
    rows = json.loads((RECORDINGS / f"{name}.json").read_text(encoding="utf-8"))
    assert rows and all(row["synthetic"] is True for row in rows)
    row = ledger()[name]
    assert row["Recording"] == f"{name}.json"
    # These pages prove nothing about the live site, so no row may claim that it works.
    assert re.match(r"not tested in this audit$|2026-12-22, Casablanca: ", row["Live provider"])


@pytest.mark.parametrize(("name", "arguments", "expected"), CASES, ids=[c[0] for c in CASES])
def test_original_script_previews_saves_reopens_and_undoes(
    tmp_path, scripts, name, arguments, expected
):
    script = scripts / name
    if not script.is_file():
        pytest.skip("Set AMC_INSTALLER_SCRIPTS_DIR to test files outside the retained bundle")
    digest = hashlib.sha256(script.read_bytes()).hexdigest()
    assert digest == ledger()[name]["Installer SHA-256"]
    # An .amc file holds one Windows code page. JSON also holds Russian and Polish text.
    service = CatalogService(tmp_path / "catalog.json")
    service.add(Movie(original_title="Example"))
    before = service.catalog.get(1)
    before_bytes = service.path.read_bytes()
    notices = []
    recording = RECORDINGS / f"{name}.json"
    proposal = preview_catalog_script(
        script,
        before,
        metadata=service.catalog.metadata,
        responses=recording,
        notify=notices.append,
        **{"inputs": ("Example",) * 3, "pick_indices": (0,) * 3, **arguments},
    )
    assert notices == []
    assert service.path.read_bytes() == before_bytes  # A preview never saves.

    def apply():
        service.apply_script_movies(
            [proposal.movie], script_name=proposal.script_name, source_hash=proposal.source_hash
        )

    with patch.object(service, "_write", side_effect=OSError("test injected save failure")):
        with pytest.raises(OSError, match="test injected save failure"):
            apply()
    assert service.path.read_bytes() == before_bytes and service.catalog.get(1) == before
    apply()
    saved = load(service.path).get(1)
    assert {field: getattr(saved, field) for field in expected} == expected
    pictures = any(
        "picture_base64" in row for row in json.loads(recording.read_text(encoding="utf-8"))
    )
    assert bool(saved.picture) is pictures
    assert expected or pictures
    service.undo()
    assert load(service.path).get(1) == before
