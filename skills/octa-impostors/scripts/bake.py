"""Bake 3D models into one octahedral impostor atlas.

blender -b --factory-startup -P bake.py -- --out DIR [--name NAME] [--views 12] [--size 64] MODEL [MODEL ...]
blender -b --factory-startup -P bake.py -- --out DIR --list items.json

MODEL: .fbx, .glb, .gltf or .obj. Each file becomes one impostor (all its meshes together).
items.json: [{"file": "bottle.fbx", "name": "bottle", "scale": [1, 1, 1], "texture": "palette.png", "ao": "Col"}]
  file     path, relative to the json
  scale    optional, Unity axes: bake a non-uniform scale, because a card only supports a uniform one
  texture  optional, replaces the base color of every material of the model
  ao       optional, vertex color attribute whose red channel darkens the color

Writes NAME_color.png (sRGB color, alpha = shape), NAME_normal.png (object normal, alpha = height above the card)
and NAME.json. Everything is in Unity axes: X right, Y up, Z forward, left-handed.
"""
import argparse, json, math, os, sys, time
import bpy
import numpy as np
from mathutils import Matrix

# Blender (x, y, z) to Unity: Unity reads a Y-up file (x, y, z) as (-x, y, z).
TO_UNITY = np.array([[-1., 0, 0], [0, 0, 1], [0, -1, 0]])
PADDING = 2     # empty pixels around each view
DILATE = 8      # pixels painted around each shape, so that mipmaps do not pick up the background
MAX_ATLAS = 8192


def oct_decode(e):
    """Square [-1, 1] to direction, Unity axes. The centre of the square is up, its corners are down."""
    y = 1 - np.abs(e[..., 0]) - np.abs(e[..., 1])
    t = np.maximum(-y, 0)
    v = np.stack([e[..., 0] - np.where(e[..., 0] >= 0, t, -t), y, e[..., 1] - np.where(e[..., 1] >= 0, t, -t)], -1)
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def basis(f):
    """Right and up of the picture seen from direction f. Same formula in Impostor.shader."""
    ref = np.where(np.abs(f[..., 1:2]) > .999, [0., 0, 1], [0., 1, 0])
    r = np.cross(f, ref)
    r /= np.linalg.norm(r, axis=-1, keepdims=True)
    return r, np.cross(r, f)


def import_file(path):
    before = set(bpy.data.objects)
    ext = os.path.splitext(path)[1].lower()
    if not os.path.isfile(path):
        sys.exit("ERROR file not found: " + path)
    if ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path, use_manual_orientation=True, axis_forward="-Z", axis_up="Y", use_anim=False)
    elif ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=path, forward_axis="NEGATIVE_Z", up_axis="Y")
    else:
        sys.exit("ERROR unsupported file: " + path)
    return [o for o in bpy.data.objects if o not in before]


def principled(mat):
    if mat and mat.use_nodes:
        return next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)


