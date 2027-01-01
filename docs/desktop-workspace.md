# Desktop workspace commands

## Classic AMC commands

Turn on **View → Classic AMC…**, save and restart. In Classic, use
**Display → Classic AMC…** to switch back. The default menus now follow
AMC's File, Movie, Display, Tools and Help order. Open **Display → Workspace**
for the additional layout controls. Use the arrow beside Open for recent
catalogs or the one beside Get Information for sources. Alt+Down opens
the list from its button. **More** holds commands that do not fit. Saved
custom toolbar choices and key assignments take precedence over defaults.

| Classic action | Windows and Linux defaults |
| --- | --- |
| New catalog, Import, Export, Properties | Ctrl+N, Ctrl+I, Ctrl+E, Alt+Enter |
| Add or delete movie | Alt+Insert, Alt+Delete |
| Change number, Random, Loans, Preferences | F2, F8, F9, F10 |
| Script lookup, information from files | F6, F7 |
| Grid, thumbnails, HTML | Shift+F4, F4, F12 |
| Stretch list, full screen | F11, Ctrl+F11 |
| Show or hide Extras | Ctrl+Shift+F12 |
| Help index, describe focused control | F1, Shift+F1 |

In **Preferences → Movie list**, choose whether the grid and thumbnails
stretch independently. Clear **Stretch the list in Classic grid view** to
show the details pane beside grid columns. F11 toggles the active view.

Use **Movie → Picture** to display, dock, select, save, copy, paste or
delete artwork. Use **Display → Groups formatting → Kind of rounding**
to choose Down, Nearest or Up. Browser shortcut reservations and macOS
key mappings differ. The guide below describes the standard desktop profile.

## Set up the catalog window

Choose **View → Customize Toolbars** and select **File**. Add the commands
you use often, then arrange them in your preferred order. Print Preview,
HTML Template Editor, HTML, Custom Field Definitions, AMC Script Manager,
Get Information, Choose Linked File and Open Folder are optional. Existing
toolbar selections stay in place. File also offers Save and Stretch List.
Choose Movie for Copy Movies, Paste Movies and Paste Selected Fields.
Choose Picture for Show Picture and Undock Picture.

| Task | Menu | Default shortcut |
| --- | --- | --- |
| Save the working catalog | File → Save | Ctrl+S |
| Expand or restore the movie list | View → Stretch List | Ctrl+F11 |
| Show or hide artwork | Movie → Picture → Show Picture | Shift+F12 |
| Float or dock artwork | Movie → Picture → Undock Picture | Shift+F11 |
| Copy movie data | Edit → Copy Movies | Ctrl+Shift+C or Ctrl+C |
| Review fields to paste | Edit → Paste Selected Fields | Ctrl+Shift+V |
| Add copies as new movies | Edit → Paste Movies | Ctrl+V |
| Preview a print report | File → Print Preview | Ctrl+P |
| Open the template editor | File → HTML Template Editor | Ctrl+F12 |
| Look up a movie using a script | Movie → Get Information from Script | Ctrl+F6 |
| Manage scripts | Movie → AMC Script Manager | Shift+F6 |

On macOS use Command in place of Ctrl. F6 moves focus between panes.
For a lookup, select the movie first. With no selection in a writable catalog,
save a new movie to continue to the script manager. Review the proposed
changes before applying them. See [script editing and import](desktop-wizards.md).

Right-click the movie list for link, lookup and picture commands. **Paste Picture**
uses the internal picture copy. **Paste System Image** reads the operating
system clipboard. See [media and Extras](desktop-media.md) for platform support.

## Keep the selected movie in view

