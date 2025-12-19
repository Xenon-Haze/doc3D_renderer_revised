import bpy
import bmesh
import math
import random
import json
import os
from mathutils import Vector, Matrix

# =========================
# 生成网格：护照/双页带折痕
# =========================

def _remove_if_exists(obj_name: str):
    if obj_name in bpy.data.objects:
        bpy.data.objects.remove(bpy.data.objects[obj_name], do_unlink=True)
    if obj_name in bpy.data.meshes:
        bpy.data.meshes.remove(bpy.data.meshes[obj_name], do_unlink=True)

def create_passport_base_mesh(
    name="Passport",
    width=0.18,
    height=0.125,
    seg_x=80,
    seg_y=50,
):
    if seg_x % 2 != 0:
        seg_x += 1

    _remove_if_exists(name)

    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=seg_x, y_segments=seg_y, size=1.0)

    sx = width * 0.5
    sy = height * 0.5
    for v in bm.verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z = 0.0

    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()

    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)

    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    return obj

def mark_crease_edges(obj, crease_x=0.0, band_half_width=0.00035, crease_value=1.0):
    bm = bmesh.new()
    bm.from_mesh(obj.data)

    # crease_layer = bm.edges.layers.crease.verify()
    crease_layer = bm.edges.layers.float.get("crease")
    if crease_layer is None:
        crease_layer = bm.edges.layers.float.new("crease")

    def in_band(x):
        return abs(x - crease_x) <= band_half_width

    for e in bm.edges:
        v1, v2 = e.verts
        if in_band(v1.co.x) and in_band(v2.co.x):
            e[crease_layer] = float(crease_value)
        else:
            e[crease_layer] = 0.0

    bm.to_mesh(obj.data)
    bm.free()

def create_page_vertex_groups(obj, crease_x=0.0, eps=1e-9):
    vg_left = obj.vertex_groups.new(name="LeftPage")
    vg_right = obj.vertex_groups.new(name="RightPage")
    vg_spine = obj.vertex_groups.new(name="Spine")

    for v in obj.data.vertices:
        if abs(v.co.x - crease_x) <= eps:
            vg_spine.add([v.index], 1.0, 'REPLACE')
        elif v.co.x < crease_x:
            vg_left.add([v.index], 1.0, 'REPLACE')
        else:
            vg_right.add([v.index], 1.0, 'REPLACE')

def apply_open_angle(obj, open_angle_deg=120.0, crease_x=0.0):
    half = math.radians(open_angle_deg * 0.5)

    bm = bmesh.new()
    bm.from_mesh(obj.data)

    T_to = Matrix.Translation(Vector((-crease_x, 0, 0)))
    T_back = Matrix.Translation(Vector((+crease_x, 0, 0)))
    R_left  = Matrix.Rotation(+half, 4, 'Y')
    R_right = Matrix.Rotation(-half, 4, 'Y')

    for v in bm.verts:
        if v.co.x < crease_x:
            v.co = T_back @ (R_left @ (T_to @ v.co))
        elif v.co.x > crease_x:
            v.co = T_back @ (R_right @ (T_to @ v.co))

    bm.to_mesh(obj.data)
    bm.free()

# def add_geometric_warp(obj, width=0.18, mode="SINE", strength=0.0015, freq=1.0):
#     if mode == "NONE" or abs(strength) < 1e-12:
#         return

#     bm = bmesh.new()
#     bm.from_mesh(obj.data)

#     half_w = width * 0.5
#     for v in bm.verts:
#         nx = max(-1.0, min(1.0, v.co.x / half_w))
#         if mode == "CYLINDER":
#             v.co.z += strength * (1.0 - nx * nx)
#         elif mode == "SINE":
#             v.co.z += strength * math.sin((nx + 1.0) * math.pi * freq)

#     bm.to_mesh(obj.data)
#     bm.free()
    
