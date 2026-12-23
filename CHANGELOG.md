# Changelog

All notable changes to this project are documented here. The project follows
GPL-3.0-or-later and tracks upstream pysheds behavior at commit
`06544cd0570226a2ecfc5942818bf52665d892d8`.

## 0.1.0 — initial public release

### Added

- Pure-Blood `bloodsheds` core package (`caps: []`) porting active pysheds modules:
  `sgrid`, `_sgrid`, `sview`, `_sview`, `io`, `projection`.
- DEM conditioning and flow routing: pit/depression/flat detection and filling,
  `resolve_flats`, `flowdir` for D8, D∞ and MFD (8-band Raster), custom dirmaps.
- Accumulation and catchments for D8/D∞/MFD with weights, efficiency, cycle size and
  iterative/recursive algorithms.
- Terrain analysis: HAND (`return_index`), Strahler stream order, river networks,
  profiles, distance to outlet/ridge, cell dh/distances/slopes.
- Vector helpers: polygonize, rasterize, snap-to-mask, rim helpers; deterministic
  JSON/GeoJSON serializers.
- Pure-Blood I/O and codecs: ESRI ASCII read/write; classic TIFF/COG reader (strips,
  tiles, multi-band chunky/planar, none/LZW/Deflate/PackBits/JPEG, predictor 1/2);
  tiled classic GeoTIFF writer (none/LZW/Deflate, single- and multi-band chunky);
  TIFF LZW encoder/decoder; baseline JPEG decoder with libjpeg-compatible ISLOW IDCT,
  h2v2 fancy upsampling and fixed-point YCbCr→RGB.
- Pure-Blood CRS/projection subset: EPSG:4326/4269, 3857, UTM 32601–32660 and
  32701–32760, NAD83 Albers 3083/5070, NAD83 LCC 3089, `Transformer`, cache controls,
  typed `Unsupported` failures for other CRSs.
- `bloodsheds-cli` native CLI with 23 commands, unified flag parsing, ASCII/GeoTIFF
  output selection, multi-band MFD flow-direction loading and JSON info output.
- `bloodsheds-wasm` zero-import WebAssembly adapter with `bs_*` C ABI, JS glue
  (`wasm/bloodsheds.js`) and Node smoke test (`wasm/smoke.js`).
- Tests: 36 ported upstream test functions, 6 property tests, 4 offline golden parity
  tests (78 cases), core/IO/CLI/example tests; 60 workspace tests total.
- Differential parity harness (`tools/parity/compare.py`, 56/56 cases pass) and
  compact golden fixture generator (`tools/parity/generate_oracle.py`).
- Benchmarks (`tools/bench/bench.py`, `tools/bench/results.json`) and docs
  (README, API mapping, parity policy, architecture, benchmarks, OpenGeos positioning).
- Examples (`examples/`), browser demo (`demo/`), CI workflow, AGENTS guide,
  license/attribution notices.

### Fixed during 0.1.0 development

- TIFF LZW encoder code-width transition: the encoder now switches width at
  `2^width` (accounting for its one-code lead over the decoder), fixing tiles larger
  than the 9-bit dictionary threshold.
- Multi-band GeoTIFF writer support and multi-band flow-direction loading in the CLI.
- GeoTIFF `GDAL_NODATA` handling for NaN and signed 64-bit sample decoding.
- River-network GeoJSON coordinates rounded to 6 decimals to match pysheds output.

### Known gaps

See README "Known gaps and differences": no Python package/in-process binding
(CLI subprocess bridge is the supported Python path; optional wrapper/native cdylib
are follow-ups), CRS subset, no BigTIFF/progressive JPEG, WASM adapter does not expose
MFD accumulation/catchment or polygonize/ASCII, whole-raster in-memory processing, and
preserved pysheds quirks documented in `docs/PARITY.md`.

### Release status

- Initial public release on GitHub (`raythurman2386/bloodsheds`).
- No tagged release or package publication has been performed yet.
