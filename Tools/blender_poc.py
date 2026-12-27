"""Живой 3D PoC в Blender 4.5.9:
1. Собирает совершенно новую 3D-таверну «Золотой Причал» (tavern_eng.cff + patch_tavern_eng.cff + tavern_eng.loc).
2. Собирает новую 3D-модель повзрослевшего Николаса Шарпа (Hero.cff) с 3D-треуголкой, пером и эполетами.
3. Собирает новый 3D-город набережной (City_HighRock.cff + Patch_City_HighRock.cff + City_HighRock.loc) для выхода на улицу.

Запуск:
  blender --background --python Tools/blender_poc.py -- <target_game_dir>
"""
from __future__ import annotations
from pathlib import Path

import math
import os
import sys

# Подключаем Tools/ (для cff_codec и tf_codec)
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import bpy
import bmesh
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

from cff_codec import CffMesh, CffModel, merge_meshes_by_texture, read_cff, write_cff


def _fibonacci_hemisphere(n: int = 24) -> list[tuple[float, float, float]]:
    """Равномерные направления на единичной полусфере для Raytraced Ambient Occlusion."""
    dirs = []
    golden = math.pi * (3.0 - math.sqrt(5.0))
    for i in range(n):
        z = 0.14 + 0.84 * (i + 0.5) / n
        r = math.sqrt(max(0.0, 1.0 - z * z))
        theta = golden * i
        dirs.append((math.cos(theta) * r, math.sin(theta) * r, z))
    return dirs


_AO_HEMI_DIRS = _fibonacci_hemisphere(24)


