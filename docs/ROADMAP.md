# AMC Python roadmap

The source checkout reports **0.9.5rc3**. The [unreleased changes](../CHANGELOG.md#unreleased)
include the [web preferences guide](web-preferences.md) and [LAN deployment instructions](deployment.md#choose-a-service).

**Current release — [0.9.3](../CHANGELOG.md#093---2026-12-24).** The [desktop](gui.md)
and [web](web.md) guides describe what works today. The
[compatibility matrix](compatibility.md) records format limits, and the
[implementation plan](IMPLEMENTATION_PLAN.md) tracks evidence for the original port.

The [0.8.2 maintenance release](data-formats/round-trip-checks.md) delivers
the first export, sync and recovery safeguards. Remaining 0.8.2 engineering
tasks carry forward to the next checkpoint.

[0.9.3 RC 1](https://github.com/luisriverag/amc_python/releases/tag/v0.9.3-rc.1)
adds guided migration, desktop and browser improvements, and recovery for
older backups. See the [verification report](https://github.com/luisriverag/amc_python/releases/download/v0.9.3-rc.1/verification.md).
See the [proposed checkpoints from RC 1 to 1.0](V1_PLAN.md#from-rc-1-to-10)
for testing priorities and release criteria.

0.9.3 was published before the checks that need people, devices or the original
program. The [0.9.3 RC 1 checklist](rc-0.9.3.md) lists them, and they carry
forward. The four original port checks stay open pending the
external evidence listed in the [implementation plan](IMPLEMENTATION_PLAN.md#open-evidence).

## Testing 0.9.3

The [per-catalog view setting](workflows.md#personalize-the-desktop) is opt-in.
The keyboard check restores the offline sample and returns to a saved
search, selected row and tab. A separate [large-catalog check](familiarity.md#release-regression-checklist)
exercises 100,000 rows. Desktop regression tests cover reused numbers,
deleted movies, moved files, replacements and partial batch selections. The [Windows kit](packages.md#windows-acceptance-kit)
provides separate test profiles for installed-build checks. Verify the
remaining [collector tasks](familiarity.md#release-regression-checklist)
with real participants. See the [offline replay instructions](verification-0.9.2.md#additional-offline-replays)
for the script sample.

## RC 3 verification

Use [the RC 3 checklist](rc-0.9.5.md#rc-3-development-checks) on a copy.
The [script comparison](v1-native-and-scripts.md#script-fields-batches-and-selected-files)
covers the English captions, field aliases, ratings, batch selection, static
values and file properties. Five retained installers now exercise acceptance
up to a simulated request. Compare localized captions and settings across
runs with installed AMC. Stream metadata remains open.

The desktop can underline the row under the pointer and cycle tags from
checkboxes. The browser has keyboard access to nested Classic menus and
keeps command search visible as the viewport shrinks. The Chromium print
check renders two selected A5 cards with a long title, missing poster,
custom fields and separate groups in grayscale, exports PDF and checks
that the catalog bytes stay unchanged. Archive checks cover reserved
Windows names with spaces and filenames over 255 UTF-8 bytes.

### Repeatable workflow timings

Run `python tools/benchmark_catalog.py 10000 --workflows --runs 3` on a
desktop or virtual display. Repeat at 50000 and 100000. Use the same tool,
Python, machine and display for both revisions, varying only the source
directory in `PYTHONPATH`. Compare the JSON lines with `regressions` in
[benchmark_catalog.py](../tools/benchmark_catalog.py). Repeat increases
above 10% before attributing them to a code change.

The tool opens a temporary JSON catalog, refreshes the actual desktop,
displays 12 linked JPEGs, toggles Checked for one release year out of 100
and rotates a full set of five backups. Values are median seconds per
operation. The edit includes its own safety copy. Rotation is timed
separately. This workload needs the backup API available in RC 2.
Keep the older 0.8.1 comparison for the original five measurements.

### RC 3 performance investigation

On 1 January 2027 the [hosted benchmark](https://github.com/luisriverag/amc_python/actions/runs/53106884773)
at `3740a8e` stayed within the 10% limit against 0.8.1. The separate
workflow test below ran on Linux, AMD EPYC 9V74, Python 3.12.14 and
a virtual display. These are three-run medians in seconds for the
second pass, measuring the development build before RC 2 at each size.

| Movies | Revision | Refresh | 12 posters | Filtered edit | Rotate |
| ---: | --- | ---: | ---: | ---: | ---: |
| 10,000 | RC 2 | 0.156 | 0.211 | 1.547 | 0.585 |
| 10,000 | 3740a8e | 0.048 | 0.283 | 1.587 | 0.451 |
| 50,000 | RC 2 | 0.867 | 0.203 | 6.333 | 2.307 |
| 50,000 | 3740a8e | 0.214 | 0.219 | 7.090 | 2.553 |
| 100,000 | RC 2 | 1.852 | 0.213 | 16.518 | 4.957 |
| 100,000 | 3740a8e | 0.439 | 0.268 | 13.691 | 5.545 |

The first pass ran alongside other checks. Only browsing 100,000 movies
exceeded the threshold on both passes. Profiling showed most preview time
went into resizing. The subsequent change lets the JPEG decoder reduce
large images before the final Lanczos resize. In a separate 1,000-movie
check, the median for 12 covers over ten passes fell from 0.279 to 0.112
seconds. These synthetic timings depend on image size and machine load.

## Work that can proceed unattended

The [1.0 work register](V1_PLAN.md#work-register) tracks the full acceptance plan.
Use these smaller deliverables for implementation and repeatable local or CI checks.

| Area | Pending work that can proceed with synthetic fixtures or available runners | Completion check |
| --- | --- | --- |
| Script compatibility | Add recorded no-match, multiple-result, detail, and artwork responses for priority bundled importers. Fix the Pascal and host operations these expose. Exercise cancellation, locked fields, preview, apply, reopen, and Undo. Keep per-script status and original bytes visible. | Run without provider access and report the 242-script sweep with the exact recordings and source revisions. |
| Script management | Done: review and install a script with its shared units as one step, undo an interrupted update, and go back to an older version. The browser checks selected scripts and companion units and flags unsupported operations before preview. | An interrupted update leaves the earlier runnable revision in place. |
| Native catalog and recovery | Expand genuine fixture checks for raw dates, encodings, unknown sections, Extras, and artwork. Exercise long paths, case and normalization clashes, damaged archives, backup retention, and supported conversion warnings. | Compare reopened values and picture bytes and show the original survives each failure. |
| Catalog sync | Done on the desktop and command line: settle deletion versus edit, copy new movies, pair by hand with custom fields and retired IDs, compare loans, pictures, Extras and settings, save the common copy, and undo. Done in the browser: upload the other and common copies, review differences and download all three catalogs as a ZIP. | A confirmed mapping changes only selected fields. Retry after a stale comparison or a failed second write leaves both catalogs recoverable. |
| Desktop polish | Exercise browsing, editor shortcuts, filtered selection and Undo at large fonts and narrow sizes. Ask native speakers to review the Spanish and French texts. | Verify keyboard paths and layout with real Tk widgets at several scales and with both languages. |
| Web and mobile | Cover all layouts, phone keyboard space, filtered return, paging, batch actions and media workflows in browser emulation. Done: Spanish and French on every page. | Test the same actions at desktop and narrow widths, including repeat submission, session expiry and lost selection. |
| Reports and templates | Add print fixtures for long titles, missing artwork, custom tags, page breaks and old template inputs. Render in grayscale and compare the selected movie IDs, page settings and content. | Preview is read-only and the offline output contains the intended scope. |
| External imports and media | Synthetic cases for DVD Profiler, GCstar, Kodi, CSV and Jellyfin exist. Compare them with genuine exports. Exercise moved drives, multi-disc editions and ambiguous matches with disposable media trees. | Rerunning the import avoids duplicates and ambiguous relinks require a review. |
| Web access and integrations | Expand role, permission and revocation tests across web, API and MCP. Exercise CLI exit codes, pagination, repeat writes, and safe failure on unreadable input. | Responses and saved state agree across supported entry points and rejected actions leave the catalog unchanged. |
| Performance | Repeat matched benchmarks with desktop refresh, poster browsing, filtered batches and backup rotation. Compare with the accepted baseline at 10k, 50k, and 100k movies. | Record machine, dataset, method, and three-run medians. Investigate repeatable increases above 10%. |
| Packaging | Verify the wheel, source archive, Windows acceptance kit, and native matrix on the exact candidate. Reconcile shipped dependencies, script inventory, and notices with the artifacts. Run hosted install and rollback when the matching CI artifacts and dispatch access are available. | Identify the tested revision, assets, checksums, and platform-specific results. |

Original AMC save and reopen, live provider and authorized Jellyfin checks,
physical phone and screen-reader acceptance, and first launch of a
browser-downloaded macOS package remain separate acceptance checks.

## Gaps found in the interface review

The [interface checklist](upstream/interface-checklist.tsv) compares every original
control with the desktop and web. After the web control review,
0 of 941 distinct controls are missing on the desktop and 0 on the web. Partial and Different include browser alternatives with limits. These counts do not measure complete desktop parity. When
the review began, 422 were missing on the desktop. The latest review matched
the remaining 49 distinct desktop controls to commands and regression tests.
The review of 99 partial desktop rows brought the Different count to 243.
The next pass checked all 243 against the forms, handlers and desktop
workflows, leaving 103 differences. The following review reduced that to
79, then 62, 53, 39, 29 and 19. The review of 19 moved seven more to Available. A further pass improved all 12 remaining entries while retaining the limits below.
The desktop now has **1,353 Available, 12 Different, 0 Partial and 395 N/A**.
The web column has **955 Available, 382 Different, 418 N/A and 5 Desktop only**.
Counts include each menu, toolbar and action row.

The latest browser pass moved 93 rows from Different to Available across
print preview (31), the catalog (14), script properties (11), preferences (8),
sorting (8), loans (8), statistics (7) and the HTML template editor (6).
See the [control checklist](upstream/interface-checklist.tsv) for the tests
and remaining differences. Desktop improvements in this pass retain the
limits listed below.

| Latest review by workflow | Reviewed | Moved to Available | Still different |
| --- | ---: | ---: | ---: |
| [Script Manager, lookup and related commands](desktop-debugger.md) | 7 | 0 | 7 |
| [List layout, preferences, movie fields and pictures](desktop-editor.md) | 1 | 0 | 1 |
| [Reports and charts](desktop-reports.md), [templates](desktop-templates.md), exports and catalog properties | 1 | 0 | 1 |
| [Movie clipboard and numbering](desktop-workspace.md) | 1 | 0 | 1 |
| [File, media and database import](desktop-wizards.md) | 2 | 0 | 2 |

See the [look and feel review](amc-look-and-feel.md) for the sixteen visual priorities,
implemented changes and checks still requiring installed builds. Both the
desktop and web now offer a reversible Classic AMC workspace.
The latest changes preserve selection through script updates, reuse reviewed
results, validate picture names at Apply, add number shortcuts, accept
nonconsecutive printed pages and expand checked Access comparisons.

The largest remaining group is scripting. Test the original scripts against
the supported interpreter and compare stepping, result selection and Apply.
The five differences outside scripting cover native FreeReport rendering,
retaining picture files for Undo, unique movie numbers and two controls for
checked Access queries. The four Paste routes support choosing individual
Extra fields. Protected values and foreign paths remain excluded.
Desktop navigation supports direct row and thumbnail clicks
during a draft. The Windows designer, compiled help and clipboard workflows
still need hands-on verification with the original installation.
Verify movie and chart clipboard exchange with an installed Windows build.
The checklist records the specific behavior and test for each entry.
Prioritize direct comparisons on installed builds, particularly debugger
stepping, custom layouts, import and printed pagination. See the [desktop
instructions](gui.md) for the current behavior. Update the matching
checklist rows and tests with each change.

| Order | Area | Work to do |
| --- | --- | --- |
| 1 | Code structure | Done: `gui.py` is split into [one module for each area](architecture.md). The Script Manager and the movie form are classes, and the main window and its menus are built in sections. The longest function left is the HTML template export. Split the others when their area changes. |
| 2 | Extras | Done on the desktop: work with several Extras at once, sort, copy, paste, import files, and open links and pictures. Done on the web: change, check, remove, copy and sort several Extras, and show links and pictures. Done: thumbnails on the desktop. Done on the desktop and web: groups, and sorting by several fields in one or many movies. Done on the web: upload pictures, create Extras from pictures, and move to the previous or next Extra. Done: thumbnails, display settings and changing several fields on the web, and sorting for display only. |
| 3 | Movie entry | Done: set default values for new movies and Extras. Done: suggest catalog values for fields such as country, category and media type. Done: edit those lists and their options. Done: list options, several values, templates and media properties for custom fields, with definition files. Done: change a movie's number or swap two. Done: choose the displayed title and how to treat leading articles. Done: read extra values of an import and make custom fields of them. |
| 4 | Import and export | Done: map CSV columns, choose rows and update existing movies only. Done: choose and order CSV export columns, and set quoting, line breaks and column titles. Done: export SQL. Done: choose what exports do with pictures, and copy Extra pictures with HTML templates. Done: resize copied pictures in HTML template exports. Done: remember the last choices of each export, save named settings and column maps, export Extras to CSV, and sort exports and reports by three fields. Done: choose what an import does with pictures and Extras, and import CSV files without headings. Done: replacement lists for file names, and saved media import choices with fields, numbers and duplicates. Done: fill custom fields from CSV and media files. Done: sort the rows of the import review, and empty the replacement list. Done: read languages, subtitles and audio channels from media files. Done: notes in the import review, match by any field, reload the file and choose its text encoding. Web editors can import selected columns and filtered rows from SQLite snapshots and approved PostgreSQL tables. |
| 5 | Pictures | Done: convert, resize, relink and remove pictures across a selection or a catalog, with a preview and Undo. Done: show picture size, format and path in the viewer. Done: choose storage when setting, dropping or pasting a picture. Done: rename copied pictures and export many pictures under chosen names. |
| 6 | Loans and statistics | Done: manage loans and the borrower list, and lend or return groups. Done: show statistics as charts, with custom and Extra fields, and save them as PNG, SVG or CSV. Done: copy the numbers, remember the chart options, and copy the chart picture on Linux. |
| 7 | Web | Done: edit catalog properties. Done: renumber movies. Done: a preferences page, About and Help. Done: delete custom fields and change their type, position and default. Done: choose selected movies for exports and reports. Done: accept dropped pictures, copy pictures with HTML exports, and show any field as a table column. |
| 8 | Scripts | Done: skip one movie and exclude single changes in the preview. Done: filter by language. Done: search in the desktop editor. Done: edit script properties in a form. Done: restore default options. Done: run on all, checked or shown movies, leave out single changes of Extras, lock fields from a list, start new scripts and list recent ones. Done: windows for the questions of a script, and safe updates with older versions. Web previews support statement stepping, breakpoints and scalar watches. |
| 9 | Search and grouping | Done: group by any field, first letters, date part and number range, with group options, on the desktop, web and command line. Done: insert field names and operators in Advanced Search. Done: edit the list of web search addresses. Done: group headings in thumbnails, and any number of sort fields on the desktop. Done: [search expressions](search.md) of the original program, with Extras. |
| 10 | Preferences | Done: change shortcuts, file window folders, the number of recent catalogs, the proxy, startup, questions, double-click and new movie choices in Preferences pages. Export choices are saved too. Media import choices are saved too. Done: set a default color tag and picture for new movies. Done: set how to keep script pictures. Done: check boxes in thumbnails, and display choices for each browser on the web. Done: Spanish and French in every window and on every web page, with common error messages. Windows appearance settings without a Tk counterpart are marked N/A. |
| 11 | Templates and printing | Done: list recent templates, and add New and Save to the editor. Done: show movie lists, Extra lists and pictures in the web preview, and stored Extra pictures in print layouts. Done: sort web reports. Done: list the template tags and save templates on the web. Web reports can be downloaded as text-only RTF. |

Compare the riskiest rows with the original program on Windows. The review read
source code only.

### What is still missing

The most useful work comes first. The checklist names the exact controls.

#### Web GUI gaps (feature and UI parity with the desktop)

1. ~~**Full HTML template export**~~ — done: `/manage/html-export`.
2. ~~**Optional movie number on Add form**~~ — done: number field on the Add form.
3. ~~**Batch movie editor**~~ — done: `/manage/batch-edit` with per-field inputs for selected movies.
4. ~~**Catalog health check**~~ — done: `/manage/health`.
5. ~~**Duplicate review**~~ — done: `/manage/duplicates` supports field-by-field comparison, merge preview and dismissal.
6. ~~**Picture management**~~ — mostly done: `/manage/assign-pictures` (batch folder assign), `/manage/convert-pictures` (move, resize, embed, copy, export to folder). Filter repair candidates, inspect thumbnails and select which pictures to repair. The health check also supports embedding a replacement upload and clearing broken links.
7. ~~**Export NFO**~~ — done: batch selection → Export NFO downloads a ZIP of `.nfo` files.
8. ~~**Portable collection**~~ — done: `/manage/portable`.
9. ~~**Catalog sync on the web**~~ — done: `/manage/sync-start` prepares copies; `/manage/sync` shows differences with per-row choice selects and applies them.
10. ~~**Search site links per movie**~~ — done: detail page already shows links; `/manage/search-sites` lets editors configure them without restarting.
11. ~~**Script Manager (persist recent scripts)**~~ — done: recent scripts are saved to `web-recent-scripts.json` after each run and loaded on startup; the script manager page merges session-local and global recent lists. Background previews can pause at messages and step through statements.
12. ~~**Pictures from media files**~~ — matching pictures can become Extras during media import.
13. **Media details** — AVI, DVD IFO and Blu-ray CLPI metadata are supported where available. Physical disc verification remains open.
14. ~~**Import review (NFO folder)**~~ — done: `/manage/import-nfo` scans a folder (optionally recursive) for `.nfo`/`.xml` files, previews the found movies, and merges them. The import form also reads SQLite snapshots and configured PostgreSQL sources.
15. ~~**Editors**~~ — live syntax colors for scripts and templates and a statement debugger with Step and Continue.
16. ~~**Printing**~~ — live samples, up to 16 columns, page numbering, poster thumbnails, RTF downloads and local recovery of readable FreeReport field tags. Native layout rendering remains unsupported.
17. ~~**Web sorting**~~ — done: up to 64 sort levels across the catalog, reports and exports.
18. ~~**Web templates**~~ — done: the export form now shows a "saved template" dropdown populated from the template store. The uploaded file still takes priority; the saved template is used as a fallback.

The browser provides contextual help on key pages and credits under About.
Custom fields use a responsive grid with browser-specific ordering, width and
height controls. The original pixel-based desktop positions stay in the file.
Recent Catalogs links to configured servers. Disc verification, native clipboard
access on restricted browsers and installed desktop testing remain open.

### Work batches after 0.9.3

Each batch has three parts that can be built at the same time. A batch starts
when the one before it is merged and tested. Reports of data loss or access
problems come first.

| Batch | Work |
| --- | --- |
| 1 | Statistics charts. Script tools. Templates and printing. |
| 2 | Search and grouping. Extras. Saved import and export settings. |
| 3 | Custom field options. Movie entry and media import choices. Preferences. |
| 4 | Check every checklist row against the program. Speed, keyboard and phone layouts. Review the changes since 0.9.3. |
| 5 | Script compatibility with recorded responses. Script choice windows and updates. More import test cases. |
| 6 | Backup and recovery. Catalog sync. Access rights on the web, API and MCP. |
| 7 | Spanish and French text. Original search expressions. Display options. |

Backup and recovery of batch 6 are done: a list of all backups, a preview of each restore, and
readable messages for failed saves. Still open: make portable archives in the browser, choose
automatic dated copies for the web server, and test real removable drives and other computers.

The Spanish and French part of batch 7 is done. Still open: 386 rare technical messages,
the guides and exported HTML files are in English, and native speakers have not reviewed the texts.

The access rights of batch 6 are done. `web_access.py` lists every web address with the rights it
needs, and a test tries each one. Still open: hide single fields from readers, and keep reader
accounts outside environment variables.

Batches 1 to 4 lead to 0.9.5. Comparing with the original on Windows, installed
apps, physical phones, screen readers and live services still need people.

## User experience first in 0.9.3

Start with everyday collection tasks. The next checkpoints are migration
and recovery in 0.9.4, scripts and metadata in 0.9.5, then release readiness
in 0.9.6. Address data loss and access-control defects as soon as they appear.

| Priority | Workflow | Acceptance check |
| --- | --- | --- |
| 1 | Browse and edit | Search, filter and select several rows. Edit and undo without losing the focused movie, scroll position or selection when those rows remain visible. Repeat after sorting and reopening. |
| 2 | Change several movies | Show the selection and affected count before applying. Make clearing deliberate, preserve input on failure and let the user undo the batch once. Check edits, loans, scripts and pictures. |
| 3 | Use the keyboard | Complete search, movie and Extra edits, save, cancel and undo without a mouse. Check focus, screen readers and scaling on installed desktops. |
| 4 | Use the web catalog on a phone | Find a movie, edit, return to results and revoke access on a physical phone. Check touch targets, focus and narrow layouts in reader and editor sessions. |
| 5 | Review visual consistency | Compare desktop and web empty, busy, error and selected states. Check translated labels, legibility, contrast and print output. |

Development after RC 1 includes a live change count, explicit clearing and
an Undo hint in the desktop batch editor. Refresh retains the focused row
within a surviving selection. The poster grid keeps its scroll position
when an edit or Undo leaves the same movies on the page.

### UX implementation after RC 1

- [x] Simplify the main catalog with collapsible secondary filters and batch controls. Add field navigation to both movie editors.
- [x] Apply saved desktop filters in one refresh and retain web display settings through filter resets and edits.
- [x] Align the light desktop and browser palettes, improve dark table contrast and size rows using the configured font.
- [x] Reduce phone navigation clutter and enlarge touch targets. Exercise all four layouts at 320 and 390 CSS pixels.
- [x] Test keyboard field selection, focus return, skip navigation and automated browser accessibility. See the [UX audit](ui-ux-audit.md#development-after-rc-1).

The [installed desktop checks](#now-keyboard-and-layout-verification), physical
phone tests, screen-reader speech and wider dialog reviews remain open.

### Familiarity priorities

After RC 1, the development branch includes [guided migration, a sample
collection and offline recovery](getting-started.md#try-the-desktop-changes-after-rc-1)
and original command lookup. Apply the [scope freeze](V1_PLAN.md#scope-freeze-through-10)
and run the [regression checklist](familiarity.md#release-regression-checklist)
for each candidate. Collector acceptance remains open.

Keep 0.9.3 focused on familiar daily work. Start with the
[first-minute exercise and ten acceptance checks](familiarity.md#first-minute)
on a disposable copy. The following items are open for design and testing.

1. Compare a Classic AMC layout with the original window, menus, shortcuts,
   checkboxes, color tags, grouping and Extras. Record where returning
   collectors look first for each command.
2. Verify per-catalog restoration and layout reset on installed builds,
   including large catalogs, deleted movies and changed display scaling.
3. Reduce repeated typing with suggestions and defaults. Try moving between
   movies from the editor without losing drafts or changing the wrong copy.
4. Make save status, backup location, cancellation, recovery and Undo easy
   to find. Test a failed write as well as a successful one.
5. Run the same workflows with returning and new collectors. Record
   workarounds and any need to switch back to original AMC.

Review [additional proposals and optional presets](familiarity.md#proposed-improvements)
against participant feedback. Carry migration findings into 0.9.4 and
script findings into 0.9.5. Repeat the checks at 0.9.6 and on the 1.0 candidate.

## Release plan

Start with the **[1.0 delivery plan](V1_PLAN.md)**. It contains the
[work register](V1_PLAN.md#work-register), priorities, dependencies,
external inputs and [go or hold criteria](V1_PLAN.md#candidate-and-stable-release).
Use the [collector tasks](V1_PLAN.md#collector-tasks) to check what users might miss during migration and daily use.
Use the [participant sessions](V1_PLAN.md#who-to-involve-and-how-to-test) to identify overlooked needs and record gaps in feedback.
Start with the [two-copy recovery experiment](V1_PLAN.md#first-reproducible-experiment).
Use [eight milestone exit checks](V1_PLAN.md#milestone-exit-checks) to
review progress and decide when outside testing needs a packaged build.

| Proposed milestone | Main outcome |
| --- | --- |
| 0.8.2 | Prove write safety and measure performance. Target translations and catalog templates as P1 work |
| 0.8.3 | Verify the core scripts and make metadata changes traceable |
| 0.9.0 | Prove migration and recovery across machines. Three-way sync is a separate P1 enhancement |
| 0.9.1 | Complete essential desktop and web tasks and accessibility checks |
| 0.9.2 | Freeze supported features and qualify the beta |
| 1.0.0 candidates | Rehearse installation, upgrade and rollback before publication |

These are work boundaries. Combine short milestones into one tested public
build. See the [release sequence](V1_PLAN.md#sequence-and-dependencies)
for proposed checkpoints.

## Earlier milestone scope

The entries below preserve the original targets and acceptance scenarios.
0.7.3 through 0.7.9 were combined into 0.8.0. Check the
[0.8.0 verification report](verification-0.8.0.md) and
[0.8.1 workflow guide](workflows.md) for what shipped. Carry remaining work
in the delivery plan. P0 marks blockers, P1 marks planned work and P2
marks optional work.

| Target | Focus | Main outcome |
| --- | --- | --- |
| [0.7.1](#071-desktop-commands) | Data safety and desktop commands | Preserve identity through renumbering and recover from interrupted saves |
| [0.7.2](#072-templates-and-language) | Templates and language | Edit a template and preview a localized report |
| [0.7.3](#073-catalog-maintenance) | Catalog maintenance | Find errors and merge duplicates without losing fields |
| [0.7.4](#074-media-library) | Media library | Reconnect moved files and track editions |
| [0.7.5](#075-collection-insights) | Collection insights | Build smart collections and track viewing and loans |
| [0.7.6](#076-desktop-layout-and-accessibility) | Desktop layout and accessibility | Adapt the workspace to the display and input method |
| [0.7.7](#077-web-and-mobile) | Web and mobile | Browse and update a collection from a phone |
| [0.7.8](#078-migration-and-backups) | Migration and backups | Move a catalog, pictures and templates between machines |
| [0.7.9](#079-stability-and-performance) | Stability and performance | Verify large catalogs, recovery and upgrades |
| [0.8.0](#080-script-compatibility) | Script compatibility | Publish reproducible results for all 242 original scripts |

### 0.7.1 Desktop commands

See the [implementation and baseline results](baseline-0.7.1.md).
The physical display and Monterey checks remain open.

- **P0** Define a versioned data model for extensions and persistent movie
  IDs independent of display numbers. Prototype renumbering, duplication,
  merge, Save As and recovery against the [catalog rules](#catalog-compatibility-across-releases).
- **P0** Detect conflicting writes across desktop, web and CLI. Exercise
  interrupted saves and restore the last valid snapshot before adding
  new multi-record operations. Establish performance and script baselines.
- **P1** Add Copy URL and Copy File Path. Match menu availability to the
  selection and preserve editor shortcuts. Improve system picture clipboard
  support, custom fields and loans. Check cancellation and Undo.
- **Verify** renumbering preserves identity, a duplicate gets a new ID and
  a stale editor cannot overwrite another save. Test Command shortcuts on
  Intel Monterey and Windows scaling using the [keyboard checks](#now-keyboard-and-layout-verification).

### 0.7.2 Templates and language

- **P0** Build an HTML template editor with live preview and custom-field
  insertion. Keep preview separate from catalog writes.
- **P1** Add editable print layouts, page setup and import and export settings.
  Done: Spanish and French in every window and on every web page.
- **Verify** save, reopen and print a template with accented text, empty
  fields and special characters. Compare catalog contents before and after.

### 0.7.3 Catalog maintenance

- **P0** Verify backup integrity and test restoration before bulk changes.
  Run scans in the background with progress and cancellation. Commit a
  confirmed batch in one transaction or leave the catalog unchanged.
- **P0** Extend duplicate detection with side-by-side comparison, per-field
  choices and a merge preview. Show missing metadata, broken links and
  inconsistent names in a health dashboard. Preview link repairs.
- **P1** Add change history, selective rollback, copying selected fields,
  reusable batch presets, multi-field edits, regular expression replacement
  and case and whitespace cleanup. Preview conflicts between two catalogs
  before synchronizing them.
- **Verify** preserve pictures, Extras, custom fields and loans during merge.
  Test a corrupt backup, cancellation, a failed write and rollback after
  unrelated edits.

### 0.7.4 Media library

- **P0** Rescan for new, moved and renamed files. Map media roots between
  operating systems, preview unique matches and flag ambiguous links.
  Add lazy thumbnail loading and a bounded cache with invalidation.
- **P1** Extend [media inspection](compatibility.md) to more containers.
  Read duration, resolution, codecs, audio tracks, subtitles and HDR where
  available. Track resolution separately from disc format.
- **P1** Link physical and digital copies to editions. Track shelves and
  boxes, select a player and export artwork and NFO files.
- **P2** Look up editions by barcode.
- **Verify** rescanning creates no duplicates. Move a folder between systems,
  reconnect its files, replace a poster and confirm two editions stay distinct.

**0.8.1 follow-up** [Collection Insights and movie commands](workflows.md#manage-copies-and-personal-information) add edition groups, storage locations, player selection and artwork export.

### 0.7.5 Collection insights

- **P0** Build rule-based smart collections, watchlists, favorites, viewing
  history and rewatch counts. Add loan due dates and overdue indicators.
- **P1** Track franchises, box sets, missing installments, alternate titles by
  language, actor and director filmographies, wishlists and acquisitions.
  Add personal reviews, ratings and a filtered random picker.
- **P1** Show charts by decade, country, actor and director, annual viewing
  summaries, purchase history and collection value.
- **Verify** a viewing updates the annual summary and smart collections.
  Returning a movie clears the overdue indicator and retains loan history.

**0.7.5 scope** The 0.8.1 collection report adds franchises, filmographies, alternate titles, reviews, purchases and charts.

### 0.7.6 Desktop layout and accessibility

- **P0** Make common workflows keyboard accessible with visible focus,
  screen-reader labels and layouts that adapt to display scaling.
- **P1** Add light and dark themes, editable shortcuts and menus, a command
  palette, recently edited movies and saved workspaces. Support dragging
  fields and columns, collapsible panes, custom detail layouts, a scalable
  poster wall and full-screen browsing.
- **Verify** repeat the [UI audit](ui-ux-audit.md) on Windows, macOS Retina
  and Linux with empty catalogs, long titles, missing posters and large
  selections. Reopen a saved layout at a different scale.

**0.7.6 scope** 0.8.1 adds themes, seven programmable function keys, recent edits and named workspaces. See the UI audit for
remaining platform-specific verification.

### 0.7.7 Web and mobile

- **P0** Adapt [browser workflows](#web-workflow-parity) to phones and
  tablets, including checkout and return. Add account permissions, catalog
  privacy settings, read-only guest access and session revocation.
- **P1** Offer an installable web app and QR access without embedding credentials.
- **P2** Verify camera barcode scanning on physical phones. Public servers offer an opt-in offline HTML copy.
- **Verify** a guest cannot write through the UI or API. Test logout and
  revocation. If offline mode ships, test cache isolation and reconnection.

### 0.7.8 Migration and backups

- **P0** Build a migration wizard and a portable archive for catalogs,
  linked pictures, templates and any extension data. Reuse verified restore
  and path mapping. Add scheduled backups and retention.
- **P1** Add DVD Profiler and GCstar import, Kodi NFO interchange and
  Jellyfin integration. Document fields and directions for each connector.
- **P2** Add Excel interchange and Plex integration.
- **Verify** restore a Windows archive into a fresh directory on another
  platform. Compare record identities, custom values and linked pictures.
  A damaged archive must leave the existing collection intact.

### 0.7.9 Stability and performance

- **P0** Compare large catalogs with the 0.7.1 baseline. Exercise crash
  recovery, native round trips, upgrades and clean installs. Include
  diagnostic exports that redact credentials, personal data and local paths.
- **P1** Finish the interface review and user manual. Publish measured
  limits, unresolved compatibility gaps and signing status.
- **Verify** interrupt saves and upgrades on backed-up catalogs. Inspect a
  diagnostic export containing test secrets and confirm they were removed.

### 0.8.0 Script compatibility

- **P0** Publish results for every original script. Extend Pascal and host
  APIs, retain explicit network permissions and use secure credential storage.
  Protect manually locked fields when previewing and applying updates.
- **P1** Record metadata source and last update per field. Improve script
  settings, updates and provider support using the accumulated regression cases.
- **Verify** record offline replay, live provider, preview, apply and failure
  results separately for all 242 entry points. Identify unavailable providers
  and unsupported operations. Test denied network access and locked fields.

### 0.8.1 Collection workflows

The [workflow guide](workflows.md) covers selective rollback, one-way sync,
cleanup presets, collection profiles, workspaces, new importers and phone
access. Live Jellyfin testing, physical cross-platform restore and assistive
technology checks remain open. See the [release notes](../CHANGELOG.md#081)
and [verification tasks](V1_PLAN.md#collector-tasks).

## Path to 1.0

The [delivery plan](V1_PLAN.md#release-decision) proposes a stable contract
for specific workflows. The original interface and script inventories
remain in scope for comparison. Publish unsupported combinations explicitly.

| Series | Goal | Evidence to publish |
| --- | --- | --- |
| 0.7.x | Everyday collection management | Verified editing, recovery and migration workflows |
| 0.8.x | Script ecosystem and metadata providers | Reproducible script results and provider limitations |
| 0.9.x | Original AMC parity and migration | Workflow comparisons, verified round trips and documented differences |
| 1.0.0 | Stable production release | Published compatibility guarantees for supported formats, upgrades and recovery, with no unresolved data-loss failures in those workflows |

## Catalog compatibility across releases

Keep original AMC catalogs usable in both applications. Before adding data
such as viewing history or editions, test what survives a native round trip.
For information that cannot be represented safely, evaluate an optional
companion file. Decide how records stay associated after renumbering,
merges and Save As, and include any companion data in backup and restore
tests. No companion format has been adopted. See the
[format limits](compatibility.md#planned-data-and-native-catalogs).

## Released milestones and interface review

- **0.6.7** added selection shortcuts, movie clipboard and bulk edits, saved
  filters, grid options, catalog creation, backups and browser selection.
- **0.7.0** added poster tools and link repair, media playback, snapshot
  recovery, CSV options, printable reports, partial menu translations and
  shared script state across a batch.

The [interface checklist](upstream/interface-checklist.tsv) contains 1,760 entries
across 54 distinct values in the Form column. Search by form, action name or
handler. A command may have several menu and toolbar entries. The shortcut
column preserves the Delphi integer. Available means a corresponding user
operation exists. Partial means some behavior remains. Different includes
automatic saving and pasting movies as new records. Missing means no direct
counterpart. Upstream stub means the original handler is empty.
N/A marks labels, containers, hidden buttons and controls that do not apply.
Review marks controls still awaiting comparison. No row has that status now.
The comparison read the original forms and Pascal source beside the Python code.
It did not run the original program, so update a status when a test on Windows
shows something else. Generated menus and runtime key bindings
require separate checks against the Pascal handlers.

**Status** repeats the word in **Desktop**, except for upstream stubs. Change both
together, and set **Web** separately. A dash means no entry. N/A means the
operation does not apply. Text prefixed with `Caption:` comes from a form
label and still needs behavioral verification. **Target** and **Priority**
refer to planned work or retesting, even when a command is already available.
**Automated test** lists pytest selectors separated by a vertical bar.
A linked test covers part of a workflow and may leave other behavior open.

Use the [form assignments](upstream/interface-triage.tsv) to route open
desktop and web comparisons to the leads in the [work register](V1_PLAN.md#work-register).
All 54 forms have an assignment. The checklist excludes 118 separators and
bevels without commands from individual workflow review. Check their visual
spacing with the surrounding controls.

Group repeated entries by form and command when reporting progress. A control
without a command counts by its own name, and one missing entry makes the whole
control missing. `tests/tooling/test_interface_checklist.py` counts this way. It
fails when a document quotes old numbers, a status is inconsistent or a named test
does not exist. Report verified workflows and
outstanding differences separately for desktop and web. Keep unreviewed
items visible in the totals and exclude upstream stubs from parity claims.

The initial main-window review grouped missing entries under four actions.
Copy URL and Copy File Path shipped in 0.7.1. The single-movie HTML editor shipped in 0.7.2. 0.8.1 expands translations and adds reusable CSV settings. The 0.8.2 plan covers remaining messages and full-catalog layout editing.
The disabled “No recent file” placeholder already has a counterpart.
The original `ActionMovieImportCDExecute` handler is empty, so the media
inspection work in 0.7.4 is an enhancement.

## Now: keyboard and layout verification

- [ ] **Verify the installed macOS app.** Copy the app from the DMG to
  Applications on Intel Monterey and Apple Silicon. Verify the copied
  signature, open a catalog and run a bundled script with an accented
  filename. Check that Command+A selects text in Search and movies in
  results. Repeat after changing display scaling and reopening the app.
- [ ] **Verify the packaged Windows workflow.** Test opening or importing a
  catalog, searching, inspecting details, editing and saving, and returning to
  the same results. Include a filtered-out edit and a row moved by sorting.
  Use an empty catalog, a migrated catalog with custom fields and extras, and
  a large catalog with long titles and missing posters. Check wide and narrow
  windows at actual 100%, 125%, and 150% display scaling. Record the build,
  display settings, screenshots, and remaining clipping or focus issues.
- [ ] **Resolve and retest accessibility issues.** On Windows, record what
  Narrator announces for search, toolbar buttons, table rows, and Add/Edit
  Movie. Prioritize a keyboard path with meaningful labels through the
  frequent tasks. If Tk exposes only unnamed panes, evaluate an accessible
  control or equivalent navigation path and record any remaining limitations.
  On the web, verify actual screen-reader announcements, keyboard focus and
  return, WCAG AA contrast, and reflow at browser zoom. Track findings in the
  [UI/UX audit](ui-ux-audit.md).

## v0.6.5 — catalog workspace

All eight workspace workflows shipped in v0.6.5.

- [x] Choose visible columns from the desktop View menu and remember the
  selection between sessions.
- [x] Resize the desktop list and preview from the divider or View menu.
  Keep the movie selected when switching to the full-height table.
- [x] Save desktop column widths, display order, and sort preferences.
- [x] Add compact catalog controls. Provide a saved option to hide the
  desktop file toolbar and collapse the web's secondary filters.
- [x] Browse desktop movies by category, director, year, and borrower.
  Show counts and include empty values and comma-separated categories,
  following the original AMC grouping options.
- [x] Add field-based advanced search for comparisons, Boolean operators
  and custom fields alongside basic search. The [search guide](search.md)
  lists every part and the differences from the original.
- [x] Add editor navigation for pictures, custom fields, extras and current
  loan details. Keep draft fields intact when moving between sections.
- [x] Preview desktop catalog merges with additions, replacements, and
  skipped duplicates visible before applying changes.

## Release verification

Run the [coverage and reliability checks](coverage.md) on each candidate.
Keep evidence from the original application, installed packages and
collector sessions alongside the automated results.

[Desktop publisher signing is deferred](decisions.md#adr-0011-defer-desktop-publisher-signing).
The current release path through 1.0 accepts an unsigned Windows EXE,
ad hoc signed Mac apps without notarization and a standalone Ubuntu DEB.
Keep [download verification](packages.md#verify-a-download), installed-app
smoke tests and [Cosign verification](deployment.md#tagged-container-images)
in the release checks.

Starting in 0.7.1, attach the results below to each release candidate.
The cross-platform coverage floor is 80%. Ubuntu Python 3.12 has additional checks.

| Check | Evidence expected |
| --- | --- |
| Tests and coverage | All supported CI jobs pass. On Ubuntu Python 3.12 require 90% combined coverage, 93% statements and 85% branches. |
| Data integrity | Compare native fixtures before and after round trips, with no unexplained loss. Restore a backup into a clean directory and compare records and pictures. |
| Performance | Record median open, search, scroll and save times and peak memory over three runs with 10,000, 50,000 and 100,000 movies. Compare the same hardware, fixtures and cache state with 0.7.1. Investigate repeatable regressions over 10% before shipping. |
| Script compatibility | Run the [offline regression suite](#full-script-compatibility) each release from 0.7.1. Track newly failing scripts against the baseline. Record live provider checks separately. |
| Accessibility | Complete browse, search, edit, save and recovery by keyboard. Record platform and focus issues in the [UI audit](ui-ux-audit.md). |
| Packaging | Verify clean install, launch and upgrade on supported platforms. Compare published hashes, verify copied Mac ad hoc signatures and document expected trust warnings. |
| Security | Review new dependencies and network permissions. Verify denied requests, credential storage, session boundaries and diagnostic redaction where applicable. |
| Documentation | Update the changelog, affected guides, compatibility matrix and parity evidence. List deferred P1 items and remaining limitations. |


- [ ] **Verify the release commit.** Confirm the Windows/Linux test matrix
  and package jobs pass on the commit selected for release. Open the Windows
  executable, spot-check the macOS and Ubuntu packages, and confirm the CI
  artifacts include the licenses and installation instructions. State the
  publisher-signing and notarization status in the release notes.
- [x] **Publish the candidate tag.** The [RC 1 downloads](https://github.com/luisriverag/amc_python/releases/tag/v0.9.2-rc.1)
  use commit `15c3f59`. The [deployment guide](deployment.md#verified-092-rc-1-image)
  records the signed digest and catalog smoke test.
- [x] **Set the migration scope in the RC 1 notes.** The notes limit native
  export verification to AMC 4.2.3.2 beta on Windows-1252 and link the
  [migration and recovery guide](getting-started.md#import-an-existing-collection).
  Repeat these checks on the final build before stable publication.

## Original AMC 4.2 interface parity

This inventory covers user-facing workflows in the original
[help index](../src/original/Movie%20Catalog/help/index_en.html),
[toolbar commands](../src/original/Movie%20Catalog/help/toolbar_en.html),
[preferences](../src/original/Movie%20Catalog/help/options_en.html), and
[main window actions](../src/original/Movie%20Catalog/main.pas).
The [desktop guide](gui.md) describes the current implementation.
For each remaining workflow, check the original with a scratch catalog and
record the expected behavior, including selection, cancellation, and saves.

| Area | Available in AMC Python | Remaining original-interface work |
| --- | --- | --- |
| Catalog lifecycle | Open, persistent recent catalogs, reload, Save As, properties, AMC 4.2 and JSON editing, backup and restore | Compare startup choices, backup options and autosave preferences. Verify native picture links on Save As and close/reopen. |
| Main window and toolbars | Table, Details, Poster, HTML and Thumbnails layouts, resizable split, independent toolbars and status bar, saved toolbar commands, icon themes, thumbnail sizing, keyboard shortcuts | Stretch-list modes, remembered pane geometry, custom bitmap icon sets, and menu and context-menu parity. |
| Browse and select | Previous/next, random and direct movie-number navigation, select current results, check or uncheck selection, saved sorting on up to three fields with independent directions, saved visible columns, checked filters, selected-field paste and title-prefix navigation | Compare additional sort and list fields, custom-field ordering and selection behavior after reordering. |
| Group and format titles | Groups by any field with headings, counts, order, and a place for empty values | Error group placement and configurable formatted title order and styles. |
| Search | Live basic search, field filter, whole-field and inverse results, field expressions, F3 and Shift+F3, saved filters and search history | Compare field and operator lists, search defaults and history access with original AMC. [Expressions](search.md) cover the operators and casts of AMC. Compare a sample of them with the original program on Windows. |
| Edit movies and Extras | Grouped editor, custom values, pictures, one-save movie edits, separate Extras editing and loans | Easier transitions between movie fields, extra records and loans; original information layouts, input defaults and dropdown lists, linked URL/file commands, and custom-field removal, type conversion and defaults. Verify different Extra view, group and sort settings. |
| Pictures | Linked and embedded posters, choose, crop, clear, assign in batches and export images, clipboard, detached viewer, image drop and link repair | Original picture toolbar and management options, storage and naming policies, and original import rules for resizing, compression, and links. |
| Loans, media and web links | Checkout and return, loan history, file/folder import, open movie URL, play media and show folder | Match original loan-dialog grouping and borrower choices, optical-disc import and media-label options, metadata extraction preferences, and the original configurable Internet lookup shortcuts and URL copy/browser/file commands. |
| Data exchange | AMC, JSON, XML, CSV, media and image workflows, HTML templates and import preview | Verify the 0.8.1 DVD Profiler XML and GCstar adapters with genuine collections. Compare CSV mapping and import policies, HTML templates, image naming and export preferences. Assess Access import and SQL export separately. |
| Printing and reports | Statistics, HTML export, three printable reports, desktop scope and sort, browser PDF output | Match original templates and page setup. Evaluate template editing against the original reports. |
| Scripting | Script Manager discovery, source editing with validation and backups, selected-script updates from the AMC publisher, cancellable selection previews, per-movie results, shared batch state, atomic apply and Undo | Multi-script update discovery and companion-unit downloads, original script editor features, remaining dialogs and per-script option defaults. Runtime coverage is tracked under [Full script compatibility](#full-script-compatibility). |
| Preferences, help and localization | Per-user desktop settings, help links, update check, Spanish and French windows, web pages and common errors | Translate rare technical messages, help topics from commands, path/folder preferences, and remaining display, drop-down, picture, export and script options. Track Narrator, keyboard and screen-reader testing under [keyboard and layout verification](#now-keyboard-and-layout-verification). |

### Original desktop display details

The original help's [display options](../src/original/Movie%20Catalog/help/options_en.html)
and [toolbar reference](../src/original/Movie%20Catalog/help/toolbar_en.html)
describe the preferences below. The [Delphi main-window actions](../src/original/Movie%20Catalog/main.pas)
also expose separate Main, Picture, and Extras toolbar commands and a
Status Bar command. The DFM resources beside the Pascal code identify the
menu and toolbar item order.

- [x] Add toolbar icons and remember independent toolbar and status-bar
  visibility. AMC Python also lets users hide the separate File toolbar.
- [x] Choose commands and their order on the File, Movie, and Picture
  toolbars. Select a saved outline, color, or text-only theme.
- [x] Browse a resizable, paginated thumbnail grid. Save thumbnail size
  and table row spacing, and preserve filtering and selection across layouts.
- [x] Apply original AMC color-tag values to one or more movies, with Undo.
  Highlight tagged rows and thumbnails using the original palette.

See [display preferences and browsing context](amc-visual-audit.md#display-preferences-and-browsing-context)
for the source comparisons, tests and remaining visual differences.

- [x] Audit optional menu icons, custom bitmap icon sets, inactive icon
  treatment, and context-menu placement.
- [x] Compare the original Stretch List and automatic stretch behaviors
  for grid and thumbnail modes. Check grid field selection, field text
  truncation and saved list/picture pane geometry.
- [x] Compare movie-list checkboxes, thumbnail checkboxes, color tags
  on checkboxes, hover tracking, custom color palettes, and confirmation preferences.
  Verify checkbox state in selection, export, and script workflows.
- [x] Compare the Extras list’s numbering, checkbox filters, grouping,
  sorting, and deletion confirmation.
- [x] Verify which original display preferences need a modern equivalent,
  including pane borders, startup logo, menu appearance, and scrollbars.

## Everyday workflows

- [x] **Add a single-movie desktop AMC Script Manager.** Browse bundled and
  user-added scripts, check syntax and shared units, configure options and
  parameters, and review old and new values before applying.
- [ ] **Verify the package workflow.** Test Script Manager discovery, a
  bundled script, and an updated user script in the Windows, macOS, and
  Linux packages. Record any platform-specific launch or access issues.
  The local Windows x64 build passed the native smoke check for bundled
  script discovery and execution. Updating a user script in place passed
  the Windows Tk display test.
  The Linux x64 and both macOS architecture CI package jobs also passed
  bundled discovery and execution. Manual installed-app checks remain open.
- [x] **Preview and apply scripts on a desktop selection.** Show progress
  and per-movie results. Apply successful changes in one undoable save.
- [x] **Make long script previews cancellable.** Check for cancellation
  between movies and during Pascal execution.
- [x] **Edit and update selected scripts.** Validate and back up local
  script changes. Install publisher revisions as user copies.
- [x] **Preserve browsing context.** Retain search, filters, selected rows,
  and the visible area where practical
  after edits, reordering, and reopening the app. Keep the result count visible.
- [ ] **Clarify batch actions.** Field edits and scripts now report saved
  counts and Undo. Group loans preview the expanded count. Automated
  checks cover cancellation, a failed field write, retry and Undo.
  Desktop poster assignment, replacement and removal now report how many
  movies were saved out of the selection. A window test assigns one of two
  posters, forces a failed save, retries and checks that Undo restores the
  original catalog bytes. Repeat these checks on installed builds.
- [ ] **Finish desktop and web visual design.** Define shared typography,
  spacing, focus states, and patterns for tables, filters, buttons, and feedback.
  Prototype catalog and movie-edit screens against the existing audit, then
  extend the patterns to import, export, and picture dialogs. Repeat the
  keyboard and narrow-layout checks and record before/after screenshots for
  empty, disabled, reload, error, and selected states.
- [x] **Review changes to custom-field definitions.** Structure shows each
  changed stored value before applying a conversion, fill or deletion. Tests
  cover leaving review without writing, confirmed deletion and Undo.
- [ ] **Verify custom-field interchange with AMC.** Check defaults and field
  order after export and reopen in the installed application.

## Web workflow parity

- [x] Add grouped browsing, field expressions, three-level sort, column
  visibility, jump and random navigation, and batch check/uncheck.
- [x] Add authenticated browser script selection, recorded preview, atomic
  apply and Undo, editing, and review of publisher revisions.
- [x] Add background browser script jobs with progress and cancellation,
  interactive script pickers and prompts, and per-script options for the current session.
- [x] Verify [script preferences](script-preferences.md). Only recent filenames persist across sessions.
- [x] Add, edit, reorder, and remove Extras in the browser. Add custom fields
  and edit their display names and list choices without changing stored values.
- [x] Assign a shared picture or individual uploads to selected browser
  movies in one undoable save.
- [x] Keep the movie table visible with in-place Details and built-in HTML
  preview layouts.
- [x] Add configurable browser column order and widths, per-picture crop
  in batch assignment, and restricted custom templates in the HTML preview.
- [x] Add independently scrolling panes, configurable toolbar commands and preview sections.
- [x] Add cancellable background previews for media import, cleanup, rollback,
  rescanning and catalog health checks.
- [x] Show progress and cancellation for background import previews and script prompts.
- [x] Bring theme, accessibility and automatic refresh into searchable browser preferences.
- [x] Add natural ordering, independent picture limits, visual site editing, portable display settings, screen profiles and job alerts. See the [preferences comparison](web-preferences-audit.md).
- [ ] Verify navigation and accessibility on physical narrow touch devices and screen readers.

## Full script compatibility

The v0.6 preview shipped with partial script support. Full port compatibility
still covers all 242 script entry points from the upstream Ant Movie Catalog
4.2.3.3 standard installer. Successful live provider checks are tracked
per script. The publisher lists
its portable package as equivalent to the installer. The archive contains
242 .ifs scripts and 27 shared .pas units under Scripts/. See the
[upstream download page](https://antp.be/software/moviecatalog/download)
and the [filename inventory](upstream-script-inventory.md).

The amc_full.rar snapshot has SHA-256
936f4b7705217e652847a9c62e975c22e52195cbc6e9ea81d6f8c85d021853bb.

For each script, verify the outcomes against original AMC, including applicable
options, preview, apply and failure cases. Use reproducible fixtures and check
live providers where applicable. Keep unavailable providers open in the full
port compatibility inventory while their functionality is unresolved. Verify
discovery and execution from the published installers.

Use the publisher's [current script feed](https://update.antp.be/amc/scripts/)
and [archive](https://update.antp.be/amc/scripts/archive/) to prioritize current
revisions for live testing. The installer inventory remains the release baseline.

Implement shared Pascal syntax and AMC host APIs so updated `.ifs` files
and their companion `.pas` units can run from disk. Use the original
installer scripts and representative revisions as runtime regression tests.

### AMC host API

- [x] **Add license, confirmation, and information dialogs.** The desktop
  supports accept, decline, and cancel. The CLI accepts explicit replay
  decisions. License acceptance lasts for the current script run.
- [ ] **Verify scripts that prompt for license acceptance or confirmation.**
  Test both branches against original AMC and record the next blockers.
  Ten installer scripts have reproducible decline checks with no catalog or
  export changes. See the [focused verification results](v1-native-and-scripts.md#installer-script-audit).
- [x] **Support titled and paginated tree pickers.** The desktop shows
  script-provided titles and messages. All four `PickTreeExec` variants
  work, including pagination and duplicate addresses in recorded tests.
- [x] **Sort tree picker roots.** Desktop and web follow the recursive
  `AlphaSort` in AMC’s `getscript_picktree.pas`. Empty headings and standalone
  results sort together. Tests check child order, original result IDs,
  pagination and clearing the sort for a new tree. Locale-specific collation
  still needs comparison with a running Windows copy.
- [ ] **Verify text and numeric helpers.** A table of tests now compares text,
  number, list and loop behaviour with the source code of the original. Repeat it
  with the original program. Bounded regex
  search, captures and replacement now follow the TRegExpr dialect. Compare
  their results with original AMC.
- [ ] **Verify field enumeration and batch state.** Compare `GetFieldCount`,
  `GetFieldName`, and `GetFieldTag` with AMC. Verify iteration, selection,
  and the lifetime of static values across movies and script runs. Variables
  now persist within a batch, as inferred from original scripts. Plan
  preview and confirmation for scripts that queue new movies.
- [ ] **Extend provider request support.** Request headers, referers and
  cookies now work in live runs. Cover redirects where the core importers need them.
  Verify recording fidelity and retain explicit destination approval and
  request limits for live HTTPS.
- [ ] **Cover remaining picture and file operations.** Prioritize picture
  status, dimensions, and format. The runtime can report dimensions and
  format for embedded movie and Extra pictures. The CLI accepts explicit
  files for XML and string-list input and stages XML, text, and picture
  outputs for ZIP export. The desktop and browser offer the same file
  allowances. Copying, moving and listing work on a virtual folder layout.
  Compare the results with original AMC. External programs are not launched.

### Compatibility work

- [ ] **Implement the shared string-list APIs.** A no-network preview sweep
  of the 242 installer scripts on a synthetic movie found 148 stopped first
  at a `TStringList` declaration. The runner now supports in-memory list
  creation, text assignment, indexed access, mutation, independent copies
  via `Assign`, and case-sensitive sorting and insertion. A follow-up
  sweep advanced past the declarations and exposed other blockers, including
  unsupported host calls. The runner now supports Pascal `var` parameters,
  text prompts, and loading script comments containing bytes outside CP1252.
  Verify provider responses and remaining list operations on original importers.
- [ ] **Replay the provider requests reached by the offline sweep.** With
  URL encoding, list pickers, and expanded Pascal grammar in place,
  193 of 242 installer scripts reached an HTTP or picture request in the
  [0.8.0 offline run](script-results-0.8.0.tsv), up from 191 in 0.7.1. Run `python tools/audit_scripts.py PATH_TO_SCRIPTS --json`
  from an installed development checkout to reproduce the sweep and see
  the outcome for each file.
  Capture representative responses and compare catalog changes with the
  original AMC scripts.
  The original `AnimeNfo.ifs` passed preview, apply, and catalog reopen with a
  simulated details page. A separate simulated run also verified search-result
  selection and movie-picture embedding. Live provider behavior remains open.
  The original `BDFCI (FR).ifs` also extracted seven catalog fields from a
  simulated XML details response.
- [ ] **Resolve the remaining installer source errors.** The parser loads
  233 original scripts, including `ibs.ifs` and its semicolon-terminated
  shared unit. The original IBS script also passed a simulated search-to-details
  replay. The [corrected OMDb revision](../tests/fixtures/script-runtime/omdb.ifs)
  passes simulated IMDb ID and title-search imports and brings the parse
  count to 234 when substituted. Both providers still need live verification.
  The [separate compatibility sweep](verification-0.9.2.md#temporary-script-revisions)
  now parses 242 copies. Keep the original errors below visible pending
  provider and semantic checks.

  | Script | Observed source error or pending check |
  | --- | --- |
  | `Cine5x (ES).ifs` | Malformed string literal on line 77. |
  | `Cinefantastico (ES).ifs` | Malformed string literal on line 77. |
  | `Cinemapassion.com (FR).ifs` | Parser reaches the `AnalysePageFilm` declaration while expecting a statement separator. Check the preceding routine against IFPS before changing it. |
  | `HKcinemagic.ifs` | Missing closing parenthesis in a `SetField` call. |
  | `IAFD.ifs` | Unexpected closing parenthesis in a string replacement. |
  | `omdb.ifs` | Preserve the original parse failure separately from the revised replay fixture. |
  | `Nautiljon.ifs` | Missing `then` before `SetField`. |
  | `Terra cine.ifs` | Two-word program identifier `Terra Cine`. |
  | `Zinema.ifs` | Stray `#` in a character literal on line 292. |
- [ ] **Verify and package color-tag descriptions.** The original
  `ColorTagDesc.ifs` preview works for all 13 colors, a parameter override,
  and an absent destination field. Record comparison with original AMC,
  apply and reopen results, and resolve redistribution before bundling it.

The packaging workflow parses 114 bundled scripts, including 112 unmodified
scripts from the 4.2.3.3 Windows installer. The smoke test runs the field-swap
and actor-extra examples. The remaining installer scripts need a review of
their redistribution terms, shared-unit dependencies, or parse errors.
Provider execution requires script-by-script verification.

- [x] **Run a genuine shared unit against a recorded response.** The retained
  `JsonUtils.pas` now decodes a JSON title through the runner, including escaped
  Unicode. The run exercises the supported `StringUtils1` functions, Pascal
  loop control, and AMC string and HTML helpers.
- [ ] **Finish the IMDb actor-image importer.** The original script creates
  actor Extras with a simulated GraphQL response, with or without an embedded
  image. Tests cover replacing selected Extras across four picture storage modes,
  reopening and Undo. Verify live requests and equivalent results in original AMC.

- [ ] **Extend verified provider coverage.** Use the [per-script ledger](script-results-v1.tsv)
  to track recorded and live workflows for the retained importers. A simulated
  Filmweb replay saves a description, cast and one gallery picture to JSON,
  including failed write, retry, reopen and Undo. Temporary test copies use
  the host StringUtils1 helpers and omit ScorEpioNCommonScript. Repeat with
  the original shared units and a Polish catalog. Verify
  DVD Empire and Cineguide with the packaged units, then record live metadata
  and artwork where the provider allows requests. For each additional provider
  entering the support set, verify preview, apply, reopen, Undo and recovery
  from a failed save.

## Before expanding compatibility claims

- [ ] **Additional native code pages.** Register a genuine fixture from
  another Windows ANSI code page. Verify accents, custom fields, and
  upstream open/save/reopen before adding the code page to support claims.
- [ ] **AMC 1.0–3.0 imports.** Register genuine fixed-record catalogs and
  sidecars. Verify legacy timestamps, embedded pictures, external pictures,
  and borrowers against those fixtures before claiming producer compatibility.
  Follow the [fixture procedure](../tests/fixtures/README.md).

The 0.7.3 desktop adds health checks, field-level duplicate review and batch
cleanup. 0.8.1 adds selective rollback, regular expressions, presets and one-way field sync. Conflict-aware two-way sync is proposed for 0.9.0 after identity and recovery verification.

## Deferred dependency advisories

| CVE | Package | Installed | Fix version | Disposition |
| --- | --- | --- | --- | --- |
| CVE-2026-137940 | Pillow | 13.0.0 | none available | Deferred. No fixed version is released yet, and 13.0.0 is the latest. AMC Python and its other dependencies do not use the affected ImageMath module. Re-audit when a fix is published. |
