# CLI examples and file handling

[Quick start](../README.md#quick-start) · [Command-line contract](cli.md) · [Desktop guide](gui.md)

Choose individual commands for your task. The examples use different input files
and movie numbers. Running the whole block would change and remove data.
Use a working copy and check `amc COMMAND --help` first.

## Command examples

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

## Desktop dependencies

The desktop interface requires Tk. Tk ships with the official Windows and macOS
Python installers, but many Linux distributions package it separately; on
Debian/Ubuntu install it with `sudo apt install python3-tk` before running
`amc-gui` or `amc gui`. `python3-tk` is an operating-system package rather than a
Python distribution, so it cannot correctly be declared as a wheel dependency.
The built wheel exposes both `amc` and `amc-gui`, and the packaging check imports
`tkinter` and `amc.gui` from an isolated wheel installation.

## Catalog formats and merging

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
[`docs/data-formats/json-v1.md`](data-formats/json-v1.md).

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

## HTML and media files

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

## Scripts

Use `inspect-script` and `list-scripts` to read legacy `.ifs` metadata.
The [script runner](cli.md#safety-sensitive-commands) previews changes made
by supported Pascal scripts before applying them. AMC Python interprets
`.ifs` files and their shared `.pas` units from disk on each run. You can try
new scripts and updated versions without rebuilding AMC Python. A script can
run when its Pascal syntax, AMC host calls, and provider workflow are supported.
The installer scripts are the compatibility test baseline. The runner can replay
recorded web responses or use opt-in HTTPS access to explicitly allowed hosts.
The CLI, desktop and web catalog support [selected file inputs and ZIP exports](cli.md#script-file-inputs-and-exports)
for supported XML, text and artwork workflows. Desktop publisher updates can
install [missing companion units](gui.md#amc-script-manager)
privately for the reviewed revision. The installers include the maintenance
scripts verified for packaging. Support for the remaining
installer scripts and provider workflows is tracked in the
[roadmap](ROADMAP.md#full-script-compatibility). For AMC's original reference
and local validation commands, see [Writing and testing scripts](cli.md#writing-and-testing-scripts).

## Search, export and recovery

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
[`command-line contract`](cli.md).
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
