#!/usr/bin/env bash
# SPDX-FileCopyrightText: Copyright (c) 2026 bloodsheds contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# Full local verification matrix. Requires Blood 0.0.19, Clang/wasm-ld and Node.js.
# Optional oracle parity: pass --oracle with PYSHEDS_ORACLE and PYSHEDS_PYTHON set.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

WITH_ORACLE=0
if [[ "${1:-}" == "--oracle" ]]; then
  WITH_ORACLE=1
fi

echo "== versions =="
blood --version
node --version
python3 --version

echo "== fetch/check =="
blood pkg fetch
blood check

echo "== tests (workspace: core, host, wasm, examples, golden parity) =="
blood test .

echo "== lints =="
blood lint bloodsheds
blood lint bloodsheds-cli
blood lint bloodsheds-wasm

echo "== build CLI =="
mkdir -p target
blood build bloodsheds_cli.main -o target/bloodsheds-cli

echo "== CLI smoke =="
target/bloodsheds-cli info fixtures/upstream/dem.tif >/dev/null
if target/bloodsheds-cli does-not-exist 2>/dev/null; then
  echo "expected unknown command to fail" >&2
  exit 1
fi
if target/bloodsheds-cli info fixtures/upstream/missing.tif 2>/dev/null; then
  echo "expected missing input to fail" >&2
  exit 1
fi

echo "== CLI demo =="
DEMO_OUT="$(mktemp -d)"
BLOODSHEDS_CLI="$ROOT/target/bloodsheds-cli" ./examples/cli_demo.sh "$DEMO_OUT" >/dev/null
rm -rf "$DEMO_OUT"

echo "== build WASM and Node smoke =="
blood build wasm --target wasm32-unknown-unknown --emit cdylib -o wasm/bloodsheds.wasm
node wasm/smoke.js
node - <<'JS'
const fs = require('fs');
(async () => {
  const mod = await WebAssembly.compile(fs.readFileSync('wasm/bloodsheds.wasm'));
  const imports = WebAssembly.Module.imports(mod);
  if (imports.length !== 0) {
    console.error('unexpected wasm imports:', imports);
    process.exit(1);
  }
  console.log('wasm zero-import check ok; exports:', WebAssembly.Module.exports(mod).length);
})().catch((e) => { console.error(e); process.exit(1); });
JS

if [[ "$WITH_ORACLE" == "1" ]]; then
  echo "== differential oracle parity =="
  : "${PYSHEDS_ORACLE:?set PYSHEDS_ORACLE to a pysheds checkout at the pinned commit}"
  PY="${PYSHEDS_PYTHON:-python3}"
  "$PY" tools/parity/compare.py \
    --cli "$ROOT/target/bloodsheds-cli" \
    --pysheds "$PYSHEDS_ORACLE" \
    --workdir "$(mktemp -d)" \
    --out tools/parity/report.json
fi

echo "verify_all: ok"
