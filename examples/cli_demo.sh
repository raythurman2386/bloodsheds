#!/usr/bin/env bash
# SPDX-FileCopyrightText: Copyright (c) 2026 bloodsheds contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# End-to-end CLI demo on the bundled 359x367 fixture DEM.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CLI="${BLOODSHEDS_CLI:-$ROOT/target/bloodsheds-cli}"
OUT="${1:-$(mktemp -d)}"
DEM="$ROOT/fixtures/upstream/dem.tif"
DIR="$ROOT/fixtures/upstream/dir.asc"

if [[ ! -x "$CLI" ]]; then
  echo "building bloodsheds-cli (set BLOODSHEDS_CLI to reuse a binary)" >&2
  (cd "$ROOT" && blood build bloodsheds_cli.main -o "$CLI")
fi

mkdir -p "$OUT"
echo "== info =="
"$CLI" info "$DEM"

echo "== resolve flats + D8 flow direction =="
"$CLI" resolve-flats "$DEM" "$OUT/inflated.tif" --compress lzw
"$CLI" flowdir "$OUT/inflated.tif" "$OUT/fdir_d8.tif" --routing d8

echo "== accumulation + catchment =="
"$CLI" accumulation "$OUT/fdir_d8.tif" "$OUT/acc.tif" --routing d8
"$CLI" catchment "$OUT/fdir_d8.tif" "$OUT/catch.tif" --x -97.29416666666677 --y 32.73749999999989

echo "== HAND + stream order + river network =="
"$CLI" hand "$OUT/fdir_d8.tif" "$DEM" "$DIR" "$OUT/hand.tif" --routing d8
"$CLI" stream-order "$OUT/fdir_d8.tif" "$DIR" "$OUT/order.tif"
"$CLI" extract-river-network "$OUT/fdir_d8.tif" "$DIR" "$OUT/network.geojson"

echo "== multi-band MFD flow direction =="
"$CLI" flowdir "$DEM" "$OUT/fdir_mfd.tif" --routing mfd
"$CLI" accumulation "$OUT/fdir_mfd.tif" "$OUT/acc_mfd.tif" --routing mfd

echo "== reprojection to EPSG:3083 =="
"$CLI" to-crs "$DEM" "$OUT/dem_3083.tif" --crs EPSG:3083

echo "outputs written to $OUT"
ls -lh "$OUT"
