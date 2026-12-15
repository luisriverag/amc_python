# Roadmap to finish the AMC Python port

This roadmap is forward-looking. Completed items belong in
[CHANGELOG.md](../CHANGELOG.md). The [compatibility matrix](compatibility.md)
records current support claims. The [implementation plan](IMPLEMENTATION_PLAN.md)
tracks the wider backlog. Historical Delphi trees, website-script execution, and
FreeReport are outside the release scope.

## Next

### M1 – AMC 4.2 Fixture Coverage: extend genuine-fixture tests to all remaining custom-field types and edge-case limits before the first tagged release.

- [x] Additional custom-field type coverage: the genuine AMC 4.2.3.2 beta [fixture pair](../tests/fixtures/amc-4.2.3-remaining-types/manifest.json) covers Integer, Real, String and URL with populated and unset values. Both conversion directions passed, and AMC saved and reopened the Python-generated native file with identical bytes.
- [ ] Additional ANSI code page: register a fixture from a second Windows ANSI code page if the release will claim multi-code-page support, using an independently configured Windows environment.
- [ ] Genuine fixed-record and sidecar fixtures. The 1.0–3.0 reader uses
  source-derived tests, including timestamp conversion, embedded pictures,
  and external picture and borrower sidecars. Verify with original files
  if claiming compatibility for those producers.
- [x] Malformed-input boundary tests: all eight `NativeReadLimits` budgets (`max_picture_bytes`, `max_total_picture_bytes`, `max_custom_fields`, `max_extras_per_movie`, `max_total_extras`, `max_list_values_per_field`, `max_total_string_bytes`, `max_movies`) are now verified against the genuine 4.2.0 sample catalog with deterministic error codes and exact byte offsets.

### M2 – Interchange Round-Trip: resolve all remaining format-conversion losses between native, XML, JSON, and CSV so every field round-trips without data loss.

- [x] XML FormattedTitle retention: `save_xml` now synthesises `FormattedTitle` from `original_title`/`translated_title` using AMC's own DLL-mode formula when no explicit title is set. Verified against the genuine AMC 4.2.3.2 expanded fixture (both the "original (translated)" and "original only" cases match). Tests cover all three synthesis cases plus explicit-title precedence.
- [x] Multiline-text XML import preserves line breaks in custom-field attributes from AMC format 42 exports. Verified against the genuine custom-values fixture and conversion to native AMC.
- [x] Remaining custom-field type conversion: Boolean, Date, Integer, List, Real, String, Text and URL survive the tested interchange paths. Coverage includes the genuine 4.2.0 sample and separate 4.2.3.2 beta fixture pairs.

### M3 – Windows Desktop Quality: complete keyboard, accessibility, and display audit on Windows so the desktop app is verified on its primary platform.

- [x] Desktop editing of imported custom-field values with type-aware inputs
  and validation. Native and XML fixture tests check the saved values.
- [ ] Complete custom-field definition management. Display names and List
  choices can be edited and typed fields can be added. Removing definitions
  and changing their types remain open. Supplementary-record editing is complete below.
- [x] Windows real-display regression check: all 40 Tk display tests passed, including search focus, edit validation, import/export workflows and picture operations. Tests use controlled responses for OS file pickers and message boxes. Linux real-display coverage remains in CI.
- [ ] Windows Narrator accessibility audit: walk the catalog list, toolbar, search, and key dialogs with Narrator; record announced names, focus transitions, and any controls with missing or misleading labels; retest any fixes with Narrator.
  The December 13 Windows 10 22H2 session confirmed Narrator was running and
  tracked focus visually. Windows UI Automation exposed named menu items but
  reported the focused Tk search area as an unnamed pane. Narrator's command
  window had higher Windows integrity than the automation helper and captured
  announcements were unavailable. A repeat pass reported unnamed panes around
  search, the movie list, toolbar traversal and Add Movie. A listener heard
  “pane” during that pass. Confirm individual spoken labels and retest after
  improving the accessibility of those controls.

