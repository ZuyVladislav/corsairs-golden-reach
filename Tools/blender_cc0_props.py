"""Быстрая кэшируемая библиотека художественных CC0 3D-пропсов Poly Haven для Blender 4.5.9 -> Storm 1.0 (.cff).

Загружает и децимирует каждый CC0-проп (скалы, утёсы, пушки, бочки, ящики, сундуки, фонари,
деревянный пирс и пришвартованный AAA-корабль) ровно ОДИН раз в памяти, а затем мгновенно
инстансит его с любой позицией (x, y, z в СК Storm 1.0: Y=вверх!), поворотом rot_y и масштабом
прямо в словарь `raw_by_tex` для последующей сборки в `CffModel`!
"""
from __future__ import annotations

import math
from pathlib import Path

import bpy
from mathutils import Vector

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent

PROPS_CANDIDATES = (
    Path(r"C:\Users\vlado\.gemini\antigravity\brain\e760169c-3725-4b8f-ad06-46c8f756f81d\scratch\polyhaven_props"),
    ROOT_DIR / "Assets" / "polyhaven_cc0_cache" / "props",
)
SHIPS_CANDIDATES = (
    Path(r"C:\Users\vlado\.gemini\antigravity\brain\e760169c-3725-4b8f-ad06-46c8f756f81d\scratch\polyhaven_ships"),
    ROOT_DIR / "Assets" / "polyhaven_cc0_cache",
)

# Кэш: key -> list[(tga_name, list[ ( (x,y,z,nx,ny,nz,u,v), ... x3 ) ])]
# В нормализованной СК Storm 1.0: центр по XZ в (0, 0), низ (Y_min) = 0.0, высота/размах = 1.0 (или реальные метры)!
_PROP_CACHE: dict[str, list[tuple[str, list]]] = {}


def _find_dir(cands: tuple[Path, ...]) -> Path | None:
    for c in cands:
        if c.is_dir():
            return c
    return None


