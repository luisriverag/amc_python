# Changelog

AMC Python release notes follow [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
The GitHub release tag `v0.51` corresponds to package version `0.51.0`.

## [Unreleased]

### Desktop and web

- Show one horizontal bar per release year, newest first, in Star Vintage
  on desktop and web. Each color counts movies in one rating band.
- Switch between Catalog statistics and Star Vintage using tabs above
  the web chart. Both keep the current movie selection. Saved preferences
  no longer redirect away from Star Vintage after the page loads.

- Move Play beside Next Movie in browser details. Editors can stream a
  catalog video under the media root, seek and jump to File path if it fails.
  Readers can play a matching local copy.

- Add a browser sort field chooser, two-page print preview, HTML report
  downloads, keyboard search across loan pages and local template editing.
- Add browser pie charts, legend and label controls, BMP and WMF downloads
  and controls for reordering script options and parameters.
- Bring catalog refresh, toolbar menus, picture downloads and preference
  shortcuts closer to the desktop. Improve desktop script shortcuts, Access
  filters, numbering conflicts, picture resizing and preview zoom.

- Speed up browsing large JPEG covers by decoding closer to the size
  of the desktop preview. Full-size artwork stays unchanged.

- Underline desktop rows on hover with Hot track and cycle movie tags
  by right-clicking colored checkboxes in the table or thumbnail view.
- Navigate Classic browser menus by initial and keep command search in
  reach when the phone keyboard opens.
- Align script field captions, rating text and batch values with AMC.
  Read file properties from the files offered to a script.
- Reject portable script names that exceed 255 UTF-8 bytes or use
  reserved Windows device names followed by spaces.

- Sort standalone script choices alongside headings, including empty groups.
  Script string lists now support `Assign` and honor case-sensitive sorting
  when inserting new values.
- Show the saved count and Undo hint after desktop picture batches, including
  when only some of the selected movies received a poster.

- Restore the Classic divider after automatic stretching, give the grid
  its own stretch preference and mute unavailable toolbar icons.
- Add Star Vintage heat maps and exact rating counts by release year to
  desktop, browser and command-line statistics.
- Add optional SFTP uploads for local backups and portable archives.
  Configure the [SFTP destination](docs/deployment.md#sftp-backups) once.
- Restore the five Classic menus, nested grouping commands and desktop
  shortcut profile. Match the toolbar order, move Media above the titles
  and pair each title with its rating.
- Compact the Classic browser controls on tablets and phones. Expand
  selection tools on demand.
- Refine Classic Preferences, debugger, report preview, Loans, Statistics
  and Extras. See the [15-area follow-up](docs/amc-visual-audit.md#follow-up-on-the-15-inspection-areas).
- Keep Find and the status bar visible in small desktop windows.
- Start web page titles with AMC Python followed by the page name.
- Document the [Classic visual audit](docs/amc-visual-audit.md) and menu inventory.
- Add reversible Classic AMC presets on desktop and web. Keep a compact
  list beside movie details. On desktop, fit the cover under the list,
  dock Extras when space permits and move Find below the record.
- Group short editor fields, offer toolbar overflow and keyboard access to
  the movie menu, and identify the active Preferences category.
- Add a script library pane, live print preview, contextual chart controls,
  loan history and source and destination summaries for transfers.
- Compact the browser header and editor, restore the previous browser
  workspace on request and prioritize movie titles on touch phones.

- Confirm an existing script preview without repeating requests, preserve
  selection after renumbering and support virtual CopyFolder and DeleteFolder.
- Check picture destinations against the approved rename plan, preserve
  extension case and add keyboard shortcuts for number conflicts.
- Compare Access text as exact decimals and accept grouped filters, IN lists,
  double-quoted text and date literals within the checked query editor.
- Print or save nonconsecutive preview pages in report order. Keep each
  temporary print job separate until the viewer closes.

- Reviewed all 19 remaining desktop differences. Seven more entries now
  match the original workflow, leaving 12. Preserve Windows encodings when
  saving scripts, run scripts that need no movie, choose Extra fields on
  paste and remember a checked database query for the same source.
- Restore print scope and sort, zoom with Ctrl+wheel and distinguish shared
  artwork from files whose names differ only by case.
- Keep web table controls clear of movie titles and neighboring fields.
  Give Preferences actions space beside the form on wide screens and below
  it on phones. Separate script links and database filter controls.

- Reviewed the remaining 29 desktop controls. Ten more match AMC workflows,
  leaving 19 differences. Click another movie during a docked edit, review
  individual custom-field value changes, and make room for a new movie number
  in one undoable operation.
- Import local Access tables through optional MDB Tools, open the original
  Windows report designer and compiled help with confirmation, and review
  script results without leaving the editor. Windows clipboard sharing remains
  opt-in. The desktop remembers field selections for subsequent pastes.
- Improve phone tap targets for poster cards without artwork.

- Enable authenticated MCP in either Docker Compose configuration with
  `AMC_MCP_KEY`. Streamable HTTP and SSE share port 6911 on all interfaces.
  The editor secret is still required for writes.
- Reviewed 39 desktop differences. Ten more controls match AMC workflows,
  leaving 29 differences. Added docked artwork editing, expanded options,
  an import wizard, inline query editing and per-movie paste review.
- Review unsaved script changes, choose FreeReport templates from a list,
  optionally open the original Windows report designer and inspect long
  number shifts before applying them.

- Reviewed all 53 remaining desktop differences. Fourteen more controls match
  AMC workflows, leaving 39 differences across the five areas.
- Edit standard and custom fields beside the list, inspect Pascal values in
  the Debugger tab and preview the full list of picture name changes.
- Change CSV sources, decoding and column mappings within import review.
  Preview sorting and row limits in the database query editor.
- Keep local picture links when pasting your own shared movie. Review cover
  and Extra removals separately and undo the batch in one step.
- Choose print page ranges, reorder report columns and preview grouping,
  fonts and table styling. Recover more FreeReport settings on import.

- Edit common movie fields beside the list, keep scripts open in tabs, review
  results per movie and switch between six export formats in one window.
- Adjust CSV decoding during review, choose database columns in the query
  editor and preview the size of long movie renumbering operations.
- Import embedded covers and Extra pictures from the AMC 4.2 clipboard.
  Save catalog XML encoding and optionally store proxy credentials in the
  system keyring. Original toolbar bitmap strips are supported.
- Reviewed all 62 desktop differences. Nine more controls now match the
  reference workflow. The checklist describes the remaining 53.
- Normalize Debian package permissions even under a restrictive build umask.

- Help buttons open their own topic even when another control has keyboard focus.
  Bundled scripts are listed when the temporary folder uses a Windows short path.
- Changed initial dialog focus to skip embedded HTML views and avoid
  processing idle callbacks during window mapping. Fixed Windows script
  folder publication, deterministic NFO ordering and the mobile editor’s
  first tap after editing a field value or position. Added a dedicated
  Chromium and Playwright CI job.
- Reviewed 79 desktop differences. Seventeen more controls now match AMC.
  Added direct field placement, shared-unit debugging, partial FreeReport
  layout recovery, editable database filters and independent Extra artwork.
- Reuse flat movie rows and stop searching after a match. Clear stale
  selections on identity changes. Keep imported history out of loan logs,
  rebase copied Extra links and use the current movie number for Windows copies.


- Reviewed all 103 desktop differences. The checklist now records 79,
  including repeated routes. Added side-by-side panes, live row previews,
  custom layout keyboard controls, optional loan logs and collision previews.
- Added script draft debugging, persistent watches and lookup settings,
  WMF chart export, report field recovery and XML export of draft properties.
- Added reviewed multi-movie custom field and Extra paste, explicit Windows
  AMC 4.2 clipboard exchange, inline column assignment, duplicate controls,
  independent Extra artwork mode and live database clauses.

- Added explicit Save, Stretch List, floating artwork, search without filtering, loan navigation and collision-aware movie numbering.
- Added in-app report page navigation and zoom, dual-list sorting, chart options, template preview controls and independent Extra export sizes.
- Expanded script editing and debugging, database and media previews, field display, color choices and Extra editing.
- Reviewed all 243 desktop entries previously marked Different. 140 now have equivalent controls and 103 retain documented differences.

- Added optional workspace commands, movie link and script shortcuts, preview editing and component versions.
- Added a live print designer, column formatting and portable JSON report layouts.
- Expanded CSV assignment, import review, script editing, template export, picture handling and Extra controls.
- Reviewed 99 desktop checklist rows and recorded 61 available operations and 38 alternative implementations, including repeated menu and toolbar entries.

- Added the desktop debugger, script list views, whole-script clipboard controls and field protection during preview.
- Added desktop custom field layouts, linked file tools and draft review after conflicting edits.
- Added SQLite and configured PostgreSQL imports, column sizing, duplicate selection, artwork as Extras and separate XML encoding exports.
- Added desktop media drop review, separate picture settings for Extras and checkbox colors.
- Added desktop report design, RTF export, template highlighting, find and replace, and F1 dialog help.
- Aligned web navigation and page widths, grouped menu commands and fixed phone overflow with long titles.
- Tested six recorded script workflows against interrupted native AMC saves and linked artwork.

- Enable [natural sorting](docs/web-natural-order.md) to order Episode 2 before Episode 10 in lists, reports and exports.
- Expanded Spanish and French coverage of catalog errors and editor controls.

### Web catalog

- Search grouped catalog tools by keyboard and return to the directory with active filters.
- Resize the dock, save named custom field layouts and resolve unsaved edits with one prompt. Compare conflicting edits and restore individual fields before saving.
- Retain loan entries during paging and sorting. Select up to 25,000 movies for supported batch actions and sort by up to 64 fields.
- Browse approved server folders, play local videos from docked Extras and review filtered picture repairs with thumbnails.
- Design 16-column reports with typeface, grid and shading controls. Recover readable AMC column tags from local FreeReport files.

- Follow grouped movies across pages in both editors, with Save, Discard and Cancel when moving between edits.
- Keep selections through sorting, column changes and inline saves. Extend keyboard ranges across pages.
- Use picture commands with hidden covers, repair missing links in bulk and access more movie commands from the context menu.
- Choose duplicate values field by field, preview merges and confirm archiving. Copy and edit Extras beside the catalog.
- Sort the Loans lists and keep picks across pages. Reorder suggestion lists, enable completion by field and rename saved presets.

- Guard unsaved script and template edits, search inside source text and inspect the script that supplied each field.
- Keep group selection and active movie actions aligned. Remember collapsed groups and browse titles inside the group index.
- Fix poster ranges, add keyboard range selection in tables and support multiword title jumps across pages.
- Compare uploaded catalogs and undo individual fields from shared history. Page through maintenance, sync and large import reviews. Pair or separate movies and filter sync conflicts.
- Customize toolbar icon themes, font families, grid sizes and custom field visibility.

- Resize the tools sidebar and preview, collapse the desktop filter bar and scan movie details in a labeled grid.
- Switch to a [mobile list](docs/web-mobile.md) on phones. Navigate menus with the keyboard and track focus under forced colors.
- Reduce repeated work when rendering catalog pages. The [web benchmark](docs/web-performance.md) measures server rendering on synthetic or existing catalogs.

- Keep the preview, commands and docked editor on the active movie. Save and next follows the original successor even when a movie leaves the filter.
- Navigate poster rows and grouped results by keyboard, wrap searches with F3, and use the single-cover pane. Compact controls leave more space for movies on tablets.
- Preserve custom commands across languages, workspaces and settings transfers.
- Choose startup and recent catalogs from approved files, copy field definitions and review movie transfers between catalogs.
- Reuse reviewed selections for statistics, exports and reports. Browse paginated loans and remember grouping choices.

- Fit more rows in the [catalog workspace](docs/web.md#catalog-workspace), customize shortcuts and toolbars, and optionally reopen the last view per catalog.
- [Edit in a docked panel](docs/web-clipboard.md), advance across pages and copy, cut or paste movies and selected fields.
- [Review bulk edits or removals](docs/web-batch.md) for up to 25,000 matching movies. Send manual selections to Statistics or Loans and copy charts and visible tables.
- [Switch approved catalogs](docs/web-history.md), create copies, adjust backup retention and confirm undo across editor sessions.

- Set [picture defaults](docs/web-picture-settings.md) for movie and Extra images separately across uploads, imports, media and scripts. HTML ZIP exports accept separate Extra limits.
- Edit [shared search links](docs/web-search-sites.md) with keyboard ordering, separators, field insertion and a sample preview.
- [Transfer display settings](docs/web-preferences.md#transfer-settings) through a reviewed JSON file. Choose phone and tablet defaults, larger touch controls, progress intervals and job notifications.

- Choose Automatic, Light or Dark, adjust text size, contrast, links and motion, and set automatic refresh in Preferences. The desktop sidebar button sits at the left of the menu bar.
- Inspect errors, response times and setup checks in Bugs. Search and sort the log and download filtered errors.
- Monitor or cancel background import previews and interactive scripts. NFO folders must be within the media root or catalog directory.
- Use bundled scripts in the Compose editor and choose session defaults in Script Manager. Concurrent changes to shared search links are checked before saving.

- On wide screens, scroll the movie list and preview independently. Switch panes with F6, browse by screen with Page Up and Page Down, and customize the toolbar in Workspace.
- Preview a report while editing column widths, labels, alignment, colors, headers, footers and page numbers. Save layouts for reuse and download formatted RTF.
- Preview cleanup, rescans, selective rollback and catalog health checks in the background. Return to Manage catalog to check progress or cancel before applying changes.
- Editors can import from [configured PostgreSQL tables](docs/deployment.md#optional-postgresql-sources-for-web-editors). The server uses a read-only connection. This option is disabled by default.

## [0.9.5rc2] - 2026-12-25

A second candidate for testing on copies. It adds the security fixes under [Access rights](#access-rights-on-the-web-api-and-mcp), so use it instead of RC 1, and instead of 0.9.3 for a web server that other people can reach. **Before upgrading**, back up your catalog, pictures, scripts and templates together. See [what to try and how to go back](docs/rc-0.9.5.md). Stable updates stay on 0.9.3.

### Spanish and French

- Every web page is available in Spanish and French: catalog, forms, import, export, backups, scripts, loans, statistics, Preferences and error pages. Pages follow the browser, or the language you choose in **Preferences**.
- The last English texts of the desktop windows are translated, with the answers and reports they show.
- Common error messages are translated on the desktop and the web. The command line, the API and logs stay in English. Some rare technical messages are still in English.
- Titles, names and other values of your catalog are never translated.
- Long labels and large text no longer push fields, arrows and buttons out of a window. The movie form puts a field on its own line when a row does not fit.

### Search expressions

- Advanced Search reads the expressions of the original program: regular expressions (`<==`), calculations, joined text, casts, dates, `? :` and `(eval)`. See the [search guide](docs/search.md).
- Search Extras: `[ETitle] <-- "trailer"`, or `any`, `all`, `none` and `count` for exact questions.
- Search loans, pictures, favorites, viewings and other collection details.
- The window checks the expression while you type, and says what is wrong and where. Examples can be inserted.
- The command line, the HTTP API and MCP accept the same expressions. `amc search-help` lists every part.
- An expression that would run too long stops with a readable message.
- **Changed:** dates such as `"20/09/2014"` now compare as dates with a date field. Full Windows paths need no doubled backslashes. Sizes such as `700+699` can be searched. Other saved filters give the same results.

### Backups and recovery

- See all backups of a catalog in **File → Backups**, on the web page **Backups** and with `amc backups`: date, size, movies and whether each can be read. The last good one is named.
- Preview a restore before it happens. Restore in place or as a new file. The current file is always kept first, and Undo goes back.
- JSON catalogs keep the previous version beside them at every save, as AMC catalogs already did.
- A failed save says why, such as a full disk, a read-only file or a missing drive. Your edits stay, and Save As works.
- Portable archives can hold your scripts. A report lists the files outside the archive. One missing picture no longer has to block it.
- Damaged or hostile archives are refused with a readable message, and nothing is left behind.
- An HTML export with a page for each movie asks before it replaces files. **Changed:** on the command line it stops unless you add `--replace`.
- **Changed:** `amc backup` stops if the file exists, unless you add `--replace`.

### Scripts

- Scripts read their own language. Russian, Ukrainian, Bulgarian, Greek, Turkish, Czech and Polish scripts find their words on a page.
- Scripts behave like the original in more places: numbers in text, rounding, dates, string lists, loops, `try…except` and code after `forward`.
- `GetPage2` to `GetPage5` and pictures send the referer, cookies and headers a script asks for, only to hosts you allowed.
- A script that finds nothing says so, instead of showing an empty list.
- A script that never ends, or fills memory, stops with a readable message.
- 24 more original scripts pass from search to Undo with invented pages, IMDb and FilmAffinity among them. This does not prove that a website still works.
- Run a script on all, checked, shown or selected movies. The web goes on in parts of 25 movies. The command line has `--all` and `--checked`.
- Questions from a script have headings, details, typing to find an entry, and a link to the page of a result. Skip one movie, or stop the run.
- Leave out a single change of an Extra in the preview.
- Choose how to keep the pictures that a script adds, on the desktop, web and command line.
- Choose locked fields from a list. Start a new script, save a script under another name, and open recent scripts.
- Update a script and its shared units as one step. The review shows the differences, the origin of each file and the other scripts that use a unit. The old files stay if an update fails or is interrupted, and AMC Python asks before it replaces a file you changed.
- Go back to one of the last ten versions of a script. The command line has `update-script` and `script-versions`.

### Imports from other programs

- Imports of DVD Profiler, GCstar and Kodi files read many more values: people with roles, loans, dates, sound, subtitles, box sets, TV series and episodes, and pictures beside the file.
- CSV files of Excel, LibreOffice, Letterboxd, IMDb lists, Movie Collector and similar programs need fewer settings. The encoding, separator, date order and common headings in five languages are recognized.
- The review has notes about the file: which values were kept as extra values, left out, rounded or could not be read. The web, the API and the command line show them too.
- Values without a movie field are no longer lost in AMC catalogs. They are added to the comments of new movies.
- A file with other custom fields can be imported. New custom fields are added, and the other settings of your catalog stay. **Changed:** this is now the default. `--metadata error` keeps the former behaviour.
- **Changed:** the command line and web recognize the CSV encoding and separator, unless you set them.
- Match movies by any field, including custom fields. Reload the file and choose its text encoding in the desktop review. The command line has `--preview`, `--rows` and `--xml-encoding`.
- Jellyfin: one window for the address, the key and posters, and `import-jellyfin` on the command line. The key never goes to another address, and slow or cut-off answers end with a readable message.
- Media import reads languages, subtitles and audio channels of MKV, WebM, MP4, M4V and MOV files. It can add movies to AMC catalogs.
- XML files with entities are refused. An unknown XML file gives a message, not an empty catalog.

### Sync of two copies

- **Tools → Three-Way Sync** has new windows. **Prepare Copies** makes the common copy and the second working copy.
- A movie that one copy deleted and the other changed can be kept or deleted in both. The review shows what changed, and warns about movies on loan.
- New movies go to the other copy with their persistent ID. A used movie number is never replaced.
- Loans, color tags, pictures, Extras, custom fields, collection details, viewings and catalog settings are compared too. The review lists what is not compared.
- The review suggests movies that are probably the same. Pairs work with custom fields and merged movies, and can be separated again.
- Filter the rows by kind, search them, and choose for a whole list. Values that an AMC file cannot hold are listed before anything is written.
- Save the new common copy after a sync, or undo the sync in all files. If one file cannot be written, both stay as they were.
- `amc sync-start` and `amc sync` do the same on the command line, with text or JSON output.

### Access rights on the web, API and MCP

- **Changed:** the web server shows a linked movie picture only from inside the catalog folder. Before, an editor or an imported catalog could link any picture on the server, and visitors could see it. If your pictures are elsewhere, start the server with `--picture-folder FOLDER` or set `AMC_WEB_PICTURE_FOLDERS`. The start message and the pages for editors tell you when this is needed. The desktop stays as it is.
- **Changed:** guests and readers no longer see folders of pictures and media files, archives, or the reason why a file cannot be read. A search does not find these values. The web guide has a [table of what each person can see](docs/web.md#what-each-person-can-see).
- **Changed:** programs that use the API get these values only with the editor secret, also for reads. A wrong secret on a read is refused.
- **Changed:** when `AMC_WEB_EDITOR_SECRET` is set, or over SSE, the MCP server hides the same values, and `imdb_lookup` needs the token.
- **Changed:** the web server refuses forms when a proxy does not pass on the name of the website. See [Behind a proxy](docs/deployment.md#behind-a-proxy).
- An old page for default values, catalog properties, custom fields, loans, renumbering, pictures or Undo no longer overwrites newer changes.
- Editors can block one reader without a restart. A reader can no longer end the sessions of others by signing in many times.
- A reader can no longer use the session cookie to try editor secrets on another computer.
- Wrong secrets slow down only the address they come from. Cookies are limited to HTTPS behind an HTTPS proxy.
- Wrong reader accounts at the start give a readable message without the secrets.
- A test tries every address of the web server as guest, reader and editor.

### Display

- Thumbnails show group headings that open and close, check boxes and a size slider, and can hide the titles.
- Sort movies on the desktop by any number of fields. Show Extras in another order without changing the catalog.
- See values that an import kept without a field, in **Movie → Extra Values**, on the web and with `amc custom-fields extra-values`. Copy them, or make a custom field of one.
- The movie editor shows the name and color of a color tag, not its number.
- Default values cover the remaining movie fields, such as titles and people, and every text field of an Extra.
- Web: rows and posters have the color of the tag. Preferences has row, poster, rating and number choices for each browser.
- Web: Extras as thumbnails, with groups and display settings. Change several fields of several Extras in one step.
- Web: a list of template tags beside the template preview, and saved templates.
- The movie editor is wider when the text is larger, so no field is cut off.

### Fixed

- The date of a movie in an AMC catalog can be cleared. Before, saving failed with a message about JSON.
- A backup to a drive that is not connected reported success and wrote to the internal disk.
- An old or damaged copy could push out a good backup, and a wrong clock could delete the newest one.
- A damaged catalog stopped the desktop from starting. It now offers the backups.
- Reload showed an empty catalog when the file was gone.
- When the web server refused a form, some browsers showed a connection error and not the message, most of all with a server on Windows.

## [0.9.5rc1] - 2026-12-25

A candidate for testing on copies. **Before upgrading**, back up your catalog, pictures, scripts and templates together. See [what to try and how to go back](docs/rc-0.9.5.md). Stable updates stay on 0.9.3.

### Changed

- **CSV Extras:** CSV imports turn Extra columns, such as `ETitle`, into Extras. Before, they were kept as plain extra values.
- **Blank values:** A blank value in an imported file no longer clears an existing one unless you ask.
- **Replaced movies:** A movie replaced by an import keeps its place in the catalog order.
- **Lists of people:** Groups split them at commas too, when they have no semicolon.
- **Custom field lists:** A list custom field accepts any text in the movie form, as in the original. Grouping by a custom field that removes parentheses now also removes numerals such as `(II)`.
- **Reverse sorting:** `--sort-reverse` without `--sort-by` turns the catalog order around.
- **Web sorting:** Text sorting ignores upper and lower case.
- **Preferences:** The desktop window now has pages.
- **Media import:** Import Media has one window with every choice, and remembers the last ones.
- **Speed:** Sorting, searching and showing custom fields, and reading catalogs for an import, take less time in large catalogs.
- **HTML template exports:** An export stops if it would replace one of the catalog's own picture files.

### Added: movies and lists

- Set default values for new movies and Extras, including a picture and a color tag, on the desktop and web.
- Suggest values already used in the catalog for category, country, media type and similar fields, on the desktop and web. Edit these lists, let them grow when a movie is saved, and finish values while you type. On the web, start the server with `--lists FILE` to edit them.
- Choose the displayed title: original, translated, media label, two titles, or your own text with fields. Ignore articles such as The when sorting, or show them at the end. Available on the desktop, web and command line. Movies are not changed.
- Change one movie's number, or swap it with another movie, on the desktop and web.
- Renumber movies on the web. Sort by up to three fields first and start from any number, on the desktop, web and command line.
- Fill a new movie from a media file on the desktop, including its custom fields. Turn this on in Preferences.
- Choose the media file with **Choose File…** beside File Path in the desktop movie form.
- Edit catalog properties on the web. The desktop and web also show the file's name, size and format.

### Added: custom fields

- Edit every option of a custom field on the desktop and web: several values and their separator, list behaviour, text after the value, media property and script protection. The files keep the original's format.
- Suggest list values in the movie form. Add or remove one value at a time in fields with several values. New values can join the list, with one Undo.
- Add virtual fields. A template such as `[OriginalTitle] ([Year])` fills them.
- Rename, convert, move, fill and delete custom fields on the web, with a preview and Undo. Set the default for new movies.
- Export, import and delete all definitions, on the desktop, web and command line (`custom-fields`). A preview shows what changes and which values are lost.
- Copy the custom fields of a chosen catalog or definition file into new catalogs.
- Fill custom fields from CSV columns and from media files. Updates from a file can change custom fields too.

### Added: Extras

- Select, edit, check, move, sort and remove several Extras at once on the desktop. Copy them between movies, import files as Extras, and open their links and pictures.
- Check, change, remove, copy and sort several Extras at once in the web editor. The movie page shows Extra links and pictures.
- Show Extras as thumbnails on the desktop. Choose their size and what appears under each picture.
- Group Extras by category, tag, checked state or another field, on the desktop and web. Select a whole group at once.
- Sort Extras by up to three fields in one movie or many, with one Undo. Available on the desktop, web and command line (`sort-extras`).
- Upload pictures for Extras on the web, or create an Extra from each picture file.
- Move to the previous or next Extra in the desktop and web editors. The desktop asks before it discards changes.
- Choose a file for an Extra's link on the desktop, and open the folder of a linked file.

### Added: pictures

- Choose how a new picture is kept: stored in the catalog, copied to the catalog or pictures folder, or linked with a full or relative path. The desktop remembers the last choice. The web and command line can copy too.
- Manage the pictures a catalog already has: store them, copy them out, resize or convert them to JPEG, change link types, or remove them. Works on a selection or the whole catalog, with a preview and Undo, on the desktop, web and command line. Existing picture files are never changed or deleted.
- Give copied pictures new names. The old files stay, so Undo works.
- Export the pictures of several movies to a folder, or as a ZIP on the web. Build the file names from movie numbers, titles, media labels, custom fields and Extra details. Files already in the folder are never replaced.
- Drop a picture file on a movie in the web catalog, or on any upload form.
- Show picture size, format and location in the picture viewer.
- Paste a picture copied from the desktop into other programs on Linux.

### Added: import and export

- Review imports row by row. Match movies by number, title and year, or web address. Update only existing movies or chosen fields. Click a heading on the desktop to sort the rows.
- Choose what a catalog import does with pictures and Extras. Copies never replace a file, and a failed import leaves no new files.
- Choose the movie field for each CSV column, and save these maps under names. The import review offers them for files with the same headings. Files without a heading row work too.
- Choose the fields to fill in a media import, the size unit, the numbers, and what to do with duplicates and pictures. Save choices under names on the desktop. The web and command line have these choices too.
- Turn file names into titles with a list of replacements you can edit, order and test.
- Choose and order CSV export columns, including custom fields and Extras. Set the separator, title row, quotes and line breaks. Any single character can be a separator or quote. Available on the desktop, web and command line.
- Stop spreadsheets from running CSV text as formulas, with an option for CSV exports on the desktop, web and command line (`--protect-formulas`). It is off by default, because it adds an apostrophe that stays when you import the file again.
- Export SQL commands for MySQL, MariaDB, SQLite or PostgreSQL. Choose the columns, table names and date format, and add or update rows. Available on the desktop, web and command line.
- Choose what an export does with pictures: keep the links, copy the files beside the export or into its pictures folder, store them in AMC and JSON files, or leave them out. Limit this to movies, Extras, or stored, copied or linked pictures. Available on the desktop, web and command line.
- Sort exports and printed reports by up to three fields, each with its own direction, on the desktop, web and command line.
- Remember the last choices of each kind of export on the desktop, and save them under names. File names are never remembered. The web remembers the last export and import choices in the browser if you want.
- Open an exported file afterwards on the desktop. This is off at first.

### Added: templates and printing

- Copy movie and Extra pictures with HTML template exports, and fill the Extra picture and picture status tags. The web sends them as a ZIP.
- Make copied pictures smaller, with a maximum width and height. Available on the desktop, web and command line.
- Set the text for line breaks in the desktop HTML template export.
- Start a new template, save to the open file, and reopen recent templates in the HTML Template Editor. The export dialog offers recent templates too.
- Show movie lists, Extra lists and pictures in the web template preview.
- Show stored Extra pictures in print layouts.
- Export or print selected movies from the web. Reports can also use the current filter.

### Added: search, groups and statistics

- Group movies by any movie field, custom field or Extra field, on the desktop, web and command line. Group by first letters, year or month, or number steps.
- Show group headings in the desktop and web table. Set the order, the separator, the counts and where movies without a value go. Select a whole group on the desktop.
- Insert field names and operators in Advanced Search on the desktop and web.
- Show any movie field or custom field as a column in the web table, and sort by any movie field.
- Look up a movie on websites with addresses you can edit and order. The web movie page has the links too, and `amc-web --search-sites` sets the list.
- Show statistics as charts. Count all, selected, checked or visible movies by any listed movie field, custom field or Extra field. Save the chart as PNG or SVG and the numbers as CSV, on the desktop, web and command line. The desktop remembers the last chart and can copy the numbers. On Linux it can copy the chart too.

### Added: loans

- Manage loans in one place on the desktop and web: see each borrower's movies, lend and return them, and add or delete borrowers. Deleting a borrower can check in their movies.
- Lend or return movies with the same media label or the same original number together, on the desktop and web.

### Added: scripts

- Leave out movies or single changes in a script preview before applying it, on the desktop and web.
- Show only scripts for one site language, on the desktop and web. The desktop remembers the choice.
- Edit script properties, options and parameters in a form, on the desktop and web. Only the changed header lines are rewritten.
- Restore the default options and parameters of a script, on the desktop and web.
- Search the script source in the desktop editor with Ctrl+F, F3 and Shift+F3. The editor asks before closing with unsaved changes.

### Added: settings and help

- Change the desktop's keyboard shortcuts in Preferences. The menus show your keys. A key belongs to one command only, and all standard keys can be restored.
- Choose the folder where file windows start: the last one used or a fixed one, for each kind of file.
- Start the desktop with the standard, last, chosen or a new catalog. Set the number of recent catalogs, and clear the list.
- Choose what a double-click does, when to ask before removing or undoing, the number of new movies, the largest size of new pictures, and more, in Preferences.
- Choose a proxy for scripts, OMDb, picture downloads and update checks, on the desktop or with `--proxy` on the command line, web and MCP servers. The password is never saved.
- Choose the layout, rows, sorting, table columns and language each browser starts with, on a web Preferences page. It needs no account.
- Use the same keys in every desktop window: Escape closes, Return presses the main button, Tab leaves text boxes and F1 names the field. Windows with changes ask before Escape closes them. On Linux, Ctrl+A now selects all text in a field.
- Show the desktop's newer windows, choices and messages in Spanish and French. The web movie page is translated too.
- Add Help and About pages to the web. Editors can check for updates there. **Help → User Guide** opens the guide from the desktop.

### Fixed

Fixes that prevent lost data:

- An export can no longer replace the open catalog. Exports, saved pictures and field definition files now refuse its name. Before, the command line could lose the whole catalog this way.
- Native `.amc` files list custom fields in the order the original program expects. Before, the original could show values under the wrong field.
- Control characters, for example from pasted text, no longer hide the Extras or custom fields of a movie in catalogs that came from XML. Extras and values that were hidden this way show again. They also no longer make an XML export unreadable, and such files open now.
- The web movie form no longer puts values in the wrong custom field when the fields changed after the form was opened. An old Loans page no longer returns a newer loan.
- Extras with a stored picture are kept when an XML catalog is exported to AMC.
- XML exports with CSV columns such as `My Column` can be opened again. The name becomes `My_Column`.
- A CSV import keeps text in URL fields that is not a full address, such as `www.example.com`.
- A preferences file that cannot be read is copied to `gui-preferences.damaged.json` before new preferences replace it. Preferences are saved also when a folder name is not valid UTF-8.

Other fixes:

- Imported movies, media files and field definitions get their own permanent identities. Before, some of these imports were refused or could repeat an identity.
- Web forms fit on phones: hints no longer touch the fields, and check boxes and links are easier to tap. Desktop windows stay inside the screen with large text.
- Expressions for file names and disk marks stop after two seconds instead of blocking the program or the web server. The web server also disconnects visitors who stop sending for a minute.
- Returning a group no longer fails when some of its movies are at home, and leaves other people's loans alone.
- The desktop Script Manager shows every button. Some were cut off, and **Remember options** was hidden behind another button.

### Security

- Audit dependencies for known CVEs: Pillow 13.0.0 carries CVE-2026-137940 (ImageMath integer divide/modulo overflow on `INT32_MIN / -1`); no fixed version is available yet (13.0.0 is the latest), so the bump is deferred and tracked in docs/ROADMAP.md. AMC Python does not use ImageMath, so catalogs and pictures do not reach the affected code.

### Project

- Correct the [interface checklist](docs/upstream/interface-checklist.tsv) against the program. Tests now check its numbers, statuses, named tests and menu commands.

## [0.9.3] - 2026-12-24

**Before upgrading**, back up your catalog, pictures, scripts and templates together. Checks that need physical devices, screen readers, live providers or original AMC on Windows are still open. See the [upgrade and rollback steps](docs/rc-0.9.3.md#upgrade-and-rollback).

- Fill every tag of the original HTML template menu: date, time, picture status, Extra labels, tag color, and catalog details in print layouts. Owner tags work for AMC catalogs. Empty ratings no longer leave a tag in the page.
- List every template tag under **Insert Field** in the HTML Template Editor.
- Record a desktop and web status for all 1,760 controls in the [interface checklist](docs/upstream/interface-checklist.tsv).
- Run one script across several movies with shared variables in the CLI, desktop and browser. `run-script` accepts several movie numbers.
- Let scripts propose new movie numbers, checked state and color tags. Renumbering is previewed, saved together, and undone as one change.
- Choose the files a script may read or create in the desktop and browser Script Managers, then save created files as a ZIP.
- Add the AMC script regular expressions, file and folder helpers, natural sorting, and remaining Extra, picture and option functions. Regular expressions stop after two seconds.
- Script messages no longer end a desktop or browser run. The desktop can continue or stop, and the browser lists messages with the results.
- Edit and view the category, URL, comments, tag, creator and checked state of Extras in the desktop and browser.
- Include the license texts of the bundled Python, Tcl/Tk, PyInstaller and Linux system libraries in desktop packages.
- Install missing publisher companion units with browser script updates, and keep them when that script is edited in the browser.
- Run FilmAffinity (ES) through the built-in HTTPS requests in place of its `curl.exe` launcher.
- Navigate the current desktop results from the movie editor without losing drafts.
- Keep web edits recoverable after validation errors, write failures, stale submissions, temporary catalog failures, and expired editor sessions, and improve editing on narrow screens.
- Localize desktop movie editing and save and recovery feedback in Spanish and French.
- Localize the primary browser movie form and draft recovery pages in Spanish and French.
- Save named paper settings and optionally embed linked posters and Extra artwork in desktop Details print previews.
- Three-Way Sync can propagate a confirmed deletion when the surviving record is unchanged, after verifying backups for both copies.
- Pair known records with different IDs explicitly during a three-way comparison, without changing their saved IDs.
- Support the original AMC StringUtils1 `TextBefore` limits and state in the fallback runtime. Replay an original AnimeNfo search and verify apply, reopen and Undo in JSON and AMC.
- Replay the original BDFCI XML search and verify cancellation, result selection, apply, reopen and Undo in AMC.
- Replay the original 365dni.cz HTML importer through apply and AMC reopen, including embedded artwork.
- Desktop script updates can review and install missing publisher companion units without replacing shared local units. Scripts can read embedded picture dimensions and format.
- Run original XML imports and stage text, XML, and picture exports using explicitly selected CLI file aliases. Add Windows-style path helpers and string-list sorting and insertion.
- Expand installer-script verification with local maintenance, approved file import and export, recorded provider results, and safe no-match paths. Document the live Moviecovers metadata checks and add a legacy response charset fallback.
- Stage verified batch backups only once to avoid nested temporary paths during Windows saves.
- Follow persistent movie IDs after renumbering. Clear ambiguous saved selections when files or records change.
- Show batch results and retry guidance. Keep script commands, loan history and the original command guide usable at large text sizes.

- Optionally remember desktop views by catalog and reset the layout independently.
- Keep migration actions visible at large text sizes. Exercise sample recovery and catalog switching in the keyboard check.
- Replay recorded script responses offline and build a [Windows acceptance kit](docs/packages.md#windows-acceptance-kit) in CI.

## [0.9.3rc1] - 2026-12-20

- [Try the candidate on a copy](docs/rc-0.9.3.md). Stable updates stay on 0.8.2.
- Explore an offline sample, find original commands and migrate a collection with a verification report.
- Simplify desktop browsing, field navigation and batch previews. Preserve context after browser edits.
- Check linked Extra pictures on restore and offer explicit recovery for trusted 0.8.1 backups.
- Expand regression tests and enforce coverage by area.

## [0.9.2rc1] - 2026-12-20

- [Read the migration and rollback guide](docs/rc-0.9.2.md) before testing a copied collection.
- Fix candidate version comparisons and verify that update asset names match their tags.
- Omit request URLs from access logs, mask sensitive script parameters and redact lookup errors.
- Include import and cleanup dependencies in the container and dependency metadata in desktop packages.
- Translate custom-field change summaries into Spanish and French. Add a separate, hash-checked script revision audit.

- On Ctrl+C during linked picture uploads, remove unused new pictures and retain those referenced by the saved catalog. Reload the catalog after an interrupted save.
- Give each desktop preferences save its own temporary file so simultaneous saves cannot overwrite each other's pending changes. The last completed replacement determines the saved settings.
- Display desktop icons and pictures through Tk's PNG decoder when Pillow's Tk bridge fails to load.
- Preview scoped XML, CSV and AMC exports before writing. Sort by custom values and prefill new movie forms with editable defaults. Review custom field conversions, deletions, ordering and blank fills with backup and Undo.
- Compare three saved copies using persistent movie IDs, choose conflict winners and verify both backups before syncing. Keep both backups until the two files have been checked.
- Track accepted script sources with persistent IDs, compare publisher revisions and include unit changes in source digests.
- Paste selected fields, group several names, insert advanced search functions and print catalog templates with Extra loops, embedded posters and rating stars.
- Run and resume private browser script previews with prompts and cancellation. Adjust table order and widths, crop each upload separately and preview restricted HTML.
- Verify bundled script checksums and replay a recorded OMDb preview in desktop package tests. See [development verification](docs/verification-0.9.2.md) for remaining release checks.

## [0.8.2]

- Include linked Extra pictures in portable collections and scheduled backups. Stop rotation if a picture is missing or the catalog changes during packing. Keep separate copies of Extra pictures for archives created with 0.8.1.
- Confirm ambiguous number-only matches before syncing fields and reject a changed source catalog.
- Keep catalog-wide loan history, managed borrowers, archived duplicates and imported metadata namespaces out of partial JSON exports. Selected records can still contain private data.
- Preserve the generic title during native AMC export when both original and translated titles are empty.

## [0.8.1]

- Preview individual fields before rolling back older edits or copying changes from another catalog. Reuse cleanup presets with regular expressions.
- Track editions, shelves, franchises, alternate titles, personal reviews, purchases and values. Explore charts and filmographies.
- Save workspaces, customize overview fields and quick commands, choose a player, export artwork and switch between light and dark themes.
- Expand Spanish and French desktop translations. Some prompts and validation messages still appear in English.
- Import DVD Profiler XML, GCstar and Kodi NFO files. Preview Jellyfin movie metadata over HTTPS. The Jellyfin adapter has been tested with simulated responses only.
- Install the web catalog on supported browsers and optionally share a credential-free HTTPS origin by QR code.

[Workflow guide and verification limits](https://github.com/luisriverag/amc_python/blob/v0.8.1/docs/workflows.md)

Back up your catalog and linked pictures before editing. Native export
verification covers AMC 4.2.3.2 beta on Windows-1252. Review the
[migration guide](https://github.com/luisriverag/amc_python/blob/v0.8.1/docs/getting-started.md#import-an-existing-collection).
The macOS applications use ad hoc signatures and are not notarized.
The Windows executable is unsigned.

## [0.8.0]

- Protect catalog fields from script updates. Use the optional system keyring for trusted CLI scripts and review the [242-script compatibility report](https://github.com/luisriverag/amc_python/blob/v0.8.0/docs/verification-0.8.0.md). Live provider success remains unverified.
- Run health checks, compare duplicates, clean selections and verify a recovery copy before batch edits.
- Preview media relinking, inspect streams with optional FFprobe and export Kodi NFO files.
- Track favorites, watchlists, viewing history and overdue loans in Smart Collections.
- Find desktop commands from the keyboard, browse full screen and request focus descriptions.
- Require web sign-in with --private, configure reader accounts and revoke browser sessions.
- Move catalogs, pictures and templates in verified ZIP archives. Rotate backups from a scheduler and export anonymous diagnostic counts.

This release combines the work planned for 0.7.3 through 0.7.9. Those milestones have no separate downloads. Activity and loans can contain personal data. Keep archives private.

Back up your catalog and linked pictures before editing. Native export
verification covers AMC 4.2.3.2 beta on Windows-1252. Review the
[migration guide](https://github.com/luisriverag/amc_python/blob/v0.8.0/docs/getting-started.md#import-an-existing-collection).
The macOS applications use ad hoc signatures and are not notarized.
The Windows executable is unsigned.

## [0.7.2]

- Edit single-movie HTML templates with live preview, custom fields and
  printable copies. Choose paper size, orientation and margins.
- Translate more desktop controls and headings into Spanish and French.
  Some dialogs still use English.
- Retry transient macOS disk-image verification resource failures.

Back up your catalog and linked pictures before editing. Native export
verification covers AMC 4.2.3.2 beta on Windows-1252. Review the
[migration guide](https://github.com/luisriverag/amc_python/blob/v0.7.2/docs/getting-started.md#import-an-existing-collection).
The macOS applications use ad hoc signatures and are not notarized.
The Windows executable is unsigned.

## [0.7.1]

### Added

- Copy URL and Copy File Path from Movie or the right-click menu.
  Paste a single copied image file on supported desktops, check out a
  group by media label and see how many movies use a custom field.
- Recover the newest readable automatic snapshot into a new file with
  `amc -c movies.amc recover-latest recovered.amc`.
- Prototype persistent IDs through the Python API on working copies.
  Existing catalogs keep their current format and IDs are opt-in.

### Fixed

- Coordinate desktop, CLI and web writes and reject stale edits.
  An empty lock file remains beside the catalog.
- Avoid repeatedly scanning prior movie numbers while loading large catalogs.

### Installation and migration

Back up your catalog and linked pictures before editing. Native export
verification covers AMC 4.2.3.2 beta on Windows-1252. Review the
[migration guide](https://github.com/luisriverag/amc_python/blob/v0.7.1/docs/getting-started.md#import-an-existing-collection)
and [verification limits](https://github.com/luisriverag/amc_python/blob/v0.7.1/docs/baseline-0.7.1.md).
The macOS applications use ad hoc signatures and are not notarized.
The Windows executable is unsigned.

## [0.7.0]

### Added

- View, zoom, pan and rotate posters. Copy pictures between movies, paste
  system images, drop image files and repair broken links by filename.
  Open a movie's media file or containing folder.
- Preview Catalog, Loans and Details reports in English, Spanish or French
  on desktop and web. Print or save a PDF from the browser. Choose Spanish
  or French for common desktop menu commands.
- Recover a snapshot into a new catalog, choose CSV delimiters and encoding
  on import, export AMC field tags in CSV and export JSON.
- Share script state across a batch, inspect field names and tags, and
  configure numeric options and approved HTTPS hosts for desktop previews.

### Fixed

- Retry transient busy disk image operations during macOS packaging.

### Installation

Back up your catalog before editing. The macOS apps use ad hoc signatures
and are not notarized. The Windows executable is unsigned.

## [0.6.7]

### Fixed

- Keep Space, Delete and movie editing shortcuts out of desktop Search.
  Check for external file changes before saving a desktop edit.

### Added

- Select All, Select None, Invert Selection, checked and unchecked
  selection, counts, context commands, movie clipboard, duplication and
  one-field batch editing with Undo. Use Ctrl+A or Command+A in results.
- Create catalogs, manage recent paths, restore the last view and optionally
  rotate automatic backups. Add saved filters, history, missing-data filters,
  grouping fields, F3 navigation and title prefix lookup.
- Adjust grid fonts, stripe rows, toggle checkboxes, drag and fit columns,
  and display custom values.
- Keep browser selections across pages of the same search. Select up to
  250 matching movies, duplicate them or edit a shared field.

### Installation

- Back up catalogs and linked images separately before migration. Native
  export coverage is for AMC 4.2.3.2 beta with Windows-1252. Windows builds
  lack a publisher signature. macOS builds are ad hoc signed and lack Apple
  notarization.

## [0.6.6]

### Fixed

- Fix the macOS “damaged” warning caused by a change in the Unicode spelling
  of a bundled script after copying the app. Both Intel and Apple Silicon
  packages now use `Cinestore.ifs` with the original script contents.
- Verify the app signature inside each mounted disk image and again after
  copying the app. The builds still lack Apple Developer ID signing and
  notarization.

## [0.6.5]

### Changed

- Default new desktop and command-line catalogs to native AMC 4.2. Keep
  using an existing default JSON catalog when no AMC catalog is present.
- Use the validated on-disk state after native saves so successive editor
  actions agree on the current catalog revision.

### Added

- Add desktop toolbar icons and independent visibility settings for the
  movie, picture, and Extras toolbars and the status bar.
- Customize toolbar commands and order, choose an icon theme, and browse
  desktop thumbnail pages at a preferred size.
- Set desktop grid row spacing and apply original AMC color tags to
  selected movies with Undo.
- Add browser grouping, advanced search, multi-field sorting, table column
  choices, movie navigation, and batch check and uncheck.
- Add browser Script Manager for authenticated editors, with script
  selection, recorded previews, atomic apply, source editing, and publisher
  updates for server-configured scripts.
- Manage Extras and custom-field definitions from the browser editor.
- Assign browser picture uploads to selected movies in one undoable save.
- Keep the browser movie table visible alongside Details and HTML previews.
- Remember which desktop movie columns are visible. Resize the list and
  preview using the divider or the View menu.
- Restore desktop column widths, display order, and sort settings.
- Browse desktop catalog results by category, director, year, or borrower.
- Combine field and custom-field conditions in desktop Advanced Search.
- Jump between movie editor sections without discarding the draft.
- Hide the desktop file toolbar and collapse secondary catalog filters on the web.
- Reopen recent desktop catalogs, jump to a movie number, or pick a random
  movie from the current results.
- Select, check, and uncheck displayed movies. Preview scripts on a
  selection and apply successful changes in one undoable save.
- Save a desktop view sort on up to three fields with separate directions.
- Edit scripts, install selected-script updates from the AMC publisher,
  and cancel script previews during execution.
- Preview desktop catalog imports and choose whether to renumber or skip an
  incoming movie, or replace the existing movie with the same number.
- Include 112 original AMC 4.2.3.3 installer scripts and four shared units in
  the Extras bundle and native packages, alongside the corrected OMDb script
  and the actor-extra example.

## [0.6.2]

### Fixed

- Preserve linked posters when merging a catalog from another folder and
  store imported picture links with forward slashes.
- Retry update checks with a bundled CA store after certificate verification
  fails. Offer to open GitHub Releases when a check fails.

### Added

- Add a desktop AMC Script Manager with bundled and user script discovery,
  syntax diagnostics, offline replay, and a single-movie change preview.
- Support explicit script license, warning, and confirmation decisions.

- Expand the AMC Pascal runtime with local shared units, reference parameters,
  list and tree pickers, in-memory string lists, and one-dimensional arrays.
- Replay script web responses and preview movie fields, custom fields, and
  embedded pictures before applying changes.

## [0.51.0]

### Added

- Add a built-in HTML movie card to the desktop HTML layout and browser movie
  pages.

- Support AMC script options, parameters, loops, and supplementary record
  operations in the catalog-only runner. Native installers and the separate
  Extras download contain the verified swap and actor-record scripts.
  Simple shared Pascal units, opt-in HTTPS requests, and offline request replay
  are supported by the same runner.

- Export a scratch catalog for running original AMC website scripts and preview
  the resulting metadata, embedded pictures, and Extras before merging them.

- Run supported catalog-only AMC scripts from the desktop Movie menu and CLI.
  The original `SwapFields.ifs` previews and applies string-field swaps.

- Add **Help → Check for Updates** to find stable GitHub releases and open
  the matching desktop installer in the browser.
- Add an original project mark to the desktop window, native packages,
  web catalog, and README.

## [0.5]

### Fixed

- Preserve line breaks in AMC XML custom-field attributes and synthesize the
  formatted title from original and translated titles when needed. Explicit
  formatted titles continue to take precedence.
- Preserve the web catalog's search, filter, sort, layout, and page when
  returning from movie details.
- Wrap Windows desktop toolbars at narrow widths and enlarged Tk scaling.
- Keep the desktop list scrolled to the same area when an edited movie leaves
  the current filter.
- Keep long titles within the responsive web catalog and give filter controls
  explicit accessible names.

- Convert legacy AMC 2.1 and 3.0 dates using their original day numbering
  when importing files or upgrading older JSON migrations.

- Preserve catalog column and GUI settings in XML exports without custom-field
  definitions, and import legacy XML movie-level custom attributes into native
  catalogs.

- Preserve AMC frame-rate text and multi-part file sizes across XML, JSON and
  native export. Numeric edits take precedence over retained text.

- Preserve out-of-range native watched dates through JSON and native export.

- XML-to-native export preserves repeated custom values in definition order
  when their counts match. It reports ambiguous, undefined or nested custom
  values before replacing an existing export.

### Added

- Put titles, year, ratings, and watched controls first in the desktop movie
  form. Media and technical fields have their own sections.
- Verify typed custom fields across native and XML interchange using genuine
  AMC 4.2 fixtures, and exercise the native reader's resource limits against
  a genuine AMC catalog.
- Add an optional MCP server with typed catalog tools, stdio and loopback SSE.
- Configure version tags to publish signed Docker images to GitHub Container Registry.

- Complete the versioned catalog API with previewed imports, scoped downloads,
  backups, restores, and duplicate review.

- Add bearer-authenticated movie CRUD, atomic bulk changes, and picture
  uploads and clearing to REST API v1.

- Add optional authenticated browser editing, including movie and loan
  workflows, picture upload and crop, import previews, export downloads,
  backups, duplicate review, and selective IMDb updates.
- Add focus-scoped keyboard shortcuts for web catalog navigation and movie
  creation.

- Review paginated loan history in the web catalog and download the same
  upstream-style TSV used by desktop export.

- Add field-scoped search, whole-field matching, and exclusion to the web catalog
  and movie-list API. The web catalog also has a Statistics page.

- Add typed movie fields from **File → Add Custom Field**. New definitions
  append to the existing order and leave previously stored values intact.

- Edit existing custom-field display names and ordered List choices from
  **File → Custom Field Definitions**. Stored tags and movie values stay intact.

- View and edit the catalog owner, email, website, and description from
  **File → Catalog Properties**. Changes support undo and native or XML export.

- Keep the focused movie form field visible while navigating with the keyboard.
  Field validation stays beside the input and returns focus there without
  discarding other edits.

- Promote AMC 4.2 native export for the verified AMC 4.2.3.2 beta and
  Windows-1252 combination. The CLI warns for other export codecs.

- View, edit, or clear Date Watched in the desktop app.

- Add, remove, and reorder supplementary records in the desktop Extras tab.
  Set or clear a record’s picture link from the editor.

- Edit existing supplementary titles and descriptions from the desktop Extras
  tab. Edits preserve record order and picture links.

- The desktop Details layout now has Overview, Custom Fields, and Extras tabs.
  Clear filters resets the catalog view, and the movie form has a Cancel button.

- CI prepares native desktop previews as a Windows `.exe`, macOS `.dmg`
  disk images, and an Ubuntu `.deb`, with Python and Tcl/Tk included.

- CI builds and uploads tested CPython 3.12 offline installation bundles for
  Windows x64, macOS Apple Silicon and Intel, and Linux x64.

- Docker and Compose deployment for the read-only web app and API, with a
  non-root process, read-only catalog mount and HTTP health check.

- The desktop Add Movie and Edit Movie dialogs can edit values for imported
  AMC custom-field definitions, retaining native and XML interchange data.

- The read-only web server exposes JSON catalog metadata and statistics at
  `/api/v1/catalog` and `/api/v1/stats`, including counts by director, category,
  country and rating.
- Added read-only movie listing, detail and poster endpoints. Listings support
  search, filtering, sorting and pagination. Posters use the same validated
  image limits as the web catalog.
- Added `/api/v1/openapi.json` for read-only endpoint discovery and client
  generation.

- **CLI (amc)**: covers catalog CRUD, search, sort, renumber, merge, loans
  (single/batch, with media-label and retained-native-number grouping), managed
  borrowers, backup/restore, statistics, duplicate detection, media import,
  picture link/embed/crop/clear/export (single and atomic batch), legacy script
  metadata inspection and configuration, and OMDb-backed IMDb lookup/update
  (`imdb-lookup`).
- **Desktop GUI (amc-gui)**: Tk desktop with table/details/poster layouts, a
  full menu bar and matching toolbar/context menu, undo/redo, checked/loan
  filters, interactive drag-to-select picture cropping, batch picture
  set/assign/clear, an Import Media workflow, upstream `$$TAG_NAME` HTML
  template export, a Preferences dialog, and a **Movie / Update from IMDb...**
  dialog sharing the CLI's preview-then-apply OMDb contract.
- **Web interface (amc-web)**: read-only web interface with a responsive
  table/poster gallery, search, pagination, and safe external-link handling.
- **JSON v1 catalog format**: the project's own persistence format with strict
  envelope/schema validation, atomic writes, and BOM tolerance on read.
- **Interchange formats**: AMC-compatible XML read/write, CSV read/write with
  AMC and Python field-name aliases, static escaped HTML export, and an
  experimental source-derived AMC 4.2 native binary reader/writer (see
  `docs/compatibility.md` — native format compatibility is not yet
  upstream-verified; see ADR-0001 in `docs/decisions.md`).
- **CatalogService**: the shared, failure-atomic application boundary behind
  the CLI and GUI (see ADR-0002).
- **Script metadata inspection**: non-executing legacy "Get Info" script
  metadata inspection (`amc.scripts`) — permissions, options, parameters,
  static names — with no IFPS execution (see ADR-0005); a first-party OMDb
  IMDb-lookup/update provider (`amc.omdb`) covers the two most-used script use
  cases instead.
- **Media analysis (amc.media)**: bounded, dependency-free media analysis for
  portable file facts plus PCM WAV/FLAC/AIFF/MP3/MP4/OGG duration and bitrate.
- **Fixture provenance infrastructure**: `tests/fixtures/`'s manifest schema,
  `tools/validate_fixtures.py`, `tools/verify_fixtures.py`, redistribution-cleared
  script fixtures, and a hand-authored synthetic native/XML edge-case fixture pair
  (see ADR-0001).
- **Engineering baseline**: `tools/check.py` (Ruff lint, Ruff format, mypy, full
  test suite with branch-coverage floor, bytecode compilation, fixture validation,
  license-inventory validation, native-fixture verification, and CLI smoke check)
  and `tools/check_package.py` (isolated sdist/wheel build and install); `tests/`
  split into `unit/`, `integration/`, `compatibility/`, `cli/`, `gui/`, and
  `tooling/` (see ADR-0007); `mypy` in default mode (see ADR-0008); `ruff format`
  as the canonical formatter; Linux and Windows CI across four supported Python
  versions.
- **Field-scoped search**: `Catalog.search` now accepts `field` (restrict to one
  movie field), `whole_field` (exact match instead of substring), and `reverse`
  (movies that do *not* match); the desktop search bar gained matching dropdown
  and checkbox controls; the CLI `search` command gained `--field`/`--whole-field`/
  `--reverse` flags.
- **Previous/Next Movie navigation**: desktop Previous Movie/Next Movie commands
  (`Ctrl+PageUp`/`Ctrl+PageDown` and a new **Movie** menu entry pair) step the
  table selection by one row, matching upstream's no-wraparound behavior at either
  end.
- **Help menu and About dialog**: desktop **Help** menu with an **About AMC
  Python...** dialog showing version, license, and a link to this project's
  repository, matching upstream's own Help menu.
- **Export scope and sort**: every CLI `export-*` command now accepts `--scope
  {all,checked}` and `--sort-by FIELD [--sort-reverse]`; the desktop Export flow
  opens an **Export options** dialog offering All/Selected/Checked/Visible (each
  with a live count) and the same sort controls; neither the catalog's own movie
  order nor its saved file are touched by an export.
- **Media-folder import depth limit**: `discover_media` accepts `max_depth`,
  exposed through CLI `import-media --max-depth` and the desktop Import Media
  workflow.
- **Multi-part media merging**: optional merging of adjacent `CD1`/`CD2`-style
  files, including a bounded configurable disk-tag expression in the CLI.
- **Poster discovery on media import**: optional linked or embedded poster
  discovery during media-folder imports, preferring same-stem images before a
  configurable folder-image name.
- **Media-metadata extraction modes**: full, deferred, and skipped
  media-metadata extraction modes in the CLI and desktop folder-import workflow.
- **Media import defaults**: a shared default common-video extension set and
  bounded regex cleanup for filename-derived media titles.
- **HTML preview layout**: a fourth main-window layout (**HTML**) renders the
  selected movie live through a user-chosen Individual template via `tkinterweb`
  (see ADR-0009); **Tools → Choose HTML Preview Template...** sets the template
  file, persisted in `GuiPreferences.html_preview_template`.
- **Native sample catalog fixture**: genuine, redistribution-cleared
  seven-movie demo catalog from genuine AMC 3.5.1 and 4.2.0 installs, with all
  eight represented custom-field types, embedded pictures, and supplementary
  records; this port's first genuine evidence for populated movies, custom fields,
  and embedded pictures in native format (see `docs/PORT_AUDIT.md` finding 39).
- **Native empty and one-movie fixtures**: genuine empty (3.5/4.1/4.2) and
  one-movie (4.1/4.2) AMC catalogs with provenance manifests; this port's first
  `upstream-generated`-origin native fixtures.
- **Custom-values fixture**: genuine `amc-4.2.3-custom-values` pair covering
  borrower and populated and unset Boolean and Date custom-field types in both
  native and XML formats.
- **CSV export (AMC Windows dialect)**: `export-csv` now writes Windows-1252
  encoded files with semicolon separators and double-quote escaping, matching the
  format AMC's own import dialog auto-maps; opt in via the CLI guide.
- **`Movie.date_watched` typed field**: `DateWatched` is now a first-class `str`
  field on `Movie` (between `date` and `borrower`), round-tripping through native
  `.amc`, XML, and JSON without touching `extras`; existing JSON catalogs that carry
  `extras["DateWatched"]` migrate automatically on first load; `$$ITEM_DATEWATCHED`
  in HTML templates reads from the typed field.
- **MP4/MOV/M4V video-track metadata**: `inspect_media` now parses `moov/trak`
  boxes to extract video-track resolution (`1920x1080`), framerate (from `mdhd`
  timescale+duration and `stts` sample counts), and codec name (FourCC mapped to
  human-readable strings: `avc1`→AVC, `hvc1`→HEVC, `vp09`→VP9, `av01`→AV1,
  etc.); `movie_from_media` carries the new data into `Movie.resolution` and
  `Movie.framerate`; `MediaInfo` gains `resolution: str` and `framerate: float | None`.
- **Bounded XML and CSV import**: `load_xml` and `load_csv` now accept
  `max_bytes: int | None`; `load()` and `CatalogService.import_from` thread the
  limit through; the CLI `import --max-input-bytes` flag now applies to XML and
  CSV sources as well as native catalogs.
- **OMDb poster download**: `amc.omdb` gains `poster_url_from_omdb` (extract the
  `Poster` field from an OMDb record) and `fetch_poster` (bounded image download
  with configurable `max_bytes` and an injectable `opener` for testing); the CLI
  `imdb-lookup` gains `--download-poster` and `--max-poster-bytes` to fetch and
  embed the poster atomically via `set_picture` after applying the field preview.

### Changed

- Documented migration and recovery using a separate JSON catalog and linked
  image backups. The CLI and desktop describe native AMC 4.2 export as
  experimental with limited upstream verification. The compatibility matrix
  records the AMC 4.2.3.2 beta and Windows-1252 evidence.

- **Lint rules expanded**: Ruff now enforces `B` (flake8-bugbear) and `I`
  (isort) rules in addition to the existing `E4`/`E7`/`E9`/`F` set;
  `B905` (`zip` without `strict=`) is suppressed project-wide; two `B023`
  loop-variable closures in `native.py` are fixed with default-argument binding
  and two in `gui.py` are suppressed with `# noqa: B023`; import blocks across
  the codebase are sorted by the auto-fixer.
- **Package metadata**: `pyproject.toml` gains `authors`, project `urls`
  (Repository, Bug Tracker, Changelog), Python 3.13 classifier, and
  `Operating System :: OS Independent` / `Intended Audience :: End Users/Desktop`
  / `License :: OSI Approved :: GNU General Public License v2 or later (GPLv2+)` /
  `Environment :: Win32 (MS Windows)` classifiers.

- **Add/Edit Movie dialog layout**: the ~30 fields are now grouped into named
  sections (Identification, Classification, Cast & Crew, Description, Technical
  Details) instead of one long flat list, matching upstream's own grouped
  multi-field-per-row Edit Movie layout; related fields pack side by side in
  landscape and reflow to one field per row in portrait so resizing never clips a
  field.
- **Export HTML template flow**: replaced three sequential blocking file dialogs
  (full-catalog template, individual-movie template, individual-pages folder) with
  one dialog presenting both as independently enabled sections — matching
  upstream's own Export screen — each with its own template picker and upfront
  validation instead of silently doing nothing on a blank selection.

### Fixed

- Saving a desktop movie edit preserves the table scroll position and keeps
  the edited row visible when it still matches the current filter.

- Native AMC export preserves an unchanged frame-rate spelling such as `25`
  instead of rewriting it as `25.0`. Editing or clearing the value overrides
  the retained spelling. The genuine seven-movie 4.2.0 sample now round-trips
  through JSON byte for byte.

- **XML FormattedTitle synthesis**: `save_xml` now writes `FormattedTitle` for
  every movie, synthesising it from `original_title`/`translated_title` using
  AMC's own DLL-mode formula when no explicit title is set — "original
  (translated)" when both are present, whichever is non-empty when only one is.
  Previously, native-sourced movies (which have no stored title) were exported
  without `FormattedTitle`, which diverged from AMC's own exports and broke
  exact comparison with genuine fixtures. Verified against the genuine AMC
  4.2.3.2 expanded fixture.
- **XML round-trip covers all custom-field types**: all eight AMC custom-field
  types (Boolean, Date, Integer, List, Real, String, Text, URL) are now verified
  to survive native→XML→native and native→JSON→XML→native conversions using the
  genuine 4.2.0 sample catalog (Integer, Real, String, URL were not previously
  exercised in a cross-format path test).
- **Large-catalog stress tests**: a 1 000-movie synthetic native round-trip and a 500-movie native→JSON→XML→native full pipeline test verify that the default `NativeReadLimits` budgets are not violated at scale.
- **Budget boundary offsets for all eight read limits**: three previously
  untested `NativeReadLimits` budgets (`max_list_values_per_field` offset 727,
  `max_total_string_bytes` offset 81, `max_movies` offset 185713) are now
  verified against the genuine 4.2.0 sample catalog with deterministic error
  codes and exact byte offsets, completing fixture evidence for every limit.
- **CSV import encoding**: accepts explicit Windows-1252 encoding and semicolon
  or tab separators for upstream AMC exports.
- **XML export encoding**: supports `--encoding windows-1252` for legacy Ant
  Movie Catalog on Windows systems that use ANSI code page 1252.
- **Date Added import**: modern native imports expose the date added as an ISO
  date; native 4.2 exports write edited ISO dates and dates carried over from XML.
- **Date Watched interchange**: Date Watched now transfers between native AMC 4.2
  files and XML.
- **XML picture and text export**: stores linked pictures, descriptions, and
  comments in the movie attributes AMC reads; preserved supplementary sections
  keep their original content and whitespace.
- **HTML template title**: AMC HTML templates display the source titles for movies
  without a stored formatted title.
- **XML custom-field round-trip**: XML round trips retain per-movie custom fields
  and ordered supplementary records.
- **HTML preview file URL**: desktop HTML previews now use valid file URLs for
  template directories, including paths with spaces; HTML export rejects rooted
  picture directories consistently on Windows and POSIX.
- **Linked picture resolution**: imported AMC catalogs now resolve pictures from
  subdirectories relative to the catalog on every platform, including
  backslash-separated Windows links and case differences on case-sensitive
  filesystems; moved catalogs recover an absolute Windows link when its
  catalog-directory suffix still matches; a bounded fallback accepts a unique
  matching filename below the catalog directory but refuses ambiguous matches.
- **Native List custom field**: a List-type field previously crashed
  `read_native_catalog` outright because `field_type` was compared against the
  bare string `"list"` instead of upstream's Pascal enum identifier `"ftList"`;
  the writer had the mirror-image bug, silently dropping list values; both are now
  correct (see `docs/PORT_AUDIT.md` finding 39).
- **Native sentinel values**: `year`, `length`, `video_bitrate`, `audio_bitrate`,
  and `media_count` now round-trip upstream's `-1` "no value" sentinel as `None`
  instead of the reader passing through the literal `-1` and the writer writing
  `0` for an unset field (see `docs/PORT_AUDIT.md` finding 38).

[Unreleased]: https://github.com/luisriverag/amc_python
[0.6.2]: https://github.com/luisriverag/amc_python/releases/tag/v0.6.2
