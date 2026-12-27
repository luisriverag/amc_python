# Preferences across Ant Movie Catalog, Python desktop and web

The original Preferences window has 15 categories. Python desktop has six pages and puts several settings next to the command they affect. On the web, **Preferences** sets browser defaults, **Customize Workspace** controls the current catalog display, and **Manage** contains settings shared by editors. The most useful gaps to address are numeric title ordering, browser settings recovery, and consistent picture processing.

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
| Display 103 | 0/2/0/0/17 | 0/1/0/0/18 | Desktop has theme and icon choices. Web has theme, contrast, text size and motion settings. Saved changes refresh the list. Neither exposes the original natural comparison switch. |
| Toolbar 291 | 1/0/0/0/3 | 0/1/0/0/3 | Desktop stores toolbar commands. Web Customize Workspace supports hiding and reordering movie tools, restoring defaults and toggling toolbar visibility. Quick Commands pins up to nine actions. |
| Files 333 | 8/2/0/0/10 | 0/5/0/0/15 | Desktop can start with the last, selected, standard or empty catalog, copy custom fields for new catalogs and bound dated backups. Web serves a configured catalog, keeps history in the catalog and offers template selection. Recent server links differ from opening a local catalog file. |
| Movie List 529 | 7/4/0/1/12 | 2/10/0/0/12 | Desktop offers shortcut editing, columns, grid and delete/undo prompts. Web has column sizing, stripes, checkbox tint, optional undo confirmation and three previous/next key pairs. Deletion requires confirmation. Poster selection for batch operations is independent of the saved Checked field. |
| Title 744 | 5/0/0/0/7 | 5/0/0/0/7 | [Desktop title settings](../src/amc/gui_titles.py) and web Preferences support field choice, article handling and title templates. Test both display and ordering with a leading article. |
| Group 868 | 8/2/0/0/6 | 8/2/0/0/6 | Both support counts, expansion, empty groups, splitting and count order. Parenthesis handling has fixed cases for actors and Roman numerals. |
| Extra List 1024 | 12/1/0/0/10 | 12/1/0/0/10 | Both have separate Extra grouping and display options. [Web display](../src/amc/web_display.py) also remembers tile size, sort direction, missing-picture text and borders. Removing an Extra on the web requires confirmation. |
| Movie Info 1235 | 11/6/0/0/17 | 8/9/0/0/17 | Desktop has new-movie and viewer choices plus File → Default Values. Web separates first-free numbering, number focus, whole ratings and post-add actions from catalog defaults. Poster background is distinct from a custom movie-panel color. |
| Drop-down 1551 | 7/0/0/0/5 | 6/1/0/0/5 | Desktop saves suggestion lists per user. Editors use `/manage/lists` for catalog values, automatic additions and sorting, including Extra fields. Browser autocomplete controls matching while typing. |
| Get info 1674 | 17/1/3/2/10 | 17/6/0/0/10 | Both offer media field selection and filename cleanup. [Local web files](../src/amc/web_local_media.py) support bounded track reads for MP4/MOV/M4V, Matroska/WebM and AVI, plus explicitly selected subtitle companions. Track metadata can be absent. Clearing is opt-in. The browser sees filenames instead of disk labels. Desktop lacks equivalent choices for clearing missing metadata and formatting multiple file sizes as text. |
| PicImport 1966 | 10/6/6/6/24 | 16/12/0/0/24 | Delphi separates movie/Extra and file/script sources. Desktop shares resize and JPEG settings. Web remembers separate manual upload limits for movies and Extras. Scripts and media imports preserve size. [Manage pictures](../src/amc/web_workflows.py) provides a separate conversion step. |
| Search inet 2338 | 8/0/0/0/8 | 0/8/0/0/8 | [Desktop](../src/amc/gui_search_sites.py) edits and reorders sites. Web editors can add, remove and reorder lines at `/manage/search-sites`, using `%s`, field tags and separators. Links appear on movie details. A tag picker and move buttons would replace manual line editing. |
| Scripting 2504 | 4/2/0/0/12 | 0/6/0/0/12 | Desktop configures proxy and last-script preview. Web auto-preview runs offline and application requires confirmation. The operator controls the proxy with `--proxy` or `AMC_PYTHON_PROXY`. Keep passwords out of saved personal settings. |
| Export 2677 | 10/4/0/0/20 | 6/5/0/0/23 | Desktop offers saved export settings, destination and opening the result. Web remembers template, SQL dates, line breaks and picture naming. HTML ZIP exports use one maximum size for copied movie and Extra pictures. Each download creates a fresh archive. |
| Folders 2992 | 6/0/0/0/5 | 0/0/0/0/11 | Delphi lists ten picker contexts. [Python desktop](../src/amc/folders.py) groups them into seven with system, last or fixed folder rules. Browser pickers control local files. Server scans stay under configured roots. |
| **All 337 rows** | **116/33/9/9/170** | **80/72/0/0/185** | 15 controls counted for desktop have Web N/A. |

