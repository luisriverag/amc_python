import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from amc.application import CatalogService
from amc.cli import EXIT_ERROR, main
from amc.custom_fields import editable_custom_fields
from amc.model import Movie
from amc.script_runtime import (
    ScriptCancelled,
    ScriptSession,
    preview_catalog_script,
    validate_catalog_script,
)
from amc.storage import load

SWAP_FIELDS = Path(__file__).parents[1] / "fixtures" / "script-runtime" / "SwapFields.ifs"


def test_publisher_companions_publish_with_the_reviewed_script_and_keep_rollback(
    tmp_path, monkeypatch
):
    from amc import storage
    from amc.script_runtime import review_script_update, save_catalog_script

    script = tmp_path / "import.ifs"
    original = b"begin SetField(fieldComments, 'Local edit'); end."
    script.write_bytes(original)
    updated = b"uses Helper; begin SetField(fieldComments, Message); end."
    units = {
        "helper": "unit Helper; uses Details; const Message=ResultText; end.",
        "details": "unit Details; const ResultText='From companion'; end.",
    }

    def interrupted(name):
        if name == "details":
            raise OSError("download interrupted")
        return units[name]

    with pytest.raises(OSError, match="download interrupted"):
        review_script_update(script, updated, tmp_path, fetch_unit=interrupted)
    assert script.read_bytes() == original and not (tmp_path / ".amc-script-units").exists()
    _, hashes = review_script_update(script, updated, tmp_path, fetch_unit=units.__getitem__)
    assert set(hashes) == units.keys()
    assert script.read_bytes() == original
    publish = storage.replace_and_sync_directory

    def fail_script(source, destination):
        if destination == script:
            raise OSError("script publication failed")
        publish(source, destination)

    with monkeypatch.context() as patch:
        patch.setattr(storage, "replace_and_sync_directory", fail_script)
        with pytest.raises(OSError, match="publication failed"):
            save_catalog_script(script, updated, pinned_units=units)
    assert preview_catalog_script(script, Movie()).movie.comments == "Local edit"
    save_catalog_script(script, updated, pinned_units=units)
    assert script.with_suffix(".ifs.bak").read_bytes() == original
    assert preview_catalog_script(script, Movie()).movie.comments == "From companion"
    assert not list(tmp_path.glob("*.pas"))
    save_catalog_script(script, original)
    assert preview_catalog_script(script, Movie()).movie.comments == "Local edit"
    assert (
        preview_catalog_script(script.with_suffix(".ifs.bak"), Movie()).movie.comments
        == "From companion"
    )


def test_script_picture_properties_use_embedded_data_and_never_open_links(tmp_path, monkeypatch):
    import base64
    import io

    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (4, 3)).save(buffer, "PNG")
    picture = base64.b64encode(buffer.getvalue()).decode()
    script = tmp_path / "dimensions.ifs"
    script.write_text(
        "begin SetField(fieldComments, PictureExt + ':' + IntToStr(PictureWidth) + ':' +"
        " IntToStr(PictureHeight) + ':' + GetExtraPictureExt(0) + ':' +"
        " IntToStr(GetExtraPictureWidth(0)) + ':' + IntToStr(GetExtraPictureHeight(0)) + ':' +"
        " GetExtraPictureExt(1) + ':' + IntToStr(GetExtraPictureWidth(1))); end.",
        encoding="utf-8",
    )
    movie = Movie(
        picture=r"C:\Pictures\wrong.jpg",
        extras={
            "native_picture_base64": picture,
            "native_supplementary_records": [
                {"picture_base64": picture},
                {"picture_path": r"photos\linked.gif"},
            ],
        },
    )
    open_image = Image.open

    def embedded_only(stream, *args, **kwargs):
        assert isinstance(stream, io.BytesIO)
        return open_image(stream, *args, **kwargs)

    monkeypatch.setattr(Image, "open", embedded_only)
    assert preview_catalog_script(script, movie).movie.comments == ".png:4:3:.png:4:3:.gif:0"


def test_original_xml_import_uses_only_the_selected_file(tmp_path: Path):
    from zipfile import ZipFile

    script = tmp_path / "XMLImport.ifs"
    root = Path(__file__).resolve().parents[2]
    with ZipFile(root / "tools/packaging/extras/amc-4.2.3.3-scripts.zip") as archive:
        script.write_bytes(archive.read(script.name))
    payload = (
        b"<AntMovieCatalog><Catalog><Contents>"
        b'<Movie OriginalTitle="Example One" TranslatedTitle="Example One" Year="2001"/>'
        b'<Movie OriginalTitle="Example Two" TranslatedTitle="Example Two" Year="2002"/>'
        b"</Contents></Catalog></AntMovieCatalog>"
    )
    arguments = dict(inputs=(r"C:\Virtual\source.xml", "Example"), pick_indices=(1,))
    with pytest.raises(ValueError, match="input was not selected"):
        preview_catalog_script(script, Movie(title="Original"), **arguments)
    preview = preview_catalog_script(
        script, Movie(title="Original"), file_inputs={"c:/virtual/SOURCE.XML": payload}, **arguments
    )
    assert (preview.movie.original_title, preview.movie.year) == ("Example Two", 2002)


def test_script_file_export_previews_before_writing_and_leaves_catalog_unchanged(tmp_path, capsys):
    import json
    from zipfile import ZipFile

    from amc.application import CatalogService

    catalog = tmp_path / "catalog.json"
    CatalogService(catalog).add(Movie(title="Original"))
    original = catalog.read_bytes()
    text = tmp_path / "selected.txt"
    text.write_bytes(b"Title\r\n")
    script = tmp_path / "export.ifs"
    script.write_text(
        "var lines: TStringList; begin lines := TStringList.Create; "
        "if FileExists('C:/Virtual/READ.txt') then lines.LoadFromFile('C:/Virtual/READ.txt'); "
        "lines.Insert(0, ExtractFilePath('C:\\Virtual\\movie.avi') + "
        "ChangeFileExt(ExtractFileName('C:\\Virtual\\movie.avi'), '.mkv')); "
        "lines.Sort; "
        "lines.SaveToFile('C:\\Reports\\view.txt'); end.",
        encoding="utf-8",
    )
    args = [
        "--catalog",
        str(catalog),
        "run-script",
        str(script),
        "1",
        "--input-file",
        rf"c:\virtual\read.txt={text}",
    ]
    assert main(args) == EXIT_ERROR
    assert "output was not approved" in capsys.readouterr().err
    args.extend(("--output-file", "c:/reports/view.txt"))
    assert main(args) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["exports"][0]["name"] == "c:/reports/view.txt"
    assert not list(tmp_path.glob("*.zip"))
    destination = tmp_path / "results.zip"
    assert main([*args, "--export-zip", str(destination)]) == 0
    with ZipFile(destination) as exported:
        assert exported.namelist() == ["view.txt"]
        assert exported.read("view.txt") == b"C:\\Virtual\\movie.mkv\r\nTitle\r\n"
    before_zip = destination.read_bytes()
    assert main([*args, "--export-zip", str(destination)]) == EXIT_ERROR
    assert main([*args, "--apply"]) == EXIT_ERROR
    assert destination.read_bytes() == before_zip and catalog.read_bytes() == original


def test_script_xml_file_disallows_a_utf16_document_type(tmp_path):
    script = tmp_path / "parse.ifs"
    script.write_text(
        "var doc: TJvSimpleXml; begin doc := TJvSimpleXml.Create(nil); "
        "doc.LoadFromFile('source.xml'); end.",
        encoding="utf-8",
    )
    data = '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE movie><movie/>'.encode("utf-16")
    with pytest.raises(ValueError, match="contains a document type"):
        preview_catalog_script(script, Movie(), file_inputs={"source.xml": data})


def test_script_stages_xml_and_embedded_movie_and_extra_pictures(tmp_path):
    import base64
    import io

    from PIL import Image

    script = tmp_path / "export.ifs"
    script.write_text(
        "var doc: TJvSimpleXml; begin doc := TJvSimpleXml.Create(nil); "
        "doc.LoadFromFile('source.xml'); doc.SaveToFile('report.xml'); "
        "ExportPicture('poster.png'); ExportExtraPicture(0, 'extra.png'); end.",
        encoding="utf-8",
    )
    image = io.BytesIO()
    Image.new("RGB", (4, 3)).save(image, "PNG")
    picture = base64.b64encode(image.getvalue()).decode()
    movie = Movie(
        extras={
            "native_picture_base64": picture,
            "native_supplementary_records": [{"picture_base64": picture}],
        }
    )
    preview = preview_catalog_script(
        script,
        movie,
        file_inputs={"source.xml": b"<movie />"},
        file_outputs=("report.xml", "poster.png", "extra.png"),
    )
    contents = dict(preview.exports)
    assert contents["report.xml"].startswith(b"<?xml")
    assert contents["extra.png"] == contents["poster.png"] == image.getvalue()
    assert preview.movie == movie and list(tmp_path.iterdir()) == [script]


def test_pick_tree_can_replay_pagination_and_return_a_duplicate_address_index(tmp_path: Path):
    import json

    script = tmp_path / "pagination.ifs"
    script.write_text(
        "var url: string; id: integer; begin "
        "PickTreeTitle('Matches'); PickTreeAdd('Heading', ''); "
        "PickTreeMoreLink('https://example.test/next'); "
        "if PickTreeExec4('Choose a movie', url, id) and (id = -2) then begin "
        "PickTreeClear; PickTreeDefaultTitle; "
        "PickTreeAdd(GetPage(url), 'same'); PickTreeAdd('Duplicate', 'same'); "
        "if PickTreeExec2(url, id) then "
        "SetField(fieldComments, url + ':' + IntToStr(id) + ':' + IntToStr(PickTreeCount)); "
        "end; end.",
        encoding="utf-8",
    )
    tape = tmp_path / "responses.json"
    tape.write_text(
        json.dumps([{"method": "GET", "url": "https://example.test/next", "response": "Page two"}]),
        encoding="utf-8",
    )
    prompts = []

    def choose(title, message, labels):
        prompts.append((title, message, labels))
        return len(labels) - 1

    for selection in ({"pick_indices": (-2, 1)}, {"choose_tree": choose}):
        result = preview_catalog_script(script, Movie(), responses=tape, **selection)
        assert result.movie.comments == "same:1:2"
    assert prompts == [
        ("Matches", "Choose a movie", ("More results…",)),
        ("Select a result", "", ("Page two", "Duplicate")),
    ]


