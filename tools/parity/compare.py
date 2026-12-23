#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (c) 2026 bloodsheds contributors
# SPDX-FileCopyrightText: Copyright (c) 2016 Matt Bartos and pysheds contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Differential parity harness: Blood CLI outputs vs pinned pysheds oracle arrays.

Usage (after building the CLI):
  /tmp/opencode/pysheds-venv/bin/python tools/parity/compare.py \
      --cli /tmp/opencode/bs-cli --pysheds /tmp/opencode/pysheds \
      --out tools/parity/report.json

Integer/bool outputs are compared exactly. Float64 outputs use nan-aware absolute/relative
tolerance 1e-9 (documented per-case); projection/to_crs cases use 1e-3 m for projected bbox.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

import numpy as np


def run_cli(cli, args):
    proc = subprocess.run([cli] + args, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"CLI failed ({proc.returncode}): {' '.join(args)}\n{proc.stderr}")
    return proc


def read_geotiff(path):
    import rasterio
    with rasterio.open(path) as ds:
        arr = ds.read()
        if ds.count == 1:
            arr = arr[0]
        return arr, ds.dtypes[0] if ds.count == 1 else ds.dtypes, ds.crs, ds.transform, ds.nodata


def write_geotiff(path, arr, transform, crs, nodata):
    import rasterio
    a = np.asarray(arr)
    if a.ndim == 2:
        count = 1
        dtype = a.dtype
        h, w = a.shape
    else:
        count, h, w = a.shape
        dtype = a.dtype
    profile = {
        "driver": "GTiff", "height": h, "width": w, "count": count,
        "dtype": np.dtype(dtype).name, "crs": crs, "transform": transform,
        "nodata": nodata, "tiled": True, "blockxsize": 16, "blockysize": 16,
    }
    with rasterio.open(path, "w", **profile) as ds:
        if count == 1:
            ds.write(a, 1)
        else:
            ds.write(a)


