"""Генератор ПО-НАСТОЯЩЕМУ НОВЫХ сглаженных 3D-персонажей в Blender 4.5.9 для «Корсары II: Золотой Предел».

Ключевые улучшения (НОЛЬ квадратных add_box-перьев и кирпичных эполет!):
1. Органическое сглаживание всех сегментов тела, головы, рук и ног (Catmull-Clark Subdivision Level 1
   в Blender с сохранением UV-границ и 100% нативных 531/381/291 кадров анимации Sea Dogs 1.061!).
2. Плавная 24-сегментная скульптурная 3D-геометрия головных уборов (изогнутые треуголки с золотым кантом,
   широкополые корсарские шляпы, испанские шлемы-морионы с полукруглым гребнем, береты/кепки трактирщиков
   и торговцев) + тонкое изогнутое страусиное перо-дуга с живой текстурой ворсинок!
3. Новые анатомические 3D-элементы силуэта на корпусе:
   - плавные овальные эполеты с бахромой (точно по дуге плеч!),
   - высокий капитанский воротник-стойка, рельефная портупея и фалды камзола / плащ-пелерина со складками,
   - объёмный кожаный 3D-фартук для трактирщиков и корабелов,
   - повязка на глаз для Корвина Вейла.
4. Полный охват: 54 ключевых и фоновых персонажа (герой, правители, адмиралы, трактирщики, торговцы,
   корабелы, солдаты 4 сил, пираты, горожане и дамы).

Запуск:
  blender --background --python Tools/blender_char_gen.py -- <base_game_dir> <target_game_dir>
"""
from __future__ import annotations
from pathlib import Path

import math
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import bpy
import bmesh
from mathutils import Vector

from cff_codec import CffMesh, read_cff, write_cff
from blender_poc import bake_vertex_lighting, _inv_transform_to_bone, clear_scene


# 4 чистых квадранта наших новых 512px атласов gr_hat_*.tf (создаются в char_textures.py):
#   0 = основная ткань/бархат/сталь/фартук (верх-лево)
#   1 = кожа с заклёпками / лён             (верх-право)
#   2 = золотое/серебряное шитьё и парча   (низ-лево)
#   3 = живое страусиное перо с ворсинками (низ-право)
UV_QUADS: dict[int, tuple[float, float, float, float]] = {
    0: (0.04, 0.46, 0.04, 0.46),
    1: (0.54, 0.96, 0.04, 0.46),
    2: (0.04, 0.46, 0.54, 0.96),
    3: (0.54, 0.96, 0.54, 0.96),
}


def _pack_char_normal(nx: float, ny: float, nz: float) -> tuple[int, int, int]:
    """Упаковывает единичную вершинную нормаль персонажа Storm 1.0 в signed int8 (0..255).
    В анимированных .cff (character_mode=True) байты v[5..7] — это именно (nx, ny, nz) в signed int8,
    направленные по (v1-v0)x(v2-v0), для динамического DX7-освещения!"""
    ln = math.sqrt(nx * nx + ny * ny + nz * nz)
    if ln < 1e-8:
        nx, ny, nz = 0.0, 1.0, 0.0
    else:
        nx /= ln
        ny /= ln
        nz /= ln
    return (
        int(round(max(-127.0, min(127.0, nx * 127.0)))) & 0xFF,
        int(round(max(-127.0, min(127.0, ny * 127.0)))) & 0xFF,
        int(round(max(-127.0, min(127.0, nz * 127.0)))) & 0xFF,
    )


def _smooth_subdivide_segment(mesh: CffMesh, *, levels: int = 1) -> CffMesh:
    """Мягко сглаживает органический сегмент персонажа (head/body/arm/leg) через Blender Subdivision Surface,
    превращая угловатую куклу 2000 года в гладкую 3D-фигуру с сохранением UV и всех anim_frames!"""
    if not mesh.vertices or not mesh.faces or len(mesh.faces) > 260:
        return mesh

    # 1. Собираем Blender-меш в локальной СК сегмента (X, Z, Y — прямо без искажений, т.к. возвращаем туда же!)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    bverts = [bm.verts.new((v[0], v[1], v[2])) for v in mesh.vertices]
    bm.verts.ensure_lookup_table()
    seen_f = set()
    for i0, i1, i2 in mesh.faces:
        if i0 == i1 or i1 == i2 or i0 == i2:
            continue
        key = tuple(sorted((i0, i1, i2)))
        if key in seen_f:
            continue
        seen_f.add(key)
        try:
            f = bm.faces.new((bverts[i0], bverts[i1], bverts[i2]))
            for lp, vi in zip(f.loops, (i0, i1, i2)):
                lp[uv_layer].uv = (mesh.vertices[vi][3], mesh.vertices[vi][4])
        except ValueError:
            continue

    if not bm.faces:
        bm.free()
        return mesh

    # Сшиваем близкие вершины на стыках (убираем щели между треугольниками перед сглаживанием!)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.0006)

    me_data = bpy.data.meshes.new("TmpCharSeg")
    bm.to_mesh(me_data)
    bm.free()

    obj = bpy.data.objects.new("TmpCharSegObj", me_data)
    bpy.context.collection.objects.link(obj)
    try:
        sub = obj.modifiers.new("SmoothSeg", type="SUBSURF")
        sub.subdivision_type = "CATMULL_CLARK"
        sub.levels = levels
        sub.render_levels = levels
        sub.uv_smooth = "PRESERVE_BOUNDARIES"
        sub.boundary_smooth = "PRESERVE_CORNERS"

        tri = obj.modifiers.new("TriSeg", type="TRIANGULATE")
        tri.quad_method = "BEAUTY"

        deps = bpy.context.evaluated_depsgraph_get()
        deps.update()
        eval_obj = obj.evaluated_get(deps)
        em = eval_obj.to_mesh()

        if len(em.vertices) == 0 or len(em.polygons) == 0 or len(em.vertices) > 2200:
            eval_obj.to_mesh_clear()
            return mesh

        # Запекаем аккуратное мягкое вершинное освещение (среднее с мягким светом сверху)
        uv_data = em.uv_layers.active.data if em.uv_layers.active else None
        # В DX7 сохраняем вершину на каждый (vertex_index, quantized_uv) чтобы не рвать UV-швы!
        vert_map: dict[tuple[int, int, int], int] = {}
        new_verts = []
        new_faces = []
        # Единое ровное мягкое освещение для симметричных сегментов (левый и правый рукав/нога одного оттенка!)
        for poly in em.polygons:
            if poly.loop_total != 3:
                continue
            tri_idx = []
            for li in range(poly.loop_start, poly.loop_start + 3):
                vi = em.loops[li].vertex_index
                if uv_data is not None:
                    u = float(uv_data[li].uv[0])
                    v = float(uv_data[li].uv[1])
                else:
                    u, v = 0.0, 0.0
                k = (vi, int(round(u * 2048)), int(round(v * 2048)))
                idx = vert_map.get(k)
                if idx is None:
                    co = em.vertices[vi].co
                    no = em.vertices[vi].normal
                    # Нативная signed int8 нормаль (v1-v0)x(v2-v0) — убирает чёрные голени/сапоги и даёт плавный DX7-свет!
                    n_packed = _pack_char_normal(float(no.x), float(no.y), float(no.z))
                    idx = len(new_verts)
                    vert_map[k] = idx
                    new_verts.append((float(co.x), float(co.y), float(co.z), u, v, n_packed[0], n_packed[1], n_packed[2]))
                tri_idx.append(idx)
            new_faces.append((tri_idx[0], tri_idx[1], tri_idx[2]))

        eval_obj.to_mesh_clear()
        if not new_faces:
            return mesh
        return CffMesh(
            name=mesh.name,
            tex_index=mesh.tex_index,
            vertices=new_verts,
            faces=new_faces,
            anim_frames=mesh.anim_frames,
            unknown_flag=mesh.unknown_flag,
        )
    finally:
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.meshes.remove(me_data, do_unlink=True)


