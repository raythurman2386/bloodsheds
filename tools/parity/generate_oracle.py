#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (c) 2026 bloodsheds contributors
# SPDX-FileCopyrightText: Copyright (c) 2016 Matt Bartos and pysheds contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate deterministic golden parity fixtures from the pinned pysheds oracle.

Usage (from the bloodsheds repo root):
  /tmp/opencode/pysheds-venv/bin/python tools/parity/generate_oracle.py \
      --pysheds /tmp/opencode/pysheds \
      --out fixtures/golden/parity.json

The generated JSON is compact: each case records dtype/shape, count_nonzero,
FNV-1a 64 over normalized little-endian f64 bits (NaN canonicalized), finite
sum/min/max, and up to 5 finite samples. A handful of tiny synthetic cases
also store the full expected array. Full oracle arrays are produced on demand
by compare.py, never committed.
"""
import argparse
import json
import os
import struct
import sys

import numpy as np


def fnv1a64(arr):
    a = np.asarray(arr, dtype=np.float64).ravel()
    h = 14695981039346656037
    for v in a:
        if np.isnan(v):
            bits = 0x7FF8000000000000
        else:
            bits = struct.unpack("<Q", struct.pack("<d", float(v)))[0]
        for b in bits.to_bytes(8, "little"):
            h ^= b
            h = (h * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return f"{h:016x}"


def summarize(name, arr, kind="f64_array", full=False, meta=None):
    a = np.asarray(arr, dtype=np.float64)
    flat = a.ravel()
    finite = flat[np.isfinite(flat)]
    idxs = []
    vals = []
    if full:
        # store every finite entry (small synthetic arrays only); non-finite values are
        # covered by count/hash/sum/min/max.
        for i, v in enumerate(flat):
            if np.isfinite(v):
                idxs.append(int(i))
                vals.append(float(v))
    else:
        # deterministic sample: first five finite entries spread across the array
        step = max(1, len(flat) // 5) if len(flat) else 1
        for i in range(0, len(flat), step):
            if len(idxs) >= 5:
                break
            if np.isfinite(flat[i]):
                idxs.append(int(i))
                vals.append(float(flat[i]))
    case = {
        "name": name,
        "kind": kind,
        "shape": [int(x) for x in a.shape],
        "count": int(np.count_nonzero(flat)),
        "hash": fnv1a64(flat),
        "sum": float(finite.sum()) if len(finite) else 0.0,
        "min": float(finite.min()) if len(finite) else 0.0,
        "max": float(finite.max()) if len(finite) else 0.0,
        "sample_idx": idxs,
        "sample_vals": vals,
        "values": [],
        "dtype": (meta or {}).get("dtype", ""),
        "crs": (meta or {}).get("crs", ""),
        "nodata": float((meta or {}).get("nodata", 0.0)),
        "affine": [float(x) for x in (meta or {}).get("affine", [])],
        "meta_shape": [int(x) for x in (meta or {}).get("shape", [])],
    }
    return case


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pysheds", default=os.environ.get("PYSHEDS_ORACLE", "/tmp/opencode/pysheds"))
    ap.add_argument("--data", default=None)
    ap.add_argument("--out", default="fixtures/golden/parity.json")
    args = ap.parse_args()

    sys.path.insert(0, args.pysheds)
    from pysheds.grid import Grid
    from pysheds.view import Raster, ViewFinder
    from affine import Affine

    data_dir = args.data or os.path.join(args.pysheds, "data")
    dem_path = os.path.join(data_dir, "dem.tif")
    roi_path = os.path.join(data_dir, "roi.tif")
    dir_path = os.path.join(data_dir, "dir.asc")
    cog_path = os.path.join(data_dir, "cogeo.tiff")
    dirmap = (64, 128, 1, 2, 4, 8, 16, 32)
    x, y = -97.29416666666677, 32.73749999999989

    g = Grid.from_raster(dem_path)
    dem = g.read_raster(dem_path)
    fdir = g.read_ascii(dir_path, dtype=np.uint8, crs=g.crs)
    roi = g.read_raster(roi_path)

    cases = []

    # Fixture metadata
    for name, r in [("meta_dem", dem), ("meta_dir", fdir), ("meta_roi", roi)]:
        epsg = r.crs.to_epsg() if hasattr(r.crs, "to_epsg") else None
        cases.append(summarize(name, np.zeros(1), kind="meta", meta={
            "dtype": str(r.dtype), "crs": f"EPSG:{epsg}" if epsg else "USER_DEFINED",
            "nodata": float(r.nodata), "affine": list(r.affine)[:6], "shape": list(r.shape),
        }))
    cog_meta = []
    from pysheds import io as pio
    for band in (1, 2, 3):
        rb = pio.read_raster(cog_path, band=band)
        cog_meta.append(rb)
        epsg = rb.crs.to_epsg() if hasattr(rb.crs, "to_epsg") else None
        cases.append(summarize(f"meta_cogeo_band{band}", np.zeros(1), kind="meta", meta={
            "dtype": str(rb.dtype), "crs": f"EPSG:{epsg}" if epsg else "USER_DEFINED",
            "nodata": float(rb.nodata), "affine": list(rb.affine)[:6], "shape": list(rb.shape),
        }))
    # COG pixel samples: exact first row and interior samples per band
    for band in (1, 2, 3):
        arr = pio.read_raster(cog_path, band=band)
        cases.append(summarize(f"cogeo_band{band}", arr))

    inflated = g.resolve_flats(dem)
    fdir_d8 = g.flowdir(inflated, dirmap=dirmap, routing="d8")
    fdir_dinf = g.flowdir(inflated, dirmap=dirmap, routing="dinf")
    fdir_mfd = g.flowdir(inflated, dirmap=dirmap, routing="mfd")
    catch = g.catchment(x, y, fdir, dirmap=dirmap, xytype="coordinate")
    acc = g.accumulation(fdir, dirmap=dirmap, routing="d8")
    acc_d8 = g.accumulation(fdir_d8, dirmap=dirmap, routing="d8")
    acc_dinf = g.accumulation(fdir_dinf, dirmap=dirmap, routing="dinf")
    acc_mfd = g.accumulation(fdir_mfd, dirmap=dirmap, routing="mfd")
    acc_d8_r = g.accumulation(fdir_d8, dirmap=dirmap, routing="d8", algorithm="recursive")
    acc_dinf_r = g.accumulation(fdir_dinf, dirmap=dirmap, routing="dinf", algorithm="recursive")

    cases += [
        summarize("inflated", inflated),
        summarize("fdir_d8", fdir_d8),
        summarize("fdir_dinf", fdir_dinf),
        summarize("fdir_mfd", fdir_mfd),
        summarize("detect_pits", g.detect_pits(dem)),
        summarize("fill_pits", g.fill_pits(dem)),
        summarize("detect_flats", g.detect_flats(dem)),
        summarize("fill_depressions", g.fill_depressions(dem)),
        summarize("detect_depressions", g.detect_depressions(dem)),
        summarize("catch_d8_ext", catch),
        summarize("acc_d8_ext", acc),
        summarize("acc_d8", acc_d8),
        summarize("acc_dinf", acc_dinf),
        summarize("acc_mfd", acc_mfd),
        summarize("acc_d8_recur", acc_d8_r),
        summarize("acc_dinf_recur", acc_dinf_r),
        summarize("catch_d8", g.catchment(x, y, fdir_d8, dirmap=dirmap, routing="d8", xytype="coordinate")),
        summarize("catch_dinf", g.catchment(x, y, fdir_dinf, dirmap=dirmap, routing="dinf", xytype="coordinate")),
        summarize("catch_mfd", g.catchment(x, y, fdir_mfd, dirmap=dirmap, routing="mfd", xytype="coordinate")),
        summarize("catch_dinf_recur", g.catchment(x, y, fdir_dinf, dirmap=dirmap, routing="dinf",
                                                  xytype="coordinate", algorithm="recursive")),
        summarize("ridge_d8", g.distance_to_ridge(fdir)),
        summarize("ridge_dinf", g.distance_to_ridge(fdir_dinf, routing="dinf")),
        summarize("ridge_mfd", g.distance_to_ridge(fdir_mfd, routing="mfd")),
        summarize("ridge_d8_weighted", g.distance_to_ridge(fdir, acc > 100)),
        summarize("ridge_dinf_weighted", g.distance_to_ridge(fdir_dinf, acc > 100, routing="dinf")),
        summarize("ridge_mfd_weighted", g.distance_to_ridge(fdir_mfd, acc > 100, routing="mfd")),
        summarize("dist_outlet_d8", g.distance_to_outlet(x, y, fdir, dirmap=dirmap, xytype="coordinate")),
        summarize("dist_outlet_dinf", g.distance_to_outlet(x, y, fdir_dinf, dirmap=dirmap, routing="dinf", xytype="coordinate")),
        summarize("dist_outlet_mfd", g.distance_to_outlet(x, y, fdir_mfd, dirmap=dirmap, routing="mfd", xytype="coordinate")),
        summarize("hand_d8", g.compute_hand(fdir, dem, acc > 100, routing="d8")),
        summarize("hand_idx", g.compute_hand(fdir, dem, acc > 100, routing="d8", return_index=True)),
        summarize("hand_dinf", g.compute_hand(fdir_dinf, dem, acc > 100, routing="dinf")),
        summarize("hand_mfd", g.compute_hand(fdir_mfd, dem, acc > 100, routing="mfd")),
        summarize("hand_d8_recur", g.compute_hand(fdir, dem, acc > 100, routing="d8", algorithm="recursive")),
        summarize("hand_dinf_recur", g.compute_hand(fdir_dinf, dem, acc > 100, routing="dinf", algorithm="recursive")),
        summarize("stream_order", g.stream_order(fdir, acc > 100)),
        summarize("stream_order_recur", g.stream_order(fdir, acc > 100, algorithm="recursive")),
        summarize("cell_dh_d8", g.cell_dh(dem, fdir, routing="d8")),
        summarize("cell_dist_d8", g.cell_distances(fdir, routing="d8")),
        summarize("cell_slopes_d8", g.cell_slopes(dem, fdir, routing="d8")),
        summarize("cell_dh_dinf", g.cell_dh(dem, fdir_dinf, routing="dinf")),
        summarize("cell_dist_dinf", g.cell_distances(fdir_dinf, routing="dinf")),
        summarize("cell_slopes_dinf", g.cell_slopes(dem, fdir_dinf, routing="dinf")),
        summarize("cell_dh_mfd", g.cell_dh(dem, fdir_mfd, routing="mfd")),
        summarize("cell_dist_mfd", g.cell_distances(fdir_mfd, routing="mfd")),
        summarize("cell_slopes_mfd", g.cell_slopes(dem, fdir_mfd, routing="mfd")),
    ]

    # Efficiency accumulation cases
    start_cells = np.where(acc_d8 == 1)
    eff = np.ones_like(acc_d8); eff[start_cells] = 0
    cases.append(summarize("acc_d8_efficiency_zero_starts",
                           g.accumulation(fdir_d8, dirmap=dirmap, efficiency=eff, routing="d8")))
    reduction = 0.25
    effd = np.ones_like(acc_dinf)
    outlets = np.where(acc_dinf == acc_dinf.max())
    effd[outlets] = reduction
    cases.append(summarize("acc_dinf_efficiency_outlets",
                           g.accumulation(fdir_dinf, dirmap=dirmap, efficiency=effd, routing="dinf")))

    # snap_to_mask
    xy_new, dist = g.snap_to_mask(acc > 1000, np.array([[-97.3, 32.72]]), return_dist=True)
    cases.append(summarize("snap_to_mask", np.array([[xy_new[0][0], xy_new[0][1], dist[0]]])))

    # River network/profiles on clipped grid
    g2 = Grid.from_raster(dem_path)
    g2.clip_to(catch)
    mask20 = acc > 20
    rivers = g2.extract_river_network(catch, mask20)
    profiles, conns = g2.extract_profiles(catch, mask20)
    cases.append(summarize("rivers_summary", np.array([len(rivers["features"])])))
    cases.append(summarize("profiles_summary", np.array([len(profiles), len(conns)], dtype=np.float64)))
    line0 = rivers["features"][0]
    cases.append(summarize("river_first_len", np.array([len(line0["geometry"]["coordinates"])])))

    # to_crs projected bbox
    from pyproj import Transformer
    new_crs = g.crs
    from pysheds import projection
    # pysheds test uses pyproj.Proj("epsg:3083")
    import pyproj
    albers = pyproj.Proj("epsg:3083")
    dem_p = dem.to_crs(albers)
    cases.append(summarize("dem_to_crs_3083_bbox", np.array(dem_p.bbox, dtype=np.float64)))
    cases.append(summarize("dem_to_crs_3083_first", np.array([dem_p[0, 0], dem_p[0, 1], dem_p[(-1), (-1)]], dtype=np.float64)))

    # Projection golden points
    proj = []
    for src, dst, px, py in [
        ("EPSG:4326", "EPSG:3083", -97.4, 32.6),
        ("EPSG:4326", "EPSG:32614", -97.4, 32.6),
        ("EPSG:4326", "EPSG:3857", -97.4, 32.6),
        ("EPSG:32614", "EPSG:3083", 600000.0, 3600000.0),
    ]:
        tr = Transformer.from_crs(src, dst, always_xy=True)
        ox, oy = tr.transform(px, py)
        proj.append((px, py, ox, oy))
    cases.append(summarize("projection_points", np.array(proj, dtype=np.float64)))

    # Small synthetic cases (full expected arrays)
    syn = np.array([
        [9., 8., 7., 6., 5.],
        [9., 2., 1., 5., 4.],
        [8., 3., 1., 6., 3.],
        [7., 4., 5., 7., 2.],
        [6., 5., 6., 7., 8.],
    ])
    svf = ViewFinder(affine=Affine(1, 0, 10, 0, -1, 15), shape=syn.shape, nodata=-9999)
    sr = Raster(syn, svf)
    sg = Grid(svf)
    s_infl = sg.resolve_flats(sr)
    s_d8 = sg.flowdir(s_infl, dirmap=dirmap, routing="d8")
    s_dinf = sg.flowdir(s_infl, dirmap=dirmap, routing="dinf")
    s_mfd = sg.flowdir(s_infl, dirmap=dirmap, routing="mfd")
    for nm, arr in [
        ("small_resolve_flats", s_infl),
        ("small_flowdir_d8", s_d8),
        ("small_flowdir_dinf", s_dinf),
        ("small_flowdir_mfd", s_mfd),
        ("small_accum_d8", sg.accumulation(s_d8, dirmap=dirmap, routing="d8")),
        ("small_accum_dinf", sg.accumulation(s_dinf, dirmap=dirmap, routing="dinf")),
        ("small_accum_mfd", sg.accumulation(s_mfd, dirmap=dirmap, routing="mfd")),
        ("small_fill_depressions", sg.fill_depressions(Raster(syn.copy(), svf))),
        ("small_fill_pits", sg.fill_pits(Raster(syn.copy(), svf))),
        ("small_detect_flats", sg.detect_flats(Raster(syn.copy(), svf))),
        ("small_catch", sg.catchment(12.5, 12.5, s_d8, dirmap=dirmap, xytype="coordinate")),
    ]:
        cases.append(summarize(nm, arr, full=True))

    # Small synthetic nodata case
    syn2 = np.array([
        [-9999., -9999., -9999., -9999., -9999.],
        [-9999., 9., 8., 7., -9999.],
        [-9999., 8., -9999., 6., -9999.],
        [-9999., 7., 5., 6., -9999.],
        [-9999., -9999., -9999., -9999., -9999.],
    ])
    svf2 = ViewFinder(affine=Affine(2, 0, 100, 0, -2, 200), shape=syn2.shape, nodata=-9999)
    sr2 = Raster(syn2, svf2)
    sg2 = Grid(svf2)
    s2_infl = sg2.resolve_flats(sr2)
    s2_d8 = sg2.flowdir(s2_infl, dirmap=dirmap, routing="d8")
    s2_acc = sg2.accumulation(s2_d8, dirmap=dirmap, routing="d8")
    for nm, arr in [
        ("small_nodata_flowdir_d8", s2_d8),
        ("small_nodata_accum_d8", s2_acc),
        ("small_nodata_fill_depressions", sg2.fill_depressions(Raster(syn2.copy(), svf2))),
    ]:
        cases.append(summarize(nm, arr, full=True))

    out = {
        "upstream_commit": "06544cd0570226a2ecfc5942818bf52665d892d8",
        "upstream_repo": "https://github.com/pysheds/pysheds",
        "generator": "tools/parity/generate_oracle.py",
        "note": "FNV-1a 64 over normalized little-endian f64 bits; NaN canonicalized to 0x7ff8000000000000. Full arrays only for small synthetic cases.",
        "cases": cases,
    }
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(out, f, separators=(",", ":"), allow_nan=False)
    print(f"wrote {args.out}: {len(cases)} cases, {os.path.getsize(args.out)} bytes")


if __name__ == "__main__":
    main()
