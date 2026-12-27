# Familiarity for returning AMC collectors

A collector opening AMC Python should recognize their collection, find the
commands they use every day and know what will happen when they save.
Use this page alongside the [original interface comparison](ROADMAP.md#original-amc-42-interface-parity)
and the [1.0 release decision](V1_PLAN.md#release-decision).

## Where familiar options moved

| Original AMC task | Python desktop | Web editor |
| --- | --- | --- |
| Compare numbers in titles | Preferences → Displayed title | [Preferences → Catalog page](web-natural-order.md) |
| Customize toolbars | Customize Toolbars | [Workspace](web.md#catalog-workspace) and Quick Commands |
| Set image sizes and JPEG conversion | Preferences → Movies and pictures | [Picture defaults](web-picture-settings.md), with separate controls for each source |
| Edit Internet search addresses | Edit Search Addresses | [Shared settings → Search site links](web-search-sites.md) |
| Keep a preferred layout | Desktop workspace | [Screen profiles](web-preferences.md#set-up-a-phone-and-a-desktop) or a named Workspace |
| Choose script language | Script Manager → Language | [Script preferences for this session](web-script-preferences.md) |

See the [full category comparison](web-preferences-audit.md) for storage
locations and remaining differences.

## First minute

Give a returning collector a disposable copy of a familiar catalog, including
its artwork. Start with a fresh profile. Ask them to open the copy, find a
movie they know and show where they would edit it. Avoid naming commands
or pointing at controls. Record the first place they look, any hesitation,
and whether they reach the editor without guidance.

Aim for one minute from the first usable window. Record loading time,
input method and accessibility needs separately. Timing helps identify
friction. The acceptance decision depends on independent completion of
supported tasks. Repeat with the collector's preferred layout and language.

## Ten acceptance checks

All ten checks start **open**. Run them with an experienced collector in
[session S02](V1_PLAN.md#who-to-involve-and-how-to-test). Use S01 to compare
first impressions with a new collector and S03–S05 for access and language
checks. The task IDs refer to the [collector tasks](V1_PLAN.md#collector-tasks).

| Check | What the collector should be able to do | Evidence to record |
| --- | --- | --- |
| 1 · Open my catalog | Open a supported copy and identify its location. | U02, U03 · Compare movie counts, numbering, accents and a known record. |
| 2 · Keep my work | Find posters, Extras, custom fields, templates and personal scripts. | U01, U11, U12, U16 · Compare paths, field order and sample values. Record any unsupported items and advance warnings. |
| 3 · Recognize the window | Locate the movie list, details, pictures, search and edit controls. | U10 · Record the first-minute attempt and any command the collector had to look up. |
| 4 · Use familiar keys | Find the next match, move through movies, edit, cancel and undo. | U06, U09, U30 · Check text focus and list focus separately. Note OS shortcut conflicts. |
| 5 · Arrange my workspace | Choose columns, layout, grouping, toolbar commands and preview size. | U10 · Compare the result with the collector's usual arrangement. |
| 6 · Resume where I stopped | Reopen the catalog and return to the same working set. Switch catalogs and come back. | U02, U10 · Compare filter, sort, focused movie, selection, scroll position and panes. Check for settings leaking between catalogs. |
| 7 · Enter movies efficiently | Add two editions, edit one and attach an Extra. | U05, U12 · Count repeated typing, wrong defaults, duplicates and unexpected navigation. |
| 8 · Recover from mistakes | Cancel an edit, undo a batch change and restore a backup separately. | U04, U07, U24 · Compare changed and untouched records and linked pictures. |
| 9 · Know what was saved | Predict which file will change, save, reopen and identify a failed save. | U04, U07 · Verify the file contents and whether the collector can retry safely. |
| 10 · Finish my usual work | Complete a routine chosen before the session, such as lending a copy or applying a supported script. | U13, U18, U29 · Record every step that required coaching, a workaround or reopening original AMC. |

Use one row per check and candidate. Keep private catalogs, paths, credentials
and identifying screenshots out of public reports.

| Build and platform | Session and check | Expected behavior | Observed behavior and help needed | Result | Evidence, owner and follow-up |
| --- | --- | --- | --- | --- | --- |
| | | | | Open | |

Use **Pass** for an independently completed task with the expected outcome.
Use **Blocked** for an essential task that could not be completed safely.
Use **Excluded** only for an explicitly reviewed scope decision. Record
cosmetic differences and optional improvements separately. Keep untested
checks open and retest failures on the corrected build.

## What to verify first

These behaviors exist in the development branch. Compare them with original
AMC using the [desktop guide](gui.md) and [browser guide](web.md).

- Type a title prefix in the movie list. Use F3 and Shift+F3 for matches,
  saved filters and search history. Check whether people can find these
  without opening Help.
- Try Ctrl+D on a sample movie. Check what the new copy inherits and how
  the collector distinguishes it from the original edition.
- Change the layout, toolbar, sort and columns. Desktop preferences remember
  the last catalog, a selected movie number and list scroll position.
  Full per-catalog session restoration remains open.
- Compare checked flags with temporary selection in the table and poster
  grid. Preview a batch edit, check counts, cancel, apply and undo.
- Confirm that saving an edit writes to the working file immediately.
  Verify that a read-only import and a failed write are easy to recognize.

## Release regression checklist

Repeat on every candidate. Record the build and previous comparison build,
OS, Tk version, display scale, language, input method, catalog size and
tester. Use disposable data on the same machine. For each task record
clicks, keyboard actions, elapsed time, longest visible stall, focus after
completion and any workaround. Count a shortcut chord as one action.

- [ ] Run the first-minute exercise and record outcomes for all ten checks.
- [ ] Try [Get started](getting-started.md#try-the-desktop-changes-after-rc-1)
  twice with a fresh profile. Verify the second launch skips the dialog.
- [ ] Find an old command by name and repeat with the mouse. Check Tab,
  Escape, Enter, focus, large text and the collector's preferred layout.
- [ ] With networking off, edit the sample, undo, close and reopen. Restore
  its archive elsewhere. Compare linked and embedded artwork and loan data.
- [ ] Preview a migration, cancel, then complete it. Test a missing picture
  and a write failure. Check the original files and practice recovery.
- [ ] Compare the keyboard run below and a manual mouse run with the previous
  build. Investigate extra actions, unexpected focus changes and slowdowns.
  Record an issue, owner, priority and retest result for each regression.
  Document any deferral in the [release decision](V1_PLAN.md#release-decision).

Run `python tools/ux_check.py` from a development install with a display,
or `xvfb-run -a python tools/ux_check.py` on headless Linux. The Linux
Python 3.12 CI job logs JSON for search, edit, save and Undo. The initial
route takes 13 keyboard actions and zero clicks. It checks focus and reloads
the saved and restored titles. Timings include event processing and disk
checks. Compare repeated runs under matching conditions. Collect human
feedback separately.

For the full desktop catalog switch run
`xvfb-run -a python tools/ux_check.py --restore 100000` on Linux.
The check uses synthetic movies with persistent IDs, selects two rows
79% down the list, switches to a second catalog, then returns. It checks
selection, keyboard focus, active tab, row count and scroll position.
The JSON timings include loading the file and rendering the table.
The regular Ubuntu Python 3.12 CI run logs both desktop checks.

For the web pages run `python tools/ux_check.py --web`, or `--layout` to measure
them in Chromium. See [Browser accessibility check](web.md#browser-accessibility-check).

## Proposed improvements

Use observations from the checks above to prioritize these proposals. The
[roadmap](ROADMAP.md#familiarity-priorities) identifies the first work to try.
Individual ideas below do not become release requirements automatically.

| Area | Ideas to evaluate |
| --- | --- |
| First launch | Offer Open existing catalog, Create, Continue, Explore a sample and Restore backup. Let returning users bypass the welcome screen permanently. |
| Original AMC habits | Compare menu order, icons, right-click actions, double-click behavior, mouse wheel, stretch list and automatic stretching. Test direct checkboxes and right-click color tags in both list and poster views. |
| Workspace | Remember pane sizes, active tabs, selected movies, filters, dialog positions and scroll position per catalog. Recover off-screen windows after disconnecting a monitor. Separate Reset layout from Reset preferences. |
| Navigation | Add expandable groups, formatted titles, alphabetical jumps, recent searches beside Search, back and forward history, tooltips for clipped values and configurable thumbnail captions. |
| Fast entry | Suggest existing names, countries, categories and languages. Offer defaults, calendar pickers, inline edits, Previous and Next inside the editor, and duplicate warnings that allow legitimate editions. |
| Movie details | Explore star ratings, spell-checking, clickable cast and genre filters, quick previews, edit history and navigation between editions. Distinguish manual values from imported metadata and warn before replacing them. |
| Pictures and Extras | Improve missing-poster placeholders, image rotation and straightening, relinking and image naming. Compare Extra numbering, grouping, sorting, checkboxes and removal prompts. |
| Browsing | Try favorites, pinned collections, recently added, edited and watched lists, customizable information panels and full-screen poster browsing. |
| Confidence | Show save and backup outcomes, progress and cancellation for long work, and Undo where supported. Protect unfinished drafts, explain disabled actions and offer recovery history, format warnings and actionable error messages. |
| Access and polish | Check keyboard conflicts, Enter, Escape, Tab and Delete, focus after refresh, large text, high contrast, smooth resizing, localized dates, numbers and plurals, consistent button order, contextual help, window titles and offline feedback. |
| Migration | Evaluate file associations, drag-and-drop opening and importing compatible preferences. Preserve numbering, field definitions, picture folder conventions, scripts and templates. Provide a migration report and a tested route back to the original files. |

### Optional workspace presets

Start by trying **Classic AMC** with returning collectors. Compare it with
**Modern** for a simpler layout, **Collector** for editions and Extras,
**Library** for inventory and loans, **Cinema** for posters and playback,
and **Accessible** for larger type and stronger contrast. Preview changes
before applying a preset and let users restore their previous layout.
Keyboard access and readable focus must work in every layout.