Four related forms have their own checklist rows outside those 337. The two default-value dialogs (`options_defaultvalues.dfm`, 16 rows, and `options_extradefaultvalues.dfm`, 9) map to catalog defaults. Dates offer today and clearing defaults requires editing the fields. `FramePictureSelectionOptions.dfm` (6) covers embedding, copying and linking. A script that supplies image bytes needs a saved file before it can create a link. `framefilenaming.dfm` (8) covers prefixes, fields, separators and padding. Python uses a shared padding choice for movie and Extra numbers and constrains HTML page names.

## Browser-specific settings

| Area | Today | Remaining work |
| --- | --- | --- |
| Appearance | Theme and accessibility choices apply immediately across tabs on one origin. Automatic follows the device. Text size, high contrast, underlines and reduced motion have their own reset. | Provide a preview of custom row colors against both themes. Test forced colors and screen readers on physical devices. |
| Background activity | Job refresh and the ten-second Bugs log refresh have independent defaults. Hidden tabs skip diagnostics refresh. | Offer interval choices and explicit completion notifications for long jobs. |
| Storage and privacy | Browser defaults, local storage, remembered task cookies and session choices have different lifetimes. Changing host or port changes local storage. | Show what is saved, clear remembered folders independently and export safe display settings for another device. Exclude credentials, paths and session data. |
| Touch and keyboard | The narrow preferences index scrolls sideways. Navigation keys, workspace layout and toolbar choices live in separate panels. | Offer device-specific layout profiles and a single shortcut conflict check. Test touch targets with large text. |
| Editor defaults | [Script preferences](web-script-preferences.md) last for one session. Shared search links have a stale-edit check. | Make the scope visible next to each Save action. Keep server permissions and live network access under operator control. |

## Recommended follow-up

1. **Restore optional natural ordering.** Delphi saves [CBNatCmp](../src/original/Movie%20Catalog/options.pas#L864) even though both checklist columns say N/A. A direct call to [sort_movies](../src/amc/catalog.py#L423) returned “Episode 10” before “Episode 2”. [Extra group names](../src/amc/extras_view.py#L158) already have a natural key. Test numeric runs, leading articles, missing values, descending order and export consistency before sharing a switch.
2. **Improve search-site editing.** The server now checks the list revision under its edit lock, returns the draft on conflict and atomically replaces the file. Add a field picker, row controls and a sample link preview. Separate server processes sharing one file still need coordination.
3. **Make picture settings predictable across sources.** Label which imports use the chosen limits and offer opt-in conversion at preview. Test movie and Extra files with different dimensions, verify previews against saved pixels and keep linked originals intact. Add independent HTML export limits if separate thumbnail sizes are needed.
4. **Clarify which settings reset together.** Distinguish browser preferences, named workspaces, task-specific choices and shared defaults in help. Verify that resetting one scope preserves the others, including on a second browser and in a reader session.

Keep Windows file association repair, Office XP skins, bitmap icon packs and forced native dialog paths outside the browser. Likewise, HTTP version and connection reuse belong to the network client. For local media, rely on explicit file selection and retain server root checks.

## Verification

The source review included the Delphi controls and save handlers, Python desktop pages and web handlers. It did not launch Delphi or Tk. [Desktop GUI tests](../tests/gui/test_preferences_pages.py) cover keyboard access, invalid saves, last folders and password handling. The focused run below passed 105 tests covering persistence, proxy restrictions, display, grouping, defaults, lists, titles, media choices and HTTP preferences. Browser interactions and the proposed follow-up scenarios need separate checks.

```sh
.venv/bin/pytest -q tests/unit/test_preferences.py tests/unit/test_proxy_settings.py \
  tests/integration/test_web_display.py tests/integration/test_web_grouping.py \
  tests/integration/test_web_entry.py tests/integration/test_web_new_records.py \
  tests/integration/test_web_editor.py::test_web_preferences_apply_to_a_plain_catalog_page
```
