# AMC Python roadmap

The next preview focuses on finding, editing, and returning to a movie with
the keyboard, including in narrow or scaled windows. Once the release commit
passes CI, publish a version tag and verify the downloadable packages and
signed container. Completed changes are in the [changelog](../CHANGELOG.md).
The [implementation plan](IMPLEMENTATION_PLAN.md) tracks port evidence and
the [compatibility matrix](compatibility.md) defines supported formats.

## Now — keyboard and layout verification

- [ ] **Verify the packaged Windows workflow.** Test opening or importing a
  catalog, searching, inspecting details, editing and saving, and returning to
  the same results. Include a filtered-out edit and a row moved by sorting.
  Use an empty catalog, a migrated catalog with custom fields and extras, and
  a large catalog with long titles and missing posters. Check wide and narrow
  windows at actual 100%, 125%, and 150% display scaling. Record the build,
  display settings, screenshots, and remaining clipping or focus issues.
- [ ] **Resolve and retest accessibility issues.** On Windows, record what
  Narrator announces for search, toolbar buttons, table rows, and Add/Edit
  Movie. Prioritize a keyboard path with meaningful labels through the
  frequent tasks. If Tk exposes only unnamed panes, evaluate an accessible
  control or equivalent navigation path and record any remaining limitations.
  On the web, verify actual screen-reader announcements, keyboard focus and
  return, WCAG AA contrast, and reflow at browser zoom. Track findings in the
  [UI/UX audit](ui-ux-audit.md).

## Next — publish the first tagged preview

- [ ] **Verify the release commit.** Confirm the Windows/Linux test matrix
  and package jobs pass on the commit selected for release. Open the Windows
  executable, spot-check the macOS and Ubuntu packages, and confirm the CI
  artifacts include the licenses and installation instructions. State the
  publisher-signing and notarization status in the release notes.
- [ ] **Publish a remote version tag.** Select the SHA after verification.
  Check where any existing local tag points before publishing it. Use a
  commit that contains the version-tag container workflow. Verify the
  published GHCR image by digest with Cosign and smoke-test its catalog
  endpoint. Link the built packages and record the verification in the
  [deployment guide](deployment.md).
