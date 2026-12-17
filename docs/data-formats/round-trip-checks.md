# Catalog preservation checks for 0.8.2 development

This is the first A1/A2 experiment for the [1.0 plan](../V1_PLAN.md#first-reproducible-experiment).
The changes below are unreleased. For published 0.8.1 behavior use the
[compatibility matrix](../compatibility.md).

## Exporting one of two movies

The [integration test](../../tests/integration/test_collection_roundtrip.py)
starts with a JSON catalog, exports one movie through CatalogService and
reopens each file in AMC Python. The input has a title of Café with both
original and translated titles blank, a year, checked flag, current
borrower, rating and personal rating. Both records have a viewing and shelf.

| Input or property | JSON subset | Native 4.2 export | XML | CSV |
| --- | --- | --- | --- | --- |
| Display title | Preserved | Converted to original title | Preserved | Preserved |
| Year, checked, current borrower | Preserved | Preserved | Preserved | Preserved |
| Rating and personal rating | Preserved | Preserved | Preserved | Preserved |
| Selected persistent ID and shelf | Preserved | No guarantee | No guarantee | No guarantee |
| Excluded borrower's name and shelf in reopened metadata | Absent | Absent | Absent | Absent |

**Sharing caution.** A partial JSON export excludes catalog-wide loan
history, the managed borrower list, archived duplicates and imported
metadata namespaces. Old loan numbers can refer to a different copy today.
The selected movie still includes its borrower and personal fields.
Other metadata, including arbitrary custom data, can also contain private
information. Inspect the result before sharing. A selection containing
every record keeps the full metadata, even if sorted or filtered.
Use a full backup for recovery.

In 0.8.1, partial JSON exports can include other borrowers and archived
records. A native interchange export can reopen without a title if only
the generic title was populated. Keep the original working catalog.

## Working copies and portable restore

The same test module exercises both JSON and native working catalogs.
Two copies of Café have distinct IDs, loans and linked picture bytes.
Renumbering makes a previously used number refer to a different copy.
A stale edit must fail without changing the saved bytes. Packing must also
leave those bytes unchanged. The test renames the source directory before
restoring the ZIP, then compares the IDs, titles, borrowers and picture
hashes. A truncated ZIP must leave the previous restore intact and no
partial destination behind.

The [desktop sync tests](../../tests/gui/test_sync_review.py) use simulated
dialog responses. When either catalog lacks IDs, the application asks for
confirmation of selected uncertain matches, including repeated titles and
different titles or years. Cancel stops the batch. If the source file changes
during review, compare again. Matching numbers, names and years alone
cannot establish that two records refer to the same physical copy.

## Extra artwork and backup failures

The [portable recovery tests](../../tests/integration/test_portable_recovery.py)
exercise the [original AMC fixture sets](../../tests/fixtures/README.md)
and synthetic failure cases. All restores use a fresh destination.

| Source | What must survive in the restored JSON |
| --- | --- |
| Expanded AMC and XML | Catalog metadata, ordered List values, Extra title and description, poster and Extra image bytes after the source directory is moved |
| Custom values AMC and XML | All loaded movie fields and metadata, including Boolean, date, multiline text, blank values and borrower |
| Remaining types AMC and XML | All loaded movie fields and metadata, including integer, real, accented string and URL |
| Mixed JSON pictures | Embedded bytes, distinct images with identical filenames and repeated links to the same Extra picture |

Packing rewrites the archive copy only. Linked Extra images receive numeric
filenames above the highest movie number. Embedded Extra data takes precedence
over a stale link. Original paths and XML formatting may change. The ZIP
continues to use the existing picture naming and checksum scheme.

| Injected failure | Expected result |
| --- | --- |
| Missing Extra picture | Report the affected movie and keep the last scheduled backup |
| Disk error at ZIP replacement | Remove the temporary output and leave the previous ZIP byte-for-byte intact |
| Catalog edited during archive verification | Reject the stale backup, retain the previous ZIP and preserve the new edit |
| Drive unavailable at final restore rename | Remove the staging folder, preserve the archive and allow a fresh retry |

## Reproduce

From the checkout with development dependencies installed, run

```sh
python -m pytest -q tests/integration/test_collection_roundtrip.py tests/integration/test_portable_recovery.py tests/gui/test_sync_review.py
```

These checks compare data as loaded by AMC Python on a local filesystem.
They leave physical cross-machine restoration, original AMC re-save,
other code pages, rendering of embedded images, repeated custom tags, unknown sections
and raw date conversion for further testing. Keep A1 and A2 open.
