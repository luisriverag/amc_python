"""XML files of DVD Profiler, GCstar and Kodi. All movies and people here are invented."""

import time

import pytest

from amc.catalog import Catalog
from amc.connectors import import_external
from amc.import_values import day_first, iso_date, minutes, rating, whole
from amc.storage import load, load_xml

DVD_3 = """<?xml version="1.0" encoding="Windows-1252"?>
<Collection><DVD><ID>025192100001.5</ID>
<MediaTypes><DVD>false</DVD><BluRay>true</BluRay></MediaTypes><UPC>0-25192-10000-1</UPC>
<CollectionNumber>12</CollectionNumber><CollectionType>Owned</CollectionType>
<Title>The Glass Harbour</Title><DistTrait>Special Edition</DistTrait>
<OriginalTitle>Le Port de verre</OriginalTitle><CountryOfOrigin>France</CountryOfOrigin>
<ProductionYear>1987</ProductionYear><Released>2010-05-04</Released><RunningTime>102</RunningTime>
<Rating>PG-13</Rating><Genres><Genre>Drama</Genre><Genre/><Genre>Mystery</Genre></Genres>
<Audio><AudioTrack><AudioContent>French</AudioContent><AudioFormat>DTS</AudioFormat>
<AudioChannels>5.1</AudioChannels></AudioTrack></Audio>
<Subtitles><Subtitle>English</Subtitle></Subtitles>
<Actors><Actor FirstName="Anna" MiddleName="" LastName="Lind" Role="Marie"/>
<Divider Caption="Guests" Type="Group"/>
<Actor FirstName="Bo" MiddleName="K." LastName="Ryd" Role=""/></Actors>
<Credits><Credit FirstName="Eva" LastName="Moor" CreditType="Direction" CreditSubtype="Director"/>
<Credit FirstName="Tom" LastName="Reed" CreditType="Music" CreditSubtype="Composer"/></Credits>
<Overview>A quiet town.
Two lines.</Overview>
<Discs><Disc><DescriptionSideA>Main Feature</DescriptionSideA><Location>Shelf 3</Location></Disc>
<Disc><DescriptionSideA>Bonus</DescriptionSideA></Disc></Discs>
<PurchaseInfo><PurchasePrice FormattedValue="$9.99">9.99</PurchasePrice>
<PurchaseDate>2015-02-03</PurchaseDate></PurchaseInfo><Review Film="8" Video="7"/>
<Events><Event><EventType>Watched</EventType><Timestamp>2016-07-08T20:00:00.000Z</Timestamp>
<Note>With friends</Note></Event></Events>
<LoanInfo><Loaned>true</Loaned><Due>2020-02-02</Due><User FirstName="Lee" LastName="Holt"/></LoanInfo>
<Notes>Café</Notes><BoxSet><Parent/><Contents><Content>X1</Content></Contents></BoxSet>
<MysteryField>42</MysteryField></DVD>
<DVD><ID>X1</ID><Title>Rain</Title><RunningTime>0</RunningTime><Notes/>
<BoxSet><Parent>025192100001.5</Parent><Contents/></BoxSet></DVD></Collection>"""

GCSTAR = """<?xml version="1.0" encoding="UTF-8"?>
<collection type="GCfilms" items="2" version="1.7.1"><information><maxId>7</maxId></information>
<item id="7" title="The Glass Harbour" date="12/06/1987" time="1 h 42" director="Eva Moor"
 original="Le Port de verre" age="12" rating="8" ratingpress="7" seen="1" added="03/02/2015"
 borrower="Lee Holt" lendDate="01/02/2020" image="gc_images/a.jpg" number="2" place="Shelf 3"
 webPage="https://example.org/f/1##example.org" format="DVD" weird="kept">
<synopsis>Quiet &amp; long.</synopsis>
<actors><line><col>Anna Lind</col><col>Marie</col></line><line><col>Bo Ryd</col><col/></line></actors>
<audio><line><col>French</col><col>DTS</col></line></audio><subt><line><col>English</col></line></subt>
</item><item id="8" title="Rain" borrower="none" image="https://example.org/r.jpg"/></collection>"""

