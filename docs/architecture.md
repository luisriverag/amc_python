# Architecture

## Principles

- **Source-driven:** upstream source and generated fixtures define compatibility.
- **Lossless by default:** unknown data is retained or explicitly rejected.
- **One application core:** CLI, Tk, web/API, and MCP share catalog services.
- **Read before write:** a format reader must be mature before its writer is enabled.
- **Safe persistence:** writes use a same-directory temporary file and atomic replace.
- **Deterministic tests:** routine tests do not depend on websites or live services.

## Current modules

| Module | Responsibility | Must not own |
|---|---|---|
| `model.py` | Movie values and validation | Filesystem or UI behavior |
| `catalog.py` | In-memory collection operations | Serialization details |
| `application.py` | Persistent, failure-atomic user-interface mutations | Presentation or format-specific rules |
| `storage.py` | JSON, CSV, XML, static HTML, dispatch, and atomic persistence | User interaction |
| `native.py` | Native AMC parsing, resource limits, and explicit 4.2 serialization | UI behavior or compatibility claims without upstream fixtures |
| `media.py` | Bounded media discovery and dependency-free file/WAV/FLAC/AIFF/MP3/MP4/OGG facts | Network access or UI behavior |
| `html_template.py` | Renders upstream's own `$$TAG_NAME` HTML export template syntax against `Movie`/`Catalog` | Reading/writing files (done via `storage._atomic_text`) |
| `scripts.py` | Bounded legacy script metadata inspection | Script execution or network access |
| `script_runtime.py` | Interpret AMC Pascal source and local units into a movie change preview | Catalog persistence or arbitrary file access |
| `script_text.py`, `script_objects.py` | Text, code pages, numbers, string lists and XML for scripts, as in the original | Running scripts |
| `script_properties.py` | Script languages, defaults and safe header edits | The program after the header |
| `script_choices.py` | Keep chosen changes of a script preview | Catalog persistence |
| `script_web.py` | Bounded HTTPS for explicitly allowed script hosts | Offline fixture replay or catalog changes |
| `omdb.py` | First-party OMDb/IMDb metadata provider with preview-then-apply contract | Persistent state or catalog format rules |
| `loans.py` | Atomic loan-history transitions, managed borrowers, and TSV export | UI behavior or format-specific rules |
| `inspection.py` | Format-neutral inspect/validate without loading movie data | Catalog mutations |
| `presentation.py` | Portable linked-picture path resolution for UI adapters | Writing files |
| `preferences.py` | Atomic per-user desktop GUI preferences, separate from any catalog | Catalog data or format-specific rules |
| `identity.py`, `insights.py` | Persistent IDs, activity, copy profiles and collection reports | Display layout |
| `review.py`, `maintenance.py`, `rescan.py` | Health and duplicate review, field comparisons, cleanup and media matching | Confirmation dialogs |
| `write_guard.py`, `portable.py` | Cooperative write protection and collection archives respectively | UI selection state |
| `backups.py`, `restore_preview.py`, `archive_report.py` | Where copies are, their checks and retention, what a restore changes, and what an archive leaves out | Widgets and pages |
| `gui_backups.py`, `web_backups.py`, `cli_backups.py` | The Backups window, web pages and commands | Rules for copies |
| `connectors.py` | Reading movies from a Jellyfin server | Applying a merge to the working catalog |
| `import_xml.py`, `import_dvdprofiler.py`, `import_gcstar.py`, `import_kodi.py`, `import_values.py` | Safe XML reading, the files of other programs, and their numbers, dates and lists | Applying a merge to the working catalog |
| `csv_reader.py`, `csv_sources.py` | Reading CSV files, and recognizing their encoding, separator and headings | Widgets and pages |
| `import_fit.py`, `import_notes.py` | Fitting incoming movies to the catalog file, and the notes of the review | Saving |
| `media_tracks.py` | Sound and subtitle tracks of Matroska and MP4 files | Movie fields |
| `sync_records.py`, `sync_review.py` | Compare two copies with their common copy, in one form for AMC and JSON | Writing files |
| `sync_build.py`, `sync.py` | Work out the result of the choices, and replace both files or none | Windows and commands |
| `gui_sync.py`, `cli_sync.py`, `translations_sync.py` | The sync windows, the `sync` commands and their texts | Comparison and write rules |
| `gui_jellyfin.py`, `cli_import.py` | The Jellyfin window and the import commands | Format-specific rules |
| `expression.py`, `expression_tokens.py`, `expression_values.py`, `advanced_search.py` | [Search expressions](search.md): reading, calculating, and the fields of a movie | Running Python code from text |
| `workspace.py`, `translations.py` | Desktop customization and translated strings | File format policy |
| `grouping.py`, `web_grouping.py` | How movies form groups, and the group controls of the web catalog | Widgets and catalog changes |
| `search_sites.py` | The list of web search addresses, its checks, and filling in the fields | Opening a website |
| `library_tools.py`, `template_editor.py` | Media tools, printable HTML and movie template editing | Native FreeReport compatibility |
| `template_files.py`, `web_template.py` | Recent desktop templates and the restricted web template preview | Passing template or catalog markup through to the browser |
| `errors.py` | Shared `CatalogError` exception hierarchy | Business logic |
| `cli.py` | Argument parsing and terminal presentation | Domain policy |
| `gui.py` | Main window, startup, refresh and movie details | Format-specific rules |
| `gui_menus.py`, `gui_layout.py`, `gui_movie_table.py`, `gui_search.py`, `gui_grouping.py`, `gui_search_sites.py` | Menus, toolbars, columns, thumbnails, search, groups and filters of the main window | Catalog changes outside `CatalogService` |
| `gui_thumbnails.py`, `gui_sort.py` | Thumbnails with headings and check boxes, and the Sort Movies window | How groups and sort orders are made |
| `extra_values.py`, `gui_extra_values.py`, `web_extra_values.py` | Values that an import kept without a field, and the window and page that show them | Import rules |
| `gui_color_tag.py`, `translations_display.py` | The color tag button of the movie editor, and the texts of the display options | Catalog changes |
| `web_display.py`, `web_extra_view.py`, `web_templates.py` | Display choices of one browser, Extras as lists and thumbnails, and saved templates | Catalog changes outside `CatalogService` |
| `gui_editor.py`, `gui_extras.py`, `gui_fields.py`, `gui_loans.py`, `gui_pictures.py` | Dialogs for movies, Extras, custom fields, loans and pictures | Persistence |
| `collection_stats.py`, `charts.py` | Totals and counts by field, and SVG and PNG charts | Widgets, pages and catalog changes |
| `gui_statistics.py`, `web_statistics.py` | The Statistics window and web page | Counting rules |
| `sorting.py`, `csv_format.py`, `export_settings.py` | Sort fields, CSV characters and Extra columns, and checked export settings and column maps | Widgets, pages and file access |
| `gui_export.py`, `gui_export_html.py`, `gui_saved_choices.py` | Export dialogs, and lists of saved settings and column maps | Format-specific rules |
| `gui_transfer.py`, `gui_print.py`, `gui_scripts.py`, `gui_script_windows.py` | Import, export, backup, printing and scripts | Format-specific rules |
| `gui_media_import.py`, `gui_titles.py`, `gui_suggestions.py`, `web_entry.py` | Windows and pages for media imports, titles, renumbering and suggestion lists | Rules for these choices |
| `media_import.py`, `filename_rules.py`, `title_display.py`, `suggestion_lists.py`, `import_pictures.py`, `entry_file.py` | Rules for media imports, file names, shown titles, suggested values and pictures of an import | Widgets and pages |
| `gui_common.py` | Helpers the desktop modules share. It imports none of them | Window state |
| `dialog_keys.py` | Escape, Return, Tab, F1, first focus and size of every desktop window | Settings of one window |
| `web.py` | HTTP routing, HTML rendering, editor sessions, and security headers | Persistence or Tk widgets |
| `web_desktop.py`, `web_devices.py`, `web_tools.py` | Browser appearance, device profiles, job alerts and display transfer. The restore route validates form values and preserves automation and storage choices. | Credentials, catalog snapshots or server paths in display files |
| `web_search_sites.py` | Search-link drafts, field insertion and sample expansion. The web handler checks revisions before replacing the shared file. | Requests to external sites during preview |
| `web_picture_settings.py`, `picture_tools.py` | Movie and Extra limits per source, applied to newly stored or copied pictures | In-place edits to linked originals |
| `text_order.py` | Case-insensitive numeric runs for desktop and web sorting | Changing the persisted catalog order when a display preference changes |
| `web_schema.py` | OpenAPI contract for REST API v1 | Request handling or storage access |
| `web_api.py` | HTTP API mutation dispatch and input validation | Catalog persistence |
| `web_scripts.py` | Browser Script Manager pages and form checks | Running scripts |
| `web_edit.py` and `web_workflows.py` | Browser editor forms and shared catalog import/export handling | Tk widgets or storage internals |
| `web_access.py`, `web_readers.py` | The table of all web addresses with the rights they need, limits for wrong secrets, checks of other websites, and blocking a reader | Pages of the catalog |
| `reader_view.py`, `picture_access.py` | The catalog without private values, and the picture files that a server may read | Changes of the catalog and desktop windows |
| `web_remember.py` | Cookies with the last export and import choices | Trust in stored values |
| `mcp_server.py` | Typed catalog tools, resources, and transport setup | Catalog persistence |
| `custom_fields.py`, `field_options.py` | Editable view of retained AMC custom-field definitions, options and values | Catalog persistence or widget layout |
| `field_definitions.py` | Plans to import or clear custom-field definitions, and definition files | Saving the plan |
| `csv_custom.py`, `media_fields.py` | Custom fields as CSV columns and from media files | Reading files |
| `gui_field_options.py`, `gui_custom_values.py`, `web_fields.py`, `cli_fields.py` | Custom field windows, web pages and command | Conversion rules |

