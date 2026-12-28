# Documentation

[Downloadable tracker](planning/AMC-Python-1.0-tracker.xlsx) · [HTML plan](planning/AMC-Python-1.0-plan.html)

These files are planning snapshots. Save both in the same folder and open the HTML file locally. The [delivery plan](V1_PLAN.md) is the maintained reference.

[Development checks for 0.9.2](verification-0.9.2.md) cover export preflight, field changes, script sources, three-way sync and browser previews.

## Find a task

[CLI examples and file handling](cli-examples.md) · [Command-line contract](cli.md)

The guides follow the source checkout. The [stable downloads](../README.md#download-packages)
and [0.9.5 RC 2 testing guide](rc-0.9.5.md) describe earlier builds.
See [Unreleased](../CHANGELOG.md#unreleased) for changes on `main`.

| Web editor task | Guide |
| --- | --- |
| Keep the catalog, posters and templates together | [Configure the LAN editor](deployment.md#start-the-lan-editor-with-standard-compose-commands) |
| Update the service or find missing commands | [Rebuild and troubleshoot](deployment.md#update-an-existing-lan-editor) · [Bugs](web.md#bugs-and-diagnostics) |
| Set dark mode, keyboard navigation or larger controls | [Preferences by scope](web-preferences.md#choose-where-to-save-a-change) |
| Compare field values or undo selected changes | [Catalog comparison and maintenance](web-maintenance.md) |
| Pair movies or review a large merge | [Sync and imports](web-sync-review.md) |
| Trace imported script fields and search code | [Script and template editing](web-source-editing.md) |
| Measure how fast the server builds a catalog page | [Catalog benchmark](web-performance.md) |
| Use the keyboard or a touch screen | [Menus, focus and touch controls](web-accessibility.md) |
| Use different phone and desktop layouts | [Mobile list](web-mobile.md) · [Screen profiles](web-preferences.md#set-up-a-phone-and-a-desktop) |
| Move display choices to another browser | [Transfer settings](web-preferences.md#transfer-settings) · [Reset](web-preferences.md#reset-and-recovery) |
| Sort sequels in numeric order | [Natural sorting on desktop and web](web-natural-order.md) |
| Resize covers separately from Extra images | [Picture defaults and per-source overrides](web-picture-settings.md) |
| Customize web searches | [Search-site editor and field tags](web-search-sites.md) |
| Use scripts and monitor background work | [Bundled scripts](deployment.md#bundled-scripts-in-the-editor) · [Script preferences](web-script-preferences.md) · [Job alerts](web-preferences.md#follow-long-jobs) |
| Compare the original, desktop and browser settings | [Preferences audit](web-preferences-audit.md) |

## Collection tasks

| I want to… | Start here |
| --- | --- |
| Install or upgrade | [Desktop packages](packages.md) · [First catalog](getting-started.md) · [macOS launch checks](packages.md#macos-troubleshooting) |
| Bring an existing collection | [AMC, XML, CSV or JSON](getting-started.md#import-an-existing-collection) · [DVD Profiler, GCstar, Kodi or Jellyfin](workflows.md#import-from-another-application) |
| Select, edit or undo | [Desktop shortcuts](gui.md#selection-and-catalog-shortcuts) · [Selective rollback and sync](workflows.md#restore-a-field-without-discarding-later-work) |
| Find movies with conditions | [Search expressions](search.md) |
| Track copies, purchases or loans | [Collection profiles](workflows.md#manage-copies-and-personal-information) · [Loans and viewing history](workflows.md#lend-movies-and-record-viewings) |
| Customize the desktop or print | [Workspaces](workflows.md#personalize-the-desktop) · [Print preview](gui.md#printing-and-language) |
| Move or recover a library | [Choose a backup](getting-started.md#back-up-and-restore) · [Recover a snapshot](cli.md#recovering-an-automatic-snapshot) |
| Use a phone or share with family | [Private access](web.md#private-catalogs-and-reader-accounts) · [Installation and QR codes](web.md#install-and-share) |
| Check support or report a gap | [Compatibility](compatibility.md) · [Script results](verification-0.8.0.md) · [Collector tasks for 1.0](V1_PLAN.md#collector-tasks) |

## Check a source build

- [Preference and documentation checks](coverage.md#check-the-preference-guides-against-the-app)
- [Manual mobile and accessibility checks](ui-ux-audit.md#preferences-on-the-development-branch)
- [Release and development builds](packages.md#which-build-includes-the-newer-controls)

## Install and use

- [Getting started](getting-started.md) — first catalog, migration, backups, and interface selection.
- [Desktop and offline packages](packages.md) — downloads, [signing status and SHA-256 checks](packages.md#verify-a-download), and offline Python bundles.
- [Command-line contract](cli.md) — stable machine-readable output, exit statuses,
  and safety-sensitive operations.
- [Desktop interface](gui.md) — Tk setup, supported workflows, and limitations.
- [Web interface and REST API](web.md) — browsing, authenticated editing, and API routes.
- [Search expressions](search.md) — fields, operators, functions and examples for every interface.
- [MCP server](mcp.md) — agent setup, catalog tools, and transport options.
- [Deployment](deployment.md) — run and maintain the web service on a host or with Docker.

## Formats and compatibility

- [Compatibility matrix](compatibility.md) — current support claims and their
  evidence level.
- [Upstream script inventory](upstream-script-inventory.md) — the installer
  scripts and shared units covered by the [full script compatibility plan](ROADMAP.md#full-script-compatibility).
- [0.8.2 preservation checks](data-formats/round-trip-checks.md) — export, sync and archive changes, privacy limits and restore tests.
- [JSON v1 contract](data-formats/json-v1.md) — the canonical storage schema and
  compatibility policy.
- [Architecture](architecture.md) — module boundaries, error handling, and resource
  limits.
- [Architecture decision log](decisions.md) — why, not just what, for this
  project's consequential and hard-to-reverse choices.

## Project status and evidence

- [Changelog](../CHANGELOG.md) — notable changes, newest first.
- [0.7.1 baseline](baseline-0.7.1.md) — performance, original scripts and recovery evidence.
- [Familiarity for returning AMC collectors](familiarity.md) — first-minute exercise, acceptance checklist, optional presets and proposed improvements.
- [1.0 delivery plan](V1_PLAN.md) — proposed scope, first work cycle, dependencies, work register and release criteria.
- [Milestone exit checks](V1_PLAN.md#milestone-exit-checks) — eight demonstrations and the evidence to collect.
- [Participant sessions](V1_PLAN.md#who-to-involve-and-how-to-test) — accessibility, languages, shared libraries, constrained devices and handover.
- [User acceptance](V1_PLAN.md#user-acceptance) — collector tasks, feedback and original interface crosswalk.
- [Roadmap](ROADMAP.md) — release history, comparison with original AMC and script coverage.
- [Interface checklist](upstream/interface-checklist.tsv) — original AMC controls
  and their Python counterparts. See [how to read the statuses](ROADMAP.md#released-milestones-and-interface-review).
- [Release verification](ROADMAP.md#release-verification) — packaging, signing,
  migration and publication checks.
- [UI/UX audit](ui-ux-audit.md) — desktop and web improvements, verification, and open accessibility work.
- [Implementation plan](IMPLEMENTATION_PLAN.md) — checklist behind the README progress count.
- [Port audit](PORT_AUDIT.md) — historical findings and links to newer evidence.

## Contributing and upstream references

- [Contribution guide](../CONTRIBUTING.md) — development setup, checks, and fixture requirements.
- [Writing and testing scripts](cli.md#writing-and-testing-scripts) — AMC's
  original `.ifs` authoring reference and AMC Python's validation workflow.
- [Upstream archive provenance](upstream/archive-provenance.md) — source snapshot
  origin, digests, and authentication limitations.
- [Upstream source inventory](upstream/source-inventory.md) — Delphi-to-Python source
  mapping.

The checked-in files below `original/` are historical upstream help sources, not
documentation for the Python application.

## Archive

- [Critical port sprints](archive/NEXT_SPRINTS.md) — historical fixture, interchange, and release plan.
- [Implementation backlog](archive/IMPLEMENTATION_BACKLOG.md) — historical port and interface work.
