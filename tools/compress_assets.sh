#!/usr/bin/env bash
# Optional GLB compression step. The browser loader has a Draco decoder configured
# (engine/karnataka-assets.js) and falls back to procedural geometry if decoding fails.
# Raw GLBs are kept in assets/architecture/karnataka/_raw/ for debugging.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BASE="$ROOT/assets/architecture/karnataka"
mkdir -p "$BASE/_raw"
while IFS= read -r f; do
  rel="${f#$BASE/}"
  raw="$BASE/_raw/${rel%.glb}.raw.glb"
  mkdir -p "$(dirname "$raw")"
  cp -f "$f" "$raw"
  npx --yes @gltf-transform/cli draco "$raw" "$f" --method edgebreaker >/dev/null
  echo "compressed $rel"
done < <(find "$BASE" -name '*.glb' -not -path '*/_raw/*' | sort)
echo "done"
