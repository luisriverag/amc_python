"""Script results checked against the documented behaviour and source of AMC 4.2.3."""

import json
from email.message import Message
from io import BytesIO

import pytest

from amc.model import Movie
from amc.script_runtime import preview_catalog_script
from amc.script_text import code_page, recode
from amc.script_web import ScriptWeb


def run(tmp_path, source, **kwargs):
    script = tmp_path / "case.ifs"
    script.write_bytes(source if isinstance(source, bytes) else source.encode("utf-8"))
    return preview_catalog_script(script, kwargs.pop("movie", Movie(number=1)), **kwargs).movie


def result(tmp_path, expression, setup="", variables="s: string; i: integer;"):
    program = f"var {variables} begin {setup} SetField(fieldComments, {expression}); end."
    return run(tmp_path, program).comments


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        # Trim removes spaces only. FullTrim also removes tabs and line breaks.
        ("'[' + Trim('  a'#9' ') + ']'", "[a\t]"),
        ("'[' + FullTrim(#13#10#9' a '#9) + ']'", "[a]"),
        # The plain versions know the letters A to Z. The Ansi versions know accents.
        ("UpperCase('é a')", "é A"),
        ("LowerCase('É A')", "É a"),
        ("AnsiUpperCase('é a')", "É A"),
        ("AnsiLowerCase('É A')", "é a"),
        # A change of case never moves the later characters.
        ("AnsiUpperCase('straße')", "STRAßE"),
        ("IntToStr(Length(AnsiLowerCase('İx')))", "2"),
        ("AnsiUpFirstLetter('élan vital')", "Élan vital"),
        ("Copy('abcdef', 0, 2)", "ab"),
        ("Copy('abcdef', 3, 99)", "cdef"),
        ("Copy('abcdef', 3, -1)", ""),
        ("IntToStr(Pos('', 'abc'))", "0"),
        ("Replicate('ab', 3)", "aaa"),
        ("Left('abc', 2) + StrGet(s, 9)", "ab"),
        # Codes 128 to 255 are characters of the Windows code page.
        ("Chr(146) + #150 + IntToStr(Ord('’'))", "’–146"),
        ("#$41#66", "AB"),
    ],
)
def test_text_functions(tmp_path, expression, expected):
    assert result(tmp_path, expression) == expected


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("IntToStr(StrToInt(' 12', -1))", "12"),
        ("IntToStr(StrToInt('12 ', -1))", "-1"),
        ("IntToStr(StrToInt('1_2', -1))", "-1"),
        ("IntToStr(StrToInt('1.5', -1))", "-1"),
        ("IntToStr(StrToInt('$1F', -1))", "31"),
        ("IntToStr(StrToInt('0x1f', -1))", "31"),
        ("IntToStr(StrToInt('2147483648', -1))", "-1"),
        ("IntToStr(StrToInt('-2147483648', -1))", "-2147483648"),
        ("FloatToStr(StrToFloat('7.5'))", "7.5"),
        ("FloatToStr(StrToFloat('7,5'))", "0"),
        ("FloatToStr(StrToFloat('7.5 '))", "0"),
        ("FloatToStr(1.0e20)", "1E20"),
        ("FloatToStr(1.5e3)", "1500"),
        ("IntToStr(Round(2.5)) + IntToStr(Round(3.5))", "24"),
        ("IntToStr(Trunc(-2.7)) + IntToStr(Int(2.5))", "-23"),
        ("FloatToStr(Abs(-2)) + FloatToStr(Sqrt(9)) + FloatToStr(Cos(0))", "231"),
        ("IntToStr(2147483647 + 1)", "-2147483648"),
        ("IntToStr(-7 div 2) + IntToStr(-7 mod 2)", "-3-1"),
    ],
)
def test_number_functions(tmp_path, expression, expected):
    assert result(tmp_path, expression) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("a&nbsp;b", "a b"),
        ("&eacute;&#233;&#xE9;&#146;", "ééé’"),
        ("&lt;i&gt; &amp;amp;", "<i> &amp;"),
        ("x&unknown;y", "xy"),
        # These have no semicolon, so they are parts of an address and stay.
        ("?a=1&copy=2&lt", "?a=1&copy=2&lt"),
        ("Tom & Jerry; end", "Tom & Jerry; end"),
        ("&#1046;", "Ж"),
    ],
)
def test_html_decode(tmp_path, text, expected):
    setup = f"s := '{text}'; HTMLDecode(s);"
    assert result(tmp_path, "s", setup) == expected


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        # AMC evaluates both sides of "and" and "or".
        ("if False and Mark then i := 0; if True or Mark then SetField(fieldComments, s);", "xx"),
        ("try i := 1 div 0; except s := 'caught'; end; SetField(fieldComments, s);", "caught"),
        ("SetLength(s, 0); SetField(fieldComments, s + Later(2));", "4"),
        ("if not Assigned(List) then List := TStringList.Create; List.Free; "
         "if not Assigned(List) then SetField(fieldComments, 'freed');", "freed"),
        # A break outside a loop ends the routine.
        ("Stop; SetField(fieldComments, s); break; SetField(fieldComments, 'late');", "before"),
        ("SetSelected(False); if not IsSelected then SetField(fieldComments, 'no');", "no"),
    ],
)  # fmt: skip
def test_language(tmp_path, body, expected):
    program = (
        "var s: string; i: longint; List: TStringList; "
        "function Later(n: integer): string; forward; "
        "function Mark: boolean; begin s := s + 'x'; Result := True; end; "
        "procedure Stop; begin s := 'before'; if i = 0 then break; s := 'after'; end; "
        "function Later(n: integer): string; begin Result := IntToStr(n * 2); end; "
        f"begin {body} end."
    )
    assert run(tmp_path, program).comments == expected


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("a.CommaText := 'b,\"c d\",a'; s := a.CommaText;", 'b,"c d",a'),
        ("a.Add('b'); a.Add('A'); a.Sorted := True; a.Add('ab'); s := a.CommaText;", "A,ab,b"),
        ("a.Add('a'); a.Add('Z'); a.Sorted := True; a.CaseSensitive := True; "
         "a.Add('X'); b.Add('old'); b.Assign(a); a.Clear; b.Assign(b); s := b.CommaText;", "X,Z,a"),
        ("a.Add('10'); a.Add('9'); a.NaturalSort; s := a.CommaText;", "9,10"),
        ("a.Add('x'); a.Add('y'); a.Move(0, 1); b.AddStrings(a); "
         "if b.Equals(a) then s := b.CommaText;", "y,x"),
        ("a.CaseSensitive := True; a.Add('A'); s := IntToStr(a.IndexOf('a'));", "-1"),
        ("a.Delimiter := ';'; a.DelimitedText := 'a;b c'; s := IntToStr(a.Count);", "3"),
        ("a.DelimitedCSVText := 'a, \"b,c\",'; s := IntToStr(a.Count) + a.GetString(1);", "3b,c"),
        ("a.DelimitedAMCText := 'Ann (x, y), Bob'; s := IntToStr(a.Count) + a.GetString(0);",
         "2Ann (x, y)"),
        ("a.Add('Ann, B'); a.Add('Bob (c, d)'); s := a.DelimitedAMCText;", "Ann  B, Bob (c, d)"),
        ("a.SetText('1'#10'2'); s := IntToStr(a.Count);", "2"),
        ("a.Add('k=1'); a.SetValue('K', '2'); a.SetValue('n', '3'); s := a.CommaText;", "K=2,n=3"),
    ],
)  # fmt: skip
def test_string_lists(tmp_path, body, expected):
    program = (
        "var a, b: TStringListEx; s: string; begin a := TStringListEx.Create; "
        f"b := TStringListEx.Create; {body} SetField(fieldComments, s); end."
    )
    assert run(tmp_path, program).comments == expected


