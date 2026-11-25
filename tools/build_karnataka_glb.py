#!/usr/bin/env python3
"""Generate the reusable Karnataka architecture GLB library (pure Python, no Blender).

Every file written here is real glTF 2.0 binary geometry with PBR materials — not an
image or a placeholder. Blender is optional: tools/blender_render.py can import these
GLBs for Cycles stills, but the browser never needs Blender.

Run:  python3 tools/build_karnataka_glb.py
Then optionally: npx @gltf-transform/cli draco ... (see tools/compress_assets.sh)
"""
from __future__ import annotations

import json
import math
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "assets" / "architecture" / "karnataka"

FLOAT = 5126
USHORT = 5123
UINT = 5125


def hex_rgb(h):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]


class Mesh:
    def __init__(self, name, material):
        self.name = name
        self.material = material
        self.pos = []
        self.nor = []
        self.uv = []
        self.idx = []

    def vertex(self, p, n, uv):
        i = len(self.pos) // 3
        self.pos.extend(p)
        self.nor.extend(n)
        self.uv.extend(uv)
        return i

    def tri(self, a, b, c):
        self.idx.extend([a, b, c])

    def quad(self, a, b, c, d, n, uv_scale=(1, 1)):
        u0, v0 = self.vertex(a, n, (0, 0)), self.vertex(b, n, (uv_scale[0], 0))
        u1, v1 = self.vertex(c, n, (uv_scale[0], uv_scale[1])), self.vertex(d, n, (0, uv_scale[1]))
        self.tri(u0, u1, v1)
        self.tri(u0, v1, v0)


def material(name, color, roughness=0.8, metallic=0.0, double_sided=False):
    return {
        "name": name,
        "pbrMetallicRoughness": {
            "baseColorFactor": hex_rgb(color) + [1.0],
            "metallicFactor": metallic,
            "roughnessFactor": roughness,
        },
        "doubleSided": bool(double_sided),
    }


MAT = {
    "teak": material("teak", "#7a4d2b", 0.55),
    "dark_teak": material("dark_teak", "#5a3820", 0.6),
    "terracotta": material("terracotta", "#9a502f", 0.72),
    "laterite": material("laterite", "#a45b3d", 0.92),
    "stone": material("stone", "#b9b4a9", 0.85),
    "granite": material("granite", "#c9c6bf", 0.28),
    "brass": material("brass", "#c9a227", 0.32, 1.0),
    "steel": material("steel", "#a5a9ad", 0.38, 0.85),
    "fabric": material("fabric", "#8b7d6b", 0.98),
    "glass": material("glass", "#d7e9f2", 0.06, 0.0, True),
    "leaf": material("leaf", "#4f7a3a", 0.9, 0.0, True),
}


def add_box(m, x1, y1, z1, x2, y2, z2, uv=(1, 1)):
    faces = [
        ((x2, y1, z1), (x2, y1, z2), (x2, y2, z2), (x2, y2, z1), (1, 0, 0), (z2 - z1, y2 - y1)),
        ((x1, y1, z2), (x1, y1, z1), (x1, y2, z1), (x1, y2, z2), (-1, 0, 0), (z2 - z1, y2 - y1)),
        ((x1, y2, z1), (x2, y2, z1), (x2, y2, z2), (x1, y2, z2), (0, 1, 0), (x2 - x1, z2 - z1)),
        ((x1, y1, z2), (x2, y1, z2), (x2, y1, z1), (x1, y1, z1), (0, -1, 0), (x2 - x1, z2 - z1)),
        ((x1, y1, z2), (x2, y1, z2), (x2, y2, z2), (x1, y2, z2), (0, 0, 1), (x2 - x1, y2 - y1)),
        ((x2, y1, z1), (x1, y1, z1), (x1, y2, z1), (x2, y2, z1), (0, 0, -1), (x2 - x1, y2 - y1)),
    ]
    for a, b, c, d, n, (su, sv) in faces:
        k = [m.vertex(a, n, (0, 0)), m.vertex(b, n, (su, 0)), m.vertex(c, n, (su, sv)), m.vertex(d, n, (0, sv))]
        m.tri(k[0], k[1], k[2]); m.tri(k[0], k[2], k[3])