def _import_and_bake_template(
    filepath: Path,
    *,
    is_fbx: bool = False,
    keep_objs: dict[str, str] | None = None,
    default_tga: str = "gr_rock.tga",
    target_tris: int = 350,
    normalize_mode: str = "unit_height",   # "unit_height" | "unit_span" | "raw_meters"
    drop_small_islands: int = 0,
    max_z_clip: float | None = None,
) -> list[tuple[str, list]]:
    """Импортирует 3D-ассет в изолированную временную сцену Blender, децимирует с сохранением UV
    и возвращает чистый список треугольников в СК Storm 1.0 (Y=вверх, Y_min=0, центр XZ=(0,0))."""
    if not filepath.is_file():
        return []

    # Используем чистую временную сцену, не ломая текущую работу вызывающего скрипта
    old_scene = bpy.context.scene
    tmp_scene = bpy.data.scenes.new("TmpPropImport")
    bpy.context.window.scene = tmp_scene if bpy.context.window else old_scene
    before_objs = set(bpy.data.objects)

    try:
        if is_fbx:
            bpy.ops.import_scene.fbx(filepath=str(filepath))
        else:
            bpy.ops.import_scene.gltf(filepath=str(filepath))
    except Exception as e:
        print(f"[CC0-PROP-WARN] Failed to import {filepath.name}: {e}")
        return []

    new_objs = [o for o in bpy.data.objects if o not in before_objs]
    meshes_sel = []
    for o in new_objs:
        if o.type != "MESH":
            continue
        if keep_objs is not None:
            if o.name in keep_objs:
                meshes_sel.append((o, keep_objs[o.name]))
        else:
            meshes_sel.append((o, default_tga))

    if not meshes_sel:
        for o in new_objs:
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.scenes.remove(tmp_scene)
        return []

    est_tris = sum(sum(max(1, len(p.vertices) - 2) for p in o.data.polygons) for o, _ in meshes_sel)
    ratio = min(1.0, max(0.0005, target_tris / max(1, est_tris)))

    deps = bpy.context.evaluated_depsgraph_get()
    raw_tris_per_tga: dict[str, list] = {}
    all_pts = []

    for o, tga in meshes_sel:
        if ratio < 0.96 and len(o.data.polygons) > 40:
            mod = o.modifiers.new("DecProp", type="DECIMATE")
            mod.decimate_type = "COLLAPSE"
            mod.ratio = ratio
            mod.use_collapse_triangulate = True
            # НЕ используем delimit={"UV"} — на высокополигональных 50k-700k мешах он рвёт UV-швы в дыры!
            mod.delimit = set()
        tri_m = o.modifiers.new("TriProp", type="TRIANGULATE")
        tri_m.quad_method = "BEAUTY"

        deps.update()
        eo = o.evaluated_get(deps)
        me = eo.to_mesh()
        me.transform(o.matrix_world)

        # Опционально убираем оторванные парящие элементы (напр. висящий фонарь над кормой dutch_ship_medium_hull на Z_up > 5.05!)
        if (max_z_clip is not None or drop_small_islands > 0) and len(me.polygons) > 20:
            import bmesh as _bm_cln
            bm_c = _bm_cln.new()
            bm_c.from_mesh(me)
            bm_c.faces.ensure_lookup_table()
            to_del = []
            if max_z_clip is not None:
                for f in bm_c.faces:
                    if min(v.co.z for v in f.verts) > max_z_clip:
                        to_del.append(f)
            if to_del and len(to_del) < len(bm_c.faces):
                _bm_cln.ops.delete(bm_c, geom=to_del, context="FACES")
                bm_c.faces.ensure_lookup_table()
            if drop_small_islands > 0:
                visited: set[int] = set()
                to_del2 = []
                for f in bm_c.faces:
                    if f.index in visited:
                        continue
                    comp = []
                    stack = [f]
                    visited.add(f.index)
                    while stack:
                        cur = stack.pop()
                        comp.append(cur)
                        for e in cur.edges:
                            for nf in e.link_faces:
                                if nf.index not in visited:
                                    visited.add(nf.index)
                                    stack.append(nf)
                    if len(comp) < drop_small_islands:
                        to_del2.extend(comp)
                if to_del2 and len(to_del2) < len(bm_c.faces):
                    _bm_cln.ops.delete(bm_c, geom=to_del2, context="FACES")
            bm_c.to_mesh(me)
            bm_c.free()

        uv_layer = me.uv_layers.active.data if me.uv_layers.active else None
        # Blender (X, Y, Z_up) -> Storm 1.0 (X, Y_up=Z_bl, Z=Y_bl) — отражение det=-1 -> порядок (0, 2, 1)!
        v_sd = [(v.co.x, v.co.z, v.co.y) for v in me.vertices]
        n_sd = [(v.normal.x, v.normal.z, v.normal.y) for v in me.vertices]
        all_pts.extend(v_sd)

        lst = raw_tris_per_tga.setdefault(tga, [])
        for poly in me.polygons:
            if poly.loop_total != 3:
                continue
            l0, l1, l2 = poly.loop_start, poly.loop_start + 1, poly.loop_start + 2
            vi0, vi1, vi2 = me.loops[l0].vertex_index, me.loops[l1].vertex_index, me.loops[l2].vertex_index
            tri = []
            for vi, li in ((vi0, l0), (vi2, l2), (vi1, l1)):
                px, py, pz = v_sd[vi]
                nx, ny, nz = n_sd[vi]
                if uv_layer is not None:
                    u = float(uv_layer[li].uv[0])
                    v = 1.0 - float(uv_layer[li].uv[1])
                else:
                    u, v = px * 0.5, py * 0.5
                tri.append((px, py, pz, nx, ny, nz, u, v))
            lst.append(tuple(tri))
        eo.to_mesh_clear()

    # Чистим импортированные объекты и временную сцену
    for o in new_objs:
        if o.name in bpy.data.objects:
            bpy.data.objects.remove(o, do_unlink=True)
    for me_d in list(bpy.data.meshes):
        if me_d.users == 0:
            bpy.data.meshes.remove(me_d)
    for mat_d in list(bpy.data.materials):
        if mat_d.users == 0:
            bpy.data.materials.remove(mat_d)
    for img_d in list(bpy.data.images):
        if img_d.users == 0:
            bpy.data.images.remove(img_d)
    if tmp_scene.name in bpy.data.scenes and len(bpy.data.scenes) > 1:
        bpy.data.scenes.remove(tmp_scene)

    if not all_pts:
        return []

    xs = [p[0] for p in all_pts]
    ys = [p[1] for p in all_pts]
    zs = [p[2] for p in all_pts]
    cx = 0.5 * (min(xs) + max(xs))
    cz = 0.5 * (min(zs) + max(zs))
    y0 = min(ys)
    h_span = max(1e-5, max(ys) - y0)
    max_span = max(1e-5, max(max(xs) - min(xs), h_span, max(zs) - min(zs)))

    if normalize_mode == "unit_height":
        sc = 1.0 / h_span
    elif normalize_mode == "unit_span":
        sc = 1.0 / max_span
    else:
        sc = 1.0

    out: list[tuple[str, list]] = []
    for tga, tris in raw_tris_per_tga.items():
        norm_tris = []
        for t in tris:
            norm_tris.append(tuple(
                ((px - cx) * sc, (py - y0) * sc, (pz - cz) * sc, nx, ny, nz, u, v)
                for (px, py, pz, nx, ny, nz, u, v) in t
            ))
        out.append((tga, norm_tris))
    return out


