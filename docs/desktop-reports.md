# Desktop reports, sorting and statistics

## Browse report pages

In **File → Print Preview**, choose the scope, ordering and paper settings.
Turn on **Live preview** to replace the right-hand design controls with the
report pages. Use **Previous** and **Next** while keeping the template list
and scope in view. Changing the template, order, scope, artwork or paper
rebuilds the report. Leave this off for large catalogs if rendering is slow.
Turn it off again to return to the same design controls. This preview alone
does not save your sorting preferences or write any report files.

After opening the full preview or exporting a report, the next print window restores your
movie scope and up to three sort fields with their directions. Scope means
the current selection, checks or visible list, so check the counts again
when switching catalogs. Sort fields missing from the new catalog are skipped.
Use **Preview**, F5 or Ctrl+P to see the report in the application without
saving a file. The page counter shows your position and the number of preview
pages. Right-click the preview or press Shift+F10 for refresh, page fitting,
zoom and first or last page commands.

| Action | Shortcut |
| --- | --- |
| Refresh the current report | F5 |
| First or last page | Ctrl+Home or Ctrl+End |
| Previous or next page | Page Up or Page Down |
| Go to a page | Ctrl+G, page number, Enter |
| Open browser printing for the selected pages | Ctrl+P |
| Zoom in or out | Ctrl+Page Up or Ctrl+Page Down, or Ctrl+mouse wheel |
| Return to report settings | Escape |

Choose **Full page**, **Two pages** or **Page width** to fit the preview to
the window. For a fixed zoom, enter a percentage from 25 to 400 and press
Enter. The viewer reads the leading digits as AMC does, so `145.5 %`
starts at 145%. The plus and minus buttons adjust the zoom by ten percentage
points. Roll the mouse wheel over a sheet to scroll by one screen at a
time. In two-page view the sheet under the pointer scrolls independently.

To print part of the report, enter **From page** and **To page** in the viewer.
For nonconsecutive sheets, enable **Page list** and enter a list such as
`1, 3-5, 8`. As in FreeReport, each sheet appears once in report order.
An invalid entry stops the whole job. **Current page** selects the first
visible sheet. **All pages** restores the full range. Both buttons return
to the From and To controls. These settings apply to **Print…** and
**Save and Preview**. RTF export still includes the whole report.

Choose **Print…** or press
Ctrl+P in the viewer to open your browser’s print dialog. Confirm the printer,
preview and paper size there. Keep the viewer open until printing finishes.
Each print job has its own temporary HTML file. Closing the viewer removes these files. The browser may keep a
history entry or a cached copy. Use **Save and Preview** to keep an HTML
file or if your browser blocks automatic printing.

The file contains only the selected sheets, with the original page numbers
if enabled and a page break between sheets. The movie count still refers to
the entire report. **Refresh** resets the range to all sheets.

Preview pagination estimates row heights from paper, margins, type size and
content. It respects requested group breaks. Wide columns and long descriptions
can wrap differently in the browser or on paper. Use **Save and Preview** and
check the browser's print preview before printing. Choose **Export to RTF**
in the viewer to save the complete report without losing your current page.

## Select a report template

**Available templates** lists FreeReport `.frf` files alphabetically. The
window uses the **HTML templates** folder in **Preferences → Folders**, or
the catalog’s `Templates` folder, falling back to `Template`. The list reads
file names only. Choose a row to review the detected settings. Cancelling
recovery keeps the previous selection and design.

Choose **Load layout** or press Ctrl+O to open a template from another
directory. Opening a file twice selects the existing row. JSON layouts
opened or saved here also stay in the list until you close the dialog.
The title bar shows the selected path. **Reload** or Enter in the list scans
for additions and rereads the active layout, replacing unsaved edits.
Right-click the list or press Shift+F10 for **Refresh** and **Load layout**.