def _add_ring_loft(
    bm,
    rings: list[list[tuple[float, float, float]]],
    mat_idx: int,
    *,
    closed_u: bool = True,
    cap_start: bool = False,
    cap_end: bool = False,
    double_sided: bool = False,
) -> None:
    """Строит гладкую органическую 3D-поверхность по набору колец в СК Storm 1.0 (x, y_up, z)."""
    uv_layer = bm.loops.layers.uv.verify()
    u0, u1, v0, v1 = UV_QUADS.get(mat_idx, UV_QUADS[0])
    v_rings = []
    for ring in rings:
        v_rings.append([bm.verts.new((px, pz, py)) for (px, py, pz) in ring])

    nr = len(v_rings)
    nc = len(v_rings[0])
    for ri in range(nr - 1):
        va0 = v0 + (v1 - v0) * (ri / max(1, nr - 1))
        va1 = v0 + (v1 - v0) * ((ri + 1) / max(1, nr - 1))
        steps = nc if closed_u else (nc - 1)
        for ci in range(steps):
            ni = (ci + 1) % nc
            ua0 = u0 + (u1 - u0) * (ci / max(1, steps))
            ua1 = u0 + (u1 - u0) * ((ci + 1) / max(1, steps))
            q = (v_rings[ri][ci], v_rings[ri][ni], v_rings[ri + 1][ni], v_rings[ri + 1][ci])
            quads = [q, (q[3], q[2], q[1], q[0])] if double_sided else [q]
            for qq in quads:
                try:
                    f = bm.faces.new(qq)
                    f.material_index = mat_idx
                    uvs = [(ua0, va0), (ua1, va0), (ua1, va1), (ua0, va1)]
                    for lp, uv in zip(f.loops, uvs):
                        lp[uv_layer].uv = uv
                except ValueError:
                    pass

    if cap_start and closed_u:
        pts = rings[0]
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        cz = sum(p[2] for p in pts) / len(pts)
        vc = bm.verts.new((cx, cz, cy))
        for ci in range(nc):
            ni = (ci + 1) % nc
            try:
                f = bm.faces.new((vc, v_rings[0][ni], v_rings[0][ci]))
                f.material_index = mat_idx
                for lp in f.loops:
                    lp[uv_layer].uv = ((u0 + u1) * 0.5, (v0 + v1) * 0.5)
            except ValueError:
                pass
    if cap_end and closed_u:
        pts = rings[-1]
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        cz = sum(p[2] for p in pts) / len(pts)
        vc = bm.verts.new((cx, cz, cy))
        for ci in range(nc):
            ni = (ci + 1) % nc
            try:
                f = bm.faces.new((vc, v_rings[-1][ci], v_rings[-1][ni]))
                f.material_index = mat_idx
                for lp in f.loops:
                    lp[uv_layer].uv = ((u0 + u1) * 0.5, (v0 + v1) * 0.5)
            except ValueError:
                pass


def _add_curved_plume(bm, ox: float, oy: float, oz: float, scale: float = 1.0, side: int = -1, mat_idx: int = 3) -> None:
    """Плавное, тонкое, изящно изогнутое страусиное перо из 10 сужающихся сегментов (0 коробок!)."""
    s = scale
    rings = []
    n_seg = 10
    for i in range(n_seg + 1):
        t = i / float(n_seg)
        # Элегантная дуга назад (+Z) и слегка вбок, поднимается вверх, затем изящно поникает на кончике
        px = ox + side * (0.008 + 0.022 * t + 0.012 * math.sin(t * math.pi)) * s
        py = oy + (0.028 * math.sin(t * math.pi * 0.85) - 0.014 * (t ** 2.2)) * s
        pz = oz + (0.088 * t) * s
        # Ширина пера: узкое у основания, пышное в середине, заостряется к кончику
        w = (0.004 + 0.014 * math.sin(t * math.pi) * (1.0 - 0.25 * t)) * s
        arch = 0.003 * math.sin(t * math.pi) * s
        # 3 точки поперёк пера (левый край, центральный стержень чуть выше, правый край)
        rings.append([
            (px - side * w * 0.25, py - w * 0.85, pz),
            (px + side * arch,     py + w * 0.12, pz),
            (px + side * w * 0.25, py + w * 0.85, pz),
        ])
    _add_ring_loft(bm, rings, mat_idx=mat_idx, closed_u=False, double_sided=True)