@pytest.mark.parametrize("kind", ["TStringList", "TStringListEx"])
def test_strict_delimiter_preserves_spaces_quotes_and_empty_fields(tmp_path, kind):
    program = f"""var a: {kind}; s: string; begin
      a := {kind}.Create;
      a.Delimiter := ';';
      if a.StrictDelimiter then Exit;
      a.StrictDelimiter := True;
      a.DelimitedText := ' Ann Lee ;"A;B";"C""D";;x'#9'y;';
      if a.StrictDelimiter and (a.Count = 6) and (a.GetString(3) = '') and
         (a.GetString(5) = '') then
        s := a.GetString(1) + '|' + a.GetString(2) + '|' + a.DelimitedText;
      a.StrictDelimiter := False;
      a.DelimitedText := 'Ann Lee;Bob';
      SetField(fieldComments, s + '|' + IntToStr(a.Count));
      a.Free;
    end."""
    assert run(tmp_path, program).comments == 'A;B|C"D| Ann Lee ;"A;B";"C""D";;x\ty;|3'


def test_strict_delimiter_enforces_list_limit(tmp_path):
    with pytest.raises(ValueError, match="list item limit"):
        run(
            tmp_path,
            "var a: TStringList; begin a := TStringList.Create; "
            "a.StrictDelimiter := True; a.DelimitedText := StringOfChar(',', 10000); end.",
        )


