# AMC Python 1.0 native and script evidence

## Native AMC and recovery

The source for this check was the genuine [expanded AMC fixture](../tests/fixtures/amc-4.2.3-expanded/manifest.json), produced by original AMC 4.2.3.2 beta on Windows-1252. On December 22, 2026, AMC Python copied the fixture and its linked images, enabled persistent IDs, changed a movie comment, and reopened the working AMC file.

- Portable recovery of that edited working copy retained both movie numbers and IDs, catalog metadata, comments, custom field data, and the linked poster and Extra image bytes.
- [Hosted transfer run 50190048378](https://github.com/luisriverag/amc_python/actions/runs/50190048378) previously passed all nine combinations of archive production and restoration on Windows, Ubuntu, and macOS. The current development code also downloaded the archives produced on its macOS and Ubuntu runners and restored both in fresh directories on Windows. The verifier checked the records, persistent IDs, embedded picture, linked poster and Extra bytes, and template.
- Interchange preflight reopened both movies in all three formats. AMC interchange reported omitted or changed persistent identity metadata. XML also reported changed or omitted native metadata and Extras. CSV also reported changes to Extras on both movies and omitted or changed native metadata. Use the AMC Python working copy or portable archive when retaining Python-specific metadata. Interchange preflight does not exercise another app.

The new original application save and comparison is **blocked**. The installed AMC 4.2.3.3 executable did not expose a controllable window after two launch attempts. The pre-save Python file is ready with its original sidecars. The older [original AMC save/reopen evidence](../tests/fixtures/README.md#amc-4232-fixture-capture-and-reopen-test) remains scoped to its files and producer. The new comparison still needs an observed save in original AMC followed by a check of records, IDs, settings, Extras, and artwork in Python.

## Verified v1 script set

The v1 support set covers three local workflows. These scripts require no live provider account.

| Script | Supported workflow |
| --- | --- |
| `SwapFields.ifs` | Select two supported text fields, review the swap, apply and reopen in AMC or JSON. |
| `XMLImport.ifs` | In the CLI, select an XML input, choose the matching movie and review the imported fields before applying. |
| `Add Actor Extra.ifs` | Use the bundled AMC Python maintenance script to add an actor credit and role to a movie’s Extras. This script is additional to the 242 upstream entries. |

The [integration tests](../tests/integration/test_release_workflows.py) cover preview without writes, injected save failure, retry, reopen and Undo for all three scripts in AMC and JSON. The text and actor maintenance scripts also have [native package smoke coverage](../tools/packaging/desktop.py). Repeat the package checks on the frozen release candidate.

## Installer script audit

The December 25, 2026 Linux sweep covered all 242 upstream entries. It returned
105 previews, reached 116 unrecorded requests, and stopped at 21 other blockers.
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
year, rating, runtime and poster through a page with no descriptions. The regex
operations its description formatter needs are now available, but no page with
descriptions has been tested.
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
archive. It passed 94 cases and skipped 80 that require files outside the
archive. The ledger lists the 112 original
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

On December 22, 2026, the original `Moviecovers (FR).ifs` retrieved metadata for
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