def _bake_procedural_bm(bm, tex_names: list[str], normalize_mode: str = "unit_height") -> list[tuple[str, list]]:
    """Преобразует герметичный скульптурный bmesh (в СК Blender X, Y=Z_sd, Z=Y_up) в кэш-шаблон CC0-пропа."""
    import bmesh as _bm
    _bm.ops.recalc_face_normals(bm, faces=bm.faces[:])
    _bm.ops.triangulate(bm, faces=bm.faces[:])
    bm.normal_update()
    uv_layer = bm.loops.layers.uv.verify()
    raw_by_tga: dict[str, list] = {}
    all_pts = []
    for f in bm.faces:
        if len(f.loops) != 3:
            continue
        tga = tex_names[f.material_index % len(tex_names)]
        n_bl = f.normal
        n_sd = (float(n_bl.x), float(n_bl.z), float(n_bl.y))
        tri = []
        for lp in (f.loops[0], f.loops[2], f.loops[1]):
            co = lp.vert.co
            px, py, pz = float(co.x), float(co.z), float(co.y)
            all_pts.append((px, py, pz))
            uv = lp[uv_layer].uv
            tri.append((px, py, pz, n_sd[0], n_sd[1], n_sd[2], float(uv.x), float(uv.y)))
        raw_by_tga.setdefault(tga, []).append(tuple(tri))
    bm.free()
    if not all_pts:
        return []
    xs = [p[0] for p in all_pts]
    ys = [p[1] for p in all_pts]
    zs = [p[2] for p in all_pts]
    cx = 0.5 * (min(xs) + max(xs))
    cz = 0.5 * (min(zs) + max(zs))
    y0 = min(ys)
    h_span = max(1e-5, max(ys) - y0)
    max_span = max(1e-5, max(max(xs) - min(xs), h_span, max(zs) - min(zs)))
    sc = (1.0 / h_span) if normalize_mode == "unit_height" else ((1.0 / max_span) if normalize_mode == "unit_span" else 1.0)
    out: list[tuple[str, list]] = []
    for tga, tris in raw_by_tga.items():
        norm_tris = [
            tuple(((px - cx) * sc, (py - y0) * sc, (pz - cz) * sc, nx, ny, nz, u, v) for (px, py, pz, nx, ny, nz, u, v) in t)
            for t in tris
        ]
        out.append((tga, norm_tris))
    return out


