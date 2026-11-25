#!/usr/bin/env python3
"""Static validation of downloaded CC0 textures, HDRIs and generated GLB assets.

Run: python3 tools/validate_assets.py
Writes docs/asset-validation-report.json. No Blender and no browser are needed.
"""
from __future__ import annotations

import json
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PBR = ROOT / "assets" / "textures" / "pbr"
HDRI = ROOT / "assets" / "environment" / "hdri"
GLB = ROOT / "assets" / "architecture" / "karnataka"
REPORT = ROOT / "docs" / "asset-validation-report.json"

results: list[dict] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append({"name": name, "ok": bool(ok), "detail": detail})
    print(f"{'PASS' if ok else 'FAIL'}  {name}{(' — ' + detail) if detail else ''}")


def validate_pbr() -> None:
    index_path = PBR / "index.json"
    check("PBR index exists", index_path.exists())
    if not index_path.exists():
        return
    index = json.loads(index_path.read_text())
    missing, files = [], 0
    required = {"teak-wood", "natural-stone", "laterite-masonry", "mangalore-tiles",
                "polished-granite", "traditional-flooring", "lime-plaster", "concrete", "steel"}
    for preset in required:
        if preset not in index:
            missing.append(f"{preset}: index entry")
            continue
        for channel, sizes in index[preset].get("maps", {}).items():
            for size, rel in sizes.items():
                path = PBR / preset / rel
                if not path.exists():
                    missing.append(f"{preset}/{channel}/{size}")
                elif path.read_bytes()[:2] != b"\xff\xd8":
                    missing.append(f"{preset}/{channel}/{size}: not JPEG")
                else:
                    files += 1
    check("required PBR presets have decodable map files", not missing,
          f"{files} files, {len(index)} presets" + (f"; missing: {missing[:4]}" if missing else ""))


def validate_hdri() -> None:
    files = list(HDRI.glob("*.hdr"))
    bad = [str(f.name) for f in files if f.read_bytes()[:11] != b"#?RADIANCE\n"]
    check("CC0 HDR environments exist", len(files) >= 2 and not bad,
          ", ".join(f.name for f in files) or "none")
    if bad:
        check("HDR files are Radiance images", False, ", ".join(bad))


def glb_info(path: Path):
    data = path.read_bytes()
    if len(data) < 20 or data[:4] != b"glTF":
        return None
    magic, version, length = struct.unpack_from("<4sII", data)
    if version != 2 or length != len(data):
        return None
    json_len, json_type = struct.unpack_from("<I4s", data, 12)
    if json_type != b"JSON":
        return None
    gltf = json.loads(data[20:20 + json_len].decode("utf-8"))
    return gltf


def validate_glb() -> None:
    manifest_path = GLB / "manifest.json"
    check("Karnataka manifest exists", manifest_path.exists())
    if not manifest_path.exists():
        return
    manifest = json.loads(manifest_path.read_text())
    categories = manifest.get("categories", {})
    required_categories = {"roofs", "pillars", "doors", "windows", "flooring", "walls",
                           "furniture", "lighting", "decorations"}
    check("manifest covers all required asset categories", required_categories <= set(categories),
          ", ".join(sorted(categories)))
    bad, count, triangles = [], 0, 0
    for category, entries in categories.items():
        for key, entry in entries.items():
            path = GLB / entry.get("file", "")
            info = glb_info(path) if path.exists() else None
            if not info:
                bad.append(f"{category}/{key}: invalid/missing GLB")
                continue
            count += 1
            for mesh in info.get("meshes", []):
                for prim in mesh.get("primitives", []):
                    acc = info["accessors"][prim["indices"]]
                    triangles += acc["count"] // 3
            if "KHR_draco_mesh_compression" not in info.get("extensionsUsed", []):
                bad.append(f"{category}/{key}: Draco compression missing (optional)")
    check("all manifest GLBs are valid glTF 2.0 binaries", not bad,
          f"{count} GLBs, ~{triangles} triangles" + (f"; {bad[:3]}" if bad else ""))

    styles = {"coastal_karnataka", "malnad", "north_karnataka", "contemporary_karnataka"}
    declared = set()
    for entries in categories.values():
        for entry in entries.values():
            declared.update(entry.get("style", []))
    check("four Karnataka style presets are represented", styles <= declared,
          ", ".join(sorted(styles & declared)))


def validate_house() -> None:
    house = (ROOT / "houses" / "karnataka-standard" / "house.js").read_text()
    required = ["living room", "kitchen", "two bedrooms", "verandah", "courtyard", "tiled roof"]
    text = house.lower()
    missing = [label for label in required if label not in text]
    check("standard test house documents all required spaces", not missing, ", ".join(missing) or "all present")
    check("standard test house enables auto-furnish", "autofurnish: true" in text)
    check("standard test house declares architecture", all(k in text for k in ("roof:", "verandahs:", "courtyards:", "ceilingbeams:")))


def main() -> None:
    validate_pbr()
    validate_hdri()
    validate_glb()
    validate_house()
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps({"results": results}, indent=2) + "\n")
    failed = [r for r in results if not r["ok"]]
    print(f"\n{len(results) - len(failed)}/{len(results)} asset checks passed. Report: {REPORT.relative_to(ROOT)}")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
