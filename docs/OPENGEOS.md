# OpenGeos positioning

OpenGeos in this workspace is an integration architecture around RustGIS, GeoLibre,
terrio, static COG/PMTiles delivery, provenance/catalog gates and offline field packs.
Its focus is geodata production, map delivery and browser/desktop consumption rather
than a standalone hydrology kernel.

`bloodsheds` fills that narrower role:

- **Pure-Blood hydrology kernel**: exact pysheds parity for DEM conditioning, flow
  routing (D8/D∞/MFD), accumulation, catchments, HAND, stream order, river networks,
  profiles, distances, cell metrics, polygonize, reprojection and raster I/O.
- **No runtime stack**: no Python, NumPy, Numba, GDAL or PROJ in the core; the native
  CLI is a single static-style binary and the WASM module has zero imports.
- **Offline and sandbox-friendly**: the core has `caps: []`; file access is isolated in
  the CLI host, and the WASM adapter runs in browsers/plugins without network or host
  imports.
- **Interoperable artifacts**: reads classic GeoTIFF/COG (including the upstream
  fixture COG) and writes tiled GeoTIFF (none/LZW/Deflate, single or multi-band) plus
  ASCII grids and GeoJSON/JSON suitable for static delivery pipelines.

It is complementary to, not a replacement for, OpenGeos catalog/provenance, tiling,
StoryMap or field-pack tooling. A typical integration would call `bloodsheds-cli` (or
embed the WASM module) to derive flow direction, accumulation, HAND or stream networks
from a DEM, then feed those rasters/vectors into an OpenGeos-style COG/GeoJSON or field
pack pipeline. Because `bloodsheds` is GPL-3.0-or-later and derived from pysheds,
downstream distribution must respect that license and attribution; see `NOTICE` and
`THIRD_PARTY_NOTICES.md`.
