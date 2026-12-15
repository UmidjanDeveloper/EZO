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
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=24, ring_count=14, location=v(x, y, z)
    )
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
# Recessed desk front for portrait cameras looking below the work surface.
box(leather, 836, -1400, 605, 4100, 851, 85, 24)
box(wood, 836, -1320, 650, 4000, 635, 28, 14)
for side in (-1, 1):
    box(gold, 836 + side * 493, -1318, 668, 4, 620, 6, 2)
box(gold, 836, -1002, 670, 3200, 4, 7, 2)
# Real extruded table, gently angled towards the viewer.
box(desk, 836, -922, 260, 4200, 62, 910, 22, rx=0.15)
box(gold, 836, -973, 710, 4200, 6, 10, 2)
for s in [-1, 1]:
    box(wood, 836 + s * 745, -1400, 100, 135, 930, 600, 22)
box(rubber, 201, -893, 520, 318, 49, 167, 13, rx=0.15)
box(paper, 201, -898, 530, 311, 27, 168, 8, rx=0.15)
box(wood, 201, -874, 522, 322, 11, 179, 5, rx=0.15)
box(gold, 183, -862, 557, 179, 11, 12, 5, 0.045)
box(glass, 175, -861, 559, 138, 13, 14, 5, 0.045)
box(titan, 1510, -919, 497, 427, 18, 265, 8, rx=0.15)
box(dark, 1515, -897, 479, 353, 14, 156, 5, rx=0.15)
box(titan, 1550, -776, 595, 388, 282, 18, 8, rx=-0.22)
box(dark, 1550, -776, 608, 382, 276, 8, 4, rx=-0.22)
# Tall planter behind the screen
loft(gold, [(-852, 60, 60), (-620, 82, 82), (-601, 79, 79)], 1, 1550, -440)
# Curved, folded leaves with a tapering central vein.
for i in range(23):
    a = 2.4 * i
    vertices = []
    faces = []
    length = 135 + 85 * sin(i * 4.1)
    for j in range(11):
        t = j / 10
        w = 1 + 28 * sin(pi * t) ** 0.8
        reach = length * t**1.55
        for k in [-1, 0, 1]:
            vertices.append(
                v(
                    1550 + reach * sin(a) + k * w * cos(a),
                    -616 + t * (450 + 76 * cos(i)) - reach * t - abs(k) * w * 0.5,
                    -440 + reach * cos(a) - w * k * sin(a),
                )
            )
        if j:
            for k in range(2):
                h = j * 3 + k
                faces.append((h - 3, h - 2, h + 1, h))
    mesh = bpy.data.meshes.new("Ficus")
    mesh.from_pydata(vertices, [], faces)
    for face in mesh.polygons:
        face.use_smooth = True
    obj = bpy.data.objects.new("Ficus", mesh)
    scene.collection.objects.link(obj)
    finish(obj, green)

# Recessed light channels and a brushed trim around the conference display.
for side in [-1, 1]:
    box(gold, 836 + side * 422, -306, -800, 2, 2050, 15)
    box(titan, 1550 + side * 182, -777, 612, 2, 262, 4, rx=-0.22)
for i in range(4):
    box(titan, 1538 + i * 8, -775, 634, 3, 14, 4, 1)
box(titan, 1550, -785, 634, 40, 4, 4, 1)
for side in [-1, 1]:
    box(titan, 1550 + side * 9, -763, 634, 22, 3, 4, 1, -side * 0.38)

for i in range(5):
    box(rubber, 1334 + i * 10, -920, 635, 6, 6, 4, 1)
box(gold, 120, -863, 570, 5, 14, 12, 2)
box(gold, 242, -858, 570, 8, 14, 12, 2)

# Profiles are measured in millimetres in the frontal reference plane.
# Each ring has a UV registered ceramic front and a satin back shell.
shell = material("Porcelain", "FFFFFF", 0.13, 0.32)


