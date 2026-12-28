"""Original 1206 resistor close-up for MarginSentinel. Dimensions are in mm.

Use the bpy wheel in a separate Python environment. See demo/README.md.
This stage renders illustrative geometry, never EDA or measurement evidence.
"""
import math
import os
from pathlib import Path

import bpy
from mathutils import Vector
from studio import args, box, camera, finish, obj, render, softbox, surface

assert args.shot in ("open", "end", "cover")
mask = surface("Charcoal solder mask", (.018, .022, .021), .04, .47, .38, 77)
alumina = surface("Alumina", (.55, .52, .46), .01, .50, .32, 94)
carbon = surface("Thick film coating", (.018, .020, .019), .01, .53, .62, 105)
print_ink = surface("Ceramic ink", (.84, .81, .72), 0, .47, .33)
silk = surface("PCB ink", (.66, .65, .57), 0, .51, .42)
tin = surface("Satin tin", (.60, .60, .57), .93, .34, .45, 100)
solder = surface("Reflow", (.68, .69, .68), .97, .205, .16, 28)
gold = surface("Immersion gold", (.85, .48, .155), .93, .295, .38)
hole = surface("Drill", (.002, .002, .002), .1, .78)
brown = surface("Ceramic dielectric", (.34, .16, .06), .1, .44, .21)
FR4 = surface("Edge", (.155, .104, .037), .01, .62, .52)


def disk(x, y, radius, z, mat):
    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=radius, depth=.02, location=(x, y, z-.01))
    return finish(bpy.context.object, mat, .006)


def via(x, y, r=.18):
    disk(x, y, r, .041, gold)
    disk(x, y, r*.55, .043, hole)


def strokes(points, z, thickness, mat, cyclic=False):
    shape = bpy.data.curves.new("Line", type="CURVE")
    shape.dimensions = "3D"
    shape.resolution_u = 3
    shape.bevel_depth = thickness / 2
    shape.bevel_resolution = 4
    shape.use_fill_caps = True
    line = shape.splines.new("POLY")
    line.points.add(len(points)-1)
    for p, (x, y) in zip(line.points, points):
        p.co = (x, y, z, 1)
    line.use_cyclic_u = cyclic
    obj = bpy.data.objects.new("Stroke", shape)
    bpy.context.collection.objects.link(obj)
    return finish(obj, mat)


def trace(points, width=.17):
    # Copper under the mask has a small, flat raised profile.
    for (x, y), (x1, y1) in zip(points, points[1:]):
        bar = box(((x+x1)/2, (y+y1)/2, .002),
                  (math.hypot(x-x1, y-y1)+.02, width, .042), mask, .018)
        bar.rotation_euler.z = math.atan2(y1-y, x1-x)
    for x, y in points[1:-1]:
        disk(x, y, width*.5, .023, mask)


# Use a local typeface for engraved numbers only. No font data is redistributed.
font_path = Path(os.getenv("MARKING_FONT", "C:/Windows/Fonts/bahnschrift.ttf"))
marking = bpy.data.fonts.load(str(font_path)) if font_path.is_file() else None
legend_path = Path(os.getenv("LEGEND_FONT", "C:/Windows/Fonts/arialbd.ttf"))
legend = bpy.data.fonts.load(str(legend_path)) if legend_path.is_file() else None


def text(label, x, y, z, size, mat, stretch=1.0, spacing=1.0):
    curve = bpy.data.curves.new(label, "FONT")
    if marking and label == '103':
        curve.font = marking
    elif legend:
        curve.font = legend
    curve.body, curve.size, curve.space_character = label, size, spacing
    curve.align_x, curve.align_y = "CENTER", "CENTER"
    curve.extrude = .003
    curve.bevel_depth, curve.bevel_resolution = .0018, 2
    obj = bpy.data.objects.new(label, curve)
    bpy.context.collection.objects.link(obj)
    obj.location, obj.scale.x = (x, y, z), stretch
    return finish(obj, mat)


def fillet(sign):
    # Concave tin meniscus. Slightly shorter and lower at the two shoulders.
    profile = [(1.53, .055), (1.555, .37), (1.593, .50), (1.61, .41),
               (1.65, .31), (1.75, .19), (1.88, .131), (2.08, .105),
               (2.162, .071), (2.15, .054), (2, .053), (1.75, .053)]
    stations = [-1, -.98, -.90, -.83, -.58, -.25, .18, .46, .8, .92, .98, 1]
    verts, faces = [], []
    n = len(profile)
    for j, t in enumerate(stations):
        for i, (x, z) in enumerate(profile):
            u, v = x + .007*math.sin(t*6+.3*i), .058 + (z-.058)*(1-.7*t**10+.036*math.sin(5*t))
            verts.append((sign*(u-.13*t**8), t*.874, v))
            if j:
                a, b = j*n+i, j*n+(i+1) % n
                face = (a-n, a, b, b-n)
                faces.append(face if sign == 1 else face[::-1])
    mesh = bpy.data.meshes.new("Meniscus")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new("Meniscus", mesh)
    bpy.context.collection.objects.link(obj)
    obj.modifiers.new("Surface tension", "SUBSURF").render_levels = 3
    for f in mesh.polygons:
        f.use_smooth = True
    finish(obj, solder)