def test_validate_catalog_script_parses_units_without_running_initializers(tmp_path: Path):
    unit = tmp_path / "helper.pas"
    unit.write_text("unit Helper; begin MissingHostCall; end.", encoding="utf-8")
    script = tmp_path / "script.ifs"
    script.write_text("uses Helper; begin end.", encoding="utf-8")
    validate_catalog_script(script)
    with pytest.raises(ValueError, match="unsupported AMC script operation: missinghostcall"):
        preview_catalog_script(script, Movie())
    unit.write_text("unit Helper; begin if then end.", encoding="utf-8")
    with pytest.raises(ValueError):
        validate_catalog_script(script)


def test_uses_can_follow_global_declarations(tmp_path: Path):
    (tmp_path / "helper.pas").write_text(
        "unit Helper; const Suffix = ' world'; end.", encoding="utf-8"
    )
    script = tmp_path / "late-uses.ifs"
    script.write_text(
        "var message: string; const Greeting = 'Hello'; uses Helper; "
        "const Full = Greeting + Suffix; "
        "begin message := Full; SetField(fieldComments, message); end.",
        encoding="utf-8",
    )
    assert preview_catalog_script(script, Movie()).movie.comments == "Hello world"


def test_legacy_unit_can_end_in_semicolon(tmp_path: Path):
    (tmp_path / "helper.pas").write_text(
        "unit Helper; function Found: string; begin Result := 'Loaded'; end; end;",
        encoding="utf-8",
    )
    script = tmp_path / "legacy-unit.ifs"
    script.write_text("uses Helper; begin SetField(fieldComments, Found); end.", encoding="utf-8")
    assert preview_catalog_script(script, Movie()).movie.comments == "Loaded"


def test_script_license_and_confirmation_require_explicit_answers(tmp_path: Path):
    script = tmp_path / "decisions.ifs"
    script.write_text(
        "(*\n[Infos]\nTitle=Example\nLicense=Sample terms\n*)\n"
        "begin if not AcceptLicense(1) then Exit; "
        "if AcceptLicense(1) and ShowConfirmation('Update?') then begin "
        "SetField(fieldComments, 'Accepted'); ShowInformation('Finished'); end; end.",
        encoding="utf-8",
    )
    movie = Movie()
    with pytest.raises(ValueError, match="requires a decision"):
        preview_catalog_script(script, movie)
    assert not preview_catalog_script(script, movie, decisions=(False,)).changes
    notices = []
    result = preview_catalog_script(script, movie, decisions=(True, True), notify=notices.append)
    assert result.movie.comments == "Accepted"
    assert notices == ["Finished"]


def test_license_acceptance_is_scoped_to_version_and_batch(tmp_path):
    script = tmp_path / "license.ifs"
    script.write_text(
        "(*\n[Infos]\nTitle=Example\nLicense=Terms|Second line\n*)\n"
        "begin if not AcceptLicense(StrToInt(GetField(fieldYear), 0)) then Exit; "
        "if ShowConfirmation('Update?') then SetField(fieldComments, 'Accepted'); end."
    )
    before = script.read_bytes()
    session = ScriptSession()
    prompts = []
    terms = ("Accept license for Example", "Terms\nSecond line")
    check = ("Script confirmation", "Update?")

    def confirm(title, message):
        prompts.append((title, message))
        return next(answers)

    answers = iter([True, True, False, False, True, True])
    for number, (year, expected) in enumerate(
        [(2020, "Accepted"), (2020, ""), (2021, ""), (2021, "Accepted")], 1
    ):
        movie = Movie(number=number, year=year)
        result = preview_catalog_script(script, movie, session=session, confirm=confirm)
        assert result.movie.comments == expected
        assert movie.comments == "" and not result.exports
    assert prompts == [terms, check, check, terms, terms, check]
    with pytest.raises(ValueError, match="requires a decision"):
        preview_catalog_script(script, Movie(year=2020), session=ScriptSession())
    assert script.read_bytes() == before


@pytest.mark.parametrize("prompt", ["AcceptLicense(1)", "ShowConfirmation('Save?')"])
def test_prompt_cancellation_restores_previous_batch_exports(tmp_path, prompt):
    script = tmp_path / "export.ifs"
    script.write_text(
        "var lines: TStringList; begin lines := TStringList.Create; "
        "lines.Add(GetField(fieldOriginalTitle)); lines.SaveToFile('report.txt'); "
        "SetField(fieldComments, 'Draft'); "
        f"if GetField(fieldNumber) = '2' then {prompt}; end."
    )
    session = ScriptSession()
    first = preview_catalog_script(
        script,
        Movie(number=1, original_title="Keep"),
        session=session,
        file_outputs=("report.txt",),
    )
    assert first.exports == (("report.txt", b"Keep\r\n"),)
    movie = Movie(number=2, original_title="Discard")
    with pytest.raises(ScriptCancelled):
        preview_catalog_script(script, movie, session=session, confirm=lambda *_: None)
    assert not movie.comments
    assert session.exports == first.exports
    assert not (tmp_path / "report.txt").exists()


@pytest.mark.parametrize("query", ["tt1234567", "Example & More"])
def test_revised_omdb_script_imports_recorded_xml(tmp_path: Path, query: str):
    import json

    script = SWAP_FIELDS.with_name("omdb.ifs")
    base = "https://www.omdbapi.com/?apikey=fixture"
    tape = tmp_path / "omdb.json"
    tape.write_text(
        json.dumps(
            [
                {
                    "method": "GET",
                    "url": base + "&s=Example%20%26%20More&r=xml",
                    "response": '<root response="True"><result title="Example &amp; More" '
                    'year="2004" imdbID="tt1234567" type="movie" /></root>',
                },
                {
                    "method": "GET",
                    "url": base + "&i=tt1234567&r=xml&plot=full",
                    "response": '<root response="True"><movie title="Example &amp; More" '
                    'year="2004" genre="Drama" director="Director" actors="Actor" '
                    'plot="A story." poster="N/A" imdbRating="8.7" imdbID="tt1234567" '
                    'rated="PG" writer="Writer" /></root>',
                },
            ]
        ),
        encoding="utf-8",
    )
    result = preview_catalog_script(
        script,
        Movie(),
        inputs=(query,),
        pick_indices=(0,),
        parameters={"ApiKey": "fixture"},
        options={"FullPlot": 1, "Misc": 1},
        responses=tape,
    )
    movie = result.movie
    assert (movie.original_title, movie.year, movie.rating) == ("Example & More", 2004, 8.7)
    assert (movie.category, movie.director, movie.actors, movie.description) == (
        "Drama",
        "Director",
        "Actor",
        "A story.",
    )
    assert "writer: Writer" in movie.comments


def test_sibling_unit_exports_use_import_order_and_keep_their_own_scope(tmp_path: Path):
    (tmp_path / "first.pas").write_text(
        "unit First; var State: string; function Collide: string; "
        "begin Result := State; end; begin State := 'first'; end.",
        encoding="utf-8",
    )
    (tmp_path / "second.pas").write_text(
        "unit Second; var State: string; function Collide: string; "
        "begin Result := State; end; function SecondCall: string; "
        "begin Result := Collide; end; begin State := 'second'; end.",
        encoding="utf-8",
    )
    script = tmp_path / "imports.ifs"
    script.write_text(
        "uses First, Second; begin SetField(fieldComments, Collide + ':' + SecondCall); end.",
        encoding="utf-8",
    )
    assert preview_catalog_script(script, Movie()).movie.comments == "first:second"


def test_legacy_try_finally_handles_exit_and_empty_else(tmp_path: Path):
    script = tmp_path / "cleanup.ifs"
    script.write_text(
        "begin try if True xor False then Exit else ; "
        "finally SetField(fieldComments, 'cleaned'); end; end.",
        encoding="utf-8",
    )
    assert preview_catalog_script(script, Movie()).movie.comments == "cleaned"


def test_legacy_const_parameters_and_array_literals(tmp_path: Path):
    script = tmp_path / "legacy-types.ifs"
    script.write_text(
        "const Field = fieldDisks; Break = Chr(10); "
        "function FormatCount(const count: Integer): string; "
        "begin Result := IntToStr(count); end; "
        "var entries: array of Integer; begin "
        "entries := [$01 shl 4, $0A shr 1]; "
        "SetField(Field, FormatCount((entries[0] or entries[1]) and $0F)); "
        "SetField(fieldComments, 'end' + Break); end. end.",
        encoding="utf-8",
    )
    result = preview_catalog_script(script, Movie())
    assert result.movie.media_count == 5
    assert result.movie.comments == "end\n"


