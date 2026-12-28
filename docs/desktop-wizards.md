# Desktop imports, scripts and catalog contacts

## Assign CSV columns

1. Open **File → Import Catalog** and choose a CSV file. Keep **The first row holds the headings** enabled when the file has column names.
2. **Assign fields by heading** uses the recognized field names, aliases and catalog custom fields. Turn it off to start with unassigned columns. The app remembers this choice for the next file. Without headings, columns are numbered and automatic assignment is disabled.
3. In the review, open **Columns**. Choose **Clear assignments** to start over or **Assign fields by heading** to restore the detected map. A matching saved map is also available for reuse. Focus a column and press Delete to ignore it. Right-click its field or press Shift+F10 for **Do not import this field**.
4. Choose **Apply** to reread the source with the new mapping. This resets the row checks. Verify the review before choosing **Import**. The import action is disabled when all assignments are blank.

## Change only existing movie checks

Choose **Match by** and verify the movie numbers in **Matches**. Right-click the review table or press Shift+F10. **Check existing movies** (Ctrl+E) adds matched rows to the checked set. **Uncheck existing movies** (Ctrl+Shift+E) removes those rows. Both commands keep the checks on unmatched movies, even if the table has been sorted.

Use **Existing only** or **New only** when you want to replace the entire selection. The same row controls work in the [database import review](desktop-import.md).

## Follow a media import

The media import progress bar shows the file being inspected, completed count and percentage. Cancel, Escape or closing the progress window stops the import at the next checkpoint. A running file read can finish before the window responds. Cancelling during inspection leaves the catalog unchanged. The save phase cannot be cancelled.

## Edit a script

In **AMC Script Manager**, choose **Edit Script**. Click a line number to select that line. The editor highlights Pascal keywords, strings and comments in the visible area. Highlighting uses a bounded lookback, so a comment spanning many screens can temporarily appear as code. Script validation uses the full source.

Press Ctrl+S to validate and save your own script without closing the editor. Ctrl+Shift+S opens **Save As**. On macOS, Command works in place of Ctrl. The Save button saves and returns to the manager. Bundled scripts are protected and saved as user copies. A successful replacement keeps the previous file as an `.ifs.bak` backup. See the [debugger guide](desktop-debugger.md) for running a preview.

## Contact the catalog owner

**File → Catalog Properties** shows the file name, folder, size, format and owner information. **Write email** passes the address to the default mail application. **Open website** opens an HTTP or HTTPS address in the browser. Both use the current entry and leave the catalog unchanged. [XML encoding](desktop-import.md#export-a-separate-xml-catalog) applies to a separate export.