box((0, 0, -.82), (32, 28, 1.6), FR4)
box((0, 0, -.035), (32, 28, .07), mask)
# The central part is a 3.2 mm by 1.6 mm nominal thick-film resistor.
box((0, 0, .353), (3.14, 1.586, .441), alumina, .044)
box((0, 0, .556), (2.60, 1.572, .158), carbon, .059)
for sign in [-1, 1]:
    box((sign*1.632, 0, .036), (1.15, 1.834, .063), gold, .026)
    box((sign*1.382, 0, .365), (.45, 1.617, .553), tin, .053)
    fillet(sign)
    for dy in (-.81, .81):
        box((sign*1.385, dy, .146), (.591, .153, .181), solder, .064)
    strokes([(sign*1.195, -1.06), (sign*2.335, -1.06),
             (sign*2.335, -.484)], .006, .075, silk)
    strokes([(sign*1.195, 1.06), (sign*2.335, 1.06),
             (sign*2.335, .484)], .006, .075, silk)
text("103", .015, .028, .637, 1.24, print_ink, .958, 1.145)
text("R1", -.02, -1.129, .011, .724, silk, 1.0, 1.07)

# The surrounding mask, pads and passive parts are illustrative.
trace([(-1.5, 0), (-2.77, 0), (-3.48, .71), (-3.48, 3.6), (-2.13, 4.95), (-2.13, 9)], .31)
trace([(1.3, 0), (3.67, 0), (4.78, 1.11), (4.78, 8)], .35)
trace([(0, 3.35), (0, 2.01), (.55, 1.46), (2.486, 1.46), (3.1, .846), (3.1, 0)], .229)
trace([(-2.24, 0), (-2.83, -.59), (-2.83, -1.59), (-1.89, -2.53), (.65, -2.53)], .17)
for j in range(3):
    trace([(-6-.38*j, 6+j), (-6-.38*j, 4+j*.53), (-4.4-j*.38, 2.4+j*.53), (-4.4-j*.38, 1+j*.15),
           (-3.48-j*.38, .08+j*.15), (-3.48-j*.38, -1.85-j*.15),
           (-1.6-j*.23, -3.73-j*.40), (1.8, -3.73-j*.40)], .13)
via(.62, -2.53, .222)
via(-3.48, 2.28)
via(3.14, .006, .246)
for j in range(4):
    via(1.82, -3.73-j*.4, .163)
    via(4.19, 1.48+j*.6, .173)
    trace([(3.6 if j else 3, -1.17-j*.49), (4.3, -1.17-j*.49), (6.66, -3.53-j*.49)])
for x, y, label in [(-1.38, 2.92, "C1"), (1.52, 2.92, "C2"), (4.164, -3.49, "C3")]:
    box((x, y, .422), (1.73, 1.21, .691), brown, .092)
    for d in [-1, 1]:
        box((x+d*.894, y, .036), (.88, 1.439, .059), tin, .026)
        box((x+d*.791, y, .424), (.462, 1.256, .735), tin, .07)
    text(label, x, y+1.161, .032, .615, silk)
for side in [-1, 1]:
    for i in range(7):
        box((side*3.523, 5.07+i*.864, .05), (1.341, .501, .091), gold)
        box((side*3.3, 5.07+i*.864, .259), (.693, .346, .42), tin, .067)
box((0, 7.67, .836), (6.023, 6.38, 1.271), carbon, .213)
trace([(2.09, -1.835), (2.59, -1.835), (3.255, -1.17)], .16)
trace([(-2.2, 1.71), (-2.2, 2.77)], .20)
for x, y in [(2.09, -1.835), (-2.2, 1.71)]:
    disk(x, y, .344, .045, gold)


softbox("Large silk", (3.87, 2.85, 6.9), (0, 0, 0), 360, 4.5, 4.5, (1, .97, .92))
softbox("Strip", (-4.511, .51, 2.17), (0, 0, .6), 112, 4.2, .82, (.81, .899, 1))
softbox("Rim", (6.3, 3.8, 1.33), (0, -1.5, .43), 173, 6.7, 1.34, (1, .744, .479))
softbox("Bounce", (.9, -6.2, 4.315), (0, 0, .6), 146, 6.232, 2.029, (.934, .961, 1))

def position(t):
    angle = math.radians(-19.5 + t*4.3)
    elevation = math.radians(49 + t*10.0)
    span = 7.69 + 1.14*t
    if args.shot == "end":
        angle = math.radians(16.5 - 3*t)
        elevation = math.radians(82 - t*7.3)
        span = 11.72 - 2.0*t
        camera.dof.aperture_fstop = .143
    horizontal = Vector((math.cos(angle), math.sin(angle), 0))
    aim = Vector((0, 0, .622)) - horizontal * (.204*span)
    away = Vector((math.sin(angle)*math.cos(elevation),
                   -math.cos(angle)*math.cos(elevation), math.sin(elevation)))
    obj.location = aim + away*span*camera.lens/36
    obj.rotation_euler = (aim - obj.location).to_track_quat("-Z", "Y").to_euler()
    camera.dof.focus_distance = (obj.location - aim).length


render(position)
