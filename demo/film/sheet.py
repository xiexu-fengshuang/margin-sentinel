"""Move the camera over the unmodified schematic printed on a drafting sheet.

Drawing units are the SVG export's coordinates after applying its viewBox.
One unit in the studio corresponds to ten millimetres for this shot.
"""
import math

import bpy
from mathutils import Vector
from studio import OUT, args, box, camera, finish, obj, render, scene, softbox, surface

assert args.shot == "sheet"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.cycles.max_bounces = 3
scene.cycles.diffuse_bounces = 1
scene.cycles.glossy_bounces = 2
scene.view_settings.exposure = .83
w, h = 1191, 908.5


def coord(x, y, z=0):
    return Vector(((x-w/2)/40, (h/2-y)/40, z))


# The actual SVG comes from the same report as the next on-screen selection.
drawing = bpy.data.images.load(str(OUT.parent / "drawing.png"))
assert tuple(drawing.size) == (7146, 5451)
paper = surface("Uncoated vellum", (.865, .85, .79), 0, .78, .31, 94)
tex = paper.node_tree.nodes.new("ShaderNodeTexImage")
tex.image = drawing
tex.interpolation = "Cubic"
bsdf = paper.node_tree.nodes["Principled BSDF"]
paper.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, 0))
sheet = bpy.context.object
sheet.dimensions = (w/40, h/40, 0)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
finish(sheet, paper)

edge = surface("Paper edge", (.77, .76, .735), 0, .765, .35, 92)
table = surface("Desk", (.027, .029, .028), .06, .62, .55, 32)
box((0, 0, -.009), (w/40, h/40, .017), edge, .003)
for i in range(3):
    leaf = box((.085*i, -.12, -.026-.018*i), (w/40, h/40, .017), edge, .004)
    leaf.rotation_euler.z = (-.041, .017, -.078)[i]
box((0, 0, -.18), (115, 115, .221), table, .019)

# Machined pencil, laid on the blank area just outside the two branches.
metal = surface("Brushed steel", (.48, .481, .47), .94, .257, .28, 138)
satin = surface("Anodised black", (.027, .026, .021), .68, .35, .25, 109)
red = surface("Vermilion enamel", (.62, .063, .022), .19, .29, .22, 110)
lead = surface("Graphite", (.022, .024, .026), .41, .42)
axis = Vector((.914, -.405, 0)).normalized()
nose = coord(711, 304, .442)


def turn(a, b, radius, mat, tip_radius=None, bevel=.004, sides=96):
    bpy.ops.mesh.primitive_cone_add(vertices=sides, radius1=radius,
                                    radius2=radius if tip_radius is None else tip_radius,
                                    depth=b-a, location=nose + axis*((a+b)/2))
    part = bpy.context.object
    part.rotation_euler = axis.to_track_quat("Z", "Y").to_euler()
    finish(part, mat, bevel)


turn(0, .159, .029, lead)
turn(.144, .53, .059, metal)
turn(.513, .66, .081, satin, .117)
turn(.65, 1.38, .146, metal, .375)
turn(1.368, 1.627, .379, metal, bevel=.022)
turn(1.619, 1.652, .356, satin)
turn(1.649, 4.994, .418, metal)
for j in range(74):
    a = 1.69 + .044*j
    turn(a, a+.026, .439, metal, bevel=.008)
turn(4.963, 5.11, .441, metal, bevel=.017)
turn(5.1, 5.33, .438, red)
turn(5.321, 5.396, .441, satin)
turn(5.39, 14.34, .441, satin, bevel=.012, sides=12)
turn(14.33, 14.97, .35, metal)

softbox("Window", (-7, 3.5, 23), (3, 2, 0), 3400, 15, 19, (1, .982, .928))
softbox("Glint", (15, 12, 9), (4, 2, 0), 950, 3, 15, (.92, .948, 1))
softbox("Fill", (7, -17, 14), (6, -5, 0), 758, 12, 8, (1, .988, .96))
camera.lens = 68
camera.clip_end = 180
camera.dof.aperture_fstop = .126


def position(t):
    # Arc from the title block towards the position of the C1 cell in the next shot.
    p = min(1, max(0, (t-.193)/.59))
    p = p**3 * (10+p*(6*p-15))
    # Settle the last few millimetres of travel before the handoff to the report.
    u = min(1, max(0, (t-.76)/.24))
    t += .24*u**3*(4-7*u+3*u*u)
    angle = math.radians(-10.8+9.2*p+1.6*t)
    elevation = math.radians(59+16*p+5*t)
    span = (941-521*p-73*t)/40
    aim = coord(842-186*p-30*t, 784-471.4*p-34*t)
    away = Vector((math.sin(angle)*math.cos(elevation),
                   -math.cos(angle)*math.cos(elevation), math.sin(elevation)))
    obj.location = aim + away*span*camera.lens/36
    obj.rotation_euler = (aim-obj.location).to_track_quat("-Z", "Y").to_euler()
    camera.dof.focus_distance = (obj.location-aim).length


render(position)
