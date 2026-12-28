# Preferences across Ant Movie Catalog, Python desktop and web

The original Preferences window has 15 categories. Python desktop has six pages and puts several settings next to the command they affect. On the web, **Preferences** sets browser defaults, **Customize Workspace** controls the current catalog display, and **Manage** contains settings shared by editors. The [web preferences guide](web-preferences.md) covers screen layouts, display backup and job alerts.

This source review compares the original forms with both Python interfaces. The original [form](../src/original/Movie%20Catalog/options.dfm) gives the controls and captions. [LoadOptions and StoreOptions](../src/original/Movie%20Catalog/options.pas#L436) show which choices Delphi actually reads and saves. The [interface checklist](upstream/interface-checklist.tsv) supplies the classifications below. Its counts can miss behavior in both directions.

## Where a change takes effect

| Scope | Examples and evidence |
| --- | --- |
| Desktop user | [GuiPreferences](../src/amc/preferences.py) saves `gui-preferences.json`. [General](../src/amc/gui_preferences.py#L45) covers language, undo history, confirmations, double-click, remembered views and rating display. Catalogs controls startup and backups. Movies and pictures controls numbering and storage. Folders, Shortcuts and Network and scripts cover pickers, key bindings and proxy settings. |
| Browser | [Preferences](../src/amc/web_tools.py#L315) stores validated defaults in `amc_preferences`. Explicit catalog display parameters can override these. [Navigation keys and accessibility](../src/amc/web_desktop.py) and [named workspaces](../src/amc/web_workspace.py) use local storage. Profiles omit the search and movie selection. Resetting the preferences cookie alone leaves these separate settings intact. |
| Browser, by task | [Remembered form choices](../src/amc/web_remember.py) use separate cookies for export, import, media and renumbering. The media form can remember its folder. Uploaded files require reselection. [Script choices](../src/amc/web_script_settings.py) have a separate session scope. |
| Catalog | Editor changes at `/manage/defaults` affect future movies and Extras. Default pictures are checked before saving. Changing a browser's display settings leaves the catalog unchanged. |
| Shared files and server | [Suggestion lists and filename replacements](../src/amc/web_entry.py) require a configured lists file for editing. [Search sites](../src/amc/web.py) use `web-search-sites.json` in the catalog directory, so catalogs in one directory can share the file. The operator sets the served catalog, permitted media roots and proxy. |

## Category crosswalk

The line numbers refer to the first line of each category in `options.dfm`. Counts are **Available / Different / Partial / Missing / N/A**, in that order, taken separately from the Desktop and Web columns. Each row represents controls and containers, including labels and repeated frame children. Use the behavior column to plan work. A percentage based on these totals would be misleading.

| Original page and line | Desktop | Web | Python desktop → web behavior |
| --- | --- | --- | --- |
| Window and buttons 1 | 2/3/0/0/4 | 0/5/0/0/4 | Desktop validates all six pages on save. Web offers a section index and search, plus editor-only fields such as template and after-add choices. |
| Display 103 | 1/2/0/0/16 | 1/2/0/0/16 | Both offer theme and toolbar icon choices. Web has contrast, text size and motion settings alongside [workspace appearance](web-source-editing.md#desktop-appearance). Saved changes refresh the list. Both offer [natural sorting](web-natural-order.md) for numeric runs. |
| Toolbar 291 | 1/0/0/0/3 | 0/1/0/0/3 | Desktop stores toolbar commands. Web Customize Workspace supports hiding and reordering movie tools, restoring defaults and toggling toolbar visibility. Quick Commands pins up to nine actions. Custom buttons and shortcuts travel with display settings. |
| Files 333 | 8/2/0/0/10 | 0/10/0/0/10 | Desktop can start with the last, selected, standard or empty catalog, copy custom fields for new catalogs and bound dated backups. Web editors choose a startup catalog from approved files, clear recent files, copy current field definitions and set backup retention under [Catalog files](web-history.md). |
| Movie List 529 | 7/4/0/1/12 | 2/10/0/0/12 | Desktop offers shortcut editing, columns, grid and delete/undo prompts. Web has column sizing, stripes, checkbox tint, optional undo confirmation and three previous/next key pairs. Deletion requires confirmation. Poster selection for batch operations is independent of the saved Checked field. |
| Title 744 | 5/0/0/0/7 | 5/0/0/0/7 | [Desktop title settings](../src/amc/gui_titles.py) and web Preferences support field choice, article handling and title templates. Test both display and ordering with a leading article. |
| Group 868 | 8/2/0/0/6 | 8/2/0/0/6 | Both support counts, expansion, empty groups, splitting and count order. Parenthesis handling has fixed cases for actors and Roman numerals. |
| Extra List 1024 | 12/1/0/0/10 | 12/1/0/0/10 | Both have separate Extra grouping and display options. [Web display](../src/amc/web_display.py) also remembers tile size, sort direction, missing-picture text and borders. Removing an Extra on the web requires confirmation. |
| Movie Info 1235 | 11/6/0/0/17 | 8/9/0/0/17 | Desktop has new-movie and viewer choices plus File → Default Values. Web separates first-free numbering, number focus, whole ratings and post-add actions from catalog defaults. Poster background is distinct from a custom movie-panel color. |
| Drop-down 1551 | 7/0/0/0/5 | 7/0/0/0/5 | Desktop saves suggestion lists per user. Editors use `/manage/lists` for catalog values, automatic additions and sorting, including Extra fields. Enable **Complete while typing** per list to select the matching suffix. Editors can rename entries and reorder several at once. |
| Get info 1674 | 17/1/3/2/10 | 17/6/0/0/10 | Both offer media field selection and filename cleanup. [Local web files](../src/amc/web_local_media.py) support bounded track reads for MP4/MOV/M4V, Matroska/WebM and AVI, plus explicitly selected subtitle companions. Track metadata can be absent. Clearing is opt-in. The browser sees filenames instead of disk labels. Desktop lacks equivalent choices for clearing missing metadata and formatting multiple file sizes as text. |
| PicImport 1966 | 10/6/6/6/24 | 16/12/0/0/24 | Delphi separates movie/Extra and file/script sources. Desktop shares resize and JPEG settings. Web remembers [size and JPEG defaults](web-picture-settings.md) separately for movies and Extras across uploads, imports, media and scripts. [Manage pictures](../src/amc/web_workflows.py) provides a separate conversion step. |
| Search inet 2338 | 8/0/0/0/8 | 0/8/0/0/8 | [Desktop](../src/amc/gui_search_sites.py) edits and reorders sites. Web editors can add, remove and reorder lines at `/manage/search-sites`, using `%s`, field tags and separators. Links appear on movie details. The [visual editor](web-search-sites.md) includes field insertion, reordering and sample previews. |
| Scripting 2504 | 4/2/0/0/12 | 0/6/0/0/12 | Desktop configures proxy and last-script preview. Web auto-preview runs offline and application requires confirmation. The operator controls the proxy with `--proxy` or `AMC_PYTHON_PROXY`. Keep passwords out of saved personal settings. |
| Export 2677 | 10/4/0/0/20 | 6/5/0/0/23 | Desktop offers saved export settings, destination and opening the result. Web remembers template, SQL dates, line breaks and picture naming. HTML ZIP exports support separate limits for movie and Extra pictures. Each download creates a fresh archive. |
| Folders 2992 | 6/0/0/0/5 | 0/0/0/0/11 | Delphi lists ten picker contexts. [Python desktop](../src/amc/folders.py) groups them into seven with system, last or fixed folder rules. Browser pickers control local files. Server scans stay under configured roots. |
| **All 337 rows** | **117/33/9/9/169** | **81/78/0/0/178** | 9 controls counted for desktop have Web N/A. |

Four related forms have their own checklist rows outside those 337. The two default-value dialogs (`options_defaultvalues.dfm`, 16 rows, and `options_extradefaultvalues.dfm`, 9) map to catalog defaults. Dates offer today and clearing defaults requires editing the fields. `FramePictureSelectionOptions.dfm` (6) covers embedding, copying and linking. A script that supplies image bytes needs a saved file before it can create a link. `framefilenaming.dfm` (8) covers prefixes, fields, separators and padding. Python uses a shared padding choice for movie and Extra numbers and constrains HTML page names.

## Browser-specific settings

| Area | Today | Remaining work |
| --- | --- | --- |
| Appearance | Theme and accessibility choices apply immediately across tabs on one origin. Automatic follows the device. Text size, high contrast, underlines and reduced motion have their own reset. | Provide a preview of custom row colors against both themes. Test forced colors and screen readers on physical devices. |
| Background activity | Job refresh and the ten-second Bugs log refresh have independent defaults. Hidden tabs skip diagnostics refresh. | Job intervals and opt-in alerts require an open tab. Background timers depend on the browser. |
| Storage and privacy | Browser defaults, local storage, remembered task cookies and session choices have different lifetimes. Changing host or port changes local storage. | Display choices transfer through a reviewed JSON file. Named workspaces and remembered task folders remain local. |
| Touch and keyboard | The narrow preferences index scrolls sideways. Navigation keys, workspace layout and toolbar choices live in separate panels. | Phone and tablet profiles override layout and row count. A central shortcut conflict check remains useful. Test touch targets with large text. |
| Editor defaults | [Script preferences](web-script-preferences.md) last for one session. Shared search links have a stale-edit check. | Make the scope visible next to each Save action. Keep server permissions and live network access under operator control. |

## Verification and boundaries

[Browser tests](../tests/integration/test_web_devices.py) transfer display settings across separate browser contexts, reject malformed or unsafe choices and verify phone, tablet and reset behavior. [Job tests](../tests/integration/test_web_live_progress.py) cover tab alerts and cancellation. [Search-site tests](../tests/integration/test_web_search_sites.py) exercise a stale edit and draft recovery. Separate server processes sharing one file still need coordination.

Keep Windows file association repair, Office XP skins, bitmap icon packs and forced native dialog paths outside the browser. Likewise, HTTP version and connection reuse belong to the network client. For local media, rely on explicit file selection and retain server root checks.

## Original audit method

The source review included the Delphi controls and save handlers, Python desktop pages and web handlers. It did not launch Delphi or Tk. [Desktop GUI tests](../tests/gui/test_preferences_pages.py) cover keyboard access, invalid saves, last folders and password handling. The focused run below passed 105 tests covering persistence, proxy restrictions, display, grouping, defaults, lists, titles, media choices and HTTP preferences. The subsequent browser and desktop checks are described above and in the interface checklist.

```sh
.venv/bin/pytest -q tests/unit/test_preferences.py tests/unit/test_proxy_settings.py \
  tests/integration/test_web_display.py tests/integration/test_web_grouping.py \
  tests/integration/test_web_entry.py tests/integration/test_web_new_records.py \
  tests/integration/test_web_editor.py::test_web_preferences_apply_to_a_plain_catalog_page
```