def test_legacy_xml_members_read_provider_data_without_filesystem_access(tmp_path: Path):
    script = tmp_path / "xml.ifs"
    script.write_text(
        "var xml: TJvSimpleXml; begin xml := TJvSimpleXml.Create(nil); "
        "xml.LoadFromString('<movies><movie title='#34'Sample'#34'><year>2004</year></movie></movies>'); "
        "SetField(fieldOriginalTitle, xml.Root.Items.GetItem(0).Properties.GetItemNamed('title').Value); "
        "SetField(fieldYear, xml.Root.Items.GetItem(0).Items.GetItemNamed('year').Value); "
        "xml.Free; end.",
        encoding="utf-8",
    )
    result = preview_catalog_script(script, Movie())
    assert (result.movie.original_title, result.movie.year) == ("Sample", 2004)
    script.write_text(
        "var xml: TJvSimpleXml; begin xml := TJvSimpleXml.Create(nil); "
        "xml.LoadFromString('<!DOCTYPE movie><movie/>'); end.",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="contains a document type"):
        preview_catalog_script(script, Movie())


def test_script_custom_field_updates_use_catalog_definitions(tmp_path: Path):
    script = tmp_path / "custom.ifs"
    script.write_text(
        "begin "
        "SetCustomField('unknown', 'ignored'); "
        "SetCustomField('status', GetField(fieldColorTag)); "
        "SetCustomField('Status', GetCustomField('STATUS') + ' tag'); "
        "end.",
        encoding="utf-8",
    )
    metadata = {"amc_xml": {"custom_fields": [{"tag": "Status", "type": "ftString"}]}}
    movie = Movie(title="Example", color_tag=4)
    result = preview_catalog_script(script, movie, metadata=metadata)
    (change,) = result.changes
    assert (change.field, change.before, change.after) == ("custom_fields.Status", "", "4 tag")
    assert editable_custom_fields(result.movie, metadata)[0].value == "4 tag"
    assert movie.extras == {}
    assert not preview_catalog_script(script, movie).changes


def test_list_text_and_member_calls(tmp_path: Path):
    script = tmp_path / "list.ifs"
    script.write_text(
        "var lines: TStringList; i: Integer; resultText: string; "
        "begin "
        "if lines = nil then lines := TStringList.Create; "
        "lines.Text := 'First'#13#10'Second'#10; "
        "lines.SetString(1, 'Edited'); "
        "lines.Add('Third'); "
        "lines.Exchange(0, 1); "
        "lines.SetString(-1, 'Ignored'); "
        "i := 0; "
        "repeat resultText := resultText + lines.GetString(i); i := i+1 "
        "until i = lines.Count; "
        "Insert('!', resultText, 6); SetField(fieldComments, resultText + lines.GetString(3)); "
        "lines.Free; "
        "end.",
        encoding="utf-8",
    )
    result = preview_catalog_script(script, Movie(title="Example"))
    assert result.movie.comments == "Edite!dFirstThird"


def test_pascal_var_parameters_preserve_aliases_across_units(tmp_path: Path):
    (tmp_path / "edit.pas").write_text(
        "unit Edit; "
        "procedure Modify(var left, right: string; suffix: string); "
        "begin left := left + suffix; right := right + left end; "
        "begin end.",
        encoding="utf-8",
    )
    script = tmp_path / "run.ifs"
    script.write_bytes(
        b"uses Edit; var text: string; procedure ForwardIt(var item: string); "
        b"begin Modify(item, item, 'b') end; "
        b"begin text := 'a'; ForwardIt(text); SetField(fieldComments, text); end."
    )
    assert preview_catalog_script(script, Movie()).movie.comments == "abab"
    script.write_bytes(b"uses Edit; begin Modify('a', 'b', 'c'); end.")
    with pytest.raises(ValueError, match="requires a writable script variable"):
        preview_catalog_script(script, Movie())


def test_script_with_non_cp1252_byte_in_comment(tmp_path: Path):
    script = tmp_path / "legacy.ifs"
    script.write_bytes(b"{legacy comment \x9d} begin SetField(fieldComments, 'OK'); end.")
    assert preview_catalog_script(script, Movie()).movie.comments == "OK"


def test_legacy_unit_constant_expressions_and_optional_statement_separator(tmp_path: Path):
    (tmp_path / "settings.pas").write_text(
        "unit Settings; const Base = 'Example'; Version = 1.1; end.\n"
        "program {example placeholder}; begin ThisMustNotRun; end.",
        encoding="utf-8",
    )
    script = tmp_path / "provider.ifs"
    script.write_text(
        "uses Settings; const Title = Base + ' title'; "
        "begin if Version > 1 then begin SetField(fieldOriginalTitle, Title) end\n"
        "SetField(fieldComments, AnsiUpFirstLetter(Left('done later', 4))); end.",
        encoding="utf-8",
    )
    result = preview_catalog_script(script, Movie())
    assert (result.movie.original_title, result.movie.comments) == ("Example title", "Done")


def test_dynamic_arrays_and_fixed_bounds_in_legacy_scripts(tmp_path: Path):
    script = tmp_path / "arrays.ifs"
    script.write_text(
        "var words: array of string; numbers: array[-1..1] of integer; "
        "function Build: array of string; begin "
        "SetArrayLength(Result, 1); Result[0] := 'first'; end; "
        "begin words := Build; SetLength(words, 2); "
        "words[1] := 'second'; numbers[-1] := 7; "
        "SetField(fieldComments, words[Low(words)] + words[High(words)] + "
        "IntToStr(numbers[-1]) + IntToStr(GetArrayLength(numbers))); end.",
        encoding="utf-8",
    )
    assert preview_catalog_script(script, Movie()).movie.comments == "firstsecond73"
    script.write_text("var a: array of string; begin a[-1] := 'bad'; end.", encoding="utf-8")
    with pytest.raises(ValueError, match="array index out of bounds"):
        preview_catalog_script(script, Movie())


def test_legacy_repeat_separator_unary_plus_and_signed_modulo(tmp_path: Path):
    script = tmp_path / "repeat.ifs"
    script.write_text(
        "var count: integer; begin repeat count := count + 1\n"
        "SetField(fieldComments, Copy('result', +1, 2) + IntToStr(-7 mod 3)) "
        "until count = +2; end.",
        encoding="utf-8",
    )
    assert preview_catalog_script(script, Movie()).movie.comments == "re-1"


def test_legacy_scalar_types_and_real_arithmetic(tmp_path: Path):
    script = tmp_path / "scalars.ifs"
    script.write_text(
        "const Enabled = True; var scale: Extended; count: LongInt; "
        "begin count := 3; scale := (count / 2) * 2.5; "
        "if Enabled and (scale > 3.5) then SetField(fieldComments, 'OK'); end.",
        encoding="utf-8",
    )
    assert preview_catalog_script(script, Movie()).movie.comments == "OK"


def test_legacy_picker_preserves_duplicate_labels_and_zero_based_index(tmp_path: Path):
    script = tmp_path / "pick.ifs"
    script.write_text(
        "var item: string; index: Integer; begin "
        "PickListClear; PickListAdd('Same'); PickListAdd('Same'); "
        "if PickListExec2('Choose one', item, index) then "
        "SetField(fieldComments, item + ':' + IntToStr(index) + ':' + "
        "UrlEncode('A B&C=#') + ':' + UrlDecode('%2B+')); end.",
        encoding="utf-8",
    )
    result = preview_catalog_script(script, Movie(), pick_indices=(1,))
    assert result.movie.comments == "Same:1:A%20B&C=%23:++"


def test_string_utils_last_pos_consumes_non_overlapping_matches(tmp_path: Path):
    script = tmp_path / "last_pos.ifs"
    script.write_text(
        "uses StringUtils1; begin "
        "SetField(fieldComments, IntToStr(LastPos('aa', 'aaaaa')) + ':' + "
        "IntToStr(LastPos('Z', 'aaaaa')) + ':' + IntToStr(LastPos('', 'aaaaa'))); end.",
        encoding="utf-8",
    )
    assert preview_catalog_script(script, Movie()).movie.comments == "3:0:0"


def test_decode_date_writes_pascal_output_variables(tmp_path: Path):
    script = tmp_path / "date.ifs"
    script.write_text(
        "var year, month, day: Integer; begin "
        "DecodeDate(2.5, year, month, day); "
        "SetField(fieldComments, IntToStr(year) + ':' + IntToStr(month) + ':' + "
        "IntToStr(day) + ':' + DateToStr(2.5)); end.",
        encoding="utf-8",
    )
    assert preview_catalog_script(script, Movie()).movie.comments == "1900:1:1:1900-01-01"


def test_recorded_html_import_sets_typed_fields_and_cleans_description(tmp_path: Path):
    import json

    script = tmp_path / "import.ifs"
    script.write_text(
        "uses StringUtils1; var page, description: string; begin "
        "page := GetPage5('http://example.test/movie', '', '', '*/*', 'accept=text/html'); "
        "SetField(fieldYear, TextBetween(page, 'YEAR=', ';')); "
        "SetField(fieldLength, TextBetween(page, 'LENGTH=', ';')); "
        "SetField(fieldRating, TextBetween(page, 'RATING=', ';')); "
        "description := TextAfter(page, 'DESCRIPTION='); "
        "Delete(description, 1, 1); HTMLRemoveTags(description); HTMLDecode(description); "
        "SetField(fieldDescription, description); "
        "SetField(fieldCategory, AnsiMixedCase('some-word example', '- ')); end.",
        encoding="utf-8",
    )
    tape = tmp_path / "page.json"
    tape.write_text(
        json.dumps(
            [
                {
                    "method": "GET",
                    "url": "http://example.test/movie",
                    "response": "YEAR=2004;LENGTH=90;RATING=8,7;DESCRIPTION=!<i>Story</i> &amp; sequel",
                }
            ]
        ),
        encoding="utf-8",
    )
    movie = Movie()
    result = preview_catalog_script(script, movie, responses=tape)
    assert (result.movie.year, result.movie.rating) == (2004, 8.7)
    assert result.movie.length == 90
    assert result.movie.description == "Story & sequel"
    assert result.movie.category == "Some-Word Example"
    with pytest.raises(ValueError, match="web request destination is not allowed"):
        preview_catalog_script(script, movie, web_hosts=("example.test",))
    assert movie.year is None and movie.rating is None and movie.description == ""


