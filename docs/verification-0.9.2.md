# Work toward AMC Python 0.9.2

**20 December 2026 · [Release candidate 1](rc-0.9.2.md) · Stable promotion on hold**

[0.8.2](../CHANGELOG.md#082) remains the public release. The intervening
milestones share a development branch. The goal is one 0.9.2 test release
with 0.9.3 through 0.9.6 available for fixes. No intermediate release is needed.

[CI for 122c18c](https://github.com/luisriverag/amc_python/actions/runs/50190042203)
passed all 13 jobs, including the container and four native builds. Ubuntu
Python 3.12 reported 1,002 passed, two skipped and 81% branch-inclusive
coverage. The repository floor is 80% and the planning target is 82%.
Builds from this run still identify as 0.8.2. Keep them separate from release
downloads. CI artifacts require a signed-in GitHub session.

### Additional checks on 9633d0f

[All 13 CI jobs](https://github.com/luisriverag/amc_python/actions/runs/50191009590),
[archive exchange](https://github.com/luisriverag/amc_python/actions/runs/50191098666)
and [matched benchmarks](https://github.com/luisriverag/amc_python/actions/runs/50191106921)
passed. At 100k rows this build opened in 2.63 s and saved in 2.55 s.
The following checks used actual CI downloads.

- All four Python bundles passed the source archive and wheel notice checks.
  The Windows executable, extracted DEB and Extras archive contained matching
  sets of 118 scripts and units with valid per-package hashes. Windows uses
  CRLF in the actor example and notices. Normalizing line endings yielded
  matching text. The Mac builders checked mounted and copied app signatures.
- The package files still use the 0.8.2 version. Do not mix their hashes
  with the published 0.8.2 checksums.

A local source-level upgrade test created JSON and native catalogs in both
0.8.1 and 0.8.2 with IDs, a loan and activity. Each previous version reopened
the updated copy with its ID, loan and edited director. Each restore reproduced
the starting bytes. Installed upgrades still require separate testing.

Chrome 158 at 390 and 1,280 CSS pixels displayed Table, Posters, Details,
HTML and two search edge cases without horizontal page overflow. The fixture
had three records, one long unbroken title and missing artwork. Each tested
page had labels for its 24 visible or expandable inputs and selects. The first
Tab reached Statistics. Real assistive technology and touch remain untested.

### Desktop image checks on 20 December 2026

With the PNG fallback applied to `7fa8793`, all 109 tests in
`tests/gui/test_gui_display.py` passed on Linux with Python 3.10.12,
Tk 8.6 and a 1280 × 900 Xvfb display. The fallback tests check RGB values
and transparent pixels after both import and type errors.

All 245 tests in `tests/gui` passed on Python 3.12.16 with Tk 9.0.5
and Pillow 13.0.0. In a separate run, five display tests also
passed with `PIL._imagingtk` disabled before test collection. They exercised
the linked poster, thumbnail view, crop apply and cancel, and picture viewer
with print preview.

The local Python 3.12.11 build aborted in XCB when creating a plain Tk entry
outside AMC. The [standalone Tk check](gui.md#tk-installation) worked with
the 3.12.16 build. These checks cover source installations on Linux only.

### Local recovery and suite checks on 20 December 2026

Two concurrent saves reproduced a missing temporary preferences file before
the fix. Each save now stages its own file. The last replacement wins.
For preferences, HTML templates and exported linked posters, injected file
sync and replacement failures preserved the previous bytes. After a directory
sync error the complete replacement was visible. These tests do not establish
durability after a power loss.

The [linked picture recovery tests](../tests/integration/test_linked_art_recovery.py)
exercise 30 combinations on JSON and native AMC catalogs. They inject a disk-full
error, Ctrl+C or a child process exit after each of two picture replacements,
before backup replacement, and before and after catalog replacement. On reopen,
both exported pictures must match the saved catalog. The tests also check the
prior backup, restore the pre-batch catalog when available and save another edit.

After an interruption, reload before editing. A process exit can leave unused
pictures or temporary files because cleanup cannot run. Keep the picture folder
alongside the catalog and verify the restored links before removing any files.
The pre-batch catalog backup stores links, not copies of linked image data.

An earlier Linux Python 3.12.16 coverage run measured 81%
with 1,016 passes, two Windows-only skips and three failures. The 1,000-movie
round trip took 45.6 seconds against a 30-second limit. The fixture verifier
and MCP subprocess tests failed with dependencies supplied via `PYTHONPATH`.
All three passed under coverage in a separate virtual environment with
dependencies installed directly. The round trip took 20.97 seconds there.

The subsequent full run on the working tree based on `7fa8793` passed in
one invocation under Xvfb with Python 3.12.16 and the development dependencies
installed in a clean virtual environment. Of 1,054 collected tests, **1,052
passed and two Windows-only replacement tests skipped** in 922.62 seconds.
Branch-inclusive coverage was **82.26%** with the existing configuration.
The in-memory SDK tests measured 87.25% coverage of `mcp_server.py` alongside
the separate stdio test. The native timing limit remained 30 seconds.

```console
python -m coverage run -m pytest -v --tb=short -rs
python -m coverage report --precision=2
```

The source archive and installed wheel checks passed, as did the license
inventory, seven fixture manifests and 13 native fixture expectations.

## How to test the changes

Work on a copy with a separate backup. Use [the expanded fixture](../tests/fixtures/amc-4.2.3-expanded)
for a catalog with accents, linked artwork and Extras.

1. Choose **Export → Preview Export** for a data format. Check counts for
   changed or missing fields, converted titles and metadata before exporting.
   The browser export form has **Preview data changes**. The CLI accepts
   `--preflight` on `export-amc`, `export-xml` and `export-csv`. These checks
   write to a temporary directory, reopen the result in Python and leave the
   destination alone. They cannot check other applications or linked files.
2. Under **Tools → Script Sources**, opt into persistent IDs before running
   a script. Check the last script filename, source digest, UTC time and
   subsequent edit marker for each changed movie field. The digest covers
   decoded source and hashes of the resolved Pascal units. Extras are tracked
   together. There is no reconstruction of earlier imports. Preview any
   publisher revision and compare its changes before choosing Install.
3. In the custom field definitions editor, save any label edits first.
   Choose **Structure…** to change tag, type or position, fill existing blanks
   once, choose a default for new movies, or delete a field. Defaults prefill
   the desktop and browser Add forms. Copies and imports retain their own values.
   Check populated counts and lost list choices.
   Cancel once, then apply on the copy, reopen and try Undo. Check saved
   filters and templates separately after a rename. With rotation off,
   the next bulk operation replaces the recovery copy under
   `.amc-backups/<catalog>/before-batch.<extension>`.
4. Enable IDs **before** making three copies. Keep one unchanged. Edit
   different fields in each working copy and one field in both. Open the
   first copy, choose **Tools → Three-Way Sync…**, then choose the other
   working copy and the unchanged base, in that order. Select the changes
   to propagate. Each conflict requires a choice. Verify both backup paths
   and reopen both files. Sync clears session Undo. Keep the two backups
   until both copies have been checked. After a power loss between the two file
   replacements, both files are complete. Compare again and repeat the sync.
   Delete one movie in the first copy and edit it in the second. Keep it once
   and delete it once. [Synchronize two copies](workflows.md#synchronize-two-copies)
   has every step of the newer windows.
   Unmatched, loaned, and changed records require manual review.
   If three known copies of a movie have different IDs, choose **Pair
   Movies**, enter the record number from the base, local, and incoming
   catalogs, and verify the titles and years in the confirmation. The
   association lasts for the current review. It changes no IDs and cannot
   override an existing ID match.
5. Copy one movie. Select one or more targets and use **Paste Selected
   Fields…**. Include a blank only to clear a target value. Check that loans,
   numbers, pictures, checked flags and Extras have stayed with each target.
   In Sort Movies choose a custom field by its label and tag. Numeric values
   sort by magnitude. Invalid and empty values come last in both directions.
   Using a custom column heading changes the view and leaves storage order intact.
6. In Advanced Search try `number("10,25") > 9.5`,
   `date([DateAdded]) >= date("2020-01-01")` and
   `if(length([Director]) > 0, concat([Title], [Director]), [Title]) <-- "Scott"`.
   Use ISO dates. Numeric casts allow a single decimal point or comma.
   Invalid casts are empty and fail ordered comparisons. Expressions are
   limited to 1,024 characters and 128 tokens. These are Python-supported
   expressions. Original AMC equivalence has yet to be verified.
7. In the desktop HTML editor check **Print entire catalog** for a page per
   movie when saving the printable preview. The live editor shows the selected
   sample. The web **Manage → Preview HTML template** form accepts one
   movie and simple balanced formatting without attributes. Test a title
   containing angle brackets. The text must appear literally.
8. In the browser, choose columns, enter an order such as `year,title` and
   widths such as `year:80,title:300`. Bookmark the resulting URL. Under
   Assign Pictures, use separate left, top, width and height in pixels per
   movie, even for one shared upload. Invalid coordinates stop the batch.
9. In the browser Script Manager, use **Check progress** to retrieve prompts
   and the final preview. Cancel before applying and try again. A session can
   have one background preview, with four in total and a ten-minute lifetime.
   Only numeric options can be remembered for that session. Sign-out clears
   its jobs, options and pending changes. Return to Script Manager in the same
   session to resume an unfinished preview. Browser provider previews use recordings.

## Printable catalog templates

Select **Print entire catalog** in the desktop template editor. A layout
without movie markers starts a fresh page for each movie. To render a compact
list, include one pair of movie markers. This example puts the heading
outside the loop and prints the first three checked Extras in the Bonus category.

```html
<h2>Collection ($$TOTALMOVIES)</h2>
$$ITEM_BEGIN
<h3>$$ITEM_RECNR. $$ITEM_FORMATTEDTITLE</h3>
<p>$$ITEM_APPR10</p>
$$ITEM_PICTURE
<ul>
$$ITEM_EXTRA_BEGIN(Bonus,true,1,3)
<li>$$ITEM_EXTRA_TITLE — $$ITEM_EXTRA_DESCRIPTION</li>
$$ITEM_EXTRA_END
</ul>
$$ITEM_END
```

Omit the parentheses for all Extras. Use one-based inclusive positions
after filtering. Check the preview for missing artwork. The print layout
renders rating stars and thumbnails from embedded poster bytes only.
It skips malformed images and images above its size limits. Keep a separate
copy of the template and save the rendered document under another name.

## Evidence by work item

The [work register](V1_PLAN.md#work-register) sets the full criteria.
A test in this table establishes only the behavior it exercises.

| Item | Evidence available | Still needed |
| --- | --- | --- |
| A1 | [40-field matrix](data-formats/field-matrix.tsv), [export tests](../tests/integration/test_format_matrix.py) and [earlier preservation checks](data-formats/round-trip-checks.md) | Repeated and unknown sections, raw dates and more code pages across genuine catalogs |
| A2 | [Identity, scope and stale writer](../tests/integration/test_collection_roundtrip.py), [concurrent preference saves and storage failures](../tests/integration/test_storage_failures.py), [linked picture recovery](../tests/integration/test_linked_art_recovery.py) | Physical power loss and filesystem-specific durability remain unverified |
| A3 | Two sets of three-run comparisons below | Real desktop refresh, history, thumbnails and backup rotation at scale |
| A4 | [Tk tests](../tests/gui/test_gui_display.py) include cancel, paste, Undo, filters and menus | Run the ten commands across every requested selection and view in both applications |
| A5 | [388 static desktop strings](desktop-strings.tsv) with Spanish and French lookup results | Dynamic prompts, errors, accessibility names and review by speakers. An unchanged spelling is marked review even when correct |
| A6 | [Layout checks](../tests/unit/test_html_template.py) cover custom fields, escaping and catalog page breaks. Desktop Details reports embed linked and Extra artwork and support named paper settings. | Physical print comparisons and broader template fixtures |
| A7 | [Third-party notices](../THIRD_PARTY_NOTICES.md), [package guide](packages.md) and per-file script inventory | Reconcile installed dependencies, build inputs, exclusions and license texts against final artifacts |
| B1 | [All 242 original entry points](script-results-0.9.2.tsv), 27 units, [reproduction](baseline-0.7.1.md#original-scripts). Repeated on 20 December with identical outcomes | Repeat if the release candidate changes script behavior |
| B2 | [Runtime checks](../tests/compatibility/test_script_runtime.py) include bounded regex iteration, imports and refusal of arbitrary patterns | Original matching examples, remaining parser and host gaps. Direct file operations remain restricted |
| B3 | Recorded OMDb search and direct ID, actor and field swap examples | Dated authorized live runs, failures, multiple results and a verified search importer |
| B4 | [Per-field history tests](../tests/integration/test_release_workflows.py) cover reopening, renumber, edits, duplicate merge and Undo | Separate provider identifiers, individual custom fields and original AMC rewrite behavior |
| B5 | Publisher comparison, dependency validation, revision checks, Cancel and retained user backup. Desktop companion downloads are scoped to a script revision, with interruption and rollback tests. | Browser companion updates, publisher revisions that need a newer installed unit and proxy tests |
| B6 | [Bundle inventory and checks](../tools/packaging/build_extras.py) and [desktop smoke tests](../tools/packaging/desktop.py) | Actual provider behavior and final package review |
| C1 | Genuine expanded AMC and XML files reopened in Python after field changes | Save the outputs in the original Windows application and reopen in Python |
| C2 | Keep a Python working copy. Interchange exports can lose IDs, locks and activity. Preflight the destination | Check original settings rewrites, aliases and extension data before relaxing this restriction |
| C3 | [All nine transfers](https://github.com/luisriverag/amc_python/actions/runs/50190048378) and [failure tests](../tests/integration/test_portable_recovery.py) | Test actual external drives, OS case collisions and installed recovery |
| C4 | [Schema tests](../tests/integration/test_release_workflows.py) cover invalid values, reorder, rename, delete, backup, restore via Undo and original lists | Saved-filter migration and broader imported schemas |
| C5 | ID-based and explicitly paired base comparison, both backups verified, staged writes, stale rejection and second-write recovery. Deletion conflicts, new movies, loans, pictures, Extras, custom fields and settings. Failures at every step and random edits | Browser sync. Movie numbers, table columns and replaced picture files are not compared |
| C6 | [Import scope](workflows.md#import-from-another-application) | Authorized Jellyfin server and authentic external catalog samples |
| C7 | [Media](../tests/unit/test_media.py) and [picture tests](../tests/integration/test_pictures.py) | Real player, codec, HDR, subtitle, moved-drive and clipboard combinations |
| D1 | [70 routes to 23 priority commands](upstream/interface-checklist.tsv) have a desktop and web disposition | Original side-by-side verification and remaining review rows. Individual routes still need manual tests |
| D2 | Multi-value grouping and field paste with [display tests](../tests/gui/test_gui_display.py) | Compare custom sorts, pane geometry and alternate layouts with original defaults |
| D3 | [Bounded expressions](../tests/unit/test_advanced_search.py), shared parser and desktop insertion controls | Locale, repeated navigation and unsupported expression comparisons with AMC |
| D4 | [Web tests](../tests/integration/test_web_editor.py) exercise two sessions, prompts, cancellation, logout, table layout, template restrictions and atomic crops | Mobile usability and extended concurrency testing |
| D5 | Tk under Xvfb and package smoke checks | Screen readers, Windows scaling, Intel Monterey, Apple Silicon Retina and mobile touch checks |
| D6 | HTTP, API, [MCP stdio](../tests/integration/test_mcp_server.py) and [in-memory MCP workflows](../tests/integration/test_mcp_workflows.py) covering read-only access, loans, selective previews and paged exports | Exhaustive permission and revocation matrix across transports |
| D7 | Desktop selection and cancellation checks and [previous UI observations](ui-ux-audit.md) | Keyboard-only workflow recordings and updated error-state screenshots |
| E1 | Package builds, inventory and container smoke tests | Final hashes, release-specific license reconciliation and sign-off |
| E2 | CI launch checks | Clean install, upgrade, real browser downloads, rollback and copied Mac app verification |
| E3 | [Compatibility](compatibility.md), [known open items](IMPLEMENTATION_PLAN.md) and the [development scope](V1_PLAN.md#release-decision) | Agree the final support matrix, security contact and deprecation commitments |
| E4 | CI, benchmark and transfer links above | Repeat the required checks for the exact release revision and resolve outstanding failures |

## Reading the results

The field matrix tests **one value at a time**. Each cell represents a Python
write and reopen. Typed means the chosen value compared equal, opaque means
the unknown key survived, converted means a different representation, omitted
means a lost value and rejected means the writer or reader refused the case.
The portable test also checks linked picture bytes. These small probes cannot
establish preservation of arbitrary combinations.

On 20 December 2026 the [archive digest](ROADMAP.md#full-script-compatibility)
and all 269 filenames matched the [inventory](upstream-script-inventory.md).
Both offline runs of `tools/audit_scripts.py` on Python 3.12.16 produced
byte-identical JSON for each mode, including the run after the picture cleanup
fix. Each script's parser status, offline outcome, change count and stopping
reason agreed with the 0.9.2 table after collapsing whitespace and treating
an em dash as an empty reason.

The installer sweep parsed 233 scripts. Of all 242, 194 reached an unrecorded
request, three returned no changes and 45 stopped earlier, including nine
parser failures. No live result or successful apply follows from that sweep.
The desktop package carries 112 original scripts, four shared units, a
revised OMDb script and an actor example. Its `Scripts/inventory.json` lists
the source, declared license, SHA-256 and smoke-test scope for each file.
The original OMDb entry in the sweep and the revised packaged one have
different outcomes. The macOS asset name is `Cinestore.ifs`.

## Temporary script revisions

Use the verified AMC 4.2.3.3 Scripts folder and the source checkout. The
default sweep still reads the untouched installer. The optional mode checks
the original SHA-256 of each affected script and uses a temporary directory.
It substitutes the OMDb replay fixture and applies eight sets of line edits
from [the audit recipe](../tools/script-revisions.json). No installer file
or bundled script is rewritten.

```console
python tools/audit_scripts.py PATH_TO_SCRIPTS --revisions --parse-only --json
python tools/audit_scripts.py PATH_TO_SCRIPTS --revisions --json
```

All 242 copies parsed. Of those, 200 reached a missing recording, 39 stopped
earlier and three returned no changes. The Cine5x and Cinefantastico edits
escape an apostrophe. Cinemapassion moves a block terminator out of the
repeat loop's closing sequence. HKcinemagic and IAFD correct parentheses,
Nautiljon supplies a missing then, Terra cine joins the program name and
Zinema removes a dangling character marker. These are proposed syntax
repairs only. No live provider or semantic equivalence follows from them.

## Matched benchmarks

[Run 50190042826](https://github.com/luisriverag/amc_python/actions/runs/50190042826)
used the same Python 3.12 Linux runner and harness for all three revisions.
Times are medians in seconds for three runs on synthetic JSON without art.
Peak resident memory is in MiB. Populate and scroll use a two-column Tk tree.

| Revision | Movies | Open | Search | Save | Populate | Scroll | Peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.7.1 | 10000 | 0.3097 | 0.0062 | 0.3738 | 0.0502 | 0.0087 | 73.9 |
| 0.7.1 | 50000 | 1.7085 | 0.0314 | 1.9741 | 0.2408 | 0.0116 | 207.4 |
| 0.7.1 | 100000 | 3.6038 | 0.0653 | 4.2152 | 0.4978 | 0.0269 | 376.3 |
| 0.8.1 | 10000 | 0.3096 | 0.0058 | 0.3664 | 0.0502 | 0.0076 | 73.5 |
| 0.8.1 | 50000 | 1.6633 | 0.0317 | 1.8865 | 0.2405 | 0.0116 | 208.8 |
| 0.8.1 | 100000 | 3.4468 | 0.0645 | 3.9107 | 0.5084 | 0.0363 | 376.2 |
| 122c18c | 10000 | 0.3187 | 0.0064 | 0.3749 | 0.0502 | 0.0079 | 76.5 |
| 122c18c | 50000 | 1.6716 | 0.0311 | 1.871 | 0.2403 | 0.0113 | 209.0 |
| 122c18c | 100000 | 3.348 | 0.0602 | 3.7653 | 0.4945 | 0.0233 | 376.9 |

The 10k search increased from 5.8 to 6.4 ms against 0.8.1, a 10.3% change.
The [earlier run](https://github.com/luisriverag/amc_python/actions/runs/50186220137)
measured 3.7 and 3.8 ms respectively on 0.8.1 and eae7419. The increase
did not repeat at larger sizes. Recheck on release hardware. At 100k,
122c18c opened and saved faster than both comparison builds on that runner.
Compare within a run because runner speed varies.

## Additional offline replays

On the 0.9.4 development branch, run the following against a local installer
Scripts directory. Keep the original sweep as a separate baseline.

```sh
python tools/audit_scripts.py /path/to/Scripts --revisions --pick-first --recordings tests/fixtures/script-replays --json
```

The optional directory contains synthetic CLI response recordings named
`SCRIPT.ifs.json`. The 35mm.it example supplies search, film and picture
responses. It proposed six changes including the year 2004 and country
Italia. No request goes to the provider. The optional first-choice mode
selects a list or tree result. Confirmations and licenses still require
a decision. Review output locally before sharing it.

Of 242 temporarily revised scripts, six previews returned, 205 needed an
unrecorded request and 31 were blocked. These results use different inputs
from the baseline and do not establish live provider compatibility.

An unattended Windows rerun on December 22 reproduced all three counts
with the same single response recording. The native fixture verifier
also passed all 13 recorded expectations.

The development branch also records a two-result AnimeNfo search against
the installer script. The integration test chooses the second result,
embeds its picture, preserves a locked year, saves and reopens both JSON
and AMC working copies, then undoes the import. With both synthetic
recordings, the Windows sweep returned seven previews, reached an
unrecorded request for 204 scripts and blocked 31.

Adding the BDFCI XML search and details recording raised the same offline
sweep to eight previews, 203 unrecorded requests and 31 blockers. The BDFCI
integration test also cancels the choice, then separately selects the second
result, applies it, reopens the AMC file and undoes the import.

The 365dni.cz HTML recording covers the direct-details branch, artwork,
and AMC apply and reopen. The four-recording run returned nine previews,
reached 202 unrecorded requests and recorded 31 blockers.
`ExportPictures.ifs` and `ExportToTxt.ifs` now stage the expected picture
and text with explicitly approved output names. The original
`XMLImport.ifs` also reads an explicitly selected catalog and previews a
chosen result. The ordinary sweep supplies no local file allowances.
With the file host APIs present, the same four-recording run returned
11 previews, reached 202 unrecorded requests and recorded 29 blockers.
The `ExportPictures.ifs` sweep preview had no picture and produced no file.
Use the [CLI file workflow](cli.md#script-file-inputs-and-exports) to
exercise actual reads and exports.

A matched Windows run compared 0.8.1 (`70f67e3`) with the development
working tree on Python 3.12.14. Each cell below shows the median of three
poster-free runs in seconds.

| Movies | Open 0.8.1 → development | Save 0.8.1 → development |
| ---: | ---: | ---: |
| 10,000 | 1.098 → 1.010 | 1.500 → 1.402 |
| 50,000 | 5.368 → 5.297 | 7.226 → 7.026 |
| 100,000 | 10.880 → 10.750 | 14.671 → 14.312 |

No measured operation crossed the 10% regression threshold. This tool
records peak memory on Linux. Thumbnails and backup rotation remain
outside this benchmark.

The desktop print preview now saves named paper, orientation and margin
presets. The display test reloads the preferences, applies the preset, and
verifies that canceling a replacement or failing to write a removal leaves
the saved preset intact.