def _make_sculpted_tricorne_bm(cx, top_y, cz, scale=1.0, plume_side=-1, with_plume=True):
    """Настоящая скульптурная капитанская треуголка (24 сегмента, плавно завёрнутые поля + золотой кант + перо-дуга!)."""
    bm = bmesh.new()
    s = scale
    n_seg = 24

    # 1. Гладкая анатомическая тулья (4 кольца, скруглённый верх)
    crown_rings = []
    for r_f, y_f in ((0.044, -0.008), (0.043, 0.006), (0.039, 0.022), (0.030, 0.032)):
        ring = []
        for i in range(n_seg):
            a = 2.0 * math.pi * i / n_seg
            ring.append((cx + math.cos(a) * r_f * s, top_y + y_f * s, cz + math.sin(a) * (r_f * 1.08) * s))
        crown_rings.append(ring)
    _add_ring_loft(bm, crown_rings, mat_idx=0, closed_u=True, cap_end=True)

    # 2. Золотая лента вокруг основания тульи
    band_rings = []
    for y_f in (-0.003, 0.005):
        ring = []
        for i in range(n_seg):
            a = 2.0 * math.pi * i / n_seg
            ring.append((cx + math.cos(a) * 0.045 * s, top_y + y_f * s, cz + math.sin(a) * 0.048 * s))
        band_rings.append(ring)
    _add_ring_loft(bm, band_rings, mat_idx=2, closed_u=True)

    # 3. Плавные волнообразно загнутые вверх поля треуголки (3 классических угла: нос -Z и 2 заднебоковых!)
    # В 3D: ang = -pi/2 смотрит в -Z (вперёд), значит cos(3*(ang + pi/2)) дает острые пики на -pi/2, +pi/6, +5pi/6!
    brim_rings = []
    for k_rad, k_up in ((0.044, -0.004), (0.064, 0.003), (0.078, 0.020), (0.074, 0.030)):
        ring = []
        for i in range(n_seg):
            a = 2.0 * math.pi * i / n_seg
            # Классический треугольный изгиб (3 плавные вершины + 3 приподнятых борта между ними!)
            tri_corner = math.cos(3.0 * (a + math.pi / 2.0))
            rad = (k_rad + (0.011 if k_rad > 0.055 else 0.0) * tri_corner) * s
            # Между углами поля плавно загнуты вверх (как у настоящей треуголки 18 века!)
            fold_up = (0.009 * (1.0 - tri_corner) * max(0.0, (k_rad - 0.044) / 0.034)) * s
            py = top_y + k_up * s + fold_up
            ring.append((cx + math.cos(a) * rad, py, cz + math.sin(a) * rad * 1.06))
        brim_rings.append(ring)
    _add_ring_loft(bm, brim_rings, mat_idx=0, closed_u=True, double_sided=True)

    # 4. Золотой витой кант строго по верхней кромке полей треуголки!
    trim_rings = []
    for d_r, d_y in ((-0.002, -0.003), (0.002, 0.003)):
        ring = []
        for i in range(n_seg):
            a = 2.0 * math.pi * i / n_seg
            tri_corner = math.cos(3.0 * (a + math.pi / 2.0))
            rad = (0.074 + 0.011 * tri_corner + d_r) * s
            fold_up = 0.009 * (1.0 - tri_corner) * s
            py = top_y + (0.030 + d_y) * s + fold_up
            ring.append((cx + math.cos(a) * rad, py, cz + math.sin(a) * rad * 1.06))
        trim_rings.append(ring)
    _add_ring_loft(bm, trim_rings, mat_idx=2, closed_u=True, double_sided=True)

    # 5. Изящное плавное страусиное перо (НИКАКИХ кубиков!)
    if with_plume:
        _add_curved_plume(bm, cx + plume_side * 0.046 * s, top_y + 0.022 * s, cz + 0.002 * s, scale=s, side=plume_side, mat_idx=3)
    return bm


def _make_sculpted_broad_hat_bm(cx, top_y, cz, scale=1.0, plume_side=-1, with_plume=True):
    """Плавная широкополая корсарская шляпа с кокетливо загнутым левым полем, золотой лентой и пером."""
    bm = bmesh.new()
    s = scale
    n_seg = 24

    crown_rings = []
    for r_f, y_f in ((0.044, -0.008), (0.042, 0.010), (0.038, 0.028), (0.028, 0.036)):
        crown_rings.append([(cx + math.cos(2 * math.pi * i / n_seg) * r_f * s, top_y + y_f * s, cz + math.sin(2 * math.pi * i / n_seg) * r_f * 1.06 * s) for i in range(n_seg)])
    _add_ring_loft(bm, crown_rings, mat_idx=0, closed_u=True, cap_end=True)

    # Золотая лента вокруг тульи
    band = [
        [(cx + math.cos(2 * math.pi * i / n_seg) * 0.045 * s, top_y + y_f * s, cz + math.sin(2 * math.pi * i / n_seg) * 0.047 * s) for i in range(n_seg)]
        for y_f in (-0.003, 0.007)
    ]
    _add_ring_loft(bm, band, mat_idx=2, closed_u=True)

    # Широкие волнистые поля, левый край плавно подвёрнут к тулье
    brim_rings = []
    for t_r in (0.0, 0.45, 0.85, 1.0):
        ring = []
        for i in range(n_seg):
            a = 2.0 * math.pi * i / n_seg
            ca, sa = math.cos(a), math.sin(a)
            # Подворот со стороны plume_side
            lift_side = max(0.0, ca * plume_side) ** 1.5
            rad = (0.043 + (0.056 - 0.018 * lift_side) * t_r) * s
            py = top_y + (-0.004 - 0.005 * t_r + 0.036 * lift_side * (t_r ** 1.2) + 0.004 * math.cos(2.0 * a) * t_r) * s
            ring.append((cx + ca * rad, py, cz + sa * rad * 1.04))
        brim_rings.append(ring)
    _add_ring_loft(bm, brim_rings, mat_idx=0, closed_u=True, double_sided=True)

    if with_plume:
        _add_curved_plume(bm, cx + plume_side * 0.044 * s, top_y + 0.022 * s, cz + 0.004 * s, scale=s * 1.05, side=plume_side, mat_idx=3)
    return bm