def add_cylinder(m, radius, height, segments=12, y0=0.0, radius_top=None):
    rt = radius if radius_top is None else radius_top
    bot, top = [], []
    for i in range(segments):
        a = 2 * math.pi * i / segments
        c, s = math.cos(a), math.sin(a)
        n = (c, 0, s)
        bot.append(m.vertex((radius * c, y0, radius * s), n, (i / segments, 0)))
        top.append(m.vertex((rt * c, y0 + height, rt * s), n, (i / segments, 1)))
    for i in range(segments):
        j = (i + 1) % segments
        m.tri(bot[i], bot[j], top[j]); m.tri(bot[i], top[j], top[i])
    cap0 = [m.vertex((0, y0, 0), (0, -1, 0), (0.5, 0.5))]
    cap1 = [m.vertex((0, y0 + height, 0), (0, 1, 0), (0.5, 0.5))]
    rb = [m.vertex((radius * math.cos(2 * math.pi * i / segments), y0, radius * math.sin(2 * math.pi * i / segments)), (0, -1, 0), (0, 0)) for i in range(segments)]
    rt2 = [m.vertex((rt * math.cos(2 * math.pi * i / segments), y0 + height, rt * math.sin(2 * math.pi * i / segments)), (0, 1, 0), (0, 0)) for i in range(segments)]
    for i in range(segments):
        j = (i + 1) % segments
        m.tri(cap0[0], rb[j], rb[i]); m.tri(cap1[0], rt2[i], rt2[j])


def add_tile(m, radius=0.11, length=0.28, arc=math.pi, segments=10):
    """Half-round Mangalore tile, length along X, convex side up."""
    rings = []
    for i in range(segments + 1):
        a = math.pi * (0.12 + 0.76 * i / segments)
        y, z = math.cos(a) * radius, math.sin(a) * radius
        n = (0, math.cos(a), math.sin(a))
        rings.append((y, z, n, i / segments))
    for i in range(segments):
        y0, z0, n0, u0 = rings[i]
        y1, z1, n1, u1 = rings[i + 1]
        a = m.vertex((-length / 2, y0, z0), n0, (0, u0))
        b = m.vertex((length / 2, y0, z0), n0, (1, u0))
        c = m.vertex((length / 2, y1, z1), n1, (1, u1))
        d = m.vertex((-length / 2, y1, z1), n1, (0, u1))
        m.tri(a, b, c); m.tri(a, c, d)


def add_sphere(m, radius=0.1, cx=0, cy=0, cz=0, rings=8, seg=12):
    grid = []
    for r in range(rings + 1):
        theta = math.pi * r / rings
        row = []
        for s in range(seg + 1):
            phi = 2 * math.pi * s / seg
            x = math.sin(theta) * math.cos(phi)
            y = math.cos(theta)
            z = math.sin(theta) * math.sin(phi)
            row.append(m.vertex((cx + radius * x, cy + radius * y, cz + radius * z), (x, y, z), (s / seg, r / rings)))
        grid.append(row)
    for r in range(rings):
        for s in range(seg):
            m.tri(grid[r][s], grid[r + 1][s], grid[r + 1][s + 1])
            m.tri(grid[r][s], grid[r + 1][s + 1], grid[r][s + 1])


