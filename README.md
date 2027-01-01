# AMC Python

<img src="src/amc/assets/amc-python.png" alt="AMC Python logo" width="96" height="96">

AMC Python is a cross-platform port of [Ant Movie Catalog](https://antp.be/software/moviecatalog).
Open a copy of your `.amc` collection on Windows, macOS or Linux, edit it in
a browser on your home network, or automate it from the command line.
Bring along your linked posters, custom fields, Extras and HTML templates.

[Desktop downloads](#download-packages) · [Run from source](#quick-start) · [Docker on your LAN](#run-the-web-editor-on-a-home-network) · [Migrate a catalog](docs/getting-started.md#import-an-existing-collection) · [Port mapping](#port-progress) · [All guides](docs/README.md)

**Which build do I need?** The stable desktop packages are **0.9.3**.
This page describes **main** (`0.9.5rc3`), including [changes since the last release](CHANGELOG.md#unreleased).
For the latest web workspace, run from source or rebuild the Docker service after pulling.

**Star Vintage** in [Statistics](docs/web.md) charts movie counts by
rating and release year. [SFTP backups](docs/deployment.md#sftp-backups)
can send a second copy to a server that only permits file transfers.

**Prefer the original AMC layout?** On desktop, open **View → Classic AMC…**,
enable the preset, save and restart. In the browser, choose **Workspace →
Classic AMC**. Both versions put a compact list beside the current record
and let you [restore your previous workspace](docs/amc-look-and-feel.md).
Classic uses the original File, Movie, Display, Tools and Help menus.
See [Classic desktop shortcuts](docs/desktop-workspace.md#classic-amc-commands)
and the [before and after measurements](docs/amc-visual-audit.md#measured-changes).

> [!CAUTION]
> Back up the catalog and its picture folders before testing the port.
> Work on a copy. Confirmed edits can write immediately. Check the
> [compatibility matrix](docs/compatibility.md) before moving your only collection.

## Choose how to work

| Interface | What you can do |
| --- | --- |
| [Desktop](docs/gui.md) · `amc-gui` | Switch between Table, Details, Poster, Thumbnails and a live AMC HTML template. Review imports row by row, repair picture links, manage loans, run scripts and customize shortcuts. |
| [Web workspace](docs/web.md#catalog-workspace) · `amc-web` | Browse groups, dock the movie editor beside the list, paste artwork, edit a selection, compare catalogs and undo individual field changes. Configure reader and editor access separately. |
| [Phone and tablet](docs/web-mobile.md) | Switch to a compact movie list, save a screen profile and use touch controls. On supported browsers over HTTPS, [install the web app](docs/web.md#install-and-share) or [scan a barcode](docs/web.md#barcode-search-and-offline-copies) to search media labels. The app needs the server online. |
| [Command line](docs/cli-examples.md) · `amc` | Inspect an old catalog, scan media folders, merge imports, find duplicates, export checked movies and automate backups. Use [JSON output and exit codes](docs/cli.md) in scripts. |
| [REST API v1](docs/web.md#http-api) | Discover routes at `/api/v1/openapi.json`. Use a bearer token for movie and picture writes, staged imports, scoped exports and backup management. |
| [Model Context Protocol](docs/mcp.md) · `amc-mcp` | Set `AMC_MCP_KEY` in Docker for authenticated HTTP or SSE. Install the optional `mcp` extra for a local stdio client. Search movies, record loans, preview OMDb changes and export data. Connected clients can modify the catalog. |

### Coming from Ant Movie Catalog?

Start with [where familiar commands moved](docs/familiarity.md). For example,
to order *Episode 2* before *Episode 10*, choose **Preferences → Displayed title**
on desktop or [**Preferences → Catalog page**](docs/web-natural-order.md) in the browser.

- **Build a collection.** [Import media](docs/gui.md#import-media-files), combine multipart movies, link or embed covers, and keep editions and supplementary files together. [Review the results](docs/workflows.md) before merging another collection.
- **Work through a list.** In the web editor, [dock the form](docs/web-clipboard.md), [apply batch changes](docs/web-batch.md) or [edit a script or HTML template](docs/web-source-editing.md). Use [printable reports](docs/web.md#printable-reports) for a paper copy.
- **Share and recover.** Configure [private access](docs/web.md#private-catalogs-and-reader-accounts), switch between [approved catalog files](docs/web-history.md), [compare two copies](docs/web-sync-review.md) and [review or undo changes](docs/web-maintenance.md).
- **Personalize the browser.** Choose light or dark mode, [save settings by device](docs/web-preferences.md), adjust [keyboard and touch controls](docs/web-accessibility.md) and [picture defaults](docs/web-picture-settings.md). Use [Bugs](docs/web.md#bugs-and-diagnostics) to investigate problems.

## Quick start

With a [desktop package](#download-packages), choose **File → New Catalog**,
save as `movies.json` for Unicode titles and choose **Add Movie**.

From a checkout, use Python 3.10 or newer. The desktop requires Tk
([Linux installation](docs/gui.md#tk-installation)). In a fresh working directory
at the repository root, run the following with a new catalog filename.

```bash
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e .
amc -c movies.json add "The Apartment" --year 1960 --director "Billy Wilder"
amc -c movies.json search Wilder
```

Open the same file with `amc -c movies.json gui` or run
`amc-web movies.json --host 127.0.0.1` and visit <http://127.0.0.1:6910/>.
This starts a local read-only browser. Follow [Enable browser editing](docs/web.md#enable-browser-editing)
to allow changes. Omitting `--host` exposes the service on all interfaces.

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

To [enable MCP](docs/mcp.md#docker-compose), set a separate random
`AMC_MCP_KEY` in the same `.env` and rebuild. This publishes
`http://192.168.1.50:6911/mcp` on all host interfaces, even if the web app
uses loopback. Clients must send the key as a Bearer token.

Keep relative poster paths intact by placing the catalog, its `.amc_pics`
folder and `Template/` together in the mounted directory.
See [picture folders](docs/web.md#pictures-in-other-folders) and
[bundled scripts](docs/deployment.md#bundled-scripts-in-the-editor).

## Port progress

The port tracks the original Delphi source, the commands people use and
the files that survive a round trip. Each answers a different question.

| Evidence | What it covers |
| --- | --- |
| [Source inventory](docs/upstream/source-inventory.md) · [archive comparison](docs/upstream/archive-provenance.md) | **847 retained files** across the original and companion trees. The [file ledger](docs/upstream/retained-files.tsv) maps 129 paths to Python subsystems, records 449 omissions and keeps 269 as references. |
| [Interface checklist](docs/upstream/interface-checklist.tsv) | **1,760 entries across 54 forms**. Follow a Delphi object or handler to its Python equivalent, desktop and web status, test references and known differences. Repeated menus and toolbar buttons can call the same command. |
| [Collector tasks](docs/V1_PLAN.md#collector-tasks) · [original interface crosswalk](docs/V1_PLAN.md#original-interface-crosswalk) | **56 tasks** connect the forms and **86 main-window actions** to user goals and acceptance checks. The [preferences comparison](docs/web-preferences-audit.md) explains where settings live. |

After grouping repeated commands and excluding inapplicable entries and
upstream stubs, **0 of 941 distinct controls are missing on the desktop and 0 on the web**
according to the [checklist definitions](docs/ROADMAP.md#original-amc-42-interface-parity).
The desktop column has **1,353 Available**, **12 Different**, **0 Partial**
and **395 N/A** entries. The [latest desktop review](docs/ROADMAP.md#original-amc-42-interface-parity)
improved all 12 remaining entries. The [look and feel review](docs/amc-look-and-feel.md)
compares the original workspace with the desktop and browser defaults.
The [visual audit](docs/amc-visual-audit.md) measures spacing, shortcuts and
menu depth against [the original declarations](docs/amc-menu-inventory.tsv).
The remaining 12 include repeated menu, toolbar and shortcut routes.
Use [Run and Apply](docs/desktop-debugger.md) for a confirmed script batch,
[choose Extra fields during paste](docs/desktop-workspace.md) or
[remember the last database query](docs/desktop-wizards.md).
The desktop recognizes [Access databases via MDB Tools](docs/desktop-import.md),
supports [optional native report design on Windows](docs/desktop-reports.md)
and lets you switch movies directly while editing a draft.
You can now [edit standard and custom fields beside the list](docs/desktop-editor.md),
[inspect watches in the editor’s Debugger tab](docs/desktop-debugger.md) and
[review a multi-movie paste](docs/desktop-workspace.md#save-paste-and-renumber).
Try [floating artwork and search without filtering](docs/desktop-workspace.md),
[page previews, charts and sorting](docs/desktop-reports.md),
[import review](docs/desktop-wizards.md), [template previews](docs/desktop-templates.md)
and [desktop display preferences](docs/desktop-media.md).
The checklist tracks whether a route exists. It does not certify identical
behavior or a successful Windows round trip. Recent additions include a
[desktop script debugger](docs/desktop-debugger.md), [database import](docs/desktop-import.md),
[custom field layouts and conflict review](docs/desktop-editor.md),
[media drop review](docs/desktop-pictures.md) and
[print design and RTF export](docs/gui.md#printing-and-language).

The web column also contains **382 entries marked Different** and **5 marked Desktop only**.
Four of those desktop-only entries open a file’s folder in the operating system.
Web editors can [browse approved server folders](docs/web-picture-settings.md)
and play local videos from the docked Extras editor. The fifth closes a native window.
Those are entry counts. A browser alternative can still take more steps or
offer fewer choices. For example, the browser
uses approved server folders for [artwork repair](docs/web-picture-settings.md).
[Duplicate review](docs/web.md) lets you compare fields, preview a merge and
confirm which copies to archive.

<details>
<summary>Original implementation checklist</summary>

**92% — 44 of 48 implementation-plan checklist items complete**

`████████████████████████████████████████████░░░░` **44 / 48**

Each item has equal weight. For release readiness, follow the
[1.0 delivery plan](docs/V1_PLAN.md) and [open work](docs/ROADMAP.md#what-is-still-missing).
The bar tracks the [original plan](docs/IMPLEMENTATION_PLAN.md) separately from feature coverage.

</details>

## Catalog and script compatibility

**Catalogs.** The [native reader](docs/data-formats/native-amc.md) covers AMC 1.0 through 4.2.
Native writes target AMC 4.2. [Windows reopen tests](tests/fixtures/README.md#amc-4232-fixture-capture-and-reopen-test)
cover specific Windows-1252 files in AMC 4.2.3.2 beta. For titles outside that
encoding use [UTF-8 JSON](docs/data-formats/json-v1.md). See the [format matrix](docs/compatibility.md)
for XML, CSV and interchange limits.

**Scripts.** The [Pascal interpreter](docs/cli.md#writing-and-testing-scripts)
reads `.ifs` scripts and shared `.pas` units at runtime. Preview changes in the
[desktop](docs/gui.md#amc-script-manager) or [browser Script Manager](docs/web.md#browser-script-manager).
Provider support depends on the script, host calls and site responses.
Live requests require explicit permission for the relevant HTTPS hosts.

The [installer script sweep](docs/v1-native-and-scripts.md#installer-script-audit)
covered all 242 scripts. It returned 105 previews, reached 116 unrecorded
requests, and stopped at 21 other places. Focused offline tests ran 174
original scripts, including 130 successful local workflows or recorded lookups.
The [per-script ledger](docs/script-results-v1.tsv) records
the tested workflows, no-match cases, and dated live results.
See the [verified script set](docs/v1-native-and-scripts.md#verified-v1-script-set)
and [distribution notices](THIRD_PARTY_NOTICES.md) for what ships.

## Download packages

For testing on copies, see the [0.9.5 RC 2 guide](docs/rc-0.9.5.md) and [RC 3 development checks](docs/rc-0.9.5.md#rc-3-development-checks).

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