def plate(rows, depth=0, side=0, horizontal=False):
    verts, faces, uv = [], [], []
    origin = groups[current][0]
    n = 48
    for i, (along, left, right, radius) in enumerate(rows):
        for j in range(n):
            angle = 2 * pi * j / n - pi / 2
            across = (left + right + (right - left) * sin(angle)) / 2
            x, y = (along, across) if horizontal else (across, along)
            if side > 0:
                x = 1692 - x
            verts.append(v(x, -y, depth + radius * cos(angle)) - origin)
            uv.append((x / 1672, 1 - (y + 300) / 1241))
            if i:
                h = i * n + j
                k = i * n + (j + 1) % n
                face = (h, h - n, k - n, k)
                faces.append(face[::-1] if (side > 0) == horizontal else face)
    mesh = bpy.data.meshes.new(current + " panels")
    mesh.from_pydata(verts, [], faces)
    layer = mesh.uv_layers.new(name="Atlas")
    obj = bpy.data.objects.new(current, mesh)
    scene.collection.objects.link(obj)
    finish(obj, shell)
    mesh.materials.append(dark)
    for f in mesh.polygons:
        f.material_index = int(f.index % n >= n // 2)
        f.use_smooth = True
        for l in f.loop_indices:
            layer.data[l].uv = uv[mesh.loops[l].vertex_index]
    mesh.update()


group("Torso", 846, -600, 0)
plate(
    [
        [382, 778, 913, 41],
        [409, 709, 982, 100],
        [440, 620, 1072, 126],
        [527, 633, 1060, 158],
        [649, 634, 1057, 155],
        [739, 675, 1014, 130],
        [783, 695, 994, 109],
        [805, 755, 932, 65],
    ]
)
plate(
    [
        [311, 784, 906, 50],
        [367, 776, 916, 66],
        [416, 748, 945, 85],
        [441, 770, 920, 69],
    ],
    65,
)
# Rear thoracic spine and scapular bearings
loft(dark, [(-145, 135, 30), (-42, 182, 42), (111, 146, 26)], z=-125)
for i in range(6):
    box(titan, 0, 82 - 34 * i, -159, 94, 24, 20, 8)
for s in [-1, 1]:
    oval(dark, s * 218, 87, -10, 64, 74, 66)
    box(led, s * 112, 12, -162, 6, 112, 6, 2, s * 0.12)
group("Helmet", 846, -313, 85)
plate(
    [
        [42, 844, 848, 1],
        [47, 810, 884, 39],
        [60, 778, 915, 72],
        [85, 742, 949, 99],
        [117, 721, 968, 117],
        [163, 701, 989, 135],
        [237, 711, 982, 132],
        [285, 729, 963, 115],
        [323, 762, 930, 89],
        [352, 806, 887, 52],
        [364, 843, 849, 2],
    ],
    85,
)
for s in [-1, 1]:
    plate(
        [
            [154, 980, 994, 12],
            [182, 971, 1003, 46],
            [245, 971, 1003, 46],
            [276, 980, 994, 9],
        ],
        85,
        -s,
    )
    oval(titan, 137 * s, 98, -18, 22, 56, 37)
oval(dark, 0, 100, -108, 89, 64, 30)
box(led, 0, 100, -138, 55, 5, 5, 2)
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
    loft(
        pearl,
        [
            (-330, 60, 66),
            (-318, 72, 79),
            (-143, 94, 102),
            (-93, 95, 100),
            (-62, 82, 79),
        ],
    )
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
    loft(
        pearl,
        [(-104, 97, 153), (-69, 102, 151), (-49, 95, 136), (-24, 75, 92)],
        0.69,
        z=62,
    )
    loft(dark, [(-120, 93, 145), (-113, 104, 156), (-96, 103, 155)], 0.69, z=62)
    group("Upper" + tag, 846 + s * 284, -501, 15)
    plate(
        [
            [423, 558, 608, 20],
            [445, 506, 635, 61],
            [490, 475, 625, 86],
            [550, 455, 607, 77],
            [624, 446, 577, 62],
            [717, 401, 526, 62],
            [780, 390, 493, 46],
            [810, 420, 463, 16],
        ],
        53,
        s,
    )
    oval(dark, s * 113, -265, 78, 53, 55, 49)
    group("Fore" + tag, 846 + s * 399, -781, 127)
    plate(
        [
            [370, 783, 802, 4],
            [386, 749, 825, 32],
            [423, 727, 853, 62],
            [475, 722, 857, 67],
            [610, 760, 858, 51],
            [696, 778, 859, 42],
            [723, 794, 850, 24],
        ],
        199,
        s,
        True,
    )
    group("Palm" + tag, 846 + s * 144, -812, 229)
    plate(
        [
            [690, 803, 843, 21],
            [731, 771, 857, 44],
            [791, 745, 861, 56],
            [840, 741, 867, 64],
            [867, 758, 861, 46],
            [887, 798, 850, 22],
        ],
        254 if s < 0 else 229,
        s,
        True,
    )
# Batch by joint, leaving individual materials independently editable.
bpy.ops.object.select_all(action="DESELECT")
for name, (pivot, objects) in groups.items():
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    if len(objects) > 1:
        bpy.ops.object.join()
    obj = bpy.context.object
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    obj.name = name
    obj.location = pivot
    obj.select_set(False)
# Export without duplicating the existing shared council texture in the GLB.
bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.gltf(
    use_selection=True,
    filepath=str(root / "apps/web/public/humanoid/studio.glb"),
    export_format="GLB",
    export_yup=True,
    export_cameras=False,
    export_lights=False,
)

# Pack the reference and parent the rigid joints for an editable studio file.
tex = shell.node_tree.nodes.new("ShaderNodeTexImage")
tex.image = bpy.data.images.load(str(root / "apps/web/public/humanoid/council.webp"))
tex.image.pack()
bs = shell.node_tree.nodes.get("Principled BSDF")
shell.node_tree.links.new(tex.outputs["Color"], bs.inputs["Base Color"])


def parent(child, owner):
    o = scene.objects[child]
    basis = o.matrix_world.copy()
    o.parent = scene.objects[owner]
    o.matrix_world = basis


parent("Helmet", "Torso")
for tag in "LR":
    parent("Upper" + tag, "Torso")
    for child, owner in [
        ("Fore", "Upper"),
        ("Palm", "Fore"),
        ("Boot", "Shin"),
        ("Shin", "Thigh"),
    ]:
        parent(child + tag, owner + tag)
    parent("Thigh" + tag, "Pelvis")
parent("Torso", "Pelvis")
for x, color in [(-1, (1, 0.72, 0.53)), (2.7, (0.5, 0.72, 1))]:
    bpy.ops.object.light_add(type="AREA", location=(x, -1.4, 0.7))
    light = bpy.context.object
    light.rotation_euler = (
        (v(846, -520, 0) - light.location).to_track_quat("-Z", "Y").to_euler()
    )
    light.data.energy = 80
    light.data.size = 1.4
    light.data.color = color
bpy.ops.object.camera_add(location=v(836, -470, 3100), rotation=(pi / 2, 0, 0))
scene.camera = bpy.context.object
scene.camera.data.type = "ORTHO"
scene.camera.data.ortho_scale = 1.75
bpy.ops.wm.save_as_mainfile(filepath="/tmp/Hamroh-Premium.blend", compress=True)
