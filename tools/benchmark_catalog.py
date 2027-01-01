"""Measure synthetic desktop operations or web page rendering without a running server."""

import argparse
import gc
import json
import platform
import sys
import tempfile
from pathlib import Path
from statistics import median
from time import perf_counter

from amc.catalog import Catalog
from amc.model import Movie
from amc.storage import load, save


def measure(size: int, repeats: int) -> dict[str, object]:
    from tkinter import Tk, ttk

    root = Tk()
    tree = ttk.Treeview(root, columns=("title", "year"), show="headings", height=25)
    tree.pack()
    samples: list[dict[str, float]] = []
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "movies.json"
        catalog = Catalog(
            Movie(number=i, title=f"Movie {i}", year=2000) for i in range(1, size + 1)
        )
        save(catalog, path)
        del catalog
        for _ in range(repeats):
            gc.collect()
            start = perf_counter()
            catalog = load(path)
            opened = perf_counter()
            assert len(catalog.search(f"Movie {size}", field="title")) == 1
            searched = perf_counter()
            save(catalog, path)
            saved = perf_counter()
            for m in catalog:
                tree.insert("", "end", values=(m.title, m.year))
            root.update()
            rendered = perf_counter()
            for pos in (0.25, 0.5, 0.75, 1, 0):
                tree.yview_moveto(pos)
                root.update()
            scrolled = perf_counter()
            samples.append(
                dict(
                    open_s=opened - start,
                    search_s=searched - opened,
                    save_s=saved - searched,
                    populate_s=rendered - saved,
                    scroll_s=scrolled - rendered,
                )
            )
            tree.delete(*tree.get_children())
            del catalog
    root.destroy()
    result: dict[str, object] = {
        "movies": size,
        "runs": repeats,
        "medians": {k: round(median(r[k] for r in samples), 4) for k in samples[0]},
    }
    if sys.platform == "linux":
        import resource

        result["peak_mib"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    return result


def measure_workflows(size: int, repeats: int) -> dict[str, object]:
    """Exercise the actual desktop and writes on a disposable collection."""
    from tkinter import Tk

    from PIL import Image

    from amc.backups import automatic_copies, keep_snapshot
    from amc.gui import CatalogWindow

    samples: list[dict[str, float]] = []
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        path = folder / "movies.json"
        posters = min(12, size)
        for i in range(posters):
            Image.new("RGB", (640, 960), (i * 20, 40, 80)).save(folder / f"{i}.jpg")
        save(
            Catalog(
                Movie(
                    number=i + 1,
                    title=f"Movie {i + 1}",
                    year=2000 + i % 100,
                    picture=f"{i % posters}.jpg",
                )
                for i in range(size)
            ),
            path,
        )
        for _ in range(5):
            keep_snapshot(path, size, 5)
        root = Tk()
        try:
            window = CatalogWindow(root, path, preferences_path=folder / "prefs.json")
            root.update()
            service = window.service
            service.backup_limit = 0
            for run in range(repeats):
                gc.collect()
                start = perf_counter()
                window.refresh()
                root.update()
                refreshed = perf_counter()
                for number in range(1, posters + 1):
                    window._show_poster(service.catalog.get(number))
                    root.update()
                    assert window.poster_image is not None
                browsed = perf_counter()
                selected = [m.number for m in service.catalog if m.year == 2000]
                changed = service.set_checked_many(selected, run % 2 == 0)
                edited = perf_counter()
                keep_snapshot(path, size, 5)
                rotated = perf_counter()
                assert len(changed) == len(selected) == (size + 99) // 100
                assert len(automatic_copies(path)) == 5
                samples.append(
                    dict(
                        refresh_s=refreshed - start,
                        browse_s=browsed - refreshed,
                        filtered_edit_s=edited - browsed,
                        rotate_s=rotated - edited,
                    )
                )
        finally:
            root.destroy()
    return {
        "movies": size,
        "runs": repeats,
        "medians": {k: round(median(r[k] for r in samples), 4) for k in samples[0]},
    }


def measure_web(path: Path, repeats: int) -> dict[str, object]:
    """Time one load and repeated page renders. Never submit a form or write the catalog."""
    from amc.application import CatalogService
    from amc.reader_view import ReaderView
    from amc.web import render_catalog

    size = path.stat().st_size
    start = perf_counter()
    service = CatalogService(path)
    opened = perf_counter()
    reader = ReaderView(service)
    prepared = perf_counter()
    pages = {
        "reader_table_ms": lambda: render_catalog(reader),
        "editor_table_ms": lambda: render_catalog(service, csrf="benchmark"),
        "details_ms": lambda: render_catalog(
            service, csrf="benchmark", layout="Details", sort="title"
        ),
        "posters_ms": lambda: render_catalog(reader, layout="Posters"),
        "search_ms": lambda: render_catalog(reader, query="Episode 1"),
    }
    samples: dict[str, list[float]] = {name: [] for name in pages}
    for _ in range(repeats):
        for name, render in pages.items():
            start_render = perf_counter()
            render()
            samples[name].append((perf_counter() - start_render) * 1000)
    return {
        "movies": len(service.catalog),
        "mib": round(size / (1024 * 1024), 2),
        "runs": repeats,
        "open_s": round(opened - start, 3),
        "reader_setup_s": round(prepared - opened, 3),
        "medians": {name: round(median(values), 2) for name, values in samples.items()},
    }


def synthetic_web(size: int, repeats: int) -> dict[str, object]:
    """Use a native AMC file with original titles, text, mixed years and checked states."""
    from amc.storage import save_working_catalog

    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "movies.amc"
        catalog = Catalog(
            Movie(
                number=i,
                original_title=f"Episode {i}",
                year=1980 + i % 45,
                checked=i % 2 == 0,
                director=f"Director {i % 80}",
                category=f"Genre {i % 12}",
                description="A team of scientists investigates a mysterious signal in the Antarctic. "
                * 25,
            )
            for i in range(1, size + 1)
        )
        save_working_catalog(catalog, path)
        del catalog
        return measure_web(path, repeats)


def regressions(baseline: Path, candidate: Path) -> list[str]:
    """Compare corresponding runs on the same runner using the A3 review threshold."""

    def read(path: Path) -> dict[int, dict]:
        samples: dict[int, dict] = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            item = json.loads(line)
            if item["movies"] in samples:
                raise ValueError("Duplicate benchmark size")
            samples[item["movies"]] = item
        return samples

    old, new = read(baseline), read(candidate)
    if not old or old.keys() != new.keys():
        raise ValueError("Benchmark sizes differ or are missing")
    warnings = []
    for size, before in old.items():
        after = new[size]
        if any(before[k] != after[k] for k in ("runs", "python", "platform")):
            raise ValueError("Benchmark conditions differ")
        if ("peak_mib" in before) != ("peak_mib" in after):
            raise ValueError("Benchmark memory measurements differ")
        if not before["medians"] or before["medians"].keys() != after["medians"].keys():
            raise ValueError("Benchmark metrics differ or are missing")
        metrics = tuple(before["medians"])
        if "peak_mib" in before:
            metrics += ("peak_mib",)
        for key in metrics:
            a, b = (s[key] if key == "peak_mib" else s["medians"][key] for s in (before, after))
            if b > a * 1.10:
                warnings.append(
                    f"{size} movies, {key} increased from {a} to {b}. Repeat to confirm."
                )
    return warnings


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("size", type=int, nargs="?", help="number of synthetic movies")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--workflows",
        action="store_true",
        help="time desktop refresh, posters, filtered edits and backup rotation",
    )
    mode.add_argument("--web", action="store_true", help="time HTML generation without Tk")
    parser.add_argument("--catalog", type=Path, help="existing catalog for read-only --web runs")
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("runs must be positive")
    if args.catalog is not None:
        if not args.web or args.size is not None or not args.catalog.is_file():
            parser.error("--catalog requires --web, an existing file and no synthetic size")
        result = measure_web(args.catalog, args.runs)
    else:
        if args.size is None or args.size < 1:
            parser.error("size must be positive")
        measure_synthetic = (
            synthetic_web if args.web else measure_workflows if args.workflows else measure
        )
        result = measure_synthetic(args.size, args.runs)
    print(
        json.dumps(
            {
                "python": platform.python_version(),
                "platform": platform.platform(),
                **result,
            }
        )
    )
