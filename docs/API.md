# API reference and Python → Blood mapping

`bloodsheds` keeps pysheds' algorithms, parameter defaults, metadata and error behavior,
but adapts the API to Blood's value types and capability model:

- All values are stored as `Vec<f64>` with an explicit `Dtype` tag (`U8`, `I16`, `U16`,
  `I32`, `U32`, `I64`, `F32`, `F64`, `Bool`). Conversions happen at I/O and output
  boundaries, matching pysheds' `min_scalar_type`/casting rules.
- Options are structs with `Type.default()` constructors mirroring pysheds keyword
  defaults. Mutate fields after `default()`.
- Core functions take `text` or `[u8]` and return `Raster`/`Vec<u8>`/`str`; they hold
  `caps: []`. Filesystem I/O lives in `host/` (and the optional `bloodsheds.io`
  namespace).
- Failures are typed `ShedError` values (`BadInput`, `Parse`, `Unsupported`, ...) —
  no traps for malformed user input.
- `Raster` attributes that pysheds exposes as properties are methods in Blood
  (`rows()`, `cols()`, `bands()`, `affine()`, `crs()`, `nodata()`, `bbox()`,
  `extent()`, `shape()`), while struct fields remain directly accessible
  (`r.data`, `r.vf`, `r.dtype`, `r.metadata`). `ViewFinder.copy()` is `copy_vf()`
  because `copy` is reserved.

## Grid, view and raster types

| pysheds | bloodsheds | Notes |
|---|---|---|
| `Grid(viewfinder)` | `Grid.new(Option<ViewFinder>)` | `Option.None` uses default viewfinder |
| `Grid.from_raster(path)` | `Grid.from_raster_bytes(bytes, ReadRasterOptions)` | Returns `Grid`; `read_raster` returns `Raster` |
| `Grid.from_ascii(path)` | `Grid.from_ascii(text, ReadAsciiOptions)` | |
| `g.affine`, `g.shape`, `g.nodata`, `g.crs`, `g.bbox`, `g.size`, `g.extent`, `g.mask` | `g.affine()`, `g.shape()`, `g.nodata()`, `g.crs()`, `g.bbox()`, `g.size()`, `g.extent()`, `g.mask()` | |
| `g.affine = ...` / `set_*` | `Grid.set_affine(g, a)`, `set_nodata`, `set_crs`, `set_mask`, `set_viewfinder` | Takes and returns via `mut` record |
| `g.view(data, ...)` | `Grid.view(g, data, ViewOptions)` | |
| `g.nearest_cell(x, y, ...)` | `Grid.nearest_cell(g, x, y, Option<Affine>, snap)` | `snap` is `"corner"` or `"center"` |
| `g.clip_to(data, pad)` | `Grid.clip_to(g, data, pad)` | |
| `ViewFinder(affine, shape, nodata, crs, mask)` | `ViewFinder.new(...)` / `ViewFinder { .. }` | |
| `vf.affine`, `vf.shape`, `vf.bbox`, `vf.extent`, `vf.axes`, `vf.coords`, `vf.dy_dx` | `vf.affine` field, `vf.shape()`, `vf.bbox()`, `vf.extent()`, `vf.axes()`, `vf.coords()`, `vf.dy_dx()` | |
| `vf.mask`, `vf.mask_all()`, `vf.mask_at(r,c)`, `vf.is_congruent_with` | `vf.mask` field, `vf.mask_all()`, `vf.mask_at(r,c)`, `vf.is_congruent_with` | |
| `vf.copy()` | `ViewFinder.copy_vf(vf)` | |
| `Raster(data, viewfinder, dtype, metadata, mask)` | `Raster.new(data, bands, vf, dtype, metadata)` / `Raster.from_values(...)` | `bands == 1` is 2-D; MFD uses `bands == 8` |
| `raster.shape` | `raster.shape()` | Returns `Vec<u64>`: `[rows, cols]` or `[bands, rows, cols]` |
| `raster.rows`, `.cols`, `.bands`, `.ndim`, `.size`, `.dtype`, `.metadata`, `.data` | `raster.rows()`, `.cols()`, `.bands()`, `.ndim()`, `.size()`, fields `r.dtype`, `r.metadata`, `r.data` | |
| `raster.affine`, `.crs`, `.nodata`, `.bbox`, `.extent`, `.coords`, `.axes`, `.dy_dx`, `.mask`, `.mask_at` | methods with the same names | |
| `raster.get/set` | `Raster.get(r, band, row, col)`, `Raster.set(r, band, row, col, value)` | |
| `raster.copy()` | `raster.clone()` | |
| `Raster.slice` | `Raster.slice(r, r0, r1, c0, c1)` | Bounds checked; typed failure |
| `raster.to_crs(crs, ...)` | `Raster.to_crs(r, Crs, ViewOptions)` | |
| `raster.properties` / `vf.properties` | `Raster.properties(r)`, `ViewFinder.properties(vf)` | Returns `VfProperties` |
| `Affine(a,b,c,d,e,f)` | `Affine.new(a,b,c,d,e,f)` / `Affine { .. }` | `.apply`, `.determinant`, `.inverse`, `.mul`, `.to_tuple` |
| `crs` string/EPSG | `Crs.epsg_code(u32)`, `Crs.parse(str)`, `Crs.srs()`, `Crs.equals`, `Crs.is_geographic` | |
| `Dtype` names | `Dtype.from_name(str)`, `Dtype.name(d)`, `.is_float`, `.is_integer`, `.is_signed`, `.bits`, `.rank` | |
| `View` helpers | `View.affine_transform`, `View.nearest_cell`, `View.axes`, `View.view`, `View.snap_to_mask`, `View.trim_zeros`, `View.clip_to_mask` | |