def export_glb(path, meshes):
    """meshes: list of (Mesh, material dict)."""
    blob = bytearray()
    views, accessors, gltf_meshes, nodes = [], [], [], []
    materials = []
    mat_index = {}
    for m, mat in meshes:
        if mat["name"] not in mat_index:
            mat_index[mat["name"]] = len(materials)
            materials.append(mat)
        pos = b"".join(struct.pack("<3f", *m.pos[i:i + 3]) for i in range(0, len(m.pos), 3))
        nor = b"".join(struct.pack("<3f", *m.nor[i:i + 3]) for i in range(0, len(m.nor), 3))
        uv = b"".join(struct.pack("<2f", *m.uv[i:i + 2]) for i in range(0, len(m.uv), 2))
        use_uint = max(m.idx, default=0) > 65535
        idx = b"".join(struct.pack("<I" if use_uint else "<H", i) for i in m.idx)

        def view(data, target):
            while len(blob) % 4:
                blob.append(0)
            offset = len(blob)
            blob.extend(data)
            views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(data), "target": target})
            return len(views) - 1

        def accessor(v, count, dtype, ctype, mins=None, maxs=None):
            a = {"bufferView": v, "componentType": dtype, "count": count, "type": ctype}
            if mins:
                a["min"] = mins
                a["max"] = maxs
            accessors.append(a)
            return len(accessors) - 1

        pv = view(pos, 34962)
        mn = [min(m.pos[i::3]) for i in range(3)]
        mx = [max(m.pos[i::3]) for i in range(3)]
        pa = accessor(pv, len(m.pos) // 3, FLOAT, "VEC3", mn, mx)
        na = accessor(view(nor, 34962), len(m.nor) // 3, FLOAT, "VEC3")
        ua = accessor(view(uv, 34962), len(m.uv) // 2, FLOAT, "VEC2")
        ia = accessor(view(idx, 34963), len(m.idx), UINT if use_uint else USHORT, "SCALAR")
        gltf_meshes.append({
            "name": m.name,
            "primitives": [{
                "attributes": {"POSITION": pa, "NORMAL": na, "TEXCOORD_0": ua},
                "indices": ia,
                "material": mat_index[mat["name"]],
            }],
        })
        nodes.append({"name": m.name, "mesh": len(gltf_meshes) - 1})

    gltf = {
        "asset": {"version": "2.0", "generator": "VIZU build_karnataka_glb.py"},
        "scene": 0,
        "scenes": [{"name": path.stem, "nodes": list(range(len(nodes)))}],
        "nodes": nodes,
        "meshes": gltf_meshes,
        "materials": materials,
        "accessors": accessors,
        "bufferViews": views,
        "buffers": [{"byteLength": len(blob)}],
    }
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * ((4 - len(js) % 4) % 4)
    blob.extend(b"\0" * ((4 - len(blob) % 4) % 4))
    total = 12 + 8 + len(js) + 8 + len(blob)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, total))
        f.write(struct.pack("<I4s", len(js), b"JSON"))
        f.write(js)
        f.write(struct.pack("<I4s", len(blob), b"BIN\0"))
        f.write(blob)


def single(name, mat, path):
    m = Mesh(name, mat)
    return m, mat, path


# ---------------- Asset definitions ----------------
def build_all():
    out = {}

    def put(rel, meshes):
        p = BASE / rel
        export_glb(p, meshes)
        out[rel] = p.stat().st_size

    # Roof tile, rafter
    m = Mesh("tile", MAT["terracotta"]); add_tile(m)
    put("roofs/mangalore_tiles/tile_course.glb", [(m, MAT["terracotta"])])
    m = Mesh("rafter", MAT["teak"]); add_box(m, -1.25, -0.035, -0.035, 1.25, 0.035, 0.035)
    put("roofs/wooden_roof_frames/rafter.glb", [(m, MAT["teak"])])

    # Pillars
    m = Mesh("shaft", MAT["teak"])
    add_box(m, -0.15, 0.1, -0.15, 0.15, 2.15, 0.15)
    add_box(m, -0.2, 0, -0.2, 0.2, 0.1, 0.2)
    add_box(m, -0.2, 2.15, -0.2, 0.2, 2.28, 0.2)
    add_box(m, -0.24, 2.28, -0.24, 0.24, 2.36, 0.24)
    put("pillars/teak_pillars/simple.glb", [(m, MAT["teak"])])
    m = Mesh("carved_shaft", MAT["dark_teak"])
    add_box(m, -0.15, 0.1, -0.15, 0.15, 2.12, 0.15)
    for x in (-0.09, 0, 0.09):
        add_box(m, x - 0.012, 0.16, -0.157, x + 0.012, 2.06, -0.15)
        add_box(m, x - 0.012, 0.16, 0.15, x + 0.012, 2.06, 0.157)
    add_box(m, -0.21, 2.12, -0.21, 0.21, 2.24, 0.21)
    add_box(m, -0.25, 2.24, -0.25, 0.25, 2.36, 0.25)
    put("pillars/carved_pillars/carved.glb", [(m, MAT["dark_teak"])])

    # Door leaf
    m = Mesh("door_leaf", MAT["teak"])
    add_box(m, -0.45, 0, -0.02, 0.45, 2.02, 0.02)
    for y in (0.15, 0.75, 1.35):
        add_box(m, -0.36, y, 0.021, 0.36, y + 0.44, 0.026)
    knob = Mesh("knob", MAT["brass"]); add_sphere(knob, 0.028, 0.33, 1.0, 0.04)
    put("doors/teak_door.glb", [(m, MAT["teak"]), (knob, MAT["brass"])])

    # Window frame with glass
    frame = Mesh("window_frame", MAT["teak"])
    add_box(frame, -0.68, 0, -0.04, -0.61, 1.35, 0.04)
    add_box(frame, 0.61, 0, -0.04, 0.68, 1.35, 0.04)
    add_box(frame, -0.68, 1.28, -0.04, 0.68, 1.35, 0.04)
    add_box(frame, -0.68, 0, -0.04, 0.68, 0.07, 0.04)
    add_box(frame, -0.02, 0.07, -0.04, 0.02, 1.28, 0.04)
    glass = Mesh("glass", MAT["glass"]); add_box(glass, -0.61, 0.07, -0.005, 0.61, 1.28, 0.005)
    put("windows/wooden_window.glb", [(frame, MAT["teak"]), (glass, MAT["glass"])])

    # Flooring sample and laterite brick
    m = Mesh("stone_tile", MAT["stone"]); add_box(m, -0.5, 0, -0.5, 0.5, 0.025, 0.5)
    put("flooring/stone_tile.glb", [(m, MAT["stone"])])
    m = Mesh("laterite_brick", MAT["laterite"]); add_box(m, -0.2, 0, -0.1, 0.2, 0.1, 0.1)
    put("walls/laterite_brick.glb", [(m, MAT["laterite"])])

    # Furniture
    m = Mesh("sofa", MAT["fabric"])
    add_box(m, -1.0, 0.14, -0.45, 1.0, 0.38, 0.45)
    add_box(m, -1.0, 0.38, -0.45, -0.88, 0.84, 0.45)
    add_box(m, 0.88, 0.38, -0.45, 1.0, 0.84, 0.45)
    add_box(m, -1.0, 0.38, -0.45, 1.0, 0.84, -0.33)
    legs = Mesh("legs", MAT["teak"])
    for x in (-0.88, 0.88):
        for z in (-0.33, 0.33):
            base = len(legs.pos) // 3
            add_cylinder(legs, 0.026, 0.14, 8, 0)
            for i in range(base, len(legs.pos) // 3):
                legs.pos[i * 3] += x
                legs.pos[i * 3 + 2] += z
    put("furniture/sofa.glb", [(m, MAT["fabric"]), (legs, MAT["teak"])])

    m = Mesh("bed", MAT["teak"])
    add_box(m, -0.75, 0.12, -1.0, 0.75, 0.36, 1.0)
    add_box(m, -0.78, 0.36, -1.03, 0.78, 1.0, -0.94)
    linen = Mesh("bedding", MAT["granite"])
    add_box(linen, -0.72, 0.36, -0.94, 0.72, 0.56, 0.98)
    put("furniture/bed.glb", [(m, MAT["teak"]), (linen, MAT["granite"])])

    m = Mesh("dining_table", MAT["teak"])
    add_box(m, -0.8, 0.71, -0.45, 0.8, 0.76, 0.45)
    for x in (-0.66, 0.66):
        for z in (-0.31, 0.31):
            base = len(m.pos) // 3
            add_cylinder(m, 0.04, 0.71, 10, 0, 0.035)
            for i in range(base, len(m.pos) // 3):
                m.pos[i * 3] += x
                m.pos[i * 3 + 2] += z
    put("furniture/dining_table.glb", [(m, MAT["teak"])])

    m = Mesh("cabinet", MAT["teak"])
    add_box(m, -0.7, 0.08, -0.21, 0.7, 1.1, 0.21)
    add_box(m, -0.66, 0.14, 0.211, -0.02, 1.04, 0.218)
    add_box(m, 0.02, 0.14, 0.211, 0.66, 1.04, 0.218)
    hw = Mesh("handles", MAT["brass"]); add_sphere(hw, 0.017, -0.08, 0.62, 0.23)
    put("furniture/cabinet.glb", [(m, MAT["teak"]), (hw, MAT["brass"])])

    # Lighting
    m = Mesh("lamp", MAT["brass"])
    add_cylinder(m, 0.006, 0.62, 10, 0.02)
    add_cylinder(m, 0.11, 0.09, 16, 0.64, 0.06)
    globe = Mesh("globe", MAT["glass"]); add_sphere(globe, 0.1, 0, 0.78, 0)
    put("lighting/brass_lamp.glb", [(m, MAT["brass"]), (globe, MAT["glass"])])

    # Decoration
    pot = Mesh("pot", MAT["laterite"])
    add_cylinder(pot, 0.17, 0.34, 16, 0, 0.12)
    leaves = Mesh("leaves", MAT["leaf"])
    for a in range(9):
        ang = 2 * math.pi * a / 9
        r = 0.18 + 0.06 * (a % 3)
        add_sphere(leaves, 0.12 + 0.03 * (a % 2), math.cos(ang) * r, 0.55 + 0.14 * (a % 3), math.sin(ang) * r, 6, 8)
    put("decorations/potted_plant.glb", [(pot, MAT["laterite"]), (leaves, MAT["leaf"])])

    return out


def main():
    sizes = build_all()
    manifest = {
        "version": 1,
        "description": "Reusable Karnataka architecture assets. Real glTF 2.0 geometry, optional at runtime.",
        "categories": {
            "roofs": {
                "mangalore_tile": {"file": "roofs/mangalore_tiles/tile_course.glb", "fallback": "roofStructure", "style": ["coastal_karnataka", "malnad", "north_karnataka", "contemporary_karnataka"], "instanced": True, "preload": True},
                "wooden_rafter": {"file": "roofs/wooden_roof_frames/rafter.glb", "fallback": "ceilingBeams", "style": ["coastal_karnataka", "malnad"], "instanced": True},
            },
            "pillars": {
                "teak_pillar": {"file": "pillars/teak_pillars/simple.glb", "fallback": "pillar", "style": ["coastal_karnataka", "malnad", "contemporary_karnataka"], "instanced": True, "preload": True},
                "carved_pillar": {"file": "pillars/carved_pillars/carved.glb", "fallback": "pillar", "style": ["coastal_karnataka", "malnad"], "instanced": True, "preload": True},
            },
            "doors": {
                "teak_door": {"file": "doors/teak_door.glb", "fallback": "doorFrame", "style": ["coastal_karnataka", "malnad", "north_karnataka", "contemporary_karnataka"]},
            },
            "windows": {
                "wooden_window": {"file": "windows/wooden_window.glb", "fallback": "windowFrame", "style": ["coastal_karnataka", "malnad", "contemporary_karnataka"]},
            },
            "flooring": {
                "stone_tile": {"file": "flooring/stone_tile.glb", "fallback": None, "style": ["malnad", "north_karnataka"], "instanced": True},
            },
            "walls": {
                "laterite_brick": {"file": "walls/laterite_brick.glb", "fallback": None, "style": ["north_karnataka"], "instanced": True},
            },
            "furniture": {
                "sofa": {"file": "furniture/sofa.glb", "fallback": "vizuSofa", "style": ["contemporary_karnataka"], "preload": True},
                "bed": {"file": "furniture/bed.glb", "fallback": "vizuBed", "style": ["contemporary_karnataka"]},
                "dining_table": {"file": "furniture/dining_table.glb", "fallback": "diningTable", "style": ["contemporary_karnataka"]},
                "cabinet": {"file": "furniture/cabinet.glb", "fallback": "woodenCabinet", "style": ["coastal_karnataka", "malnad"]},
            },
            "lighting": {
                "brass_lamp": {"file": "lighting/brass_lamp.glb", "fallback": "hangingLamp", "style": ["coastal_karnataka", "malnad", "north_karnataka"]},
            },
            "decorations": {
                "potted_plant": {"file": "decorations/potted_plant.glb", "fallback": "pottedPlant", "style": ["coastal_karnataka", "malnad", "contemporary_karnataka"], "instanced": True, "preload": True},
            },
        },
    }
    (BASE / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"[done] {len(sizes)} GLBs, {sum(sizes.values()) / 1024:.0f} KiB")
    for rel, size in sizes.items():
        print(f"  {rel}: {size / 1024:.1f} KiB")


if __name__ == "__main__":
    main()