def compare_arrays(ref, got, tol=1e-9):
    ref = np.asarray(ref)
    got = np.asarray(got)
    out = {"shape_match": ref.shape == got.shape, "dtype_ref": str(ref.dtype), "dtype_got": str(got.dtype)}
    if ref.shape != got.shape:
        out.update({"pass": False, "max_abs": None, "max_rel": None, "ndiff": None})
        return out
    if ref.dtype == np.bool_ or np.issubdtype(ref.dtype, np.integer):
        rf = ref.astype(np.float64); gf = got.astype(np.float64)
        bad = rf != gf
        out.update({"pass": not bool(bad.any()), "max_abs": 0.0 if not bad.any() else float(np.max(np.abs(rf - gf))),
                    "max_rel": 0.0 if not bad.any() else 1.0, "ndiff": int(bad.sum()), "exact": True})
        return out
    rf = ref.astype(np.float64); gf = got.astype(np.float64)
    both_nan = np.isnan(rf) & np.isnan(gf)
    both_inf = np.isinf(rf) & np.isinf(gf) & (np.sign(rf) == np.sign(gf))
    mismatch = (np.isnan(rf) != np.isnan(gf)) | ((np.isinf(rf) | np.isinf(gf)) & ~both_inf)
    diff = np.abs(rf - gf)
    diff = np.where(both_nan | both_inf, 0.0, diff)
    diff = np.where(mismatch, np.inf, diff)
    bad = mismatch | (diff > tol)
    max_abs = float(np.nanmax(np.where(mismatch, np.inf, diff))) if diff.size else 0.0
    denom = np.maximum(1.0, np.abs(np.where(np.isfinite(rf), rf, 0.0)))
    max_rel = float(np.nanmax(np.where(mismatch, np.inf, diff / denom))) if diff.size else 0.0
    out.update({"pass": not bool(bad.any()), "max_abs": max_abs, "max_rel": max_rel,
                "ndiff": int(bad.sum()), "tolerance": tol, "exact": False})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cli", default="/tmp/opencode/bs-cli")
    ap.add_argument("--pysheds", default=os.environ.get("PYSHEDS_ORACLE", "/tmp/opencode/pysheds"))
    ap.add_argument("--data", default=None)
    ap.add_argument("--workdir", default=None)
    ap.add_argument("--out", default="tools/parity/report.json")
    args = ap.parse_args()

    sys.path.insert(0, args.pysheds)
    from pysheds.grid import Grid
    from pysheds.view import Raster, ViewFinder
    from affine import Affine
    import pyproj
    from pyproj import Transformer

    data_dir = args.data or os.path.join(args.pysheds, "data")
    dem_path = os.path.join(data_dir, "dem.tif")
    roi_path = os.path.join(data_dir, "roi.tif")
    dir_path = os.path.join(data_dir, "dir.asc")
    cog_path = os.path.join(data_dir, "cogeo.tiff")
    dirmap = (64, 128, 1, 2, 4, 8, 16, 32)
    x, y = -97.29416666666677, 32.73749999999989
    work = args.workdir or tempfile.mkdtemp(prefix="bloodsheds-parity-")
    os.makedirs(work, exist_ok=True)

    g = Grid.from_raster(dem_path)
    dem = g.read_raster(dem_path)
    fdir = g.read_ascii(dir_path, dtype=np.uint8, crs=g.crs)
    inflated = g.resolve_flats(dem)
    fdir_d8 = g.flowdir(inflated, dirmap=dirmap, routing="d8")
    fdir_dinf = g.flowdir(inflated, dirmap=dirmap, routing="dinf")
    fdir_mfd = g.flowdir(inflated, dirmap=dirmap, routing="mfd")
    catch = g.catchment(x, y, fdir, dirmap=dirmap, xytype="coordinate")
    acc = g.accumulation(fdir, dirmap=dirmap, routing="d8")
    acc_d8 = g.accumulation(fdir_d8, dirmap=dirmap, routing="d8")
    acc_dinf = g.accumulation(fdir_dinf, dirmap=dirmap, routing="dinf")
    acc_mfd = g.accumulation(fdir_mfd, dirmap=dirmap, routing="mfd")

    # Write oracle intermediate inputs for CLI
    write_geotiff(os.path.join(work, "fdir_d8.tif"), np.asarray(fdir_d8, dtype=np.int64), fdir_d8.affine, fdir_d8.crs, int(fdir_d8.nodata))
    write_geotiff(os.path.join(work, "fdir_dinf.tif"), np.asarray(fdir_dinf, dtype=np.float64), fdir_dinf.affine, fdir_dinf.crs, float("nan"))
    write_geotiff(os.path.join(work, "fdir_mfd.tif"), np.asarray(fdir_mfd, dtype=np.float64), fdir_mfd.affine, fdir_mfd.crs, float("nan"))
    mask100 = (acc > 100).astype(np.uint8)
    mask20 = (acc > 20).astype(np.uint8)
    mask1000 = (acc > 1000).astype(np.uint8)
    write_geotiff(os.path.join(work, "mask100.tif"), mask100, dem.affine, dem.crs, 0)
    write_geotiff(os.path.join(work, "mask20.tif"), mask20, dem.affine, dem.crs, 0)
    write_geotiff(os.path.join(work, "mask1000.tif"), mask1000, dem.affine, dem.crs, 0)
    weights2 = (2 * np.ones(dem.shape)).astype(np.float64)
    write_geotiff(os.path.join(work, "weights2.tif"), weights2, dem.affine, dem.crs, 0.0)
    start_cells = np.where(acc_d8 == 1)
    eff_zero = np.ones_like(acc_d8, dtype=np.float64); eff_zero[start_cells] = 0.0
    write_geotiff(os.path.join(work, "eff_zero.tif"), np.asarray(eff_zero), dem.affine, dem.crs, 0.0)
    outlets = np.where(acc_dinf == acc_dinf.max())
    eff_out = np.ones_like(acc_dinf, dtype=np.float64); eff_out[outlets] = 0.25
    write_geotiff(os.path.join(work, "eff_outlets.tif"), np.asarray(eff_out), dem.affine, dem.crs, 0.0)
    write_geotiff(os.path.join(work, "weights_mask100.tif"), mask100.astype(np.float64), dem.affine, dem.crs, 0.0)

    results = []

    def add(name, ref, got_path, tol=1e-9):
        try:
            got, dtype, crs, transform, nodata = read_geotiff(got_path)
            res = compare_arrays(np.asarray(ref), got, tol=tol)
            res["name"] = name
            res["got_dtype"] = dtype
            res["got_crs"] = str(crs)
            res["got_nodata"] = nodata
            results.append(res)
        except Exception as e:
            results.append({"name": name, "pass": False, "error": str(e)})

    # flowdir on the raw DEM fixture (matches CLI input), plus pipeline via resolve-flats
    raw_d8 = g.flowdir(dem, dirmap=dirmap, routing="d8")
    raw_dinf = g.flowdir(dem, dirmap=dirmap, routing="dinf")
    raw_mfd = g.flowdir(dem, dirmap=dirmap, routing="mfd")
    for routing, ref, tol in [("d8", raw_d8, 1e-9), ("dinf", raw_dinf, 1e-9), ("mfd", raw_mfd, 1e-9)]:
        out = os.path.join(work, f"cli_flowdir_{routing}.tif")
        run_cli(args.cli, ["flowdir", dem_path, out, "--routing", routing])
        add(f"flowdir_raw_{routing}", ref, out, tol)
    resolved_path = os.path.join(work, "cli_resolve_for_flow.tif")
    run_cli(args.cli, ["resolve-flats", dem_path, resolved_path])
    for routing, ref, tol in [("d8", fdir_d8, 1e-9), ("dinf", fdir_dinf, 1e-9), ("mfd", fdir_mfd, 1e-9)]:
        out = os.path.join(work, f"cli_flowdir_infl_{routing}.tif")
        run_cli(args.cli, ["flowdir", resolved_path, out, "--routing", routing])
        add(f"flowdir_resolved_{routing}", ref, out, tol)

    # DEM conditioning / detection
    run_cli(args.cli, ["fill-depressions", dem_path, os.path.join(work, "cli_filldep.tif")])
    add("fill_depressions", g.fill_depressions(dem), os.path.join(work, "cli_filldep.tif"), 1e-9)
    run_cli(args.cli, ["fill-pits", dem_path, os.path.join(work, "cli_fillpits.tif")])
    add("fill_pits", g.fill_pits(dem), os.path.join(work, "cli_fillpits.tif"), 1e-9)
    run_cli(args.cli, ["resolve-flats", dem_path, os.path.join(work, "cli_resolve.tif")])
    add("resolve_flats", inflated, os.path.join(work, "cli_resolve.tif"), 1e-9)
    run_cli(args.cli, ["detect-pits", dem_path, os.path.join(work, "cli_pits.tif")])
    add("detect_pits", g.detect_pits(dem), os.path.join(work, "cli_pits.tif"), 1e-9)
    run_cli(args.cli, ["detect-depressions", dem_path, os.path.join(work, "cli_dep.tif")])
    add("detect_depressions", g.detect_depressions(dem), os.path.join(work, "cli_dep.tif"), 1e-9)
    run_cli(args.cli, ["detect-flats", dem_path, os.path.join(work, "cli_flats.tif")])
    add("detect_flats", g.detect_flats(dem), os.path.join(work, "cli_flats.tif"), 1e-9)

    # accumulation
    run_cli(args.cli, ["accumulation", dir_path, os.path.join(work, "cli_acc.tif"), "--routing", "d8"])
    add("accumulation_d8_ascii", acc, os.path.join(work, "cli_acc.tif"), 1e-9)
    run_cli(args.cli, ["accumulation", os.path.join(work, "fdir_d8.tif"), os.path.join(work, "cli_acc_d8.tif")])
    add("accumulation_d8", acc_d8, os.path.join(work, "cli_acc_d8.tif"), 1e-9)
    run_cli(args.cli, ["accumulation", os.path.join(work, "fdir_d8.tif"), os.path.join(work, "cli_acc_d8r.tif"), "--algorithm", "recursive"])
    add("accumulation_d8_recur", g.accumulation(fdir_d8, dirmap=dirmap, routing="d8", algorithm="recursive"),
        os.path.join(work, "cli_acc_d8r.tif"), 1e-9)
    run_cli(args.cli, ["accumulation", os.path.join(work, "fdir_dinf.tif"), os.path.join(work, "cli_acc_dinf.tif"), "--routing", "dinf"])
    add("accumulation_dinf", acc_dinf, os.path.join(work, "cli_acc_dinf.tif"), 1e-9)
    run_cli(args.cli, ["accumulation", os.path.join(work, "fdir_dinf.tif"), os.path.join(work, "cli_acc_dinfr.tif"), "--routing", "dinf", "--algorithm", "recursive"])
    add("accumulation_dinf_recur", g.accumulation(fdir_dinf, dirmap=dirmap, routing="dinf", algorithm="recursive"),
        os.path.join(work, "cli_acc_dinfr.tif"), 1e-9)
    run_cli(args.cli, ["accumulation", os.path.join(work, "fdir_mfd.tif"), os.path.join(work, "cli_acc_mfd.tif"), "--routing", "mfd"])
    add("accumulation_mfd", acc_mfd, os.path.join(work, "cli_acc_mfd.tif"), 1e-9)
    run_cli(args.cli, ["accumulation", os.path.join(work, "fdir_d8.tif"), os.path.join(work, "cli_acc_w.tif"),
                       "--weights", os.path.join(work, "weights2.tif")])
    add("accumulation_weights2", g.accumulation(fdir_d8, weights=Raster(weights2, fdir_d8.viewfinder), dirmap=dirmap, routing="d8"),
        os.path.join(work, "cli_acc_w.tif"), 1e-9)
    run_cli(args.cli, ["accumulation", os.path.join(work, "fdir_d8.tif"), os.path.join(work, "cli_acc_e.tif"),
                       "--efficiency", os.path.join(work, "eff_zero.tif")])
    add("accumulation_d8_efficiency", g.accumulation(fdir_d8, dirmap=dirmap, efficiency=Raster(eff_zero, fdir_d8.viewfinder), routing="d8"),
        os.path.join(work, "cli_acc_e.tif"), 1e-9)
    run_cli(args.cli, ["accumulation", os.path.join(work, "fdir_dinf.tif"), os.path.join(work, "cli_acc_de.tif"),
                       "--routing", "dinf", "--efficiency", os.path.join(work, "eff_outlets.tif")])
    add("accumulation_dinf_efficiency", g.accumulation(fdir_dinf, dirmap=dirmap, efficiency=Raster(eff_out, fdir_dinf.viewfinder), routing="dinf"),
        os.path.join(work, "cli_acc_de.tif"), 1e-9)

    # catchment
    for tag, src, routing, ref, extra in [
        ("d8_ascii", dir_path, "d8", catch, []),
        ("d8", os.path.join(work, "fdir_d8.tif"), "d8", g.catchment(x, y, fdir_d8, dirmap=dirmap, routing="d8", xytype="coordinate"), []),
        ("dinf", os.path.join(work, "fdir_dinf.tif"), "dinf", g.catchment(x, y, fdir_dinf, dirmap=dirmap, routing="dinf", xytype="coordinate"), []),
        ("mfd", os.path.join(work, "fdir_mfd.tif"), "mfd", g.catchment(x, y, fdir_mfd, dirmap=dirmap, routing="mfd", xytype="coordinate"), []),
        ("dinf_recur", os.path.join(work, "fdir_dinf.tif"), "dinf",
         g.catchment(x, y, fdir_dinf, dirmap=dirmap, routing="dinf", xytype="coordinate", algorithm="recursive"),
         ["--algorithm", "recursive"]),
    ]:
        out = os.path.join(work, f"cli_catch_{tag}.tif")
        run_cli(args.cli, ["catchment", src, out, "--x", repr(x), "--y", repr(y), "--routing", routing] + extra)
        add(f"catchment_{tag}", ref, out, 0.0)

    # HAND
    for tag, src, routing, ref, extra in [
        ("d8", dir_path, "d8", g.compute_hand(fdir, dem, acc > 100, routing="d8"), []),
        ("d8_idx", dir_path, "d8", g.compute_hand(fdir, dem, acc > 100, routing="d8", return_index=True), ["--return-index"]),
        ("d8_recur", dir_path, "d8", g.compute_hand(fdir, dem, acc > 100, routing="d8", algorithm="recursive"), ["--algorithm", "recursive"]),
        ("dinf", os.path.join(work, "fdir_dinf.tif"), "dinf", g.compute_hand(fdir_dinf, dem, acc > 100, routing="dinf"), []),
        ("mfd", os.path.join(work, "fdir_mfd.tif"), "mfd", g.compute_hand(fdir_mfd, dem, acc > 100, routing="mfd"), []),
    ]:
        out = os.path.join(work, f"cli_hand_{tag}.tif")
        run_cli(args.cli, ["hand", src, dem_path, os.path.join(work, "mask100.tif"), out, "--routing", routing] + extra)
        add(f"hand_{tag}", ref, out, 0.0)

    # stream order
    run_cli(args.cli, ["stream-order", dir_path, os.path.join(work, "mask100.tif"), os.path.join(work, "cli_order.tif")])
    add("stream_order", g.stream_order(fdir, acc > 100), os.path.join(work, "cli_order.tif"), 1e-9)
    run_cli(args.cli, ["stream-order", dir_path, os.path.join(work, "mask100.tif"), os.path.join(work, "cli_order_r.tif"), "--algorithm", "recursive"])
    add("stream_order_recur", g.stream_order(fdir, acc > 100, algorithm="recursive"), os.path.join(work, "cli_order_r.tif"), 1e-9)

    # river network / profiles on full grid
    net_path = os.path.join(work, "cli_net.geojson")
    run_cli(args.cli, ["extract-river-network", dir_path, os.path.join(work, "mask20.tif"), net_path])
    ref_net = g.extract_river_network(fdir, acc > 20)
    try:
        got_net = json.load(open(net_path))
        ok = len(got_net["features"]) == len(ref_net["features"])
        maxerr = 0.0
        if ok:
            for rf, gf in zip(ref_net["features"], got_net["features"]):
                if rf["id"] != gf["id"] or len(rf["geometry"]["coordinates"]) != len(gf["geometry"]["coordinates"]):
                    ok = False
                    break
                rc = np.asarray(rf["geometry"]["coordinates"], dtype=np.float64)
                gc = np.asarray(gf["geometry"]["coordinates"], dtype=np.float64)
                maxerr = max(maxerr, float(np.max(np.abs(rc - gc))) if rc.size else 0.0)
                if maxerr > 1e-9:
                    ok = False
                    break
        results.append({"name": "extract_river_network", "pass": bool(ok), "features_ref": len(ref_net["features"]),
                        "features_got": len(got_net["features"]), "max_abs": maxerr, "tolerance": 1e-9})
    except Exception as e:
        results.append({"name": "extract_river_network", "pass": False, "error": str(e)})

    prof_path = os.path.join(work, "cli_profiles.json")
    run_cli(args.cli, ["extract-profiles", dir_path, os.path.join(work, "mask20.tif"), prof_path])
    try:
        ref_profiles, ref_conns = g.extract_profiles(fdir, acc > 20)
        got_prof = json.load(open(prof_path))
        ref_obj = {"profiles": ref_profiles, "connections": {str(k): v for k, v in ref_conns.items()}}
        results.append({"name": "extract_profiles", "pass": bool(ref_obj == got_prof),
                        "profiles": len(ref_profiles), "connections": len(ref_conns)})
    except Exception as e:
        results.append({"name": "extract_profiles", "pass": False, "error": str(e)})

    # distances
    w_mask = Raster(mask100.astype(np.float64), fdir.viewfinder)
    for tag, src, routing, ref, extra in [
        ("d8", dir_path, "d8", g.distance_to_outlet(x, y, fdir, dirmap=dirmap, xytype="coordinate"), []),
        ("d8_weights", dir_path, "d8", g.distance_to_outlet(x, y, fdir, weights=w_mask, dirmap=dirmap, xytype="coordinate"), ["--weights", os.path.join(work, "weights_mask100.tif")]),
        ("dinf", os.path.join(work, "fdir_dinf.tif"), "dinf", g.distance_to_outlet(x, y, fdir_dinf, dirmap=dirmap, routing="dinf", xytype="coordinate"), []),
        ("mfd", os.path.join(work, "fdir_mfd.tif"), "mfd", g.distance_to_outlet(x, y, fdir_mfd, dirmap=dirmap, routing="mfd", xytype="coordinate"), []),
    ]:
        out = os.path.join(work, f"cli_dist_{tag}.tif")
        run_cli(args.cli, ["distance-to-outlet", src, out, "--x", repr(x), "--y", repr(y), "--routing", routing] + extra)
        add(f"distance_to_outlet_{tag}", ref, out, 1e-9)
    for tag, src, routing, ref, extra in [
        ("d8", dir_path, "d8", g.distance_to_ridge(fdir), []),
        ("d8_weights", dir_path, "d8", g.distance_to_ridge(fdir, acc > 100), ["--weights", os.path.join(work, "weights_mask100.tif")]),
        ("dinf", os.path.join(work, "fdir_dinf.tif"), "dinf", g.distance_to_ridge(fdir_dinf, routing="dinf"), []),
        ("mfd", os.path.join(work, "fdir_mfd.tif"), "mfd", g.distance_to_ridge(fdir_mfd, routing="mfd"), []),
    ]:
        out = os.path.join(work, f"cli_ridge_{tag}.tif")
        run_cli(args.cli, ["distance-to-ridge", src, out, "--routing", routing] + extra)
        add(f"distance_to_ridge_{tag}", ref, out, 1e-9)

    # cell metrics
    for tag, src, routing, ref in [
        ("d8", dir_path, "d8", g.cell_dh(dem, fdir, routing="d8")),
        ("dinf", os.path.join(work, "fdir_dinf.tif"), "dinf", g.cell_dh(dem, fdir_dinf, routing="dinf")),
        ("mfd", os.path.join(work, "fdir_mfd.tif"), "mfd", g.cell_dh(dem, fdir_mfd, routing="mfd")),
    ]:
        out = os.path.join(work, f"cli_dh_{tag}.tif")
        run_cli(args.cli, ["cell-dh", dem_path, src, out, "--routing", routing])
        add(f"cell_dh_{tag}", ref, out, 1e-9)
    for tag, src, routing, ref in [
        ("d8", dir_path, "d8", g.cell_distances(fdir, routing="d8")),
        ("dinf", os.path.join(work, "fdir_dinf.tif"), "dinf", g.cell_distances(fdir_dinf, routing="dinf")),
        ("mfd", os.path.join(work, "fdir_mfd.tif"), "mfd", g.cell_distances(fdir_mfd, routing="mfd")),
    ]:
        out = os.path.join(work, f"cli_cdist_{tag}.tif")
        run_cli(args.cli, ["cell-distances", src, out, "--routing", routing])
        add(f"cell_distances_{tag}", ref, out, 1e-9)
    for tag, src, routing, ref in [
        ("d8", dir_path, "d8", g.cell_slopes(dem, fdir, routing="d8")),
        ("dinf", os.path.join(work, "fdir_dinf.tif"), "dinf", g.cell_slopes(dem, fdir_dinf, routing="dinf")),
        ("mfd", os.path.join(work, "fdir_mfd.tif"), "mfd", g.cell_slopes(dem, fdir_mfd, routing="mfd")),
    ]:
        out = os.path.join(work, f"cli_slopes_{tag}.tif")
        run_cli(args.cli, ["cell-slopes", dem_path, src, out, "--routing", routing])
        add(f"cell_slopes_{tag}", ref, out, 1e-8)

    # snap
    snap_path = os.path.join(work, "cli_snap.json")
    run_cli(args.cli, ["snap", os.path.join(work, "mask1000.tif"), "-97.3,32.72", snap_path, "--return-dist"])
    try:
        xy_new, dist = g.snap_to_mask(acc > 1000, np.array([[-97.3, 32.72]]), return_dist=True)
        got = json.load(open(snap_path))
        ok = (abs(got["points"][0][0] - xy_new[0][0]) <= 1e-10 and
              abs(got["points"][0][1] - xy_new[0][1]) <= 1e-10 and
              abs(got["dist"][0] - dist[0]) <= 1e-12)
        results.append({"name": "snap_to_mask", "pass": bool(ok)})
    except Exception as e:
        results.append({"name": "snap_to_mask", "pass": False, "error": str(e)})

    # to_crs
    crs_out = os.path.join(work, "cli_to_crs.tif")
    run_cli(args.cli, ["to-crs", dem_path, crs_out, "--crs", "EPSG:3083"])
    try:
        albers = pyproj.Proj("epsg:3083")
        dem_p = dem.to_crs(albers)
        got, dtype, crs, transform, nodata = read_geotiff(crs_out)
        res = compare_arrays(np.asarray(dem_p), got)
        # bbox check within 2 projected cells
        with __import__("rasterio").open(crs_out) as ds:
            b = ds.bounds
        cell = abs(transform.a)
        expected = dem_p.bbox
        bbox_ok = all(abs(a - e) <= 2 * cell for a, e in zip(b, expected))
        res["name"] = "to_crs_3083"
        res["bbox_ok"] = bool(bbox_ok)
        res["pass"] = bool(res["pass"] and bbox_ok and abs(crs.to_epsg() - 3083) == 0)
        results.append(res)
    except Exception as e:
        results.append({"name": "to_crs_3083", "pass": False, "error": str(e)})

    # view linear
    view_out = os.path.join(work, "cli_view_linear.tif")
    run_cli(args.cli, ["view", dem_path, view_out, "--interpolation", "linear"])
    add("view_linear", g.view(dem, interpolation="linear"), view_out, 0.0)

    # info JSON
    try:
        proc = run_cli(args.cli, ["info", dem_path])
        info = json.loads(proc.stdout)
        ok = (info["shape"] == list(dem.shape) and info["dtype"] == str(dem.dtype)
              and abs(info["nodata"] - float(dem.nodata)) < 1e-12
              and info["crs"] == "EPSG:4326"
              and all(abs(a - b) < 1e-12 for a, b in zip(info["affine"], list(dem.affine)[:6])))
        results.append({"name": "info_dem", "pass": bool(ok)})
    except Exception as e:
        results.append({"name": "info_dem", "pass": False, "error": str(e)})

    passed = sum(1 for r in results if r.get("pass"))
    total = len(results)
    report = {
        "upstream_commit": "06544cd0570226a2ecfc5942818bf52665d892d8",
        "cli": args.cli,
        "cases_total": total,
        "cases_passed": passed,
        "parity_percent": round(100.0 * passed / total, 2) if total else 0.0,
        "integer_bool_policy": "exact",
        "float_policy": "nan-aware abs/rel tolerance 1e-9 (slopes 1e-8, to_crs bbox 2 cells)",
        "results": results,
    }
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(report, f, indent=2)
    for r in results:
        status = "PASS" if r.get("pass") else "FAIL"
        extra = r.get("error", "")
        if "max_abs" in r and r["max_abs"] is not None:
            extra = f"max_abs={r['max_abs']:.3g} ndiff={r.get('ndiff')}"
        print(f"{status} {r['name']}: {extra}")
    print(f"PARITY {passed}/{total} ({report['parity_percent']}%) -> {args.out}")
    if passed != total:
        sys.exit(1)


if __name__ == "__main__":
    main()