### View options

`ViewOptions.default()`: `target_view = None`, `data_view = None`,
`interpolation = .Nearest`, `apply_input_mask = false`, `apply_output_mask = true`,
`inherit_nodata = true`, `affine = None`, `shape = None`, `crs = None`, `mask = None`,
`nodata = None`, `dtype = None`, `inherit_metadata = true`, `new_metadata = None`.

`Grid.input_handler(g, data, opts)` mirrors pysheds' view handling before operations.
`Grid.output_handler` is represented by `grid_output` in `hydro_common.blood`.

## DEM conditioning and flow routing

Every operation is a method on `Grid` (namespace `bloodsheds`):

| pysheds call | bloodsheds call | Option struct / defaults |
|---|---|---|
| `g.flowdir(dem, routing="d8", dirmap=..., flats=-1, pits=-2, nodata_out=None, ...)` | `g.flowdir(dem, opts)` | `FlowDirOptions.default()`: `routing .D8`, `flats -1.0`, `pits -2.0`, `nodata_out None`, `dirmap DEFAULT_DIRMAP`, `view ViewOptions.default()` |
| `g.detect_pits(dem, ...)` | `g.detect_pits(dem, ViewOptions)` | |
| `g.fill_pits(dem, nodata_out=None, ...)` | `g.fill_pits(dem, opts)` | `FillPitsOptions.default()`: `nodata_out None`, `view` |
| `g.detect_depressions(dem, ...)` | `g.detect_depressions(dem, ViewOptions)` | Preserves upstream all-false quirk |
| `g.fill_depressions(dem, nodata_out=None, ...)` | `g.fill_depressions(dem, Option<f64>, ViewOptions)` | Non-mutating; returns filled raster |
| `g.detect_flats(dem, ...)` | `g.detect_flats(dem, ViewOptions)` | |
| `g.resolve_flats(dem, nodata_out=None, eps=1e-5, max_iter=1000, ...)` | `g.resolve_flats(dem, opts)` | `ResolveFlatsOptions.default()`: `nodata_out None`, `eps 1e-5`, `max_iter 1000`, `view` |
| `g.catchment(x, y, fdir, pour_value=None, dirmap=..., nodata_out=0, xytype="coordinate", routing="d8", snap="corner", algorithm="iterative", ...)` | `g.catchment(x, y, fdir, opts)` | `CatchmentOptions.default()` matches all defaults |
| `g.accumulation(fdir, weights=None, dirmap=..., nodata_out=0, efficiency=None, routing="d8", cycle_size=1, algorithm="iterative", ...)` | `g.accumulation(fdir, opts)` | `AccumulationOptions.default()`; `weights`/`efficiency` are `Option<Raster>` |
| `g.compute_hand(fdir, dem, mask, return_index=False, routing="d8", algorithm="iterative", ...)` | `g.compute_hand(fdir, dem, mask, opts)` | `HandOptions.default()` |
| `g.stream_order(fdir, mask, routing="d8", algorithm="iterative", ...)` | `g.stream_order(fdir, mask, opts)` | `StreamOrderOptions.default()` |
| `g.extract_river_network(fdir, mask, ...)` | `g.extract_river_network(fdir, mask, opts)` | `RiverNetworkOptions.default()`; returns `FeatureCollection` with `.to_json()` |
| `g.extract_profiles(fdir, mask, ...)` | `g.extract_profiles(fdir, mask, opts)` | `ProfilesOptions.default()` (`include_endpoint = true`); returns `ProfilesResult` with `.to_json()` |
| `g.distance_to_outlet(x, y, fdir, weights=None, method="shortest", xytype="coordinate", routing="d8", algorithm="iterative", ...)` | `g.distance_to_outlet(x, y, fdir, opts)` | `DistanceToOutletOptions.default()`: `nodata_out NaN`, `method "shortest"`, `xytype .Coordinate`, `snap "corner"` |
| `g.distance_to_ridge(fdir, weights=None, routing="d8", algorithm="iterative", ...)` | `g.distance_to_ridge(fdir, opts)` | `DistanceToRidgeOptions.default()` |
| `g.cell_dh(dem, fdir, ...)` | `g.cell_dh(dem, fdir, opts)` | `CellDhOptions.default()` |
| `g.cell_distances(fdir, ...)` | `g.cell_distances(fdir, opts)` | `CellDistancesOptions.default()` |
| `g.cell_slopes(dem, fdir, ...)` | `g.cell_slopes(dem, fdir, opts)` | `CellSlopesOptions.default()` |

