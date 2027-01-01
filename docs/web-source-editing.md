# Script and template editing

Editors can open **Script Manager → Edit script** or **Preview HTML template**
from the [web catalog](web.md). Both editors keep the text and its syntax
colors in sync. Clear **Syntax colors** to use the plain editor.

## Template files

**New template** starts a blank draft. **Open template** reads a local UTF-8
file (.tpl, .htm, .html or .txt) up to 16,384 characters. Both ask before
discarding unsaved edits and detach the draft from the previous saved template.
Use **Save As** for a named copy on the server or **Download template** to
keep a .tpl file on your device without saving it on the server.

## Find text

Focus the source, then press Ctrl+F or Command+F. Selected text on a single
line becomes the search term. The search treats punctuation literally.
Use **Match case** to distinguish uppercase and lowercase.

- Press Enter in Find or F3 in the editor for the next match.
- Use Shift+Enter in Find or Shift+F3 in the editor to go back.
- Use **Find Next** or **Find Previous** on touch screens.
- Escape returns from Find to the editor.

The search wraps at either end. The counter shows the current match and
total. Typing in the editor replaces the selected match.

## Keep a draft

**Unsaved changes** marks a draft. After you interact with the page,
the browser can ask before leaving or reloading. Choose to stay to keep
working. Template previews and script validation errors keep the draft
in the editor. Correct validation errors before saving again. A script
that changed on disk needs a fresh review. Copy your text before reopening
it to compare the changes.

Use **Validate and save** or **Save As** for scripts, and **Save template**
for templates. Check the Script Manager storage notice if you are editing
temporary bundled scripts. Drafts are held on the page. A browser crash,
a discarded tab or accepting the leave prompt can lose unsaved text.

## Trace a field to a script

Open **Maintenance → Script Sources** or use **Script Sources** in Script
Manager. Only signed-in editors can access this page. If prompted, review
the option to enable persistent movie IDs, check the box and apply the
change. This saves the catalog. Tracking starts with future script changes.

The report lists the most recent script recorded for each changed field,
the UTC time and the script's SHA-256 digest. **Edited** means the field
was changed after the recorded script ran. The report lists 100 fields per
page. Search by movie, field, script, timestamp, status or digest. Supply
comma-separated movie numbers to narrow the results or clear them for all
movies. **Tools → Script Sources** starts with the marked movies, if any.

## Desktop appearance

In **Workspace**, choose **Outline**, **Color** or **Text only** under
**Toolbar Icon Theme**. Text only overrides the icon-only movie toolbar.
Under **Grid Settings**, set the text size from 10 to 32 pixels, choose a
generic font or enter a family name installed on your device. The generic
choice acts as a fallback. Named workspaces save these preferences.

For catalogs with custom fields, **View → Show Custom Fields** adds their
columns in one step. **Hide Custom Fields** removes them from the table.
Use **Table columns** to select just a few fields. These choices do not
change any movie values.