KODI = """<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>
<movie><title>The Glass Harbour</title><originaltitle>Le Port de verre</originaltitle>
<ratings><rating name="imdb" max="10" default="true"><value>7.6</value><votes>1,234</votes></rating>
<rating name="tomato" max="100"><value>81</value></rating></ratings><userrating>8</userrating>
<plot>Long plot</plot><runtime>102</runtime><thumb aspect="poster">https://example.org/p.jpg</thumb>
<mpaa>Rated PG-13</mpaa><playcount>2</playcount><lastplayed>2021-03-04 20:00:00</lastplayed>
<uniqueid type="imdb" default="true">tt0000001</uniqueid><genre>Drama</genre><genre>Mystery</genre>
<set><name>Harbour</name></set><director>Eva Moor</director><year>1987</year>
<fileinfo><streamdetails><video><codec>hevc</codec><width>3840</width><height>2160</height></video>
<audio><codec>eac3</codec><language>fra</language><channels>6</channels></audio>
<subtitle><language>eng</language></subtitle></streamdetails></fileinfo>
<actor><name>Anna Lind</name><role>Marie</role></actor><mystery>42</mystery></movie>
https://www.example.org/title/1"""


def read(tmp_path, text, name="file.xml", encoding="utf-8"):
    path = tmp_path / name
    path.write_bytes(text if isinstance(text, bytes) else text.encode(encoding))
    return load(path)


def notes(catalog: Catalog) -> str:
    return "\n".join(map(str, catalog.notes))


def test_dvd_profiler_3_keeps_every_value(tmp_path):
    catalog = read(tmp_path, DVD_3, encoding="cp1252")
    movie, second = catalog
    assert (movie.number, movie.title, movie.original_title) == (
        12,
        "The Glass Harbour",
        "Le Port de verre",
    )
    assert (movie.year, movie.length, movie.country) == (1987, 102, "France")
    assert (movie.category, movie.certification) == ("Drama, Mystery", "PG-13")
    assert movie.actors == "Anna Lind (Marie), Bo K. Ryd"
    assert (movie.director, movie.composer) == ("Eva Moor", "Tom Reed")
    assert (movie.media_type, movie.media_count) == ("Blu-ray", 2)
    assert (movie.languages, movie.subtitles, movie.audio_format) == (
        "French",
        "English",
        "DTS 5.1",
    )
    assert (movie.user_rating, movie.date, movie.date_watched) == (8, "2015-02-03", "2016-07-08")
    assert movie.borrower == "Lee Holt" and movie.comments == "Café"
    kept = "\n".join(f"{key}={value}" for key, value in movie.extras.items())
    for text in ("Special Edition", "2010-05-04", "Guests", "Shelf 3", "Bonus", "$9.99", "42"):
        assert text in kept
    for text in ("With friends", "2020-02-02", "025192100001.5", "Rain"):
        assert text in kept
    assert "Mystery field (1)" in notes(catalog) and "box sets" in notes(catalog)
    assert second.title == "Rain" and second.length is None


def test_dvd_profiler_2_has_people_in_elements(tmp_path):
    (movie,) = read(
        tmp_path,
        "<Collection><DVD><Title>Rain</Title><ProductionYear>2001</ProductionYear>"
        "<Actors><Actor><FirstName>Anna</FirstName><LastName>Lind</LastName><Role>Marie</Role>"
        "</Actor></Actors><Credits><Credit><FirstName>Eva</FirstName><LastName>Moor</LastName>"
        "<CreditType>Direction</CreditType><CreditSubtype>Director</CreditSubtype></Credit>"
        "</Credits></DVD></Collection>",
    )
    assert (movie.actors, movie.director) == ("Anna Lind (Marie)", "Eva Moor")


def test_dvd_profiler_finds_the_cover_next_to_the_file(tmp_path):
    (tmp_path / "X9f.jpg").write_bytes(b"front")
    text = "<Collection><DVD><ID>{}</ID><Title>Rain</Title></DVD></Collection>"
    (movie,) = read(tmp_path, text.format("X9"))
    assert movie.picture == "X9f.jpg"
    (tmp_path.parent / "Yf.jpg").write_bytes(b"outside")
    (movie,) = read(tmp_path, text.format("../Y"))
    assert not movie.picture


