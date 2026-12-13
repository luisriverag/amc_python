# Roadmap to finish the AMC Python port

This roadmap is forward-looking. Completed items belong in
[CHANGELOG.md](../CHANGELOG.md). The [compatibility matrix](compatibility.md)
records current support claims. The [implementation plan](IMPLEMENTATION_PLAN.md)
tracks the wider backlog. Historical Delphi trees, website-script execution, and
FreeReport are outside the release scope.

## Next

### M1 – AMC 4.2 Fixture Coverage: extend genuine-fixture tests to all remaining custom-field types and edge-case limits before the first tagged release.

- [ ] Additional custom-field type coverage: extend cross-format fixture tests to the remaining field types beyond List, Boolean, Date, and Borrower so every claimed type has genuine evidence.
- [ ] Additional ANSI code page: register a fixture from a second Windows ANSI code page if the release will claim multi-code-page support, using an independently configured Windows environment.
- [ ] Malformed-input boundary tests: extend corrupt-record tests to cover the remaining size and count budgets that currently lack fixture evidence, with deterministic diagnostics and meaningful offsets.

### M2 – Interchange Round-Trip: resolve all remaining format-conversion losses between native, XML, JSON, and CSV so every field round-trips without data loss.

- [ ] XML FormattedTitle retention: define when AMC computes its formatted title and preserve a supplied XML FormattedTitle through all conversion paths so comparisons are unambiguous.
- [x] Multiline-text XML import preserves line breaks in custom-field attributes from AMC format 42 exports. Verified against the genuine custom-values fixture and conversion to native AMC.
- [ ] Remaining custom-field type conversion: cover the remaining field types in the native↔XML↔JSON round-trip tests to match the extended fixture set.

### M3 – Windows Desktop Quality: complete keyboard, accessibility, and display audit on Windows so the desktop app is verified on its primary platform.

- [ ] Windows real-display regression check: recheck keyboard navigation, focus restoration, edit validation, import/export dialogs, and picture operations, retaining existing Linux real-display coverage in CI.
- [ ] Windows Narrator accessibility audit: walk the catalog list, toolbar, search, and key dialogs with Narrator; record announced names, focus transitions, and any controls with missing or misleading labels; retest any fixes with Narrator.

### M4 – Engineering Release: reach clean package checks, complete documentation, and evidence-backed promotion of the native writer for the first tagged release.

- [ ] Clean CI matrix: run check.py and check_package.py in clean Windows and Linux checkouts and confirm hosted runs pass across all supported Python versions.
  The multiline XML commit passed all four Linux jobs and one Windows job. The
  other Windows jobs hit transient access-denied errors during simultaneous
  atomic replacement. The storage writer now retries Windows replacement
  briefly. Verify the fix in the next hosted run.
- [ ] Release robustness: verify interrupted-write and permission failures for release workflows and exercise large genuine or synthetic catalogs against the documented resource budgets.
- [ ] Package audit: confirm the wheel and source distribution exclude the historical source and archives; review notices, package contents, installed CLI entry points, and desktop/web startup in a clean environment.
- [ ] Release documentation: update the compatibility report, migration and backup instructions, release notes, and known limitations with precise AMC builds, locales, formats, and corpus coverage.
- [ ] Native writer promotion: review whether the native writer can be promoted from experimental once upstream open/save/reopen evidence covers all claimed field families and code pages.
