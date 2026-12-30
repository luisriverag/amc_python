# Getting closer to Ant Movie Catalog 4.2

**Start with the workspace.** Put the list, cover and editable movie record
on screen together. Keep the current movie in place when moving between
browsing, editing, script lookup and Extras. This would change the feel of
every session, even though the [control checklist](upstream/interface-checklist.tsv)
already counts most of these commands as available.

## Evidence and limits

I compared the retained [AMC forms and handlers](../src/original/Movie%20Catalog/)
with AMC Python using the five-movie sample. I inspected Linux Tk under Xvfb
at 1200 × 780 with fresh preferences, then with side-by-side and inline
editing enabled. I inspected the editor, Preferences, Statistics and print
settings, and checked Chromium with editor access at 1200 × 780 and the
catalog at 390 × 820. These are sample measurements. Window decorations,
font rendering and DPI vary. Secondary workflows below also use source
inspection. No original Windows executable or physical phone was tested.

The original `main.dfm` design has a 958 × 594 client area, a 200-wide
left panel, a 545-wide central information panel and a separate Extras
dock. The picture window is docked under the list. Find has a bottom dock.
These are designer dimensions. Runtime choices and saved settings change
them. Use the proportions as a starting point, with content-based minimums.

## First implementation pass

Offer a reversible **Classic AMC** preset. Keep existing preferences and
customized layouts intact. Show a preview, allow reset and offer the preset
during setup. The diagram shows the proposed wide layout.

```text
File   Edit   Movie   Get information   Picture   Tools   View   Help
[File commands]   [Movie commands]   [Lookup]   [Picture]   [More]
┌────────────────────┬──────────────────────────────────┬───────────────┐
│ #   Title          │ Movie    Custom fields    HTML   │ Extras        │
│ 1   The Last…      │ Original title  _______________  │ Name   Type   │
│ 2   Café Meridian  │ Translation     _______________  │               │
│ 3   Night Ferry    │ Year ____   Length ___  Rating _ │               │
│                    │ Director ______  Country ______  │               │
├────────────────────┤ Cast __________________________  │               │
│    Fitted cover    │ Description       Comments       │               │
│    Picture tools   │ Media             Video          │               │
└────────────────────┴──────────────────────────────────┴───────────────┘
Find when open                                          Next   Close
Visible / Total     Selected     Checked     Current movie     Modified
```

| Priority | What changes | How to tell it works |
| --- | --- | --- |
| 1. Workspace | The default Tk list sits above details. Combine the two existing [Movie list switches](desktop-editor.md) in one preset. Make the split live, retain divider positions and let Extras collapse first. | Select ten movies with arrow keys. The record and cover follow without opening dialogs or shifting the divider. Reopen and check the same proportions. |
| 2. Record layout | The inline editor gives Year and Title equally wide rows. Follow `framemovie.dfm` and its Main, Media and Video panels. Pair short values, align labels, keep titles full width and grow Description and Comments with the window. | A user can see both titles, year, rating, director and category together at 1200 × 780. Tab order follows the visual order. Smaller panes wrap whole field groups. |
| 3. Picture and Extras | The sample cover was cropped in the short bottom pane. Use the left picture dock, preserve aspect ratio and separate fit from actual size. Keep Extras visible beside the movie when space permits, with a tab fallback. | Portrait, landscape, missing artwork and Extra artwork follow selection. Resizing cannot hide the bottom edge of a fitted cover. |
| 4. Toolbar | The desktop file row, path, search, filters and movie row put the grid header around y=177. Use the original grouped toolbar order, small icons, separators, optional labels, accessible names and overflow. Put the path in the title or tooltip. Retain the existing user bitmap option. | At default scale fit the menu and common commands into two rows. Test translated commands at 150% and verify every overflow item by keyboard. |
| 5. Find and status | Separate quick Find from persistent filtering. Reuse the bottom Find position from `ToolbarFind`. Give counts and modified state stable status panels instead of one changing sentence. | Escape restores row focus. Find Next keeps the filter and checks. Distinguish active movie, selection, checked rows and unsaved changes without relying on color. |

## Second pass across the application

