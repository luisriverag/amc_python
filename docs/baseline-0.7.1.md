# AMC Python 0.7.1 verification baseline

## Catalog performance

The [benchmark run](https://github.com/luisriverag/amc_python/actions/runs/50002931266)
used one Ubuntu 24.04 runner with four virtual CPUs on an AMD EPYC 9V45,
Python 3.12.16 and Xvfb. Each size used a fresh process. Times are medians
of three runs in seconds. Peak resident memory is the process high-water mark.

| Movies | Open | Search | Save | Populate table | Scroll | Peak MiB |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10,000 | 0.2076 | 0.0039 | 0.2486 | 0.0353 | 0.0063 | 74.6 |
| 50,000 | 1.1079 | 0.0204 | 1.3227 | 0.1728 | 0.0085 | 210.4 |
| 100,000 | 2.3048 | 0.0404 | 2.6532 | 0.3511 | 0.0244 | 376.3 |

Run the Catalog benchmark workflow or repeat the following command for
each size from a development installation with Tk and Xvfb.

```console
xvfb-run -a python tools/benchmark_catalog.py 100000
```

The fixture contains numbered movies with synthetic titles and years.
The benchmark reads and writes JSON, searches titles for the last movie,
fills a two-column Tk table and scrolls through five positions. The file
cache is warm. The results exclude posters, full desktop refresh, history
cloning, native encoding and backup rotation. Compare only similar runs.

## Original scripts

The archive matched the [published project inventory and SHA-256](ROADMAP.md#full-script-compatibility).
The sweep included 242 original scripts and 27 shared units. The parser
loaded 233 scripts. Offline preview reached a request for 191 scripts,
returned a preview for three and stopped for 48, including prompts
that needed input. These outcomes do not establish live provider success.
The installer bundles a subset of the original scripts.

[Per-script results](script-baseline-0.7.1.tsv) can be reproduced with
the extracted upstream Scripts directory and the original OMDb script.

```console
python tools/audit_scripts.py PATH_TO_SCRIPTS --parse-only --json
python tools/audit_scripts.py PATH_TO_SCRIPTS --json
```

## Safety and desktop checks

- Integration tests exercise simultaneous write attempts, stale editor
  rejection, interrupted replacement, edits during serialization and
  [snapshot recovery](cli.md#recovering-an-automatic-snapshot).
- [Opt-in IDs](compatibility.md#planned-data-and-native-catalogs) are
  exercised on JSON and native working copies through renumber, duplicate
  merge, Save As, backup, restore, Undo and Redo.
- Desktop tests cover copying links and paths, picture-file paste,
  cancellation and grouped loans. Package checks inspect shortcut bindings
  and exercise Tk scaling on Windows. Physical Windows display scaling,
  screen-reader announcements and shortcuts on Intel Monterey still need
  hands-on verification.
