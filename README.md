# AMC Python

<img src="src/amc/assets/amc-python.png" alt="AMC Python logo" width="96" height="96">

AMC Python is a cross-platform movie catalog inspired by [Ant Movie Catalog](https://antp.be/software/moviecatalog).
Use it from the desktop, command line, or browser. It saves working catalogs
as JSON, imports native AMC catalogs, and provides a REST API, an optional
MCP server, and a Docker deployment for the web catalog.

## Download packages

Download the desktop installers from the [v0.7.0 release](https://github.com/luisriverag/amc_python/releases/tag/v0.7.0).

| Platform | Download |
| --- | --- |
| Windows x64 | [Portable executable (.exe)](https://github.com/luisriverag/amc_python/releases/download/v0.7.0/amc-python-0.7.0-windows-x64.exe) |
| macOS Apple Silicon | [Disk image (.dmg)](https://github.com/luisriverag/amc_python/releases/download/v0.7.0/amc-python-0.7.0-macos-arm64.dmg) |
| macOS Intel | [Disk image (.dmg)](https://github.com/luisriverag/amc_python/releases/download/v0.7.0/amc-python-0.7.0-macos-x64.dmg) |
| Ubuntu 24.04 x64 | [Debian package (.deb)](https://github.com/luisriverag/amc_python/releases/download/v0.7.0/amc-python_0.7.0_amd64.deb) |

The macOS builds lack Apple Developer ID signing and notarization. If macOS
blocks launch, see [macOS troubleshooting](docs/packages.md#macos-troubleshooting).

For installation instructions and offline Python bundles, see the
[package guide](docs/packages.md). New desktop builds include
[Help → Check for Updates](docs/packages.md#check-for-updates). The optional
[AMC Extras bundle](docs/packages.md#optional-amc-extras-bundle) contains the same verified maintenance scripts
that ship with the native installers.

## Quick start

AMC Python requires Python 3.10 or newer. Install it in a virtual environment, then
create a catalog and add your first movie:

```console
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e .
amc -c movies.json add "The Apartment" --year 1960 --director "Billy Wilder"
amc -c movies.json list
```

The first modifying command creates `movies.json`; later commands load and update
that file. Use `amc COMMAND --help` for command-specific options. For importing an
existing collection, choosing a format, and running the graphical interfaces, see
the [getting-started guide](docs/getting-started.md). The
[documentation index](docs/README.md) links the user, contributor, and compatibility
references.

> [!CAUTION]
> This project is a prototype. Keep the source catalog and a separate backup while
> evaluating it. Start with the [migration guide](docs/getting-started.md#import-an-existing-collection).
> AMC 4.2 export was verified with AMC 4.2.3.2 beta on Windows-1252.

> **Project status: prototype.** AMC Python reads native `.amc` files and retains
> catalog metadata. New catalogs default to native AMC 4.2 (`catalog.amc`).
> Existing JSON catalogs stay editable. Use JSON for content the native
> format cannot represent, including text outside Windows-1252.
>
> Compatibility with the scripts bundled by Ant Movie
> Catalog is in scope. Full compatibility with all **242 scripts** in the AMC
> 4.2.3.3 installer, including their shared Pascal units, is the
> [full script compatibility plan](docs/ROADMAP.md#full-script-compatibility).
> The parser loaded **233 of 242** original installer scripts with their shared
> units. A [corrected OMDb revision](tests/fixtures/script-runtime/omdb.ifs)
> brings the count to **234 of 242** when substituted for the original.
> In the separate offline preview sweep of the original files, **182 of 242**
> reached a provider request.
> Full script verification includes the request, response parsing, and
> resulting catalog changes. See the [script inventory](docs/upstream-script-inventory.md),
> [implementation plan](docs/IMPLEMENTATION_PLAN.md),
> [compatibility matrix](docs/compatibility.md), and
> [architecture](docs/architecture.md) before relying on it for migration.
> The current evidence-based progress assessment is in the
> [port audit](docs/PORT_AUDIT.md).
> See [third-party notices](THIRD_PARTY_NOTICES.md) for the retained source
> inventory and distribution scope.
> **Upstream status.** Registered fixtures cover native AMC 3.5, 4.1, and
> 4.2, including paired native and XML catalogs from AMC 4.2.3.2 beta. That
> beta also saved and reopened empty, one-movie, and seven-movie catalogs
> written by AMC Python. The saved files matched byte for byte. The populated
> check included an embedded poster, a List custom field, and supplementary
> thumbnails. See the [fixture evidence](tests/fixtures/README.md#amc-4232-fixture-capture-and-reopen-test).
>
> AMC Python identifies native 1.0–4.2 headers, applies configurable read
> limits, and imports native catalog data into JSON. The verified native export
> target is AMC 4.2 on Windows-1252. XML export defaults to UTF-8. Use
> `export-xml --encoding windows-1252` for the tested legacy AMC setup on
> Windows code page 1252.

For porting work, the checked-in Delphi snapshot is treated as the user-designated
authoritative source baseline. Both publisher downloads match the recorded
archive digests and all 847 retained source files. See the
[archive provenance record](docs/upstream/archive-provenance.md).

## Port progress

**90% — 43 of 48 implementation-plan checklist items complete**

`███████████████████████████████████████████░░░░░` **43 / 48**

The bar counts checked items in the [implementation plan](docs/IMPLEMENTATION_PLAN.md).
Each task counts once, and the percentage is rounded. A task is checked when its
tests, documentation, and required compatibility evidence are complete. For
feature-level support and tested AMC versions, see the
[compatibility matrix](docs/compatibility.md) and [port audit](docs/PORT_AUDIT.md).

## Install and use

```console
python -m pip install -e .
amc -c movies.json import-xml MyCatalog.xml
amc -c movies.json import additional.csv
amc -c movies.json import additional.json --collision skip --metadata keep
amc -c movies.json import legacy.amc  # read-only conversion; source is untouched
amc -c movies.json import legacy.amc --native-encoding cp1251
amc -c movies.json import legacy.amc --max-input-bytes 1073741824 --max-movies 100000
amc -c movies.json import-media Movie.mkv Trailer.wav
amc -c movies.json import-media MediaFolder/ --recursive
amc -c movies.json import-media MediaFolder/ --max-depth 2
amc -c movies.json import-media MediaFolder/ --merge-parts
amc -c movies.json import-media MediaFolder/ --import-pictures embed
amc -c movies.json import-media MediaFolder/ --extract defer
amc -c movies.json import-media MediaFolder/ --extensions default --title-filter-regex '1080p'
amc -c movies.json import-media MediaFolder/ --recursive --extensions mkv,mp4,wav
amc -c movies.json import-media MediaFolder/ --recursive --progress
amc -c movies.json add "The Apartment" --year 1960 --director "Billy Wilder"
amc -c movies.json list
amc -c movies.json list --json
amc -c movies.json search Wilder
amc -c movies.json search Wilder --field director
amc -c movies.json search Wilder --field director --whole-field
amc -c movies.json search Wilder --reverse
amc -c movies.json remove 2
amc -c movies.json edit 1 --title "The Apartment" --year 1960
amc -c movies.json edit 1 --set 'rating=8.5' --set 'checked=true'
amc -c movies.json export-xml MyCatalog.xml
amc -c movies.json export-xml MyCatalog.xml --scope checked
amc -c movies.json export-xml MyCatalog.xml --sort-by year --sort-reverse
amc -c movies.json export-csv movies.csv
amc -c movies.json export-html movies.html
amc -c movies.json export-html movies.html --template template.html
amc -c movies.json export-html movies.html --row-template movie-row.html
amc -c movies.json export-html-template movies.html --full-template full.html --individual-template item.html
amc -c movies.json export-amc movies.amc
amc -c movies.json export-amc movies.amc --max-output-bytes 104857600
amc -c movies.json picture-set 12 cover.jpg --embed
amc -c movies.json picture-set 12 cover.jpg --embed --crop 10,10,300,450
amc -c movies.json picture-set-many --assign 12=cover12.jpg --assign 13=cover13.jpg --embed
amc -c movies.json picture-export 12 exported-cover.jpg
amc -c movies.json picture-clear 12
amc -c movies.json picture-clear 12 13 14
amc -c movies.json stats
amc -c movies.json stats --json
amc -c movies.json duplicates --json
amc -c movies.json renumber
amc -c movies.json backup movies.backup.json
amc -c movies.json restore movies.backup.json
amc -c movies.json loan-out 12 "Sam Bell"
amc -c movies.json loan-in 12
amc -c movies.json loan-out 12 "Sam Bell" --include-media-label
amc -c movies.json loan-out 12 "Sam Bell" --include-native-number
amc -c movies.json loan-history --json
amc -c movies.json loan-history-export "Loans history.csv"
amc -c movies.json borrower-add "Sam Bell"
amc -c movies.json borrowers
amc -c movies.json gui
amc-web movies.json
amc inspect movies.json --json
amc validate movies.json
amc inspect-script scripts/provider.ifs
amc list-scripts scripts/
amc -c movies.json imdb-lookup 12 --api-key "$OMDB_API_KEY"
amc -c movies.json imdb-lookup 12 --api-key "$OMDB_API_KEY" --apply
```

The desktop interface requires Tk. Tk ships with the official Windows and macOS
Python installers, but many Linux distributions package it separately; on
Debian/Ubuntu install it with `sudo apt install python3-tk` before running
`amc-gui` or `amc gui`. `python3-tk` is an operating-system package rather than a
Python distribution, so it cannot correctly be declared as a wheel dependency.
The built wheel exposes both `amc` and `amc-gui`, and the packaging check imports
`tkinter` and `amc.gui` from an isolated wheel installation.

The JSON representation is UTF-8, human-readable, versioned, and written
atomically. Catalog metadata is validated as finite JSON data and isolated from
caller-owned mutable objects. Import accepts both attribute-based AMC XML and element-based exports.
Unknown XML attributes and elements are retained in each movie's `extras` mapping.
Catalog owner/contact properties and custom-field definitions are also retained, so
these supported structures are not discarded during XML/JSON conversion. Structured
movie extras that XML cannot represent losslessly are rejected instead of flattened.
AMC 4.2 writer, composer, certification, media file path, user rating, and color
tag values are modeled directly and round-trip through native, JSON, XML, and CSV.
The internal JSON v1 contract and compatibility policy are documented in
[`docs/data-formats/json-v1.md`](docs/data-formats/json-v1.md).

CSV files can also be used as input (`-c movies.csv`) or exported for spreadsheet
editing. Headers may use Python field names (`original_title`) or AMC names
(`OriginalTitle`), and a UTF-8 byte-order mark is emitted for Excel compatibility.
The generic `import` command merges JSON, XML, or CSV input and automatically
renumbers duplicate movie numbers by default. Use `--collision error`, `skip`,
`replace`, or `renumber` to select movie-number behavior, and `--metadata error`,
`keep`, `replace`, or `namespace` for conflicting catalog metadata. `namespace`
stores each complete incoming metadata object under a deterministic
`amc_python_merge_namespaces.import_N` key. Failed `error` merges leave
the in-memory destination unchanged. JSON, XML, and CSV output files are replaced
atomically so a failed write does not truncate an existing catalog.
HTML export produces a dependency-free, self-contained table and escapes all
catalog text. A bounded UTF-8 template may contain exactly one `{{MOVIES}}` marker;
a bounded row template supports escaped uppercase modeled-field markers such as
`{{NUMBER}}`, `{{ORIGINAL_TITLE}}`, and `{{DESCRIPTION}}`, plus
`{{DISPLAY_TITLE}}`. Upstream AMC's full template/tag compatibility remains pending.
`import-media` records portable path/name/extension/size facts. PCM WAV,
FLAC, AIFF/AIFF-C, MP3, MP4/M4A/MOV, and OGG Vorbis files also provide
duration and bitrate using only Python's standard library — WAV and
uncompressed AIFF bitrate come from the PCM format; FLAC, compressed
AIFF-C, and MP3 without a parsed Xing/VBRI header use an average bitrate
computed from file size and duration; MP3 duration comes from its first
MPEG frame header; MP4 duration comes from the ISOBMFF `moov`/`mvhd` box
(movie-level only); OGG comes from the Vorbis identification header and
the stream's last granule position. AIFF's sample rate is decoded from
its 80-bit extended float without the deprecated, Python-3.13-removed
`aifc` module. Video-track resolution, framerate, and a real codec name
remain an optional-provider gap. Directory expansion is deterministic,
opt-in recursive with an optional `--max-depth` level cap, optionally
extension-filtered (`--extensions default` selects a shared common-video
set), and bounded to 100,000 files per invocation. `--merge-parts`
combines adjacent, same-directory `CD1`/`CD2`-style files into one movie
entry, summing length/size and averaging bitrate the way upstream does;
`--import-pictures link|embed` attaches a same-stem or configured
folder-image poster; `--extract full|defer|skip` controls how much media
metadata is read immediately versus deferred or skipped; and
`--title-filter-regex` strips matching text from a filename-derived
title. `--progress` reports inspection progress to stderr for large
trees; the catalog is only written after every file is inspected, so
interrupting the command at any point leaves it untouched.
Use `inspect-script` and `list-scripts` to read legacy `.ifs` metadata.
The [script runner](docs/cli.md#safety-sensitive-commands) previews changes made
by supported Pascal scripts before applying them. AMC Python interprets
`.ifs` files and their shared `.pas` units from disk on each run. You can try
new scripts and updated versions without rebuilding AMC Python. A script can
run when its Pascal syntax, AMC host calls, and provider workflow are supported.
The installer scripts are the compatibility test baseline. The runner can replay
recorded web responses or use opt-in HTTPS access to explicitly allowed hosts. The installers
include the maintenance scripts verified for packaging. Support for the remaining
installer scripts and provider workflows is tracked in the
[roadmap](docs/ROADMAP.md#full-script-compatibility). For AMC's original reference
and local validation commands, see [Writing and testing scripts](docs/cli.md#writing-and-testing-scripts).

`list`, `search`, `stats`, and `duplicates` accept `--json` for stable
machine-readable output. Duplicate groups use normalized display title plus year;
untitled entries are excluded. `search` matches a fixed set of common fields by
default; `--field NAME` restricts matching to one field, `--whole-field`
requires an exact match instead of a substring, and `--reverse` returns
movies that do *not* match. Every `export-*` command accepts
`--scope {all,checked}` (default `all`) and `--sort-by FIELD
[--sort-reverse]` to select and order which movies are written without
changing the catalog's own saved order.
The output shapes and stable exit statuses are documented in the
[`command-line contract`](docs/cli.md).
`backup` and `restore` validate the source catalog, copy its original bytes through
an fsynced temporary file, validate those exact copied bytes, and atomically replace
the destination only on success.
Native `export-amc` also preserves an existing destination as a sibling `.bak`
file before installing the fully serialized replacement. Both backup and catalog
replacement use same-directory temporary files; a serialization or backup-copy
failure leaves the existing catalog unchanged. On POSIX systems, the parent
directory is fsynced after each replacement so the renamed entries are durable;
Python cannot obtain an equivalent directory handle on Windows.
`edit --set FIELD=JSON` can update any modeled field except the catalog number and
applies the same type/range validation as JSON loading before saving.

The optional desktop interface uses Python's built-in Tk toolkit. It provides a
field-scoped searchable, sortable movie list (Table/Details/Poster/HTML
layouts — HTML renders the selected movie live through a chosen Ant Movie
Catalog template, via the `tkinterweb` dependency), file import/export with
an Export-options "movies to include"/sort dialog, open/save-as, validated
backup/restore, loan controls, Previous/Next movie navigation, and catalog
review tools. Setup, supported workflows, and explicit limitations are
documented in the [desktop guide](docs/gui.md).

## Web, API, MCP, and Docker

| Use | Current support |
| --- | --- |
| [Web catalog](docs/web.md) | Start with `amc-web movies.json --host 127.0.0.1`. Anonymous browsing includes search, filters, table and posters. Optional authenticated editing covers movies, loans, pictures, imports, exports, backups, duplicates, and selective OMDb updates. |
| [REST API v1](docs/web.md#http-api) | Discover routes at `/api/v1/openapi.json`. Read catalog data anonymously. Use the editor bearer token for movie and picture writes, import previews and commits, scoped exports, and backup management. |
| [MCP](docs/mcp.md) | Install the `mcp` extra and run `amc-mcp` over stdio or loopback HTTP SSE. Clients can search, edit, record loans, preview OMDb changes, and export catalogs. |
| [Docker](docs/deployment.md) | Compose serves a read-only catalog on the host's loopback interface and mounts catalog files read-only. The signed v0.5 image is available at `ghcr.io/luisriverag/amc_python:v0.5`. |

## Current development priorities

The [release plan](docs/ROADMAP.md#release-plan) starts with **0.7.1**
data safety, performance baselines and desktop commands, followed by
**0.7.2** templates and translations. The rest of
0.7.x targets catalog cleanup, media and viewing history, desktop and
mobile usability, portable backups and large-catalog testing. **0.8.0**
targets published [results for all 242 original scripts](docs/ROADMAP.md#full-script-compatibility).
The [longer-term plan](docs/ROADMAP.md#path-to-10) covers migration and
compatibility guarantees for 1.0.

See the [changelog](CHANGELOG.md) for shipped features and the
[UI/UX audit](docs/ui-ux-audit.md) for outstanding platform checks.

## Development

See the [contribution guide](CONTRIBUTING.md) for development checks and
the [roadmap](docs/ROADMAP.md) for upcoming work and release gates.

Install the project together with its development checks, then run both canonical
commands from the repository root:

```console
python -m pip install -e .[dev]
python tools/check.py
python tools/check_package.py
```

`check.py` runs the focused Ruff rule set, `mypy` in its default mode, the
complete test suite with branch coverage (minimum 80%), bytecode compilation,
fixture-manifest validation, a source-tree CLI smoke test, and whitespace
checks. `check_package.py` separately builds and inspects a source
distribution, rejects accidental inclusion of retained historical evidence
trees, builds and installs a wheel in an isolated virtual environment, and
exercises the installed console entry points. Ruff formatting, focused linting,
mypy, and the branch-coverage floor are canonical gates; see the engineering
baseline in the implementation plan.
