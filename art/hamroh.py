"""Run blender -b -t 2 --factory-startup --python art/hamroh.py from the repository root.
Y is height in the web rig. The conversion here gives Blender a Z-up, metre-scale assembly.
"""

from math import cos, sin, pi
from pathlib import Path
import bpy
from mathutils import Vector

root = Path(__file__).resolve().parents[1]
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def v(x, y, z):
    return Vector((x, -z, y)) * 0.001


def material(name, color, metal=0.0, rough=0.38, lit=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bs = mat.node_tree.nodes.get("Principled BSDF")
    rgb = [(int(color[i : i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4)] + [1]
    bs.inputs["Base Color"].default_value = rgb
    bs.inputs["Metallic"].default_value = metal
    bs.inputs["Roughness"].default_value = rough
    if lit:
        bs.inputs["Emission Color"].default_value = rgb
        bs.inputs["Emission Strength"].default_value = lit
    mat.diffuse_color = rgb
    return mat


pearl = material("Zirconia", "DFE5F3", 0.18, 0.26)
titan = material("Satin titanium", "8494AC", 0.67, 0.29)
dark = material("Gunmetal", "32445A", 0.54, 0.33)
rubber = material("Graphite", "101827", 0.14, 0.51)
glass = material("Obsidian visor", "09162A", 0.34, 0.12)
led = material("Ice blue", "47CFFF", 0.1, 0.23, 2)
gold = material("Brushed brass", "C29A64", 0.52, 0.32)
lamp = material("Warm cove", "FFC786", 0.1, 0.32, 1.6)
wall = material("Slate", "243043", 0.05, 0.7)
wood = material("Walnut", "442D26", 0.05, 0.53)
leather = material("Nappa", "161D29", 0.06, 0.48)
green = material("Foliage", "275942", 0, 0.58)
paper = material("Ivory", "D4C6AA")
desk = material("Smoked stone", "354154", 0.2, 0.22)
groups = {}


def group(name, x, y, z):
    global current
    current = name
    groups[name] = (v(x, y, z), [])


def finish(obj, m):
    obj.data.materials.append(m)
    groups[current][1].append(obj)
    return obj


def box(m, x, y, z, w, h, d, b=0, rz=0, rx=0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=v(x, y, z))
    o = bpy.context.object
    o.scale = (w * 0.001, d * 0.001, h * 0.001)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if b:
        mod = o.modifiers.new("Radii", "BEVEL")
        mod.width = b * 0.001
        mod.segments = 3
        mod.harden_normals = True
        bpy.ops.object.modifier_apply(modifier=mod.name)
    o.rotation_euler = (rx, -rz, 0)
    return finish(o, m)


def oval(m, x, y, z, a, b, c, r=0):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=14, location=v(x, y, z))
    o = bpy.context.object
    o.scale = (a * 0.001, c * 0.001, b * 0.001)
    o.rotation_euler[1] = -r
    for p in o.data.polygons:
        p.use_smooth = True
    return finish(o, m)


def loft(m, rows, power=0.76, x=0, z=0):
    verts = []
    faces = []
    n = 36

    def sp(q):
        return (1 if q > 0 else -1) * abs(q) ** power

    for j, (y, w, d) in enumerate(rows):
        for i in range(n):
            a = i * 2 * pi / n
            verts.append(v(x + w * sp(sin(a)), y, z + d * sp(cos(a))))
            if j:
                a = (j - 1) * n + i
                b = (j - 1) * n + (i + 1) % n
                faces.append((a, b, b + n, a + n))
    faces.extend([tuple(reversed(range(n))), tuple(range(len(verts) - n, len(verts)))])
    data = bpy.data.meshes.new(current)
    data.from_pydata(verts, [], faces)
    data.update()
    for f in list(data.polygons)[:-2]:
        f.use_smooth = True
    o = bpy.data.objects.new(current, data)
    scene.collection.objects.link(o)
    return finish(o, m)


group("Cabinet", 0, 0, 0)
box(wall, 836, -420, -975, 4700, 3100, 100)
box(wood, 836, -1845, 0, 4800, 80, 3000)
box(wall, 836, 800, 0, 4800, 60, 3000)
for s in [-1, 1]:
    box(wood, 836 + s * 1950, -420, 0, 100, 2600, 2800)
    box(rubber, 836 + s * 1090, -300, -875, 1190, 2500, 90)
    for i in range(34):
        box(wood, 836 + s * (558 + 32 * i), -400, -789, 19, 2400, 95, 4)
    for offset in (432, 505, 927):
        box(gold, 836 + s * offset, -300, -740, 9, 2300, 42, 3)
    box(lamp, 836 + s * 525, -300, -721, 12, 2300, 24, 4)
    box(dark, 836 + s * 472, -300, -769, 51, 2300, 45, 5)
box(rubber, 836, -829, -665, 3700, 260, 100)
box(gold, 836, -704, -602, 3350, 4, 6)
# Stitched chair and seat
box(leather, 846, -618, -206, 634, 573, 117, 57)
for i in range(5):
    box(leather, 846 + (i - 2) * 117, -612, -161, 115, 538, 63, 30)
for s in [-1, 1]:
    box(titan, 846 + 317 * s, -611, -222, 26, 479, 57, 11)
    box(gold, 846 + 296 * s, -608, -164, 3, 455, 4)
box(leather, 846, -955, 0, 650, 110, 625, 54)
box(dark, 846, -1400, -100, 130, 855, 130, 30)
# Real extruded table, gently angled towards the viewer.
box(desk, 836, -922, 260, 4200, 62, 910, 22, rx=0.15)
box(gold, 836, -973, 710, 4200, 6, 10, 2)
for s in [-1, 1]:
    box(wood, 836 + s * 745, -1400, 100, 135, 930, 600, 22)
box(rubber, 201, -919, 520, 318, 49, 167, 13, rx=0.15)
box(paper, 201, -924, 530, 311, 27, 168, 8, rx=0.15)
box(wood, 201, -900, 522, 322, 11, 179, 5, rx=0.15)
box(gold, 183, -888, 557, 179, 11, 12, 5, 0.045)
box(glass, 175, -887, 559, 138, 13, 14, 5, 0.045)
box(titan, 1510, -919, 497, 427, 18, 265, 8, rx=0.15)
box(dark, 1515, -897, 479, 353, 14, 156, 5, rx=0.15)
box(titan, 1550, -776, 595, 388, 282, 18, 8, rx=-0.22)
box(dark, 1550, -776, 608, 382, 276, 8, 4, rx=-0.22)
# Tall planter behind the screen
loft(gold, [(-852, 60, 60), (-620, 82, 82), (-601, 79, 79)], 1, 1550, -440)
for i in range(13):
    a = 2 * pi * i / 13
    oval(
        green,
        1550 + 72 * sin(a),
        -475 + 52 * cos(a * 3),
        -445 + 64 * cos(a),
        22,
        149,
        23,
        -0.85 * sin(a),
    )
# Torso & ceramic helmet, articulated on the same pivots as the voice rig
group("Torso", 846, -600, 0)
loft(rubber, [(-195, 128, 95), (-120, 185, 128), (96, 222, 135), (162, 175, 97), (194, 98, 80)])
loft(
    pearl,
    [
        (-122, 144, 106),
        (-103, 165, 128),
        (-64, 199, 151),
        (50, 216, 159),
        (117, 200, 145),
        (153, 166, 119),
        (177, 109, 86),
    ],
)
loft(dark, [(159, 128, 98), (177, 120, 95), (184, 102, 90)])
loft(rubber, [(170, 87, 70), (260, 69, 59)], 0.9, z=28)
for i in range(4):
    y = 188 + i * 15
    loft(titan, [(y, 80 - i * 3, 72), (y + 4, 80 - i * 3, 72)], 1, z=35)
for s in [-1, 1]:
    box(led, 161 * s, 56, 126, 5, 122, 6, 2, -s * 0.13)
    box(titan, 149 * s, -59, 128, 11, 121, 10, 4, -s * 0.54)
    box(led, 153 * s, -126, 108, 7, 68, 6, 3, s * 0.63)
# Architectural insignia
for y, w in [(12, 92), (19, 82), (63, 92)]:
    box(led, 0, y, 163, w, 4, 4, 1)
for x in [-38, -19, 0, 19, 38]:
    box(led, x, 41, 163, 5, 40, 4, 1)
for s in [-1, 1]:
    box(led, 20 * s, 74, 163, 48, 5, 4, 1, -s * 0.42)
box(led, 0, 91, 163, 3, 16, 4)
box(led, 9, 96, 163, 15, 7, 4)
group("Helmet", 846, -313, 85)
loft(
    pearl,
    [
        (-48, 31, 36),
        (-40, 61, 64),
        (-13, 98, 98),
        (25, 122, 114),
        (82, 138, 130),
        (144, 141, 133),
        (189, 127, 121),
        (227, 107, 102),
        (254, 69, 73),
        (269, 23, 26),
    ],
    0.83,
)
loft(
    glass,
    [
        (-22, 30, 19),
        (-10, 65, 36),
        (27, 97, 54),
        (65, 108, 65),
        (120, 111, 65),
        (149, 105, 61),
        (160, 87, 54),
    ],
    0.7,
    z=70,
)
box(led, 0, 187, 123, 39, 6, 6, 3)
for s in [-1, 1]:
    oval(dark, s * 134, 96, 1, 24, 64, 56)
    oval(led, s * 149, 96, 3, 9, 49, 49)
    oval(titan, s * 156, 96, 3, 6, 43, 42)
group("Pelvis", 846, -830, 0)
loft(dark, [(-96, 168, 119), (-60, 183, 126), (18, 142, 117), (81, 150, 122)])
loft(pearl, [(-101, 141, 98), (-80, 181, 117), (-63, 190, 136), (-25, 164, 131)])
for i in range(4):
    y = 4 + 22 * i
    loft(titan, [(y, 151, 118), (y + 7, 152, 122)], 0.75)
box(led, 0, -8, 125, 86, 5, 8, 2)
for s, tag in [(-1, "L"), (1, "R")]:
    group("Thigh" + tag, 846 + s * 105, -931, 0)
    oval(dark, 0, -7, 0, 98, 99, 93)
    loft(pearl, [(-330, 60, 66), (-318, 72, 79), (-143, 94, 102), (-93, 95, 100), (-62, 82, 79)])
    box(dark, s * 60, -189, 81, 18, 172, 13, 6, s * 0.062)
    box(led, s * 60, -193, 89, 4, 123, 5, 2, s * 0.062)
    group("Shin" + tag, 846 + s * 105, -1316, 0)
    oval(dark, 0, 0, 0, 87, 91, 83)
    oval(pearl, 0, -7, 64, 73, 73, 40)
    box(led, 0, -22, 105, 58, 5, 4, 2)
    loft(pearl, [(-366, 62, 69), (-337, 72, 78), (-133, 88, 90), (-87, 78, 69)])
    loft(dark, [(-355, 71, 76), (-338, 74, 79)])
    box(titan, 0, -216, 85, 39, 185, 13, 6)
    box(led, 0, -206, 94, 5, 137, 4, 2)
    group("Boot" + tag, 846 + s * 105, -1705, 0)
    oval(rubber, 0, -6, 0, 66, 62, 65)
    loft(pearl, [(-104, 97, 153), (-69, 102, 151), (-49, 95, 136), (-24, 75, 92)], 0.69, z=62)
    loft(dark, [(-120, 93, 145), (-113, 104, 156), (-96, 103, 155)], 0.69, z=62)
    group("Upper" + tag, 846 + s * 284, -501, 15)
    oval(dark, s * 12, -33, 3, 80, 90, 84)
    oval(pearl, s * 17, 5, 17, 85, 73, 85)
    box(led, s * 37, -6, 100, 51, 7, 6, 3, -s * 0.3)
    oval(pearl, s * 75, -166, 62, 65, 145, 66, s * 0.39)
    group("Fore" + tag, 846 + s * 399, -781, 127)
    oval(dark, 0, 0, 0, 58, 64, 61)
    oval(pearl, -s * 119, -13, 57, 164, 63, 64, s * 0.12)
    box(led, -s * 125, 3, 122, 108, 6, 5, 2, s * 0.12)
    group("Palm" + tag, 846 + s * 144, -812, 229)
    oval(dark, -s * 49, 0, 0, 72, 48, 40)
    for digit in range(4):
        oval(pearl, -s * 112, digit * 23 - 32, 22, 69, 11, 15)
# Batch by joint, leaving individual materials independently editable.
bpy.ops.object.select_all(action="DESELECT")
for name, (pivot, objects) in groups.items():
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.join()
    obj = bpy.context.object
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    obj.name = name
    obj.location = pivot
    obj.select_set(False)
bpy.ops.wm.save_as_mainfile(filepath="/tmp/Hamroh-Studio.blend", compress=True)
# The site already has texture-mapped articulated upper armour and a live
# expressive visor. Keep this alternative in the source, never draw both.
for obj in scene.objects:
    obj.select_set(obj.name.startswith(("Cabinet", "Pelvis", "Thigh", "Shin", "Boot")))
bpy.ops.export_scene.gltf(
    use_selection=True,
    filepath=str(root / "apps/web/public/humanoid/studio.glb"),
    export_format="GLB",
    export_yup=True,
    export_cameras=False,
    export_lights=False,
)
