# Compatibility fixtures

Each fixture set lives in its own directory with a `manifest.json`. Binary and
exported files must never be committed without a manifest and a redistribution
decision. Run `python tools/validate_fixtures.py --require-manifests` when genuine
fixtures are available; the canonical check validates every manifest currently
present without requiring one so external/private fixture sets remain usable.

## Reference catalog coverage

| AMC producer | Registered reference catalogs | Scope |
| --- | --- | --- |
| 3.5.1 | [Bundled populated demo](native-sample-catalog/manifest.json) | Genuine native 3.5 import evidence. |
| 4.1.x | [Empty and one-movie catalogs](native-empty-one-movie/manifest.json) | Genuine native 4.1 format evidence. The exact producer patch build was not independently confirmed. |
| 4.2.0 | [Bundled populated demo](native-sample-catalog/manifest.json) | Genuine native 4.2 import, embedded pictures, and custom-field evidence. |
| 4.2.3.2 beta | [Empty and one movie](amc-4.2.3-beta/manifest.json), [expanded interchange](amc-4.2.3-expanded/manifest.json), [custom values](amc-4.2.3-custom-values/manifest.json), [remaining types](amc-4.2.3-remaining-types/manifest.json) | First-release native export reference on Windows-1252. Covers both empty and populated catalogs. |

Run these commands from the repository root to verify the retained bytes and
the declared native contents against the current checkout.

```text
python tools/validate_fixtures.py --require-manifests
python tools/verify_fixtures.py --require-expectations
```

Source-derived older formats and synthetic fixtures provide additional parser
coverage. See the [compatibility matrix](../../docs/compatibility.md) for the
limits of build and locale claims.

A manifest has this shape:

```json
{
  "id": "amc-4.2.3.2-empty",
  "origin": "upstream-generated",
  "format": "AMC native 4.2",
  "producer": "Ant Movie Catalog",
  "producer_version": "4.2.3.2",
  "created_at": "2026-08-12T00:00:00Z",
  "creation_steps": "Launch AMC 4.2.3.2 and save a new empty catalog.",
  "provenance": "Created by ... on ... from installer digest ...",
  "redistribution": "allowed",
  "expected_contents": "Empty catalog with default catalog properties.",
  "files": [
    {"path": "empty.amc", "sha256": "<64 lowercase hexadecimal characters>"},
    {"path": "empty.xml", "sha256": "<64 lowercase hexadecimal characters>"}
  ],
  "verification": [
    {
      "path": "empty.amc",
      "format": "amc-native",
      "header": " AMC_4.2 Ant Movie Catalog 4.2.x   antp/soulsnake    www.antp.be ",
      "version": "4.2",
      "movies": 0,
      "metadata": {"owner": "", "description": ""},
      "movie_fields": []
    }
  ]
}
```

`origin` is `upstream-generated`, `synthetic`, or `mutated`. Redistribution is
`allowed`, `not-allowed`, or `unknown`; upstream-generated files cannot remain
`unknown`. Paths are relative to the manifest directory and cannot escape it.
For corrupt fixtures, describe the exact mutation in `creation_steps` and use
`origin: mutated`.

`verification` is optional while private fixture sets are being assembled. Each
entry names a file already covered by `files` and records independently known facts
that `python tools/verify_fixtures.py` checks by identifying and fully parsing the
native catalog. `header` records all 65 header bytes exactly rather than accepting a
version inferred from the filename. Optional scalar `metadata` and indexed `movie_fields` expectations
also cross-check the native-to-JSON model conversion without storing a redundant
generated JSON fixture. Use `--require-expectations` when auditing a supplied set.

## AMC 4.2.3.2 fixture capture and reopen test

Use an isolated working folder and record the executable's file version and
SHA-256, the Windows locale and ANSI code page, and the date of the run.
Create two catalogs directly in AMC:

1. Save a new empty catalog as `empty.amc`. Use **Save As** to save the same
   catalog as `empty.xml`.
2. Create a one-movie catalog with original title `Café Test`, year `2001`,
   length `95`, and rating `7.5`. Record the assigned movie number and the
   values AMC displays after saving. Save it as `one-movie.amc` and use
   **Save As** for `one-movie.xml`.

Check that each pair describes the same catalog before registering the files.
Record the ANSI code page used for the native files, calculate the SHA-256 of
all four files, and use the manifest above to record provenance and
redistribution. On a code page that cannot represent the proposed title,
choose a different non-ASCII title and record it verbatim.

