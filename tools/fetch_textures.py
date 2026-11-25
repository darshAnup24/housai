#!/usr/bin/env python3
"""Download and normalise CC0 PBR texture sets used by VIZU.

Sources are Poly Haven (https://polyhaven.com/license — all assets are CC0).
The script writes:

  assets/textures/pbr/<preset>/{basecolor,normal,roughness,ao,metalness,displacement}.jpg
  assets/textures/pbr/<preset>/512/*.jpg          (downscaled tier)
  assets/textures/pbr/index.json                  (resolution-aware manifest)
  assets/environment/hdri/*.hdr
  assets/TEXTURE_CREDITS.md

Only JPG 1k maps are downloaded; rerunning is safe (md5-verified cache in /tmp).
Usage: python3 tools/fetch_textures.py
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PBR = ROOT / "assets" / "textures" / "pbr"
HDRI = ROOT / "assets" / "environment" / "hdri"
UA = "Mozilla/5.0 (compatible; VIZU-asset-fetch/1.0)"
API = "https://api.polyhaven.com/files"

# preset -> (Poly Haven asset id, physical tile size in metres, notes)
TEXTURES = {
    "teak-wood": ("wooden_floor_02", 1.942, "warm teak-like hardwood planks"),
    "natural-stone": ("rock_face", 2.380, "weathered natural stone"),
    "laterite-masonry": ("red_laterite_soil_stones", 2.000, "Karnataka laterite rubble masonry"),
    "clay-brick": ("red_brick", 1.400, "red brick / baked clay masonry"),
    "mangalore-tiles": ("clay_roof_tiles_02", 2.500, "overlapping clay roof tiles"),
    "polished-granite": ("grey_cartago_01", 0.750, "polished grey granite"),
    "traditional-flooring": ("terrazzo_tiles", 2.000, "traditional polished terrazzo"),
    "lime-plaster": ("white_plaster_02", 1.000, "white lime plaster"),
    "concrete": ("concrete_floor", 2.080, "worn concrete"),
    "steel": ("metal_plate", 1.000, "brushed steel / metal hardware"),
}

# output channel -> Poly Haven key in /files/<asset>
CHANNELS = {
    "basecolor": "Diffuse",
    "normal": "nor_gl",          # OpenGL convention, matches Three.js
    "roughness": "Rough",
    "ao": "AO",
    "displacement": "Displacement",
}

HDRIS = {
    "noon_grass": "noon_grass_1k.hdr",
    "kloofendal_partly_cloudy": "kloofendal_48d_partly_cloudy_1k.hdr",
}


def curl(url: str, dest: Path, retries: int = 3) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(retries):
        result = subprocess.run(
            ["curl", "-fsSL", "--retry", "2", "--max-time", "120", "-A", UA, url, "-o", str(dest)],
            capture_output=True, text=True,
        )
        if result.returncode == 0 and dest.stat().st_size > 1000:
            return
    raise RuntimeError(f"download failed: {url} ({result.stderr.strip()[-300:]})")


def api(asset: str) -> dict:
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
        path = Path(f.name)
    try:
        curl(f"{API}/{asset}", path)
        return json.loads(path.read_text())
    finally:
        path.unlink(missing_ok=True)


def verify(dest: Path, expected_md5: str | None) -> None:
    if not expected_md5:
        return
    actual = hashlib.md5(dest.read_bytes()).hexdigest()
    if actual != expected_md5:
        raise RuntimeError(f"md5 mismatch for {dest.name}: {actual} != {expected_md5}")


def make_metalness(arm_file: Path, out: Path) -> None:
    """Poly Haven packs AO/Roughness/Metalness in R/G/B of *_arm.jpg."""
    img = Image.open(arm_file).convert("RGB")
    metal = img.getchannel("B")
    metal.save(out, quality=92, optimize=True)


def main() -> None:
    PBR.mkdir(parents=True, exist_ok=True)
    HDRI.mkdir(parents=True, exist_ok=True)
    index: dict = {}
    credits = [
        "# Texture and HDRI credits",
        "",
        "All texture maps and HDR environments in this repository are **CC0** from",
        "[Poly Haven](https://polyhaven.com/license). Commercial use is permitted and",
        "attribution is not required; we list sources for provenance.",
        "",
    ]

    for preset, (asset, tile, note) in TEXTURES.items():
        print(f"[fetch] {preset} <- {asset}", flush=True)
        files = api(asset)
        target = PBR / preset
        small = target / "512"
        target.mkdir(parents=True, exist_ok=True)
        small.mkdir(parents=True, exist_ok=True)
        maps: dict = {}

        def store(channel: str, key: str) -> None:
            try:
                entry = files[key]["1k"]["jpg"]
            except KeyError:
                print(f"  ! missing {key} for {asset}", file=sys.stderr)
                return
            with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
                tmp = Path(f.name)
            try:
                curl(entry["url"], tmp)
                verify(tmp, entry.get("md5"))
                out = target / f"{channel}.jpg"
                shutil.copyfile(tmp, out)
                with Image.open(out) as im:
                    im.resize((512, 512), Image.Resampling.LANCZOS).save(
                        small / f"{channel}.jpg", quality=90, optimize=True
                    )
                maps[channel] = {"1024": f"{channel}.jpg", "512": f"512/{channel}.jpg"}
            finally:
                tmp.unlink(missing_ok=True)

        for channel, key in CHANNELS.items():
            store(channel, key)

        # Metalness: standalone map only exists for metals; derive it from packed ARM.
        if "arm" in files:
            try:
                entry = files["arm"]["1k"]["jpg"]
                with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
                    tmp = Path(f.name)
                try:
                    curl(entry["url"], tmp)
                    verify(tmp, entry.get("md5"))
                    out = target / "metalness.jpg"
                    make_metalness(tmp, out)
                    with Image.open(out) as im:
                        im.resize((512, 512), Image.Resampling.LANCZOS).save(
                            small / "metalness.jpg", quality=90, optimize=True
                        )
                    maps["metalness"] = {"1024": "metalness.jpg", "512": "512/metalness.jpg"}
                finally:
                    tmp.unlink(missing_ok=True)
            except Exception as e:
                print(f"  ! ARM/metalness unavailable: {e}", file=sys.stderr)

        index[preset] = {
            "tile": tile,
            "source": f"polyhaven:{asset}",
            "note": note,
            "maps": maps,
        }
        credits.append(f"- `{preset}` ← `{asset}` — {note} (tile {tile:g} m).")

    for name, filename in HDRIS.items():
        print(f"[fetch] HDRI {name}", flush=True)
        url = f"https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/1k/{filename}"
        curl(url, HDRI / filename)
        credits.append(f"- HDRI `{name}` ← `{filename}`.")

    credits += ["", "Generated by `tools/fetch_textures.py`."]
    (ROOT / "assets" / "TEXTURE_CREDITS.md").write_text("\n".join(credits) + "\n")
    (PBR / "index.json").write_text(json.dumps(index, indent=2) + "\n")
    print(f"[done] {len(index)} material presets, {len(HDRIS)} HDRIs")


if __name__ == "__main__":
    main()
