# Getting started

Use the desktop package for an interactive catalog or install from source
for the CLI and web server. Work on a copy when migrating. AMC Python
saves confirmed edits immediately.

## Try the desktop changes after RC 1

A fresh profile opening a missing default catalog
shows **Get started** once. Reopen it from **File → Get started**. Choose
**Explore a sample collection** and select a parent folder. AMC creates a
new **AMC Sample** folder. Try searching for Glass, editing its title and
pressing Undo. Explore the fictional editions, posters, loan, Shelf field
and Extra. Edits save to the sample. Choose **Restore portable backup**
and select its `Reset.zip` to start again in another folder.

**Show more tools** reveals workspace, backup and command help. **Continue**
appears when the last catalog is available and differs from the open file.

### Migrate a working copy

1. Keep a separate backup of your original files. Choose **File → Migrate
   an AMC collection**. Check the suggested paths or browse to a trusted
   local AMC, XML, JSON or CSV file. Discovery checks common folders only.
2. Optionally select your AMC data folder. Choose **Preview**. Check the
   counts and paths. Resolve missing or unsupported linked pictures before
   continuing. Leave the data folder blank if its settings cannot be read.
3. Choose **Create working copy**, pick a parent folder and confirm the new
   path. AMC checks the restored movie numbers, metadata and picture content
   against what it read in the preview. It opens `Collection/catalog.json`.
   Inspect accented text, loan details and Extras alongside the original.
   Native AMC input uses Windows-1252. [Format limits](compatibility.md)
   still apply. Linked pictures get new names. Video files stay in place.
4. Read `migration.json` for hashes and recovery steps. The optional
   `AMC.workspace` maps supported display settings from `prefs.xml`. Save
   your current workspace before trying it via **View → Load Workspace**.
   Files directly inside Scripts (.ifs, .pas) and Templates (.htm, .html,
   .tpl) go into `Review` for manual inspection. AMC leaves them inactive.
5. To return to the original, close the copy and reopen the source in its
   original application. To reset the converted collection, restore
   `original-copy.zip` through **Get started**. This archive contains the
   initial JSON conversion and pictures. Keep the original file, workspace,
   media and review folders separately.

### Take your collection with you

You can open, edit and back up a local catalog offline without an account.
Use **File → Save As** to keep a readable JSON copy. Use **Portable
Collection** to carry the catalog and its pictures together and **View →
Save Workspace** for a separate settings file. Restore into a new folder
and check pictures and movie counts before retiring the old copy. Keep
your own media backups. Online lookups and update checks need connectivity.

## First launch on desktop

