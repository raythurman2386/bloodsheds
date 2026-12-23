# Third-party notices

## pysheds

- Project: pysheds — simple and fast watershed delineation in Python
- Repository: https://github.com/mdbartos/pysheds
- Pinned upstream commit: `06544cd0570226a2ecfc5942818bf52665d8928d`
- Copyright: Copyright (c) 2016 Matt Bartos and pysheds contributors
- License: GPL-3.0-or-later (full text in `LICENSE`; upstream copy in
  `fixtures/upstream/LICENSE.pysheds`)
- Use in this repository: behavioral port of `pysheds/sgrid.py`,
  `pysheds/_sgrid.py`, `pysheds/sview.py`, `pysheds/_sview.py`, `pysheds/io.py`,
  `pysheds/projection.py` and active helpers to pure Blood; ported test functions;
  bundled test fixtures (`fixtures/upstream/dem.tif`, `roi.tif`, `dir.asc`,
  `cogeo.tiff`) copied from the upstream `data/` directory for offline tests and
  parity verification.

The upstream checkout itself is not vendored into the core; it was used as an oracle
during development and optional differential testing.

## Blood toolchain and `verify`

- Blood compiler and standard library: Copyright (c) 2026 Anomaly, MIT License
  (https://github.com/anomalyco/blood).
- `verify` test dependency (pinned in `package.lock` at Blood tag `v0.0.19`) is used
  only for property-based tests (`property_tests.blood`); it is not a runtime
  dependency of the core, CLI or WASM packages.

## Algorithm and format references

The pure-Blood implementation follows public specifications and standard algorithms:

- TIFF 6.0 and GeoTIFF 1.1 specifications (classic TIFF/COG layout, LZW early-change
  rules, Deflate, PackBits, predictor 2, GeoTIFF tags).
- ITU-T T.81 / JPEG baseline decoding with libjpeg-compatible ISLOW integer IDCT,
  h2v2 fancy upsampling and fixed-point YCbCr→RGB conversion.
- Karney (2011) transverse Mercator n⁶ series as used by PROJ `tmerc`; standard
  ellipsoidal formulas for Web Mercator, Albers Equal Area and Lambert Conformal
  Conic.
- ESRI ASCII grid format and GDAL/rasterio metadata conventions.
- OpenStreetMap-independent raster polygonization/rasterization semantics matching
  `rasterio.features.shapes`/`rasterize` as used by pysheds.

No source code from GDAL, PROJ, rasterio, libtiff or libjpeg is vendored or linked;
the pure-Blood codecs and projections are independent implementations.
