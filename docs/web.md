# Web interface

[LAN and Docker](deployment.md#choose-a-service) · [Preferences](web-preferences.md) ·
[Editor sign-in](#enable-browser-editing) · [Pictures](web-picture-settings.md) ·
[Scripts](#browser-script-manager) · [Diagnostics](#bugs-and-diagnostics) · [API](#http-api)

The catalog, movie editor, reports, preferences, diagnostics and management
tools share the available page width. On phones and narrow tablets, open the leftmost menu for
navigation. **Catalog tools** opens the command list. Editors can use **Add
movie** and **Manage catalog** directly from the navigation menu. **Account**
contains sign-out actions. Print output keeps its selected paper dimensions.

For local browsing, start the server and open `http://127.0.0.1:6910/`.

```console
amc-web movies.json --host 127.0.0.1
```

With no editor secret, the server provides read-only browsing. Omitting
`--host` binds to `0.0.0.0` and makes the catalog available to anyone who
can reach that port. Review [private access](#private-catalogs-and-reader-accounts)
before sharing. [Installing on a phone](#install-and-share) still requires
a connection to this server for live data.

For container hosting, follow the [Docker deployment guide](deployment.md).

## Catalog workspace

Browser tabs use **AMC Python - Page**. When multiple catalogs are configured,
signed-in users also see the active filename at the end of the title, for
example **AMC Python - Catalog · Movies.amc**.

Choose **Workspace → Classic AMC** to put a compact list of covers, numbers
and titles on the left and the selected record on the right. When there is
room, the cover sits beside the fields. On narrower screens the preview
stacks below the list. The preset folds the tools sidebar and filters,
uses a compact grid and color icons, and lets editors double-click to dock
the movie editor. The current filters, sort order and page carry over.

Classic groups commands under **File**, **Movie**, **Display**, **Tools**
and **Help**. Use **Display → Sort by** or **Display → Group by** to
choose a field. **Display → Groups formatting → Kind of rounding** changes
the rounding choice. Available actions depend on catalog permissions.
With the Classic menu bar visible, press **F10** and the first letter
of a heading to open it. For example, **F10** then **D** opens **Display**
in English. **Enter** or **Right** enters a submenu. **Up** and **Down**
wrap within it. **Left** or **Escape** goes back one level.

On phones, tap **Select movies** to expand selection tools. **Commands**
opens a searchable list sized to the space above the on-screen keyboard.
The list scrolls separately so the search box stays in reach. The search
announces the result count to assistive technology. From the search box,
press **Down** for the first result or **Up** for the last.

Choose **Workspace → Restore previous workspace** to recover the prior layout,
columns, widths and affected switches. This one-step restore uses local
browser storage. Loading a named workspace or resetting the layout replaces
that restore point. Named workspaces are separate. As with other layouts,
bookmark the resulting URL or use the remember option below to reopen the
same view on a fresh visit.

The desktop view keeps filters, selection tools and movie commands above
the grid. On smaller screens or with enlarged text, expand **Filters and sorting** to see additional
controls. Scroll the editor tabs horizontally to reach the later sections.

- [Switch between a table and a mobile list on a phone](web-mobile.md).
- [Navigate menus by keyboard or use larger touch controls](web-accessibility.md).
- [Measure page generation time with your own catalog](web-performance.md).
- [Search script and template text, inspect field sources and set toolbar themes](web-source-editing.md).
- [Compare catalogs, roll back a history step or review maintenance pages](web-maintenance.md).
- [Pair movies in sync and select rows across large imports](web-sync-review.md).
- [Dock the editor and use the movie clipboard](web-clipboard.md).
- [Review changes or remove movies in bulk](web-batch.md).
- [Open, create or copy catalogs and configure shared undo and backups](web-history.md).

Choose **Workspace → Customize commands** or **View → Customize commands**.
Search for a command, select it, focus **Record shortcut** and press Ctrl
or Alt with a letter, or use F4, F7–F9 or F13–F24. Shift is optional. Assign up to three combinations per
command. Confirm to move a shortcut from another command. Select a shortcut
to remove it. The browser or operating system may reserve some combinations.
Use the same panel to add or remove items on the File, Movie, Picture and
Extras toolbars. Editors can assign **Manage Extras**, **Add extra** and
**Extra Values** from the Movie menu. Use the arrows to change the order. **Restore defaults**
resets all these assignments in this browser.

To reopen the catalog where you left off, enable **Remember filters, position
and selection on this device** in Workspace. This saves the last view in
browser storage, separately for each catalog and for browsing and editing.
It includes search text, movie numbers and selection revisions. Leave it off
on shared devices. Uncheck it to forget the saved view. Explicit catalog
links still open their requested view.

In **Batch actions**, use **Selection statistics** to chart selected records,
**Check out selection** to enter a borrower, or **Check in selection** to
review only the selected loans before returning them. Statistics remembers
the last submitted grouping field and chart style in this browser for
selections without Star Vintage data. Use
**Copy visible table** to copy tab-separated rows, or download CSV for all
rows. **Copy chart** needs browser clipboard access. On HTTP over a LAN,
use the PNG download or select the text offered for manual copying.

With a movie title focused, type the beginning of a title, including spaces.
Allow less than one second between letters. If there is no visible match on
this page, the server searches the filtered results after a short pause.
Space on its own still toggles selection. After applying a search, press **F3** or
**Shift+F3** to move through results, wrapping across pages. Escape in
the search box clears the search. These commands also appear under Edit.

Use the triangle beside a group or the Left and Right keys on that control
to collapse or expand it. The group link filters the catalog. **View →
Open All Groups** opens the headings on the page. **Close All Groups**
opens the group index. Expand a heading there for 25 titles at a time,
or follow the group link to work with the full group. Use **Open All Groups**
in the index to return to the expanded list. Individual collapsed headings
are remembered in this tab for this catalog and grouping. A movie listed
under multiple headings shares one checkbox state. Closing the active
group moves the editor to a visible movie unless you keep a draft.

Press **F10** for the menu bar and **Shift+F10** for the current movie’s
actions. **F5** or **Display → Refresh** in Classic reloads the catalog
with the same filters and restores focus to the current movie if it is
still on the page. Unchanged selected movies stay selected.
Up and Down move across page boundaries. The status bar shows
the current movie and lets you jump to the first, last or a numbered page.
Use **Workspace → Customize Toolbars** to reorder or hide buttons, or add
picture actions. Right-click a toolbar or press **Shift+F10** on a toolbar
button for Preferences and the Movie, Picture, Extras and Status Bar
switches. The Extras switch appears for editors. Use **Display → Workspace**
in Classic to restore a hidden toolbar. **Icon-only movie toolbar** saves
space. Settings stay
in this browser and are included in named workspaces.

On desktop, drag the divider beside the tools sidebar to change its width.
The preview has a separate divider. Focus either divider and use Left or
Right to adjust it. Hold Shift for finer steps. Home and End go to the
limits. Enter or a double-click restores the default width. Named
workspaces remember both widths.

Use **Workspace → Compact filter bar** to leave more room for movies.
**Filters and sorting** brings the other controls back. Changing the bar
leaves the current filters in place. At narrower desktop widths some
movie buttons show icons. Hover over one for its command name.

On wide desktop screens the list and preview scroll independently, with
column headings in view. Turn off **Scroll movie list separately** in
Workspace to scroll the page as a whole. In Details, choose **Cast and
crew** or **Media details** to keep that section in view when changing
movies. Only sections with data appear. **F6** and **Shift+F6** switch
between search, the active movie title and the preview. From a movie title,
**Page Up** and **Page Down** move by one screen.

The header keeps the same navigation on catalog, movie and tool pages. Select
**AMC Python** to return to the catalog. At small widths use **Catalog menu**.
Preferences controls which optional links appear, the keyboard movement keys,
checkbox color, undo confirmation and number focus when adding a movie.
Use **Search preferences** to narrow the sections. Escape restores all sections.
On wide screens the section index stays beside the settings. **Workspace**
can pin the menu bar and show grid lines.

Enable [natural sorting](web-natural-order.md) in **Preferences → Catalog page** to sort Episode 2 before Episode 10.
Use **View → Sort by Several Fields…** for multi-level catalog sorting.
Choose built-in or custom fields, move priorities with the arrows and choose a
direction for each field. **Add priority** extends the five initial slots.
In the field chooser, move fields between the available and selected lists,
set their direction, then choose **Apply**. **Cancel** discards those edits.
**Add all fields** is available when the list fits the 64-field limit.
The same chooser is available for printing and exporting.
Saved workspaces include the sort order. Movie navigation follows the same order.

In Preferences, editors can select a saved movie card or a file from the
catalog’s Template folder. Automatic selection resumes if the file disappears.
HTML exports can preserve line breaks or replace them with a space or a break
tag. Choose **Custom text** for a separator of up to 64 printable characters.
The exporter escapes markup in the separator. Remembering export settings also remembers a saved template name.

In the movie editor, choose **Custom fields → Arrange fields** to reorder
fields by dragging or using the arrows, stretch a field across the grid,
adjust its width and number of rows, or fit a text area to its contents. **Reset layout** restores the original
order. The layout applies to this browser and matching field definitions.

**Get information from files** reads filenames and sizes on your device.
It can fill the first filename, title, year, total bytes and part count.
Choose whether to overwrite values, clear an absent year, or append individual
part sizes to Comments. With one video selected, you can also read its duration,
resolution, codecs, audio channels and available track languages. The browser
can skip large blocks to read track headers in MP4, MOV, M4V, MKV, WebM
and AVI. Select companion subtitles such as `Film.es.srt` alongside one
video to include their languages. Only their filenames are used.
Choose the fields to fill. Clearing missing track data requires enabling both
metadata reading and replacement. Custom fields mapped to `SizeStr` can hold
the individual byte sizes joined with a plus sign. File size keeps the total.
Use **Movie → Movie URL and files** for a web link or local playback.
Local video files stay on the device. Use **Copy URL** on a movie’s full details page to copy
its web link. If clipboard access is unavailable, copy from the prompt.

Choose Automatic, Light or Dark under Workspace or Preferences. Quick Commands
pins up to nine actions to the toolbar. Use Alt+1 through Alt+9 to run them.
These settings stay in this browser. The sidebar can collapse as a whole or by
section. After grouping the catalog, search the group list to narrow the view.

Editors can double-click a supported table cell or press Shift+F2 to edit the
selected title. Enter or Ctrl+S saves and Escape cancels. In Posters view,
adjust the slider to change the cover size. Arrow keys move by card or row.
Hold Shift with the arrows to select across pages or Ctrl (Command on Mac) while
clicking a card to toggle it. Workspace controls titles below posters and
the double-click action for movies.

Smart Collections lets editors manage favorites, watchlists, wishlists,
viewing history and loan dates. Collection Insights groups movies and opens
collection profiles. Changes enable persistent movie IDs and are shared
with other editors of this catalog.

Under Maintenance, preview Clean Selection, Rescan Media or Selective Rollback
before confirming changes. Rescans use the configured media folder. Rollback
can restore selected fields from a backup or a step in shared catalog
history. **Sync from Catalog** compares an uploaded AMC or JSON file.
Review changes in pages of 100 before applying them together.

On a wide screen, use **File**, **Edit**, **Movie**, **Get information**,
**Picture**, **Tools**, **View** and **Help**. Available menus depend on access
and the current movie. Press Down to open a menu and Left or Right to switch
menus. **View → Grid Settings** changes the table font and size in this browser.
In Preferences, **Insert Field** adds a field at the cursor in a custom title.
**Commands** searches the available actions by name. Press
Ctrl+Shift+P (Command+Shift+P on a Mac) if your browser allows the shortcut.
Use the arrow keys to choose a result, Enter to run it and Escape to close.
Editors also have a sidebar for imports, exports, pictures, templates, scripts,
backups and catalog settings. On a phone, open **Catalog tools** beside
**Catalog menu**. Sign-out options are under **Account** for writable editors.

**Workspace** controls the sidebar, compact rows, file, movie and picture
toolbars, and result count. Save up to 20 named layouts in this browser.
A layout includes the view mode, column order and widths, page size and split
position. Reusing a name updates that layout. Anyone using the same browser
profile on this site can see its layout names. **Reset catalog layout** resets
the workspace switches and divider without deleting named layouts.

**Saved Filters and History** keeps up to 20 named filters and 20 submitted
searches in the current tab for the current sign-in. Applying one keeps your
layout and sorting. Clear individual filters or the history from this panel.
**Recently Edited** lists up to 20 movies changed in your editor session.
A movie disappears from the list if its saved contents change elsewhere.

Click a row to make it the current movie. Right-click a cell outside a link
or control to open movie commands in browsers with popover support. With a title
focused, use Up and Down to move, Home and End to reach the first and last results, or Enter
to open the title. Editors can use Space to toggle selection and F2 to edit.
**Select page** and **Invert page** leave other pages' selections intact.
Available **Undo** and **Redo** buttons return to the same catalog filters.

Drag a heading to reorder columns or focus its divider and press Alt+Left or
Alt+Right. Search the column chooser to locate a field without losing other choices.
Drag a header divider to resize a column, or focus it and use Left and Right.
Hold Shift for one-pixel steps. Double-click the divider to fit one column to
the current page, or choose **View → Fit Columns to Contents** for all columns. Open **Preferences** and save to keep the widths.
**Previous Movie** and **Next Movie** on a movie page follow the current search,
group and sort order across page boundaries.

Use **More filters → Table columns** to choose visible columns. **More columns**
lists every other movie field and the custom fields. Long text is shortened. Every
column except custom fields can be sorted. Movie pages show the modeled catalog
and technical media fields, including a retained native file path when available.
Column headings toggle ascending/descending sorting and display the active direction.
Table and poster links open a movie template when available. Editors can save a
template named **Movie** to choose it explicitly. Otherwise the server looks for
`individual`, `movie`, then `full` in the **Template** folder beside the catalog.
It also accepts a single .htm or .html file there. If none works, it tries a sole
saved single-movie template. Without a usable template the full record stays
visible, with a built-in summary when available.

**Manage catalog → Preview HTML template** lists the local files for editors.
The preview keeps basic formatting and AMC fields. It strips scripts, styles,
external images and HTML attributes. Files must be UTF-8 or Windows-1252 and at
most 256 KiB. Docker editor templates persist in `/data/web-preferences.json`.

The Layout selector offers **Table**, **Details**, **Poster**, **Posters**, and **HTML**.
Use **Poster** for a single cover beside the list or **Posters** for a grid.
Details and HTML keep the movie table visible while showing the selected
movie in an adjacent preview. On wide screens, click a row or move between
titles with the arrow keys to refresh the preview in place. Drag the divider or
focus it and use Left and Right to resize the panes. HTML uses the selected
template or the built-in movie card. On narrow
screens the preview appears below the table. Poster cards retain the current
search and show availability or the current borrower.
Rows and posters have the color of the movie's tag.
**Preferences** can turn the colors off, and also has alternating rows, compact rows,
the poster size and background, posters without titles, ratings without decimals, and
the first free number for movies you add. These choices belong to your browser.
Other visitors do not see them.
The catalog supports keyboard navigation and narrow screens, and runs without Tk.
Search, navigation, and individual selection work without JavaScript.
Results are paginated with selectable, bounded page sizes of 25, 50, 100, or 250
rows. Search, view, sorting, direction, and page size are retained in navigation
links, preventing a large catalog from producing an unbounded HTML response.
The **Catalog** link on a movie page also restores the search, filter, sort,
layout and page from which the movie was opened.

Use **Search in** to restrict matching to a movie field, **Whole field only**
for an exact case-insensitive match, and **Exclude matches** to invert the
search. These options stay active in sort, page, and movie-detail links.
**Sort by**, **Group by** and **Random movie** are on the main form.
**More filters** offers field expressions, up to 64 sort levels, group options
and movie-number navigation. Grouping and advanced search also
apply to filtered browser exports. Catalog links preserve the browse settings.

**Group by** accepts any movie field, custom field or Extra field. The page shows a
heading for each group. Select a heading to see only that group. **Group options**
has the same choices as the [desktop](gui.md): first letters, year or month,
number steps, rounding, the character between values, counts and order. **Show
only the list of groups** gives a short page for large catalogs. To see decades,
group by Year in steps of 10 and round down. Links keep these choices when you
turn the page, sort, or edit a movie. **Preferences** can store them too.

**Field names and operators**, under **Advanced search**, lists the exact text to
use, with examples. With JavaScript, select an item to insert it at the cursor. A
mistake is marked in the expression. The [search guide](search.md) explains every
part. The API accepts the same text: `/api/v1/movies?expression=…`.

A movie page has **Search on the web** links to look up the movie on other
websites. A link sends the fields in its address to that website. To choose the
websites, start the server with your own list:

```console
amc-web movies.json --search-sites sites.json
```

The file is a JSON list, such as
`[{"name": "Example", "address": "https://example.org/?q=%s&year=[Year]"}]`. The
[desktop preferences file](gui.md) also works, and uses the list you made there.
An empty list, `[]`, removes the links. The server reads the file when it starts.
The list is not in the catalog, so a catalog from another person cannot add links.

Editors can also change the search sites without restarting the server via **Manage catalog →
Search site links**. The page saves the list to `web-search-sites.json` beside the catalog
and loads it automatically on the next start. A valid saved list takes priority
over startup choices. The [visual editor](web-search-sites.md) supports
reordering, separators, field insertion, sample previews and draft recovery.
A personal display settings file never changes the shared search list.

To let editors change suggestion lists and file name replacements, and to keep saved templates, name a file for them:

```console
amc-web movies.json --lists lists.json
```

The server creates the file with the first change. Without `--lists`, the pages show the lists
but cannot save them. A [desktop preferences file](gui.md) also works. Close the desktop
first, because it can overwrite the file.

In **Suggestion lists**, choose a field and open its list. Turn off
**Use the values from the catalog** to use your own entries. Add or rename
one value, or select several to move or remove together. Turn off **Sort
the list** to keep manual order. **Edit as text** accepts one value per
line. **Complete while typing** selects the suggested suffix so your next
keystroke can replace it. Save the list to apply your changes.

**Statistics** has two tabs above the chart. Switch between **Catalog statistics**
and **Star Vintage** without losing the current filters, scope or selected movie
numbers. **Catalog statistics** shows totals, rating distribution and the most
common directors, categories and countries. Choose a field, the movies and the kind of
chart, then select **Show**. Custom fields and Extra fields are in the list too.
**Filtered** uses the search that was active in the catalog. Download the chart
as SVG, PNG, BMP or WMF, or the numbers as CSV. For a pie chart choose
**Pie chart**. Use **Show legend** and **Show labels** to control what
appears in the chart and its image downloads. This needs no account and no JavaScript.
The **Back to catalog** link restores your browsing state.

**Star Vintage (IMDb rating by year)** shows one horizontal stacked bar per
release year, newest first. A longer bar means more rated movies. Each color counts one
rating band, from 1–1.9 through 9–9.9 and 10. Hover over a segment to read
its count. The number at the end of each bar is the total for that year.

![Sample catalog with five horizontal bars split by rating](star-vintage.png)

The bars open by default when year and rating data are available. An older
chart preference cannot replace them on reload. Bookmark a specific chart
after selecting **Show** to reopen that view. Expand **Options** below the bars
to change the selection, download the chart or see the year and rating counts. Choose
**Automatic** and **Show** for a heat map. **Show every value** gives
individual decimal scores. Movies missing a year or a
valid score from 1 through 10 appear under **No value**. The chart uses
the stored **Rating** field, which IMDb imports populate. It never queries
IMDb or substitutes your personal rating. Other imports can populate
Rating from a different source. Very large matrices fall back to bars.
Download CSV for every year and score combination present.

In the **Loans** editor, press Ctrl+F to search movies, then F3 or Shift+F3
to step through matches across pages. Ctrl+G opens the highlighted movie’s
borrower if it is on loan. Moving between matches keeps your draft checkout.

**Loans** lists the borrowers and the movies on loan. Choose a name to see
that person's movies. When you are signed in, you can also check movies out and
in, and add or delete borrowers. The check boxes include movies with the same
media label or the same original number. Deleting a person who still has movies
checks those movies in, after you confirm. To lend several movies from the
catalog, select them and choose **Check out selection**. See [sorting and
cross-page selection](web-batch.md#loans) for larger collections.

**Loan history** shows the newest recorded checkouts and returns first,
with 100 events per page. **Download TSV** exports the entire history
using the same columns and chronological order as the desktop export.
Borrower names appear in both views. The browser sends no catalog changes
when viewing or downloading history.

The server notices when another AMC Python process replaces the catalog and reloads
it before the next request. If the changed file is incomplete or invalid, readers
continue seeing the last valid snapshot and receive a visible reload warning; a
failed reload never replaces the published web view with partial data.
The editor shares a short-lived write lock and file revision checks with
desktop and CLI edits. If a save conflicts, reload and review the current
record before trying again. See [write coordination](cli.md#recovering-an-automatic-snapshot).

## HTTP API

The `/api/v1` endpoints serve UTF-8 JSON with the same network access and
last-valid catalog behavior as the web page. Use `--host 127.0.0.1` for local
access.

| Endpoint | Response |
| --- | --- |
| `GET /api/v1/openapi.json` | OpenAPI 3.0.3 document for client generation and API explorers. It describes the paths, authorization, query parameters, JSON models and binary poster responses. |
| `GET /api/v1/catalog` | Movie count, owner, description and custom-field definitions. Catalog-level values take precedence over XML and native metadata. Missing text and definitions use empty strings and an empty array. |
| `GET /api/v1/stats` | The CLI statistics fields plus up to ten directors, categories (`top_genres`) and countries, sorted by count with alphabetical ties. Grouping uses the stored field text. `rating_distribution` counts each stored movie rating in ascending order. |
| `GET /api/v1/movies` | `page`, `size`, total matching rows and a `movies` array containing scalar catalog fields. |
| `GET /api/v1/movies/{number}` | Movie fields, retained extras and `picture_info` containing an embedded flag and a poster URL when the catalog has a picture reference. Embedded image bytes are omitted from the JSON. |
| `GET /api/v1/movies/{number}/picture` | Original validated image bytes with a detected image MIME type. Missing movies or pictures return 404. Unreadable, invalid or oversized pictures return 422. |

Movie-list query parameters are `q` (up to 500 characters), `field` (a scalar
movie field name or blank for the default search fields), `whole_field` and
`reverse` (`0` or `1`), `view` (`All`,
`Loaned`, `Available`, `Checked`, or `Unchecked`), `sort` (`number`, `title`,
`year`, `director`, `checked`, `borrower`, or another movie field), `desc` (`0` or `1`), `page`
(starting at 1), and `size` (25, 50, 100, or 250). Defaults match the web table.
Invalid list parameters return a JSON 400 error. A page beyond the result set
returns an empty array with the matching row count.

By default, public read endpoints are available without signing in. The authenticated write endpoints
are documented below. Linked poster files are served only from
[allowed folders](#pictures-in-other-folders).
Responses include a restrictive content-security policy, referrer protection, and
content-sniffing protection. Posters are decoded before serving and receive their
detected image MIME type rather than trusting the catalog filename.
**Movie → Picture → Download picture** in Classic and **Download picture**
in the viewer save the original movie cover. The suggested name uses the
displayed title or movie number and the detected image extension. Poster responses
are limited to 25 MiB and 40 million decoded pixels; missing, unreadable, malformed,
or oversized images produce an HTTP error instead of terminating a request handler
or consuming unbounded decode memory.

## Movie write endpoints

Enable editing using the setup below. API clients send
`Authorization: Bearer <AMC_WEB_EDITOR_SECRET>` with each write request.
Send it with reads too. Without it, an answer has [no private values](#what-each-person-can-see).
If you send back a movie that you read without the secret, the hidden values stay in the catalog.
The API uses the bearer header independently of browser cookies.

| Endpoint | Request and result |
| --- | --- |
| `POST /api/v1/movies` | Send a Movie JSON object. Returns 201, the saved movie, and its location. The catalog assigns the number. |
| `PUT /api/v1/movies/{number}` | Replace movie fields. Omitted scalar fields use their defaults. Omitting `picture` or `extras` keeps the corresponding existing data. |
| `PATCH /api/v1/movies/{number}` | Update supplied fields. Supplied `extras` keys merge into the existing extras. |
| `DELETE /api/v1/movies/{number}` | Remove a movie. Returns 204 on success and 404 for an unknown number. |
| `POST /api/v1/movies/bulk` | Send a `movies` array with 1–250 entries and `mode` set to `add` or `replace`. Replacements require existing movie numbers. The batch saves atomically. |
| `POST /api/v1/movies/{number}/picture` | Upload a multipart `picture` file with `storage` set to `embedded`, `linked`, `catalog_folder` or `pictures_folder`. Supply `left`, `top`, `width` and `height` together for cropping. |
| `DELETE /api/v1/movies/{number}/picture` | Clear the linked or embedded picture and return 204. |

Movie write errors return JSON. Missing or invalid credentials return 401. A wrong secret on a
read also returns 401. Too many wrong secrets return 429.
Disabled editing returns 405, read-only catalogs return 409, and invalid
payloads return 422.

## Catalog management endpoints

These endpoints use the same editor bearer header.

| Endpoint | Request and result |
| --- | --- |
| `POST /api/v1/import` | Send a multipart `catalog` upload with `mode` set to `merge` or `replace`. Optional `collision`, `match`, `rows`, `metadata`, `xml_encoding`, `dates`, `delimiter`, `csv_encoding`, `csv_quote`, `csv_extra_separator`, `csv_line_break`, `csv_no_headings`, `pictures`, `extra_pictures`, `no_extras`, `extras_existing`, and `native_encoding` match browser import. Returns a diff, `notes` about the file and a preview token. |
| `POST /api/v1/import/apply` | Send the token as `{"preview":"..."}`. The token is single-use, expires after ten minutes, and becomes invalid if the catalog changes. |
| `GET /api/v1/export/{format}` | Download JSON, XML, CSV, HTML, SQL, or native AMC. Use `scope=All`, `Checked`, `Filtered`, or `Selected` with `numbers=1,4`, plus `sort` and `desc`. Add `sort2`, `desc2` and subsequent pairs through `sort64`, `desc64` to break ties. Filtered downloads accept the movie-list search and view options. |
| `POST /api/v1/backup` | Send `{"name":"before-import"}` to create a named backup. Existing names return 409. |
| `GET /api/v1/backups` | List named backups. |
| `POST /api/v1/restore/{name}` | Replace the working catalog with the named backup. No request body is required. |
| `GET /api/v1/duplicates` | List candidate duplicate groups using the catalog's normalized title and year. |

## Enable browser editing

Set `AMC_WEB_EDITOR_SECRET` to a private, randomly generated shared secret,
then start the server on loopback with a writable AMC 4.2 or JSON catalog.

```powershell
$env:AMC_WEB_EDITOR_SECRET = (python -c "import secrets; print(secrets.token_urlsafe(32))")
amc-web movies.json --host 127.0.0.1
```

In a private PowerShell window you can read the generated value with
`$env:AMC_WEB_EDITOR_SECRET` before starting the server. Keep it out of logs
and screenshots. Open `http://127.0.0.1:6910/` and select **Sign in to edit**. A session
ends after eight hours. Anonymous visitors retain read-only access by default.

For access from another machine, keep AMC Python on loopback, add
`--secure-cookies`, and use an HTTPS reverse proxy on the same host.
Add [`--private`](#private-catalogs-and-reader-accounts) to require sign-in for reads. For
example, direct a Caddy site for your DNS name to the local listener.
[Caddy reverse proxy documentation](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy)

```caddyfile
catalog.example.com {
    reverse_proxy 127.0.0.1:6910
}
```

The editor uses the same service as the desktop. Tables expose check state
and loan controls with borrower suggestions. Open **Edit** for movie fields,
custom values, picture upload, a keyboard-operable crop preview, and removal.
**Manage Extras** in the movie editor adds, edits, reorders, and removes
supplementary records, including their category, URL, comments, tag, creator and
checked state. The movie detail page displays these values and current custom-field values.
Tick several Extras to check, uncheck, change, remove, or copy them to
another movie by its number. **Change several fields** has a box for each field. Only
ticked fields change, in one step that Undo reverses. **Layout** shows a list or
thumbnails. **More display settings** opens the choices for Extras in **Preferences**:
thumbnail size, order on the screen, groups, borders and the text below pictures. The
movie page uses them too, also for readers. **Group by** lists them by category, tag, checked state
or another field, with a link to tick a whole group. **Sort all Extras** saves a new
order by any number of fields. To sort many movies at once, use **Sort Extras** on the
**Manage** page.

**Open** shows one Extra on its own page, with **Previous Extra** and **Next Extra**.
Upload a picture there, save it as a file, or remove it. Uploads have the same size
limits and storage choices as movie pictures. XML catalogs link to the uploaded file.
**Create Extras from pictures** adds an Extra for each file, up to 100 at a time.
The movie detail page
links web addresses and shows Extra pictures. It shows a linked picture only from
[allowed folders](#pictures-in-other-folders).
Check or uncheck a selection in one undoable save. **Select page** selects the
visible rows. With JavaScript, the current tab remembers selection across
pages of the same search. Invert page skips collapsed rows. The out-of-view
count includes selected movies on other pages and under closed headings.
Shift+Up and Shift+Down extend or shrink a range across pages. Select none
clears the entire selection. For up to 250 matches use **Select all matches** across pages.
Larger sets up to 25,000 open the [bulk review](web-batch.md) instead. Shift-click a second checkbox to select or clear a range on the page.
**Select movies** adds checked or unchecked matches across pages. Use **Select
Whole Group** beside a group heading to include all its movies. Each movie
counts once even when it belongs to several groups. Manual selections support up to 25,000 movies for [bulk changes, reports and loans](web-batch.md). Specialized tools such as scripts and pictures retain a 250-movie limit. Script previews process 25 movies at a time. Duplicate selection assigns new
numbers. **Edit selection fields** opens a form to set multiple fields across all selected
movies (blank = keep existing). **Bulk field edit** (inline) replaces one shared field with a
nonempty value. **Export NFO** downloads a ZIP of Kodi `.nfo` files for the selection.
Export selection and Print selection open the export and report pages with
the chosen movie numbers filled in.
The server checks each source revision before writing. Forms for default values, catalog
properties, custom fields, loans, renumbering, pictures and Undo also notice an old page. They
then ask you to open the page again. Without JavaScript,
use individual checkboxes on the current page.
Setting `OMDB_API_KEY` adds an IMDb preview with checkboxes for which fields
to apply.

**Manage catalog** also has **Default values** for new movies and Extras. They include a
picture, which must be a file in an [allowed folder](#pictures-in-other-folders), and a color tag
for movies. Titles, people and most other fields can have a default too.
**Extra Values** in the movie editor shows values that an import kept without a field. It can
make a custom field of one. Readers do not see this page.
**Catalog properties** shows the name, size and format of the file, and changes the owner,
email, website and description. Choose an XML encoding here to download a copy
while keeping the original file unchanged. **Renumber movies** gives
every movie a new number, from any first number. It can sort the catalog by up to 64 fields first.
**Suggestion lists** and **File name replacements** edit the lists that the movie form and media
imports use. **Open List** loads a UTF-8 text file of up to 1 MiB into the
draft. Save to apply it or choose **Save List As** to download the draft.

**Batch actions** can send the selected movies to **Manage pictures**.
In Extras, copy selected entries to another movie in the same tab, change
their order, or add local file names as links. Pasting an image lets you
review it before saving. Use the file picker when the browser blocks clipboard access.

**Saved settings** stores named CSV column maps, export settings and print
layouts in this browser. To rename an existing preset, select it, enter
the new **Name** and choose **Rename**. The saved values move with the name.
Confirm before overwriting or deleting a preset. Download a JSON preset and open it on another device
to reuse it. Export settings can include the template source. Print layouts
can include a heading, selected columns and poster thumbnails in HTML or RTF.
Order up to 16 standard or custom fields, choose a typeface and size,
toggle grid lines and shade alternate rows. Group movies by a field
and optionally start each group on a fresh page.

Under **Recover AMC report fields**, choose a local FreeReport file
(up to 4 MiB) or paste tags such as `[FormattedTitle] [Year] [Director]`.
Your browser scans for readable tags and lists matches and skipped names.
Choose **Use matching columns** and check the preview before saving a preset.
The file stays in the browser. Binary layouts, formulas and page geometry
cannot be restored. Some files may have no readable tags.

**Preview in background** lets you monitor an import after uploading a file or
selecting a database, Jellyfin or NFO source. For NFO, Kodi, DVD Profiler
and GCstar folders, relative paths start at the configured media root.
Absolute paths must stay inside that root or the catalog directory.
Review the preview before applying. **Import all** runs directly.

Return to a running job from the catalog in the same editor session. The
progress view shows elapsed time and work completed when the total is known.
A script can pause for an answer. Cancel stops at the next checkpoint.
Database queries support interruption, but a blocking read or parser may
need to finish. Uploads, foreground imports and final saves cannot be
cancelled through the progress view.

**Scan in background** shows file progress during media import. Return to
the media import page in the same session to resume checking the scan.
**Clean Selection**, **Rescan Media** and **Selective Rollback** also
offer background previews. From **Manage catalog**, choose **Check catalog
health in background** to inspect the catalog while browsing. Return to
**Manage catalog** to reopen a running job. Each editor session can run
one preview at a time. Previews expire after ten minutes.

**Cancel preview** stops the job at its next checkpoint and discards the
results. A file read or backup load in progress can finish first. Only
applying changes writes to the catalog. That write cannot be cancelled.

For a **SQLite database**, upload a closed, self-contained database under
**Import or merge catalog** or choose a configured snapshot. Select
**List tables**, choose a table, pick columns, combine up to three filters
with AND or OR, and optionally set the order and row limit. Then
use the CSV column map and preview the changes. The server reads an isolated
copy. It accepts ordinary tables and skips views, generated columns and binary
data. Limits are 32 MiB, 50,000 rows, 100 tables and 200 columns per table.
The server needs SQLite 3.37 or newer.

For an [approved PostgreSQL source](deployment.md#optional-postgresql-sources-for-web-editors),
choose **Database source**, then **List tables** to see available columns.
Set filters and choose **Run query** to review the selected rows. Reloading
reads the remote table again. The server manages the connection and reads
only the configured columns. **Cancel preview** discards the staged catalog or media
import, so an old tab cannot apply it.

**Manage pictures** stores, copies, resizes, relinks or removes the pictures of many movies.
It reads linked pictures only from [allowed folders](#pictures-in-other-folders). It can also give copied pictures new
names. The **pictures** export format downloads a ZIP of pictures under names you choose.

On **Manage catalog**, use **Find a tool** to filter by command or section.
Press Enter to open the first match or use the arrow keys to move through matches.
Escape returns focus to the search box and a second Escape clears it.
**Catalog tools** returns from a tool to the directory with your catalog filters.

Use **Manage catalog** for imports, exports, backups, batch picture assignment and clearing,
duplicate review, catalog health check, NFO folder import, HTML site export, portable archive,
catalog sync, search site configuration, and undo/redo for recent editor changes. Media imports use
a folder within `--media-root`
(defaulting to the catalog directory). Choose the fields to fill, the picture storage, numbers and
duplicates. Catalog imports can store, copy, link or leave out pictures, and add or replace
Extras. Copies never replace a file. The server reads linked pictures only from allowed folders,
or inside `--media-root` for a media import. The browser can remember these choices. Catalog and media previews must be
confirmed before saving. The preview has notes about values that were kept, left out or changed. Files of DVD Profiler, GCstar
and Kodi [work too](workflows.md#import-from-another-application).

For [Jellyfin](deployment.md#jellyfin-import-for-web-editors), open **Import or merge catalog**
and choose **Import Jellyfin**. Choose whether to fetch posters and update matching movies.
**Preview import** reads the configured server and shows up to 50 movies plus the import
count. **Apply changes** saves that preview. Matching uses the Jellyfin ID stored in
**Source**. The default skips existing IDs. Updates preserve local check marks, user
ratings, comments and loans. A title already in your catalog without a matching Jellyfin
ID is added as a new movie. The import does not modify Jellyfin.

File import can also match movies by title and year or any single field, take chosen
rows, and update chosen fields of existing movies, including custom fields. **CSV columns** sets the movie
field for a column, such as `Film name=title`. For a file without headings, use `1=title`. For CSV files, set the separator, quote character,
text between Extras, line break text, date order and encoding. `Auto` recognizes the separator and encoding. AMC and XML files take another encoding too. To reload a file, choose it again. For XML exports with generated image sidecars,
the browser downloads a ZIP containing the catalog and its sidecars.

**Review duplicates** groups movies by normalized title and year. Select
the copy to **Keep** and choose **Compare fields**. Blank fields initially
use the first populated value. You can choose a different source for each
field, including the retained copy. **Preview merge** shows the result.
Check in any other borrowed copies, confirm the archive count and choose
**Merge copies**. The kept movie retains its checked state, pictures, Extras,
custom values and loan. JSON metadata stores the other records under
`amc_python_duplicate_archive`. Use **Dismiss group** for distinct editions.

**Backups** lists the copies beside the catalog with their date, size, number of movies and
check, and names the last good one. Editors can make a backup, download one, or open
**Restore**. That page first shows what changes. Then restore in place, or save the backup as a
new catalog beside the current one. A restore in place keeps the current file as a backup, and
**Undo last change** goes back. If the catalog file itself is damaged, the Backups page still opens
for editors. Readers and visitors cannot see or download backups. **Pack portable ZIP**
creates a self-contained archive with the catalog, pictures and optional template files.
The [`portable pack`](cli.md#portable-collections) command does the same from the command line.
The page lists only copies beside the catalog, not those in other folders. It does not look for
pictures outside the [folders the server may read](#pictures-in-other-folders), and says so. A restore refuses a
page that was opened before the last change.

When a save fails, for example because the disk is full, the page says why and keeps your draft.

Use **Add priority** to extend the first five rows. Use the arrow buttons to reorder priorities or **Remove all** to reset them. Exports can be sorted by up to 64 fields, each with its own direction. You can
choose fields for CSV and SQL. The other formats always have every field they can
hold. CSV exports take any single character as separator or quote, and **Add the
Extras** writes a column for each field of the Extras. **Stop spreadsheet formulas** puts an
apostrophe before text that a spreadsheet could run. Leave it off for files that you
want to import again. SQL exports take a date
format such as `dd/mm/yyyy`.

**Remember these choices in this browser** fills in your last export and import
choices next time. They stay in a cookie for a year. The movie selection, files and
templates are not kept, and very long choices are not either. Clear the box to
forget them. Use **Saved settings** for named CSV maps, exports and print presets.

For HTML exports, **Copy pictures into the ZIP** adds movie pictures, or movie and
Extra pictures. They fill the picture tags of an uploaded template. Without a
template, a built-in page shows them. **Maximum picture width** and **Maximum
picture height** make the copies smaller. The catalog's own files never change.

**Preview HTML template** shows a pasted template with your movies. A movie list
between `$$ITEM_BEGIN` and `$$ITEM_END` shows up to 25 movies, starting with the
movie number you enter. Extra lists and up to 100 movie and Extra pictures appear
too. Use simple formatting tags without attributes, and close each tag inside the
list where it starts. Styles, links and scripts are refused.
**Template tags** lists every tag. With JavaScript, select a tag to insert it at the
cursor. Enter a name and choose **Save template** to use the template again. A server
that was started with `--lists` keeps up to 50 templates in that file for all
editors. Without it, only you see your templates, until you sign out or the server
stops. The server refuses to replace a template that somebody changed in the meantime.
Download the current layout as a ZIP with a catalog page, individual movie
pages or both. The archive can include allowed pictures used by the layout.

**Pictures** on the export page copies, stores or leaves out artwork. Copied
pictures arrive with the catalog in a ZIP. Only linked files in
[allowed folders](#pictures-in-other-folders) are used. `picture-problems.txt` in the ZIP lists any that were skipped.

Choose **Assign pictures** after selecting movies, or enter their numbers
from **Manage catalog → Assign pictures**. Upload one picture for all selected
movies or choose separate files. You can drop a file on any upload form.
In the catalog, drop a picture on a movie row, poster or preview to set its
picture. Choose how to keep it, or tick **Do not ask again**. **Preferences**
changes that choice later. Movies without an upload keep their
pictures. The editor validates all uploads before saving the selected
assignments together. **Undo last change** reverses the batch.

**Manage catalog → Custom Field Definitions** adds fields and edits their
display names and list choices. Existing tags and movie values stay intact
when the display name or choices change. **Change structure or delete** changes
the tag, type, position and default, fills blanks, or deletes the field with its
values. Review the preview, then choose **Apply changes**. Undo reverses it.
Each field also has the [desktop's options](gui.md#imported-custom-fields), such as several
values, list behaviour and the media property. **Definition files** exports the
definitions, imports them from an XML, AMC or JSON file, or deletes all custom fields.
Imports and deletions show a preview first. Tick **Delete these values** if it asks.

The movie form suggests values for List fields. A field with several values has a box
to add one more. In a CSV import, enter `Place=custom:Shelf` to fill a custom field.

### Browser Script Manager

The [Compose editor](deployment.md#bundled-scripts-in-the-editor) includes
scripts. Choose **Keep these scripts** to copy them to an empty mounted
Scripts folder. See [session preferences](web-script-preferences.md) for
language, opening recent scripts, field protection and message pauses.

For a separate installation, start the authenticated editor with `--scripts-dir PATH` to make scripts
installed by the server operator available under **Manage catalog → Script
Manager**. Put any companion Pascal units beside the scripts.

Open a script to check parsing, companion units, unsupported operations and
expected prompts before previewing it. These checks cannot verify a live provider.
For scripts using `IsExtraSelected`, choose **Show Extras for this movie** and
select the Extras to use.

Choose a **Script language** and **Show scripts** to list only scripts for that site
language.

Open a script and choose its movies: all, the checked ones, the ones that your last
search shows, or movie numbers. **Run script on selection** and **Run script on shown
movies** in the catalog do this for you. Review the proposed changes before applying them.
A preview covers up to 25 movies. A longer run goes on with the next 25 movies after
each part. You apply each part separately, and each part is one Undo step.

Website scripts can replay uploaded recordings. Network access is off by default.
If an operator [allows specific websites](deployment.md#optional-https-access-for-website-scripts),
select trusted hosts in **Live website preview** for one movie in a manual
background preview. The script can send movie details to those hosts. Only
HTTPS GET requests are allowed. Automatic previews stay offline.

Background previews display a progress bar and refresh automatically while
the tab is visible. Refresh pauses at questions and debugger stops.
Turn off **Refresh automatically** to check manually. **Cancel preview**
stops the job. A Cancel button on a slow read stops browser navigation.
Writes already submitted to the server cannot be interrupted this way.

When a script asks something, the page shows the question. Lists have their headings,
and the address of an entry is a link when it is a web page. **Skip this movie** leaves out
one movie, and **Cancel preview** stops the run. By default the web editor lists messages with the results. Choose **Pause at script messages** to stop at each message.

**New pictures** chooses how to keep the pictures that a script adds. Approved changes save together and can be undone together.
Script variables carry across the movies in one preview, and a script can
propose new movie numbers. Messages from the script appear in the results.

Clear a check box in the preview to leave out a movie or a single change, then
choose **Apply changes**. What you leave out stays as it was. Each change of an Extra
has its own box. This works without JavaScript.

**Lock fields** lists the fields that scripts must not change. **New script** makes a small
script to start from. **Recent scripts** lists the scripts of this session.

**Restore default values** sets the options and parameters back to the defaults in
the script, and forgets the options remembered for this session.

Open **Files for the script** to upload up to four files that the script may read
and list the files it may create. **Download script files** returns created files
as a ZIP for up to ten minutes. The script never writes to the server.

**Script properties** changes the script header in a form, including its options and
parameters. Move, remove or restore rows before saving. For an option,
add values and choose a default from the list. You can add two new options
and two new parameters per save. Save and reopen to add more.
The program below the header stays the same. The previous copy is kept as
`.ifs.bak`. Saved passwords and keys are not shown.

Upload a local `.ifs` script or use **Save As** to create a separate server copy.
**Lock Fields** protects fields during a preview. **Step over** runs a nested
procedure until the next statement or a breakpoint.

**Edit script** opens the server copy. **Validate and save** replaces the source and
keeps the previous copy as `.ifs.bak`.

Checking the publisher opens a review of the script and its shared units. It shows the
differences, the origin of each file and the other scripts that use a unit. Choose what
to do with each new unit, then install all files as one step. **Previous versions** shows
older versions and goes back to one. This works as [on the desktop](gui.md#update-a-script).
An update that was interrupted is undone when you open the Script Manager.
Script source and updates use the same sign-in and form-token checks as catalog editing.
Keep `.amc-script-units` and `.amc-script-versions` beside the scripts when you move the
folder.
Use the [CLI](cli.md#script-file-inputs-and-exports) for runs that need more
than four input files.

## Catalog navigation

Use **Skip to results** at the start of the page, or press Down in the
search box to focus the first displayed movie. **Clear filters** resets
the search and grouping while retaining the layout, sorting, page size and
column choices. The selected sort heading exposes its direction to assistive
technology.

On narrow screens, **Catalog menu** opens account and navigation links.
**Filters and sorting** expands the layout, group, sort and advanced search controls.
Press Escape from a link to close it. **Batch actions** shows the selection
count even when collapsed. Open **Actions** on a row for check and loan
controls. **Edit** and **Actions** lead each editor row, so both commands are
visible when a wide table opens. They scroll with the other columns and
cannot cover the year or director. On a phone, choose
[Mobile list](web-mobile.md) to keep those controls with each movie.
The desktop table reserves room for the pencil beside the title. In narrow
columns it wraps below the value.

The full movie editor keeps the movie title, field finder, Save, Cancel
and available previous and next movie links together. **Cancel** returns to
the catalog and asks before discarding changes. A record opened from a filtered
catalog returns to that view. The movie editor groups fields in tabs. Move between tabs with Left and Right.
**Find a field** and **Go** open the tab containing that field. Ctrl+S or
Command+S saves changes across all tabs. If a field is invalid, the editor
opens its tab for correction. Without JavaScript, the sections appear together.
Every page uses English, Spanish or French, according to the browser’s preferred
languages or the language chosen in [Preferences](#preferences-help-and-updates). This
includes notices, common error messages and the names that screen readers say. Values of
the catalog are never translated. The [HTTP API](#http-api), addresses and exported files
do not change with the language. Some rare technical messages are still in English.
**Save movie** stays near the top while scrolling on taller screens. When
you edit from results, saving returns to that filtered page. The movie link
receives focus if it remains on the page. A direct editor URL without
catalog settings keeps the editor open after saving.

On a phone, the editor also has **Save movie** below the last field. The
top controls stop sticking while you type, leaving more room when the
keyboard is open. Numeric fields request a number keypad.

If a value fails validation, the editor shows the error and keeps the
submitted fields in place so you can correct them and save again.
If the catalog cannot be written, the same draft is available for retry.
If another editor saved changes first, compare the current values with
**Submitted draft**. Check the fields you want to restore and choose
**Review selected edits**. Unchecked fields retain the latest values.
The editor checks the revision again and opens an unsaved draft. Verify
it before saving. If the record changes again or a custom field definition
no longer matches, use the copyable draft to reconcile the changes manually.
If the movie has been deleted, the submitted draft is still available to
copy and the catalog stays as it is. The same copyable draft appears when
the catalog is temporarily unavailable for editing.
If the editor session ends before saving, browsers that identify the
submission as same-origin show the submitted draft and a sign-in link.
Copy the edits before signing back in, then review the current movie
before applying them.
When the browser supports unsaved-change warnings, it asks before leaving
an edited movie form. Saving submits the form without that warning.

## Viewing pictures and playing local media

Open a poster or an Extra picture to zoom, fit or download it. Use + and − to
zoom, 0 to fit, and Escape to close. The **Movie** menu and row context menu
offer picture actions. Browsers often restrict clipboard access on HTTP.
Use the image context menu to copy, or focus a movie title and press Ctrl+V
(Command+V on a Mac). Check the target movie and picture before saving a paste.

On movie details and HTML cards, **Play** sits immediately before **Next Movie**.
For signed-in editors it tries **File path** first. Relative paths start at
the catalog directory. The video must be inside `--media-root` (by default
the catalog directory). In Docker, mount the video directory read-only,
for example at `/data/videos` alongside a catalog in `/data`, and use a
path such as `videos/Film.webm`. Host-only paths do not work inside a container.
The player supports seeking. If playback fails, choose **Edit file path**
to jump to the movie field, correct it and save. This link is also available
when the path is empty. The browser must support the video’s format and codecs.

Readers with a supported file path and editors whose video cannot play
can choose a local file or folder. Files selected on the device stay there.
The browser compares filenames exactly and uses matching parent folders
to resolve duplicate names. If there is a tie, choose the file directly.
Folder selection requires a browser that supports directory inputs.
Press Escape or **Close player** to stop playback.

## Browser accessibility check

Windows Chrome checks covered sign-in, the catalog table, Add and Edit, and
the import, media, export, backup, duplicate and batch picture forms. Tab
reached the labeled controls at 1024 px and 390 px, the catalog shortcut keys
acted only with the catalog region focused, and the picture crop sliders
worked with arrow keys. The sampled text pairs had contrast ratios of at
least 5.77:1, and the catalog focus outline measured 7.52:1 against the page
background. The checks cover these workflows and criteria.
[WCAG 2.1 contrast](https://www.w3.org/TR/WCAG21/#contrast-minimum) ·
[WCAG 2.1 character key shortcuts](https://www.w3.org/TR/WCAG21/#character-key-shortcuts)

Use Tab to focus the catalog region and press **/** for Search, **S** for
Statistics, **L** for Loan history, or **N** to add a movie when signed in.

Run `python tools/ux_check.py --web` to check every page as a reader and as an
editor. It looks for fields without a label, headings out of order and repeated
IDs. Add `--layout` to open the pages in Chromium at 390 and 1280 pixels. This
needs Node.js and Playwright. It also looks for sideways scrolling, controls that
overlap or are too small, and controls without a visible focus.
`--language es` or `fr` picks a language, and `--screenshots FOLDER` saves pictures.

## Bugs and diagnostics

Sign in as an editor and open **Bugs** between **Preferences** and **Help**.
Check the catalog format, folder permissions, reload status, script count and
template availability. The page checks up to 100 linked posters and 50 templates.
Reproduce a problem, then choose **Refresh**, **Errors only** or **Download log**.
Sort by newest or slowest and use **Search log** to narrow the visible rows.
The download respects **Errors only**. Search text stays in the browser and
does not narrow the download. Automatic refresh checks every ten seconds
while the tab is visible.
The server keeps the latest 250 requests in memory across sessions until restart.
Entries include UTC time, route pattern, status, response timing and available
exception type and code location. They omit request values and exception messages.

## Preferences, Help and updates

See [Web preferences](web-preferences.md) for a section-by-section guide.
Use **Screen profiles** to override layout and rows on phones and tablets.
**Transfer settings** downloads a display backup and shows differences before
restoring it. **Refresh automatically** also controls [job notifications](web-preferences.md#follow-long-jobs).
Editors can set [picture defaults](web-picture-settings.md) by source or open
the [search-site editor](web-search-sites.md) under **Shared settings**.

Open **Preferences → Theme** and choose **Automatic** to follow your device,
or select **Light** or **Dark**. **Workspace** offers the same choice.
Under **Accessibility**, adjust text size, contrast, link underlining and
animation. Changes apply immediately across tabs on the same origin.
**Refresh automatically** sets separate defaults for job progress (on)
and the Bugs log (off). You can change either on its own page.

These controls use local storage. **Use the standard settings** resets the
form, navigation, theme, accessibility, screen profiles, touch controls, alerts and refresh choices. For editors it also clears the picture-processing defaults. Named workspaces
and remembered task choices stay intact. **Reset accessibility settings**
resets just those controls. See the [preferences comparison](web-preferences-audit.md)
for catalog defaults, shared editor settings and browser storage.

**Preferences** sets the layout, rows, sorting, groups, table columns and widths that the
catalog page starts with, and the language of every page and report. The
settings stay in a cookie in this browser for a year and need no account. **Displayed title**
chooses the title to show and what to do with articles such as The. It never changes a movie. Display
choices made on the catalog page take priority.

**Help** lists where the common tasks are and links the full guides. **About**
shows the version. Signed-in editors can choose **Check for updates** there, which
asks GitHub for the newest release. Update on the computer that runs the server.

If the server needs a proxy to reach the internet, start it with
`amc-web --proxy http://SERVER:PORT` or set `AMC_PYTHON_PROXY`. See
[Proxy](cli.md#proxy) for the choices and the password. Visitors cannot see or change it.

## Printable reports

Open **Print reports** from the catalog. Choose Catalog, Loans or Details,
then English, Spanish or French. The report starts with the whole catalog.
Under **Movies**, choose checked movies, the filter you came from, or movies by
number. Choose up to 64 sort fields if needed, each with its own direction. Landscape changes the print orientation. Use the
preview toolbar to fit the page or width, show two sheets side by side,
set zoom from 25% to 400%, or download HTML or RTF. Page Up and Page Down
move by one sheet or one pair in two-page mode. Home and End
jump to the first and last sheets. Print or save a PDF through the browser. The browser’s
print settings can change page breaks.

The live sample uses up to four movies. Set column labels, relative widths
and alignment, then choose an accent color, running header and footer, and
page numbers. Open the full preview to check all movies and page breaks.
Return to the designer to adjust the same settings or save a preset.

## Pictures in other folders

A catalog can link to a picture anywhere on the computer. The web server shows a linked
picture only when the file is inside the catalog folder. Links on the disk and `..` are followed
first. This keeps other pictures on the server private.

If your pictures are in another folder, the person who runs the server can allow it:

```console
amc-web movies.json --picture-folder /srv/covers --picture-folder "/srv/more covers"
```

The `AMC_WEB_PICTURE_FOLDERS` environment variable adds more folders. Separate them with `:`, or
with `;` on Windows. The server does not start if a folder is missing. Nobody can change
the folders in the browser.

The start message, **Manage catalog** and the movie page tell editors about pictures that are
not shown. Readers only see that there is no picture. The desktop program shows all pictures as
before. `--media-root` does not allow pictures by itself.

## What each person can see

| | Guest | Reader | Editor |
| --- | --- | --- | --- |
| Movies, search, statistics, reports | Yes, but not with `--private` | Yes | Yes |
| Borrowers and loan history | Yes, but not with `--private` | Yes | Yes |
| Comments, custom fields, the **File path** field | Yes, but not with `--private` | Yes | Yes |
| Folders of pictures and media files | No | No | Yes |
| Email address of the owner | No | No | Yes |
| Archives, defaults and other data of AMC Python | No | No | Yes |
| Reasons for a file that cannot be read | No | No | Yes |
| Changes, imports, exports, backups, scripts | No | No | Yes |

A guest is anyone who can reach the server. If borrowers, comments or paths in **File path** must
stay private, use `--private`. There is no setting that hides single fields. For an open
list, make a copy of the catalog without those values.

A picture link outside the catalog folder shows only its file name to readers. A search
cannot find a hidden value. Programs with the editor secret see the same as editors.

Pages and pictures of a server with an editor secret are never stored by the browser. Files
that somebody has downloaded or printed stay on that computer after you sign out.

## Private catalogs and reader accounts

Stop any previous server on this port. Keep the editor secret from
[Enable browser editing](#enable-browser-editing) in the same shell.
Add `--private` to require
sign-in for catalog pages, images and API reads. To grant read-only access,
set `AMC_WEB_READERS` to a JSON object mapping account names to distinct
random secrets. Give each person only their own secret. For example,
generate a reader account in PowerShell with the following command.

```powershell
$env:AMC_WEB_READERS = (python -c "import json,secrets; print(json.dumps(dict(Pat=secrets.token_urlsafe(32))))")
amc-web movies.json --host 127.0.0.1 --private
```

Before launching, retrieve Pat's secret privately with
`($env:AMC_WEB_READERS | ConvertFrom-Json).Pat`. Sign in with the account
secret. Readers see the full browsing data,
including loan details. Only the editor can change the catalog. API clients
can use the editor bearer token. A reader secret cannot authorize API writes.
Sign out ends this session. **Sign out all browsers** ends all sessions.
The server keeps up to 1,024 sessions in memory, and 256 for each account. A restart ends them all.

To stop one reader at once, open **Manage catalog → Reader accounts** and choose **Block
reader**. This ends the sessions of that person and refuses the secret until the server
restarts. Then remove the account from `AMC_WEB_READERS`, or change its secret there.

After ten wrong secrets in five minutes, more attempts from the same address wait a second. If
several wait already, the answer is **Too many attempts**. Other addresses do not wait, and a
browser that signed in before does not wait for the mistakes of others. Behind a proxy, the server
uses the last address in `X-Forwarded-For`.

Use HTTPS and secure cookies when proxying remote access. See
[Behind a proxy](deployment.md#behind-a-proxy).

## Synchronize two copies

For copies on your computer, open **Catalog sync → Sync uploaded copies**.
Upload the other working copy and their common ancestor in AMC or JSON format.
The open catalog supplies the local side. The three files must share persistent
movie IDs assigned before editing the copies separately.

Review the proposed changes. Conflicts default to **Skip**. Choose the side to
keep for each conflict you want to settle. **Download synchronized copies** saves
a ZIP containing `local`, `other` and the updated `common` catalog. Keep the new
common copy for the next comparison. This download leaves the server catalog
unchanged. Linked pictures keep their paths and must travel separately.
Uploads share the 32 MiB request limit. The review expires after ten minutes
or a catalog change. Review differences in pages of 100. Filters retain choices made on other pages.

For files on the server, use the path fields on the same page. Applying this
review updates both working files in place and creates backups.

Use **Prepare catalog for sync** (`/manage/sync-start`) to assign persistent IDs and create the
common base copy (and optionally a second working copy). Then use **Catalog sync**
(`/manage/sync`) to compare the two working copies, review differences row by row, and apply
your choices. The desktop **Tools → Three-Way Sync…** and `amc sync` on the
[command line](cli.md#synchronize-two-copies) offer the same workflow.

## Install and share

Open the catalog over HTTPS and use the browser’s Install or Add to Home
Screen action where available. The app opens at the catalog root. Its
service worker forwards requests to the network without an offline cache.

To show **Phone QR**, add `--share-origin https://catalog.example.com` to the
server command, substituting your public HTTPS origin. The QR image is
generated locally. It contains only the supplied origin. Paths, usernames,
passwords, queries and fragments are rejected. Anyone with the URL can
reach the server. Enable private access to require sign-in.


## Barcode search and offline copies

On a secure connection in a browser with BarcodeDetector support, choose **Scan barcode**
and take a picture of a product code. The browser reads the image locally and fills
in the search box. Check the digits and choose **Apply filters** to search the
**Media label** field. You can also enter the number manually and select that
field under **More filters**. Store product codes as media labels to use this search.

On servers without authentication, **Download offline catalog** saves a standalone
HTML file with all public movie numbers, titles, years, directors, categories,
media labels and descriptions. Open the file locally and use the browser’s Find
command. The copy contains no scripts or linked resources. It stays on the device
until you delete it. Download a fresh copy for updates. Enabling authentication
disables new downloads and cannot revoke files already saved.

## Repair, import, debug and print

- In **Catalog health check**, choose a replacement file to embed, enter a link
  within an allowed picture folder, or clear a missing picture. Refresh the scan
  after other catalog changes.
- In media import, select **Use matching pictures as Extras instead of covers**.
  AVI headers and companion DVD IFO and Blu-ray CLPI files can supply track details.
  Channel counts are omitted when disc metadata gives only a general multichannel flag.
- Open **Syntax colors** beside a script or template for a live, numbered view.
  On script preview, choose **Pause at script messages** or **Step through statements**.
  Step pauses at the next statement. Continue runs on without further stepping.
  Add line numbers under Breakpoints or set a one-time destination with Run to line.
  Watches show scalar variables at a paused statement. Function calls and sensitive
  names are excluded. Run to cursor uses saved source. For long scripts above
  250,000 characters, the editor switches to plain text.
- **After adding a movie** can open Script Manager or opt into one automatic
  preview of the last script used in this session. For a named script, open
  **After adding a movie → Configure automatic preview** in Script Manager.
  Then choose **Preview configured script** in Preferences. Public parameters
  and options stay in this session. Sensitive parameters require manual entry.
  Applying changes always requires confirmation.
- The import preview sorts and sizes columns independently of source order.
  Filter uploaded movies with a search expression. Change the selected rows
  and preview again for merges without strict duplicate rejection. Above 500 movies, JavaScript provides pages of 100.
  Reload an upload by choosing the file again, or rescan a media folder.
- Copy and paste Extra pictures in the same tab on LAN HTTP. The source must
  remain available until paste. Review or cancel before saving. Direct uploads
  have separate movie and Extra size and JPEG settings.
- **Print reports** offers table, compact and movie card layouts with paper,
  orientation and margin settings. The RTF download can include poster thumbnails.