def test_gcstar_keeps_every_value(tmp_path):
    catalog = read(tmp_path, GCSTAR, "films.gcs")
    movie, second = catalog
    assert (movie.number, movie.title, movie.original_title) == (
        7,
        "The Glass Harbour",
        "Le Port de verre",
    )
    assert (movie.year, movie.length, movie.certification) == (1987, 102, "12")
    assert (movie.user_rating, movie.rating, movie.media_count) == (8, 7, 2)
    assert movie.date == "2015-02-03" and movie.borrower == "Lee Holt"
    assert movie.url == "https://example.org/f/1" and movie.picture == "gc_images/a.jpg"
    assert movie.actors == "Anna Lind (Marie), Bo Ryd"
    assert (movie.languages, movie.audio_format, movie.subtitles) == ("French", "DTS", "English")
    assert movie.extras["Lent on"] == "01/02/2020" and movie.extras["Weird"] == "kept"
    assert second.borrower == "" and second.picture == ""
    assert second.extras["Picture address"] == "https://example.org/r.jpg"
    assert "Loan dates" in notes(catalog)


def test_gcstar_refuses_collections_of_other_things(tmp_path):
    with pytest.raises(ValueError):
        read(tmp_path, '<collection type="GCbooks"><item id="1" title="A"/></collection>')


def test_kodi_movie_keeps_every_value(tmp_path):
    catalog = read(tmp_path, KODI, "movie.nfo")
    (movie,) = catalog
    assert (movie.title, movie.original_title) == ("The Glass Harbour", "Le Port de verre")
    assert (movie.year, movie.length, movie.certification) == (1987, 102, "PG-13")
    assert (movie.rating, movie.user_rating) == (7.6, 8)
    assert movie.actors == "Anna Lind (Marie)" and movie.date_watched == "2021-03-04"
    assert (movie.languages, movie.subtitles) == ("French", "English")
    assert (movie.resolution, movie.audio_format) == ("3840x2160", "eac3 5.1")
    assert movie.url == "https://www.imdb.com/title/tt0000001/"
    assert movie.extras["Other ratings"] == "tomato: 81/100" and movie.extras["Votes"] == "1,234"
    assert movie.extras["Set"] == "Harbour" and movie.extras["Mystery"] == "42"
    assert movie.extras["Text after the data"] == "https://www.example.org/title/1"
    assert "Mystery (1)" in notes(catalog)


def test_kodi_episodes_and_library_export(tmp_path):
    episode = (
        "<episodedetails><title>{}</title><showtitle>Harbour Tales</showtitle>"
        "<season>2</season><episode>{}</episode><aired>1999-01-0{}</aired></episodedetails>"
    )
    catalog = read(tmp_path, episode.format("One", 1, 1) + episode.format("Two", 2, 2), "s.nfo")
    first, second = catalog
    assert "One" in first.title and "Two" in second.title and first.year == 1999
    text = " ".join(map(str, first.to_dict().values()))
    assert "Harbour Tales" in text and "2" in text
    assert "Episodes: 2" in notes(catalog)
    library = read(
        tmp_path,
        "<videodb><version>1</version><movie><title>Rain</title></movie>"
        f"<tvshow><title>Harbour Tales</title>{episode.format('One', 1, 1)}</tvshow></videodb>",
    )
    assert len(library) == 3


def test_kodi_with_only_a_web_address_has_a_readable_error(tmp_path):
    with pytest.raises(ValueError, match="no movie data"):
        read(tmp_path, "https://www.example.org/title/1", "movie.nfo")


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        (b"", "empty"),
        (b"<Collection><DVD><Title>A", "not a complete XML"),
        (b"<Collection/>", "no movies"),
        (b"<catalogue><book/></catalogue>", "not from a program"),
        (b"\x00\x01\x02\x03", "not a complete XML|no movie data"),
    ],
)
def test_broken_and_foreign_files_have_readable_errors(tmp_path, raw, message):
    with pytest.raises(ValueError, match=message):
        read(tmp_path, raw)