MFD flow direction returns a `Raster` with `bands == 8`; all MFD-aware operations
accept that raster directly (the host CLI's `load_fdir_input` preserves all bands when
loading a multi-band TIFF).

## Vector helpers

| pysheds | bloodsheds | Options |
|---|---|---|
| `g.polygonize(data=None, mask=None, connectivity=4, transform=..., ...)` | `g.polygonize(Option<Raster>, opts)` | `PolygonizeOptions.default()`: `mask None`, `connectivity 4`, `transform None`, `view` |
| `g.rasterize(shapes, ...)` | `g.rasterize(shapes, opts)` | `RasterizeOptions.default()`: `out_shape None`, `fill 0.0`, `transform None`, `all_touched false`, `default_value 1.0`, `dtype None`, `mask None`, `crs None` |
| `g.snap_to_mask(mask, xy, snap="corner", return_dist=False, ...)` | `g.snap_to_mask(mask, xy, opts)` | Returns `SnapResult`; `.to_json()` via `snap_result_to_json` |
| `g.pop_rim(data, nodata)` / `replace_rim` | `g.pop_rim(data, nodata)` / `g.replace_rim(data, rim)` | Also `pop_rim_raster` / `replace_rim_raster` |

## I/O

| pysheds | bloodsheds | Notes |
|---|---|---|
| `io.read_ascii(path, ...)` | `read_ascii_text(text, ReadAsciiOptions)` | `ReadAsciiOptions.default()`: `skiprows 6`, `crs EPSG:4326`, `xll/yll "lower"`, `dtype F64`, `delimiter ""`, `comments "#"`, `mask None` |
| `io.to_ascii(data, path, ...)` | `to_ascii_text(data, Option<ViewFinder>, WriteAsciiOptions)` | `WriteAsciiOptions.default()` mirrors pysheds output kwargs |
| `io.read_raster(path, band=1, window=..., ...)` | `read_raster_bytes(bytes, ReadRasterOptions)` | Supports band selection, window + `window_crs`, geometry mask, nodata override |
| `io.to_raster(data, path, ...)` | `to_raster_bytes(data, Option<ViewFinder>, WriteRasterOptions)` | Tiled classic GeoTIFF; `compress ""/"none"/"lzw"/"deflate"`, `blockxsize/blockysize`, dtype/nodata/affine/shape/crs/mask overrides |
| `Grid.read_raster(path, ...)` | `g.read_raster(bytes, opts)` | |
| `Grid.to_raster(data, path, ...)` | `g.to_raster(data, opts)` | Returns `Vec<u8>` |
| `bloodsheds.io` convenience | `bloodsheds.io.read_ascii`, `to_ascii`, `read_raster`, `to_raster` | Byte/text wrappers |
| JSON/GeoJSON | `FeatureCollection.to_json()`, `ProfilesResult.to_json()`, `polygonize_to_json`, `raster_info_json`, `snap_result_to_json` | Compact deterministic output |