### M3A – Desktop and web UI/UX audit and visual redesign

Improve how users browse, inspect and maintain a collection. The desktop
remains the editing surface. The web redesign can ship on the existing
read-only app while web editing proceeds under M5's authentication milestone.

#### Audit the current experience

- [ ] Capture a baseline against a named commit. Use scratch catalogs for a
  first launch with no movies, a genuine migrated fixture with custom fields
  and extras, and a large catalog with missing posters and long titles.
  Record the OS, display scale, window or viewport size and browser alongside
  the screenshots. Use the packaged Windows desktop app and spot-check
  macOS and Linux. Cover wide and narrow desktop windows and desktop and
  phone-sized browser viewports.
- [ ] Walk the desktop flows from Open or Import through finding a movie,
  inspecting fields and extras, editing and saving, and returning to the
  same row. Also review batch selection, poster assignment and export.
  Walk the web flows through search, filters, table and poster layouts,
  pagination, opening details and returning to results.
- [ ] Review hierarchy, spacing, typography, table density, alignment, icon
  clarity, button labels and placement of primary actions. Compare empty,
  loading or reloading, error, disabled, selected and focused states. Check
  clipping with long titles and enlarged text. Record visual issues against
  specific tasks so the redesign resolves observed friction.
- [ ] Audit keyboard order, visible focus, focus restoration and contrast.
  Use the existing Narrator findings as the desktop baseline. Verify web
  labels and announcements with a screen reader and check WCAG AA contrast,
  keyboard navigation and reflow at browser zoom. Track Tk accessibility
  issues separately if they require toolkit work.
- [ ] Publish a short audit report with annotated screenshots, reproduction
  steps, severity, affected workflow and proposed change for each finding.
  Prioritize issues that block a task, cause data-entry errors or make
  frequent actions hard to find. Capture baseline steps and points where
  users lose context so the same tasks can be compared after redesign.

#### Improve desktop workflows first

- [x] **Movie detail tabs.** The Details layout now has Overview, Custom Fields
  and Extras tabs. The Extras view shows record titles, descriptions and picture
  references from native and XML imports.
- [x] **Edit supplementary titles and descriptions.** The Extras tab edits
  existing records in writable JSON catalogs. Desktop tests migrate native and
  XML fixtures, edit a record, and verify values, order and image links on export.
- [x] **Manage supplementary records.** Add, remove and reorder records and
  update their picture links in the desktop Extras tab. Tests cover new JSON
  catalogs and native and XML imports.
- [ ] **Keep place while browsing.** Keep search, filters and the result count
  visible. The Clear filters button resets the current view and search options.
  Persist configurable table columns
  in GUI preferences. The catalog now preserves scroll position and reveals
  a saved row that remains selected. Cover edits that remove a row from
  the filter or move it under the current sort.
- [x] **Cancel edits explicitly.** Cancel and Escape dismiss the edit form
  without saving. Save and Cancel sit below the scrolling fields.
- [x] **Field validation and keyboard visibility.** The movie form scrolls to
  the focused input. Validation for titles, numbers, watched dates and custom
  fields appears beside the relevant control and moves focus to it, retaining
  other edits.
- [ ] **Faster movie editing.** Put titles, year, rating and watched state
  near the top. Group less-used technical fields separately.
- [x] **Edit custom-field display names and List choices.** Native and XML
  fixture tests verify the saved definition order, stable tags and populated
  values after editing and export.
- [x] **Add custom-field definitions.** Append a typed definition without
  shifting existing value slots, then enter its values in the movie form.
  Native and XML fixture tests verify value order and export.
- [ ] **Remove definitions and change types.** Define migration rules for
  populated values and defaults before exposing these actions.
- [ ] **Import and batch feedback.** Preview proposed additions, skips and
  replacements before a catalog merge. Show the selected count on batch
  actions. Report what changed, preserve failure-atomic writes and surface
  existing Undo where available. Cover cancellation and validation errors
  with scratch catalogs.

