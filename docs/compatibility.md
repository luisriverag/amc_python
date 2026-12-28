# Compatibility matrix

Statuses: **unsupported**, **investigating**, **prototype**, **partial**, **verified**,
or **intentionally omitted**. A prototype has local behavior but no upstream
evidence. “Verified” for an upstream format requires an upstream-generated fixture
and a documented cross-application test; synthetic tests alone qualify only as
partial. “Verified (internal only)” applies solely to Python-owned contracts.

| Capability | Status | Evidence | Next action |
|---|---|---|---|
| Internal JSON v1 read/write | verified (internal only) | Format specification, semantic round trip, strict envelope/row validation, duplicate-key rejection, finite JSON enforcement, and tolerance of a leading UTF-8 BOM on read | Add an explicit version-migration framework before a v2 format is needed |
| Atomic output replacement | partial | JSON, CSV, and XML serialization failures plus an injected replacement failure; every atomic writer in the package (JSON/CSV/XML/HTML saves, catalog copy, picture export, TSV loan-history export, GUI preferences, and script settings) now fsyncs its destination directory entry after replacement, not just the file contents, matching the native `.amc` writer; a denied parent-directory creation or temp-file creation now has injected-failure tests for every `storage.py` writer, `copy_catalog`, and the native writer, confirming an unwrapped `PermissionError`/`OSError` and an untouched destination | Test concurrency |
| Native `.amc` read | partial | Source-derived 1.0–4.2 parser with configurable budgets. See the [native format reference](data-formats/native-amc.md) for header, framing, encoding and picture details. Registered 3.5/4.1/4.2 native fixtures cover empty and populated catalogs. AMC 4.2.3.2 pairs check native/XML agreement on movie counts and selected fields. Modern native Date Added and 4.2 Date Watched values map to ISO dates while retaining the stored numbers. Source-derived 2.1 and 3.0 tests also cover legacy day-number conversion and the 2.1 unset sentinel. The genuine one-movie fixture matches its XML date. Genuine 4.2 mutation tests verify corrupt-record offsets. Synthetic Windows-1250 and UTF-8 cases verify explicit-codec Python/JSON round trips. See the [fixture guide](../tests/fixtures/README.md) and audit findings 34–39 for the earlier fixes. | Expand genuine version, locale, linked-picture, and field coverage |
| Non-destructive inspection/validation | partial | JSON/XML/CSV inspection plus source-derived native 1.0–4.2 header probe; CLI-configurable `--max-input-bytes` rejects an oversized file before JSON/native parsing starts | Validate native records after genuine fixtures exist |
| Native `.amc` write | partial | AMC 4.2 export with atomic replacement and backup, verified on Windows-1252. AMC 4.2.3.2 beta saved and reopened empty, Windows-1252 one-movie, and seven-movie Python-written inputs with byte-identical results. The populated check displayed the poster, List custom field, and supplementary thumbnails. The writer encodes ISO date fields and preserves raw out-of-range watched dates through native/JSON round trips. See the [Windows evidence](../tests/fixtures/README.md#amc-4232-fixture-capture-and-reopen-test). | Expand fields, code pages, and producer builds before widening the compatibility claim |
| AMC XML read | partial | Registered 4.2.3.2 XML pairs cover empty, one-movie, and expanded Windows-1252 catalogs with relative poster and supplementary image paths. A genuine local seven-movie export matched native scalar values and retained custom fields and all 41 supplementary records through XML-to-JSON-to-XML. | Verify other custom-field types and non-default title preferences |
| AMC XML write | partial | UTF-8 is the default. AMC 4.2.3.2 beta misread its accented title and displayed it correctly from `--encoding windows-1252` output. The writer preserves per-movie `CustomFields` and `Extras` across XML and JSON. AMC displayed linked posters, descriptions, and comments from the expanded Python XML export. `FormattedTitle` is always written: an explicit `movie.title` is used if present; otherwise it is synthesised from `original_title`/`translated_title` using AMC's own DLL-mode formula ("original (translated)" when both are set, whichever is non-empty when only one is set). This matches the genuine AMC 4.2.3.2 expanded fixture and passes for all three synthesis cases. | Verify richer Python-written XML in AMC and test additional code pages |
| Native and XML conversion | partial | Genuine AMC 4.2.3.2 fixtures cover ordered List choices, selected values, catalog settings, linked supplementary records, and populated and unset Boolean, Date, Integer, Real, String, Text and URL fields. AMC opened, saved and reopened the Python-written native file for Integer, Real, String and URL with identical bytes. AMC displayed linked posters and supplementary images, including extracted PNG, JPEG, BMP and GIF sidecars from CLI exports. | Extend Windows verification to other code pages if the release claims them |
| CSV read/write | partial | The genuine AMC 4.2.3.2 Windows-1252 semicolon export imports without options, because the encoding and separator are recognized. Unknown columns remain flat extras. AMC 4.2.3.2 imported two Python rows using the opt-in AMC headers, Windows-1252 and semicolon dialect. The default UTF-8 spreadsheet export displayed an incorrect accent in AMC on the tested Windows setup. | Test additional locales and delimiters |
| HTML export | prototype | Atomic escaped table export with bounded document templates and all modeled scalar fields in row templates (AMC Python's own `{{MOVIES}}` syntax); separately, `export-html-template`/`amc.html_template` renders upstream's own `$$TAG_NAME` template syntax (general/item/rating/picture/custom-field tags, the `$$ITEM_BEGIN`/`$$ITEM_END` repeat loop) against real templates a user already has for AMC's HTML export, validated locally against a genuine AMC 4.2.2 export and its own real full/individual templates (a large real catalog, not committed to the repository); the desktop **Export** action offers this template style as an alternative to the default table export when an `.html` destination is chosen | Characterize and implement the `$$ITEM_EXTRA_*` supplementary-record loop, upstream picture/rating-icon file copying, and multi-document export; cross-check tag values against genuine upstream-rendered output |
| Unknown XML fields | partial | Scalar values round trip. The known per-movie `CustomFields` and `Extras` sections retain their attributes and ordered children. The genuine custom-values fixture verifies that literal line breaks in AMC format 42 custom-field attributes survive XML import and conversion to native AMC. | Extend preservation to arbitrary repeated, attributed, or nested elements |
| Pictures | investigating | Service/CLI can link, byte/pixel-bound validate/embed, crop, clear, and atomically export movie pictures, including atomic batch clearing and batch set with per-movie crop rectangles (one distinct picture and crop per movie, or one shared picture/crop across several movies) from the CLI (`picture-clear`, `picture-set-many --crop`/`--crop-for`) and the desktop **Set Pictures**/**Assign Pictures**/**Clear Pictures** toolbar actions; the desktop edit dialog and each **Assign Pictures** row offer interactive drag-to-select cropping (`crop_box_from_canvas`/`crop_image_bytes`) instead of numeric coordinates; native read/write retains embedded bytes in JSON; synthetic service/CLI/GUI/native tests | Verify external-path resolution, crop/conversion behavior, and embedded/link semantics with genuine upstream fixtures |
| Catalog metadata | investigating | Native/XML properties retained in validated, deep-copied JSON metadata; explicit error/keep/replace/namespace merge policies | Cross-check policies with genuine fixtures and define typed long-term models |
| External collection imports | prototype | [Mapping and limitations](workflows.md#import-from-another-application) for DVD Profiler, GCstar, Kodi, Letterboxd, IMDb lists, Movie Collector and Jellyfin. Tests for [XML](../tests/unit/test_import_programs.py), [CSV](../tests/unit/test_import_csv_programs.py), [whole imports](../tests/integration/test_import_from_programs.py) and [Jellyfin](../tests/integration/test_jellyfin_server.py) use invented files and a simulated HTTPS server. No real export was tested. Values without a field are kept or named in the review. | Verify real exports and an authorized Jellyfin server before expanding support claims. |
| Catalog merging | partial | Movie-number `error`/`skip`/`replace`/`renumber` and metadata `error`/`keep`/`replace`/`namespace` policies are available in the model and CLI | Verify policies with genuine interchange fixtures |
| Custom-field definitions | investigating | Native and XML definitions retained in JSON metadata; every native value is additionally retained as an ordered tag/value list so duplicates and reserved-key collisions survive | Cross-check genuine fixtures and typed-value behavior |
| AMC Pascal scripts | partial | The runtime loads updated `.ifs` files and companion `.pas` units from disk. The desktop and browser updaters can install missing publisher units per revision. Offline tests cover AnimeNfo, BDFCI, 365dni.cz and simulated IMDb actor Extras. The [development CLI](cli.md#script-file-inputs-and-exports) supports selected XML and text inputs and reviewed ZIP exports with text, XML and artwork. The desktop and web script managers accept the same file choices. Variables carry across a batch, and scripts can propose movie numbers, checked state and color tags. Launching programs and changing original files are refused. | Compare outcomes with original AMC and verify live providers. See the [full script compatibility plan](ROADMAP.md#full-script-compatibility). |
| Media analysis | prototype | Portable file facts and dependency-free PCM WAV, FLAC, AIFF/AIFF-C, MP3, MP4/M4A/MOV, and OGG Vorbis duration/audio data can create movie entries; MP3 duration/bitrate is computed from the first MPEG audio frame header and file size (exact for CBR files, approximate for VBR files without a parsed Xing/VBRI header); MP4 duration comes from the `moov/mvhd` box, OGG from the Vorbis identification header plus the stream's last granule position, both with only a whole-file average bitrate (no per-codec bitrate field at this level) — all documented limitations, none upstream-verified; `.mp4`/`.m4v`/`.mov` populate `video_format`/`video_bitrate` rather than the audio fields; `movie_from_media` converts the detected duration to whole minutes for `Movie.length`, matching upstream's own documented unit for that field (`options_en.html`) and every other place this port already treats it as minutes — previously an unconverted-seconds bug affected every format since D0 (see `docs/PORT_AUDIT.md` finding 32); for MP4/MOV/M4V, `_inspect_mp4_video` additionally parses the first video track's `tkhd` for `MediaInfo.resolution` (e.g. `"1920x1080"`), derives `MediaInfo.framerate` from `mdhd` and `stts`, and reads the codec FourCC from `stsd`; these three fields (`resolution`, `framerate`, and codec) are not populated for WAV, FLAC, AIFF, MP3, or OGG | Optional local FFprobe inspection is available for new movies. Verify track mapping, absent tools and non-MP4 examples. |
| Loans | prototype | Source-derived atomic single/multi-movie transitions with opt-in case-insensitive media-label and retained-native-number grouping, validated JSON-retained history, managed/active borrower lists, and atomic source-shaped TSV export; synthetic service/CLI/GUI tests | Verify grouping and TSV encoding/consumer behavior with upstream AMC |
| CLI CRUD | partial | In-process function tests, explicit import policies, shared application services for failure-atomic mutations, exports, and validated backup/restore, read-only protection for older native/XML/CSV interchange paths, plus an installed empty-list JSON contract | Expand installed end-to-end command behavior contracts |
| Desktop GUI | partial | [Desktop guide](gui.md), [collection workflows](workflows.md) and [UI audit](ui-ux-audit.md) cover editing, search, layouts, templates, loan and picture tools, desktop imports, recovery, workspaces and automated display checks. | Complete installed keyboard, screen-reader, scaling and original-workflow comparisons. |
| Web interface (Python extension) | partial | [Web guide](web.md) and [browser checks](ui-ux-audit.md) cover read-only browsing, private access, editor and reader sessions, import, editing, loans, pictures, Extras, scripts, REST API v1 and browser installation. | Verify session isolation, background script workflows, narrow layouts and screen readers. |
| Display and editor preferences | partial | [Original AMC comparison](web-preferences-audit.md), [numeric ordering](web-natural-order.md), [picture processing](web-picture-settings.md) and [browser transfer](web-preferences.md#transfer-settings). Transfer is limited to compatible browser display controls. | Check physical touch devices, assistive technology and system notification delivery across browsers. |
| Localization | partial | [Translations](../src/amc/translations.py) cover the desktop windows, every web page and common errors in Spanish and French. [Web tests](../tests/integration/test_web_languages.py) open each page in both languages. Original Delphi language files are outside scope. | Translate the rare technical messages and the guides. Ask native speakers to review the texts. |
| Desktop Access import | partial | [MDB Tools](desktop-import.md) reads local MDB and ACCDB tables into a temporary text snapshot. Query review uses checked SQLite syntax. | Compare date and number conversions against the original. Binary columns and Access-specific SQL are outside this workflow. |
| Printing/reports | partial | HTML templates, printable reports and single-movie editing are available. See the [desktop guide](gui.md). Windows users can launch a trusted original AMCReport designer. Browser printing still uses HTML. | Verify catalog-wide editing, page setup, scope, picture paths and printed output. |

Native/JSON retains duplicate custom tags and their values in definition
order. XML/JSON retains custom-field sections and their attributes. Exporting
to native matches repeated XML values to definitions in order when counts
agree, and reports unmatched, undefined, or nested custom-field data.
Exporting native duplicate values to AMC XML raises an error because those
values cannot share a single attribute name. These errors leave existing
export destinations intact.

XML catalog settings survive export even when there are no custom-field
definitions. Column and GUI settings can cross into native 4.2. XML
`OtherProperties` stays in XML/JSON because native 4.2 has no corresponding
field. Defined movie-level custom attributes can cross into native as a
fallback when the dedicated XML custom section has no value for that tag.

XML, native and JSON also retain free-form frame-rate text such as
`24000/1001` and multi-part sizes such as `698+696`. A decimal-comma frame
rate remains available as a number and exports with its original spelling
while unchanged. Explicit numeric changes take precedence on export.

## Parity accounting notes

The web server, internal JSON format, JSON script-settings files, strict corrupt-file
diagnostics, and safer active-borrower deletion behavior are AMC Python features or
intentional divergences. They are tested functionality, but they do not increase
the count of upstream-verified subsystems. Likewise, accepting an internal JSON
catalog with an `.amc` filename is a migration aid for earlier AMC Python releases,
not support for another native AMC header. The detailed source-by-source gaps are
tracked in the [port audit](PORT_AUDIT.md#gap-matrix-against-the-original-application).

## Planned data and native catalogs

[Collection profiles](workflows.md#manage-copies-and-personal-information),
viewing history and loan dates are present in Python working catalogs.
Preservation after an original AMC edit remains unverified. Keep an
independent backup and see the [migration plan](V1_PLAN.md#work-register).

On a working copy, `CatalogService.enable_identities()` assigns IDs and
`service.catalog.movie_id(number)` reads one. Recording activity or saving
a collection profile also enables identities. The `amc_python_identity`
metadata contains version 1, an `ids` map from decimal movie numbers to
UUIDs, a `merged` map from retired UUIDs to survivors and optional
`activity` records keyed by UUID.

Renumbering, editing, working Save As and recovery keep IDs. New copies
and appended imports get fresh IDs. Collision replacement retains the
destination ID. Duplicate review redirects retired IDs to the survivor.
Removing a survivor removes its aliases. Importing an identified catalog
requires enabling identities on the destination first.

The prototype uses JSON metadata and the existing Python extension in
native working files. Original AMC may rewrite those settings. External
renumbering can invalidate the index or associate an ID with a different
movie. Keep an independent backup. Interchange exports have no identity
guarantee and no companion file format has been adopted.

Before extending the support table, document which fields survive a
save and reopen in both applications, which are kept outside the native
file and which are lost on export. Check linked pictures, record identity
after renumbering and recovery on a second machine. Track each new import
and export direction separately.

## Supported Python environments

Python 3.10 and newer is declared. A Linux and Windows workflow is configured for
Python 3.10–3.13; `check.py` and `check_package.py` passed on the hosted CI matrix
across all four versions on both platforms — see the [recorded run](https://github.com/luisriverag/amc_python/actions/runs/49995168919)
and the [release checks](ROADMAP.md#release-verification). The workflow installs the `dev` extra and runs
`tools/check.py` (Ruff lint — E4/E7/E9/F/B/I rules — `ruff format --check`, `mypy`
in its default non-strict mode — see ADR-0008 in `docs/decisions.md` — the full
test suite with an 80% aggregate branch-coverage floor, compilation,
fixture-manifest/license-inventory validation, and a source CLI smoke check) and
`tools/check_package.py` (isolated wheel/sdist build, install, and entry-point smoke
tests). Tk comes from the Python/operating-system installation rather than a wheel
extra; the isolated packaging check explicitly imports both `tkinter` and `amc.gui`
before exercising the GUI entry point. The Linux job additionally installs Xvfb so
the desktop GUI's real-display smoke tests run instead of self-skipping.

The detailed evidence and gap analysis is maintained in
[`PORT_AUDIT.md`](PORT_AUDIT.md).

## Updating this file

Every compatibility change must include:

1. Fixture provenance.
2. Automated tests and exact commands.
3. Supported upstream versions.
4. Known lossy fields or behavior.
5. A status change justified in the pull request.