def test_updated_script_and_unit_use_the_same_picker_and_picture_apis(tmp_path: Path):
    import base64
    import io
    import json

    from PIL import Image

    script = tmp_path / "provider.ifs"
    unit = tmp_path / "helpers.pas"
    tape = tmp_path / "responses.json"
    image = io.BytesIO()
    Image.new("RGB", (4, 4), "navy").save(image, format="PNG")
    picture = base64.b64encode(image.getvalue()).decode("ascii")
    tape.write_text(
        json.dumps(
            [{"method": "GET", "url": "https://example.test/cover", "picture_base64": picture}]
        ),
        encoding="utf-8",
    )
    movie = Movie()
    for label, suffix in (("Original", "one"), ("Updated", "two")):
        unit.write_text(
            f"unit Helpers; function Suffix: string; begin Result := '{suffix}' end; begin end.",
            encoding="utf-8",
        )
        script.write_text(
            "uses Helpers; var selected: string; begin PickTreeClear; "
            "PickTreeAdd('Heading', ''); "
            f"PickTreeAdd('{label}', '{label}'); "
            "if PickTreeExec(selected) then begin "
            "SetField(fieldComments, selected + ' ' + Suffix); "
            "GetPicture('https://example.test/cover'); end; end.",
            encoding="utf-8",
        )
        result = preview_catalog_script(script, movie, pick_indices=(0,), responses=tape)
        assert result.movie.comments == f"{label} {suffix}"
        assert result.movie.picture == "picture.png"
        assert result.movie.extras["native_picture_base64"] == picture
    assert movie.picture == "" and not movie.extras


def test_run_script_supplies_text_prompts_in_order(tmp_path: Path):
    script = tmp_path / "input.ifs"
    script.write_text(
        "var answer: string; begin "
        "Input('Title', 'First', answer); "
        "SetField(fieldDirector, answer); "
        "Input('Title', 'Second', answer); "
        "SetField(fieldProducer, answer); end.",
        encoding="utf-8",
    )
    catalog = tmp_path / "catalog.json"
    assert main(["-c", str(catalog), "add", "Example"]) == 0
    command = ["-c", str(catalog), "run-script", str(script), "1", "--apply"]
    before = catalog.read_bytes()
    assert main([*command, "--input", "First"]) != 0
    assert catalog.read_bytes() == before
    assert main([*command, "--input", "First", "--input", "Second"]) == 0
    movie = load(catalog).get(1)
    assert (movie.director, movie.producer) == ("First", "Second")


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
    assert "no recorded script response for GET" in capsys.readouterr().err
    assert catalog.read_bytes() == before


def test_amc_numeric_field_constants_and_string_builtins(tmp_path: Path):
    script = tmp_path / "trim.ifs"
    script.write_text("begin SetField(14, UpperCase(Trim(GetField(14)))); end.", encoding="utf-8")
    preview = preview_catalog_script(script, Movie(director="  Example  "))
    assert preview.movie.director == "EXAMPLE"


def test_script_options_and_extras_round_trip(tmp_path: Path, capsys):
    script = tmp_path / "cast.ifs"
    script.write_text(
        """(*
[Infos]
Title=Actor extras
[Options]
Count=1|1|1=One|2=Two
[Parameters]
Actor=Default name|Default name|Sample
*)
program ActorExtras;
const
  ActorCategory = 'Actors';
var
  i, index: Integer;
begin
  case GetOption('Count') of
    1, 2: index := 0;
    else index := -1;
  end;
  if CanAddExtras and (index = 0) then
    for i := 1 to GetOption('Count') do
    begin
      index := AddExtra;
      SetExtraField(index, eCategory, ActorCategory);
      SetExtraField(index, eTitle, GetParam('Actor') + ' ' + IntToStr(i));
      SetExtraField(index, eDescription, GetExtraField(index, eTitle) + #13#10 + 'Cast');
    end;
end.
""",
        encoding="utf-8",
    )
    catalog = tmp_path / "catalog.json"
    assert main(["-c", str(catalog), "add", "Example"]) == 0
    before = catalog.read_bytes()
    command = [
        "-c",
        str(catalog),
        "run-script",
        str(script),
        "1",
        "--option",
        "Count=2",
        "--parameter",
        "Actor=Example Actor",
    ]
    assert main(command) == 0
    assert catalog.read_bytes() == before
    assert "Example Actor 2" in capsys.readouterr().out
    assert main([*command, "--apply"]) == 0
    records = load(catalog).get(1).extras["native_supplementary_records"]
    assert [row["title"] for row in records] == ["Example Actor 1", "Example Actor 2"]
    assert records[1]["description"] == "Example Actor 2\r\nCast"
    assert records[1]["created_by"] == "Actor extras"


def test_script_respects_extra_field_permissions(tmp_path: Path):
    script = tmp_path / "limited.ifs"
    script.write_text(
        """(*
[ExtraFields]
ModifyExtras=0
DeleteExtras=0
Excluded=Description
*)
var index: Integer;
begin
  SetExtraField(0, eTitle, 'Override');
  DeleteExtra(0);
  index := AddExtra;
  SetExtraField(index, eTitle, 'Allowed');
  SetExtraField(index, eDescription, 'Excluded');
end.
""",
        encoding="utf-8",
    )
    key = "native_supplementary_records"
    movie = Movie(extras={key: [{"title": "Original", "description": "Original description"}]})
    preview = preview_catalog_script(script, movie)
    assert movie.extras[key] == [{"title": "Original", "description": "Original description"}]
    records = preview.movie.extras[key]
    assert records[0] == movie.extras[key][0]
    assert records[1]["title"] == "Allowed"
    assert "description" not in records[1]


def test_original_actor_images_requires_a_recorded_or_approved_request():
    script = SWAP_FIELDS.parents[1] / "scripts" / "IMDB (Actor images).ifs"
    with pytest.raises(ValueError, match="no recorded script response for POST"):
        preview_catalog_script(script, Movie(original_title="Example"))


def test_original_jsonutils_unit_reads_recorded_response(tmp_path: Path):
    import json
    import shutil

    fixture = SWAP_FIELDS.parents[1] / "scripts" / "JsonUtils.pas"
    shutil.copyfile(fixture, tmp_path / "JsonUtils.pas")
    script = tmp_path / "json.ifs"
    script.write_text(
        "uses JsonUtils; begin SetField(fieldOriginalTitle, "
        "GetJsonValue(GetPage('https://example.com/movie'), 'title', 'Unknown')); end.",
        encoding="utf-8",
    )
    recording = tmp_path / "responses.json"
    recording.write_text(
        json.dumps(
            [
                {
                    "method": "GET",
                    "url": "https://example.com/movie",
                    "response": json.dumps({"title": "Amélie"}, separators=(",", ":")),
                }
            ]
        ),
        encoding="utf-8",
    )
    preview = preview_catalog_script(script, Movie(title="Example"), responses=recording)
    assert preview.movie.original_title == "Amélie"


def test_recorded_get_and_post_requests_never_touch_the_network(tmp_path: Path):
    script = tmp_path / "recording.ifs"
    script.write_text(
        "begin SetField(fieldDirector, GetPage('https://example.com/director')); "
        "SetField(fieldProducer, PostPage3('https://example.com/credits', 'id=1', "
        "'application/json', '', false, false, '')); end.",
        encoding="utf-8",
    )
    recording = tmp_path / "responses.json"
    recording.write_text(
        '[{"method":"GET","url":"https://example.com/director","response":"Director"},'
        '{"method":"POST","url":"https://example.com/credits","body":"id=1","response":"Producer"}]',
        encoding="utf-8",
    )
    preview = preview_catalog_script(script, Movie(title="Example"), responses=recording)
    assert (preview.movie.director, preview.movie.producer) == ("Director", "Producer")


def test_local_pascal_units_load_dependencies_once(tmp_path: Path):
    script = tmp_path / "main.ifs"
    script.write_text(
        "program Example; uses Nested, Shared; begin SetField(fieldComments, LabelTitle()); end.",
        encoding="utf-8",
    )
    (tmp_path / "Nested.pas").write_text(
        "unit Nested; uses Shared; function LabelTitle: String; "
        "begin Result := Prefix + GetField(fieldOriginalTitle); end; begin end.",
        encoding="utf-8",
    )
    (tmp_path / "Shared.pas").write_text(
        "unit Shared; var Prefix: String; begin Prefix := 'Movie: '; end.",
        encoding="utf-8",
    )
    preview = preview_catalog_script(script, Movie(original_title="Example"))
    assert preview.movie.comments == "Movie: Example"


def test_unit_cycles_are_rejected(tmp_path: Path):
    script = tmp_path / "main.ifs"
    script.write_text("uses Loop; begin end.", encoding="utf-8")
    (tmp_path / "Loop.pas").write_text("unit Loop; uses Loop; begin end.", encoding="utf-8")
    with pytest.raises(ValueError, match="cyclic AMC shared unit"):
        preview_catalog_script(script, Movie(title="Example"))


def test_live_web_requires_host_approval_and_never_falls_back(tmp_path: Path, monkeypatch):
    from amc.script_web import ScriptWeb

    script = tmp_path / "web.ifs"
    script.write_text(
        "begin SetField(fieldComments, GetPage('https://example.com/movie')); end.",
        encoding="utf-8",
    )
    seen = []

    def fake_request(self, method, url, body, content_type):
        seen.append((self.hosts, method, url, body))
        return "Response"

    monkeypatch.setattr(ScriptWeb, "request", fake_request)
    with pytest.raises(ValueError, match="no recorded script response"):
        preview_catalog_script(script, Movie(title="Example"))
    result = preview_catalog_script(script, Movie(title="Example"), web_hosts=("example.com",))
    assert result.movie.comments == "Response"
    assert seen == [({"example.com"}, "GET", "https://example.com/movie", "")]


