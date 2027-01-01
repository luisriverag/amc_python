# Desktop interface

**New to the desktop?** Start with [your first catalog](getting-started.md#first-launch-on-desktop).
See [movie editing and field layouts](desktop-editor.md), [database and media import](desktop-import.md),
[picture and file drops](desktop-pictures.md) and the [script debugger](desktop-debugger.md).

See [report pages, charts and sort controls](desktop-reports.md),
[workspace commands and keyboard shortcuts](desktop-workspace.md),
[CSV and script editing](desktop-wizards.md), [HTML template tabs](desktop-templates.md)
and [picture, Extra and loan controls](desktop-media.md).

Press F1 for local instructions in Print Preview, the HTML Template Editor,
Set Picture, Script Manager, Script Properties, Export options, import review,
Loans, Preferences or About. In a movie editor F1 describes the current field.
Press Ctrl+Shift+P (Command+Shift+P on macOS) to find a command by name.

**Help → User Guide** opens this page in the browser. **Help → Where is this feature?**
maps original English AMC captions to current controls. Try **Grid fields**,
**From script** or **Manage fields** in the command finder. Only available
commands appear. For example, **Display picture** needs a selected movie
with a picture. See [migration and sample data](getting-started.md#try-the-desktop-changes-after-rc-1).

| Task | Where to go |
| --- | --- |
| Select all filtered movies or change checked flags | [Selection and shortcuts](#selection-and-catalog-shortcuts) |
| Synchronize two copies, such as on a desktop and a laptop | [Synchronize two copies](workflows.md#synchronize-two-copies) |
| Preview changes from another catalog or undo a single field | [Selective Rollback and Sync from Catalog](workflows.md#restore-a-field-without-discarding-later-work) |
| Find duplicates or clean a batch | [Catalog maintenance](#catalog-maintenance) |
| Record a viewing, watchlist entry or loan due date | [Smart Collections](#smart-collections) |
| Track editions, shelves, prices and reviews | [Collection Insights](workflows.md#manage-copies-and-personal-information) |
| Change theme, language, function keys or column order | [Workspace settings](workflows.md#personalize-the-desktop) |
| Choose a media player or export a cover | [Movie commands](workflows.md#manage-copies-and-personal-information) |
| Back up or move to another machine | [Portable collections](#portable-collections-and-script-protection) |

AMC Python includes a prototype desktop interface built with Python's Tk toolkit.
New catalogs default to native AMC 4.2. Running `amc-gui` uses `catalog.amc`
in the current directory. The installed desktop app uses the per-user
configuration directory. If that directory already contains `catalog.json`
and no `catalog.amc`, the app keeps using the JSON catalog. Pass a path to
`amc-gui` to choose another catalog.

## Tk installation

Tk is included by the official Windows and macOS Python installers. Linux vendors
often split it into an operating-system package. On Debian and Ubuntu install it
before AMC Python:

```console
sudo apt install python3-tk
```

`python3-tk` cannot be listed in wheel dependencies: it is an OS package containing
the CPython Tk extension and native Tk libraries, not a package published for pip.
The packaging check verifies that an isolated wheel installation can import both
`tkinter` and `amc.gui`, and that it registers the `amc-gui` entry point.

If the desktop crashes at startup, run this check in the same Python environment
from a graphical session. It opens a window with a text field. Close it to finish.

```console
python -c "import tkinter as tk; root = tk.Tk(); tk.Entry(root).pack(); root.mainloop()"
```

If the check crashes, try a different Python build with working Tk support
and create a fresh virtual environment. The check runs without loading AMC
or opening a catalog. If only Pillow's Tk bridge fails to load, AMC can still
display icons and pictures using Tk's built-in PNG decoder.

## Selection and catalog shortcuts

Focus the movie table or a thumbnail. Ctrl+A selects every filtered match,
including other thumbnail pages. Use Command on macOS. **Edit** and the
right-click menu also offer Select None, Invert Selection, Select Checked
and Select Unchecked. Selection is temporary. Space changes the checked
flags in the catalog. Click a single checkbox to change just that movie.
The status bar counts selected matches and checked movies in the entire
catalog. Search and text controls keep their own editing keys.

In **Preferences → Movie list**, enable **Hot track** to underline the
row under the pointer in the movie list and Loans. This leaves the current
selection and keyboard focus alone. The setting is off by default.

Enable **Preferences → Drag and drop → Color checkboxes by movie tag**
to right-click a checkbox in the table or thumbnail view and cycle that
movie’s color. After gray, the next right-click clears the tag. This keeps
the check mark and any other selected movies unchanged. Undo reverses each
step. In the table, right-click another column for the movie menu.

- Ctrl+C, X and V copy, cut and paste movies using a private clipboard in
  the current window. Cut asks before removing rows. Paste and Ctrl+D create
  new movie numbers. Undo reverses each change separately. Paste before
  closing the window. Copying movies does not transfer catalog-level field
  definitions, file contents of linked posters or loan history.
  See [reviewed field paste and Windows exchange](desktop-workspace.md#save-paste-and-renumber)
  for matching custom fields, appending Extras and sharing one record with AMC.
- With **Group by** active, choose a movie and **Edit → Select Whole Group** to
  select all movies of its group.
- **Edit Selected Movies** replaces one shared field on the selected rows.
  Check the selected and affected
  counts, then enter a value and press Enter or choose **Apply**. To remove
  values, select **Clear this field** and choose **Clear**. Escape cancels.
  Use **Undo** to reverse the entire batch. The desktop
  reports the number changed in the status bar after a field edit or
  multi-movie script. If a field edit fails, the dialog keeps your draft
  for retry or cancellation. Group checkout shows how many movies the
  loan will include before you confirm.
- Type a title prefix in the table or use Home, End, F3 and Shift+F3.
  **Edit → Saved Filters and History** stores up to 20 searches and 20
  named filters in local preferences. Advanced filters require compatible
  field definitions in the target catalog.
- **File → New Catalog** creates a fresh AMC or JSON file. Under Recent
  Catalogs, **Remove from Recent** forgets a path without deleting its file.
  **Preferences** chooses what opens when launching without a path.
  Closing the window records its position, last selection and scroll offset.
- **Preferences** can keep up to 100 timestamped copies of each catalog
  before edits under `.amc-backups/<catalog filename>/` beside the file.
  Zero disables the dated copies. The previous version of the file is always kept
  beside it, as `<name>.json.bak` or `<name>.bak`. These copies exclude external media.
  If another program replaces or modifies a catalog, reload before editing
  or use Save As to preserve a separate copy. AMC Python coordinates writes using a sibling lock file. Other programs
  may ignore it. See [recovery instructions](cli.md#recovering-an-automatic-snapshot).
- Drag a column heading to reorder it. **View → Fit Columns to Contents**
  sizes columns up to 600 pixels. **Show Custom Fields** appends field
  values. **Grid Settings** controls font family, size and alternating rows.
  The missing poster filter finds absent picture references. Broken links
  need a separate file check.

## Implemented workflows

- **File → Recent Catalogs** reopens files you opened or saved with **Save As**.
  Clearing the recent list leaves the catalog files in place.
- **Movie → Go to Movie Number…** and **Random Movie** navigate the current
  results. **Edit → Select All** selects the displayed movies,
  including the active group, for actions such as **Check Selection** and
  **Uncheck Selection**.
- **View → Sort Movies…** sorts by as many fields as you like, each with its
  own direction. **Add a field** adds a row, **Add all fields** adds the rest, and
  **Move up** changes the order. This dialog sorts the view. Clicking a column heading
  returns to single-column sorting. The desktop remembers the sort order.

- **Advanced Search** combines built-in fields and custom-field tags with
  comparisons, contains (`<--`), regular expressions, calculations and dates.
  For example, `[Year] >= 2000 and [Director] <-- "Scott"` narrows the current
  search results. **Insert field** and **Insert operator** put the exact text at
  the cursor. The window checks the text while you type and shows examples. The
  fields include your custom fields and Extras. The [search guide](search.md)
  explains every part. Use **Clear filters** to reset both search modes.
- In **Edit movie**, use **Go to section** to reach pictures and custom fields
  while keeping unsaved changes. If a movie has extras or is on loan, the
  **Extras and Loan** section shows the extra titles and current borrower.
- Use **View** to show or hide the **File Toolbar**, **Movie Toolbar**,
  **Picture Toolbar**, **Extras Toolbar**, or **Status Bar** individually.
  The desktop remembers your choices. The toolbars pair custom icons with
  text labels, and file and movie actions stay available from the menus.
- **View → Customize Toolbars** changes which commands appear and in what
  order on the File, Movie, and Picture toolbars. Choose **Toolbar Icon
  Theme** for Outline, Color, or Text only. Both settings persist between
  sessions.
- Choose **Thumbnails** in the layout picker to browse the current
  filtered results as poster tiles. Page through the results or use the
  existing movie navigation commands. Ctrl-click a tile to toggle it in
  the selection. **View → Grid Settings** sets the table row spacing and
  color-tag highlighting. Below the thumbnails, change their size, hide the titles
  and show check boxes. Arrow keys move between tiles and Shift extends the
  selection. Pictures load when they come into view.
- **Movie → Color Tag** applies one of original AMC's numbered colors to
  the selection. **No tag** clears it. One Undo reverses the batch. **Edit movie**
  shows the name and color of the tag.
- **Movie → Extra Values…** lists values that an import kept because no field
  matched them. Read or copy a value, or use **Make a Custom Field…** to move it to a
  new field in every movie that has it. The movie editor lists the values too.

- Use **Group by** to browse the current search and filter results by any movie
  field, custom field or Extra field. The table shows a heading for each group.
  Click a heading to open or close it. **View → Groups** opens or closes all of
  them. Pick a group in the list beside **Group by** to see only its movies.
  Thumbnails have the same headings. On a heading, press Return to open or close the
  group, or use the Left and Right arrow keys. A
  category such as Action, Thriller appears in both groups, while **All groups**
  counts each movie once.
- **Group options…** sets how to make and show the groups:
  - **Group values by** uses the whole value, the first 1 to 5 letters, the year
    or month of a date, or number steps from 0.001 to 1000. Numbers round down,
    to the nearest step, or up. For decades, group by Year in steps of 10 and
    round down. A value that does not fit, such as text for a number step, stays
    whole.
  - **Split lists at** chooses the character between values in lists such as
    Category and Actors. **Automatic** suits most catalogs. For people, it uses
    semicolons if there are any, and commas if not. Custom fields use the
    separator from their own definition.
  - You can also hide the counts, close all groups at first, put the largest
    groups first, put all groups of one movie together, and remove text in
    parentheses. Actors never include it. Movies without a value go above or
    below the other groups.

  The desktop remembers these options. Saved filters keep them too.
- **Movie → Search on the Web** looks up the selected movie on a website. It is
  also in the menu you get with the right mouse button. Choose **Edit Search
  Addresses...** there to add, remove, change and order the websites. In an
  address, `%s` stands for the original title, or the title if there is none.
  **Insert field** adds other fields, such as `[Year]`. Addresses must start with
  `http://` or `https://`. A name that starts with `-` is a line in the menu.
  Opening a search sends the fields in its address to that website.

- **Import Catalog** shows every movie of the other catalog before anything is
  saved. See [Import choices](#import-choices).
- Open an existing JSON, XML, CSV, or native AMC catalog.
- **Save As** writes the active catalog to a new AMC or JSON file and opens it.
- **Import Media** adds a movie for each media file. One window has every choice. See
  [Import media files](#import-media-files).
- Export JSON, XML, CSV, HTML, SQL or native AMC 4.2. **Movies to include** takes
  all, selected, checked or visible movies and shows the count of each. Choose up
  to three sort fields, each with its own direction. The order in the catalog
  does not change.
- For original AMC templates, choose **File → Export HTML Template...**. Choose
  the file for the full catalog page first. Then use **Browse...** beside **Full
  catalog page** to load its template. Turn on **Individual movie pages** to load
  a second template and choose the page folder and file names. The export can
  copy linked and stored pictures into a folder, and can keep files that are
  already there. The `amc.html_template` module lists the supported tags. The
  command line has the same export as `export-html-template`.
- Create, check, compare and restore backups in [one window](#backups).
- Add and edit all modeled scalar movie fields in a scrollable validated form;
  remove one movie or an extended table selection in a single atomic operation,
  sort, and renumber movies. The Picture row includes Browse, Crop, and Clear
  controls. Browse validates the selected image, stores a catalog-relative link
  when possible, and can retain the image bytes in the catalog when **Store in the catalog** is
  selected. **Crop** opens a modal preview of the chosen picture; dragging a
  rectangle over it and choosing **Apply Crop** replaces the in-memory picture
  bytes with the cropped, re-encoded image (same source format) before the
  movie is saved — no numeric coordinates required, unlike the CLI's `--crop
  X,Y,WIDTH,HEIGHT`. Clearing a picture removes both its link and embedded
  bytes when the movie is saved. The menu commands **Set Pictures**, **Assign
  Pictures**, and **Clear
  Pictures** apply to one movie or an extended table selection in a
  single atomic write, mirroring the batch Remove, Loan, and Toggle Checked
  actions: **Set Pictures** prompts for one image file and how to keep it,
  then applies that same picture to every selected movie (for a shared cover
  across a boxed set or series); **Assign Pictures** opens a scrollable per-movie
  list with its own Browse and Crop buttons for each selected movie, so every
  movie can receive its own picture file — and, unless it is only linked, its own
  interactively selected crop rectangle — in one atomic write, applying one shared
  storage choice to whichever movies were assigned a file (movies left
  unassigned keep their current picture); **Clear Pictures** removes linked and
  embedded picture
  state from the selection. Description and comments use multiline editors so
  paragraphs are not forced
  through single-line fields; borrower changes remain in the dedicated loan
  controls.
- Search the visible list; filter all, loaned, available, checked, or unchecked
  movies and review displayed and total counts. Open **More filters** for
  **Search in field** (a specific field, or All fields), **Whole field only**
  (exact match instead of substring), and **Reverse results** (movies that do
  *not* match). These match upstream's field-scoped search controls
  (`main.pas`'s `ActionFindFindnextExecute`); this port always live-filters the
  list as those change, rather than upstream's separate jump-to-next-match mode,
  and has its expression search in **Advanced Search**. The table
  includes borrower and checked status and retains a visible selection across
  refreshes. Clicking a column heading sorts ascending; clicking it again sorts
  descending. An arrow shows the active direction, and missing numeric values
  remain at the end in either direction. The view filter, sort order, layout, and
  window size are remembered across restarts. The search text and its options
  start empty each time.
- Use Ctrl+F to move directly to search and Escape to clear the current query and
  return to the movie table. Selection-dependent actions are disabled until they
  can succeed, and mutation controls remain disabled while an interchange catalog
  is open read-only. Undo and redo also reflect whether history is available.
- Select a movie to review titles, director, category, actors, borrower, URL,
  description, and comments in a read-only details pane.
- Switch between table-only, combined poster/details, poster-focused, and
  **HTML** layouts. Posters appear by default in the combined Details layout;
  choosing Poster gives
  the image the full lower pane. Linked
  poster paths are resolved relative to the catalog, and embedded native pictures
  are decoded with Pillow. JPEG, PNG, GIF, BMP, TIFF, and other Pillow-supported
  formats are scaled down to fit without distorting or enlarging them. When a
  catalog moved from Windows retains an unavailable drive path, the GUI also looks
  for the poster filename beside the catalog. Invalid embedded data falls back to a
  valid linked poster.
- The **HTML** layout renders the selected movie live through a
  user-chosen Ant Movie Catalog Individual template — matching upstream's own
  main window, which shows the current movie's page in a pane next to the
  list — using `amc.html_template.render_individual_template` with the
  template's own directory as its `base_url` so relative CSS/image
  references resolve the same way they would in a real export. **Tools →
  Choose HTML Preview Template...** picks the template file, persisted
  across restarts in the same preferences file described below. This is
  this port's second dependency beyond Pillow: `tkinterweb` (see ADR-0009 in
  `docs/decisions.md`), chosen after confirming it ships prebuilt wheels for
  Linux, Windows, and macOS.
- Check one movie or an extended selection out to one borrower, or check the
  selection back in. The whole loan batch is validated and persisted atomically;
  one conflicting or unavailable movie leaves every selected loan unchanged. The
  borrower field offers managed and currently active borrower names while remaining
  editable for a new name. Check-in is enabled only when every selected movie is
  currently loaned.
- Manage loans in one window. See [Loans](#loans).
- Review retained check-out and check-in events in a dedicated loan-history table.
  Newest events appear first, Escape closes the history window, and **Export
  History** writes the source-shaped tab-separated history accepted by spreadsheet
  applications.
- Toggle checked/reviewed state for one movie or the extended selection with the
  toolbar or Space. A mixed selection becomes checked; an entirely checked
  selection becomes unchecked. The complete selection is persisted atomically.
- Review statistics and normalized title/year duplicate groups.
  **Statistics** opens with the totals, or with the last chart you used. Choose a
  field under **Count by** to see a chart and its numbers. Custom fields and Extra fields are at the end of the list.
  Choose **Star Vintage (IMDb rating by year)** and **Automatic** for a
  heat map of release years and scores. Clear **Group values** for exact
  decimals. This uses the catalog Rating, separate from User Rating.
  Choose all, selected, checked or visible movies. **Group values** counts numbers in
  ranges and merges rare values into **Others**. Dates count by month, or by year when
  they cover more than ten years. **Save As** writes PNG, SVG or CSV. **Copy** copies
  the numbers as text for a spreadsheet. On Linux, **Copy Chart** copies the
  picture for other programs. On Windows and macOS, use **Save As**.
- Open the selected movie's absolute HTTP or HTTPS URL in the system browser with
  **Open URL** or Ctrl+U. Empty, relative, `file:`, and other non-web URLs are
  rejected rather than passed to the operating system, and the action remains
  disabled when the selected movie has no safe web URL.
- Reload the active catalog from disk with F5.
- Undo and redo persisted mutations with the toolbar, Ctrl+Z, and Ctrl+Y. Undo and
  redo are themselves failure-atomic: a write error leaves both the visible catalog
  and history position unchanged. The most recent states are retained up to the
  configurable history limit (100 by default; see **Preferences** below); opening
  or reloading a catalog starts new history.

The menu bar holds every action. The File, search and catalog toolbars hold the
ones used most, so controls stay within reach at the smallest window size of
760×480. The desktop opens at 1100×720.

- **File**: open, save, import, export, print, back up and restore catalogs. It
  also has Catalog Properties, Default Values, custom fields and Preferences.
- **Edit**: add, edit, remove, copy and select movies, undo, find, and saved filters.
- **Movie**: move between movies, color tags, loans, pictures, web links, media
  files, NFO export, IMDb, scripts and movie numbers.
- **Tools**: statistics, duplicates, catalog health, cleanup, sync, media rescan,
  Smart Collections and the HTML preview template.
- **View**: columns, sorting, groups, toolbars, workspaces and quick commands.
- **Help**: find a command, this guide, update check and version.

**Previous Movie**/**Next Movie** (`Ctrl+PageUp`/`Ctrl+PageDown`) step the
table's current selection by one row, matching upstream's own
`ActionMoviePrevious`/`ActionMovieNext`: with nothing selected, Next starts at
the first row and Previous at the last; there is no wraparound past either
end — stepping out of range clears the selection instead.

Only the tightest add/edit/remove/toggle/undo/redo loop — the actions clicked
over and over while browsing a catalog — stays on the toolbar as a one-click
button; other actions are in the menu bar, and you can add many of them with **View →
Customize Toolbars**. A menu entry calls exactly the same method a
toolbar button or keyboard shortcut would, and every entry tied to selection
or catalog-writability is grayed out in step with its toolbar button —
disabling **Remove Movie** because nothing is selected disables it in the
**Edit** menu too, not just the toolbar.

Right-clicking a table row opens a menu to add, edit, remove, check, lend, select
and copy movies, and to open or copy their links. It opens at the pointer, matching common
file-manager UX: right-clicking a row outside the current selection selects
just that row first; right-clicking within an existing multi-row selection, or
on empty space below the last row, leaves the selection unchanged. Its entries
share the same grayed-out-together tracking as the menu bar and toolbar —
selecting a movie enables **Remove Movie** in the context menu, the **Edit**
menu, and the toolbar button all at once.

The standard workspace shortcuts include Ctrl+O for Open, Ctrl+S for Save, Ctrl+Shift+S for Save As, Ctrl+F for
search, Escape to clear search, Ctrl+N for a new movie, Ctrl+M for Import Media,
Ctrl+Z/Ctrl+Y for undo/redo, Ctrl+U for the movie URL, Space for checked state,
Delete for removal, F5 for reload, and Ctrl+PageUp/Ctrl+PageDown for
Previous/Next Movie; the menu bar shows each as an accelerator
label next to its command. Action shortcuts follow the same enabled/disabled
state as their toolbar buttons and menu entries, so they cannot bypass
read-only, selection, URL-safety, or history checks. You can
[change the shortcuts](#change-shortcuts).
Destructive removal, restore, and renumber workflows require confirmation.
Native `.amc` export asks for confirmation and, when replacing an existing
destination, names the `.bak` file that will retain its previous bytes.
Successful replacement repeats that backup path.
AMC 4.2 and JSON catalogs are editable. Older native versions, XML, and CSV
open read-only. Use **File → Save As** to make an editable copy. Native saves
keep the previous file as `.bak` and reject changes the writer cannot store
without losing data. Use JSON for those changes.
AMC Python stores catalog-level data such as loan history in an extension to
the native settings. Keep a backup before saving the same file in original AMC,
which may rewrite those settings.

Editor and loan dialogs wait until the window manager has made them viewable before
taking a modal input grab. This avoids the `grab failed: window not viewable` error
seen with some Linux window managers. Every modal dialog also moves initial keyboard
focus to a specific control when it opens — the title field in Add/Edit, the
borrower field in Loan Out, the first Browse button in Assign Pictures, the page list
in Preferences, and the Cancel button in the crop and Import Media dialogs — so a
keyboard-only user is never left with focus on the dialog's background. This is a
targeted, tested improvement to keyboard reachability, not a verified accessibility
pass: Tk's cross-platform screen-reader support cannot be exercised or verified in
this project's environment, so no assistive-technology compatibility claim is made.

Mutations go through `CatalogService`. A failed persistent mutation is reported in
a dialog and the table is not refreshed with unpublished state. Restore and
renumber require confirmation. The native export confirmation identifies the
verified AMC build, Windows-1252 code page, and backup path when replacing a file.

Native reads currently default to Windows-1252. Delphi ANSI strings may contain
byte values that Python's strict CP-1252 codec leaves undefined (including `0x90`);
the reader preserves those values as matching control codes instead of refusing to
open the catalog. Locale-specific code-page verification still requires genuine
upstream fixtures.

## Preferences

For numbered titles, enable **Displayed title → Natural sorting (Episode 2
before Episode 10)**. Save and click the title heading. This also applies
to text in other sort fields. The [sorting guide](web-natural-order.md)
explains ties, leading articles and missing values. Desktop and browser
preferences are independent. To configure a second device, see
[web preferences](web-preferences.md) and the [settings comparison](web-preferences-audit.md).

Drag the divider between the movie list and preview or resize it with
**View → Give Movie List More Space** and **View → Give Preview More Space**.
Use the scrollbars to reach more rows or columns, or switch to **Table** to
use the whole workspace for browsing.

Use **View → Movie Columns** to show or hide a column. The title stays visible, and the app remembers
your choices between sessions. Drag table header boundaries to resize
columns, use **View → Arrange Movie Columns…** to change their order, and
click a heading to sort. The app remembers all three settings.

The desktop remembers your settings, such as the view filter, layout and window
size, across restarts. This is an AMC Python convenience with
no upstream counterpart, so it is deliberately stored outside any catalog file —
never in the JSON catalog, and never confused with a retained Ant Movie Catalog
property — in a small per-user JSON file (`amc.preferences`):
`%APPDATA%\amc-python\gui-preferences.json` on Windows,
`~/Library/Application Support/amc-python/gui-preferences.json` on macOS, and
`$XDG_CONFIG_HOME/amc-python/gui-preferences.json` (or `~/.config/amc-python/...`)
elsewhere. Set `AMC_PYTHON_CONFIG_DIR` to use a different location, such as in
tests or portable installs. Changes are saved as you make them, and once more
when the window closes to keep its final size.
A missing, corrupt, or invalid preferences file — or a failed write — is never
treated as an error: the desktop falls back to built-in defaults (view All,
layout Details, 1100×720, 100-entry history) rather than failing to start or
blocking a close. A file that cannot be read is first copied to
`gui-preferences.damaged.json` in the same folder. An older copy there is kept.

The **Preferences** button opens a window with a list of pages. Use the arrow keys in
the list, or Ctrl+PageDown and Ctrl+PageUp anywhere. Escape cancels. **Save** keeps
all pages at once. If a value is wrong, its page opens and nothing is saved.

- **General**: the language, how many changes Undo keeps (1–1000), questions before
  removing or undoing, and what a double-click does. **Show ratings without decimals**
  changes only the movie details, not the catalog.
- **Movie list** controls the Checked column, display text limit and spacing.
  See [movie list and group settings](desktop-editor.md#set-up-the-movie-list).
- **Catalogs**: what opens at startup, how many recent catalogs to list (0–20),
  automatic backups, and a catalog whose custom fields new catalogs copy. Clearing or
  shortening the list never deletes a catalog. A new, empty catalog gets the name
  `New catalog 1` and is written with your first change.
- **Movies and pictures**: the number of a new movie, opening the Script Manager
  after adding one, [movie and Extra defaults, viewer zoom](desktop-media.md),
  how to keep pictures, and the largest picture size. The size and JPEG
  choices apply to pictures you store or copy by hand. They do not change linked files,
  pictures you already have, or pictures from scripts and media imports.
- **Drag and drop** covers [media drop review, Extra picture storage and checkbox colors](desktop-pictures.md).
- **Displayed title**: which title lists, pages and reports show. See below.
- **Suggestion lists**: the values that text fields offer. See below.
- **Media files**: choose a media file after adding a movie, and edit the replacements that
  turn file names into titles. The file fills empty fields only, including custom
  fields that have **Fill from media file**.
- **Folders**: where file windows start. Choose the system's folder, the last one you
  used, or a fixed folder, for each kind of window or for all. If a folder is gone, the
  system chooses one.
- **Shortcuts**: see below.
- **Network and scripts**: the proxy and whether **Get Information from Script**
  previews the last lookup automatically. Opening Script Manager waits for your choice. Requests to websites still ask first, and nothing is applied
  until you choose it.

### Choose the displayed title

**Preferences → Displayed title** chooses the title in lists, searches, pages, templates and
printed reports. Show the original title, the translated title, the title, the media label,
or two titles together. If the chosen title is empty, another one is shown. **Custom title** takes
fields in brackets, such as `[OriginalTitle] - [Year]`. **Insert field** lists the names.

**Articles at the start** treats words such as The, Le and L'. Keep them, ignore them when
sorting, or show them at the end, as in `Matrix, The`. You can change the list of
articles. These choices never change your movies, and files you export keep the real titles.

### Edit suggestion lists

**Preferences → Suggestion lists** has a list for each field that offers values, such as
country, category and media type. At first a list shows the values in your catalog. Turn off
**Use the values from the catalog** to make your own list. Then add, rename, remove, sort or
move values, or add those from the catalog. Changing a list never changes a movie.

A list can also grow when you save a movie, and can finish a value while you type.
**Use These Options for All Lists** copies the options, not the values.

### Classic AMC menus and keys

Choose **View → Classic AMC** and restart to switch to **File**, **Movie**,
**Display**, **Tools** and **Help**. To switch back, open **Display → Classic AMC**.
Custom shortcuts and assigned quick commands take precedence over the preset.

| Classic defaults on Windows and Linux | Action |
| --- | --- |
| Ctrl+N, Ctrl+I, Ctrl+E, Alt+Enter | New catalog, Import wizard, Export, Catalog Properties |
| Alt+Insert, Alt+Delete, F2, F8 | Add, Delete, Change number, Random |
| F6, F7, Shift+F6 | Look up a movie using a script, fill empty fields from a media file, open the Script Manager |
| Ctrl+U, Ctrl+M | Open the movie URL or play its file. Add Shift to open the corresponding folder for a local path. |
| Shift+F7, Ctrl+Shift+F12 | Select a picture, toggle Extras |
| Shift+F4, F4, F12 | Grid, thumbnails, HTML |
| F11, Ctrl+F11 | Stretch the list, toggle full screen |
| F9, F10 | Loans, Preferences |
| F1, Shift+F1, Alt+F6 | Help index, describe the focused control, move between search and results |

Use the movie list for editing keys. Right-click a movie or press **Shift+F10**
for the popup. **Selected movies** changes check marks and **Select** changes
the selection. Both the popup and **Display** offer **Sort by**, **Group by**
and **Groups formatting → Kind of rounding**. These share the settings in
Group Options. **Display → Select HTML** lists HTML files in the catalog's
`Template` folder. **Movie → Display extras** remembers visibility even when
the window is too narrow to dock Extras.

Python-specific commands remain under **File → More**, **Movie → Edit**,
**Movie → More**, **Display → Workspace** and **Tools → More**. Use
**Help → Find a Command** to search the current paths.

### Change shortcuts

**Preferences → Shortcuts** lists every command with its keys. Type part of a name to
find one. **Change...** or Enter asks for a new key. If another command has that key, the
window names it, and the key moves when you accept. **Clear** removes the keys of a
command. **Standard Key** and **Reset All** bring the first keys back. A command can have
three keys. The menus show the new keys after you save.

Letters and digits alone cannot be used, because you type with them. Keys that text
fields need, such as Ctrl+C or Delete, work in the movie list only. On a Mac, Command
takes the place of Ctrl, and Ctrl works too when it has no other command. **Find a
Command** always keeps a key, so you can always get back to Preferences. If a key in the
preferences file is not valid, the command uses its standard key.

Quick commands keep their function keys. **View → Customize Workspace** refuses a
function key that already belongs to another command.

### Use a proxy

The proxy is used for scripts, OMDb, picture downloads and update checks. **Standard**
works as before: the system proxy, but scripts connect directly. You can also use the
system proxy for everything, no proxy, or your own server and port. Only HTTP proxies
are supported. Connections to a Jellyfin server never use a proxy.

The password is never written to the preferences. AMC Python takes it from this session,
the `AMC_PYTHON_PROXY_PASSWORD` environment variable, or the system keyring
(`keyring set amc-python proxy`). Otherwise it asks once per session.

The security checks stay the same with a proxy. Scripts reach only the HTTPS websites you
approve and do not follow redirects, and website certificates are always checked. A proxy
that needs its own certificate works only if your system trusts that certificate.

## HTML movie preview

The **HTML** layout starts with the built-in movie card. To use an AMC
Individual template, choose **Tools → Choose HTML Preview Template…**.
Choose **Tools → Use Built-in Movie Card** to restore the preset. The desktop
remembers the template choice.

## AMC Script Manager

Choose **Movie → AMC Script Manager…**. You do not need to select movies first.
**Movies to include** chooses the selected, shown, checked or all movies, with their count. The manager
lists bundled scripts and scripts in the `Scripts` folder next to your
desktop preferences. Use **Open Script…** or **Open Folder…** to add files
from elsewhere for the current session. In Script Manager and Get Information
from Script, Ctrl+O opens a script and Ctrl+N starts a new one. On macOS,
Command+O and Command+N also work. Both actions are disabled while a preview runs. **Language** limits the list to scripts
for one site language. The program remembers it. **Recent Scripts** lists the last
eight scripts that you used.

Choose **List…** to search the available scripts and switch between names
and a detailed view. The [desktop debugger](desktop-debugger.md) explains
whole-script clipboard transfer, clearing protection, statement stepping,
breakpoints, run to cursor and variable watches.

**New Script…** asks for a file name and opens a small script to start from.
**Save As…** in the editor saves the text under another name.

Select a script to check its syntax and shared units. **Preview** collects
options, parameters, picker choices, and confirmations, then displays the
proposed old and new values for each movie. **Apply** saves the successful
changes in one undoable operation. Movies that failed or had no changes
stay as they were. Cancelling a script prompt discards the preview.
Each run reads the script and shared files again. Script variables, lists and
options carry over from one movie to the next within that run.

The preview lists each movie and its changes with check boxes. Click a box, or
select rows and press Space, to leave out a movie or a single change. **Check all**
and **Check none** set every box. Select a row to see its full values below the
list. What you leave out stays as it was. Each change of an Extra has its own box.
A picture and its file name also count as one change.

**Default Values** sets the options and parameters back to the defaults in the
script. It also replaces the values saved by **Remember options**.

A script can propose a new movie number. The preview shows it, and **Apply**
renumbers all affected movies together. A number must be unused, unless its
movie moves in the same run. Lock the `number` field to prevent this.

**New pictures** chooses how to keep the pictures that a script adds: in the catalog, in
the catalog's picture folder, in your pictures folder, or there with a link. The program
remembers it. Pictures that were in the catalog before stay as they are.
**Close after Apply** closes the window when the changes are saved. It is on at first.

### Questions from a script

A script can show a list, ask for text or show a message.

- Move in a list with the arrow keys, or type the first letters of an entry. Press
  Enter or double-click to choose it.
- Lists keep the order and the headings of the script. The full text of the entry, its
  group and its address are below the list.
- **View Page** opens the address of an entry in your browser before you choose it.
  This works when the address is a web page. Your browser contacts that website.
- **Find More** asks the script for more results, if it offers them.
- **Skip This Movie** leaves out one movie and continues with the next. Escape does the
  same when there are several movies.
- **Stop the Run** ends the whole preview. Nothing is saved.

Choose **Script Files…** if a script reads or creates files. Add each file it may
read with the path the script uses for it, and list the files it may create.
The script sees only those files. After the preview, **Save Files…** writes the
created files to a new ZIP. The script cannot write to your folders, move your
original files or launch programs.

Use **Cancel Preview** or Escape to stop a running preview. Cancellation is
checked between movies and during Pascal execution, and discards all pending
changes.

**Edit Script…** opens the selected source. Press Ctrl+F (or Command+F on macOS)
to search it. F3 finds the next match and Shift+F3 the previous one. The search
continues at the other end of the text. Tick **Match case** to tell capital and small letters apart.

**Properties…** opens a form for the script header: authors, title, description,
site, language, version, required AMC version, comments, license, options and
parameters. Give an option its values as one `number=description` per line. Saving
changes only the edited header lines. The program below the header, the text
encoding and header lines that AMC Python does not know stay the same. A script in
the Windows-1252 encoding cannot hold other letters, such as `Ł`.

Save a bundled script as a user
copy, or save an editable script in place.

### Update a script

**Check for Update…** checks the
[AMC publisher's feed](https://update.antp.be/amc/scripts/) for the selected
filename. It also checks the shared units that the script uses. One window shows the
differences, the checksum, where each installed file came from, and which other scripts
use a shared unit. For each new shared unit, choose one:

- **Use the new copy only for this script.** Other scripts keep the old copy. The new
  copy is in `.amc-script-units`.
- **Use the new copy for all scripts.** This is refused if another script could no longer
  be read.
- **Keep the copy that is installed.**

The script and its units are installed as one step. If the update fails, the old files
stay. If the program stops in the middle, the old files come back the next time you open
the Script Manager. The program asks before it replaces a file that you added or changed.

**Previous Versions…** lists the versions from before each update or edit. Select one to
see what going back changes, then choose **Go Back to This Version**. You can undo this
the same way. The program keeps the last ten versions of a script in
`.amc-script-versions`.

Saving an edit also checks the script and its shared units, and keeps a `.ifs.bak` copy.
Place any additional `.pas` files beside the script. Bundled units are also available.
Keep `.amc-script-units` and `.amc-script-versions` beside your scripts when you move the
folder.

Use **Open Recording…** to preview a website script offline. The
[CLI guide](cli.md#safety-sensitive-commands) covers live HTTPS requests and
the original AMC workflow for scripts with unsupported operations.

## Imported custom fields

Select **Details** in the layout menu to browse **Overview**, **Custom Fields**,
and **Extras** tabs for the selected movie. Extras lists each record's title,
description, linked picture, category, URL, comments, tag and creator when present.
In a writable catalog, use **Add extra…** to create a record or **Edit extra…**
to change these values and its checked state. Enter a picture path, choose a file with
**Browse…**, or use **Clear** to remove the picture from the record. Beside the URL,
**Choose File…** links to a file and **Open Folder** opens the folder of a linked
file. A file inside the catalog's folder gets a relative link. **Previous**
and **Next** open the neighboring Extra. Use **Move up**, **Move down**, and
**Remove…** on the selected records.

Select several Extras with Shift or Ctrl. **Edit extra…** then shows a box beside
each field, and only ticked fields change. Press Space to check or uncheck the
selection, or click one box. **More**, or a right-click on an Extra, also offers:

- **List View** and **Thumbnail View**.
- **Group Extras** by category, tag, checked state or another field. A group shows
  its number of Extras. **Select Whole Group** selects all of them. Choose
  **None** to end grouping.
- **Extras Display…** for the check boxes, thumbnails and groups.
- **Select All**, **Select Checked** and **Select Unchecked**.
- **Copy Extras** and **Paste Extras** to move records between movies.
- **Import Files…** to add an Extra for each file. Images become pictures and
  other files become links.
- **Sort Extras** by one field. This saves the new order.
- **Show Extras Sorted By** changes only the order on the screen, for every movie.
  The catalog keeps its order. Moving Extras up and down is off in the meantime.
- **Sort by Several Fields…** uses any number of fields, each with its own direction.
  Tick **Only change the order on the screen** to leave the catalog alone.
  Sort this movie, or all, selected, checked or visible movies. One Undo reverses it.
- **Open Link** and **Copy Link**. A web address opens in the browser. A file
  opens after you confirm.
- **Open Folder** and **Choose Linked File…** for links to files.
- **View Picture**, **Copy Picture**, **Paste Picture** and **Save Picture As**.
  In an XML catalog, link to a picture file in place of pasting.

Below the thumbnails, change their size and show or hide the title and
information. Arrow keys move between thumbnails. Pictures load as you scroll. Drag
the bar above **Movie details** to give them more room. The view, groups and sort
fields stay the same the next time you open AMC.

An Extra with several categories, such as "Clip, Trailer", is in each of those
groups. **Extras Display…** can turn this off or use another separator.

Each change saves at once and can be undone. **Clear filters** restores
the All view and clears search options. In the movie form, **Cancel** or Escape
discards unsaved edits.

**File → Catalog Properties** shows the owner, email, website, and
description stored in a catalog, and the name, folder, size and format of its
file. Edit the first four in a writable AMC or JSON catalog.
Changes can be undone and carry through native AMC and XML export.

**Movie → Change Number** gives the selected movie another number. If a movie
already has it, swap the two numbers, give the other movie a free number
of your choice or shift the occupied sequence to the next gap. Check the
preview before choosing **OK**. Long shifts show the first few moves and the
last one. New movies need a free number. Undo restores the original numbers
in one step. See
[numbering options](desktop-workspace.md#save-paste-and-renumber).

**File → Default Values** sets what new movies and Extras start with, including a
picture and, for movies, a color tag. **More movie fields** has titles, people, numbers
and other fields. A default picture that is missing is left out. The values
are saved in the catalog. Imports, scripts and copies do not use them.

Fields such as **Category**, **Country** and **Media Type** list the values other
movies already use. You can still type anything else.

**Choose File…** beside **File Path** in the movie form chooses the media file.

The movie form scrolls to the focused control during keyboard navigation.
If a title, number, watched date, or custom field fails validation, the
message appears beside that field and the editor returns focus to it.
Other edits remain in the form while you correct the value.

**Date Watched** in the movie form accepts dates in `YYYY-MM-DD` format.
Clear the field to remove the date. The Details overview shows it when set.

When a catalog has imported AMC custom-field definitions, **Add Movie** and
**Edit Movie** show a **Custom Fields** section. Boolean and defined List
choices appear in drop-downs. A List field also takes any other text. Text fields accept multiple lines, and the
editor validates dates, numbers and URLs on save. An empty value clears the
field. Changes keep the native field order or the retained XML sections.
Use **File → Custom Field Definitions** in a writable catalog to change a
field. Saved movie values stay when you change these options:

- **Text after the value** shows a unit, such as `cm`, beside the field.
- **Default for new movies** fills the field in **Add Movie**. A date can be `Today`.
- **Fill from media file** fills the field during a media import, such as with the
  folder name or the frame rate. Volume labels stay blank.
  Text that does not fit the field's type is left out.
- **Several values** splits the field at one separator for groups and statistics.
  Separators inside parentheses do not count. **Remove text in parentheses** drops notes such as
  `(voice)`. **Ignore an unclosed number** treats `(II` as normal text.
  The movie form then has **Values…**, with one value on each line.
- **List choices** are the values that a List field suggests, one per line. You can use
  the values in the catalog instead, sort them, add new values when you save a
  movie, and complete them while you type.
- **Keep scripts from changing this field** protects the field from every script.
- **Template** is for the Virtual type. It fills the field from other fields, such as
  `[OriginalTitle] ([Year])`. **Insert field** lists the names. A virtual field stores no value.

**Export…** writes the definitions to an XML file that the original program reads too.
**Import…** reads definitions from an XML, AMC or JSON file. A field with the same tag is
replaced, new fields are added, and other fields stay. **Delete all…** removes every
field and its values. Both show each field first. If values would be deleted, tick
**Delete these values** to go on. One Undo reverses the change.
**Structure…** renames, moves, converts, fills or deletes one field.
Choose **Review movies** to compare stored values before and after the
proposed change. Select a row to read long values in full. A label, order or
tag change can leave all stored values unchanged. **Preview…** reviews the
definition and counts any lost values before confirmation. Saved filters and
templates still use their original tags. Use Undo to restore the previous
definition and movie values.

A CSV import fills a custom field when a heading has its tag, its name or
`custom:TAG`. Use **Columns…** in the import review to choose another column.

Use **File → Add Custom Field** to append a typed
definition with a unique tag. Its values start blank and become editable
in the movie form. Editing ambiguous duplicate values remains open. Fields in
the movie form cannot be dragged or resized.

## Known limitations

The GUI remains a prototype. Mutations currently save immediately, so there is no
unsaved dirty state to prompt about. Localization is partial. On Windows 10 22H2, Narrator tracked
focus visually. Windows UI Automation exposed named menus and reported an
unnamed pane during search, movie-list and toolbar traversal and in the Add
Movie dialog. A listener heard Narrator say “pane” during the pass. The
announcement could not be tied to a specific control, so per-control spoken
label verification remains open. AMC Python puts the current Search, movie
list, Add Movie, or Edit Movie label in the window title when that control
has focus. The title uses the selected interface language. The
batch **Set Pictures**, **Assign Pictures**, and **Clear Pictures**
actions cover sharing one picture, assigning a distinct picture per movie, and
clearing pictures across an extended selection; the edit dialog's **Crop**
button and each row's **Crop** button in **Assign Pictures** provide
interactive rectangle selection, and CLI `picture-set-many --crop-for` sets a
per-movie crop rectangle from the command line.

Most GUI tests are headless adapter tests that bypass `CatalogWindow.__init__`
and mock every widget. `tests/gui/test_gui_display.py` is different: it builds
real Tk widget trees — the main window, Preferences, Assign Pictures, Import
Media, Loan Out (a real combobox-and-button interaction verified against the
real service afterward), Loan In, Set Pictures, Clear Pictures, the edit
dialog (including its missing-title validation path), and an end-to-end
simulated drag-select-and-apply crop — against a real (possibly virtual) X
display, skipping itself wherever none is available. The Windows run also
verified search focus restoration and catalog import/export with simulated OS
file-picker responses. `tools/check.py` runs the suite
under Xvfb automatically on Linux when `xvfb-run` is installed and no
`DISPLAY` is already set (see `.github/workflows/ci.yml`, which installs
`xvfb` on the Linux job for this). This is real-display coverage, not a
substitute for the still-missing assistive-technology verification above; a
real, unpatched `messagebox`/`simpledialog` prompt still has to be mocked in
every one of these tests regardless of display availability, since an
unpatched one blocks waiting for a click that will never come.

## Copy links, paste artwork and lend a group

Select one movie, then choose **Copy URL** or **Copy File Path** from
Movie or the right-click menu. The command copies the stored text without
opening the link or changing a relative path. Empty fields and multi-row
selections disable the corresponding commands.

**Paste System Image** also accepts one copied image file when the
platform clipboard exposes a file list. Choose how to keep it. In Loan Out,
select **Include movies with the same media label** to check out a group
together. **Include movies with the same original number** adds the movies
that had the same number in an imported catalog. A conflict cancels the group.
Undo reverses the checkout. The desktop remembers both choices. **Loan In**
uses them too, and returns only movies that the same person has.
Custom Field Definitions shows the number of movies with a populated
editable value for the selected field.

## Pictures, media and recovery

Double-click the poster or use **Movie → Picture → View Picture** to zoom,
pan or rotate the view. Rotation leaves the stored image unchanged. Copy
Picture and Paste Picture share an image within AMC. On Linux, other programs
can paste the copied picture too. Paste System Image
uses the operating system clipboard where supported. With TkDND available,
drop an image file on the poster or a movie row and choose how to keep it.

Use **Repair Missing Links** to search a folder for unique filename
matches. Review the count before applying. **Movie → Play Media** asks
before opening the local file. **Movie → Choose Player** sets the player or restores the system default. **Show Media Folder**
opens its directory.

Use **File → Recover from Snapshot** to open a backup and save the recovered
catalog under a new filename. Keep the original until you verify the copy.
The [Backups window](#backups) does the same with a list of all copies.
CSV import first asks how to read the file: the separator, the encoding, the quote
character, the text between Extras, text that stands for a line break, and the order of
dates such as 03/04/2020. The separator and encoding are recognized. The other
last answers are offered next time. **Columns** in the review window sets the movie
field for each CSV column. Use **Save** there to keep the columns under a name.
When a file has the same headings as a saved map or your last import, the review
window offers **Use saved columns**. Nothing changes until you choose it.

The review window lists every incoming movie and the existing movie it matches.
Uncheck rows to leave them out. **Match by** compares the movie number, the title
and year, or any single field, including custom fields. Upper and lower case do not matter. If several
existing movies share the value, none of them matches. Matching movies can be kept, skipped, replaced or updated.
An update changes only the selected fields, and ignores blank values unless you
turn that off. The list includes the custom fields that the file has values for. It
never changes the borrower. Click a heading to sort the incoming movies. This does not
change the order in which they are added.

**Movie → Picture → Manage Pictures** changes how many movies keep their
pictures. It can store linked pictures in the catalog, copy pictures to the
catalog or pictures folder, resize or convert them, change link types, and remove
pictures from movies. Use **Preview** to count the changes first. The work is
one Undo step. Existing picture files stay where they are, so delete old
copies yourself when you no longer need them. Extras from XML catalogs can link to
pictures but cannot store them.

New pictures can be stored in the catalog, copied to the catalog folder or its
`NAME_pics` folder, or linked with a full or relative path. The last choice is
offered first. Dropped pictures can skip the question. Turn it on again with **Ask
how to keep dropped pictures** in Preferences.

**File names** in Manage Pictures builds new names for copied pictures from the
movie number, title, media label or a custom field, plus an Extra number, tag or
title. **Give copied pictures new names** keeps the old files so that Undo works.
**Movie → Picture → Export Pictures** copies pictures to a folder under such names.
A file already in the folder is never replaced: the new one gets a number.

**Pictures** in the export options decides what happens to artwork. Keep the links
as they are, copy the files beside the export or into its `NAME_pics` folder, or
leave pictures out. AMC and JSON exports can also store pictures inside the file.
Limit the choice to movies or Extras, or to stored, copied or linked pictures.
**Preview Export** counts the changes and lists missing files. A picture that cannot
be read keeps its link, and the export reports it. Your catalog does not change, and
existing files are never replaced. In the HTML template export, **Include Extra
pictures** copies those as well. **Maximum width** and **Maximum height** make the
copies smaller. Separate bounds apply to Extras when you enter an Extra width
or height. Blank Extra limits inherit the movie limits. See [export filenames
and artwork](desktop-templates.md#remember-destinations-and-resize-exported-artwork).
Animated or unreadable pictures are copied at their own size, and
the export lists them. Your own picture files never change. If the picture folder
holds them, the export stops and asks for another folder. The template fields
offer recent templates.

SQL export writes commands that create and fill a movies table and an Extras
table. Choose the database type, because MySQL and MariaDB treat backslashes
differently. **Delete existing tables first** removes those tables from the
database when the commands run. **Date format** takes `yyyy`, `yy`, `mm`, `m`, `dd`
and `d`, such as `dd/mm/yyyy`. Other formats than year-month-day make text columns.

CSV export can use original AMC tags. **Columns** chooses and orders the fields,
including custom fields, and sets the separator, title row, quotes and line breaks.
The separator and the quote can be any single character. **Check Extras** adds a
column for each field of the Extras. One cell then holds the values of all Extras of
a movie, with `<+>` between them. AMC Python and the original can both read them back.
Pictures stored in the catalog do not fit in a CSV file, so their cell stays blank.
**Stop spreadsheet formulas** puts an apostrophe before text that starts with `=`, `+`,
`-` or `@`, so that a spreadsheet does not run it. Plain numbers do not change. Leave it
off for files that you want to import again, because the apostrophes stay in the text.
**Columns** does not apply to the AMC layout. JSON export is also available.

You can choose fields for CSV and SQL. The other formats always have every field
they can hold, because leaving data out would lose it.

Each kind of export remembers its last choices. **Saved settings** keeps them
under names of your own: use **Save**, **Rename** and **Delete**, or choose
**Standard settings** to start again. The export file and the folder for individual
movie pages are never remembered. You choose them each time, and the usual question
comes before a file is replaced. If a setting names a custom field or a template
that is missing, the dialog leaves it out and says so.

Tick **Open the exported file** to open it in its usual program afterwards.

## Import media files

**File → Import Media** asks for a folder or for single files. For a folder, choose the
subfolders and file types to include. Then choose:

- **Clean up file names**: turns `The.Matrix.1999.1080p.mkv` into `The Matrix`. **Edit
  Replacements** changes the list, its order, and tests it on a name. **Remove all** empties
  it. You can save the
  list to a text file and open it again.
- **Join the parts of one movie**: makes one movie from files such as `CD1` and `CD2`.
- **Media details**: read them now, later, or not at all. MKV, WebM, MP4, M4V and MOV files give
  their languages, subtitles and audio channels too.
- **Pictures**: use a picture with the name of the movie file, or the name `folder`. Link it,
  store it in the catalog, or copy it. A copy never replaces another file.
- **Numbers**: continue after the highest number, or use free numbers first.
- **Duplicates**: add every file, or skip files or titles that the catalog has.
- **Fields to fill**, and the unit of the file size.

The window starts with the choices of the last import. You can save choices under a name.
If a saved folder is gone, the window says so. All movies are added at once, so
cancelling or a problem adds nothing. One Undo removes them.

## Import choices

**Notes about this file** says which values were kept as extra values, left out or changed. See
[Import from another application](workflows.md#import-from-another-application). **Text encoding**
reads XML and AMC files with another encoding, and **Reload** reads the file again after
you change it. Your other choices stay.

The import review has **Pictures and Extras**. Keep pictures as they are, store them, copy
them, link them with a full or relative path, or leave them out. Extra pictures have their
own choice. A copy gets a free name, so no file is replaced. If the import fails, its new
files are removed. A picture that cannot be read keeps its link, and the result lists it.

Choose whether new movies bring their Extras, and whether existing movies keep, add or
replace theirs.

For a CSV file without a heading row, turn off **The first row holds the headings**. The
columns are then 1, 2, 3, and you choose their fields next.

## Renumber movies

**Renumber** gives every movie a new number from the first number you choose. Sort by up to
three fields first, or keep the catalog order. It starts with your last order. You can undo it.

## Printing and language

In **File → Print Preview**, choose the scope, sort order, report, language
and page orientation. Choose up to three sort fields, each with its own direction.
Under **Report design**, choose a field and click **Add**. Use **Up**, **Down**
and **Remove** to edit the list of up to 16 standard or custom fields.
Leave the list empty for the report defaults. Choose a grouping field, page
breaks, heading, header, footer, typeface, font size, grid and row shading.

Use **Format…** on a selected field to change its heading, width and alignment.
In **Report designer**, add, remove, reorder and format columns while
previewing the sample. Choose a layout and color, then press **Apply**.
[Load and save JSON layouts](desktop-workspace.md#design-and-exchange-reports)
to exchange designs with the web interface.

**Save and Preview** writes HTML. Use the browser print dialog for a printer
or PDF. **Export to RTF** writes a separate document for a word processor.
Both formats contain catalog data. **Load layout** can
[recover fields and selected FreeReport 2.3 settings](desktop-reports.md).
Use the original application for native FreeReport rendering.

Use **Save Print Preset** to name the current design, paper size, orientation and
margin. Scope, sorting, language, artwork and report type are separate.
Custom columns unavailable in the current catalog are skipped when loading. Select its name to reuse those settings or use **Remove Print
Preset** to delete it. Presets are stored in desktop preferences and apply
across catalogs.
For a **Details** report, select **Include artwork in Details reports** to
embed thumbnails of linked and embedded posters and Extra pictures. Missing
or unreadable images are omitted. The resulting HTML can be opened offline.

Choose English, Spanish or French in Preferences and restart. Menus, windows,
questions, reports and common error messages use that language. Rare technical messages,
such as those about damaged files or the code of a script, stay in English. Values of your
catalog are never translated. Exported HTML files keep the language of their template.
In Script Manager, approve only the HTTPS
hosts needed by the selected script. Numeric options and shared state
apply to the preview batch. Some original scripts still require unsupported
Pascal functions or dialogs.

## Editing a printable movie template

Select a movie and use **File → HTML Template Editor**. Edit structural HTML
on the left. Choose a standard or custom field and press **Insert Field**.
Use **Find** or Ctrl+F, enter a word and press Enter. F3 continues the search.
**Replace** changes the highlighted match and moves to the next one.
Escape hides the search bar. The editor highlights HTML tags and AMC fields
in the first 100,000 characters, up to 1,500 matches per kind.
The live preview uses a single movie. It escapes field values and omits
scripts, styles, external resources and HTML attributes. Picture tags show
movie and Extra pictures that are stored in the catalog. Linked pictures are
left out.

**New** starts a new template. **Save** writes to the open file. **Save As**
asks for a file. **Recent Templates** opens one of the last eight templates.
Files that no longer exist leave the list. The editor asks before it discards
unsaved changes. On the keyboard, use Ctrl+N, Ctrl+O, Ctrl+S and Ctrl+Shift+S.
Templates must be UTF-8 text.

**Save and Preview** writes a separate printable page.
Use the browser to print or save PDF. Use trusted templates for the separate
legacy HTML export and HTML layout commands, which support richer markup.

Print Preview also offers A4, A5 and Letter with configurable margins.

## Catalog maintenance

**Tools → Catalog Health** checks local links, missing data and inconsistent
capitalization or spacing. Select a finding to jump to the movie. For
**Review Duplicates**, choose the record to keep, then select a field and
use **Use Other** to copy it. Changing the retained movie resets choices.
Confirm the result before merging. Removed records are archived in Python
metadata. Return any loaned copies before removing them.

**Clean Selection** previews whitespace cleanup, title case, literal or
[regular expression replacements](workflows.md#restore-a-field-without-discarding-later-work)
and copying chosen fields from the first selected row. Save recurring
searches and replacements as `.cleanup` presets.
Undo reverts the entire confirmed batch. Writes changing multiple movies
and duplicate merges verify a readable SHA-256 matching backup before
commit. With automatic rotation disabled, the last safety copy is
`.amc-backups/<catalog filename>/before-batch.<extension>`. The Backups window
and the CLI recover-latest command find that copy too.

## Media maintenance

Choose Tools → Rescan Media and select the new folder. Supply the previous
root to reconnect paths from another computer. Review the proposed changes.
A size match alone cannot establish identity. Check renamed files manually
and resolve ambiguous matches separately. Scan again after applying changes
to check the remaining files. Thumbnails load as you browse and the cache
refreshes when the picture changes.

If FFprobe is on PATH you can opt into local stream inspection for new
movies. It can read resolution, codec, PQ or HLG transfer, track languages
and duration. Use the Movie menu to export a single Kodi NFO with title,
year, plot, director, runtime, rating and genres.

## Loans

Open **Movie → Loans** to see who has what and change it.

- The top list shows the movies. Type in **Find** to search by title, media
  label or number.
- **Borrowers** shows each person and how many movies they have. **Add** puts
  a new name on the list.
- Choose a person to see their movies in **On loan**. Choose **Everyone** to
  see all loans.
- To lend, select movies and a person, then choose **Check Out**.
- To take movies back, select them in **On loan** and choose **Check In**.
- **Show Borrower** selects the person who has the selected movie.
- **Delete** removes a person. If they still have movies, AMC Python asks
  first, then checks those movies in.

The two check boxes at the bottom include movies with the same media label or
the same original number. Each change is saved at once and has one Undo step.
Click a heading to sort. The top list shows at most 2,000 movies. Use **Find**
to reach the others.

## Smart Collections

Choose Tools → Smart Collections. Select movies first to log viewings, toggle
membership or set due dates after checkout. Recording activity assigns stable
IDs to the catalog. A viewing removes the movie from the watchlist. The
window shows selected viewing dates, counts and catalog totals by year.
An overdue loan has a due date before today. Returning it clears the date.

Choose a collection rule, refine with Advanced Search and use Edit → Saved
Filters and History → Save Current Filter. The rule runs again on refresh.
Clear filters to see all movies. The random picker uses the visible rows.

Activity is personal data stored in the working catalog, including AMC
Python metadata in native files. Keep a backup before using other editors
that may discard this extension. Review copies before sharing.

## Keyboard browsing

Use Help → Find a Command or Ctrl+Shift+P (Command+Shift+P on a Mac).
Type words from the menu path, move with arrow keys and press Enter.
Escape dismisses the command list. In the standard workspace, F6 moves between results and search,
including the poster grid. Enter edits a selected row. F11 toggles full screen.
Ctrl+F11 stretches the list. Shift+F12 toggles artwork and Shift+F11 undocks
or docks it. Clear **Edit → Show results only** to keep the catalog visible
while F3 and Shift+F3 find matching movies. F1 opens a
dialog naming the focused control or movie field. The window title also
identifies search, table and poster focus.

### Keys in every window

- **Tab** moves to the next control, also from a text box with several lines. In
  the script and HTML template editors Tab writes a tab. Press Ctrl+Tab to leave them.
- **Return** presses the button that has the focus. In a field it presses the
  window's main button, if it has one.
- **Escape** closes the window. Windows where you edit settings, fields or lists
  ask before they discard your changes. **Cancel** closes them at once.
- **F1** names the field or button that has the focus.
- **Ctrl+A** selects all text in a field on Windows and Linux. Use Command+A on a
  Mac. In the movie list it selects all movies.

A window that is larger than the screen, for example with large text, is made as
large as the screen.

### Finding fields and filters

In the movie editor, select **Find a field** or press Ctrl+F (Command+F on
macOS). Type part of a field name, select a match with the arrow keys and
press Enter. The editor scrolls to the field. Escape closes the picker and
keeps your draft. **Go to section** still jumps to a whole group.

Press Ctrl+S (Command+S on macOS) to save the movie. Cancel, Escape, and the
window close button ask before discarding unsaved edits.
In an existing movie, **Previous** and **Next** follow the current filtered
and sorted results. If you have edits, you can save, discard them, or stay
on the current movie. A failed save keeps the editor on that movie.
After a save, the status bar confirms the change and points to Undo. If a
save fails, the editor stays open with your changes. Backup and restore
confirm the file path used. These messages and the movie editor’s field
labels and numeric validation prompts are available in Spanish and French.
With long labels or large text, a field that does not fit beside the others gets a line of
its own.

**Fewer filters** hides the additional search options without resetting them.
The toolbar reports active options, an empty catalog or no matches.
**Clear filters** resets the search and grouping in one refresh.

## Backups

**File → Backups** lists every copy of the open catalog that AMC Python knows: dated copies,
the previous version, copies made before a batch, a restore or a sync, your own backups and portable
archives. Each row has the date, kind, size, number of movies and whether the copy can be read.
The top line names the last good backup.

- **Back Up Now** saves a dated copy beside the catalog.
- **Look in Folder** also lists copies in another folder. Folders with earlier backups are
  remembered. The window says so when one cannot be reached, such as a drive that is not connected.
- **Preview and Restore** first shows how many movies come back, change or go away, and which
  pictures are missing. The current file is kept as a backup first. **Edit → Undo** goes back.
- **Restore as New File** leaves the current catalog alone. It never replaces a file.
- **Archive Report** lists what a portable archive would not hold, such as videos, pictures that
  cannot be found, and files that templates use.

Copies beside the catalog do not help when the drive fails. Keep a portable archive on another drive.

If a catalog cannot be read when you open it, AMC Python offers these copies. If a save fails,
your edits stay in the window. The message says why, for example a full disk, a read-only file
or a missing drive. Try again, or use **Save As** to save somewhere else.

An HTML export with a page for each movie asks before it replaces files, and names them.

## Portable collections and script protection

File → Portable Collection guides you through saving a ZIP or restoring
into a new folder. Choose optional templates and scripts, then a new ZIP filename.
If pictures cannot be found, you can stop or make the archive without them. The restored
folder then has a list, `not-in-archive.txt`. Undo history is not in the archive.
Restore opens the JSON working copy. See the [CLI guide](cli.md#portable-collections)
for limits and scheduled backups.

In AMC Script Manager, choose **Lock Fields** and check the fields that scripts must not
change. The list includes your custom fields and the Extras. These catalog-wide locks
apply to built-in Pascal script previews
and saves. Manual edits, external programs and separate import tools
remain independent.
