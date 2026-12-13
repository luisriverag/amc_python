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
- [x] Malformed-input boundary tests: all eight `NativeReadLimits` budgets (`max_picture_bytes`, `max_total_picture_bytes`, `max_custom_fields`, `max_extras_per_movie`, `max_total_extras`, `max_list_values_per_field`, `max_total_string_bytes`, `max_movies`) are now verified against the genuine 4.2.0 sample catalog with deterministic error codes and exact byte offsets.

### M2 – Interchange Round-Trip: resolve all remaining format-conversion losses between native, XML, JSON, and CSV so every field round-trips without data loss.

- [x] XML FormattedTitle retention: `save_xml` now synthesises `FormattedTitle` from `original_title`/`translated_title` using AMC's own DLL-mode formula when no explicit title is set. Verified against the genuine AMC 4.2.3.2 expanded fixture (both the "original (translated)" and "original only" cases match). Tests cover all three synthesis cases plus explicit-title precedence.
- [x] Multiline-text XML import preserves line breaks in custom-field attributes from AMC format 42 exports. Verified against the genuine custom-values fixture and conversion to native AMC.
- [x] Remaining custom-field type conversion: all eight AMC custom-field types (Boolean, Date, Integer, List, Real, String, Text, URL) are verified to survive native→XML→native and native→JSON→XML→native round-trips using the genuine 4.2.0 sample catalog. Genuine 4.2.3.2 fixtures for Integer, Real, String, and URL remain open under M1.

### M3 – Windows Desktop Quality: complete keyboard, accessibility, and display audit on Windows so the desktop app is verified on its primary platform.

- [ ] Windows real-display regression check: recheck keyboard navigation, focus restoration, edit validation, import/export dialogs, and picture operations, retaining existing Linux real-display coverage in CI.
- [ ] Windows Narrator accessibility audit: walk the catalog list, toolbar, search, and key dialogs with Narrator; record announced names, focus transitions, and any controls with missing or misleading labels; retest any fixes with Narrator.

### M4 – Engineering Release: reach clean package checks, complete documentation, and evidence-backed promotion of the native writer for the first tagged release.

- [x] Clean CI matrix: `check.py` and `check_package.py` passed on Windows and
  Linux for Python 3.10 through 3.13 after adding bounded retries for transient
  Windows replacement errors. [Hosted run](https://github.com/luisriverag/amc_python/actions/runs/49075633204)
- [x] Release robustness: interrupted-write and permission failures are covered by the existing native-writer tests (backup, serialization, and replacement injection). Large-catalog exercises are now added: a 1 000-movie synthetic native round-trip and a 500-movie native→JSON→XML→native full pipeline test both pass within default budget limits.
- [ ] Package audit: confirm the wheel and source distribution exclude the historical source and archives; review notices, package contents, installed CLI entry points, and desktop/web startup in a clean environment.
- [ ] Release documentation: update the compatibility report, migration and backup instructions, release notes, and known limitations with precise AMC builds, locales, formats, and corpus coverage.
- [ ] Native writer promotion: review whether the native writer can be promoted from experimental once upstream open/save/reopen evidence covers all claimed field families and code pages.

### M5 – Web Interface Feature Parity: grow the read-only `amc-web` server into a full-featured web application matching the desktop GUI's capabilities.

The current web interface (`amc.web`) is a dependency-free read-only server
(stdlib `http.server`, no framework). Feature parity means every action
available from the desktop GUI or CLI is reachable from a browser. Work
proceeds in phases, each leaving the server in a deployable state.

**Phase 1 – Mutation foundation** (prerequisite for all write operations)

- [ ] Authentication: a single shared secret (env-var or config-file) gates all
  write endpoints; unauthenticated requests get read-only access; deployment
  guidance covers TLS termination via a reverse proxy.
- [ ] Session/CSRF: stateless token or signed-cookie session for authenticated
  users; every mutating form submission includes a CSRF token validated on the
  server.
- [ ] Add/Edit/Remove Movie: forms matching the desktop Edit Movie dialog's grouped
  field layout (Identification, Classification, Cast & Crew, Description,
  Technical Details); edits are failure-atomic via `CatalogService`.
- [ ] Toggle Checked / Loan Out / Loan In: single-click row actions matching
  the desktop context menu; borrower autocomplete from the managed borrower list.

**Phase 2 – Picture and media management**

- [ ] Picture upload: drag-and-drop or file-picker upload linked or embedded to a
  selected movie; server-side byte/pixel bounds matching the native writer's
  limits; client-side crop-rectangle selection (canvas or `<input type=range>`
  fallback) before saving.
- [ ] Picture clear: single-movie and batch clear matching the desktop Clear
  Pictures action.
- [ ] Import Media: a folder-path or multi-file upload endpoint that runs
  `discover_media` / `movie_from_media` server-side, presents a preview table,
  and applies the confirmed additions atomically; supports depth, extension
  filter, deferred/full/skipped metadata modes, and optional multi-part merge.

**Phase 3 – Import and export**

- [ ] Export: download the current catalog as JSON, XML (with encoding option),
  CSV (AMC dialect or spreadsheet), or HTML (table or `$$TAG_NAME` template);
  scope options (All/Checked/Filtered) and sort control matching the desktop
  Export dialog.
- [ ] Import from file: upload an AMC-native, XML, or CSV file and merge or
  replace the current catalog with the same collision-policy options the CLI
  exposes; dry-run preview before committing.
- [ ] Backup/Restore: a UI equivalent of the CLI `backup`/`restore` commands, with
  an accessible backup list and one-click restore.

**Phase 4 – Catalog intelligence**

- [ ] OMDb / IMDb lookup: a per-movie **Update from IMDb...** flow matching the
  desktop dialog — fetch, diff preview, selective field apply — via `amc.omdb`.
- [ ] Statistics: a summary page (counts, top directors/genres/countries, rating
  distribution) equivalent to the desktop Statistics dialog.
- [ ] Duplicate detection: a page listing candidate duplicates using the same
  title-normalisation logic as `Catalog.duplicates`; one-click merge or
  dismiss.
- [ ] Catalog merge: an upload-and-merge flow for combining a second catalog into
  the current one, with the same number-collision policies the CLI and service
  support.

**Phase 5 – Parity polish**

- [ ] Field-scoped search: expose `--field`/`--whole-field`/`--reverse` controls
  alongside the existing search bar, matching the desktop's second search row.
- [ ] Loan history: a read-only loan-history page and TSV export, matching the
  desktop Loan History dialog.
- [ ] Keyboard shortcuts: define and document a minimal set of single-key shortcuts
  for navigation and common mutations (browser-safe subset only).
- [ ] Accessibility audit: verify WCAG 2.1 AA colour contrast, label coverage, and
  keyboard navigation for all new forms and dialogs added in Phases 1–4.

**Design constraints**

- Keep stdlib-only or single-dep server unless a phase explicitly needs more
  (a lightweight framework like `bottle` or `flask` may become appropriate once
  routing/auth complexity grows — decide at Phase 1 completion).
- All mutations go through `CatalogService`; no web handler touches storage
  directly.
- Authentication and TLS must be in place before any Phase 1 mutation endpoint
  is exposed to a network that includes untrusted clients.
- Each completed phase should be independently releasable; partial phases must
  leave the existing read-only surface intact.
