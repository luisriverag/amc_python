# AMC Python

<img src="src/amc/assets/amc-python.png" alt="AMC Python logo" width="96" height="96">

AMC Python is a cross-platform movie catalog inspired by
[Ant Movie Catalog](https://antp.be/software/moviecatalog). Manage movies,
editions, loans and artwork on the desktop, browse or edit in a browser,
or automate catalog work with the CLI, REST API or optional MCP server.

[First catalog](docs/getting-started.md) · [Migrate from AMC](docs/getting-started.md#import-an-existing-collection) · [Everyday tasks](docs/workflows.md) · [All documentation](docs/README.md)

The [stable desktop downloads](#download-packages) are version **0.9.3**.
The source checkout reports **0.9.5rc3** and includes [unreleased changes](CHANGELOG.md#unreleased).
Use the source instructions for the latest web editor.

## Run the web editor on a home network

From the checkout on Linux, back up your dedicated catalog folder and run
the following as its non-root owner. Replace the example LAN address and
catalog path. The editor can write the entire folder, including the original
catalog. Use a trusted network because HTTP sends credentials in clear text.

```bash
bash tools/lan-editor.sh --configure 192.168.1.50 /srv/movies/Collection.amc
docker compose up -d --build --wait
```

Open `http://192.168.1.50:6910/` and sign in. Setup reuses the password in
the checkout's private `.env` or asks once. Later starts use `docker compose up`.
For an existing installation, follow [update and troubleshooting](docs/deployment.md#update-an-existing-lan-editor).
The default Compose service without editor configuration is read-only.

[Mobile movie list](docs/web-mobile.md) ·
[Phone and tablet layouts](docs/web-preferences.md#set-up-a-phone-and-a-desktop) ·
[Transfer settings](docs/web-preferences.md#transfer-settings) ·
[Picture defaults](docs/web-picture-settings.md) ·
[Search links](docs/web-search-sites.md) ·
[Bundled scripts](docs/deployment.md#bundled-scripts-in-the-editor)

## Download packages

For testing on copies, see the [0.9.5 RC 2 guide](docs/rc-0.9.5.md).

Before upgrading, back up your catalog and pictures. The [upgrade and rollback steps](docs/rc-0.9.3.md#upgrade-and-rollback) show how.

Download the desktop installers from the [v0.9.3 release](https://github.com/luisriverag/amc_python/releases/tag/v0.9.3).

| Platform | Download |
| --- | --- |
| Windows x64 | [Portable executable (.exe)](https://github.com/luisriverag/amc_python/releases/download/v0.9.3/amc-python-0.9.3-windows-x64.exe) |
| macOS Apple Silicon | [Disk image (.dmg)](https://github.com/luisriverag/amc_python/releases/download/v0.9.3/amc-python-0.9.3-macos-arm64.dmg) |
| macOS Intel | [Disk image (.dmg)](https://github.com/luisriverag/amc_python/releases/download/v0.9.3/amc-python-0.9.3-macos-x64.dmg) |
| Ubuntu 24.04 x64 | [Debian package (.deb)](https://github.com/luisriverag/amc_python/releases/download/v0.9.3/amc-python_0.9.3_amd64.deb) |

The Windows executable is unsigned. Both macOS apps use ad hoc signatures
without Apple Developer ID or notarization. Windows or macOS may block
launch. [Check the download and review installation warnings](docs/packages.md#verify-a-download)
before opening it.

For installation instructions and offline Python bundles, see the
[package guide](docs/packages.md). New desktop builds include
[Help → Check for Updates](docs/packages.md#check-for-updates). The optional
[AMC Extras bundle](docs/packages.md#optional-amc-extras-bundle) contains the same verified maintenance scripts
that ship with the native installers.

## Quick start

**Desktop** — Install a package above. Choose **File → New Catalog**,
save as `movies.json` for Unicode titles, then choose **Add Movie**.
Confirmed edits save immediately. See [selection and shortcuts](docs/gui.md#selection-and-catalog-shortcuts).

**From source** — Use Python 3.10 or newer. In the repository root, run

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

### Compatibility at a glance

- New catalogs default to native AMC 4.2. Existing JSON catalogs stay editable.
  Choose JSON for text outside Windows-1252. Keep a working copy when testing
  interchange. [Native fixture results](tests/fixtures/README.md#amc-4232-fixture-capture-and-reopen-test)
  cover specific files, encodings and versions.
- The [installer script sweep](docs/v1-native-and-scripts.md#installer-script-audit)
  covered all 242 scripts. It returned 105 previews, reached 116 unrecorded
  requests, and stopped at 21 other places. Focused offline tests ran 174
  original scripts, including 130 successful local workflows or recorded lookups.
  The [per-script ledger](docs/script-results-v1.tsv) records
  the tested workflows, no-match cases, and dated live results.
  See the [verified v1 script set](docs/v1-native-and-scripts.md#verified-v1-script-set)
  and [distribution notices](THIRD_PARTY_NOTICES.md) for support and redistribution.
- See the [compatibility matrix](docs/compatibility.md) for tested features
  and the [1.0 delivery plan](docs/V1_PLAN.md) for proposed work.

For porting work, the checked-in Delphi snapshot is treated as the user-designated
authoritative source baseline. Both publisher downloads match the recorded
archive digests and all 847 retained source files. See the
[archive provenance record](docs/upstream/archive-provenance.md).

## Port progress

**92% — 44 of 48 implementation-plan checklist items complete**

`████████████████████████████████████████████░░░░` **44 / 48**

This measures the original port checklist only. The [collector tasks](docs/V1_PLAN.md#collector-tasks) track readiness for 1.0 separately.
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
amc -c movies.json renumber --order title --start 1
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
amc-web movies.json --host 127.0.0.1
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
`{{DISPLAY_TITLE}}`. The desktop, web catalog and `export-html-template` also
fill original AMC templates. CSV and SQL exports can include chosen fields.
`import-media` records portable path/name/extension/size facts. PCM WAV,
FLAC, AIFF/AIFF-C, MP3, MP4/M4A/MOV, and OGG Vorbis files also provide
duration and bitrate using only Python's standard library — WAV and
uncompressed AIFF bitrate come from the PCM format; FLAC, compressed
AIFF-C, and MP3 without a parsed Xing/VBRI header use an average bitrate
computed from file size and duration; MP3 duration comes from its first
MPEG frame header; MP4 duration comes from the ISOBMFF `moov`/`mvhd` box
(movie-level only), and MP4 video tracks also give resolution, frame rate
and codec; OGG comes from the Vorbis identification header and
the stream's last granule position. AIFF's sample rate is decoded from
its 80-bit extended float without the deprecated, Python-3.13-removed
`aifc` module. For other video
formats, **Tools → Rescan Media** on the desktop can use FFprobe. Directory expansion is deterministic,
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
recorded web responses or use opt-in HTTPS access to explicitly allowed hosts.
The CLI, desktop and web catalog support [selected file inputs and ZIP exports](docs/cli.md#script-file-inputs-and-exports)
for supported XML, text and artwork workflows. Desktop publisher updates can
install [missing companion units](docs/gui.md#amc-script-manager)
privately for the reviewed revision. The installers include the maintenance
scripts verified for packaging. Support for the remaining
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
[--sort-reverse]` (up to three fields) to select and order which movies are written without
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
searchable, sortable and grouped movie list (Table/Details/Poster/Thumbnails/HTML
layouts — HTML renders the selected movie live through a chosen Ant Movie
Catalog template, via the `tkinterweb` dependency), file import/export with
saved export settings, row-by-row import review, validated backup/restore, loans,
statistics charts, pictures, Extras, custom fields, scripts, changeable shortcuts
and catalog review tools. Setup, supported workflows, and explicit limitations are
documented in the [desktop guide](docs/gui.md).

## Web, API, MCP, and Docker

| Use | Current support |
| --- | --- |
| [Web catalog](docs/web.md) | Start with `amc-web movies.json --host 127.0.0.1`. Anonymous browsing includes search, filters, groups, table, posters and statistics charts. Optional authenticated editing covers movies, Extras, custom fields, loans, pictures, imports, exports, scripts, backups, duplicates, and selective OMDb updates. |
| [REST API v1](docs/web.md#http-api) | Discover routes at `/api/v1/openapi.json`. Reads are public by default. [Private mode](docs/web.md#private-catalogs-and-reader-accounts) requires sign-in. Use the editor bearer token for movie and picture writes, import previews and commits, scoped exports, and backup management. |
| [MCP](docs/mcp.md) | Install the `mcp` extra and run `amc-mcp` over stdio or loopback HTTP SSE. Clients can search, edit, record loans, preview OMDb changes, and export catalogs. |
| [Docker](docs/deployment.md) | Compose defaults to read-only access. The [private editor](docs/deployment.md#docker-compose-editor) binds to loopback by default or to the configured LAN address. Use the [Cosign-verified release image](docs/deployment.md#tagged-container-images) or build from source. |

## Current development priorities

See the [development verification report](docs/verification-0.9.2.md) for
what has been tested and the [unattended backlog](docs/ROADMAP.md#work-that-can-proceed-unattended)
for open implementation tasks.

The [1.0 delivery plan](docs/V1_PLAN.md) sets the order. First prove that catalog edits, backups and
recovery preserve user data. In parallel, reproduce performance and script
results and check the most important desktop and web commands.

The [proposed sequence](docs/V1_PLAN.md#sequence-and-dependencies) groups
short milestones into fewer public builds. The [roadmap](docs/ROADMAP.md)
lists [what is still missing](docs/ROADMAP.md#what-is-still-missing)
and keeps the workflow and script inventories.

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
