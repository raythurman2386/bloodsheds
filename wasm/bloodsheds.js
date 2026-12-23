/*
 * bloodsheds WASM glue (no build step, zero runtime dependencies).
 *
 * Loads bloodsheds.wasm built from the nested `bloodsheds-wasm` Blood package. All results
 * are written by WASM into caller-owned buffers; this glue owns allocation, retry on small
 * buffers, memory-growth handling and UTF-8 decoding. No network requests occur after load.
 */
(function (global) {
  'use strict';

  var TEXT_DECODER = typeof TextDecoder !== 'undefined' ? new TextDecoder('utf-8') : null;

  async function resolveBytes(source) {
    var value = source;
    if (value && typeof value.then === 'function') value = await value;
    if (typeof Response !== 'undefined' && value instanceof Response) {
      if (!value.ok) throw new Error('bloodsheds: failed to fetch wasm: HTTP ' + value.status);
      return value.arrayBuffer();
    }
    if (typeof value === 'string' || (typeof URL !== 'undefined' && value instanceof URL)) {
      if (typeof fetch !== 'function') throw new Error('bloodsheds: fetch is unavailable for ' + value);
      var res = await fetch(String(value));
      if (!res.ok) throw new Error('bloodsheds: failed to fetch wasm: HTTP ' + res.status);
      return res.arrayBuffer();
    }
    if (value instanceof ArrayBuffer) return value;
    if (ArrayBuffer.isView(value)) return value.buffer.slice(value.byteOffset, value.byteOffset + value.byteLength);
    throw new Error('bloodsheds: expected ArrayBuffer, typed array, Response, URL or Promise');
  }

  function decodeUtf8(bytes) {
    if (TEXT_DECODER) return TEXT_DECODER.decode(bytes);
    var text = '';
    for (var i = 0; i < bytes.length; i++) text += String.fromCharCode(bytes[i]);
    return text;
  }

  function statusMessage(code) {
    if (code === -1) return 'invalid input';
    if (code === -2) return 'output buffer too small';
    if (code === -3) return 'invalid option';
    if (code === -4) return 'unsupported CRS/routing/operation';
    if (code === -5) return 'computation failed';
    return 'status ' + code;
  }

  async function create(source) {
    var bytes = await resolveBytes(source);
    var compiled = await WebAssembly.compile(bytes);
    var imports = WebAssembly.Module.imports(compiled);
    if (imports.length !== 0) {
      throw new Error('bloodsheds: expected a self-contained wasm module, found imports: ' +
        imports.map(function (i) { return i.module + '.' + i.name; }).join(', '));
    }
    var instance = await WebAssembly.instantiate(compiled, {});
    var e = instance.exports;
    if (e.__wasm_call_ctors) e.__wasm_call_ctors();

    function allocCopy(u8) {
      if (u8.length === 0) return { ptr: 0, len: 0 };
      var ptr = e.blood_alloc(u8.length, 16) >>> 0;
      if (!ptr) throw new Error('bloodsheds: wasm allocation failed');
      new Uint8Array(e.memory.buffer, ptr, u8.length).set(u8);
      return { ptr: ptr, len: u8.length };
    }
    function freeCopy(a) {
      if (a && a.len) e.blood_free(a.ptr, a.len);
    }
    function readOut(ptr, len) {
      return new Uint8Array(e.memory.buffer, ptr, len).slice();
    }

    // Call an export that takes one or more input byte slices and writes into an out buffer.
    // layout(inputs, outPtr, outLen) must build the flat argument list for e[exportName].
    function callExport(exportName, inputArrays, layout, initialCap) {
      var copies = [];
      for (var i = 0; i < inputArrays.length; i++) copies.push(allocCopy(inputArrays[i]));
      var cap = initialCap || 1 << 20;
      try {
        for (var attempt = 0; attempt < 8; attempt++) {
          var outPtr = e.blood_alloc(cap, 16) >>> 0;
          if (!outPtr) throw new Error('bloodsheds: wasm output allocation failed');
          var args = layout(copies, outPtr, cap);
          var status = e[exportName].apply(null, args) | 0;
          if (status === -2) {
            e.blood_free(outPtr, cap);
            cap *= 2;
            continue;
          }
          if (status < 0) {
            e.blood_free(outPtr, cap);
            throw new Error('bloodsheds: ' + exportName + ' failed: ' + statusMessage(status));
          }
          var result = readOut(outPtr, status);
          e.blood_free(outPtr, cap);
          return result;
        }
        throw new Error('bloodsheds: ' + exportName + ' output buffer did not fit');
      } finally {
        for (var j = 0; j < copies.length; j++) freeCopy(copies[j]);
      }
    }

    function callOne(input, exportName, extraArgs, initialCap) {
      return callExport(exportName, [input], function (copies, outPtr, cap) {
        return [copies[0].ptr, copies[0].len].concat(extraArgs).concat([outPtr, cap]);
      }, initialCap);
    }

    function callTwo(a, b, exportName, extraArgs, initialCap) {
      return callExport(exportName, [a, b], function (copies, outPtr, cap) {
        return [copies[0].ptr, copies[0].len, copies[1].ptr, copies[1].len]
          .concat(extraArgs).concat([outPtr, cap]);
      }, initialCap);
    }

    function callThree(a, b, c, exportName, extraArgs, initialCap) {
      return callExport(exportName, [a, b, c], function (copies, outPtr, cap) {
        return [copies[0].ptr, copies[0].len, copies[1].ptr, copies[1].len, copies[2].ptr, copies[2].len]
          .concat(extraArgs).concat([outPtr, cap]);
      }, initialCap);
    }

    function toU8(input) {
      if (input instanceof Uint8Array) return input;
      if (ArrayBuffer.isView(input)) return new Uint8Array(input.buffer, input.byteOffset, input.byteLength);
      if (input instanceof ArrayBuffer) return new Uint8Array(input);
      if (Array.isArray(input)) return Uint8Array.from(input);
      throw new Error('bloodsheds: expected bytes');
    }
    function toStr(bytes) { return decodeUtf8(bytes); }

    return {
      abiVersion: function () { return e.bs_abi_version() >>> 0; },
      exports: e,
      infoJson: function (tiff) { return toStr(callOne(toU8(tiff), 'bs_info_json', [], 4096)); },
      flowdir: function (tiff, routing) { return callOne(toU8(tiff), 'bs_flowdir', [routing || 0], 1 << 20); },
      fillDepressions: function (tiff) { return callOne(toU8(tiff), 'bs_fill_depressions', [], 1 << 20); },
      fillPits: function (tiff) { return callOne(toU8(tiff), 'bs_fill_pits', [], 1 << 20); },
      resolveFlats: function (tiff, eps, maxIter) {
        return callOne(toU8(tiff), 'bs_resolve_flats', [eps === undefined ? 1e-5 : Number(eps), maxIter === undefined ? 1000 : Number(maxIter)], 1 << 20);
      },
      accumulation: function (tiff, routing, algorithm, cycleSize) {
        return callOne(toU8(tiff), 'bs_accumulation', [routing || 0, algorithm || 0, cycleSize || 1], 1 << 20);
      },
      catchment: function (tiff, x, y, routing, xytype, algorithm) {
        return callOne(toU8(tiff), 'bs_catchment', [Number(x), Number(y), routing || 0, xytype || 0, algorithm || 0], 1 << 20);
      },
      hand: function (fdir, dem, mask, routing, returnIndex) {
        return callThree(toU8(fdir), toU8(dem), toU8(mask), 'bs_hand', [routing || 0, returnIndex ? 1 : 0], 1 << 20);
      },
      streamOrder: function (fdir, mask, algorithm) {
        return callTwo(toU8(fdir), toU8(mask), 'bs_stream_order', [algorithm || 0], 1 << 20);
      },
      extractRiverNetwork: function (fdir, mask) {
        return toStr(callTwo(toU8(fdir), toU8(mask), 'bs_extract_river_network', [], 1 << 20));
      },
      distanceToOutlet: function (tiff, x, y, routing, algorithm) {
        return callOne(toU8(tiff), 'bs_distance_to_outlet', [Number(x), Number(y), routing || 0, algorithm || 0], 1 << 20);
      },
      distanceToRidge: function (tiff, routing, algorithm) {
        return callOne(toU8(tiff), 'bs_distance_to_ridge', [routing || 0, algorithm || 0], 1 << 20);
      },
      cellDh: function (dem, fdir, routing) {
        return callTwo(toU8(dem), toU8(fdir), 'bs_cell_dh', [routing || 0], 1 << 20);
      },
      cellDistances: function (fdir, routing) {
        return callOne(toU8(fdir), 'bs_cell_distances', [routing || 0], 1 << 20);
      },
      cellSlopes: function (dem, fdir, routing) {
        return callTwo(toU8(dem), toU8(fdir), 'bs_cell_slopes', [routing || 0], 1 << 20);
      },
      toCrs: function (tiff, epsg, interpolation) {
        return callOne(toU8(tiff), 'bs_to_crs', [Number(epsg), interpolation || 0], 1 << 20);
      }
    };
  }

  global.bloodsheds = { create: create };
  if (typeof module !== 'undefined' && module.exports) module.exports = global.bloodsheds;
})(typeof globalThis !== 'undefined' ? globalThis : this);