@pytest.mark.parametrize("root", ["Collection", "movie", "AntMovieCatalog", "collection"])
def test_entities_are_never_read(tmp_path, root):
    secret = tmp_path / "secret.txt"
    secret.write_text("private", encoding="utf-8")
    bomb = "".join(f'<!ENTITY a{i} "{f"&a{i - 1};" * 10}">' for i in range(1, 9))
    for definition in (
        f'<!ENTITY x SYSTEM "{secret.as_uri()}">',
        '<!ENTITY x SYSTEM "https://example.org/x">',
        f'<!ENTITY a0 "ha">{bomb}<!ENTITY x "&a8;">',
        '<!ENTITY % p SYSTEM "https://example.org/x.dtd">%p;',
    ):
        text = f'<?xml version="1.0"?><!DOCTYPE {root} [{definition}]><{root}>&x;</{root}>'
        path = tmp_path / "attack.xml"
        path.write_text(text, encoding="utf-8")
        for reader in (load, import_external, load_xml):
            with pytest.raises(ValueError, match="document type") as error:
                reader(path)
            assert "private" not in str(error.value)


def test_encodings_of_xml_files(tmp_path):
    text = "<movie><title>Łódź w deszczu</title></movie>"
    for data in (
        text.encode("utf-8-sig"),
        text.encode("utf-16"),
        ('<?xml version="1.0" encoding="iso-8859-2"?>' + text).encode("iso-8859-2"),
    ):
        (movie,) = read(tmp_path, data, "a.nfo")
        assert movie.title == "Łódź w deszczu"
    # The file says UTF-8, but another program wrote Windows-1252.
    wrong = '<?xml version="1.0" encoding="UTF-8"?><movie><title>Été</title></movie>'
    catalog = read(tmp_path, wrong.encode("cp1252"), "b.nfo")
    (movie,) = catalog
    assert movie.title == "Été" and "do not fit the encoding" in notes(catalog)
    path = tmp_path / "c.nfo"
    path.write_bytes("<movie><title>Βροχή</title></movie>".encode("cp1253"))
    (movie,) = load(path, xml_encoding="cp1253")
    assert movie.title == "Βροχή"
    with pytest.raises(ValueError, match="not known"):
        load(path, xml_encoding="nothing")


def test_large_files_are_read_in_reasonable_time(tmp_path):
    item = '<item id="{0}" title="Film {0}" actors="A,B" rating="7" time="100"/>'
    text = "".join(item.format(number) for number in range(1, 20_001))
    start = time.monotonic()
    catalog = read(tmp_path, f'<collection type="GCfilms">{text}</collection>', "big.gcs")
    assert len(catalog) == 20_000 and catalog.get(20_000).title == "Film 20000"
    assert time.monotonic() - start < 30


@pytest.mark.parametrize(
    ("text", "value"),
    [
        *[("102", 102), ("102 min", 102), ("1h 42min", 102), ("1:42", 102), ("PT1H42M", 102)],
        *[("1:42:30", 103), ("1,234", 1234), ("2 h", 120), ("soon", None), ("", None)],
    ],
)
def test_running_times(text, value):
    assert minutes(text) == value


def test_numbers_ratings_and_dates():
    assert [rating(text) for text in ("7,5", "85%", "4/5", "★★★½", "11", "good")] == [
        *(7.5, 8.5, 8, 7, None, None)
    ]
    assert rating("3.5", 5) == 7
    assert (whole("1.234"), whole("1 234"), whole("1.5")) == (1234, 1234, None)
    assert day_first(["03/04/2020", "25/04/2020"]) is True
    assert day_first(["03/04/2020", "04/25/2020"]) is False
    assert day_first(["03/04/2020"]) is None
    assert iso_date("03/04/2020", True) == "2020-04-03"
    assert iso_date("03/04/2020", False) == "2020-03-04"
    assert iso_date("31.12.2020") == "2020-12-31" and iso_date("99/99/2020") == ""