`CatalogWindow` stays the only desktop window class. Its commands are functions
in the `gui_*.py` modules, and the class body binds them as methods. Add a
command to the module for its area and bind it in the class. Patch a name in a
test where the command looks it up, for example `amc.gui_loans.make_modal`.
A dialog with a lot of state is its own class, such as `MovieEditor` and
`ScriptManager`. It keeps the main window in `self.window`.

`CatalogService` is the shared application boundary. It opens and reloads a
catalog and performs add, batch add, replace, remove, merge, sort, and renumber
operations against an isolated copy.
The copy is published to the UI only after atomic persistence succeeds, so a failed
write cannot leave an adapter displaying state that was never saved. The CLI uses
this boundary for its mutating CRUD, media-import, catalog-merge, and renumber
workflows, interchange-to-JSON conversion, exports, and validated backup/restore.
Storage dispatch remains a repository concern used behind this boundary.

## Target boundaries

```text
Interface adapters (CLI, Tk, web/API, MCP)
          |
Application services (catalog, import, export, pictures, loans, scripts)
          |
Domain model (catalog, movie, media, custom fields)
          |
Format/provider adapters (AMC binary, XML, CSV, JSON, web providers)
```

Dependencies point downward. Format adapters may construct domain objects but must
not import UI modules. UI adapters call services and must not duplicate persistence
or conflict-resolution rules.

