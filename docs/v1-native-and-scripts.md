# AMC Python 1.0 native and script evidence

## Native AMC and recovery

The source for this check was the genuine [expanded AMC fixture](../tests/fixtures/amc-4.2.3-expanded/manifest.json), produced by original AMC 4.2.3.2 beta on Windows-1252. On December 22, 2026, AMC Python copied the fixture and its linked images, enabled persistent IDs, changed a movie comment, and reopened the working AMC file.

- Portable recovery of that edited working copy retained both movie numbers and IDs, catalog metadata, comments, custom field data, and the linked poster and Extra image bytes.
- [Hosted transfer run 50190048378](https://github.com/luisriverag/amc_python/actions/runs/50190048378) previously passed all nine combinations of archive production and restoration on Windows, Ubuntu, and macOS. The current development code also downloaded the archives produced on its macOS and Ubuntu runners and restored both in fresh directories on Windows. The verifier checked the records, persistent IDs, embedded picture, linked poster and Extra bytes, and template.
- Interchange preflight reopened both movies in all three formats. AMC interchange reported omitted or changed persistent identity metadata. XML also reported changed or omitted native metadata and Extras. CSV also reported changes to Extras on both movies and omitted or changed native metadata. Use the AMC Python working copy or portable archive when retaining Python-specific metadata. Interchange preflight does not exercise another app.

On December 26 the current Windows development build repeated the edit and
interchange preflight. The reopened working copy kept the edited comment,
both persistent IDs and the ordered custom field definitions. The linked
image files kept their original hashes. The build also restored a newly
produced Windows transfer archive and the earlier hosted Ubuntu and macOS
archives in separate empty folders.

The new original application save and comparison is **blocked**. On December 26,
2026, passing a fresh scratch copy and its sidecars to installed AMC 4.2.3.3
at startup produced the window title `Roundtrip.amc - Ant Movie Catalog`.
The Windows control helper timed out on the first attempt. On a later retry
it listed windows but did not expose the original AMC window, and launching
AMC through the helper returned `accessibility window-opened handler did not
become ready`. Both scratch copies retained the SHA-256 of the pre-save copy.
The older [original AMC save/reopen evidence](../tests/fixtures/README.md#amc-4232-fixture-capture-and-reopen-test)
remains scoped to its files and producer. The new comparison still needs an
observed save in original AMC followed by a check of records, IDs, settings,
Extras, and artwork in Python.

## Verified v1 script set

The v1 support set covers three local workflows. These scripts require no live provider account.

| Script | Supported workflow |
| --- | --- |
| `SwapFields.ifs` | Select two supported text fields, review the swap, apply and reopen in AMC or JSON. |
| `XMLImport.ifs` | In the CLI, select an XML input, choose the matching movie and review the imported fields before applying. |
| `Add Actor Extra.ifs` | Use the bundled AMC Python maintenance script to add an actor credit and role to a movie’s Extras. This script is additional to the 242 upstream entries. |

The [integration tests](../tests/integration/test_release_workflows.py) cover
preview without writes, injected save failure, retry, reopen and Undo for all
three scripts in AMC and JSON. The [native package smoke test](../tools/packaging/desktop.py)
runs all three on a scratch AMC catalog and checks preview, apply, reopen and
Undo. The XML input is supplied through an approved virtual filename. Repeat
the package checks on the frozen release candidate.

## Package verification

On December 26, 2026, the [hosted CI run for `3290668`](https://github.com/luisriverag/amc_python/actions/runs/51834576912)
passed all 13 jobs, including Windows and Ubuntu tests on Python 3.10 through
3.13, the four native desktop package jobs, and the container job.

On Windows 10 22H2, the downloaded acceptance kit passed its SHA-256 manifest
and packaged smoke test. Its executable SHA-256 was
`7f95c288ba352ce47caa41e4f0d04cb3322322bfc6333dc22481da4780c2c5a2`.
A local 0.9.5rc3 development build with the expanded maintenance script checks
also passed the acceptance kit in an isolated profile. Its executable SHA-256
was `688050799af872bb0cf761e0f9fa058863ddca8ba8cffb469c4c68f49530ced9`.
The rebuild that includes the picture-link cache passed both the build-time
packaged smoke test and the extracted Windows acceptance kit. Its executable
SHA-256 was `601b9c874cc9c0be69ca1791aff1151e6cb900abd89d49e7e328834255510c04`.
The source archive, wheel build, isolated wheel install and installed entry
point checks passed on the same machine.

After the picture-link fix, the Windows repository check passed with 3,400
tests passed, 115 skipped, and 93% coverage. It also validated seven fixture
manifests, 13 native fixture expectations, and the retained license inventory.
A separate run against the installed AMC script directory passed all 222
installer workflow and recorded provider tests.

The hosted Linux and both macOS artifact archives matched the GitHub artifact
digests and contained the repository's license and third-party notices. The
Linux package declared Debian version `0.9.5~rc3` and architecture `amd64`.
Its payload contained 29 runtime license files and the bundled script
manifest. Screen-reader speech and physical macOS and Linux acceptance remain
open.

Windows upgrade and rollback were rehearsed in disposable profiles with the
0.8.1, 0.8.2, and 0.9.3 release executables, each checked against its GitHub
asset digest. Each release created a scratch catalog, the local 0.9.5rc3
executable reopened and extended it, and the same earlier release reopened
and extended it again. The rehearsal checked retention of preferences and
restored the original catalog byte for byte before reopening it on the earlier
release. All three paths passed again with the picture-link cache rebuild.
The Linux and macOS package upgrade workflow remains open for this candidate.

## Script fields, batches and selected files

The [script host comparisons](../tests/compatibility/test_script_original_behaviour.py)
check all 40 English movie captions and 10 Extra captions from AMC’s
`main.dfm`. Scripts get captions such as `Date Added` and `My Rating` from
`GetFieldName`, while `GetFieldTag` returns the stable `Date` and `UserRating`
from `fields.pas`. The two short constants `fPictureStatus` and `fNbExtras`
work alongside the long names. Ratings have one decimal place by default.

Iteration starts at zero as in `getscript.pas`. Each selected movie starts
with `IsSelected` true. During the batch, static keys ignore case and
assigning an empty value removes a key. Original AMC can save script values
in an INI file. Python keeps them within a run unless the caller explicitly
supplies them. Installed AMC, localized captions and persistent script
settings still need comparison.

`LoadMedia` uses only selected virtual inputs and staged outputs within
the existing file limits. `GetMediaInfo` and `GetMediaInfoLS` report the path,
file and folder names, lowercase extension, whole MiB and one disk as in
the file information portion of `getmedia.pas`. A missing input returns
false and clears the previous values. Filtered names use the unfiltered
name. Volume labels, stream metadata and artwork stay blank. No program
runs or opens a catalog path on the host.

## Installer script audit

The December 25, 2026 Linux sweep covered all 242 upstream entries. It returned
105 previews, reached 116 unrecorded requests, and stopped at 21 other blockers.
Windows reproduced those counts on December 26. All 242 installed script
hashes matched the ledger, and 174 focused installer workflow tests passed.
The remaining blockers are prompts and files that the unattended sweep does not
supply, placeholder answers a script rejects, and one invalid option default.
The December 22 Windows sweep, before these runtime additions, returned 82, 132 and 28.
The parser accepted 233 unmodified originals and all 242 entries after nine
[hash-bound temporary source corrections](../tools/script-revisions.json).
The sweep used those corrections, 115 synthetic response files and first-result
selection. Empty previews can represent valid no-ops. The sweep
supplies no local file allowances or script-specific option overrides. The
[per-script ledger](script-results-v1.tsv) records those focused cases separately.
Of the 116 unmatched requests, 97 used HTTP and 19 used HTTPS. The ledger
records the scheme, method, and response type. Live script requests require
HTTPS with an explicitly allowed host.

A [second set of tests](../tests/compatibility/test_script_synthetic_providers.py)
runs 24 original scripts from search to saved movie. Its pages are short and
invented. They fit the parsing of each script and are marked `"synthetic": true`.
They cover search lists, two-page searches, alphabet lists, posted forms, JSON
in a page, Windows-1250, 1251 and 1252 scripts, shared units and posters. Each run
checks the preview, a failed save, the save, reopen and Undo. These tests say
nothing about the live sites. Many of those sites have closed or changed.
Three scripts need a second choice, so the first-result sweep still
stops them at a request.

[Behaviour tests](../tests/compatibility/test_script_original_behaviour.py) compare
the script language and its functions with the source code of the original.
They also run hostile scripts: endless loops, huge text, deep recursion and
slow patterns. Each one stops with a readable error.

The [focused tests](../tests/compatibility/test_installer_script_workflows.py)
check the original installer source hash for each of 154 scripts across 172
cases. They cover 16 local workflows, 93 recorded lookups, ten declined
prompts and 53 synthetic no-match or retry cancellation cases. Four cases were
added on December 24 and have run on Linux only. This includes
109 originals that completed a local workflow or returned a useful recorded
lookup. With the second set, the numbers are 174 scripts and 130 originals. Two additional workflows passed with the hash-bound temporary
revisions of Cine5x and HKcinemagic.
Catalog edits go through preview, an injected write failure, retry, reopen and
Undo in a scratch AMC file. The Windows CLI also passed 16 recorded lookups,
two approved XML imports, and three approved ZIP exports with the expected
file contents. Tk passed preview, failed-save recovery, reopen and Undo for
ClearField, Cinéstore and the Swedish Discshop script. The browser editor
passed the same workflow for ClearField and IMDb Actor Images. Both interfaces
accepted a retry of the original preview after the injected save failure.

The MyAnimeList replay explicitly selects `Reviews=0` because the installer
source's value of 2 is absent from its own option list. The TMDb replay uses a
dummy token and synthetic credits and image responses. It verifies a main
poster and two artwork Extras. Filmweb's existing-URL replay verified title,
year, rating, runtime and poster through a page with no descriptions. A separate
simulated replay of temporary copies uses StringUtils1 and omits
ScorEpioNCommonScript. It verifies a description, cast and one gallery
picture through a failed write, retry, JSON reopen and Undo. Repeat with
the complete original shared units before claiming full support.
The Cineguide and DVD Empire replays require the original installer’s
`StringUtils1.pas`. Their version checks stop if the packaged archive is the
only source of units.

To repeat the full sweep and focused checks with an extracted installer:

```powershell
$env:AMC_INSTALLER_SCRIPTS_DIR = 'C:\path\to\Scripts'
python tools/audit_scripts.py $env:AMC_INSTALLER_SCRIPTS_DIR --revisions --pick-first --recordings tests/fixtures/script-replays --json
python -m pytest -q tests/compatibility/test_installer_script_workflows.py tests/compatibility/test_script_synthetic_providers.py
```

Without the installer directory, the focused suite uses the retained package
archive. The five retained license prompts also have simulated acceptance
checks that stop at the first request without contacting a server. Adult Video
Universe, Filmstarts.de, OFDb and UPDATE_SCRIPTS reach a GET request. OFDb -
IMDb reaches a POST request. Other cases still require files outside the archive. The ledger lists the 112 original
entries from the retained archive and the separately bundled OMDb revision.
The Windows x64 development executable also passed package smoke testing,
including the 114-script inventory and Script Manager discovery. Its smoke
workflows cover the bundled field swap, actor Extra and recorded OMDb lookup.

The original IMDb title, alternate GraphQL, legacy HTML and actor-image scripts
passed recorded workflows. The live IMDb title and alternate GraphQL lookups
returned HTTP 403. Filmweb’s live page exceeded the runtime’s response-size
limit, and DVD Empire’s preview omitted the title and year. The FilmAffinity
script stopped at a local operation before contacting the provider. It now
reaches its first request and has not been retried live.
These checks used *Casablanca*. [IMDb title page](https://www.imdb.com/title/tt0034583/) ·
[Filmweb title page](https://www.filmweb.pl/film/Casablanca-1942-905)

Script variables now carry across the movies in one run. The duplicate-report
script finds a repeated title across a batch, and Renumber numbers a batch from
one starting number. This lifetime was inferred from original scripts and
has not been compared with original AMC. In the DVD cover script for kfilmu.net, a
recorded details page produced an image address missing the first letter of
its URL scheme, so artwork import remains blocked. RenameFiles stops when it tries to move a media
file, because scripts cannot change original files.

FilmAffinity's companion unit launches `curl.exe` to download pages. The runtime
replaces that one unit with its own approved HTTPS request and launches nothing.

### Dated live checks

On December 22 and 26, 2026, the original `Moviecovers (FR).ifs` retrieved metadata for
*Casablanca* (1942) and *Metropolis* (1927). Both previews left the scratch AMC
file untouched. An injected write failure left the catalog unchanged, then
retry saved the result and Undo restored the original record after reopen.
Artwork was locked for the successful metadata checks. The large-image request
redirected and the small-image option returned HTTP 403. The recorded fixture
separately tests embedded artwork. Live metadata used the Windows-1252 fallback
for untagged legacy responses.

Thirty other installer scripts were tried in live mode. Those attempts
stopped at a provider response, an unsupported legacy destination, script
syntax or execution limits, or returned no usable fields. See the [dated
result per script](script-results-v1.tsv). No live provider workflow is in the
verified v1 support set. Expand that set after release package verification and
after confirming the exact scope of each provider's supported behavior.

## Interrupted script writes on a linked AMC catalog

The [native replacement regression](../tests/integration/test_release_workflows.py) runs six original installer scripts on disposable copies of the [expanded AMC fixture](../tests/fixtures/amc-4.2.3-expanded/manifest.json). The scripts are `365dni.cz.ifs`, `AnimeNfo.ifs`, `Animenewsnetwork.ifs`, `BDFCI (FR).ifs`, `Cinemagia.ro.ifs` and `Cinéstore.ifs`. Each uses recorded responses with the picture and year fields locked.

The test enables persistent IDs, previews a change, and injects a failure after writing the temporary native file but before replacing the catalog. It compares the original catalog bytes and current movie, then retries, reopens and checks the proposed title, locked fields, custom values and Extra. It compares the linked poster and Extra image bytes after the retry and after Undo, and compares the reopened movie to the original after Undo. This covers the Python native writer with offline replies. Live provider availability and reopening the result in original AMC remain separate checks.
