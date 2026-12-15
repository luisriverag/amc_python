# Upstream source inventory

The [retained file inventory](retained-files.tsv) lists all 847 files in
the checked-in upstream trees, including Delphi source units, forms,
resources, help, templates, scripts and sample data. Each row gives the Git
blob ID and repository path. The manifest is based on commit
`98590805217d01cea234480c30c7a4c40f695d40`. It can be verified against
`git ls-tree -r --full-tree HEAD -- src/original src/antcomponents`.

The filenames have these extensions: `.bat` (7), `.bmp` (81), `.bpg` (1), `.bpk` (1), `.c` (47), `.cfg` (7), `.cnt` (1), `.cpp` (1), `.css` (1), `.dcr` (2), `.ddp` (1), `.dfm` (111), `.diz` (1), `.doc` (1), `.dof` (7), `.dpk` (8), `.dpr` (3), `.gif` (16), `.h` (13), `.hhc` (3), `.hhk` (3), `.hhp` (3), `.hlp` (1), `.html` (123), `.ico` (5), `.inc` (4), `.iss` (1), `.kwf` (1), `.manifest` (1), `.obj` (47), `.pas` (216), `.ph` (1), `.png` (68), `.prj` (3), `.rc` (10), `.res` (29), `.txt` (18).

## Current acquisition and mapping status

The inventory covers 771 paths in `src/original/` and 76 companion paths in
`src/antcomponents/`. The original expanded trees contained 952 paths
before ElTree and `ComboBoxAutoWidth.pas` were removed.

The manifest maps 129 paths to Python subsystems, records 449 omissions and
marks 269 paths as reference material. Related forms, resources and bundled
units share a disposition where they belong to the same workflow or dependency.
A mapped file can have partial coverage. Check the
[compatibility matrix](../compatibility.md) for verified behavior.

The contributor later supplied the original RAR and companion ZIP. Their byte
sizes and digests are recorded in `archive-provenance.md`, and clean extraction
confirmed that all 952 expanded paths and content digests match the checked-in
trees. Treat this as **archive/tree identity with incomplete publisher
authentication**: the precise retrieval time and an independently published digest
are unavailable, and source availability does not prove behavioral compatibility.

**Project decision:** the user has designated this checked-in snapshot as correct
and authoritative for continued source-driven porting. The [publisher reacquisition](archive-provenance.md) established a byte-for-byte
match for all retained source files. The archive comparison records the source
baseline used for porting.

| Artifact | Location | Current state |
|---|---|---|
| Application source | `src/original/` | 771 retained files match the published RAR |
| Companion components | `src/antcomponents/` | 76 files match the published ZIP |
| Application archive | Publisher download | Digest recorded; removed from Git |
| Component archive | `src/components_compressed/antcomponents.zip` | Matches the publisher download |
| Genuine native fixtures | `tests/fixtures/` | Empty/one-movie and sample-catalog sets registered |

## Snapshot identity

`MovieCatalog.dof` declares file version **4.2.3.2**. The bundled readme
specifies Delphi 7 with Update 1 and mentions possible Delphi 6 support.
The application units contain GPL-2.0-or-later notices. The GPLv2 text is in
`Movie Catalog/dev/`. See [third-party notices](../../THIRD_PARTY_NOTICES.md)
for bundled dependency terms and open reviews.

To reproduce the application archive comparison, compare against the committed
bytes. Export the snapshot with `git -c core.autocrlf=false archive` if the
working tree uses automatic newline conversion.

```console
python tools/acquire_upstream.py \
  --expected-sha256 96ac957a892094f2b97c9eebcbe31d4f0d78f2557800dcae276ffe551952cfb7 \
  --extract-to upstream/source \
  --compare-to src/original
```

The current RAR stores files directly at the archive root. The expected
comparison lists 771 matches and 105 archive-only paths from the recorded
removals. For the component ZIP, pass
`--url https://update.antp.be/comps/antcomponents.zip`, set a ZIP output path,
and compare with `src/antcomponents`. The expected component comparison lists
76 matches with no differences.

## Priority subsystem details

The table below gives context for priority mappings. The retained file manifest
contains the complete per-path disposition.

