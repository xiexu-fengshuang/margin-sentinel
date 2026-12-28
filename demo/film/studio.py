"""Shared output, units and Cycles settings for the illustrative camera moves."""
from __future__ import annotations

import argparse
import math
import os
from pathlib import Path

import bpy
from mathutils import Vector

OUT = Path(__file__).resolve().parents[1] / "out" / "contest-film" / "macro"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--shot", choices=["open", "end", "cover", "sheet"], default="open")
parser.add_argument("--start", type=int, default=0)
parser.add_argument("--stop", type=int)
parser.add_argument("--width", type=int, default=1920)
parser.add_argument("--samples", type=int, default=24)
parser.add_argument("--preview", action="store_true")
parser.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda", "optix"])
parser.add_argument("--resume", action="store_true")
args = parser.parse_args()
assert args.width % 16 == 0
OUT.mkdir(parents=True, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.render.resolution_percentage = 100
scene.render.resolution_x = args.width
scene.render.resolution_y = args.width * 9 // 16
scene.render.fps = 25
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"
scene.render.image_settings.compression = 12
scene.render.use_persistent_data = True
scene.cycles.samples = args.samples
scene.cycles.use_denoising = True
scene.cycles.denoiser = "OPENIMAGEDENOISE"
scene.cycles.use_adaptive_sampling = False
scene.cycles.max_bounces = 5
scene.cycles.diffuse_bounces = 2
scene.cycles.glossy_bounces = 4
scene.cycles.sample_clamp_indirect = 4
scene.cycles.seed = 37
scene.cycles.use_animated_seed = False
scene.render.threads_mode = "FIXED"
scene.render.threads = max(1, (os.cpu_count() or 4) // 2)
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.view_settings.exposure = 0.0
prefs = bpy.context.preferences.addons["cycles"].preferences
for backend in ["OPTIX", "CUDA"]:
    if args.device not in ("auto", backend.lower()):
        continue
    try:
        prefs.compute_device_type = backend
        prefs.refresh_devices()
        if any(d.type == backend for d in prefs.devices):
            for device in prefs.devices:
                device.use = device.type == backend
            scene.cycles.device = "GPU"
            print("Cycles", backend, [d.name for d in prefs.devices if d.use], flush=True)
            break
    except (TypeError, RuntimeError):
        pass
else:
    print("Cycles CPU", flush=True)
    scene.cycles.device = "CPU"
world = bpy.data.worlds.new("Studio")
world.use_nodes = True
scene.world = world
world.node_tree.nodes["Background"].inputs[0].default_value = (0.78, 0.8, 0.82, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.11


def surface(name, rgb, metal=0.0, rough=0.5, grain=0.0, freq=70):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, link = mat.node_tree.nodes, mat.node_tree.links.new
    bsdf = nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*rgb, 1)
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Roughness"].default_value = rough
    if grain:
        tex = nodes.new("ShaderNodeTexCoord")
        noise = nodes.new("ShaderNodeTexNoise")
        link(tex.outputs["Object"], noise.inputs["Vector"])
        noise.inputs["Scale"].default_value = freq
        noise.inputs["Detail"].default_value = 3
        noise.inputs["Roughness"].default_value = 0.63
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = grain
        bump.inputs["Distance"].default_value = 0.006
        link(noise.outputs["Fac"], bump.inputs["Height"])
        link(bump.outputs["Normal"], bsdf.inputs["Normal"])
        ramp = nodes.new("ShaderNodeValToRGB")
        for i, (pos, fac) in enumerate([(0.22, 0.52), (0.78, 1.36)]):
            ramp.color_ramp.elements[i].position = pos
            ramp.color_ramp.elements[i].color = (*[c * fac for c in rgb], 1)
        link(noise.outputs["Fac"], ramp.inputs["Fac"])
        link(ramp.outputs[0], bsdf.inputs["Base Color"])
    return mat


def finish(obj, material, bevel=0, segments=5):
    obj.data.materials.append(material)
    if bevel:
        mod = obj.modifiers.new("Edge", "BEVEL")
        mod.width, mod.segments, mod.harden_normals = bevel, segments, True
        mod = obj.modifiers.new("Normals", "WEIGHTED_NORMAL")
        mod.keep_sharp = True
    return obj


def box(loc, size, mat, bevel=.012):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.object
    obj.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(obj, mat, bevel)


def softbox(name, position, aim, watts, w, h, color):
    lamp = bpy.data.lights.new(name, "AREA")
    lamp.shape = "RECTANGLE"
    lamp.size, lamp.size_y = w, h
    lamp.energy, lamp.color = watts, color
    obj = bpy.data.objects.new(name, lamp)
    bpy.context.collection.objects.link(obj)
    obj.location = position
    obj.rotation_euler = (Vector(aim) - obj.location).to_track_quat("-Z", "Y").to_euler()
    return obj


camera = bpy.data.cameras.new("Macro")
obj = bpy.data.objects.new("Lens", camera)
bpy.context.collection.objects.link(obj)
scene.camera = obj
camera.clip_start = .5
camera.clip_end = 100
camera.sensor_width = 36
camera.dof.use_dof = True
camera.dof.aperture_blades = 9
camera.dof.aperture_fstop = .106
camera.lens = 105


def render(position):
    duration = {"open": 125, "end": 175, "cover": 1, "sheet": 150}[args.shot]
    stop = duration if args.stop is None else args.stop
    assert 0 <= args.start < stop <= duration
    for i in range(args.start, stop):
        name = f"{args.shot}-{i:04}.png"
        if args.preview:
            name = "draft-" + name
        dest = OUT / name
        if args.resume and dest.exists():
            continue
        position(.685 if args.shot == "cover" else i / (duration-1))
        scene.render.filepath = str(dest)
        bpy.ops.render.render(write_still=True)