#### Redesign the desktop and web visuals

- [ ] Sketch a shared visual direction using the audited screens. Define
  typography, spacing, surface colors, borders and focus styles. Document
  patterns for search, filters, tables, tabs, buttons and feedback. Let the
  desktop use Tk-appropriate controls and the web use semantic HTML.
- [ ] Prototype the desktop catalog and edit form alongside the web results
  and movie detail views. Compare prototypes against the baseline using the
  same data, sizes and tasks. Confirm that selected rows, active filters
  and primary actions are easy to spot before applying the style throughout.
- [ ] Apply the desktop styles to the catalog, details pane and edit form
  first, then to import, export and picture dialogs. Recheck compact layouts
  and display scaling in the packaged app.
- [x] Preserve search, filter, sort, layout and page when returning from a movie.
- [ ] Apply the web styles to the table, poster gallery and movie detail
  views.
  Verify mobile browsing, missing-image states and the last-valid-catalog
  reload warning. Keep the existing API responses and read-only routes
  compatible.
- [ ] Repeat the audit on both surfaces. Record before-and-after screenshots,
  task results and remaining issues. Verify keyboard-only workflows,
  narrow layouts, readable contrast and unchanged import/export behavior.
  Keep the Windows Narrator gate open until spoken labels are verified for
  the individual controls.

### M4 – Engineering Release: reach clean package checks, complete documentation, and evidence-backed promotion of the native writer for the first tagged release.

First-release native export targets format 4.2 on Windows-1252, with
AMC 4.2.3.2 beta as the reference reader and writer. Older native formats
are supported for import to the extent recorded in the compatibility matrix. The
[native format reference](data-formats/native-amc.md) and
[compatibility matrix](compatibility.md) record the current evidence and the
separate coverage for older native imports. Broader export claims require
upstream acceptance evidence for the additional formats or code pages.

