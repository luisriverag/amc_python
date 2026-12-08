# Roadmap to finish the AMC Python port

This roadmap describes the work needed for the first evidence-backed Python
release. The [compatibility matrix](compatibility.md) records current support
claims. The [critical sprints](NEXT_SPRINTS.md) define the evidence gates, and
the [implementation plan](IMPLEMENTATION_PLAN.md) tracks the wider backlog.

## Release scope

- Support migrating Ant Movie Catalog data into the canonical JSON catalog and
  using it through the existing CLI, desktop app, and read-only web interface.
- Establish a documented AMC 4.2 interchange subset using a known producer
  build. Keep native export opt-in until the write gate below is satisfied.
- Document older read versions and the fields tested for each. Track additional
  legacy writer versions separately.
- Keep the historical Delphi trees out of Python distributions. Website-script
  execution and FreeReport remain outside the release scope. See the
  [decisions](decisions.md) and [third-party notices](../THIRD_PARTY_NOTICES.md).

## Evidence already available

- The publisher's archives match all 847 retained historical source files.
  [Archive provenance](upstream/archive-provenance.md)
- Registered fixtures include paired native and XML exports from AMC 4.2.3.2 beta
  and genuine native catalogs from older releases.
  [Fixture guide](../tests/fixtures/README.md)
- AMC 4.2.3.2 opened, saved, and reopened the empty, Windows-1252 one-movie,
  and seven-movie Python-written native inputs. The resaved files were byte
  identical. The populated UI check showed a poster, List custom field, and
  supplementary thumbnails.
- AMC displayed the accented title correctly from Python's Windows-1252 XML.
  Python preserved the seven-movie XML export's per-movie custom fields and all
  41 supplementary records through JSON. Date Added now agrees between the
  tested native and XML inputs.
- The Windows packaging audit passed. The December 8 Windows audit passed
  with 680 tests and 11 skips. It used a workspace-owned pytest temporary
  directory because the default location returned an access-denied error.
- The follow-up storage and documentation run passed 62 tests. AMC 4.2.3.2
  displayed the BMP poster and GIF supplementary image extracted by the CLI,
  completing the display check for the four supported sidecar formats.

## Quick wins in priority order

1. **Check Python CSV in AMC.** Export two rows with an accented title,
   an empty field and text containing a delimiter and quotes. Import the file
   through AMC's CSV dialog and record the selected encoding, delimiter and
   column mappings. Compare the imported values and publish the exact settings
   that worked, or record the first incompatibility as a focused fix.
2. **Get a clean CI result.** Check the latest hosted Windows and Linux jobs
   for the supported Python versions. Rerun any cancelled jobs and inspect
   failures. Attach the successful check and package runs to the tested commit.
3. **Fill several fixture gaps in one AMC session.** Add a borrower and a few
   high-value custom field types, starting with text, Boolean and date. Capture
   native and XML from the same catalog and compare populated and unset values
   through JSON in both directions. Turn discrepancies into regression cases.
4. **Do a focused Narrator pass.** Walk the catalog list, search and one edit
   dialog using the keyboard. Record the announced names and focus transitions
   before expanding the audit to the toolbar and remaining dialogs.

These checks use the existing Windows-1252 environment and fixtures. Additional
ANSI code pages and release publication depend on separate evidence.

## 1. Complete the genuine AMC 4.2 fixture set