1. Install the [package for your platform](packages.md#native-desktop-packages).
   The desktop packages include Python and Tk.
2. Choose **File → New Catalog** and a new filename in a writable folder.
   Choose JSON for multilingual text or AMC 4.2 for the tested Windows-1252
   workflow. To bring in an existing collection, [follow the migration steps](#import-an-existing-collection).
3. Choose **Add Movie**, enter a title and confirm. Close the app and use
   **File → Open Catalog** to check the saved file. The packaged app's
   default catalog lives beside your user preferences.
4. Try [finding and selecting movies](gui.md#selection-and-catalog-shortcuts)
   and [organizing editions and shelves](workflows.md#manage-copies-and-personal-information).

## Requirements and installation

For an offline Python installation, see [platform bundles](packages.md#offline-python-bundles).

AMC Python requires Python 3.10 or newer. From the repository root, create an
isolated environment and install the package:

```console
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .
amc --help
```

On Windows PowerShell, activate the environment with
`.venv\Scripts\Activate.ps1`. Pillow and `tkinterweb` are installed
automatically. The desktop interface additionally requires Tk; see the
[desktop guide](gui.md#tk-installation) for operating-system-specific
details.

## Create and inspect a catalog

The CLI defaults to native `catalog.amc` in the current directory. If
`catalog.json` already exists and `catalog.amc` is absent, the CLI keeps using
the JSON catalog. Use `--catalog`/`-c` to choose a file explicitly.

```console
amc -c movies.json add "The Apartment" --year 1960 --director "Billy Wilder"
amc -c movies.json add "Alien" --year 1979 --director "Ridley Scott"
amc -c movies.json list
amc -c movies.json search alien
amc -c movies.json stats
```

Run `amc COMMAND --help` before using an unfamiliar operation. Commands report
usage and operational errors with exit status 2. Invalid results from `validate`
use exit status 1. See the [command-line contract](cli.md).

## Import an existing collection

Keep the original file unchanged and import into a new JSON catalog. Choose the
command based on the source:

| Source | Recommended command | Notes |
| --- | --- | --- |
| Ant Movie Catalog XML export | `amc -c movies.json import-xml catalog.xml` | Preferred migration path. |
| Another JSON, XML, or CSV catalog | `amc -c movies.json import catalog.xml` | Merges into the destination; collision policies are configurable. |
| Native `.amc` catalog | `amc -c movies.json import catalog.amc` | Read-only conversion; support is still being verified. |
| A directory of media files | `amc -c movies.json import-media Movies/ --recursive` | Creates entries from filenames and portable media facts. |

On desktop, use **File → Open Catalog** to open a **copy** of the `.amc` file.
AMC 4.2 catalogs can be edited directly. For a migration or a format change,
work on a copy or select **File → Import Catalog** in the destination
catalog and review the merge before applying it.

For DVD Profiler XML, GCstar, Kodi NFO or Jellyfin use the
[dedicated desktop importers](workflows.md#import-from-another-application).
The Jellyfin tests use simulated responses. These importers handle metadata.
Keep the source artwork separately.

Inspect or validate a source before editing it.

```console
amc inspect catalog.amc
amc validate catalog.xml
```

### Verify an Ant Movie Catalog migration

1. Copy the original catalog and its linked images into a backup, keeping their
   relative layout. Create the JSON catalog beside the working source copy so
   existing relative picture references still resolve.
2. After import, run `amc validate movies.json` and `amc -c movies.json stats`.
   Compare the movie count with AMC and spot-check accented titles, loans,
   custom fields, and linked and embedded pictures in the desktop app.
3. Keep JSON as the working format. To test interchange with AMC 4.2.3.2 beta on
   Windows ANSI code page 1252, export to a separate file with
   `amc -c movies.json export-xml review.xml --encoding windows-1252`.
   Open `review.xml` in AMC and keep its referenced image sidecars beside it.

The [compatibility matrix](compatibility.md) lists the versions, field families,
and locales checked. Native `.amc` export was verified with AMC 4.2.3.2 beta
on Windows-1252. CSV is a flat
spreadsheet format and omits the structures needed to reconstruct native custom
fields and supplementary records.

## Back up and restore

If a trusted 0.8.1 portable backup lacks Extra pictures, the desktop can
remove the missing links from a new copy. Cancel if unsure of the version.
Keep the original ZIP and use the private `missing-extra-pictures.json` report
to find and relink the originals. Recovery cannot recreate omitted files.
The CLI offers the same option with `portable restore Folder --recover-legacy-extras`.
Main posters and checksums must still pass validation.

| Need | Choose | What to keep separately |
| --- | --- | --- |
| Undo a recent field edit | [Selective Rollback](workflows.md#restore-a-field-without-discarding-later-work) within the current session | A backup for changes outside undo history |
| Recover after a failed edit | [**File → Backups**](gui.md#backups) or [recover-latest](cli.md#recovering-an-automatic-snapshot) | Linked pictures and media |
| Preserve the exact catalog file | **File → Backup** or the commands below | All external files |
| Move to another computer | **File → Portable Collection** or [portable pack](cli.md#portable-collections) | Video files, separately linked Extra artwork [in 0.8.1](cli.md#portable-archive-changes-in-082), template dependencies, scripts you did not add, and preferences |

A portable ZIP contains a JSON working copy, movie and Extra pictures and any selected
templates and scripts. Restore to a new folder. Check the restored titles, pictures,
loans and custom fields with the old drive disconnected. Keep the ZIP
private because it is unencrypted and can contain personal details.

For a catalog-only backup before a bulk edit, run

```console
amc -c movies.json backup movies.backup.json
amc -c recovery.json restore movies.backup.json
amc validate recovery.json
```

`restore` replaces the selected catalog and first keeps the current file. Restore to a new file first and open it
before replacing the working copy. Backup and restore copy the catalog bytes.
Keep separately dated copies of the original source, JSON and linked files
outside the project directory.

## Choose an interface

- Continue with `amc -c movies.json COMMAND` for the [CLI operations](cli.md).
- Run `amc-gui movies.json` (or `amc -c movies.json gui`) for the editable desktop
  interface described in the [desktop guide](gui.md).
- Run `amc-web movies.json --host 127.0.0.1` for local browser browsing or REST API access.
  To turn on editing, follow the [web guide](web.md#enable-browser-editing).
- For Docker, [choose a service](deployment.md#choose-a-service) before copying any files.
  You can keep an existing catalog, its linked artwork and its templates together.
- To move a browser layout separately from a collection, use [Transfer settings](web-preferences.md#transfer-settings).
  Keep a separate backup of catalog records, pictures, templates and scripts.
- For an agent client, install the optional extra and configure the
  [MCP server](mcp.md).

## Next steps

- Use `amc -c movies.json export-xml catalog.xml` to create an interchange copy.
- Read the [JSON v1 contract](data-formats/json-v1.md) before producing JSON from
  another program.
- Use the [documentation index](README.md) to find format, architecture, and
  contribution references.