| Upstream path/unit | Responsibility | Python target | Status | Tests/fixtures | Notes |
|---|---|---|---|---|---|
| `Movie Catalog/MovieCatalog.dpr` | Application startup and form wiring | `amc.cli`, `amc.gui` | mapped, not compared | none upstream-derived | Delphi desktop startup is not a CLI analogue |
| `Movie Catalog/movieclass.pas` | Movies, catalog, native and XML persistence, pictures | `amc.model`, `amc.catalog`, `amc.storage`, `amc.inspection` | priority mapping | synthetic only | Defines native headers 1.0–4.2 and `TMovieList.LoadFromFile`/`SaveToFile`; import callers can select the native string codec while automatic code-page behavior remains unverified |
| `Movie Catalog/movieclass_old.pas` | Legacy movie/catalog representations | `amc.native` | source-derived reader | synthetic legacy records | Genuine fixed-record and sidecar fixtures remain open |
| `Movie Catalog/fields.pas` | Built-in field identifiers and metadata | `amc.model` | mapped, not compared | internal and synthetic interchange tests | Writer, composer, certification, file path, user rating, and color tag now join the original flat modeled subset; remaining field/type behavior is incomplete |
| `Movie Catalog/main.pas` | Main workflows, open/save, search, UI actions | future services; `amc.cli`, `amc.gui` | mapped, not compared | none upstream-derived | Selects AMC 3.5, 4.1, and current save formats |
| `Movie Catalog/import2*.pas` | Import workflow and engines, including CSV | `amc.storage` | mapped, not reviewed | synthetic CSV | Dialect behavior still unverified |
| `Movie Catalog/export.pas` | AMC/XML/CSV/HTML/SQL export workflow | `amc.storage` | mapped, not reviewed | synthetic XML/CSV | Python implements only JSON/XML/CSV |
| `Movie Catalog/getscript*.pas`, `ifps/` | Website scripts and Pascal runtime | `amc.scripts` | metadata/configuration/merge-preview prototype; execution intentionally omitted | synthetic header, configuration, persistence, permission, isolation, and validation tests | `TScriptInfo.Load` reads bracketed metadata from the leading Pascal comment; `TScriptOptions` and `TScriptParameters` provide source-shaped configurable inputs; registered `CanSetField`, `CanSetPicture`, and extra permission APIs shape an isolated field-level merge preview; Python validates and atomically stores public settings but never persists static state or executes IFPS code |
| `Common/MediaInfo.pas`, `Movie Catalog/getmedia.pas` | Media metadata extraction | `amc.media` | prototype, not compared | synthetic file/WAV/FLAC/AIFF/MP3 tests | Portable path/name/extension/size and WAV/FLAC/AIFF/MP3 audio facts only, parsed directly from each format's own public specification rather than calling `MediaInfo.dll` the way upstream does for every format including WAV; MP3 duration/bitrate come from the first MPEG audio frame header and are exact for CBR files, approximate for VBR files without a parsed Xing/VBRI header; MP4 and OGG are unimplemented; upstream exposes 28 media tags and filtering/merge behavior |
| `Movie Catalog/loan.pas`, `loanhistory.pas` | Borrower and loan-history workflows | `amc.application`, `amc.loans`, `amc.cli` | prototype subset | synthetic service/CLI tests | Atomic single/multi-movie transitions follow `strBorrower`; opt-in media-label and retained-native-number expansion follow `ActionOptionsIncLab`/`ActionOptionsIncNum`; empty labels are not grouped; managed names combine with active values case-insensitively; unlike upstream deletion, active names cannot be removed implicitly; Python retains ISO-8601 events and exports the seven-column TSV layout as UTF-8; upstream verification remains pending |
| `Movie Catalog/programsettings.pas` | Preferences and settings XML | `amc.preferences`, `amc.gui` | partial counterpart | Python preferences tests | Python uses its own settings representation |
| `Movie Catalog/printform.pas`, `amcreport/`, `FreeReport/` | Printing/report design | none | mapped, not ported | none | Bundled modified report dependency |
| `Movie Catalog/languages/`, `help/` | Localization and user documentation | none | mapped, not ported | none | Multiple language assets are present |

## Required subsystem discovery

- [x] Application startup and configuration (initial units identified)
- [x] Domain records and field definitions (initial units identified)
- [x] Native `.amc` reader (`TMovieList.LoadFromFile`)
- [x] Native `.amc` writer (`TMovieList.SaveToFile`)
- [x] XML import/export (`movieclass.pas`)
- [x] CSV import/export (`import2*`, `export.pas`; detailed review pending)
- [x] Picture storage and conversion (`TMoviePicture` in `movieclass.pas`)
- [x] Website scripting runtime (`getscript*`, `ifps/`)
- [x] Media-file analysis (`getmedia.pas`, `Common/MediaInfo.pas`)
- [x] Search, filtering, grouping, and sorting (`main.pas`, `filter*`, `sort.pas`)
- [x] Loans/borrowers (`loan.pas`, `loanhistory.pas`)
- [x] Printing and templates (`printform.pas`, `amcreport/`, `FreeReport/`)
- [x] Localization (`languages/`, `help/`)
- [x] Preferences and UI state (`programsettings.pas`)
- [x] Forms and user workflows (`*.dfm` and paired units)
- [x] Update mechanism (no application self-update subsystem located; `CheckVersion`
  in `getscript.pas` exposes the running application version to scripts, while
  `TMediaInfo.Create(..., CheckVersion)` checks the MediaInfo DLL API version)

Discovery checkmarks only mean likely source locations were found. Detailed symbol
mapping, behavior characterization, licensing, and tests remain open.

## Native catalog behavior characterized so far

- **Authoritative unit/symbols:** `Movie Catalog/movieclass.pas` defines
  `TMovieList.LoadFromFile`, `ReadHeader`, `ReadData`, and `SaveToFile`.
