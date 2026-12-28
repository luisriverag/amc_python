# HTML templates on the desktop

## Edit and preview a layout

Choose **File → HTML Template Editor** with a movie selected. Use **Open** or
**Recent Templates** to load UTF-8 HTML. The left pane shows logical line
numbers. A wrapped line keeps its number. Choose a tag and press **Insert Field**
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
   such as `movie-{number:03d}.html`. Choose a folder separately. Keep the two
   page types in the same folder for links that use just the file name.
4. Choose **Export selected** for the active template tab, **Export both**
   for both tabs or **Export** for the boxes checked on the left. The movie
   selection is independent of these buttons. An edited draft keeps the
   window open after export so that you can save the template separately.

Settings remember file paths and options. Draft text and the local-path
permission remain in this window. Only use trusted templates when opening
exported pages in a browser. HTML output can contain active markup.

| Tag | Result |
| --- | --- |
| `$$FILENAME` | Name of the open catalog |
| `$$FILEPATH` | Catalog name by default. Check **Include local catalog path in $$FILEPATH** to disclose the absolute path in exported HTML. |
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
