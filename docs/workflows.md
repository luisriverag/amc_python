# Collection workflows in 0.8.2

Start with a [backup](gui.md#portable-collections-and-script-protection). Keep the original file
and pictures together until you have checked the restored collection.
The desktop saves after each confirmed edit.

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
- On the 0.9.4 development build, enable **Preferences → Remember searches,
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
- Select Spanish or French in Preferences and restart. Menu, editor and
  dialog coverage has expanded. Some options, errors and generated text
  remain in English. Catalog field keys stay unchanged.

## Import from another application

Use **File → Import DVD Profiler, GCstar or NFO** or **Import Jellyfin**.
Review movie-number collisions before confirming. Choose Keep both to
renumber incoming movies. Files are limited to 32 MiB. Imports leave
the source unchanged and do not download artwork.

| Source | Direction and fields |
| --- | --- |
| DVD Profiler XML | Import DVD entries with titles, year, runtime, country, genres, classification, overview and UPC as media label |
| GCstar movie collection | Import item titles, director, country, year, numeric runtime, format and synopsis |
| Kodi movie NFO | Import titles, directors, actors, year, runtime, genres, plot and rating. Export omits actors |
| Jellyfin | Import movie names, original titles, release years, runtime, genres, overview and source ID |

For Jellyfin, enter the HTTPS address of a trusted server and a token for
that server. The desktop reads paginated [Items results](https://github.com/jellyfin/jellyfin/blob/master/Jellyfin.Api/Controllers/ItemsController.cs)
and keeps the token out of saved preferences. It follows no redirects. A
failed page aborts the preview. The adapter has been tested with simulated
responses. Verify against your server using a scratch catalog.

## Browser installation and remaining checks

See [web installation](web.md#install-and-share). The browser requires a
connection. Test the HTTPS origin before sharing it with other users.

Automated tests cover native and JSON field changes, renumbering, interrupted
saves, archive restoration, role restrictions, localized startup and workspace
selection. Hardware Narrator and VoiceOver, per-monitor scaling, physical
Mac and Windows migration, and live Jellyfin testing remain open. The
[interface checklist](upstream/interface-checklist.tsv) also includes
upstream features outside these milestones.
