# Measuring catalog page speed

The [catalog benchmark](../tools/benchmark_catalog.py) can render the same
pages as the [web catalog](web.md) without a browser or display server. Use
it to compare server changes or to check how much time a larger file adds.

## Measure your own catalog

From the repository root, run this against the running Compose service.

```sh
docker compose exec -T amc sh -c 'python - --web --catalog "$AMC_CATALOG" --runs 9' < tools/benchmark_catalog.py
```

This loads the configured startup catalog in a separate process. It leaves
the catalog unchanged and submits no editor actions. Run it when the server
has enough free memory for another copy of the collection. The JSON report
contains timings, movie count, file size and runtime information. It omits
movie details and filenames.

For a local Python installation, activate the project environment and give
the benchmark a file path directly.

```sh
python tools/benchmark_catalog.py --web --catalog /path/to/collection.amc --runs 9
```

`open_s` and `reader_setup_s` measure the initial load and preparation of
the reader's view once, in seconds. The medians measure repeated HTML
generation in milliseconds for the first page with up to 100 movies.
The editor tests use a placeholder form token. The search uses the fixed
query `Episode 1`, so the number of matches may vary between catalogs.

## Repeat the synthetic test

```sh
python tools/benchmark_catalog.py --web 10000 --runs 9
```

The test builds a temporary 18.95 MiB native AMC catalog with 10,000
numbered movies, original titles, text descriptions, 12 categories and
mixed checked states. There are no poster files. The following ranges
show two nine-run medians per version on the same Linux x86-64 cloud
computer with Python 3.12.14. Trials ran in baseline, updated, updated,
baseline order.

| Page | Baseline `0d940a1` (ms) | Updated (ms) |
| --- | ---: | ---: |
| Reader table | 23.2–27.0 | 5.7–5.9 |
| Editor table | 54.5–66.9 | 13.3–13.4 |
| Editor Details sorted by title | 58.5–70.9 | 20.4–20.6 |
| Reader Posters | 22.7–30.8 | 5.2–5.4 |
| Reader search | 80.1–84.9 | 56.6–57.1 |

The renderer reuses each movie's revision within one page, sorts numeric
IDs directly and removes translation markers using substring scans. Each
new request computes fresh revisions.

Results depend on the catalog contents and server load. The benchmark
checks poster availability but excludes image downloads and decoding,
HTTP handling, network latency and browser layout. Use the same input
file, machine and run count for comparisons.