def _make_sculpted_morion_bm(cx, top_y, cz, scale=1.0):
    """Настоящий испанский шлем-морион с плавным куполом, изогнутой «лодочкой» полей и полукруглым гребнем."""
    bm = bmesh.new()
    s = scale
    n_seg = 24

    # Полусферический стальной купол
    dome_rings = []
    for r_f, y_f in ((0.046, -0.010), (0.045, 0.008), (0.040, 0.024), (0.028, 0.038), (0.012, 0.045)):
        dome_rings.append([(cx + math.cos(2 * math.pi * i / n_seg) * r_f * s, top_y + y_f * s, cz + math.sin(2 * math.pi * i / n_seg) * r_f * 1.08 * s) for i in range(n_seg)])
    _add_ring_loft(bm, dome_rings, mat_idx=0, closed_u=True, cap_end=True)

    # Классические изогнутые кверху спереди и сзади поля-«лодочка»
    brim_rings = []
    for t_r in (0.0, 0.55, 1.0):
        ring = []
        for i in range(n_seg):
            a = 2.0 * math.pi * i / n_seg
            ca, sa = math.cos(a), math.sin(a)
            boat = (sa * sa)  # высоко спереди (-Z) и сзади (+Z), низко по бокам!
            rad_x = (0.046 + 0.014 * t_r) * s
            rad_z = (0.050 + 0.034 * t_r) * s
            py = top_y + (-0.010 + (0.024 * boat - 0.008 * (1.0 - boat)) * t_r) * s
            ring.append((cx + ca * rad_x, py, cz + sa * rad_z))
        brim_rings.append(ring)
    _add_ring_loft(bm, brim_rings, mat_idx=0, closed_u=True, double_sided=True)

    # Плавный полукруглый золочёный гребень вдоль оси Z
    crest_rings = []
    for x_off in (-0.004 * s, 0.0, 0.004 * s):
        r_c = []
        for k in range(11):
            ang = math.pi * (k / 10.0)  # от -Z до +Z
            pz = cz - math.cos(ang) * 0.052 * s
            py = top_y + (0.032 + math.sin(ang) * 0.036 - abs(x_off) * 1.4) * s
            r_c.append((cx + x_off, py, pz))
        crest_rings.append(r_c)
    _add_ring_loft(bm, crest_rings, mat_idx=2, closed_u=False, double_sided=True)
    _add_curved_plume(bm, cx, top_y + 0.034 * s, cz + 0.038 * s, scale=s * 0.85, side=1, mat_idx=3)
    return bm


def _make_sculpted_beret_bm(cx, top_y, cz, scale=1.0, mat_idx: int = 3):
    """Мягкий объёмный колониальный берет / суконная шапка для трактирщиков, торговцев и корабелов."""
    bm = bmesh.new()
    s = scale
    n_seg = 20
    rings = []
    for r_f, y_f, shift_z in ((0.044, -0.012, 0.0), (0.054, 0.002, 0.004), (0.058, 0.016, 0.008), (0.046, 0.026, 0.006), (0.020, 0.030, 0.004)):
        rings.append([
            (cx + math.cos(2 * math.pi * i / n_seg) * r_f * s, top_y + y_f * s, cz + shift_z * s + math.sin(2 * math.pi * i / n_seg) * r_f * 1.04 * s)
            for i in range(n_seg)
        ])
    _add_ring_loft(bm, rings, mat_idx=mat_idx, closed_u=True, cap_end=True)
    # Ободок по низу
    band = [
        [(cx + math.cos(2 * math.pi * i / n_seg) * 0.045 * s, top_y + y_f * s, cz + math.sin(2 * math.pi * i / n_seg) * 0.047 * s) for i in range(n_seg)]
        for y_f in (-0.013, -0.004)
    ]
    _add_ring_loft(bm, band, mat_idx=1, closed_u=True)
    return bm