def _make_sculpted_barrel_template() -> list[tuple[str, list]]:
    """Герметичная 16-сегментная выпуклая дубовая бочка с 4 коваными обручами (0 дырок и рваных щепок!)."""
    import bmesh as _bm
    from blender_poc import add_cylinder
    bm = _bm.new()
    tex_names = ["gr_wood_oak.tga", "gr_iron_dark.tga", "gr_wood_dark.tga"]
    n_seg = 16
    # Плавный выпуклый профиль бочки (6 колец)
    profile = [(0.00, 0.30), (0.14, 0.35), (0.36, 0.39), (0.64, 0.39), (0.86, 0.35), (1.00, 0.30)]
    uv_layer = bm.loops.layers.uv.verify()
    rings = []
    for py, rad in profile:
        ring = [bm.verts.new((math.cos(2 * math.pi * i / n_seg) * rad, math.sin(2 * math.pi * i / n_seg) * rad, py)) for i in range(n_seg)]
        rings.append(ring)
    for ri in range(len(rings) - 1):
        for i in range(n_seg):
            ni = (i + 1) % n_seg
            f = bm.faces.new((rings[ri][i], rings[ri][ni], rings[ri + 1][ni], rings[ri + 1][i]))
            f.material_index = 0
            u0, u1 = i / float(n_seg) * 2.0, (i + 1) / float(n_seg) * 2.0
            v0, v1 = profile[ri][0], profile[ri + 1][0]
            for lp, uv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                lp[uv_layer].uv = uv
    # Верхнее и нижнее донышки
    vc_b = bm.verts.new((0.0, 0.0, 0.03))
    vc_t = bm.verts.new((0.0, 0.0, 0.97))
    for i in range(n_seg):
        ni = (i + 1) % n_seg
        fb = bm.faces.new((vc_b, rings[0][ni], rings[0][i]))
        fb.material_index = 2
        ft = bm.faces.new((vc_t, rings[-1][i], rings[-1][ni]))
        ft.material_index = 2
        for f_cap in (fb, ft):
            for lp in f_cap.loops:
                lp[uv_layer].uv = (lp.vert.co.x + 0.5, lp.vert.co.y + 0.5)
    # 4 кованых железных обруча
    for hy, hrad in ((0.14, 0.362), (0.34, 0.398), (0.66, 0.398), (0.86, 0.362)):
        add_cylinder(bm, 0.0, hy, 0.0, hrad, 0.055, segs=n_seg, mat_idx=1)
    return _bake_procedural_bm(bm, tex_names, normalize_mode="unit_height")


def _make_sculpted_crate_template() -> list[tuple[str, list]]:
    """Прочный деревянный грузовой ящик с объёмной обвязкой и диагональными планками."""
    import bmesh as _bm
    from blender_poc import add_box
    bm = _bm.new()
    tex_names = ["gr_wood_oak.tga", "gr_wood_beam.tga", "gr_iron_dark.tga"]
    add_box(bm, 0.0, 0.48, 0.0, 0.92, 0.92, 0.92, mat_idx=0, uv_scale=0.9)
    # Объёмные рёбра-бруски по периметру
    for sx in (-0.45, 0.45):
        for sz in (-0.45, 0.45):
            add_box(bm, sx, 0.48, sz, 0.10, 0.96, 0.10, mat_idx=1, uv_scale=0.8)
    for sy in (0.05, 0.91):
        for sz in (-0.45, 0.45):
            add_box(bm, 0.0, sy, sz, 0.98, 0.10, 0.10, mat_idx=1, uv_scale=0.8)
        for sx in (-0.45, 0.45):
            add_box(bm, sx, sy, 0.0, 0.10, 0.10, 0.98, mat_idx=1, uv_scale=0.8)
    # Кованые уголки
    for sx in (-0.47, 0.47):
        for sz in (-0.47, 0.47):
            for sy in (0.07, 0.89):
                add_box(bm, sx, sy, sz, 0.08, 0.12, 0.08, mat_idx=2)
    return _bake_procedural_bm(bm, tex_names, normalize_mode="unit_height")


