# Classic AMC inspection, 30 December 2026

## Follow-up on the 15 inspection areas

The [inventory](amc-menu-inventory.tsv) and numbered inspection sections below
preserve the **before** measurements. This follow-up compares the same
sample after the Classic changes. The menu inventory includes commands in
closed branches. Counts are not a measure of how many features are implemented.

| Area | Classic behavior after the inspection |
| --- | --- |
| 1. Menu order | File, Movie, Display, Tools, Help on desktop and web. Desktop File starts with New, Open, Save and Save as. Python-specific commands remain available in secondary groups. |
| 2. Nested commands | Both surfaces reach Display → Groups formatting → Kind of rounding. The choices change the active grouping settings. Display also exposes sort and group fields. |
| 3. Keyboard | Desktop restores Ctrl+N for New catalog, Alt+Insert and Alt+Delete for movies, F6 for script lookup and F11 for Stretch List. See [the shortcut guide](desktop-workspace.md#classic-amc-commands). |
| 4. Main toolbar | The default desktop row has 25 commands in seven groups. Save follows Open. Separate arrows offer recent catalogs and information sources. The web toolbar respects session permissions. |
| 5. Movie editor | Media comes first. The original and translated titles share rows with user rating and rating. Director follows. Notes expand on focus. |
| 6. Web density | At 1024 wide the first movie starts 144 pixels earlier and the first row is 43 pixels shorter. |
| 7. Mobile selection | Select movies expands the selection tools. At 390 wide the closed panel uses 50 pixels instead of 144. |
| 8. Pictures | Enable the Picture toolbar for Select, export artwork, Copy, Paste, Clear and dock controls. The Movie → Picture menu exposes the same operations. |
| 9. Context menus | The movie popup groups movie, picture, selection and display operations. Check state and disabled actions use the current selection. |
| 10. Preferences | The category pane starts at a scaled 172 pixels with a one-pixel divider. The heading follows the selected page. |
| 11. Scripts | The editor groups run, stop, breakpoint, stepping, inspection and file controls. Commands that need a paused script depend on debugger state. |
| 12. Reports | The preview has a template list beside the page and 18 toolbar positions including separators. Check template switching, page fit and zoom with real reports. |
| 13. Other windows | Loans groups borrower actions with check-in and check-out. Statistics has chart options. Extras keeps frequent actions visible with overflow for narrow panes. |
| 14. Icons and text | New toolbar glyphs follow the current icon setting. The split arrows use a drawn triangle. Labels in the inline form share a right edge. |
| 15. Scaling | Automated Tk tests request 96, 120 and 144 DPI at three widths and check toolbar overlap, overflow, Find and the status bar. Native comparison with AMC at each Windows display scale remains open. |

### Measured changes

Linux Tk at 1200 × 780 with a 526 × 606 inline editor. Media label moved
from y=808 to 63, Director from 337 to 189, and file path from 884 to 561.
The two rating boxes now align at x=450 and are 54 pixels wide. This uses
the editor viewport as the coordinate origin. The extra editable display
title and the expandable notes are specific to AMC Python.

Chromium with a mouse, English, Classic workspace, 780 pixels high.
On phones the title precedes the other fields, so the phone measurement
tracks the title itself.

| Width | Measurement | Before | After |
| ---: | --- | ---: | ---: |
| 1200 | First row y / height | 284 / 38 | 272 / 38 |
| 1024 | First row y / height | 432 / 81 | 288 / 38 |
| 958 | First row y / height | 432 / 81 | 288 / 38 |
| 850 | First row y / height | 425 / 81 | 304 / 38 |
| 390 | First title y / height | 640 / 44 | 454 / 44 |

For final sign-off, run the side-by-side captures in section 6 on a
Windows desktop. Check translated menus, tab order, high contrast, hover
and pressed states, and touch targets on a physical phone. Automated
geometry checks cannot establish exact rendering on those devices.

## Original findings before the follow-up

**The largest differences are muscle memory and space.** Ctrl+N, F6 and
F11 perform different jobs. The first movie in the Classic browser view starts
below six bands of controls. The desktop editor still pushes media data a
full screen below the title. Correct these before spending time on icon color.

[Menu inventory, 955 rows](amc-menu-inventory.tsv) ·
[Prior review and setup](amc-look-and-feel.md) ·
[Functional equivalents](upstream/interface-checklist.tsv)

## What was measured

The reference is the retained [AMC 4.2 source](../src/original/Movie%20Catalog/).
I read the form definitions, action captions, shortcuts and linked submenus.
I measured AMC Python in English using Linux Tk under Xvfb with Classic
enabled and Chromium with an editor session, the sample catalog and movie
1 selected. The main comparison uses commit `117c37a` with the bottom bar
correction in this audit. Measurements are pixels relative to the client
area, excluding the native window frame. Tk's native menu sits outside that
area. DFM dimensions describe the designer, which Windows can rescale or
override. These differences are **targets for comparison**, not proof of
pixel errors on Windows.

The TSV lists 598 original declarations in 12 DFM files, 237 live Tk menu,
popup and toolbar rows, and 120 browser command and header elements.
Within each container the order is source or widget order. Filter on
`ToolbarMenu`, `Menu` or `Commands` to compare the main routes. Depth 1
is the top level. Ampersands mark original access keys. Dashes in empty
columns mean unspecified. Separators appear as em dashes. Bracketed object
names lack a fixed caption. The last column is the existing checklist route
matched by form, line and object. Verify it against the live rows before
using it as a menu path.

Original rows cover item classes under menu, popup and toolbar objects,
including hidden declarations. Linked subitems are recorded once at their
source. Dynamic entries, script-specific menus and commands added by code
can change the tree. Tk accelerator text is the displayed binding. Web
shortcut hints can be inside button labels. Web rows include controls in
closed disclosures. This inventory does not imply 955 distinct commands.

## 1. Menu structure

| Main surface | Depth 1 | Depth 2 | Depth 3 | Depth 4 |
| --- | ---: | ---: | ---: | ---: |
| AMC ToolbarMenu | 5 | 53 | 45 | 3 |
| Tk Menu | 6 | 147 | 35 | 0 |
| Web Commands | 12 | 96 | 0 | 0 |

The 12 web root controls include a sidebar toggle and three command or
workspace controls. Eight are command groups. Counts include separators
where present. They measure navigation, not functional parity.

| Original order and location | Observed mismatch | Classic correction |
| --- | --- | --- |
| File, Movie, Display, Tools, Help | Tk inserts Edit, puts Tools before View and renames Display. Web adds Edit, Get information and Picture at root. | Offer those five roots in order. Keep new actions under context-specific submenus and in command search. |
| File, `main.dfm` 1219–1257 | 13 direct entries become 34 in Tk. Get started precedes New. Recent Catalogs sits after Open. Properties precedes Print. | Restore New, Open, Save, Save As, separator, Print, Import, Export, Properties, separator, recent files, separator, Exit. Nest backup, migration and formats under their parent actions. |
| Movie, 1258–1363 | 16 direct entries become 35 in Tk. Add, Delete and Find moved to Edit. Previous and Next start Movie. Change Number is near its end. Web places Random under View. | Restore Add, Delete, Find, Random, separator and Change number first. Keep navigation controls with the record. |
| Movie → Picture | Original Display, Dock, separator, Select, Save as, Copy, Paste, Delete. Tk adds View, repair, management, export and two paste commands. Set and Clear are outside. | Restore the eight positions. Retain explicit system clipboard and batch choices in a secondary group. |
| Movie → Display extras | A direct toggle in AMC. The new dock changes to a tab based on width. | Give users an independent visibility toggle and remember it separately from available width. |
| Movie → URL and File Path | AMC has two parallel four-item menus. Tk interleaves link, clipboard, folder, export and player commands. | Restore Open, Open Folder, Copy and Browse in both branches. Use target-specific labels. AMC reuses some URL action captions in the DFM. |
| Movie → Get information | From files and From internet using a script are siblings. Tk exposes a script command beside IMDb. Web puts file rescans and NFO imports in a top-level group. | Separate current-record lookup from catalog import. Put both record actions together. |
| Movie → Search on internet | A dynamically populated submenu in AMC. Tk labels it Search on the Web. | Preserve site order, enabled state, punctuation and the empty-site case. Exercise a movie without a title. |
| Movie tail | Copy, Paste and Undo changes form the last group in AMC. Tk puts them among 32 Edit entries. | Add routes to the same handlers with state and shortcut hints synchronized. |
| Display → Sort by | Ascending, Descending, separator, Advanced are distinct items before dynamic fields. Tk uses Sort Movies and column headers. | Show the active direction as a radio group, then Advanced and fields. |
| Display → Group by | AMC exposes None and inserts group fields dynamically. Tk's View → Groups shows Group Options and expand/collapse. | Keep None and the selected field visible without opening a dialog. |
| Display → Groups formatting | The original contains None, extraction by 1–5 letters, year and year/month, and seven rounding scales from thousandths through thousands. | Expose choices in their original order with separators. Keep the existing options window for detailed settings. |
| Display → Groups formatting → Kind of rounding | `main.dfm` 1512–1533 has a fourth level with Down, Nearest and Up. Neither live tree has that depth. | Use the same stored rounding value as Group Options. Test one active radio item and keyboard traversal back to the parent. |
| Display tail | Stretch list, Grid, Grid fields, Thumbnails, HTML and Select HTML are neighbors. Tk distributes them across View, Tools and a layout combo. | Regroup them and include Browse and installed templates under Select HTML. Keep the user's selected template. |
| Tools, 1567–1598 | Manage fields, pictures, scripting, renumber, loans, statistics, HTML editor, separator, preferences and language become routes under File, Movie, Tools and Preferences. | Restore the ten positions. Move analysis, synchronization and maintenance utilities to a secondary group. |
| Help, 1599–1611 | AMC starts with Help index, About and Versions. Tk starts with Find a Command and Where is this feature. Web also offers Bugs. | Keep core help first, preserve diagnostic access and retain Bugs between Preferences and Help in the web header. |
| Movie popup, 2386–2458 | AMC has 15 direct entries and eight nested declarations, plus linked submenus. Tk has 35 flat entries. Edit displaces Delete, and Loans displaces lookup. | Reuse the Movie cascades. Split Selected movies → Check/Uncheck from Select → Whole group/Checked/Unchecked. Restore Sort, Group and Formatting at the end. |

## 2. Keyboard and command feedback

Compare `ActionList1` in `main.dfm` against [shortcut defaults](../src/amc/shortcuts.py).
A missing accelerator label warrants a binding check before adding a key.
Keep custom mappings and respect OS and browser reservations.

| Key | AMC | Python desktop observation |
| --- | --- | --- |
| Ctrl+N | New catalog | Add Movie. This is the first conflict to address. |
| Alt+Insert, Alt+Delete | Add, Delete | Edit menu shows Ctrl+N and Delete. Check the original aliases with non-US keyboards. |
| Ctrl+I, Ctrl+E, Alt+Enter | Import, Export, Properties | No corresponding accelerator hints in the captured File menu. |
| F2, F8, F9, F10 | Number, Random, Loans, Preferences | These commands have no matching hints in the Linux menu. F10 can conflict with system menu activation. |
| F6, F7 | Internet script, file information | F6 moves focus. Script lookup uses Ctrl+F6. Restore both lookup paths together. |
| Ctrl+M | Movie file path action | Import Media. Separate opening a link from importing files. |
| Ctrl+Shift+V | Paste | Paste Selected Fields. Ctrl+V performs ordinary paste. |
| F11 | Stretch list | Full screen. Ctrl+F11 stretches the list. |
| Shift+F4, F4, F12 | Grid, thumbnails, HTML | No matching hints in the captured View menu. |
| F1 | Help index | Describes the focused control. Keep that accessibility command available. |

Retain the matching Ctrl+O, Ctrl+S, Ctrl+Shift+S, Ctrl+P, Ctrl+F, Ctrl+U,
Shift+F11, Shift+F12, Shift+F6 and Ctrl+F12 actions. Preserve Ctrl+Shift+C
as a copy alias. Test underlines after Alt, arrow navigation into submenus,
Escape one level at a time, disabled items with no selection, right-click
on an unselected row, Shift+F10 on a multi-selection and focus after closing
a child window. Check that the status hint clears even if the command moves
focus while the pointer remains over it.

## 3. Desktop geometry

At **958 × 594**, after explicitly setting the Classic split to 30%, these
are the original and observed rectangles. The picture row measures the slot,
not the image content. Widths and heights exclude native decorations.

| Element | AMC x, y and size | Tk x, y and size | Consequence |
| --- | --- | --- | --- |
| Top dock / command row | 0, 0 · 958 × 25 | 10, 10 · 938 × 28 | 10 px outside inset on each side. The list starts at y=42 instead of 25. |
| Left list | 9, 25 · 200 × 316 | 10, 42 · 266 × 253 | 66 px wider and 63 px shorter, with a separate scrollbar. |
| Picture dock | 9, 343 · 200 × 172 | 10, 314 · 281 × 181 | Cover starts 29 px earlier. Its 40% height share costs list rows. |
| Movie information | 211, 25 · 545 × 490 | 296, 42 · 652 × 453 | Starts 85 px farther right. The extra width fails to recover the lost vertical space. |
| Right Extras dock | 756, 25 · 200 × 490 | Tab at this size | AMC shows all three regions at its design width. Offer a narrow list and a user-pinned Extras panel. |
| Status | y=572 | y=563, height 21 | Compare the segmented counts, path, read-only state and keyboard hints at different scales. |

**Corrected during this audit.** At 760 × 480 the list displaced Find and
status. At 958 × 594 the status row disappeared. The bottom controls now
reserve their space before the list expands. Retesting put Find at y=385
and status at y=449 on the smaller window. See the [regression test](../tests/gui/test_gui_classic.py).

Further checkpoints with the same split:

| Client size | List | Details | Extras tree | Cover slot |
| --- | --- | --- | --- | --- |
| 760 × 480 | 207 × 185 | 513 × 339 | Tab | 222 × 135 |
| 1024 × 768 | 286 × 358 | 698 × 627 | 207 × 274 | 301 × 250 |
| 1200 × 780 | 339 × 365 | 821 × 639 | 248 × 296 | 354 × 255 |
| 1366 × 768 | 389 × 358 | 937 × 627 | 287 × 290 | 404 × 250 |

The 1024-wide case is only eight pixels above the current Extras threshold.
Inspect both sides of that breakpoint, especially when DPI or a scrollbar
changes. Avoid moving the active Extra into a hidden tab while editing.

## 4. Toolbar, editor and secondary windows

### Main toolbar

In `main.dfm` from line 993, ToolbarMain has 52 top-level slots. Of these,
31 lack an explicit Visible=False, including six separators. Check this
default sequence on a fresh Windows profile. Each line ends at a divider.

1. New, Open with recent files, Save, Print, Export
2. Add, Delete, Find, Random, Display picture, Display extras
3. Copy, Paste
4. Get information with a drop-down
5. Sort by, Group by, Stretch list, Grid, Thumbnails, HTML
6. Manage fields, Loans, Statistics, Preferences
7. Help index

Classic Tk has 14 buttons at 28 × 28 with two-pixel gaps and one divider.
Open, Save As, Import, Import Media, Export, Backup, Restore and Preferences
precede Add, Edit, Remove, Toggle Checked, Undo and Redo. **The second
button invokes Save As** where a returning user might expect a quick save.
Give Save its own slot. Restore the split arrows and distinguish clicking
Open from expanding recent files. Preserve custom layouts.

Compare ToolbarPicture separately in docked and floating states. Check
Select, Save as, Copy, Paste, Delete and Dock in that order. Compare
glyph baselines, hover edges, pressed offsets, disabled artwork, focus
rectangles and the tiny gap beside split arrows at 100%, 125% and 150%.
Classic uses `[x]` for checked rows. Check centering against the original
checkbox. The Advanced Search ellipsis also needs a font fallback check
under Xvfb.

### Movie editor

AMC starts with Media (533 × 72), Main (533 × 266 at y=72), then Video
(533 × 120 at y=338) in `framemovie.dfm`. The table uses **local** Main
coordinates for AMC and scroll-content coordinates for Tk at 1200 × 780.
Do not subtract the two y values as if they shared an origin.

| Field | AMC x,y and size | Classic Tk x,y and size |
| --- | --- | --- |
| Title | Original title starts the block | 114,63 · 390 × 23 |
| Original title | 104,2 · 257 × 21 | 114,88 · 390 × 23 |
| Translated title | 104,26 · 257 × 21 | 114,113 · 390 × 23 |
| Director | 104,52 · 257 × 21 | 114,337 · 390 × 23 |
| Year | 306,148 · 55 × 21 | 114,138 · 91 × 23 |
| Rating | 448,26 · 55 × 21 | 260,138 · 77 × 23 |
| User rating | 448,2 · 55 × 21 | 426,138 · 78 × 23 |

The 526 × 606 viewport puts Media at y=808, file path at 884 and file
size at 1084. Restore the media band above the titles and stack the two
ratings on the right. Align labels on one right edge. Compare Description
and Comments with AMC's 424 × 21 rows at 104,220 and 104,244, including
the expansion buttons and the focus destination when collapsing them.
Keep the tab sequence in reading order after moving the fields.

### Secondary inspection targets

These are reference details to check in side-by-side captures. The main
window measurements do not establish which of these match at runtime.

| Window | Original landmarks and interaction to compare |
| --- | --- |
| Preferences | Category column 172 × 474, pages start at x=173. Check divider, highlighted category and focus after Apply. |
| Script editor | Run, Stop, divider, breakpoint, clear, Step over, Run to cursor, Evaluate, Watch, divider, file actions. Compare enabled states while paused. |
| Print | Script list 175 × 227 beside preview at 178,25 sized 586 × 401. Compare all 18 toolbar slots, including refresh, load, designer, print, page navigation, fit and zoom. |
| Statistics | Save, Copy, Options. Compare chart margins, legend wrapping and clipboard feedback. |
| Loans | Add, Delete, Check in/out, Options, Find next, Get borrower. Check focus after returning a loan. |
| Extras | Import, Add, Edit, Delete, Show picture, URL, Copy, Paste, Renumber. Compare floating and docked selection. |
| HTML template editor | ToolbarHTML contains 162 declarations including nested commands. Check submenu insertion at the caret and undo after insertion. |

## 5. Browser density

Chromium at 780 pixels high, mouse input, signed-in editor. Heights are
in CSS pixels. The first cell is the leading table cell of the first movie.

| Width and workspace | Header | Commands | Filters | First cell y | Cell size |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1200 standard | 42 | 46 | 88 | 324 | 125 × 38 |
| 1200 Classic | 42 | 46 | 48 | 284 | 116 × 38 |
| 1024 Classic | 66 | 84 | 62 | 432 | 85 × 81 |
| 958 Classic | 66 | 84 | 62 | 432 | 85 × 81 |
| 850 Classic | 66 | 84 | 62 | 425 | 117 × 81 |
| 390 Classic | 76 | 51 | 108 | 591 | 68 × 126 |

Classic saves 40 pixels at 1200. At 1024 the first movie starts **148
pixels lower** than at 1200 and each row more than doubles in height.
The title moves from 295,289 (127 wide) to 275,436 (112 × 44).
Move low-frequency commands into an overflow menu before wrapping both
bars. Keep the active filters visible when collapsed. Prevent action
buttons from setting the height of every row.

At 390 the selection band alone starts at y=398 and consumes 144 pixels.
The first title begins at 218,640 and occupies 133 × 44. Show a compact
selection summary with an expandable action list. A separate touch phone
emulation put the first movie at y=449 with two titles before scrolling.
Verify both input modes on hardware. Check 1049/1050, 850/851 and either
side of 650 with a long catalog name, translated labels and browser zoom.
Test keyboard access to overflow items and focus restoration on Back.

Tab titles now start with **AMC Python - Page**. Keep the catalog suffix
where present so users can distinguish open catalogs.

## 6. Order of work

1. Restore the five Classic roots, nested paths and keyboard defaults
   together. Test each command against its actual target, including
   disabled, checked and multi-selection states.
2. Restore toolbar order and split buttons. Rebuild the first editor
   screen around Media, titles, ratings and Director.
3. Recover the lost browser rows at tablet and phone widths. Add checks
   for first visible title and row height alongside overlap detection.
4. Capture AMC 4.2 and Classic on the same Windows machine with identical
   fonts, data, client size and scaling. Compare fresh and saved layouts,
   empty and populated catalogs, focused and unfocused controls, and
   docked and floating panels. Include 958 × 594 and 1024 × 768.
5. Repeat for the secondary windows above, nested menus open, with
   keyboard cues visible. Compare crops of borders, text baselines,
   separators and icons before assigning pixel tolerances. Record native
   Windows, Linux and macOS results separately.

## Display preferences and browsing context

This follow-up compares the retained source and the Python implementation.
The evidence covers controls and automated interactions. Native Windows
rendering, screen readers and physical phones still require manual checks.

| Original reference | Result and remaining differences |
| --- | --- |
| `options.dfm` icon set and color type, `main.dfm` ToolbarMain and PopupMovieList | The Classic toolbar accepts an AMC bitmap strip or PNG overrides. Disabled icons use a muted grayscale copy with the transparency mask retained. Separate light and dark blends and optional icons on every menu item remain different. Shift+F10 opens the popup at the focused row. |
| `main.pas` ActionStretchListExecute and AutoStretchList | AMC remembers the previous left width and applies independent grid and thumbnail switches. Classic now has both switches. Turn off grid stretch to keep details beside the grid. Returning from a stretched layout restores the divider. Grid field selection, column order and per-cell truncation are separate from stored values. |
| `options.dfm` CBCheckboxes, CBHotTrack, CBCheckboxesColor and CBCheckboxesInThumbs | Table and thumbnail checks update the same movie. Checked and selected scopes can differ in export and scripts. With checkbox coloring on, right-click cycles the pointed movie’s color in both views (`main.pas` ListView1ItemColorPick and ThumbsViewerMouseUp). Hot track underlines the pointed row in movies and Loans without moving focus (`loan.pas` LoadOptions). Custom palettes and native highlight rendering remain differences. Check the separate confirmation preferences for removal and Undo. |
| `framemovieextras.dfm` selected items, sort and renumber actions | The Extras list supports checked and unchecked selections, repeated group membership, saved columns, thumbnails and sorting with Undo. Renumber changes the order within a movie. Delete uses its own confirmation setting. |
| `options.dfm` CBSoftBorders, CBLogo and CBEnhScrollbars | Keep platform borders and scrollbars for theme and input compatibility. A startup logo and alternate scrollbar artwork are cosmetic differences. The current preset prioritizes command order and reading space. |

The [desktop display tests](../tests/gui/test_gui_display.py) exercise
saved views on catalog switch and restart, missing rows, renumbering,
selection after reload, and the visible position after editing. The
[Classic tests](../tests/gui/test_gui_classic.py) check grid and thumbnail
stretch independently. The [Extras suite](../tests/gui/test_gui_extras_view.py)
checks grouping, checked state, sorting and saved options. The
[Chromium touch test](../tests/integration/test_web_navigation.py) uses a
390 × 780 emulated touch viewport to verify chart scrolling and selection
with a single tap.