| Area and original reference | Recommendation | Verification |
| --- | --- | --- |
| 6. List and thumbnails, `ListView1`, `PanelThumbs` | Give the narrow list its own column profile. Keep number, title and check state visible. Reserve wide columns for the stretched grid. Align headers with values and use a thin tag marker alongside selection. | Long titles, identical titles, checked and borrowed movies remain distinguishable. Switching modes retains focus and scroll position. |
| 7. Menus and keyboard, `ActionList1`, `PopupMovieList` | Use the same command order, icon, shortcut and disabled state in menus, toolbars and contextual actions. Show a status hint for the focused command. | Compare no selection, single selection, multi-selection and draft states. Dismissing a popup returns focus to its source. |
| 8. Dialogs, `options.dfm`, `number.dfm` | Standardize category widths, section spacing, hints, default buttons and bottom actions. Keep the active category highlighted when focus moves into a field. Check punctuation glyphs under Linux font substitution. | Exercise Enter, Escape, Alt keys and Help in English, Spanish and French. Verify actual Windows text rendering before changing fonts globally. |
| 9. Scripts, `getscript.dfm` and result forms | Keep the script list next to options and field limits. Put progress, run, stop and confirmation in stable positions. Keep the editor, watches and output visible through the preview transition. | Run a multi-movie lookup, change one check, inspect source, return and confirm without losing selections or repeating requests. |
| 10. Printing, `printform.dfm` | The current settings form opens a separate viewer. Restore the split template list and live page preview with a shared toolbar. Put advanced formatting behind the designer. | Changing a template, sort or page updates one viewer. Test long text, missing art, page lists and group breaks against printed PDF output. |
| 11. Statistics and loans, `stats.dfm`, `loan.dfm` | Keep the existing statistics category list. Move chart commands beside the chart as in ToolbarGraphOptions. Use resizable borrower, loan and history panes with contextual commands. | Switching categories retains movie scope. Selecting a borrower updates the loan list without moving the active row unexpectedly. |
| 12. Import, export and pictures, `import2.dfm`, `export.dfm`, `picturesmanager.dfm` | Align format selection, movie scope, picture inclusion and ordering across dialogs. Put source and destination previews beside their controls, with a consistent review area. | Change format and back, review destination conflicts and cancel. Check retained choices and that no files changed. |

## Browser priorities

Keep the same command vocabulary and active record as the desktop. Use
browser history, link semantics and touch targets where they help.

| Area | Observation | Proposed change |
| --- | --- | --- |
| 13. Navigation | The wide catalog has two dark header rows, a menu strip, a tools sidebar and several repeated routes. | Combine identity, catalog and account into one slim row. Use the menu and a customizable toolbar for commands. Make the sidebar collapsible and remember it. Preserve Bugs between Preferences and Help. |
| 14. Table | The first movie starts near y=378 at 1200 × 780. The Actions cell alone uses about 180 pixels per row. | Combine filters and sort, reveal batch commands on selection, keep a compact Edit icon and disclosure in the row, and show a docked record on wide screens. Keep right-click, keyboard access and manual column resizing. |
| 15. Editing | The standalone editor uses a large command card and separate field tabs. The title area competes with navigation. | Keep Save, Cancel, previous, next and the movie identity together. Reuse the desktop field groups in both docked and full editors. Preserve drafts and return to the same catalog row. |
| 16. Mobile | At 390 × 820, the table starts its first movie around y=657. The Mobile list switch is above selection and batch controls. | Start new phone users in the existing mobile list. Respect stored choices. Use one search row, a filters disclosure and contextual selection tools. Aim for two movie titles visible before scrolling. |

## Comparison protocol

1. On a Windows installation, capture AMC 4.2 and AMC Python with equivalent
   catalogs, fonts, language and DPI. Record version, dimensions, theme and
   any saved layout. Include 1024 × 768 and 1366 × 768 at 100%, 125% and 150%.
2. Compare empty, selected, checked, filtered, editing, busy and error states.
   Record the first visible row, fully visible fields, cover bounds, clicks
   to edit and focus after cancel. Check splitter persistence after restart.
3. Repeat with accented titles, a long path, missing pictures, custom fields,
   Extras and a large catalog. Check high contrast and keyboard-only use.
4. Repeat the [web layout checks](ui-ux-audit.md) and test real touch input.
   Check browser Back, zoom, opening a title in a new tab and editing offline
   when a connection drops. Never silently discard a draft.

The twelve functional differences remain separately tracked. Keep unique
movie IDs, recoverable originals, explicit script approval and checked database
queries while improving presentation. These recommendations are design work
to schedule, not a claim that the preset or redesigned windows already ship.