Use the verified AMC 4.2.3.2 beta and follow the
[WinApp procedure](../tests/fixtures/README.md#driving-the-amc-window-on-windows).

- The registered [expanded native/XML pair](../tests/fixtures/amc-4.2.3-expanded/manifest.json)
  covers populated and unset values, both ratings, a color tag, watched date,
  translated title, and metadata absent from the older sample. Fill remaining
  scalar gaps, including borrower, before claiming all-fields coverage.
- The expanded pair also covers relative links to a poster and a supplementary
  image. Both pairs resolve after relocation, and their image bytes match.
  The older seven-movie sample covers embedded posters.
- The expanded fixture records an ordered List definition and selected value
  with a Windows-1252 accent. Extend cross-format custom-field coverage to
  the remaining field types.
- Confirm Windows-1252 behavior for representable accents and collect another
  Windows ANSI code page if it will be claimed in the release. Run the latter
  in an independently configured Windows environment.
- Record producer build and executable SHA-256, locale, ANSI code page,
  reproduction steps, expected values, fixture hashes and redistribution
  status. Keep samples with unresolved rights local.
- Genuine-fixture tests cover truncated records, oversized titles, movie
  counts, individual and cumulative picture limits, custom-field limits, and
  individual and cumulative supplementary-record limits. Extend malformed
  input checks where the remaining budgets or byte layouts lack coverage.

**Exit criteria.** Fixture manifests and declared expectations pass. Each claimed
field has a reviewed expected value and any linked media resolves. Mutations
have deterministic diagnostics with meaningful offsets.

## 2. Resolve native, XML and JSON interchange

- Define when AMC's formatted title is computed and how to retain a supplied XML
  FormattedTitle. Make the expected display title explicit in comparisons.
- Date Added and Date Watched now map across the tested formats. Keep unset
  and raw-value preservation covered as the fixture set expands.
- Compare catalog properties, custom-field definitions, ordering, values, and
  supplementary records across the formats. Move shared fields into the
  catalog model where evidence supports it. Retain unsupported values with
  their source structure.
- Preserve repeated and attributed XML sections and their ordering where needed.
  Handle embedded pictures and relative sidecars without dropping references.
  Compare resolved paths and picture hashes in addition to scalar fields.
- The expanded native and XML fixtures survived separate JSON round trips back
  to their original formats. AMC 4.2.3.2 opened the Python exports, displayed the
  accented title, dates, pictures, description and comments, then saved and
  reopened fresh copies. Comparisons covered modeled movie fields, custom
  values, supplementary records and image bytes. Python tests now verify
  conversion through JSON in both directions for an ordered List field, its
  selected value, catalog settings and linked supplementary records. AMC
  4.2.3.2 opened both CLI-converted files and displayed the ordered List choices,
  selected value, poster and supplementary thumbnail. Native-to-XML conversion
  extracts embedded posters and supplementary images into relative sidecars.
  AMC displayed extracted PNG, JPEG, BMP and GIF images from Windows-1252 CLI
  exports. All seven posters and 41 supplementary images in the genuine sample
  matched their extracted files byte for byte. Cover other custom-field types.
- The registered two-row CSV verifies AMC's Windows-1252 semicolon dialect.
  Python supports explicit encoding and separator options for that dialect.
  Keep flattened fields documented and verify Python CSV import in AMC before
  claiming both directions.

**Exit criteria.** The reviewed semantic round trips pass for each registered
fixture. Every remaining loss is documented and surfaced where appropriate.
Failed exports preserve existing destinations. The compatibility matrix states
the exact version and field coverage supported by the evidence.

## 3. Complete the Windows desktop audit

- The Windows real-display suite passed all 38 tests after fixing cyclic Tk
  widget discovery and avoiding the native popup loop in synthetic right-click
  tests. Retain the interactive run and allow modal failures to report which
  dialog remains open.
- Recheck keyboard navigation, focus restoration, edit validation, import and
  export dialogs, and picture operations on Windows. Keep the existing Linux
  real-display coverage in CI.
- Run a separate Windows Narrator pass for the catalog list, toolbar, search,
  and key dialogs. Record what is announced, where focus moves, and any controls
  with missing or misleading names. Retest any fixes with Narrator.
- Use scratch catalogs, launch AMC normally, and control only the named test
  windows. Batch UI work and verification under the environment's approval
  policy. WinApp can target AMC's visible Delphi form by handle.

**Exit criteria.** The Windows real-display test run finishes and passes, and
the accessibility findings and any remaining limitations are recorded.
This work can run in parallel with fixture and codec work.

## 4. Finish engineering and release checks

- Run `python tools/check.py` and `python tools/check_package.py` in clean
  Windows and Linux checkouts. Confirm the hosted matrix across the supported
  Python versions. Keep local, hosted, and interactive results identifiable.
- Verify interrupted-write and permission failures for release workflows.
  Exercise large genuine or synthetic catalogs against the documented resource
  budgets. Measure runtime and memory before any performance-driven refactor.
- Confirm the wheel and source distribution exclude the historical source and
  archives. Review notices, package contents, installed CLI entry points,
  and desktop/web startup in a clean environment.
- Update the compatibility report, migration and backup instructions, release
  notes, and known limitations. Include precise AMC builds, locales, formats,
  and corpus coverage.
- Review whether the native writer can be promoted. Require upstream
  open/save/reopen evidence for the claimed field families and code pages,
  plus the existing atomic-write checks. Keep the experimental flag while
  evidence is incomplete.

**Exit criteria.** The agreed release subset has repeatable test evidence,
clean package checks, and clear documentation of the remaining limits.
Publish release artifacts only after those checks pass.