- [x] Clean CI matrix: `check.py` and `check_package.py` passed on Windows and
  Linux for Python 3.10 through 3.13 after adding bounded retries for transient
  Windows replacement errors. [Hosted run](https://github.com/luisriverag/amc_python/actions/runs/49075633204)
- [x] Release robustness: interrupted-write and permission failures are covered by the existing native-writer tests (backup, serialization, and replacement injection). Large-catalog exercises are now added: a 1 000-movie synthetic native round-trip and a 500-movie native→JSON→XML→native full pipeline test both pass within default budget limits.
- [x] Package audit: `tools/check_package.py` builds an sdist and wheel, confirms
  they exclude the historical evidence trees (`src/original/`, `tests/fixtures/`),
  installs the wheel in a clean venv, and smoke-tests both CLI entry points (`amc
  --help`, `amc-gui --help`); the PEP 639 SPDX `license` field supersedes the
  old classifier; `pyproject.toml` now includes authors, project URLs, Python 3.13
  classifier, and OS/audience classifiers. The `import tkinter; import amc.gui` step
  requires a Tk-capable Python installation and self-fails gracefully on headless
  CI (the Windows and Linux GitHub Actions runners both have Tk installed, confirmed
  by the recorded CI run).
- [x] Release documentation: the [migration and recovery guide](getting-started.md), [compatibility matrix](compatibility.md), and [changelog](../CHANGELOG.md) cover the tested AMC build and code page, source and sidecar backups, and remaining export limits.
- [x] CI package bundles: build, install offline, and upload Windows x64,
  macOS Apple Silicon and Intel, and Linux x64 artifacts for CPython 3.12.
  See the [package guide](packages.md).
- [x] Native desktop previews: CI builds and smoke-tests a Windows `.exe`,
  Apple Silicon and Intel `.dmg` files, and an Ubuntu x64 `.deb`. Publisher
  signing and macOS notarization remain open.
- [x] Native writer promotion for AMC 4.2 on Windows-1252. All nine registered
  4.2 files round-trip through JSON byte for byte. The upstream
  open/save/reopen evidence covers AMC 4.2.3.2 beta. The CLI warns when choosing
  a codec outside that verified scope.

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
- [x] Statistics: a summary page shows catalog totals, top
  directors/categories/countries, and rating distribution using the API's
  aggregate logic. Return navigation preserves catalog browsing state.
- [ ] Duplicate detection: a page listing candidate duplicates using the same
  title-normalisation logic as `Catalog.duplicates`; one-click merge or
  dismiss.
- [ ] Catalog merge: an upload-and-merge flow for combining a second catalog into
  the current one, with the same number-collision policies the CLI and service
  support.

**Phase 5 – Parity polish**

- [x] Field-scoped search: choose a field, match the whole field, or exclude
  matching movies. The web catalog preserves those settings during navigation,
  and the versioned movie-list API accepts the same options.
- [x] Loan history: review retained checkout and return events in a paginated
  read-only page. The TSV download uses the same format as desktop export.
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

### M6 – REST API: expose the full CatalogService contract as a versioned HTTP API so catalogs can be managed programmatically from any language.

The current CLI and web interface both sit in front of `CatalogService`. An
explicit REST API extracts that same boundary into a stable, versioned surface
that the web UI (M5), CI pipelines, and third-party tools can all consume.

**Phase 1 – Read-only API v1**

- [x] `GET /api/v1/movies` — paginated, filtered and sorted list with the web
  table's search and sort behavior. Rows contain scalar movie fields.
- [x] `GET /api/v1/movies/{number}` — single-movie detail including extras and
  picture metadata.
- [x] `GET /api/v1/movies/{number}/picture` — bounded poster bytes as the
  original image MIME type; same size/pixel limits as the web interface.
- [x] `GET /api/v1/catalog` — catalog-level metadata (owner, description, custom
  field definitions, movie count).
- [x] `GET /api/v1/stats` — summary statistics (counts, top directors/genres/
  countries, rating distribution).
- [x] OpenAPI 3.0.3 schema served at `/api/v1/openapi.json`. Movie properties
  derive from the model, and the query limits use the server's constants.

**Phase 2 – Mutation API v1** (requires auth from M5 Phase 1)

- [ ] `POST /api/v1/movies` — add a movie; body is a Movie JSON object; returns
  the assigned number.
- [ ] `PUT /api/v1/movies/{number}` — replace a movie; body is a full Movie
  object; failure-atomic via `CatalogService.replace`.
- [ ] `PATCH /api/v1/movies/{number}` — partial update; only provided fields are
  changed; uses the same merge shape as `CatalogService`.
- [ ] `DELETE /api/v1/movies/{number}` — remove one movie; returns 404 for
  unknown numbers.
- [ ] `POST /api/v1/movies/bulk` — add or replace multiple movies atomically.
- [ ] `POST /api/v1/movies/{number}/picture` — upload and link or embed a poster;
  multipart/form-data with optional crop coordinates.
- [ ] `DELETE /api/v1/movies/{number}/picture` — clear the picture link or embed.

**Phase 3 – Catalog management API**

- [ ] `POST /api/v1/import` — accept an uploaded AMC-native, XML, or CSV file
  and merge or replace the catalog; returns a diff summary before committing.
- [ ] `GET /api/v1/export/{format}` — download the full catalog as JSON, XML,
  CSV, or HTML; scope and sort query parameters match the CLI/web options.
- [ ] `POST /api/v1/backup` — create a named backup; `GET /api/v1/backups` lists
  available backups; `POST /api/v1/restore/{name}` restores one.
- [ ] `GET /api/v1/duplicates` — returns candidate duplicate groups using the
  same normalisation as `Catalog.duplicates`.

**Design constraints**

- API versioning via URL prefix (`/api/v1/`); breaking changes require a new
  prefix, never silent field removal.
- All mutations go through `CatalogService`; no route handler touches storage
  directly.
- The same auth token used by the web interface (M5 Phase 1) gates all Phase 2+
  routes.
- The read-only Phase 1 routes must be available without auth so they can serve
  the web UI before auth is wired up.

### M7 – MCP Server: expose the catalog as a Model Context Protocol server so LLM tools and agents can query and manage movies through natural language.

A `amc-mcp` entry point (or `amc-web --mcp`) runs an MCP server alongside or
instead of the web interface, exposing catalog operations as typed MCP tools.
This lets Claude, Cursor, and any MCP-compatible client manage an AMC catalog
through conversation without manual CLI invocations.

**Core tools to expose**

- [ ] `search_movies` — search with field, whole-field, and reverse options;
  returns a bounded list of movie summaries.
- [ ] `get_movie` — full detail for a single movie by number, including custom
  fields and borrower status.
- [ ] `add_movie` — add a movie with any combination of typed fields; returns the
  assigned number.
- [ ] `edit_movie` — update specific fields on an existing movie (partial update).
- [ ] `remove_movie` — delete a movie by number.
- [ ] `list_borrowers` — active loans with borrower name, movie title, and media
  label.
- [ ] `loan_out` / `loan_in` — record a loan transition for one or more movies.
- [ ] `get_stats` — catalog summary (count, top genres/directors, rating
  distribution).
- [ ] `imdb_lookup` — fetch and preview an OMDb update for a movie (uses
  `amc.omdb`); returns the diff; a separate `apply_imdb_update` tool commits it.
- [ ] `export_catalog` — stream the catalog as JSON, XML, or CSV; returns a
  resource URI or inline text for small catalogs.

**Resources to expose**

- [ ] `amc://catalog/metadata` — catalog properties (owner, description, custom
  field definitions).
- [ ] `amc://movies/{number}` — individual movie as a JSON resource.
- [ ] `amc://catalog/all` — full catalog as a paginated or single JSON resource.

**Design constraints**

- Schema types must map exactly to `Movie`'s Python type annotations; no
  undocumented fields.
- All mutations go through `CatalogService`; the MCP server is a thin adapter.
- Read-only tools are always available; mutation tools require the same auth
  token as the web interface (M5 Phase 1) if one is configured.
- MCP transport: stdio (default, for local agent integration) and HTTP SSE
  (optional, for remote agent access — same TLS guidance as M5/M6).
- Implement against the `mcp` Python SDK once it stabilises; keep the tool
  schema auto-generated from the `Movie` dataclass field annotations.

### M8 – Docker: package the web interface (and optionally the MCP server) as a production-ready container image for easy self-hosted deployment.

A single `Dockerfile` (and a `compose.yaml` for a typical single-node deployment)
lets users run `docker compose up` and immediately get a usable AMC catalog server.

**Container structure**

- [x] `python:3.12-slim` image with Pillow and the read-only web entry point.
  Configure `AMC_CATALOG`, `AMC_PORT` and `AMC_HOST` through the environment.
- [x] Read-only host directory mounted at `/data`, so the catalog and its
  linked images survive container replacement. The process runs as UID 10001.

**Docker Compose stack**

- [x] `compose.yaml` with one `amc` service and loopback-only publication.
- [x] `.env.example` documents the current container configuration.
- [x] Image health check requests `GET /api/v1/catalog`.

**CI integration**

- [x] GitHub Actions builds and starts the Compose stack and checks its API
  and non-root process on pushes and pull requests.
- [ ] Optionally push to GHCR (`ghcr.io/luisriverag/amc_python`) on release tags,
  signed with cosign.

**Documentation**

- [x] [Deployment guide](deployment.md) covers bare-metal, Docker, Compose,
  reverse-proxy access, backups and upgrades.
- [x] Compose sets a read-only filesystem, drops capabilities and prevents
  privilege escalation.