def _make_sculpted_chest_template() -> list[tuple[str, list]]:
    """Резной пиратский сундук со скруглённой крышкой, железными полосами и золотым замком (0 дырок!)."""
    import bmesh as _bm
    from blender_poc import add_box, add_cylinder
    bm = _bm.new()
    tex_names = ["gr_wood_dark.tga", "gr_iron_dark.tga", "gr_gold_metal.tga"]
    # Нижний короб на ножках
    add_box(bm, 0.0, 0.34, 0.0, 1.38, 0.62, 0.82, mat_idx=0, uv_scale=0.8)
    for sx in (-0.62, 0.62):
        for sz in (-0.34, 0.34):
            add_box(bm, sx, 0.04, sz, 0.14, 0.08, 0.14, mat_idx=1)
    # Арочная 10-сегментная выпуклая крышка вдоль оси X
    uv_layer = bm.loops.layers.uv.verify()
    n_arc = 10
    lid_r = 0.42
    lid_y0 = 0.64
    for x_band0, x_band1, rad_add, midx in (
        (-0.70, 0.70, 0.00, 0),
        (-0.68, -0.58, 0.022, 1),
        (-0.07, 0.07, 0.022, 1),
        (0.58, 0.68, 0.022, 1),
    ):
        r0, r1 = [], []
        for k in range(n_arc + 1):
            a = math.pi * (k / float(n_arc))
            pz = -math.cos(a) * (lid_r + rad_add)
            py = lid_y0 + math.sin(a) * (0.34 + rad_add)
            r0.append(bm.verts.new((x_band0, pz, py)))
            r1.append(bm.verts.new((x_band1, pz, py)))
        for k in range(n_arc):
            f = bm.faces.new((r0[k], r1[k], r1[k + 1], r0[k + 1]))
            f.material_index = midx
            for lp, uv in zip(f.loops, ((0.0, k / n_arc), (1.0, k / n_arc), (1.0, (k + 1) / n_arc), (0.0, (k + 1) / n_arc))):
                lp[uv_layer].uv = uv
        if midx == 0:
            # Торцевые полукруги крышки (слева и справа)
            vc0 = bm.verts.new((x_band0, 0.0, lid_y0))
            vc1 = bm.verts.new((x_band1, 0.0, lid_y0))
            for k in range(n_arc):
                f0 = bm.faces.new((vc0, r0[k + 1], r0[k]))
                f0.material_index = 0
                f1 = bm.faces.new((vc1, r1[k], r1[k + 1]))
                f1.material_index = 0
                for fc in (f0, f1):
                    for lp in fc.loops:
                        lp[uv_layer].uv = (lp.vert.co.y + 0.5, lp.vert.co.z)
    # Вертикальные железные полосы на коробе + массивный золотой замок спереди
    for bx in (-0.63, 0.0, 0.63):
        add_box(bm, bx, 0.34, 0.0, 0.11, 0.64, 0.86, mat_idx=1)
    add_box(bm, 0.0, 0.64, 0.0, 1.42, 0.07, 0.86, mat_idx=1)
    add_box(bm, 0.0, 0.60, 0.44, 0.22, 0.22, 0.06, mat_idx=2)
    add_cylinder(bm, 0.0, 0.54, 0.47, 0.045, 0.04, segs=8, mat_idx=2)
    return _bake_procedural_bm(bm, tex_names, normalize_mode="unit_height")