Press F4 to open the designer. See [report design and layout exchange](desktop-workspace.md#design-and-exchange-reports)
for supported options and limits.

For an older report, choose **Load layout** and select a local `.frf` or
`.txt` file up to 4 MiB. Check the detected fields before replacing the
columns. With recognized FreeReport 2.3 records, the confirmation lists
first-page paper size and orientation, a matching typeface and size, and
approximate column widths and alignments. Visible memo fields are ordered
top to bottom, then left to right. Confirmation replaces the previous
column formatting and applies the detected settings. All four margins must
agree and match one of the menu choices to replace the current margin.

When recovery detects a visible `[Picture]` object in a data band, the
confirmation offers to switch to **Details** and include artwork in HTML.
This includes the movie cover and Extra pictures. Uncheck **Include artwork
in Details reports** before saving if those images should stay private.
The report reads pictures from your catalog. It skips image bytes embedded in
the template.

The importer matches first-page bands by vertical position. It can recover a
literal report title, header, footer, `[PAGE#]` numbering, framed data cells
and column captions aligned with data fields. A group header with one field
such as `[Year]` can set grouping and page breaks. Check the preview before
saving the recovered design as a reusable JSON layout.

For text or unrecognized layouts, recovery searches for literal references
such as `[Year]` and `[Label:Year]`. Check the list carefully since this
fallback cannot distinguish hidden or unused fields. Up to 16 distinct
columns are imported. Scripts and formulas never run. Use the original
application to reproduce native FreeReport bands and object placement.

Press F4 to edit the sample. Choose a field and press **Add**, select it in
the list and use **Up** or **Down** to reorder. You can also drag a column or
press Ctrl+Up or Ctrl+Down. Double-click a column to
edit its heading, width and alignment. Edit the report heading, page
header or footer above the sample. Press Enter or leave the field to refresh
the preview. **Page numbers** toggles the footer counter.
Try different typefaces, sizes, grid lines, shading and grouping in the
sample. Set the paper size, margin and orientation in the same window and
check the page breaks after applying. Select **New page per group** to separate groups in the full preview.
**Apply** transfers these changes to the report settings. **Cancel** leaves them
unchanged.

## Use the original designer on Windows

F4 opens the built-in designer by default. For native FreeReport objects,
choose **Open in AMCReport…** there. To make the **Report designer** button
and F4 open the original designer directly, enable **Use AMCReport for F4
in this window** in Print Preview. Choose `AMCReport.exe` from your AMC
installation. The selection lasts until this window closes. Check the
program and template paths before confirming each launch. Only use trusted
programs and templates. The external program can execute template scripts.

AMCReport opens the selected `.frf` on disk, or starts in the templates folder
when no FreeReport file is selected. It receives custom field tags, the
English Help file when installed and an `AMCReport.ini` location beside the
AMC Python preferences. Movie records, the catalog file and unsaved design
changes stay in AMC Python. Save a separate copy in AMCReport to preserve
the original, then choose **Load layout** to review that copy in AMC Python.

## Choose a sort order

In **View → Sort Movies**, use **Choose fields…** to see available fields
beside your current sort. Double-click to add or remove a field. Move the
most important field to the top. **Descending** switches the selected field
between ascending (↑) and descending (↓). Apply once to return to the
sort rows and again to update the catalog view. The file order stays intact.

## Draw and export a chart

In **Statistics**, choose the movie scope under the category list. Selecting
a category reveals the chart toolbar directly above the graph. Chart type,
grouping, label and copy commands follow the graph as you resize the panes.
**General information** hides that toolbar and keeps the selected scope.

Choose **Star Vintage (IMDb rating by year)** and **Bars** for a stacked bar
per release year. Each bar spans 100% of that year's rated movies. Segment
widths show the share in each rating band. The number at the right is the
yearly total. Turn off
grouping for exact ratings. Hover over a segment to read its count or
choose **Automatic** to return to the heat map.

Select **Pie chart** to compare
categories. The largest categories get separate slices. Smaller ones can
share an Others slice. A movie with multiple categories may contribute
to several slices. Hover over a slice for its name and count. The table
below the chart retains the numerical breakdown.

**Show legend** controls category names and **Show labels** toggles value
annotations. These settings carry over to saved images and the next session.
**Copy Chart** copies a bitmap. **Copy SVG** copies vector source as text.
Use **Save As** for SVG, PNG, BMP, WMF or CSV. Windows also offers **Copy WMF**
for pasting a chart as an enhanced metafile into compatible applications.
WMF charts use vector objects when their labels fit Windows-1252. For other
labels the metafile embeds a bitmap. Choose SVG for scalable Unicode labels.