@pytest.mark.parametrize("with_picture", [False, True])
def test_original_imdb_actor_script_replays_credits_into_extras(tmp_path: Path, with_picture: bool):
    import base64
    import io
    import json

    from PIL import Image

    from amc.scripts import inspect_script

    script = SWAP_FIELDS.parents[1] / "scripts" / "IMDB (Actor images).ifs"
    source = script.read_bytes().decode("cp1252")
    query = next(line for line in source.splitlines() if "Query_Actors_With_Images =" in line)
    movie_id = "tt1234567"
    body = query.split("'", 2)[1]
    body = body.replace("replace_imdbid", movie_id).replace("replace_max_titles", "25")
    body = body.replace("replace_max_actors", "25").replace("replace_nameid", movie_id)
    body = body.replace("replace_search_string", f"https://www.imdb.com/title/{movie_id}/")
    fixture = {
        "data": {
            "title": {
                "credits": {
                    "edges": [
                        {
                            "node": {
                                "name": {
                                    "id": "nm12345",
                                    "nameText": {"text": "Test Actor"},
                                    "primaryImage": (
                                        {"url": "https://example.com/actor._V1_.jpg"}
                                        if with_picture
                                        else None
                                    ),
                                },
                                "characters": [{"name": "Test Character"}],
                            }
                        }
                    ]
                }
            }
        }
    }
    recorded = tmp_path / "credits.json"
    entries = [
        {
            "method": "POST",
            "url": "https://api.graphql.imdb.com",
            "body": body,
            "response": json.dumps(fixture, separators=(",", ":")),
        }
    ]
    if with_picture:
        image = io.BytesIO()
        Image.new("RGB", (4, 4), "navy").save(image, format="PNG")
        entries.append(
            {
                "method": "GET",
                "url": "https://example.com/actor",
                "picture_base64": base64.b64encode(image.getvalue()).decode("ascii"),
            }
        )
    recorded.write_text(json.dumps(entries), encoding="utf-8")
    assert inspect_script(script).title
    movie = Movie(number=1, title="Example", url=f"https://www.imdb.com/title/{movie_id}/")
    result = preview_catalog_script(
        script,
        movie,
        options={"NumberOfActors": 5, "ActorImage": int(with_picture), "ImageLayout": 0},
        responses=recorded,
    )
    assert movie.extras == {}
    (record,) = result.movie.extras["native_supplementary_records"]
    assert (record["title"], record["category"], record["description"]) == (
        "Test Actor",
        "Actors",
        "Test Character",
    )
    if with_picture:
        assert base64.b64decode(record["picture_base64"]) == image.getvalue()


@pytest.mark.parametrize(
    ("layout", "storage"),
    [(0, "store"), (1, "catalog_folder"), (2, "pictures_folder"), (2, "link")],
)
def test_imdb_actor_replaces_only_the_selected_picture(tmp_path, layout, storage):
    import base64
    import io

    from PIL import Image

    from amc.script_pictures import apply_previews
    from amc.supplementary import paste_extras

    def png(color):
        data = io.BytesIO()
        Image.new("RGB", (4, 4), color).save(data, format="PNG")
        return base64.b64encode(data.getvalue()).decode()

    old, new = png("blue"), png("red")
    script = SWAP_FIELDS.parents[1] / "scripts" / "IMDB (Actor images).ifs"
    lines = script.read_bytes().decode("cp1252").splitlines()

    def post(name, response):
        query = next(line for line in lines if f"{name} =" in line).split("'")[1]
        body = query.replace("replace_imdbid", "tt1234567").replace("replace_max_actors", "25")
        return {
            "method": "POST",
            "url": "https://api.graphql.imdb.com",
            "body": body.replace("replace_nameid", "nm12345"),
            "response": json.dumps(response, separators=(",", ":")),
        }

    image = {"url": "https://example.test/actor._V1_.jpg"}
    actor = {"id": "nm12345", "primaryImage": image}
    credits = {"edges": [{"node": {"name": actor}}]}
    rows = [post("Query_Actors_With_Images", {"data": {"title": {"credits": credits}}})]
    url = "https://example.test/actor"
    if layout:
        dimensions = {**image, "width": 800, "height": 600}
        rows.append(post("Query_Actor_Image", {"data": {"name": {"primaryImage": dimensions}}}))
        url += "._V1_UY450_CR150,0,300,450_.jpg"
    rows.append({"method": "GET", "url": url, "picture_base64": new})
    recording = tmp_path / "responses.json"
    recording.write_text(json.dumps(rows))
    service = CatalogService(tmp_path / "actors.amc")
    record = {"category": "Actors", "title": "Actor", "url": "nm12345", "picture_base64": old}
    service.add(
        paste_extras(
            Movie(original_title="Example", url="https://www.imdb.com/title/tt1234567/"),
            [dict(record, title="Other", url="nm99999", picture_base64=new), record],
            xml=False,
        )
    )
    key = "native_supplementary_records"
    before = load(service.path).get(1)
    original, selected = before.extras[key]
    options = {"BatchMode": 2, "SelectionMode": 1, "NumberOfActors": 5, "ImageLayout": layout}
    result = preview_catalog_script(
        script, before, options=options, responses=recording, selected_extras=(1,)
    )
    assert result.extra_origins == (0, 1)
    assert result.movie.extras[key][1]["picture_base64"] == new
    assert before == load(service.path).get(1)
    apply_previews(service, [result], storage)
    kept, replaced = load(service.path).get(1).extras[key]
    assert kept == original
    assert replaced["url"] == selected["url"] and replaced["title"] == selected["title"]
    if storage == "store":
        assert replaced["picture_base64"] == new
    else:
        folder = tmp_path if storage == "catalog_folder" else tmp_path / "actors_pics"
        link = Path(replaced["picture_path"].replace("\\", "/"))
        assert link.is_absolute() == (storage == "link")
        assert (folder / link.name).read_bytes() == base64.b64decode(new)
        assert not replaced.get("picture_base64")
    service.undo()
    assert load(service.path).get(1) == before


def test_extra_selection_is_per_movie_and_validated(tmp_path):
    script = tmp_path / "select.ifs"
    script.write_text("begin if IsExtraSelected(0) then SetField(fieldComments, 'chosen'); end.")
    movie = Movie(number=1, extras={"native_supplementary_records": [{"checked": True}]})
    session = ScriptSession()
    chosen = preview_catalog_script(script, movie, session=session, selected_extras=(0,))
    assert chosen.movie.comments == "chosen"
    assert not preview_catalog_script(script, movie, session=session).changes
    for invalid in (-1, 1, False):
        with pytest.raises(ValueError, match="Selected Extra"):
            preview_catalog_script(script, movie, selected_extras=(invalid,))


def test_script_field_iteration_and_batch_state(tmp_path):
    path = tmp_path / "batch.ifs"
    path.write_text("""begin
    SetStatic('seen', GetStatic('seen') + 'A');
    SetField(fieldComments, IntToStr(GetIteration) + '/' + IntToStr(GetIterationCount) + ':' +
    GetStatic('seen') + GetFieldTag(11) + ':' + GetFieldName(14) + ':' + IntToStr(GetFieldCount)
    + ':' + IntToStr(Ord('A')) + ':' + FloatToStr(1.25) + ':' +
    StringReplace2('AbA','a','!',True,False)); end.""")
    shared = {}
    for i in range(2):
        result = preview_catalog_script(
            path, Movie(), iteration=i, iteration_count=2, batch_static=shared
        )
        assert (
            result.movie.comments == f"{i}/2:{'A' * (i + 1)}OriginalTitle:Director:40:65:1.25:!bA"
        )
    assert preview_catalog_script(path, Movie()).movie.comments.startswith("0/1:AOriginal")


@pytest.mark.parametrize("ext", ["amc", "json"])
def test_locked_fields_checked_at_preview_and_apply(tmp_path, ext):
    from amc.application import CatalogService

    service = CatalogService(tmp_path / f"movies.{ext}")
    service.add(Movie(original_title="Keep me"))
    script = tmp_path / "test.ifs"
    script.write_text(
        "begin SetField(fieldOriginalTitle, 'Overwrite'); SetField(fieldComments, IncludeTrailingPathDelimiter('Movies')); end."
    )
    old = preview_catalog_script(script, service.catalog.get(1))
    service.set_script_locks(["original_title", "picture"])
    service = CatalogService(service.path)
    with pytest.raises(ValueError, match="locked"):
        service.apply_script_movies([old.movie])
    preview = preview_catalog_script(
        script, service.catalog.get(1), metadata=service.catalog.metadata
    )
    assert [c.field for c in preview.changes] == ["comments"]
    service.apply_script_movies([preview.movie])
    assert service.catalog.get(1).original_title == "Keep me"
    assert service.catalog.get(1).comments == "Movies" + chr(92)


def test_settings_omit_sensitive_parameters(tmp_path, monkeypatch):
    from amc.scripts import inspect_script, keyring_parameter, save_script_configuration

    path = tmp_path / "test.ifs"
    path.write_text(
        "(*\n[Parameters]\nApi_Key=private|private|Credential\nQuery=Moon|Moon|Title\n*)"
    )
    output = tmp_path / "settings.json"
    save_script_configuration(inspect_script(path), output)
    assert "private" not in output.read_text() and "Moon" in output.read_text()
    monkeypatch.setattr("amc.scripts.importlib.import_module", lambda name: None)
    with pytest.raises(ValueError, match="keyring"):
        keyring_parameter("example")