- [ ] **Set the migration scope in the release notes.** State the verified
  native export combination of AMC 4.2.3.2 beta and Windows-1252. Link the
  [migration and recovery guide](getting-started.md#import-an-existing-collection)
  and describe how to back up the source catalog and linked images.

## Then — reduce friction in everyday workflows

- [ ] **Preserve browsing context.** Persist configurable desktop columns.
  Retain search, filters, selected rows, and the visible area where practical
  after edits, reordering, and reopening the app. Keep the result count visible.
- [ ] **Preview imports and clarify batch actions.** Before merging catalogs
  on desktop, show additions, skips, and replacements. Show selected and
  changed counts, report validation errors, and surface Undo where supported.
  Verify cancellation and failure-atomic saves on scratch catalogs.
- [ ] **Finish desktop and web visual design.** Define shared typography,
  spacing, focus states, and patterns for tables, filters, buttons, and feedback.
  Prototype catalog and movie-edit screens against the existing audit, then
  extend the patterns to import, export, and picture dialogs. Repeat the
  keyboard and narrow-layout checks and record before/after screenshots for
  empty, disabled, reload, error, and selected states.
- [ ] **Support removing or changing custom-field definitions.** Define what
  happens to populated values and defaults before enabling the action.
  Preview affected movies and verify that cancel, undo, and interchange
  exports preserve data and field order as intended.

## v0.6 script release gate

Tag v0.6 only after all 242 script entry points from the upstream Ant Movie
Catalog 4.2.3.3 standard installer are fully compatible. The publisher lists
its portable package as equivalent to the installer. The archive contains
242 .ifs scripts and 27 shared .pas units under Scripts/. See the
[upstream download page](https://antp.be/software/moviecatalog/download)
and the [filename inventory](upstream-script-inventory.md).

The amc_full.rar snapshot has SHA-256
936f4b7705217e652847a9c62e975c22e52195cbc6e9ea81d6f8c85d021853bb.

For each script, verify the outcomes against original AMC, including applicable
options, preview, apply and failure cases. Use reproducible fixtures and check
live providers where applicable. Track unavailable providers separately and
keep the release gate open while their functionality is unresolved. Verify
discovery and execution from the published installers.

Use the publisher's [current script feed](https://update.antp.be/amc/scripts/)
and [archive](https://update.antp.be/amc/scripts/archive/) to prioritize current
revisions for live testing. The installer inventory remains the release baseline.

Implement shared Pascal syntax and AMC host APIs so updated `.ifs` files
and their companion `.pas` units can run from disk. Use the original
installer scripts and representative revisions as runtime regression tests.

### Compatibility work

- [ ] **Implement the shared string-list APIs.** A no-network preview sweep
  of the 242 installer scripts on a synthetic movie found 148 stopped first
  at a `TStringList` declaration. The runner now supports in-memory list
  creation, text assignment, indexed access, and basic mutation. A follow-up
  sweep advanced past the declarations and exposed other blockers, including
  unsupported host calls. The runner now supports Pascal `var` parameters,
  text prompts, and loading script comments containing bytes outside CP1252.
  Verify provider responses and remaining list operations on original importers.
- [ ] **Replay the provider requests reached by the offline sweep.** With
  URL encoding, list pickers, and expanded Pascal grammar in place,
  182 of 242 installer scripts reached an HTTP or picture request in a
  no-network run. Run `python tools/audit_scripts.py PATH_TO_SCRIPTS --json`
  from an installed development checkout to reproduce the sweep and see
  the outcome for each file.
  Capture representative responses and compare catalog changes with the
  original AMC scripts.
  The original `AnimeNfo.ifs` passed preview, apply, and catalog reopen with a
  simulated details page. A separate simulated run also verified search-result
  selection and movie-picture embedding. Live provider behavior remains open.
  The original `BDFCI (FR).ifs` also extracted seven catalog fields from a
  simulated XML details response.
- [ ] **Resolve the remaining installer source errors.** The parser loads
  233 original scripts, including `ibs.ifs` and its semicolon-terminated
  shared unit. The original IBS script also passed a simulated search-to-details
  replay. The [corrected OMDb revision](../tests/fixtures/script-runtime/omdb.ifs)
  passes simulated IMDb ID and title-search imports and brings the parse
  count to 234 when substituted. Both providers still need live verification.

  | Script | Observed source error or pending check |
  | --- | --- |
  | `Cine5x (ES).ifs` | Malformed string literal on line 77. |
  | `Cinefantastico (ES).ifs` | Malformed string literal on line 77. |
  | `Cinemapassion.com (FR).ifs` | Parser reaches the `AnalysePageFilm` declaration while expecting a statement separator. Check the preceding routine against IFPS before changing it. |
  | `HKcinemagic.ifs` | Missing closing parenthesis in a `SetField` call. |
  | `IAFD.ifs` | Unexpected closing parenthesis in a string replacement. |
  | `Nautiljon.ifs` | Missing `then` before `SetField`. |
  | `Terra cine.ifs` | Two-word program identifier `Terra Cine`. |
  | `Zinema.ifs` | Stray `#` in a character literal on line 292. |
- [ ] **Verify and package color-tag descriptions.** The original
  `ColorTagDesc.ifs` preview works for all 13 colors, a parameter override,
  and an absent destination field. Record comparison with original AMC,
  apply and reopen results, and resolve redistribution before bundling it.

The native installers and optional Extras ZIP include only scripts verified by
the packaged smoke test. Core website importers remain in the test set until
they can be verified individually.

- [x] **Run a genuine shared unit against a recorded response.** The retained
  `JsonUtils.pas` now decodes a JSON title through the runner, including escaped
  Unicode. The run exercises the supported `StringUtils1` functions, Pascal
  loop control, and AMC string and HTML helpers.
- [ ] **Finish the IMDb actor-image importer.** The original script creates
  actor Extras with a simulated GraphQL response, with or without an embedded
  image. Verify live requests, other image settings, replacement of existing
  Extras, and equivalent results in original AMC.

- [ ] **Extend to the core website pack.** Resolve the shared units and host calls
  for the other retained IMDb, Allociné, Amazon France, ČSFD, Filmweb, OFDb,
  MyMovies, and ItalianMultisite importers. Verify each with recorded responses
  and a live lookup. Add a script to the installers only after its preview,
  apply, and failure cases pass.

## Before expanding compatibility claims

- [ ] **Additional native code pages.** Register a genuine fixture from
  another Windows ANSI code page. Verify accents, custom fields, and
  upstream open/save/reopen before adding the code page to support claims.
- [ ] **AMC 1.0–3.0 imports.** Register genuine fixed-record catalogs and
  sidecars. Verify legacy timestamps, embedded pictures, external pictures,
  and borrowers against those fixtures before claiming producer compatibility.
  Follow the [fixture procedure](../tests/fixtures/README.md).
