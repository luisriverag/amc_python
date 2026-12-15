# Critical port sprints (archived)

> Historical execution plan. The [roadmap](../ROADMAP.md) tracks upcoming work.

This roadmap turns the evidence gaps in the implementation plan into the next four
bounded sprints. The ordering is mandatory: completing prototype features does not
substitute for upstream evidence, and a later sprint cannot advance a compatibility
claim while an earlier gate is open.

**Current status.** Publisher archive acquisition and exact-build fixture
capture are complete. All 847 retained source files match the reacquired
archives. See the [archive provenance record](../upstream/archive-provenance.md).

Seven manifests and thirteen native expectations pass. The expanded Windows fixture
adds relative picture links, two ratings, a watched date, and an ordered List. AMC 4.2.3.2 beta saved
and reopened empty, Windows-1252 one-movie, and seven-movie Python-written
native catalogs. The saved copies matched byte for byte. The populated
catalog also displayed the selected movie's poster, List custom field,
and supplementary thumbnails.

Since Sprint 1 completed, several downstream improvements landed that are
independent of this gate: `Movie.date_watched` was promoted to a typed field
(from `extras["DateWatched"]`); `MediaInfo` gained `resolution: str` and
`framerate: float | None` fields; and `_inspect_mp4_video` now parses
video-track resolution, framerate, and codec FourCC for MP4/MOV/M4V files
from their ISOBMFF `tkhd`/`mdhd`/`stts`/`stsd` boxes without any
external dependency. None of these changes affect the sprint gate criteria.

The Windows XML checks found that this AMC build misreads UTF-8 accents.
`export-xml --encoding windows-1252` preserved the accented title in AMC.
The genuine seven-movie XML export also revealed lost per-movie XML
sections. The corrected XML-to-JSON-to-XML round trip retained the custom
fields and all 41 supplementary records.

