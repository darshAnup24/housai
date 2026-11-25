#!/usr/bin/env python3
"""Optional Blender/Cycles pipeline for the Karnataka GLB library.

Blender is NOT required for the browser viewer: the viewer uses real Three.js
geometry and the GLBs are optional. This script is for artists who want Cycles
stills, a combined GLB export, or batch turntables of the reusable assets.

Examples (run with Blender's bundled Python):
  blender -b -P tools/blender_render.py -- --mode stills --asset pillars/carved_pillar
  blender -b -P tools/blender_render.py -- --mode batch --samples 32
  blender -b -P tools/blender_render.py -- --mode export --output docs/karnataka-library.glb

Modes:
  stills  three-quarter / front / detail stills of one asset (or a default sample)
  batch   one turntable still per manifest asset
  export  import every GLB, arrange it in a grid and export one combined GLB
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "assets" / "architecture" / "karnataka"
TEXTURES = ROOT / "assets" / "textures" / "pbr"
HDRI = ROOT / "assets" / "environment" / "hdri" / "noon_grass_1k.hdr"

# Material names written by tools/build_karnataka_glb.py → Poly Haven preset IDs.
MATERIAL_PRESETS = {
    "teak": "teak-wood", "dark_teak": "teak-wood",
    "terracotta": "mangalore-tiles", "laterite": "laterite-masonry",
    "stone": "natural-stone", "granite": "polished-granite",
    "brass": "brass", "steel": "steel",
    "fabric": "traditional-flooring", "glass": "glass", "leaf": "natural-stone",
}


def parse_args():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode", choices=("stills", "batch", "export"), default="stills")
    p.add_argument("--asset", help="manifest asset in the form category/key")
    p.add_argument("--output", default=str(ROOT / "docs" / "screenshots" / "cycles"))
    p.add_argument("--samples", type=int, default=64)
    p.add_argument("--resolution", type=int, default=960)
    return p.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])


def require_bpy():
    try:
        import bpy  # noqa: F401
        return bpy
    except ImportError:
        raise SystemExit("Blender is required for this optional tool. The browser viewer does not need it.")


def load_manifest():
    return json.loads((BASE / "manifest.json").read_text())


def iter_assets(manifest):
    for category, entries in manifest.get("categories", {}).items():
        for key, entry in entries.items():
            yield f"{category}/{key}", entry


def find_asset(manifest, wanted):
    if not wanted:
        for name, entry in iter_assets(manifest):
            if name == "pillars/carved_pillar":
                return name, entry
        return next(iter_assets(manifest))
    for name, entry in iter_assets(manifest):
        if name == wanted:
            return name, entry
    raise SystemExit(f"Unknown asset {wanted!r}; use one of: " + ", ".join(n for n, _ in iter_assets(manifest)))


def clear_scene(bpy):
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.images):
        for item in list(block):
            if item.users == 0:
                block.remove(item)


def import_asset(bpy, entry):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(BASE / entry["file"]))
    return [o for o in bpy.data.objects if o not in before]


def node_input(node, *names):
    for name in names:
        socket = node.inputs.get(name)
        if socket is not None:
            return socket
    return None


def attach_pbr(bpy, material):
    """Attach CC0 Poly Haven maps when a matching preset exists (optional)."""
    preset = MATERIAL_PRESETS.get(material.name)
    if not preset or not (TEXTURES / preset / "basecolor.jpg").exists():
        return
    if not material.use_nodes:
        material.use_nodes = True
    if not material.node_tree:
        return
    nodes = material.node_tree.nodes
    principled = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not principled:
        return
    links = material.node_tree.links

    def texture(channel, socket_names):
        # Index files are flat (basecolor.jpg) or nested (512/basecolor.jpg).
        candidates = [TEXTURES / preset / f"{channel}.jpg",
                      TEXTURES / preset / "512" / f"{channel}.jpg"]
        path = next((c for c in candidates if c.exists()), None)
        if not path or not path.exists() or not node_input(principled, *socket_names):
            return None
        image = bpy.data.images.load(str(path), check_existing=True)
        if channel != "basecolor":
            try:
                image.colorspace_settings.name = "Non-Color"
            except (TypeError, AttributeError):
                pass
        node = nodes.new("ShaderNodeTexImage")
        node.image = image
        node.label = f"CC0 {preset}/{channel}"
        links.new(node.outputs["Color"], node_input(principled, *socket_names))
        return node

    texture("basecolor", ("Base Color",))
    rough = texture("roughness", ("Roughness",))
    if rough:
        link = next((l for l in links if l.to_socket == node_input(principled, "Roughness")), None)
        if link:
            links.remove(link)
            links.new(rough.outputs["Color"], node_input(principled, "Roughness"))
    normal_tex = texture("normal", ())
    if normal_tex:
        normal = nodes.new("ShaderNodeNormalMap")
        normal.inputs["Strength"].default_value = 0.7
        links.new(normal_tex.outputs["Color"], normal.inputs["Color"])
        links.new(normal.outputs["Normal"], node_input(principled, "Normal"))


def setup_world(bpy):
    world = bpy.data.worlds.new("VIZU sky") if not bpy.data.worlds else bpy.data.worlds[0]
    bpy.context.scene.world = world
    world.use_nodes = True
    bg = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None)
    if bg and HDRI.exists():
        tex = world.node_tree.nodes.new("ShaderNodeTexEnvironment")
        tex.image = bpy.data.images.load(str(HDRI))
        world.node_tree.links.new(tex.outputs["Color"], bg.inputs["Color"])
        bg.inputs["Strength"].default_value = 0.7


def setup_stage(bpy, objects, resolution):
    from mathutils import Vector

    points = [o.matrix_world.translation.copy() for o in objects if o.type == "MESH"]
    center = sum(points, Vector()) / max(len(points), 1)
    span = max([(p - center).length for p in points] or [1.0], default=1.0)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.render.resolution_x = scene.render.resolution_y = resolution
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    try:
        scene.view_settings.view_transform = "AgX"
    except (TypeError, AttributeError):
        scene.view_settings.view_transform = "Filmic"

    ground = bpy.data.meshes.new("ground")
    ground.from_pydata([(-span * 3, -span * 3, -0.02), (span * 3, -span * 3, -0.02),
                        (span * 3, span * 3, -0.02), (-span * 3, span * 3, -0.02)], [], [(0, 1, 2, 3)])
    floor = bpy.data.objects.new("ground", ground)
    scene.collection.objects.link(floor)

    key = bpy.data.lights.new("sky key", "AREA")
    key.energy = 900 * max(span, 1)
    key.shape = "DISK"
    key.size = span * 4
    key_obj = bpy.data.objects.new("sky key", key)
    key_obj.location = center + Vector((span * 2, -span * 2, span * 3))
    key_obj.rotation_euler = (Vector(center) - key_obj.location).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(key_obj)

    fill = bpy.data.lights.new("bounce", "AREA")
    fill.energy = 250 * max(span, 1)
    fill.size = span * 3
    fill_obj = bpy.data.objects.new("bounce", fill)
    fill_obj.location = center + Vector((-span * 2, span, span))
    fill_obj.rotation_euler = (Vector(center) - fill_obj.location).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(fill_obj)

    camera_data = bpy.data.cameras.new("VIZU camera")
    camera = bpy.data.objects.new("VIZU camera", camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    return center, span


def point_camera(bpy, center, distance, azimuth, elevation=0.28):
    from mathutils import Vector

    camera = bpy.context.scene.camera
    camera.location = center + Vector((
        math.cos(azimuth) * distance,
        math.sin(azimuth) * distance,
        distance * elevation,
    ))
    camera.rotation_euler = (Vector(center) - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera.data.lens = 50


def render_to(bpy, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    print(f"[VIZU] rendered {path}")


def main():
    args = parse_args()
    bpy = require_bpy()
    manifest = load_manifest()
    output = Path(args.output)

    if args.mode == "export":
        clear_scene(bpy)
        for i, (_name, entry) in enumerate(iter_assets(manifest)):
            objects = import_asset(bpy, entry)
            offset = (i % 5) * 3.0, (i // 5) * 3.0, 0
            for obj in objects:
                obj.location.x += offset[0]
                obj.location.y += offset[1]
        output.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.object.select_all(action="SELECT")
        bpy.ops.export_scene.gltf(filepath=str(output), export_format="GLB")
        print(f"[VIZU] exported combined GLB {output}")
        return

    if args.mode == "batch":
        for name, entry in iter_assets(manifest):
            clear_scene(bpy)
            objects = import_asset(bpy, entry)
            for material in bpy.data.materials:
                attach_pbr(bpy, material)
            setup_world(bpy)
            center, span = setup_stage(bpy, objects, args.resolution)
            bpy.context.scene.cycles.samples = args.samples
            point_camera(bpy, center, span * 4, math.radians(35))
            render_to(bpy, output / (name.replace("/", "_") + ".png"))
        return

    name, entry = find_asset(manifest, args.asset)
    clear_scene(bpy)
    objects = import_asset(bpy, entry)
    for material in bpy.data.materials:
        attach_pbr(bpy, material)
    setup_world(bpy)
    center, span = setup_stage(bpy, objects, args.resolution)
    bpy.context.scene.cycles.samples = args.samples
    views = (("three_quarter", 35, 0.28), ("front", 0, 0.12), ("detail", 70, 0.45))
    for label, azimuth, elevation in views:
        point_camera(bpy, center, span * (3 if label == "detail" else 4), math.radians(azimuth), elevation)
        render_to(bpy, output / f"{name.replace('/', '_')}_{label}.png")


if __name__ == "__main__":
    main()
