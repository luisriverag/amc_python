# Documentation

Use this page to find the right guide without needing to read the implementation
and compatibility material first.

## Using AMC Python

- [Getting started](getting-started.md) — installation, a first catalog, migration,
  backups, and interface selection.
- [CI packages](packages.md) — offline installation on Windows, macOS, and Linux.
- [Command-line contract](cli.md) — stable machine-readable output, exit statuses,
  and safety-sensitive operations.
- [Desktop interface](gui.md) — Tk setup, supported workflows, and limitations.
- [Web interface and REST API](web.md) — browsing, authenticated editing, and API routes.
- [MCP server](mcp.md) — agent setup, catalog tools, and transport options.
- [Deployment](deployment.md) — Docker, Compose, host files, and backups.

## Formats and compatibility

- [Compatibility matrix](compatibility.md) — current support claims and their
  evidence level.
- [JSON v1 contract](data-formats/json-v1.md) — the canonical storage schema and
  compatibility policy.
- [Architecture](architecture.md) — module boundaries, error handling, and resource
  limits.
- [Architecture decision log](decisions.md) — why, not just what, for this
  project's consequential and hard-to-reverse choices.
- [Port audit](PORT_AUDIT.md) — evidence-based progress and remaining gaps.

## Contributing and porting

- [Contribution guide](../CONTRIBUTING.md) — development setup, checks, fixtures,
  and change expectations.
- [Changelog](../CHANGELOG.md) — notable changes, newest first.
- [Roadmap to finish the port](ROADMAP.md) — release scope, remaining batches,
  dependencies, and exit criteria.
- [UI/UX audit](ui-ux-audit.md) — desktop and web improvements, verification, and open accessibility work.
- [Implementation plan](IMPLEMENTATION_PLAN.md) — milestone checklist and open evidence.
- [Upstream archive provenance](upstream/archive-provenance.md) — source snapshot
  origin, digests, and authentication limitations.
- [Upstream source inventory](upstream/source-inventory.md) — Delphi-to-Python source
  mapping.

The checked-in files below `original/` are historical upstream help sources, not
documentation for the Python application.

## Archive

- [Critical port sprints](archive/NEXT_SPRINTS.md) — historical fixture, interchange, and release plan.
- [Implementation backlog](archive/IMPLEMENTATION_BACKLOG.md) — historical port and interface work.
