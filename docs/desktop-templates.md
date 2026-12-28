# HTML templates on the desktop

## Edit and preview a layout

Choose **File → HTML Template Editor** with a movie selected. Use **Open** or
**Recent Templates** to load UTF-8 HTML. The left pane shows logical line
numbers. A wrapped line keeps its number. Click a number to select that line.
The standalone editor and both export tabs highlight HTML and AMC tags.
Tab stops are two columns apart. Enter copies the current indentation and
Backspace in leading spaces moves to the previous stop. Choose a tag and press **Insert Field**
to replace the selection or insert it at the cursor. Undo reverses this edit.

The right pane previews one movie with restricted markup and embedded
thumbnails. **Save and Preview** produces a printable document. Choose
**Export** for AMC HTML output from your current draft, including unsaved edits.
A layout containing `$$ITEM_BEGIN` opens on the full page tab. Other layouts
open on the individual pages tab. The editor keeps its original draft.

## Publish a catalog and movie pages

1. Open **Export HTML Template** and choose the destination catalog page.
2. On **Full catalog page**, click **New** for a loop over movies or **Load**
   to read the chosen template file. Repeat on **Individual movie pages** for
   one page per movie. Both tabs support unsaved source, field insertion, undo
   and **Save As**. Clear **Use edited source instead of file** to read the file
   directly at export time.
3. Choose the movie scope and order. The filename example previews a pattern
   such as `movie-{number:03d}.html`. Select `.html` or `.htm` beside the
   pattern. The blank choice inherits the main page extension. Choose a folder
   separately. Keep the two
   page types in the same folder for links that use just the file name.
4. Choose **Export selected** for the active template tab, **Export both**
   for both tabs or **Export** for the boxes checked on the left. The movie
   selection is independent of these buttons. An edited draft keeps the
   window open after export so that you can save the template separately.
5. Switch to **CSV**, **XML**, **SQL**, **JSON** or **AMC** at the top to
   export another format. Each tab starts with the HTML scope and sort order
   on first use, then keeps its own options. **Export…** asks for a destination
   for that tab. Both HTML drafts stay open. **Open separately…** opens the
   selected format in a separate options dialog.

Settings remember file paths and options. Draft text and the local-path
permission remain in this window. Only use trusted templates when opening
exported pages in a browser. HTML output can contain active markup.

| Tag | Result |
| --- | --- |
| `$$FILENAME` | Name of the open catalog |
| `$$FILEPATH` | Catalog name by default. Check **Include local catalog path in $$FILEPATH** to disclose the absolute path in the export preview and exported HTML. |
| `$$ITEM_FILEINDIV` | Movie page file name using the selected pattern. Print previews use `{number}.html`. |
| `$$ITEM_PICTUREFILENAME`, `$$ITEM_PICTUREFILENAME_NP` | Movie picture name or relative reference to the exported copy |
| `$$ITEM_EXTRA_PICFILENAME`, `$$ITEM_EXTRA_PICFILENAME_NP` | Extra picture reference inside an Extra loop |

Check **Copy pictures** and **Include Extra pictures** to publish embedded
artwork. A preview has no exported file name for an embedded image. The
filename variants share the same reference on disk.

## Picture file names

In **Export Pictures** or **Manage Pictures**, choose the prefix, movie and
Extra fields and separators. Set leading zeros independently for movie and
Extra numbers. Existing presets with a single padding setting keep its value
for both numbers until changed. These controls name artwork independently of
the HTML page pattern.

## Preview an export before writing files

In **Export HTML template**, open **Full catalog page** or **Individual movie
pages** and click **Preview** inside the tab. The first tab displays the
chosen movies in export order. The second shows the first movie in that
order. You can preview an unsaved draft before deciding whether to export
it. Close the preview to resume editing the same draft.

Preview uses restricted structural HTML. It omits scripts, external styles
and linked resources. The editor uses the catalog name by default.
**Include local catalog path in $$FILEPATH** applies to the current preview,
print and export. Opening another template in the editor clears this choice.
Verify the exported site separately for final styling.
**Help** and F1 give local instructions in both editors.

## Remember destinations and resize exported artwork

In **Preferences → Export**, choose HTML line breaks and picture copying,
SQL date format and whether each format opens after export. These update
the last used settings for HTML templates and SQL. Named presets keep
their own choices.

In **Export** or **Folders**, enable **Remember the last export filename**
to suggest the filename from the last successful catalog export. Folder
rules still choose the directory. Confirm the destination each time.
Disabling the setting clears the saved name when you save Preferences.

For individual HTML pages, a pattern such as `movie-{number:03d}` inherits
the main page extension. The picker offers `.htm`, `.html`, `.php`, `.asp`
and `.shtml`. A web server may execute code in the last three types,
including content drawn from movie fields. Each such export requires
confirmation. Use static HTML for untrusted catalogs or templates.

Choose **Copy pictures** and **Include Extra pictures** to set separate
maximum widths and heights for movies and Extras in pixels. Leave both
Extra limits blank to inherit the movie limits. If you enter one, the
other dimension follows the aspect ratio. The limits apply to exported
copies. The source pictures stay unchanged.
