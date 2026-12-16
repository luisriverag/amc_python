# Getting started

This guide takes a new user from a source checkout to a small, backed-up catalog.
AMC Python is currently a prototype, so work on copies when migrating an existing
collection.

## Requirements and installation

For a downloadable build, see the [CI package guide](packages.md). CI bundles
include the Python package and platform dependencies for offline installation.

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

On desktop, use **File → Open Catalog** to open the original `.amc` file.
AMC 4.2 catalogs can be edited directly. For a migration or a format change,
work on a copy or select **File → Import Catalog** in the destination
catalog and review the merge before applying it.

Inspect or validate a source without changing it first:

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

Create a validated backup before bulk imports, renumbering, or format experiments:

```console
amc -c movies.json backup movies.backup.json
amc -c recovery.json restore movies.backup.json
amc validate recovery.json
```

`restore` replaces the selected catalog. Restore to a new file first and open it
before replacing the working copy. Backup and restore copy the catalog bytes.
Keep separately dated copies of the original source, JSON and linked files
outside the project directory.

## Choose an interface

- Continue with `amc -c movies.json COMMAND` for scripting and complete command
  coverage.
- Run `amc-gui movies.json` (or `amc -c movies.json gui`) for the editable desktop
  interface described in the [desktop guide](gui.md).
- Run `amc-web movies.json --host 127.0.0.1` for local browser browsing or REST API access.
  To turn on editing, follow the [web guide](web.md#enable-browser-editing).
- For an agent client, install the optional extra and configure the
  [MCP server](mcp.md).

## Next steps

- Use `amc -c movies.json export-xml catalog.xml` to create an interchange copy.
- Read the [JSON v1 contract](data-formats/json-v1.md) before producing JSON from
  another program.
- Use the [documentation index](README.md) to find format, architecture, and
  contribution references.