def test_xml_objects_can_be_changed_and_saved(tmp_path):
    program = """var x: TJvSimpleXml; e: TJvSimpleXmlElem; begin
      x := TJvSimpleXml.Create(nil);
      x.LoadFromString('<r><a k="1">one</a><b/></r>');
      e := x.Root.Items.Add('c'); e.Value := 'new & <old>'; e.Properties.Add('n', 'v');
      x.Root.Items.DeleteNamed('b');
      x.Root.Items.GetItem(0).Name := 'z';
      SetField(fieldTranslatedTitle, IntToStr(x.Root.GetChildIndex(e)) + e.Parent.Name);
      SetField(fieldComments, x.SaveToString);
    end."""
    movie = run(tmp_path, program)
    assert movie.translated_title == "1r"
    assert movie.comments.endswith('<r><z k="1">one</z><c n="v">new &amp; &lt;old&gt;</c></r>')


def test_pages_have_windows_line_breaks(tmp_path):
    tape = tmp_path / "tape.json"
    row = {"method": "GET", "url": "https://example.test/", "response": "a\nb\r\nc\rd"}
    tape.write_text(json.dumps([row]), encoding="utf-8")
    program = "begin SetField(fieldComments, GetPage('https://example.test/')); end."
    assert run(tmp_path, program, responses=tape).comments == "a\r\nb\r\nc\r\nd"


@pytest.mark.parametrize(
    ("language", "page", "word"),
    [("RU", "cp1251", "Режиссёр"), ("CZ", "cp1250", "Režisér"), ("EL", "cp1253", "Τίτλος"),
     ("TR", "cp1254", "Yönetmen ş"), ("HE", "cp1255", "במאי"), ("FR", "cp1252", "Réalisé œ")],
)  # fmt: skip
def test_script_text_uses_the_code_page_of_its_language(tmp_path, language, page, word):
    source = (
        f"(***\n[Infos]\nTitle=Case\nLanguage={language}\n[Options]\n{word}=1|0|0=no|1=yes\n***)\n"
        f"begin SetField(fieldComments, '{word}' + Chr({word[-1].encode(page)[0]}) "
        f"+ IntToStr(GetOption('{word}')) + IntToStr(Ord('{word[-1]}'))); end."
    )
    expected = f"{word}{word[-1]}1{word[-1].encode(page)[0]}"
    assert run(tmp_path, source.encode(page)).comments == expected
    if page != "cp1252":  # The same script saved as Unicode text is not changed twice.
        assert run(tmp_path, source).comments == expected
    assert code_page(source) == page


@pytest.mark.parametrize(
    ("language", "encoding", "title", "needle"),
    [
        ("CZ", "cp1250", "PŘÍBĚH", "pribeh"),
        ("RU", "cp1251", "РЕЖИССЁР", "режиссёр"),
        ("EL", "cp1253", "ΤΊΤΛΟΣ", "τίτλος"),
        ("TR", "cp1254", "ŞEHİR", "sehir"),
    ],
)
def test_ansi_search_preserves_positions_in_recorded_pages(
    tmp_path, language, encoding, title, needle
):
    recording = tmp_path / "page.json"
    page = f"İß {title} | {title}"
    row = {"method": "GET", "url": "https://example.test/films", "response": page}
    recording.write_text(json.dumps([row]), encoding="utf-8")
    program = f"""(***
[Infos]
Language={language}
***)
var page, title: string; first, last: integer;
begin
  page := GetPage('https://example.test/films');
  first := AnsiPosEx('{needle}', page, True, True);
  last := AnsiLastPosEx('{needle}', page, True, True);
  title := Copy(page, first, {len(title)});
  if AnsiCompare(title, '{needle}', True, True) = 0 then
    SetField(fieldComments, title + ':' + IntToStr(first) + ':' + IntToStr(last));
end."""
    movie = run(tmp_path, program.encode(encoding), responses=recording)
    assert movie.comments == f"{title}:4:{7 + len(title)}"


