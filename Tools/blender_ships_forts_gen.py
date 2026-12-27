"""Генератор 6 новых 3D-кораблей и 4 новых 3D-фортов держав в Blender 4.5.9 для «Корсары II: Золотой Предел».

Создаёт:
1. 6 новых 3D-корпусов кораблей (RESOURCE/MODELS/gr_*.cff) на базе доноров с переназначенными 512px текстурами
   и ювелирной 3D-геометрией строго по реальному контуру деревянного корпуса (без мачт/флагштоков!):
   - носовые скульптуры (золотые крылья, золотая астролябия, серебряный грифон, кованый стальной таран,
     хищный корсарский клюв, крылатая астролябия флагмана),
   - резные кормовые короны/галереи и светящиеся 3D-фонари, плотно сидящие прямо на кромке гакаборта,
   - тонкие бронепояса / абордажные бронзовые шипы строго вдоль верхнего фальшборта.
2. 4 новых 3D-форта держав (GR_Fort_synd/leag/arma/mist.cff + обновление HighrockFORT.cff) с реальными
   512px текстурами камня, крыш, дерева, маячных окон и знамён 4 держав, точно в габаритах Highrock.def!

Запуск:
  blender --background --python Tools/blender_ships_forts_gen.py -- <base_game_dir> <target_game_dir>
"""
from __future__ import annotations

