#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (c) 2026 bloodsheds contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Benchmark bloodsheds CLI/WASM against the pinned pysheds + Numba oracle.

Usage:
  python3 tools/bench/bench.py --cli /tmp/opencode/bs-cli \
      --pysheds /tmp/opencode/pysheds \
      --python /tmp/opencode/pysheds-venv/bin/python \
      --out tools/bench/results.json

The synthetic 1024x1024 DEM is generated deterministically in a temp directory.
Timings are medians of 3 runs; pysheds timings exclude one-time Numba JIT warmup.
"""
import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time


def timed(fn, repeat=3):
    ts = []
    for _ in range(repeat):
        t0 = time.perf_counter()
        fn()
        ts.append(time.perf_counter() - t0)
    return round(statistics.median(ts), 4)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cli", default="/tmp/opencode/bs-cli")
    ap.add_argument("--pysheds", default="/tmp/opencode/pysheds")
    ap.add_argument("--python", default="/tmp/opencode/pysheds-venv/bin/python")
    ap.add_argument("--wasm", default=None)
    ap.add_argument("--out", default="tools/bench/results.json")
    args = ap.parse_args()

    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    fixture = os.path.join(root, "fixtures", "upstream", "dem.tif")
    dir_asc = os.path.join(root, "fixtures", "upstream", "dir.asc")
    work = tempfile.mkdtemp(prefix="bloodsheds-bench-")

    # Deterministic synthetic 1024x1024 DEM (float32, tiled GeoTIFF).
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin
    rng = np.random.default_rng(42)
    n = 1024
    y, x = np.mgrid[0:n, 0:n]
    dem = (1000 - 0.3 * x - 0.2 * y + 80 * np.sin(x / 60.0) * np.cos(y / 70.0)
           + rng.normal(0, 2, (n, n))).astype(np.float32)
    dem[300:340, 300:340] -= 25
    synth = os.path.join(work, "synth1024.tif")
    with rasterio.open(synth, "w", driver="GTiff", height=n, width=n, count=1, dtype="float32",
                       crs="EPSG:32614", transform=from_origin(500000, 4000000, 10, 10),
                       nodata=-9999.0, tiled=True, blockxsize=256, blockysize=256) as ds:
        ds.write(dem, 1)

    # Blood CLI benchmark: process end-to-end (includes file decode/encode).
    cli_cases = []
    for label, dem_path in [("fixture_dem", fixture), ("synth1024", synth)]:
        fdir = os.path.join(work, f"{label}_fd8.tif")
        res = os.path.join(work, f"{label}_res.tif")
        cli_cases.append((label, "resolve_flats", ["resolve-flats", dem_path, res]))
        cli_cases.append((label, "flowdir_d8", ["flowdir", dem_path, fdir, "--routing", "d8"]))
        cli_cases.append((label, "flowdir_dinf", ["flowdir", dem_path, os.path.join(work, "o.tif"), "--routing", "dinf"]))
        cli_cases.append((label, "flowdir_mfd", ["flowdir", dem_path, os.path.join(work, "o.tif"), "--routing", "mfd"]))
        cli_cases.append((label, "fill_depressions", ["fill-depressions", dem_path, os.path.join(work, "o.tif")]))
    for label, dem_path in [("fixture_dem", fixture), ("synth1024", synth)]:
        fdir = os.path.join(work, f"{label}_fd8.tif")
        cli_cases.append((label, "accumulation_d8", ["accumulation", fdir, os.path.join(work, "o.tif"), "--routing", "d8"]))

    cli_results = {}
    for label, op, argv in cli_cases:
        cli_results.setdefault(label, {})[op] = timed(
            lambda argv=argv: subprocess.run([args.cli] + argv, stdout=subprocess.DEVNULL,
                                             stderr=subprocess.DEVNULL, check=True))

    # pysheds oracle benchmark in a child process so Numba state stays isolated.
    oracle_script = r'''
import json, sys, time, statistics
import numpy as np
sys.path.insert(0, sys.argv[1])
from pysheds.grid import Grid
from pysheds.view import Raster, ViewFinder
dirmap = (64, 128, 1, 2, 4, 8, 16, 32)
out = {}
for label, path in [("fixture_dem", sys.argv[2]), ("synth1024", sys.argv[3])]:
    g = Grid.from_raster(path)
    dem = g.read_raster(path)
    small = np.asarray(dem[0:8, 0:8]).copy()
    svf = ViewFinder(affine=dem.affine, shape=small.shape, nodata=dem.nodata)
    sr = Raster(small, svf)
    sg = Grid(svf)
    s_inf = sg.resolve_flats(sr)
    s_fd = sg.flowdir(s_inf, dirmap=dirmap, routing="d8")
    _ = sg.flowdir(s_inf, dirmap=dirmap, routing="dinf")
    _ = sg.flowdir(s_inf, dirmap=dirmap, routing="mfd")
    _ = sg.accumulation(s_fd, dirmap=dirmap, routing="d8")
    try:
        _ = sg.fill_depressions(sr)
    except Exception:
        pass
    def timed(fn):
        ts = []
        for _ in range(3):
            t0 = time.perf_counter()
            try:
                fn()
                ts.append(time.perf_counter() - t0)
            except Exception as e:
                return {"error": f"{type(e).__name__}: {e}"}
        return round(statistics.median(ts), 4)
    inflated = g.resolve_flats(dem)
    fd8 = g.flowdir(inflated, dirmap=dirmap, routing="d8")
    out[label] = {
        "resolve_flats": timed(lambda: g.resolve_flats(dem)),
        "flowdir_d8": timed(lambda: g.flowdir(inflated, dirmap=dirmap, routing="d8")),
        "flowdir_dinf": timed(lambda: g.flowdir(inflated, dirmap=dirmap, routing="dinf")),
        "flowdir_mfd": timed(lambda: g.flowdir(inflated, dirmap=dirmap, routing="mfd")),
        "fill_depressions": timed(lambda: g.fill_depressions(dem)),
        "accumulation_d8": timed(lambda: g.accumulation(fd8, dirmap=dirmap, routing="d8")),
    }
print(json.dumps(out))
'''
    proc = subprocess.run([args.python, "-c", oracle_script, args.pysheds, fixture, synth],
                          capture_output=True, text=True)
    oracle_results = json.loads(proc.stdout.strip().splitlines()[-1]) if proc.returncode == 0 else {
        "error": proc.stderr[-2000:]}

    report = {
        "blood_version": "0.0.19",
        "bloodsheds_version": "0.1.0",
        "upstream_commit": "06544cd0570226a2ecfc5942818bf52665d892d8",
        "timing": "median of 3 runs, seconds, wall clock",
        "cli_includes_io": True,
        "cli": cli_results,
        "pysheds_numba": oracle_results,
        "notes": [
            "Blood CLI timings include TIFF decode and encode; pysheds timings are in-memory kernel calls after JIT warmup.",
            "WASM timings are in-memory calls excluding fetch/instantiation; see docs/BENCHMARKS.md.",
            "pysheds fill_depressions on the float32 synthetic DEM raises a Numba typing error in the pinned oracle; recorded as an error, not a timing.",
        ],
    }
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(report, f, indent=2)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