## Error model

The public exception hierarchy is defined in [errors.py](../src/amc/errors.py).

- `CatalogError`: public base exception.
- `UnsupportedFormatError`: unknown signature or extension.
- `UnsupportedVersionError`: recognized but unsupported version.
- `CorruptCatalogError`: invalid lengths, truncation, or inconsistent records.
- `ValidationError`: domain rule violation.
- `ConflictError`: merge identity/number conflict.

Exceptions should carry a stable diagnostic code, user-facing message, file offset
when relevant, and the causal exception. CLI converts them to documented exit codes;
GUI converts them to dialogs. Libraries never print directly.

### The `CatalogError` / built-in split is deliberate and permanent

`Movie`, `Catalog`, `CatalogService`, and `loans.py` raise plain `ValueError`,
`TypeError`, and `KeyError` far more often than they raise a `CatalogError`
subclass — `catalog.py`, `application.py`, `model.py`, and `loans.py` alone
account for over 60 raw built-in `raise` sites, against five `CatalogError`
subclasses used almost entirely by `inspection.py` (`inspect_catalog`/
`validate_catalog`'s `Diagnostic` output) and `native.py` (the binary `.amc`
reader/writer). `docs/PORT_AUDIT.md` design-debt item 8 originally left open
whether this split should collapse into one hierarchy. It should not, and
this section is that decision, made permanent rather than left undocumented:

