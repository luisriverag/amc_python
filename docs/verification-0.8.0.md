# AMC Python 0.8.0 verification

## Script compatibility

The [results for all 242 entry points](script-results-0.8.0.tsv) use the
same original installer files and 27 shared units as the [0.7.1
baseline](baseline-0.7.1.md#original-scripts). Run the two audit commands
in that guide to reproduce the syntax and offline execution columns.

| Outcome | 0.7.1 | 0.8.0 |
| --- | ---: | ---: |
| Parsed with units | 233 | 233 |
| Reached an unrecorded request | 191 | 193 |
| Returned a preview | 3 | 3 |
| Stopped before a request or preview | 48 | 46 |

The parser check is separate from execution. No live servers were contacted.
No original script returned changes to apply on the synthetic movie. Missing
recordings leave provider availability unknown. Some scripts require human
choices or licenses. File access, syntax and execution limits also block
scripts. The revised OMDb fixture separately exercises recorded XML.
Tests exercise script field locks on native and JSON catalogs, including
a stale preview and an allowed edit. These tests use small local scripts.

## Performance

The [comparison run](https://github.com/luisriverag/amc_python/actions/runs/50014686066)
used the integrated desktop and catalog changes through commit 3bc4caf,
Python 3.12.16 and an AMD EPYC 7763. The [baseline](baseline-0.7.1.md)
used an EPYC 9V45. Values are median seconds over three runs with synthetic
JSON and a two-column Tk table. Peak memory is in MiB.

| Movies | Open | Search | Save | Populate | Scroll | Peak MiB |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10,000 | 0.3645 | 0.0076 | 0.3883 | 0.0572 | 0.0101 | 76.6 |
| 50,000 | 1.9081 | 0.0383 | 1.9395 | 0.2770 | 0.0128 | 209.0 |
| 100,000 | 3.9112 | 0.0755 | 3.9599 | 0.5530 | 0.0237 | 375.8 |

At 100,000 movies, open and save took 3.91 and 3.96 seconds, up from
2.30 and 2.65. Peak memory stayed within 1 MiB. Different runners prevent
attributing the timing change to software alone. Full desktop refresh,
artwork, backups and archive migration are outside this benchmark.

## Remaining work

Hardware screen reader checks, real cross-machine migrations, interrupted
upgrades and live provider verification remain open. Track provider
provenance and recorded responses in 0.8.x. Broader import connectors,
additional workspace controls, translations and collection reports move
to 0.9.x. macOS packages use ad hoc signatures without notarization.
Windows executables are unsigned.