def test_script_text_written_as_raw_utf8_bytes_matches_the_decoded_page(tmp_path):
    source = "begin SetField(fieldComments, 'Año' + StringReplace('más', 'á', 'a')); end."
    raw = source.encode("utf-8").replace(b"end.", b"end. ")
    raw = raw.replace(b"begin", b"(* \xe9 *) begin")  # One byte that is not UTF-8.
    assert run(tmp_path, raw).comments == "Añomas"


def test_unicode_script_text_is_not_recoded():
    assert recode("Режиссёр", "cp1251") == "Режиссёр"


@pytest.mark.parametrize(
    ("field", "value", "expected"),
    [
        ("fieldYear", "1999", 1999), ("fieldYear", "1999 USA", None), ("fieldYear", "١٩٩٩", None),
        ("fieldRating", "8,7", 8.7), ("fieldRating", "nan", None), ("fieldRating", "1e999", None),
        ("fieldDate", "2004/3/9", "2004-03-09"), ("fieldDate", "31.12.2004", ""),
        ("fieldDate", "2004-02-30", ""),
    ],
)  # fmt: skip
def test_fields_convert_their_values(tmp_path, field, value, expected):
    movie = run(tmp_path, f"begin SetField({field}, '{value}'); end.")
    assert getattr(movie, field.removeprefix("field").lower()) == expected


@pytest.mark.parametrize(
    "source",
    [
        "begin while True do; end.",
        "begin repeat until False; end.",
        "begin while True do try s := IntToStr(1 div 0); except end; end.",
        "var i: integer; begin for i := 1 to 2000000000 do; end.",
        "begin while True do Sleep(1); end.",
        "function f(n: integer): integer; begin Result := f(n); end; begin f(1); end.",
        "function f(n: integer): integer; begin try Result := f(n); except Result := f(n); end; end; begin f(1); end.",
        "var s: string; begin s := 'x'; while True do s := s + s; end.",
        "var s: string; begin SetLength(s, 2000000000); end.",
        "var s: string; begin s := StringOfChar('x', 2000000000); end.",
        "var a: TStringList; begin a := TStringList.Create; while True do a.Add('x'); end.",
        "var a: TStringList; begin a := TStringList.Create; a.Sorted := True; "
        "while True do a.Add('x'); end.",
        "var a: TStringList; begin a := TStringList.Create; a.Add('x'); "
        "while True do a.AddStrings(a); end.",
        "begin while True do ShowInformation('again'); end.",
        "begin RegExprSetExec('(a+)+$', StringOfChar('a', 5000) + 'b'); "
        "while True do RegExprExecNext; end.",
        "begin SetField(fieldComments, 'a' - 1); end.",
        "begin SetField(fieldComments, Copy(1, 'a', nil)); end.",
        "begin Launch('calc.exe', ''); end.",
        "begin " + "(" * 20_000 + "1" + ")" * 20_000 + " end.",
        "begin " + "begin " * 5_000 + "end " * 5_000 + " end.",
    ],
)  # fmt: skip
def test_hostile_scripts_stop_with_a_readable_error(tmp_path, source):
    movie = Movie(number=1, title="Kept")
    before = movie.to_dict()
    with pytest.raises(ValueError) as error:
        run(tmp_path, source, movie=movie)
    assert str(error.value) and movie.to_dict() == before


@pytest.mark.parametrize("pattern", ["(((", "a{99999,}", "[z-a]", "(?<n>a)\\\\k<n>", "*"])
def test_strange_regular_expressions_do_not_match(tmp_path, pattern):
    setup = f"if RegExprSetExec('{pattern}', 'a') then s := 'match' else s := 'none';"
    try:
        assert result(tmp_path, "s", setup) == "none"
    except ValueError as error:
        assert "regular expression" in str(error).lower()