import math
import os
import sys
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRIPT_DIR)
for p in (SCRIPT_DIR, ROOT_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

import bmesh

from cff_codec import CffMesh, CffModel, merge_meshes_by_texture, read_cff, write_cff
from blender_poc import add_box, add_cone, add_cylinder, bake_vertex_lighting

# Спецификации 6 новых 3D-кораблей (без импорта PIL, которого нет во встроенном Python Blender!)
SHIPS_3D_SPECS: tuple[tuple[str, str, str], ...] = (
    ("gr_zlatokryl", "grzk", "Sloop.CfF"),
    ("gr_clipper",   "grcl", "Corvette.CfF"),
    ("gr_frigate",   "grfr", "VFrigat.CfF"),
    ("gr_ironclad",  "grir", "Wargaleon.cff"),
    ("gr_xebec",     "grxb", "ABrig.cff"),
    ("gr_flagship",  "grfl", "Manowar.CfF"),
)

# UV-квадранты атласа gr_sdec_<id>.tf (512x512):
#   0 = окрашенный борт / кованая бронеплита с заклёпками (верх-лево)
#   1 = металл: золото / серебро / сталь / бронза (верх-право)
#   2 = светящийся фонарь / витраж каюты (низ-лево)
#   3 = гербовый акцент / знамённая полоса (низ-право)
DECOR_UV_QUADS: dict[int, tuple[float, float, float, float]] = {
    0: (0.04, 0.46, 0.04, 0.46),
    1: (0.54, 0.96, 0.04, 0.46),
    2: (0.04, 0.46, 0.54, 0.96),
    3: (0.54, 0.96, 0.54, 0.96),
}


def _bmesh_to_ship_mesh(
    bm,
    tex_index: int,
    name: str,
    uv_quads: dict[int, tuple[float, float, float, float]],
    glow_mats: set[int] = frozenset({2}),
) -> CffMesh:
    """Конвертирует Blender bmesh в статический CffMesh с корректной обмоткой DX7 и запечённым светом."""
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.normal_update()
    verts = []
    faces = []
    for f in bm.faces:
        if len(f.loops) != 3:
            continue
        mi = f.material_index
        u0, u1, v0, v1 = uv_quads.get(mi, (0.05, 0.45, 0.05, 0.45))
        uv_pts = [(u0, v0), (u1, v0), (u1, v1)]
        if mi in glow_mats:
            rgb = (255, 250, 236)
        else:
            n_sd = (f.normal.x, f.normal.z, f.normal.y)
            rgb = bake_vertex_lighting(
                (0.0, 0.5, 0.0), n_sd, lights=[],
                ambient=(0.50, 0.48, 0.46),
                sun_dir=(0.40, 0.82, 0.35),
                sun_col=(0.52, 0.50, 0.46),
            )
        idxs = []
        for k, lp in enumerate((f.loops[0], f.loops[2], f.loops[1])):
            co = lp.vert.co
            px, py, pz = co.x, co.z, co.y
            idxs.append(len(verts))
            verts.append((px, py, pz, uv_pts[k][0], uv_pts[k][1], rgb[0], rgb[1], rgb[2]))
        faces.append((idxs[0], idxs[1], idxs[2]))
    return CffMesh(name=name[:4], tex_index=tex_index, vertices=verts, faces=faces, anim_frames=[], unknown_flag=0)


def _measure_hull_profile(model: CffModel) -> dict[str, float]:
    """Точно замеряет реальную геометрию деревянного корпуса (без мачт, рей, флагштоков и лодок!)."""
    skip_kw = ("machta", "reya", "fonar", "balkon", "boat", "lestn", "korz")
    hull_v = []
    for ms in model.meshes:
        tn = model.textures[ms.tex_index].lower() if ms.tex_index < len(model.textures) else ""
        if any(k in tn for k in skip_kw):
            continue
        hull_v.extend(ms.vertices)
    if not hull_v:
        hull_v = [v for ms in model.meshes for v in ms.vertices]

    zs = [v[2] for v in hull_v]
    zmin, zmax = min(zs), max(zs)
    L = max(1e-4, zmax - zmin)

    def _slice(lo: float, hi: float):
        pts = [v for v in hull_v if lo <= v[2] <= hi]
        if not pts:
            return 0.05, 0.0, 0.0
        max_x = max(abs(v[0]) for v in pts)
        ys = sorted(v[1] for v in pts)
        top_y = ys[int(len(ys) * 0.96)]
        mid_y = ys[int(len(ys) * 0.65)]
        return max_x, top_y, mid_y

    sx, sy, _ = _slice(zmin, zmin + 0.10 * L)
    mx, my, my_low = _slice(zmin + 0.35 * L, zmin + 0.65 * L)
    bx, by, _ = _slice(zmax - 0.10 * L, zmax)
    return {
        "zmin": zmin, "zmax": zmax, "L": L,
        "stern_x": sx, "stern_y": sy,
        "mid_x": mx, "mid_y": my, "mid_y_low": my_low,
        "bow_x": bx, "bow_y": by,
    }


def _add_lantern(bm, x: float, y_base: float, z: float, sc: float) -> None:
    """Аккуратный изящный 3D кормовой фонарь, сидящий прямо на кромке гакаборта (y_base)."""
    # Короткая ножка прямо в кромку кормы
    add_cylinder(bm, x, y_base + 0.004 * sc, z, radius=0.003 * sc, height=0.012 * sc, segs=6, mat_idx=1)
    # Светящийся шестигранный корпус
    add_cylinder(bm, x, y_base + 0.020 * sc, z, radius=0.0095 * sc, height=0.022 * sc, segs=6, mat_idx=2)
    # Золотой/кованый колпак со шпилем
    add_cone(bm, x, y_base + 0.036 * sc, z, r1=0.012 * sc, r2=0.0015 * sc, height=0.014 * sc, segs=6, mat_idx=1)


def _build_ship_3d_addons(ship_id: str, p: dict[str, float]):
    """Строит ювелирную 3D-геометрию строго по реальному профилю деревянного корпуса каждого корабля."""
    zmin, zmax, L = p["zmin"], p["zmax"], p["L"]
    sx, sy = p["stern_x"], p["stern_y"]
    mx, my = p["mid_x"], p["mid_y"]
    by = p["bow_y"]
    sc = max(0.32, L / 1.15)  # пропорциональный масштаб (Sloop ~0.46, Corvette ~1.12, Wargaleon ~1.42, Manowar ~2.05)

    bm = bmesh.new()

    if ship_id == "gr_zlatokryl":
        # 1. Золотые расправленные крылья на носу (+Z) — сидят идеально на кромке форштевня!
        ny = by + 0.004 * sc
        nz = zmax - 0.012 * sc
        add_box(bm, 0.0, ny, nz + 0.016 * sc, 0.020 * sc, 0.022 * sc, 0.052 * sc, mat_idx=1)
        for s in (-1, 1):
            add_box(bm, s * 0.030 * sc, ny + 0.014 * sc, nz - 0.004 * sc, 0.048 * sc, 0.009 * sc, 0.026 * sc, mat_idx=1, rot_z=math.radians(s * 24))
            add_box(bm, s * 0.044 * sc, ny + 0.028 * sc, nz - 0.020 * sc, 0.040 * sc, 0.008 * sc, 0.020 * sc, mat_idx=1, rot_z=math.radians(s * 36))
        # 2. Тонкий золотой резной карниз плотно на кромке кормы (sy) + 3 изящных светящихся фонаря!
        add_box(bm, 0.0, sy + 0.002 * sc, zmin + 0.004 * sc, sx * 1.92, 0.010 * sc, 0.014 * sc, mat_idx=1)
        add_box(bm, 0.0, sy - 0.010 * sc, zmin - 0.002 * sc, sx * 1.45, 0.014 * sc, 0.006 * sc, mat_idx=2)
        for lx, ly_o in ((-sx * 0.68, 0.0), (0.0, 0.006 * sc), (sx * 0.68, 0.0)):
            _add_lantern(bm, lx, sy + 0.006 * sc + ly_o, zmin + 0.002 * sc, sc * 0.92)

    elif ship_id == "gr_clipper":
        # 1. Изящный золотой шпирон-астролябия на носу (+Z)
        ny = by + 0.008 * sc
        nz = zmax + 0.006 * sc
        add_box(bm, 0.0, ny, nz + 0.010 * sc, 0.016 * sc, 0.016 * sc, 0.072 * sc, mat_idx=1)
        rad_a = 0.028 * sc
        for k in range(8):
            ang = k * math.pi / 4.0
            add_box(bm, 0.0, ny + math.sin(ang) * rad_a, nz + 0.042 * sc + math.cos(ang) * rad_a, 0.008 * sc, 0.009 * sc, 0.020 * sc, mat_idx=1)
        add_cylinder(bm, 0.0, ny, nz + 0.042 * sc, radius=0.010 * sc, height=0.010 * sc, segs=8, mat_idx=2)
        # 2. Изящный золочёный кормовой карниз и 3 светящихся фонаря плотно на кромке sy!
        add_box(bm, 0.0, sy + 0.002 * sc, zmin + 0.008 * sc, sx * 1.92, 0.012 * sc, 0.016 * sc, mat_idx=1)
        for s in (-1, 1):
            # Компактные резные кормовые эркеры-окна плотно на боках кормы
            add_box(bm, s * (sx * 0.96), sy - 0.028 * sc, zmin + 0.065 * sc, 0.014 * sc, 0.026 * sc, 0.095 * sc, mat_idx=1)
            add_box(bm, s * (sx * 1.02), sy - 0.028 * sc, zmin + 0.065 * sc, 0.006 * sc, 0.016 * sc, 0.072 * sc, mat_idx=2)
        for lx, ly_o in ((-sx * 0.65, 0.0), (0.0, 0.008 * sc), (sx * 0.65, 0.0)):
            _add_lantern(bm, lx, sy + 0.006 * sc + ly_o, zmin + 0.006 * sc, sc * 0.85)

    elif ship_id == "gr_frigate":
        # 1. Серебряный крылатый грифон на носу (+Z)
        ny = by + 0.010 * sc
        nz = zmax + 0.004 * sc
        add_box(bm, 0.0, ny, nz, 0.022 * sc, 0.040 * sc, 0.060 * sc, mat_idx=1)
        for s in (-1, 1):
            add_box(bm, s * 0.028 * sc, ny + 0.020 * sc, nz - 0.016 * sc, 0.044 * sc, 0.012 * sc, 0.036 * sc, mat_idx=1, rot_z=math.radians(s * 26))
            add_box(bm, s * (sx * 0.96), sy - 0.030 * sc, zmin + 0.075 * sc, 0.016 * sc, 0.030 * sc, 0.110 * sc, mat_idx=3)
            add_box(bm, s * (sx * 1.03), sy - 0.030 * sc, zmin + 0.075 * sc, 0.006 * sc, 0.018 * sc, 0.082 * sc, mat_idx=2)
        # 2. Бело-серебряная корона и 3 высоких золотых маячных фонаря на кромке кормы sy!
        add_box(bm, 0.0, sy + 0.003 * sc, zmin + 0.008 * sc, sx * 1.94, 0.014 * sc, 0.018 * sc, mat_idx=1)
        for lx, ly_o in ((-sx * 0.68, 0.0), (0.0, 0.010 * sc), (sx * 0.68, 0.0)):
            _add_lantern(bm, lx, sy + 0.008 * sc + ly_o, zmin + 0.006 * sc, sc * 0.90)

    elif ship_id == "gr_ironclad":
        # 1. КОМПАКТНЫЙ ХИЩНЫЙ СТАЛЬНОЙ ШИПАСТЫЙ ТАРАН ПЛОТНО В НОСУ (+Z)!
        ny = by - 0.024 * sc
        nz = zmax - 0.010 * sc
        add_box(bm, 0.0, ny, nz + 0.025 * sc, 0.030 * sc, 0.034 * sc, 0.125 * sc, mat_idx=1)
        add_box(bm, 0.0, ny, nz + 0.090 * sc, 0.014 * sc, 0.016 * sc, 0.068 * sc, mat_idx=1)
        for k in range(3):
            add_cone(bm, 0.0, ny + 0.024 * sc, nz + (0.005 + k * 0.032) * sc, r1=0.008 * sc, r2=0.0015 * sc, height=0.024 * sc, segs=6, mat_idx=1)
        # 2. Кованый бронепояс + алая кайма ПЛОТНО ВРОСШИЕ в борт по реальной линии миделя (без зазора!)
        belt_y = my - 0.036 * sc
        for s in (-1, 1):
            add_box(bm, s * (mx * 0.91), belt_y, 0.0, 0.016 * sc, 0.016 * sc, L * 0.34, mat_idx=1)
            add_box(bm, s * (mx * 0.93), belt_y + 0.010 * sc, 0.0, 0.010 * sc, 0.007 * sc, L * 0.33, mat_idx=3)
        # 3. Кованая зубчатая корона и 3 алых фонаря ПЛОТНО на кромке гакаборта (sy)!
        add_box(bm, 0.0, sy + 0.002 * sc, zmin + 0.010 * sc, sx * 1.90, 0.014 * sc, 0.018 * sc, mat_idx=1)
        for k in range(-2, 3):
            add_box(bm, k * sx * 0.42, sy + 0.014 * sc, zmin + 0.010 * sc, 0.014 * sc, 0.014 * sc, 0.016 * sc, mat_idx=3)
        for lx, ly_o in ((-sx * 0.66, 0.0), (0.0, 0.010 * sc), (sx * 0.66, 0.0)):
            _add_lantern(bm, lx, sy + 0.010 * sc + ly_o, zmin + 0.008 * sc, sc * 0.85)

    elif ship_id == "gr_xebec":
        # 1. Вытянутый острый корсарский форштевень-клюв ПЛОТНО ВРОСШИЙ в нос (+Z)!
        ny = by - 0.012 * sc
        nz = zmax - 0.030 * sc
        add_box(bm, 0.0, ny + 0.004 * sc, nz + 0.025 * sc, 0.020 * sc, 0.018 * sc, 0.125 * sc, mat_idx=0)
        add_box(bm, 0.0, ny + 0.014 * sc, nz + 0.042 * sc, 0.012 * sc, 0.009 * sc, 0.105 * sc, mat_idx=3)
        # 2. Ряд из 8 бронзовых абордажных шипов СТРОГО В ДЕРЕВЕ фальшборта (mx * 0.90, без выноса в воздух!)
        for s in (-1, 1):
            add_box(bm, s * (mx * 0.90), my + 0.000 * sc, 0.0, 0.014 * sc, 0.010 * sc, L * 0.36, mat_idx=3)
            for k in range(8):
                sz_k = -L * 0.16 + k * (L * 0.046)
                add_cone(bm, s * (mx * 0.90), my + 0.016 * sc, sz_k, r1=0.0065 * sc, r2=0.0012 * sc, height=0.030 * sc, segs=6, mat_idx=1)
        # 3. Кормовая корона и 3 фонаря плотно на кромке sy!
        add_box(bm, 0.0, sy + 0.002 * sc, zmin + 0.008 * sc, sx * 1.88, 0.012 * sc, 0.016 * sc, mat_idx=1)
        for lx, ly_o in ((-sx * 0.64, 0.0), (0.0, 0.008 * sc), (sx * 0.64, 0.0)):
            _add_lantern(bm, lx, sy + 0.006 * sc + ly_o, zmin + 0.006 * sc, sc * 0.85)

    else:  # gr_flagship — Архифлагман Предела (98-пушечный королевский гигант!)
        # 1. Золотая крылатая астролябия ПЛОТНО В НОСУ (+Z)!
        ny = by - 0.026 * sc
        nz = zmax - 0.032 * sc
        add_box(bm, 0.0, ny, nz + 0.012 * sc, 0.028 * sc, 0.042 * sc, 0.088 * sc, mat_idx=1)
        for s in (-1, 1):
            add_box(bm, s * 0.040 * sc, ny + 0.018 * sc, nz - 0.010 * sc, 0.062 * sc, 0.012 * sc, 0.034 * sc, mat_idx=1, rot_z=math.radians(s * 24))
            add_box(bm, s * 0.052 * sc, ny + 0.034 * sc, nz - 0.026 * sc, 0.050 * sc, 0.010 * sc, 0.028 * sc, mat_idx=1, rot_z=math.radians(s * 36))
            # Золочёные боковые кормовые галереи-эркеры ПЛОТНО ПРИЖАТЫ к стенкам рубки (sx * 0.78)!
            add_box(bm, s * (sx * 0.78), sy - 0.048 * sc, zmin + 0.082 * sc, 0.026 * sc, 0.042 * sc, 0.130 * sc, mat_idx=1)
            add_box(bm, s * (sx * 0.85), sy - 0.048 * sc, zmin + 0.082 * sc, 0.008 * sc, 0.026 * sc, 0.100 * sc, mat_idx=2)
        # 2. Королевская золотая барочная корона и 4 больших золотых фонаря ПЛОТНО на кромке кормы sy!
        add_box(bm, 0.0, sy + 0.002 * sc, zmin + 0.010 * sc, sx * 1.72, 0.018 * sc, 0.022 * sc, mat_idx=1)
        for lx, ly_o in ((-sx * 0.64, 0.0), (-sx * 0.22, 0.010 * sc), (sx * 0.22, 0.010 * sc), (sx * 0.64, 0.0)):
            _add_lantern(bm, lx, sy + 0.008 * sc + ly_o, zmin + 0.008 * sc, sc * 0.78)

    return bm


def build_all_new_ships_3d(base_game_dir: str, target_game_dir: str) -> None:
    """Компилирует все 6 новых 3D-кораблей (gr_*.cff) в Blender 4.5.9."""
    base_models = Path(base_game_dir) / "RESOURCE" / "MODELS"
    tgt_models = Path(target_game_dir) / "RESOURCE" / "MODELS"
    tgt_tex = Path(target_game_dir) / "RESOURCE" / "TEXTURES"
    tgt_models.mkdir(parents=True, exist_ok=True)

    for ship_id, ship_tag, donor_cff in SHIPS_3D_SPECS:
        src_cff = base_models / donor_cff
        model = read_cff(str(src_cff))

        # 1. Замеряем точный профиль деревянного корпуса ДО переименования текстур!
        prof = _measure_hull_profile(model)

        # 2. Переназначаем текстуры корпуса на уникальные gr_<tag>_XX.tga
        uniq_texs = sorted(set(model.textures))
        remap: dict[str, str] = {}
        for idx, tga_name in enumerate(uniq_texs):
            cand_stem = f"{ship_tag}_{idx:02d}"
            if (tgt_tex / f"{cand_stem}.tf").is_file():
                remap[tga_name] = f"{cand_stem}.tga"
        model.textures = [remap.get(t, t) for t in model.textures]

        # 3. Добавляем наш 512px атлас декора и ювелирный 3D-меш!
        dec_tex_idx = len(model.textures)
        model.textures.append(f"gr_sdec_{ship_id}.tga")
        if model.materials is not None:
            if len(model.materials) == dec_tex_idx:
                model.materials.append(((0, 0, 0, 0, 0, 0, 0, 0x00FFFFFF, 0, 1), [(dec_tex_idx, 1.0, 2, 0, 4)]))
            else:
                model.materials = None

        bm_add = _build_ship_3d_addons(ship_id, prof)
        addon_mesh = _bmesh_to_ship_mesh(bm_add, tex_index=dec_tex_idx, name="gr3d", uv_quads=DECOR_UV_QUADS)
        bm_add.free()
        model.meshes.append(addon_mesh)

        # 4. Пересчитываем BSP_Tree и общий радиус модели
        model.raw_bsp = None
        model.build_bsp = True
        model.lod_dist = 0.0

        out_p = str(tgt_models / f"{ship_id}.cff")
        info = write_cff(out_p, model)
        print(f"  [3D-SHIP] {ship_id:14s} <- {donor_cff:14s} | sy={prof['stern_y']:.3f} my={prof['mid_y']:.3f} by={prof['bow_y']:.3f} | verts={info['verts']} faces={info['faces']}")


# ==============================================================================
# 4 НОВЫХ 3D-ФОРТА ДЕРЖАВ (GR_Fort_synd/leag/arma/mist.cff + HighrockFORT.cff)
# ==============================================================================

FORT_TEX_PALETTE: dict[str, tuple[str, str, str, str, str]] = {
    # style: (stone, roof, wood, banner, window) — 100% проверенные существующие 512px .tf из tex_procedural.py!
    "synd": ("gr_stone_warm.tga",  "gr_roof_jade.tga",    "gr_wood_dark.tga", "gr_banner_synd.tga", "gr_window_warm.tga"),
    "leag": ("gr_stone_white.tga", "gr_roof_slate.tga",   "gr_wood_oak.tga",  "gr_banner_leag.tga", "gr_window_blue.tga"),
    "arma": ("gr_stone_volc.tga",  "gr_roof_crimson.tga", "gr_wood_dark.tga", "gr_banner_arma.tga", "gr_window_warm.tga"),
    "mist": ("gr_stone_dark.tga",  "gr_roof_terra.tga",   "gr_wood_dark.tga", "gr_banner_mist.tga", "gr_window_warm.tga"),
}


def _build_faction_fort_3d(style: str, out_path: str) -> dict:
    """Строит мощный 3D-форт державы точно в нативных габаритах HighrockFORT.cff:
    X[-0.89..0.89], Y[-0.49..0.49], Z[-1.47..1.47] с бастионами, зубцами, донжоном/маяком и знамёнами!"""
    tex_stone, tex_roof, tex_wood, tex_banner, tex_win = FORT_TEX_PALETTE[style]
    mat_map = {0: tex_stone, 1: tex_roof, 2: tex_wood, 3: tex_banner, 4: tex_win}

    bm = bmesh.new()

    # 1. Мощное крепостное основание-платформа
    add_box(bm, 0.0, -0.22, 0.0, 1.48, 0.48, 2.52, mat_idx=0)
    add_box(bm, 0.0, -0.36, 0.0, 1.64, 0.24, 2.68, mat_idx=0)

    # 2. 4 угловых 10-гранных артиллерийских бастиона
    for sx in (-0.72, 0.72):
        for sz in (-1.22, 1.22):
            add_cylinder(bm, sx, -0.14, sz, radius=0.22, height=0.68, segs=10, mat_idx=0)
            add_cylinder(bm, sx, 0.21, sz, radius=0.24, height=0.06, segs=10, mat_idx=0)
            if sz < 0:
                if style == "leag":
                    add_cylinder(bm, sx, 0.30, sz, radius=0.14, height=0.14, segs=10, mat_idx=0)
                    add_cone(bm, sx, 0.42, sz, r1=0.17, r2=0.02, height=0.14, segs=10, mat_idx=1)
                elif style == "arma":
                    add_box(bm, sx, 0.30, sz, 0.24, 0.16, 0.24, mat_idx=0)
                    add_box(bm, sx, 0.40, sz, 0.28, 0.05, 0.28, mat_idx=1)
                else:
                    add_cone(bm, sx, 0.31, sz, r1=0.19, r2=0.02, height=0.16, segs=10, mat_idx=1)

    # 3. Зубчатый парапет (мерлоны)
    for z_m in (-0.90, -0.55, -0.20, 0.15, 0.50, 0.85):
        for sx in (-0.72, 0.72):
            add_box(bm, sx, 0.09, z_m, 0.10, 0.14, 0.16, mat_idx=0)
    for x_m in (-0.36, 0.0, 0.36):
        for sz in (-1.24, 1.24):
            add_box(bm, x_m, 0.09, sz, 0.16, 0.14, 0.10, mat_idx=0)

    # 4. Центральный цитадельный донжон / маячная башня
    if style == "synd":
        add_box(bm, 0.0, 0.14, -0.15, 0.78, 0.34, 0.92, mat_idx=0)
        add_cone(bm, 0.0, 0.36, -0.15, r1=0.58, r2=0.18, height=0.14, segs=8, mat_idx=1)
        add_cylinder(bm, 0.0, 0.36, 0.52, radius=0.18, height=0.42, segs=12, mat_idx=0)
        add_cylinder(bm, 0.0, 0.56, 0.52, radius=0.14, height=0.10, segs=10, mat_idx=4)
        add_cone(bm, 0.0, 0.67, 0.52, r1=0.20, r2=0.01, height=0.14, segs=10, mat_idx=1)
    elif style == "leag":
        add_box(bm, 0.0, 0.12, 0.0, 0.72, 0.30, 1.04, mat_idx=0)
        add_cone(bm, 0.0, 0.33, 0.0, r1=0.56, r2=0.12, height=0.14, segs=8, mat_idx=1)
        for sz_t in (-0.56, 0.56):
            add_cylinder(bm, 0.0, 0.34, sz_t, radius=0.15, height=0.44, segs=12, mat_idx=0)
            add_cylinder(bm, 0.0, 0.54, sz_t, radius=0.12, height=0.10, segs=10, mat_idx=4)
            add_cone(bm, 0.0, 0.65, sz_t, r1=0.18, r2=0.01, height=0.14, segs=10, mat_idx=1)
    elif style == "arma":
        add_box(bm, 0.0, 0.16, 0.0, 0.92, 0.38, 1.18, mat_idx=0)
        add_box(bm, 0.0, 0.42, 0.0, 0.56, 0.24, 0.68, mat_idx=0)
        add_box(bm, 0.0, 0.56, 0.0, 0.62, 0.06, 0.74, mat_idx=1)
        for sx in (-0.26, 0.26):
            for sz in (-0.32, 0.32):
                add_box(bm, sx, 0.62, sz, 0.10, 0.10, 0.10, mat_idx=3)
    else:
        add_box(bm, 0.0, 0.12, -0.10, 0.78, 0.30, 0.96, mat_idx=0)
        add_box(bm, 0.0, 0.34, -0.10, 0.46, 0.24, 0.46, mat_idx=2)
        add_cone(bm, 0.0, 0.54, -0.10, r1=0.38, r2=0.02, height=0.18, segs=8, mat_idx=1)
        for x_p in (-0.42, -0.21, 0.0, 0.21, 0.42):
            add_cylinder(bm, x_p, 0.14, 0.96, radius=0.04, height=0.22, segs=6, mat_idx=2)

    # 5. Два флагштока со знамёнами державы
    for sx, sz in ((-0.52, 0.75), (0.52, -0.75)):
        add_cylinder(bm, sx, 0.34, sz, radius=0.018, height=0.58, segs=6, mat_idx=2)
        add_box(bm, sx + 0.14, 0.52, sz, 0.26, 0.16, 0.016, mat_idx=3)

    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.normal_update()
    raw_by_tex: dict[str, list] = {}
    for f in bm.faces:
        if len(f.loops) != 3:
            continue
        tname = mat_map.get(f.material_index, tex_stone)
        n_sd = (f.normal.x, f.normal.z, f.normal.y)
        rgb = (255, 232, 160) if f.material_index == 4 else bake_vertex_lighting(
            (0.0, 0.5, 0.0), n_sd, lights=[],
            ambient=(0.48, 0.46, 0.44),
            sun_dir=(0.42, 0.80, -0.42),
            sun_col=(0.56, 0.54, 0.48),
        )
        tri = []
        for lp in (f.loops[0], f.loops[2], f.loops[1]):
            co = lp.vert.co
            px, py, pz = co.x, co.z, co.y
            ax, ay, az = abs(n_sd[0]), abs(n_sd[1]), abs(n_sd[2])
            if ay >= ax and ay >= az:
                u, v = px * 1.4, pz * 1.4
            elif ax >= az:
                u, v = pz * 1.4, py * 1.4
            else:
                u, v = px * 1.4, py * 1.4
            if f.material_index == 3:
                u, v = px * 3.2, py * 4.0
            tri.append((px, py, pz, u, v, rgb[0], rgb[1], rgb[2]))
        raw_by_tex.setdefault(tname, []).append(tuple(tri))
    bm.free()

    # 6. Художественные CC0 3D-пропсы Poly Haven на форте: 6 пушек на бастионах, пороховые бочки и скальное основание!
    from blender_cc0_props import stamp_prop
    for sx, rot_c in ((-0.62, math.pi / 2), (0.62, -math.pi / 2)):
        for sz in (-0.70, 0.0, 0.70):
            stamp_prop(raw_by_tex, "cannon", sx, 0.02, sz, scale=0.14, rot_y=rot_c)
    for bx, bz in ((-0.46, 0.92), (0.46, 0.92), (-0.46, -0.92), (0.46, -0.92)):
        stamp_prop(raw_by_tex, "barrel", bx, 0.02, bz, scale=0.11, rot_y=bx * 2.0)
    for rx, rz, rs in ((-0.80, -1.28, 0.45), (0.80, -1.28, 0.45), (-0.80, 1.28, 0.45), (0.80, 1.28, 0.45)):
        stamp_prop(raw_by_tex, "rock", rx, -0.49, rz, scale=(rs, rs * 0.65, rs), rot_y=rx + rz)

    textures, meshes = merge_meshes_by_texture(raw_by_tex, max_verts_per_mesh=4500, unknown_flag=0)
    model = CffModel(textures=textures, meshes=meshes, build_bsp=True)
    return write_cff(out_path, model)


def build_all_forts_3d(target_game_dir: str) -> None:
    tgt_models = Path(target_game_dir) / "RESOURCE" / "MODELS"
    tgt_models.mkdir(parents=True, exist_ok=True)
    for style in ("synd", "leag", "arma", "mist"):
        out_p = str(tgt_models / f"GR_Fort_{style}.cff")
        info = _build_faction_fort_3d(style, out_p)
        print(f"  [3D-FORT] GR_Fort_{style}.cff | verts={info['verts']} faces={info['faces']} bsp={info['bsp_bytes']}b")
    _build_faction_fort_3d("synd", str(tgt_models / "HighrockFORT.cff"))
    print("  [3D-FORT] Updated HighrockFORT.cff -> Syndicate bastion style")


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    base_dir = argv[0] if len(argv) > 0 else str(Path(__file__).resolve().parent.parent.parent / "Game")
    target_dir = argv[1] if len(argv) > 1 else str(Path(__file__).resolve().parent.parent / "Evidence" / "qa-poc" / "Game")
    print("=== BUILDING 6 AAA NEW SHIPS + 41 AAA NPC FLEET + 4 FACTION 3D FORTS IN BLENDER 4.5.9 ===")
    from blender_ships_aaa import build_all_aaa_ships, build_all_npc_fleet_aaa
    build_all_aaa_ships(target_dir)
    build_all_npc_fleet_aaa(target_dir)
    build_all_forts_3d(target_dir)
    print("=== 3D SHIPS & FORTS DONE! ===")


if __name__ == "__main__":
    main()
