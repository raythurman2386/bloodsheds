#!/usr/bin/env node
/*
 * Node smoke test for the zero-import bloodsheds WASM adapter.
 * Usage: node wasm/smoke.js [wasm path]
 */
'use strict';
const fs = require('fs');
const path = require('path');
const { create } = require('./bloodsheds.js');

async function main() {
  const root = path.resolve(__dirname, '..');
  const wasmPath = process.argv[2] || path.join(__dirname, 'bloodsheds.wasm');
  const demPath = path.join(root, 'fixtures', 'upstream', 'dem.tif');
  const wasmBytes = fs.readFileSync(wasmPath);
  const demBytes = fs.readFileSync(demPath);
  const bs = await create(wasmBytes);
  if (bs.abiVersion() !== 1) throw new Error('unexpected ABI version ' + bs.abiVersion());

  const info = JSON.parse(bs.infoJson(demBytes));
  if (info.shape[0] !== 359 || info.shape[1] !== 367) throw new Error('unexpected DEM shape ' + JSON.stringify(info.shape));
  if (info.dtype !== 'int16') throw new Error('unexpected DEM dtype ' + info.dtype);
  if (info.crs !== 'EPSG:4326') throw new Error('unexpected DEM CRS ' + info.crs);

  const fdirD8 = bs.flowdir(demBytes, 0);
  if (fdirD8[0] !== 0x49 || fdirD8[1] !== 0x49) throw new Error('flowdir output is not a TIFF');
  const fdirInfo = JSON.parse(bs.infoJson(fdirD8));
  if (fdirInfo.dtype !== 'int64') throw new Error('unexpected D8 dtype ' + fdirInfo.dtype);

  const resolved = bs.resolveFlats(demBytes, 1e-5, 1000);
  const fdirDinf = bs.flowdir(resolved, 1);
  const fdirDinfInfo = JSON.parse(bs.infoJson(fdirDinf));
  if (fdirDinfInfo.dtype !== 'float64') throw new Error('unexpected Dinf dtype ' + fdirDinfInfo.dtype);

  const acc = bs.accumulation(fdirD8, 0, 0, 1);
  const accInfo = JSON.parse(bs.infoJson(acc));
  if (accInfo.dtype !== 'float64' || accInfo.shape[0] !== 359) throw new Error('unexpected accumulation output');

  const filled = bs.fillDepressions(demBytes);
  if (filled.length < 1000) throw new Error('fillDepressions output too small');
  const mfd = bs.flowdir(resolved, 2);
  if (mfd.length < 1000) throw new Error('MFD flowdir output too small');

  const projected = bs.toCrs(demBytes, 3083, 0);
  const projectedInfo = JSON.parse(bs.infoJson(projected));
  if (projectedInfo.crs !== 'EPSG:3083') throw new Error('unexpected toCrs CRS ' + projectedInfo.crs);

  let rejected = false;
  try { bs.infoJson(new Uint8Array([1, 2, 3, 4])); } catch (e) { rejected = true; }
  if (!rejected) throw new Error('invalid TIFF bytes were not rejected');

  console.log('bloodsheds wasm smoke ok: ABI ' + bs.abiVersion() + ', flowdir/dinf/mfd, accumulation, fillDepressions, toCrs');
}

main().catch((err) => { console.error(err.stack || String(err)); process.exit(1); });