def fake_reply(payload=b"ok", content_type="text/html", cookies=()):
    headers = Message()
    headers["Content-Type"] = content_type
    for cookie in cookies:
        headers["Set-Cookie"] = cookie
    reply = BytesIO(payload)
    reply.headers = headers
    return reply


def live(tmp_path, monkeypatch, body, replies, hosts=("one.test", "two.test")):
    """Run a script with approved hosts and a stand-in for the network."""
    sent = []
    real_init = ScriptWeb.__init__

    def prepare(self, approved):
        real_init(self, approved)

        def answer(request, *, timeout):
            assert timeout <= 8
            sent.append(request)
            return replies.pop(0)

        self.opener = type("Opener", (), {"open": staticmethod(answer)})()

    monkeypatch.setattr(ScriptWeb, "__init__", prepare)
    movie = run(tmp_path, f"begin {body} end.", web_hosts=hosts)
    return movie, sent


def test_live_requests_carry_referer_headers_and_host_cookies(tmp_path, monkeypatch):
    movie, sent = live(
        tmp_path,
        monkeypatch,
        "GetPage5('https://one.test/a', 'https://one.test/', 'lang=en; x=1', '*/*', "
        "'accept=application/json'#13#10'X-Api-Key: k'); "
        "GetPage('https://two.test/'); "
        "SetField(fieldComments, PostPage2('https://one.test/b', 'q=1', "
        "'application/x-www-form-urlencoded', 'https://one.test/a', False, False));",
        [fake_reply(cookies=["sid=7; Path=/; Domain=two.test"]), fake_reply(), fake_reply(b"end")],
    )
    assert movie.comments == "end"
    first, second, third = sent
    assert first.get_header("Referer") == "https://one.test/"
    assert first.get_header("Accept") == "application/json"
    assert first.get_header("X-api-key") == "k"
    assert first.get_header("Cookie") == "lang=en; x=1"
    assert second.get_header("Cookie") is None  # A cookie returns only to its own host.
    assert third.get_header("Cookie") == "lang=en; x=1; sid=7"
    assert third.data == b"q=1"


@pytest.mark.parametrize(
    "call",
    [
        "GetPage5('https://one.test/', '', '', '', 'Host=evil.test')",
        "GetPage5('https://one.test/', '', '', '', 'Transfer-Encoding: chunked')",
        "GetPage5('https://one.test/', '', '', '', 'Proxy-Authorization: x')",
        "GetPage5('https://one.test/', '', '', '', 'no separator')",
        "GetPage5('https://one.test/', '', '', '', 'X=' + StringOfChar('a', 5000))",
        "GetPage2('https://one.test/', 'https://one.test/'#13#10'Host: evil.test')",
        "GetPage2('https://other.test/', 'https://one.test/')",
        "GetPicture2('https://other.test/a.png', 'https://one.test/')",
        "PostPage2('https://one.test/', 'a', 'text/html', '', False, False)",
    ],
)
def test_live_requests_refuse_unsafe_headers_and_hosts(tmp_path, monkeypatch, call):
    with pytest.raises(ValueError):
        live(tmp_path, monkeypatch, f"{call};", [])


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ('<meta charset="windows-1250">Režie'.encode("cp1250"), "Režie"),
        ('<?xml version="1.0" encoding="iso-8859-7"?>Τίτλος'.encode("iso-8859-7"), "Τίτλος"),
        ("Режиссёр".encode("cp1251"), "Режиссёр"),
        ("Режиссёр".encode(), "Режиссёр"),
    ],
)
def test_live_pages_use_the_declared_or_script_code_page(monkeypatch, payload, expected):
    web = ScriptWeb(("one.test",))
    web.code_page = "cp1251"
    monkeypatch.setattr(web.opener, "open", lambda *args, **kwargs: fake_reply(payload))
    assert web.request("GET", "https://one.test/", "", "").endswith(expected)