- **Save backup workflow:** `Movie Catalog/main.pas` deletes the previous `.bak`
  and renames the destination to `.bak` before `TMovieList.SaveToFile`; AMC Python
  copies the old bytes through an fsynced temporary backup only after the new
  catalog has serialized successfully, preserving the destination on either
  serialization or backup failure.
- **Recognized versions:** `LoadFromFile` dispatches headers 1.0, 1.1, 2.1, 3.0,
  3.1, 3.3, 3.5, 4.0, 4.1, and 4.2. Versions through 3.0 use fixed legacy records;
  versions 3.1 and later use `ReadData`.
- **Header probe caveat:** upstream `ReadHeader` reads a fixed header-length prefix,
  trims it at a line break, and returns total file size. It does not identify or
  validate the version by itself.
- **Catalog metadata:** modern native data begins with owner, mail, site, and
  description strings; versions before 3.5 also contain a removed ICQ string.
  Version 4.0 and later then include custom-field definitions.
- **Date Watched:** `TMovie.ReadData` and `TMovie.WriteData` in
  `movieclass.pas` read and write `iDateWatched` as a signed integer in
  format 4.2. The desktop editor exposes the modeled ISO date. The native
  writer retains out-of-range stored integers through JSON.
- **Frame rate and size:** `TMovie.ReadData` and `TMovie.WriteData` store
  these values as strings in modern native records. The Python XML and native
  writers retain free-form text through JSON unless a numeric value supersedes
  it. See the [compatibility matrix](../compatibility.md).
- **Catalog owner fields:** `TPropertiesWin.Execute` in
  `Movie Catalog/properties.pas` edits the catalog owner, mail, site and
  description. The Python File menu exposes the same four fields for JSON
  catalogs and preserves them in native and XML exports.
- **Custom-field definitions:** `Movie Catalog/customfieldsmanager.pas`
  is the upstream editor. Python exposes display-name and List-choice
  changes through **File → Custom Field Definitions**. **Add Custom Field**
  follows the upstream `IsValidTag` identifier shape and reserves built-in
  tags. Appending a definition preserves the order of stored movie values.
- **Catalog custom-field settings:** `TCustomFieldsProperties.WriteData`
  writes column and GUI settings even when there are zero definitions. The
  corresponding XML methods also support `OtherProperties`, which the
  native writer omits. Python preserves the XML value through JSON.
- **Record termination/error behavior:** modern records continue until end of file,
  but the upstream loop catches a record exception and stops without propagating
  it. AMC Python instead reports invalid records as corrupt input. Tests verify
  exact failure offsets for selected mutations of genuine format 4.2 files.
- **Legacy dates:** `TMovieList.ReadRecords` converts the fixed-record date
  word with `TimeStampToDateTime`. The 2.1 `DefaultDate` sentinel is defined
  in `movieclass_old.pas`. Synthetic tests cover that sentinel and conversion
  into ISO dates and native 4.2.
- **Legacy sidecars:** versions before 3.0 can read pictures from an extensionless
  filename prefix (`<catalog>_<movie number>.jpg`, then GIF, then PNG) and borrowers
  from sections and movie-number keys in an `.amcl` INI sidecar. AMC Python now
  applies both source-derived sidecars and rejects malformed borrower numbers;
  genuine legacy fixtures remain unavailable.
- **Python progress:** exact source-derived 65-byte headers for versions 1.0–4.2
  are recognized by `amc inspect`; truncated and unknown headers are rejected. The
  length-prefixed owner, mail, site, and description fields can be read for versions
  3.1–4.2, including the removed pre-3.5 ICQ slot. Version 4.0–4.2
  custom-field definitions, list values, flags, and GUI metadata are also parsed.
  Fixed records declared in `movieclass_old.pas`, including inline 3.0 pictures,
  are parsed for versions 1.0–3.0. Modern movie rows, pictures, and per-movie
  custom values are parsed for versions 3.1–4.2. AMC 4.2 supplementary records
  and their retained embedded pictures are represented separately. Generic
  storage dispatch and CLI import can convert supported native catalogs to JSON,
  retaining catalog metadata and embedded picture bytes. Explicit `export-amc`
  output serializes source-derived 4.2 properties, custom definitions and values,
  movie pictures, and supplementary records. Configurable read bounds cover
  file size, movie count, individual pictures, and cumulative picture bytes.
- **Verified fixtures:** genuine 3.5, 4.1 and 4.2 files cover empty and
  populated catalogs and embedded pictures. Mutations of genuine 4.2 files
  exercise corrupt-input diagnostics. Legacy sidecars still need genuine
  fixtures. See the [native format reference](../data-formats/native-amc.md)
  and [fixture guide](../../tests/fixtures/README.md).

## Behavior characterization template

Copy this section for each behavior:

```markdown
### Behavior name

- Upstream units and symbols:
- Supported upstream versions:
- Inputs and defaults:
- Output/side effects:
- Error behavior:
- Version differences:
- Golden fixtures:
- Python tests:
- Intentional differences:
```
