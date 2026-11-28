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
    add_box,
    add_cone,
    add_cylinder,
    add_quad_sd,
    bmesh_to_cff_tris,
    build_walkmesh_walls,
    clear_scene,
)


# Палитра текстур по 4 архитектурным стилям новых сил
STYLE_PALETTE = {
    "synd": {
        "ground": "gr_cobble.tga",
        "stone": "gr_stone_warm.tga",
        "facade": "gr_facade_synd.tga",
        "roof": "gr_roof_jade.tga",
        "wood": "gr_wood_oak.tga",
        "beam": "gr_wood_beam.tga",
        "banner": "gr_banner_synd.tga",
        "tent": "gr_tent_gold.tga",
        "floor_int": "gr_marble_gold.tga",
        "sun_col": (0.70, 0.64, 0.50),
        "ambient": (0.40, 0.37, 0.32),
    },
    "leag": {
        "ground": "gr_stone_white.tga",
        "stone": "gr_stone_white.tga",
        "facade": "gr_facade_leag.tga",
        "roof": "gr_roof_slate.tga",
        "wood": "gr_wood_oak.tga",
        "beam": "gr_wood_dark.tga",
        "banner": "gr_banner_leag.tga",
        "tent": "gr_tent_blue.tga",
        "floor_int": "gr_marble_floor.tga",
        "sun_col": (0.68, 0.70, 0.72),
        "ambient": (0.42, 0.43, 0.45),
    },
    "arma": {
        "ground": "gr_stone_dark.tga",
        "stone": "gr_stone_volc.tga",
        "facade": "gr_facade_arma.tga",
        "roof": "gr_roof_crimson.tga",
        "wood": "gr_wood_dark.tga",
        "beam": "gr_iron_dark.tga",
        "banner": "gr_banner_arma.tga",
        "tent": "gr_tent_gold.tga",
        "floor_int": "gr_stone_dark.tga",
        "sun_col": (0.72, 0.56, 0.44),
        "ambient": (0.36, 0.31, 0.29),
    },
    "mist": {
        "ground": "gr_cobble.tga",
        "stone": "gr_stone_dark.tga",
        "facade": "gr_facade_mist.tga",
        "roof": "gr_roof_terra.tga",
        "wood": "gr_wood_dark.tga",
        "beam": "gr_wood_beam.tga",
        "banner": "gr_banner_mist.tga",
        "tent": "gr_tent_gold.tga",
        "floor_int": "gr_wood_dark.tga",
        "sun_col": (0.62, 0.58, 0.50),
        "ambient": (0.36, 0.35, 0.34),
    },
}


# ==============================================================================
# МОДУЛЬНЫЕ 3D-ЭЛЕМЕНТЫ АРХИТЕКТУРЫ (балконы, пушки, деревья, корабли, шатры)
# ==============================================================================

def add_tree(bm, x, z, h=2.4, mat_trunk=5, mat_leaf=10, style="palm", base_y=0.0):
    """Добавляет органическую 3D-пальму (изогнутый ствол + 8 плавно поникающих листьев-дуг без коробок) или кипарис."""
    if style == "cypress":
        add_cylinder(bm, x, base_y + h * 0.20, z, 0.12, h * 0.40, segs=8, mat_idx=mat_trunk)
        add_cone(bm, x, base_y + h * 0.50, z, 0.54, 0.34, h * 0.36, segs=10, mat_idx=mat_leaf)
        add_cone(bm, x, base_y + h * 0.78, z, 0.38, 0.05, h * 0.56, segs=10, mat_idx=mat_leaf)
    else:
        segs_n = 5
        k_h = max(0.52, h / 2.4)
        dx_step = (0.070 if x >= 0 else -0.070) * k_h
        cx_t, cz_t = x, z
        seg_h = (h * 0.86) / segs_n
        for si in range(segs_n):
            r_bot = (0.11 - si * 0.014) * k_h
            cy = base_y + (si + 0.5) * seg_h
            add_cone(bm, cx_t, cy, cz_t, r_bot, r_bot * 0.85, seg_h + 0.04 * k_h, segs=8, mat_idx=mat_trunk)
            cx_t += dx_step * (0.35 + si * 0.28)
        # 7 изящных ниспадающих пальмовых вай из сужающихся треугольных сегментов (никаких плоских коробок!)
        top_y = base_y + h * 0.86
        uv_layer = bm.loops.layers.uv.verify()
        for k in range(7):
            ang = k * (2.0 * math.pi / 7.0) + (x * 0.3)
            ca, sa = math.cos(ang), math.sin(ang)
            px, pz = -sa, ca  # перпендикуляр к направлению листа
            # 4 точки вдоль дуги листа (поднимается, затем плавно поникает вниз!)
            r_pts = (0.03 * k_h, 0.42 * (h / 2.5), 0.86 * (h / 2.5), 1.24 * (h / 2.5))
            y_pts = (0.03 * k_h, 0.26 * (h / 2.5), 0.12 * (h / 2.5), -0.24 * (h / 2.5))
            w_pts = (0.07 * k_h, 0.21 * (h / 2.5), 0.15 * (h / 2.5), 0.02 * k_h)
            rings_l = []
            for rr, yy, ww in zip(r_pts, y_pts, w_pts):
                bx, by, bz = cx_t + ca * rr, top_y + yy, cz_t + sa * rr
                # bmesh хранит (X_sd, Z_sd, Y_up)
                vL = bm.verts.new((bx - px * ww, bz - pz * ww, by - ww * 0.18))
                vM = bm.verts.new((bx,           bz,           by + ww * 0.10))
                vR = bm.verts.new((bx + px * ww, bz + pz * ww, by - ww * 0.18))
                rings_l.append((vL, vM, vR))
            for si in range(len(rings_l) - 1):
                aL, aM, aR = rings_l[si]
                bL, bM, bR = rings_l[si + 1]
                for quad in ((aL, aM, bM, bL), (aM, aR, bR, bM), (bL, bM, aM, aL), (bM, bR, aR, aM)):
                    try:
                        f = bm.faces.new(quad)
                        f.material_index = mat_leaf
                        for lp in f.loops:
                            lp[uv_layer].uv = (lp.vert.co.x * 0.6, lp.vert.co.y * 0.6)
                    except ValueError:
                        pass
        add_cone(bm, cx_t, top_y + 0.12 * k_h, cz_t, 0.18 * k_h, 0.04 * k_h, 0.20 * k_h, segs=8, mat_idx=mat_leaf)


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
    # 1. Каменный цоколь
    add_box(bm, cx, 0.24, cz, w + 0.16, 0.48, d + 0.16, mat_idx=mat_stone, uv_scale=0.38, rot_z=rot_z)
    # 2. Основной корпус (оптимальный uv_scale=0.25 под 512px арочные окна и лепнину!)
    eff_h = h * (0.62 if ruined else 1.0)
    add_box(bm, cx, eff_h * 0.5, cz, w, eff_h, d, mat_idx=mat_facade, uv_scale=0.26, rot_z=rot_z)
    # 3. Угловые скруглённые каменные пилястры
    for sx in (-1, 1):
        for sz in (-1, 1):
            px = cx + (sx * w * 0.5) * c - (sz * d * 0.5) * s
            pz = cz + (sx * w * 0.5) * s + (sz * d * 0.5) * c
            add_cylinder(bm, px, eff_h * 0.5, pz, 0.15, eff_h + 0.04, segs=8, mat_idx=mat_stone, uv_scale=0.35)
    # 4. Межэтажный и верхний карниз
    if eff_h > 1.8:
        add_box(bm, cx, eff_h * 0.52, cz, w + 0.18, 0.08, d + 0.18, mat_idx=mat_stone, uv_scale=0.4, rot_z=rot_z)
    add_box(bm, cx, eff_h + 0.06, cz, w + 0.34, 0.13, d + 0.34, mat_idx=mat_beam, uv_scale=0.45, rot_z=rot_z)

    # 5. Крыша с объёмной средиземноморской черепицей + дымовая труба
    if not ruined:
        add_cone(bm, cx, eff_h + 0.12 + roof_h * 0.5, cz, max(w, d) * 0.74, 0.16, roof_h, segs=4, mat_idx=mat_roof, uv_scale=0.48)
        add_box(bm, cx + 0.32 * w * c, eff_h + roof_h * 0.72, cz + 0.32 * w * s, 0.36, 0.85, 0.36, mat_idx=mat_stone, uv_scale=0.45)
        if with_dome:
            add_cylinder(bm, cx, eff_h + roof_h + 0.35, cz, 0.92, 0.72, segs=16, mat_idx=mat_stone, uv_scale=0.4)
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
        add_box(bm, bx, by, bz, bw, 0.08, 0.38, mat_idx=mat_stone, uv_scale=0.5, rot_z=door_rot)
        add_box(bm, bx + nx * 0.16, by + 0.30, bz + nz * 0.16, bw, 0.05, 0.05, mat_idx=mat_beam, rot_z=door_rot)
        for frac in (-0.42, -0.14, 0.14, 0.42):
            sx_b = bx + nx * 0.16 - nz * (bw * frac)
            sz_b = bz + nz * 0.16 + nx * (bw * frac)
            add_cylinder(bm, sx_b, by + 0.16, sz_b, 0.025, 0.28, segs=6, mat_idx=mat_stone)

    # 8. Парадный портик с 14-гранными колоннами, базами и капителями (для Резиденций / Бирж)
    if with_portico:
        for side in (-1.25, -0.45, 0.45, 1.25):
            px = cx + nx * (front_dist + 0.72) - nz * side
            pz = cz + nz * (front_dist + 0.72) + nx * side
            add_cylinder(bm, px, 0.10, pz, 0.20, 0.20, segs=12, mat_idx=mat_stone)
            add_cylinder(bm, px, eff_h * 0.39, pz, 0.13, eff_h * 0.74, segs=14, mat_idx=mat_stone, uv_scale=0.35)
            add_cylinder(bm, px, eff_h * 0.74, pz, 0.19, 0.14, segs=12, mat_idx=mat_stone)
        add_box(bm, cx + nx * (front_dist + 0.72), eff_h * 0.80, cz + nz * (front_dist + 0.72), 3.15, 0.20, 0.52, mat_idx=mat_stone, uv_scale=0.4, rot_z=door_rot)

    # 9. Вертикальный штандарт фракции на фасаде
    if with_banner and not ruined:
        flx = cx + nx * (front_dist + 0.10) - nz * 0.95
        flz = cz + nz * (front_dist + 0.10) + nx * 0.95
        add_box(bm, flx, eff_h * 0.68, flz, 0.72, 1.28, 0.06, mat_idx=mat_banner, uv_scale=0.75, rot_z=door_rot)