Keep the cross-application test inputs separate from these AMC-produced
fixtures. To prepare a populated Python-written input from the registered
sample, use a fresh working catalog:

```console
amc --catalog reopen-check.json import tests/fixtures/native-sample-catalog/Sample_4.2.0.amc
amc --catalog reopen-check.json export-amc python-written-populated.amc
amc inspect --json python-written-populated.amc
```

Open the Python-written file in AMC. Check the movie count, a sample movie's
title and numeric fields, its embedded poster, a List custom field, and a
supplementary record. Record any load warning. Save the catalog under a new
native filename, close it, reopen that copy in AMC, and repeat the checks.
Keep the original Python-written file for comparison. Record the producer
build, input and resaved-file hashes, and any values that changed. Repeat
with empty and one-movie inputs before claiming coverage for those cases.

### Driving the AMC window on Windows

Use Microsoft's portable [WinApp CLI](https://github.com/microsoft/WinAppCli/releases)
and verify the downloaded archive against its published SHA-256. Run AMC
normally on the active desktop. The portable beta accepts the input catalog
as its first argument and `/prefs` followed by a separate preferences file.
An isolated preferences file with
`<AntMovieCatalog><Settings><Options><Language File="English"/></Options></Settings></AntMovieCatalog>`
skips the initial language picker.

```powershell
$env:WINAPP_CLI_TELEMETRY_OPTOUT = '1'
winapp ui list-windows -a MovieCatalog
winapp ui inspect -w $mainWindow --depth 8
winapp ui click $fileMenu -w $mainWindow
winapp ui inspect -w $mainWindow --depth 8
winapp ui click $saveAs -w $mainWindow
winapp ui list-windows -a MovieCatalog
winapp ui inspect -w $saveDialog --depth 8
winapp ui set-value $filenameField $destination -w $saveDialog
winapp ui click $saveButton -w $saveDialog
```

Set `$mainWindow` to the visible `TMainWindow` handle for the catalog. AMC
also exposes a zero-size `TApplication` owner window. Use the same process
ID to identify the Save As dialog, and use fresh selectors from each
inspection for the menu items and dialog controls. Set `$destination` to a
new absolute `.amc` path. Confirm the file exists, then launch a fresh AMC
instance with that path and compare both files. Window handles and selectors
can change on each launch.

### Windows observations from December 7, 2026

The [empty and one-movie fixture pairs](amc-4.2.3-beta/manifest.json) passed
native and XML parsing. Separately, the published AMC 4.2.3.2 beta executable
opened the three Python-written native inputs on Windows. The application
title showed each catalog filename and the process responded after opening.
A later desktop capture of the populated catalog showed seven rows, all
seven checked and visible, including The Matrix, Lethal Weapon 4, Memento,
and Jurassic Park. The file hashes were:

| Catalog | SHA-256 |
| --- | --- |
| Empty | `4628da6d380a5acf230f0776525a0b8b28a455a79886f7854f659fc690f40e99` |
| One movie | `2e36ddef055c13fb11ace2b7a9c33b21d66cd648a7221c5ae3ffc219d9a26547` |
| Seven movies | `955db21345a712e280e2d4b5a7f721359425e285bec9bba698a2de2c9d143bb5` |

The Windows-1252 `Café Test` case also passed a save-and-reopen check. AMC
4.2.3.2 beta opened the Python-written file, the project owner saved a
separate native copy in AMC, and a fresh instance of the same beta opened
that copy. The input and AMC-saved copy were both 270 bytes, with identical
SHA-256 `17d0567429098ffe41b321835b5eb78c30eff3be6f09327a77e422f074e3e86b`.
Parsing the saved copy confirmed movie 63, original title `Café Test`, year
2001, length 95 minutes, and rating 7.5.

AMC 4.2.3.2 beta also saved and reopened the empty and seven-movie inputs.
Microsoft WinApp CLI 0.8.0 found each visible Delphi `TMainWindow` and its
separate `TApplication` owner window. The visible form's handle gave access
to the File menu and Save As dialog. AMC saved a separate native copy of each
input, and fresh beta instances opened both copies. Each saved copy matched
its input byte for byte, using the empty and seven-movie hashes above.
Python also confirmed identical catalog properties, movie data, and
supplementary records. The reopened copy displayed all seven movies. Selecting
The Matrix showed year 1999, length 136 minutes, rating 8.0, its embedded
poster, and supplementary image thumbnails. The Custom Fields tab showed
the List value `Amazing` and the Integer value `10`.

