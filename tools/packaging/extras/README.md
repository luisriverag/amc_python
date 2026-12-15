# AMC Python Extras

This archive contains two scripts that run in AMC Python and a separate set of
legacy website scripts and shared units.

Preview a field swap using the original Ant Movie Catalog maintenance script:

```console
amc -c movies.json run-script Scripts/SwapFields.ifs 1 --field director --field producer
```

Preview a supplementary actor record:

```console
amc -c movies.json run-script "Scripts/Add Actor Extra.ifs" 1 --parameter "Actor=Example Name" --parameter "Role=Lead"
```

Add `--apply` to save a reviewed preview. AMC Python can inspect metadata for
the bundled website scripts. To run those importers, use original Ant Movie
Catalog with their required units. The AMC Python CLI guide documents how to
exchange a working catalog and merge the results.

The original swap script and the fourteen retained legacy source files are
unmodified. See `SwapFields-provenance.md`, `PROVENANCE.md`, the source headers,
and the `licenses` directory for authorship and license terms. The two MIT
scripts carry their notices in their source. The actor-record example is
GPL-2.0-or-later.
