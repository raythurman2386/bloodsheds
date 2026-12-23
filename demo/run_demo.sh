#!/usr/bin/env bash
# SPDX-FileCopyrightText: Copyright (c) 2026 bloodsheds contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# Serve the repository root so demo/index.html can fetch ../wasm and ../fixtures.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT="${1:-8080}"
echo "Open http://127.0.0.1:$PORT/demo/index.html (Ctrl-C to stop)"
cd "$ROOT"
exec python3 -m http.server "$PORT" --bind 127.0.0.1
