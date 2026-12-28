# Movie clipboard and docked editing

Sign in as an editor. In the catalog, use **Edit** or the command finder
(Ctrl+Shift+P). Clipboard commands use the marked selection across pages, up
to 250 movies. Clear the selection to work on the active row alone.

- **Copy Movies** (Ctrl+C) stores an independent snapshot in this server
  session. The limit is 32 MiB per clipboard and 128 MiB across clipboards
  for a catalog. Other tabs in the same session share it.
- **Cut Movies** (Ctrl+X) confirms removal before making the change. Check
  in borrowed movies first. The snapshot is temporary. Copying or cutting
  again replaces it, and signing out, session expiry or restarting the
  service ends access. Paste before leaving the session.
- **Paste Movies** (Ctrl+V) lists the copied titles for review and inserts
  them with new numbers in the same catalog. **Duplicate Movies** (Ctrl+D)
  directly duplicates the selection after confirmation.
- **Paste Selected Fields** requires one copied movie. Select destinations,
  review each difference, then check only the values to replace. A checked
  blank clears the destination. Number, check state, loans, pictures and
  extras are protected. Changing the clipboard or a destination invalidates
  an open review.

Use **Dock editor** on the movie toolbar to open the full movie form on
the right. Search fields, switch tabs, or edit custom fields. Ctrl+S saves
and closes. **Save and next** follows the current list order, advancing to
the next page when needed. Saving refreshes the list with the current
filters and restores the active row and selection when they still match.
An edit can move a movie out of the filtered view. If a save fails, the
draft stays available in the panel. Escape asks before discarding changes.
