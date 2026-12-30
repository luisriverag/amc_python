# UI/UX audit

See the [AMC look and feel review](amc-look-and-feel.md) for the prioritized desktop and browser comparison.

## Classic AMC verification

The [menu tests](../tests/gui/test_gui_classic_menus.py) exercise nested
commands and saved shortcuts. [Secondary window checks](../tests/gui/test_gui_classic_secondary.py)
cover Preferences, Extras, Loans, Statistics, script tools and preview.
See the [measured changes](amc-visual-audit.md#measured-changes) for browser
widths and the native Windows comparison still needed.

The [desktop preset tests](../tests/gui/test_gui_classic.py) cover opting in
and out, Find, keyboard menus, divider restoration, command overflow and
the stretched list. The [dock tests](../tests/gui/test_gui_detail_docks.py)
exercise cover proportions, Extras and editing during resizing. The
[secondary pane tests](../tests/gui/test_gui_amc_panes.py) cover the script
library, page viewer, statistics, loans and transfer dialogs.

The browser sweep below was repeated during the workspace changes and
reported zero layout warnings across 270 combinations. Separate
[navigation tests](../tests/integration/test_web_navigation.py) exercise
Classic AMC and restoration. The sweep does not cover every user-defined
workspace or operating system font.

## Catalog and editor overlap checks

Run `python tools/ux_check.py --layout --language en` with Node Playwright and
Chromium, then repeat with `es` and `fr`. The sweep covers 45 visitor and
editor page states at 390 and 1280 CSS pixels. It measures visible portions
of text and controls inside scrolling regions and opens floating menus one
at a time. Opening all command menus together creates collisions the interface
itself prevents. Regular disclosure sections are still expanded together.
The December 30 pass found no remaining warnings in the 270 combinations
of page state, language and width. A deliberate button overlap still triggered
the detector. These checks cover the sample catalog and default text size.

The [navigation tests](../tests/integration/test_web_navigation.py) check
the Actions column, title links and inline edit buttons from 320 to 1280 pixels.
The [Preferences checks](../tests/integration/test_web_personal.py) resize a
French form across the sidebar breakpoint and verify the save controls remain
reachable. Retest touch scrolling and keyboard navigation on physical devices.

## Earlier checks

These are observations from specific builds and devices. For current
behavior see [desktop selection](gui.md#selection-and-catalog-shortcuts),
[web editing](web.md#enable-browser-editing) and [workspaces](workflows.md#personalize-the-desktop).
Record outstanding accessibility checks under [D5](V1_PLAN.md#work-register).

## Preferences on the development branch

The [device tests](../tests/integration/test_web_devices.py) exercise a 360-pixel
phone view, an 850-pixel tablet view, display transfer between browser contexts,
review before restore and picture default reset. [Search-site tests](../tests/integration/test_web_search_sites.py)
cover row controls and sample previews. [Live progress tests](../tests/integration/test_web_live_progress.py)
check a dismissible in-tab alert. The [Tk preference test](../tests/gui/test_preferences_pages.py)
checks that saving natural sort refreshes an open list.

For a physical-device pass, open the [screen profile example](web-preferences.md#set-up-a-phone-and-a-desktop)
with large text. Check focus order, touch targets, rotation and the settings
review dialog with a screen reader. Test system notifications separately over
HTTPS with permission granted and denied. These remain manual checks.

## Development after RC 1

The catalog and movie editor use system fonts, grouped controls and
visible focus. The light theme uses dark text (#17212b) on pale gray
(#edf1f5) with blue (#234f78) actions. The desktop keeps native controls
in System mode. The Dark workspace uses light stripes on a dark background
and a distinct focus border. Desktop row height follows the selected grid
font and density. Browser toolbars wrap and links retain their underlines.

- Linux Tk under Xvfb exercised secondary filter visibility and reset,
  keyboard field search, cancellation with a draft, focus and modal
  ownership, dark workspace colors, and toolbar fit at simulated 125% and
  150% scaling.
- Chrome 158 used private editor and reader sessions at 320, 390 and
  1280 CSS pixels. Table, Posters, Details, HTML, expanded filters, empty
  results and Add movie fit the viewport with a long title. The table
  scrolls inside its own region. Checks included saving and revoking access.
- axe-core 4.14.1 flagged small desktop selection and edit targets.
  After enlarging them, the seven states above at 320 and 1280 CSS pixels
  had no detected violations under the WCAG 2 A/AA, 2.1 A/AA and 2.2 AA
  rule tags. Keyboard checks also covered the skip link in forced colors
  and returning from an edit to filtered poster results.

These checks use touch emulation and synthetic catalogs. Physical touch,
spoken feedback, native display scaling, printer output and manual
installed-app checks still need review.

## First pass

Baseline commit `0c99dc2`. Checked in Chrome 159 on Windows at
1280 × 900 and 390 × 844 CSS pixels, at device pixel ratio 1. Samples
were an empty catalog, the retained AMC 4.2 expanded XML fixture, and a
150-movie scratch catalog with a deliberately long title and missing
posters. Windows Tk tests exercised the desktop edit dialog at 900 × 700
and 380 × 700.

| Priority | Workflow and reproduction | Change |
| --- | --- | --- |
| High | In the poster view at phone width, open a catalog with a long unbroken title. The baseline page grew to 1,666 CSS pixels in a 375-pixel content viewport. | Poster cards and detail headings wrap long titles. The updated table, poster grid and detail page fit the phone viewport. The table can scroll inside its own labeled, keyboard-focusable region. |
| Medium | Open an empty catalog, then search a populated catalog for an absent title. Both flows originally showed an empty results layout. | Distinct messages explain each state. Zero matches includes a link to clear filters. |
| Medium | Open Edit Movie to change a year, rating or watched date. The baseline put media fields before titles and split everyday edits across groups. | The first group holds titles, year, ratings and watched controls. Media and technical fields are grouped separately. |
| Medium | With an active filter and the desktop list scrolled down, edit the selected title so it no longer matches. The table originally jumped to the top. | Saving preserves the scroll position for the remaining rows. The edited row stays selected and visible when it still matches. |

The browser check also followed a poster to its detail page, confirmed the
return link preserved the layout, and verified a visible focus target for
the scrollable table. The first styling pass uses a dark catalog and detail
header, a bordered filter surface, consistent card edges and a high-contrast
focus outline.

Remaining audit coverage is tracked in the [roadmap](ROADMAP.md).
It includes packaged desktop layouts and scaling, Narrator and web
screen-reader announcements, browser zoom and contrast checks, and
macOS and Linux spot checks.

## Windows scaling and keyboard follow-up

Baseline commit `df9099b`. On Windows 10 22H2, Windows Tk tests used a
760 × 650 window with Tk scaling set to the equivalents of 125% and
150%. At 125% the Preferences button was clipped. At 150% Restore and
Preferences were hidden, and Clear filters and Redo were clipped.

The file, search-option and movie action toolbars now wrap when a row
runs out of room. Tests verify that the affected controls stay visible
at their requested size. The catalog path appears on its own line so
that its length cannot crowd out those controls.

A freshly built Windows x64 executable passed the native package smoke
test. In the interactive package, the scratch catalog opened and Ctrl+N
opened Add Movie. Windows UI Automation reported the catalog search
focus and the Add Movie title focus as unnamed panes. The Windows menu
bar exposed the File, Edit, Movie, Tools and Help names. The scaling
settings above were simulated in Tk tests. Actual per-monitor scaling
and control-by-control Narrator speech still need verification.

Chrome also passed keyboard search and reset at 320 CSS pixels.
Search in, View, Layout and Rows now expose explicit accessible names.
The test exercised the search shortcut, results status and the return
from no matches to the catalog table.

## Catalog return and contrast

Chrome on Windows verified keyboard navigation from page two to a movie and
back in both Table and Posters layouts. The return link restores focus to
the same movie link and preserves the page and layout. Both views fit a
320 CSS pixel viewport, with table overflow contained inside its own scroll
region. This is a narrow-viewport reflow check. Browser zoom and spoken
screen-reader announcements still need a separate pass.

## Windows release handoff

The Windows 10 handoff verified an AMC Python native save and reopen against
the expanded AMC fixture. The catalog retained two movies, the custom-field
definition and values, and the supplementary record. A scratch copy reopened
with both a linked poster and an embedded poster. The original AMC window
could not be controlled during this unattended check, so a save and reopen
through original AMC remains open.

A fresh Windows x64 executable passed the frozen launcher smoke test,
including the certificate bundle, catalog startup, 114 bundled scripts,
and both maintenance script examples. The build carries a supplemental
certificate-policy file when the build runtime's SSL module requires it.

Sampled contrast ratios for the catalog were 15.07:1 for white text on the
dark header, 8.53:1 for the primary button text, 7.15:1 for the result count,
and 7.52:1 for the focus outline against the page surface.

## Selection and keyboard review for v0.6.6

Reviewed commit `bd1ca05` on 17 December 2026. A scratch catalog held 30
movies, of which 26 matched the search. Desktop checks used Tk on Linux
under Xvfb. Browser checks inspected the rendered editor HTML for Table,
Posters, Details and HTML views and the JavaScript that handles selection.
Native macOS keyboard behavior still needs a hands-on check.

### 1. Keep text editing separate from movie commands

With 26 matches selected, focus Search, place the caret after the word
`Match` and type a space. The space appeared and all 26 records became
checked. Pressing Delete at the end of the field also opened a confirmation
to remove all 26 movies. The test declined removal and verified that one Undo restored all 26 flags.
The bindings in
`CatalogWindow._bind_shortcuts` apply to the entire main window.

Scope movie shortcuts to result widgets. Test Space, Delete, Undo and
Select All in Search, editable drop-downs, the table and thumbnail buttons.
Editing text must leave the catalog, selection and movie undo history intact.

### 2. Make Select All easy to find and clear

**Edit → Select Current Results** already selects all matching rows across
thumbnail pages. The test showed 24 tiles, selected all 26 matches, left
the four hidden movies out, and changed no checked flags. Ctrl+A in the
table left one row selected. The status bar showed the match count only.

- Label the command **Select All Results**. Bind Ctrl+A on Linux and
  Windows and Command+A on macOS while focus is in the movie results.
- Add **Clear Selection** and **Invert Selection** to Edit and the results
  context menu. Show a live count such as “26 selected · 26 matches · 30 total”.
- Keep selection temporary. Check and Uncheck persist movie data. Export
  already distinguishes All, Selected, Checked and Visible.
- Test zero results, one group, read-only catalogs, changed filters and
  multi-page thumbnails. Keep the viewport stable when selecting all.

### 3. Clarify web selection limits

In each authenticated editor layout, a page size of 25 produced 25 selection
controls on page one and one on page two. **Select page** checks only the
current page. Add **Clear page**, a live selection count and a visible limit
before running a script. A page may contain 250 movies, but script previews
accept at most 25. Preserve revision checks and require explicit scope before
offering **Select all matching movies** across pages.

### 4. Other menu gaps

The desktop still lacks **File → New Catalog**, **Find Next**, **Copy Movie**
and **Paste Movie**. Ctrl+N adds a movie. Keep that shortcut distinct from
creating a catalog. The [roadmap](ROADMAP.md) covers broader gaps including
picture clipboard support and print preview.

## 0.7.6 keyboard review

Linux virtual display checks cover command filtering, focus changes,
opening a movie dialog and two simulated scaling settings. The movie row
height follows the default font. F1 offers an explicit focus description
through a system dialog. Direct UI Automation and VoiceOver exposure of
individual Tk widgets remains unverified. Repeat with Narrator, Retina
scaling and hardware keyboards on packaged builds.

## 0.8.1 workflow review

Linux Tk tests covered localized Spanish and French startup, themes,
quick commands, saving and reopening a workspace, collection reports and
cancelling a comparison. Chrome with a fresh persistent profile signed in
to a private catalog at 375 CSS pixels. A 155-character title stayed within
the viewport. The browser registered one worker, loaded the manifest and
reported zero installability errors. A first run caught a blocked manifest.
The server now permits same-origin manifests and an HTTP regression test
checks both the page policy and manifest route.

Every row of the upstream checklist has been compared since then. The
[roadmap](ROADMAP.md#gaps-found-in-the-interface-review) has the current numbers
and the list of missing controls.
