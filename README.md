# bloodsheds

A complete, pure-Blood port of the active raster-hydrology core of
[pysheds](https://github.com/mdbartos/pysheds), pinned to upstream commit
`06544cd0570226a2ecfc5942818bf52665d8928d` (pysheds 0.4.x, GPL-3.0-or-later).

- **Pure Blood core** (`caps: []`, no FFI, no C libraries): no Python, NumPy, Numba,
  SciPy, GDAL, PROJ, rasterio or pyproj at runtime.
- **Full functional and behavioral parity** with pysheds' active modules (`sgrid`,
  `_sgrid`, `sview`, `_sview`, `io`, `projection`) for DEM conditioning, D8 / D∞ / MFD
  flow routing, accumulation, catchments, HAND, stream order, river networks and
  profiles, distances, cell metrics, raster/ASCII/GeoTIFF/COG I/O, polygonize,
  reprojection, snapping and CRS handling.
- **Native CLI** (`bloodsheds-cli`) and **zero-import WebAssembly** adapter
  (`bloodsheds-wasm`), both thin hosts over the same core.
- **GPL-3.0-or-later**, with upstream attribution in [NOTICE](NOTICE) and
  [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

> Status: `0.1.0` review build. Nothing has been committed, pushed, tagged or
> published; see [CHANGELOG.md](CHANGELOG.md) and [AGENTS.md](AGENTS.md).

## Repository layout

| Path | Purpose |
|---|---|
| `*.blood` (root) | Pure-Blood `bloodsheds` package: hydrology kernels, CRS/projection, raster/ASCII/GeoTIFF/COG/JPEG/LZW codecs, JSON output, polygonize, tests |
| `host/` | `bloodsheds-cli` native CLI (`caps: [.Fs, .Stdio, .Env]`) |
| `wasm/` | `bloodsheds-wasm` zero-import WASM adapter (`caps: []`, `ffi: Ffi { symbols: ["bs_*"] }`), JS glue, Node smoke test |
| `examples/` | Runnable core example test and CLI walkthrough |
| `demo/` | Dependency-free browser demo over the WASM build |
| `fixtures/upstream/` | Pinned pysheds test data (`dem.tif`, `roi.tif`, `dir.asc`, `cogeo.tiff`) and upstream license |
| `fixtures/golden/parity.json` | Compact deterministic golden oracle (78 cases) for offline parity tests |
| `tools/parity/` | Oracle generator (`generate_oracle.py`), differential CLI comparator (`compare.py`), saved `report.json` |
| `tools/bench/` | Reproducible CLI/pysheds/WASM benchmark and saved `results.json` |
| `docs/` | API mapping, parity policy, architecture, benchmarks, OpenGeos positioning |
| `LICENSE`, `NOTICE`, `THIRD_PARTY_NOTICES.md` | GPL-3.0-or-later and upstream notices |

## Quick start

Requirements: Blood `0.0.19` (Linux x86-64/macOS arm64), Clang 16+ and `wasm-ld` for
WASM builds, Node.js 18+ for the WASM smoke test, Python 3.10+ only for the optional
differential oracle tools.

```sh
# Typecheck, tests, lints (offline after `blood pkg fetch`)
blood pkg fetch
blood check
blood test .
blood lint bloodsheds
blood lint bloodsheds-cli
blood lint bloodsheds-wasm

# Native CLI
blood build bloodsheds_cli.main -o target/bloodsheds-cli
target/bloodsheds-cli info fixtures/upstream/dem.tif
target/bloodsheds-cli flowdir fixtures/upstream/dem.tif out.tif --routing d8
target/bloodsheds-cli accumulation out.tif acc.tif --routing d8

# Zero-import WASM + Node smoke test
blood build wasm --target wasm32-unknown-unknown --emit cdylib -o wasm/bloodsheds.wasm
node wasm/smoke.js

# Examples and browser demo
BLOODSHEDS_CLI=target/bloodsheds-cli ./examples/cli_demo.sh
./demo/run_demo.sh 8080   # open http://127.0.0.1:8080/demo/index.html
```

`tools/verify_all.sh` runs the complete verification matrix (checks, tests, lints,
CLI build, WASM import check, Node smoke, CLI demo, optional oracle parity, and
benchmark).

## Scope and parity

Ported pysheds surface (all active code, no deprecated APIs):

- **Grid and views**: `Grid`, `ViewFinder`, `Raster`, `Affine`, `Crs`, `Dtype`,
  `View`, `ViewOptions`, `Interpolation`, `Metadata`, `Routing`; nearest/linear
  resampling, masking, clipping, trimming, snapping, `to_crs`, bbox/extent/coords.
- **DEM conditioning**: `detect_pits`, `fill_pits`, `detect_depressions`,
  `fill_depressions`, `detect_flats`, `resolve_flats`, plus deprecated-parity
  `fill_depressions` in-place quirk handling.
- **Flow routing**: `flowdir` for `d8`, `dinf` (with cycle fixing) and `mfd` (8-band
  flow fractions), custom `dirmap`, flats/pits markers, nodata propagation.
- **Accumulation and catchments**: `accumulation` (iterative and recursive) for D8,
  D∞ and MFD with weights and efficiency rasters; `catchment` by coordinate, index or
  label with coordinate snapping and all three routings.
- **Terrain analysis**: `compute_hand` (with `return_index`), `stream_order`
  (Strahler, iterative/recursive), `extract_river_network`, `extract_profiles`,
  `distance_to_outlet`, `distance_to_ridge`, `cell_dh`, `cell_distances`,
  `cell_slopes`.
- **Vector helpers**: `polygonize` (4/8 connectivity, values), `rasterize`, `snap_to_mask`.
- **I/O**: ASCII grid read/write; classic TIFF and Cloud Optimized GeoTIFF read
  (strips/tiles; none, LZW, Deflate, PackBits, baseline JPEG; predictor 1/2;
  chunky/planar; multiple bands); tiled GeoTIFF write (none/LZW/Deflate, single- and
  multi-band); JSON/GeoJSON serializers for polygons, river networks and profiles.
- **CRS/projection**: EPSG:4326, 4269, 3857, WGS 84 UTM 32601–32660 / 32701–32760,
  NAD83 Albers 3083/5070, NAD83 LCC 3089; `Transformer`, `transform`,
  `transform_point`, authority axis order, cache controls, typed `Unsupported` for
  other CRSs.

### Differential parity results

The saved reports are in `tools/parity/report.json` and `fixtures/golden/parity.json`.

| Check | Result |
|---|---|
| Differential CLI vs pinned pysheds oracle (`compare.py`) | **56 / 56 cases pass (100%)** |
| Offline golden oracle (`parity_tests.blood`) | **78 cases**, 4 tests pass |
| Ported upstream test suite (`upstream_tests.blood`) | **36 test functions** (40 collected incl. bbox params), all pass |
| Property tests (`property_tests.blood`) | 6 pass |
| Core/IO/CLI/example tests | 14 pass |
| **Workspace test total** | **60 tests pass** |

Comparison policy:

- Integer, boolean, marker and routing-code arrays: **exact**.
- Float64 arrays: NaN-aware absolute tolerance `1e-9` (slopes `1e-8`); observed maxima
  are `0` for D8/MFD, `≤ 8.9e-16` for D∞ flow directions, `0` for accumulation and
  HAND, and `0` for reprojected arrays.
- `extract_river_network` / `extract_profiles`: feature/vertex counts and coordinates
  match within `1e-9` (GeoJSON coordinates rounded to 6 decimals like pysheds'
  `geojson.LineString`); profiles/connections JSON matches structurally.
- `to_crs` EPSG:3083: raster values exact, output bbox within 2 projected cells, CRS
  tag verified; point projections match pyproj within `1e-5` m (`1e-3` m between
  projected systems).
- One intentional upstream quirk is preserved: `detect_depressions` returns an
  all-false raster because upstream's fill routine mutates its input in place. Blood's
  `fill_depressions` is non-mutating and returns the filled raster; see
  [docs/PARITY.md](docs/PARITY.md).

## Python → Blood API mapping

See [docs/API.md](docs/API.md) for the complete table. Highlights:

| pysheds (Python) | bloodsheds (Blood) |
|---|---|
| `Grid.from_raster(path)` / `g.read_raster(path)` | host reads bytes; `Grid.from_raster_bytes(bytes, opts)` / `g.read_raster(bytes, opts)` |
| `Grid.from_ascii(path)` / `g.read_ascii(path)` | `Grid.from_ascii(text, opts)` / `g.read_ascii(text, opts)` |
| `g.flowdir(dem, routing="d8")` | `g.flowdir(dem, FlowDirOptions { routing: .D8, .. })` (use `FlowDirOptions.default()`) |
| `g.accumulation(fdir, routing="dinf")` | `g.accumulation(fdir, AccumulationOptions.default())` with `routing = .Dinf` |
| `g.catchment(x, y, fdir, xytype="coordinate")` | `g.catchment(x, y, fdir, CatchmentOptions.default())` |
| `g.to_raster(data, path)` | host writes bytes; `g.to_raster(data, opts)` returns `Vec<u8>` |
| `ViewFinder.affine` (attribute) | `vf.affine` (field) / `raster.affine()` (method) |
| `raster.copy()` | `raster.clone()`; `vf.copy_vf()` (`copy` is reserved in Blood) |
| `Raster` float/int/bool arrays | `Raster { data: Vec<f64>, dtype: Dtype, bands: u64, vf: ViewFinder, metadata }` |
| MFD `MultiRaster` shape `(8, rows, cols)` | `Raster` with `bands == 8`; `Raster.shape()` returns `[8, rows, cols]` |
| `projection.transform_point(...)` | `bloodsheds.projection.transform_point(...)` (or `crs.*`) |
| `g.snap_to_mask(mask, xy, return_dist=True)` | `g.snap_to_mask(mask, xy, opts)` returning `SnapResult` |

Core functions take text/bytes (`read_ascii_text`, `read_raster_bytes`,
`to_raster_bytes`, `to_ascii_text`); filesystem access stays in `host/` and the
optional `bloodsheds.io` convenience namespace (`read_ascii`, `to_ascii`,
`read_raster`, `to_raster`) forwards bytes/text.

## CLI

`bloodsheds-cli` commands:

```
info                    flowdir                 fill-depressions
fill-pits               resolve-flats           detect-pits
detect-depressions      detect-flats            accumulation
catchment               hand                    stream-order
extract-river-network   extract-profiles        distance-to-outlet
distance-to-ridge       cell-dh                 cell-distances
cell-slopes             snap                    view
to-crs                  polygonize
```

Common options: `--band`, `--crs`, `--window xmin,ymin,xmax,ymax`, `--window-crs`,
`--routing d8|dinf|mfd`, `--algorithm iterative|recursive`, `--dirmap`, `--flats`,
`--pits`, `--nodata-out`, `--cycle-size`, `--method`, `--xytype`, `--snap`, `--x`,
`--y`, `--pour-value`, `--weights`, `--efficiency`, `--eps`, `--max-iter`,
`--blockxsize`, `--blockysize`, `--compress none|lzw|deflate`, `--dtype`, `--nodata`,
`--interpolation nearest|linear`, `--pad`, `--affine`, `--shape`, `--connectivity`,
`--mask-threshold`, `--return-index`, `--return-dist`, `--no-endpoint`, `--values`.
Output format is chosen by extension (`.asc` for ASCII, otherwise GeoTIFF; JSON or
GeoJSON for network/profiles/snap/polygonize/info). MFD flow direction writes an
8-band chunky GeoTIFF and is read back automatically as an 8-band raster.

## WASM adapter

`wasm/bloodsheds.wasm` is built from the nested `bloodsheds-wasm` package with
`caps: []` and zero imports; `wasm/bloodsheds.js` verifies
`WebAssembly.Module.imports(...).length === 0` at load time. Exports use a small C ABI
with caller-owned input/output buffers:

- `bs_abi_version() -> u32` (currently `1`)
- `bs_info_json(input, out) -> i32`
- `bs_flowdir(input, routing, out)`, `bs_fill_depressions`, `bs_fill_pits`,
  `bs_resolve_flats(input, eps, max_iter, out)`
- `bs_accumulation(input, routing, algorithm, cycle_size, out)`
- `bs_catchment(input, x, y, routing, xytype, algorithm, out)`
- `bs_hand(fdir, dem, mask, routing, return_index, out)`,
  `bs_stream_order(fdir, mask, algorithm, out)`,
  `bs_extract_river_network(fdir, mask, out)`
- `bs_distance_to_outlet(input, x, y, routing, algorithm, out)`,
  `bs_distance_to_ridge(input, routing, algorithm, out)`
- `bs_cell_dh(dem, fdir, routing, out)`, `bs_cell_distances(input, routing, out)`,
  `bs_cell_slopes(dem, fdir, routing, out)`
- `bs_to_crs(input, epsg, interpolation, out)`

Return value is the output byte count or a negative status (`-1` bad input, `-2`
buffer too small, `-3` bad option, `-4` unsupported request, `-5` computation
failed). `wasm/bloodsheds.js` handles allocation, buffer growth, UTF-8 decoding and
error reporting. Known adapter gaps: MFD accumulation/catchment return `-4` (use the
core or CLI); inputs are single-band GeoTIFF/COG; ASCII I/O and polygonize are core
only. See [docs/API.md](docs/API.md#wasm-abi).

## Calling from Python

The core is deliberately Python-free, and **no Python package or in-process binding is
included in this release**. Scripts that need to call `bloodsheds` from Python
currently have one supported path:

- **CLI bridge (works today):** write inputs as GeoTIFF/ASCII (or pass `--window`,
  `--band`, etc.), invoke `bloodsheds-cli` with `subprocess.run`, and read the
  output GeoTIFF/ASCII/JSON back (for example with `rasterio`, `numpy`, or `json`).
  This preserves the pure-Blood core and is simple to wrap in a small helper, but
  every call pays process startup and file I/O (about 12 ms on the small fixture and
  80 ms on the 1024² benchmark for flow direction), uses temporary files rather than
  in-memory arrays, and reports failures as exit code + stderr text.

Not yet implemented, but possible without adding Python dependencies to the core:

- **Optional Python wrapper** around the CLI for temporary files, structured errors
  and NumPy/rasterio conversion. This would live outside the pure-Blood package.
- **Native shared library** built from the same `bs_*` C ABI as the WASM adapter and
  loaded with `ctypes`/`cffi`, passing NumPy buffers directly without subprocess or
  file overhead. The current `wasm/` package is only built/tested for `wasm32`; a
  native `cdylib` build would need its own package and tests.
- **WASM from Python** (e.g. `wasmtime-py`) is technically possible but not turnkey:
  callers would need to replicate the buffer allocation/growth logic in
  `wasm/bloodsheds.js`.

So for Python-heavy GIS pipelines, treat this release as a verified CLI/WASM kernel
rather than a drop-in replacement for `import pysheds`. GPL-3.0-or-later obligations
and attribution apply if a wrapper plus binary is distributed, the same as with
pysheds itself.

## Known gaps and differences

- **Python integration**: no Python package, wheel, or in-process binding; see
  [Calling from Python](#calling-from-python). CLI subprocess calls and file-based
  interchange work today; in-memory NumPy handoff would require the optional wrapper
  or native shared library described above.
- **CRS coverage**: the pure-Blood projection implements the CRSs listed above rather
  than all of PROJ. Unknown CRSs fail with typed `ShedError.Unsupported`; there is no
  runtime PROJ/GDAL fallback.
- **GeoTIFF**: classic TIFF and COG reading is implemented; BigTIFF, tiled Float16,
  compression schemes other than none/LZW/Deflate/PackBits/JPEG, and predictor 3 are
  not implemented. Writing supports tiled classic GeoTIFF with none/LZW/Deflate,
  single- and multi-band chunky layout.
- **JPEG**: baseline JPEG decoding reproduces libjpeg ISLOW IDCT, h2v2 fancy
  upsampling and fixed-point YCbCr→RGB exactly for the upstream `cogeo.tiff`; exotic
  JPEG features (progressive, arithmetic coding, CMYK) are unsupported.
- **WASM adapter**: MFD accumulation/catchment and polygonize/ASCII are not exposed;
  the core package and CLI cover them.
- **Python packaging**: there is no `pip`-installable package or Python binding in
  this release. The supported Python integration is subprocess calls to the CLI plus
  file/JSON interchange; see [Calling from Python](#calling-from-python). An optional
  Python wrapper or native `cdylib` sharing the `bs_*` ABI are natural follow-ups but
  are not part of 0.1.0.
- **Preserved pysheds quirks**: `detect_depressions` all-false behavior and the MFD
  flatten stale-offset carry are intentionally matched for parity; see
  [docs/PARITY.md](docs/PARITY.md).
- **Large grids**: the core stores values as `Vec<f64>` and builds full 2D masks;
  memory use is higher than pysheds' dtype-specific NumPy arrays for very large
  rasters. No out-of-core streaming reader/writer is implemented.
- **Performance**: see [docs/BENCHMARKS.md](docs/BENCHMARKS.md). The CLI is competitive
  with pysheds on fixture-sized data and slower than warmed Numba on 1024² kernels;
  Numba JIT startup and Python packaging costs are absent.

## OpenGeos positioning

OpenGeos (in this workspace, the integration stack around RustGIS, GeoLibre, terrio,
static COG/PMTiles delivery and offline field packs) focuses on geodata catalogs,
map production and browser delivery. `bloodsheds` is a complementary, narrow
hydrology kernel: a pure-Blood, dependency-free, WASM-capable implementation of
pysheds' raster algorithms with exact behavioral parity. It can supply offline DEM
conditioning, flow routing, accumulation, HAND and stream networks to OpenGeos-style
pipelines or field packs without Python, GDAL or PROJ runtimes, and its zero-import
WASM build can run in sandboxed browser/plugin environments. It does not replace
OpenGeos catalog/provenance, tiling or map-delivery services.

## Benchmarks

See [docs/BENCHMARKS.md](docs/BENCHMARKS.md) for the methodology and full table.
Highlights (median of 3 runs, seconds; CLI includes TIFF decode/encode; pysheds is
in-memory after Numba JIT warmup):

| Workload | bloodsheds CLI | pysheds + Numba | bloodsheds WASM (Node) |
|---|---:|---:|---:|
| fixture DEM (359×367) flowdir D8 | 0.013 | 0.005 | 0.029 |
| fixture DEM resolve_flats | 0.014 | 0.059 | 0.038 |
| 1024² DEM flowdir D8 | 0.083 | 0.012 | 0.360 |
| 1024² DEM resolve_flats | 0.062 | 0.078 | 0.296 |
| 1024² DEM flowdir D∞ | 0.356 | 0.075 | — |
| 1024² DEM flowdir MFD | 0.479 | 0.048 | — |
| 1024² DEM accumulation D8 | 0.087 | 0.041 | — |

Artifact sizes: native CLI ~970 KB, zero-import WASM ~603 KB (raw, before gzip),
core package sources ~13k lines including tests.

## License and attribution

`bloodsheds` is licensed under **GPL-3.0-or-later**, matching pysheds. Portions are
derived from pysheds (Copyright © 2016 Matt Bartos and contributors) and use its test
fixtures; see [NOTICE](NOTICE), [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and
`fixtures/upstream/LICENSE.pysheds`. The upstream checkout was used only as a
behavioral oracle and is not vendored into the core.