def _make_sculpted_cannon_template() -> list[tuple[str, list]]:
    """Настоящая крепостная 16-сегментная пушка на ступенчатом дубовом лафете с 4 колёсами и ядрами."""
    import bmesh as _bm
    from blender_poc import add_box, add_cylinder
    bm = _bm.new()
    tex_names = ["gr_iron_dark.tga", "gr_wood_dark.tga", "gr_gold_metal.tga"]
    # 1. Ступенчатый дубовый лафет (2 щёки + поперечные брусья)
    for sx in (-0.30, 0.30):
        add_box(bm, sx, 0.28, 0.0, 0.12, 0.26, 1.24, mat_idx=1)
        add_box(bm, sx, 0.45, -0.14, 0.12, 0.18, 0.90, mat_idx=1)
        add_box(bm, sx, 0.59, -0.26, 0.12, 0.16, 0.58, mat_idx=1)
    add_box(bm, 0.0, 0.24, 0.0, 0.54, 0.14, 1.12, mat_idx=1)
    # 2. 4 прочных колеса с осями
    for sz in (-0.42, 0.40):
        add_box(bm, 0.0, 0.19, sz, 0.92, 0.10, 0.10, mat_idx=1)
        for sx in (-0.42, 0.42):
            # Колесо (ось по X — строим через 12-сегментный профиль)
            uv_layer = bm.loops.layers.uv.verify()
            n_w = 12
            r_w = 0.19
            w_l = [bm.verts.new((sx - 0.06, sz + math.cos(2 * math.pi * i / n_w) * r_w, 0.19 + math.sin(2 * math.pi * i / n_w) * r_w)) for i in range(n_w)]
            w_r = [bm.verts.new((sx + 0.06, sz + math.cos(2 * math.pi * i / n_w) * r_w, 0.19 + math.sin(2 * math.pi * i / n_w) * r_w)) for i in range(n_w)]
            cl = bm.verts.new((sx - 0.06, sz, 0.19))
            cr = bm.verts.new((sx + 0.06, sz, 0.19))
            for i in range(n_w):
                ni = (i + 1) % n_w
                f = bm.faces.new((w_l[i], w_r[i], w_r[ni], w_l[ni]))
                f.material_index = 0
                fl = bm.faces.new((cl, w_l[ni], w_l[i]))
                fl.material_index = 1
                fr = bm.faces.new((cr, w_r[i], w_r[ni]))
                fr.material_index = 1
                for ff in (f, fl, fr):
                    for lp in ff.loops:
                        lp[uv_layer].uv = (lp.vert.co.y + 0.5, lp.vert.co.z + 0.5)
    # 3. 16-сегментный конический ствол пушки вдоль +Z (смотрит в море!) с кольцами и казёнником
    uv_layer = bm.loops.layers.uv.verify()
    n_b = 16
    barrel_prof = [
        (-0.82, 0.06), (-0.74, 0.11), (-0.66, 0.21), (-0.58, 0.23), (-0.12, 0.19),
        (-0.08, 0.21), (0.42, 0.16), (0.46, 0.18), (0.94, 0.135), (1.02, 0.175), (1.08, 0.145),
    ]
    b_rings = []
    for bz, brad in barrel_prof:
        cy_b = 0.66 + bz * 0.06  # лёгкий подъём дула вверх
        ring = [bm.verts.new((math.cos(2 * math.pi * i / n_b) * brad, bz, cy_b + math.sin(2 * math.pi * i / n_b) * brad)) for i in range(n_b)]
        b_rings.append(ring)
    for ri in range(len(b_rings) - 1):
        for i in range(n_b):
            ni = (i + 1) % n_b
            f = bm.faces.new((b_rings[ri][i], b_rings[ri + 1][i], b_rings[ri + 1][ni], b_rings[ri][ni]))
            f.material_index = 2 if ri in (2, 5, 7) else 0
            for lp in f.loops:
                lp[uv_layer].uv = (i / float(n_b), ri / float(len(b_rings)))
    # Торцы ствола
    vb_back = bm.verts.new((0.0, -0.84, 0.61))
    vb_front = bm.verts.new((0.0, 1.06, 0.72))
    for i in range(n_b):
        ni = (i + 1) % n_b
        fb = bm.faces.new((vb_back, b_rings[0][ni], b_rings[0][i]))
        fb.material_index = 0
        ff = bm.faces.new((vb_front, b_rings[-1][i], b_rings[-1][ni]))
        ff.material_index = 0
        for fc in (fb, ff):
            for lp in fc.loops:
                lp[uv_layer].uv = (0.5, 0.5)
    return _bake_procedural_bm(bm, tex_names, normalize_mode="unit_height")