Sprint 2 work now focuses on expanded genuine fixture coverage and
field-by-field native/XML comparisons. Keep the populated XML and image
sidecars local until their redistribution provenance is recorded. Later
sprint compatibility claims still depend on the relevant exit checks.
See the [Windows procedure and observations](../../tests/fixtures/README.md#amc-4232-fixture-capture-and-reopen-test).

## Priority rules

1. **Compatibility evidence before more inferred format behavior.** Native and XML
   code has extensive synthetic coverage and registered upstream-generated
   native and XML fixtures for the empty and one-movie cases.
2. **Redistribution clearance before release work.** The ElTree and
   `Common/ComboBoxAutoWidth.pas` restrictions are both resolved (by removing
   the affected files, not by obtained permission). The retained `Common` and `antcomponents` files are covered by the
   [per-file inventory](../upstream/license-inventory.json). Python packages
   exclude the historical source trees.
3. **Losslessness before convenience features.** Unknown, duplicate, ordered, or
   typed interchange data must be retained or rejected with a diagnostic.
4. **Release hardening after format gates.** Refactoring, performance work, and
   packaging do not raise the compatibility evidence level on their own.

## Sprint 1 — obtain trustworthy upstream evidence (P0)

**Goal:** establish inputs that can support compatibility claims.

### Required work

- [Done] Reacquire the published source archive from an independently recorded origin;
  record retrieval timestamp, final URL, byte length, SHA-256, and any publisher
  checksum or signature. The RAR previously checked in for this comparison
  (`amc_sources.rar`) has been removed along with the ElTree files it
  contained (see below); a freshly reacquired copy would still be compared
  against the remaining 847-file expanded inventory (`src/original/` minus
  ElTree and `ComboBoxAutoWidth.pas`, plus `src/antcomponents/`) using
  `tools/acquire_upstream.py`, but would not itself be re-committed. RAR
  acquisition tries each installed extractor in order, so one incompatible
  tool does not prevent a later capable extractor from completing the
  evidence check.
- [Done] Compare a reacquired `antcomponents.zip` with the checked-in copy and its
  76-file expanded inventory the same way.
- [Done] Both the ElTree source-redistribution restriction and the absent
  license grant for `Common/ComboBoxAutoWidth.pas` are resolved: rather than
  obtaining permission or maintaining a documented non-distributed evidence
  workflow, `src/original/ElTree/`, the RAR archive that also contained it,
  and `ComboBoxAutoWidth.pas` itself were removed entirely from the
  repository and its git history, since AMC Python never used either.
- [Done] Use upstream AMC 4.2.3.2 to create empty and one-movie native catalogs plus their
  XML exports. Record the exact producer build, operating-system locale, catalog
  code page, creation steps, SHA-256, expected values, and redistribution permission.
  The registered [native and XML pairs](../../tests/fixtures/amc-4.2.3-beta/manifest.json)
  agree on the movie count and tested fields. The capture manifest records the
  executable version, hash, and launch evidence.
- Register each accepted fixture with the existing provenance-manifest contract.
  [Done for the fixtures registered so far.]

### Exit checks

- `python tools/acquire_upstream.py ...` reports a reviewed archive/tree comparison.
- `python tools/validate_fixtures.py` validates at least two genuine manifests.
- `python tools/verify_fixtures.py` verifies the empty and one-movie expectations.
- `THIRD_PARTY_NOTICES.md` contains no unhandled redistribution blocker for the
  contents intended for release.
- `python tools/check_package.py` confirms that wheel and source-distribution
  workflows exclude all retained historical source/archive evidence trees.

### Explicit non-goals

No new GUI workflow, native writer version, provider execution, or inferred legacy
field should be added in this sprint.

## Sprint 2 — verify and correct the AMC 4.2 codec (P1)

**Goal:** make the existing 4.2 reader evidence-backed rather than synthetic-only.

### Required work

- Cross-check the exact header, property block, custom-field definitions, movie
  count, every scalar field, picture framing, supplementary records, and terminal
  offset against the Sprint 1 catalogs and XML exports.
- Add all-fields, custom-field, linked-picture, embedded-picture, supplementary,
  and non-ASCII/code-page fixtures with the same provenance standard.
- Establish encoding behavior from catalogs generated under recorded locales;
  document when callers must use `--native-encoding` and how undecodable bytes are
  diagnosed or retained.
- Add byte mutations derived from genuine fixtures for truncation, invalid counts,
  oversized strings/pictures, and malformed record boundaries. Verify stable error
  codes and offsets under each public read limit.
- Correct parser assumptions exposed by evidence. Record every intentionally opaque
  or normalized value rather than silently discarding it.

### Exit checks

- Native-to-JSON output matches reviewed expected documents for every registered
  4.2 fixture.
- Corrupt fixtures terminate within configured budgets and produce documented,
  deterministic diagnostics.
- The compatibility matrix may move individual 4.2 read capabilities from
  `investigating` only when each capability cites its fixture evidence.

### Explicit non-goals

Do not enable native writing by default or claim support for older versions based
only on the verified 4.2 set.

## Sprint 3 — prove interchange losslessness (P2)

**Goal:** demonstrate semantic conversion across native AMC, upstream XML, and the
internal JSON representation.

### Required work

- Compare each upstream XML export with its native source and define expected
  normalization for dates, ratings, paths, pictures, and custom-field types.
- Introduce format-neutral typed models for catalog properties, custom-field
  definitions/values, pictures, and supplementary records; retain ordered duplicate
  values and unknown nested XML without reserved-key collisions.
- Import native and XML fixtures to JSON, export XML, then open and resave the result
  in upstream AMC. Compare the second export semantically and document differences.
- Document CSV's deliberately lossy boundaries using an upstream-generated CSV
  corpus rather than synthetic dialect assumptions.

### Exit checks

- Reviewed semantic round trips pass for every registered native/XML fixture.
- Unsupported structures fail before destination replacement or survive in a
  documented opaque representation.
- The compatibility matrix identifies evidence per format and field family instead
  of applying a blanket format claim.

## Sprint 4 — engineering and release gates (P3)

**Goal:** make the evidence-backed subset repeatable across supported environments.

### Required work

- Split tests into unit, integration, compatibility, CLI, and GUI groups while
  preserving one canonical local command.
- Add a formatter and static type checker; build both wheel and source distribution;
  verify clean installs on the supported Linux and Windows Python matrix.
- Add permission, interrupted-write, concurrency, large-catalog, and performance
  tests around the verified conversion paths.
- Separate storage dispatch from codecs only after fixture-backed boundaries are
  stable.
- Produce a compatibility report listing verified versions, fixtures, known losses,
  migration steps, backup/recovery procedures, and excluded historical sources.

### Exit checks

- Canonical and package checks pass in clean Linux and Windows environments.
- Release artifacts exclude unresolved third-party material and contain all required
  notices.
- Experimental native writing remains gated until upstream open/save/reopen evidence
  passes for every claimed output capability.

## Work deferred until these gates pass

- Website-script (IFPS) execution: intentionally excluded by accepted ADR-0005
  because arbitrary downloaded bytecode is outside the application trust
  boundary; this is a decided product/security boundary, not fixture timing — see
  `IMPLEMENTATION_PLAN.md`'s D6. A narrower, non-executing alternative
  (`amc.omdb`, a first-party OMDb API provider covering the two
  highest-value legacy-script use cases) already shipped and is not
  blocked by this gate.
- Additional native writer versions, and removing the experimental-writer
  warning on the existing AMC 4.2 writer.
- Performance-only native refactors that would change unverified byte
  boundaries.

Broad UI parity, batch picture workflows, full media-codec duration/bitrate
analysis (MP3/MP4/OGG), MP4/MOV/M4V video-track resolution/framerate/codec
parsing (`_inspect_mp4_video`), and the `Movie.date_watched` typed field
(promoted from `extras["DateWatched"]`) all turned out not to need this gate:
they are Python-owned behavior with no upstream-compatibility claim, so they
proceeded on the fixture-independent downstream backlog and are now done —
see `IMPLEMENTATION_PLAN.md`'s D0/D1/D5/D6. Printing/report design (porting
FreeReport) is not merely deferred, either: it was decided permanently out of
scope regardless of these gates — a standalone-application-sized effort
disproportionate to this port, with HTML template export already covering the
underlying "formatted report" need — see D6.

The remaining bulleted items above stay genuinely gated on Sprints 1–4's
evidence chain; they are not on the critical path to a defensible port claim
regardless of how much downstream work lands first.
