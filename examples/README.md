# Examples

- `core_demo.blood` — pure-Blood pipeline using the `bloodsheds` package directly
  (read GeoTIFF bytes → resolve flats → D8 flow direction → accumulation → catchment →
  LZW GeoTIFF encode). Run it with `blood test examples` from the repo root.
- `cli_demo.sh` — native CLI walkthrough on `fixtures/upstream/dem.tif` covering
  conditioning, flow direction (D8/D∞/MFD), accumulation, catchment, HAND, stream order,
  river networks, reprojection, and multi-band MFD GeoTIFF output. Build the CLI first
  with `blood build bloodsheds_cli.main -o target/bloodsheds-cli` (or set
  `BLOODSHEDS_CLI=/path/to/bs-cli`).

The browser demo lives in `../demo/index.html` and the Node WASM smoke test in
`../wasm/smoke.js`.