def test_script_review_includes_imported_unit_revisions(tmp_path):
    from amc.script_runtime import review_script_update

    path = tmp_path / "test.ifs"
    unit = tmp_path / "helper.pas"
    path.write_bytes(b"uses Helper; begin SetField(fieldComments, Message); end.")
    unit.write_bytes(b"unit Helper; const Message='One'; end.")
    _, first = review_script_update(path, path.read_bytes(), tmp_path)
    before = preview_catalog_script(path, Movie())
    unit.write_bytes(b"unit Helper; const Message='Two'; end.")
    _, second = review_script_update(path, path.read_bytes(), tmp_path)
    after = preview_catalog_script(path, Movie())
    assert first != second and after.source_hash != before.source_hash
    assert before.movie.comments == "One" and after.movie.comments == "Two"
    with pytest.raises(ValueError):
        review_script_update(path, b"uses Absent; begin end.", tmp_path)
    assert path.read_bytes().startswith(b"uses Helper;")


def test_bounded_regex_iteration_in_scripts(tmp_path):
    script = tmp_path / "regex.ifs"
    script.write_bytes(
        b"begin RegExprSet('tt[0-9]+'); if RegExprExec('tt11 tt22') then if RegExprExecNext then SetField(fieldComments,RegExprMatch(0)); end."
    )
    assert preview_catalog_script(script, Movie()).movie.comments == "tt22"
    script.write_bytes(
        b"var s: string; begin s := StringOfChar('a', 5000) + 'b'; RegExprSetExec('(a|aa)+$', s); end."
    )
    with pytest.raises(ValueError, match="regular expression time limit"):
        preview_catalog_script(script, Movie())


@pytest.mark.parametrize(
    ("program", "expected"),
    [
        (
            "var s: string; begin s := 'ABC'; s[2] := Chr(120); if (s[2] = 'x') and (2 * 3 >= 6) then SetField(fieldComments,s + IntToStr(Ord(True))); end.",
            "AxC1",
        ),
        (
            "var s: string; begin s := 'C:\\Media'; StrSet('E', 1, s); "
            "StrSet('X', 99, s); SetField(fieldComments, s + StringOfChar('*', 3)); end.",
            r"E:\Media***",
        ),
        (
            "var a: array[1..3] of integer; begin SetField(fieldComments,IntToStr(Length(a)) + IntToStr(StrToInt('bad',7))); end.",
            "37",
        ),
        (
            "var lines: TStringList; begin lines := TStringList.Create; lines.Add('a=1'); lines.Add('B'); if (lines.IndexOfName('A') = 0) and (lines.IndexOf('b') = 1) then lines.Delete(0); SetField(fieldComments,lines.Text); lines.Free; end.",
            "B\r\n",
        ),
        (
            "begin if CanSetField(0) and not CanSetField(39) then SetField(fieldComments,GetField(0)+GetField(1)+GetField(39)+GetFieldTag(-1)); end.",
            "3True0",
        ),
        (
            "begin if CanSetCustomField('a') and CustomFieldExists('A') then SetField(fieldComments,GetCustomFieldTag(0)+GetCustomFieldType('a')+IntToStr(GetCustomFieldCount)+GetCustomFieldName('a')); end.",
            "AftString1A",
        ),
        (
            "begin RegExprSet('tt[0-9]+'); SetField(fieldComments,RegExprReplace('a tt12 b','',False)); end.",
            "a  b",
        ),
        (
            "var i: integer; begin i:=AddExtra; if IsExtraSelected(i) and CanSetExtraField(eTitle) then DeleteExtra(i); if not ExtraPictureExists(9) then SetField(fieldComments,IntToStr(GetExtraCount)+GetExtraField(12,eTitle)); end.",
            "0",
        ),
        (
            "var item:string; begin PickListAdd('First'); PickListAdd('Last'); if PickListExec('Choose',item) then SetField(fieldComments,item+IntToStr(PickListCount)); end.",
            "Last2",
        ),
    ],
)
def test_legacy_script_operations_preserve_input(tmp_path, program, expected):
    script = tmp_path / "test.ifs"
    script.write_text(program, encoding="utf-8")
    movie = Movie(number=3, checked=True, title="Test")
    metadata = {"amc_xml": {"custom_fields": [{"tag": "A", "type": "ftString"}]}}
    result = preview_catalog_script(
        script, movie, metadata=metadata, choose_field=lambda options: len(options) - 1
    )
    assert result.movie.comments == expected
    assert not movie.comments and not movie.extras


@pytest.mark.parametrize(
    "statement",
    [
        "s := 'abc'; s[2] := 'abc'",
        "s := 'abc'; s[0] := 'd'",
        "s := 'abc'; s := s[8]",
        "s := Chr(55296)",
        "s := IntToStr(Ord('abc'))",
        "s := IntToStr(2147483647 * 2)",
        "RegExprSet('tt[0-9]+'); s := RegExprReplace('tt9',1,False)",
        "SetCustomField('A',1)",
    ],
)
def test_invalid_legacy_values_do_not_apply_partial_edit(tmp_path, statement):
    path = tmp_path / "test.ifs"
    path.write_text("var s:string; begin SetField(fieldComments,'draft'); " + statement + "; end.")
    movie = Movie(title="Original")
    with pytest.raises(ValueError):
        preview_catalog_script(
            path, movie, metadata={"amc_xml": {"custom_fields": [{"tag": "A", "type": "ftString"}]}}
        )
    assert not movie.comments


def test_replay_rejects_malformed_or_duplicate_recordings(tmp_path, monkeypatch):
    import json

    from amc import script_runtime

    script = tmp_path / "test.ifs"
    script.write_text("begin SetField(fieldComments,'draft'); end.")
    recording = tmp_path / "replay.json"
    valid = {"url": "https://example.org", "method": "GET", "response": "OK"}
    for rows in [{}, [None], [{}], [dict(valid, response=42)], [valid, valid]]:
        recording.write_text(json.dumps(rows))
        with pytest.raises(ValueError, match="script response"):
            preview_catalog_script(script, Movie(), responses=recording)
    monkeypatch.setattr(script_runtime, "_MAX_RECORDING", 1)
    with pytest.raises(ValueError, match="size limit"):
        preview_catalog_script(script, Movie(), responses=recording)


@pytest.mark.parametrize(
    "source",
    [
        "var x: array[2..1] of integer; begin end.",
        "var x: array[1..3] of unknown; begin end.",
        "var x: array[one..3] of integer; begin end.",
        "var x: unknown; begin end.",
        "var x,x: integer; begin end.",
        "const x=1; x=2; begin end.",
        "const x=unknown; begin end.",
        "const x=Chr(55296); begin end.",
        "begin end. begin end.",
        "var i: integer; begin for i:=1 until 3 do i:=i+1; end.",
        "begin @ end.",
        "var 17: integer; begin end.",
        "procedure Example; begin end; procedure Example; begin end; begin end.",
    ],
)
def test_invalid_legacy_declarations_fail_validation(tmp_path, source):
    script = tmp_path / "bad.ifs"
    script.write_text(source)
    with pytest.raises(ValueError):
        validate_catalog_script(script)


@pytest.mark.parametrize(
    "statement",
    [
        "UnknownVariable := 2",
        "SetField(fieldComments,UnknownVariable)",
        "SetField(fieldComments,Chr(-1))",
        "SetField(fieldComments,1 div 0)",
        "SetField(fieldComments,'A' / 'B')",
        "SetField(fieldComments,1 mod 0)",
        "SetField(fieldComments,GetField(10000))",
        "SetField(fieldComments,IntToStr(1 shl 32))",
        "SetField(fieldComments,GetPage('https://example.org'))",
        "SetField(fieldComments,IntToStr(4 div 'x'))",
    ],
)
def test_script_failure_keeps_original_movie(tmp_path, statement):
    path = tmp_path / "example.ifs"
    path.write_text("begin SetField(fieldComments,'pending'); " + statement + "; end.")
    movie = Movie(number=1, title="Example")
    with pytest.raises(ValueError):
        preview_catalog_script(path, movie)
    assert movie.comments == ""


def test_script_confirmation_and_list_cancellation(tmp_path):
    from amc.script_runtime import ScriptCancelled

    script = tmp_path / "choices.ifs"
    script.write_text(
        "var item:string; begin PickListAdd('one'); PickListAdd('two'); if PickListExec('pick',item) then SetField(fieldComments,item); end."
    )
    with pytest.raises(ScriptCancelled):
        preview_catalog_script(script, Movie(), choose_field=lambda options: None)
    script.write_text("begin if ShowWarning('Continue?') then SetField(fieldComments,'yes'); end.")
    assert (
        preview_catalog_script(script, Movie(), confirm=lambda *args: True).movie.comments == "yes"
    )
    with pytest.raises(ScriptCancelled):
        preview_catalog_script(script, Movie(), confirm=lambda *args: None)


def test_string_list_comma_text_parses_delphi_quoting_and_empty_items(tmp_path):
    script = tmp_path / "CommaText.ifs"
    script.write_text(
        '''program CommaText;
var items: TStringList;
begin
  items := TStringList.Create;
  items.CommaText := ' one two,,"name=three, ""quoted""", ';
  SetField(fieldComments, IntToStr(items.Count) + ':' + items.GetString(0) + ':' +
    items.GetString(1) + ':' + items.GetString(2) + ':' + items.GetName(3) + ':' +
    items.GetString(3) + ':' + items.GetString(4));
  items.Free;
end.
''',
        encoding="utf-8",
    )
    result = preview_catalog_script(script, Movie(number=1, original_title="Example"))
    assert result.movie.comments == '5:one:two::name:name=three, "quoted":'


