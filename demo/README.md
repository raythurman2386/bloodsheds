# Demo

`index.html` is a dependency-free browser demo of the zero-import WASM build. It loads
`../wasm/bloodsheds.wasm` and the bundled DEM fixture, then runs resolve-flats, flow
direction (D8 / D∞ / MFD), depression filling, accumulation, reprojection, and info JSON
in the browser and offers the resulting GeoTIFF for download.

```sh
# Build the wasm module first (needs the Blood 0.0.19 toolchain and wasm-ld):
blood build wasm --target wasm32-unknown-unknown --emit cdylib -o wasm/bloodsheds.wasm

# Serve the repo root (the page fetches ../wasm and ../fixtures):
./demo/run_demo.sh 8080
# then open http://127.0.0.1:8080/demo/index.html
```

The demo makes no network requests after loading the page assets and the WASM module has
no imports (`WebAssembly.Module.imports` is empty; enforced by `wasm/bloodsheds.js`).
