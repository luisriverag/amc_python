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

## Reproduce

From the checkout with development dependencies installed, run

```sh
python -m pytest -q tests/integration/test_collection_roundtrip.py tests/gui/test_sync_review.py
```

These synthetic checks cover a local filesystem and Python readers.
They leave physical cross-machine restoration, original AMC re-save,
other code pages, embedded images, repeated custom tags, unknown sections
and raw date conversion for further testing. Keep A1 and A2 open.