def test_sorted_tree_preserves_inserted_identifier_and_heading_groups(tmp_path):
    script = tmp_path / "SortedTree.ifs"
    script.write_text(
        """program SortedTree;
var selected: string;
    identifier: integer;
begin
  PickTreeAdd('Zulu heading', '');
  PickTreeAdd('Aardvark option', 'https://example.test/first');
  PickTreeAdd('Alpha heading', '');
  PickTreeAdd('Zebra option', 'https://example.test/second');
  PickTreeAdd('Beta option', 'https://example.test/third');
  PickTreeSort;
  if PickTreeExec2(selected, identifier) then
    SetField(fieldComments, IntToStr(identifier) + ':' + selected);
end.
""",
        encoding="utf-8",
    )

    def choose(_title, _message, labels):
        assert labels == ("Beta option", "Zebra option", "Aardvark option")
        return 0

    result = preview_catalog_script(
        script, Movie(number=1, original_title="Example"), choose_tree=choose
    )
    assert result.movie.comments == "2:https://example.test/third"


def test_virtual_delete_cannot_remove_read_only_input(tmp_path):
    script = tmp_path / "Discard.ifs"
    input_file = tmp_path / "input.txt"
    input_file.write_text("Preserved", encoding="utf-8")
    script.write_text(
        """program Discard;
var lines: TStringList;
begin
  if DeleteFile('input.txt') then Error;
  lines := TStringList.Create;
  lines.LoadFromFile('input.txt');
  lines.SaveToFile('staged.txt');
  if not DeleteFile('staged.txt') then Error;
  if FileExists('staged.txt') then Error;
  SetField(fieldComments, lines.GetString(0));
end.
""",
        encoding="utf-8",
    )
    result = preview_catalog_script(
        script,
        Movie(number=1, original_title="Example"),
        file_inputs={"input.txt": input_file.read_bytes()},
        file_outputs=("staged.txt",),
    )
    assert result.movie.comments == "Preserved" and not result.exports
    assert input_file.read_text(encoding="utf-8") == "Preserved"


def test_reverse_ansi_search_preserves_offsets_and_end_position(tmp_path):
    script = tmp_path / "ReverseFind.ifs"
    script.write_text(
        """program ReverseFind;
begin
  SetField(fieldComments,
    IntToStr(AnsiLastPosEx('cafe', 'Café Café', True, True)) + ':' +
    IntToStr(AnsiLastPosEx2('cafe', 'Café Café', True, True, 6)) + ':' +
    IntToStr(AnsiLastPosEx('cafe', 'Café Café', True, False)));
end.
""",
        encoding="utf-8",
    )
    result = preview_catalog_script(script, Movie(number=1, original_title="Example"))
    assert result.movie.comments == "6:1:0"


def run_script(tmp_path, body, movie=None, *, header="", **kwargs):
    path = tmp_path / "case.ifs"
    path.write_text(header + body, encoding="utf-8")
    return preview_catalog_script(path, movie or Movie(number=1), **kwargs)


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("s := RegExprSetReplace('(\\d),(\\d)','1,2','$1 $2',True);", "1 2"),
        ("s := RegExprSetReplace('<([^>]+)>','<Td A>','<\\L\\1>',True);", "<td a>"),
        ("s := RegExprSetReplace('a.b','a' + #10 + 'b','$1',False);", "$1"),
        (
            "RegExprModifiers('-g'); s := RegExprSetReplace('^.*([0-9]+)[^0-9].*$','x/12_y','$1',True);",
            "12",
        ),
        (
            "RegExprModifiers('I'); if RegExprSetExec('(B)|(c)','xb') then s := RegExprMatch(1)"
            " + IntToStr(RegExprMatchPos(1)) + IntToStr(SubExprMatchCount) + IntToStr(RegExprMatchPos(2));",
            "b21-1",
        ),
        ("if not RegExprSet('(a') then s := 'invalid' + RegExprReplace('a','b',False);", "invalid"),
        ("if not RegExprSet('((a{1000}){1000}){1000}') then s := 'refused';", "refused"),
        ("RegExprSet('^b'); RegExprExec('bb'); if not RegExprExecNext then s := 'once';", "once"),
    ],
)
def test_regular_expressions_follow_the_amc_dialect(tmp_path, body, expected):
    preview = run_script(tmp_path, f"var s: string; begin {body} SetField(fieldComments, s); end.")
    assert preview.movie.comments == expected


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("IntToStr(AnsiPosEx('É','caféÉ',True,True))", "4"),
        ("IntToStr(AnsiPosEx2('a','banana',False,False,3))", "4"),
        ("IntToStr(AnsiNatCompareText('Part 10','part 9'))", "1"),
        ("ExtractRelativePath(dirCurrentCatalog,'C:\\AMC\\Catalogs\\pics\\a.png')", "pics\\a.png"),
        ("ExpandFileName('..\\a.png')", "C:\\AMC\\a.png"),
        ("fileCurrentCatalog", "C:\\AMC\\Catalogs\\films.amc"),
        ("dirScripts + GetScriptFilename", "C:\\AMC\\Scripts\\case.ifs"),
        ("GetFieldType(fieldYear) + GetExtraFieldTag(extraFieldTitle)", "ftIntegerETitle"),
        ("IntToStr(picStatusNone) + IntToStr(GetPictureStatus)", "66"),
    ],
)
def test_text_path_and_field_helpers(tmp_path, expression, expected):
    preview = run_script(
        tmp_path, f"begin SetField(fieldComments, {expression}); end.", catalog_name="films.amc"
    )
    assert preview.movie.comments == expected


def test_large_arrays_store_only_assigned_items(tmp_path):
    preview = run_script(
        tmp_path,
        "var a: array of string; begin SetArrayLength(a, 1000000); a[999999] := 'x'; "
        "SetField(fieldComments, IntToStr(Length(a)) + a[999999] + a[5]); end.",
    )
    assert preview.movie.comments == "1000000x"
    with pytest.raises(ValueError, match="array size"):
        run_script(tmp_path, "var a: array of string; begin SetArrayLength(a, 1000001); end.")


def test_batch_session_keeps_variables_options_and_files(tmp_path):
    path = tmp_path / "batch.ifs"
    path.write_text(
        "(***\n[Infos]\nTitle=Batch\n[Options]\nMode=0|0|0=First|1=Later\n***)\n"
        "var seen: integer; lines: TStringList; begin "
        "if lines = nil then lines := TStringList.Create; seen := seen + 1; "
        "lines.Add(GetField(fieldOriginalTitle)); lines.SaveToFile('titles.txt'); "
        "SetField(fieldComments, IntToStr(seen) + IntToStr(GetOption('Mode'))); "
        "SetOption('Mode', 1); SetOption('Mode', 9); end.",
        encoding="utf-8",
    )
    session = ScriptSession()
    comments = [
        preview_catalog_script(
            path,
            Movie(number=index + 1, original_title=title),
            session=session,
            iteration=index,
            iteration_count=2,
            file_outputs=("titles.txt",),
        ).movie.comments
        for index, title in enumerate(("One", "Two"))
    ]
    assert comments == ["10", "21"]
    assert session.exports == (("titles.txt", b"One\r\nTwo\r\n"),)
    path.write_text("begin end.", encoding="utf-8")
    with pytest.raises(ValueError, match="changed during preview"):
        preview_catalog_script(path, Movie(), session=session)


def test_messages_continue_when_shown_and_can_stop_the_run(tmp_path):
    body = "begin ShowError('Careful'); SetField(fieldComments, 'after'); end."
    shown = []
    assert run_script(tmp_path, body, notify=shown.append).movie.comments == "after"
    assert shown == ["Careful"]
    with pytest.raises(ValueError, match="Careful"):
        run_script(tmp_path, body)
    with pytest.raises(ScriptCancelled):
        run_script(tmp_path, body, notify=lambda _message: False)
    with pytest.raises(ValueError, match="message limit"):
        run_script(tmp_path, "begin while True do ShowMessage('x'); end.", notify=shown.append)


def test_extra_and_picture_calls_respect_permissions(tmp_path):
    records = [
        {"tag": "keep", "title": "A", "created_by": "Other", "picture_path": "pics\\a.png"},
        {"title": "B", "created_by": "Mine", "picture_path": "b.png"},
        {"title": "C", "created_by": "Mine"},
    ]
    movie = Movie(number=1, extras={"native_supplementary_records": records}, picture="p.png")
    header = "(***\n[Infos]\nTitle=Mine\n***)\n"
    preview = run_script(
        tmp_path,
        "begin SetField(fieldComments, GetExtraPicturePath(0) + IntToStr(FindExtra('KEEP')) "
        "+ IntToStr(GetExtraPictureStatus(2)) + GetPicturePath); "
        "RemoveExtraPicture(0); DeleteExtraOfScript(0); DeleteExtraOfScript(1); "
        "SetExtraField(1, extraFieldNumber, '1'); RemovePicture; end.",
        movie,
        header=header,
    )
    kept = preview.movie.extras["native_supplementary_records"]
    assert [record["title"] for record in kept] == ["C", "A"]
    assert kept[1]["picture_base64"] == kept[1]["picture_path"] == ""
    assert preview.movie.comments == "pics\\a.png06p.png"
    assert preview.movie.picture == ""
    locked = "(***\n[Infos]\nTitle=Mine\n[Fields]\nPicture=0\n[ExtraFields]\nDeleteExtras=0\nPicture=0\n***)\n"
    unchanged = run_script(
        tmp_path,
        "begin ClearExtras; RemovePicture; RemoveExtraPicture(0); end.",
        movie,
        header=locked,
    )
    assert not unchanged.changes


