# Documentation

[Collection workflows in 0.8.1](workflows.md)

Start with the guide for the task you want to do. Each status document has
a specific role: the roadmap orders future work, the implementation plan
counts port milestones, the compatibility matrix states what is supported,
the audits record verification evidence, and the changelog records shipped
changes.

[0.8.0 verification and script results](verification-0.8.0.md)

## Install and use

- [Getting started](getting-started.md) — first catalog, migration, backups, and interface selection.
- [CI packages](packages.md) — native desktop downloads and offline Python bundles.
- [Command-line contract](cli.md) — stable machine-readable output, exit statuses,
  and safety-sensitive operations.
- [Desktop interface](gui.md) — Tk setup, supported workflows, and limitations.
- [Web interface and REST API](web.md) — browsing, authenticated editing, and API routes.
- [MCP server](mcp.md) — agent setup, catalog tools, and transport options.
- [Deployment](deployment.md) — run and maintain the web service on a host or with Docker.

## Formats and compatibility

- [Compatibility matrix](compatibility.md) — current support claims and their
  evidence level.
- [Upstream script inventory](upstream-script-inventory.md) — the installer
  scripts and shared units covered by the [full script compatibility plan](ROADMAP.md#full-script-compatibility).
- [JSON v1 contract](data-formats/json-v1.md) — the canonical storage schema and
  compatibility policy.
- [Architecture](architecture.md) — module boundaries, error handling, and resource
  limits.
- [Architecture decision log](decisions.md) — why, not just what, for this
  project's consequential and hard-to-reverse choices.

## Project status and evidence

- [Changelog](../CHANGELOG.md) — notable changes, newest first.
- [0.7.1 baseline](baseline-0.7.1.md) — performance, original scripts and recovery evidence.
- [Release plan](ROADMAP.md#release-plan) — proposed milestones from 0.7.1
  through 0.8.0 with priorities and acceptance checks. See also the
  [goals through 1.0](ROADMAP.md#path-to-10).
- [Interface checklist](upstream/interface-checklist.tsv) — original AMC controls
  and their Python counterparts. See [how to read the statuses](ROADMAP.md#released-milestones-and-interface-review).
- [Release verification](ROADMAP.md#release-verification) — packaging, signing,
  migration and publication checks.
- [UI/UX audit](ui-ux-audit.md) — desktop and web improvements, verification, and open accessibility work.
- [Implementation plan](IMPLEMENTATION_PLAN.md) — checklist behind the README progress count.
- [Port audit](PORT_AUDIT.md) — evidence and confidence behind upstream compatibility claims.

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
