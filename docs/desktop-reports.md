# Desktop reports, sorting and statistics

## Browse report pages

In **File → Print Preview**, choose the scope, ordering and paper settings.
Use **Preview** or F5 to see the report in the application without saving a
file. The page counter shows your position and the number of preview pages.

| Action | Shortcut |
| --- | --- |
| Refresh the current report | F5 |
| First or last page | Ctrl+Home or Ctrl+End |
| Previous or next page | Page Up or Page Down |
| Zoom in or out | Ctrl+Page Up or Ctrl+Page Down |
| Return to report settings | Escape |

Choose **Full page**, **Two pages** or **Page width** to fit the preview to
the window. For a fixed zoom, enter a percentage from 25 to 400 and press
Enter. The plus and minus buttons adjust the zoom by ten percentage points.

Preview pagination estimates row heights from paper, margins, type size and
content. It respects requested group breaks. Wide columns and long descriptions
can wrap differently in the browser or on paper. Use **Save and Preview** and
check the browser's print preview before printing. Choose **Export to RTF**
in the viewer to save the complete report without losing your current page.

In the settings dialog press Ctrl+O to load a JSON layout or F4 to open the
designer. See [report design and layout exchange](desktop-workspace.md#design-and-exchange-reports)
for supported options and limits.

For an older report, choose **Load layout** and select a local `.frf` or
`.txt` file up to 4 MiB. Check the detected fields before replacing the
columns. Confirming clears their previous formatting. Only literal references
such as `[Year]` and `[Label:Year]` are recognized. Repeated fields appear
once. Layout geometry, scripts and formulas are skipped. The original
application is required for native FreeReport rendering.

## Choose a sort order

In **View → Sort Movies**, use **Choose fields…** to see available fields
beside your current sort. Double-click to add or remove a field. Move the
most important field to the top. **Descending** switches the selected field
between ascending (↑) and descending (↓). Apply once to return to the
sort rows and again to update the catalog view. The file order stays intact.

## Draw and export a chart

In **Statistics**, choose a field and select **Pie chart** to compare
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
