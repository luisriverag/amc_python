# Desktop imports, scripts and catalog contacts

## Choose the source format

Use **File → Import wizard** or the **Import** toolbar button. Select CSV,
Ant Movie Catalog, Database, DVD Profiler, GCstar, Media files or Kodi NFO.
For a file, choose **Browse**. You can switch formats and come back to a
file you picked while the wizard stays open. Press **Next**, press Enter in
the list or double-click the format to continue. Database and Media files
open their own source controls. **File → Import Catalog** still opens the
file picker directly. Review rows before accepting an import.

## Check the source and destination

The arrow below the import choices shows the selected source and the open
catalog. In **Export options**, the same row shows the open catalog and the
chosen destination, including a warning for an existing file. Format tabs
show the expected extension until you pick a name. The movie scope counts
use the same order as **Manage Pictures**. There, changing the action or
scope updates the row with the operation or copy folder. Check **Preview**
or **Review names** before applying any changes.

## Assign CSV columns

1. Open **File → Import Catalog** and choose a CSV file. Keep **The first row holds the headings** enabled when the file has column names.
2. **Assign fields by heading** uses the recognized field names, aliases and catalog custom fields. Turn it off to start with unassigned columns. The app remembers this choice for the next file. Without headings, columns are numbered and automatic assignment is disabled.
3. If text looks garbled or columns run together, adjust the encoding or separator and choose **Read again**. Check the assignments again if the headings change.
4. Choose **CSV import** to change the source with **Browse** or adjust quoting, line breaks, Extra separators, date order and headings. Switch to **CSV Columns** for the full mapping grid. **Cancel** returns to the review unchanged. Changing whether the file has headings or whether to assign automatically rebuilds assignments when you apply.
5. For mapping alone, open **Columns**. Choose **Clear assignments** to start over or **Assign fields by heading** to restore the detected map. A matching saved map is also available for reuse. Focus a column and press Delete to ignore it. Right-click its field or press Shift+F10 for **Do not import this field**.
6. Choose **Apply** to reread the source with the new mapping. This resets the row checks. Verify the review before choosing **Import**. The import action is disabled when all assignments are blank.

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

## Reload and review rows

Press F5 in a file review to read the source again. This resets the row checks.
Enable **Auto size columns** to fit the headings and current values after
each reload or match change. Turn it off to restore the starting widths.
The next review remembers the setting from your last import.

For CSV and database rows, choose a source heading and destination above
the table. **Assign field** rereads the data with that mapping. Check the
rows again before importing. **Saved column maps** in the review lets you
apply, save, rename or delete mappings. **Columns** opens the full grid.

**Allow duplicates** keeps both movies and renumbers incoming conflicts.
Clear it to skip matches. Update policies disable this switch.
Right-click the table for **Skip incoming duplicates** or **Keep both
(renumber incoming)**. The latter keeps unique movie numbers. Use **Matching
movies** for replacement or selective updates. **Help** or F1 explains the review.

## Inspect a database query

In **File → Import Database**, choose the source, table, columns and filters.
The live **FROM** and **WHERE** boxes show the table and filters as you edit.
Choose **Edit inline** or double-click either box to edit the query in this
window. **Edit query** opens the same controls in a separate dialog. Select
the columns to return and specify a listed table.
Use **Insert field** to quote a column name in **WHERE**. Enter up to three comparisons,
using either AND or OR. For example, enter `year >= 1980 AND title CONTAINS 'Alien'`.
Use double quotes or Access brackets around column names with spaces.
Double a single quote inside text. **FROM** accepts a listed name with or
without brackets. A table alias lets you paste a qualified condition. For
example, enter `[Film List] AS films` in **FROM** and
`films.[Release Year] BETWEEN 1970 AND 1980 AND films.title LIKE '*Ali*'` in
**WHERE**. A range includes both endpoints and uses two of the three
comparisons. Combine it with AND only. Table and field names match regardless
of case when unambiguous. LIKE supports literal substrings between asterisks.

Access query designer conditions may include parentheses and double-quoted
text. Double the quote inside a string to escape it. For example,
`([Genre] IN ("Drama", "Comedy"))` becomes two equalities joined by OR.
Use `[Genre] NOT IN ("Drama", "Comedy")` to exclude both values. This
uses two inequalities joined by AND. Use `[Year] NOT BETWEEN 1970 AND 1980`
for years strictly below 1970 or above 1980. Add `OR [Year] IS NULL` to
include missing years. A list can use up to three values, subject to the
same three-comparison limit.
Nested groups must still use a single connector. Dates such as `#1/2/2003#`
(month/day/year) and `#2003-01-02#` become the text `2003-01-02`.
Use a quoted timestamp for columns that include a time.

For Access files, select **Numeric column** to compare and sort one field
as decimal numbers. For example, `[Rating] > 2` then includes `010` and
retains those leading zeros during import. Leave the selector blank for
text comparisons. The entire chosen column must contain numbers or database
nulls. Use an optional sign, digits and an optional decimal point followed by
digits, up to 128 characters. An empty string is invalid. **Run query** checks
all rows, including rows outside a limit. **Clear filters** resets the
selection and **Remember query** saves it.

Choose a **Sort order** field and direction and optionally set
**Row limit** from 1 to 50,000. **Preview SQL** checks the draft without running it
or changing the saved controls. In the inline editor F5 previews the draft,
**Apply** updates the controls and **Run query** or Ctrl+Enter validates the
draft and opens the row review. Escape discards the draft. The app binds
values as parameters.
Joins, expressions and arbitrary SQL are unavailable. **Preview SQL** shows a read-only query with placeholders for filter values
and limits. PostgreSQL uses a source alias and a placeholder schema in this
preview. **Clear filters** resets the conditions, sort and limit while keeping
your columns. Outside the editor Ctrl+Enter runs the query and F5 reloads the table definitions.
Use **Remember query** on the main import panel to save one validated query.
This replaces the previous one after confirmation. The table, selected columns,
filters, ordering and limit are stored in desktop preferences. **Filter values
are plain text**. Avoid saving confidential filters. The saved source identifier
is a digest of the local path or configured alias. Reloading or opening that
source restores the controls after checking the current schema. Nothing runs
until you choose **Run query**. The restored controls show the underlying table
and individual comparisons. **Forget query** removes the saved settings while
leaving the current controls intact.

The [database guide](desktop-import.md) explains how to approve sources.

## Review a media folder before importing

In **File → Import Media**, press F5 to list files matching the current folder
and extension choices. Use Ctrl or Shift to select a subset. Reloading scans
the folder again and selects all matches. For individually chosen files,
Reload shows that same list. **Import** in the list inspects only the selection.
Cancel returns to the choices. **Import** in the main dialog still imports all
matches directly.

Set **Pictures** to link or store the cover. **Extra pictures** can
independently link, copy or store the same artwork as an Extra. Choosing
both imports the image twice. Leave Extra pictures on Automatic for just
a cover. To import only an Extra, turn off covers or select **Use matching
pictures as Extras instead of covers**. With that box checked, Automatic
uses the cover storage mode.

## Catalog properties

In **File → Catalog Properties**, Ctrl+Enter in the Email or Website field
opens the corresponding contact link. **Export saved XML** writes the saved
catalog to a separate file. **Export draft XML** includes the current
property edits in that copy while leaving the catalog untouched. **Save**
applies the edits and stores a changed XML encoding in this working catalog.
Successful copies from this dialog remember the last encoding as a fallback
for catalogs without a saved choice. The original catalog retains its format.
