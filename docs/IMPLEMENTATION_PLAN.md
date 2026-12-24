# Implementation plan

This checklist tracks the original port milestones and their supporting evidence.
The README progress bar counts the top-level checkboxes below. Close an item
when its tests, documentation, and required compatibility evidence are merged.
The [1.0 delivery plan](V1_PLAN.md) schedules product
work separately. New features such as smart collections and mobile scanning
do not change the original port milestone count. Use the
[interface checklist](upstream/interface-checklist.tsv) for individual
commands and the [port audit](PORT_AUDIT.md) for detailed findings.

## Release evidence

Compare the [0.7.1 baseline](baseline-0.7.1.md) with the
[0.8.0 measurements](verification-0.8.0.md) and [0.8.1 workflow limits](workflows.md#browser-installation-and-remaining-checks).
Record the fixtures, environment, timings and script outcomes for each new run. Repeat the
[release checks](ROADMAP.md#release-verification) with each candidate.
Keep the [interface review](ROADMAP.md#released-milestones-and-interface-review)
separate from the port count. Multiple toolbar and menu entries can invoke
one command. Compare each workflow once per interface, then test each
entry point for availability, focus and selection.

## Open evidence

The four unchecked items below have the following owners in the
[work register](V1_PLAN.md#work-register). Retain the original checkbox
until the linked tests and required external evidence exist.

| Original item | Delivery work |
| --- | --- |
| Milestone 0, dependency and application review | A7 and E1 |
| Milestone 0, attribution in actual packages | E1 and E2 |
| Milestone 5, interaction and accessibility | A4 and D1–D7 |
| Milestone 6, core scripts | B1–B6 |

- **Release licensing and attribution.** The archive comparison and retained
  source inventory are recorded. Review the dependency scope and applicable
  notices for the actual release artifacts.
- **Interchange coverage.** Every upstream movie and Extra field is modeled. Verify
  the required round trips against genuine fixtures. Record any format-specific
  loss or opaque retention in the [compatibility matrix](compatibility.md).
- **Desktop accessibility.** Verify Narrator labels and focus through the
  packaged browse/edit workflow. The [UI/UX audit](ui-ux-audit.md) records
  current evidence and the remaining screen-reader and scaling checks.

## Port milestones

### Milestone 0: authoritative upstream baseline

- [x] Reacquire `amc_sources.rar` and record URL, retrieval date, byte size, and
  SHA-256 digest. The [provenance record](upstream/archive-provenance.md)
  captures both publisher downloads and the match across all 847 retained files.
- [x] Add a streaming acquisition, extraction, checksum, and inventory tool.
- [x] Add deterministic acquired-tree versus checked-in-snapshot comparison
  reporting; at the time both archives were checked in, they matched all 952
  expanded files exactly. `amc_sources.rar` and the `src/original/ElTree/`
  files it contained have since been removed (see `THIRD_PARTY_NOTICES.md`);
  the remaining checked-in `antcomponents.zip` still matches its 76-file
  expanded tree exactly.
- [x] Make both supplied archive layouts reproducible in the acquisition tool:
  safe built-in ZIP extraction and optional single-wrapper-directory stripping.
- [x] Support pre-installation verification against an independently supplied
  archive SHA-256; no authoritative published digest has yet been located.
- [ ] Finish the application and dependency license review for the release
  artifacts. The [archive provenance](upstream/archive-provenance.md) verifies
  snapshot equivalence. The [license inventory](upstream/license-inventory.json)
  covers the retained files.
- [ ] Verify the actual release artifacts carry the applicable licenses and
  attribution for their contents. The root GPLv2 license and
  [third-party notices](../THIRD_PARTY_NOTICES.md) are recorded, and existing
  package checks cover the project's own notices and excluded evidence trees.
  Desktop builds now include the runtime license texts. The Linux package was
  inspected on December 24, 2026. Inspect the Windows and macOS packages next.
- [x] Inventory every retained source unit, form, resource, script, and file
  format. The [retained file manifest](upstream/retained-files.tsv) records
  all 847 paths and blob IDs, and the [source inventory](upstream/source-inventory.md)
  summarizes their extensions. The archived 952-file comparison is recorded
  separately.
- [x] Map each retained unit to a Python subsystem or an explicit omission.
  The [per-path manifest](upstream/retained-files.tsv) includes the disposition
  for code, forms, bundled components and reference assets. Compatibility
  claims still require subsystem evidence.
- [x] Record reference catalogs for the supported release scope. The
  [reference catalog matrix](../tests/fixtures/README.md#reference-catalog-coverage)
  identifies the genuine AMC 4.2.3.2 beta catalogs for the verified
  Windows-1252 writer and the genuine 3.5, 4.1 and 4.2 import references.
  Unverified older producers and locales remain separate evidence gaps.

**Gate:** no code may be called a port of an upstream subsystem until its source
unit and compatibility evidence are recorded.

### Milestone 1: engineering baseline

- [x] Split tests into `unit`, `integration`, `compatibility`, `cli`, and `gui`
  (plus `tooling` for the repository tool self-tests); see the P3 item below for
  how the one large mixed-concern file was divided.
- [x] Configure Linux and Windows CI for all supported Python versions. The
  [hosted matrix](https://github.com/luisriverag/amc_python/actions/runs/49135104947)
  passed for Python 3.10 through 3.13.
- [x] Add formatting, linting, static typing, and coverage (Ruff formatting and
  focused linting, mypy in its default non-strict mode, and an 80% branch-
  coverage floor now run in the canonical command and CI. Canonical
  commands also cover tests, compilation, diff validation, wheel building,
  isolated installation, and source-tree and installed-module CLI smoke checks).
  Adopting mypy found and fixed several real, pre-existing issues rather than
  just satisfied the checker: two reused-loop/local-variable-name collisions in
  `cli.py` and `native.py` that happened to hold unrelated types (harmless at
  runtime since Python has no per-block scoping, but genuinely confusing and
  fragile); a `self.location` GUI attribute silently shadowing `tkinter`'s
  inherited `Grid.location` method; and a native-format `NativeExtra`
  constructor call relying on an unchecked fixed-length list splat. See
  `docs/PORT_AUDIT.md` finding 37.
- [x] Establish and automatically validate the fixture provenance manifest contract;
  genuine upstream fixtures still need to be produced and registered.
- [x] Add a changelog and architecture-decision log: `CHANGELOG.md`
  (Keep a Changelog format, seeded with the current capability baseline
  since this project has never made a tagged release) and `docs/decisions.md`
  (eight ADRs formalizing decisions already made informally across this
  document, `docs/architecture.md`, and `docs/PORT_AUDIT.md`; ADR-0005 now
  records the accepted boundary against in-process IFPS execution).
- [x] Specify internal JSON v1 and test failed-write destination preservation for
  JSON, CSV, and XML serialization failures.

**Gate:** all checks run from a single documented command and in CI.

### Milestone 2: native AMC read support

- [x] Identify the native signature, header, versions, encodings, record framing,
  checksums, compression, and picture representation. See the
  [source-derived native format reference](data-formats/native-amc.md).
- [x] Add empty, one-record, all-fields, Unicode, picture, and corrupt fixtures.
  Genuine 3.5, 4.1 and 4.2 files cover empty, single-movie and populated
  catalogs, including custom fields and pictures. The genuine 4.2.3.2 beta
  fixtures cover accented Windows-1252 text. Tests generate deterministic
  corrupt cases from the genuine one-movie file and synthetic Windows-1250
  and UTF-8 native cases to exercise Python's explicit codec option. Genuine
  non-Windows-1252 verification remains a separate roadmap item.
- [x] Implement source-derived native 1.0–4.2 header detection and read-only
  record parsing. Registered genuine fixtures cover 3.5, 4.1 and 4.2.
- [x] Add explicit, atomic source-derived AMC 4.2 export. All nine registered
  native 4.2 files round-trip through JSON byte for byte. The
  [fixture guide](../tests/fixtures/README.md) records the AMC 4.2.3.2 beta
  open/save/reopen checks and the tested Windows-1252 scope.
- [x] Add format-neutral `amc inspect` and `amc validate`; modern native validation
  parses structure but reports unverified status rather than claiming compatibility.
- [x] Parse catalog metadata, movie records, custom fields, and pictures.
  Read-only import retains catalog and custom-field metadata, movie records,
  and embedded pictures for JSON migration. The legacy reader handles
  fixed records, converts date timestamps, and loads upstream-shaped
  external picture and borrower sidecars. Genuine 3.5, 4.1 and 4.2 files and
  source-derived legacy fixtures exercise these paths. Genuine fixed-record
  and sidecar provenance remains an open compatibility evidence item.
- [x] Cross-check native parsing against XML produced by upstream AMC using
  the registered [AMC 4.2.3.2 beta pairs](../tests/fixtures/README.md).

**Gate:** supported `.amc` files can be converted without the original program and
all omitted or opaque data is reported.

### Milestone 3: lossless interchange

- [x] Replace synthetic XML/CSV assumptions with upstream-generated fixtures.
  The expanded AMC 4.2.3.2 beta set includes native, XML and Windows-1252 CSV.
- [x] Model all known catalog and movie fields (AMC 4.2 writer, composer,
  certification, file path, user rating, color tag, and date watched are typed
  across native/JSON/XML/CSV and desktop editing. Catalog owner, email, website
  and description now have a typed editor and persist through native and XML.
  Imported custom-field definitions retain their tags and values when display
  names or List choices change or a typed definition is appended. Every stored
  field in the original `TMovie` and `TMovieExtra` classes is modeled, and Extras
  can be edited in full on the desktop and in the browser).
- [x] Preserve duplicate custom fields, ordering, types, and attributes where
  the target format can represent them. Native and JSON preserve ordered
  definitions and values, including duplicate tags. XML/JSON retains custom
  sections and attributes. XML-to-native maps repeated values in definition
  order when unambiguous. Cross-format export diagnoses custom data the
  target cannot represent.
- [x] Verify Python XML output in upstream AMC. AMC 4.2.3.2 beta opened,
  saved and reopened the Windows-1252 XML export, including linked images.
- [x] Add configurable movie collision policies: `error`, `skip`, `replace`, and
  `renumber`; metadata supports `error`, `keep`, `replace`, and `namespace`.
- [x] Add streaming readers and documented resource limits (`load_xml` and
  `load_csv` accept `max_bytes`; `load` and `CatalogService.import_from`
  thread the limit through; the CLI `import --max-input-bytes` now also
  applies to XML and CSV sources, not just native catalogs).

**Gate:** semantic round trips are verified for every supported format/version.

### Milestone 4: native AMC write support

- [x] Implement the native writer for the first release's supported
  output format, AMC 4.2. The writer is atomic and enforces configurable
  output, movie, picture, string, custom-field and supplementary-record
  limits. All registered genuine and synthetic 4.2 files run through the byte-for-byte
  JSON round-trip test. Older native versions are import formats in this
  release scope.
- [x] Always back up existing native catalogs before replacement using the
  source-shaped `.bak` name; backup failures preserve the destination.
- [x] Test interrupted serialization, backup copying, and destination replacement;
  each failure preserves the original catalog and cleans temporary files. Native
  backup and catalog renames also fsync their parent directory on POSIX systems.
- [x] Open, save, and reopen generated native files with AMC 4.2.3.2 beta on
  Windows-1252. AMC reproduced representative exports byte for byte.
- [x] Promote the native writer for the verified first-release scope. All
  nine registered format 4.2 fixtures round-trip byte for byte. AMC
  4.2.3.2 beta on Windows-1252 is the verified upstream target, and the CLI
  warns for other codecs.

### Milestone 5: application services and interfaces

- [x] Move mutations and persistence policy out of CLI/GUI adapters into services.
  (`CatalogService` in `amc.application` is the shared, failure-atomic application
  boundary behind CLI and GUI; every catalog mutation — add, replace, remove, merge,
  loan, picture, export, backup/restore — goes through it; neither `cli.py` nor
  `gui.py` import any storage primitive directly for mutation; ADR-0002.)
- [x] Add bulk operations (complete validated field editing, atomic backup/restore,
  normalized title/year duplicate detection, JSON output, installed smoke checks,
  and stable exit codes are complete; `amc edit NUMBER FIELD=VALUE` validates and
  applies field updates; `tools/check.py` runs the CLI smoke check;
  `EXIT_SUCCESS`/`EXIT_INVALID_CATALOG`/`EXIT_ERROR` are stable public constants.)
- [ ] Add pictures, undo, progress,
  cancellation, and accessibility (service-backed open/save-as, merge import,
  validated backup/restore, basic XML/CSV/HTML/AMC export, single-movie loan
  controls, loan/checked view filters, validated editing of every modeled scalar
  field, read-only detail review, statistics, duplicate review, and confirmed
  renumbering are complete;
  linked/size-bounded embedded picture set/clear/export, validated cropping, and
  native retention are complete; native export shows the verified scope and
  reports its replacement backup; older native, XML and CSV sources stay read-only
  until saved as an editable working copy; batch picture set/assign/clear across an
  extended table selection is complete from both the CLI (`picture-set-many
  --crop`/`--crop-for`) and the desktop toolbar (Set/Assign/Clear Pictures),
  covering a shared picture across the selection, a distinct picture per
  movie, and clearing; interactive drag-to-select crop is complete for both
  the single-movie edit dialog and each row of the batch Assign Pictures
  dialog; file and folder media import report progress and can be cancelled;
  the movie form keeps keyboard focus and field validation visible. The
  Windows Narrator audit remains pending; every mutation persists immediately, so there
  is no unsaved dirty state left to prompt about).
- [x] Add loan management and catalog preferences if confirmed upstream features
  (atomic single/multi-movie check-out/check-in and validated JSON-retained loan
  history, managed borrower lists, and source-shaped TSV history export are
  implemented; opt-in media-label and retained-native-number grouping are
  implemented; catalog preferences are implemented via `amc.preferences` and
  `GuiPreferences`; upstream verification of the loan data model against a
  genuine AMC 4.2.x `.amc` file with existing loan records remains an open
  evidence gate, not a code gap.)

### Milestone 6: scripts, metadata, and media

- [x] Inventory the complete upstream scripting API and decide execution boundaries
  (bounded, non-executing `.ifs` Infos/Options/Parameters, mutation permissions,
  and static-variable-name discovery is implemented without exposing static values;
  case-insensitive option/parameter configuration and atomic AMC Python JSON public
  settings are implemented; the decision not to reproduce upstream's INI cache,
  license acceptance, static state, compiler, or runtime is accepted in ADR-0005.)
- [x] Validate provider changes through isolated previews before saving.
  The OMDb provider and catalog-only Pascal Script runner share the same
  validation boundary for movie fields. The script host validates supplementary
  permissions and applies the resulting preview only after confirmation.
- [ ] Verify the intended core AMC scripts before shipping them. Native package
  smoke tests execute every script in the shipped maintenance set. Keep website
  importers out of the shipped set until they run end to end with their shared
  units, produce the expected catalog changes, and have a live compatibility check.
- [x] Add image download and full media-file analysis as optional capabilities
  (portable file facts and dependency-free PCM WAV/FLAC/AIFF/MP3/MP4/OGG
  duration and bitrate are available; video-track resolution, framerate, and codec
  name are parsed from `moov/trak/tkhd`, `mdia/hdlr`, `mdia/mdhd+stts`, and
  `mdia/minf/stbl/stsd` for MP4/MOV/M4V files; `amc.omdb.fetch_poster` downloads
  a bounded poster from any URL with an injectable opener for testing;
  `poster_url_from_omdb` extracts the OMDb Poster field; `amc imdb-lookup
  --download-poster` embeds the fetched image atomically via `set_picture`; both
  capabilities are opt-in and require a network round trip.)
- [x] Use recorded responses in tests; live network tests must be opt-in.
  (`amc.omdb`'s test suite uses an injected `opener` callable with static recorded
  responses; `fetch_omdb_record`'s `opener` parameter exists specifically to allow
  this; no test in the standard pytest run makes a live network request.)
- [x] Reproduce upstream HTML template/tag semantics: `amc.html_template`
  renders real AMC `$$TAG_NAME` HTML export templates (see D6 below); safe
  static HTML table export remains available as a non-compatible baseline.

### Milestone 7: release

- [x] Complete package metadata, licenses, attribution, migration, backup, and
  recovery documentation for Python distributions. The wheel and source
  distribution include the project license and third-party notices, and the
  package check verifies both. Package metadata links to the migration,
  backup, recovery and package guides. Historical-source redistribution
  review remains under Milestone 0.
- [x] Build and install wheels and source distributions in clean environments
  (`tools/check_package.py` builds an sdist and wheel, rejects retained historical
  evidence trees, and installs/smoke-tests both entry points in a fresh venv; this
  ran in clean GitHub Actions environments across Python 3.10–3.13 on both Windows
  and Linux. See the [CI matrix](compatibility.md#supported-python-environments).)
- [x] Produce cross-platform package artifacts and a compatibility report.
  Windows, macOS and Linux bundles are built, installed offline and uploaded
  in CI. See the [package guide](packages.md) and [compatibility matrix](compatibility.md).
  A tagged release remains a separate step.
- [x] Complete performance, fuzz, corrupt-input, and large-catalog testing.
  (1 000-movie synthetic native round-trip, 500-movie native→JSON→XML→native full pipeline,
  seeded byte-mutation fuzz, and timed performance tests all pass within
  default budget limits.)

## Evidence and history

Check [fixture provenance](../tests/fixtures/README.md) for the exact upstream
producer, code page, and expected values. Check the
[contribution guide](../CONTRIBUTING.md) for the test and documentation
requirements for new evidence.

The [historical implementation backlog](archive/IMPLEMENTATION_BACKLOG.md)
preserves the original P0–P3 and D0–D6 work. The
[archived critical port sprints](archive/NEXT_SPRINTS.md) record the original
source, codec, interchange, and packaging sequence.