def test_virtual_folders_never_reach_unapproved_files(tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("private", encoding="utf-8")
    path = str(secret).replace("'", "''")
    preview = run_script(
        tmp_path,
        f"begin if not FileExists('{path}') and not CopyFile('{path}', 'out.txt', False) "
        "and CreateFolder(dirCurrentCatalog + 'other') and not CreateFolder(dirCurrentCatalog + 'other') "
        "and DirectoryIsEmpty('other') and CopyFile('in.txt', 'new\\copy.txt', True) "
        "and MoveFile('new\\copy.txt', 'out.txt') "
        "then SetField(fieldComments, ListDirectory(dirCurrentCatalog, '*.txt')); end.",
        file_inputs={"in.txt": b"data"},
        file_outputs=("out.txt", "new\\copy.txt"),
        catalog_name="films.amc",
    )
    assert preview.movie.comments == (
        "in.txt\t4\t1980-01-01 00:00:00\t\r\nout.txt\t4\t1980-01-01 00:00:00\t\r\n"
    )
    assert preview.exports == (("out.txt", b"data"),)
    for body, message in (
        ("MoveFile('in.txt', 'out.txt')", "original files"),
        ("CopyFile('in.txt', 'other.txt', False)", "not approved"),
        ("Launch('calc.exe', '')", "launch programs"),
        ("Error", "stopped with an error"),
    ):
        with pytest.raises(ValueError, match=message):
            run_script(
                tmp_path,
                f"begin {body}; end.",
                file_inputs={"in.txt": b"data"},
                file_outputs=("out.txt",),
            )


def test_scripts_propose_checked_tag_and_number(tmp_path):
    body = (
        "begin SetField(fieldChecked, ''); SetField(fieldColorTag, '15'); "
        "SetField(fieldNumber, '7'); SetField(fieldComments, GetField(fieldNumber)); end."
    )
    movie = Movie(number=1, checked=True)
    preview = run_script(tmp_path, body, movie)
    assert (preview.movie.number, preview.number) == (1, 7)
    assert (preview.movie.checked, preview.movie.color_tag) == (False, 2)
    assert preview.movie.comments == "7"
    locked = run_script(
        tmp_path, body, movie, metadata={"script_field_locks": ["number", "checked", "color_tag"]}
    )
    assert [change.field for change in locked.changes] == ["comments"]
    with pytest.raises(ValueError, match="below 1"):
        run_script(tmp_path, "begin SetField(fieldNumber, 'x'); end.", movie)


def test_script_renumbering_swaps_movies_and_undoes_as_one_change(tmp_path):
    service = CatalogService(tmp_path / "catalog.amc")
    service.add(Movie(original_title="One"))
    service.add(Movie(original_title="Two"))
    with pytest.raises(ValueError, match="same number"):
        service.apply_script_movies([service.catalog.get(1)], numbers={1: 2})
    with pytest.raises(ValueError, match="locked"):
        service.set_script_locks(["number"])
        service.apply_script_movies([service.catalog.get(1)], numbers={1: 3})
    service.set_script_locks([])
    service.apply_script_movies(list(service.catalog), numbers={1: 2, 2: 1})
    assert [(m.number, m.original_title) for m in service.catalog] == [(2, "One"), (1, "Two")]
    service.undo()
    assert [(m.number, m.original_title) for m in service.catalog] == [(1, "One"), (2, "Two")]


BATCH_SCRIPT = (
    "var seen: integer; first: string; log: TStringList; begin "
    "if seen = 0 then begin Input('Renumber', 'First number', first); "
    "log := TStringList.Create; end; "
    "seen := seen + 1; SetField(fieldNumber, IntToStr(StrToInt(first, 0) + seen - 1)); "
    "log.Add(GetField(fieldOriginalTitle)); log.SaveToFile('log.txt'); end."
)


def test_cli_runs_a_batch_and_applies_new_numbers(tmp_path, capsys):
    service = CatalogService(tmp_path / "catalog.amc")
    for title in ("One", "Two"):
        service.add(Movie(original_title=title))
    script = tmp_path / "renumber.ifs"
    script.write_text(BATCH_SCRIPT, encoding="utf-8")
    command = ["-c", str(service.path), "run-script", str(script), "1", "2", "--input", "2"]
    command += ["--output-file", "log.txt"]
    archive = tmp_path / "log.zip"
    before = service.path.read_bytes()
    assert main([*command, "--export-zip", str(archive)]) == 0
    output = json.loads(capsys.readouterr().out)
    assert [entry["number"] for entry in output["movies"]] == [1, 2]
    assert output["exports"] == [{"name": "log.txt", "bytes": 10}]
    assert ZipFile(archive).read("log.txt") == b"One\r\nTwo\r\n"
    assert service.path.read_bytes() == before
    # Exports and catalog changes are separate runs.
    script.write_text(BATCH_SCRIPT.replace("log.SaveToFile('log.txt');", ""), encoding="utf-8")
    assert main([*command[:-2], "--apply"]) == 0
    assert [(m.number, m.original_title) for m in load(service.path)] == [(2, "One"), (3, "Two")]
    capsys.readouterr()
    assert main([*command[:4], "2", "2"]) == EXIT_ERROR
    assert "once" in capsys.readouterr().err


def test_cli_batch_failure_saves_nothing(tmp_path, capsys):
    service = CatalogService(tmp_path / "catalog.amc")
    for title in ("One", "Two"):
        service.add(Movie(original_title=title))
    script = tmp_path / "fail.ifs"
    script.write_text(
        "begin SetField(fieldComments, 'x'); if GetField(fieldNumber) = '2' then Error; end.",
        encoding="utf-8",
    )
    before = service.path.read_bytes()
    assert (
        main(["-c", str(service.path), "run-script", str(script), "1", "2", "--apply"])
        == EXIT_ERROR
    )
    assert service.path.read_bytes() == before


def test_cli_selects_extras_with_movie_revision(tmp_path, capsys):
    service = CatalogService(tmp_path / "catalog.json")
    records = [{"title": "First"}, {"title": "Second"}]
    service.add(Movie(title="Heat", extras={"native_supplementary_records": records}))
    service.add(Movie(title="Other"))
    script = tmp_path / "choose.ifs"
    script.write_text(
        "begin if IsExtraSelected(1) then SetField(fieldComments, GetExtraField(1, eTitle)); end."
    )
    command = ["-c", str(service.path), "run-script", str(script), "1"]
    assert main([*command, "--list-extras"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["extras"][1]["title"] == "Second"
    args = ["--extra", "2", "--apply"]
    assert main([*command, *args]) == EXIT_ERROR
    args += ["--extra-revision", listed["revision"]]
    assert main([*command, "2", *args]) == EXIT_ERROR
    assert main([*command, *args]) == 0
    assert load(service.path).get(1).comments == "Second"
    assert main([*command, *args]) == EXIT_ERROR


def test_set_current_dir_is_virtual_and_scoped(tmp_path):
    preview = run_script(
        tmp_path,
        r"""var lines: TStringList;
        begin
          if not SetCurrentDir('Sub') then Error;
          if SetCurrentDir('missing') then Error;
          if not FileExists('input.txt') or FileExists('top.txt') then Error;
          lines := TStringList.Create;
          lines.LoadFromFile('input.txt');
          lines.SaveToFile('out.txt');
          if not CreateFolder('More') or not SetCurrentDir('More') then Error;
          SetField(fieldComments, GetCurrentDir + '|' + ExpandFileName('..\input.txt'));
          if not SetCurrentDir('..\..') or not FileExists('top.txt') then Error;
        end.""",
        file_inputs={"Sub/input.txt": b"approved", "top.txt": b"other"},
        file_outputs=("Sub/out.txt",),
    )
    assert preview.movie.comments == r"C:\AMC\Catalogs\Sub\More|C:\AMC\Catalogs\Sub\input.txt"
    assert preview.exports == (("Sub/out.txt", b"approved\r\n"),)
    with pytest.raises(ValueError, match="not selected"):
        run_script(
            tmp_path,
            "var lines: TStringList; begin SetCurrentDir('Sub'); lines := TStringList.Create; "
            "lines.LoadFromFile('top.txt'); end.",
            file_inputs={"top.txt": b"other", "Sub/input.txt": b"approved"},
        )


def test_current_dir_rollback():
    from amc.script_files import ScriptFiles

    files = ScriptFiles({"Input/example.txt": b"text"}, ())
    with pytest.raises(ValueError, match="not approved"):
        with files.preview_movie():
            assert files.change_folder("Input")
            files.write("example.txt", b"not allowed")
    assert files.exists("Input/example.txt") and not files.exists("example.txt")


def test_virtual_folder_operations(tmp_path):
    preview = run_script(
        tmp_path,
        r"""begin
          if DeleteFolder('source', False) then Error;
          if not CopyFolder('SOURCE', 'target') then Error;
          if not FileExists('target\source\sub\example.txt') then Error;
          if CopyFolder('source', 'source\sub') then Error;
          if DeleteFolder('target\source', True) then Error;
          if not DeleteFolder('target\source', False) then Error;
          if DirectoryExists('target\source') then Error;
          if not CopyFolder('source', 'target') then Error;
          if not CreateFolder('empty') or not DeleteFolder('empty', True) then Error;
          if DeleteFolder(dirScripts, False) or DeleteFolder('.', False) then Error;
          SetField(fieldComments, 'OK');
        end.""",
        file_inputs={"Source/Sub/example.txt": b"approved"},
        file_outputs=("Target/Source/Sub/example.txt",),
    )
    assert preview.movie.comments == "OK"
    assert preview.exports == (("Target/Source/Sub/example.txt", b"approved"),)


def test_virtual_folder_copy_rolls_back_partial_exports():
    from amc.script_files import ScriptFiles

    files = ScriptFiles({"Input/a": b"a", "Input/b": b"b"}, ("Output/Input/a",))
    with pytest.raises(ValueError, match="not approved"):
        files.copy_folder("Input", "Output")
    assert not files.exports() and not files.size
    assert files.change_folder("Output/Input")
    assert not files.delete_folder("..", False)
    assert files.change_folder("../..")
    assert files.delete_folder("Output", False)
    with pytest.raises(ValueError, match="folder does not exist"):
        files.write("Output/Input/a", b"no")
