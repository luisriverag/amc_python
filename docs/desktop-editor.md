# Edit a movie on the desktop

Choose **Edit** or double-click a movie. The title stays above the editor
as you scroll. The number beside **Previous** and **Next** identifies the
record and the counter shows its position in the current results.

- **Go to section** navigates the form. **Find a field** (Ctrl+F, or
  Command+F on macOS) locates an input by name. Press F1 for the current field.
- **Ctrl+Page Up** and **Ctrl+Page Down** follow the same filtered order
  as **Previous** and **Next**. With unsaved changes you can save, discard
  or stay on the current record. Enter in a multiline field adds a line.
- Beside the URL, **Choose Linked File…** inserts a relative link for files
  under the catalog directory and an absolute path elsewhere. **Open Folder**
  opens the containing folder of an existing local link, selecting the file
  on macOS. A web address cannot open a folder. The URL and the media
  **File Path** remain independent. Choose **Save** to keep changes.

## List and details

In **Preferences**, focus the category list and type a letter to cycle
through matching names. **Ctrl+Page Up** and **Ctrl+Page Down** change
categories from inside a page.

- Open **Movie list** to choose a toolbar icon theme. Turn on **List and
  details side by side at startup** and reopen the app to place the list
  to the left of the details. Drag the divider to adjust the split.
  **Stretch List** hides the details and restores the split when toggled
  again. Clear **Stretch the list in thumbnail view** to see details
  alongside thumbnails.
- Turn on **Refresh the row while editing** to preview title, year,
  director, borrower and check mark changes in the list. Cancel restores
  the saved row. Filtering and sorting wait until Save.
- In **General**, showing ratings without decimals hides the fractional
  part of both ratings in details and the editor. Editing other fields
  preserves the original rating precision.

## Arrange custom fields

Choose **Custom Fields → Arrange fields**. The editor previews the layout
without replacing your inputs or changing the AMC field definitions.

1. Drag a field to another position in the list or use **Move up** and
   **Move down** (Alt+Up and Alt+Down). With the field list focused,
   Alt+Left and Alt+Right adjust width. Ctrl+Up and Ctrl+Down adjust
   the height of multiline fields. Changes appear in the preview.
2. Choose one to four columns. The grid reduces the number when space
   is tight. **Start new row** starts a line. **Full width** reserves it
   for just that field.
3. Choose a width in characters or **Automatic** to stretch across the
   available space. For multiline text choose a height in lines or **Fit
   text** to expand with the contents up to 20 lines. Use **Fit all widths**
   or **Fit all heights** to restore automatic sizing in one direction while
   keeping the other dimension, field order and column count.
4. Choose **Apply** to remember the layout for catalogs with matching
   field tags and types. **Cancel** restores the starting layout.

Enter a name and choose **Save layout** to keep a separate preset. Select
the name and choose **Load layout** to preview it. **Delete layout** removes
a named preset after confirmation. Named changes take effect immediately.
**Reset layout** restores the original field order and a single column.
Choose **Apply** to keep that reset. Presets and active layouts live in
desktop preferences. The catalog retains its original AMC pixel coordinates.

## If another editor saved first

For compatible changes on an existing movie, **Compare fields** shows the
fields you edited alongside the latest values on disk. Check the movie
number and title, especially in catalogs without persistent IDs. Use Ctrl
to select several rows, or Ctrl+A for all. The lower panes show the full
values of the focused row.

**Review selected edits** reloads the catalog, clears Undo history and
opens an unsaved draft containing the selected values. Other fields use the
newest saved values. Check that draft and choose **Save**. If the file
changes again during comparison, the review stops and your draft stays open.

**Cancel** keeps editing the original draft. **Save As** keeps that version
of the catalog in another file. For incompatible changes such as a removed
movie, a different field schema or a new poster, the editor keeps the
original draft and offers to save a separate copy.


## Set up the movie list

In **Preferences → Movie list**, choose whether the Checked column is visible.
Hiding it keeps your check marks. **Text limit per cell** shortens long text in
the list with an ellipsis. Use 0 for the complete text. The editor and catalog
retain the entire value. Stretch the columns across the window or distribute
spare space between thumbnails while retaining the chosen image size.

In **Group Options**, ordinary list cleanup keeps Roman numerals so people
with the same name can be distinguished. **Remove all parentheses, including
Roman numerals** also removes those suffixes. **Split lists after unclosed
Roman numerals** lets a malformed suffix such as `(II` end at the next separator.
