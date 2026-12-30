# Edit a movie on the desktop

Choose **Edit** or double-click a movie. The title stays above the editor
as you scroll. The number beside **Previous** and **Next** identifies the
record and the counter shows its position in the current results.

- **Go to section** navigates the form. **Find a field** (Ctrl+F, or
  Command+F on macOS) locates an input by name. Ctrl+1 through Ctrl+9
  jump to the numbered sections in the menu. Press F1 for the current field.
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
categories from inside a page. Use **Find setting** (Ctrl+F) to search
labels across pages. Under **Network and scripts**, **Show password**
reveals a manually entered session password. Enable **Remember in system
keyring** and save with a user name to store it for this proxy host,
port and user. This requires an installed, supported system keyring.
Clear the option to stop consulting that entry. Delete saved passwords
in your system keyring manager. Preferences omit the password itself.

To reuse an original AMC toolbar, open **Movie list → AMC toolbar bitmap**
and choose the BMP strip. The toolbar uses square tiles in AMC command
order and treats the upper-left pixel color as transparent. Missing
commands retain their built-in icons. To override individual icons, choose **Movie list → Custom PNG icon folder**.
Name each PNG after the English command in lowercase, replacing spaces
with hyphens, for example `add.png` or `toggle-checked.png`. Use images up
to 512 pixels per side and 1 MiB. Missing images use the built-in theme.
Text only hides all icons.

- For the original workspace, enable **Movie list → Classic AMC** and
  restart. In Details view, the fitted cover sits below the movie list.
  Double-click it to open the picture viewer. The center **Overview** has
  an **Edit** button that opens the record in place. Extras share the
  right side when the details pane is wide enough. Drag the divider to
  give the list more room and Extras return to a tab. While a draft is
  open, save or cancel it before editing Extras. Turning Classic AMC off
  restores your separate layout choices after restarting.
- In the inline editor, short fields such as Year, Rating and User Rating
  share a row when they fit. Make the window narrower to stack them
  without losing the draft. Description and Comments grow taller with
  the window in the standard layout. Classic AMC puts Media first and
  pairs Original Title with User Rating and Translated Title with Rating.
  Director follows the title pair. Description and Comments expand when
  focused and shrink again when you leave them.
- Open **Movie list** to choose a toolbar icon theme. Turn on **List and
  details side by side at startup** and reopen the app to place the list
  to the left of the details. Drag the divider to adjust the split.
  **Stretch List** hides the details and restores the split when toggled
  again. **Edit in the details pane** keeps the list visible while editing
  titles, borrower, check mark, ratings, credits, notes, media, technical
  details and catalog custom fields. **Go to section** jumps within the
  pane. Choose **Previous** or **Next** there, or press Ctrl+Page Up or
  Ctrl+Page Down, to follow the current list order. Save, discard or stay
  on the current draft when prompted. You can also click a row or a visible
  thumbnail to go straight to that movie. Scroll over the list to find
  another movie or over the form to reach its fields. Clicking the current
  movie leaves your draft open.
  Virtual fields are read-only. Ctrl+S saves the draft and Escape cancels.
  Under **Pictures**, browse for a cover and choose to link, store or copy
  it. **Clear** removes the cover from the draft. Save commits artwork with
  the other fields in one undoable edit. **Full editor** transfers the draft,
  including the pending cover, for cropping or layout editing. In a narrow
  or hidden details pane the full editor opens directly.
  Clear **Stretch the list in thumbnail view** to see details
  alongside thumbnails.
- To rename copied covers after editing movie numbers or titles, see
  [Manage Pictures](desktop-media.md). **Preview** checks the actual
  destination names before you save the batch. **Undo** restores the
  previous links and the original files remain available.
- Turn on **Refresh the row while editing** to preview title, year,
  director, borrower and check mark changes in the list. Cancel restores
  the saved row. Filtering and sorting wait until Save.
- In **General**, showing ratings without decimals hides the fractional
  part of both ratings in details and the editor. Editing other fields
  preserves the original rating precision.

## Arrange custom fields

For free placement choose **Custom Fields → Move and resize**. Drag the
outlined field to move it or drag its bottom right corner to resize it.
Arrow keys move a focused field by one pixel. Hold Shift to resize.
**Apply** saves these positions in your preferences. **Cancel** restores
the previous layout. A narrow editor temporarily uses the grid when
the saved positions would extend beyond the right edge.

For grid alignment choose **Custom Fields → Arrange fields**. The editor previews the layout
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

Open **Preferences → Group Options** to choose a grouping field, split lists
and set how groups appear alongside your other preferences. **Search Addresses**
lets you edit, reorder and preview lookup sites. Changes to both pages wait
for **Save**. The separate grouping and address windows remain available.

In **Group Options**, ordinary list cleanup keeps Roman numerals so people
with the same name can be distinguished. **Remove all parentheses, including
Roman numerals** also removes those suffixes. **Split lists after unclosed
Roman numerals** lets a malformed suffix such as `(II` end at the next separator.