def _tangent_basis(n: Vector) -> tuple[Vector, Vector]:
    up = Vector((0.0, 0.0, 1.0)) if abs(n.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    t = n.cross(up).normalized()
    b = n.cross(t).normalized()
    return t, b


# --- Утилиты конверсии Blender (X right, Y forward, Z up) <-> Sea Dogs (X right, Y up, Z depth) ---

def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def add_box(bm, cx, cy, cz, sx, sy, sz, mat_idx=0, uv_scale=1.0, rot_z=0.0, rot_x=0.0, rot_y=0.0):
    """Добавляет коробку в bmesh в координатах Sea Dogs (X, Y-вверх, Z) -> внутри bmesh храним (X_sd, Z_sd, Y_up)."""
    # Параметры: cx, cy (вверх!), cz (глубина), sx, sy (высота), sz (глубина).
    mat_r = Matrix.Rotation(rot_z, 4, "Z")
    if rot_y:
        mat_r = mat_r @ Matrix.Rotation(rot_y, 4, "Y")
    if rot_x:
        mat_r = mat_r @ Matrix.Rotation(rot_x, 4, "X")
    mat_t = Matrix.Translation((cx, cz, cy)) @ mat_r @ Matrix.Diagonal((sx, sz, sy, 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=mat_t)
    verts = ret["verts"]
    vset = set(verts)
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        if all(v in vset for v in f.verts):
            f.material_index = mat_idx
            n = f.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for loop in f.loops:
                co = loop.vert.co
                if az >= ax and az >= ay:
                    u, v = co.x * uv_scale, co.y * uv_scale
                elif ax >= ay:
                    u, v = co.y * uv_scale, co.z * uv_scale
                else:
                    u, v = co.x * uv_scale, co.z * uv_scale
                loop[uv_layer].uv = (u, v)


def add_beam_between(bm, p0_sd, p1_sd, thick_w, thick_h=None, mat_idx=0, uv_scale=0.6):
    """Строит идеально состыкованную балку/подкос/лестничную тетиву между двумя точками в СК Sea Dogs (x, y_up, z)."""
    if thick_h is None:
        thick_h = thick_w
    a = Vector((p0_sd[0], p0_sd[2], p0_sd[1]))
    b = Vector((p1_sd[0], p1_sd[2], p1_sd[1]))
    vec = b - a
    length = vec.length
    if length < 1e-5:
        return
    mid = (a + b) * 0.5
    quat = vec.to_track_quat("Z", "Y")
    mat_t = Matrix.Translation(mid) @ quat.to_matrix().to_4x4() @ Matrix.Diagonal((thick_w, thick_h, length, 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=mat_t)
    vset = set(ret["verts"])
    uv_layer = bm.loops.layers.uv.verify()
    inv_m = (Matrix.Translation(mid) @ quat.to_matrix().to_4x4()).inverted()
    for f in bm.faces:
        if all(v in vset for v in f.verts):
            f.material_index = mat_idx
            for loop in f.loops:
                lco = inv_m @ loop.vert.co
                loop[uv_layer].uv = ((lco.x + lco.y) * uv_scale, lco.z * uv_scale)


def add_cylinder(bm, cx, cy, cz, radius, height, segs=12, mat_idx=0, uv_scale=1.0, cap_ends=True, rot_x=0.0, rot_y=0.0, rot_z=0.0):
    """Добавляет цилиндр в СК Sea Dogs (по умолчанию вертикальный вдоль Y_up; rot_x=pi/2 разворачивает лицом на +Z/-Z)."""
    mat_r = Matrix.Identity(4)
    if rot_z:
        mat_r = mat_r @ Matrix.Rotation(rot_z, 4, "Z")
    if rot_y:
        mat_r = mat_r @ Matrix.Rotation(rot_y, 4, "Y")
    if rot_x:
        mat_r = mat_r @ Matrix.Rotation(rot_x, 4, "X")
    mat_t = Matrix.Translation((cx, cz, cy)) @ mat_r
    inv_m = mat_t.inverted()
    ret = bmesh.ops.create_cone(
        bm,
        cap_ends=cap_ends,
        cap_tris=False,
        segments=segs,
        radius1=radius,
        radius2=radius,
        depth=height,
        matrix=mat_t,
    )
    vset = set(ret["verts"])
    uv_layer = bm.loops.layers.uv.verify()
    inv_r = mat_r.inverted().to_3x3()
    for f in bm.faces:
        if all(v in vset for v in f.verts):
            f.material_index = mat_idx
            ln = inv_r @ f.normal
            is_cap = abs(ln.z) > 0.75
            for loop in f.loops:
                lco = inv_m @ loop.vert.co
                if is_cap:
                    # Плоская проекция на торцах (идеально для циферблатов часов и крышек!)
                    u = (lco.x / max(1e-4, radius * 2.0) + 0.5) * uv_scale
                    v = (lco.y / max(1e-4, radius * 2.0) + 0.5) * uv_scale
                    loop[uv_layer].uv = (u, v)
                else:
                    ang = math.atan2(lco.y, lco.x) / (2.0 * math.pi) + 0.5
                    loop[uv_layer].uv = (ang * radius * 6.28 * uv_scale, (lco.z + height * 0.5) * uv_scale)


def add_cone(bm, cx, cy, cz, r1, r2, height, segs=12, mat_idx=0, uv_scale=1.0, rot_x=0.0, rot_y=0.0, rot_z=0.0):
    """Добавляет усечённый конус в СК Sea Dogs (rot_x=pi переворачивает остриём вниз — идеально для сталактитов!)."""
    mat_r = Matrix.Identity(4)
    if rot_z:
        mat_r = mat_r @ Matrix.Rotation(rot_z, 4, "Z")
    if rot_y:
        mat_r = mat_r @ Matrix.Rotation(rot_y, 4, "Y")
    if rot_x:
        mat_r = mat_r @ Matrix.Rotation(rot_x, 4, "X")
    mat_t = Matrix.Translation((cx, cz, cy)) @ mat_r
    inv_m = mat_t.inverted()
    ret = bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segs,
        radius1=r1,
        radius2=r2,
        depth=height,
        matrix=mat_t,
    )
    vset = set(ret["verts"])
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        if all(v in vset for v in f.verts):
            f.material_index = mat_idx
            for loop in f.loops:
                lco = inv_m @ loop.vert.co
                ang = math.atan2(lco.y, lco.x) / (2.0 * math.pi) + 0.5
                loop[uv_layer].uv = (ang * max(r1, r2) * 5.0 * uv_scale, (lco.z + height * 0.5) * uv_scale)


def add_ring_sd(bm, cx, cy, cz, r_major, r_minor, segs_major=20, segs_minor=6, mat_idx=0, uv_scale=1.0, rot_x=0.0, rot_y=0.0, rot_z=0.0):
    """Добавляет замкнутый 3D-тор (кольцо) в СК Sea Dogs. Без поворотов лежит горизонтально; rot_x=pi/2 ставит вертикально лицом на +Z/-Z."""
    mat_r = Matrix.Identity(4)
    if rot_z:
        mat_r = mat_r @ Matrix.Rotation(rot_z, 4, "Z")
    if rot_y:
        mat_r = mat_r @ Matrix.Rotation(rot_y, 4, "Y")
    if rot_x:
        mat_r = mat_r @ Matrix.Rotation(rot_x, 4, "X")
    mat_t = Matrix.Translation((cx, cz, cy)) @ mat_r
    uv_layer = bm.loops.layers.uv.verify()
    grid = []
    for i in range(segs_major):
        a = 2.0 * math.pi * i / float(segs_major)
        ca, sa = math.cos(a), math.sin(a)
        ring = []
        for j in range(segs_minor):
            b = 2.0 * math.pi * j / float(segs_minor)
            cb, sb = math.cos(b), math.sin(b)
            rr = r_major + r_minor * cb
            lpt = Vector((rr * ca, rr * sa, r_minor * sb))
            wpt = mat_t @ lpt
            ring.append(bm.verts.new((wpt.x, wpt.y, wpt.z)))
        grid.append(ring)
    for i in range(segs_major):
        ni = (i + 1) % segs_major
        u0 = (i / float(segs_major)) * r_major * 4.0 * uv_scale
        u1 = ((i + 1) / float(segs_major)) * r_major * 4.0 * uv_scale
        for j in range(segs_minor):
            nj = (j + 1) % segs_minor
            v0 = (j / float(segs_minor)) * uv_scale
            v1 = ((j + 1) / float(segs_minor)) * uv_scale
            try:
                f = bm.faces.new((grid[i][j], grid[ni][j], grid[ni][nj], grid[i][nj]))
                f.material_index = mat_idx
                for lp, uv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                    lp[uv_layer].uv = uv
            except ValueError:
                pass


def add_quad_sd(bm, p0, p1, p2, p3, mat_idx=0, uvs=None):
    """Добавляет 4-угольник в координатах SD (x, y_up, z) -> bmesh (x, z, y_up)."""
    vs = [bm.verts.new((p[0], p[2], p[1])) for p in (p0, p1, p2, p3)]
    f = bm.faces.new(vs)
    f.material_index = mat_idx
    uv_layer = bm.loops.layers.uv.verify()
    if uvs is None:
        uvs = [(0, 0), (1, 0), (1, 1), (0, 1)]
    for loop, uv in zip(f.loops, uvs):
        loop[uv_layer].uv = uv
    return f


def bake_vertex_lighting(
    pos_sd: tuple[float, float, float],
    norm_sd: tuple[float, float, float],
    lights: list[tuple[tuple[float, float, float], tuple[float, float, float], float]],
    ambient: tuple[float, float, float] = (0.34, 0.30, 0.26),
    sun_dir: tuple[float, float, float] | None = None,
    sun_col: tuple[float, float, float] = (0.65, 0.60, 0.50),
) -> tuple[int, int, int]:
    """Считает мягкое запечённое освещение в вершине (0..255 RGB)."""
    px, py, pz = pos_sd
    nx, ny, nz = norm_sd
    r, g, b = ambient
    # Лёгкое полусферное затенение (верх светлее, низ темнее)
    hemi = 0.85 + 0.22 * ny
    r *= hemi
    g *= hemi
    b *= hemi
    if sun_dir is not None:
        sx, sy, sz = sun_dir
        nd = max(0.0, nx * sx + ny * sy + nz * sz)
        r += sun_col[0] * (0.25 + 0.75 * nd)
        g += sun_col[1] * (0.25 + 0.75 * nd)
        b += sun_col[2] * (0.25 + 0.75 * nd)
    for (lx, ly, lz), (lr, lg, lb), radius in lights:
        dx, dy, dz = lx - px, ly - py, lz - pz
        dist = math.sqrt(dx * dx + dy * dy + dz * dz) + 1e-4
        att = max(0.0, 1.0 - dist / radius)
        att = att * att
        nd = max(0.25, (nx * dx + ny * dy + nz * dz) / dist)
        r += lr * att * nd
        g += lg * att * nd
        b += lb * att * nd
    return (
        max(18, min(252, int(r * 255))),
        max(18, min(252, int(g * 255))),
        max(18, min(252, int(b * 255))),
    )


def bmesh_to_cff_tris(
    bm: bmesh.types.BMesh,
    tex_names: list[str],
    lights: list,
    ambient=(0.38, 0.34, 0.28),
    sun_dir=None,
    sun_col=(0.62, 0.58, 0.48),
    flip_winding: bool = False,
    bake_ao: bool = True,
    emissive_mats: dict[int, tuple[int, int, int]] | None = None,
    ao_limit_xy: float | None = None,
    ao_limit_z: float | None = None,
) -> dict[str, list]:
    """Триангулирует bmesh и переводит из Blender (x, z_sd, y_sd) в Sea Dogs (x, y_up, z).
    При bake_ao=True выполняет адаптивное подразделение крупных граней и запекает
    24-лучевой Raytraced Ambient Occlusion + мягкие солнечные тени через BVHTree!"""
    is_outdoor = sun_dir is not None
    limit_xy = ao_limit_xy if ao_limit_xy is not None else (14.5 if is_outdoor else 6.0)
    limit_z = ao_limit_z if ao_limit_z is not None else (6.0 if is_outdoor else 3.5)

    if bake_ao and len(bm.faces) > 8:
        max_edge = 1.05 if (is_outdoor or limit_xy > 8.5) else 0.42
        for _ in range(5):
            long_edges = []
            for e in bm.edges:
                if e.calc_length() <= max_edge:
                    continue
                mid = (e.verts[0].co + e.verts[1].co) * 0.5
                if abs(mid.x) <= limit_xy and abs(mid.y) <= limit_xy and mid.z <= limit_z:
                    long_edges.append(e)
            if not long_edges:
                break
            bmesh.ops.subdivide_edges(bm, edges=long_edges, cuts=1, use_grid_fill=True)

    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.normal_update()
    uv_layer = bm.loops.layers.uv.verify()
    tris_by_tex: dict[str, list] = {}

    bvh = BVHTree.FromBMesh(bm) if (bake_ao and len(bm.faces) > 8) else None
    ao_radius = 2.6 if (is_outdoor or limit_xy > 8.5) else 1.25
    ao_strength = 0.62 if is_outdoor else 0.68
    sun_bl = None
    sun_offsets: list[Vector] = []
    if bvh is not None and sun_dir is not None:
        sun_bl = Vector((sun_dir[0], sun_dir[2], sun_dir[1])).normalized()
        st, sb = _tangent_basis(sun_bl)
        sun_offsets = [
            sun_bl,
            (sun_bl + st * 0.06).normalized(),
            (sun_bl - st * 0.06).normalized(),
            (sun_bl + sb * 0.06).normalized(),
            (sun_bl - sb * 0.06).normalized(),
        ]
    ao_cache: dict[tuple[int, int, int, int, int, int], tuple[float, float]] = {}

    for f in bm.faces:
        if len(f.loops) != 3:
            continue
        mi = f.material_index
        tname = tex_names[mi % len(tex_names)]
        em_rgb = emissive_mats.get(mi) if emissive_mats else None
        loops = [f.loops[0], f.loops[1], f.loops[2]] if flip_winding else [f.loops[0], f.loops[2], f.loops[1]]
        pts = []
        n_bl = (-f.normal) if flip_winding else f.normal
        if n_bl.length < 1e-6:
            continue
        n_bl = n_bl.normalized()
        n_sd = (n_bl.x, n_bl.z, n_bl.y)

        for lp in loops:
            co = lp.vert.co
            psd = (co.x, co.z, co.y)
            uv = lp[uv_layer].uv
            if em_rgb is not None:
                rgb = em_rgb
            elif bvh is not None and abs(co.x) <= limit_xy + 1.5 and abs(co.y) <= limit_xy + 1.5:
                key = (
                    int(round(co.x * 50)), int(round(co.y * 50)), int(round(co.z * 50)),
                    int(round(n_bl.x * 10)), int(round(n_bl.y * 10)), int(round(n_bl.z * 10)),
                )
                cached = ao_cache.get(key)
                if cached is None:
                    origin = co + n_bl * 0.025
                    t_vec, b_vec = _tangent_basis(n_bl)
                    occ = 0.0
                    for dx, dy, dz in _AO_HEMI_DIRS:
                        rdir = t_vec * dx + b_vec * dy + n_bl * dz
                        hit_loc, _, _, hit_dist = bvh.ray_cast(origin, rdir, ao_radius)
                        if hit_loc is not None:
                            occ += (1.0 - hit_dist / ao_radius) ** 0.75
                    ao_vis = max(0.0, 1.0 - (occ / len(_AO_HEMI_DIRS)) * 1.45)

                    sun_vis = 1.0
                    if sun_bl is not None:
                        if n_bl.dot(sun_bl) > 0.05:
                            lit_rays = 0
                            for sdir in sun_offsets:
                                hloc, _, _, _ = bvh.ray_cast(origin, sdir, 24.0)
                                if hloc is None:
                                    lit_rays += 1
                            sun_vis = lit_rays / float(len(sun_offsets))
                        else:
                            sun_vis = 0.0
                    cached = (ao_vis, sun_vis)
                    ao_cache[key] = cached
                ao_vis, sun_vis = cached

                ao_mul = (1.0 - ao_strength) + ao_strength * ao_vis
                amb_ao = (ambient[0] * ao_mul, ambient[1] * ao_mul, ambient[2] * ao_mul)
                if sun_dir is not None:
                    s_mul = (0.34 + 0.66 * sun_vis) * (0.65 + 0.35 * ao_vis)
                    scol_ao = (sun_col[0] * s_mul, sun_col[1] * s_mul, sun_col[2] * s_mul)
                else:
                    scol_ao = sun_col
                rgb = bake_vertex_lighting(psd, n_sd, lights, ambient=amb_ao, sun_dir=sun_dir, sun_col=scol_ao)
                if not is_outdoor:
                    int_ao = 0.44 + 0.56 * ao_vis
                    rgb = (
                        max(14, min(252, int(rgb[0] * int_ao * 1.12))),
                        max(14, min(252, int(rgb[1] * int_ao * 1.10))),
                        max(14, min(252, int(rgb[2] * int_ao * 1.06))),
                    )
            else:
                rgb = bake_vertex_lighting(psd, n_sd, lights, ambient=ambient, sun_dir=sun_dir, sun_col=sun_col)
            pts.append((psd[0], psd[1], psd[2], float(uv.x), float(uv.y), rgb[0], rgb[1], rgb[2]))
        tris_by_tex.setdefault(tname, []).append((pts[0], pts[1], pts[2]))
    return tris_by_tex


def build_walkmesh_walls(wall_segments: list[tuple[float, float, float, float]], y0: float = 0.0, y1: float = 1.45, tex: str = "gr_wood_dark.tga") -> CffModel:
    """Строит Patch_*.cff из вертикальных стен-ограничителей (как в оригинальных Patch_tavern_eng.cff)."""
    bm = bmesh.new()
    for x0, z0, x1, z1 in wall_segments:
        # Двусторонние вертикальные полосы, чтобы коллизия срабатывала идеально с обеих сторон
        add_quad_sd(bm, (x0, y0, z0), (x1, y0, z1), (x1, y1, z1), (x0, y1, z0), 0)
        add_quad_sd(bm, (x1, y0, z1), (x0, y0, z0), (x0, y1, z0), (x1, y1, z1), 0)
    tris = bmesh_to_cff_tris(bm, [tex], lights=[], ambient=(0.8, 0.8, 0.8), bake_ao=False)
    bm.free()
    texs, meshes = merge_meshes_by_texture(tris, max_verts_per_mesh=4000, unknown_flag=1)
    return CffModel(textures=texs, meshes=meshes, build_bsp=True)


# ==============================================================================
# 1. НОВАЯ 3D-ТАВЕРНА «ЗОЛОТАЯ АСТРОЛЯБИЯ» (tavern_eng.cff + patch + loc)
# ==============================================================================

def build_new_tavern_poc(game_dir: str):
    """Восьмиугольно-сводчатый каменный зал таверны Золотого Синдиката — с нуля в Blender."""
    tex_names = [
        "gr_marble_floor.tga",  # 0 пол
        "gr_stone_warm.tga",    # 1 стены и арки
        "gr_wood_beam.tga",     # 2 балки и каркас
        "gr_wood_oak.tga",      # 3 столы, стойка, двери
        "gr_wood_dark.tga",     # 4 потолок и галерея
        "gr_window_warm.tga",   # 5 витражные окна
        "gr_banner_synd.tga",   # 6 знамёна Синдиката
        "gr_gold_metal.tga",    # 7 люстра и латунь
    ]
    bm = bmesh.new()

    # Размеры нового зала: X in [-2.6..2.6], Z in [-3.4..2.8], высота потолка Y = 2.45 (высокий свод!)
    X0, X1 = -2.6, 2.6
    Z0, Z1 = -3.4, 2.8
    H = 2.45

    # Пол (нормаль вверх +Y)
    add_quad_sd(bm, (X0, 0.0, Z0), (X1, 0.0, Z0), (X1, 0.0, Z1), (X0, 0.0, Z1), 0, [(0, 0), (4, 0), (4, 5), (0, 5)])
    # Потолок (нормаль вниз -Y)
    add_quad_sd(bm, (X0, H, Z1), (X1, H, Z1), (X1, H, Z0), (X0, H, Z0), 4, [(0, 0), (4, 0), (4, 5), (0, 5)])

    # 4 внешние каменные стены (внутренние грани смотрят внутрь комнаты)
    # Северная (Z = Z0 = -3.4, за стойкой трактирщика) -> нормаль +Z
    add_quad_sd(bm, (X0, 0.0, Z0), (X0, H, Z0), (X1, H, Z0), (X1, 0.0, Z0), 1, [(0, 0), (0, 2.4), (4, 2.4), (4, 0)])
    # Южная (Z = Z1 = 2.8, выход на улицу) -> нормаль -Z
    add_quad_sd(bm, (X1, 0.0, Z1), (X1, H, Z1), (X0, H, Z1), (X0, 0.0, Z1), 1, [(0, 0), (0, 2.4), (4, 2.4), (4, 0)])
    # Западная (X = X0 = -2.6) -> нормаль +X
    add_quad_sd(bm, (X0, 0.0, Z1), (X0, H, Z1), (X0, H, Z0), (X0, 0.0, Z0), 1, [(0, 0), (0, 2.4), (5, 2.4), (5, 0)])
    # Восточная (X = X1 = 2.6) -> нормаль -X
    add_quad_sd(bm, (X1, 0.0, Z0), (X1, H, Z0), (X1, H, Z1), (X1, 0.0, Z1), 1, [(0, 0), (0, 2.4), (5, 2.4), (5, 0)])

    # 4 скошенных угловых пилона (восьмиугольный силуэт зала!)
    for sx in (-1, 1):
        for sz in (-1, 1):
            px = sx * 2.38
            pz = (Z1 - 0.22) if sz > 0 else (Z0 + 0.22)
            add_box(bm, px, H * 0.5, pz, 0.65, H, 0.65, mat_idx=1, uv_scale=0.8, rot_z=math.pi / 4)

    # 4 высокие каменные колонны с деревянными капителями, формирующие неф зала
    for cx in (-1.35, 1.35):
        for cz in (-1.35, 1.05):
            add_cylinder(bm, cx, 0.14, cz, 0.22, 0.28, segs=10, mat_idx=1, uv_scale=0.8)  # база
            add_cylinder(bm, cx, H * 0.5, cz, 0.15, H - 0.4, segs=10, mat_idx=1, uv_scale=0.9)  # ствол
            add_box(bm, cx, H - 0.16, cz, 0.42, 0.22, 0.42, mat_idx=2, uv_scale=1.0)  # капитель

    # Потолочные дубовые балки (поперёк и вдоль) + арки между колоннами
    for cz in (-2.4, -1.35, -0.15, 1.05, 2.1):
        add_box(bm, 0.0, H - 0.12, cz, 5.1, 0.20, 0.22, mat_idx=2, uv_scale=0.8)
    for cx in (-1.35, 1.35):
        add_box(bm, cx, H - 0.18, -0.3, 0.22, 0.24, 6.0, mat_idx=2, uv_scale=0.8)

    # Второй ярус — деревянная галерея-балкон вдоль западной стены (X = -2.1, Y = 1.48)
    add_box(bm, -2.05, 1.45, -0.2, 1.05, 0.12, 5.4, mat_idx=4, uv_scale=0.9)
    add_box(bm, -1.55, 1.78, -0.2, 0.08, 0.08, 5.4, mat_idx=2, uv_scale=1.0)  # перила
    for bz in (-2.4, -1.6, -0.8, 0.0, 0.8, 1.6, 2.2):
        add_box(bm, -1.55, 1.62, bz, 0.07, 0.30, 0.07, mat_idx=2, uv_scale=1.0)

    # Центральная подвесная латунная люстра-штурвал в центре зала (0, 1.78, -0.15)
    add_cylinder(bm, 0.0, 2.10, -0.15, 0.04, 0.65, segs=8, mat_idx=7, uv_scale=1.0)
    add_cylinder(bm, 0.0, 1.76, -0.15, 0.62, 0.07, segs=16, mat_idx=7, uv_scale=1.0)
    for k in range(8):
        ang = k * math.pi / 4.0
        add_box(bm, math.cos(ang) * 0.45, 1.76, -0.15 + math.sin(ang) * 0.45, 0.55, 0.05, 0.05, mat_idx=2, rot_z=ang)
        add_cylinder(bm, math.cos(ang) * 0.60, 1.84, -0.15 + math.sin(ang) * 0.60, 0.04, 0.12, segs=6, mat_idx=5)  # свеча

    # Большая дубовая барная стойка у северной стены (Z = -2.35, X in [-1.5..1.5])
    add_box(bm, 0.0, 0.25, -2.35, 2.8, 0.50, 0.45, mat_idx=3, uv_scale=1.0)
    add_box(bm, 0.0, 0.52, -2.32, 2.95, 0.06, 0.56, mat_idx=2, uv_scale=1.0)  # столешница
    # Полки с бочками и бутылками за спиной трактирщика (Z = -3.18)
    add_box(bm, 0.0, 0.95, -3.22, 2.6, 1.5, 0.26, mat_idx=2, uv_scale=0.8)
    for bx in (-0.85, 0.0, 0.85):
        add_cylinder(bm, bx, 0.35, -3.05, 0.24, 0.55, segs=10, mat_idx=3, uv_scale=1.0)

    # 3 массивных дубовых стола с лавками в зале (слева и справа от прохода)
    table_spots = [
        (1.65, -0.75),
        (1.65, 1.15),
        (-1.65, 0.35),
    ]
    for tx, tz in table_spots:
        add_box(bm, tx, 0.34, tz, 0.86, 0.06, 0.62, mat_idx=3, uv_scale=1.0)
        add_box(bm, tx - 0.32, 0.16, tz, 0.08, 0.32, 0.48, mat_idx=2, uv_scale=1.0)
        add_box(bm, tx + 0.32, 0.16, tz, 0.08, 0.32, 0.48, mat_idx=2, uv_scale=1.0)
        # 2 лавки
        add_box(bm, tx, 0.18, tz - 0.48, 0.78, 0.05, 0.20, mat_idx=3, uv_scale=1.0)
        add_box(bm, tx, 0.18, tz + 0.48, 0.78, 0.05, 0.20, mat_idx=3, uv_scale=1.0)

    # Высокие витражные окна вдоль восточной стены (X = 2.55)
    for wz in (-1.6, 0.0, 1.6):
        add_box(bm, 2.54, 1.25, wz, 0.06, 1.25, 0.82, mat_idx=5, uv_scale=1.0)
        add_box(bm, 2.50, 0.62, wz, 0.14, 0.08, 0.96, mat_idx=2, uv_scale=1.0)

    # 2 больших знамени Золотого Синдиката на северной и восточной стенах
    add_quad_sd(bm, (-2.15, 0.75, -3.34), (-2.15, 2.05, -3.34), (-1.25, 2.05, -3.34), (-1.25, 0.75, -3.34), 6)
    add_quad_sd(bm, (1.25, 0.75, -3.34), (1.25, 2.05, -3.34), (2.15, 2.05, -3.34), (2.15, 0.75, -3.34), 6)

    # Входная дверь на южной стене (X=0, Z=2.74)
    add_box(bm, 0.0, 0.58, 2.74, 0.84, 1.16, 0.09, mat_idx=3, uv_scale=1.0)
    add_box(bm, 0.0, 1.20, 2.70, 1.06, 0.12, 0.16, mat_idx=2, uv_scale=1.0)

    # Тёплые точечные источники света (люстра, бар, окна)
    lights = [
        ((0.0, 1.70, -0.15), (0.92, 0.76, 0.48), 5.2),
        ((0.0, 1.35, -2.30), (0.85, 0.62, 0.36), 4.0),
        ((2.20, 1.25, 0.0), (0.55, 0.50, 0.38), 3.6),
        ((-1.80, 1.20, 0.40), (0.48, 0.38, 0.25), 3.5),
    ]
    tris = bmesh_to_cff_tris(bm, tex_names, lights=lights, ambient=(0.30, 0.27, 0.23))
    bm.free()

    texs, meshes = merge_meshes_by_texture(tris, max_verts_per_mesh=6000, unknown_flag=0)
    model = CffModel(textures=texs, meshes=meshes, build_bsp=True)
    cff_out = os.path.join(game_dir, "RESOURCE", "MODELS", "tavern_eng.cff")
    st_vis = write_cff(cff_out, model)

    # Строим чистый walkmesh Patch_tavern_eng.cff (периметр + стойка + колонны + столы)
    walls = [
        # Внешний периметр проходимого пола (внутри X in [-2.15..2.15], Z in [-1.95..2.45])
        (-2.15, -1.95, 2.15, -1.95),  # перед барной стойкой
        (2.15, -1.95, 2.15, 2.45),
        (2.15, 2.45, -2.15, 2.45),
        (-2.15, 2.45, -2.15, -1.95),
    ]
    # Коллизии вокруг 4 колонн (квадратики 0.38x0.38)
    for cx in (-1.35, 1.35):
        for cz in (-1.35, 1.05):
            r = 0.22
            walls += [
                (cx - r, cz - r, cx + r, cz - r),
                (cx + r, cz - r, cx + r, cz + r),
                (cx + r, cz + r, cx - r, cz + r),
                (cx - r, cz + r, cx - r, cz - r),
            ]
    patch_model = build_walkmesh_walls(walls, y0=0.0, y1=1.45)
    patch_out = os.path.join(game_dir, "RESOURCE", "MODELS", "patch_tavern_eng.cff")
    st_pat = write_cff(patch_out, patch_model)

    # Обновляем локаторы tavern_eng.loc под новый зал!
    # Типы локаторов Sea Dogs: 1=переход/выход (street), 4=спавн героя (sea/street), 6/7=сидячие посетители, 8=трактирщик, 11/3/12=офицеры/NPC
    locs = [
        # (type, x, y, z, angle, bx, by, bz, sx, sy, sz, target)
        (1,  0.000, 0.000,  2.350, 3.142, -0.45, 0.0,  2.00, 0.90, 0.15, 0.65, "street"),  # выход на улицу
        (4,  0.000, 0.000,  1.200, 3.142, -0.05, 0.0,  1.15, 0.10, 0.10, 0.10, "sea"),     # СТАРТ ГЕРОЯ (лицом к залу/стойке!)
        (8,  0.000, 0.000, -2.750, 0.000, -0.50, 0.0, -2.90, 1.00, 0.30, 0.40, "none"),    # трактирщик за стойкой
        (11, 0.550, 0.000, -1.650, 3.142,  0.50, 0.0, -1.70, 0.10, 0.10, 0.10, "none"),    # квестовый NPC у стойки
        (3, -0.850, 0.000, -0.550, 1.200, -0.90, 0.0, -0.60, 0.10, 0.10, 0.10, "none"),    # NPC в центре слева
        (12, 0.950, 0.000,  0.150, 4.700,  0.90, 0.0,  0.10, 0.10, 0.10, 0.10, "none"),    # NPC в центре справа
        (6,  1.650, 0.000, -1.230, 0.000,  1.35, 0.0, -1.50, 0.60, 0.10, 0.60, "none"),    # посетитель стол 1
        (7,  1.650, 0.000, -0.270, 3.142,  1.35, 0.0, -0.55, 0.60, 0.10, 0.60, "none"),
        (6,  1.650, 0.000,  0.670, 0.000,  1.35, 0.0,  0.40, 0.60, 0.10, 0.60, "none"),    # посетитель стол 2
        (7,  1.650, 0.000,  1.630, 3.142,  1.35, 0.0,  1.35, 0.60, 0.10, 0.60, "none"),
        (6, -1.650, 0.000, -0.130, 0.000, -1.95, 0.0, -0.40, 0.60, 0.10, 0.60, "none"),    # посетитель стол 3
        (7, -1.650, 0.000,  0.830, 3.142, -1.95, 0.0,  0.55, 0.60, 0.10, 0.60, "none"),
        (6, -0.650, 0.000,  1.450, 1.570, -0.95, 0.0,  1.20, 0.60, 0.10, 0.60, "none"),
        (7,  0.650, 0.000,  1.450, 4.712,  0.35, 0.0,  1.20, 0.60, 0.10, 0.60, "none"),
    ]
    lines = ["tavern_eng.cff", "Patch_tavern_eng.cff", "cam_twn", "taverns", str(len(locs))]
    for t, x, y, z, a, bx, by, bz, sx, sy, sz, tgt in locs:
        lines += [str(t), f"{x:.3f}", f"{y:.3f}", f"{z:.3f}", f"{a:.3f}",
                  f"{bx:.3f}", f"{by:.3f}", f"{bz:.3f}", f"{sx:.3f}", f"{sy:.3f}", f"{sz:.3f}", tgt]
    loc_out = os.path.join(game_dir, "RESOURCE", "WORLDS", "locations", "tavern_eng.loc")
    with open(loc_out, "wb") as f:
        f.write(("\r\n".join(lines) + "\r\n").encode("cp1251"))

    print(f"[PoC] New 3D Tavern: vis={st_vis}, patch={st_pat}")


# ==============================================================================
# 2. НОВЫЙ 3D-НИКОЛАС ШАРП (3D-ТРЕУГОЛКА С ПЕРОМ + ЭПОЛЕТЫ НА НАТИВНОЙ АНИМАЦИИ)
# ==============================================================================

def _inv_transform_to_bone(pt_world, f0):
    """Обратная трансформация мировой точки (x, y, z) в локальные координаты сегмента по frame 0."""
    # Прямая: p_w = Ry(-ry) * Rx(rx) * Rz(rz) * p_l + t
    # Обратная: p_l = Rz(-rz) * Rx(-rx) * Ry(+ry) * (p_w - t)
    dx = pt_world[0] - f0.tx
    dy = pt_world[1] - f0.ty
    dz = pt_world[2] - f0.tz
    # Ry(+ry)
    cy, sy = math.cos(f0.ry), math.sin(f0.ry)
    x1 = dx * cy + dz * sy
    y1 = dy
    z1 = -dx * sy + dz * cy
    # Rx(-rx)
    cx, sx = math.cos(-f0.rx), math.sin(-f0.rx)
    x2 = x1
    y2 = y1 * cx - z1 * sx
    z2 = y1 * sx + z1 * cx
    # Rz(-rz)
    cz, sz = math.cos(-f0.rz), math.sin(-f0.rz)
    x3 = x2 * cz - y2 * sz
    y3 = x2 * sz + y2 * cz
    z3 = z2
    return (x3, y3, z3)


def build_new_nicolas_poc(base_game_dir: str, target_game_dir: str):
    """Создаёт нового 3D-Николаса в Blender: объёмная капитанская треуголка с золотым кантом и пером + эполеты."""
    src_hero = os.path.join(base_game_dir, "RESOURCE", "MODELS", "CHARACTERS", "Hero.cff")
    hero = read_cff(src_hero)

    # Добавляем текстуру шляпы/эполет в таблицу текстур персонажа
    hat_tex_idx = len(hero.textures)
    hero.textures.append("gr_hat_nicolas.tga")
    if hero.materials is not None:
        hero.materials.append(((0, 0, 0, 0, 0, 0, 0, 0xFFFFFFFF, 0, 1), [(hat_tex_idx, 1.0, 2, 0, 4)]))

    # --- Строим 3D-треуголку с пером в Blender в мировых координатах головы ---
    # Голова Hero.cff в frame 0: X in [-0.036..0.037], Y in [0.670..0.779], Z in [-0.036..0.058] (-Z = лицо, +Z = затылок)
    bm = bmesh.new()
    # Тулья (купол) шляпы на макушке (cx=0, cy=0.768, cz=0.010)
    add_cone(bm, 0.0, 0.772, 0.010, r1=0.044, r2=0.036, height=0.042, segs=12, mat_idx=0, uv_scale=1.0)
    # 3 загнутых вверх крыла треуголки (спереди острый угол к -Z, слева и справа широкие поля!)
    # Поле 1 (передне-левое)
    add_box(bm, -0.034, 0.770, -0.022, 0.072, 0.034, 0.010, mat_idx=0, uv_scale=0.5, rot_z=math.radians(32))
    # Поле 2 (передне-правое)
    add_box(bm,  0.034, 0.770, -0.022, 0.072, 0.034, 0.010, mat_idx=0, uv_scale=0.5, rot_z=math.radians(-32))
    # Поле 3 (заднее широкое)
    add_box(bm,  0.000, 0.774,  0.052, 0.115, 0.038, 0.010, mat_idx=0, uv_scale=0.5, rot_z=0.0)
    # Золотой козырёк/кант сверху полей
    add_box(bm,  0.000, 0.793,  0.052, 0.117, 0.006, 0.012, mat_idx=1, uv_scale=0.5, rot_z=0.0)
    add_box(bm, -0.034, 0.788, -0.022, 0.074, 0.006, 0.012, mat_idx=1, uv_scale=0.5, rot_z=math.radians(32))
    add_box(bm,  0.034, 0.788, -0.022, 0.074, 0.006, 0.012, mat_idx=1, uv_scale=0.5, rot_z=math.radians(-32))
    # Объёмное изогнутое капитанское перо слева-назад (3 сегмента)
    add_box(bm, -0.048, 0.796,  0.012, 0.014, 0.028, 0.048, mat_idx=2, uv_scale=0.5, rot_z=math.radians(-18))
    add_box(bm, -0.058, 0.812,  0.052, 0.012, 0.022, 0.054, mat_idx=2, uv_scale=0.5, rot_z=math.radians(-26))
    add_box(bm, -0.064, 0.808,  0.095, 0.010, 0.016, 0.042, mat_idx=2, uv_scale=0.5, rot_z=math.radians(-35))

    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.normal_update()

    f0_head = hero.meshes[1].anim_frames[0]
    hat_verts = []
    hat_faces = []
    for f in bm.faces:
        # Порядок вершин (0, 2, 1) для перевода из Blender-осей в SD
        idxs = []
        n_sd = (f.normal.x, f.normal.z, f.normal.y)
        # Подбираем UV-регион атласа gr_hat_nicolas.tf по mat_idx:
        # 0 = фетр (u 0.05..0.45, v 0.22..0.48), 1 = золото (u 0.05..0.45, v 0.62..0.92), 2 = перо (u 0.55..0.95, v 0.60..0.95)
        if f.material_index == 0:
            uv_box = (0.08, 0.42, 0.24, 0.46)
        elif f.material_index == 1:
            uv_box = (0.08, 0.42, 0.62, 0.90)
        else:
            uv_box = (0.56, 0.94, 0.60, 0.94)
        uv_pts = [(uv_box[0], uv_box[2]), (uv_box[1], uv_box[2]), (uv_box[1], uv_box[3])]
        rgb = bake_vertex_lighting((0, 0.78, 0), n_sd, lights=[], ambient=(0.45, 0.43, 0.40), sun_dir=(0.4, 0.85, -0.35), sun_col=(0.55, 0.52, 0.46))
        for k, lp in enumerate((f.loops[0], f.loops[2], f.loops[1])):
            co = lp.vert.co
            wpt = (co.x, co.z, co.y)  # SD world
            lpt = _inv_transform_to_bone(wpt, f0_head)
            idxs.append(len(hat_verts))
            hat_verts.append((lpt[0], lpt[1], lpt[2], uv_pts[k][0], uv_pts[k][1], rgb[0], rgb[1], rgb[2]))
        hat_faces.append((idxs[0], idxs[1], idxs[2]))
    bm.free()

    # Заменяем сегмент [1] (старый хвостик) на нашу новую 3D-треуголку с пером!
    hero.meshes[1] = CffMesh(
        name="Hat3",
        tex_index=hat_tex_idx,
        vertices=hat_verts,
        faces=hat_faces,
        anim_frames=hero.meshes[1].anim_frames,
        unknown_flag=1,
    )

    # --- Добавляем золотые 3D-эполеты и высокий воротник к торсу [9] (как отдельный 19-й меш с теми же анимациями торса!) ---
    bm2 = bmesh.new()
    # Левый и правый эполеты на плечах (Y = 0.655, X = +-0.095, Z = -0.015)
    add_box(bm2, -0.098, 0.662, -0.008, 0.052, 0.020, 0.044, mat_idx=1, rot_z=math.radians(8))
    add_box(bm2,  0.098, 0.662, -0.008, 0.052, 0.020, 0.044, mat_idx=1, rot_z=math.radians(-8))
    # Высокий стоячий воротник камзола вокруг шеи (Y = 0.675, Z = 0.020)
    add_cylinder(bm2, 0.0, 0.676, 0.016, 0.054, 0.042, segs=10, mat_idx=0, cap_ends=False)
    bmesh.ops.triangulate(bm2, faces=bm2.faces[:])
    bm2.normal_update()

    f0_body = hero.meshes[9].anim_frames[0]
    ep_verts = []
    ep_faces = []
    for f in bm2.faces:
        idxs = []
        n_sd = (f.normal.x, f.normal.z, f.normal.y)
        uv_box = (0.08, 0.42, 0.62, 0.90) if f.material_index == 1 else (0.08, 0.42, 0.24, 0.46)
        uv_pts = [(uv_box[0], uv_box[2]), (uv_box[1], uv_box[2]), (uv_box[1], uv_box[3])]
        rgb = bake_vertex_lighting((0, 0.66, 0), n_sd, lights=[], ambient=(0.45, 0.43, 0.40), sun_dir=(0.4, 0.85, -0.35), sun_col=(0.55, 0.52, 0.46))
        for k, lp in enumerate((f.loops[0], f.loops[2], f.loops[1])):
            co = lp.vert.co
            wpt = (co.x, co.z, co.y)
            lpt = _inv_transform_to_bone(wpt, f0_body)
            idxs.append(len(ep_verts))
            ep_verts.append((lpt[0], lpt[1], lpt[2], uv_pts[k][0], uv_pts[k][1], rgb[0], rgb[1], rgb[2]))
        ep_faces.append((idxs[0], idxs[1], idxs[2]))
    bm2.free()

    hero.meshes.append(
        CffMesh(
            name="Epol",
            tex_index=hat_tex_idx,
            vertices=ep_verts,
            faces=ep_faces,
            anim_frames=hero.meshes[9].anim_frames,
            unknown_flag=1,
        )
    )

    out_hero = os.path.join(target_game_dir, "RESOURCE", "MODELS", "CHARACTERS", "Hero.cff")
    st_hero = write_cff(out_hero, hero, character_mode=True)
    print(f"[PoC] New 3D Nicolas (3D tricorne + plume + epaulets): {st_hero}")


def build_new_city_poc(game_dir: str):
    """Новый 3D-город Золотого Синдиката на набережной (City_HighRock.cff + Patch + Loc) с нуля в Blender."""
    tex_names = [
        "gr_cobble.tga",        # 0 брусчатка площади и набережной
        "gr_stone_warm.tga",    # 1 крепостные стены, башни, фонтан, парапет
        "gr_facade_synd.tga",   # 2 фасады колониальных зданий Синдиката
        "gr_roof_jade.tga",     # 3 бирюзовая черепица крыш
        "gr_wood_dark.tga",     # 4 причалы, ворота, двери
        "gr_wood_beam.tga",     # 5 балки, арки, флагштоки
        "gr_banner_synd.tga",   # 6 знамёна Золотого Синдиката
        "gr_water_fnt.tga",     # 7 вода в фонтане
        "gr_grass.tga",         # 8 газоны и террасы
        "gr_gold_metal.tga",    # 9 золотой шпиль маяка и декор
    ]
    bm = bmesh.new()

    # Главная мощёная площадь + набережная: X in [-10..10], Z in [-10..10], пол Y=0
    add_quad_sd(bm, (-10.0, 0.0, -10.0), (10.0, 0.0, -10.0), (10.0, 0.0, 10.0), (-10.0, 0.0, 10.0), 0, [(0, 0), (14, 0), (14, 14), (0, 14)])
    # Внешние зелёные террасы за домами
    add_quad_sd(bm, (-18.0, -0.05, -18.0), (18.0, -0.05, -18.0), (18.0, -0.05, 18.0), (-18.0, -0.05, 18.0), 8, [(0, 0), (12, 0), (12, 12), (0, 12)])

    # Центральный восьмигранный мраморно-каменный ФОНТАН на площади (0, 0, 0)
    add_cylinder(bm, 0.0, 0.14, 0.0, 1.55, 0.28, segs=12, mat_idx=1, uv_scale=0.8)
    add_cylinder(bm, 0.0, 0.26, 0.0, 1.32, 0.04, segs=12, mat_idx=7, uv_scale=1.0)
    add_cylinder(bm, 0.0, 0.65, 0.0, 0.34, 0.90, segs=10, mat_idx=1, uv_scale=1.0)
    add_cone(bm, 0.0, 1.15, 0.0, 0.65, 0.20, 0.22, segs=10, mat_idx=1, uv_scale=1.0)
    add_cone(bm, 0.0, 1.48, 0.0, 0.16, 0.02, 0.45, segs=8, mat_idx=9, uv_scale=1.0)

    # Утилита постройки 2- или 3-этажного здания с двускатной/пирамидальной крышей, дверью и колоннами
    def add_building(cx, cz, w, h, d, roof_h=1.1, rot_z=0.0, with_portico=False, banner=False):
        add_box(bm, cx, h * 0.5, cz, w, h, d, mat_idx=2, uv_scale=0.45, rot_z=rot_z)
        # Карниз
        add_box(bm, cx, h + 0.06, cz, w + 0.24, 0.12, d + 0.24, mat_idx=5, uv_scale=0.6, rot_z=rot_z)
        # Крыша-пирамида
        add_cone(bm, cx, h + 0.12 + roof_h * 0.5, cz, max(w, d) * 0.72, 0.15, roof_h, segs=4, mat_idx=3, uv_scale=0.7)
        # Входная дверь (смотрит к центру площади)
        ang = math.atan2(-cz, -cx)
        dx = cx + math.cos(ang) * (w * 0.50 + 0.04)
        dz = cz + math.sin(ang) * (d * 0.50 + 0.04)
        add_box(bm, dx, 0.52, dz, 0.75, 1.04, 0.14, mat_idx=4, uv_scale=0.8, rot_z=ang + math.pi / 2)
        if with_portico:
            for side in (-0.9, 0.9):
                px = cx + math.cos(ang) * (w * 0.5 + 0.7) - math.sin(ang) * side
                pz = cz + math.sin(ang) * (d * 0.5 + 0.7) + math.cos(ang) * side
                add_cylinder(bm, px, h * 0.35, pz, 0.14, h * 0.70, segs=8, mat_idx=1)
        if banner:
            bx = cx + math.cos(ang) * (w * 0.52 + 0.08)
            bz = cz + math.sin(ang) * (d * 0.52 + 0.08)
            add_box(bm, bx, h * 0.68, bz, 0.06, 1.10, 0.68, mat_idx=6, uv_scale=0.8, rot_z=ang)

    # Север — Дворец / Биржа Золотого Синдиката (с колоннадой и куполом!)
    add_building(0.0, -7.2, 6.2, 3.2, 3.6, roof_h=1.5, with_portico=True, banner=True)
    add_cylinder(bm, 0.0, 4.9, -7.2, 0.85, 0.9, segs=12, mat_idx=9)
    # Запад — Таверна и Торговый дом
    add_building(-7.0, -2.5, 3.8, 2.3, 4.0, roof_h=1.1, banner=True)
    add_building(-7.0,  3.2, 3.8, 2.5, 4.2, roof_h=1.2)
    # Восток — Верфь и Склады Синдиката
    add_building( 7.0, -2.5, 3.8, 2.4, 4.0, roof_h=1.1)
    add_building( 7.0,  3.2, 3.8, 2.2, 4.2, roof_h=1.0, banner=True)
    # Юг — Пристань / Парапет набережной с двумя сторожевыми башнями и высоким МАЯКОМ!
    add_box(bm, -5.2, 0.45, 7.6, 7.0, 0.90, 0.65, mat_idx=1, uv_scale=0.6)
    add_box(bm,  5.2, 0.45, 7.6, 7.0, 0.90, 0.65, mat_idx=1, uv_scale=0.6)
    # Арка морских ворот (проход к причалу Z = 7.6, X = 0)
    add_box(bm, -1.65, 1.4, 7.6, 0.85, 2.8, 1.1, mat_idx=1, uv_scale=0.6)
    add_box(bm,  1.65, 1.4, 7.6, 0.85, 2.8, 1.1, mat_idx=1, uv_scale=0.6)
    add_box(bm,  0.00, 2.65, 7.6, 4.2, 0.65, 1.2, mat_idx=1, uv_scale=0.6)
    # Деревянный пирс за воротами
    add_box(bm, 0.0, -0.05, 10.6, 3.2, 0.16, 5.2, mat_idx=4, uv_scale=0.6)
    # Высокий МАЯК на юго-восточном бастионе (8.5, 0, 8.2)
    add_cylinder(bm, 8.5, 3.6, 8.2, 1.25, 7.2, segs=12, mat_idx=1, uv_scale=0.45)
    add_cylinder(bm, 8.5, 7.5, 8.2, 0.95, 0.8, segs=12, mat_idx=7)  # стеклянный фонарь маяка
    add_cone(bm, 8.5, 8.5, 8.2, 1.10, 0.06, 1.3, segs=12, mat_idx=9)  # золотой шпиль
    # Северо-западная и северо-восточная крепостные башни
    for bx in (-8.8, 8.8):
        add_cylinder(bm, bx, 2.6, -8.2, 1.45, 5.2, segs=10, mat_idx=1, uv_scale=0.45)
        add_cone(bm, bx, 5.8, -8.2, 1.65, 0.1, 1.4, segs=10, mat_idx=3)

    # Уличные фонари-обелиски вокруг площади
    for lx, lz in [(-3.2, -3.2), (3.2, -3.2), (-3.2, 3.2), (3.2, 3.2)]:
        add_cylinder(bm, lx, 0.95, lz, 0.09, 1.9, segs=6, mat_idx=5)
        add_box(bm, lx, 1.95, lz, 0.24, 0.28, 0.24, mat_idx=9)

    lights = [
        ((-3.2, 2.0, -3.2), (0.45, 0.36, 0.22), 5.0),
        (( 3.2, 2.0, -3.2), (0.45, 0.36, 0.22), 5.0),
        ((-3.2, 2.0,  3.2), (0.45, 0.36, 0.22), 5.0),
        (( 3.2, 2.0,  3.2), (0.45, 0.36, 0.22), 5.0),
    ]
    tris = bmesh_to_cff_tris(
        bm,
        tex_names,
        lights=lights,
        ambient=(0.40, 0.39, 0.36),
        sun_dir=(0.45, 0.78, -0.42),
        sun_col=(0.68, 0.64, 0.54),
    )
    bm.free()

    texs, meshes = merge_meshes_by_texture(tris, max_verts_per_mesh=6000, unknown_flag=0)
    vis_model = CffModel(textures=texs, meshes=meshes, build_bsp=True)
    st_vis = write_cff(os.path.join(game_dir, "RESOURCE", "MODELS", "City_HighRock.cff"), vis_model)

    # Walkmesh Patch_City_HighRock.cff: периметр площади + ограждение фонтана
    walls = [
        (-4.8, -5.0,  4.8, -5.0),
        ( 4.8, -5.0,  4.8,  6.8),
        ( 4.8,  6.8,  1.2,  6.8),
        ( 1.2,  6.8,  1.2, 11.2),
        ( 1.2, 11.2, -1.2, 11.2),
        (-1.2, 11.2, -1.2,  6.8),
        (-1.2,  6.8, -4.8,  6.8),
        (-4.8,  6.8, -4.8, -5.0),
        # Коллизия фонтана в центре (восьмиугольник радиусом 1.65)
    ]
    fr = 1.65
    for k in range(8):
        a0 = k * math.pi / 4.0
        a1 = (k + 1) * math.pi / 4.0
        walls.append((math.cos(a0) * fr, math.sin(a0) * fr, math.cos(a1) * fr, math.sin(a1) * fr))
    pat_model = build_walkmesh_walls(walls, y0=0.0, y1=1.5)
    st_pat = write_cff(os.path.join(game_dir, "RESOURCE", "MODELS", "Patch_City_HighRock.cff"), pat_model)

    # City_HighRock.loc с локаторами переходов и спавна героя (рядом с площадью, лицом к фонтану и Бирже!)
    locs = [
        # Выход в море на пирсе (type=1, sea) + спавн с моря (type=4, sea)
        (1,  0.000, 0.000,  9.600, 3.142, -0.90, 0.0,  9.00, 1.80, 0.15, 1.20, "sea"),
        (4,  0.000, 0.000,  4.800, 3.142, -0.05, 0.0,  4.75, 0.10, 0.10, 0.10, "sea"),
        # Таверна (запад)
        (1, -4.400, 0.000, -2.500, 1.571, -4.75, 0.0, -3.00, 0.70, 0.15, 1.00, "tavern"),
        (4, -3.700, 0.000, -2.500, 1.571, -3.75, 0.0, -2.55, 0.10, 0.10, 0.10, "tavern"),
        # Магазин (юго-запад)
        (1, -4.400, 0.000,  3.200, 1.571, -4.75, 0.0,  2.70, 0.70, 0.15, 1.00, "store"),
        (4, -3.700, 0.000,  3.200, 1.571, -3.75, 0.0,  3.15, 0.10, 0.10, 0.10, "store"),
        # Верфь (восток)
        (1,  4.400, 0.000, -2.500, 4.712,  4.05, 0.0, -3.00, 0.70, 0.15, 1.00, "shipyard"),
        (4,  3.700, 0.000, -2.500, 4.712,  3.65, 0.0, -2.55, 0.10, 0.10, 0.10, "shipyard"),
        # Резиденция / Биржа (север)
        (1,  0.000, 0.000, -4.600, 0.000, -0.60, 0.0, -4.95, 1.20, 0.15, 0.70, "townhall"),
        (4,  0.000, 0.000, -3.800, 0.000, -0.05, 0.0, -3.85, 0.10, 0.10, 0.10, "townhall"),
    ]
    # Добавляем 16 точек горожан/стражи (type=3, 5, 11) вокруг площади
    for idx, (gx, gz, ga) in enumerate([
        (-2.2,  3.5, 0.5), ( 2.2,  3.5, 5.7), (-2.6,  0.0, 1.5), ( 2.6,  0.0, 4.7),
        (-2.2, -3.2, 2.5), ( 2.2, -3.2, 3.8), (-1.4,  5.5, 0.2), ( 1.4,  5.5, 6.0),
        (-3.5,  1.2, 1.2), ( 3.5,  1.2, 4.9), (-3.5, -1.2, 1.8), ( 3.5, -1.2, 4.4),
        (-0.9, -4.0, 0.0), ( 0.9, -4.0, 0.0), (-3.8,  5.0, 0.8), ( 3.8,  5.0, 5.4),
    ]):
        lt = 5 if idx % 3 == 0 else 3
        locs.append((lt, gx, 0.0, gz, ga, gx - 0.05, 0.0, gz - 0.05, 0.10, 0.10, 0.10, "none"))

    lines = ["City_HighRock.cff", "Patch_City_HighRock.cff", "cam_twn", "town",
             "tavern_eng", "store_eng", "shipyard_eng", "townhall_eng", str(len(locs))]
    for t, x, y, z, a, bx, by, bz, sx, sy, sz, tgt in locs:
        lines += [str(t), f"{x:.3f}", f"{y:.3f}", f"{z:.3f}", f"{a:.3f}",
                  f"{bx:.3f}", f"{by:.3f}", f"{bz:.3f}", f"{sx:.3f}", f"{sy:.3f}", f"{sz:.3f}", tgt]
    loc_out = os.path.join(game_dir, "RESOURCE", "WORLDS", "locations", "City_HighRock.loc")
    with open(loc_out, "wb") as f:
        f.write(("\r\n".join(lines) + "\r\n").encode("cp1251"))
    print(f"[PoC] New 3D City: vis={st_vis}, patch={st_pat}")


def main():
    argv = sys.argv
    target_game = argv[argv.index("--") + 1] if "--" in argv else str(Path(__file__).resolve().parent.parent / "Evidence" / "qa-poc" / "Game")
    base_game = str(Path(__file__).resolve().parent.parent.parent / "Game")

    try:
        from tex_procedural import generate_core_texture_pack
        tex_dir = os.path.join(target_game, "RESOURCE", "TEXTURES")
        tlist = generate_core_texture_pack(tex_dir)
        print(f"[PoC] Generated {len(tlist)} procedural .tf textures in {tex_dir}")
    except ImportError:
        print("[PoC] Skipping texture generation inside Blender Python (run tex_procedural.py externally)")

    clear_scene()
    build_new_tavern_poc(target_game)
    build_new_city_poc(target_game)
    build_new_nicolas_poc(base_game, target_game)


if __name__ == "__main__":
    main()
