# Architecture

`bloodsheds` separates a pure algorithmic core from thin host adapters so the same
code runs natively and as a zero-import WebAssembly module.

```text
                    bloodsheds core package (caps: [])
       ┌──────────────────────────────────────────────────────────────┐
       │ types, crs, projection, view, grid                          │
       │ hydro_common, hydro_dem, hydro_accum, hydro_terrain         │
       │ io_ascii, io_raster, geotiff, jpeg, lzw, io                 │
       │ polygonize, json_out, fmt                                   │
       └───────────────┬───────────────────────────────┬──────────────┘
                       │                               │
          host/ (caps Fs/Stdio/Env)          wasm/ (caps: [], ffi bs_*)
          bloodsheds-cli                      bloodsheds-wasm + JS glue
          file paths, args, stdout            caller buffers, status codes
```

## Core modules

| File | Responsibility |
|---|---|
| `types.blood` | `ShedError`, `Dtype`, `Affine`, `Crs`, `Routing`, `Metadata`, `ViewFinder`, `ViewOptions`, `Raster`, geometry/feature types, FNV-1a hash helper |
| `crs.blood` | Pure-Blood projections: geographic 4326/4269, Web Mercator 3857, UTM north/south via Karney n⁶ series, NAD83 Albers 3083/5070, LCC 3089, `Transformer`, transform cache |
| `projection.blood` | pysheds `projection` facade over `crs` |
| `view.blood` | `View.affine_transform`, `nearest_cell`, axes, nearest/linear resampling, masking/clipping/trimming, `snap_to_mask`, `Raster.to_crs` |
| `grid.blood` | `Grid`, defaults, attribute accessors, view clipping, ASCII/raster I/O methods |
| `hydro_common.blood` | Option structs, input/output handlers, dirmap flattening, MFD flattening, D∞ angle-to-direction mapping, cycle fixing, bincount helpers |
| `hydro_dem.blood` | `flowdir` (D8/D∞/MFD), pit/depression/flat detection and filling, `resolve_flats` |
| `hydro_accum.blood` | `catchment`, `accumulation` (D8/D∞/MFD, weights/efficiency, iterative/recursive), `distance_to_outlet`, `distance_to_ridge` |
| `hydro_terrain.blood` | `compute_hand`, `stream_order`, `extract_profiles`, `extract_river_network`, `cell_dh`, `cell_distances`, `cell_slopes` |
| `io_ascii.blood` | ESRI ASCII grid reader/writer with pysheds header/format semantics |
| `geotiff.blood` | Classic TIFF/COG header parser, strip/tile decoding (none, LZW, Deflate, PackBits, JPEG), predictors 1/2, chunky/planar bands, tiled single/multi-band writer |
| `jpeg.blood` | Baseline JPEG decoder matching libjpeg ISLOW/fancy upsampling/fixed-point YCbCr |
| `lzw.blood` | TIFF LZW encoder/decoder with MSB packing and early-change width rules |
| `io_raster.blood` | `ReadRasterOptions`/`WriteRasterOptions`, window/mask reads, output view/format handling |
| `io.blood` | Convenience `read_ascii`/`to_ascii`/`read_raster`/`to_raster` namespace |
| `polygonize.blood` | Boundary tracing polygonize, rasterize, snap helpers, rim pop/replace |
| `json_out.blood` | Deterministic JSON/GeoJSON serializers and `raster_info_json` |
| `fmt.blood` | Float/int parsing and formatting shared by ASCII, JSON and CLI |

## Representation choices

- **Uniform numeric storage.** `Raster.data` is always `Vec<f64>` plus a `Dtype` tag.
  This simplifies the pure-Blood kernels (no dtype generic specialization) and keeps
  casting rules centralized in `cast_value`/`min_scalar_type`. I/O encodes the dtype
  back to the requested on-disk format.
- **MFD as an 8-band Raster.** pysheds uses a `MultiRaster`; Blood represents it as a
  `Raster` with `bands = 8` and a 2-D `ViewFinder` mask, laid out band-major
  (`data[band * rows * cols + row * cols + col]`). `Raster.shape()` returns
  `[8, rows, cols]` to match upstream shape reporting. The CLI's `load_fdir_input`
  detects multi-band TIFFs and decodes all bands so MFD flow direction files round-trip.
