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
| CSV read/write | partial | The genuine AMC 4.2.3.2 Windows-1252 semicolon export imports via explicit CLI options. Unknown columns remain flat extras. AMC 4.2.3.2 imported two Python rows using the opt-in AMC headers, Windows-1252 and semicolon dialect. The default UTF-8 spreadsheet export displayed an incorrect accent in AMC on the tested Windows setup. | Test additional locales and delimiters |
| HTML export | prototype | Atomic escaped table export with bounded document templates and all modeled scalar fields in row templates (AMC Python's own `{{MOVIES}}` syntax); separately, `export-html-template`/`amc.html_template` renders upstream's own `$$TAG_NAME` template syntax (general/item/rating/picture/custom-field tags, the `$$ITEM_BEGIN`/`$$ITEM_END` repeat loop) against real templates a user already has for AMC's HTML export, validated locally against a genuine AMC 4.2.2 export and its own real full/individual templates (a large real catalog, not committed to the repository); the desktop **Export** action offers this template style as an alternative to the default table export when an `.html` destination is chosen | Characterize and implement the `$$ITEM_EXTRA_*` supplementary-record loop, upstream picture/rating-icon file copying, and multi-document export; cross-check tag values against genuine upstream-rendered output |
| Unknown XML fields | partial | Scalar values round trip. The known per-movie `CustomFields` and `Extras` sections retain their attributes and ordered children. The genuine custom-values fixture verifies that literal line breaks in AMC format 42 custom-field attributes survive XML import and conversion to native AMC. | Extend preservation to arbitrary repeated, attributed, or nested elements |
| Pictures | investigating | Service/CLI can link, byte/pixel-bound validate/embed, crop, clear, and atomically export movie pictures, including atomic batch clearing and batch set with per-movie crop rectangles (one distinct picture and crop per movie, or one shared picture/crop across several movies) from the CLI (`picture-clear`, `picture-set-many --crop`/`--crop-for`) and the desktop **Set Pictures**/**Assign Pictures**/**Clear Pictures** toolbar actions; the desktop edit dialog and each **Assign Pictures** row offer interactive drag-to-select cropping (`crop_box_from_canvas`/`crop_image_bytes`) instead of numeric coordinates; native read/write retains embedded bytes in JSON; synthetic service/CLI/GUI/native tests | Verify external-path resolution, crop/conversion behavior, and embedded/link semantics with genuine upstream fixtures |
| Catalog metadata | investigating | Native/XML properties retained in validated, deep-copied JSON metadata; explicit error/keep/replace/namespace merge policies | Cross-check policies with genuine fixtures and define typed long-term models |
| Catalog merging | partial | Movie-number `error`/`skip`/`replace`/`renumber` and metadata `error`/`keep`/`replace`/`namespace` policies are available in the model and CLI | Verify policies with genuine interchange fixtures |
| Custom-field definitions | investigating | Native and XML definitions retained in JSON metadata; every native value is additionally retained as an ordered tag/value list so duplicates and reserved-key collisions survive | Cross-check genuine fixtures and typed-value behavior |
| AMC Pascal scripts | partial | The runtime loads updated .ifs source and companion .pas units from disk. Verified maintenance scripts ship with installers. Offline replays cover IMDb actor Extras and AnimeNfo search, metadata, and pictures. The runner previews catalog changes and supports recorded responses or opt-in HTTPS. See the [CLI guide](cli.md#safety-sensitive-commands). | Expand the shared Pascal and host APIs, compare results with original AMC, and verify each script against the [full script compatibility plan](ROADMAP.md#full-script-compatibility). |
| Media analysis | prototype | Portable file facts and dependency-free PCM WAV, FLAC, AIFF/AIFF-C, MP3, MP4/M4A/MOV, and OGG Vorbis duration/audio data can create movie entries; MP3 duration/bitrate is computed from the first MPEG audio frame header and file size (exact for CBR files, approximate for VBR files without a parsed Xing/VBRI header); MP4 duration comes from the `moov/mvhd` box, OGG from the Vorbis identification header plus the stream's last granule position, both with only a whole-file average bitrate (no per-codec bitrate field at this level) — all documented limitations, none upstream-verified; `.mp4`/`.m4v`/`.mov` populate `video_format`/`video_bitrate` rather than the audio fields; `movie_from_media` converts the detected duration to whole minutes for `Movie.length`, matching upstream's own documented unit for that field (`options_en.html`) and every other place this port already treats it as minutes — previously an unconverted-seconds bug affected every format since D0 (see `docs/PORT_AUDIT.md` finding 32); for MP4/MOV/M4V, `_inspect_mp4_video` additionally parses the first video track's `tkhd` for `MediaInfo.resolution` (e.g. `"1920x1080"`), derives `MediaInfo.framerate` from `mdhd` and `stts`, and reads the codec FourCC from `stsd`; these three fields (`resolution`, `framerate`, and codec) are not populated for WAV, FLAC, AIFF, MP3, or OGG | Map upstream field/filter semantics; add video-track resolution/framerate/codec for non-MP4 container formats (needs per-track sample-table parsing, likely a bounded optional codec provider) |
| Loans | prototype | Source-derived atomic single/multi-movie transitions with opt-in case-insensitive media-label and retained-native-number grouping, validated JSON-retained history, managed/active borrower lists, and atomic source-shaped TSV export; synthetic service/CLI/GUI tests | Verify grouping and TSV encoding/consumer behavior with upstream AMC |
| CLI CRUD | partial | In-process function tests, explicit import policies, shared application services for failure-atomic mutations, exports, and validated backup/restore, read-only protection for native/XML/CSV interchange paths, plus an installed empty-list JSON contract | Expand installed end-to-end command behavior contracts |
| Desktop GUI | prototype | File workflows, responsive multi-row controls, selection/history/read-only/data-aware action states, keyboard search clearing, borrower suggestions, retained loan-history review/export, safe HTTP(S) movie URL launching, atomic multi-row removal and checked-state updates, bounded failure-atomic undo/redo, bidirectional column sorting, validated scalar and multiline description/comment editing, checked/loan filters, table/details/poster/**HTML** layouts — the HTML layout renders the selected movie live through a user-chosen Individual template (`tkinterweb`, this port's second dependency, see ADR-0009 in `docs/decisions.md`), matching upstream's own main window; **Tools → Choose HTML Preview Template...** sets it, persisted in `GuiPreferences` — scaled Pillow decoding plus linked/embedded poster editing, interactive drag-to-select picture cropping, atomic batch picture set/assign/clear across an extended selection (shared or per-movie distinct pictures), persisted view/layout/window-size/undo-redo-depth preferences editable from a toolbar **Preferences** dialog (`amc.preferences`, separate from any catalog file), a cancellable progress-reporting **Import Media** workflow covering both multi-file selection and recursive folder expansion (unlimited or capped at a chosen non-negative subfolder depth), opt-in adjacent CD1/CD2-style multi-part merging, bounded linked/embedded same-stem or folder-poster discovery, full/deferred/skipped metadata-extraction modes, a shared default video-extension set, and bounded filename-title regex cleanup, with an optional comma-separated extension filter on the folder path matching the CLI's `--extensions`, an **Export** action offering Ant Movie Catalog's own `$$TAG_NAME` HTML templates as an alternative to the default table export, presented as one dialog with independently enabled full-catalog-page and individual-movie-page sections (mirroring upstream's own Export screen's separate "Full"/"Individual" templates, minus its in-place template editor — selecting a template file is all this port's renderer needs); every export path then opens an **Export options** dialog offering upstream's own "Movies to include" scope (All/Selected/Checked/Visible, each with a live count) and an export-time sort/reverse control independent of the catalog's own saved order; a second search-bar row — **Search in field** (a specific field or All fields), **Whole field only**, and **Reverse results** — matches upstream's own field-scoped search controls, always live-filtering rather than upstream's separate jump-to-next-match mode, and without its expression-evaluation search mode; **Previous Movie**/**Next Movie** (`Ctrl+PageUp`/`Ctrl+PageDown`) step the table selection by one row with upstream's own no-wraparound behavior at either end; a **File / Edit / Movie / Tools / Help** menu bar covering every action alongside a toolbar slimmed to only the tightest add/edit/remove/toggle/undo/redo loop, a right-click table context menu (Add/Edit/Remove Movie, Toggle Checked, Loan Out, Loan In, Open URL) that selects the clicked row before opening, with menu entries, their matching toolbar buttons, and the context menu kept in lock-step enabled/disabled state, every modal dialog moving initial keyboard focus to a specific control on open, statistics, duplicates, shortcuts, a **Help → About AMC Python...** dialog (version, license, and a project link — upstream has a dedicated Help menu, this port previously had neither), and catalog-path entry point have headless tests; a **Movie / Update from IMDb...** dialog (finding 36) previews an `amc.omdb` OMDb-sourced field-change set for the selected movie and applies it only on confirmation, mirroring the CLI's `imdb-lookup` preview-then-apply contract; every `CatalogService`-call boundary now shares one exception tuple (`CatalogError`, `OSError`, `TypeError`, `ValueError`, `KeyError`) so a stale-movie-number `KeyError` always surfaces as the same error dialog instead of an unhandled callback traceback; native export states the verified AMC build and code page and identifies the replacement backup; a real-display smoke run of the main window plus the crop (interactive drag-select-and-apply), Assign Pictures, Preferences, Import Media, Loan Out (real combobox-and-button interaction verified against the real service), Loan In, Set Pictures, Clear Pictures, and Update from IMDb (a patched OMDb response drives a real fetch-then-apply round trip, plus a failed-lookup path) dialogs, the menu bar's structure, state-sync, and command dispatch, the right-click context menu, statistics/duplicates dialogs, a real check-out event's row in the loan-history dialog, real column-sort click-equivalent reordering and heading-marker toggling, and the edit dialog's out-of-range-rating and non-integer-year validation paths, now runs against a genuine Tk widget tree under Xvfb, automatically wrapped by `tools/check.py` on Linux and wired into the CI Linux job, self-skipping wherever no display exists | Add screen-reader labels and a verified accessibility pass (Tk has no meaningful AT-SPI bridge on X11 to exercise and no screen reader is installed here, so the real-display smoke run above is not a substitute) |
| Web interface (Python extension) | browser parity roadmap complete | Read-only browsing by default, with optional signed-session editing, grouped movie forms, loan and picture workflows, previewed catalog and media import, exports, backups, duplicate review, and selective IMDb updates. Independently served from Tk. Browser workflow and keyboard checks are documented in the [web guide](web.md). | REST API v1 also supports authenticated movie and picture writes, staged import, scoped exports and backup management. |
| Localization | intentionally omitted | `Common/AntTranslator.pas` (the actual `.lng` loader) shows the mechanism is a runtime Delphi RTTI object-graph patcher tied to live VCL form/component instances (dotted property paths like `Button1.Caption=Fermer`); it has no Tk equivalent, so "parity" with the `.lng` format itself is not a coherent target regardless of effort. A Python-owned i18n layer (externalize `gui.py`'s hardcoded strings behind a key→string lookup, add a loader) is possible but deliberately not built: there is no actual translated content anywhere in this repository to load, so scaffolding now would ship untested, empty infrastructure | Revisit only once a contributor supplies real translated strings to load; until then this is decided, not pending |
| Printing/reports | intentionally omitted | `src/original/FreeReport/license.txt` is LGPLv2, redistributable under this repository's GPLv2 posture — the license question is resolved, not open. What remains is that FreeReport is a complete standalone report designer/renderer (its own binary report format, design-time UI, print preview, large source tree under `src/original/FreeReport/SOURCE/`): an application-sized port, not a bounded slice, disproportionate to the rest of this project's scope | Not planned; `export-html-template`/`amc.html_template` (see HTML export row) already covers "produce a formatted report from the catalog" as a non-compatible baseline. Reconsider only if a specifically PDF/print-friendly export is separately requested |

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

The [release plan](ROADMAP.md#release-plan) proposes richer edition,
viewing and loan records. Support for these records in original AMC files
is unverified. An optional companion file is under consideration. Current
backup and migration instructions remain in the [getting started guide](getting-started.md#import-an-existing-collection).

In 0.7.1, the Python API offers an opt-in identity prototype. On a
**working copy**, call `CatalogService.enable_identities()` once, then
`service.catalog.movie_id(number)` to read an ID. The metadata key
`amc_python_identity` holds version 1, an `ids` map from decimal movie
numbers to UUIDs and a `merged` map from retired UUIDs to surviving UUIDs.
Existing catalogs acquire no IDs until explicitly enabled.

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
