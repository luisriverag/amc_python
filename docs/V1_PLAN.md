# AMC Python 1.0 delivery plan

Based on [0.8.1](../CHANGELOG.md#081), commit `70f67e3`, 17 December 2026.
This is a proposal for the work through 1.0. Use the [compatibility
matrix](compatibility.md) for what people can rely on today.

[Development progress through 0.9.2](verification-0.9.2.md) records the current evidence and remaining work for every item. The baseline counts below are historical.

## Scope freeze through 1.0

Keep the accepted milestones and existing release gates. Triage new findings
from the [release regression checklist](familiarity.md#release-regression-checklist)
using the following priorities.

- **P0** blocks release when a supported essential task fails, data or
  recovery is at risk, or an access or familiarity barrier prevents
  independent completion. Require a fix and passing retest.
- **P1** targets 1.0 for material everyday friction. Record the workflow,
  evidence and retest. Document the decision and new target if deferred.
- **P2** covers optional personalization and convenience. Schedule for 1.1
  or later.

Review any proposed scope addition against these criteria and record its
impact on accepted work before scheduling it.

## From RC 1 to 1.0

[0.9.2 RC 1](https://github.com/luisriverag/amc_python/releases/tag/v0.9.2-rc.1)
is available for testing on copies. [0.9.3 is the stable release](https://github.com/luisriverag/amc_python/releases/tag/v0.9.3), published
with the human and device checks below still open.
Use the [RC results](https://github.com/luisriverag/amc_python/releases/download/v0.9.2-rc.1/verification.md)
as the starting point. The following checkpoints are proposed testing and
fix priorities. Combine them when the evidence is ready. Carry a failed
check forward explicitly and hold stable publication until it passes.

| Proposed checkpoint | What must pass |
| --- | --- |
| 0.9.3 · Familiarity and accessibility | Start the [returning collector checks](familiarity.md#ten-acceptance-checks). Run the priority collector tasks on installed desktops and physical phones. Test keyboard navigation, scaling and screen readers. Verify selection, batch scope, print output and access restrictions across web, API and MCP, including revoked sessions. |
| 0.9.4 · Migration and recovery | Round-trip a backed-up AMC 4.2.3.2 beta collection on Windows-1252 through Python and the original application. Compare IDs, loans, custom fields and artwork. Warn before unsupported conversions. Restore on another machine and demonstrate rollback after an interrupted save. |
| 0.9.5 · Scripts and metadata | Publish a status for each of the 242 installer scripts. For each supported script, verify preview, permissions, locked fields, apply, reopen and failure recovery. Replay provider responses and check live services where required. Keep audit-only corrections separate. |
| 0.9.6 · Release readiness | Freeze the supported platform, format and provider list. Close the four original port checks, reconcile redistribution notices with shipped files and repeat install, upgrade and rollback on each supported platform. Publish known limits and benchmark comparisons. |
| 1.0.0 RC | Run [R1–R8](#milestone-exit-checks) on the frozen candidate. Have a collector follow the published instructions on a clean machine with a real backed-up collection. Record failures, fix blockers and repeat affected checks. |
| 1.0.0 stable | Apply the [release criteria](#candidate-and-stable-release). Require zero unresolved blockers in supported workflows. Recheck changed binaries and verify published downloads, checksums and the signed container. |

Start with the [0.9.3 usability checks](ROADMAP.md#user-experience-first-in-093).
Prioritize browsing, bulk edits, keyboard access and small-screen workflows.
The earlier milestone numbers below group the original work register by
scope. Use the checkpoints above for scheduling after RC 1.

Start real collection recruitment, provider access and device testing now.
Work on these in parallel with fixes so missing samples or hardware surface
early. Record any proposed support changes for explicit review.

## Release decision

A collector should be able to migrate a supported catalog, maintain it on
desktop or web, enrich it with a supported script, recover it on a second
machine and upgrade without unexplained loss. A user must be able to tell
**before writing** which data the destination cannot preserve.

The proposed first stable release has five commitments.

- **Familiarity.** A returning AMC collector can recognize the workspace,
  locate familiar commands and complete supported everyday tasks without
  coaching or switching back to original AMC. Use the
  [ten acceptance checks](familiarity.md#ten-acceptance-checks) to record evidence.
- Support the JSON v1 working format and a tested upgrade path from 0.8.1.
  Start native write guarantees at **AMC 4.2.3.2 beta on Windows-1252**.
  List read, write and conversion directions separately. Widen a claim only
  with a registered original fixture and a recorded cross-application check.
- Verify each everyday workflow on its supported interfaces. Preserve
  existing CLI, API v1 and MCP contracts. Publish platform and permission
  differences, including which actions are desktop-only.
- Account for all 242 installer scripts. Publish an explicit supported set,
  plus the status of each remaining script. A provider outage can narrow
  the advertised set. It cannot turn an untested script into a pass.
  See the [v1 native and script evidence](v1-native-and-scripts.md) for the
  tested local workflows and the per-script ledger.
- Keep extension data, linked artwork and the original source recoverable.
  No unresolved silent data loss, unauthorized writes, leaked secrets or
  unrecoverable upgrade failures in a supported path.

## What is actually left

| Evidence at the baseline | What it means for planning |
| --- | --- |
| [44 of 48 original port items](IMPLEMENTATION_PLAN.md) checked | Four open items span licensing, packaged notices, accessible workflows and core scripts. Each maps to work below. This count cannot forecast effort. |
| [1,760 interface rows](upstream/interface-checklist.tsv) | 0 desktop and 0 web rows still say Review. The comparison used the original forms and Pascal source, not a side-by-side run on Windows. In the checklist now, 49 of 940 distinct controls are missing on the desktop and 86 on the web. All 30 P0 and 40 P1 entries link to tests for 23 workflows. See the [form assignments](upstream/interface-triage.tsv) and [coverage checks](coverage.md). Group duplicate handlers and separately test each route into a command. |
| [242 original scripts](script-results-0.8.0.tsv) | Nine fail parsing. Of 233 parsed scripts, 37 stop earlier than a request or preview, 193 reach a request and three return no changes. The sweep verified no live providers. |
| [0.8.1 changes](workflows.md) | One-way field sync, selective rollback, reports, presets, workspaces, QR sharing and file import exist. Remaining work includes conflict handling, complete translation, installed-app checks and genuine external samples. |
| [CI for the release commit](https://github.com/luisriverag/amc_python/actions/runs/50021694589) | All 13 jobs passed. Ubuntu 3.11 reported 956 tests passed, two skipped and 81% coverage. The configured floor is 80%, below the 82% planning target. |
| [Performance comparison](verification-0.8.0.md#performance) | At 100,000 rows, opening took 3.91 s versus 2.30 s and saving took 3.96 s versus 2.65 s. The CPUs differed. Reproduce on one machine before assigning a cause or setting a new budget. |

### Windows benchmark comparison

On December 26, 2026, 0.7.1, 0.8.1, and the 0.9.5rc3 development snapshot
were measured on the same Windows 10 22H2 host with an Intel Celeron N4020,
4 GB of RAM, and Python 3.12.14. Each version generated the same numbered
synthetic records with the same titles and years. Each size used a fresh
process and three warm-cache repetitions. Times are medians in seconds and
memory is the Windows process peak working set. The test uses JSON and a
two-column Tk table. [Benchmark script](../tools/benchmark_catalog.py)

| Movies | Revision | Open | Search | Save | Populate table | Scroll | Peak MiB |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 10,000 | v0.7.1 | 1.4562 | 0.0182 | 1.4432 | 0.2821 | 0.0843 | 74.0 |
| 10,000 | v0.8.1 | 1.0575 | 0.0174 | 1.2066 | 0.2205 | 0.0747 | 74.5 |
| 10,000 | `3290668` | 0.8347 | 0.0143 | 1.1531 | 0.2019 | 0.0738 | 78.5 |
| 50,000 | v0.7.1 | 4.8972 | 0.0882 | 6.6940 | 0.9513 | 0.0936 | 219.8 |
| 50,000 | v0.8.1 | 4.6846 | 0.0829 | 6.5579 | 0.9862 | 0.0954 | 220.9 |
| 50,000 | `3290668` | 4.2881 | 0.0759 | 5.6843 | 0.9237 | 0.0909 | 227.2 |
| 100,000 | v0.7.1 | 10.4464 | 0.1656 | 12.5899 | 2.2824 | 0.1144 | 400.6 |
| 100,000 | v0.8.1 | 9.6065 | 0.1691 | 12.9575 | 1.9293 | 0.1067 | 399.0 |
| 100,000 | `3290668` | 8.4652 | 0.1405 | 11.0008 | 1.8235 | 0.1029 | 405.3 |

No measured increase exceeded the 10% review threshold against either release.
The full desktop refresh, history, poster browsing, filtered batches and backup
rotation still need separate measurements.

A separate CSV import with 2,000 missing picture links and 500 unrelated files
took a median of 3.70 seconds before caching catalog locations and 2.16 seconds
with the cache. Both used three alternating runs under coverage on the same
host. The regression test checks that the import resolves the source catalog
once and reports all 2,000 missing pictures.

## Sequence and dependencies

Version labels below are **engineering milestones**. Combine short milestones
into one tested public build. Reserve release uploads for agreed checkpoints.
A candidate build is required for installed-app tests. Publish only after
the evidence belongs to the exact candidate commit.

| Milestone | User outcome | Must be ready first | Proposed distribution |
| --- | --- | --- | --- |
| 0.8.2 | Safe edits, repeatable measurements and a documented support boundary | 0.8.1 baseline | Internal |
| 0.8.3 | Repeatable script imports with clear failure and provenance records | Field rules and script baseline | Combined preview if external testing is needed |
| 0.9.0 | Migrate, compare, restore and reopen a real collection | Storage, identity and recovery tests | Preview if migration testers need packages |
| 0.9.1 | Complete frequent tasks by keyboard and on small screens | Workflow inventory and migration fixtures | Internal |
| 0.9.2 | Verify provider, platform and distribution claims | Feature work complete | Feature freeze and beta |
| 1.0.0-rc.1 and later candidates | Prove clean installs, upgrades and recovery from actual packages | Beta evidence and agreed scope | Test candidates |
| 1.0.0 | Publish the verified build, guarantees and recovery instructions | All release gates closed | Stable |

### What can start now

**Start with one round trip.** Take a copy of a 0.8.1 collection through
an edit, a rejected stale write, a portable restore and a reopen. Use the
same collection to check what a user sees after each operation. This gives
the team a small reproducible failure case before expanding the field matrix.

| Start | Finish in this order | What can proceed independently |
| --- | --- | --- |
| Data safety | A1 field expectations → A2 identity and write safety → C1 original AMC comparison → C2 preservation decision → C3 cross-machine recovery | Start local restores now. Run C4 against C1 fixtures. Three-way sync (C5) can follow C2 and C3. |
| Scripts | B1 inventory → B2 runtime cases → B3 supported set → B6 distribution review with A7 | Run the offline sweep now. B4 provenance and B5 updates can ship separately. Recheck B6 if either changes shipped files. |
| Everyday use | A4 selection and focus → D1 workflow decisions → D5 installed accessibility checks | Start D6 permission tests and A3 performance measurements on 0.8.1. Repeat after relevant changes. |
| Release | A7 and B6 → E1 package audit → E2 upgrade and recovery → E4 qualification | Draft E3 scope now. Finalize it with evidence before E4. Book device, language and provider reviews early. |

A dependency here controls when an item can **close**. Discovery, tests
and access requests can start earlier. If a P1 change ships, rerun the
affected P0 checks. A deferred enhancement cannot excuse a regression in
an existing feature.

### Milestone exit checks

Use these eight demonstrations to review the 31 work items. They group all
56 [collector tasks](#collector-tasks) by the risk they exercise. A successful
demonstration provides evidence for the linked items. Each item still needs
its own completion evidence. At an early checkpoint, record later tasks as
open and check the existing behavior for regressions.

| Run | Review by | Work | Collector tasks | Show the reviewer |
| --- | --- | --- | --- | --- |
| R1 | 0.8.2 | A1 A2 | U04 U07 U08 U37 | Save a renumbered record, reject a stale edit and recover from an interrupted replacement. Compare IDs, values and original file hashes. |
| R2 | 0.8.2 | A3 A4 A5 A6 | U06 U20 U27 U28 U34 U40 U51 | On a large filtered catalog, select across pages, edit and print a subset. Show the exact affected IDs, keyboard focus, translated prompts and matched timings. |
| R3 | 0.8.3 | B1 B2 B3 B4 B5 B6 | U18 U19 U43 U50 | Run one supported script through preview, locked fields, apply and reopen. Show a failed request leaves data intact. Reconcile all 242 entries and identify what ships. |
| R4 | 0.9.0 | C1 C2 C3 C4 | U03 U11 U21 U24 U36 U41 U46 | Edit a genuine AMC copy, reopen in the original app and compare. Restore to a second machine without the source drive. Show advance loss warnings and recover excluded data from the working copy. |
| R5 | 0.9.0 | C5 C6 C7 | U15 U16 U17 U22 U38 U39 U42 | Repeat an import, resolve a moved file with two possible matches and compare divergent catalogs. Demonstrate safe cancellation. Record any deferred connector or sync feature and its tested alternative. |
| R6 | 0.9.1 | D1 D2 D3 D5 D7 | U02 U05 U09 U10 U12 U13 U14 U26 U29 U30 U31 U32 U33 U35 U52 | Using the keyboard, find a title, edit an Extra, lend and return a group, log a viewing and find help. Compare saved results, accessible names and focus on supported devices. |
| R7 | 0.9.1 | D4 D6 | U23 U25 U44 U45 U47 U48 | Open a private catalog on a phone. Compare guest, reader and editor access, revoke a session, retry a stale edit and inspect the saved record. Repeat applicable API checks and test CLI and MCP contracts separately. |
| R8 | 0.9.2 and RC | A7 E1 E2 E3 E4 | U01 U49 U53 U54 U55 U56 | Install actual packages on clean machines, upgrade an existing profile, replay R1–R7 as applicable and roll back using only published instructions. Match asset digests to the reviewed inventory. |

**Decision after each run.** Record the candidate SHA, operator, platform,
evidence and unresolved work IDs. A failure involving a wrong record,
silent loss, exposed private data or a failed recovery stops the affected
release. Save a sanitized reproducer and retest on the fix. For other
missing P0 evidence, keep the item blocked. For a P1 deferral, record the
affected task, workaround, reviewer and next milestone before closing the
review. A run with a deferred feature must identify the narrower scope tested.

## First work cycle

Start the [collector tasks](#user-acceptance) and [participant sessions](#who-to-involve-and-how-to-test) alongside the technical checks.
Use the first sessions to adjust priorities before estimating the next cycle.

| Order | Deliverable | How to finish it |
| --- | --- | --- |
| 1 | Freeze comparison inputs | Record 0.8.1 SHA, fixture hashes and test commands. Save a scratch catalog with accents, duplicate numbers across catalogs, custom fields, Extras, a loan, linked and embedded pictures, a viewing and an edition. |
| 2 | Test the highest-risk write | Renumber one copy, edit the same field on two copies and independently edit a second field. Reproduce the current sync behavior. Add a failing test for ambiguous identity before implementing a resolver. |
| 3 | Establish reproducible baselines | Run the three benchmark sizes and the two script sweeps. Produce machine-readable differences against the linked reports. Record runner, input hash, repetitions and any environment mismatch. |
| 4 | Classify the first 30 interface rows | Verify New, Save, Import, HTML, Thumbnails, template editing, Extras, media import, script import and scripting in desktop and web. Link a test or a recorded difference per command and entry point. |
| 5 | Review scope and estimate | Name the operator for each external check, identify blocked inputs and estimate the next two milestones using actual results. Keep calendar dates open until the first measurements and hardware availability are known. |

Start the native and script fixtures in parallel. Keep storage changes
serialized through the shared [application boundary](decisions.md#adr-0002-catalogservice-as-the-one-shared-application-boundary).
Rerun all affected adapters after each change.

### First reproducible experiment

Use two movies with the same title and different numbers, covers and loans.
Enable IDs, record the number-to-ID map and hash both the source and artwork.
Keep a read-only reference, two writable copies and an empty restore folder.
Run this first with JSON, then with the supported native working format.

| Operation | Expected result | If the comparison fails |
| --- | --- | --- |
| Open one file twice. Renumber in the first session, then save an edit from the stale session. | The second save fails. The file hash equals the first successful save. Each loan and cover still belongs to the same ID. | Reopen A2 and retain both revisions. |
| Compare the independent copies after changing the same field differently. Repeat without IDs. | Show the intended target before applying anything. Cancel leaves both hashes unchanged. Record ambiguous matches separately from the proposed C5 resolver. | Escalate any silent overwrite to A2. Track missing comparison tools under C5. |
| Pack and restore with the source unavailable. Repeat with a damaged archive. | Compare the restored logical fields, IDs and picture hashes. Relative paths may change. The damaged archive cannot replace a good catalog. | Trace omissions to A1 and recovery failures to C3. |

Run the existing regression subset from the checkout as a starting point.

```sh
python -m pytest -q -rs tests/integration/test_application.py tests/integration/test_storage_failures.py tests/unit/test_portable.py tests/unit/test_workflows.py
```

On Linux at the 0.8.1 code baseline, 92 tests passed and two Windows
replacement cases skipped. Run those on Windows. [Initial round-trip checks](data-formats/round-trip-checks.md) cover local
restore, stale edits, export fields and selected sync conflicts. Physical
cross-machine restoration and the full comparison matrix remain open.

### First ten command checks

Each command has three entries in the [original interface inventory](upstream/interface-checklist.tsv).
Exercise all three entry points where they exist. Record desktop and browser
outcomes separately. Mark a deliberate difference with the equivalent user
action and its limitations. The rows below describe tests to run.

| Original command | Acceptance scenario | Follow-up |
| --- | --- | --- |
| `ActionFileNew` | Create an empty catalog, cancel a second creation and confirm the first survives. Check behavior with an existing destination. | A2, A4 |
| `ActionFileSave` | Compare automatic saving with explicit Save. Interrupt a write and verify both disk and on-screen state. | A2 |
| `ActionFileImport` | Import a collision, inspect affected counts, cancel, then retry with each conflict policy. | C1, C6 |
| `ActionMovieExtrasShow` | Add, reorder and remove an Extra with artwork. Undo, save and reopen with the same order and links. | C1, D2 |
| `ActionMovieImportFiles` | Cancel a scan, move a folder, handle duplicate basenames and scan again without adding duplicates. | C7 |
| `ActionMovieImportScript` | Preview a recorded match, protect a manual field, reject stale changes and undo an accepted batch. | B3, B4 |
| `ActionDisplayThumbnails` | Change scale and pages with missing images, preserve selection and replace a cached poster. | A3, D2 |
| `ActionDisplayHTML` | Switch movies with accents, missing custom fields and escaped markup. Check that the selected record drives the preview. | A6, D4 |
| `ActionToolsScripting` | Discover bundled and user scripts, update a copy with a shared unit, cancel and recover the previous version. | B5, B6 |
| `ActionHTMLEditor` | Save, reopen and print full and individual templates. Compare the source catalog before and after preview. | A6 |

For the 13 P1 commands, group picture copy, paste and undock with C7, print
with A6, movie copy, paste, Undo, next, previous and URL copy with A4 and
D2, field management with C4, loans with C7 and language with A5.

## Work register

There are **31 work items**, including **20 P0** and **11 P1**. Each ID is a unit to schedule and verify. **P0** blocks its milestone and
stable release. **P1** is planned before 1.0. Moving it requires an explicit
decision, a revised target and an updated user-facing limitation. **P2**
is optional. For work involving a limited compatibility claim, the P0
requirement is to prove the claim or explicitly exclude the unsupported
combination before freeze. A failure affecting already supported data,
access control or recovery always blocks.

The lead column names the responsible area. Assign a person when starting
an item. All rows start open. On completion add a dated evidence link, SHA,
test or manual result and any limitation to the row. For a blocked item,
record the missing input and the next action. Keep historical audit results
intact.

### 0.8.2 Stabilize existing workflows

| ID | Priority | Lead | Work and completion evidence |
| --- | --- | --- | --- |
| A1 | P0 | Formats | Build a field-by-direction matrix for JSON, native working and interchange files, XML, CSV and portable archives. Classify typed, opaque, converted, omitted and rejected fields. Include extension versions, repeated tags, raw dates, encodings and unknown sections. Attach expected losses to fixtures. |
| A2 | P0 | Storage | Test stable IDs through copy, renumber, merge, delete, scoped export and external edits. Detect stale or ambiguous mappings before a write. Exercise a stale second writer, cancellation, disk-full and interrupted replacement for catalog, pictures, backup, templates and preferences. Compare bytes and reopen after failure. |
| A3 | P0 | QA | Run 0.7.1, 0.8.1 and candidate on identical inputs and hardware. Report median open, search, save, table populate, scroll and peak memory over three runs at 10k, 50k and 100k. Investigate repeatable time or memory increases above 10%. Measure real desktop refresh, history, thumbnails and backup rotation separately. |
| A4 | P0 | Desktop | Reproduce the ten P0 commands on empty, single, filtered, sorted and multi-selected catalogs. Retain search, selection, scroll and focus after edit or reopen. Show when edits leave the current filter. Verify checked versus selected scope, changed counts, cancellation and Undo. |
| A5 | P1 | Localization | Inventory untranslated messages, dynamic menus, editor fields, errors, prompts, accessibility text and reports. Done: Spanish and French in windows, web pages and common errors. Test accented strings, long labels, restarts and untranslated catalog content with a reviewer for each language. |
| A6 | P1 | Reports | Extend the single-movie editor to full catalogs. Preview and print full and individual pages, item and Extra loops, custom fields, artwork and rating icons. Save named import/export settings, encodings, paths and paper options. Compare output to AMC and prove preview leaves catalog and files untouched. |
| A7 | P0 | Release | List shipped dependencies, script revisions, shared units, bundled assets, build tools and excluded historical trees by package. Start the notice review. Record the expected signing status and checksum verification method per artifact. Record which installers need physical test machines. |

### 0.8.3 Verify scripts and metadata

| ID | Priority | Lead | Work and completion evidence |
| --- | --- | --- | --- |
| B1 | P0 | Scripts | Reproduce the [installer sweep](baseline-0.7.1.md#original-scripts) using the pinned archive and 27 units. Keep installer originals, fixes and publisher revisions separate. Classify nine parse failures, 20 choice or decision stops and 17 other runtime stops. Record explicit fixture inputs. Never auto-accept a license. |
| B2 | P0 | Runtime | Prioritize shared Pascal and host gaps by affected scripts. Cover list operations, regular expressions, XML, encoding, pictures, Extras, dialogs and bounded execution. Compare a minimal original example for each fix. Verify timeouts, denied hosts, file restrictions, malformed responses, cancellation and credential redaction. |
| B3 | P0 | Providers | Select a core set from the [script plan](ROADMAP.md#full-script-compatibility). Start with maintenance, corrected OMDb, IMDb actor Extras and one search-and-select importer. Test no match, multiple results, successful update with and without pictures, locked fields, stale apply, failure, Undo and reopen. Keep dated, authorized live evidence separate from sanitized replay. |
| B4 | P1 | Metadata | After A1, record provider, script revision and timestamp for each accepted field. Preserve manual locks and mark later manual edits. Test partial acceptance, failed apply, duplicate merge, undo and export privacy. Never record request secrets. |
| B5 | P1 | Scripts | Add saved per-script options and safe updates of scripts with companion units. Show differences, provenance and permissions. Handle interrupted downloads, mismatched units and rollback without overwriting user edits. Verify a fresh install and an upgraded user copy. |
| B6 | P0 | Release | Reconcile every entry in the bundled manifest with its license and test status. Distinguish discoverable scripts from supported ones in the UI and notes. Exercise the supported set from each package. Publish all 242 outcomes including provider unavailable, untested and unsupported. |

**Script evidence rule.** Count parser, offline execution, recorded replay,
live check, preview, apply, failure and reopened data separately. Preserve
the [0.8.0 results](script-results-0.8.0.tsv) as a fixed reference.
A live check needs a provider, date, revision, consent and redacted result.
Follow the [bounded source interpreter decision](decisions.md#adr-0010-interpret-amc-script-source-with-a-bounded-host).
Track the rest of the core website pack, including Allociné, Amazon France,
ČSFD, Filmweb, OFDb, MyMovies and ItalianMultisite, even where an external
service is unavailable.

### 0.9.0 Prove migration and recovery

| ID | Priority | Lead | Work and completion evidence |
| --- | --- | --- | --- |
| C1 | P0 | Formats | After A1–A2, load genuine AMC files, edit in Python, reopen and save in original AMC, then reopen in Python. Compare all fields, ordered custom definitions, duplicate tags, Extras, picture bytes, relative paths and settings. Publish supported producer builds and code pages per direction. |
| C2 | P0 | Storage | Test what happens to IDs, retired aliases, loans, viewing history, reviews, editions, locks and provenance when original AMC rewrites settings. Decide between embedded metadata, a versioned companion and an explicit working-copy restriction. Require a preflight loss report and reversible migration before changing the format. |
| C3 | P0 | Recovery | Restore a Windows-created archive into empty folders on macOS and Linux and reverse the transfer. Check case, accents, moved drives, missing paths, embedded and linked art including Extras, templates and metadata. Inject corrupt and interrupted archives. Verify the source survives, recovery chooses a valid copy and retention never removes the last verified backup. |
| C4 | P0 | Editor | Preview deletion, renaming, reordering, defaults and type changes for populated custom fields. Show failed conversions, reject destructive ambiguity and test cancel, Undo, backup and interchange. Preserve unknown data or report loss before export. |
| C5 | P1 | Sync | After C2, keep the current one-way review and add three-way comparison with a known common base. Separate one-sided edits, identical edits, conflicts, deletions and unmatched records. Without a trusted match require manual pairing. Verify both backups before writing, detect drift and recover if the second write fails. A repeat sync must be empty. |
| C6 | P1 | Import | Compare authentic DVD Profiler, GCstar and Kodi samples with the field map. Test Jellyfin against an authorized server including paging, duplicate IDs and connection failure. Verify CSV column mapping and encoding presets, XML extensions and nested data, scoped export and image sidecars. Document unsupported fields and directions. |
| C7 | P1 | Media | Test moved and renamed media, same-size collisions, multi-disc files, edition links, player choices, missing FFprobe, subtitles and HDR. Verify naming, compression, crop and clipboard policies, supplementary artwork, grouped borrowers, due dates, returns and original loan-history TSV behavior. |

**Failure drill.** Keep immutable originals and a checksum manifest. Interrupt
each migration step before and after replacement. Restart with the previous
release, restore to a fresh directory, compare counts, identities, fields
and file hashes, then replay the migration. Record the first divergent
record, the recovery action and the result. Run this with disposable copies.

### 0.9.1 Finish the daily workflows

| ID | Priority | Lead | Work and completion evidence |
| --- | --- | --- | --- |
| D1 | P0 | UX | Review the [collector tasks](#collector-tasks). Complete the 23 prioritized command comparisons and triage every remaining [interface entry](upstream/interface-checklist.tsv). Record availability, intentional difference, follow-up owner or exclusion per surface. Collapse duplicate handlers only for reporting. Reproduce each high-risk gap on the original app. No unclassified release-critical workflow at freeze. |
| D2 | P1 | Desktop | Finish multi-value grouping, empty/error groups, formatted titles, custom-field sorting, paste chosen fields, saved pane geometry, thumbnail selection, keyboard navigation and Extras ordering. Compare original defaults, alternate layouts, menus, toolbars, file and URL commands and recent-edit behavior. |
| D3 | P1 | Search | Define supported AMC expressions and insertable fields/operators. Verify repeat navigation, regex limits, dates, locale, numbers, casts, concatenation, conditions and nesting against original results. Show actionable errors for excluded expressions. Test the same queries in desktop and web. |
| D4 | P1 | Web | Add cancellable background script previews, scoped progress, prompts and saved settings. Implement column width/order, per-image batch crop and safe custom HTML preview. Test logout, cancellation mid-job, two sessions and no cross-user result access. |
| D5 | P0 | Accessibility | Run [installed keyboard and layout checks](ROADMAP.md#now-keyboard-and-layout-verification). Include Windows 100/125/150%, Intel Monterey, Apple Silicon Retina, Linux, mobile portrait, browser zoom and screen readers. Record actual names, focus, contrast and recovery paths. Provide a tested equivalent for any inaccessible essential task. |
| D6 | P0 | Interfaces | Verify anonymous, reader and editor access across web pages, downloads, images, API and script jobs. Check MCP separately against its own transport and tool permissions. Cover revoked tokens, expired previews, stale writes and private caching. Test CLI exit codes, JSON shapes, OpenAPI examples, MCP permissions, credentials, update downloads and diagnostic exports using synthetic secrets. |
| D7 | P1 | UX | Use consistent action names, errors and selection counts. Capture empty, selected, disabled, stale and error states. Verify keyboard-only create, browse, edit, loan, restore and export on packaged desktop and narrow web. Link the manual from Help. |

### 0.9.2 Freeze and qualify

| ID | Priority | Lead | Work and completion evidence |
| --- | --- | --- | --- |
| E1 | P0 | Release | Close A7 against actual wheel, sdist, Windows executable, both Mac DMGs, Debian package, Extras and container. Inspect included files, licenses, notices and script manifest. Exclude uncleared material. Record package hashes, signature status and provenance. |
| E2 | P0 | QA | Clean install, upgrade from 0.8.1 and the last public preview, restore and roll back per supported target. Check file associations, user settings, scripts, accented asset names, real browser download and first launch. Test copied Mac app signatures and Gatekeeper separately. Record Windows warnings for the unsigned EXE. Verify the DEB checksum and installed version. |
| E3 | P0 | Maintainers | Freeze the supported OS, Python, data, API and provider matrix. Resolve all five original checklist items with evidence or publish the remaining gap without checking it off. Define 1.x compatibility, deprecation, security reporting and recovery policy. Update examples, translations, release notes and troubleshooting. |
| E4 | P0 | QA | Run all supported CI jobs and repeat A3, B1–B3, C1–C3 and D5–D6. Report test failures, skips, platform coverage, performance differences and open defects by severity. Recheck genuine data and installed packages. Link the evidence for each decision. |

## Candidate and stable release

1. **Freeze.** Review every P0 and P1 row and [R1–R7](#milestone-exit-checks).
   Hold for missing prerequisite evidence. Run R8 on the built candidate. Record owner, impact, workaround and next target for accepted
   limitations. Require explicit agreement before narrowing support.
2. **Candidate.** Prepare one immutable commit. Run the [release checks](ROADMAP.md#release-verification)
   with all supported jobs green. Keep the 80% CI floor and require 90% combined,
   93% statement and 85% branch coverage on Ubuntu Python 3.12. No skipped test may
   stand in for a promised workflow. Only blocker fixes enter the candidate.
3. **Rehearsal.** Use a clean machine and a real, backed-up collection to
   complete import → edit → script preview → apply → loan → export → restore.
   Verify the rollback instructions without developer tools. A changed
   binary requires fresh package evidence. If the stable version changes the SHA or package bytes, rerun CI,
   E1, E2 and E4 against that final build before tagging.
4. **Go or hold.** Review [familiarity results](familiarity.md#ten-acceptance-checks)
   with the other candidate evidence. Hold stable publication for missing
   evidence or unresolved failures on essential supported tasks. Track
   cosmetic preferences separately. Require zero open supported-path data-loss, access-control,
   upgrade, recovery, launch or essential-task blockers. Require clean
   redistribution evidence. Windows publisher signing, Apple Developer ID
   and notarization are deferred through 1.0 unless the policy changes.
   Their absence and the expected trust warnings do not block release.
   Hold an affected artifact for a checksum mismatch, invalid Mac ad hoc
   signature, failed launch test or failed container signature verification.
5. **Publish and verify.** Tag only the tested SHA. Compare asset hashes,
   verify the signed container digest, smoke-test the published downloads
   and check that user-facing links resolve. On a critical regression stop
   promotion, point users to the previous verified build and recovery guide,
   preserve the evidence and issue a new patch version.

**Scope checkpoint.** At the end of each milestone, publish a short internal
summary of P0 items open, P1 items moved, high-risk workflows still untested
and evidence added since the last checkpoint. Re-estimate only the remaining
work. Count a reopened defect against its original item. Avoid a combined
percentage across features, control rows and scripts.

Use one evidence record per candidate. Start each row at **Open** and
record **Pass**, **Blocked** or **Excluded** with the corresponding decision.

| Check | Required record |
| --- | --- |
| Build | SHA, distribution, OS and architecture, Python version, CI link, asset digest |
| Catalog | Fixture and hash, producing app, code page, direction, expected differences, actual diff, restore result |
| Interaction | Collector task ID, desktop and web outcomes, workaround or outstanding issue, input method, display scale, screenshots or transcript, result and reviewer |
| Familiarity | S02 check number, expected AMC behavior, actual outcome, coaching or fallback needed, retest and reviewer |
| Provider | Script and unit revisions, replay fixture, live status and date, proposed fields, apply/reopen result |
| Decision | Blocker or exception, owner, evidence link, disposition and next target |

## Decisions and external dependencies

| Decide by | Input needed | Work that can continue meanwhile |
| --- | --- | --- |
| Start of 0.8.2 | Supported OS versions and access to physical machines, including Intel Monterey | Build test catalogs, automate scale checks and prepare a manual test sheet. |
| Start of 0.8.3 | Core provider list, test permissions, valid accounts and sanitized recordings | Run offline, compare revisions, test failures and prepare replay fixtures. |
| Before 0.9.0 writes | Genuine AMC builds and non-sensitive catalogs, including a second code page if claimed | Characterize unsupported inputs and preserve current read/write limits. |
| Before beta | A named reviewer for the shipping inventory | Check published hashes, platform warnings, license manifests and rollback behavior. |
| Before freeze | Language reviewers and real screen-reader users | Audit missing strings, test focus and supply reproducible task scripts. |

## Optional and later work

Keep barcode lookup and camera scanning, offline web browsing, Excel, Plex,
Access import, SQL export, optical-disc detection and exact legacy cosmetic
options in the backlog. Promote them only with a use case, owner, fixture
and agreed change to scope. Expanded legacy 1.0–3.0 and code-page claims
need genuine examples. Keep full installer compatibility under active review
even when individual providers are unavailable. FreeReport binary designer
compatibility, direct VCL language resource loading and unrestricted IFPS
bytecode execution remain outside the proposed stable contract.

## User acceptance

Use these checks alongside the [original interface inventory](upstream/interface-checklist.tsv)
and the [collection workflows](workflows.md). Each row is an **open question
to test** under an existing work item. The work item's priority applies to
its agreed scope. A legacy convenience in a scenario needs a decision, not
an automatic promise of parity.

### How to find omissions

1. In the first cycle, invite a new collector and someone migrating a
   long-used AMC catalog to show how they normally add, find, lend and share
   a movie. Ask what they did the last time they needed the original app,
   a spreadsheet or a workaround. Let them try first without menu hints.
   Include a keyboard user and someone using a phone or second computer.
   Use disposable copies and keep private catalogs, paths and names local.
2. Start with U01, U03, U06, U07, U13 and U24. Repeat on the installed
   candidate. For each task record build, platform, starting state, expected
   result, actual result, prompts needed and a sanitized reproducer. Check
   desktop and web separately. Record a substitute path when one surface
   lacks the action. Verify persisted changes after reopening.
3. At each milestone review support reports, open issues and unexpected
   workarounds. Give each new need a scenario ID, affected users, frequency,
   impact, owner and work item. Check the original help and application when
   expectations differ. A missing command and a command nobody can find
   deserve separate findings. Record missing participant feedback as a gap.
4. Before freeze, D1 reviews every scenario. Record **verified**, **fix**
   (issue and retest), **documented alternative** (tested steps) or **defer**
   (reason, owner and user-facing limitation). E4 holds the release for
   data loss, unauthorized disclosure, or a broken promised workflow.
   Preserve evidence for both successful and failed attempts.

### Who to involve and how to test

The original interface inventory describes controls. It cannot tell us who
struggles with a task, where they give up, or what happens away from a desk.
The following sessions combine tasks across milestones. Treat them as a
recruitment and test plan. No participant results have been collected here.

| Session | Context to include | Tasks | What to observe |
| --- | --- | --- | --- |
| S01 | First catalog, unfamiliar computer, standard account | U53 U35 U33 U29 | Can someone install, recover from a mistake and find their saved file without coaching? |
| S02 | [Long-time AMC user with personal scripts and layouts](familiarity.md#first-minute) | U03 U10 U11 U50 U51 | Which original command, shortcut, default or file still sends them back to AMC? |
| S03 | Screen reader and keyboard on installed desktop and browser | U30 U06 U07 U26 | Can the person identify the exact affected rows before committing, then verify the result? |
| S04 | Low vision, limited dexterity, touch or speech input | U31 U32 U25 U33 | Can the task be completed at the chosen scale and input method without precise pointing or timed responses? |
| S05 | Multilingual household or translator | U34 U27 U09 U39 | Which values change during entry, search, sort or interchange? Can a user understand a loss warning in the selected language? |
| S06 | Collector with many copies, discs and loans | U36 U37 U38 U13 U52 | Can the user tell which physical copy is available and recover from an incorrect match? |
| S07 | Limited connectivity, storage or older hardware | U40 U43 U41 U42 U24 | What still works offline or after interruption? Which files must be carried separately? |
| S08 | Shared device, private server and invited reader | U23 U44 U45 U46 | Ask each person to predict what is visible. Compare predictions with actual access and remaining local copies. |
| S09 | Command-line user, integration maintainer or self-hosting operator | U47 U48 U49 U56 | Can the operator detect a failure, avoid a duplicate write and explain the recovery to someone else? |
| S10 | Replacement computer, departing user or new custodian | U01 U54 U55 U24 | Can another person recover the collection using the handover materials alone? |
| S11 | Collector switching between work and personal catalogs | U02 U05 U08 U14 | Can they tell which catalog is open and verify where a new movie and its viewing history went after renumbering? |
| S12 | Large media library with multiple drives and bonus discs | U12 U15 U16 U28 | Can they reconnect the right files without confusing covers, Extras or editions while the grid refreshes? |
| S13 | Spreadsheet migrant using metadata providers and printed lists | U17 U18 U19 U20 U21 | Can they preserve personal fields and produce a useful printout and reusable export after an incomplete lookup? |
| S14 | Two computers, conflicting edits and interrupted saves | U04 U22 U24 | Can they recognize a stale copy, decline an unsafe change and restore independently without overwriting newer work? |

Offer an accessible written task, spoken walkthrough or asynchronous session
in the participant's preferred language where possible. Let participants
use their own assistive settings, pause or stop. Ask permission before
recording. Use synthetic data by default. Keep only the relevant sanitized
steps and outcome. Never require disclosure of a disability or private library.

**Record each attempt** with a session and task ID, build, surface, role,
input method, language, device, start state and expected result. Distinguish
independent completion, completion with help, a workaround, abandonment
and a wrong result. Note the first point of confusion and compare the saved
state after reopening. Keep observed user feedback separate from developer
walkthroughs, automated checks and untested assumptions.

**Prioritize by harm.** One confirmed wrong-record change, silent loss,
access violation or inability to recover a supported library blocks release.
An inaccessible essential action needs a verified equivalent or a fix.
Route friction and missing conveniences to the parent item with frequency,
impact and a proposed target. Never discount a severe finding just because
only one person encountered it. A feature outside scope needs an explicit
decision and an honest description of what users can do today.

**Before beta**, list contexts with no participant evidence, unsuccessful
tasks, unresolved blockers and workarounds awaiting verification. For each
supported surface repeat essential paths with its actual input methods.
Include a difficult combination such as translated controls at high zoom
or a screen reader with filtered bulk selection. Repeat affected sessions
after changes and review new reports after release. Count tested contexts
and outcomes separately. Planned sessions cannot establish coverage
of every user or substitute for an individual task result.

### Collector tasks

| ID | Work | User goal | What to try and observe |
| --- | --- | --- | --- |
| U01 | E2 | Install or upgrade without losing my setup | Launch a fresh download on each supported OS, including Intel Mac if supported. Check the download hash, expected platform warnings, copied Mac signature and accented script names. Upgrade with personal settings, templates and edited scripts. Verify what survives and how to roll back. |
| U02 | D1 | Choose which catalog opens | Try an empty start, last file, named file, double-click and Open without adding to Recent. Remove a stale network path. Check title, location, catalog properties and recent history after restarting. |
| U03 | C1 | Keep using my original catalog | Open a copy with accents, multiline notes, partial dates, blank and zero values, pictures, custom fields and Extras. Change one value, save as a second file and reopen in original AMC. Compare untouched fields and verify advance warnings for unsupported data. |
| U04 | C3 | Recover from a failed save | Close with unsaved edits, cancel, then try a read-only folder, full disk and interrupted write. Find the last good backup, restore separately and compare. Check that retrying cannot destroy the good copy. |
| U05 | D1 | Enter a shelf of movies quickly | Add several titles using defaults, pick lists, autocomplete and keyboard navigation. Try gaps in numbering, a duplicate, a box set and two editions with the same title. Confirm the next number and identity before saving. |
| U06 | D1 | Select All with confidence | Focus a text field and press Ctrl+A or Cmd+A, then focus the list and repeat. Filter across pages, select one group, reverse sort and clear the filter. Distinguish page, all matches, current row and persistent checks by count and identity. |
| U07 | A2 | Change only the intended movies | Check a hidden row. Select different visible rows, copy, paste, batch edit, delete, cancel and undo where available. Compare affected IDs with the preview. Reopen and verify hidden rows, checks and undo limits. |
| U08 | A2 | Reorganize without breaking history | Change one number, renumber a subset and merge catalogs with overlapping numbers. Follow editions, Extras, loans and viewings to the correct movie. Reject ambiguous matches. |
| U09 | D3 | Find a movie when I remember one detail | Search an alternative title, accented actor, number, blank field and custom value. Try next, backwards, whole field, combined conditions and a saved filter. Recover from zero results and return to the same movie. |
| U10 | D2 | Browse my collection my way | Switch list, grid, thumbnails and HTML. Sort by multiple fields, move title articles, group by multiple genres and inspect empty groups. Check counts, columns, panes, toolbars, previous, next and random within the view. |
| U11 | C4 | Bring my own fields | Reuse a schema on a new catalog. Edit types, choices, defaults and order. Rename a field used by a filter or template, then attempt deletion. Check preview, cancellation and recovery of values. |
| U12 | D1 | Manage discs and bonus material | Add several Extras, edit together, reorder, renumber and copy between movies. Verify pictures, links, tags and defaults. Delete one Extra and check the parent and siblings. |
| U13 | D1 | Lend and return a stack | Lend a mixed selection including a title already out. Distinguish borrowers with similar names. Check due, overdue, partial return, renewal if offered, borrower history and export after reopening. |
| U14 | C2 | Remember what I watched | Log a repeat viewing, correct a date and rate two editions separately. Compare last watched, history, personal rating, provider rating and statistics after a metadata update and format conversion. |
| U15 | C7 | Move my media library | Import a directory and a disc. Try multiple audio tracks, subtitles, a renamed share, offline drive and two same-sized files. Preview relinking and test open, reveal, browse and copy path or URL without launching the wrong file. |
| U16 | D1 | Organize covers and stills | Drag, paste, link, embed, undock, replace and export movie and Extra pictures. Try a broken link, duplicate filename and a shared image. Confirm removal leaves unrelated originals intact. |
| U17 | C6 | Import a spreadsheet or another manager | Map reordered columns, quoted delimiters, newlines, legacy encoding, ISO dates, picture paths and multiple Extras. Retry the same import. Compare skipped rows, duplicates and rejected values against the source. |
| U18 | B3 | Fetch the right metadata | Search a remake with multiple matches, select a language and inspect the proposed picture and fields. Preserve manual edits. Try no match, timeout, cancellation and a retired provider. Finish the entry offline. |
| U19 | B5 | Keep a trusted script working | Change script options, update a shared unit and retry with a local modification. Check trust prompts, saved options, rollback, proxy behavior and diagnostics without exposing credentials. |
| U20 | A6 | Print a list or make a shareable catalog | Preview checked and filtered subsets in a custom template. Check page breaks, order, accents, missing art, relative links and output collisions. Open the result on another computer and check for private notes, borrower names and local paths. |
| U21 | A1 | Get my data out again | Export all, checked and filtered scopes. Reimport a spreadsheet and a supported interchange file. Compare IDs, values, field definitions and counts. Check the warning for every omitted field or attachment. |
| U22 | C5 | Work on two computers | Edit the same file from two sessions or sync two copies after offline changes. Test deletion versus edit and a stale save. Require an explicit conflict or safe refusal and a recoverable original. |
| U23 | D6 | Share safely with family | Open a shared link as guest, reader and editor. Try direct URLs for images, exports and edits. Inspect borrower details, notes and paths against the stated privacy rules. Revoke access and retest. |
| U24 | C3 | Restore on a replacement computer | Start with only the backup and an empty profile. Disconnect the original drive. Check posters, Extra images, template dependencies, history, scripts and media. List external files the user must copy separately before retiring the old machine. |
| U25 | D4 | Use a phone or an unreliable connection | Browse on a narrow screen, go back, refresh, drop the connection during a batch and retry. Verify progress, cancellation, stale forms and duplicate prevention. Explain offline limits before editing. |
| U26 | D5 | Navigate without a mouse | Start at launch and complete add, find, edit, lend and export using the keyboard. Check focus after dialogs, disabled actions, shortcuts, accessible names, contrast and clipping at high scaling. |
| U27 | A5 | Work in my language | Change language, restart and inspect dynamic menus, validation, help and dates. Enter decimal ratings and non-Latin titles. Check locale-independent storage and fallback messages. |
| U28 | A3 | Keep a large collection responsive | On the largest benchmark, search, scroll covers, group, refresh and cancel a slow task. Check input responsiveness, progress, memory and selection after completion against the baseline. |
| U29 | D7 | Get help when stuck | Look up a familiar legacy command from Help. Find the version, update information, keyboard equivalent and recovery instructions. Produce a useful diagnostic report without private data. |
| U30 | D5 | Use a screen reader without sighted help | From launch, find a movie, hear the selected and checked counts, change a custom field, correct an error and return a loan. Verify names, roles, values, order, progress announcements and focus after closing dialogs. |
| U31 | D5 | Read large text and distinguish states | Use high contrast, dark mode and 200% zoom. Move between displays and try a narrow portrait view. Read clipped titles and differences without relying on color. Reach every confirmation and cancel button. |
| U32 | D5 | Work without dragging or precise clicks | Reorder a field, select nonadjacent items, change artwork and open a context action with keyboard, touch and voice input where supported. Look for an equivalent to drag, hover, right-click and double-click. Check accidental activation and recovery. |
| U33 | D7 | Resume a task after losing my place | Pause midway through import or a long form. Return after a validation error or expired session. Identify the catalog, step, unsaved values, next action and cancellation effect. Verify error messages say what was saved. Check that sound has a visible equivalent. |
| U34 | A5 | Enter and find titles in several writing systems | Mix Arabic or Hebrew with digits, Japanese input composition, combining accents and emoji. Check text direction, caret, search, ordering, print and JSON reopen. A Windows-1252 export must explain incompatible values before replacing a file. |
| U35 | D1 | Start from an empty collection without instructions | Ask a first-time user to add a movie, correct a typo, close, reopen and find the file on disk. Try a filter hiding the only record. Check that an empty view is distinguishable from a missing catalog and help gives a way back. |
| U36 | C4 | Catalog series, box sets and unusual records | Represent episodes, shorts, concert discs, a compilation and a title without a known year using existing fields, copies and Extras. Preserve disc order, shared artwork, leading zeros and unknown values. Document what needs a custom field or separate record. |
| U37 | A2 | Keep separate copies and remakes distinct | Import the same title twice with different cuts, languages or formats. Dismiss a false duplicate, merge a genuine pair and renumber. Check history, loans, personal fields and cover ownership. Repeating the review must leave the dismissed pair intact. |
| U38 | C7 | Run a lending collection | Try two borrowers with the same display name, a partial group return, a missing disc and an overdue title across a date boundary. Verify that staff can identify each copy and explain corrections, unavailable actions and history retention. |
| U39 | C6 | Exchange data with a spreadsheet safely | Round-trip identifiers with leading zeros, quotes, delimiters, newlines and decimal commas. Include harmless formula-like text. Inspect raw CSV and a spreadsheet import as text. Document interpretation risks and lossless options. |
| U40 | A3 | Use an older machine with limited resources | Record RAM, free disk and display size. On a constrained supported machine try cold start, a large poster grid and a bulk preview. Observe responsiveness, cancellation and memory recovery. Distinguish machine limits from regressions against the same baseline. |
| U41 | C3 | Recover when a removable drive disappears | Disconnect a disposable external volume during backup, then reconnect at a different path. Check for a clear failure, no false success, preservation of the last verified copy and safe retry. Restore into an empty folder. |
| U42 | C7 | Move between different filesystems | Move a library with long paths, case-only filename differences, normalized accents, spaces and a read-only share. Verify collisions are reported before copying, each link resolves to the intended file and a missing drive never triggers silent cleanup. |
| U43 | B3 | Maintain a catalog with no internet | Start offline, edit, search, lend, back up and print. Attempt a provider lookup, cancel and continue manually. Verify the local changes survive reconnection. Explain the separate connection requirement for the browser. |
| U44 | D6 | Share just the intended information | Seed unique dummy values in borrower details, purchase price, reviews, local paths and hidden fields. Inspect guest and reader views, direct downloads, exports and print output. Describe exactly what each recipient sees and provide a safe alternative if redaction is unavailable. |
| U45 | D6 | Hand over a shared computer | Sign out, use Back, open a second tab and revisit direct image and export URLs. Test revocation from another device. Identify local downloads, clipboard contents and recent paths that remain outside session controls. |
| U46 | C2 | Remove personal information responsibly | Correct or remove a borrower and a personal review. Inspect current records, history, duplicate archives, exports, snapshots and backups separately. Explain retained copies, deletion limits and how to produce a checked shareable copy. |
| U47 | D6 | Keep a scheduled CLI workflow running | Replay a 0.8.1 job with spaces and non-ASCII paths, redirected JSON and no terminal. Check exit codes, stderr, output keys, failed writes and reruns. Confirm an unreadable input cannot silently produce a replacement empty collection. |
| U48 | D6 | Upgrade an API or MCP integration | Use an existing client for paging, large exports, a rejected edit and a retry. Check API response shapes, MCP resource chunks and documented tool boundaries separately. Ensure retrying an uncertain write cannot silently duplicate a loan or movie. |
| U49 | E2 | Maintain a self-hosted library | Recreate the container from a backup with a read-only mount and non-root process. Check linked art, health, proxy access, restart and downgrade. Test a missing mount and stale configuration. Distinguish the wrong data directory from an empty collection. |
| U50 | B5 | Maintain scripts I wrote myself | Change a local script and shared unit, move profiles and restore a previous revision. Reproduce a line-specific error and preview offline. Confirm upgrade preserves local work and keeps credentials out of support material. |
| U51 | A6 | Reuse a custom template and print on paper | Load an older template with external assets and custom tags. Try long titles, missing pictures, grayscale, page breaks and non-default paper. Compare preview, PDF and a physical print where available. Explain unsupported FreeReport files before conversion. |
| U52 | D1 | Choose a movie away from my desk | Build a watchlist from a filtered collection, exclude loaned copies, pick a random available title and log it once. Return to the same shelf or group. Verify physical copies, watched state and filtered counts after restart. |
| U53 | E2 | Install with a standard account | Follow the download instructions with a clean profile, restricted write access and no development tools. Try a blocked download, an offline installation and a failed update. Identify the verified fallback and any administrator requirement without weakening system protections. |
| U54 | E2 | Leave or reinstall the application | Save a complete working copy and an independent readable export. Remove the app in a disposable profile, inventory remaining personal files, reinstall and reopen. Check that uninstall cannot remove user-owned media or the only catalog. |
| U55 | E3 | Pass the library to a new custodian | Give another person only the documented archive, external files and recovery guide. Have them locate the catalog, reconnect artwork, identify missing dependencies, reset access and open a readable export without the previous account. |
| U56 | E4 | Get help and verify a fix | Submit a simulated report using a synthetic catalog, build number, locale and steps. Check that diagnostics omit private data. Reproduce on the baseline, verify the fix on the affected platform and retest the adjacent workflow before closing. |

### Original interface crosswalk

Use the form to start the review and the action to narrow it. Names omit
`.dfm` and the main window's `Action` prefix. These are review assignments.
Each menu, toolbar, shortcut and other handler still needs its own outcome
in the inventory. Reconcile this index when regenerating the inventory.

| Checks | Forms | Main actions |
| --- | --- | --- |
| U01 U02 U04 | splash main properties | FileNew FileOpen FileOpenNoRecent FileProperties FileSave FileSaveAs Exit MenuFile Options |
| U05 U08 | framemovie number renumber options_defaultvalues | MovieAdd MovieNumber MovieRenumber |
| U06 U07 | — | MovieCheck MovieUncheck MovieSelCheck MovieSelUncheck MovieSelGroup MovieCopy MoviePaste MovieDelete MovieUndo MenuMovie |
| U09 | filter filterfiename filterfilename filtername stringfilter | FindDisplay FindFindnext FindReverse FindWholefield MovieFind MovieSearch |
| U10 U28 | options sort framesortby | DisplayExtrasToolbar DisplayHTML DisplayMainToolbar DisplayPictureToolbar DisplayStatusBar DisplayThumbnails GroupNone GroupsFormatExecute GroupsFormatNone MenuDisplay MenuGridFields MenuGroup MenuGroupsFormat MenuSort MovieNext MoviePrevious MovieRandom Refresh SelectHTML SortAdvanced SortAscend SortDescend StretchList ToolsGrid |
| U11 | customfieldsmanager framemoviecustom framefields | ManageFields |
| U12 | framemovieextras extrasedit extrasrenumber frameextra options_extradefaultvalues framesortbyextras | MovieExtrasShow |
| U13 | loan | Loan |
| U14 | stats | MovieStats |
| U15 | import2_frameDir | MovieFilePath MovieImportCD MovieImportFiles MovieUrl URLBrowse URLCopy URLExplore URLOpen |
| U16 | FramePictureOperation FramePictureOperationExport FramePictureSelectionOptions PictureDragDrop pictureform picturesmanager | ManagePictures MenuPicture MoviePictureShow PicCopy PicDelete PicPaste PicSaveAs PicSelect PicUndock |
| U17 U03 | import2 import2_frame import2_frameCsv import2_frameQuery importmethod | FileImport |
| U18 U19 | getscript getscript_extrasresults getscript_picklist getscript_picktree getscript_properties getscript_results | MenuGet MovieImportScript ToolsScripting |
| U20 U21 | FrameHtmlTemplateEdit HTMLEditor export framefilenaming frameincludemov frameincludepic printform | FileExport FilePrint HTMLEditor |
| U25 U28 | progress | — |
| U27 | languageselect | Language |
| U29 | about | HelpAbout HelpIndex HelpVersion MenuHelp MenuTools |