def add_geometric_warp(
    obj,
    width=0.18,
    crease_x=0.0,
    mode="SINE",                 # NONE / CYLINDER / SINE
    strength_left=0.0015,
    strength_right=0.0012,
    freq_left=1.0,
    freq_right=1.2,
):
    """
    在“展开态”对左右页分别弯曲（只改 Z）。
    建议调用顺序：
      1) 创建平面网格
      2) 标记 crease
      3) (这里) 左右页分别 warp
      4) apply_open_angle 折叠
    """
    if mode == "NONE":
        return

    bm = bmesh.new()
    bm.from_mesh(obj.data)

    half_w = width * 0.5
    # 每页宽度 = half_w
    page_w = half_w
    # 左页中心 x
    cx_left = crease_x - page_w * 0.5
    # 右页中心 x
    cx_right = crease_x + page_w * 0.5

    for v in bm.verts:
        x = v.co.x

        if x < crease_x:
            # 左页：归一化到 [-1, 1]（相对于左页中心）
            nx = (x - cx_left) / (page_w * 0.5)
            nx = max(-1.0, min(1.0, nx))
            s = strength_left
            f = freq_left
        elif x > crease_x:
            # 右页：归一化到 [-1, 1]（相对于右页中心）
            nx = (x - cx_right) / (page_w * 0.5)
            nx = max(-1.0, min(1.0, nx))
            s = strength_right
            f = freq_right
        else:
            # 中缝不动（可选）
            continue

        if abs(s) < 1e-12:
            continue

        if mode == "CYLINDER":
            # 每页向外鼓起
            v.co.z += s * (1.0 - nx * nx)
        elif mode == "SINE":
            # 每页各自波浪
            v.co.z += s * math.sin((nx + 1.0) * math.pi * f)

    bm.to_mesh(obj.data)
    bm.free()

def add_vertex_noise(obj, amount=0.0, seed=0):
    if amount <= 0:
        return
    rnd = random.Random(seed)

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    for v in bm.verts:
        v.co.z += (rnd.random() * 2.0 - 1.0) * amount
    bm.to_mesh(obj.data)
    bm.free()

def add_modifiers(obj, thickness=0.0012, subd_levels=1, apply=False):
    if thickness and thickness > 0:
        solid = obj.modifiers.new("Solidify", type="SOLIDIFY")
        solid.thickness = float(thickness)
        solid.offset = 0.0

    if subd_levels and subd_levels > 0:
        subd = obj.modifiers.new("Subdivision", type="SUBSURF")
        subd.levels = int(subd_levels)
        subd.render_levels = int(subd_levels)

    if apply:
        bpy.context.view_layer.objects.active = obj
        for m in list(obj.modifiers):
            bpy.ops.object.modifier_apply(modifier=m.name)

def build_passport_mesh(params: dict):
    obj = create_passport_base_mesh(
        name=params["name"],
        width=params["width"],
        height=params["height"],
        seg_x=params["seg_x"],
        seg_y=params["seg_y"],
    )

    mark_crease_edges(
        obj,
        crease_x=params["crease_x"],
        band_half_width=params["crease_band_half_width"],
        crease_value=1.0,
    )

    create_page_vertex_groups(obj, crease_x=params["crease_x"])

    add_geometric_warp(
        obj,
        width=params["width"],
        mode=params["warp_mode"],
        strength_left=params["warp_strength_left"],
        strength_right=params["warp_strength_right"],
        freq_left=params["warp_freq_left"],
        freq_right=params["warp_freq_right"],
    )

    apply_open_angle(obj, open_angle_deg=params["open_angle_deg"], crease_x=params["crease_x"])

    # add_geometric_warp(
    #     obj,
    #     width=params["width"],
    #     mode=params["warp_mode"],
    #     strength=params["warp_strength"],
    #     freq=params["warp_freq"],
    # )

    add_vertex_noise(obj, amount=params["noise_amount"], seed=params["noise_seed"])

    add_modifiers(
        obj,
        thickness=params["thickness"],
        subd_levels=params["subd_levels"],
        apply=params["apply_modifiers"],
    )

    return obj

# =========================
# OBJ 导出（兼容不同导出算子）
# =========================