def load(item, folder):
    """One mesh in Unity size, with its bounding sphere and its average smoothness and metallic."""
    objects = import_file(os.path.join(folder, item["file"]))
    graph = bpy.context.evaluated_depsgraph_get()
    parts = []
    scale = np.diag(item.get("scale", (1, 1, 1)))
    stretch = Matrix((TO_UNITY.T @ scale @ TO_UNITY).tolist()).to_4x4()
    for o in objects:
        if o.type == "MESH" and len(o.data.polygons):
            me = bpy.data.meshes.new_from_object(o.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph)
            me.transform(stretch @ o.matrix_world)
            if (stretch @ o.matrix_world).determinant() < 0:
                me.flip_normals()
            parts.append(bpy.data.objects.new("part", me))
    if not parts:
        sys.exit("ERROR no mesh in " + item["file"])
    for o in objects:
        bpy.data.objects.remove(o)
    for p in parts:
        bpy.context.scene.collection.objects.link(p)
    if len(parts) > 1:
        with bpy.context.temp_override(active_object=parts[0], object=parts[0], selected_editable_objects=parts, selected_objects=parts):
            bpy.ops.object.join()
    me = parts[0].data
    bpy.data.objects.remove(parts[0])
    if not me.materials:
        me.materials.append(None)

    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3) @ TO_UNITY.T
    centre = (co.min(0) + co.max(0)) / 2
    me.calc_loop_triangles()
    area = np.zeros(len(me.materials))
    for p in me.polygons:
        area[min(p.material_index, len(area) - 1)] += p.area
    surface = []
    for m in me.materials:
        n = principled(m)
        surface.append((1 - n.inputs["Roughness"].default_value, n.inputs["Metallic"].default_value) if n else (.5, 0.))
    smooth, metal = np.average(surface, axis=0, weights=np.maximum(area, 1e-9))
    return dict(name=item["name"], mesh=me, centre=centre, radius=float(np.linalg.norm(co - centre, axis=1).max()),
                triangles=len(me.loop_triangles), smoothness=float(smooth), metallic=float(metal), item=item, folder=folder)