## CRS and projection

| pysheds | bloodsheds |
|---|---|
| `projection.init()` | `projection.init()` / `crs.init()` → EPSG:4326 |
| `projection.to_proj(crs)` | `projection.to_proj(crs)` / `crs.to_proj` |
| `projection.is_geographic(crs)` | `projection.is_geographic(crs)` / `crs.is_geographic` |
| `projection.transform(src, dst, x, y, always_xy=True)` | `projection.transform(src, dst, x, y, always_xy)` / `crs.transform` |
| `projection.transform_point(...)` | `projection.transform_point(...)` / `crs.transform_point` |
| `projection.Transformer` | `crs.Transformer.new(src, dst, always_xy)`, `.transform(x, y)` |
| `projection.cache_clear()`, `cache_size()` | `projection.cache_clear()`, `cache_size()` |

Supported CRSs: EPSG:4326, 4269, 3857, 32601–32660, 32701–32760, 3083, 5070, 3089.
Unsupported CRSs return `ShedError.Unsupported` at transform time.

## CLI reference

Run `bloodsheds-cli <command> ...`. Positional arguments are listed below; flags may be
`--name value` or `--name=value`. Boolean flags take no value. Numeric arguments may
start with `-` (e.g. `-97.3,32.7`).

| Command | Positional arguments | Key flags |
|---|---|---|
| `info` | `<input>` | `--band`, `--crs`, `--window`, `--window-crs` |
| `flowdir` | `<input> <output>` | `--routing`, `--flats`, `--pits`, `--nodata-out`, `--dirmap`, `--interpolation` |
| `fill-depressions` | `<input> <output>` | `--nodata-out` |
| `fill-pits` | `<input> <output>` | `--nodata-out` |
| `resolve-flats` | `<input> <output>` | `--nodata-out`, `--eps`, `--max-iter` |
| `detect-pits` / `detect-depressions` / `detect-flats` | `<input> <output>` | |
| `accumulation` | `<fdir> <output>` | `--routing`, `--algorithm`, `--weights`, `--efficiency`, `--cycle-size`, `--dirmap` |
| `catchment` | `<fdir> <output>` | `--x`, `--y`, `--xytype`, `--routing`, `--snap`, `--pour-value`, `--algorithm` |
| `hand` | `<fdir> <dem> <mask> <output>` | `--routing`, `--return-index`, `--algorithm`, `--nodata-out` |
| `stream-order` | `<fdir> <mask> <output>` | `--routing`, `--algorithm` |
| `extract-river-network` | `<fdir> <mask> <output.geojson>` | `--routing` |
| `extract-profiles` | `<fdir> <mask> <output.json>` | `--no-endpoint`, `--routing` |
| `distance-to-outlet` | `<fdir> <output>` | `--x`, `--y`, `--weights`, `--method`, `--xytype`, `--routing`, `--algorithm` |
| `distance-to-ridge` | `<fdir> <output>` | `--weights`, `--routing`, `--algorithm`, `--cycle-size` |
| `cell-dh` / `cell-slopes` | `<dem> <fdir> <output>` | `--routing`, `--nodata-out` |
| `cell-distances` | `<fdir> <output>` | `--routing`, `--nodata-out` |
| `snap` | `<mask> <x,y> <output.json>` | `--snap`, `--return-dist` |
| `view` | `<input> <output>` | `--interpolation`, `--pad`, `--affine`, `--shape`, `--crs`, `--nodata`, `--dtype` |
| `to-crs` | `<input> <output>` | `--crs EPSG:xxxx`, `--interpolation` |
| `polygonize` | `<input> <output.geojson>` | `--connectivity 4|8`, `--values` |

All raster commands accept output flags `--blockxsize`, `--blockysize`, `--compress`,
`--dtype`, `--nodata`, `--interpolation`; input flags `--band`, `--crs`, `--window`,
`--window-crs`. Extension `.asc` selects ASCII output; otherwise GeoTIFF.

## Python integration

This release does not ship a Python package, wheel, or in-process binding. The core
is pure Blood with `caps: []`; the supported Python-facing surface is the native CLI.

**What works today:** Python calls `bloodsheds-cli` via `subprocess`, exchanging
GeoTIFF/ASCII rasters and JSON/GeoJSON metadata. Example sketch:

```python
import json, subprocess, tempfile
import rasterio
import numpy as np

def run_bloodsheds(cmd, *args):
    proc = subprocess.run(["bloodsheds-cli", cmd, *map(str, args)],
                          capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip())
    return proc.stdout

# DEM -> flow direction in a temp file, read back into a NumPy array.
with tempfile.TemporaryDirectory() as td:
    fdir_path = f"{td}/fdir.tif"
    run_bloodsheds("flowdir", "dem.tif", fdir_path, "--routing", "d8")
    with rasterio.open(fdir_path) as ds:
        fdir = ds.read(1)
```

Tradeoffs: process startup and file I/O per call (measured ~12 ms on the fixture and
~83 ms on the 1024² benchmark for D8 flow direction, including TIFF encode/decode);
temporary files instead of zero-copy NumPy arrays; exit-code/stderr error handling;
and no Python objects mirroring `Grid`/`Raster`. Large batches can parallelize across
processes and avoid the GIL.

**Not implemented in 0.1.0:**

- Optional Python wrapper package (outside the pure-Blood core) that manages temp
  files, converts NumPy/rasterio arrays, and raises structured exceptions.
- Native `cdylib` build of the `bs_*` C ABI for `ctypes`/`cffi` direct NumPy buffer
  access. The existing `bs_*` package targets `wasm32`; a native build would need a
  separate package and tests.
- WASM loading from Python (e.g. `wasmtime-py`), which would require reimplementing
  the allocation/retry logic in `wasm/bloodsheds.js`.

Licensing note: GPL-3.0-or-later applies to any distributed Python wrapper plus
`bloodsheds` binary/library, matching pysheds' own license.

## WASM ABI

All functions take input buffers as `(ptr, len)` pairs (the JS glue passes `Uint8Array`
copies) and an output buffer `(ptr, len)`. They return the number of output bytes written
or a negative status. Status codes: `-1` invalid/unparseable input, `-2` output buffer
too small, `-3` invalid option, `-4` unsupported request (MFD accumulation/catchment,
unknown routing/algorithm/CRS), `-5` computation failed.

| Export | Signature (logical) | Output |
|---|---|---|
| `bs_abi_version` | `() -> u32` | `1` |
| `bs_info_json` | `(input, out)` | JSON metadata |
| `bs_flowdir` | `(input, routing: 0=D8,1=Dinf,2=MFD, out)` | GeoTIFF bytes (MFD is 8-band) |
| `bs_fill_depressions` / `bs_fill_pits` | `(input, out)` | GeoTIFF bytes |
| `bs_resolve_flats` | `(input, eps, max_iter, out)` | GeoTIFF bytes |
| `bs_accumulation` | `(input, routing, algorithm: 0=iter,1=recur, cycle_size, out)` | GeoTIFF bytes; MFD returns `-4` |
| `bs_catchment` | `(input, x, y, routing, xytype: 0=coord,1=index,2=label, algorithm, out)` | GeoTIFF bytes; MFD returns `-4` |
| `bs_hand` | `(fdir, dem, mask, routing, return_index, out)` | GeoTIFF bytes |
| `bs_stream_order` | `(fdir, mask, algorithm, out)` | GeoTIFF bytes |
| `bs_extract_river_network` | `(fdir, mask, out)` | GeoJSON UTF-8 |
| `bs_distance_to_outlet` | `(input, x, y, routing, algorithm, out)` | GeoTIFF bytes |
| `bs_distance_to_ridge` | `(input, routing, algorithm, out)` | GeoTIFF bytes |
| `bs_cell_dh` | `(dem, fdir, routing, out)` | GeoTIFF bytes |
| `bs_cell_distances` | `(input, routing, out)` | GeoTIFF bytes |
| `bs_cell_slopes` | `(dem, fdir, routing, out)` | GeoTIFF bytes |
| `bs_to_crs` | `(input, epsg, interpolation: 0=nearest,1=linear, out)` | GeoTIFF bytes |

Memory helpers `blood_alloc(size, align)` / `blood_free(ptr, size)` are exported by the
Blood runtime and wrapped by `wasm/bloodsheds.js`; callers normally use the JS API:

```js
const { create } = require('./wasm/bloodsheds.js');
const bs = await create(fs.readFileSync('wasm/bloodsheds.wasm'));
const info = JSON.parse(bs.infoJson(demBytes));
const fdir = bs.flowdir(demBytes, 0); // 0=D8, 1=Dinf, 2=MFD
const acc = bs.accumulation(fdir, 0, 0, 1);
```