def get_prop_template(prop_key: str) -> list[tuple[str, list]]:
    """Возвращает (и кэширует) герметичный художественный 3D-проп."""
    if prop_key in _PROP_CACHE:
        return _PROP_CACHE[prop_key]

    pdir = _find_dir(PROPS_CANDIDATES)
    sdir = _find_dir(SHIPS_CANDIDATES)

    if prop_key == "cliff1" and pdir:
        res = _import_and_bake_template(
            pdir / "coastal_cliff_01" / "coastal_cliff_01_1k.gltf",
            default_tga="gr_prop_cliff1.tga", target_tris=460, normalize_mode="unit_span",
        )
    elif prop_key == "cliff2" and pdir:
        res = _import_and_bake_template(
            pdir / "coastal_cliff_02" / "coastal_cliff_02_1k.gltf",
            default_tga="gr_prop_cliff2.tga", target_tris=460, normalize_mode="unit_span",
        )
    elif prop_key == "rock" and pdir:
        res = _import_and_bake_template(
            pdir / "coast_rocks_05" / "coast_rocks_05_1k.gltf",
            default_tga="gr_prop_rock.tga", target_tris=380, normalize_mode="unit_span",
        )
    elif prop_key == "cannon":
        res = _make_sculpted_cannon_template()
    elif prop_key == "barrel":
        res = _make_sculpted_barrel_template()
    elif prop_key == "crate":
        res = _make_sculpted_crate_template()
    elif prop_key == "chest":
        res = _make_sculpted_chest_template()
    elif prop_key == "lantern" and pdir:
        res = _import_and_bake_template(
            pdir / "wooden_lantern_01" / "wooden_lantern_01_1k.gltf",
            default_tga="gr_prop_lantern.tga", target_tris=280, normalize_mode="unit_height",
        )
    elif prop_key == "pier" and pdir:
        res = _import_and_bake_template(
            pdir / "modular_wooden_pier" / "modular_wooden_pier_1k.gltf",
            keep_objs={
                "modular_wooden_pier_section_01": "gr_prop_pier_p.tga",
                "modular_wooden_pier_section_02": "gr_prop_pier_p.tga",
            },
            target_tris=420, normalize_mode="unit_span",
        )
    elif prop_key == "moored_ship" and sdir:
        res = _import_and_bake_template(
            sdir / "dutch_ship_medium" / "dutch_ship_medium_1k.gltf",
            keep_objs={"dutch_ship_medium_hull": "gr_npc_trade_med.tga"},
            target_tris=1550, normalize_mode="unit_span", drop_small_islands=25, max_z_clip=5.02,
        )
    else:
        res = []

    _PROP_CACHE[prop_key] = res
    tot = sum(len(t) for _, t in res)
    print(f"  [CC0-PROP] Cached '{prop_key:12s}' -> {tot} tris ({[n for n, _ in res]})")
    return res


def stamp_prop(
    raw_by_tex: dict[str, list],
    prop_key: str,
    x: float,
    y: float,
    z: float,
    *,
    scale: float | tuple[float, float, float] = 1.0,
    rot_y: float = 0.0,
    sun_dir: tuple[float, float, float] = (0.45, 0.78, -0.42),
    sun_col: tuple[float, float, float] = (0.64, 0.60, 0.52),
    ambient: tuple[float, float, float] = (0.44, 0.42, 0.40),
    tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> int:
    """Штампует кэшированный CC0-проп в raw_by_tex в координатах Storm 1.0 (X, Y_up, Z) с вертексным светом."""
    tpl = get_prop_template(prop_key)
    if not tpl:
        return 0
    sx, sy, sz = (scale, scale, scale) if isinstance(scale, (int, float)) else scale
    ca, sa = math.cos(rot_y), math.sin(rot_y)
    sdx, sdy, sdz = sun_dir
    cnt = 0
    for tga, tris in tpl:
        dst = raw_by_tex.setdefault(tga, [])
        for tri in tris:
            out_t = []
            for px, py, pz, nx, ny, nz, u, v in tri:
                # Масштаб + поворот вокруг вертикальной оси Y
                rx = px * sx * ca - pz * sz * sa + x
                ry = py * sy + y
                rz = px * sx * sa + pz * sz * ca + z
                rnx = nx * ca - nz * sa
                rny = ny
                rnz = nx * sa + nz * ca
                ndotl = max(0.0, rnx * sdx + rny * sdy + rnz * sdz)
                hemi = 0.85 + 0.15 * rny
                r = int(min(255, max(45, (ambient[0] * hemi + sun_col[0] * ndotl) * tint[0] * 255)))
                g = int(min(255, max(45, (ambient[1] * hemi + sun_col[1] * ndotl) * tint[1] * 255)))
                b = int(min(255, max(45, (ambient[2] * hemi + sun_col[2] * ndotl) * tint[2] * 255)))
                out_t.append((rx, ry, rz, u, v, r, g, b))
            dst.append(tuple(out_t))
            cnt += 1
    return cnt
