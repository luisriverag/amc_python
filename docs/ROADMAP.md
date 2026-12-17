# AMC Python roadmap

**Current release — [0.7.0](../CHANGELOG.md#070).** The [desktop](gui.md)
and [web](web.md) guides describe what works today. The
[compatibility matrix](compatibility.md) records format limits, and the
[implementation plan](IMPLEMENTATION_PLAN.md) tracks evidence for the original port.

## Release plan

These versions are targets. Each milestone includes a practical check to run
before shipping. The [release verification](#release-verification) steps
apply to every version.

For established collections, prioritize duplicate merging and link repair
in 0.7.3, media inspection in 0.7.4, smart collections in 0.7.5 and portable
backups in 0.7.8. Build on the existing duplicate report, picture repair,
saved filters and catalog snapshots.

| Target | Focus | Main outcome |
| --- | --- | --- |
| [0.7.1](#071-desktop-commands) | Desktop commands | Copy a URL or path and finish common tasks with the keyboard |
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

- Add Copy URL and Copy File Path to the relevant menus. Match the available
  commands to the selection and keep text shortcuts working inside editors.
- Improve system picture clipboard support, custom-field editing and loan
  workflows. Check cancellation and Undo for populated fields.
- **Verify** Command shortcuts on Intel macOS Monterey and scaling on
  Windows using the [keyboard checks](#now-keyboard-and-layout-verification).

### 0.7.2 Templates and language

- Build an HTML template editor with live preview and custom-field insertion.
  Extend the three built-in print reports with editable layouts and page setup.
- Expand import and export settings. Complete Spanish and French translations
  beyond the menu and report labels in 0.7.0.
- **Verify** a template can be saved, reopened and printed with accented text,
  empty fields and special characters. Check that preview leaves the catalog unchanged.

### 0.7.3 Catalog maintenance

- Extend title-and-year duplicate detection with side-by-side comparison,
  a choice of value for each field and a merge preview. Compare two catalogs
  and preview synchronization before writing either one.
- Show missing metadata, broken picture and media links, and inconsistent
  actor, director and category names in a catalog health dashboard.
- Add multi-field edits, text and regular expression replacement, and case
  and whitespace cleanup. Preview the affected rows and highlight conflicts.
- **Verify** merging two copies preserves chosen values, pictures, Extras,
  custom fields and loans. Test cancellation, failed saves and Undo.

### 0.7.4 Media library

- Rescan folders for new, moved and renamed files. Offer relinking for
  unique matches and ask the user to resolve ambiguous ones.
- Extend [media inspection](compatibility.md) across more containers.
  Read duration, resolution, codecs, audio tracks, subtitles and HDR where
  available. Track 4K resolution separately from UHD Blu-ray, Blu-ray and DVD editions.
- Track multiple editions, shelf and box locations, and barcode lookups.
  Add player selection and artwork and NFO export for media centers.
- **Verify** a second scan creates no duplicate records. Move a folder,
  reconnect its files and confirm that two editions remain distinct.

### 0.7.5 Collection insights

- Add watchlists, favorites, viewing dates, rewatch counts, personal reviews
  and ratings. Build rule-based smart collections and a filtered random picker.
- Expand statistics with interactive charts by decade, country, actor and
  director, annual viewing summaries, purchase history and collection value.
- Add loan due dates and overdue indicators.
- **Verify** a viewing updates the annual summary and smart collections,
  and a returned movie leaves the overdue list without losing loan history.

### 0.7.6 Desktop layout and accessibility

- Add light and dark themes, editable shortcuts and context menus, and
  customizable detail layouts. Extend toolbar and panel settings with
  collapsible panes, a scalable poster wall and full-screen browsing.
- **Verify** keyboard focus, screen-reader labels, scaling and saved layouts
  on Windows, macOS Retina and Linux. Repeat the [UI audit](ui-ux-audit.md)
  with empty catalogs, long titles, missing posters and large selections.

### 0.7.7 Web and mobile

- Adapt [browser workflows](#web-workflow-parity) to phones and tablets.
  Add an installable web app, optional offline browsing, QR access to the
  catalog, camera barcode scanning and mobile checkout and return.
- Extend existing anonymous browsing and authenticated editing with
  accounts, permissions and read-only guest access.
- **Verify** a guest cannot change a catalog through the UI or API. Test
  logout, cached data, connectivity loss and reconnection on a phone.

### 0.7.8 Migration and backups

- Build a migration wizard for original AMC collections. Add DVD Profiler
  and GCstar import, Kodi NFO and Excel interchange, and Plex and Jellyfin
  integration. Document the fields and directions supported by each connector.
- Bundle the catalog, linked pictures and templates in a portable archive.
  Add scheduled backups, retention, integrity checks and path mapping
  between operating systems.
- **Verify** a Windows archive restores into a fresh directory on another
  platform. Compare record counts, custom values and linked pictures.
  A damaged archive must leave the existing collection intact.

### 0.7.9 Stability and performance

- Measure opening, search, scrolling, saving and memory use with 10,000,
  50,000 and 100,000 movies. Record hardware and timings before and after
  lazy loading, thumbnail caching and cancellable background work.
- Exercise crash recovery, diagnostic reports, native AMC round trips,
  clean installs and upgrades. Finish the interface review and user manual.
  Pursue Apple signing and notarization and Windows publisher signing
  when credentials are available.
- **Verify** interrupted saves and upgrades against backed-up catalogs.
  Publish measured limits, unresolved compatibility gaps and signing status.

### 0.8.0 Script compatibility

- Expand Pascal and host APIs, script configuration, updates and metadata
  provider support. Follow the [script test plan](#full-script-compatibility).
- **Verify** all 242 original entry points against the inventory. Record
  offline replay, live provider, preview, apply and failure results separately.
  Identify unavailable providers and unsupported operations explicitly.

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

The [interface checklist](upstream/interface-checklist.tsv) indexes controls
in the main application's 57 Delphi forms. Search by form, action name or
handler. A command may have several menu and toolbar entries. The shortcut
column preserves the Delphi integer. Available means a corresponding user
operation exists. Partial means some behavior remains. Different includes
automatic saving and pasting movies as new records. Missing means no direct
counterpart. Upstream stub means the original handler is empty.
Review marks controls still awaiting comparison. Update the
status after testing each workflow. Generated menus and runtime key bindings
require separate checks against the Pascal handlers.

The ten main-window entries originally marked missing refer to four actions.
Copy URL/File Path and the HTML editor are planned for 0.7.1 and 0.7.2.
The disabled “No recent file” placeholder already has a counterpart.
The original `ActionMovieImportCDExecute` handler is empty, so the media
inspection work in 0.7.4 is an enhancement.

## Now — keyboard and layout verification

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
  and custom fields alongside basic search. Remaining expression operators
  are in the [original-interface inventory](#original-amc-42-interface-parity).
- [x] Add editor navigation for pictures, custom fields, extras and current
  loan details. Keep draft fields intact when moving between sections.
- [x] Preview desktop catalog merges with additions, replacements, and
  skipped duplicates visible before applying changes.

## Release verification

- [ ] **Verify the release commit.** Confirm the Windows/Linux test matrix
  and package jobs pass on the commit selected for release. Open the Windows
  executable, spot-check the macOS and Ubuntu packages, and confirm the CI
  artifacts include the licenses and installation instructions. State the
  publisher-signing and notarization status in the release notes.
- [ ] **Publish a remote version tag.** Select the SHA after verification.
  Check where any existing local tag points before publishing it. Use a
  commit that contains the version-tag container workflow. Verify the
  published GHCR image by digest with Cosign and smoke-test its catalog
  endpoint. Link the built packages and record the verification in the
  [deployment guide](deployment.md).
- [ ] **Set the migration scope in the release notes.** State the verified
  native export combination of AMC 4.2.3.2 beta and Windows-1252. Link the
  [migration and recovery guide](getting-started.md#import-an-existing-collection)
  and describe how to back up the source catalog and linked images.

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
| Browse and select | Previous/next, random and direct movie-number navigation, select current results, check or uncheck selection, saved sorting on up to three fields with independent directions, saved visible columns, checked filters | Paste chosen fields onto existing movies, additional sort and list fields, and custom-field ordering. |
| Group and format titles | Category, director, year and borrower groups with counts, empty values, and comma-separated categories | Full grouping field selection, expandable groups, count/alphabetical ordering, empty/error group placement, singleton grouping, configurable multi-value separators, group-format rules, and configurable formatted title order and styles. |
| Search | Live basic search, field filter, whole-field and inverse results, initial field expression support | Find Next and repeat navigation, original field/operator insertion lists, search options and history. Complete AMC expression parity for regular expressions, arithmetic, concatenation, types and casts, dates and locale formats, conditional expressions, and bounded nested evaluation. |
| Edit movies and Extras | Grouped editor, custom values, pictures, one-save movie edits, separate Extras editing and loans | Easier transitions between movie fields, extra records and loans; original information layouts, input defaults and dropdown lists, linked URL/file commands, and custom-field removal, type conversion and defaults. Verify different Extra view, group and sort settings. |
| Pictures | Linked and embedded posters, choose, crop, clear, assign in batches and export images, clipboard, detached viewer, image drop and link repair | Original picture toolbar and management options, storage and naming policies, and original import rules for resizing, compression, and links. |
| Loans, media and web links | Checkout and return, loan history, file/folder import, open movie URL, play media and show folder | Match original loan-dialog grouping and borrower choices, optical-disc import and media-label options, metadata extraction preferences, and the original configurable Internet lookup shortcuts and URL copy/browser/file commands. |
| Data exchange | AMC, JSON, XML, CSV, media and image workflows, HTML templates and import preview | Sources documented by the original for Microsoft Access, DVD Profiler XML and GCStar. Add SQL export, compare CSV mapping and import policies, and verify HTML/template options, image naming and export preferences. |
| Printing and reports | Statistics, HTML export, three printable reports, desktop scope and sort, browser PDF output | Match original templates and page setup. Evaluate template editing against the original reports. |
| Scripting | Script Manager discovery, source editing with validation and backups, selected-script updates from the AMC publisher, cancellable selection previews, per-movie results, shared batch state, atomic apply and Undo | Multi-script update discovery and companion-unit downloads, original script editor features, remaining dialogs and per-script option defaults. Runtime coverage is tracked under [Full script compatibility](#full-script-compatibility). |
| Preferences, help and localization | Per-user desktop settings, help links, update check, Spanish and French command and report labels | Translate remaining labels, help topics from commands, path/folder preferences, and remaining display, drop-down, picture, export and script options. Track Narrator, keyboard and screen-reader testing under [keyboard and layout verification](#now-keyboard-and-layout-verification). |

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
- [ ] Audit optional menu icons, custom bitmap icon sets, inactive icon
  treatment, and context-menu placement.
- [ ] Compare the original Stretch List and automatic stretch behaviors
  for grid and thumbnail modes. Check grid field selection, field text
  truncation and saved list/picture pane geometry.
- [ ] Compare movie-list checkboxes, thumbnail checkboxes, color tags
  on checkboxes, hover tracking, custom color palettes, and confirmation preferences.
  Verify checkbox state in selection, export, and script workflows.
- [ ] Compare the Extras list’s numbering, checkbox filters, grouping,
  sorting, and deletion confirmation.
- [ ] Verify which original display preferences need a modern equivalent,
  including pane borders, startup logo, menu appearance, and scrollbars.

## Then — reduce friction in everyday workflows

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
- [ ] **Preserve browsing context.** Retain search, filters, selected rows,
  and the visible area where practical
  after edits, reordering, and reopening the app. Keep the result count visible.
- [ ] **Clarify batch actions.** Show selected and changed counts,
  report validation errors, and surface Undo where supported.
  Verify cancellation and failure-atomic saves on scratch catalogs.
- [ ] **Finish desktop and web visual design.** Define shared typography,
  spacing, focus states, and patterns for tables, filters, buttons, and feedback.
  Prototype catalog and movie-edit screens against the existing audit, then
  extend the patterns to import, export, and picture dialogs. Repeat the
  keyboard and narrow-layout checks and record before/after screenshots for
  empty, disabled, reload, error, and selected states.
- [ ] **Support removing or changing custom-field definitions.** Define what
  happens to populated values and defaults before enabling the action.
  Preview affected movies and verify that cancel, undo, and interchange
  exports preserve data and field order as intended.

## Web workflow parity

- [x] Add grouped browsing, field expressions, three-level sort, column
  visibility, jump and random navigation, and batch check/uncheck.
- [x] Add authenticated browser script selection, recorded preview, atomic
  apply and Undo, editing, and review of publisher revisions.
- [ ] Add background browser script jobs with progress and cancellation,
  interactive script pickers and prompts, and per-script saved settings.
- [x] Add, edit, reorder, and remove Extras in the browser. Add custom fields
  and edit their display names and list choices without changing stored values.
- [x] Assign a shared picture or individual uploads to selected browser
  movies in one undoable save.
- [x] Keep the movie table visible with in-place Details and built-in HTML
  preview layouts.
- [ ] Add configurable browser column order and widths, per-picture crop
  in batch assignment, and custom templates in the HTML preview. Verify
  navigation and accessibility at narrow widths.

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
  An offline sweep declined seven installer license prompts and returned
  previews with zero catalog changes for all seven.
- [x] **Support titled and paginated tree pickers.** The desktop shows
  script-provided titles and messages. All four `PickTreeExec` variants
  work, including pagination and duplicate addresses in recorded tests.
- [ ] **Finish tree picker presentation.** Verify heading display and
  group sorting against original AMC.
- [ ] **Verify text and numeric helpers.** Compare `UTF8Encode`, `Ord`,
  `FloatToStr` and `StringReplace2` in 0.7.0 with original AMC. Add bounded
  regex search, captures and replacement, and compare the results.
- [ ] **Verify field enumeration and batch state.** Compare `GetFieldCount`,
  `GetFieldName`, and `GetFieldTag` with AMC. Verify iteration, selection,
  and the lifetime of static values across movies and script runs. Plan
  preview and confirmation for scripts that queue new movies.
- [ ] **Extend provider request support.** Cover request headers,
  referers, cookies, and redirects where the core importers need them.
  Verify recording fidelity and retain explicit destination approval and
  request limits for live HTTPS.
- [ ] **Cover remaining picture and file operations.** Prioritize picture
  status, dimensions, and format. Design explicit file inputs and output
  destinations for XML and string-list I/O and picture export. Evaluate
  external program launching separately from catalog operations.

### Compatibility work

- [ ] **Implement the shared string-list APIs.** A no-network preview sweep
  of the 242 installer scripts on a synthetic movie found 148 stopped first
  at a `TStringList` declaration. The runner now supports in-memory list
  creation, text assignment, indexed access, and basic mutation. A follow-up
  sweep advanced past the declarations and exposed other blockers, including
  unsupported host calls. The runner now supports Pascal `var` parameters,
  text prompts, and loading script comments containing bytes outside CP1252.
  Verify provider responses and remaining list operations on original importers.
- [ ] **Replay the provider requests reached by the offline sweep.** With
  URL encoding, list pickers, and expanded Pascal grammar in place,
  182 of 242 installer scripts reached an HTTP or picture request in a
  no-network run. Run `python tools/audit_scripts.py PATH_TO_SCRIPTS --json`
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

  | Script | Observed source error or pending check |
  | --- | --- |
  | `Cine5x (ES).ifs` | Malformed string literal on line 77. |
  | `Cinefantastico (ES).ifs` | Malformed string literal on line 77. |
  | `Cinemapassion.com (FR).ifs` | Parser reaches the `AnalysePageFilm` declaration while expecting a statement separator. Check the preceding routine against IFPS before changing it. |
  | `HKcinemagic.ifs` | Missing closing parenthesis in a `SetField` call. |
  | `IAFD.ifs` | Unexpected closing parenthesis in a string replacement. |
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
  image. Verify live requests, other image settings, replacement of existing
  Extras, and equivalent results in original AMC.

- [ ] **Extend to the core website pack.** Resolve the shared units and host calls
  for the other retained IMDb, Allociné, Amazon France, ČSFD, Filmweb, OFDb,
  MyMovies, and ItalianMultisite importers. Verify each with recorded responses
  and a live lookup. Add a script to the installers only after its preview,
  apply, and failure cases pass.

## Before expanding compatibility claims

- [ ] **Additional native code pages.** Register a genuine fixture from
  another Windows ANSI code page. Verify accents, custom fields, and
  upstream open/save/reopen before adding the code page to support claims.
- [ ] **AMC 1.0–3.0 imports.** Register genuine fixed-record catalogs and
  sidecars. Verify legacy timestamps, embedded pictures, external pictures,
  and borrowers against those fixtures before claiming producer compatibility.
  Follow the [fixture procedure](../tests/fixtures/README.md).