- **`CatalogError` subclasses are for structured, diagnosable catalog-content
  problems** — a corrupt, wrong-format, or wrong-version file; a validation
  rule violated by data already on disk; a merge/renumber conflict — the
  cases where a stable `.code` and an optional byte `.offset` add real value
  to a diagnostic consumer, chiefly `validate_catalog`'s `Diagnostic` list
  and the native reader/writer's truncation/mutation reporting.
- **Plain `ValueError`/`TypeError` are for local API argument-contract
  violations** — a bad type, an out-of-range value, an invalid keyword
  combination passed directly to `Movie(...)`, `Catalog.sort(...)`,
  `CatalogService.set_picture(...)`, and similar — the same convention the
  Python standard library and most Python APIs already use for "you called
  me wrong." These are caller mistakes, not catalog data problems, and have
  no meaningful diagnostic code or file offset to attach.
- **Plain `KeyError` is for dict-like lookup failures** — `Catalog.get()`'s
  signal for a movie number that no longer exists, `remove_borrower`'s
  signal for an unknown borrower — mirroring how `dict[missing_key]` already
  behaves in Python, rather than inventing a `CatalogError` subclass to
  duplicate a lookup-failure signal the language already provides.

This split is invisible to both built-in user-facing boundaries, which is
why leaving it in place costs nothing there: the CLI's `main()` catches
`(CatalogError, OSError, TypeError, ValueError, LookupError)` in one block
(`cli.py`), and the desktop GUI's `_SERVICE_ERRORS` tuple catches
`(CatalogError, OSError, TypeError, ValueError, KeyError)` at every
`CatalogService` call boundary (`gui.py`) — both already treat every
exception in this document as one expected-failure family and present the
same generic error (exit status / dialog) regardless of which member raised
it. Migrating the 60+ built-in-`raise` sites to dedicated `CatalogError`
subclasses would not change CLI or GUI behavior at all; it would only make
`Movie`/`Catalog`/`CatalogService` argument validation less idiomatic for
any future direct-API (non-CLI, non-GUI) consumer, who would otherwise
expect ordinary Python argument errors to be ordinary Python exceptions.
The split stays.

## Format adapter contract

Every format adapter provides, as applicable:

```python
probe(stream) -> confidence/version
load(stream, options) -> Catalog
dump(catalog, stream, options) -> None
validate(stream) -> list[Diagnostic]
```

Adapters receive binary or text streams so tests do not require filesystem access.
Path dispatch belongs in a repository/storage facade. Atomic replacement belongs in
that facade, not in individual codecs.

## Compatibility evidence

Each golden fixture must have adjacent metadata containing its producer version,
creation steps, SHA-256 digest, expected capabilities, license/provenance, and
whether redistribution is permitted. Synthetic fixtures must be clearly labeled.

## Security and resource limits

- XML must not resolve external entities.
- Binary lengths and record counts must be bounded before allocation.
- Images and downloaded responses must have size limits.
- Network providers require timeouts and must not run in normal unit tests.
- Existing destination data must remain intact after failed serialization.
- Plugins/scripts are untrusted and must not receive unrestricted execution by
  default.

