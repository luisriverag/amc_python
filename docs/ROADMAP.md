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

## Expand AMC script compatibility

The native installers and optional Extras ZIP include only scripts verified by
the packaged smoke test. Core website importers remain in the test set until
they can be verified individually.

- [x] **Run a genuine shared unit against a recorded response.** The retained
  `JsonUtils.pas` now decodes a JSON title through the runner, including escaped
  Unicode. The run exercises the supported `StringUtils1` functions, Pascal
  loop control, and AMC string and HTML helpers.
- [ ] **Run the IMDb actor-image importer end to end.** Complete the remaining
  Pascal syntax and shared-unit calls used by the retained script. Exercise
  request replay, actor selection, and supplementary picture handling. Compare
  the changes against a recorded original AMC run.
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
