# Desktop workspace commands

## Set up the catalog window

Choose **View → Customize Toolbars** and select **File**. Add the commands
you use often, then arrange them in your preferred order. Print Preview,
HTML Template Editor, HTML, Custom Field Definitions, AMC Script Manager,
Get Information, Choose Linked File and Open Folder are optional. Existing
toolbar selections stay in place. The Movie toolbar also offers Open URL.

| Task | Menu | Default shortcut |
| --- | --- | --- |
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
loads a layout. Native FreeReport templates require the original application.

For troubleshooting, open **About AMC Python → Component versions** and
include the relevant dependency versions with your report.