**Stretch List** hides the preview and restores the previous split when
toggled again. F11 still controls full screen. A floating poster follows
the selected movie. Close that window to dock it. Double-click the picture
for the separate zoom viewer. [Choose poster and details colors](desktop-media.md#choose-the-background-colors)
in Preferences.

Under **More filters**, clear **Show results only** to keep other movies
visible and use F3 or Shift+F3 to walk the matches. Other filters still
apply. **Edit → Show results only** controls the same setting.

**Movie → Loans** has its own search. Ctrl+F selects the query. Enter,
F3 and **Find Next** advance through matching rows. Shift+F3 moves back.
Right-click a movie, borrower or loan or press Shift+F10 for commands that
apply to the selection. **Loan history** adds a resizable pane below the
current loans. Select a borrower to see their recorded checkouts and returns,
or **Everyone** for the full history. The Movies selection stays in place.
Choose **Loan history** again to close the pane. Use **Help** or F1 for loan
instructions.

## Save, paste and renumber

Edits still save automatically. **File → Save** explicitly writes a writable
working catalog, checks for conflicting disk changes and saves the current
view preferences. Use **Save As** for a separate copy.

To reuse fields, copy one movie, select the target movies and press
Ctrl+Shift+V. Review the differences and apply the fields you need.
Choose **Select matching fields** to extend a selection to the same fields
across the target movies. Custom fields match by tag. Selected Extras are
appended. Use **Fill empty fields** to select missing scalar values and
**Invert Selection** to reverse the highlighted rows. To replace Extras,
enable **Include picture and Extra removals**, select the existing entries
to delete and the copied entries to add. If the source has no cover, this
also reveals a row to clear the destination cover. Check the removal count
before confirming. The option starts off, so **Select All** normally leaves
existing Extras intact.

When Extras are available, **Extra fields** controls which parts of each
selected addition to paste. Choose title, description, picture, checked
state, category, URL, comments, tag and creator independently. The counter
shows how many of the nine fields are enabled. The mask applies to all
selected additions. Leave at least one populated field per Extra. Each
movie keeps its original number, checked state and borrower.

Use **Remember selected fields for future pastes** to save field names in
your desktop preferences when you apply the paste. A field must be selected
wherever it differs in this batch. The next review highlights matching values
for approval. It remembers the Extra fields you excluded, but never
preselects blanks, Extra positions or removals. Fields
that did not differ keep their earlier setting. Turn off the option and apply
a paste to clear the saved choices.

For multiple targets choose **Review movies**. The focused movie comes
first when it has changes. Pick the fields you want for
the first movie and choose **Keep and continue** or **Skip and continue**.
**Previous** lets you revise a choice. **Keep remaining movies** repeats the
current fields for later movies but leaves removals unselected. Cancel
discards the staged choices. Review the combined selection and click
**Apply Selected** to save the batch.

Private copies can also transfer the cover, including embedded
artwork. Undo reverses the batch together. Copies stay private by default.

On Windows, right-click **Copy Movies** or **Paste Selected Fields** on
the toolbar, or focus a button and press Shift+F10, for one-time exchange
and the session sharing option. **Edit → Copy for AMC 4.2** puts one movie on the system clipboard
in AMC's MOVIE_AMC42 format. Other programs can read the entire record,
including borrower details and embedded pictures. To review a record copied
from AMC, select the target movies and choose **Paste from AMC 4.2**.
Use **Select whole movie** to mark all eligible changes. Protected fields stay
unchanged. AMC Python validates embedded covers and Extra pictures before
import and ignores external picture links. For a linked cover, **Choose poster**
lets you select a local image to embed. Highlight the new picture row for
each target. Changing the file clears those picture selections. The picker
never opens a path supplied by another program. Each copy of a picture counts toward
the 64 MiB paste limit, including copies sent to multiple targets.
To reuse the toolbar and keyboard shortcuts, enable **Share single movie
copies with AMC 4.2 this session** in Edit. Copying one movie with Ctrl+C
or Ctrl+Shift+C will publish its entire record, including private details.
With multiple rows selected, confirm the movie number and title to publish
only the focused movie, as in AMC 4.2. The private copy still contains
the entire selection. Cancelling leaves the Windows clipboard unchanged.
Ctrl+Shift+V reads the Windows record for review. When that record still
matches your own published movie, AMC Python uses the local snapshot
to preserve relative links. A different record cannot supply file paths. Ctrl+V still inserts the
private copy. The sharing option starts off each time you launch the app.
Exchange uses the Windows system code page and a 64 MiB limit. Verify text
and fields on a disposable catalog before using this with an installed AMC.

In **Movie → Change Number**, **Find free number** uses your first-free
preference or the next number after the highest. Press Ctrl+Up or Ctrl+Down
in either number box to jump to the next or previous unused number.
Alt+N selects the requested number for editing. The collision choices
remain visible but disabled until you enter an occupied number. Choose
Alt+G to edit the other movie’s replacement number, Alt+S to shift the
occupied numbers or Alt+W to swap two existing movies. Alt+A leaves the
other movie in place and takes the next gap. This keeps movie numbers
unique even when using AMC’s original shortcut for accepting a duplicate.
When a collision choice has focus, press Up or Left to select the previous
choice and Down or Right to select the next one. Moving past either end
wraps to the other end. Changing the requested number clears the choice.
With **Give the other movie a free number** selected, Ctrl+F or **Find free
number** fills the second box and leaves your requested number intact. If another movie has the
requested number, choose **Keep the existing movie and use the next free
number** to leave that movie alone. This assigns the first gap after the
requested number, wrapping to the first gap if the range ends. AMC Python
requires unique numbers for links, loans and Undo. You can also choose
**Swap numbers**, give the other movie a free number of your choice, or **Shift numbers to the next
free number**. Shifting moves consecutive occupied numbers up by one and
stops at the first gap. For long shifts, the preview shows the number of
affected movies and the moves at each end. Choose **Preview** to check
every shifted movie in groups of ten. Undo reverses the entire change.

When prompted for a number on **Add Movie**, choosing an occupied number
also offers moving the other movie or shifting the sequence. Nothing moves
until you save the new movie. Cancel discards the proposed moves, and Undo
reverses the addition and renumbering together. Movie numbers must stay
unique. **Use automatic numbering next time**
turns off future prompts when you accept the number.

## Link a local file

Select one movie and choose **Movie → Choose Linked File**. This changes
the URL field and leaves File Path alone. A file under the catalog directory
can use a relative link. Confirm before replacing a URL. Undo restores the
previous value. **Open Linked Folder** shows where the file lives without
playing it. A web address has no local folder.

## Work with HTML

Switch the layout to HTML. Right-click the preview to edit or choose a
template, or return to the built-in movie card. **View → Edit Preview Template**
also opens the editor. See [desktop templates](desktop-templates.md) for
inserting tags, preview restrictions and exporting unsaved edits.

## Design and exchange reports

See [preview navigation, zoom and printing](desktop-reports.md) for the in-app page viewer.

1. Open **File → Print Preview** and choose the movies and sort order.
2. Add fields under **Report design**. Select one and press Enter, double-click
   it or choose **Format…** to set its heading, relative width and alignment.
3. Choose **Report designer** to compare layouts and accent colors on a sample
   of up to four movies. Apply keeps those choices. Cancel leaves them unchanged.
4. Choose **Save layout** for a JSON file or **Save Print Preset** for a named
   local preset. **Save and Preview** generates the complete HTML report.
   Print it from the browser or export RTF for a word processor.

At high display scaling the settings scroll while the output buttons stay visible.
Use Tab to bring each setting into view.

**Load layout** accepts report settings in the web app's JSON format up to
128 KiB. Load a layout in a catalog with the same custom fields. If validation
fails, the current settings stay in place. Check scope and sorting separately
on each device. Desktop layout files carry design and paper settings and omit
movie records, selection and sort order. The web app resets its sort when it
loads a layout. For older templates, [recover report fields](desktop-reports.md)
from a FreeReport file and format the resulting columns in the designer.
Native FreeReport rendering requires the original application.

For troubleshooting, open **About AMC Python → Component versions** and
include the relevant dependency versions with your report.