def pass_material(source, kind, model):
    """Copy of a material that shows only its color, its normal or its height."""
    old = principled(source)
    mat = source.copy() if old else bpy.data.materials.new(kind)
    mat.use_nodes = True
    nt, item = mat.node_tree, model["item"]
    new, link = nt.nodes.new, nt.links.new
    old = principled(mat) if old else None
    if not old:
        nt.nodes.clear()
    for n in [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"]:
        nt.nodes.remove(n)
    out, glow = new("ShaderNodeOutputMaterial"), new("ShaderNodeEmission")

    if kind == "color":
        base = old.inputs["Base Color"] if old else None
        if item.get("texture"):
            tex = new("ShaderNodeTexImage")
            tex.image = bpy.data.images.load(os.path.abspath(os.path.join(model["folder"], item["texture"])), check_existing=True)
            color = tex.outputs[0]
        elif base and base.is_linked:
            color = base.links[0].from_socket
        else:
            rgb = new("ShaderNodeRGB")
            rgb.outputs[0].default_value = base.default_value if base else (*(source.diffuse_color if source else (.8, .8, .8, 1)),)
            color = rgb.outputs[0]
        if item.get("ao"):
            vc, split, soft, mul = new("ShaderNodeVertexColor"), new("ShaderNodeSeparateColor"), new("ShaderNodeMapRange"), new("ShaderNodeMix")
            vc.layer_name = item["ao"]
            mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
            mul.inputs[0].default_value = 1
            soft.inputs[3].default_value = .62
            link(vc.outputs[0], split.inputs[0]); link(split.outputs[0], soft.inputs[0])
            link(color, mul.inputs[6]); link(soft.outputs[0], mul.inputs[7])
            color = mul.outputs[2]
        link(color, glow.inputs[0])
    else:
        geo, split, join, half = new("ShaderNodeNewGeometry"), new("ShaderNodeSeparateXYZ"), new("ShaderNodeCombineXYZ"), new("ShaderNodeVectorMath")
        half.operation = "MULTIPLY_ADD"
        half.inputs[1].default_value = half.inputs[2].default_value = (.5, .5, .5)
        if kind == "normal":
            normal = old.inputs["Normal"].links[0].from_socket if old and old.inputs["Normal"].is_linked else geo.outputs["Normal"]
            turn = new("ShaderNodeVectorTransform")
            turn.vector_type, turn.convert_from, turn.convert_to = "NORMAL", "WORLD", "OBJECT"
            link(normal, turn.inputs[0]); link(turn.outputs[0], split.inputs[0])
            for axis in range(3):                               # one signed axis per row of TO_UNITY
                source_axis = int(np.abs(TO_UNITY[axis]).argmax())
                sign = new("ShaderNodeMath")
                sign.operation = "MULTIPLY"
                sign.inputs[1].default_value = TO_UNITY[axis, source_axis]
                link(split.outputs[source_axis], sign.inputs[0]); link(sign.outputs[0], join.inputs[axis])
        else:                                                   # views lie on z = 0 and are one unit wide: height / half width
            link(geo.outputs["Position"], split.inputs[0])
            double = new("ShaderNodeMath")
            double.operation = "MULTIPLY"
            double.inputs[1].default_value = 2
            link(split.outputs[2], double.inputs[0])
            for axis in range(3):
                link(double.outputs[0], join.inputs[axis])
        link(join.outputs[0], half.inputs[0]); link(half.outputs[0], glow.inputs[0])

    shader = glow.outputs[0]
    alpha = old.inputs["Alpha"] if old else None
    if alpha and (alpha.is_linked or alpha.default_value < 1):  # leaves, fences: holes stay holes
        mix, clear = new("ShaderNodeMixShader"), new("ShaderNodeBsdfTransparent")
        cut = new("ShaderNodeMath")
        cut.operation = "GREATER_THAN"
        cut.inputs[1].default_value = .5 if alpha.is_linked else -1
        if alpha.is_linked:
            link(alpha.links[0].from_socket, cut.inputs[0])
        link(cut.outputs[0], mix.inputs[0]); link(clear.outputs[0], mix.inputs[1]); link(shader, mix.inputs[2])
        shader = mix.outputs[0]
    link(shader, out.inputs[0])
    return mat


def render(scene, path):
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(path)
    a = np.empty(image.size[0] * image.size[1] * 4, np.float32)
    image.pixels.foreach_get(a)
    a = a.reshape(image.size[1], image.size[0], 4)
    bpy.data.images.remove(image)
    os.remove(path)
    return a


def dilate(rgb, alpha):
    rgb = np.where(alpha > .001, rgb / np.maximum(alpha, .001), 0)
    known = (alpha > .02).astype(np.float32)
    rgb = rgb * known
    for _ in range(DILATE):
        total, count = np.zeros_like(rgb), np.zeros_like(known)
        for shift in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            total += np.roll(rgb, shift, (0, 1)); count += np.roll(known, shift, (0, 1))
        rgb = np.where(known > 0, rgb, total / np.maximum(count, 1))
        known = np.maximum(known, count > 0)
    return rgb


def save(path, rgb, alpha):
    a = np.clip(np.concatenate([rgb, alpha], -1), 0, 1).astype(np.float32)
    image = bpy.data.images.new("atlas", a.shape[1], a.shape[0], alpha=True)
    image.alpha_mode, image.colorspace_settings.name = "CHANNEL_PACKED", "Non-Color"
    image.pixels.foreach_set(a.ravel())
    image.filepath_raw, image.file_format = path, "PNG"
    image.save()
    bpy.data.images.remove(image)


def main():
    p = argparse.ArgumentParser(prog="bake.py")
    p.add_argument("models", nargs="*")
    p.add_argument("--list"); p.add_argument("--out", required=True); p.add_argument("--name", default="Impostors")
    p.add_argument("--views", type=int, default=12, help="views per side: 12 gives 144 views")
    p.add_argument("--size", type=int, default=64, help="pixels per view")
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1:])
    start = time.time()
    args.out = os.path.abspath(args.out)    # Blender does not resolve relative paths from the current folder
    if args.list:
        folder = os.path.dirname(os.path.abspath(args.list))
        items = json.load(open(args.list, encoding="utf-8"))
    else:
        folder, items = "", [{"file": os.path.abspath(m)} for m in args.models]
    if not items:
        sys.exit("ERROR no model given")
    for i in items:
        i.setdefault("name", os.path.splitext(os.path.basename(i["file"]))[0])
    if len({i["name"] for i in items}) < len(items):
        sys.exit("ERROR two models have the same name")
    n, px = args.views, args.size
    if n < 4 or n % 2 or px % 4:
        sys.exit("ERROR --views must be even and at least 4, --size a multiple of 4")
    cols = min(range(1, len(items) + 1), key=lambda c: (max(c, math.ceil(len(items) / c)), c * math.ceil(len(items) / c)))
    rows = math.ceil(len(items) / cols)
    if max(cols, rows) * n * px > MAX_ATLAS:
        sys.exit(f"ERROR atlas {cols * n * px} x {rows * n * px} is over {MAX_ATLAS}: use a smaller --size, or several atlases")

    os.makedirs(args.out, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    models = [load(i, folder) for i in items]

    grid = np.stack(np.meshgrid(np.arange(n), np.arange(n)), -1) / (n - 1) * 2 - 1
    front = oct_decode(grid)
    right, up = basis(front)
    for m, model in enumerate(models):
        model["extent"] = model["radius"] / (1 - 2 * PADDING / px)
        centre = Matrix.Translation((-(TO_UNITY.T @ model["centre"])).tolist())
        size = Matrix.Scale(.5 / model["extent"], 4)
        for j in range(n):
            for i in range(n):
                turn = Matrix((np.stack([right[j, i], up[j, i], front[j, i]]) @ TO_UNITY).tolist()).to_4x4()
                o = bpy.data.objects.new("view", model["mesh"])
                scene.collection.objects.link(o)
                o.matrix_world = Matrix.Translation((m % cols * n + i + .5, m // cols * n + j + .5, 0)) @ size @ turn @ centre

    width, height = cols * n, rows * n
    cam = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.type, cam.data.ortho_scale, cam.location = "ORTHO", max(width, height), (width / 2, height / 2, 5)
    r = scene.render
    r.engine = "BLENDER_EEVEE_NEXT" if bpy.app.version < (5, 0) and bpy.app.version >= (4, 2) else "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 32
    r.resolution_x, r.resolution_y, r.resolution_percentage = width * px, height * px, 100
    r.film_transparent, r.filter_size, r.dither_intensity = True, 1.0, 0
    scene.view_settings.view_transform = "Raw"
    r.image_settings.file_format, r.image_settings.color_depth = "OPEN_EXR", "32"

    sources = [list(model["mesh"].materials) for model in models]
    done = {}
    for kind in ("color", "normal", "height"):
        for model, mats in zip(models, sources):
            for slot, mat in enumerate(mats):
                model["mesh"].materials[slot] = pass_material(mat, kind, model)
        done[kind] = render(scene, os.path.join(os.path.abspath(args.out), "_pass.exr"))
    alpha = done["color"][..., 3:4]
    if alpha.max() < .5:
        sys.exit("ERROR empty render")
    color = np.maximum(dilate(done["color"][..., :3], alpha), 0)
    color = np.where(color <= .0031308, color * 12.92, 1.055 * np.maximum(color, 1e-6) ** (1 / 2.4) - .055)
    near = dilate(alpha, alpha) > 0     # far from the shape, height .5 is the card itself
    base = os.path.join(args.out, args.name)
    save(base + "_color.png", color, alpha)
    save(base + "_normal.png", dilate(done["normal"][..., :3], alpha), np.where(near, dilate(done["height"][..., :1], alpha), .5))
    data = dict(views=n, size=px, columns=cols, rows=rows, items=[dict(name=m["name"], centre=[round(float(c), 6) for c in m["centre"]],
                radius=round(m["radius"], 6), extent=round(m["extent"], 6), triangles=m["triangles"],
                smoothness=round(m["smoothness"], 3), metallic=round(m["metallic"], 3)) for m in models])
    json.dump(data, open(base + ".json", "w", encoding="utf-8"), indent=1)
    print(f"BAKED {base} {width * px} x {height * px}, {len(models)} models, {time.time() - start:.1f} s")


try:
    main()
except SystemExit as e:             # Blender hides the exit code of a script
    if e.code: print(e.code, flush=True); os._exit(1)
except Exception:
    import traceback; traceback.print_exc(); sys.stderr.flush(); os._exit(1)
