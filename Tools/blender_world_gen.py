"""Полный 3D-генератор мира «Корсары: Золотой Предел» в Blender 4.5.9.

Генерирует с нуля и компилирует в нативные .cff + BSP_Tree + Patch_*.cff + .loc:
1. Все 22 новых 3D-города (4 архитектурных стиля x 6 планировок, 360° замкнутый горизонт,
   3D-балконы, наличники, аркады, рыночные шатры, фонтаны, маяки, пушки, корабли у пирса, деревья).
2. Все 9 разрушенных осадных городов (Dead_City_*).
3. Все 5 классов новых 3D-интерьеров для всех 4 сил:
   - таверны (tavern, tavern_eng, tavern_fra, tavern_spa, tavern_pir),
   - магазины (store, store_eng, store_fra, store_pir),
   - верфи (ShipYard, ShipYard_eng, ShipYard_fra, ShipYard_pir),
   - резиденции / биржи (TownHall_England, TownHall_French, TownHall_Spain),
   - новый Зал Совета Лоцманов (Beltrophouse.cff — полная замена старой каюты Белтропа!),
   - Грот Первооткрывателей (Grot.cff — подземный храм Архива).
4. Все 26 новых 3D-островов в море (MODELS/<id>.cff) с рельефом, бухтой, городом, фортом и маяком.

Запуск:
  blender --background --python Tools/blender_world_gen.py -- <target_game_dir>
"""
from __future__ import annotations
from pathlib import Path

