# AMC Python 0.9.5 RC 2

This candidate is a test build for copies of collections. The stable release is
[0.9.3](https://github.com/luisriverag/amc_python/releases/tag/v0.9.3).
Python and desktop builds report `0.9.5rc2`. The Debian version is
`0.9.5~rc2`, so the final 0.9.5 sorts higher. The updater continues to
offer stable releases only.

The [release notes](../CHANGELOG.md) list every change since 0.9.3.

## RC 3 development checks

The working tree reports `0.9.5rc3`. RC 2 is the published preview.
Use a disposable catalog with artwork and a custom field for these checks.

1. Open the HTML Template Editor and the Print Preview page viewer on
   Windows. Test initial focus, keyboard navigation, closing and reopening.
2. In [Classic AMC](gui.md), enable Hot track, then right-click a colored
   checkbox. Check the movie tag and Undo. Repeat in thumbnail view.
3. In the [browser](web.md), use F10 to open the Classic menu and navigate
   to a nested command. Check command search with a phone keyboard open.
4. Compare the Star Vintage totals with the selected movies by release year
   and Rating. Check the exact values view before exporting.
5. For [SFTP](deployment.md#sftp-backups), verify a remote upload and
   confirm the local backup remains usable when the destination is offline.

Before publishing, check CI, the portable exchange and the installed
upgrade and rollback results for the same commit. Record first launch on
Windows and macOS separately. Windows builds are unsigned. The macOS
apps use ad hoc signatures without Developer ID or notarization.

## Web servers

In 0.9.3 and older, a visitor of the web server could open pictures outside the
catalog folder that a movie links to, and read folder names of the server. This
candidate fixes that. Pictures in another folder now need
`--picture-folder FOLDER` when you start the server. The desktop program is not
affected.

## Changes to try

- **Backups.** Open **File → Backups**, check the list, preview a restore and use
  Undo. Make a backup to a USB drive, eject it, start another backup, and check
  the message.
- **Search.** Open your saved filters and compare the results with 0.9.3. Paste an
  expression from the original program into **Advanced Search**.
- **Spanish and French.** Report texts that are wrong, unnatural or cut off, on the
  desktop and the web.
- **Scripts.** Run the scripts you use on a few movies, and read the preview before
  you accept it.
- **Sync.** Change two copies in different ways, and join them with **Tools →
  Three-Way Sync**.
- **Custom fields in the original program.** Export a copy as `.amc`, open it in
  the original Ant Movie Catalog and compare the custom fields. 0.9.3 could store
  them in an order that made the original show values under the wrong field.
- **Imports.** Import a CSV file, another catalog, or a file from DVD Profiler, GCstar,
  Kodi or Jellyfin. Check the list of changes before you accept it, then use Undo.
- **Exports.** Export CSV, HTML and SQL with your own columns. Save the choices
  under a name and use them again.
- **Pictures.** Change how the pictures of a few movies are stored. Check that
  the old files are still there, and use Undo.
- **Extras, loans and statistics.** Change several Extras at once, lend a group
  of movies, and save a chart.
- **Windows and keys.** Use Tab, Return and Escape in the desktop windows. Open
  the HTML Template Editor on Windows once, and check that you can type at once.
- **Web on a phone.** Edit a movie, upload a picture and return to the list.

## Upgrade and rollback

1. Close AMC Python and the web server. Keep a copy of the catalog, its picture
   folders with hidden ones, preferences, templates and your scripts together.
2. Download the candidate and compare its SHA-256 with the release checksums.
   Follow the [installation guide](packages.md). Keep the protections of your
   system on. If it blocks the program, report the system and the exact message.
3. Open a copy of the catalog. Compare the number of movies, the custom fields and
   some pictures with the original.
4. To go back, close the candidate, install 0.9.3 again and restore the copy
   from step 1 to the same folders. Do not continue in 0.9.3 with a catalog
   that the candidate has saved: 0.9.3 does not know the new options.

## Still open

These checks need people, devices or the original program: the original on
Windows, installed programs on all systems, real phones, screen readers, live
websites for scripts, and real exports of other programs. The
[work register](V1_PLAN.md#work-register) and [format limits](compatibility.md)
have the details.

Use invented or shortened examples in reports. Never attach passwords, keys or a
private collection.