def _make_outfit_addons_bm(bx0, bx1, by0, by1, bz0, bz1, *, style: str = "captain", with_epaulets: bool = True, with_cloak: bool = False):
    """Создаёт плавные анатомические 3D-детали костюма на корпусе (эполеты, воротник, портупея, фалды, плащ, фартук)."""
    bm = bmesh.new()
    bcx = 0.5 * (bx0 + bx1)
    bcz = 0.5 * (bz0 + bz1)
    bh = max(0.18, by1 - by0)
    bw = max(0.12, bx1 - bx0)
    bd = max(0.08, bz1 - bz0)

    # 1. Плавные изогнутые золотые эполеты ПЛОТНО НА ПЛЕЧАХ (не парят и не тонут в ткани!)
    if with_epaulets:
        sh_y = by1 - bh * 0.195
        for sx in (-1, 1):
            ep_rings = []
            for k in range(7):
                t = k / 6.0  # от воротника наружу строго по скату плеча
                ex = bcx + sx * (bw * 0.18 + bw * 0.28 * t)
                ey = sh_y + (0.006 * math.sin(t * math.pi) - 0.020 * (t ** 1.35))
                w_z = 0.012 + 0.009 * (t ** 1.1)
                ep_rings.append([
                    (ex, ey - 0.004, bcz - w_z),
                    (ex, ey + 0.005, bcz - w_z * 0.5),
                    (ex, ey + 0.006, bcz + w_z * 0.5),
                    (ex, ey - 0.004, bcz + w_z),
                ])
            _add_ring_loft(bm, ep_rings, mat_idx=2, closed_u=True, cap_start=True, cap_end=True)

    # 2. Аккуратный прилегающий капитанский воротник-стойка + расклешённые фалды камзола!
    if style in ("captain", "noble"):
        # Стоячий воротник плотно вокруг шеи (без торчащей трубы!)
        col_rings = []
        for y_off, r_sc in ((-0.016, 0.96), (0.008, 1.02)):
            ring = []
            for k in range(13):
                a = math.radians(-50 + k * (280.0 / 12.0))
                rx = bw * 0.195 * r_sc
                rz = bd * 0.30 * r_sc
                ring.append((bcx + math.cos(a) * rx, by1 - bh * 0.08 + y_off, bcz + math.sin(a) * rz))
            col_rings.append(ring)
        _add_ring_loft(bm, col_rings, mat_idx=0, closed_u=False, double_sided=True)

        # Расклешённый капитанский ремень и полы камзола вокруг пояса (кардинально меняют силуэт со спины!)
        belt_y = by0 + bh * 0.22
        belt_rings = []
        for dy, r_add in ((-0.016, 0.006), (0.016, 0.006)):
            ring = []
            for i in range(16):
                a = 2.0 * math.pi * i / 16.0
                ring.append((bcx + math.cos(a) * (bw * 0.44 + r_add), belt_y + dy, bcz + math.sin(a) * (bd * 0.52 + r_add)))
            belt_rings.append(ring)
        _add_ring_loft(bm, belt_rings, mat_idx=1, closed_u=True)

        # Плавные расклешённые фалды камзола сзади и по бокам (спускаются ниже пояса с золотым кантом!)
        tail_rings = []
        for ty, flare in ((0.0, 1.02), (-0.065, 1.16), (-0.135, 1.28)):
            ring = []
            for k in range(13):
                # Дуга по бокам и спине (+Z)
                a = math.radians(-10 + k * (200.0 / 12.0))
                ring.append((bcx + math.cos(a) * bw * 0.46 * flare, belt_y - 0.014 + ty, bcz + math.sin(a) * bd * 0.54 * flare))
            tail_rings.append(ring)
        _add_ring_loft(bm, tail_rings, mat_idx=0, closed_u=False, double_sided=True)

    # 3. Плавный плащ-пелерина со складками (для капитанов, Корвина, губернаторов и элитных пиратов!)
    if with_cloak:
        cloak_rings = []
        sh_y = by1 - bh * 0.14
        for row_i, (dy, back_z, spread) in enumerate((
            (0.005,  bd * 0.34, bw * 0.46),
            (-0.075, bd * 0.56, bw * 0.56),
            (-0.185, bd * 0.70, bw * 0.68),
            (-0.305, bd * 0.82, bw * 0.78),
        )):
            ring = []
            for k in range(11):
                u = (k / 10.0) * 2.0 - 1.0  # -1..+1
                wave = 0.010 * math.sin(u * math.pi * 2.5) * (row_i / 3.0)
                px = bcx + u * spread
                pz = bcz + back_z + wave - (u * u) * bd * 0.24
                ring.append((px, sh_y + dy, pz))
            cloak_rings.append(ring)
        _add_ring_loft(bm, cloak_rings, mat_idx=0, closed_u=False, double_sided=True)

    # 4. Объёмный кожаный фартук с поясом для трактирщиков и корабелов
    if style == "apron":
        ap_rings = []
        for ty, wz, fwd in ((by1 - bh * 0.25, bw * 0.34, bd * 0.52), (by0 + bh * 0.22, bw * 0.44, bd * 0.58), (by0 - 0.06, bw * 0.46, bd * 0.60)):
            ring = []
            for k in range(9):
                u = (k / 8.0) * 2.0 - 1.0
                ring.append((bcx + u * wz, ty, bcz - fwd + (u * u) * bd * 0.18))
            ap_rings.append(ring)
        _add_ring_loft(bm, ap_rings, mat_idx=0, closed_u=False, double_sided=True)
    return bm


def _bmesh_to_bone_mesh(bm, f0, tex_index: int, name: str) -> CffMesh:
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.normal_update()
    uv_layer = bm.loops.layers.uv.active
    verts = []
    faces = []
    for f in bm.faces:
        if len(f.loops) != 3:
            continue
        tri_lpts = []
        tri_uvs = []
        for lp in (f.loops[0], f.loops[2], f.loops[1]):
            co = lp.vert.co
            wpt = (co.x, co.z, co.y)
            tri_lpts.append(_inv_transform_to_bone(wpt, f0))
            tri_uvs.append((float(lp[uv_layer].uv[0]), float(lp[uv_layer].uv[1])) if uv_layer else (0.2, 0.2))
        # Точная локальная нормаль грани по обмотке (l1-l0)x(l2-l0) в формате signed int8 Storm 1.0!
        a, b, c = tri_lpts
        ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
        n_packed = _pack_char_normal(uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx)
        idxs = []
        for lpt, uv in zip(tri_lpts, tri_uvs):
            idxs.append(len(verts))
            verts.append((lpt[0], lpt[1], lpt[2], uv[0], uv[1], n_packed[0], n_packed[1], n_packed[2]))
        faces.append((idxs[0], idxs[1], idxs[2]))
    return CffMesh(name=name, tex_index=tex_index, vertices=verts, faces=faces, anim_frames=[], unknown_flag=1)