def test_a_slow_live_reply_ends(monkeypatch):
    from amc import script_web

    clock = iter(range(0, 1000, 10))
    monkeypatch.setattr(script_web.time, "monotonic", lambda: next(clock))
    web = ScriptWeb(("one.test",))
    reply = fake_reply(b"x" * 1000)
    reply.read1 = lambda _size: b"x"
    monkeypatch.setattr(web.opener, "open", lambda *args, **kwargs: reply)
    with pytest.raises(ValueError, match="took too long"):
        web.request("GET", "https://one.test/", "", "")


def test_field_captions_and_tags_follow_main_form_and_fields_unit(tmp_path):
    # main.dfm and fields.pas have separate display names and stable tags.
    for prefix, labels in [
        (
            "",
            (
                "Number|Checked|Color Tag|Media Label|Media Type|Source|Date Added|Borrower|"
                "Date Watched|My Rating|Rating|Original Title|Translated Title|Formatted Title|"
                "Director|Producer|Writer|Composer|Actors|Country|Year|Length|Category|Certification|"
                "URL|Description|Comments|File Path|Video Format|Video Bitrate|Audio Format|"
                "Audio Bitrate|Resolution|Frame Rate|Languages|Subtitles|Files Sizes|"
                "Number of disks|Picture status|Number of extras|"
            ),
        ),
        (
            "Extra",
            "Number|Checked|Tag|Title|Category|URL|Description|Comments|Created by|Picture status|",
        ),
    ]:
        setup = (
            f"s := Get{prefix}FieldName(-1); "
            f"for i := 0 to Get{prefix}FieldCount - 1 do "
            f"s := s + Get{prefix}FieldName(i) + '|'; "
        )
        assert result(tmp_path, f"s + Get{prefix}FieldName(Get{prefix}FieldCount)", setup) == labels
    assert result(
        tmp_path,
        "GetFieldTag(fDate) + GetFieldTag(fUserRating) + "
        "GetFieldTag(fPictureStatus) + GetFieldTag(fNbExtras) + GetExtraFieldTag(eCreatedBy)",
    ) == ("DateUserRatingPictureStatusNbExtrasECreatedBy")
    movie = run(
        tmp_path,
        "begin SetField(fComments, GetField(fRating) + '/' + GetFieldLS(fUserRating)); end.",
        movie=Movie(number=1, rating=9, user_rating=6.5),
    )
    assert movie.comments == "9.0/6.5"


def test_static_empty_assignment_releases_key_and_batch_selection_resets(tmp_path):
    from amc.script_runtime import ScriptSession

    program = """begin
      if IsSelected then SetField(fComments, GetStatic('seen') + IntToStr(GetIteration));
      SetSelected(False);
      SetStatic('SEEN', '');
      SetStatic('Other', 'keep');
    end."""
    state = {"Seen": "before"}
    session = ScriptSession()
    for i, expected in enumerate(("before0", "1")):
        movie = run(
            tmp_path, program, session=session, iteration=i, iteration_count=2, batch_static=state
        )
        assert movie.comments == expected
        assert state == {"other": "keep"}


def test_load_media_only_reads_approved_virtual_file_info(tmp_path):
    real = tmp_path / "host.mkv"
    real.write_bytes(b"not selected")
    program = r"""var s: string; begin
      s := GetMediaInfo(mediaName);
      if LoadMedia('C:\Films\Example.2020.MKV') then
        s := s + GetMediaInfo(mediaPathNameExt) + '|' + GetMediaInfoLS(mediaFolderFiltered)
         + '|' + GetMediaInfo(mediaName) + '|' + GetMediaInfo(mediaExtWithoutDot)
         + '|' + GetMediaInfo(mediaSize) + '|' + GetMediaInfo(mediaDisks)
         + GetMediaInfo(mediaVolumeLabel) + GetMediaInfo(mediaVideoCodec) + GetMediaInfo(28);
      if not LoadMedia(GetField(fFilePath)) then
        SetField(fComments, s + GetMediaInfo(mediaName));
    end."""
    movie = run(
        tmp_path,
        program,
        movie=Movie(number=1, file_path=str(real)),
        file_inputs={"c:/films/example.2020.mkv": b"x" * (1024 * 1024 + 8)},
    )
    assert movie.comments == r"C:\Films\Example.2020.mkv|Films|Example.2020|mkv|1|1"