- **Option structs.** Every pysheds operation with keyword arguments gets an options
  struct with a `.default()` constructor. This keeps signatures stable and mirrors
  upstream defaults explicitly; callers mutate fields after constructing defaults.
- **Capabilities.** The core declares `caps: []`; it cannot touch the filesystem,
  environment, clock or network. Hosts decode files to bytes/text and pass values in.
  Tests declare `test_caps: [.Fs, .Env]` and use `provide { std.sys.Host }` or
  `SystemFs` to read fixtures.
- **Errors.** Public fallible functions return `fails { ShedError }`; malformed TIFF,
  ASCII, JSON, unsupported CRS/compression and invalid arguments become typed errors
  rather than traps. Tests include malformed-input checks.
- **No mutable global state** except the projection transform cache in `crs.blood`
  (`cache_clear`/`cache_size` are exposed like pysheds).

## Host adapters

- **CLI (`host/`)**: `util.blood` implements flag parsing (`--name value` and
  `--name=value`), numeric/enum/CRS flags, file read/write, ASCII/GeoTIFF loading and
  multi-band flow-direction loading, and output option construction. `main.blood`
  dispatches 23 commands and maps `ShedError` to `CliError` with exit code 1.
- **WASM (`wasm/`)**: `exports.blood` exports `bs_*` functions with `@export`, using
  caller-owned buffers and negative status codes. It is the only package with `ffi`;
  the core remains FFI-free. `bloodsheds.js` is a dependency-free loader that enforces
  zero imports, allocates/frees buffers through `blood_alloc`/`blood_free`, retries on
  `-2`, and decodes UTF-8. `smoke.js` verifies ABI version, DEM info, D8/D∞/MFD flow
  direction, accumulation, fill, reprojection and malformed-input rejection in Node.

## Python integration

No Python package or in-process binding is included in this release. Python callers
use the CLI host through `subprocess` and exchange GeoTIFF/ASCII/JSON files. The core
remains pure Blood with no Python runtime dependency.

Future adapters can stay outside the core: a small Python wrapper around the CLI for
temp-file/NumPy conversion, or a native `cdylib` built from the `bs_*` C ABI and
loaded with `ctypes`/`cffi`. The current `wasm/` package is built and tested only for
`wasm32`; a native library target would need its own package, tests and documentation.
See `README.md` and `docs/API.md` for examples and tradeoffs.

## Binary formats

- **GeoTIFF writer**: classic little-endian TIFF, tiled layout, chunky interleaving for
  multi-band (`SamplesPerPixel = bands`, `BitsPerSample`/`SampleFormat` arrays,
  photometric RGB for 3 bands else min-is-black), GeoTIFF tags (ModelPixelScale,
  ModelTiepoint, GeoKeyDirectory, GeoAsciiParams) and GDAL_NODATA. Compression is
  none (1), LZW (5) or Deflate (8) per tile.
- **GeoTIFF/COG reader**: supports classic TIFF (little/big endian), strips and tiles,
  multiple bands in chunky or planar configuration, bit depths 8/16/32/64, signed and
  unsigned integers, float32/float64, compression none/LZW/Deflate/PackBits/JPEG,
  predictor 1/2, horizontal differencing, and GeoTIFF CRS/transform/nodata tags.
- **LZW**: MSB-first bit packing, CLEAR/EOI codes, TIFF early-change code-width
  transitions (decoder switches at `2^width - 1`; encoder accounts for its one-code
  lead by switching at `2^width`), dictionary reset at 4096 codes.
- **JPEG**: baseline DCT with libjpeg ISLOW integer IDCT, h2v2 fancy chroma
  upsampling and fixed-point YCbCr→RGB conversion for exact parity with rasterio on
  the upstream COG fixture.

## Known architectural limits

- No BigTIFF support; classic TIFF offsets are 32-bit.
- GeoTIFF writing is classic tiled only; strips and BigTIFF are not written.
- Projections are an explicit pure-Blood subset, not a general PROJ replacement.
- WASM adapter covers single-band inputs and a subset of operations (see
  [API.md](API.md#wasm-abi)).
- Whole-raster in-memory processing; no out-of-core tiling for hydrology kernels.
