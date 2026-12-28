# Movie clipboard and docked editing

Sign in as an editor. In the catalog, use **Edit** or the command finder
(Ctrl+Shift+P). Clipboard commands use the marked selection across pages, up
to 250 movies. Clear the selection to work on the active row alone.

- **Copy Movies** (Ctrl+C) stores an independent snapshot in this server
  session. The limit is 32 MiB per clipboard and 128 MiB total
  across approved catalogs. Other tabs in the same session share it.
- **Cut Movies** (Ctrl+X) confirms removal before making the change. Check
  in borrowed movies first. The snapshot is temporary. Copying or cutting
  again replaces it, and signing out, session expiry or restarting the
  service ends access. Paste before leaving the session.
- **Paste Movies** (Ctrl+V) lists the copied titles for review and inserts
  them with new numbers in the active catalog. **Duplicate Movies** (Ctrl+D)
  directly duplicates the selection after confirmation.
- **Paste Selected Fields** requires one copied movie. Select destinations,
  review each difference, then check only the values to replace. A checked
  blank clears the destination. Number, check state, loans, pictures and
  extras are protected. Changing the clipboard or a destination invalidates
  an open review.

## Transfer movies

Copy movies, then use **File** to [open another approved catalog](web-history.md) in this same editor session. Press Ctrl+V and check the source, destination, movie titles, custom fields and artwork totals. The review blocks incompatible populated custom fields or unavailable pictures, including Extra pictures. Create a catalog with the source field definitions to preserve its custom values. Check the original links and allowed picture folders if artwork is missing.

The transfer resolves linked pictures relative to the destination and leaves the original files in place. Embedded pictures stay embedded. Changes to the destination or linked file revisions require a fresh review. For a transfer that only updates standard fields, select destination movies and use **Paste Selected Fields**.

## Preview the active movie

The active row drives the movie toolbar, preview, status bar and docked
editor. Clicking a checkbox also updates the active movie. Moving the focus
with the arrow keys leaves your batch selection intact.

In **Details**, choose **Custom Fields** to review values and virtual fields.
Editors can open the movie’s custom field section or manage definitions.
The **Extras** tab shows the movie’s Extras and lets editors add or manage
them. The selected tab follows you as you move between movies.

## Edit beside the catalog

Use **Dock editor** to work on the active movie alongside the list.
The heading uses the same display title as the catalog. Click another title
or use the arrow keys in the list to move the editor to another movie.
If you have unsaved edits, decline the discard prompt to keep your draft
and stay on that movie. Escape closes the editor.

Ctrl+S saves and closes. **Save and next** remembers the next movie before
saving, then finds it in the refreshed list. This works across page boundaries
even when an edit moves the current movie or removes it from the filter.
If a save fails, the draft stays available in the panel.

## Move between edits

In either **Edit movie** or **Dock editor**, choose **Previous Movie** or
**Next Movie** to follow the current search, filters and sort across pages.
Only available directions appear. When you have unsaved changes, **Save**
writes the draft before moving, **Discard** moves without saving and
**Cancel** keeps you on the current form. Escape closes the choice dialog
and leaves the draft intact.

A movie may belong to multiple groups. Reloading the catalog remembers
which row you were using in that tab. The toolbar arrows skip hidden rows.
The dock follows the active group and skips consecutive copies of the same
movie, even when the next group starts on another page. For example, if
the last movie in Comedy also opens Drama, **Save and next** goes to the
next distinct movie in Drama.

## Work with Extras beside a movie

In **Details → Extras** choose **Manage Extras** or **Add extra**. You can also
open **Extras** from the docked editor after saving your movie changes.
The panel keeps the catalog behind it. Use **Open** to edit a single Extra,
or tick several entries to work with them together. **Open in a new tab**
opens the full Extras page for local media playback and other file tools.

To copy a trailer, tick it and choose **Copy Extras** (Ctrl+C or Command+C).
Close the panel, select another movie in the same tab, reopen **Extras**
and choose **Paste Extras** (Ctrl+V or Command+V). Text fields keep their
normal clipboard shortcuts. If the source movie changed, select and copy
its Extras again. Closing the panel after a change refreshes the catalog.
