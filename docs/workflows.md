# Collection workflows

Start with a [backup](gui.md#portable-collections-and-script-protection). Keep the original file
and pictures together until you have checked the restored collection.
The desktop saves after each confirmed edit.

## Prepare a collection for another screen

1. On the first device, choose a catalog layout, title sort and
   [natural ordering](web-natural-order.md). Save the preferences.
2. Set [phone and tablet overrides](web-preferences.md#set-up-a-phone-and-a-desktop).
   Download the display settings and restore them in the second browser.
3. For an import, set [picture limits](web-picture-settings.md) on the device
   doing the import. Leave movie covers at original size and apply a smaller
   limit to Extra images if desired. Review the preview before applying.
4. To change where a movie search goes for everyone, use the
   [search-site editor](web-search-sites.md). Preview the sample and save.
   On the second device, reopen a movie to check the links.

## Select the right movies before a bulk edit

| Interface | Select multiple movies | What persists |
| --- | --- | --- |
| Desktop | Focus the table or a thumbnail. Ctrl+A (Command+A on Mac) selects all filtered matches across pages. In a text box it selects text. | Space updates checked flags in the catalog. Compare the selected and checked counts in the status bar. |
| Web editor | **Select page** affects one page. With JavaScript, **Select all matches** covers up to 250 results. **Select none** clears the selection across pages. | Selection follows the same search in the current tab. Check or uncheck to save flags. |
| CLI | For exports that support scopes, use `--scope checked` to include only checked movies. | Desktop selections and browser filters do not carry into CLI commands. |

For a list to print, first review the **Checked** view for earlier selections.
[Web reports](web.md#printable-reports) start with the whole catalog even
when the table is filtered. Choose **Checked only** in the report.

## Lend movies and record viewings

Use **Loan Out** for selected movies. Enable **Include movies with the same
media label** only when lending the whole group. A conflict cancels the group.
Set the due date in **Tools → Smart Collections** after checkout. **Loan In**
clears the due date. Use [loan history export](cli.md#safety-sensitive-commands)
for a separate TSV record.

To record a repeat viewing, select the movie in **Smart Collections** and
log the date. This removes the movie from the watchlist. Keep a working
catalog backup for viewing history and other personal data before exporting
to another application.

## Restore a field without discarding later work

1. Open **Tools → Selective Rollback**. Enter 1 for the last change or 2
   for the previous one. Only the current session’s undo history is available.
2. Compare Current and Proposed. Fields changed since the selected operation
   are skipped if their current value differs from the result of that operation.
3. Select individual rows with Ctrl or Shift and confirm. Undo reverses the batch.

The comparison uses persistent IDs. Without IDs it requires the same movie
number and display title for rollback. Use ordinary Undo for added or removed
records and changes to loans, pictures, checked flags or supplementary data.
**View → Recently Edited** lists changes to movie records within this history.

**Tools → Sync from Catalog** reads a second AMC or JSON catalog. If both
have IDs, only matching IDs qualify. Otherwise the title bar warns that matching
uses movie numbers. In 0.8.2, uncertain pairs such as repeated titles
require confirmation. Cancel stops the batch. Compare again if the source
changes during review. Confirm that each pair describes the same movie before
choosing fields. The operation writes only to the open catalog. To propagate
changes back, reopen the other catalog and repeat the comparison. New rows,
extension data and file contents require separate import or migration.

**Tools → Clean Selection** accepts regular expressions. For example, find
`^([^,]+), (.+)$` and replace with `\2 \1` to change “Lee, Ang” to
“Ang Lee”. Inspect the preview. Save named `.cleanup` presets for repeated
tasks. Presets include the search and replacement text.

## Synchronize two copies

Use this when you change the same catalog in two places, such as on a desktop
and a laptop. A sync needs three files: both working copies, and the
**common copy**. The common copy is the catalog as it was before both copies
changed. Without it, nobody can tell a new movie from a deleted one.

**The first time**

1. Open the catalog and choose **Tools → Three-Way Sync… → Prepare Copies…**
2. Save the common copy, then the second working copy. Every movie gets a
   persistent ID first. Existing files are never replaced.
3. Take the second copy to the other computer. Copy the picture folder as well.
   Do not change the common copy.

**To synchronize**

1. Bring both working copies and the common copy together on one computer.
   Close them in other programs.
2. Open one copy and choose **Tools → Three-Way Sync…** Choose the other copy
   and the common copy, then **Compare**. Nothing is written yet.
3. Choose what happens with each row. Nothing is chosen for you.
   **Choose All One-Sided Changes** takes every change that only one copy has.
4. Choose **Synchronize…**, read the summary, and confirm.
5. Choose **Save Common Copy**. The next sync starts from it.

| Row | What you can choose |
| --- | --- |
| Changed in both | The value of this copy or of the other copy. Extras can also be combined. |
| Changed in one copy | Copy the value to the other copy. |
| Can be combined | Viewings, borrower names and locked fields of both copies. |
| Deletion conflict | One copy deleted the movie, and the other copy changed it or lent it. Keep it in both, or delete it in both. |
| Deleted in one copy | Delete it in both, or keep it in both. |
| New in one copy | Copy the movie to the other copy. |

**Deleted or changed.** Select a deletion conflict to see what changed since the
common copy. A movie that you keep comes back with the same persistent ID and
all its fields, custom fields, Extras, pictures, loans and history. A movie on
loan has a warning. A choice for many rows never deletes it. It needs an answer
of its own.

**Movie numbers.** Movies are matched by persistent ID, not by number. A new
movie keeps its number when that number is free. Otherwise it gets the next one,
and the summary says so.

**Pairs.** Movies that were added to both copies by hand have different IDs. The
**Pairs** page suggests movies with the same title and year, or the same web
address. Pair them there, or choose **Pair Movies…** One movie can be in one
pair only, and **Separate Pair** takes it apart. Choose **Combine** in the “Same
movie” row to give the pair one ID, so that the next sync knows it.

**What is compared.** All movie fields, loans, color tags, pictures, Extras,
custom fields and their settings, extra values, viewings, favorites, lists and
collection details. For the catalog: its owner, address, site and description,
default values, borrower names, locked fields, loan history and the archive of
merged movies. The **Not compared** page lists the rest: movie numbers and order,
table columns, dismissed duplicates, and pictures on disk that have the same
link in both copies.

**Pictures.** A stored picture is copied with the movie. A linked picture inside
the catalog folder is copied to the same place beside the other catalog. If
another file is there, the copy gets a new name. Links to other folders are
copied without the file, and the summary counts them.

**AMC and JSON files.** Any combination works. An AMC file holds Western European
letters only, ratings with one decimal, and no extra values. The summary lists
such choices before anything is written. Leave them out, or save that copy as
JSON first.

**If something goes wrong**

- Both files get a verified backup in `.amc-backups` before a file changes.
- A file that changed after the comparison stops the sync. Compare again.
- If the second file cannot be written, the first one is put back. If that is
  not possible, the message names the backup and the command to restore it.
- If the computer stops between the two files, both are still complete. Compare
  again and repeat the sync.
- **Undo This Sync** puts both files and the common copy back. Later, use
  **File → Restore** with the backups that the last window showed. The Undo list
  of the open catalog starts again after a sync.

The [command line](cli.md#synchronize-two-copies) can do the same.

## Manage copies and personal information

Select a movie and open **Tools → Collection Insights → Edit selected movie**.
Use the same Edition name for a physical copy and a digital copy. Set Copy
type, Shelf, Box and Box set independently. Saving enables persistent IDs.
Store alternate titles as `en=Title; fr=Titre`. Enter a personal review here
and edit the personal rating in the movie editor.

Give each numbered installment the same Franchise. Missing installments
lists gaps from 1 through the highest number present. It cannot infer future
releases. Select Actors or Director to see a filmography, or Country or Decade
to compare counts. Double-click a group to see the movies. Clear filters to
return. Counts include separate copies. Names split at commas or semicolons.

Enter purchases with an ISO date such as 2026-12-17, a seller and the price
paid. Value is your own estimate. Use a decimal point and a three-letter
currency code. The report totals currencies separately. Personal details travel
with your working catalog and archive. Check copies before sharing them.

Choose **Movie → Choose Player** to select a trusted executable or restore the
system default. **Export Artwork** copies the original encoded picture.
Choose a matching filename extension. Export NFO writes movie metadata.

## Personalize the desktop

- **View → Customize Workspace** changes the theme, maps seven function keys
  and builds the Quick Commands menu. Select fields in Overview and drag
  them into the order you want.
- Drag movie table headings to reorder columns. Use Grid Settings for poster
  size. Table and Thumbnails hide the details pane. Details restores it.
- Enable **Preferences → Remember searches,
  selection and layout per catalog** to keep separate views for eight catalog
  paths. On switching or closing, AMC stores the search, filters, selected
  movies (up to 1,000), details tab, pane split, layout and scroll
  position in your local preferences. A new path starts unfiltered. Keep
  this off on a shared profile if search terms or paths are private.
  Turning it off deletes the saved views. Search history has its own clear
  command.
- With persistent IDs, selection and focus follow the same movies after
  renumbering. If any selected movie is missing or filtered out when you
  reopen a view, the whole saved selection clears. Without IDs, AMC uses
  file revision information to restore a selection only on an unchanged
  file. Older preferences without this information reopen unselected.
  Moving a file to a new path starts a separate view. Before editing a
  batch, check the selected rows and the preview count.
- **View → Reset catalog layout** returns to Details, the first tab and
  an even split. It leaves the search, selected rows, column settings and
  catalog contents alone.
- Save and load named `.workspace` files for layouts and CSV presets. After
  a successful CSV preview the separator and encoding become defaults.
  Workspaces omit player paths, catalog names and search history.
- Select Spanish or French in Preferences and restart. Menus, windows and common
  error messages are translated. Rare technical messages stay in English. Catalog
  field keys stay unchanged.

## Import from another application

On the desktop, use **File → Import DVD Profiler, GCstar or NFO**, **Import Catalog** or
**Import Jellyfin**. On the web, use **Manage catalog → Import**. On the command line, use
`import` or `import-jellyfin`. The source file never changes.

Every import has a review before anything is saved, and one Undo removes it. The command line
saves at once, so add `--preview` to look first. `import-jellyfin` previews unless you add
`--apply`. A failed import changes nothing and leaves no files.

Choose **Keep both** to give incoming movies new numbers. Files from other programs can have
32 MiB.

| Source | What is read |
| --- | --- |
| DVD Profiler XML | Titles, year, date, runtime, countries, genres, rating system, people with roles, formats, sound, subtitles, discs, box sets, loans, reviews, notes and cover pictures beside the file |
| GCstar `.gcs` and XML | Films and TV series: titles, people with roles, year, runtime, rating, formats, sound, subtitles, loans, dates and pictures. Other GCstar collections, such as books, are refused |
| Kodi NFO | Movies, series, episodes and the single-file library export: titles, people with roles, ratings, dates, set, stream details and local artwork |
| CSV | Files of Excel, LibreOffice, Letterboxd, IMDb lists, Movie Collector and similar programs. See below |
| Jellyfin | Movies of one server: titles, people, year, runtime, genres, rating, overview, dates, sound, subtitles and, if you ask, posters |

### Notes in the review

The review lists what is special about a file under **Notes about this file**. Read them first.

- **Kept as extra values** names values that have no movie field, such as a tagline or a price.
  The file keeps them. Use **Movie → Extra Values** to read and copy them, or to make a custom
  field of one. Add a custom field with the same name before the import to fill it at once.
- An AMC catalog has no place for extra values. There they become lines in the comments of new
  and replaced movies.
- **Not imported** names what is left out, such as the birth years of actors.
- A value that cannot be read, such as a runtime of "long", is kept as an extra value too.
- Pictures that were not found keep their link. Web addresses of pictures are kept as extra
  values. AMC Python does not download them.
- An AMC catalog holds Western European letters only. Other letters stop the import. Leave those
  movies out, or save the catalog as JSON first.

Updates of existing movies change only the fields you choose. They do not add extra values and
never change loans. Dates of loans are kept as extra values, not as loan history. Every disc
of a DVD Profiler entry stays in one movie. A box and each movie in it become separate movies.

### CSV files from other programs

The encoding, the separator and the date order are recognized. You can change them. Common
English, German, French, Spanish and Italian headings are matched to fields, and the notes name
them. **Columns** in the review changes the choice. Ratings out of 5 or 100 are changed to a
scale of 10. Runtimes such as `1h 42min` and `1:42` become minutes. In dates such as
`03/04/2020`, choose whether the day or the month comes first if the file does not show it.

### Text encoding, reload and matching

If accents look wrong, choose **Text encoding** in the desktop review. **Reload** reads the file
again after you change it. **Match by** can use any field, including custom fields.

### Jellyfin

Enter the HTTPS address of your server and an API key. The key is sent only to that address, is
not saved, and never follows a redirect. A server with a certificate that your computer does
not trust is refused. If a page fails or the answer stops, nothing is imported. This import is not
on the web, because the web server would have to connect to an address from a browser.

### Limits

These readers were tested with invented files and a simulated Jellyfin server. That does not
prove that every real export works. Test yours with a copy of your catalog. Imports from
a database, and from a whole folder of NFO files at once, are not possible.

## Browser installation and remaining checks

See [web installation](web.md#install-and-share). The browser requires a
connection. Test the HTTPS origin before sharing it with other users.

Automated tests cover native and JSON field changes, renumbering, interrupted
saves, archive restoration, role restrictions, localized startup and workspace
selection. Hardware Narrator and VoiceOver, per-monitor scaling, physical
Mac and Windows migration, and live Jellyfin testing remain open. The
[interface checklist](upstream/interface-checklist.tsv) also includes
upstream features outside these milestones.