### XML interchange observations

On the en-GB Windows machine with ANSI code page 1252, AMC 4.2.3.2 beta
opened the Python UTF-8 XML output for movie 63 but displayed its original
title as `CafÃ© Test`. The year, length, and rating were correct. A fresh export using
`export-xml --encoding windows-1252` displayed `Café Test` correctly in
both the AMC movie list and Original Title field.

AMC saved the seven-movie catalog as Windows-1252 XML. The export contained
eight custom-field definitions, five list choices, and 41 supplementary
`Extra` elements. The seven movie poster references resolved to files in the
exported `.xml_pics` subfolder and matched the native embedded posters
byte for byte. Python loaded all seven movies and matched
their numbers, original titles, years, lengths, and ratings against the
native input. Display titles, dates, pictures, and extras differed in the
two Python models and require a field-level interchange review.

The XML reader initially discarded the contents of per-movie
`CustomFields` and `Extras` elements. The corrected XML-to-JSON-to-XML
round trip preserved all custom-field attributes and all 41 ordered
supplementary records in the seven-movie export. Date Added now agrees between the native and XML exports for the one-movie
fixture and the seven-movie sample. AMC 4.2.3.2 beta also displayed an edited
date of 2026-12-08 from a Python-written native file. Remaining differences
include displayed titles and image representation. Date Watched matched
across all seven movies, including the six unset values. AMC displayed a
Python-written watched date of 2014-04-13 in a native test file.

The native sample stores original and translated titles rather than a
formatted title. The upstream XML export supplies `FormattedTitle` as a
display value. Python retains that explicit XML value. Its default AMC
HTML template fallback matched all seven titles from the native sample.
Other AMC display preferences, including prefixes and title templates,
were outside that comparison.

### Expanded native and XML pair

The [expanded AMC 4.2.3.2 fixture](amc-4.2.3-expanded/manifest.json)
uses two fictitious movies and original test images. AMC produced the native
and XML files and named their relative poster and supplementary-image
sidecars. Tests relocate the fixture set, compare the modeled movie fields,
check the formatted title and List choices, and compare the linked image
bytes. They also verify each format's round trip through JSON.

AMC displayed the Python-written native and Windows-1252 XML copies,
including the accented title, translated title, both dates and ratings,
the linked poster, and the supplementary thumbnail. AMC requires the
`Picture`, `Description`, and `Comments` attributes on each movie for this
XML import path. Earlier Python output placed those values in child
elements, and AMC left the corresponding fields empty. The corrected CLI
output displayed all three.

AMC saved and reopened both expanded Python-written formats. The resaved
movies matched the input fields, custom values, and supplementary records.
Image comparisons resolved each file's links before comparing bytes, so
AMC-generated sidecar renames did not count as data changes.

The same expanded fixture includes AMC's Windows-1252, semicolon-separated
CSV for both rows. It exports all columns with header names and double
quotes, with picture copying off. The regression test checks the accented
title, both ratings, the watched date, and flat custom and supplementary
columns. The CSV stores picture status as descriptive text and lacks the
native and XML links and structured record boundaries.

### Integer, Real, String and URL custom values

The [remaining-types pair](amc-4.2.3-remaining-types/manifest.json) was saved by
AMC 4.2.3.2 beta. It has a populated row and an unset row. Tests verify the
ordered definitions, a negative integer, a fractional value, an accented
string with an ampersand, and a URL in both conversion directions. AMC saved
and reopened the Python-generated native catalog, and the saved file matched
the input bytes exactly.

### Native encoding and corrupt-input cases

The genuine 4.2.3.2 beta catalog contains accented Windows-1252 text.
The native tests generate corrupt cases from its single-movie file and check
the reported byte offsets. They also build synthetic Windows-1250 and UTF-8
files and verify byte-identical Python/JSON round trips with explicit codecs.
Upstream AMC acceptance remains verified for Windows-1252.

The native writer regression discovers format 4.2 `amc-native` entries
marked `upstream-generated` or `synthetic` in the fixture manifests.
The suite currently covers eight genuine native files and one synthetic
native file. Each entry
must produce byte-identical native output after import through JSON with
the default Windows-1252 codec. This check runs without the Delphi app.
The independent AMC open/save/reopen evidence is recorded above.
