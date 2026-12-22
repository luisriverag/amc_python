"""Measure JSON catalog operations on synthetic, poster-free collections."""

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
        metrics: tuple[str, ...] = ("open_s", "search_s", "save_s", "populate_s", "scroll_s")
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
    parser.add_argument("size", type=int)
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()
    if args.size < 1 or args.runs < 1:
        parser.error("size and runs must be positive")
    print(
        json.dumps(
            {
                "python": platform.python_version(),
                "platform": platform.platform(),
                **measure(args.size, args.runs),
            }
        )
    )
