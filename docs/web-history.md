# Catalog files and shared history

Open **File → Catalog files** or **Manage catalog → Catalog files** or scroll to the end of **Backups**. Only editors have access.

## Open another catalog

The server operator can allow specific filenames in the same directory as the startup catalog. For Docker Compose editor installations, add a line like this to `.env` and recreate the service with `docker compose up -d --build --wait`.

```dotenv
AMC_WEB_CATALOG_FILES=Family.amc,Watchlist.json
```

The startup catalog remains available. Leave the setting empty for a single catalog. Approve only files all editors should be able to read and change. Names must begin with a letter, digit or underscore and end in `.amc` or `.json`. Directories and symbolic links are refused.

- Select **Open catalog** for an existing editable file.
- For an unused name, choose **Create empty catalog**, **Create with current field definitions** or **Save a copy and open**. The second choice carries over custom field definitions without movies. None overwrites a file. Copies keep picture references. External picture and media files stay in place.
- Switching affects this signed-in editor session, including other tabs in the same browser. Reload those tabs before saving. Forms from a different catalog are refused. Each file has independent previews, selections and undo history.
- When multiple files are approved, the active filename appears in the browser tab. Other sessions continue working on their own files. Readers and API clients use the server default.

## Startup and recent files

**File** offers approved files, most recently opened first. Under **File → Startup catalog**, choose the server default, the last opened catalog or an existing approved file. Save the choice to apply it on the next editor sign-in. Missing or unavailable choices fall back to the server default.

The browser stores opaque identifiers for the startup choice and up to eight recent files in an HTTP-only cookie for one year. **Clear Recent Catalogs** removes that list. These choices do not grant access. The server checks its approved filenames again before opening a file. Use [the movie clipboard](web-clipboard.md) to transfer selected movies between files.

## Undo and backups

Use the information icon beside **Undo** or **Redo** for the action, affected movie count, UTC time and current revision. **Manage catalog** also shows these details. History is shared by everyone editing that file. Check **Another session** to confirm reversing someone else's action or an API change. Reload if the revision changed.

On **Catalog files**, choose an undo depth from 1 to 1000 and a limit of 0 to 100 automatic backups per catalog. Settings apply to everyone using this file and persist in a hidden file beside it. Lowering the undo depth discards older steps immediately. Reloading an externally modified catalog or restarting the server clears in-memory undo history. Choose zero to disable rotating automatic backups. Safety copies before bulk changes and manual backups remain available.
