# UI/UX audit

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