# ==============================================================================
# 1. ГЕНЕРАТОР 22 НОВЫХ 3D-ГОРОДОВ (+ 9 DEAD_CITY_*)
# ==============================================================================

def build_city_3d(game_dir: str, isl: IslandSpec, dead_version: bool = False) -> dict:
    style = isl.arch_style if isl.arch_style in STYLE_PALETTE else "synd"
    pal = STYLE_PALETTE[style]
    rng = random.Random(isl.seed * (7 if dead_version else 1))

    tex_names = [
        pal["ground"],                                            # 0 брусчатка
        "gr_ruins_char.tga" if dead_version else pal["stone"],    # 1 камень / стены / башни
        "gr_ruins_char.tga" if dead_version else pal["facade"],   # 2 фасады
        "gr_ruins_char.tga" if dead_version else pal["roof"],     # 3 крыши
        pal["wood"],                                              # 4 дерево / двери / пирс
        pal["beam"],                                              # 5 балки / карнизы
        pal["banner"],                                            # 6 знамя фракции
        "gr_water_fnt.tga",                                       # 7 вода фонтана / фонарь маяка
        "gr_grass.tga",                                           # 8 склоны / холмы
        "gr_gold_metal.tga",                                      # 9 золото / шпили
        "gr_foliage.tga",                                         # 10 листва деревьев
        "gr_iron_dark.tga",                                       # 11 пушки / решётки
        pal["tent"],                                              # 12 шатры / паруса
        "gr_sea_port.tga",                                        # 13 морская бухта за пирсом
    ]
    bm = bmesh.new()
    layout = isl.layout_variant % 6

    # 1. Покрытие главной площади (крупный естественный тайл 512px булыжника 8x7) + склоны + морская бухта
    add_quad_sd(bm, (-11.0, 0.0, -11.0), (11.0, 0.0, -11.0), (11.0, 0.0, 8.2), (-11.0, 0.0, 8.2), 0, [(0, 0), (8, 0), (8, 7), (0, 7)])
    # Зелёные склоны и скалы с запада, севера и востока (чтобы за домами был рельеф, а не пустота!)
    add_quad_sd(bm, (-36.0, -0.06, -36.0), (36.0, -0.06, -36.0), (36.0, -0.06, 8.5), (-36.0, -0.06, 8.5), 8, [(0, 0), (14, 0), (14, 14), (0, 14)])
    # Морская гладь гавани с юга (до самого горизонта Z=145 — без чёрной полоски в створе морских ворот!)
    add_quad_sd(bm, (-125.0, -0.35, 8.0), (125.0, -0.35, 8.0), (125.0, -0.35, 145.0), (-125.0, -0.35, 145.0), 13, [(0, 0), (36, 0), (36, 36), (0, 36)])

    # 2. 360° ЗАМКНУТЫЙ ГОРИЗОНТ: сплошные крепостные стены, фоновые кварталы и скальные холмы!
    # Сплошная северная/западная/восточная крепостная стена позади зданий (высота 3.4..4.4 — напрочь закрывает чёрный горизонт!)
    wall_h = 3.8 if style == "arma" else 3.2
    add_box(bm, 0.0, wall_h * 0.5, -12.6, 26.0, wall_h, 1.4, mat_idx=1, uv_scale=0.35)
    add_box(bm, -12.6, wall_h * 0.5, -2.2, 1.4, wall_h, 21.5, mat_idx=1, uv_scale=0.35)
    add_box(bm,  12.6, wall_h * 0.5, -2.2, 1.4, wall_h, 21.5, mat_idx=1, uv_scale=0.35)
    # Высокие зелёно-каменные холмы острова за стенами (с севера, северо-запада и северо-востока!)
    for hx, hz, hr, hh in [
        (-18.5, -18.0, 9.5, 8.5), (0.0, -22.0, 12.0, 10.5), (18.5, -18.0, 9.5, 8.8),
        (-21.0, -3.0, 8.5, 7.2), (21.0, -3.0, 8.5, 7.6),
        (-19.0, 10.5, 7.0, 5.4), (19.0, 10.5, 7.0, 5.8),
    ]:
        add_cone(bm, hx, hh * 0.45, hz, hr, hr * 0.25, hh, segs=9, mat_idx=8, uv_scale=0.2)
    # Дальние молы-волнорезы бухты на юге (закрывают горизонт слева и справа в море!)
    add_box(bm, -16.0, 0.9, 15.5, 14.0, 2.2, 2.8, mat_idx=1, uv_scale=0.3, rot_z=math.radians(24))
    add_box(bm,  16.0, 0.9, 15.5, 14.0, 2.2, 2.8, mat_idx=1, uv_scale=0.3, rot_z=math.radians(-24))

    # 3. ЦЕНТР ПЛОЩАДИ (аккуратный компактный центр в z=-0.95 — не лезет в камеру у входа во Дворец!)
    cz_fnt = -0.95
    center_obs_r = 1.42
    if layout in (0, 2):
        # Изящный 16-гранный мраморный ФОНТАН с нижней чашей, резной колонной, раскрытой верхней ЧАШЕЙ и золотым шпилем
        add_cylinder(bm, 0.0, 0.14, cz_fnt, 1.24, 0.28, segs=16, mat_idx=1, uv_scale=0.45)
        add_cylinder(bm, 0.0, 0.29, cz_fnt, 1.08, 0.04, segs=16, mat_idx=7)
        add_cone(bm, 0.0, 0.62, cz_fnt, 0.30, 0.18, 0.68, segs=14, mat_idx=1, uv_scale=0.5)
        # Верхняя чаша раскрывается ВВЕРХ (r_bottom=0.18 -> r_top=0.52), чтобы вода лежала внутри чаши!
        add_cone(bm, 0.0, 1.03, cz_fnt, 0.18, 0.52, 0.18, segs=16, mat_idx=1)
        add_cylinder(bm, 0.0, 1.12, cz_fnt, 0.44, 0.025, segs=16, mat_idx=7)
        add_cone(bm, 0.0, 1.32, cz_fnt, 0.10, 0.02, 0.36, segs=12, mat_idx=9)
    elif layout in (1, 4):
        # Памятник-ОБЕЛИСК мореходам / компас-арка
        add_box(bm, 0.0, 0.22, cz_fnt, 2.1, 0.44, 2.1, mat_idx=1, uv_scale=0.7)
        add_box(bm, 0.0, 0.60, cz_fnt, 1.35, 0.36, 1.35, mat_idx=1, uv_scale=0.7)
        add_cone(bm, 0.0, 2.10, cz_fnt, 0.54, 0.14, 2.65, segs=4, mat_idx=1, uv_scale=0.5)
        add_cone(bm, 0.0, 3.60, cz_fnt, 0.22, 0.02, 0.42, segs=8, mat_idx=9)
    else:
        # Оживленный РЫНОЧНЫЙ ОСТРОВ с двумя шатрами и флагштоком
        add_market_stall(bm, -0.92, cz_fnt, rot_z=0.15, mat_wood=4, mat_beam=5, mat_tent=12)
        add_market_stall(bm,  0.92, cz_fnt, rot_z=-0.15, mat_wood=4, mat_beam=5, mat_tent=12)
        add_cylinder(bm, 0.0, 1.65, cz_fnt, 0.08, 3.3, segs=6, mat_idx=5)
        add_box(bm, 0.42, 2.9, cz_fnt, 0.85, 0.56, 0.04, mat_idx=6)
        center_obs_r = 1.92

    # 4. ГЛАВНЫЕ ЗДАНИЯ ГОРОДА (север = Резиденция/Биржа, запад = Таверна+Магазин, восток = Верфь+Склады)
    # Север: Резиденция / Дворец / Цитадель
    th_h = 3.5 if style in ("synd", "leag") else 3.8
    add_detailed_building(
        bm, 0.0, -7.8, 6.8, th_h, 4.0, roof_h=1.55,
        with_portico=True, with_balcony=True, with_banner=True,
        with_dome=(style in ("synd", "leag")), ruined=dead_version,
    )
    # Боковые флигели, замыкающие северную стену слева и справа от Резиденции
    add_detailed_building(bm, -7.2, -8.2, 4.4, 2.7, 3.6, roof_h=1.2, ruined=dead_version)
    add_detailed_building(bm,  7.2, -8.2, 4.4, 2.7, 3.6, roof_h=1.2, ruined=dead_version)

    # Запад: Таверна (северо-запад) + Магазин (юго-запад)
    add_detailed_building(bm, -7.6, -2.6, 4.0, 2.45, 4.4, roof_h=1.15, with_banner=True, ruined=dead_version)
    add_detailed_building(bm, -7.6,  3.2, 4.0, 2.65, 4.4, roof_h=1.20, ruined=dead_version)
    # Восток: Верфь (северо-восток) + Торговый склад (юго-восток)
    add_detailed_building(bm,  7.6, -2.6, 4.0, 2.55, 4.4, roof_h=1.15, ruined=dead_version)
    add_detailed_building(bm,  7.6,  3.2, 4.0, 2.35, 4.4, roof_h=1.10, with_banner=True, ruined=dead_version)

    # 5. НАБЕРЕЖНАЯ, МОРСКИЕ ВОРОТА, МАЯК, ПУШКИ, ПИРС И ПРИШВАРТОВАННЫЙ КОРАБЛЬ!
    # Каменный парапет набережной с пушками на бастионах
    add_box(bm, -5.6, 0.48, 7.6, 7.6, 0.96, 0.80, mat_idx=1, uv_scale=0.5)
    add_box(bm,  5.6, 0.48, 7.6, 7.6, 0.96, 0.80, mat_idx=1, uv_scale=0.5)
    # Арка морских ворот (проход на пирс X=0, Z=7.6)
    add_box(bm, -1.75, 1.50, 7.6, 0.95, 3.0, 1.25, mat_idx=1, uv_scale=0.5)
    add_box(bm,  1.75, 1.50, 7.6, 0.95, 3.0, 1.25, mat_idx=1, uv_scale=0.5)
    add_box(bm,  0.00, 2.85, 7.6, 4.60, 0.72, 1.35, mat_idx=1, uv_scale=0.5)
    if not dead_version:
        add_box(bm, 0.0, 3.65, 7.6, 0.85, 0.95, 0.08, mat_idx=6)  # знамя над воротами!
        # Уникальные архитектурные доминанты 4 держав (чтобы города 4 фракций мгновенно отличались с первого взгляда!)
        if style == "synd":
            # Золотой Синдикат: золотой триумфальный фриз и шпиль над морскими воротами + парадные обелиски
            add_box(bm, 0.0, 3.24, 7.6, 4.82, 0.16, 1.48, mat_idx=9)
            add_cone(bm, -1.75, 3.45, 7.6, 0.34, 0.04, 0.72, segs=8, mat_idx=9)
            add_cone(bm,  1.75, 3.45, 7.6, 0.34, 0.04, 0.72, segs=8, mat_idx=9)
        elif style == "leag":
            # Лига Маяков: высокая башня-обсерватория с золотым часовым циферблатом и острым шпилем
            clock_x = -9.4 if layout % 2 == 0 else 9.4
            add_box(bm, clock_x, 5.8, -9.8, 2.2, 5.2, 2.2, mat_idx=1, uv_scale=0.4)
            add_cylinder(bm, clock_x, 7.2, -8.65, 0.62, 0.10, segs=14, mat_idx=9)  # светящийся циферблат часов
            add_cone(bm, clock_x, 9.6, -9.8, 1.45, 0.04, 2.6, segs=8, mat_idx=3)
        elif style == "arma":
            # Железная Армада: суровые каменные мерлоны на парапете + портовый кран с железной стрелой у гавани!
            for mx in (-8.2, -6.8, -5.4, -3.6, 3.6, 5.4, 6.8, 8.2):
                add_box(bm, mx, 1.12, 7.6, 0.56, 0.36, 0.84, mat_idx=1, uv_scale=0.6)
            crane_x = -6.2 if layout % 2 == 0 else 6.2
            add_box(bm, crane_x, 2.2, 8.4, 0.42, 4.4, 0.42, mat_idx=5)
            add_box(bm, crane_x, 3.8, 9.8, 0.24, 0.28, 3.6, mat_idx=11)
            add_cylinder(bm, crane_x, 2.6, 11.3, 0.04, 2.4, segs=6, mat_idx=11)
        elif style == "mist":
            # Братство Туманов: деревянные дозорные вышки с горящими жаровнями на флангах набережной
            for wx in (-7.2, 7.2):
                for sx_w in (-0.55, 0.55):
                    for sz_w in (-0.55, 0.55):
                        add_box(bm, wx + sx_w, 2.0, 7.6 + sz_w, 0.14, 4.0, 0.14, mat_idx=5)
                add_box(bm, wx, 3.8, 7.6, 1.55, 0.16, 1.55, mat_idx=4)
                add_cylinder(bm, wx, 4.12, 7.6, 0.38, 0.32, segs=8, mat_idx=11)
                add_cone(bm, wx, 4.42, 7.6, 0.30, 0.04, 0.42, segs=8, mat_idx=9)  # огонь маячной жаровни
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
        bh = 5.6 if style == "arma" else 4.8
        add_cylinder(bm, bx, bh * 0.5, bz, 1.55, bh, segs=10, mat_idx=1, uv_scale=0.4)
        if not dead_version:
            add_cone(bm, bx, bh + 0.75, bz, 1.72, 0.10, 1.5, segs=10, mat_idx=3)

    # 6. ЖИВЫЕ ДЕТАЛИ: рыночные лавки, фонарные столбы и плавные пальмы/кипарисы!
    tree_style = "cypress" if style in ("leag", "arma") else "palm"
    for tx, tz in [(-4.7, -5.4), (4.7, -5.4), (-5.2, 6.2), (5.2, 6.2)]:
        add_tree(bm, tx, tz, h=rng.uniform(2.5, 3.2), style=tree_style)
    if layout not in (3, 5):
        add_market_stall(bm, -4.6, 5.2, rot_z=0.4, mat_wood=4, mat_beam=5, mat_tent=12)
        add_market_stall(bm,  4.6, 5.2, rot_z=-0.4, mat_wood=4, mat_beam=5, mat_tent=12)

    for lx, lz in [(-3.3, -3.3), (3.3, -3.3), (-3.3, 3.3), (3.3, 3.3)]:
        add_cylinder(bm, lx, 0.12, lz, 0.14, 0.24, segs=8, mat_idx=1)
        add_cylinder(bm, lx, 1.05, lz, 0.055, 1.75, segs=8, mat_idx=11)

    lights = [
        ((-3.3, 2.1, -3.3), (0.55, 0.44, 0.28), 6.0),
        (( 3.3, 2.1, -3.3), (0.55, 0.44, 0.28), 6.0),
        ((-3.3, 2.1,  3.3), (0.55, 0.44, 0.28), 6.0),
        (( 3.3, 2.1,  3.3), (0.55, 0.44, 0.28), 6.0),
    ]
    amb = pal["ambient"] if not dead_version else (0.28, 0.24, 0.22)
    scol = pal["sun_col"] if not dead_version else (0.45, 0.36, 0.30)
    tris = bmesh_to_cff_tris(
        bm,
        tex_names,
        lights=lights,
        ambient=amb,
        sun_dir=(0.46, 0.78, -0.42),
        sun_col=scol,
    )
    bm.free()

    # 7. ХУДОЖЕСТВЕННЫЕ CC0 3D-ПРОПСЫ POLY HAVEN В ГОРОДЕ (0 коробок!):
    from blender_cc0_props import stamp_prop
    # 4 настоящие 3D-пушки с колёсами и ядрами на набережной
    for cx in (-4.4, -2.9, 2.9, 4.4):
        stamp_prop(tris, "cannon", cx, 0.96, 7.6, scale=0.68, rot_y=0.0, ambient=amb, sun_col=scol)
    # Резные бочки, ящики и сундук с грузом по бокам площади и на пирсе
    for bx, bz in ((-4.6, 0.35), (-4.2, 0.85), (4.6, 0.35), (4.2, 0.85), (-1.1, 10.4), (1.1, 11.8)):
        stamp_prop(tris, "barrel", bx, 0.0, bz, scale=0.62, rot_y=bx + bz, ambient=amb, sun_col=scol)
    for kx, kz, kr in ((-4.8, 0.95, 0.3), (4.8, 0.95, -0.4), (1.1, 10.6, 0.2)):
        stamp_prop(tris, "crate", kx, 0.0, kz, scale=0.52, rot_y=kr, ambient=amb, sun_col=scol)
    stamp_prop(tris, "chest", -4.4, 0.0, -0.35, scale=0.46, rot_y=0.9, ambient=amb, sun_col=scol)
    # 4 резных деревянных фонаря Poly Haven на уличных столбах
    for lx, lz in [(-3.3, -3.3), (3.3, -3.3), (-3.3, 3.3), (3.3, 3.3)]:
        stamp_prop(tris, "lantern", lx, 1.90, lz, scale=0.42, rot_y=0.4, ambient=(0.85, 0.72, 0.42), sun_col=(0.4, 0.3, 0.15))
    # НАСТОЯЩИЙ ПРИШВАРТОВАННЫЙ AAA-КОРАБЛЬ У ПИРСА В ГАВАНИ!
    ship_x = 4.9 if layout % 2 == 0 else -4.9
    stamp_prop(tris, "moored_ship", ship_x, -0.45, 13.4, scale=9.2, rot_y=math.radians(78 if layout % 2 == 0 else 102), ambient=amb, sun_col=scol)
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
    locs = [
        (1,  0.000, 0.000,  9.600, 3.142, -1.35, 0.0,  7.40, 2.70, 0.20, 4.80, "sea"),
        (4,  0.000, 0.000,  5.400, 3.142, -0.05, 0.0,  5.35, 0.10, 0.10, 0.10, "sea"),
        (1, -4.700, 0.000, -2.600, 1.571, -5.05, 0.0, -3.20, 0.80, 0.15, 1.20, "tavern"),
        (4, -3.900, 0.000, -2.600, 1.571, -3.95, 0.0, -2.65, 0.10, 0.10, 0.10, "tavern"),
        (1, -4.700, 0.000,  3.200, 1.571, -5.05, 0.0,  2.60, 0.80, 0.15, 1.20, "store"),
        (4, -3.900, 0.000,  3.200, 1.571, -3.95, 0.0,  3.15, 0.10, 0.10, 0.10, "store"),
        (1,  4.700, 0.000, -2.600, 4.712,  4.25, 0.0, -3.20, 0.80, 0.15, 1.20, "shipyard"),
        (4,  3.900, 0.000, -2.600, 4.712,  3.85, 0.0, -2.65, 0.10, 0.10, 0.10, "shipyard"),
        (1,  0.000, 0.000, -4.800, 0.000, -0.75, 0.0, -5.15, 1.50, 0.15, 0.80, "townhall"),
        (4,  0.000, 0.000, -4.000, 0.000, -0.05, 0.0, -4.05, 0.10, 0.10, 0.10, "townhall"),
    ]
    # Точки прогулок (type=3) строго в выпуклом южном променаде (z >= 0.85),
    # поэтому прямые маршруты zombi.dll НИКОГДА не пересекают фонтан/обелиск в (0, -1.75)!
    walk_spots = [
        (-3.6,  1.2, 1.2), ( 3.6,  1.2, 5.0),
        (-3.4,  2.8, 0.9), ( 3.4,  2.8, 5.3),
        (-2.8,  4.4, 0.4), ( 2.8,  4.4, 5.8),
        (-1.4,  5.6, 0.1), ( 1.4,  5.6, 6.1),
        ( 0.0,  2.4, 3.1), ( 0.0,  4.6, 0.0),
    ]
    for gx, gz, ga in walk_spots:
        locs.append((3, gx, 0.0, gz, ga, gx - 0.05, 0.0, gz - 0.05, 0.10, 0.10, 0.10, "none"))
    # Статичные посты стражи и квестовых NPC (type=5 и type=11) по северным флангам и у ворот
    static_spots = [
        (5,  -3.6, -3.9, 0.6), (5,   3.6, -3.9, 5.6),
        (5,  -1.6,  6.2, 3.1), (5,   1.6,  6.2, 3.1),
        (11, -1.5, -4.2, 0.0), (11,  1.5, -4.2, 0.0),
    ]
    for lt, gx, gz, ga in static_spots:
        locs.append((lt, gx, 0.0, gz, ga, gx - 0.05, 0.0, gz - 0.05, 0.10, 0.10, 0.10, "none"))

    lines = [
        f"{prefix}.cff", f"Patch_{prefix}.cff", "cam_twn", "town",
        f"tavern_{suf}", f"store_{suf}", f"shipyard_{suf}", th_loc,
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
        X0, X1, Z0, Z1, H = -2.6, 2.6, -3.4, 2.8, 2.45
        _build_room_shell(bm, X0, X1, Z0, Z1, H, 0, 1, 4)
        for sx in (-1, 1):
            for sz in (-1, 1):
                add_box(bm, sx * 2.38, H * 0.5, (Z1 - 0.22) if sz > 0 else (Z0 + 0.22), 0.65, H, 0.65, mat_idx=1, rot_z=math.pi / 4)
        for cx in (-1.35, 1.35):
            for cz in (-1.35, 1.05):
                add_cylinder(bm, cx, 0.14, cz, 0.22, 0.28, segs=10, mat_idx=1)
                add_cylinder(bm, cx, H * 0.5, cz, 0.15, H - 0.4, segs=10, mat_idx=1)
                add_box(bm, cx, H - 0.16, cz, 0.42, 0.22, 0.42, mat_idx=2)
        for cz in (-2.4, -1.35, -0.15, 1.05, 2.1):
            add_box(bm, 0.0, H - 0.12, cz, 5.1, 0.20, 0.22, mat_idx=2)
        # Балкон-галерея с прочными опорными столбами и балясинами (ничего не висит в воздухе!)
        add_box(bm, -2.05, 1.45, -0.2, 1.05, 0.12, 5.4, mat_idx=4)
        add_box(bm, -1.55, 1.78, -0.2, 0.08, 0.08, 5.4, mat_idx=2)
        for bz_p in (-2.4, -0.2, 2.0):
            add_box(bm, -1.55, 0.72, bz_p, 0.10, 1.44, 0.10, mat_idx=2)
        for bz_b in (-2.1, -1.5, -0.9, -0.3, 0.3, 0.9, 1.5, 2.1):
            add_box(bm, -1.55, 1.62, bz_b, 0.05, 0.28, 0.05, mat_idx=3)
        # Люстра-штурвал с цепью до потолка
        add_cylinder(bm, 0.0, 2.10, -0.15, 0.04, 0.70, segs=8, mat_idx=7)
        add_cylinder(bm, 0.0, 1.76, -0.15, 0.62, 0.07, segs=16, mat_idx=7)
        for k in range(8):
            ang = k * math.pi / 4.0
            add_cylinder(bm, math.cos(ang) * 0.60, 1.84, -0.15 + math.sin(ang) * 0.60, 0.04, 0.12, segs=6, mat_idx=5)
        # Барная стойка трактирщика (y=0.0..0.54)
        add_box(bm, 0.0, 0.25, -2.30, 2.85, 0.50, 0.44, mat_idx=3)
        add_box(bm, 0.0, 0.52, -2.28, 3.00, 0.06, 0.54, mat_idx=2)
        for px_c in (-1.36, -0.45, 0.45, 1.36):
            add_box(bm, px_c, 0.25, -2.07, 0.08, 0.50, 0.05, mat_idx=2)
        # Открытый резной буфет-стеллаж с 3 полками за спиной трактирщика (вместо глухого ящика!)
        for sx_r in (-1.22, -0.42, 0.42, 1.22):
            add_box(bm, sx_r, 0.88, -3.22, 0.08, 1.76, 0.30, mat_idx=2)
        for py_r in (0.66, 1.06, 1.46, 1.74):
            add_box(bm, 0.0, py_r, -3.22, 2.54, 0.05, 0.32, mat_idx=3)
        # Кубки, бутыли и бочонки на полках буфета
        for bx in (-0.82, 0.0, 0.82):
            add_cylinder(bm, bx, 0.84, -3.20, 0.16, 0.30, segs=10, mat_idx=3)
            add_cylinder(bm, bx - 0.18, 1.18, -3.20, 0.05, 0.18, segs=8, mat_idx=7)
            add_cylinder(bm, bx + 0.16, 1.19, -3.20, 0.045, 0.20, segs=8, mat_idx=5)
            add_cylinder(bm, bx, 1.56, -3.20, 0.06, 0.15, segs=8, mat_idx=7)
        # Дубовые столы и лавки НА ПРОЧНЫХ НОЖКАХ ДО ПОЛА (y=0.0!) с кружками
        for tx, tz in [(1.65, -0.75), (1.65, 1.15), (-1.65, 0.35)]:
            # Столешница + царга + 4 ножки строго от пола y=0.0 до y=0.34
            add_box(bm, tx, 0.35, tz, 0.86, 0.06, 0.62, mat_idx=3)
            add_box(bm, tx, 0.29, tz, 0.72, 0.06, 0.48, mat_idx=2)
            for lx_o in (-0.34, 0.34):
                for lz_o in (-0.22, 0.22):
                    add_box(bm, tx + lx_o, 0.16, tz + lz_o, 0.065, 0.32, 0.065, mat_idx=2)
            # 2 лавки с ножками до пола (y=0.0..0.18)
            for bz_o in (-0.48, 0.48):
                add_box(bm, tx, 0.19, tz + bz_o, 0.78, 0.045, 0.20, mat_idx=3)
                for bl_x in (-0.30, 0.30):
                    add_box(bm, tx + bl_x, 0.085, tz + bz_o, 0.06, 0.17, 0.16, mat_idx=2)
            # Золотые/оловянные кружки на столе
            add_cylinder(bm, tx - 0.18, 0.42, tz + 0.08, 0.035, 0.09, segs=8, mat_idx=7)
            add_cylinder(bm, tx + 0.20, 0.42, tz - 0.10, 0.035, 0.09, segs=8, mat_idx=7)
        for wz in (-1.6, 0.0, 1.6):
            add_box(bm, 2.54, 1.25, wz, 0.06, 1.25, 0.82, mat_idx=5)
        add_quad_sd(bm, (-2.15, 0.75, -3.34), (-2.15, 2.05, -3.34), (-1.25, 2.05, -3.34), (-1.25, 0.75, -3.34), 6)
        add_quad_sd(bm, (1.25, 0.75, -3.34), (1.25, 2.05, -3.34), (2.15, 2.05, -3.34), (2.15, 0.75, -3.34), 6)
        add_box(bm, 0.0, 0.58, 2.74, 0.84, 1.16, 0.09, mat_idx=3)

        lights = [((0.0, 1.72, -0.15), (0.90, 0.76, 0.48), 5.2), ((0.0, 1.35, -2.30), (0.85, 0.62, 0.36), 4.2), ((2.1, 1.25, 0.0), (0.55, 0.48, 0.36), 3.8)]
        tris = bmesh_to_cff_tris(bm, tex_names, lights=lights, ambient=(0.34, 0.31, 0.27))
        bm.free()
        from blender_cc0_props import stamp_prop
        for bx in (-1.15, 1.15):
            stamp_prop(tris, "barrel", bx, 0.0, -2.92, scale=0.56, rot_y=bx, ambient=(0.50, 0.42, 0.32))
        # Сундук на чистом месте у южной стены (не врезается ни в колонны, ни в стойку!)
        stamp_prop(tris, "chest", -1.92, 0.0, 1.85, scale=0.44, rot_y=0.35, ambient=(0.52, 0.44, 0.32))
        stamp_prop(tris, "lantern", 1.02, 0.55, -2.28, scale=0.26, rot_y=0.2, ambient=(0.88, 0.72, 0.44))
        texs, meshes = merge_meshes_by_texture(tris, max_verts_per_mesh=6000)
        write_cff(os.path.join(mod_dir, cff_n), CffModel(textures=texs, meshes=meshes, build_bsp=True))

        walls = [(-2.15, -1.95, 2.15, -1.95), (2.15, -1.95, 2.15, 2.45), (2.15, 2.45, -2.15, 2.45), (-2.15, 2.45, -2.15, -1.95)]
        for cx in (-1.35, 1.35):
            for cz in (-1.35, 1.05):
                r = 0.22
                walls += [(cx - r, cz - r, cx + r, cz - r), (cx + r, cz - r, cx + r, cz + r), (cx + r, cz + r, cx - r, cz + r), (cx - r, cz + r, cx - r, cz - r)]
        write_cff(os.path.join(mod_dir, pat_n), build_walkmesh_walls(walls))

        # Оба барных локатора (8 и 11) строго ЗА стойкой (z=-2.72) ЛИЦОМ к игроку (angle=0.0)!
        locs = [
            (1,  0.000, 0.000,  2.350, 3.142, -0.45, 0.0,  2.00, 0.90, 0.15, 0.65, "street"),
            (4,  0.000, 0.000,  1.200, 3.142, -0.05, 0.0,  1.15, 0.10, 0.10, 0.10, "sea"),
            (8,  0.000, 0.000, -2.720, 0.000, -0.80, 0.0, -2.15, 1.60, 0.30, 0.70, "none"),
            (11, 0.620, 0.000, -2.720, 0.000,  0.57, 0.0, -2.77, 0.10, 0.10, 0.10, "none"),
            (3, -0.850, 0.000, -0.550, 0.750, -0.90, 0.0, -0.60, 0.10, 0.10, 0.10, "none"),
            (12, 0.950, 0.000,  0.150, 5.200,  0.90, 0.0,  0.10, 0.10, 0.10, 0.10, "none"),
            (6,  1.650, 0.000, -1.230, 0.000,  1.35, 0.0, -1.50, 0.60, 0.10, 0.60, "none"),
            (7,  1.650, 0.000, -0.270, 3.142,  1.35, 0.0, -0.55, 0.60, 0.10, 0.60, "none"),
            (6,  1.650, 0.000,  0.670, 0.000,  1.35, 0.0,  0.40, 0.60, 0.10, 0.60, "none"),
            (7,  1.650, 0.000,  1.630, 3.142,  1.35, 0.0,  1.35, 0.60, 0.10, 0.60, "none"),
            (6, -1.650, 0.000, -0.130, 0.000, -1.95, 0.0, -0.40, 0.60, 0.10, 0.60, "none"),
            (7, -1.650, 0.000,  0.830, 3.142, -1.95, 0.0,  0.55, 0.60, 0.10, 0.60, "none"),
            (6, -0.650, 0.000,  1.450, 1.570, -0.95, 0.0,  1.20, 0.60, 0.10, 0.60, "none"),
            (7,  0.650, 0.000,  1.450, 4.712,  0.35, 0.0,  1.20, 0.60, 0.10, 0.60, "none"),
        ]
        _write_loc_file(os.path.join(loc_dir, loc_n), cff_n, pat_n, "taverns", locs)
        if loc_n == "tavern.loc":
            _write_loc_file(os.path.join(loc_dir, "tavern_spa.loc"), cff_n, pat_n, "taverns", locs)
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
        _build_room_shell(bm, -2.0, 2.0, -2.2, 3.1, 2.2, 0, 1, 4)
        # Прилавок торговца строго на полу (y=0.0..0.52) с резными пилястрами
        add_box(bm, 0.0, 0.24, -0.85, 2.40, 0.48, 0.44, mat_idx=3)
        add_box(bm, 0.0, 0.50, -0.85, 2.55, 0.05, 0.52, mat_idx=2)
        for px_s in (-1.15, -0.38, 0.38, 1.15):
            add_box(bm, px_s, 0.24, -0.62, 0.07, 0.48, 0.05, mat_idx=2)
        # Открытый 3-полочный торговый стеллаж за спиной торговца (вместо глухой стены!)
        for sx_r in (-1.52, -0.52, 0.52, 1.52):
            add_box(bm, sx_r, 0.90, -2.02, 0.08, 1.80, 0.30, mat_idx=2)
        for py_r in (0.58, 1.04, 1.50, 1.78):
            add_box(bm, 0.0, py_r, -2.02, 3.14, 0.05, 0.32, mat_idx=3)
        # Товары на полках (деревянные ларцы, золотые кубки, бочонки — без пёстрых полосатых кубов!)
        for tx_s in (-1.02, 0.0, 1.02):
            add_box(bm, tx_s - 0.14, 0.70, -2.02, 0.36, 0.20, 0.22, mat_idx=3)
            add_cylinder(bm, tx_s + 0.18, 0.72, -2.02, 0.08, 0.22, segs=8, mat_idx=7)
            add_cylinder(bm, tx_s - 0.16, 1.18, -2.02, 0.06, 0.22, segs=8, mat_idx=7)
            add_box(bm, tx_s + 0.16, 1.18, -2.02, 0.28, 0.22, 0.22, mat_idx=2)
        for sx in (-1.55, 1.55):
            add_box(bm, sx, 0.26, -0.15, 0.58, 0.52, 0.58, mat_idx=3)
            add_box(bm, sx, 0.62, -0.15, 0.42, 0.20, 0.42, mat_idx=2)
        add_box(bm, 0.0, 0.62, 3.04, 0.86, 1.24, 0.08, mat_idx=3)
        add_quad_sd(bm, (-0.7, 0.85, -2.16), (-0.7, 1.85, -2.16), (0.7, 1.85, -2.16), (0.7, 0.85, -2.16), 6)
        # Люстра на цепи ДО САМОГО ПОТОЛКА (H=2.20 — не висит в воздухе!)
        add_cylinder(bm, 0.0, 1.96, 0.1, 0.035, 0.48, segs=8, mat_idx=7)
        add_cylinder(bm, 0.0, 1.72, 0.1, 0.42, 0.07, segs=12, mat_idx=7)
        for k in range(6):
            ang = k * math.pi / 3.0
            add_cylinder(bm, math.cos(ang) * 0.40, 1.80, 0.1 + math.sin(ang) * 0.40, 0.03, 0.10, segs=6, mat_idx=5)
        lights = [((0.0, 1.65, 0.0), (0.92, 0.80, 0.56), 4.6), ((0.0, 1.2, -1.2), (0.75, 0.60, 0.40), 3.6)]
        tris = bmesh_to_cff_tris(bm, tex_names, lights=lights, ambient=(0.36, 0.33, 0.29))
        bm.free()
        from blender_cc0_props import stamp_prop
        stamp_prop(tris, "chest",  -1.60, 0.0, -1.52, scale=0.44, rot_y=0.5, ambient=(0.55, 0.48, 0.36))
        stamp_prop(tris, "crate",   1.60, 0.0, -1.52, scale=0.42, rot_y=-0.3, ambient=(0.50, 0.44, 0.36))
        stamp_prop(tris, "barrel", -1.52, 0.0,  1.25, scale=0.54, rot_y=0.2, ambient=(0.50, 0.44, 0.36))
        stamp_prop(tris, "barrel",  1.52, 0.0,  1.25, scale=0.54, rot_y=1.1, ambient=(0.50, 0.44, 0.36))
        stamp_prop(tris, "lantern", 0.92, 0.53, -0.85, scale=0.24, rot_y=0.2, ambient=(0.88, 0.72, 0.44))
        texs, meshes = merge_meshes_by_texture(tris)
        write_cff(os.path.join(mod_dir, cff_n), CffModel(textures=texs, meshes=meshes, build_bsp=True))
        walls = [(-1.35, -0.45, 1.35, -0.45), (1.35, -0.45, 1.35, 1.70), (1.35, 1.70, -1.35, 1.70), (-1.35, 1.70, -1.35, -0.45)]
        write_cff(os.path.join(mod_dir, pat_n), build_walkmesh_walls(walls))
        locs = [
            (5, 0.000, 0.000, -1.350, 0.000, -0.60, 0.0, -0.60, 1.20, 0.10, 0.50, "none"),
            (4, 0.000, 0.000,  0.900, 3.142, -0.05, 0.0,  0.85, 0.10, 0.10, 0.10, "sea"),
            (1, 0.000, 0.000,  1.580, 3.142, -0.48, 0.0,  1.25, 0.96, 0.10, 0.70, "street"),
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
        _build_room_shell(bm, -2.2, 2.2, -2.3, 3.1, 2.25, 0, 1, 4)
        # Чертёжный стол корабела НА 4 ПРОЧНЫХ НОЖКАХ + нижняя полка-царга + 2 кильблока справа под макет корабля!
        add_box(bm, 0.0, 0.40, -0.95, 2.15, 0.06, 0.58, mat_idx=3)
        add_box(bm, 0.0, 0.13, -0.95, 1.92, 0.05, 0.44, mat_idx=2)
        for lx_t in (-0.96, 0.96):
            for lz_t in (-1.16, -0.74):
                add_box(bm, lx_t, 0.19, lz_t, 0.09, 0.38, 0.09, mat_idx=2)
        # Два резных кильблока-подставки для макета парусника правее центра (чтобы рядом был виден сам корабел!)
        add_box(bm, -0.66, 0.45, -0.95, 0.06, 0.05, 0.20, mat_idx=2)
        add_box(bm, -0.26, 0.45, -0.95, 0.06, 0.05, 0.20, mat_idx=2)
        # Открытые боковые стеллажи с корабельными досками (без глухих коробов и висящего серого квадрата!)
        for sx_w in (-1.88, 1.88):
            for sz_w in (-1.0, 0.1, 1.2):
                add_box(bm, sx_w, 0.62, sz_w, 0.08, 1.24, 0.08, mat_idx=2)
            for py_w in (0.42, 0.84, 1.20):
                add_box(bm, sx_w, py_w, 0.1, 0.44, 0.05, 2.30, mat_idx=3)
        # Знамя верфи на задней стене + люстра на цепи до потолка
        add_quad_sd(bm, (-1.65, 0.85, -2.24), (-1.65, 1.95, -2.24), (-0.85, 1.95, -2.24), (-0.85, 0.85, -2.24), 6)
        add_quad_sd(bm, ( 0.85, 0.85, -2.24), ( 0.85, 1.95, -2.24), ( 1.65, 1.95, -2.24), ( 1.65, 0.85, -2.24), 6)
        add_cylinder(bm, 0.0, 1.98, 0.0, 0.035, 0.54, segs=8, mat_idx=7)
        add_cylinder(bm, 0.0, 1.72, 0.0, 0.44, 0.07, segs=12, mat_idx=7)
        add_box(bm, 0.0, 0.62, 3.04, 0.86, 1.24, 0.08, mat_idx=3)
        add_box(bm, 2.14, 1.2, 0.0, 0.06, 1.1, 1.2, mat_idx=5)  # окно на гавань
        lights = [((0.0, 1.75, 0.0), (0.85, 0.78, 0.62), 4.8), ((1.8, 1.2, 0.0), (0.55, 0.65, 0.78), 3.8)]
        tris = bmesh_to_cff_tris(bm, tex_names, lights=lights, ambient=(0.35, 0.33, 0.30))
        bm.free()
        from blender_cc0_props import stamp_prop
        # Компактный резной AAA-макет парусника правее центра на кильблоках + светильник слева (и корабел виден отлично!)
        stamp_prop(tris, "moored_ship", -0.46, 0.47, -0.95, scale=0.64, rot_y=0.25, ambient=(0.56, 0.52, 0.46))
        stamp_prop(tris, "lantern",  0.82, 0.44, -0.95, scale=0.24, rot_y=0.3, ambient=(0.88, 0.72, 0.44))
        stamp_prop(tris, "barrel", -1.42, 0.0, 1.55, scale=0.54, rot_y=0.4, ambient=(0.50, 0.46, 0.40))
        stamp_prop(tris, "crate",   1.42, 0.0, 1.55, scale=0.44, rot_y=-0.3, ambient=(0.50, 0.46, 0.40))
        texs, meshes = merge_meshes_by_texture(tris)
        write_cff(os.path.join(mod_dir, cff_n), CffModel(textures=texs, meshes=meshes, build_bsp=True))
        walls = [(-1.45, -0.45, 1.45, -0.45), (1.45, -0.45, 1.45, 1.70), (1.45, 1.70, -1.45, 1.70), (-1.45, 1.70, -1.45, -0.45)]
        write_cff(os.path.join(mod_dir, pat_n), build_walkmesh_walls(walls))
        locs = [
            (5, 0.360, 0.000, -1.460, 0.000, -0.65, 0.0, -0.65, 1.30, 0.10, 0.60, "none"),
            (4, 0.000, 0.000,  0.900, 3.142, -0.05, 0.0,  0.85, 0.10, 0.10, 0.10, "sea"),
            (1, 0.000, 0.000,  1.580, 3.142, -0.48, 0.0,  1.25, 0.96, 0.10, 0.70, "street"),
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
        # Резной парадный стол высоты y=0.35 (чтобы сидящего губернатора было отлично видно по грудь, а не одну голову!)
        add_box(bm, 0.0, 0.35, -1.10, 1.82, 0.06, 0.54, mat_idx=2)
        add_box(bm, -0.68, 0.16, -1.10, 0.36, 0.32, 0.44, mat_idx=3)
        add_box(bm,  0.68, 0.16, -1.10, 0.36, 0.32, 0.44, mat_idx=3)
        add_box(bm,  0.00, 0.19, -1.24, 1.04, 0.28, 0.06, mat_idx=3)
        add_cylinder(bm, 0.58, 0.42, -1.06, 0.04, 0.08, segs=8, mat_idx=7)  # золотой подсвечник
        # Кресло-трон с сиденьем, ножками и подлокотниками
        add_box(bm, 0.0, 0.22, -1.68, 0.62, 0.08, 0.48, mat_idx=4)
        add_box(bm, 0.0, 0.56, -1.90, 0.66, 1.08, 0.12, mat_idx=2)
        for sx_c in (-0.28, 0.28):
            add_box(bm, sx_c, 0.11, -1.48, 0.07, 0.22, 0.07, mat_idx=2)
            add_box(bm, sx_c, 0.35, -1.68, 0.07, 0.07, 0.48, mat_idx=2)
        # Огромные знамёна и витражи за спиной
        add_quad_sd(bm, (-1.9, 0.65, -2.54), (-1.9, 2.35, -2.54), (-0.8, 2.35, -2.54), (-0.8, 0.65, -2.54), 6)
        add_quad_sd(bm, ( 0.8, 0.65, -2.54), ( 0.8, 2.35, -2.54), ( 1.9, 2.35, -2.54), ( 1.9, 0.65, -2.54), 6)
        add_box(bm, 0.0, 1.55, -2.54, 1.2, 1.45, 0.06, mat_idx=5)
        # Парадная люстра с цепью ДО ПОТОЛКА (H=2.65) и 8 свечами!
        add_cylinder(bm, 0.0, 2.35, -0.2, 0.04, 0.62, segs=8, mat_idx=7)
        add_cylinder(bm, 0.0, 2.05, -0.2, 0.68, 0.08, segs=14, mat_idx=7)
        for k in range(8):
            ang = k * math.pi / 4.0
            add_cylinder(bm, math.cos(ang) * 0.64, 2.14, -0.2 + math.sin(ang) * 0.64, 0.035, 0.12, segs=6, mat_idx=5)
        add_box(bm, 0.0, 0.65, 3.24, 0.96, 1.30, 0.09, mat_idx=3)
        lights = [((0.0, 1.95, -0.2), (0.95, 0.84, 0.60), 5.6), ((0.0, 1.50, -2.0), (0.85, 0.70, 0.46), 4.5)]
        tris = bmesh_to_cff_tris(bm, tex_names, lights=lights, ambient=(0.35, 0.32, 0.28))
        bm.free()
        from blender_cc0_props import stamp_prop
        # Сундук на чистом видном месте у задней стены между троном и колонной (не перекрыт колонной!)
        stamp_prop(tris, "chest",  -1.02, 0.0, -2.08, scale=0.44, rot_y=0.35, ambient=(0.55, 0.48, 0.36))
        stamp_prop(tris, "lantern", -0.58, 0.39, -1.06, scale=0.22, rot_y=0.2, ambient=(0.88, 0.72, 0.44))
        texs, meshes = merge_meshes_by_texture(tris)
        write_cff(os.path.join(mod_dir, cff_n), CffModel(textures=texs, meshes=meshes, build_bsp=True))
        locs = [
            (4,  0.280, 0.000,  1.100, 3.142,  0.23, 0.0,  1.05, 0.10, 0.10, 0.10, "sea"),
            (5,  0.000, 0.000, -1.550, 0.000, -0.80, 0.0, -0.75, 1.60, 0.20, 1.15, "none"),
            (1,  0.000, 0.000,  2.550, 3.142, -0.50, 0.0,  2.20, 1.00, 0.10, 0.70, "street"),
            (3,  1.100, 0.000, -1.200, 0.000,  1.05, 0.0, -1.25, 0.20, 0.10, 0.20, "none"),
            (12,-1.100, 0.000, -1.200, 0.000, -1.15, 0.0, -1.25, 0.20, 0.10, 0.20, "none"),
        ]
        _write_loc_file(os.path.join(loc_dir, loc_n), cff_n, "Patch_Hubernator.cff", "thall", locs)
        built.append(cff_n)
    walls_th = [(-1.85, -0.75, 1.85, -0.75), (1.85, -0.75, 1.85, 2.75), (1.85, 2.75, -1.85, 2.75), (-1.85, 2.75, -1.85, -0.75)]
    write_cff(os.path.join(mod_dir, "Patch_Hubernator.cff"), build_walkmesh_walls(walls_th))

    # --- E. ЗАЛ СОВЕТА ЛОЦМАНОВ (Beltrophouse.cff — 100% НОВЫЙ ИНТЕРЬЕР ВМЕСТО КАЮТЫ БЕЛТРОПА!) ---
    tex_names = ["gr_stone_dark.tga", "gr_stone_volc.tga", "gr_wood_beam.tga", "gr_wood_dark.tga", "gr_banner_mist.tga", "gr_window_blue.tga", "gr_gold_metal.tga", "gr_carpet_royal.tga"]
    bm = bmesh.new()
    # Просторная восьмиугольная каменная палата (Z=[-2.6, +3.3]) — камера cam_twn всегда свободно парит внутри зала!
    _build_room_shell(bm, -2.5, 2.5, -2.6, 3.3, 2.60, 0, 1, 2)
    for sx in (-1, 1):
        add_box(bm, sx * 2.25, 1.30, -2.30, 0.72, 2.60, 0.72, mat_idx=1, rot_z=math.pi / 4)
        add_box(bm, sx * 2.25, 1.30,  3.00, 0.72, 2.60, 0.72, mat_idx=1, rot_z=math.pi / 4)
    add_quad_sd(bm, (-0.95, 0.01, -2.2), (0.95, 0.01, -2.2), (0.95, 0.01, 2.9), (-0.95, 0.01, 2.9), 7)
    # Компактный круглый стол Совета с золотой астролябией и полноценное кресло Архилоцмана на полу!
    add_cylinder(bm, 0.0, 0.30, -0.78, 0.54, 0.06, segs=14, mat_idx=3)
    add_cylinder(bm, 0.0, 0.14, -0.78, 0.16, 0.28, segs=10, mat_idx=2)
    add_cylinder(bm, 0.0, 0.03, -0.78, 0.34, 0.06, segs=12, mat_idx=2)
    add_cone(bm, 0.24, 0.43, -0.78, 0.11, 0.02, 0.20, segs=8, mat_idx=6)  # золотая астролябия сбоку на столе
    # Трон-кресло Архилоцмана с сиденьем, ножками и подлокотниками + люстра на цепи до потолка
    add_box(bm, 0.0, 0.24, -1.62, 0.62, 0.08, 0.46, mat_idx=7)
    add_box(bm, 0.0, 0.56, -1.84, 0.66, 1.08, 0.12, mat_idx=2)
    for sx_b in (-0.28, 0.28):
        add_box(bm, sx_b, 0.12, -1.44, 0.07, 0.24, 0.07, mat_idx=2)
        add_box(bm, sx_b, 0.38, -1.62, 0.07, 0.07, 0.44, mat_idx=2)
    add_cylinder(bm, 0.0, 2.30, -0.20, 0.04, 0.62, segs=8, mat_idx=6)
    add_cylinder(bm, 0.0, 2.00, -0.20, 0.58, 0.07, segs=14, mat_idx=6)
    add_quad_sd(bm, (-1.85, 0.65, -2.54), (-1.85, 2.15, -2.54), (-0.82, 2.15, -2.54), (-0.82, 0.65, -2.54), 4)
    add_quad_sd(bm, ( 0.82, 0.65, -2.54), ( 0.82, 2.15, -2.54), ( 1.85, 2.15, -2.54), ( 1.85, 0.65, -2.54), 4)
    # Арочное окно с видом на туманное море
    add_box(bm, 0.0, 1.45, -2.54, 1.15, 1.35, 0.06, mat_idx=5)
    add_box(bm, 0.0, 0.60, 3.24, 0.92, 1.20, 0.09, mat_idx=3)
    lights = [((0.0, 1.85, -0.4), (0.82, 0.86, 0.96), 5.6), ((0.0, 1.35, -1.4), (0.98, 0.72, 0.45), 4.6), ((0.0, 1.75, 1.6), (0.75, 0.72, 0.68), 4.6)]
    tris = bmesh_to_cff_tris(bm, tex_names, lights=lights, ambient=(0.30, 0.31, 0.35))
    bm.free()
    from blender_cc0_props import stamp_prop
    stamp_prop(tris, "chest", -1.78, 0.0, 1.65, scale=0.46, rot_y=0.4, ambient=(0.46, 0.44, 0.42))
    stamp_prop(tris, "lantern", -0.26, 0.34, -0.78, scale=0.22, rot_y=0.2, ambient=(0.88, 0.74, 0.46))
    texs, meshes = merge_meshes_by_texture(tris)
    write_cff(os.path.join(mod_dir, "Beltrophouse.cff"), CffModel(textures=texs, meshes=meshes, build_bsp=True))
    walls_b = [(-1.85, -0.22, 1.85, -0.22), (1.85, -0.22, 1.85, 2.75), (1.85, 2.75, -1.85, 2.75), (-1.85, 2.75, -1.85, -0.22)]
    write_cff(os.path.join(mod_dir, "Patch_Beltrop.cff"), build_walkmesh_walls(walls_b))
    locs_b = [
        (1,  0.000, 0.000,  2.550, 3.142, -0.50, 0.0,  2.20, 1.00, 0.10, 0.70, "street"),
        (4,  0.340, 0.000,  0.800, 3.142,  0.29, 0.0,  0.75, 0.10, 0.10, 0.10, "sea"),
        (5, -0.050, 0.000, -1.280, 0.000, -0.80, 0.0, -0.25, 1.60, 0.20, 0.95, "none"),
        (3,  1.050, 0.000, -1.250, 0.000,  1.00, 0.0, -1.30, 0.15, 0.10, 0.15, "none"),
    ]
    _write_loc_file(os.path.join(loc_dir, "beltrop.loc"), "Beltrophouse.cff", "Patch_Beltrop.cff", "beltrop", locs_b)
    built.append("Beltrophouse.cff")

    # --- F. ГРОТ ПЕРВООТКРЫВАТЕЛЕЙ (Grot.cff — подземный храм Архива с лагуной!) ---
    tex_names = ["gr_cave_rock.tga", "gr_stone_warm.tga", "gr_cave_glow.tga", "gr_gold_metal.tga", "gr_sea_port.tga"]
    bm = bmesh.new()
    _build_room_shell(bm, -4.5, 4.5, -12.0, 2.5, 4.4, 0, 0, 0)
    # Подземная лагуна по бокам каменной дороги к алтарю
    add_quad_sd(bm, (-4.4, 0.02, -11.5), (-1.4, 0.02, -11.5), (-1.4, 0.02, 2.0), (-4.4, 0.02, 2.0), 4)
    add_quad_sd(bm, ( 1.4, 0.02, -11.5), ( 4.4, 0.02, -11.5), ( 4.4, 0.02, 2.0), ( 1.4, 0.02, 2.0), 4)
    add_box(bm, 0.0, 0.04, -4.8, 2.8, 0.12, 13.5, mat_idx=1)  # древняя каменная тропа
    for cz in (-9.5, -6.5, -3.5, -0.5):
        for sx in (-1.55, 1.55):
            add_cylinder(bm, sx, 2.1, cz, 0.34, 4.2, segs=8, mat_idx=1)
            add_box(bm, sx, 1.5, cz, 0.44, 0.24, 0.44, mat_idx=2)  # светящиеся кристаллы
    # Алтарь Архива Первооткрывателей в глубине грота (0, 0, -10.5)
    add_cylinder(bm, 0.0, 0.25, -10.4, 1.8, 0.50, segs=12, mat_idx=1)
    add_cone(bm, 0.0, 1.45, -10.4, 0.65, 0.08, 1.9, segs=6, mat_idx=3)
    add_box(bm, 0.0, 2.65, -10.4, 0.45, 0.45, 0.45, mat_idx=2, rot_z=0.78)
    lights = [((0.0, 2.6, -10.4), (0.65, 1.0, 0.95), 9.5), ((0.0, 2.4, -4.5), (0.50, 0.85, 0.82), 8.0), ((0.0, 2.2, 0.8), (0.65, 0.60, 0.48), 6.0)]
    tris = bmesh_to_cff_tris(bm, tex_names, lights=lights, ambient=(0.24, 0.29, 0.32))
    bm.free()
    texs, meshes = merge_meshes_by_texture(tris)
    write_cff(os.path.join(mod_dir, "Grot.cff"), CffModel(textures=texs, meshes=meshes, build_bsp=True))
    walls_g = [(-1.35, -9.2, 1.35, -9.2), (1.35, -9.2, 1.35, 2.2), (1.35, 2.2, -1.35, 2.2), (-1.35, 2.2, -1.35, -9.2)]
    write_cff(os.path.join(mod_dir, "Patch_Grot.cff"), build_walkmesh_walls(walls_g))
    locs_g = [
        (1, 0.000, 0.050,  1.800, 3.142, -0.75, 0.0,  1.25, 1.50, 0.10, 1.10, "sea"),
        (4, 0.000, 0.050,  0.500, 3.142, -0.05, 0.0,  0.45, 0.10, 0.10, 0.10, "sea"),
        (11, 0.000, 0.050, -8.400, 0.000, -0.05, 0.0, -8.45, 0.10, 0.10, 0.10, "none"),
    ]
    _write_loc_file(os.path.join(loc_dir, "grot.loc"), "Grot.cff", "Patch_Grot.cff", "cave", locs_g, ["tavern", "store", "shipyard", "townhall"])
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
    t_style = "cypress" if style in ("leag", "arma") else "palm"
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
            add_tree(bm, tx, tz, h=rng.uniform(1.05, 1.50), mat_trunk=7, mat_leaf=8, style=t_style, base_y=ty - 0.04)
            placed_trees += 1
            if placed_trees % 3 == 0 and ri > 3:
                v2 = rings[ri - 1][(ai + 1) % n_ang].co
                if 1.05 <= v2.z <= 4.35:
                    add_tree(bm, v2.x, v2.y, h=rng.uniform(0.95, 1.32), mat_trunk=7, mat_leaf=8, style=t_style, base_y=v2.z - 0.04)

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
    target_game = argv[argv.index("--") + 1] if "--" in argv else r"C:\Users\vlado\Desktop\Корсары\GoldenReach\Game"

    clear_scene()
    city_cnt = dead_cnt = isl_cnt = 0
    for isl in ISLANDS:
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