## Deliberate prototype boundaries

- `scripts.py` reads script metadata. `script_runtime.py` interprets a bounded
  catalog-only Pascal subset and sends proposed field changes through the shared
  preview and validation boundary. Legacy provider scripts can replay recorded
  requests or use explicitly allowed HTTPS hosts with timeouts and size limits.
- `media.py` provides portable filesystem facts and PCM WAV/FLAC/AIFF/MP3/
  MP4/OGG metadata, parsed directly from each format's own public
  specification using only the standard library (AIFF deliberately
  reimplements its 80-bit extended-float sample rate rather than using the
  deprecated, Python-3.13-removed `aifc` module; MP3 duration/bitrate comes
  from the first MPEG audio frame header, exact for CBR and an approximation
  for VBR files without a parsed Xing/VBRI header; MP4 duration/bitrate comes
  from the `moov/mvhd` ISOBMFF box, skipping every other top-level box's
  payload via `seek` rather than reading it since `mdat` can be arbitrarily
  large, with only a whole-file average bitrate since there is no per-codec
  bitrate at this level; OGG duration/bitrate comes from the Vorbis
  identification header plus a backward search for the stream's last page,
  rejecting multiplexed streams and Opus with a clear error rather than
  guessing). For MP4/MOV/M4V files, `_inspect_mp4_video` additionally walks
  the first video `trak` in `moov` to populate `MediaInfo.resolution` (from
  `tkhd` fixed-point dimensions) and `MediaInfo.framerate` (from `mdhd`
  timescale/duration and `stts` total sample count), and reads the codec
  FourCC from the `stsd` sample-entry. These three fields remain
  unimplemented for WAV, FLAC, AIFF, MP3, and OGG, where they belong behind
  a future optional provider with timeouts and bounds.
- `preferences.py` is deliberately the one place in the codebase that treats
  a missing, corrupt, or unwritable file as "use the defaults" rather than a
  reportable error. It stores no catalog data, so silently falling back
  never causes data loss the way it would in `storage.py`.
- Static HTML export (`storage.save_html`) escapes every modeled value and
  accepts only bounded, allow-listed `{{MOVIES}}`-style templates. It is
  AMC Python's own template syntax and does not claim AMC template-language
  compatibility. `html_template.py` is the separate module that does render
  AMC's own `$$TAG_NAME` syntax; even there, tag *values* are computed from
  `Movie`/`Catalog`, not cross-checked against genuine upstream output, and
  several behaviors are explicitly out of scope (see its module docstring) —
  picture/rating-icon file copying and the `$$ITEM_EXTRA_*`
  supplementary-record loop, most notably.
- `storage.py` remains too broad; codec separation should follow genuine fixture
  contracts rather than moving unverified behavior between modules prematurely.
- Spanish and French texts are in `translations.py` and in one module for each area,
  such as `translations_web.py` and `translations_errors.py`. The English text is the key.
  The app does not load Delphi `.lng` resources.
- Web modules import `web_html` under the name `html`. `html.escape` marks a value as data.
  `html.finish` translates the finished page and leaves marked text alone, so a value of
  the catalog cannot change. Use `html.shown` for an error or a label in a variable, and
  `html.raw` for finished markup of the owner.
- Errors are raised in English. `texts.py` finds the translation of the finished sentence
  for windows (`local_error`) and pages. Logs, the API and the command line stay in English.
- To add a text, write it in English and add its translations to the table of its area.
  `test_web_languages.py` opens every address of `web_access.py` in both languages, and
  `test_translation_tables.py` checks the tables. Its number `STILL_ENGLISH` counts the
  error messages without a translation and may only go down.
- [Printing](gui.md#printing-and-language) produces HTML for browser printing
  or PDF output. The desktop editor works on a single movie template. The
  original binary FreeReport designer remains outside the port scope.

- The AMC source interpreter and the OMDb integration are covered by
  [ADR-0010](decisions.md#adr-0010-interpret-amc-script-source-with-a-bounded-host).