def export_obj(filepath: str, obj: bpy.types.Object):
    # 只选中当前对象导出
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    # 确保目录存在
    os.makedirs(os.path.dirname(filepath), exist_ok=True)

    # Blender 5.x 通常有 wm.obj_export；旧版常见 export_scene.obj
    if hasattr(bpy.ops.wm, "obj_export"):
        # 新版
        bpy.ops.wm.obj_export(
            filepath=filepath,
            export_selected_objects=True,
            apply_modifiers=False,   # 我们已经在生成阶段选择是否 apply
        )
    elif hasattr(bpy.ops.export_scene, "obj"):
        # 旧版
        bpy.ops.export_scene.obj(
            filepath=filepath,
            use_selection=True,
            use_mesh_modifiers=False,
        )
    else:
        raise RuntimeError("No OBJ export operator found (wm.obj_export or export_scene.obj).")

# =========================
# 批量生成 + 批量导出
# =========================

def sample_params(rng: random.Random, idx: int):
    # 你可以把这些范围调成更贴近真实拍摄/真实证件形变的分布
    width = rng.uniform(1.6, 2.0)
    height = rng.uniform(1.1, 1.4)

    params = {
        "name": f"Passport_{idx:06d}",
        "width": width,
        "height": height,
        "seg_x": 80,                  # 偶数，确保中缝对齐
        "seg_y": 50,
        "crease_x": 0.0,
        "crease_band_half_width": rng.uniform(0.0002, 0.0006),
        "open_angle_deg": rng.uniform(0, 60.0),
        "thickness": rng.uniform(0.0008, 0.0016),
        "subd_levels": 1,
        "warp_mode": "SINE",          # NONE/CYLINDER/SINE
        "warp_strength_left": rng.uniform(0.0, 0.1),
        "warp_strength_right": rng.uniform(0.0, 0.1),
        "warp_freq_left": rng.uniform(0.0, 1.0),
        "warp_freq_right": rng.uniform(0.0, 1.0),
        "noise_amount": rng.uniform(0.0, 0.0004),  # 微小褶皱（想完全干净就设 0）
        "noise_seed": rng.randint(0, 10**9),
        "apply_modifiers": True,      # 训练用网格建议 True（落地到最终几何）
    }
    return params

def batch_generate_and_export(
    out_dir: str,
    n_samples: int,
    seed: int = 20251217,
    clean_scene_objects: bool = True,
):
    out_dir = os.path.abspath(out_dir)
    mesh_dir = os.path.join(out_dir, "meshes")
    label_dir = os.path.join(out_dir, "labels")
    os.makedirs(mesh_dir, exist_ok=True)
    os.makedirs(label_dir, exist_ok=True)

    rng = random.Random(seed)
    manifest = {
        "seed": seed,
        "n_samples": n_samples,
        "meshes_dir": "meshes",
        "labels_dir": "labels",
        "items": []
    }

    # 为了批量稳定，建议切到 OBJECT 模式
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    for i in range(n_samples):
        params = sample_params(rng, i)

        # 生成
        obj = build_passport_mesh(params)

        # 导出 OBJ
        obj_path = os.path.join(mesh_dir, f"passport_{i:06d}.obj")
        export_obj(obj_path, obj)

        # 写参数标签
        label_path = os.path.join(label_dir, f"passport_{i:06d}.json")
        with open(label_path, "w", encoding="utf-8") as f:
            json.dump(params, f, ensure_ascii=False, indent=2)

        manifest["items"].append({
            "id": i,
            "obj": os.path.relpath(obj_path, out_dir).replace("\\", "/"),
            "label": os.path.relpath(label_path, out_dir).replace("\\", "/"),
        })

        # 可选：生成后清理对象，避免场景堆满导致变慢/占用高
        if clean_scene_objects:
            _remove_if_exists(params["name"])

    manifest_path = os.path.join(out_dir, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    print(f"Done. Exported {n_samples} OBJ meshes to: {out_dir}")

# =========================
# 运行区：改这里
# =========================

OUT_DIR = "./passport_samples/"
N_SAMPLES = 5
SEED = 12345

batch_generate_and_export(
    out_dir=OUT_DIR,
    n_samples=N_SAMPLES,
    seed=SEED,
    clean_scene_objects=True,
)