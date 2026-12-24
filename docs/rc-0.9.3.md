# AMC Python 0.9.3 RC 1

[0.9.3](https://github.com/luisriverag/amc_python/releases/tag/v0.9.3) replaced this candidate as the stable release. The candidate
was a test build for copies of collections.
Python and desktop builds report `0.9.3rc1`. The Debian version is
`0.9.3~rc1` so a later final 0.9.3 sorts higher. The updater continues to
offer stable releases only.

## Changes to try

- Open **Get started**, try the offline sample and find a familiar original
  command. Import a copy of an existing collection. Compare the migration
  report, movie IDs and linked pictures. Review imported scripts before use.
- Find a field in the editor, preview a batch change and return to the same
  movie after editing. Check keyboard navigation and filters.
- On a narrow browser screen, edit a movie and check the selection and scroll
  position when you return to the catalog.
- Restore a trusted 0.8.1 backup containing linked Extra artwork. That packer
  could omit the images. Cancel first and check that no folder was created.
  Retry and confirm recovery. Review the private `missing-extra-pictures.json`
  next to the restored catalog and relink from the originals. The ZIP stays
  untouched. Unmarked backups have no reliable version identifier.

## Upgrade and rollback

1. Close all writers. Keep your previous application, a byte copy of the
   catalog, its complete picture folders including hidden managed folders,
   preferences, templates and user scripts together in a separate backup.
   Check the backup opens and spot-check poster and Extra images.
2. Download the matching candidate, compare its SHA-256 with the release
   checksums and follow the [platform installation guide](packages.md).
   Windows builds are unsigned, Mac apps use ad hoc signatures without
   notarization, and the Ubuntu DEB has no publisher signature. Keep platform
   protections enabled. If launch is blocked, report the OS and exact warning.
3. Open a disposable copy. Use the [test scenarios](verification-0.9.2.md#how-to-test-the-changes).
   Try a loan, edit, export preview, portable restore into a new directory and
   reopen. Compare movie counts, IDs, custom fields and the actual image bytes.
4. To roll back, quit the candidate and keep its work separate. Reinstall
   the previous application and restore the original catalog, pictures, scripts
   and settings to their previous relative paths. Reopen and check the same
   records and loans. A catalog-only backup omits linked files.

## Compatibility and remaining roadmap work

| Area | Evidence and remaining work |
| --- | --- |
| A1–A2, C1–C5 | Native interchange targets AMC 4.2.3.2 beta on Windows-1252. Keep a JSON working copy for Python-specific data. Original AMC rewrites, legacy files, other code pages, external drives and power-loss recovery need separate verification. |
| A3–A6, D1–D5, D7 | Keyboard, layout and focus tests run under Xvfb. Earlier testing with Chrome 158 at 390 and 1280 CSS pixels passed private sign-in, reader restrictions, four catalog views, empty results, adding a movie and session revocation. The narrow session used touch emulation. Physical phones, screen readers, Windows scaling, Mac Retina, translation review and printed comparisons remain open. |
| A7, E1–E4 | Check the exact candidate hashes, package contents, installed upgrades and rollback. See release evidence for the tested targets. Clean browser downloads, OS prompts and a real collection rehearsal still need human review. |
| B1–B6 | Nine original scripts fail parsing. Temporary revisions parse all 242 entries. The offline sweep verifies no live service. Provider credentials, original behavior comparisons, companion updates and actor artwork remain open. |
| C6–C7 | Real server integrations, new importer samples and player and codec combinations need separate fixtures. |
| D6 | Reader, editor, revocation and MCP workflows have automated checks. Wider transport, permission and long-session testing remains open. |

See the [work register](V1_PLAN.md#work-register), [format limits](compatibility.md)
and [verification notes](verification-0.9.2.md). Use synthetic or redacted
examples in reports. Never attach credentials or a private collection.