import math
import os
import random
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRIPT_DIR)
for p in (SCRIPT_DIR, ROOT_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

import bpy
import bmesh
from mathutils import Matrix

from Design.WorldAtlas import ISLANDS, IslandSpec
from cff_codec import CffModel, merge_meshes_by_texture, write_cff
from blender_poc import (
    add_beam_between,
    add_box,
    add_cone,
    add_cylinder,
    add_quad_sd,
    add_ring_sd,
    bmesh_to_cff_tris,
    build_walkmesh_walls,
    clear_scene,
)


# Палитра текстур по 4 архитектурным стилям новых сил (4 КАРДИНАЛЬНО РАЗНЫХ МИРА — 0 кирпичного монотонна!)
STYLE_PALETTE = {
    "synd": {
        "ground": "gr_ground_synd.tga",
        "ground_accent": "gr_marble_walkway.tga",
        "stone": "gr_wall_synd.tga",
        "facade": "gr_facade_synd.tga",
        "facade_b": "gr_facade_synd_b.tga",
        "roof": "gr_roof_jade.tga",
        "wood": "gr_wood_oak.tga",
        "beam": "gr_wood_beam.tga",
        "banner": "gr_banner_synd.tga",
        "tent": "gr_tent_gold.tga",
        "monument": "gr_marble_monument.tga",
        "accent_metal": "gr_bronze_patina.tga",
        "leaf_tex": "gr_palm_leaf.tga",
        "floor_int": "gr_marble_gold.tga",
        "sun_col": (0.72, 0.65, 0.50),
        "ambient": (0.42, 0.39, 0.33),
    },
    "leag": {
        "ground": "gr_ground_leag.tga",
        "ground_accent": "gr_marble_monument.tga",
        "stone": "gr_wall_leag.tga",
        "facade": "gr_facade_leag.tga",
        "facade_b": "gr_facade_leag_b.tga",
        "roof": "gr_roof_slate.tga",
        "wood": "gr_wood_oak.tga",
        "beam": "gr_wood_dark.tga",
        "banner": "gr_banner_leag.tga",
        "tent": "gr_tent_blue.tga",
        "monument": "gr_marble_monument.tga",
        "accent_metal": "gr_gold_metal.tga",
        "leaf_tex": "gr_cypress_leaf.tga",
        "floor_int": "gr_marble_floor.tga",
        "sun_col": (0.68, 0.71, 0.75),
        "ambient": (0.43, 0.45, 0.48),
    },
    "arma": {
        "ground": "gr_ground_arma.tga",
        "ground_accent": "gr_iron_dark.tga",
        "stone": "gr_wall_arma.tga",
        "facade": "gr_facade_arma.tga",
        "facade_b": "gr_facade_arma_b.tga",
        "roof": "gr_roof_crimson.tga",
        "wood": "gr_wood_dark.tga",
        "beam": "gr_iron_dark.tga",
        "banner": "gr_banner_arma.tga",
        "tent": "gr_tent_crimson.tga",
        "monument": "gr_basalt_monument.tga",
        "accent_metal": "gr_bronze_patina.tga",
        "leaf_tex": "gr_cypress_leaf.tga",
        "floor_int": "gr_stone_dark.tga",
        "sun_col": (0.74, 0.56, 0.44),
        "ambient": (0.37, 0.32, 0.30),
    },
    "mist": {
        "ground": "gr_ground_mist.tga",
        "ground_accent": "gr_sand_path.tga",
        "stone": "gr_wall_mist.tga",
        "facade": "gr_facade_mist.tga",
        "facade_b": "gr_facade_mist_b.tga",
        "roof": "gr_roof_terra.tga",
        "wood": "gr_wood_dark.tga",
        "beam": "gr_wood_beam.tga",
        "banner": "gr_banner_mist.tga",
        "tent": "gr_tent_canvas.tga",
        "monument": "gr_wood_beam.tga",
        "accent_metal": "gr_iron_dark.tga",
        "leaf_tex": "gr_palm_leaf.tga",
        "floor_int": "gr_wood_dark.tga",
        "sun_col": (0.64, 0.59, 0.50),
        "ambient": (0.38, 0.36, 0.34),
    },
}


# ==============================================================================
# МОДУЛЬНЫЕ 3D-ЭЛЕМЕНТЫ АРХИТЕКТУРЫ (балконы, пушки, деревья, корабли, шатры)
# ==============================================================================

def _add_foliage_bough_layer(
    bm,
    cx: float,
    cy: float,
    cz: float,
    radius: float,
    thick_y: float,
    n_boughs: int,
    mat_leaf: int,
    droop: float = 0.08,
    phase: float = 0.0,
):
    """Один ажурный многолепестковый ярус хвои (7-9 объёмных ветвей-лап вокруг центра — 0 икосаэдров и угловатых шаров!)."""
    uv_layer = bm.loops.layers.uv.verify()
    # Центральное ядро хвои (приплюснутый ромбо-диск, скрывает стык веток внутри)
    add_cone(bm, cx, cy + thick_y * 0.35, cz, radius * 0.48, radius * 0.14, thick_y * 0.9, segs=8, mat_idx=mat_leaf, uv_scale=0.85)
    for k in range(n_boughs):
        ang = phase + k * (2.0 * math.pi / float(n_boughs))
        ca, sa = math.cos(ang), math.sin(ang)
        px, pz = -sa, ca
        r_var = radius * (0.90 + 0.18 * math.sin(k * 2.3 + phase * 3.0))
        w_mid = r_var * 0.36
        # 4 ключевые точки объёмной хвойной ветви-лапы (корень, левое крыло, кончик, правое крыло + верхний хребет!)
        # bmesh хранит (X_sd, Z_sd, Y_up)
        v_root_t = bm.verts.new((cx + ca * (r_var * 0.12), cz + sa * (r_var * 0.12), cy + thick_y * 0.48))
        v_root_b = bm.verts.new((cx + ca * (r_var * 0.12), cz + sa * (r_var * 0.12), cy - thick_y * 0.18))
        v_mid_t  = bm.verts.new((cx + ca * (r_var * 0.56), cz + sa * (r_var * 0.56), cy + thick_y * 0.34 - droop * 0.30))
        v_left   = bm.verts.new((cx + ca * (r_var * 0.54) - px * w_mid, cz + sa * (r_var * 0.54) - pz * w_mid, cy - droop * 0.55))
        v_right  = bm.verts.new((cx + ca * (r_var * 0.54) + px * w_mid, cz + sa * (r_var * 0.54) + pz * w_mid, cy - droop * 0.55))
        v_tip    = bm.verts.new((cx + ca * r_var, cz + sa * r_var, cy - droop))
        tris = [
            # Верхняя рельефная грань (ловит солнце!)
            (v_root_t, v_left, v_mid_t),
            (v_root_t, v_mid_t, v_right),
            (v_mid_t, v_left, v_tip),
            (v_mid_t, v_tip, v_right),
            # Нижняя теневая грань (создаёт объёмную толщину лапы и мягкую тень снизу!)
            (v_root_b, v_mid_t, v_left),
            (v_root_b, v_right, v_mid_t),
            (v_root_b, v_left, v_tip),
            (v_root_b, v_tip, v_right),
        ]
        for tri in tris:
            try:
                f = bm.faces.new(tri)
                f.material_index = mat_leaf
                for lp in f.loops:
                    lp[uv_layer].uv = (
                        (lp.vert.co.x - cx) * 0.95 + 0.5,
                        (lp.vert.co.y - cz) * 0.95 + (lp.vert.co.z - cy) * 0.70 + 0.5,
                    )
            except ValueError:
                pass


def add_tree(bm, x, z, h=2.6, mat_trunk=5, mat_leaf=10, style="palm", base_y=0.0, detail="high"):
    """Живые 3D-деревья без угловатых зелёных многогранников и без «ёлочных» полок:
    - style='palm'    (Синдикат, Братство): изогнутый кольчатый ствол + 10 поникающих перистых вай с точными UV!
    - style='cypress' (Лига Маяков): стройный густой тосканский кипарис (8 плотно перекрывающихся веретенообразных ярусов хвои)!
    - style='pine'    (Железная Армада): южная средиземноморская пиния с ветвями и широкими ажурными ярусами хвои!
    """
    uv_layer = bm.loops.layers.uv.verify()
    k_h = max(0.55, h / 2.65)
    is_low = (detail == "low")

    if style == "cypress":
        # Стройный густой средиземноморский кипарис (веретенообразный силуэт из плотных приподнятых хвойных веток — НЕ ёлка и НЕ шар!)
        add_cone(bm, x, base_y + h * 0.34, z, 0.13 * k_h, 0.05 * k_h, h * 0.68, segs=8, mat_idx=mat_trunk, uv_scale=0.8)
        if not is_low:
            for rk in range(3):
                ra = rk * (2.0 * math.pi / 3.0) + 0.3
                add_beam_between(
                    bm,
                    (x + math.cos(ra) * 0.20 * k_h, base_y, z + math.sin(ra) * 0.20 * k_h),
                    (x + math.cos(ra) * 0.06 * k_h, base_y + 0.34 * k_h, z + math.sin(ra) * 0.06 * k_h),
                    0.075 * k_h, 0.075 * k_h, mat_idx=mat_trunk,
                )
        # 8 плотно перекрывающихся веретенообразных ярусов (приподняты вверх, как у настоящего кипариса!)
        tiers = [
            (0.24, 0.44, 0.30, 8, -0.04, 0.00),
            (0.34, 0.54, 0.30, 8, -0.05, 0.39),
            (0.44, 0.56, 0.30, 8, -0.06, 0.78),
            (0.54, 0.53, 0.29, 8, -0.07, 1.18),
            (0.64, 0.46, 0.28, 7, -0.08, 1.57),
            (0.74, 0.38, 0.27, 7, -0.09, 1.96),
            (0.84, 0.29, 0.26, 6, -0.10, 2.35),
            (0.93, 0.19, 0.24, 6, -0.10, 2.75),
        ] if not is_low else [
            (0.32, 0.52, 0.34, 6, -0.04, 0.0),
            (0.55, 0.48, 0.34, 6, -0.06, 0.5),
            (0.78, 0.34, 0.30, 5, -0.08, 1.0),
        ]
        for fy, rad, th, nb, drp, ph in tiers:
            _add_foliage_bough_layer(
                bm, x, base_y + h * fy, z,
                radius=rad * k_h, thick_y=th * k_h, n_boughs=nb,
                mat_leaf=mat_leaf, droop=drp * k_h, phase=ph + x * 0.25,
            )
        add_cone(bm, x, base_y + h * 1.03, z, 0.15 * k_h, 0.02 * k_h, 0.36 * k_h, segs=7, mat_idx=mat_leaf, uv_scale=1.1)

    elif style == "pine":
        # Южная средиземноморская пиния (для Железной Армады): мощный ствол, ветви и широкие ажурные ярусы хвои!
        lean_x = (0.14 if x >= 0 else -0.14) * k_h
        add_beam_between(bm, (x, base_y, z), (x + lean_x * 0.5, base_y + h * 0.34, z), 0.20 * k_h, 0.20 * k_h, mat_idx=mat_trunk, uv_scale=0.8)
        add_beam_between(bm, (x + lean_x * 0.5, base_y + h * 0.32, z), (x + lean_x, base_y + h * 0.66, z), 0.15 * k_h, 0.15 * k_h, mat_idx=mat_trunk, uv_scale=0.8)
        top_x = x + lean_x
        if not is_low:
            branch_specs = [
                (-0.46, 0.72,  0.26, 0.56),
                ( 0.48, 0.74, -0.22, 0.58),
                ( 0.14, 0.78,  0.42, 0.52),
                (-0.24, 0.76, -0.38, 0.50),
            ]
            for bx_o, fy_b, bz_o, br_rad in branch_specs:
                bx_t = top_x + bx_o * k_h
                by_t = base_y + h * fy_b
                bz_t = z + bz_o * k_h
                add_beam_between(bm, (top_x, base_y + h * 0.52, z), (bx_t, by_t - 0.08 * k_h, bz_t), 0.075 * k_h, 0.075 * k_h, mat_idx=mat_trunk)
                _add_foliage_bough_layer(
                    bm, bx_t, by_t, bz_t,
                    radius=br_rad * k_h, thick_y=0.22 * k_h, n_boughs=7,
                    mat_leaf=mat_leaf, droop=0.07 * k_h, phase=bx_o * 3.1 + z * 0.2,
                )
        _add_foliage_bough_layer(
            bm, top_x, base_y + h * 0.87, z,
            radius=0.82 * k_h, thick_y=0.25 * k_h, n_boughs=6 if is_low else 9,
            mat_leaf=mat_leaf, droop=0.09 * k_h, phase=x * 0.4,
        )
        _add_foliage_bough_layer(
            bm, top_x, base_y + h * 0.97, z,
            radius=0.52 * k_h, thick_y=0.20 * k_h, n_boughs=5 if is_low else 7,
            mat_leaf=mat_leaf, droop=0.04 * k_h, phase=x * 0.4 + 0.55,
        )

    else:
        # Пышная изящная тропическая пальма (изогнутый кольчатый ствол + кокосы + 10 длинных перистых вай с точными UV!)
        segs_n = 4 if is_low else 7
        dx_step = (0.062 if x >= 0 else -0.062) * k_h
        dz_step = (0.025 if z >= 0 else -0.025) * k_h
        cx_t, cz_t = x, z
        seg_h = (h * 0.86) / segs_n
        for si in range(segs_n):
            r_bot = (0.125 - si * (0.011 if not is_low else 0.018)) * k_h
            r_top = r_bot * 0.92
            cy = base_y + (si + 0.5) * seg_h
            add_cone(bm, cx_t, cy, cz_t, r_bot, r_top, seg_h + 0.03 * k_h, segs=6 if is_low else 8, mat_idx=mat_trunk, uv_scale=0.9)
            if not is_low:
                add_cone(bm, cx_t, cy + seg_h * 0.42, cz_t, r_bot * 1.07, r_top * 0.96, seg_h * 0.20, segs=8, mat_idx=mat_trunk, uv_scale=0.9)
            cx_t += dx_step * (0.28 + si * 0.22)
            cz_t += dz_step * (0.25 + si * 0.18)

        top_y = base_y + h * 0.86
        if not is_low:
            for ck in range(3):
                ca_c = ck * (2.0 * math.pi / 3.0) + 0.5
                add_cone(
                    bm,
                    cx_t + math.cos(ca_c) * 0.11 * k_h,
                    top_y - 0.06 * k_h,
                    cz_t + math.sin(ca_c) * 0.11 * k_h,
                    0.065 * k_h, 0.045 * k_h, 0.13 * k_h,
                    segs=7, mat_idx=mat_trunk,
                )

        frond_specs = []
        if is_low:
            for k in range(6):
                frond_specs.append((k * (2.0 * math.pi / 6.0) + x * 0.35, 1.02, 0.05, 1.0))
        else:
            for k in range(6):
                frond_specs.append((k * (2.0 * math.pi / 6.0) + x * 0.35, 1.08, 0.0, 1.0))
            for k in range(4):
                frond_specs.append((k * (2.0 * math.pi / 4.0) + x * 0.35 + 0.52, 0.82, 0.22, 0.85))

        sc_f = h / 2.55
        for ang, len_m, lift_m, wid_m in frond_specs:
            ca, sa = math.cos(ang), math.sin(ang)
            px, pz = -sa, ca
            # 5 точек вдоль грациозной дуги пальмовой вайи (поднимается, затем плавно свисает!)
            r_pts = (0.04 * sc_f, 0.36 * sc_f * len_m, 0.74 * sc_f * len_m, 1.12 * sc_f * len_m, 1.42 * sc_f * len_m)
            y_pts = (0.04 * sc_f, (0.30 + lift_m) * sc_f, (0.24 + lift_m * 0.9) * sc_f, (-0.06 + lift_m * 0.4) * sc_f, (-0.42 + lift_m * 0.1) * sc_f)
            w_pts = (0.05 * sc_f * wid_m, 0.19 * sc_f * wid_m, 0.22 * sc_f * wid_m, 0.13 * sc_f * wid_m, 0.015 * sc_f)
            v_uvs = (0.00, 0.24, 0.52, 0.78, 1.00)
            rings_l = []
            for rr, yy, ww in zip(r_pts, y_pts, w_pts):
                bx, by, bz = cx_t + ca * rr, top_y + yy, cz_t + sa * rr
                vL = bm.verts.new((bx - px * ww, bz - pz * ww, by - ww * 0.24))
                vM = bm.verts.new((bx,           bz,           by + ww * 0.12))
                vR = bm.verts.new((bx + px * ww, bz + pz * ww, by - ww * 0.24))
                rings_l.append((vL, vM, vR))
            for si in range(len(rings_l) - 1):
                aL, aM, aR = rings_l[si]
                bL, bM, bR = rings_l[si + 1]
                va, vb = v_uvs[si], v_uvs[si + 1]
                # Точные UV: u=0..0.5..1.0 по ширине вайи (жилка на u=0.5!), v=0..1 вдоль листа!
                quads_uv = [
                    ((aL, aM, bM, bL), ((0.0, va), (0.5, va), (0.5, vb), (0.0, vb))),
                    ((aM, aR, bR, bM), ((0.5, va), (1.0, va), (1.0, vb), (0.5, vb))),
                    ((bL, bM, aM, aL), ((0.0, vb), (0.5, vb), (0.5, va), (0.0, va))),
                    ((bM, bR, aR, aM), ((0.5, vb), (1.0, vb), (1.0, va), (0.5, va))),
                ]
                for quad, uvs in quads_uv:
                    try:
                        f = bm.faces.new(quad)
                        f.material_index = mat_leaf
                        for lp, uv in zip(f.loops, uvs):
                            lp[uv_layer].uv = uv
                    except ValueError:
                        pass
        add_cone(bm, cx_t, top_y + 0.14 * k_h, cz_t, 0.15 * k_h, 0.03 * k_h, 0.22 * k_h, segs=8, mat_idx=mat_leaf)


def add_cannon_prop(bm, x, y, z, rot_z=0.0, mat_wood=4, mat_iron=11):
    """3D-пушка на деревянном лафете."""
    add_box(bm, x, y + 0.14, z, 0.48, 0.24, 0.34, mat_idx=mat_wood, rot_z=rot_z)
    add_box(bm, x + math.cos(rot_z) * 0.18, y + 0.32, z + math.sin(rot_z) * 0.18, 0.88, 0.18, 0.18, mat_idx=mat_iron, rot_z=rot_z)


def add_crate_barrel_cluster(bm, x, z, mat_wood=4, mat_beam=5):
    """Кластер из бочек и торговых ящиков на набережной."""
    add_box(bm, x, 0.24, z, 0.48, 0.48, 0.48, mat_idx=mat_wood, rot_z=0.25)
    add_box(bm, x + 0.46, 0.20, z + 0.18, 0.40, 0.40, 0.40, mat_idx=mat_beam, rot_z=-0.35)
    add_cylinder(bm, x - 0.38, 0.26, z + 0.24, 0.18, 0.52, segs=8, mat_idx=mat_wood)
    add_cylinder(bm, x - 0.12, 0.26, z + 0.52, 0.18, 0.52, segs=8, mat_idx=mat_wood)


def add_market_stall(bm, x, z, rot_z=0.0, mat_wood=4, mat_beam=5, mat_tent=12):
    """Рыночный шатёр с 4 столбами до пола, прочным прилавком без левитации и полосатым тентом."""
    c, s = math.cos(rot_z), math.sin(rot_z)
    for dx in (-0.65, 0.65):
        for dz in (-0.42, 0.42):
            px = x + dx * c - dz * s
            pz = z + dx * s + dz * c
            add_box(bm, px, 0.70, pz, 0.08, 1.40, 0.08, mat_idx=mat_beam, rot_z=rot_z)
    # Прилавок стоит строго на земле (y=0.0..0.58) + верхняя доска прилавка!
    add_box(bm, x, 0.28, z, 1.32, 0.56, 0.68, mat_idx=mat_wood, rot_z=rot_z)
    add_box(bm, x, 0.58, z, 1.42, 0.05, 0.78, mat_idx=mat_beam, rot_z=rot_z)
    add_box(bm, x, 1.42, z, 1.62, 0.14, 1.15, mat_idx=mat_tent, rot_z=rot_z)


def add_moored_ship(bm, x, z, rot_z=0.0, mat_wood=4, mat_beam=5, mat_sail=12):
    """Декоративный пришвартованный 3D-корабль у причала за морскими воротами (создаёт живую морскую панораму!)."""
    add_box(bm, x, 0.35, z, 6.4, 1.2, 2.0, mat_idx=mat_wood, rot_z=rot_z)
    add_box(bm, x - math.cos(rot_z) * 2.4, 1.15, z - math.sin(rot_z) * 2.4, 1.8, 0.7, 1.9, mat_idx=mat_beam, rot_z=rot_z)  # корма
    # 2 мачты с реями и убранными парусами
    for off in (-1.2, 1.3):
        mx = x + math.cos(rot_z) * off
        mz = z + math.sin(rot_z) * off
        add_cylinder(bm, mx, 3.6, mz, 0.12, 6.2, segs=7, mat_idx=mat_beam)
        add_box(bm, mx, 4.6, mz, 0.12, 0.14, 2.6, mat_idx=mat_beam, rot_z=rot_z)
        add_box(bm, mx, 4.4, mz, 0.16, 0.34, 2.3, mat_idx=mat_sail, rot_z=rot_z)


def add_detailed_building(
    bm,
    cx,
    cz,
    w,
    h,
    d,
    roof_h=1.2,
    rot_z=0.0,
    mat_facade=2,
    mat_stone=1,
    mat_trim=None,
    mat_roof=3,
    mat_wood=4,
    mat_beam=5,
    mat_banner=6,
    mat_gold=9,
    face_center=True,
    with_portico=False,
    with_balcony=True,
    with_banner=False,
    with_dome=False,
    ruined=False,
):
    """Детализированное колониальное здание: цоколь, фасад, 3D-карниз, балкон, дверь с козырьком, крыша с трубой."""
    c, s = math.cos(rot_z), math.sin(rot_z)
    m_col = mat_stone if mat_trim is None else mat_trim
    # 1. Цоколь
    add_box(bm, cx, 0.24, cz, w + 0.16, 0.48, d + 0.16, mat_idx=mat_stone, uv_scale=0.36, rot_z=rot_z)
    # 2. Основной корпус (оптимальный uv_scale=0.28 под 1024px колониальные фасады с окнами и ставнями!)
    eff_h = h * (0.62 if ruined else 1.0)
    add_box(bm, cx, eff_h * 0.5, cz, w, eff_h, d, mat_idx=mat_facade, uv_scale=0.28, rot_z=rot_z)
    # 3. Угловые пилястры (мрамор / гладкий базальт / деревянные брёвна по стилю державы!)
    for sx in (-1, 1):
        for sz in (-1, 1):
            px = cx + (sx * w * 0.5) * c - (sz * d * 0.5) * s
            pz = cz + (sx * w * 0.5) * s + (sz * d * 0.5) * c
            add_cylinder(bm, px, eff_h * 0.5, pz, 0.14, eff_h + 0.04, segs=8, mat_idx=m_col, uv_scale=0.35)
    # 4. Межэтажный и верхний карниз
    if eff_h > 1.8:
        add_box(bm, cx, eff_h * 0.52, cz, w + 0.18, 0.08, d + 0.18, mat_idx=m_col, uv_scale=0.4, rot_z=rot_z)
    add_box(bm, cx, eff_h + 0.06, cz, w + 0.34, 0.13, d + 0.34, mat_idx=mat_beam, uv_scale=0.45, rot_z=rot_z)

    # 5. Крыша с объёмной средиземноморской черепицей + дымовая труба
    if not ruined:
        add_cone(bm, cx, eff_h + 0.12 + roof_h * 0.5, cz, max(w, d) * 0.74, 0.16, roof_h, segs=4, mat_idx=mat_roof, uv_scale=0.48)
        add_box(bm, cx + 0.32 * w * c, eff_h + roof_h * 0.72, cz + 0.32 * w * s, 0.36, 0.85, 0.36, mat_idx=m_col, uv_scale=0.45)
        if with_dome:
            add_cylinder(bm, cx, eff_h + roof_h + 0.35, cz, 0.92, 0.72, segs=16, mat_idx=m_col, uv_scale=0.4)
            add_cone(bm, cx, eff_h + roof_h + 1.15, cz, 0.96, 0.06, 0.95, segs=16, mat_idx=mat_gold)

    # Определяем лицевую сторону (смотрит на центр площади)
    ang = math.atan2(-cz, -cx) if face_center else rot_z
    nx, nz = math.cos(ang), math.sin(ang)
    front_dist = (abs(nx) * w + abs(nz) * d) * 0.50

    # 6. Резная дверь с козырьком
    dx = cx + nx * (front_dist + 0.05)
    dz = cz + nz * (front_dist + 0.05)
    door_rot = ang + math.pi / 2
    add_box(bm, dx, 0.56, dz, 0.84, 1.12, 0.12, mat_idx=mat_wood, uv_scale=0.55, rot_z=door_rot)
    add_box(bm, dx + nx * 0.14, 1.16, dz + nz * 0.14, 1.12, 0.10, 0.36, mat_idx=mat_beam, rot_z=door_rot)

    # 7. Изящный 3D-балкон с балюстрадой и резными столбиками на 2-м этаже
    if with_balcony and not ruined and eff_h >= 2.2:
        bx = cx + nx * (front_dist + 0.22)
        bz = cz + nz * (front_dist + 0.22)
        bw = min(w, d) * 0.48
        by = eff_h * 0.54
        add_box(bm, bx, by, bz, bw, 0.08, 0.38, mat_idx=m_col, uv_scale=0.5, rot_z=door_rot)
        add_box(bm, bx + nx * 0.16, by + 0.30, bz + nz * 0.16, bw, 0.05, 0.05, mat_idx=mat_beam, rot_z=door_rot)
        for frac in (-0.42, -0.14, 0.14, 0.42):
            sx_b = bx + nx * 0.16 - nz * (bw * frac)
            sz_b = bz + nz * 0.16 + nx * (bw * frac)
            add_cylinder(bm, sx_b, by + 0.16, sz_b, 0.025, 0.28, segs=6, mat_idx=m_col)

    # 8. Парадный портик с 14-гранными колоннами, базами и капителями (для Резиденций / Бирж)
    if with_portico:
        for side in (-1.25, -0.45, 0.45, 1.25):
            px = cx + nx * (front_dist + 0.72) - nz * side
            pz = cz + nz * (front_dist + 0.72) + nx * side
            add_cylinder(bm, px, 0.10, pz, 0.20, 0.20, segs=12, mat_idx=m_col)
            add_cylinder(bm, px, eff_h * 0.39, pz, 0.13, eff_h * 0.74, segs=14, mat_idx=m_col, uv_scale=0.35)
            add_cylinder(bm, px, eff_h * 0.74, pz, 0.19, 0.14, segs=12, mat_idx=m_col)
        add_box(bm, cx + nx * (front_dist + 0.72), eff_h * 0.80, cz + nz * (front_dist + 0.72), 3.15, 0.20, 0.52, mat_idx=m_col, uv_scale=0.4, rot_z=door_rot)

    # 9. Вертикальный штандарт фракции на фасаде (точные UV 0..1 без обрезанного герба + золотая перекладина!)
    if with_banner and not ruined:
        flx = cx + nx * (front_dist + 0.14) - nz * 0.95
        flz = cz + nz * (front_dist + 0.14) + nx * 0.95
        tx_b, tz_b = -nz * 0.36, nx * 0.36  # полуширина знамени вдоль фасада
        y0_b = eff_h * 0.68 - 0.62
        y1_b = eff_h * 0.68 + 0.62
        add_box(bm, flx, y1_b + 0.04, flz, 0.84, 0.06, 0.06, mat_idx=mat_gold, rot_z=door_rot)
        p_bl = (flx - tx_b, y0_b, flz - tz_b)
        p_br = (flx + tx_b, y0_b, flz + tz_b)
        p_tr = (flx + tx_b, y1_b, flz + tz_b)
        p_tl = (flx - tx_b, y1_b, flz - tz_b)
        add_quad_sd(bm, p_bl, p_br, p_tr, p_tl, mat_banner, [(0, 1), (1, 1), (1, 0), (0, 0)])
        add_quad_sd(bm, p_br, p_bl, p_tl, p_tr, mat_banner, [(0, 1), (1, 1), (1, 0), (0, 0)])

    return dx, dz


def service_door_locators(service, door, angle, entry_offset):
    x, z = door
    street_x = math.copysign(3.9, x)
    return [
        (1, x, 0.0, z, angle, x - entry_offset, 0.0, z - 0.60, 0.80, 0.15, 1.20, service),
        (4, street_x, 0.0, z, angle, street_x - 0.05, 0.0, z - 0.05, 0.10, 0.10, 0.10, service),
    ]

def _add_brazier_prop(bm, x: float, y_base: float, z: float, scale: float = 1.0, mat_iron: int = 11, mat_flame: int = 14, mat_gold: int = 9):
    """Кованая железная жаровня на треноге с ребристой чашей и многоязычным пылающим emissive-огнём."""
    s = scale
    # 3 кованые ножки-укосины к центру
    for k in range(3):
        ang = k * (2.0 * math.pi / 3.0) + 0.4
        px0 = x + math.cos(ang) * 0.28 * s
        pz0 = z + math.sin(ang) * 0.28 * s
        px1 = x + math.cos(ang) * 0.16 * s
        pz1 = z + math.sin(ang) * 0.16 * s
        add_beam_between(bm, (px0, y_base, pz0), (px1, y_base + 0.34 * s, pz1), 0.055 * s, 0.055 * s, mat_idx=mat_iron)
    # Ребристая железная чаша + верхний обод
    add_cone(bm, x, y_base + 0.38 * s, z, 0.16 * s, 0.36 * s, 0.24 * s, segs=10, mat_idx=mat_iron)
    add_ring_sd(bm, x, y_base + 0.50 * s, z, 0.36 * s, 0.038 * s, segs_major=12, segs_minor=6, mat_idx=mat_iron)
    add_ring_sd(bm, x, y_base + 0.38 * s, z, 0.27 * s, 0.022 * s, segs_major=12, segs_minor=5, mat_idx=mat_gold)
    # Горящие угли и 4 живых наклонных языка пламени (под ReShade bloom!)
    add_cylinder(bm, x, y_base + 0.48 * s, z, 0.28 * s, 0.08 * s, segs=10, mat_idx=mat_flame)
    add_cone(bm, x, y_base + 0.72 * s, z, 0.22 * s, 0.02 * s, 0.50 * s, segs=8, mat_idx=mat_flame)
    for k in range(3):
        ang = k * (2.0 * math.pi / 3.0) + 0.2
        add_cone(
            bm,
            x + math.cos(ang) * 0.10 * s,
            y_base + 0.65 * s,
            z + math.sin(ang) * 0.10 * s,
            0.12 * s, 0.015 * s, 0.36 * s,
            segs=7, mat_idx=mat_flame,
            rot_x=math.sin(ang) * 0.24, rot_y=-math.cos(ang) * 0.24,
        )


def _add_captain_chair(bm, cx: float, cz: float, rot_z: float, mat_wood: int = 3, mat_beam: int = 2, mat_cloth: int = 7, mat_gold: int = 6):
    """Резное капитанское кресло на 4 ножках с высокой спинкой, королевской обивкой и золотыми навершиями."""
    c, s = math.cos(rot_z), math.sin(rot_z)

    def _p(lx: float, ly: float, lz: float):
        # В локальной СК кресла: +Z = вперёд (к столу), -Z = спинка
        return (cx + lx * c - lz * s, ly, cz + lx * s + lz * c)

    # 4 прочные дубовые ножки от пола y=0.0 до y=0.23
    for lx in (-0.21, 0.21):
        for lz in (-0.20, 0.20):
            px, py, pz = _p(lx, 0.115, lz)
            add_box(bm, px, py, pz, 0.055, 0.23, 0.055, mat_idx=mat_beam, rot_z=rot_z)
    # Сиденье с деревянной рамой и мягкой обивкой
    add_box(bm, cx, 0.23, cz, 0.48, 0.05, 0.46, mat_idx=mat_wood, rot_z=rot_z)
    add_box(bm, cx, 0.265, cz, 0.42, 0.04, 0.40, mat_idx=mat_cloth, rot_z=rot_z)
    # Высокая резная спинка (на локальном lz = -0.21)
    bx, _, bz = _p(0.0, 0.54, -0.21)
    add_box(bm, bx, 0.54, bz, 0.48, 0.62, 0.06, mat_idx=mat_beam, rot_z=rot_z)
    bx_c, _, bz_c = _p(0.0, 0.55, -0.185)
    add_box(bm, bx_c, 0.55, bz_c, 0.36, 0.46, 0.03, mat_idx=mat_cloth, rot_z=rot_z)
    # Две стойки спинки с золотыми шарами-навершиями + подлокотники
    for lx in (-0.22, 0.22):
        tx, _, tz = _p(lx, 0.87, -0.21)
        add_cylinder(bm, tx, 0.87, tz, 0.038, 0.06, segs=8, mat_idx=mat_gold)
        ax, _, az = _p(lx, 0.38, -0.01)
        add_box(bm, ax, 0.38, az, 0.055, 0.05, 0.42, mat_idx=mat_wood, rot_z=rot_z)
        px_f, _, pz_f = _p(lx, 0.31, 0.18)
        add_box(bm, px_f, 0.31, pz_f, 0.045, 0.14, 0.045, mat_idx=mat_beam, rot_z=rot_z)


def _add_armillary_sphere(bm, cx: float, y_base: float, cz: float, scale: float = 1.0, mat_gold: int = 6, mat_glow: int = 10, with_rays: bool = False):
    """3-кольцевая золотая армиллярная астролябия со ступенчатой подставкой, осью мира и светящимся кристаллом в центре."""
    s = scale
    # Ступенчатый постамент (для настольной модели) или опора
    if not with_rays:
        add_cylinder(bm, cx, y_base + 0.025 * s, cz, 0.14 * s, 0.05 * s, segs=12, mat_idx=mat_gold)
        add_cylinder(bm, cx, y_base + 0.09 * s, cz, 0.032 * s, 0.11 * s, segs=10, mat_idx=mat_gold)
        cy = y_base + 0.34 * s
        r1, r2, r3 = 0.22 * s, 0.175 * s, 0.132 * s
        t1, t2, t3 = 0.016 * s, 0.013 * s, 0.011 * s
        # Полудуга-опора, держащая внешнее кольцо снизу
        add_beam_between(bm, (cx, y_base + 0.12 * s, cz), (cx, cy - r1, cz), 0.025 * s, 0.025 * s, mat_idx=mat_gold)
    else:
        # Монументальная версия для Алтаря Звёздной Астролябии в Гроте!
        cy = y_base
        r1, r2, r3 = 1.48 * s, 1.18 * s, 0.88 * s
        t1, t2, t3 = 0.068 * s, 0.054 * s, 0.044 * s

    # 3 скрещённых золотых кольца (меридиан, эклиптика, экватор)
    add_ring_sd(bm, cx, cy, cz, r1, t1, segs_major=24, segs_minor=8, mat_idx=mat_gold, rot_x=math.pi / 2.0 - 0.10, rot_z=0.22)
    add_ring_sd(bm, cx, cy, cz, r2, t2, segs_major=22, segs_minor=7, mat_idx=mat_gold, rot_x=0.82, rot_y=0.52)
    add_ring_sd(bm, cx, cy, cz, r3, t3, segs_major=20, segs_minor=7, mat_idx=mat_gold, rot_x=-0.68, rot_y=-0.78)
    # Наклонная золотая ось мира (23.5°)
    ax_len = r1 * 1.06
    add_beam_between(
        bm,
        (cx - ax_len * 0.38, cy - ax_len * 0.90, cz - ax_len * 0.12),
        (cx + ax_len * 0.38, cy + ax_len * 0.90, cz + ax_len * 0.12),
        t3 * 1.1, t3 * 1.1, mat_idx=mat_gold,
    )
    # 12 звёздных золотых зубцов по внешнему кольцу для монументального Алтаря
    if with_rays:
        for k in range(12):
            ang = k * (2.0 * math.pi / 12.0)
            ca, sa = math.cos(ang), math.sin(ang)
            rx = cx + ca * (r1 + 0.16 * s) * math.cos(0.22)
            ry = cy + sa * (r1 + 0.16 * s)
            rz = cz + ca * (r1 + 0.16 * s) * math.sin(0.22)
            add_beam_between(
                bm,
                (cx + ca * r1 * math.cos(0.22), cy + sa * r1, cz + ca * r1 * math.sin(0.22)),
                (rx, ry, rz),
                0.065 * s, 0.065 * s, mat_idx=mat_gold,
            )
    # Парящий светящийся кристалл-октаэдр в самом центре!
    cr_r = (0.30 if with_rays else 0.055) * s
    cr_h = (0.58 if with_rays else 0.09) * s
    add_cone(bm, cx, cy + cr_h * 0.5, cz, cr_r, 0.01 * s, cr_h, segs=8, mat_idx=mat_glow)
    add_cone(bm, cx, cy - cr_h * 0.5, cz, cr_r, 0.01 * s, cr_h, segs=8, mat_idx=mat_glow, rot_x=math.pi)
    if with_rays:
        # 4 малых парящих кристаллических спутника вокруг ядра
        for k in range(4):
            a_s = k * (math.pi / 2.0) + 0.55
            sx_c = cx + math.cos(a_s) * 0.62 * s
            sz_c = cz + math.sin(a_s) * 0.62 * s
            sy_c = cy + (0.22 if k % 2 == 0 else -0.22) * s
            add_cone(bm, sx_c, sy_c + 0.11 * s, sz_c, 0.08 * s, 0.01 * s, 0.22 * s, segs=6, mat_idx=mat_glow)
            add_cone(bm, sx_c, sy_c - 0.11 * s, sz_c, 0.08 * s, 0.01 * s, 0.22 * s, segs=6, mat_idx=mat_glow, rot_x=math.pi)


def _add_crystal_cluster(bm, cx: float, y_base: float, cz: float, scale: float = 1.0, seed: int = 1, mat_glow: int = 2):
    """Кластер из 5 разнонаклонных шестигранных кристаллов светящегося кварца (основание + остроконечная вершина)."""
    rng = random.Random(seed)
    specs = [
        (0.0, 0.0, 1.05, 0.14, 0.05, 0.04),
        (0.24, 0.16, 0.78, 0.11, -0.26, 0.30),
        (-0.22, 0.18, 0.72, 0.10, -0.32, -0.24),
        (0.16, -0.22, 0.64, 0.095, 0.34, 0.22),
        (-0.20, -0.16, 0.55, 0.085, 0.28, -0.34),
    ]
    for dx, dz, h, r, rx, ry in specs:
        hs = h * scale * rng.uniform(0.86, 1.15)
        rs = r * scale
        px = cx + dx * scale
        pz = cz + dz * scale
        # Точная ось наклонённого кристалла в СК Sea Dogs: (cos(rx)*sin(ry), cos(rx)*cos(ry), -sin(rx))
        ax_x = math.cos(rx) * math.sin(ry)
        ax_y = math.cos(rx) * math.cos(ry)
        ax_z = -math.sin(rx)
        body_h = hs * 0.74
        tip_h = hs * 0.34
        cx_b = px + ax_x * (body_h * 0.5)
        cy_b = y_base + ax_y * (body_h * 0.5)
        cz_b = pz + ax_z * (body_h * 0.5)
        add_cone(bm, cx_b, cy_b, cz_b, rs, rs * 0.80, body_h, segs=6, mat_idx=mat_glow, rot_x=rx, rot_y=ry)
        cx_t = px + ax_x * (body_h + tip_h * 0.5 - 0.01 * scale)
        cy_t = y_base + ax_y * (body_h + tip_h * 0.5 - 0.01 * scale)
        cz_t = pz + ax_z * (body_h + tip_h * 0.5 - 0.01 * scale)
        add_cone(bm, cx_t, cy_t, cz_t, rs * 0.80, 0.01 * scale, tip_h, segs=6, mat_idx=mat_glow, rot_x=rx, rot_y=ry)


def _add_goblet(bm, x: float, y_base: float, z: float, scale: float = 1.0, mat_gold: int = 7):
    """Резной золотой кубок на тонкой ножке (вместо грубого жёлтого цилиндра!)."""
    s = scale
    add_cylinder(bm, x, y_base + 0.008 * s, z, 0.032 * s, 0.014 * s, segs=10, mat_idx=mat_gold)
    add_cylinder(bm, x, y_base + 0.034 * s, z, 0.010 * s, 0.044 * s, segs=8, mat_idx=mat_gold)
    add_cone(bm, x, y_base + 0.074 * s, z, 0.014 * s, 0.038 * s, 0.046 * s, segs=10, mat_idx=mat_gold)


def _add_bottle(bm, x: float, y_base: float, z: float, scale: float = 1.0, mat_body: int = 4, mat_cork: int = 3):
    """Настоящая винная бутыль с плавными плечами, узким горлышком и пробкой."""
    s = scale
    add_cylinder(bm, x, y_base + 0.055 * s, z, 0.042 * s, 0.11 * s, segs=10, mat_idx=mat_body)
    add_cone(bm, x, y_base + 0.128 * s, z, 0.042 * s, 0.016 * s, 0.040 * s, segs=10, mat_idx=mat_body)
    add_cylinder(bm, x, y_base + 0.168 * s, z, 0.015 * s, 0.045 * s, segs=8, mat_idx=mat_body)
    add_cylinder(bm, x, y_base + 0.194 * s, z, 0.013 * s, 0.016 * s, segs=8, mat_idx=mat_cork)


def _add_candelabra(bm, x: float, y_base: float, z: float, scale: float = 1.0, mat_gold: int = 7, mat_candle: int = 5):
    """Изящный 3-рожковый золотой канделябр со свечами для стола губернатора."""
    s = scale
    add_cylinder(bm, x, y_base + 0.012 * s, z, 0.055 * s, 0.022 * s, segs=12, mat_idx=mat_gold)
    add_cylinder(bm, x, y_base + 0.090 * s, z, 0.014 * s, 0.140 * s, segs=10, mat_idx=mat_gold)
    add_box(bm, x, y_base + 0.145 * s, z, 0.190 * s, 0.014 * s, 0.016 * s, mat_idx=mat_gold)
    for dx_c, dy_c in ((-0.088, 0.0), (0.0, 0.024), (0.088, 0.0)):
        cx_c = x + dx_c * s
        cy_c = y_base + (0.155 + dy_c) * s
        add_cylinder(bm, cx_c, cy_c, z, 0.022 * s, 0.012 * s, segs=8, mat_idx=mat_gold)
        add_cylinder(bm, cx_c, cy_c + 0.036 * s, z, 0.011 * s, 0.062 * s, segs=8, mat_idx=mat_candle)


def _add_rect_obstacle(walls: list, x0: float, x1: float, z0: float, z1: float):
    """Добавляет замкнутый прямоугольный вырез-препятствие (стол/прилавок/стойку) внутрь Patch_*.cff."""
    walls += [(x0, z0, x1, z0), (x1, z0, x1, z1), (x1, z1, x0, z1), (x0, z1, x0, z0)]


def _add_sphere_sd(bm, cx: float, cy: float, cz: float, r: float, mat_idx: int, subdivs: int = 2):
    """Гладкая сфера (чугунное ядро, жемчужина, навершие) в СК Sea Dogs (x, y_up, z)."""
    uv_layer = bm.loops.layers.uv.verify()
    mat_s = Matrix.Translation((cx, cz, cy)) @ Matrix.Diagonal((r, r, r, 1.0))
    ret = bmesh.ops.create_icosphere(bm, subdivisions=subdivs, radius=1.0, matrix=mat_s)
    vset = set(ret["verts"])
    for f in bm.faces:
        if all(v in vset for v in f.verts):
            f.material_index = mat_idx
            for lp in f.loops:
                lp[uv_layer].uv = (lp.vert.co.x * 1.2, lp.vert.co.z * 1.2)


def _add_cannonball_pyramid(bm, cx: float, y_base: float, cz: float, r: float = 0.088, mat_iron: int = 11):
    """Аккуратная военная пирамида из 5 чугунных ядер (4 в основании + 1 сверху)."""
    off = r * 1.02
    for sx in (-off, off):
        for sz in (-off, off):
            _add_sphere_sd(bm, cx + sx, y_base + r, cz + sz, r, mat_idx=mat_iron, subdivs=2)
    _add_sphere_sd(bm, cx, y_base + r * (1.0 + math.sqrt(2.0)), cz, r, mat_idx=mat_iron, subdivs=2)


def _add_synd_marble_fountain(bm, cz: float, extra_lights: list):
    """Золотой Синдикат: изящный БЕЛОМРАМОРНЫЙ (mat=17) ярусный фонтан с БРОНЗОВОЙ чашей (mat=18),
    чистой светлой бирюзовой гладью воды (mat=7) и резным золотым шпилем-розой ветров (mat=9)!
    НИКАКИХ 4 синих пластмассовых палок-струй, НИКАКОГО плоского жёлтого кольца, НИКАКИХ кирпичей!"""
    # 1. Ступенчатый беломраморный цоколь и 16-гранная чаша бассейна (вода строго НАД дном чаши на y=0.365!)
    add_cylinder(bm, 0.0, 0.04, cz, 1.36, 0.08, segs=16, mat_idx=17, uv_scale=0.35)
    add_cylinder(bm, 0.0, 0.21, cz, 1.24, 0.28, segs=16, mat_idx=17, uv_scale=0.35)
    # Профилированный скруглённый мраморный бортик (верх бортика на y=0.425!) + тонкий золотой кант
    add_ring_sd(bm, 0.0, 0.365, cz, 1.19, 0.062, segs_major=24, segs_minor=8, mat_idx=17, uv_scale=0.4)
    add_ring_sd(bm, 0.0, 0.20, cz, 1.245, 0.018, segs_major=24, segs_minor=6, mat_idx=9)
    # Чистая светлая бирюзовая гладь воды в мраморном бассейне (чётко видна сверху на y=0.368!)
    add_cylinder(bm, 0.0, 0.365, cz, 1.13, 0.025, segs=24, mat_idx=7, uv_scale=0.85)
    # 2. Стройная беломраморная колонна с бронзовыми сливами и золотыми воротниками
    add_cylinder(bm, 0.0, 0.42, cz, 0.38, 0.14, segs=16, mat_idx=17, uv_scale=0.4)
    add_cone(bm, 0.0, 0.74, cz, 0.26, 0.17, 0.54, segs=16, mat_idx=17, uv_scale=0.45)
    add_ring_sd(bm, 0.0, 0.50, cz, 0.28, 0.025, segs_major=16, segs_minor=6, mat_idx=9)
    add_ring_sd(bm, 0.0, 0.94, cz, 0.21, 0.024, segs_major=16, segs_minor=6, mat_idx=9)
    for k in range(4):
        ang = k * (math.pi / 2.0) + math.pi / 4.0
        ca, sa = math.cos(ang), math.sin(ang)
        add_box(bm, ca * 0.24, 0.65, cz + sa * 0.24, 0.12, 0.18, 0.14, mat_idx=18, rot_z=ang)
    # 3. Широкая литая БРОНЗОВАЯ чаша (mat=18) с ЧИСТОЙ БИРЮЗОВОЙ ВОДОЙ сверху на y=1.185 и золотой каймой!
    add_cone(bm, 0.0, 1.07, cz, 0.18, 0.62, 0.22, segs=20, mat_idx=18, uv_scale=0.55)
    add_ring_sd(bm, 0.0, 1.185, cz, 0.61, 0.032, segs_major=24, segs_minor=6, mat_idx=9)
    add_cylinder(bm, 0.0, 1.186, cz, 0.57, 0.022, segs=20, mat_idx=7, uv_scale=1.1)
    # Малая верхняя бронзовая ваза-чаша с водой
    add_cone(bm, 0.0, 1.32, cz, 0.14, 0.10, 0.28, segs=14, mat_idx=18, uv_scale=0.6)
    add_cone(bm, 0.0, 1.50, cz, 0.10, 0.28, 0.12, segs=16, mat_idx=18, uv_scale=0.6)
    add_cylinder(bm, 0.0, 1.565, cz, 0.25, 0.02, segs=16, mat_idx=7)
    # 4. Изящный резной ЗОЛОТОЙ ШПИЛЬ — РОЗА ВЕТРОВ на вершине (mat=9)!
    add_cone(bm, 0.0, 1.94, cz, 0.055, 0.010, 0.78, segs=10, mat_idx=9)
    for k in range(8):
        ang = k * (math.pi / 4.0)
        r_ray = 0.34 if k % 2 == 0 else 0.21
        add_beam_between(
            bm,
            (0.0, 1.74, cz),
            (math.cos(ang) * r_ray, 1.74, cz + math.sin(ang) * r_ray),
            0.034 if k % 2 == 0 else 0.022, 0.024, mat_idx=9,
        )
    for k in range(4):
        ang = k * (math.pi / 2.0)
        add_beam_between(
            bm,
            (0.0, 1.74, cz),
            (math.cos(ang) * 0.18, 1.96, cz + math.sin(ang) * 0.18),
            0.020, 0.020, mat_idx=9,
        )
    _add_sphere_sd(bm, 0.0, 1.74, cz, 0.072, mat_idx=15, subdivs=2)
    extra_lights.append(((0.0, 1.85, cz), (0.68, 0.76, 0.62), 6.2))


def _add_leag_obelisk_monument(bm, cz: float, extra_lights: list):
    """Лига Маяков: высокий БЕЛОСНЕЖНЫЙ МРАМОРНЫЙ монумент-обелиск (mat=17) с ЗОЛОТОЙ АРМИЛЛЯРНОЙ СФЕРОЙ
    и КОМПАСНОЙ ЗВЕЗДОЙ на ступенчатом подиуме (НЕ фонтан!)."""
    # 1. 3-ступенчатый восьмигранный беломраморный подиум с тонкими золотыми ободами
    for st_y, st_r in ((0.08, 1.38), (0.24, 1.14), (0.40, 0.90)):
        add_cylinder(bm, 0.0, st_y, cz, st_r, 0.16, segs=8, mat_idx=17, uv_scale=0.35)
        add_ring_sd(bm, 0.0, st_y + 0.075, cz, st_r - 0.02, 0.015, segs_major=16, segs_minor=5, mat_idx=9)
    # 4 мраморные угловые тумбы со светящимися маячными фонариками
    for k in range(4):
        ang = k * (math.pi / 2.0) + math.pi / 4.0
        tx, tz = math.cos(ang) * 1.06, cz + math.sin(ang) * 1.06
        add_box(bm, tx, 0.44, tz, 0.24, 0.56, 0.24, mat_idx=17, uv_scale=0.45)
        add_box(bm, tx, 0.74, tz, 0.28, 0.05, 0.28, mat_idx=9)
        add_cylinder(bm, tx, 0.84, tz, 0.075, 0.16, segs=8, mat_idx=15)
        add_cone(bm, tx, 0.97, tz, 0.11, 0.015, 0.12, segs=8, mat_idx=9)
    # 2. Строгий мраморный пьедестал с бронзовыми табличками и золотым карнизом
    add_box(bm, 0.0, 0.78, cz, 0.94, 0.62, 0.94, mat_idx=17, uv_scale=0.38)
    add_box(bm, 0.0, 0.78, cz, 0.98, 0.34, 0.52, mat_idx=18, uv_scale=0.6)
    add_box(bm, 0.0, 0.78, cz, 0.52, 0.34, 0.98, mat_idx=18, uv_scale=0.6)
    add_box(bm, 0.0, 1.12, cz, 1.08, 0.09, 1.08, mat_idx=9)
    # 3. Высокий стройный 4-гранный белоснежный мраморный обелиск (y=1.16..2.94)
    add_cone(bm, 0.0, 2.05, cz, 0.44, 0.19, 1.78, segs=4, mat_idx=17, uv_scale=0.32, rot_z=math.pi / 4.0)
    add_box(bm, 0.0, 2.97, cz, 0.42, 0.09, 0.42, mat_idx=9)
    # 4. 8-лучевая ЗОЛОТАЯ КОМПАСНАЯ ЗВЕЗДА у капители + 3-кольцевая ЗОЛОТАЯ АРМИЛЛЯРНАЯ СФЕРА!
    for k in range(8):
        ang = k * (math.pi / 4.0)
        rl = 0.46 if k % 2 == 0 else 0.28
        add_beam_between(
            bm,
            (0.0, 3.04, cz),
            (math.cos(ang) * rl, 3.04, cz + math.sin(ang) * rl),
            0.042 if k % 2 == 0 else 0.026, 0.028, mat_idx=9,
        )
    _add_armillary_sphere(bm, 0.0, 3.06, cz, scale=1.55, mat_gold=9, mat_glow=15, with_rays=False)
    extra_lights.append(((0.0, 3.55, cz), (0.80, 0.86, 0.98), 8.0))
    extra_lights.append(((0.0, 1.15, cz), (0.70, 0.74, 0.84), 6.0))


def _add_arma_war_memorial(bm, cz: float, extra_lights: list):
    """Железная Армада (Бастион Вулкан): СУРОВЫЙ ВОЕННЫЙ МЕМОРИАЛ БЕЗ ФОНТАНА!
    Ступенчатый базальтовый подиум (mat=19), огромный кованый адмиральский якорь (mat=11+18),
    2 перекрещённые тяжёлые бронзовые пушки (mat=18), 2 пирамиды чугунных ядер и 2 горящие железные жаровни!"""
    # 1. Мощный 3-ступенчатый восьмигранный подиум из гладкого шлифованного вулканического базальта (mat=19)
    for st_y, st_r in ((0.08, 1.44), (0.24, 1.18), (0.40, 0.92)):
        add_cylinder(bm, 0.0, st_y, cz, st_r, 0.16, segs=8, mat_idx=19, uv_scale=0.4)
        add_ring_sd(bm, 0.0, st_y + 0.076, cz, st_r - 0.02, 0.020, segs_major=16, segs_minor=6, mat_idx=11)
    # 2. Монолитный базальтовый постамент с кованой броневой обвязкой и алым гербовым щитом Армады
    add_box(bm, 0.0, 0.82, cz, 1.04, 0.72, 0.90, mat_idx=19, uv_scale=0.45)
    add_box(bm, 0.0, 1.20, cz, 1.14, 0.09, 1.00, mat_idx=11)
    add_box(bm, 0.0, 0.50, cz, 1.12, 0.08, 0.98, mat_idx=11)
    # Гербовые щиты спереди и сзади
    add_quad_sd(bm, (-0.28, 0.58, cz + 0.47), ( 0.28, 0.58, cz + 0.47), ( 0.28, 1.10, cz + 0.47), (-0.28, 1.10, cz + 0.47), 6, [(0, 1), (1, 1), (1, 0), (0, 0)])
    add_quad_sd(bm, ( 0.28, 0.58, cz - 0.47), (-0.28, 0.58, cz - 0.47), (-0.28, 1.10, cz - 0.47), ( 0.28, 1.10, cz - 0.47), 6, [(0, 1), (1, 1), (1, 0), (0, 0)])

    # 3. ОГРОМНЫЙ КОВАНЫЙ АДМИРАЛЬСКИЙ ЯКОРЬ на постаменте (лицом на площадь, в плоскости XY!)
    # Веретено якоря (y=1.24..3.12)
    add_cone(bm, 0.0, 2.18, cz, 0.11, 0.08, 1.88, segs=10, mat_idx=11)
    # Пятка (трен) внизу якоря
    add_box(bm, 0.0, 1.32, cz, 0.30, 0.16, 0.18, mat_idx=11)
    # Изогнутые кованые рога якоря с широкими треугольными лапами слева и справа!
    for sgn in (-1.0, 1.0):
        pts_arm = [
            (0.0,         1.34, cz),
            (sgn * 0.34,  1.42, cz),
            (sgn * 0.62,  1.66, cz),
            (sgn * 0.78,  2.02, cz),
        ]
        for i in range(len(pts_arm) - 1):
            add_beam_between(bm, pts_arm[i], pts_arm[i + 1], 0.105 - i * 0.014, 0.095, mat_idx=11)
        # Треугольная кованая лапа якоря (бронзово-железный наконечник!)
        add_cone(
            bm, sgn * 0.80, 2.08, cz, 0.18, 0.02, 0.34, segs=4, mat_idx=18,
            rot_y=-sgn * 0.36,
        )
    # Мощный адмиральский шток (поперечина под рымом с бронзовыми обручами)
    add_box(bm, 0.0, 2.82, cz, 1.34, 0.13, 0.14, mat_idx=4)
    for sx_b in (-0.54, -0.18, 0.18, 0.54):
        add_box(bm, sx_b, 2.82, cz, 0.07, 0.15, 0.16, mat_idx=18)
    # Большой кованый якорный рым (бронзовое кольцо на вершине y=3.26)
    add_ring_sd(bm, 0.0, 3.26, cz, 0.21, 0.042, segs_major=18, segs_minor=8, mat_idx=18, rot_x=math.pi / 2.0)

    # 4. 2 ПЕРЕКРЕЩЁННЫЕ ТЯЖЁЛЫЕ КРУГЛЫЕ БРОНЗОВЫЕ ПУШКИ на постаменте (14-сегментные литые конические стволы с золотыми поясками!)
    for sgn, z_off in ((-1.0, 0.22), (1.0, -0.22)):
        tilt = sgn * math.radians(52.0)  # угол наклона ствола от вертикали (в плоскости XY!)
        cx_c, cy_c, cz_c = sgn * 0.18, 1.82, cz + z_off
        # Основной литой конический бронзовый ствол (длина 1.58м, сужается от казённика к дулу!)
        add_cone(bm, cx_c, cy_c, cz_c, 0.125, 0.082, 1.56, segs=14, mat_idx=18, uv_scale=0.7, rot_y=tilt)
        # Раструб дула, 2 золотых усилительных кольца и казённый винград строго вдоль оси ствола (sin(tilt), cos(tilt))
        ax_x, ax_y = math.sin(tilt), math.cos(tilt)
        for off_r, rad_r, len_r, m_r in (
            (-0.82, 0.072, 0.12, 9),   # казённый винград
            (-0.62, 0.132, 0.06, 9),   # задний усилительный пояс
            ( 0.02, 0.114, 0.05, 9),   # центральный пояс
            ( 0.72, 0.108, 0.09, 18),  # раструб дула
            ( 0.78, 0.098, 0.04, 9),   # золотой ободок дула
        ):
            add_cylinder(bm, cx_c + ax_x * off_r, cy_c + ax_y * off_r, cz_c, rad_r, len_r, segs=14, mat_idx=m_r, rot_y=tilt)

    # 5. 2 ПИРАМИДЫ ЧУГУННЫХ ЯДЕР на нижней ступени (крупные и хорошо заметные спереди и сзади!)
    _add_cannonball_pyramid(bm, 0.0, 0.16, cz + 1.08, r=0.102, mat_iron=11)
    _add_cannonball_pyramid(bm, 0.0, 0.16, cz - 1.08, r=0.102, mat_iron=11)

    # 6. 2 ГОРЯЩИЕ ЖЕЛЕЗНЫЕ ЖАРОВНИ по флангам подиума с живым огнём и светом!
    for sgn in (-1.0, 1.0):
        bx = sgn * 1.06
        add_box(bm, bx, 0.30, cz, 0.34, 0.28, 0.34, mat_idx=19)
        _add_brazier_prop(bm, bx, 0.44, cz, scale=0.72, mat_iron=11, mat_flame=14, mat_gold=9)
        extra_lights.append(((bx, 1.20, cz), (1.30, 0.56, 0.18), 8.2))


def _add_mist_pirate_mast(bm, cz: float, extra_lights: list):
    """Братство Туманов (Приют Туманов): ПИРАТСКАЯ ПОРТОВАЯ ПЛОЩАДЬ БЕЗ ФОНТАНА!
    Массивная деревянная сигнальная мачта с перекрестьем реи, свисающими канатами,
    подвешенным горящим фонарём-жаровней, пиратским штандартом, бочками рома и сундуками!"""
    # 1. Дощатый восьмигранный помост из старых корабельных брусьев
    add_cylinder(bm, 0.0, 0.09, cz, 1.32, 0.18, segs=8, mat_idx=4, uv_scale=0.55)
    add_ring_sd(bm, 0.0, 0.17, cz, 1.30, 0.045, segs_major=16, segs_minor=6, mat_idx=5)
    # 2. Массивная деревянная сигнальная корабельная мачта (y=0.18..4.90) с железными бугелями!
    add_cone(bm, 0.0, 2.54, cz, 0.18, 0.10, 4.72, segs=10, mat_idx=5, uv_scale=0.6)
    for my_r in (0.75, 1.55, 2.35, 3.35, 4.20):
        add_cylinder(bm, 0.0, my_r, cz, 0.19 - my_r * 0.015, 0.08, segs=10, mat_idx=11)
    # 4 мощных деревянных кнехта-упора у основания мачты
    for k in range(4):
        ang = k * (math.pi / 2.0) + math.pi / 4.0
        ca, sa = math.cos(ang), math.sin(ang)
        add_beam_between(bm, (ca * 0.72, 0.18, cz + sa * 0.72), (ca * 0.14, 0.88, cz + sa * 0.14), 0.11, 0.11, mat_idx=5)
        add_cylinder(bm, ca * 0.92, 0.34, cz + sa * 0.92, 0.08, 0.36, segs=8, mat_idx=5)
    # 3. Дощатое «воронье гнездо» на высоте y=2.82
    add_cylinder(bm, 0.0, 2.82, cz, 0.44, 0.09, segs=10, mat_idx=4, uv_scale=0.6)
    add_ring_sd(bm, 0.0, 3.22, cz, 0.44, 0.032, segs_major=12, segs_minor=6, mat_idx=5)
    for k in range(8):
        ang = k * (math.pi / 4.0)
        add_box(bm, math.cos(ang) * 0.42, 3.02, cz + math.sin(ang) * 0.42, 0.05, 0.38, 0.05, mat_idx=4)
    # 4. Мощное перекрестье корабельной реи (y=3.55, лёгкий живой крен!)
    yard_l = (-1.52, 3.44, cz)
    yard_r = ( 1.52, 3.68, cz)
    add_beam_between(bm, yard_l, yard_r, 0.11, 0.11, mat_idx=5)
    add_box(bm, 0.0, 3.56, cz, 0.34, 0.20, 0.24, mat_idx=11)  # железный бейфут реи
    # 5. Натянутые канаты-ванты и такелаж с реи и топа мачты!
    add_beam_between(bm, (0.0, 4.72, cz), yard_l, 0.032, 0.032, mat_idx=4)
    add_beam_between(bm, (0.0, 4.72, cz), yard_r, 0.032, 0.032, mat_idx=4)
    add_beam_between(bm, (-0.98, 3.48, cz), (-0.92, 0.42, cz + 0.72), 0.028, 0.028, mat_idx=4)
    add_beam_between(bm, ( 0.98, 3.64, cz), ( 0.92, 0.42, cz - 0.72), 0.028, 0.028, mat_idx=4)
    add_beam_between(bm, (-0.98, 3.48, cz), (-0.92, 0.42, cz - 0.72), 0.028, 0.028, mat_idx=4)
    add_beam_between(bm, ( 0.98, 3.64, cz), ( 0.92, 0.42, cz + 0.72), 0.028, 0.028, mat_idx=4)
    # 6. Подвешенный на цепи ГОРЯЩИЙ ФОНАРЬ-ЖАРОВНЯ слева под реей!
    lan_x = -1.22
    add_cylinder(bm, lan_x, 2.98, cz, 0.026, 0.96, segs=6, mat_idx=11)
    add_ring_sd(bm, lan_x, 2.52, cz, 0.24, 0.028, segs_major=12, segs_minor=5, mat_idx=11)
    add_cone(bm, lan_x, 2.34, cz, 0.14, 0.24, 0.20, segs=10, mat_idx=11)
    add_cone(bm, lan_x, 2.66, cz, 0.26, 0.05, 0.18, segs=10, mat_idx=11)
    add_cone(bm, lan_x, 2.54, cz, 0.16, 0.02, 0.34, segs=8, mat_idx=14)  # живое emissive-пламя!
    extra_lights.append(((lan_x, 2.56, cz), (1.35, 0.66, 0.22), 9.5))
    # 7. БОЛЬШОЙ ПИРАТСКИЙ ШТАНДАРТ Братства Туманов справа под реей (точные UV 0..1!)
    add_quad_sd(bm, (0.20, 2.28, cz - 0.02), (1.32, 2.28, cz - 0.02), (1.32, 3.58, cz - 0.02), (0.20, 3.58, cz - 0.02), 6, [(0, 1), (1, 1), (1, 0), (0, 0)])
    add_quad_sd(bm, (1.32, 2.28, cz + 0.02), (0.20, 2.28, cz + 0.02), (0.20, 3.58, cz + 0.02), (1.32, 3.58, cz + 0.02), 6, [(0, 1), (1, 1), (1, 0), (0, 0)])
    # Малый алый вымпел на самом топе мачты
    add_quad_sd(bm, (0.04, 4.52, cz - 0.01), (0.98, 4.64, cz - 0.01), (0.98, 4.78, cz - 0.01), (0.04, 4.86, cz - 0.01), 6, [(0, 1), (1, 1), (1, 0), (0, 0)])
    add_quad_sd(bm, (0.98, 4.64, cz + 0.01), (0.04, 4.52, cz + 0.01), (0.04, 4.86, cz + 0.01), (0.98, 4.78, cz + 0.01), 6, [(0, 1), (1, 1), (1, 0), (0, 0)])
    # 8. Прислонённый корабельный штурвал у основания мачты!
    add_ring_sd(bm, 0.0, 0.68, cz + 0.34, 0.36, 0.032, segs_major=16, segs_minor=6, mat_idx=5, rot_x=math.pi / 2.0 - 0.18)
    for ks in range(8):
        ang_s = ks * (math.pi / 4.0)
        add_beam_between(bm, (0.0, 0.68, cz + 0.34), (math.cos(ang_s) * 0.48, 0.68 + math.sin(ang_s) * 0.48, cz + 0.34), 0.026, 0.026, mat_idx=5)


def _add_synd_compass_rotunda(bm, cz: float, extra_lights: list):
    """Торговая колония Синдиката (layout=1): беломраморная 4-колонная ротонда-павильон с золотым глобусом!"""
    add_cylinder(bm, 0.0, 0.12, cz, 1.32, 0.24, segs=12, mat_idx=17, uv_scale=0.38)
    add_cylinder(bm, 0.0, 0.28, cz, 1.08, 0.10, segs=12, mat_idx=17, uv_scale=0.4)
    for k in range(4):
        ang = k * (math.pi / 2.0) + math.pi / 4.0
        px, pz = math.cos(ang) * 0.86, cz + math.sin(ang) * 0.86
        add_cylinder(bm, px, 1.35, pz, 0.11, 2.06, segs=12, mat_idx=17, uv_scale=0.4)
        add_cylinder(bm, px, 2.38, pz, 0.16, 0.12, segs=10, mat_idx=9)
    add_cylinder(bm, 0.0, 2.50, cz, 1.08, 0.16, segs=12, mat_idx=17)
    add_cone(bm, 0.0, 3.02, cz, 1.12, 0.08, 0.90, segs=12, mat_idx=3)
    add_cylinder(bm, 0.0, 0.82, cz, 0.28, 0.98, segs=10, mat_idx=17)
    _add_armillary_sphere(bm, 0.0, 1.34, cz, scale=1.15, mat_gold=9, mat_glow=15, with_rays=False)
    extra_lights.append(((0.0, 1.75, cz), (0.85, 0.78, 0.50), 7.0))


def _add_mist_pirate_well(bm, cz: float):
    """Пиратская колония (layout=4): старый деревянный колодец с навесом, воротом, ведром и бочками!"""
    add_cylinder(bm, 0.0, 0.06, cz, 1.22, 0.12, segs=8, mat_idx=4, uv_scale=0.55)
    add_cylinder(bm, 0.0, 0.42, cz, 0.66, 0.66, segs=10, mat_idx=5, uv_scale=0.6)
    add_cylinder(bm, 0.0, 0.72, cz, 0.54, 0.04, segs=10, mat_idx=7)
    for sx in (-0.64, 0.64):
        add_box(bm, sx, 1.24, cz, 0.12, 2.28, 0.12, mat_idx=5)
    add_cylinder(bm, 0.0, 1.38, cz, 0.075, 1.32, segs=8, mat_idx=4, rot_y=math.pi / 2.0)
    add_cylinder(bm, 0.0, 1.08, cz, 0.02, 0.60, segs=6, mat_idx=11)
    add_cone(bm, 0.0, 0.90, cz, 0.12, 0.16, 0.24, segs=8, mat_idx=4)
    # Двускатная крыша навеса из потёртых досок
    add_box(bm, 0.0, 2.48, cz - 0.34, 1.66, 0.08, 0.82, mat_idx=4, rot_x=0.45)
    add_box(bm, 0.0, 2.48, cz + 0.34, 1.66, 0.08, 0.82, mat_idx=4, rot_x=-0.45)
    add_box(bm, 0.0, 2.66, cz, 1.72, 0.10, 0.12, mat_idx=5)


def _add_arma_arsenal_rack(bm, x: float, z: float, rot_z: float, mat_wood=4, mat_iron=11, mat_tent=12, mat_bronze=18):
    """Военный арсенальный навес Железной Армады (вместо клонированной рыночной лавки!)."""
    c, s = math.cos(rot_z), math.sin(rot_z)
    for dx in (-0.70, 0.70):
        for dz in (-0.42, 0.42):
            px = x + dx * c - dz * s
            pz = z + dx * s + dz * c
            add_box(bm, px, 0.72, pz, 0.09, 1.44, 0.09, mat_idx=mat_iron, rot_z=rot_z)
    # Подиум под ядра и стойка для бронзового ствола/мушкетов
    add_box(bm, x, 0.12, z, 1.48, 0.24, 0.82, mat_idx=mat_wood, rot_z=rot_z)
    add_box(bm, x, 1.46, z, 1.68, 0.12, 1.16, mat_idx=mat_tent, rot_z=rot_z)
    _add_cannonball_pyramid(bm, x - 0.36 * c, 0.24, z - 0.36 * s, r=0.085, mat_iron=mat_iron)
    add_cylinder(bm, x + 0.30 * c, 0.40, z + 0.30 * s, 0.08, 0.92, segs=10, mat_idx=mat_bronze, rot_y=math.pi / 2.0, rot_z=rot_z)


# ==============================================================================
# 1. ГЕНЕРАТОР 22 НОВЫХ 3D-ГОРОДОВ (+ 9 DEAD_CITY_*)
# ==============================================================================

def build_city_3d(game_dir: str, isl: IslandSpec, dead_version: bool = False) -> dict:
    style = isl.arch_style if isl.arch_style in STYLE_PALETTE else "synd"
    pal = STYLE_PALETTE[style]
    rng = random.Random(isl.seed * (7 if dead_version else 1))

    tex_names = [
        pal["ground"],                                                # 0 уникальное покрытие площади державы!
        "gr_ruins_char.tga" if dead_version else pal["stone"],        # 1 стены набережных / арки / башни (wall_trim)
        "gr_ruins_char.tga" if dead_version else pal["facade"],       # 2 главный фасад державы
        "gr_ruins_char.tga" if dead_version else pal["roof"],         # 3 крыши
        pal["wood"],                                                  # 4 дерево / двери / пирс
        pal["beam"],                                                  # 5 балки / карнизы
        pal["banner"],                                                # 6 знамя фракции
        "gr_water_fnt.tga",                                           # 7 вода фонтана / фонарь маяка
        "gr_grass.tga",                                               # 8 склоны / холмы
        "gr_gold_metal.tga",                                          # 9 золото / шпили
        pal["leaf_tex"],                                              # 10 живая листва пальм или хвоя кипариса/пинии!
        "gr_iron_dark.tga",                                           # 11 пушки / ковка / жаровни / кран / якорь
        pal["tent"],                                                  # 12 уникальные шатры / парусина державы
        "gr_sea_port.tga",                                            # 13 морская бухта за пирсом
        "gr_volcano_lava.tga",                                        # 14 живое пламя жаровен (emissive под bloom!)
        "gr_stone_white.tga",                                         # 15 светящийся циферблат / кристалл (emissive!)
        "gr_ruins_char.tga" if dead_version else pal["facade_b"],     # 16 второй вариант фасада для чередования домов!
        "gr_marble_monument.tga",                                     # 17 ГЛАДКИЙ БЕЛЫЙ МРАМОР (фонтан, обелиск, колонны)
        "gr_bronze_patina.tga",                                       # 18 ЛИТАЯ БРОНЗА С ПАТИНОЙ (чаша, пушки, декор)
        "gr_basalt_monument.tga",                                     # 19 ГЛАДКИЙ ШЛИФОВАННЫЙ БАЗАЛЬТ (мемориал Армады)
        "gr_tree_bark.tga",                                           # 20 НАСТОЯЩАЯ КОРА ДЕРЕВЬЕВ
        pal["ground_accent"],                                         # 21 второй материал площади (мраморная дорожка / песок / железо!)
    ]
    bm = bmesh.new()
    extra_lights: list[tuple[tuple[float, float, float], tuple[float, float, float], float]] = []
    emissive_mats: dict[int, tuple[int, int, int]] = {
        14: (255, 220, 128),  # горячий оранжево-золотой огонь жаровен
        15: (255, 246, 212),  # мягкий лунно-золотой циферблат часов / кристалл
    }
    layout = isl.layout_variant % 6

    # 1. 4 УНИКАЛЬНЫХ ПОКРЫТИЯ ПЛОЩАДЕЙ (0 кирпичного монотонна!) + склоны + морская бухта
    if style == "mist":
        # Братство Туманов: вся площадь — утрамбованный прибрежный песок (mat=21), а поверх него — выветренный деревянный портовый настил (mat=0)!
        add_quad_sd(bm, (-11.0, 0.0, -11.0), (11.0, 0.0, -11.0), (11.0, 0.0, 8.2), (-11.0, 0.0, 8.2), 21, [(0, 0), (7, 0), (7, 6), (0, 6)])
        # Широкий деревянный портовый променад от пирса к центру и поперечная дощатая аллея к Таверне/Верфи!
        add_quad_sd(bm, (-2.8, 0.012, -5.6), (2.8, 0.012, -5.6), (2.8, 0.012, 8.1), (-2.8, 0.012, 8.1), 0, [(0, 0), (2.5, 0), (2.5, 5.5), (0, 5.5)])
        add_quad_sd(bm, (-5.6, 0.010, -3.4), (5.6, 0.010, -3.4), (5.6, 0.010, 2.2), (-5.6, 0.010, 2.2), 0, [(0, 0), (5, 0), (5, 2.5), (0, 2.5)])
        # Краевые причальные лаги вдоль деревянного настила
        add_box(bm, -2.82, 0.03, 4.9, 0.10, 0.06, 6.1, mat_idx=5)
        add_box(bm,  2.82, 0.03, 4.9, 0.10, 0.06, 6.1, mat_idx=5)
    elif style == "synd":
        # Золотой Синдикат: тёплый резной золотисто-кремовый песчаник (mat=0) + декоративная беломраморная дорожка к Бирже (mat=21)!
        add_quad_sd(bm, (-11.0, 0.0, -11.0), (11.0, 0.0, -11.0), (11.0, 0.0, 8.2), (-11.0, 0.0, 8.2), 0, [(0, 0), (7, 0), (7, 6), (0, 6)])
        add_quad_sd(bm, (-1.50, 0.008, -5.6), (1.50, 0.008, -5.6), (1.50, 0.008, 7.6), (-1.50, 0.008, 7.6), 21, [(0, 0), (1, 0), (1, 5), (0, 5)])
        add_cylinder(bm, 0.0, 0.006, -0.35, 2.15, 0.016, segs=16, mat_idx=17, uv_scale=0.5)
    elif style == "leag":
        # Лига Маяков: венецианские бело-голубые мраморные плиты (mat=0) + светлый мраморный подиумный круг под обелиском!
        add_quad_sd(bm, (-11.0, 0.0, -11.0), (11.0, 0.0, -11.0), (11.0, 0.0, 8.2), (-11.0, 0.0, 8.2), 0, [(0, 0), (7, 0), (7, 6), (0, 6)])
        add_cylinder(bm, 0.0, 0.006, -0.35, 2.25, 0.014, segs=16, mat_idx=21, uv_scale=0.45)
        add_ring_sd(bm, 0.0, 0.014, -0.35, 2.22, 0.025, segs_major=24, segs_minor=5, mat_idx=9)
    else:
        # Железная Армада: тёмный гладкий вулканический базальт / сланцевые плиты и гравий (mat=0) + кованые железные полосы по осям!
        add_quad_sd(bm, (-11.0, 0.0, -11.0), (11.0, 0.0, -11.0), (11.0, 0.0, 8.2), (-11.0, 0.0, 8.2), 0, [(0, 0), (6, 0), (6, 5), (0, 5)])
        for sx_r in (-1.35, 1.35):
            add_quad_sd(bm, (sx_r - 0.14, 0.008, -5.6), (sx_r + 0.14, 0.008, -5.6), (sx_r + 0.14, 0.008, 7.6), (sx_r - 0.14, 0.008, 7.6), 21, [(0, 0), (0.3, 0), (0.3, 8), (0, 8)])
        add_cylinder(bm, 0.0, 0.007, -0.35, 2.10, 0.016, segs=8, mat_idx=19, uv_scale=0.5)

    # Зелёные склоны и скалы с запада, севера и востока (чтобы за домами был рельеф, а не пустота!)
    add_quad_sd(bm, (-36.0, -0.06, -36.0), (36.0, -0.06, -36.0), (36.0, -0.06, 8.5), (-36.0, -0.06, 8.5), 8, [(0, 0), (14, 0), (14, 14), (0, 14)])
    # Морская гладь гавани с юга (до самого горизонта Z=145 — без чёрной полоски в створе морских ворот!)
    add_quad_sd(bm, (-125.0, -0.35, 8.0), (125.0, -0.35, 8.0), (125.0, -0.35, 145.0), (-125.0, -0.35, 145.0), 13, [(0, 0), (36, 0), (36, 36), (0, 36)])

    # 2. 360° ЗАМКНУТЫЙ ГОРИЗОНТ: сплошные крепостные стены, фоновые кварталы и скальные холмы!
    wall_h = 3.8 if style == "arma" else 3.2
    add_box(bm, 0.0, wall_h * 0.5, -12.6, 26.0, wall_h, 1.4, mat_idx=1, uv_scale=0.35)
    add_box(bm, -12.6, wall_h * 0.5, -2.2, 1.4, wall_h, 21.5, mat_idx=1, uv_scale=0.35)
    add_box(bm,  12.6, wall_h * 0.5, -2.2, 1.4, wall_h, 21.5, mat_idx=1, uv_scale=0.35)
    for hx, hz, hr, hh in [
        (-18.5, -18.0, 9.5, 8.5), (0.0, -22.0, 12.0, 10.5), (18.5, -18.0, 9.5, 8.8),
        (-21.0, -3.0, 8.5, 7.2), (21.0, -3.0, 8.5, 7.6),
        (-19.0, 10.5, 7.0, 5.4), (19.0, 10.5, 7.0, 5.8),
    ]:
        add_cone(bm, hx, hh * 0.45, hz, hr, hr * 0.25, hh, segs=9, mat_idx=8, uv_scale=0.2)
    add_box(bm, -16.0, 0.9, 15.5, 14.0, 2.2, 2.8, mat_idx=1, uv_scale=0.3, rot_z=math.radians(24))
    add_box(bm,  16.0, 0.9, 15.5, 14.0, 2.2, 2.8, mat_idx=1, uv_scale=0.3, rot_z=math.radians(-24))

    # 3. 4 КАРДИНАЛЬНО РАЗНЫХ ЦЕНТРА СТОЛИЦ + РАЗНООБРАЗИЕ ВСЕХ 18 КОЛОНИЙ (cz_fnt=-0.35, безопасный center_obs_r!)
    cz_fnt = -0.35
    center_obs_r = 1.46
    center_kind = "market"
    if style == "synd":
        if layout in (0, 2, 4):
            center_kind = "synd_fountain"
        elif layout == 1:
            center_kind = "synd_rotunda"
        else:
            center_kind = "market"
    elif style == "leag":
        if layout in (0, 1, 2, 4):
            center_kind = "leag_obelisk"
        else:
            center_kind = "market"
    elif style == "arma":
        if layout in (0, 1, 2, 4):
            center_kind = "arma_memorial"
        else:
            center_kind = "market"
    else:  # mist
        if layout in (0, 1, 2):
            center_kind = "mist_mast"
        elif layout == 4:
            center_kind = "mist_well"
        else:
            center_kind = "market"

    if center_kind == "synd_fountain":
        _add_synd_marble_fountain(bm, cz_fnt, extra_lights)
        center_obs_r = 1.44
    elif center_kind == "synd_rotunda":
        _add_synd_compass_rotunda(bm, cz_fnt, extra_lights)
        center_obs_r = 1.44
    elif center_kind == "leag_obelisk":
        _add_leag_obelisk_monument(bm, cz_fnt, extra_lights)
        center_obs_r = 1.46
    elif center_kind == "arma_memorial":
        _add_arma_war_memorial(bm, cz_fnt, extra_lights)
        center_obs_r = 1.50
    elif center_kind == "mist_mast":
        _add_mist_pirate_mast(bm, cz_fnt, extra_lights)
        center_obs_r = 1.46
    elif center_kind == "mist_well":
        _add_mist_pirate_well(bm, cz_fnt)
        center_obs_r = 1.40
    else:
        # Оживлённый рыночный остров для малых портов (с 2-сторонним штандартом с правильными UV!)
        add_market_stall(bm, -0.82, cz_fnt, rot_z=0.18, mat_wood=4, mat_beam=5, mat_tent=12)
        add_market_stall(bm,  0.82, cz_fnt, rot_z=-0.18, mat_wood=4, mat_beam=5, mat_tent=12)
        add_cylinder(bm, 0.0, 1.75, cz_fnt, 0.07, 3.5, segs=8, mat_idx=5)
        add_box(bm, 0.0, 3.42, cz_fnt, 0.96, 0.06, 0.06, mat_idx=9)
        add_quad_sd(bm, (-0.44, 2.38, cz_fnt - 0.02), ( 0.44, 2.38, cz_fnt - 0.02), ( 0.44, 3.38, cz_fnt - 0.02), (-0.44, 3.38, cz_fnt - 0.02), 6, [(0, 1), (1, 1), (1, 0), (0, 0)])
        add_quad_sd(bm, ( 0.44, 2.38, cz_fnt + 0.02), (-0.44, 2.38, cz_fnt + 0.02), (-0.44, 3.38, cz_fnt + 0.02), ( 0.44, 3.38, cz_fnt + 0.02), 6, [(0, 1), (1, 1), (1, 0), (0, 0)])
        center_obs_r = 1.72

    # 4. ГЛАВНЫЕ ЗДАНИЯ ГОРОДА (чередуем mat_facade 2 и 16 + уникальный mat_trim по державе!)
    b_trim = 17 if style in ("synd", "leag") else (19 if style == "arma" else 5)
    f_alt = lambda idx_b: 2 if ((idx_b + isl.seed) % 2 == 0) else 16
    th_h = 3.55 if style in ("synd", "leag") else (3.85 if style == "arma" else 3.35)
    add_detailed_building(
        bm, 0.0, -7.8, 6.8, th_h, 4.0, roof_h=1.55,
        mat_facade=2, mat_trim=b_trim,
        with_portico=True, with_balcony=True, with_banner=True,
        with_dome=(style in ("synd", "leag")), ruined=dead_version,
    )
    leag_l_low = (style == "leag" and not dead_version and layout % 2 == 0)
    leag_r_low = (style == "leag" and not dead_version and layout % 2 == 1)
    add_detailed_building(bm, -7.0, -8.2, 4.2, 2.05 if leag_l_low else 2.7, 3.4, roof_h=0.75 if leag_l_low else 1.2, mat_facade=f_alt(1), mat_trim=b_trim, ruined=dead_version)
    add_detailed_building(bm,  7.0, -8.2, 4.2, 2.05 if leag_r_low else 2.7, 3.4, roof_h=0.75 if leag_r_low else 1.2, mat_facade=f_alt(2), mat_trim=b_trim, ruined=dead_version)

    # Запад: Таверна (северо-запад) + Магазин (юго-запад)
    tavern_door = add_detailed_building(bm, -7.6, -2.6, 4.0, 2.45, 4.4, roof_h=1.15, mat_facade=f_alt(3), mat_trim=b_trim, with_banner=True, ruined=dead_version)
    store_door = add_detailed_building(bm, -7.6,  3.2, 4.0, 2.65, 4.4, roof_h=1.20, mat_facade=f_alt(4), mat_trim=b_trim, ruined=dead_version)
    # Восток: Верфь (северо-восток) + Торговый склад (юго-восток)
    shipyard_door = add_detailed_building(bm,  7.6, -2.6, 4.0, 2.55, 4.4, roof_h=1.15, mat_facade=f_alt(5), mat_trim=b_trim, ruined=dead_version)
    add_detailed_building(bm,  7.6,  3.2, 4.0, 2.35, 4.4, roof_h=1.10, mat_facade=f_alt(6), mat_trim=b_trim, with_banner=True, ruined=dead_version)

    # 5. НАБЕРЕЖНАЯ, МОРСКИЕ ВОРОТА (с уникальной отделкой 4 держав — 0 кирпичного монотонна!), МАЯК, ПУШКИ, ПИРС!
    parapet_mat = 1
    gate_mat = 17 if style == "leag" else (19 if style == "arma" else 1)
    add_box(bm, -5.6, 0.48, 7.6, 7.6, 0.96, 0.80, mat_idx=parapet_mat, uv_scale=0.38)
    add_box(bm,  5.6, 0.48, 7.6, 7.6, 0.96, 0.80, mat_idx=parapet_mat, uv_scale=0.38)
    # Парапетная плита-накрывка контрастного материала сверху (гладкий мрамор / железо / брус!)
    cap_mat = 17 if style in ("synd", "leag") else (11 if style == "arma" else 5)
    add_box(bm, -5.6, 0.98, 7.6, 7.72, 0.08, 0.92, mat_idx=cap_mat, uv_scale=0.45)
    add_box(bm,  5.6, 0.98, 7.6, 7.72, 0.08, 0.92, mat_idx=cap_mat, uv_scale=0.45)
    # Арка морских ворот (проход на пирс X=0, Z=7.6)
    add_box(bm, -1.75, 1.50, 7.6, 0.95, 3.0, 1.25, mat_idx=gate_mat, uv_scale=0.38)
    add_box(bm,  1.75, 1.50, 7.6, 0.95, 3.0, 1.25, mat_idx=gate_mat, uv_scale=0.38)
    add_box(bm,  0.00, 2.85, 7.6, 4.60, 0.72, 1.35, mat_idx=parapet_mat, uv_scale=0.38)
    # Контрастные угловые пилястры/кованые пояса на столбах морских ворот
    for sx_g in (-1.75, 1.75):
        if style == "arma":
            for hy_g in (0.65, 1.65, 2.45):
                add_box(bm, sx_g, hy_g, 7.6, 1.03, 0.14, 1.33, mat_idx=11)
        elif style in ("synd", "leag"):
            add_cylinder(bm, sx_g - 0.44, 1.48, 7.02, 0.11, 2.94, segs=12, mat_idx=17)
            add_cylinder(bm, sx_g + 0.44, 1.48, 7.02, 0.11, 2.94, segs=12, mat_idx=17)
        else:
            # Братство Туманов: деревянные свайные укосины на морских воротах
            add_beam_between(bm, (sx_g, 0.2, 7.05), (sx_g * 0.65, 2.55, 7.05), 0.14, 0.14, mat_idx=5)
    if not dead_version:
        # Высокий флагшток и 2-сторонний штандарт державы с точными UV (0,0)..(1,1) — эмблема строго по центру, без «квадрата с крестом»!
        add_cylinder(bm, 0.0, 4.05, 7.6, 0.05, 1.75, segs=8, mat_idx=9)
        add_box(bm, 0.0, 4.78, 7.6, 1.18, 0.06, 0.06, mat_idx=9)
        add_quad_sd(bm, (-0.54, 3.42, 7.56), ( 0.54, 3.42, 7.56), ( 0.54, 4.74, 7.56), (-0.54, 4.74, 7.56), 6, [(0, 1), (1, 1), (1, 0), (0, 0)])
        add_quad_sd(bm, ( 0.54, 3.42, 7.64), (-0.54, 3.42, 7.64), (-0.54, 4.74, 7.64), ( 0.54, 4.74, 7.64), 6, [(0, 1), (1, 1), (1, 0), (0, 0)])
        # Уникальные архитектурные доминанты 4 держав (чтобы города 4 фракций мгновенно отличались с первого взгляда!)
        if style == "synd":
            # Золотой Синдикат: триумфальный каменный фронтон с золотым карнизом и 2 золотыми армиллярными сферами-фонарями на тумбах!
            add_box(bm, 0.0, 3.24, 7.6, 4.84, 0.14, 1.48, mat_idx=9)
            add_box(bm, 0.0, 3.38, 7.6, 2.40, 0.18, 1.24, mat_idx=1, uv_scale=0.5)
            for sx_ar in (-1.75, 1.75):
                add_box(bm, sx_ar, 3.46, 7.6, 0.64, 0.34, 0.64, mat_idx=1, uv_scale=0.6)
                add_box(bm, sx_ar, 3.66, 7.6, 0.72, 0.08, 0.72, mat_idx=9)
                add_ring_sd(bm, sx_ar, 4.02, 7.6, 0.28, 0.030, segs_major=16, segs_minor=6, mat_idx=9, rot_x=math.pi / 2.0)
                add_ring_sd(bm, sx_ar, 4.02, 7.6, 0.28, 0.030, segs_major=16, segs_minor=6, mat_idx=9, rot_y=math.pi / 2.0)
                add_cylinder(bm, sx_ar, 4.02, 7.6, 0.11, 0.14, segs=10, mat_idx=15)  # светящееся ядро маяка-арки
                extra_lights.append(((sx_ar, 4.05, 7.4), (0.85, 0.74, 0.44), 6.5))
        elif style == "leag":
            # Лига Маяков: башня-обсерватория с балкончиком на y=3.55 и ВЕРТИКАЛЬНЫМ светящимся циферблатом часов на y=4.95 (идеально в кадре прямо с площади!)
            clock_x = -8.4 if layout % 2 == 0 else 8.4
            clock_z = -9.0
            side_sign = 1.0 if clock_x < 0 else -1.0  # направление к центру площади по X
            # Ствол башни прямо от земли (y=0..6.20) + угловые пилястры + золотой карниз
            add_box(bm, clock_x, 3.10, clock_z, 2.35, 6.20, 2.35, mat_idx=1, uv_scale=0.38)
            for sx_t in (-1.18, 1.18):
                for sz_t in (-1.18, 1.18):
                    add_cylinder(bm, clock_x + sx_t, 3.10, clock_z + sz_t, 0.16, 6.25, segs=8, mat_idx=1, uv_scale=0.4)
            add_box(bm, clock_x, 6.24, clock_z, 2.68, 0.18, 2.68, mat_idx=9, uv_scale=0.5)
            # Балкончик обсерватории на высоте y=3.55 (сразу над флигелем — отлично виден с площади!)
            bal_y = 3.55
            add_box(bm, clock_x, bal_y, clock_z, 3.30, 0.16, 3.30, mat_idx=1, uv_scale=0.45)
            for sx_k in (-1.10, 1.10):
                add_beam_between(bm, (clock_x + sx_k, bal_y - 0.58, clock_z + 1.16), (clock_x + sx_k, bal_y - 0.06, clock_z + 1.56), 0.16, 0.16, mat_idx=1)
                add_beam_between(bm, (clock_x + sx_k, bal_y - 0.58, clock_z - 1.16), (clock_x + sx_k, bal_y - 0.06, clock_z - 1.56), 0.16, 0.16, mat_idx=1)
            rail_y = bal_y + 0.44
            add_box(bm, clock_x, rail_y, clock_z + 1.58, 3.28, 0.08, 0.10, mat_idx=9)
            add_box(bm, clock_x, rail_y, clock_z - 1.58, 3.28, 0.08, 0.10, mat_idx=9)
            add_box(bm, clock_x - 1.58, rail_y, clock_z, 0.10, 0.08, 3.28, mat_idx=9)
            add_box(bm, clock_x + 1.58, rail_y, clock_z, 0.10, 0.08, 3.28, mat_idx=9)
            for off_b in (-1.56, -1.04, -0.52, 0.0, 0.52, 1.04, 1.56):
                add_cylinder(bm, clock_x + off_b, bal_y + 0.24, clock_z + 1.58, 0.036, 0.40, segs=6, mat_idx=1)
                add_cylinder(bm, clock_x + 1.58 * side_sign, bal_y + 0.24, clock_z + off_b, 0.036, 0.40, segs=6, mat_idx=1)
            # Латунный телескоп на краю балкона
            tel_x, tel_z = clock_x + 0.95 * side_sign, clock_z + 1.28
            add_cylinder(bm, tel_x, bal_y + 0.32, tel_z, 0.035, 0.50, segs=6, mat_idx=11)
            add_beam_between(bm, (tel_x - 0.10 * side_sign, bal_y + 0.44, tel_z - 0.18), (tel_x + 0.26 * side_sign, bal_y + 0.80, tel_z + 0.42), 0.09, 0.09, mat_idx=9)
            # ВЕРТИКАЛЬНЫЙ СВЕТЯЩИЙСЯ ЦИФЕРБЛАТ ЧАСОВ ЛИЦОМ НА ПЛОЩАДЬ (+Z) на высоте y=4.95 (чётко в кадре!)
            cf_y = 4.95
            cf_z = clock_z + 1.22
            add_cylinder(bm, clock_x, cf_y, cf_z, 0.88, 0.10, segs=20, mat_idx=11, rot_x=math.pi / 2.0)
            add_cylinder(bm, clock_x, cf_y, cf_z + 0.04, 0.80, 0.06, segs=20, mat_idx=15, rot_x=math.pi / 2.0)
            add_ring_sd(bm, clock_x, cf_y, cf_z + 0.07, 0.82, 0.075, segs_major=24, segs_minor=8, mat_idx=9, rot_x=math.pi / 2.0)
            for h_i in range(12):
                ha = h_i * (2.0 * math.pi / 12.0)
                r_tick = 0.66
                tx_c = clock_x + math.sin(ha) * r_tick
                ty_c = cf_y + math.cos(ha) * r_tick
                is_q = (h_i % 3 == 0)
                add_box(bm, tx_c, ty_c, cf_z + 0.09, 0.068 if is_q else 0.040, 0.135 if is_q else 0.085, 0.04, mat_idx=9, rot_y=ha)
            add_beam_between(bm, (clock_x, cf_y, cf_z + 0.115), (clock_x - 0.39, cf_y + 0.25, cf_z + 0.115), 0.068, 0.04, mat_idx=11)
            add_beam_between(bm, (clock_x, cf_y, cf_z + 0.125), (clock_x + 0.52, cf_y + 0.35, cf_z + 0.125), 0.050, 0.04, mat_idx=11)
            add_cylinder(bm, clock_x, cf_y, cf_z + 0.13, 0.078, 0.06, segs=10, mat_idx=9, rot_x=math.pi / 2.0)
            # Боковой циферблат к центру площади (rot_y=pi/2)
            cf_x2 = clock_x + 1.22 * side_sign
            add_cylinder(bm, cf_x2, cf_y, clock_z, 0.72, 0.08, segs=18, mat_idx=15, rot_y=math.pi / 2.0)
            add_ring_sd(bm, cf_x2 + 0.03 * side_sign, cf_y, clock_z, 0.74, 0.06, segs_major=20, segs_minor=6, mat_idx=9, rot_y=math.pi / 2.0)
            add_beam_between(bm, (cf_x2 + 0.07 * side_sign, cf_y, clock_z), (cf_x2 + 0.07 * side_sign, cf_y + 0.24, clock_z - 0.34), 0.04, 0.055, mat_idx=11)
            add_beam_between(bm, (cf_x2 + 0.08 * side_sign, cf_y, clock_z), (cf_x2 + 0.08 * side_sign, cf_y + 0.34, clock_z + 0.44), 0.04, 0.045, mat_idx=11)
            # 8-гранный сланцевый шпиль с золотым шаром и флюгером
            add_cone(bm, clock_x, 7.45, clock_z, 1.56, 0.05, 2.40, segs=8, mat_idx=3)
            add_cylinder(bm, clock_x, 8.72, clock_z, 0.16, 0.22, segs=10, mat_idx=9)
            add_cone(bm, clock_x, 9.25, clock_z, 0.06, 0.01, 0.90, segs=8, mat_idx=9)
            extra_lights.append(((clock_x, cf_y, cf_z + 0.85), (0.88, 0.80, 0.58), 7.5))
            extra_lights.append(((clock_x, bal_y + 0.65, clock_z + 1.85), (0.65, 0.60, 0.46), 6.0))
        elif style == "arma":
            # Железная Армада: суровые каменные мерлоны с навершиями + НАСТОЯЩИЙ портовый кран с наклонной стрелой, подкосом, канатом и грузом + угловые железные жаровни!
            for mx in (-8.2, -6.8, -5.4, -3.6, 3.6, 5.4, 6.8, 8.2):
                add_box(bm, mx, 1.14, 7.6, 0.58, 0.40, 0.86, mat_idx=1, uv_scale=0.6)
                add_box(bm, mx, 1.37, 7.6, 0.66, 0.08, 0.94, mat_idx=11, uv_scale=0.6)
            # Угловые железные жаровни с живым огнём на верхушке перемычки арки ворот (y=3.21) и бастионах набережной!
            arma_braziers = [
                (-1.85, 3.21, 7.60, 0.85),
                ( 1.85, 3.21, 7.60, 0.85),
                (-8.20, 1.41, 7.60, 0.82),
                ( 8.20, 1.41, 7.60, 0.82),
            ]
            for bx_a, by_a, bz_a, bs_a in arma_braziers:
                _add_brazier_prop(bm, bx_a, by_a, bz_a, scale=bs_a, mat_iron=11, mat_flame=14, mat_gold=9)
                extra_lights.append(((bx_a, by_a + 0.95 * bs_a, bz_a), (1.15, 0.52, 0.18), 8.5))
            # НАСТОЯЩИЙ ПОРТОВЫЙ КРАН АРМАДЫ у набережной (стрела развёрнута в гавань и к центру пирса — отлично читается с площади и пирса!)
            crane_x = -5.6 if layout % 2 == 0 else 5.6
            crane_z = 8.45
            inward = 1.0 if crane_x < 0 else -1.0
            # Каменный цоколь + железная поворотная платформа + двойная клёпаная мачта до y=5.55
            add_box(bm, crane_x, 0.50, crane_z, 1.45, 1.00, 1.45, mat_idx=1, uv_scale=0.5)
            add_cylinder(bm, crane_x, 1.08, crane_z, 0.62, 0.18, segs=12, mat_idx=11)
            add_box(bm, crane_x - 0.18, 3.30, crane_z, 0.20, 4.50, 0.28, mat_idx=5)
            add_box(bm, crane_x + 0.18, 3.30, crane_z, 0.20, 4.50, 0.28, mat_idx=5)
            for cy_r in (1.9, 2.9, 3.9, 4.9, 5.45):
                add_box(bm, crane_x, cy_r, crane_z, 0.56, 0.14, 0.34, mat_idx=11)
            # Барабан лебёдки сбоку мачты + боковая шестерня
            add_cylinder(bm, crane_x, 1.95, crane_z - 0.22, 0.24, 0.72, segs=12, mat_idx=4, rot_y=math.pi / 2.0)
            add_cylinder(bm, crane_x + 0.42 * inward, 1.95, crane_z - 0.22, 0.34, 0.06, segs=12, mat_idx=11, rot_y=math.pi / 2.0)
            # Наклонная двойная стрела (уходит вперёд и чуть к центру бухты под углом вверх!)
            boom_p0 = (crane_x, 2.25, crane_z + 0.14)
            boom_tip = (crane_x + 1.55 * inward, 5.65, crane_z + 3.45)
            boom_mid = ((boom_p0[0] + boom_tip[0]) * 0.52, (boom_p0[1] + boom_tip[1]) * 0.52, (boom_p0[2] + boom_tip[2]) * 0.52)
            add_beam_between(bm, (boom_p0[0] - 0.14, boom_p0[1], boom_p0[2]), (boom_tip[0] - 0.08, boom_tip[1], boom_tip[2]), 0.15, 0.18, mat_idx=11)
            add_beam_between(bm, (boom_p0[0] + 0.14, boom_p0[1], boom_p0[2]), (boom_tip[0] + 0.08, boom_tip[1], boom_tip[2]), 0.15, 0.18, mat_idx=11)
            # Диагональный упорный подкос снизу мачты к середине стрелы + верхний железный вант от вершины мачты к концу стрелы!
            add_beam_between(bm, (crane_x, 1.25, crane_z + 0.22), boom_mid, 0.16, 0.16, mat_idx=5)
            add_beam_between(bm, (crane_x, 5.45, crane_z), boom_tip, 0.075, 0.075, mat_idx=11)
            # Задняя оттяжка к каменному противовесу на парапете
            add_box(bm, crane_x - 0.45 * inward, 1.12, crane_z - 0.85, 0.92, 0.72, 0.72, mat_idx=1, uv_scale=0.6)
            add_beam_between(bm, (crane_x, 5.45, crane_z), (crane_x - 0.45 * inward, 1.45, crane_z - 0.85), 0.07, 0.07, mat_idx=11)
            # Шкив-блок на вершине стрелы + железный канат вниз + крюк
            add_cylinder(bm, boom_tip[0], boom_tip[1] - 0.06, boom_tip[2], 0.22, 0.12, segs=12, mat_idx=11, rot_y=math.pi / 2.0)
            cargo_top_y = 2.68
            rope_len = boom_tip[1] - 0.12 - cargo_top_y
            add_cylinder(bm, boom_tip[0], cargo_top_y + rope_len * 0.5, boom_tip[2], 0.042, rope_len, segs=8, mat_idx=11)
            add_ring_sd(bm, boom_tip[0], cargo_top_y - 0.04, boom_tip[2], 0.11, 0.03, segs_major=10, segs_minor=6, mat_idx=11, rot_x=math.pi / 2.0)
            # Подвешенный деревянный ящик/груз с железной обвязкой и 4 наклонными стропами к крюку!
            box_cy = cargo_top_y - 0.88
            add_box(bm, boom_tip[0], box_cy, boom_tip[2], 0.96, 0.88, 0.96, mat_idx=4, uv_scale=0.7)
            for by_b in (box_cy - 0.36, box_cy + 0.36):
                add_box(bm, boom_tip[0], by_b, boom_tip[2], 1.02, 0.09, 1.02, mat_idx=11)
            for sx_c in (-0.44, 0.44):
                for sz_c in (-0.44, 0.44):
                    add_beam_between(bm, (boom_tip[0] + sx_c, box_cy + 0.42, boom_tip[2] + sz_c), (boom_tip[0], cargo_top_y - 0.04, boom_tip[2]), 0.036, 0.036, mat_idx=11)
        elif style == "mist":
            # Братство Туманов: деревянные дозорные вышки с X-раскосами, перилами, приставной лестницей и пылающими жаровнями со светом!
            for wx in (-6.8, 6.8):
                wz = 7.6
                plat_y = 3.85
                rail_y = 4.68
                hw = 0.66  # полуширина опоры
                # 4 мощных опорных столба от земли до верха перил (y=0.0..4.78)
                for sx_w in (-hw, hw):
                    for sz_w in (-hw, hw):
                        add_box(bm, wx + sx_w, 2.39, wz + sz_w, 0.16, 4.78, 0.16, mat_idx=5)
                # Двухъярусные X-раскосы между столбами по всем 4 граням вышки!
                for y0_x, y1_x in ((0.45, 2.05), (2.05, plat_y - 0.08)):
                    # Северная и южная грани (постоянный Z)
                    for sz_w in (-hw, hw):
                        add_beam_between(bm, (wx - hw, y0_x, wz + sz_w), (wx + hw, y1_x, wz + sz_w), 0.09, 0.09, mat_idx=5)
                        add_beam_between(bm, (wx + hw, y0_x, wz + sz_w), (wx - hw, y1_x, wz + sz_w), 0.09, 0.09, mat_idx=5)
                    # Западная и восточная грани (постоянный X)
                    for sx_w in (-hw, hw):
                        add_beam_between(bm, (wx + sx_w, y0_x, wz - hw), (wx + sx_w, y1_x, wz + hw), 0.09, 0.09, mat_idx=5)
                        add_beam_between(bm, (wx + sx_w, y0_x, wz + hw), (wx + sx_w, y1_x, wz - hw), 0.09, 0.09, mat_idx=5)
                # Поперечные обвязочные балки + дощатый настил площадки (1.76 x 0.16 x 1.76)
                add_box(bm, wx, plat_y - 0.14, wz - hw, 1.66, 0.14, 0.14, mat_idx=5)
                add_box(bm, wx, plat_y - 0.14, wz + hw, 1.66, 0.14, 0.14, mat_idx=5)
                add_box(bm, wx, plat_y, wz, 1.78, 0.16, 1.78, mat_idx=4, uv_scale=0.65)
                # Перила по периметру площадки (верхний поручень + средний пояс + балясины; спереди со стороны площади проём под лестницу!)
                r_off = 0.80
                for py_r in (plat_y + 0.44, rail_y):
                    add_box(bm, wx, py_r, wz + r_off, 1.72, 0.08, 0.09, mat_idx=5)          # южная (море)
                    add_box(bm, wx - r_off, py_r, wz, 0.09, 0.08, 1.72, mat_idx=5)          # западная
                    add_box(bm, wx + r_off, py_r, wz, 0.09, 0.08, 1.72, mat_idx=5)          # восточная
                    # Северная сторона с проёмом в центре (x in [-0.36..0.36]) для выхода с приставной лестницы
                    add_box(bm, wx - 0.60, py_r, wz - r_off, 0.52, 0.08, 0.09, mat_idx=5)
                    add_box(bm, wx + 0.60, py_r, wz - r_off, 0.52, 0.08, 0.09, mat_idx=5)
                for b_off in (-0.42, 0.0, 0.42):
                    add_box(bm, wx + b_off, plat_y + 0.44, wz + r_off, 0.06, 0.78, 0.06, mat_idx=4)
                    add_box(bm, wx - r_off, plat_y + 0.44, wz + b_off, 0.06, 0.78, 0.06, mat_idx=4)
                    add_box(bm, wx + r_off, plat_y + 0.44, wz + b_off, 0.06, 0.78, 0.06, mat_idx=4)
                # Приставная деревянная лестница с северной стороны (со стороны площади — прекрасно видна, вне walkmesh!)
                lad_z_bot = wz - 1.78   # z = 5.82 (у брусчатки)
                lad_z_top = wz - 0.84   # z = 6.76 (у края площадки)
                for lx_s in (-0.26, 0.26):
                    add_beam_between(bm, (wx + lx_s, 0.02, lad_z_bot), (wx + lx_s, plat_y + 0.36, lad_z_top), 0.075, 0.09, mat_idx=4)
                n_rungs = 11
                for ri in range(n_rungs):
                    t_r = (ri + 0.6) / float(n_rungs)
                    ry_r = 0.04 + t_r * (plat_y + 0.04)
                    rz_r = lad_z_bot + t_r * (lad_z_top - lad_z_bot)
                    add_box(bm, wx, ry_r, rz_r, 0.56, 0.055, 0.07, mat_idx=5)
                # Кованая маячная жаровня в центре площадки с ярким emissive-пламенем!
                _add_brazier_prop(bm, wx, plat_y + 0.08, wz, scale=1.18, mat_iron=11, mat_flame=14, mat_gold=9)
                # Реальные точечные источники тёплого оранжевого света: в жаровне + отражённый свет на набережную и вышку!
                extra_lights.append(((wx, plat_y + 1.05, wz), (1.35, 0.64, 0.20), 11.5))
                extra_lights.append(((wx, 2.15, wz - 1.35), (0.85, 0.42, 0.14), 8.5))
    # Деревянный пирс в бухту + кнехты (а 4 пушки, бочки, ящики, фонари, скалы и AAA-корабль добавляются ниже из CC0 Poly Haven!)
    add_box(bm, 0.0, -0.06, 11.4, 3.4, 0.24, 6.8, mat_idx=4, uv_scale=0.55)
    for pz in (9.2, 11.4, 13.6):
        add_cylinder(bm, -1.55, 0.22, pz, 0.14, 0.55, segs=6, mat_idx=5)
        add_cylinder(bm,  1.55, 0.22, pz, 0.14, 0.55, segs=6, mat_idx=5)

    # Высокий МАЯК и угловые башни-бастионы (разный силуэт у разных стилей!)
    lh_x = 9.4 if layout % 2 == 0 else -9.4
    lh_h = 8.4 if style == "leag" else 7.2
    add_cylinder(bm, lh_x, lh_h * 0.5, 8.2, 1.35, lh_h, segs=12, mat_idx=1, uv_scale=0.4)
    add_cylinder(bm, lh_x, lh_h + 0.45, 8.2, 1.02, 0.90, segs=12, mat_idx=7)
    add_cone(bm, lh_x, lh_h + 1.55, 8.2, 1.18, 0.06, 1.35, segs=12, mat_idx=9 if not dead_version else 1)

    for bx, bz in [(-10.2, -10.2), (10.2, -10.2), (-lh_x, 8.2)]:
        # В городах Лиги Маяков на северном углу вместо круглой башни стоит монументальная башня-обсерватория с часами!
        if style == "leag" and not dead_version and bz < 0:
            obs_side = -1 if layout % 2 == 0 else 1
            if bx * obs_side > 0:
                continue
        bh = 5.6 if style == "arma" else 4.8
        add_cylinder(bm, bx, bh * 0.5, bz, 1.55, bh, segs=10, mat_idx=1, uv_scale=0.4)
        if not dead_version:
            add_cone(bm, bx, bh + 0.75, bz, 1.72, 0.10, 1.5, segs=10, mat_idx=3)

    # 6. ЖИВЫЕ ДЕТАЛИ: уникальные деревья 4 держав (пальмы / кипарисы / пинии с корой!), нешаблонные шатры/арсеналы и фонари!
    tree_style = "cypress" if style == "leag" else ("pine" if style == "arma" else "palm")
    for tx, tz in [(-4.7, -5.4), (4.7, -5.4), (-5.2, 6.2), (5.2, 6.2)]:
        add_tree(bm, tx, tz, h=rng.uniform(2.6, 3.3), mat_trunk=20, mat_leaf=10, style=tree_style)
    if center_kind != "market":
        if style == "arma":
            # В Бастионе Вулкан вместо 2 одинаковых рыночных лавок — арсенальная оружейная стойка с ядрами слева и походный шатёр интенданта справа!
            _add_arma_arsenal_rack(bm, -4.6, 5.2, rot_z=0.35, mat_wood=4, mat_iron=11, mat_tent=12, mat_bronze=18)
            add_market_stall(bm, 4.6, 5.1, rot_z=-0.52, mat_wood=4, mat_beam=11, mat_tent=12)
        elif style == "mist":
            # В Приюте Туманов: парусиновые шатры контрабандистов с разным разворотом и бочками рома вокруг мачты!
            add_market_stall(bm, -4.7, 5.1, rot_z=0.55, mat_wood=4, mat_beam=5, mat_tent=12)
            add_market_stall(bm,  4.5, 4.9, rot_z=-0.28, mat_wood=4, mat_beam=5, mat_tent=12)
        else:
            add_market_stall(bm, -4.6, 5.2, rot_z=0.40, mat_wood=4, mat_beam=5, mat_tent=12)
            add_market_stall(bm,  4.6, 5.2, rot_z=-0.40, mat_wood=4, mat_beam=5, mat_tent=12)

    lamp_base_mat = 17 if style in ("synd", "leag") else (19 if style == "arma" else 5)
    for lx, lz in [(-3.3, -3.3), (3.3, -3.3), (-3.3, 3.3), (3.3, 3.3)]:
        add_cylinder(bm, lx, 0.12, lz, 0.14, 0.24, segs=8, mat_idx=lamp_base_mat)
        add_cylinder(bm, lx, 1.05, lz, 0.055, 1.75, segs=8, mat_idx=11)

    lights = [
        ((-3.3, 2.1, -3.3), (0.55, 0.44, 0.28), 6.0),
        (( 3.3, 2.1, -3.3), (0.55, 0.44, 0.28), 6.0),
        ((-3.3, 2.1,  3.3), (0.55, 0.44, 0.28), 6.0),
        (( 3.3, 2.1,  3.3), (0.55, 0.44, 0.28), 6.0),
    ] + extra_lights
    amb = pal["ambient"] if not dead_version else (0.28, 0.24, 0.22)
    scol = pal["sun_col"] if not dead_version else (0.45, 0.36, 0.30)
    tris = bmesh_to_cff_tris(
        bm,
        tex_names,
        lights=lights,
        ambient=amb,
        sun_dir=(0.46, 0.78, -0.42),
        sun_col=scol,
        emissive_mats=emissive_mats,
    )
    bm.free()

    # 7. ХУДОЖЕСТВЕННЫЕ CC0 3D-ПРОПСЫ POLY HAVEN В ГОРОДЕ (0 коробок!):
    from blender_cc0_props import stamp_prop
    # 4 настоящие 3D-пушки с колёсами и ядрами на набережной
    for cx in (-4.4, -2.9, 2.9, 4.4):
        stamp_prop(tris, "cannon", cx, 0.96, 7.6, scale=0.68, rot_y=0.0, ambient=amb, sun_col=scol)
    # Резные бочки, ящики и сундук с грузом по бокам площади и на пирсе (+ пиратские бочки рома и сундуки у мачты Братства!)
    for bx, bz in ((-4.6, 0.35), (-4.2, 0.85), (4.6, 0.35), (4.2, 0.85), (-1.1, 10.4), (1.1, 11.8)):
        stamp_prop(tris, "barrel", bx, 0.0, bz, scale=0.62, rot_y=bx + bz, ambient=amb, sun_col=scol)
    for kx, kz, kr in ((-4.8, 0.95, 0.3), (4.8, 0.95, -0.4), (1.1, 10.6, 0.2)):
        stamp_prop(tris, "crate", kx, 0.0, kz, scale=0.52, rot_y=kr, ambient=amb, sun_col=scol)
    stamp_prop(tris, "chest", -4.4, 0.0, -0.35, scale=0.46, rot_y=0.9, ambient=amb, sun_col=scol)
    if center_kind == "mist_mast":
        # Штабеля бочек рома и пиратских сундуков вокруг сигнальной мачты Приюта Туманов (строго внутри помоста r<=1.25!)
        for bx_m, bz_m, bsc_m in ((-0.78, cz_fnt + 0.56, 0.56), (-0.42, cz_fnt + 0.86, 0.50), (0.72, cz_fnt + 0.62, 0.54), (0.64, cz_fnt - 0.68, 0.56)):
            stamp_prop(tris, "barrel", bx_m, 0.18, bz_m, scale=bsc_m, rot_y=bx_m * 2.1, ambient=amb, sun_col=scol)
        stamp_prop(tris, "chest", -0.68, 0.18, cz_fnt - 0.56, scale=0.44, rot_y=0.65, ambient=amb, sun_col=scol)
        stamp_prop(tris, "crate",  0.84, 0.18, cz_fnt + 0.12, scale=0.46, rot_y=-0.35, ambient=amb, sun_col=scol)
    # 4 резных деревянных фонаря Poly Haven на уличных столбах
    for lx, lz in [(-3.3, -3.3), (3.3, -3.3), (-3.3, 3.3), (3.3, 3.3)]:
        stamp_prop(tris, "lantern", lx, 1.90, lz, scale=0.42, rot_y=0.4, ambient=(0.85, 0.72, 0.42), sun_col=(0.4, 0.3, 0.15))
    # НАСТОЯЩИЙ ПРИШВАРТОВАННЫЙ AAA-КОРАБЛЬ У ПИРСА В ГАВАНИ (развёрнут бортом к городу, без парящих осколков!)
    ship_x = 5.4 if layout % 2 == 0 else -5.4
    stamp_prop(tris, "moored_ship", ship_x, -0.52, 14.8, scale=9.2, rot_y=math.radians(22 if layout % 2 == 0 else -22), ambient=amb, sun_col=scol)
    # Прибрежные скалы Poly Haven по флангам бухты за молами
    stamp_prop(tris, "rock", -14.5, -0.35, 13.8, scale=(6.5, 4.5, 6.5), rot_y=0.5, ambient=amb, sun_col=scol)
    stamp_prop(tris, "rock",  14.5, -0.35, 13.8, scale=(6.5, 4.5, 6.5), rot_y=-0.8, ambient=amb, sun_col=scol)

    prefix = f"Dead_{isl.city_id}" if dead_version else isl.city_id
    texs, meshes = merge_meshes_by_texture(tris, max_verts_per_mesh=6500, unknown_flag=0)
    vis_model = CffModel(textures=texs, meshes=meshes, build_bsp=True)
    st_vis = write_cff(os.path.join(game_dir, "RESOURCE", "MODELS", f"{prefix}.cff"), vis_model)

    # Walkmesh Patch_*.cff (периметр + выход на пирс + плотная ограда вокруг центра)
    walls = [
        (-5.1, -5.2,  5.1, -5.2),
        ( 5.1, -5.2,  5.1,  6.7),
        ( 5.1,  6.7,  1.2,  6.7),
        ( 1.2,  6.7,  1.2, 12.6),
        ( 1.2, 12.6, -1.2, 12.6),
        (-1.2, 12.6, -1.2,  6.7),
        (-1.2,  6.7, -5.1,  6.7),
        (-5.1,  6.7, -5.1, -5.2),
    ]
    for k in range(8):
        a0 = k * math.pi / 4.0
        a1 = (k + 1) * math.pi / 4.0
        walls.append((
            math.cos(a0) * center_obs_r, cz_fnt + math.sin(a0) * center_obs_r,
            math.cos(a1) * center_obs_r, cz_fnt + math.sin(a1) * center_obs_r,
        ))
    pat_model = build_walkmesh_walls(walls, y0=0.0, y1=1.55)
    st_pat = write_cff(os.path.join(game_dir, "RESOURCE", "MODELS", f"Patch_{prefix}.cff"), pat_model)

    # Привязка интерьеров по нации (4 уникальных набора интерьеров!)
    suf_map = {0: "eng", 1: "pir", 2: "fra", 3: "spa"}
    suf = suf_map.get(isl.nation, "eng")
    th_loc = "townhall_eng" if isl.nation == 0 else ("townhall_fra" if isl.nation == 2 else ("townhall_spa" if isl.nation == 3 else "beltrop"))

    # Локаторы .loc (выход в море начинается сразу за южной аркой ворот z=7.4..12.2!)
    if dead_version:
        locs = [
            (1,  0.000, 0.000,  9.600, 3.142, -1.35, 0.0,  7.40, 2.70, 0.20, 4.80, "sea"),
            (4,  0.000, 0.000,  5.400, 3.142, -0.05, 0.0,  5.35, 0.10, 0.10, 0.10, "sea"),
            (1,  0.000, 0.000, -4.800, 0.000, -0.75, 0.0, -5.15, 1.50, 0.15, 0.80, "townhall"),
            (4,  0.000, 0.000, -3.950, 0.000, -0.05, 0.0, -4.00, 0.10, 0.10, 0.10, "townhall"),
        ]
    else:
        locs = [
            (1,  0.000, 0.000,  9.600, 3.142, -1.35, 0.0,  7.40, 2.70, 0.20, 4.80, "sea"),
            (4,  0.000, 0.000,  5.400, 3.142, -0.05, 0.0,  5.35, 0.10, 0.10, 0.10, "sea"),
            *service_door_locators("tavern", tavern_door, 1.571, 0.35),
            *service_door_locators("store", store_door, 1.571, 0.35),
            *service_door_locators("shipyard", shipyard_door, 4.712, 0.45),
            (1,  0.000, 0.000, -4.800, 0.000, -0.75, 0.0, -5.15, 1.50, 0.15, 0.80, "townhall"),
            (4,  0.000, 0.000, -3.950, 0.000, -0.05, 0.0, -4.00, 0.10, 0.10, 0.10, "townhall"),
        ]
    # Точки прогулок (type=3) строго в выпуклом южном променаде (z >= 1.85),
    # поэтому прямые маршруты zombi.dll НИКОГДА не пересекают фонтан/обелиск/рынок (z_max <= 1.57)!
    walk_spots = [
        (-3.6,  1.85, 1.2), ( 3.6,  1.85, 5.0),
        (-3.4,  3.10, 0.9), ( 3.4,  3.10, 5.3),
        (-2.8,  4.45, 0.4), ( 2.8,  4.45, 5.8),
        (-1.5,  5.60, 0.1), ( 1.5,  5.60, 6.1),
        ( 0.0,  2.80, 3.1), ( 0.0,  4.65, 0.0),
    ]
    for gx, gz, ga in walk_spots:
        locs.append((3, gx, 0.0, gz, ga, gx - 0.05, 0.0, gz - 0.05, 0.10, 0.10, 0.10, "none"))
    # Нативные посты стражи (type=2, как в оригинале: 2 у морских ворот и 2 у Резиденции!) + квестовый NPC (type=12) + резервный слот (type=11)
    if not dead_version:
        guard_spots = [
            (2, -1.65,  6.15, 3.142), (2,  1.65,  6.15, 3.142),
            (2, -1.85, -4.45, 0.000), (2,  1.85, -4.45, 0.000),
            (11, 2.40, -2.85, 5.400),
        ]
        for lt, gx, gz, ga in guard_spots:
            locs.append((lt, gx, 0.0, gz, ga, gx - 0.05, 0.0, gz - 0.05, 0.10, 0.10, 0.10, "none"))
    # Обязательный нативный квестовый локатор на площади (type=12 — открытое освещённое место вдали от фонтана и дверей!)
    locs.append((12, -2.35, 0.0, 1.85, 0.450, -2.40, 0.0, 1.80, 0.10, 0.10, 0.10, "none"))

    loc_kind = "deadtown" if dead_version else "town"
    hdr_ext = ["tavern", "store", "shipyard", th_loc] if dead_version else [f"tavern_{suf}", f"store_{suf}", f"shipyard_{suf}", th_loc]
    lines = [
        f"{prefix}.cff", f"Patch_{prefix}.cff", "cam_twn", loc_kind,
        *hdr_ext,
        str(len(locs)),
    ]
    for t, x, y, z, a, bx, by, bz, sx, sy, sz, tgt in locs:
        lines += [str(t), f"{x:.3f}", f"{y:.3f}", f"{z:.3f}", f"{a:.3f}",
                  f"{bx:.3f}", f"{by:.3f}", f"{bz:.3f}", f"{sx:.3f}", f"{sy:.3f}", f"{sz:.3f}", tgt]
    with open(os.path.join(game_dir, "RESOURCE", "WORLDS", "locations", f"{prefix}.loc"), "wb") as f:
        f.write(("\r\n".join(lines) + "\r\n").encode("cp1251"))

    return {"city": prefix, "vis_faces": st_vis["faces"], "pat_faces": st_pat["faces"]}


# ==============================================================================
# 2. ВСЕ 5 КЛАССОВ НОВЫХ 3D-ИНТЕРЬЕРОВ (ТАВЕРНЫ, МАГАЗИНЫ, ВЕРФИ, ДВОРЦЫ, СОВЕТ, ГРОТ)
# ==============================================================================

def _write_loc_file(path: str, cff_name: str, patch_name: str, loc_kind: str, locs: list, extra_headers: list[str] | None = None):
    lines = [cff_name, patch_name, "cam_twn", loc_kind]
    if extra_headers:
        lines += extra_headers
    lines.append(str(len(locs)))
    for t, x, y, z, a, bx, by, bz, sx, sy, sz, tgt in locs:
        lines += [str(t), f"{x:.3f}", f"{y:.3f}", f"{z:.3f}", f"{a:.3f}",
                  f"{bx:.3f}", f"{by:.3f}", f"{bz:.3f}", f"{sx:.3f}", f"{sy:.3f}", f"{sz:.3f}", tgt]
    with open(path, "wb") as f:
        f.write(("\r\n".join(lines) + "\r\n").encode("cp1251"))


def _build_room_shell(bm, x0, x1, z0, z1, h, mat_floor=0, mat_wall=1, mat_ceil=4):
    add_quad_sd(bm, (x0, 0.0, z0), (x1, 0.0, z0), (x1, 0.0, z1), (x0, 0.0, z1), mat_floor, [(0, 0), (4, 0), (4, 4), (0, 4)])
    add_quad_sd(bm, (x0, h, z1), (x1, h, z1), (x1, h, z0), (x0, h, z0), mat_ceil, [(0, 0), (4, 0), (4, 4), (0, 4)])
    add_quad_sd(bm, (x0, 0.0, z0), (x0, h, z0), (x1, h, z0), (x1, 0.0, z0), mat_wall, [(0, 0), (0, 2.2), (4, 2.2), (4, 0)])
    add_quad_sd(bm, (x1, 0.0, z1), (x1, h, z1), (x0, h, z1), (x0, 0.0, z1), mat_wall, [(0, 0), (0, 2.2), (4, 2.2), (4, 0)])
    add_quad_sd(bm, (x0, 0.0, z1), (x0, h, z1), (x0, h, z0), (x0, 0.0, z0), mat_wall, [(0, 0), (0, 2.2), (4, 2.2), (4, 0)])
    add_quad_sd(bm, (x1, 0.0, z0), (x1, h, z0), (x1, h, z1), (x1, 0.0, z1), mat_wall, [(0, 0), (0, 2.2), (4, 2.2), (4, 0)])


def build_all_interiors(game_dir: str) -> list[str]:
    built = []
    mod_dir = os.path.join(game_dir, "RESOURCE", "MODELS")
    loc_dir = os.path.join(game_dir, "RESOURCE", "WORLDS", "locations")

    # --- A. 4 СОВЕРШЕННО НОВЫХ 3D-ТАВЕРНЫ (по 4 стилям фракций!) ---
    tav_specs = [
        ("tavern_eng.cff", "patch_tavern_eng.cff", "tavern_eng.loc", "synd"),
        ("tavern_fra.cff", "patch_tavern_fra.cff", "tavern_fra.loc", "leag"),
        ("tavern_pir.cff", "patch_tavern_pir.cff", "tavern_pir.loc", "mist"),
        ("tavern.cff",     "Patch_tavern.cff",     "tavern.loc",     "arma"),
    ]
    for cff_n, pat_n, loc_n, style in tav_specs:
        pal = STYLE_PALETTE[style]
        tex_names = [pal["floor_int"], pal["stone"], pal["beam"], pal["wood"], "gr_wood_dark.tga", "gr_window_warm.tga", pal["banner"], "gr_gold_metal.tga"]
        bm = bmesh.new()
        X0, X1, Z0, Z1, H = -2.65, 2.65, -2.75, 3.25, 2.45
        _build_room_shell(bm, X0, X1, Z0, Z1, H, 0, 1, 4)
        for sx in (-1, 1):
            for sz in (-1, 1):
                add_box(bm, sx * 2.42, H * 0.5, (Z1 - 0.22) if sz > 0 else (Z0 + 0.22), 0.62, H, 0.62, mat_idx=1, rot_z=math.pi / 4)
        for cx in (-1.52, 1.52):
            for cz in (-1.75, 1.10):
                add_cylinder(bm, cx, 0.14, cz, 0.20, 0.28, segs=10, mat_idx=1)
                add_cylinder(bm, cx, H * 0.5, cz, 0.14, H - 0.4, segs=10, mat_idx=1)
                add_box(bm, cx, H - 0.16, cz, 0.40, 0.22, 0.40, mat_idx=2)
        for cz in (-2.15, -1.05, 0.05, 1.10, 2.25):
            add_box(bm, 0.0, H - 0.12, cz, 5.2, 0.20, 0.22, mat_idx=2)
        # Балкон-галерея по западной стене с прочными опорными столбами и балясинами (ничего не висит в воздухе!)
        add_box(bm, -2.08, 1.45, 0.20, 1.06, 0.12, 5.4, mat_idx=4)
        add_box(bm, -1.56, 1.78, 0.20, 0.08, 0.08, 5.4, mat_idx=2)
        for bz_p in (-2.05, 0.20, 2.45):
            add_box(bm, -1.56, 0.72, bz_p, 0.10, 1.44, 0.10, mat_idx=2)
        for bz_b in (-1.85, -1.25, -0.65, -0.05, 0.55, 1.15, 1.75, 2.35):
            add_box(bm, -1.56, 1.62, bz_b, 0.05, 0.28, 0.05, mat_idx=3)
        # Каменный камин у восточной стены (x=+2.38, z=-1.75 — сюда перенесён живой огонь loc#8!)
        add_box(bm, 2.36, 0.07, -1.75, 0.56, 0.14, 1.06, mat_idx=1)   # каменный под очага
        add_box(bm, 2.54, 0.44, -1.75, 0.18, 0.68, 0.96, mat_idx=1)   # задняя стенка очага
        add_box(bm, 2.34, 0.42, -2.20, 0.52, 0.72, 0.18, mat_idx=1)   # северная щёчка портала
        add_box(bm, 2.34, 0.42, -1.30, 0.52, 0.72, 0.18, mat_idx=1)   # южная щёчка портала
        add_box(bm, 2.34, 0.80, -1.75, 0.60, 0.10, 1.16, mat_idx=2)   # дубовая каминная полка
        add_box(bm, 2.42, 1.62, -1.75, 0.44, 1.56, 0.76, mat_idx=1)   # дымоход до потолка
        # Поленья в очаге камина
        add_cylinder(bm, 2.28, 0.18, -1.75, 0.06, 0.46, segs=8, mat_idx=4, rot_x=math.pi / 2.0, rot_z=0.18)
        add_cylinder(bm, 2.26, 0.21, -1.73, 0.05, 0.42, segs=8, mat_idx=4, rot_x=math.pi / 2.0, rot_z=-0.28)
        # Люстра-штурвал с цепью до потолка
        add_cylinder(bm, 0.0, 2.10, 0.15, 0.04, 0.70, segs=8, mat_idx=7)
        add_cylinder(bm, 0.0, 1.76, 0.15, 0.62, 0.07, segs=16, mat_idx=7)
        for k in range(8):
            ang = k * math.pi / 4.0
            add_cylinder(bm, math.cos(ang) * 0.60, 1.84, 0.15 + math.sin(ang) * 0.60, 0.04, 0.12, segs=6, mat_idx=5)
        # Барная стойка трактирщика (компактная глубина 0.20м, z=-0.55, y_top=0.42 — трактирщик loc#11 на -0.71 в 0.23м от кромки Patch -0.48, 1-в-1 с оригиналом!)
        add_box(bm, 0.0, 0.195, -0.55, 2.20, 0.39, 0.20, mat_idx=3)
        add_box(bm, 0.0, 0.405, -0.55, 2.34, 0.040, 0.24, mat_idx=2)
        for px_c in (-1.04, -0.35, 0.35, 1.04):
            add_box(bm, px_c, 0.195, -0.44, 0.07, 0.39, 0.04, mat_idx=2)
        # Открытый резной буфет-стеллаж с 3 полками прямо за спиной трактирщика
        for sx_r in (-1.22, -0.42, 0.42, 1.22):
            add_box(bm, sx_r, 0.88, -2.56, 0.08, 1.76, 0.30, mat_idx=2)
        for py_r in (0.66, 1.06, 1.46, 1.74):
            add_box(bm, 0.0, py_r, -2.56, 2.54, 0.05, 0.32, mat_idx=3)
        # Настоящие горизонтальные бочонки, винные бутыли с горлышком и резные кубки на полках
        for bx in (-0.82, 0.0, 0.82):
            add_cylinder(bm, bx, 0.82, -2.52, 0.13, 0.28, segs=12, mat_idx=3, rot_x=math.pi / 2.0)
            _add_bottle(bm, bx - 0.20, 1.085, -2.52, scale=1.05, mat_body=4, mat_cork=3)
            _add_bottle(bm, bx - 0.06, 1.085, -2.56, scale=0.92, mat_body=2, mat_cork=7)
            _add_goblet(bm, bx + 0.16, 1.085, -2.52, scale=1.10, mat_gold=7)
            _add_bottle(bm, bx - 0.12, 1.485, -2.52, scale=0.96, mat_body=4, mat_cork=3)
            _add_goblet(bm, bx + 0.12, 1.485, -2.52, scale=1.05, mat_gold=7)
        # 4 дубовых стола и лавки по бокам променада (чистый широкий проход к стойке и отсутствие пересечений с колоннами/камином!)
        tav_tables = [(1.76, 0.25), (1.76, 1.95), (-1.76, 0.25), (-1.76, 1.95)]
        for tx, tz in tav_tables:
            add_box(bm, tx, 0.35, tz, 0.78, 0.06, 0.54, mat_idx=3)
            add_box(bm, tx, 0.29, tz, 0.64, 0.06, 0.42, mat_idx=2)
            for lx_o in (-0.30, 0.30):
                for lz_o in (-0.19, 0.19):
                    add_box(bm, tx + lx_o, 0.16, tz + lz_o, 0.06, 0.32, 0.06, mat_idx=2)
            for bz_o in (-0.42, 0.42):
                add_box(bm, tx, 0.19, tz + bz_o, 0.72, 0.045, 0.18, mat_idx=3)
                for bl_x in (-0.28, 0.28):
                    add_box(bm, tx + bl_x, 0.085, tz + bz_o, 0.06, 0.17, 0.15, mat_idx=2)
            _add_goblet(bm, tx - 0.16, 0.38, tz + 0.06, scale=0.95, mat_gold=7)
            _add_bottle(bm, tx + 0.16, 0.38, tz - 0.06, scale=0.85, mat_body=4, mat_cork=3)
        for wz in (-0.25, 1.55):
            add_box(bm, 2.59, 1.25, wz, 0.06, 1.25, 0.82, mat_idx=5)
        add_quad_sd(bm, (-2.15, 0.75, -2.69), (-2.15, 2.05, -2.69), (-1.25, 2.05, -2.69), (-1.25, 0.75, -2.69), 6)
        add_quad_sd(bm, (1.25, 0.75, -2.69), (1.25, 2.05, -2.69), (2.15, 2.05, -2.69), (2.15, 0.75, -2.69), 6)
        add_box(bm, 0.0, 0.58, 3.19, 0.86, 1.16, 0.09, mat_idx=3)

        lights = [
            ((0.0, 1.72, 0.15), (0.90, 0.76, 0.48), 5.4),
            ((0.0, 1.35, -1.25), (0.85, 0.62, 0.36), 4.4),
            ((1.95, 0.65, -1.75), (0.98, 0.52, 0.20), 4.2),  # тёплый отсвет из каменного камина
            ((2.15, 1.25, 0.65), (0.55, 0.48, 0.36), 3.8),
        ]
        tris = bmesh_to_cff_tris(bm, tex_names, lights=lights, ambient=(0.35, 0.32, 0.28))
        bm.free()
        from blender_cc0_props import stamp_prop
        for bx in (-1.28, 1.28):
            stamp_prop(tris, "barrel", bx, 0.0, -2.20, scale=0.54, rot_y=bx, ambient=(0.50, 0.42, 0.32))
        stamp_prop(tris, "chest", 1.98, 0.0, 2.75, scale=0.44, rot_y=-0.35, ambient=(0.52, 0.44, 0.32))
        stamp_prop(tris, "lantern", 0.90, 0.425, -0.55, scale=0.22, rot_y=0.2, ambient=(0.88, 0.72, 0.44))
        texs, meshes = merge_meshes_by_texture(tris, max_verts_per_mesh=6000)
        write_cff(os.path.join(mod_dir, cff_n), CffModel(textures=texs, meshes=meshes, build_bsp=True))

        # Patch охватывает ВЕСЬ зал + узкий вырез стойки Z=[-0.65..-0.48] (от -0.48 до трактирщика loc#11 на -0.71 ровно 0.23м — как в ORIG Patch_tavern_eng 0.24м!)
        walls = [(-2.20, -2.25, 2.20, -2.25), (2.20, -2.25, 2.20, 2.85), (2.20, 2.85, -2.20, 2.85), (-2.20, 2.85, -2.20, -2.25)]
        _add_rect_obstacle(walls, -1.14, 1.14, -0.65, -0.48)  # барная стойка (живая дистанция W+Space ~0.40м!)
        for cx in (-1.52, 1.52):
            for cz in (-1.75, 1.10):
                r = 0.20
                _add_rect_obstacle(walls, cx - r, cx + r, cz - r, cz + r)
        write_cff(os.path.join(mod_dir, pat_n), build_walkmesh_walls(walls))

        # ВО ВСЕХ 5 ТАВЕРНАХ (taverns и tavern) трактирщик спавнится на loc#11=(0.00, -0.71), а loc#8 = живой огонь в камине!
        tav_kind = "taverns" if loc_n in ("tavern_eng.loc", "tavern_fra.loc") else "tavern"
        locs = [
            (1,  0.000, 0.000,  2.650, 3.142, -0.50, 0.0,  2.25, 1.00, 0.15, 0.80, "street"),
            (4,  0.000, 0.000,  0.950, 3.142, -0.05, 0.0,  0.90, 0.10, 0.10, 0.10, "sea"),
            # loc#8 — нативный живой огонь камина Storm 1.0 (строго в топке каменного камина у восточной стены!)
            (8,  2.100, 0.140, -1.750, 4.712,  1.94, 0.14,-1.94, 0.36, 0.24, 0.38, "none"),
            # loc#11 — ТРАКТИРЩИК строго по центру вплотную за стойкой (-0.71, в 0.23м от кромки Patch -0.48 — 100% диалог по W+Space!)
            (11, 0.000, 0.000, -0.710, 0.000, -0.85, 0.0, -0.46, 1.70, 0.20, 0.75, "none"),
            (3, -0.920, 0.000,  0.350, 0.750, -0.97, 0.0,  0.30, 0.10, 0.10, 0.10, "none"),
            (12, 0.920, 0.000,  0.350, 5.400,  0.87, 0.0,  0.30, 0.10, 0.10, 0.10, "none"),
            (6,  1.760, 0.000, -0.170, 0.000,  1.46, 0.0, -0.45, 0.60, 0.10, 0.56, "none"),
            (7,  1.760, 0.000,  0.670, 3.142,  1.46, 0.0,  0.39, 0.60, 0.10, 0.56, "none"),
            (6,  1.760, 0.000,  1.530, 0.000,  1.46, 0.0,  1.25, 0.60, 0.10, 0.56, "none"),
            (7,  1.760, 0.000,  2.370, 3.142,  1.46, 0.0,  2.09, 0.60, 0.10, 0.56, "none"),
            (6, -1.760, 0.000, -0.170, 0.000, -2.06, 0.0, -0.45, 0.60, 0.10, 0.56, "none"),
            (7, -1.760, 0.000,  0.670, 3.142, -2.06, 0.0,  0.39, 0.60, 0.10, 0.56, "none"),
            (6, -1.760, 0.000,  1.530, 0.000, -2.06, 0.0,  1.25, 0.60, 0.10, 0.56, "none"),
            (7, -1.760, 0.000,  2.370, 3.142, -2.06, 0.0,  2.09, 0.60, 0.10, 0.56, "none"),
        ]
        if tav_kind == "tavern":
            # Сохраняем нативный слот 5 с триггер-боксом перед стойкой для loc_kind='tavern'
            locs.append((5, 0.000, 0.000, -0.710, 0.000, -0.85, 0.0, -0.46, 1.70, 0.20, 0.75, "none"))
        _write_loc_file(os.path.join(loc_dir, loc_n), cff_n, pat_n, tav_kind, locs)
        if loc_n == "tavern.loc":
            _write_loc_file(os.path.join(loc_dir, "tavern_spa.loc"), cff_n, pat_n, "tavern", locs)
        built.append(cff_n)

    # --- B. 4 НОВЫХ 3D-МАГАЗИНА / ТОРГОВЫХ ДОМА ---
    store_specs = [
        ("store_eng.cff", "Patch_store_eng.cff", "store_eng.loc", "synd"),
        ("store_fra.cff", "Patch_store_fra.cff", "store_fra.loc", "leag"),
        ("store_pir.cff", "Patch_store_pir.cff", "store_pir.loc", "mist"),
        ("store.cff",     "Patch_store.cff",     "store.loc",     "arma"),
    ]
    for cff_n, pat_n, loc_n, style in store_specs:
        pal = STYLE_PALETTE[style]
        tex_names = [pal["floor_int"], pal["stone"], pal["beam"], pal["wood"], "gr_wood_dark.tga", "gr_window_warm.tga", pal["banner"], "gr_gold_metal.tga", pal["tent"]]
        bm = bmesh.new()
        # Просторный магазин Z=[-2.2..3.5], H=2.35 — камера cam_twn позади героя при спавне никогда не упирается в затылок!
        _build_room_shell(bm, -2.2, 2.2, -2.2, 3.5, 2.35, 0, 1, 4)
        # Прилавок торговца (z=-0.60, глубина 0.38, y_top=0.47 — торговец на -0.96 в 0.58м, 100% досягаем по Space!)
        add_box(bm, 0.0, 0.215, -0.60, 2.22, 0.43, 0.38, mat_idx=3)
        add_box(bm, 0.0, 0.455, -0.60, 2.36, 0.05, 0.46, mat_idx=2)
        for px_s in (-1.06, -0.36, 0.36, 1.06):
            add_box(bm, px_s, 0.215, -0.40, 0.07, 0.43, 0.05, mat_idx=2)
        # Открытый 3-полочный торговый стеллаж за спиной торговца
        for sx_r in (-1.52, -0.52, 0.52, 1.52):
            add_box(bm, sx_r, 0.90, -2.02, 0.08, 1.80, 0.30, mat_idx=2)
        for py_r in (0.58, 1.04, 1.50, 1.78):
            add_box(bm, 0.0, py_r, -2.02, 3.14, 0.05, 0.32, mat_idx=3)
        # Товары на полках (деревянные ларцы, резные золотые кубки на ножке, винные бутыли — 0 жёлтых цилиндров!)
        for tx_s in (-1.02, 0.0, 1.02):
            add_box(bm, tx_s - 0.14, 0.70, -2.02, 0.34, 0.20, 0.22, mat_idx=3)
            _add_goblet(bm, tx_s + 0.18, 0.605, -2.00, scale=1.20, mat_gold=7)
            _add_bottle(bm, tx_s - 0.20, 1.065, -2.00, scale=1.08, mat_body=4, mat_cork=3)
            _add_goblet(bm, tx_s - 0.02, 1.065, -2.00, scale=1.10, mat_gold=7)
            add_box(bm, tx_s + 0.18, 1.18, -2.02, 0.28, 0.22, 0.22, mat_idx=2)
            _add_bottle(bm, tx_s + 0.10, 1.525, -2.00, scale=0.95, mat_body=4, mat_cork=7)
        for sx in (-1.75, 1.75):
            add_box(bm, sx, 0.26, -0.15, 0.54, 0.52, 0.54, mat_idx=3)
            add_box(bm, sx, 0.62, -0.15, 0.38, 0.20, 0.38, mat_idx=2)
        add_box(bm, 0.0, 0.62, 3.44, 0.88, 1.24, 0.08, mat_idx=3)
        add_quad_sd(bm, (-0.7, 0.88, -2.16), (-0.7, 1.92, -2.16), (0.7, 1.92, -2.16), (0.7, 0.88, -2.16), 6)
        # Люстра на цепи ДО САМОГО ПОТОЛКА (H=2.35)
        add_cylinder(bm, 0.0, 2.08, 0.25, 0.035, 0.54, segs=8, mat_idx=7)
        add_cylinder(bm, 0.0, 1.82, 0.25, 0.44, 0.07, segs=12, mat_idx=7)
        for k in range(6):
            ang = k * math.pi / 3.0
            add_cylinder(bm, math.cos(ang) * 0.42, 1.90, 0.25 + math.sin(ang) * 0.42, 0.03, 0.10, segs=6, mat_idx=5)
        lights = [((0.0, 1.75, 0.25), (0.92, 0.80, 0.56), 5.0), ((0.0, 1.25, -1.0), (0.75, 0.60, 0.40), 3.8)]
        tris = bmesh_to_cff_tris(bm, tex_names, lights=lights, ambient=(0.36, 0.33, 0.29))
        bm.free()
        from blender_cc0_props import stamp_prop
        stamp_prop(tris, "chest",  -1.65, 0.0, -1.52, scale=0.44, rot_y=0.5, ambient=(0.55, 0.48, 0.36))
        stamp_prop(tris, "crate",   1.65, 0.0, -1.52, scale=0.42, rot_y=-0.3, ambient=(0.50, 0.44, 0.36))
        stamp_prop(tris, "barrel", -1.68, 0.0,  1.65, scale=0.54, rot_y=0.2, ambient=(0.50, 0.44, 0.36))
        stamp_prop(tris, "barrel",  1.68, 0.0,  1.65, scale=0.54, rot_y=1.1, ambient=(0.50, 0.44, 0.36))
        stamp_prop(tris, "lantern", 0.88, 0.48, -0.60, scale=0.22, rot_y=0.2, ambient=(0.88, 0.72, 0.44))
        texs, meshes = merge_meshes_by_texture(tris)
        write_cff(os.path.join(mod_dir, cff_n), CffModel(textures=texs, meshes=meshes, build_bsp=True))
        # Внешний Patch охватывает торговца (-0.96) + внутренний вырез прилавка + глубокий запас сзади для камеры (2.65)!
        walls = [(-1.70, -1.65, 1.70, -1.65), (1.70, -1.65, 1.70, 2.65), (1.70, 2.65, -1.70, 2.65), (-1.70, 2.65, -1.70, -1.65)]
        _add_rect_obstacle(walls, -1.18, 1.18, -0.84, -0.38)
        write_cff(os.path.join(mod_dir, pat_n), build_walkmesh_walls(walls))
        locs = [
            (5, 0.000, 0.000, -0.960, 0.000, -0.85, 0.0, -0.40, 1.70, 0.20, 0.70, "none"),
            (4, 0.000, 0.000,  0.950, 3.142, -0.05, 0.0,  0.90, 0.10, 0.10, 0.10, "sea"),
            (1, 0.000, 0.000,  2.480, 3.142, -0.50, 0.0,  2.05, 1.00, 0.15, 0.80, "street"),
        ]
        _write_loc_file(os.path.join(loc_dir, loc_n), cff_n, pat_n, "store", locs)
        if loc_n == "store.loc":
            _write_loc_file(os.path.join(loc_dir, "store_spa.loc"), cff_n, pat_n, "store", locs)
        built.append(cff_n)

    # --- C. 4 НОВЫХ 3D-ВЕРФИ (резной чертёжный стол на ножках с AAA-макетом корабля на кильблоках!) ---
    sy_specs = [
        ("ShipYard_eng.cff", "Patch_ShipYard_eng.cff", "shipyard_eng.loc", "synd"),
        ("ShipYard_fra.cff", "Patch_ShipYard_fra.cff", "shipyard_fra.loc", "leag"),
        ("ShipYard_pir.cff", "Patch_ShipYard_pir.cff", "shipyard_pir.loc", "mist"),
        ("ShipYard.cff",     "Patch_ShipYard.cff",     "shipyard.loc",     "arma"),
    ]
    for cff_n, pat_n, loc_n, style in sy_specs:
        pal = STYLE_PALETTE[style]
        tex_names = ["gr_wood_dark.tga", pal["stone"], pal["beam"], pal["wood"], "gr_wood_beam.tga", "gr_window_blue.tga", pal["banner"], "gr_gold_metal.tga", "gr_iron_dark.tga"]
        bm = bmesh.new()
        # Просторная верфь Z=[-2.2..3.5], H=2.35 — камера сзади в полный рост!
        _build_room_shell(bm, -2.3, 2.3, -2.2, 3.5, 2.35, 0, 1, 4)
        # Чертёжный стол корабела 1-в-1 с эталоном store (z=-0.60, глубина 0.36, y_top=0.30 — руки над столом, корабел строго по центру X=0.00!)
        add_box(bm, 0.0, 0.275, -0.60, 2.06, 0.05, 0.36, mat_idx=3)
        add_box(bm, 0.0, 0.100, -0.60, 1.84, 0.040, 0.28, mat_idx=2)
        for lx_t in (-0.92, 0.92):
            for lz_t in (-0.73, -0.47):
                add_box(bm, lx_t, 0.125, lz_t, 0.08, 0.25, 0.08, mat_idx=2)
        # Два резных кильблока-подставки для макета парусника на правом краю стола (x=-0.66 — центр для корабела полностью чист!)
        add_box(bm, -0.84, 0.32, -0.60, 0.06, 0.04, 0.16, mat_idx=2)
        add_box(bm, -0.48, 0.32, -0.60, 0.06, 0.04, 0.16, mat_idx=2)
        # Открытые боковые стеллажи с корабельными досками
        for sx_w in (-1.98, 1.98):
            for sz_w in (-1.0, 0.2, 1.4):
                add_box(bm, sx_w, 0.62, sz_w, 0.08, 1.24, 0.08, mat_idx=2)
            for py_w in (0.42, 0.84, 1.20):
                add_box(bm, sx_w, py_w, 0.2, 0.44, 0.05, 2.50, mat_idx=3)
        # Знамя верфи на задней стене + люстра на цепи до потолка
        add_quad_sd(bm, (-1.65, 0.85, -2.14), (-1.65, 1.98, -2.14), (-0.85, 1.98, -2.14), (-0.85, 0.85, -2.14), 6)
        add_quad_sd(bm, ( 0.85, 0.85, -2.14), ( 0.85, 1.98, -2.14), ( 1.65, 1.98, -2.14), ( 1.65, 0.85, -2.14), 6)
        add_cylinder(bm, 0.0, 2.08, 0.20, 0.035, 0.54, segs=8, mat_idx=7)
        add_cylinder(bm, 0.0, 1.82, 0.20, 0.44, 0.07, segs=12, mat_idx=7)
        add_box(bm, 0.0, 0.62, 3.44, 0.88, 1.24, 0.08, mat_idx=3)
        add_box(bm, 2.24, 1.25, 0.1, 0.06, 1.1, 1.2, mat_idx=5)  # окно на гавань
        lights = [((0.0, 1.80, 0.20), (0.85, 0.78, 0.62), 5.0), ((1.9, 1.25, 0.1), (0.55, 0.65, 0.78), 4.0)]
        tris = bmesh_to_cff_tris(bm, tex_names, lights=lights, ambient=(0.35, 0.33, 0.30))
        bm.free()
        from blender_cc0_props import stamp_prop
        stamp_prop(tris, "moored_ship", -0.66, 0.34, -0.60, scale=0.54, rot_y=0.25, ambient=(0.56, 0.52, 0.46))
        stamp_prop(tris, "lantern",  0.76, 0.30, -0.60, scale=0.22, rot_y=0.3, ambient=(0.88, 0.72, 0.44))
        stamp_prop(tris, "barrel", -1.55, 0.0, 1.95, scale=0.54, rot_y=0.4, ambient=(0.50, 0.46, 0.40))
        stamp_prop(tris, "crate",   1.55, 0.0, 1.95, scale=0.44, rot_y=-0.3, ambient=(0.50, 0.46, 0.40))
        texs, meshes = merge_meshes_by_texture(tris)
        write_cff(os.path.join(mod_dir, cff_n), CffModel(textures=texs, meshes=meshes, build_bsp=True))
        # Внешний Patch охватывает корабела (-0.96) + внутренний вырез стола 1-в-1 с эталоном store!
        walls = [(-1.75, -1.65, 1.75, -1.65), (1.75, -1.65, 1.75, 2.65), (1.75, 2.65, -1.75, 2.65), (-1.75, 2.65, -1.75, -1.65)]
        _add_rect_obstacle(walls, -1.10, 1.10, -0.84, -0.38)
        write_cff(os.path.join(mod_dir, pat_n), build_walkmesh_walls(walls))
        locs = [
            (5, 0.000, 0.000, -0.960, 0.000, -0.85, 0.0, -0.40, 1.70, 0.20, 0.70, "none"),
            (4, 0.000, 0.000,  0.950, 3.142, -0.05, 0.0,  0.90, 0.10, 0.10, 0.10, "sea"),
            (1, 0.000, 0.000,  2.480, 3.142, -0.50, 0.0,  2.05, 1.00, 0.15, 0.80, "street"),
        ]
        _write_loc_file(os.path.join(loc_dir, loc_n), cff_n, pat_n, "sYard", locs)
        if loc_n == "shipyard.loc":
            _write_loc_file(os.path.join(loc_dir, "shipyard_spa.loc"), cff_n, pat_n, "sYard", locs)
        built.append(cff_n)

    # --- D. 3 НОВЫХ 3D-РЕЗИДЕНЦИИ / БИРЖИ (TownHall_England/French/Spain + Patch_Hubernator.cff) ---
    th_specs = [
        ("TownHall_England.cff", "townhall_eng.loc", "synd"),
        ("TownHall_French.cff",  "townhall_fra.loc", "leag"),
        ("TownHall_Spain.cff",   "townhall_spa.loc", "arma"),
    ]
    for cff_n, loc_n, style in th_specs:
        pal = STYLE_PALETTE[style]
        tex_names = [pal["floor_int"], pal["stone"], pal["beam"], pal["wood"], "gr_carpet_royal.tga", "gr_window_warm.tga", pal["banner"], "gr_gold_metal.tga"]
        bm = bmesh.new()
        _build_room_shell(bm, -2.5, 2.5, -2.6, 3.3, 2.65, 0, 1, 1)
        # Ковровая дорожка от входа к трону/столу губернатора
        add_quad_sd(bm, (-0.75, 0.01, -2.2), (0.75, 0.01, -2.2), (0.75, 0.01, 2.9), (-0.75, 0.01, 2.9), 4)
        # 4 парадных колонны с базами и капителями
        for cx in (-1.65, 1.65):
            for cz in (-1.2, 0.7):
                add_cylinder(bm, cx, 0.12, cz, 0.24, 0.24, segs=10, mat_idx=1)
                add_cylinder(bm, cx, 1.32, cz, 0.18, 2.60, segs=10, mat_idx=1)
                add_box(bm, cx, 2.50, cz, 0.46, 0.20, 0.46, mat_idx=7)
        # Резной парадный стол 1-в-1 с эталоном store (z=-0.60, глубина 0.38, y_top=0.34 — губернатор на -0.96 в 0.58м, строго X=0.00!)
        add_box(bm, 0.0, 0.315, -0.60, 1.78, 0.050, 0.38, mat_idx=2)
        add_box(bm, -0.66, 0.145, -0.60, 0.34, 0.29, 0.34, mat_idx=3)
        add_box(bm,  0.66, 0.145, -0.60, 0.34, 0.29, 0.34, mat_idx=3)
        add_box(bm,  0.00, 0.175, -0.71, 1.00, 0.25, 0.06, mat_idx=3)
        # Изящный 3-рожковый золотой канделябр со свечами и золотой кубок по бокам (центр для губернатора открыт!)
        _add_candelabra(bm, 0.58, 0.342, -0.60, scale=1.05, mat_gold=7, mat_candle=5)
        _add_goblet(bm, 0.28, 0.342, -0.54, scale=0.88, mat_gold=7)
        # Кресло-трон прямо за спиной губернатора (z=-1.26)
        add_box(bm, 0.0, 0.22, -1.26, 0.62, 0.08, 0.44, mat_idx=4)
        add_box(bm, 0.0, 0.56, -1.48, 0.66, 1.08, 0.12, mat_idx=2)
        for sx_c in (-0.28, 0.28):
            add_box(bm, sx_c, 0.11, -1.08, 0.07, 0.22, 0.07, mat_idx=2)
            add_box(bm, sx_c, 0.35, -1.26, 0.07, 0.07, 0.44, mat_idx=2)
        # Огромные знамёна и витражи за спиной
        add_quad_sd(bm, (-1.9, 0.65, -2.54), (-1.9, 2.35, -2.54), (-0.8, 2.35, -2.54), (-0.8, 0.65, -2.54), 6)
        add_quad_sd(bm, ( 0.8, 0.65, -2.54), ( 0.8, 2.35, -2.54), ( 1.9, 2.35, -2.54), ( 1.9, 0.65, -2.54), 6)
        add_box(bm, 0.0, 1.55, -2.54, 1.2, 1.45, 0.06, mat_idx=5)
        # Парадная люстра с цепью ДО ПОТОЛКА (H=2.65) и 8 свечами!
        add_cylinder(bm, 0.0, 2.35, -0.1, 0.04, 0.62, segs=8, mat_idx=7)
        add_cylinder(bm, 0.0, 2.05, -0.1, 0.68, 0.08, segs=14, mat_idx=7)
        for k in range(8):
            ang = k * math.pi / 4.0
            add_cylinder(bm, math.cos(ang) * 0.64, 2.14, -0.1 + math.sin(ang) * 0.64, 0.035, 0.12, segs=6, mat_idx=5)
        add_box(bm, 0.0, 0.65, 3.24, 0.96, 1.30, 0.09, mat_idx=3)
        lights = [((0.0, 1.95, -0.1), (0.95, 0.84, 0.60), 5.6), ((0.0, 1.50, -1.8), (0.85, 0.70, 0.46), 4.5)]
        tris = bmesh_to_cff_tris(bm, tex_names, lights=lights, ambient=(0.35, 0.32, 0.28))
        bm.free()
        from blender_cc0_props import stamp_prop
        stamp_prop(tris, "chest",  -1.02, 0.0, -2.08, scale=0.44, rot_y=0.35, ambient=(0.55, 0.48, 0.36))
        stamp_prop(tris, "lantern", -0.58, 0.342, -0.60, scale=0.22, rot_y=0.2, ambient=(0.88, 0.72, 0.44))
        texs, meshes = merge_meshes_by_texture(tris)
        write_cff(os.path.join(mod_dir, cff_n), CffModel(textures=texs, meshes=meshes, build_bsp=True))
        locs = [
            (4,  0.000, 0.000,  1.050, 3.142, -0.05, 0.0,  1.00, 0.10, 0.10, 0.10, "sea"),
            (5,  0.000, 0.000, -0.960, 0.000, -0.85, 0.0, -0.40, 1.70, 0.20, 0.70, "none"),
            (1,  0.000, 0.000,  2.550, 3.142, -0.50, 0.0,  2.20, 1.00, 0.10, 0.70, "street"),
            (3,  1.300, 0.000, -0.900, 0.000,  1.25, 0.0, -0.95, 0.20, 0.10, 0.20, "none"),
            (12,-1.300, 0.000, -0.900, 0.000, -1.35, 0.0, -0.95, 0.20, 0.10, 0.20, "none"),
        ]
        _write_loc_file(os.path.join(loc_dir, loc_n), cff_n, "Patch_Hubernator.cff", "thall", locs)
        built.append(cff_n)
    # Внешний Patch_Hubernator охватывает ВЕСЬ зал + вырез стола 1-в-1 с эталоном store!
    walls_th = [(-2.10, -2.15, 2.10, -2.15), (2.10, -2.15, 2.10, 2.80), (2.10, 2.80, -2.10, 2.80), (-2.10, 2.80, -2.10, -2.15)]
    _add_rect_obstacle(walls_th, -0.96, 0.96, -0.84, -0.38)
    write_cff(os.path.join(mod_dir, "Patch_Hubernator.cff"), build_walkmesh_walls(walls_th))

    # --- E. ЗАЛ СОВЕТА ЛОЦМАНОВ (Beltrophouse.cff — 100% НОВЫЙ ВЕЛИЧЕСТВЕННЫЙ ИНТЕРЬЕР СОВЕТА!) ---
    tex_names = [
        "gr_stone_dark.tga",    # 0 пол
        "gr_stone_volc.tga",    # 1 стены и угловые пилоны
        "gr_wood_beam.tga",     # 2 сводчатые балки, каркасы кресел и штурвал
        "gr_wood_dark.tga",     # 3 столешница, панели, дверь
        "gr_banner_mist.tga",   # 4 штандарты Братства Туманов
        "gr_window_blue.tga",   # 5 арочное туманное окно (emissive!)
        "gr_gold_metal.tga",    # 6 3-кольцевая астролябия, ободы, люстра, декор
        "gr_carpet_royal.tga",  # 7 ковёр и королевская обивка кресел
        "gr_iron_dark.tga",     # 8 кованые кронштейны факелов и скобы
        "gr_volcano_lava.tga",  # 9 пламя настенных факелов и свечей (emissive!)
        "gr_cave_glow.tga",     # 10 светящийся кристалл-ядро астролябии (emissive!)
        "gr_sand.tga",          # 11 пергамент свитков карт на столе
    ]
    bm = bmesh.new()
    H_b = 2.95
    # Просторная восьмиугольная каменная палата (Z=[-2.6, +3.3], H=2.95 — своды и камера cam_twn дышат свободно!)
    _build_room_shell(bm, -2.55, 2.55, -2.65, 3.30, H_b, 0, 1, 3)
    for sx in (-1, 1):
        add_box(bm, sx * 2.30, H_b * 0.5, -2.35, 0.72, H_b, 0.72, mat_idx=1, rot_z=math.pi / 4)
        add_box(bm, sx * 2.30, H_b * 0.5,  3.00, 0.72, H_b, 0.72, mat_idx=1, rot_z=math.pi / 4)
    # Королевская ковровая дорожка с золотой окантовкой от входа к трону Корвина Вейла
    add_quad_sd(bm, (-0.98, 0.01, -2.25), (0.98, 0.01, -2.25), (0.98, 0.01, 2.95), (-0.98, 0.01, 2.95), 7)

    # СВОДЧАТЫЕ ДЕРЕВЯННЫЕ БАЛКИ ПОТОЛКА (5 мощных стрельчатых арочных ферм + продольный конёк + золотые скобы!)
    for bz_a in (-1.95, -0.95, 0.15, 1.25, 2.30):
        for sx_a in (-1, 1):
            # Пристенная дубовая опора-пилястра (y=0..1.98)
            add_box(bm, sx_a * 2.44, 0.99, bz_a, 0.18, 1.98, 0.18, mat_idx=2)
            # Нижний арочный кронштейн-подкос к своду
            add_beam_between(bm, (sx_a * 2.40, 1.72, bz_a), (sx_a * 1.48, 2.56, bz_a), 0.15, 0.16, mat_idx=2)
            # Верхняя наклонная сводчатая балка от стены к коньку потолка
            add_beam_between(bm, (sx_a * 2.44, 2.15, bz_a), (sx_a * 1.25, 2.74, bz_a), 0.17, 0.18, mat_idx=2)
            add_beam_between(bm, (sx_a * 1.25, 2.74, bz_a), (0.0, 2.88, bz_a), 0.16, 0.18, mat_idx=2)
            # Кованый золотой замок на сгибе арки
            add_box(bm, sx_a * 1.28, 2.72, bz_a, 0.12, 0.22, 0.22, mat_idx=6)
        # Поперечная затяжка-ригель на высоте 2.48 (под сводом) + центральная резная розетка
        add_box(bm, 0.0, 2.52, bz_a, 3.10, 0.11, 0.12, mat_idx=2)
        add_box(bm, 0.0, 2.84, bz_a, 0.24, 0.16, 0.24, mat_idx=6)
    # Продольный коньковый брус и два боковых прогона вдоль всего зала
    add_box(bm, 0.0, 2.88, 0.30, 0.20, 0.18, 5.75, mat_idx=2)
    add_box(bm, -1.32, 2.70, 0.30, 0.14, 0.14, 5.75, mat_idx=2)
    add_box(bm,  1.32, 2.70, 0.30, 0.14, 0.14, 5.75, mat_idx=2)

    # ПАРАДНЫЙ КАПИТАНСКИЙ СТОЛ СОВЕТА ЛОЦМАНОВ 1-в-1 с эталоном store (z=-0.60, глубина 0.38, y_top=0.33)!
    # 3-кольцевая золотая армиллярная астролябия сдвинута на правый край стола (x=-0.52), чтобы Корвин Вейл был полностью виден по центру!
    tbl_z = -0.60
    add_box(bm, 0.0, 0.305, tbl_z, 1.56, 0.050, 0.38, mat_idx=3)
    add_box(bm, 0.0, 0.305, tbl_z, 1.60, 0.022, 0.41, mat_idx=6)  # золотая кайма столешницы
    add_box(bm, -0.60, 0.145, tbl_z, 0.24, 0.29, 0.32, mat_idx=2)
    add_box(bm,  0.60, 0.145, tbl_z, 0.24, 0.29, 0.32, mat_idx=2)
    add_box(bm,  0.00, 0.170, tbl_z - 0.10, 0.96, 0.24, 0.06, mat_idx=2)
    # 3-кольцевая золотая армиллярная астролябия на правом краю стола (x=-0.52 — отлично видна в кадре и НЕ перекрывает Корвина!)
    _add_armillary_sphere(bm, -0.52, 0.33, tbl_z, scale=0.70, mat_gold=6, mat_glow=10, with_rays=False)
    # Морские карты-свитки и золотая подзорная труба на левом краю стола
    add_cylinder(bm, 0.44, 0.355, tbl_z + 0.06, 0.026, 0.24, segs=8, mat_idx=11, rot_x=math.pi / 2.0, rot_z=0.55)
    add_cylinder(bm, 0.38, 0.355, tbl_z - 0.08, 0.024, 0.22, segs=8, mat_idx=11, rot_x=math.pi / 2.0, rot_z=-0.42)
    add_cylinder(bm, 0.26, 0.352, tbl_z + 0.02, 0.020, 0.22, segs=8, mat_idx=6, rot_x=math.pi / 2.0, rot_z=0.25)

    # 4 РЕЗНЫХ КРЕСЛА КАПИТАНОВ ПО БОКАМ СТОЛА СОВЕТА!
    _add_captain_chair(bm, -1.52, -0.62, rot_z=-math.pi / 2.0 + 0.12, mat_wood=3, mat_beam=2, mat_cloth=7, mat_gold=6)
    _add_captain_chair(bm,  1.52, -0.62, rot_z= math.pi / 2.0 - 0.12, mat_wood=3, mat_beam=2, mat_cloth=7, mat_gold=6)
    _add_captain_chair(bm, -1.58,  0.42, rot_z=-math.pi / 2.0 - 0.45, mat_wood=3, mat_beam=2, mat_cloth=7, mat_gold=6)
    _add_captain_chair(bm,  1.58,  0.42, rot_z= math.pi / 2.0 + 0.45, mat_wood=3, mat_beam=2, mat_cloth=7, mat_gold=6)

    # ТРОН АРХИЛОЦМАНА КОРВИНА ВЕЙЛА (z=-1.28, прямо за Корвином на -0.96) + ВЕЛИЧЕСТВЕННЫЙ РЕЗНОЙ ШТУРВАЛ ЗА ТРОНОМ!
    add_box(bm, 0.0, 0.24, -1.28, 0.68, 0.08, 0.46, mat_idx=7)
    add_box(bm, 0.0, 0.64, -1.50, 0.72, 1.24, 0.12, mat_idx=2)
    add_box(bm, 0.0, 0.66, -1.44, 0.54, 0.96, 0.04, mat_idx=7)
    add_box(bm, 0.0, 1.28, -1.50, 0.78, 0.09, 0.16, mat_idx=6)  # золотая корона трона
    for sx_b in (-0.31, 0.31):
        add_box(bm, sx_b, 0.12, -1.08, 0.08, 0.24, 0.08, mat_idx=2)
        add_box(bm, sx_b, 0.38, -1.28, 0.08, 0.07, 0.44, mat_idx=2)
        add_cylinder(bm, sx_b, 1.35, -1.50, 0.055, 0.09, segs=8, mat_idx=6)

    # РЕЗНОЙ КОРАБЕЛЬНЫЙ ШТУРВАЛ НА СТЕНЕ ЗА ТРОНОМ (центрирован на (0, 1.56, -2.42) — эффектный силуэт на фоне синего окна!)
    wh_y, wh_z = 1.56, -2.42
    add_ring_sd(bm, 0.0, wh_y, wh_z, 0.66, 0.048, segs_major=24, segs_minor=8, mat_idx=2, rot_x=math.pi / 2.0)  # дубовый внешний обод
    add_ring_sd(bm, 0.0, wh_y, wh_z + 0.02, 0.58, 0.022, segs_major=24, segs_minor=6, mat_idx=6, rot_x=math.pi / 2.0)  # золотое кольцо
    add_cylinder(bm, 0.0, wh_y, wh_z, 0.14, 0.12, segs=12, mat_idx=6, rot_x=math.pi / 2.0)  # латунная ступица
    for k_sp in range(8):
        ang_s = k_sp * (math.pi / 4.0)
        sx_e = math.cos(ang_s) * 0.88
        sy_e = math.sin(ang_s) * 0.88
        add_beam_between(bm, (0.0, wh_y, wh_z), (sx_e, wh_y + sy_e, wh_z), 0.042, 0.042, mat_idx=2)
        # Золотой наконечник рукоятки штурвала
        add_cylinder(bm, math.cos(ang_s) * 0.89, wh_y + math.sin(ang_s) * 0.89, wh_z, 0.036, 0.05, segs=8, mat_idx=6, rot_x=math.pi / 2.0)

    # Парадная люстра-штурвал на цепи ДО ПОТОЛКА (H_b=2.95) с 8 горящими свечами!
    add_cylinder(bm, 0.0, 2.54, 0.15, 0.04, 0.82, segs=8, mat_idx=6)
    add_ring_sd(bm, 0.0, 2.12, 0.15, 0.60, 0.036, segs_major=18, segs_minor=6, mat_idx=6)
    for k_ch in range(8):
        ac = k_ch * (math.pi / 4.0)
        cx_c, cz_c = math.cos(ac) * 0.60, 0.15 + math.sin(ac) * 0.60
        add_beam_between(bm, (0.0, 2.12, 0.15), (cx_c, 2.12, cz_c), 0.026, 0.026, mat_idx=6)
        add_cylinder(bm, cx_c, 2.19, cz_c, 0.028, 0.10, segs=6, mat_idx=11)
        add_cone(bm, cx_c, 2.28, cz_c, 0.032, 0.006, 0.11, segs=6, mat_idx=9)  # живое пламя свечи

    # 6 КОВАНЫХ НАСТЕННЫХ ФАКЕЛОВ СО СВЕТОМ вдоль западной и восточной стен!
    torch_lights = []
    for sx_t in (-1, 1):
        wall_x = sx_t * 2.48
        in_x = sx_t * 2.24
        for tz_f in (-1.45, 0.45, 2.05):
            # Кованый настенный щиток и кронштейн + наклонное древко факела + чаша + пылающее пламя!
            add_box(bm, wall_x, 1.48, tz_f, 0.06, 0.24, 0.14, mat_idx=8)
            add_beam_between(bm, (wall_x, 1.44, tz_f), (in_x, 1.66, tz_f), 0.05, 0.05, mat_idx=8)
            add_cone(bm, in_x, 1.72, tz_f, 0.05, 0.09, 0.14, segs=8, mat_idx=8)
            add_cone(bm, in_x, 1.88, tz_f, 0.075, 0.01, 0.24, segs=7, mat_idx=9)  # яркое emissive-пламя!
            torch_lights.append(((in_x - sx_t * 0.12, 1.92, tz_f), (1.02, 0.56, 0.22), 4.8))

    # Штандарты Братства Туманов, арочное окно на туманное море и массивная дверь входа
    add_quad_sd(bm, (-1.92, 0.65, -2.58), (-1.92, 2.28, -2.58), (-0.92, 2.28, -2.58), (-0.92, 0.65, -2.58), 4)
    add_quad_sd(bm, ( 0.92, 0.65, -2.58), ( 0.92, 2.28, -2.58), ( 1.92, 2.28, -2.58), ( 1.92, 0.65, -2.58), 4)
    add_box(bm, 0.0, 1.56, -2.60, 1.24, 1.52, 0.06, mat_idx=5)
    add_box(bm, 0.0, 0.62, 3.24, 0.96, 1.24, 0.09, mat_idx=3)

    lights = [
        ((0.0, 2.15,  0.15), (0.94, 0.82, 0.56), 6.2),   # тёплая люстра под сводом
        ((0.0, 1.60, -2.15), (0.62, 0.80, 1.05), 5.4),   # холодный лунный свет из синего окна (контраст со штурвалом!)
        ((-0.52, 0.66, tbl_z), (0.48, 0.92, 0.90), 3.4), # мистический отсвет ядра астролябии на столе
    ] + torch_lights
    emissive_b = {5: (170, 212, 248), 9: (255, 214, 114), 10: (172, 255, 248)}
    tris = bmesh_to_cff_tris(bm, tex_names, lights=lights, ambient=(0.28, 0.28, 0.32), emissive_mats=emissive_b)
    bm.free()
    from blender_cc0_props import stamp_prop
    stamp_prop(tris, "chest", -1.86, 0.0, 1.92, scale=0.46, rot_y=0.4, ambient=(0.46, 0.44, 0.42))
    stamp_prop(tris, "lantern", 0.62, 0.33, tbl_z + 0.02, scale=0.20, rot_y=0.2, ambient=(0.90, 0.74, 0.46))
    texs, meshes = merge_meshes_by_texture(tris)
    write_cff(os.path.join(mod_dir, "Beltrophouse.cff"), CffModel(textures=texs, meshes=meshes, build_bsp=True))
    # Внешний Patch_Beltrop охватывает ВЕСЬ зал + вырез стола Совета 1-в-1 с эталоном store!
    walls_b = [(-2.10, -2.15, 2.10, -2.15), (2.10, -2.15, 2.10, 2.80), (2.10, 2.80, -2.10, 2.80), (-2.10, 2.80, -2.10, -2.15)]
    _add_rect_obstacle(walls_b, -0.84, 0.84, -0.84, -0.38)
    write_cff(os.path.join(mod_dir, "Patch_Beltrop.cff"), build_walkmesh_walls(walls_b))
    locs_b = [
        (1,  0.000, 0.000,  2.550, 3.142, -0.50, 0.0,  2.20, 1.00, 0.10, 0.70, "street"),
        (4,  0.000, 0.000,  1.050, 3.142, -0.05, 0.0,  1.00, 0.10, 0.10, 0.10, "sea"),
        # Архилоцман Корвин Вейл строго по центру X=0.00 в 0.58м от переднего края стола (-0.38) — 1-в-1 эталон store!
        (5,  0.000, 0.000, -0.960, 0.000, -0.85, 0.0, -0.40, 1.70, 0.20, 0.70, "none"),
        (3,  1.250, 0.000, -1.500, 0.000,  1.20, 0.0, -1.55, 0.15, 0.10, 0.15, "none"),
    ]
    _write_loc_file(os.path.join(loc_dir, "beltrop.loc"), "Beltrophouse.cff", "Patch_Beltrop.cff", "beltrop", locs_b)
    built.append("Beltrophouse.cff")

    # --- F. ГРОТ ПЕРВООТКРЫВАТЕЛЕЙ (Grot.cff — НАСТОЯЩИЙ ПОДЗЕМНЫЙ СКАЛЬНЫЙ ХРАМ АРХИВА С ЛАГУНОЙ И АЛТАРЁМ!) ---
    tex_names = [
        "gr_cave_rock.tga",     # 0 скальный свод, контрфорсы и сталактиты
        "gr_stone_warm.tga",    # 1 древний каменный мост, тумбы, ротонда и колонны
        "gr_cave_glow.tga",     # 2 кристаллы кварца и парящий кристалл Алтаря (emissive!)
        "gr_gold_metal.tga",    # 3 3 огромных золотых кольца Звёздной Астролябии и ободы
        "gr_sea_port.tga",      # 4 зеркало подземной лагуны
        "gr_iron_dark.tga",     # 5 кованые жаровни тумб
        "gr_volcano_lava.tga",  # 6 живое пламя каменных тумб вдоль моста (emissive!)
        "gr_stone_dark.tga",    # 7 тёмные бордюры и опоры моста
    ]
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    # 1. НАСТОЯЩИЙ ОРГАНИЧЕСКИЙ СКАЛЬНЫЙ СВОД ПЕЩЕРЫ (16 колец по Z от +3.2 до -14.2 с соборным куполом над Алтарём!)
    z_rings = [3.2, 2.0, 0.8, -0.5, -1.8, -3.2, -4.6, -6.0, -7.4, -8.8, -10.2, -11.4, -12.6, -13.5, -14.2]
    n_arc = 14
    cave_rings: list[list] = []
    cave_heights: list[float] = []
    for ri, zc in enumerate(z_rings):
        # Плавное расширение в величественный подземный купол вокруг Алтаря (z около -10.5)
        dome_k = math.exp(-(((zc + 10.5) / 3.4) ** 2))
        end_taper = 1.0
        if ri == 0:
            end_taper = 0.72
        elif ri >= len(z_rings) - 2:
            end_taper = 0.78 if ri == len(z_rings) - 2 else 0.56
        rx = (5.3 + 2.1 * dome_k) * end_taper
        ry = (4.8 + 1.9 * dome_k) * end_taper
        cave_heights.append(ry)
        ring_v = []
        for ai in range(n_arc + 1):
            # От левого берега (ang=pi) через свод (pi/2) к правому берегу (0)
            ang = math.pi * (1.0 - ai / float(n_arc))
            # Органический скальный рельеф (синусные волны вместо гладкого туннеля)
            bump = 1.0 + 0.08 * math.sin(zc * 0.9 + ai * 1.4) + 0.05 * math.cos(zc * 1.7 - ai * 2.1)
            px = math.cos(ang) * rx * bump
            py = -0.68 + math.sin(ang) * (ry + 0.68) * bump
            if ai in (0, n_arc):
                py = -0.72  # уходит глубоко под воду лагуны!
            ring_v.append(bm.verts.new((px, zc, py)))
        cave_rings.append(ring_v)

    for ri in range(len(cave_rings) - 1):
        for ai in range(n_arc):
            # Нормаль строго ВНУТРЬ пещеры: (v00, v01, v11, v10) -> проверено векторным произведением!
            v00 = cave_rings[ri][ai]
            v01 = cave_rings[ri][ai + 1]
            v11 = cave_rings[ri + 1][ai + 1]
            v10 = cave_rings[ri + 1][ai]
            f = bm.faces.new((v00, v01, v11, v10))
            f.material_index = 0
            u0, u1 = ai * 0.48, (ai + 1) * 0.48
            v0_uv, v1_uv = ri * 0.45, (ri + 1) * 0.45
            for lp, uv in zip(f.loops, ((u0, v0_uv), (u1, v0_uv), (u1, v1_uv), (u0, v1_uv))):
                lp[uv_layer].uv = uv

    # Замыкаем заднюю скальную апсиду за Алтарём (нормаль +Z, к игроку) и входную стену за спиной (нормаль -Z, вглубь)
    # Включая нижние треугольники у самой воды + сплошные скальные экраны за торцами — 0% просветов неба!
    vc_back = bm.verts.new((0.0, z_rings[-1] - 1.1, 2.1))
    vc_front = bm.verts.new((0.0, z_rings[0] + 0.8, 1.9))
    for ai in range(n_arc):
        fb = bm.faces.new((vc_back, cave_rings[-1][ai], cave_rings[-1][ai + 1]))
        fb.material_index = 0
        ff = bm.faces.new((vc_front, cave_rings[0][ai + 1], cave_rings[0][ai]))
        ff.material_index = 0
        for fc in (fb, ff):
            for lp in fc.loops:
                lp[uv_layer].uv = (lp.vert.co.x * 0.25, lp.vert.co.z * 0.25)
    # Замыкаем нижние треугольники между крайними береговыми вершинами (убирает щель закатного неба за Алтарём!)
    fb_bot = bm.faces.new((vc_back, cave_rings[-1][n_arc], cave_rings[-1][0]))
    fb_bot.material_index = 0
    ff_bot = bm.faces.new((vc_front, cave_rings[0][0], cave_rings[0][n_arc]))
    ff_bot.material_index = 0
    for fc in (fb_bot, ff_bot):
        for lp in fc.loops:
            lp[uv_layer].uv = (lp.vert.co.x * 0.25, lp.vert.co.z * 0.25)
    # Страховочные герметичные скальные экраны за задней апсидой и за входом (на случай любого ракурса камеры)
    add_quad_sd(bm, (-8.5, -1.2, -15.4), (-8.5, 6.8, -15.4), (8.5, 6.8, -15.4), (8.5, -1.2, -15.4), 0, [(0, 0), (0, 3), (6, 3), (6, 0)])
    add_quad_sd(bm, ( 8.5, -1.2,   4.2), ( 8.5, 6.8,   4.2), (-8.5, 6.8,  4.2), (-8.5, -1.2,  4.2), 0, [(0, 0), (0, 3), (6, 3), (6, 0)])

    # Тёмное каменное дно пещеры (y=-0.70) и сплошная зеркальная ПОДЗЕМНАЯ ЛАГУНА (y=-0.18)!
    add_quad_sd(bm, (-8.0, -0.70, -15.5), (8.0, -0.70, -15.5), (8.0, -0.70, 4.0), (-8.0, -0.70, 4.0), 0, [(0, 0), (8, 0), (8, 10), (0, 10)])
    add_quad_sd(bm, (-7.8, -0.18, -14.8), (7.8, -0.18, -14.8), (7.8, -0.18, 3.6), (-7.8, -0.18, 3.6), 4, [(0, 0), (8, 0), (8, 12), (0, 12)])

    # 2. СКАЛЬНЫЕ КОНТРФОРСЫ (рёбра свода по берегам) И 28 СТАЛАКТИТОВ С ПОТОЛКА!
    for cz_r, rx_r, ry_r in ((-1.0, 4.7, 4.6), (-3.8, 4.9, 4.8), (-6.6, 5.2, 5.2), (-9.2, 6.2, 6.2), (-11.8, 5.9, 6.0)):
        for sx_r in (-1, 1):
            add_beam_between(bm, (sx_r * (rx_r + 0.2), -0.65, cz_r), (sx_r * (rx_r * 0.72), ry_r * 0.68, cz_r), 0.72, 0.85, mat_idx=0, uv_scale=0.35)
            add_beam_between(bm, (sx_r * (rx_r * 0.72), ry_r * 0.68, cz_r), (sx_r * 0.65, ry_r + 0.15, cz_r), 0.62, 0.72, mat_idx=0, uv_scale=0.35)

    rng_g = random.Random(601)
    for si in range(28):
        sz_s = rng_g.uniform(-13.2, 1.4)
        dome_s = math.exp(-(((sz_s + 10.5) / 3.4) ** 2))
        max_x_s = 4.2 + 1.8 * dome_s
        sx_s = rng_g.uniform(-max_x_s, max_x_s)
        # Вычисляем высоту потолка в точке (sx_s, sz_s), чтобы сталактит рос прямо ИЗ свода!
        rx_s = 5.3 + 2.1 * dome_s
        ry_s = 4.8 + 1.9 * dome_s
        frac_x = min(0.88, abs(sx_s) / max(1.0, rx_s))
        ceil_y = -0.68 + math.sqrt(max(0.1, 1.0 - frac_x * frac_x)) * (ry_s + 0.68)
        st_len = rng_g.uniform(0.65, 1.75)
        st_r = rng_g.uniform(0.14, 0.34)
        add_cone(bm, sx_s, ceil_y - st_len * 0.45, sz_s, st_r, 0.02, st_len, segs=7, mat_idx=0, uv_scale=0.5, rot_x=math.pi)

    # 3. ДРЕВНИЙ КАМЕННЫЙ МОСТ ЧЕРЕЗ ЛАГУНУ (верх ровно на y=0.045 под ноги на y=0.050!) + КАМЕННЫЕ ОПОРЫ И БОРДЮРЫ!
    add_box(bm, 0.0, -0.055, -3.1, 2.76, 0.20, 11.4, mat_idx=1, uv_scale=0.45)  # верх моста на y=0.045!
    add_box(bm, -1.42, 0.04, -3.1, 0.16, 0.26, 11.4, mat_idx=7, uv_scale=0.5)   # левый каменный бордюр
    add_box(bm,  1.42, 0.04, -3.1, 0.16, 0.26, 11.4, mat_idx=7, uv_scale=0.5)   # правый каменный бордюр
    for pz_m in (1.4, -1.2, -3.8, -6.4, -8.4):
        for sx_m in (-1.25, 1.25):
            add_box(bm, sx_m, -0.42, pz_m, 0.44, 0.68, 0.48, mat_idx=7, uv_scale=0.5)  # каменные быки моста в воде

    # 4. 8 КАМЕННЫХ ТУМБ С ПЫЛАЮЩИМ ОГНЁМ ВДОЛЬ МОСТА (тёплый контраст против бирюзы пещеры!)
    grot_lights: list[tuple[tuple[float, float, float], tuple[float, float, float], float]] = []
    for pz_t in (-0.3, -2.9, -5.5, -7.9):
        for sx_t in (-1.52, 1.52):
            add_box(bm, sx_t, 0.22, pz_t, 0.48, 0.88, 0.48, mat_idx=1, uv_scale=0.6)
            add_box(bm, sx_t, 0.68, pz_t, 0.56, 0.10, 0.56, mat_idx=7, uv_scale=0.6)
            add_box(bm, sx_t, 0.74, pz_t, 0.44, 0.05, 0.44, mat_idx=3)  # золотой поясок
            _add_brazier_prop(bm, sx_t, 0.76, pz_t, scale=0.66, mat_iron=5, mat_flame=6, mat_gold=3)
            grot_lights.append(((sx_t, 1.38, pz_t), (1.05, 0.56, 0.20), 5.6))

    # 5. 10 КЛАСТЕРОВ СВЕТЯЩИХСЯ КРИСТАЛЛОВ КВАРЦА ПО БЕРЕГАМ ПОДЗЕМНОЙ ЛАГУНЫ!
    crystal_spots = [
        (-3.2, -0.22,  0.4, 1.15, 11), ( 3.3, -0.22,  0.2, 1.05, 12),
        (-3.6, -0.22, -2.6, 1.25, 13), ( 3.5, -0.22, -2.9, 1.18, 14),
        (-3.8, -0.22, -5.6, 1.35, 15), ( 3.9, -0.22, -5.4, 1.28, 16),
        (-4.6, -0.22, -8.8, 1.55, 17), ( 4.6, -0.22, -8.8, 1.50, 18),
        (-3.8, -0.22, -12.4, 1.45, 19), ( 3.8, -0.22, -12.4, 1.45, 20),
    ]
    for cx_k, cy_k, cz_k, cs_k, cseed in crystal_spots:
        _add_crystal_cluster(bm, cx_k, cy_k, cz_k, scale=cs_k, seed=cseed, mat_glow=2)
        grot_lights.append(((cx_k, cy_k + 0.95 * cs_k, cz_k), (0.34, 0.96, 0.96), 5.8))

    # 6. ВЕЛИЧЕСТВЕННЫЙ АЛТАРЬ ЗВЁЗДНОЙ АСТРОЛЯБИИ В КУПОЛЬНОЙ ЗАЛЕ (0, y, -10.6)!
    alt_z = -10.6
    # Широкая нижняя каменная платформа-пристань на уровне моста (y_top=0.045) для Магистра Ориона!
    add_cylinder(bm, 0.0, -0.155, alt_z, 3.25, 0.40, segs=16, mat_idx=1, uv_scale=0.45)
    # 3-ступенчатая каменная ротонда с золотыми ободами (поднимается прямо позади Магистра Ориона!)
    add_cylinder(bm, 0.0, 0.14, alt_z, 2.22, 0.20, segs=16, mat_idx=1, uv_scale=0.5)
    add_ring_sd(bm, 0.0, 0.24, alt_z, 2.22, 0.032, segs_major=24, segs_minor=6, mat_idx=3)
    add_cylinder(bm, 0.0, 0.32, alt_z, 1.82, 0.20, segs=16, mat_idx=1, uv_scale=0.5)
    add_ring_sd(bm, 0.0, 0.42, alt_z, 1.82, 0.030, segs_major=24, segs_minor=6, mat_idx=3)
    add_cylinder(bm, 0.0, 0.50, alt_z, 1.42, 0.20, segs=16, mat_idx=7, uv_scale=0.5)
    add_ring_sd(bm, 0.0, 0.60, alt_z, 1.42, 0.028, segs_major=24, segs_minor=6, mat_idx=3)
    # 6 древних колонн полукругом ротонды позади Алтаря (с золотыми базами, капителями и резной дугой-короной!)
    rot_r = 2.65
    col_pts = []
    for k_c in range(6):
        # Полукруг позади алтаря (от -155° до -25°, т.е. z < alt_z — полностью открывает Алтарь спереди!)
        ang_c = math.radians(-155 + k_c * 26.0)
        cx_c = math.cos(ang_c) * rot_r
        cz_c = alt_z + math.sin(ang_c) * rot_r
        col_pts.append((cx_c, cz_c))
        add_cylinder(bm, cx_c, 0.12, cz_c, 0.24, 0.24, segs=10, mat_idx=3)
        add_cylinder(bm, cx_c, 1.95, cz_c, 0.17, 3.46, segs=12, mat_idx=1, uv_scale=0.45)
        add_cylinder(bm, cx_c, 3.74, cz_c, 0.25, 0.18, segs=10, mat_idx=3)
    for k_c in range(len(col_pts) - 1):
        p0_c = (col_pts[k_c][0], 3.88, col_pts[k_c][1])
        p1_c = (col_pts[k_c + 1][0], 3.88, col_pts[k_c + 1][1])
        add_beam_between(bm, p0_c, p1_c, 0.34, 0.26, mat_idx=1, uv_scale=0.5)
        add_beam_between(bm, (p0_c[0], 4.04, p0_c[2]), (p1_c[0], 4.04, p1_c[2]), 0.40, 0.08, mat_idx=3)
    # Центральный восьмигранный пьедестал + 3 ОГРОМНЫХ ЗОЛОТЫХ КОЛЬЦА ВОКРУГ ПАРЯЩЕГО СВЕТЯЩЕГОСЯ КРИСТАЛЛА!
    add_cone(bm, 0.0, 0.96, alt_z, 0.72, 0.44, 0.74, segs=8, mat_idx=1, uv_scale=0.6)
    add_cylinder(bm, 0.0, 1.36, alt_z, 0.52, 0.08, segs=8, mat_idx=3)
    _add_armillary_sphere(bm, 0.0, 2.95, alt_z, scale=1.05, mat_gold=3, mat_glow=2, with_rays=True)

    lights = [
        ((0.0, 2.95, alt_z), (0.85, 1.25, 1.20), 14.5),     # сияние парящего кристалла Звёздной Астролябии!
        ((0.0, 3.60, alt_z + 1.2), (1.08, 0.88, 0.48), 10.5),# тёплый золотой отсвет на кольца и колонны ротонды
        ((0.0, 2.40, 0.8), (0.76, 0.72, 0.58), 7.8),        # мягкий свет у входа в грот и на мосту
    ] + grot_lights
    emissive_g = {2: (176, 255, 250), 6: (255, 214, 112)}
    tris = bmesh_to_cff_tris(
        bm,
        tex_names,
        lights=lights,
        ambient=(0.36, 0.44, 0.50),
        emissive_mats=emissive_g,
        ao_limit_xy=14.8,
        ao_limit_z=7.2,
    )
    bm.free()
    # Фотосканированные CC0-скалы Poly Haven по берегам подземной лагуны и за ротондой!
    from blender_cc0_props import stamp_prop
    for rx_g, rz_g, rsc_g, rrot_g in (
        (-4.5, -1.2, (2.8, 1.9, 2.8), 0.4), ( 4.6, -1.4, (2.8, 1.9, 2.8), -0.6),
        (-4.8, -6.8, (3.2, 2.2, 3.2), 1.1), ( 4.8, -6.6, (3.2, 2.2, 3.2), -1.2),
        (-4.9, -12.6, (3.6, 2.6, 3.6), 0.7), ( 4.9, -12.6, (3.6, 2.6, 3.6), -0.8),
    ):
        stamp_prop(tris, "rock", rx_g, -0.55, rz_g, scale=rsc_g, rot_y=rrot_g, ambient=(0.32, 0.46, 0.52), sun_col=(0.35, 0.62, 0.66))

    texs, meshes = merge_meshes_by_texture(tris, max_verts_per_mesh=6500)
    write_cff(os.path.join(mod_dir, "Grot.cff"), CffModel(textures=texs, meshes=meshes, build_bsp=True))
    # Walkmesh строго по каменному мосту (до начала приподнятых ступеней ротонды z=-8.65, чтобы не провалиться в лагуну!)
    walls_g = [(-1.28, -8.65, 1.28, -8.65), (1.28, -8.65, 1.28, 2.20), (1.28, 2.20, -1.28, 2.20), (-1.28, 2.20, -1.28, -8.65)]
    write_cff(os.path.join(mod_dir, "Patch_Grot.cff"), build_walkmesh_walls(walls_g))
    locs_g = [
        (1,  0.000, 0.050,  1.800, 3.142, -0.85, 0.0,  1.25, 1.70, 0.15, 1.10, "sea"),
        (4,  0.000, 0.050,  0.500, 3.142, -0.05, 0.0,  0.45, 0.10, 0.10, 0.10, "sea"),
        (11, 0.000, 0.050, -8.150, 0.000, -0.05, 0.0, -8.20, 0.10, 0.10, 0.10, "none"),
        (12,-0.750, 0.050, -7.850, 0.350, -0.80, 0.0, -7.90, 0.10, 0.10, 0.10, "none"),
    ]
    # Используем loc_kind='town' вместо 'cave', чтобы land_sector.dll не включал слепой чёрный режим факела (свод замкнут 360°, неба не видно)!
    _write_loc_file(os.path.join(loc_dir, "grot.loc"), "Grot.cff", "Patch_Grot.cff", "town", locs_g, ["tavern", "store", "shipyard", "townhall"])
    built.append("Grot.cff")

    return built


# ==============================================================================
# 3. ВСЕ 26 НОВЫХ 3D-ОСТРОВОВ В МОРЕ (MODELS/<id>.cff)
# ==============================================================================

def build_island_sea_3d(game_dir: str, isl: IslandSpec) -> dict:
    """Генерирует высокодетализированный 3D-остров в море (36x10 рельеф, фотосканы скал/утёсов Poly Haven,
    пальмовые рощи, деревянный пирс, пришвартованный корабль, порт, форт и маяк — ~3800-5000 граней!)."""
    style = isl.arch_style if isl.arch_style in STYLE_PALETTE else "synd"
    pal = STYLE_PALETTE[style]
    tex_names = [
        "gr_sand.tga",          # 0 песчаный берег
        "gr_grass.tga",         # 1 зелёные склоны
        "gr_stone_volc.tga" if isl.island_shape == "volcano" else "gr_rock.tga",  # 2 скальные вершины
        pal["stone"],           # 3 форт и маяк
        pal["facade"],          # 4 домики порта в бухте
        pal["roof"],            # 5 крыши города
        "gr_volcano_lava.tga" if isl.island_shape == "volcano" else "gr_gold_metal.tga",  # 6 кратер / шпиль маяка
        pal["beam"],            # 7 стволы пальм
        "gr_foliage.tga",       # 8 тропическая листва рощ
    ]

    bm = bmesh.new()
    # Высокодетализированная радиально-концентрическая рельефная сетка острова (36 секторов x 10 колец!)
    n_ang = 36
    n_rings = 10
    base_r = 25.5 + (isl.island_radius - 45.0) * 0.25
    rng = random.Random(isl.seed * 31)
    ph = [rng.uniform(0, 2 * math.pi) for _ in range(6)]

    def height_at(r_norm: float, ang: float) -> float:
        bay_d = math.atan2(math.sin(ang - math.pi / 2), math.cos(ang - math.pi / 2))
        bay_cut = math.exp(-((bay_d / 0.50) ** 2)) * (0.85 if r_norm > 0.35 else 0.35)
        edge = max(0.0, 1.0 - r_norm - bay_cut * 0.45)
        if edge <= 0.0:
            return -0.75
        if isl.island_shape == "volcano":
            peak = 11.2 * (edge ** 1.15)
            if r_norm < 0.22:
                peak -= (0.22 - r_norm) * 14.5
        elif isl.island_shape == "twin":
            peak = 8.4 * edge * (0.65 + 0.55 * abs(math.cos(ang + ph[0])))
        elif isl.island_shape == "plateau":
            peak = min(5.8, 10.2 * edge)
        elif isl.island_shape == "atoll":
            peak = 4.2 * math.sin(edge * math.pi)
        elif isl.island_shape == "spire":
            peak = 12.0 * (edge ** 1.65)
        else:
            peak = 7.8 * edge * (0.8 + 0.35 * math.sin(ang + ph[1]))
        # Живые хребты и эрозия рельефа (не гладкий конус!)
        peak += 0.95 * math.sin(3 * ang + ph[2]) * edge
        peak += 0.55 * math.cos(5 * ang + ph[3]) * edge
        peak += 0.32 * math.sin(9 * ang + r_norm * 6.0 + ph[4]) * (edge ** 0.7)
        return max(-0.65, peak)

    rings: list[list] = []
    c_y = height_at(0.0, 0.0)
    center_v = bm.verts.new((0.0, 0.0, c_y))
    for ri in range(1, n_rings + 1):
        rn = ri / float(n_rings)
        ring = []
        for ai in range(n_ang):
            ang = 2.0 * math.pi * ai / n_ang
            r_jit = 1.0 + 0.16 * math.sin(3 * ang + ph[0]) + 0.09 * math.cos(5 * ang + ph[1]) + 0.04 * math.sin(8 * ang + ph[5])
            rad = base_r * rn * r_jit
            x = math.cos(ang) * rad
            z = math.sin(ang) * rad
            y = height_at(rn, ang)
            ring.append(bm.verts.new((x, z, y)))
        rings.append(ring)

    uv_layer = bm.loops.layers.uv.verify()

    def make_terrain_face(verts):
        f = bm.faces.new(verts)
        avg_y = sum(v.co.z for v in verts) / len(verts)
        if avg_y < 0.80:
            f.material_index = 0  # песок
        elif avg_y < 4.0:
            f.material_index = 1  # зелень
        else:
            f.material_index = 2  # скалы
        for lp in f.loops:
            lp[uv_layer].uv = (lp.vert.co.x * 0.22, lp.vert.co.y * 0.22)

    for ai in range(n_ang):
        na = (ai + 1) % n_ang
        make_terrain_face([center_v, rings[0][na], rings[0][ai]])
    for ri in range(n_rings - 1):
        for ai in range(n_ang):
            na = (ai + 1) % n_ang
            make_terrain_face([rings[ri][ai], rings[ri][na], rings[ri + 1][na], rings[ri + 1][ai]])

    # Пышные пальмовые / кипарисовые рощи СТРОГО на вершинах зелёных склонов (соразмерны домам и без утонувших пеньков!)
    t_style = "cypress" if style == "leag" else ("pine" if style == "arma" else "palm")
    placed_trees = 0
    for ai in range(0, n_ang, 2):
        ang = 2.0 * math.pi * ai / n_ang
        # Не ставим деревья прямо в центре бухты и перед портом/фортом
        if abs(math.atan2(math.sin(ang - math.pi / 2), math.cos(ang - math.pi / 2))) < 0.42:
            continue
        ri = rng.choice([4, 5, 6])
        v_ground = rings[ri][ai].co  # (X_sd, Z_sd, Y_up)
        tx, tz, ty = v_ground.x, v_ground.y, v_ground.z
        if 1.05 <= ty <= 4.35:
            add_tree(bm, tx, tz, h=rng.uniform(1.05, 1.50), mat_trunk=7, mat_leaf=8, style=t_style, base_y=ty - 0.04, detail="low")
            placed_trees += 1
            if placed_trees % 3 == 0 and ri > 3:
                v2 = rings[ri - 1][(ai + 1) % n_ang].co
                if 1.05 <= v2.z <= 4.35:
                    add_tree(bm, v2.x, v2.y, h=rng.uniform(0.95, 1.32), mat_trunk=7, mat_leaf=8, style=t_style, base_y=v2.z - 0.04, detail="low")

    # Портовый город, каменный мол-пристань, маяк и бастион на южном берегу бухты
    if isl.city_id:
        for idx, (hx, hz, hw, hh) in enumerate([
            (-4.2, 9.6, 1.5, 1.2), (-2.2, 8.8, 1.7, 1.4), (0.0, 8.2, 2.2, 1.8),
            (2.2, 8.8, 1.6, 1.3), (4.2, 9.6, 1.5, 1.2), (-1.1, 7.2, 1.6, 1.5), (1.3, 7.3, 1.5, 1.4),
        ]):
            add_box(bm, hx, hh * 0.5 + 0.35, hz, hw, hh, 1.3, mat_idx=4, uv_scale=0.6)
            add_cone(bm, hx, hh + 0.72, hz, hw * 0.76, 0.1, 0.75, segs=4, mat_idx=5)
        # Ровный каменный портовый мол в центре бухты (без кривых торчащих деревянных свай!)
        add_box(bm, -2.4, 0.12, 11.4, 1.05, 0.55, 3.4, mat_idx=3, uv_scale=0.45)
        add_box(bm,  2.4, 0.12, 11.4, 1.05, 0.55, 3.4, mat_idx=3, uv_scale=0.45)
        add_cylinder(bm, -2.4, 0.52, 12.9, 0.22, 0.45, segs=8, mat_idx=6)
        add_cylinder(bm,  2.4, 0.52, 12.9, 0.22, 0.45, segs=8, mat_idx=6)
        if isl.fort_guns > 0:
            add_cylinder(bm, 6.4, 1.2, 11.4, 2.5, 2.5, segs=10, mat_idx=3, uv_scale=0.4)
            add_cylinder(bm, 6.4, 2.8, 11.4, 1.2, 1.3, segs=10, mat_idx=3, uv_scale=0.4)
        add_cylinder(bm, -6.5, 2.3, 11.8, 0.78, 4.6, segs=10, mat_idx=3, uv_scale=0.4)
        add_cone(bm, -6.5, 5.05, 11.8, 0.88, 0.08, 1.15, segs=10, mat_idx=6)

    if isl.island_shape == "volcano":
        add_cylinder(bm, 0.0, c_y + 0.25, 0.0, 2.4, 0.4, segs=10, mat_idx=6)

    tris = bmesh_to_cff_tris(
        bm,
        tex_names,
        lights=[],
        ambient=(0.44, 0.43, 0.40),
        sun_dir=(0.48, 0.78, -0.40),
        sun_col=(0.66, 0.62, 0.54),
    )
    bm.free()

    # ХУДОЖЕСТВЕННЫЕ ЗАМКНУТЫЕ CC0 ФОТОСКАНЫ СКАЛ (coast_rocks_05 — без просвечивающих с тыла односторонних корок cliff2!)
    from blender_cc0_props import stamp_prop
    # Два мощных замкнутых скальных мыса по флангам бухты (чисто отодвинуты от форта и маяка!)
    stamp_prop(tris, "rock", -14.2, -0.55, 11.4, scale=(10.5, 6.2, 9.5), rot_y=0.45)
    stamp_prop(tris, "rock",  14.4, -0.55, 11.2, scale=(10.5, 6.2, 9.5), rot_y=-0.65)
    # Прибрежные рифы и замкнутые утёсы по периметру острова
    for r_ang in (0.05, 3.05, 4.05, 5.45):
        rr = base_r * 0.88
        stamp_prop(tris, "rock", math.cos(r_ang) * rr, -0.48, math.sin(r_ang) * rr, scale=(7.2, 4.8, 7.2), rot_y=r_ang)

    texs, meshes = merge_meshes_by_texture(tris, max_verts_per_mesh=6500)
    out_p = os.path.join(game_dir, "RESOURCE", "MODELS", f"{isl.id}.cff")
    st = write_cff(out_p, CffModel(textures=texs, meshes=meshes, build_bsp=True))
    return {"island": isl.id, "faces": st["faces"]}


def main():
    argv = sys.argv
    extra = argv[argv.index("--") + 1 :] if "--" in argv else []
    skip_islands = "--skip-islands" in extra
    only_interiors = "--only-interiors" in extra
    pos_args = [a for a in extra if not a.startswith("--")]
    target_game = pos_args[0] if pos_args else str(Path(__file__).resolve().parent.parent / "Game")

    clear_scene()
    city_cnt = dead_cnt = isl_cnt = 0
    if not only_interiors:
        for isl in ISLANDS:
            if not skip_islands and not isl.coast_template:
                build_island_sea_3d(target_game, isl)
                isl_cnt += 1
            if isl.city_id and isl.city_id != "Grot":
                build_city_3d(target_game, isl, dead_version=False)
                city_cnt += 1
                if isl.has_dead_version:
                    build_city_3d(target_game, isl, dead_version=True)
                    dead_cnt += 1

    interiors = build_all_interiors(target_game)
    print(f"[WORLD3D] Complete! 3D Islands={isl_cnt}, New 3D Cities={city_cnt}, Dead Cities={dead_cnt}, New 3D Interiors={len(interiors)} ({interiors})")


if __name__ == "__main__":
    main()