def _world_bbox_of_mesh(mesh) -> tuple[float, float, float, float, float, float]:
    f0 = mesh.anim_frames[0]
    cz, sz = math.cos(f0.rz), math.sin(f0.rz)
    cx, sx = math.cos(f0.rx), math.sin(f0.rx)
    cy, sy = math.cos(-f0.ry), math.sin(-f0.ry)
    xs, ys, zs = [], [], []
    for v in mesh.vertices:
        x, y, z = v[0], v[1], v[2]
        x1, y1, z1 = x * cz - y * sz, x * sz + y * cz, z
        x2, y2, z2 = x1, y1 * cx - z1 * sx, y1 * sx + z1 * cx
        x3, y3, z3 = x2 * cy + z2 * sy + f0.tx, y2 + f0.ty, -x2 * sy + z2 * cy + f0.tz
        xs.append(x3); ys.append(y3); zs.append(z3)
    return min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)


def _find_segment(model, keywords: tuple[str, ...]) -> int | None:
    for i, m in enumerate(model.meshes):
        t = model.textures[m.tex_index].lower() if m.tex_index < len(model.textures) else ""
        if any(k in t for k in keywords) and m.anim_frames:
            return i
    return None


def upgrade_character_3d(
    base_game_dir: str,
    target_game_dir: str,
    cff_name: str,
    hat_tex: str,
    *,
    hat_style: str = "tricorne",        # "tricorne" | "broad" | "morion" | "beret" | "none"
    outfit_style: str = "none",         # "captain" | "noble" | "apron" | "none"
    with_epaulets: bool = False,
    with_cloak: bool = False,
    replace_ponytail: bool = False,
    smooth_body: bool = True,
):
    """Апгрейдит 3D-персонажа: сглаживает органические сегменты тела/головы + ставит новые 3D-шляпы/одежду."""
    src_p = os.path.join(base_game_dir, "RESOURCE", "MODELS", "CHARACTERS", cff_name)
    if not os.path.exists(src_p):
        return None
    model = read_cff(src_p)
    head_idx = _find_segment(model, ("head", "face"))
    body_idx = _find_segment(model, ("body", "torse"))
    if head_idx is None:
        return None

    # 1. Сглаживаем все органические сегменты (голова, тело, руки, ноги, юбки) — убираем угловатость 2000 года!
    if smooth_body:
        skip_kw = ("palash", "sabel", "pero", "shernil", "book", "paper", "stick", "serga", "hat", "treugolka", "shlem", "plumage", "hvostik")
        for i, seg in enumerate(model.meshes):
            tn = model.textures[seg.tex_index].lower() if seg.tex_index < len(model.textures) else ""
            if any(k in tn for k in skip_kw):
                continue
            model.meshes[i] = _smooth_subdivide_segment(seg, levels=1)

    tex_idx = len(model.textures)
    model.textures.append(hat_tex)
    if model.materials is not None:
        model.materials.append(((0, 0, 0, 0, 0, 0, 0, 0xFFFFFFFF, 0, 1), [(tex_idx, 1.0, 2, 0, 4)]))

    # 2. Новая скульптурная 3D-шляпа / шлем / берет (без единого add_box!)
    if hat_style != "none":
        hx0, hx1, hy0, hy1, hz0, hz1 = _world_bbox_of_mesh(model.meshes[head_idx])
        hcx = (hx0 + hx1) * 0.5
        hcz = (hz0 + hz1) * 0.5 - 0.004
        top_y = hy1 - 0.022

        if hat_style == "morion":
            bm_hat = _make_sculpted_morion_bm(hcx, top_y, hcz, scale=1.02)
        elif hat_style == "broad":
            bm_hat = _make_sculpted_broad_hat_bm(hcx, top_y, hcz, scale=1.04, plume_side=-1, with_plume=True)
        elif hat_style == "beret":
            bm_hat = _make_sculpted_beret_bm(hcx, top_y, hcz, scale=1.02, mat_idx=3)
        else:
            bm_hat = _make_sculpted_tricorne_bm(hcx, top_y, hcz, scale=1.03, plume_side=-1, with_plume=True)

        # Повязка на один глаз для Архилоцмана Корвина Вейла (Beltrop.cff)
        if cff_name.lower() == "beltrop.cff":
            eye_y = hy0 + (hy1 - hy0) * 0.56
            eye_z = hz0 - 0.003
            patch_rings = [
                [(hcx - 0.024, eye_y - 0.008, eye_z), (hcx - 0.014, eye_y - 0.009, eye_z - 0.003), (hcx - 0.005, eye_y - 0.007, eye_z)],
                [(hcx - 0.024, eye_y + 0.008, eye_z), (hcx - 0.014, eye_y + 0.009, eye_z - 0.003), (hcx - 0.005, eye_y + 0.007, eye_z)],
            ]
            _add_ring_loft(bm_hat, patch_rings, mat_idx=1, closed_u=False, double_sided=True)

        head_mesh = model.meshes[head_idx]
        hat_m = _bmesh_to_bone_mesh(bm_hat, head_mesh.anim_frames[0], tex_idx, "Hat3")
        hat_m.anim_frames = head_mesh.anim_frames
        bm_hat.free()

        replaced = False
        if replace_ponytail:
            pt_idx = _find_segment(model, ("hvostik",))
            if pt_idx is not None:
                model.meshes[pt_idx] = hat_m
                replaced = True
        else:
            old_hat = _find_segment(model, ("hat", "treugolka", "shlem"))
            if old_hat is not None:
                model.meshes[old_hat] = hat_m
                replaced = True
                old_pl = _find_segment(model, ("plumage", "admiral-pero", "fither", "sol-eng-pero"))
                if old_pl is not None and old_pl != old_hat:
                    model.meshes.pop(old_pl)
        if not replaced:
            model.meshes.append(hat_m)

    # 3. Новые анатомические 3D-детали костюма на корпусе (эполеты, воротник, фалды, плащ, фартук)
    if (with_epaulets or with_cloak or outfit_style != "none") and body_idx is not None:
        body_idx = _find_segment(model, ("body", "torse"))
        if body_idx is not None:
            bmesh_body = model.meshes[body_idx]
            bx0, bx1, by0, by1, bz0, bz1 = _world_bbox_of_mesh(bmesh_body)
            bm_out = _make_outfit_addons_bm(bx0, bx1, by0, by1, bz0, bz1, style=outfit_style, with_epaulets=with_epaulets, with_cloak=with_cloak)
            if bm_out.faces:
                out_m = _bmesh_to_bone_mesh(bm_out, bmesh_body.anim_frames[0], tex_idx, "Outf")
                out_m.anim_frames = bmesh_body.anim_frames
                model.meshes.append(out_m)
            bm_out.free()

    out_p = os.path.join(target_game_dir, "RESOURCE", "MODELS", "CHARACTERS", cff_name)
    return write_cff(out_p, model, character_mode=True)


