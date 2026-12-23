# Repository guide for agents

`bloodsheds` is a pure-Blood port of active pysheds. Read `README.md`,
`docs/ARCHITECTURE.md`, `docs/API.md` and `docs/PARITY.md` before changing behavior.

## Hard constraints

- **Blood 0.0.19** only. Respect its constraints: no `let mut` (use mutable bindings
  via function parameters as the codebase does), no inherent impls, no `use`/imports,
  no `String`/`&str` (use `str`), no `as` casts, explicit `?` on fallible calls, and
  typed failures instead of traps. Check with `blood check` before running tests.
- **Core purity**: the root `bloodsheds` package must keep `caps: []` and no FFI.
  Filesystem, environment, stdio and clock access belong only in `host/` (or test
  harnesses with `test_caps`). Do not add runtime Python/NumPy/Numba/SciPy/GDAL/PROJ/
  rasterio/pyproj dependencies to the core, CLI or WASM.
- **WASM purity**: `bloodsheds-wasm` has `caps: []` and only declares `ffi` for
  `bs_*` exports. The built module must have zero WebAssembly imports
  (`node wasm/smoke.js` enforces this).
- **Python integration**: no Python package/binding ships in 0.1.0; Python callers
  use the CLI via subprocess and file interchange. Any optional Python wrapper or
  native `cdylib` adapter must stay outside the pure-Blood core (no Python runtime
  dependency added to core/CLI/WASM) and be documented in README and `docs/API.md`.
- **License**: GPL-3.0-or-later. Keep SPDX headers and attribution in `NOTICE` and
  `THIRD_PARTY_NOTICES.md`. Preserve upstream pysheds copyright in derived files.
- **Do not modify** `/mnt/development/blood-landnav`, `/mnt/development/landnav-maps`,
  `/mnt/development/blood-frontmatter`, published packages, or the upstream pysheds
  checkout. Do not commit, push, tag or publish without explicit review.
- **Fixtures budget**: keep `fixtures/` compact (upstream data ~3.8 MB; golden JSON
  compact). Do not commit full oracle arrays.

## Commands

With Blood 0.0.19 on `PATH` and a working Clang/wasm-ld toolchain:

```sh
blood pkg fetch
blood check
blood test .
blood lint bloodsheds
blood lint bloodsheds-cli
blood lint bloodsheds-wasm
blood build bloodsheds_cli.main -o target/bloodsheds-cli
blood build wasm --target wasm32-unknown-unknown --emit cdylib -o wasm/bloodsheds.wasm
node wasm/smoke.js
./examples/cli_demo.sh
tools/verify_all.sh
```

If `blood check`/`blood lint` fails on advisory lints already listed in
`blood-lint.json`, keep that file in sync rather than adding new unrelated suppressions.

## Where to change things

- Core algorithms live in `hydro_*.blood`; option structs and defaults are in
  `hydro_common.blood` and must mirror pysheds defaults exactly.
- Raster/ASCII/GeoTIFF behavior is in `io_*.blood`, `geotiff.blood`, `lzw.blood`,
  `jpeg.blood`; update `io_tests.blood` and golden fixtures when formats change.
- CLI parsing/I/O is in `host/util.blood`; command dispatch is `host/main.blood`.
- WASM exports are in `wasm/exports.blood`; keep `wasm/bloodsheds.js` and
  `wasm/smoke.js` in sync with signatures/status codes.
- Tests: `upstream_tests.blood` (36 upstream ports), `property_tests.blood`,
  `parity_tests.blood` (offline golden), `core_tests.blood`, `io_tests.blood`,
  `host/cli_tests.blood`, `examples/core_demo.blood`.
- Oracle/parity: `tools/parity/generate_oracle.py` and `tools/parity/compare.py`.
  Regenerating `fixtures/golden/parity.json` requires the pinned pysheds oracle venv;
  the committed golden file lets `blood test .` run offline.
- Benchmarks: `tools/bench/bench.py`; record updated numbers in `docs/BENCHMARKS.md`
  and `README.md` if performance changes materially.

## Style and parity rules

- Match pysheds parameter defaults and observable quirks unless a quirk is documented
  as an intentional difference in `docs/PARITY.md` (e.g. non-mutating
  `fill_depressions`; preserved all-false `detect_depressions` and MFD stale-offset
  carry).
- Keep functions explicit and typed; prefer `try ... catch` with typed `ShedError`
  over panics. Add malformed-input tests for new parsers.
- Deterministic output matters: JSON/GeoJSON formatting, FNV-1a golden hashes and
  raster values are compared exactly or within documented tolerances. Avoid changing
  computation order without re-running parity.
- After edits run `blood check`, relevant tests, `blood test .`, and all three lints.
  Before declaring done, run `tools/verify_all.sh` (and oracle parity when available)
  and report exact counts and any gaps.