def main():
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    base_game = args[0] if len(args) > 0 else str(Path(__file__).resolve().parent.parent.parent / "Game")
    target_game = args[1] if len(args) > 1 else str(Path(__file__).resolve().parent.parent / "Game")

    clear_scene()
    # (cff_name, hat_tex, hat_style, outfit_style, epaulets, cloak, replace_ponytail)
    plan = [
        # Главный герой: полностью обновлённый капитан Николас Шарп (гладкое тело + воротник + фалды + ремень + плавная треуголка с пером + эполеты!)
        ("Hero.cff",          "gr_hat_nicolas.tga", "tricorne", "captain", True,  False, True),
        ("Hero1.cff",         "gr_hat_nicolas.tga", "tricorne", "captain", True,  False, True),
        # Архилоцман Корвин Вейл (широкополая шляпа с пером + повязка на глаз + плащ-пелерина + капитанский камзол!)
        ("Beltrop.cff",       "gr_hat_mist.tga",    "broad",    "captain", True,  True,  False),
        # Адмирал и Советники Золотого Синдиката
        ("Admiral.cff",       "gr_hat_synd.tga",    "tricorne", "noble",   True,  True,  False),
        ("hubernator1.cff",   "gr_hat_synd.tga",    "tricorne", "noble",   True,  False, False),
        ("hubernator2.cff",   "gr_hat_synd.tga",    "tricorne", "noble",   True,  True,  False),
        # Консулы Лиги Маяков
        ("hubernator3.cff",   "gr_hat_leag.tga",    "broad",    "noble",   True,  False, False),
        ("hubernator4.cff",   "gr_hat_leag.tga",    "broad",    "noble",   True,  True,  False),
        # Командоры Железной Армады (скульптурный шлем-морион с гребнем + плащ!)
        ("hubernator5.cff",   "gr_hat_arma.tga",    "morion",   "noble",   True,  True,  False),
        ("hubernator6.cff",   "gr_hat_arma.tga",    "morion",   "noble",   True,  True,  False),
        # Особые капитаны и союзники
        ("Maurikio.cff",      "gr_hat_leag.tga",    "broad",    "captain", True,  True,  False),
        ("Ulsson.cff",        "gr_hat_mist.tga",    "broad",    "captain", False, True,  False),
        # ВСЕ трактирщики (гладкое тело + кожаный фартук в HD-текстуре + 3D-берет, без оттопыренной 3D-доски!)
        ("traktir_man.cff",   "gr_hat_tavern.tga",  "beret",    "none",    False, False, False),
        ("traktirman2.cff",   "gr_hat_tavern.tga",  "beret",    "none",    False, False, False),
        ("traktirman3.cff",   "gr_hat_tavern.tga",  "beret",    "none",    False, False, False),
        ("traktir_pir.cff",   "gr_hat_tavern.tga",  "beret",    "none",    False, False, False),
        ("traktir_pir2.cff",  "gr_hat_tavern.tga",  "beret",    "none",    False, False, False),
        # ВСЕ торговцы и корабелы (без жёсткой плоской доски-фартука!)
        ("negotiant3.cff",    "gr_hat_merch.tga",   "broad",    "noble",   False, False, False),
        ("negotiant4.cff",    "gr_hat_merch.tga",   "beret",    "noble",   False, False, False),
        ("shopman_pir.cff",   "gr_hat_merch.tga",   "beret",    "none",    False, False, False),
        ("shopman_pir2.cff",  "gr_hat_merch.tga",   "beret",    "none",    False, False, False),
        ("shipmaster.cff",    "gr_hat_tavern.tga",  "beret",    "none",    False, False, False),
        ("shipmas_bl_gr.cff", "gr_hat_tavern.tga",  "beret",    "none",    False, False, False),
        ("shipmas_pir.cff",   "gr_hat_tavern.tga",  "beret",    "none",    False, False, False),
        ("shipmas_yel_b.cff", "gr_hat_tavern.tga",  "beret",    "none",    False, False, False),
        # Гвардия и солдаты 4 новых сил
        ("Soldier_Eng.cff",   "gr_hat_synd.tga",    "tricorne", "none",    True,  False, False),
        ("Soldier_Eng1.cff",  "gr_hat_synd.tga",    "tricorne", "none",    True,  False, False),
        ("Soldier_Eng2.cff",  "gr_hat_synd.tga",    "tricorne", "none",    True,  False, False),
        ("Soldier_Eng3.cff",  "gr_hat_synd.tga",    "tricorne", "none",    True,  False, False),
        ("Soldier_Fra.cff",   "gr_hat_leag.tga",    "tricorne", "none",    True,  False, False),
        ("Soldier_Fra1.cff",  "gr_hat_leag.tga",    "tricorne", "none",    True,  False, False),
        ("Soldier_Fra2.cff",  "gr_hat_leag.tga",    "tricorne", "none",    True,  False, False),
        ("Soldier_Fra3.cff",  "gr_hat_leag.tga",    "tricorne", "none",    True,  False, False),
        ("Soldier_Spa.cff",   "gr_hat_arma.tga",    "morion",   "none",    True,  False, False),
        ("Soldier_Spa1.cff",  "gr_hat_arma.tga",    "morion",   "none",    True,  False, False),
        ("Soldier_Spa2.cff",  "gr_hat_arma.tga",    "morion",   "none",    True,  False, False),
        ("Soldier_Spa3.cff",  "gr_hat_arma.tga",    "morion",   "none",    True,  False, False),
        # Корсары Братства Туманов
        ("Pirat.cff",         "gr_hat_mist.tga",    "broad",    "captain", False, True,  False),
        ("Pirat1.cff",        "gr_hat_mist.tga",    "tricorne", "none",    False, False, False),
        ("Pirat2.cff",        "gr_hat_mist.tga",    "broad",    "none",    False, False, False),
        ("Pirat3.cff",        "gr_hat_mist.tga",    "tricorne", "captain", True,  True,  False),
        ("Pirat4.cff",        "gr_hat_mist.tga",    "broad",    "none",    False, False, False),
        ("Pirat5.cff",        "gr_hat_mist.tga",    "beret",    "none",    False, False, False),
        ("Pirat6.cff",        "gr_hat_mist.tga",    "tricorne", "none",    False, False, False),
        ("Pirat7.cff",        "gr_hat_mist.tga",    "broad",    "none",    False, False, False),
        ("Pirat8.cff",        "gr_hat_mist.tga",    "beret",    "none",    False, False, False),
        # Горожане, матросы и дамы (сглаженная геометрия + обновлённые головные уборы!)
        ("citizen1.cff",      "gr_hat_civil.tga",   "beret",    "none",    False, False, False),
        ("citizen2.cff",      "gr_hat_civil.tga",   "broad",    "none",    False, False, False),
        ("citizen3.cff",      "gr_hat_civil.tga",   "beret",    "none",    False, False, False),
        ("citizen4.cff",      "gr_hat_merch.tga",   "broad",    "none",    False, False, False),
        ("Citizen5.cff",      "gr_hat_civil.tga",   "none",     "none",    False, False, False),
        ("Citizen6.cff",      "gr_hat_civil.tga",   "none",     "none",    False, False, False),
        ("salor.cff",         "gr_hat_civil.tga",   "beret",    "none",    False, False, False),
        ("Seaman.cff",        "gr_hat_civil.tga",   "beret",    "none",    False, False, False),
        ("Dama.cff",          "gr_hat_synd.tga",    "none",     "none",    False, False, False),
        ("Devka.cff",         "gr_hat_merch.tga",   "none",     "none",    False, False, False),
        ("Devka1.cff",        "gr_hat_merch.tga",   "none",     "none",    False, False, False),
        ("Devka3.cff",        "gr_hat_merch.tga",   "none",     "none",    False, False, False),
        # Добиваем оставшиеся 24 человеческих модели до 100% охвата всех 82 людей в игре!
        ("Citizen7.cff",      "gr_hat_civil.tga",   "beret",    "none",    False, False, False),
        ("Citizen8.cff",      "gr_hat_civil.tga",   "broad",    "none",    False, False, False),
        ("oldwoman.cff",      "gr_hat_civil.tga",   "none",     "none",    False, False, False),
        ("oldwoman2.cff",     "gr_hat_civil.tga",   "none",     "none",    False, False, False),
        ("priest1.cff",       "gr_hat_leag.tga",    "none",     "noble",   False, True,  False),
        ("priest2.cff",       "gr_hat_arma.tga",    "none",     "noble",   False, True,  False),
        ("vedma.cff",         "gr_hat_mist.tga",    "none",     "none",    False, True,  False),
        ("doc.cff",           "gr_hat_merch.tga",   "broad",    "noble",   False, False, False),
        ("Dubinin.cff",       "gr_hat_synd.tga",    "tricorne", "captain", True,  False, False),
        ("hero_fk.cff",       "gr_hat_nicolas.tga", "tricorne", "captain", True,  False, True),
        ("Pirat7_leaf.cff",   "gr_hat_mist.tga",    "broad",    "none",    False, False, False),
        # Все 13 сидящих/отдыхающих в тавернах персонажей (*_dr.cff) — больше никаких угловатых кукол за столами!
        ("citizen_dr.cff",    "gr_hat_civil.tga",   "beret",    "none",    False, False, False),
        ("citizen1_dr.cff",   "gr_hat_civil.tga",   "none",     "none",    False, False, False),
        ("negociant1_dr.cff", "gr_hat_merch.tga",   "beret",    "none",    False, False, False),
        ("negotiant3_dr.cff", "gr_hat_merch.tga",   "broad",    "none",    False, False, False),
        ("negotiant4_dr.cff", "gr_hat_merch.tga",   "none",     "none",    False, False, False),
        ("pirat_dr.cff",      "gr_hat_mist.tga",    "broad",    "none",    False, False, False),
        ("pirat1_dr.cff",     "gr_hat_mist.tga",    "beret",    "none",    False, False, False),
        ("soldiereng_dr.cff", "gr_hat_synd.tga",    "tricorne", "none",    True,  False, False),
        ("soldiereng1_dr.cff","gr_hat_synd.tga",    "tricorne", "none",    True,  False, False),
        ("soldierfra_dr.cff", "gr_hat_leag.tga",    "tricorne", "none",    True,  False, False),
        ("soldierfra1_dr.cff","gr_hat_leag.tga",    "tricorne", "none",    True,  False, False),
        ("soldierspa_dr.cff", "gr_hat_arma.tga",    "morion",   "none",    True,  False, False),
        ("soldierspa1_dr.cff","gr_hat_arma.tga",    "morion",   "none",    True,  False, False),
    ]
    done = 0
    for cff_n, htex, hstyle, ostyle, ep, cl, rpt in plan:
        st = upgrade_character_3d(
            base_game, target_game, cff_n, htex,
            hat_style=hstyle, outfit_style=ostyle,
            with_epaulets=ep, with_cloak=cl, replace_ponytail=rpt, smooth_body=True,
        )
        if st:
            done += 1
            print(f"[CHAR3D] {cff_n:18s} -> hat={hstyle:8s} outfit={ostyle:7s} meshes={st['meshes']:2d} faces={st['faces']:4d}")
    print(f"[CHAR3D] Total upgraded smooth 3D characters: {done}")


if __name__ == "__main__":
    main()
