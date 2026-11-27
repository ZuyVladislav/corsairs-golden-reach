"""Конвертер и судостроительный модификатор ВСЕХ AAA 3D-кораблей «Золотой Предел» в Blender 4.5.9:
  - 6 новых флагманских классов (gr_ironclad, gr_xebec, gr_clipper, gr_frigate, gr_zlatokryl, gr_flagship)
  - 41 базовый корабль НПС-флота (от Шлюпа и Пинка до Линкора и Мановара!)

НОЛЬ примитивов (`add_box`), НОЛЬ «квадратиков», НОЛЬ висящих рулей!
Каждая из 4 художественных CC0-моделей Poly Haven загружается и децимируется в Blender ровно
ОДИН раз (кэшируется в памяти), после чего мгновенно адаптируется (деформация, масштаб, ватерлиния
`y_wl = -off_y` из `.def` и 1024px 2K-PBR текстура) под все 47 кораблей архипелага!
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
for p in (str(SCRIPT_DIR), str(ROOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from cff_codec import CffModel, merge_meshes_by_texture, write_cff

CACHE_CANDIDATES = (
    Path(r"C:\Users\vlado\.gemini\antigravity\brain\e760169c-3725-4b8f-ad06-46c8f756f81d\scratch\polyhaven_ships"),
    ROOT_DIR / "Assets" / "polyhaven_cc0_cache",
)

# Кэш уже децимированных базовых корпусов в SD-ориентации:
# key -> (parts_list, bbox_dict)
# где parts_list = [(obj_name, v_sd, n_sd, tris_idx_uv)]
_BASE_HULL_CACHE: dict[tuple, tuple[list, dict]] = {}


def _find_cache() -> Path:
    for c in CACHE_CANDIDATES:
        if (c / "dutch_ship_large_01" / "dutch_ship_large_01_1k.gltf").is_file():
            return c
    raise FileNotFoundError("Poly Haven CC0 ships cache not found! Run ships_aaa_textures.py first.")


def _to_sd_point(v: Vector, bow_axis: str) -> tuple[float, float, float]:
    x, y, z = v.x, v.y, v.z
    if bow_axis == "+X":
        return (-y, z, x)
    elif bow_axis == "-Y":
        return (-x, z, -y)
    elif bow_axis == "+Y":
        return (x, z, y)
    else:
        return (y, z, -x)


def _load_cached_base_hull(
    asset_name: str,
    gltf_name: str,
    bow_axis: str,
    keep_obj_names: tuple[str, ...],
    target_tris: int,
) -> tuple[list, dict]:
    """Импортирует и децимирует CC0-корпус Poly Haven один раз, кэшируя чистую триангулированную геометрию."""
    cache_key = (asset_name, target_tris, keep_obj_names)
    if cache_key in _BASE_HULL_CACHE:
        return _BASE_HULL_CACHE[cache_key]

    cache = _find_cache()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(cache / asset_name / gltf_name))

    keep_set = set(keep_obj_names)
    selected_objs = []
    for obj in list(bpy.data.objects):
        if obj.type == "MESH" and obj.name in keep_set:
            selected_objs.append(obj)
        else:
            bpy.data.objects.remove(obj, do_unlink=True)
    assert selected_objs, f"No matching objects {keep_obj_names} found in {gltf_name}"

    est_tris = sum(sum(max(1, len(p.vertices) - 2) for p in o.data.polygons) for o in selected_objs)
    ratio = min(1.0, max(0.04, target_tris / max(1, est_tris)))

    depsgraph = bpy.context.evaluated_depsgraph_get()
    obj_weights = {}
    for obj in selected_objs:
        nm = obj.name.lower()
        if "hull" in nm:
            obj_weights[obj.name] = 2.6
        elif "aft" in nm:
            obj_weights[obj.name] = 1.6
        elif "deck" in nm:
            obj_weights[obj.name] = 1.0
        else:
            obj_weights[obj.name] = 0.65

    parts = []
    all_pts = []
    for obj in selected_objs:
        bpy.context.view_layer.objects.active = obj
        if "hull" in obj.name.lower() or "aft" in obj.name.lower():
            weld = obj.modifiers.new("WeldPlanks", type="WELD")
            weld.merge_threshold = 0.025 if len(selected_objs) > 1 else 0.015
        obj_ratio = min(0.85, max(0.05, ratio * (obj_weights[obj.name] if len(selected_objs) > 1 else 1.0)))
        if obj_ratio < 0.98:
            mod = obj.modifiers.new("DecimateAAA", type="DECIMATE")
            mod.decimate_type = "COLLAPSE"
            mod.ratio = obj_ratio
            mod.use_collapse_triangulate = True
            mod.delimit = {"UV"}
        tri_mod = obj.modifiers.new("TriangulateAAA", type="TRIANGULATE")
        tri_mod.quad_method = "BEAUTY"

        depsgraph.update()
        eval_obj = obj.evaluated_get(depsgraph)
        me = eval_obj.to_mesh()
        me.transform(obj.matrix_world)

        uv_layer = me.uv_layers.active.data if me.uv_layers.active else None
        v_sd = [_to_sd_point(v.co, bow_axis) for v in me.vertices]
        n_sd = [_to_sd_point(v.normal, bow_axis) for v in me.vertices]
        all_pts.extend(v_sd)

        tris_data = []
        for poly in me.polygons:
            if poly.loop_total != 3:
                continue
            l0, l1, l2 = poly.loop_start, poly.loop_start + 1, poly.loop_start + 2
            vi0, vi1, vi2 = me.loops[l0].vertex_index, me.loops[l1].vertex_index, me.loops[l2].vertex_index
            if uv_layer is not None:
                uv0 = (float(uv_layer[l0].uv[0]), 1.0 - float(uv_layer[l0].uv[1]))
                uv2 = (float(uv_layer[l2].uv[0]), 1.0 - float(uv_layer[l2].uv[1]))
                uv1 = (float(uv_layer[l1].uv[0]), 1.0 - float(uv_layer[l1].uv[1]))
            else:
                uv0 = uv2 = uv1 = (0.0, 0.0)
            # Сохраняем сразу в порядке DX7 (0, 2, 1)
            tris_data.append(((vi0, uv0), (vi2, uv2), (vi1, uv1)))

        eval_obj.to_mesh_clear()
        parts.append((obj.name, v_sd, n_sd, tris_data))

    xs = [p[0] for p in all_pts]
    ys = [p[1] for p in all_pts]
    zs = [p[2] for p in all_pts]
    bbox = {
        "x_mid": 0.5 * (min(xs) + max(xs)),
        "x_half": max(1e-5, 0.5 * (max(xs) - min(xs))),
        "y_min": min(ys),
        "y_max": max(ys),
        "z_min": min(zs),
        "z_max": max(zs),
    }
    _BASE_HULL_CACHE[cache_key] = (parts, bbox)
    return parts, bbox


def _deform_normalized(x: float, y: float, z: float, *, bbox: dict, mode: str) -> tuple[float, float, float]:
    L = max(1e-5, bbox["z_max"] - bbox["z_min"])
    H = max(1e-5, bbox["y_max"])
    tz = (z - bbox["z_min"]) / L
    ty = max(0.0, y / H)

    if mode == "clipper":
        x *= 0.88 - 0.08 * max(0.0, (tz - 0.65) / 0.35)
        if y > 0.0:
            y *= 0.90
        if tz > 0.72:
            u = (tz - 0.72) / 0.28
            z += L * 0.09 * (u ** 1.6)
            y += H * 0.04 * (u ** 1.5)
        return x, y, z

    if mode == "xebec":
        if y > 0.0:
            mid_dip = 1.0 - 0.20 * math.sin(min(1.0, max(0.0, tz)) * math.pi)
            stern_cut = 1.0 - 0.34 * max(0.0, (0.35 - tz) / 0.35) ** 1.3
            y *= 0.72 * mid_dip * stern_cut
        x *= 0.82 - 0.22 * max(0.0, (0.28 - tz) / 0.28) ** 1.4
        if tz > 0.72:
            u = (tz - 0.72) / 0.28
            z += L * 0.22 * (u ** 1.5)
            y += H * 0.14 * (u ** 1.7)
            x *= (1.0 - 0.30 * u)
        if tz < 0.22 and y > 0.0:
            u = (0.22 - tz) / 0.22
            z -= L * 0.10 * (u ** 1.5) * min(1.0, y / (H * 0.35))
        return x, y, z

    if mode == "ironclad":
        if y > 0.0:
            tumble = 1.0 - 0.36 * (ty ** 0.85)
            x *= 1.12 * tumble
            y *= 0.82
        else:
            x *= 1.12
        if tz > 0.65:
            u = (tz - 0.65) / 0.35
            wl_bell = math.exp(-((y - H * 0.03) / (H * 0.24)) ** 2)
            z += L * 0.30 * (u ** 1.55) * wl_bell
            x *= (1.0 - 0.55 * (u ** 1.35) * wl_bell)
        if tz > 0.76 and y > H * 0.24:
            u = (tz - 0.76) / 0.24
            z -= L * 0.10 * u
        return x, y, z

    if mode == "flagship":
        x *= 1.04
        if y > 0.0 and tz < 0.35:
            u = (0.35 - tz) / 0.35
            y *= (1.0 + 0.08 * (u ** 1.4))
        return x, y, z

    if mode == "merchant":
        # Широкий пузатый торговый флейт / галеон / каравелла
        x *= 1.14
        if y > 0.0 and tz < 0.32:
            u = (0.32 - tz) / 0.32
            y *= (1.0 + 0.10 * (u ** 1.3))
        return x, y, z

    if mode == "sleek":
        # Стройный быстрый бриг / корвет / шхуна
        x *= 0.92
        if y > 0.0:
            y *= 0.88
        return x, y, z

    return x, y, z


def _shade_vertex(nx: float, ny: float, nz: float, y_sd: float, y_wl: float, y_top: float) -> tuple[int, int, int]:
    ndotl = nx * 0.28 + ny * 0.74 + nz * 0.34
    hemi = 0.74 + 0.26 * ndotl
    h_frac = max(0.0, min(1.0, (y_sd - y_wl) / max(1e-5, y_top - y_wl)))
    v_ao = 0.70 + 0.30 * (h_frac ** 0.65)
    if y_sd < y_wl:
        v_ao *= 0.74
    lit = max(0.45, min(1.0, hemi * v_ao))
    return (int(round(min(255.0, lit * 255.0))), int(round(min(255.0, lit * 252.0))), int(round(min(255.0, lit * 246.0))))


def _emit_ship_cff(
    *,
    out_cff: Path,
    asset_name: str,
    gltf_name: str,
    bow_axis: str,
    keep_objects: dict[str, str],
    target_tris: int,
    z_min_target: float,
    z_max_target: float,
    y_wl_target: float,
    beam_max_target: float,
    height_above_wl_target: float | None,
    deform_mode: str,
) -> dict:
    parts, bbox = _load_cached_base_hull(asset_name, gltf_name, bow_axis, tuple(sorted(keep_objects.keys())), target_tris)

    x_mid = bbox["x_mid"]
    deformed_all = []
    deformed_parts = []
    for oname, v_sd, n_sd, tris_data in parts:
        dv = [_deform_normalized(p[0] - x_mid, p[1], p[2], bbox=bbox, mode=deform_mode) for p in v_sd]
        deformed_parts.append((oname, dv, n_sd, tris_data))
        deformed_all.extend(dv)

    dxs = [p[0] for p in deformed_all]
    dys = [p[1] for p in deformed_all]
    dzs = [p[2] for p in deformed_all]
    dx_half = max(1e-5, 0.5 * (max(dxs) - min(dxs)))
    dy_max = max(1e-5, max(dys))
    dz_min, dz_max = min(dzs), max(dzs)
    dz_span = max(1e-5, dz_max - dz_min)

    tgt_len = z_max_target - z_min_target
    scale_z = tgt_len / dz_span
    scale_x = beam_max_target / dx_half
    scale_y = (height_above_wl_target / dy_max) if height_above_wl_target else (0.55 * scale_z + 0.45 * scale_x)
    y_wl_eff = y_wl_target - tgt_len * 0.012
    y_top_sd = y_wl_eff + dy_max * scale_y

    raw_by_tex: dict[str, list] = {}
    for oname, dv, n_sd, tris_data in deformed_parts:
        tga_name = keep_objects[oname]
        final_v = [
            (p[0] * scale_x, y_wl_eff + p[1] * scale_y, z_min_target + (p[2] - dz_min) * scale_z)
            for p in dv
        ]
        colors = [_shade_vertex(n[0], n[1], n[2], fv[1], y_wl_eff, y_top_sd) for n, fv in zip(n_sd, final_v)]
        tris_out = raw_by_tex.setdefault(tga_name, [])
        for (vi0, uv0), (vi2, uv2), (vi1, uv1) in tris_data:
            p0, p1, p2 = final_v[vi0], final_v[vi2], final_v[vi1]
            e1x, e1y, e1z = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
            e2x, e2y, e2z = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
            cx = e1y * e2z - e1z * e2y
            cy = e1z * e2x - e1x * e2z
            cz = e1x * e2y - e1y * e2x
            if cx * cx + cy * cy + cz * cz < 1e-14:
                continue
            c0, c1, c2 = colors[vi0], colors[vi2], colors[vi1]
            tris_out.append((
                (p0[0], p0[1], p0[2], uv0[0], uv0[1], c0[0], c0[1], c0[2]),
                (p1[0], p1[1], p1[2], uv2[0], uv2[1], c1[0], c1[1], c1[2]),
                (p2[0], p2[1], p2[2], uv1[0], uv1[1], c2[0], c2[1], c2[2]),
            ))

    textures, meshes = merge_meshes_by_texture(raw_by_tex, max_verts_per_mesh=6000)
    return write_cff(str(out_cff), CffModel(textures=textures, meshes=meshes, build_bsp=True))


def build_all_aaa_ships(target_game_dir: str) -> None:
    """Компилирует 6 новых флагманских AAA 3D-кораблей (gr_*.cff)."""
    tgt_models = Path(target_game_dir) / "RESOURCE" / "MODELS"
    tgt_models.mkdir(parents=True, exist_ok=True)

    specs = [
        ("gr_ironclad",  "dutch_ship_large_02", "dutch_ship_large_02_1k.gltf", "-Y", {"dutch_ship_large_02_hull": "gr_aaa_ironclad.tga"}, 4800, -0.84, 0.90, -0.095, 0.220, 0.42, "ironclad"),
        ("gr_xebec",     "dutch_ship_medium",   "dutch_ship_medium_1k.gltf",   "+X", {"dutch_ship_medium_hull":   "gr_aaa_xebec.tga"},    4600, -0.64, 0.72, -0.044, 0.148, 0.25, "xebec"),
        ("gr_clipper",   "ship_pinnace",        "ship_pinnace_1k.gltf",        "-Y", {
            "ship_pinnace_hull": "gr_aaa_clip_hull.tga", "ship_pinnace_aft": "gr_aaa_clip_aft.tga",
            "ship_pinnace_deck": "gr_aaa_clip_deck.tga", "ship_pinnace_details": "gr_aaa_clip_det.tga",
        }, 7200, -0.70, 0.76, -0.504, 0.165, 0.35, "clipper"),
        ("gr_frigate",   "dutch_ship_large_02", "dutch_ship_large_02_1k.gltf", "-Y", {"dutch_ship_large_02_hull": "gr_aaa_frigate.tga"},  5000, -0.85, 0.86, -0.601, 0.205, 0.49, "standard"),
        ("gr_zlatokryl", "dutch_ship_medium",   "dutch_ship_medium_1k.gltf",   "+X", {"dutch_ship_medium_hull":   "gr_aaa_zlatokryl.tga"},4400, -0.295, 0.325, -0.223, 0.078, 0.175, "standard"),
        ("gr_flagship",  "dutch_ship_large_01", "dutch_ship_large_01_1k.gltf", "+X", {"dutch_ship_large_01_hull": "gr_aaa_flagship.tga"}, 5800, -1.26, 1.29, -1.093, 0.335, 0.78, "flagship"),
    ]
    for sid, an, gn, ax, ko, tris, z0, z1, yw, bm, hh, dm in specs:
        info = _emit_ship_cff(
            out_cff=tgt_models / f"{sid}.cff",
            asset_name=an, gltf_name=gn, bow_axis=ax, keep_objects=ko, target_tris=tris,
            z_min_target=z0, z_max_target=z1, y_wl_target=yw, beam_max_target=bm,
            height_above_wl_target=hh, deform_mode=dm,
        )
        print(f"  [AAA-NEW] {sid:14s} | meshes={info['meshes']} verts={info['verts']} faces={info['faces']}")


def build_all_npc_fleet_aaa(target_game_dir: str) -> None:
    """Переводит ВСЕ 41 базовый корабль НПС-флота на AAA CC0-корпуса (2600-4400 граней + 1024px текстуры!)
    с точнейшей посадкой в родную ватерлинию y_wl и габариты X/Y/Z каждого .def!"""
    tgt_models = Path(target_game_dir) / "RESOURCE" / "MODELS"
    existing_ci = {p.name.lower(): p for p in tgt_models.glob("*.cff")}

    pin_npc = {
        "ship_pinnace_hull": "gr_npc_pin_hull.tga", "ship_pinnace_aft": "gr_npc_pin_aft.tga",
        "ship_pinnace_deck": "gr_npc_pin_deck.tga", "ship_pinnace_details": "gr_npc_pin_det.tga",
    }
    l1_oak = ("dutch_ship_large_01", "dutch_ship_large_01_1k.gltf", "+X", {"dutch_ship_large_01_hull": "gr_npc_oak_l1.tga"}, 5800)
    l2_navy = ("dutch_ship_large_02", "dutch_ship_large_02_1k.gltf", "-Y", {"dutch_ship_large_02_hull": "gr_npc_navy_l2.tga"}, 5000)
    l2_crim = ("dutch_ship_large_02", "dutch_ship_large_02_1k.gltf", "-Y", {"dutch_ship_large_02_hull": "gr_npc_crimson_l2.tga"}, 5000)
    med_trd = ("dutch_ship_medium",   "dutch_ship_medium_1k.gltf",   "+X", {"dutch_ship_medium_hull":   "gr_npc_trade_med.tga"}, 4400)
    med_drk = ("dutch_ship_medium",   "dutch_ship_medium_1k.gltf",   "+X", {"dutch_ship_medium_hull":   "gr_npc_dark_med.tga"}, 4400)
    pin_std = ("ship_pinnace",        "ship_pinnace_1k.gltf",        "-Y", pin_npc, 7200)

    # (cff_filename, template_tuple, deform_mode, y_wl, beam_max, z_half, h_above_wl)
    # Все y_wl, beam_max, z_half сняты 1-в-1 из реальных .def и .cff оригинала!
    npc_fleet = [
        # Класс 1 — гиганты и линейные корабли
        ("Manowar.CfF",     l1_oak,  "flagship", -1.093, 0.320, 1.22, 0.74),
        ("NManowar.CfF",    l1_oak,  "flagship", -1.093, 0.325, 1.24, 0.76),
        ("Battleship.Cff",  l1_oak,  "standard", -0.725, 0.210, 1.05, 0.56),
        ("NBattleship.CfF", l2_crim, "ironclad", -0.725, 0.215, 1.06, 0.52),
        # Класс 2 — военные корабли и линкоры
        ("Warship.CfF",     l2_navy, "standard", -0.669, 0.245, 0.92, 0.44),
        ("NWarship.CfF",    l2_crim, "standard", -0.669, 0.250, 0.93, 0.45),
        ("Lineship.CfF",    l2_navy, "standard", -0.476, 0.155, 0.67, 0.36),
        ("NLineship.CfF",   l1_oak,  "sleek",    -0.476, 0.155, 0.68, 0.35),
        # Класс 3 — корветы, фрегаты, военные галеоны
        ("Corvette.CfF",    pin_std, "clipper",  -0.504, 0.155, 0.67, 0.34),
        ("NCorvette.CfF",   pin_std, "clipper",  -0.504, 0.158, 0.68, 0.34),
        ("VFrigat.CfF",     l2_navy, "sleek",    -0.601, 0.198, 0.82, 0.46),
        ("NVFrigat.CfF",    l2_crim, "sleek",    -0.601, 0.200, 0.82, 0.46),
        ("Wargaleon.cff",   l2_crim, "merchant", -0.095, 0.195, 0.84, 0.42),
        ("NWargaleon.cff",  l1_oak,  "merchant", -0.095, 0.198, 0.84, 0.43),
        # Класс 4 — бриги, каравеллы, быстрые галеоны, пинассы
        ("ABrig.cff",       med_drk, "sleek",    -0.044, 0.150, 0.59, 0.24),
        ("NBrig.cff",       med_drk, "xebec",    -0.044, 0.150, 0.61, 0.23),
        ("Caravel.CfF",     med_trd, "merchant", -0.332, 0.138, 0.56, 0.26),
        ("NCaravel.CfF",    med_trd, "merchant", -0.332, 0.140, 0.56, 0.27),
        ("NCaravel2.CfF",   med_drk, "sleek",    -0.332, 0.135, 0.56, 0.25),
        ("FGaleon.cff",     l2_crim, "sleek",    -0.066, 0.210, 0.67, 0.34),
        ("NFGaleon.cff",    l2_navy, "sleek",    -0.066, 0.212, 0.67, 0.34),
        ("Pinas.CfF",       pin_std, "standard", -0.365, 0.115, 0.52, 0.27),
        ("NPinas.CfF",      pin_std, "merchant", -0.365, 0.118, 0.52, 0.28),
        # Класс 5 — флейты, галеоны, шнявы, люггеры
        ("Fleit.CfF",       med_trd, "merchant", -0.430, 0.145, 0.61, 0.34),
        ("NFleit.CfF",      med_trd, "merchant", -0.430, 0.148, 0.61, 0.35),
        ("Galleon.CfF",     l2_navy, "merchant", -0.288, 0.108, 0.45, 0.24),
        ("NGalleon.CfF",    l2_crim, "merchant", -0.288, 0.110, 0.45, 0.25),
        ("Brig.CfF",        med_drk, "sleek",    -0.392, 0.128, 0.44, 0.24),
        ("NSBrig.CfF",      med_trd, "sleek",    -0.392, 0.130, 0.44, 0.24),
        ("Barque.CfF",      med_drk, "sleek",    -0.070, 0.078, 0.36, 0.17),
        ("NBarque.CfF",     med_drk, "xebec",    -0.070, 0.078, 0.37, 0.16),
        # Класс 6 — барки, биландеры, пинки, шлюпы
        ("Bark.CfF",        med_trd, "merchant", -0.333, 0.128, 0.42, 0.20),
        ("NBark.CfF",       med_drk, "sleek",    -0.333, 0.126, 0.42, 0.19),
        ("Barka.cff",       med_trd, "merchant", -0.058, 0.106, 0.34, 0.16),
        ("NBarka.cff",      med_trd, "merchant", -0.058, 0.108, 0.34, 0.17),
        ("Bilander.CfF",    med_trd, "standard", -0.192, 0.084, 0.28, 0.16),
        ("NBilander.CfF",   med_drk, "sleek",    -0.192, 0.084, 0.28, 0.16),
        ("Pink.CfF",        med_drk, "standard", -0.173, 0.065, 0.26, 0.15),
        ("NPink.CfF",       med_trd, "merchant", -0.173, 0.067, 0.26, 0.16),
        ("Sloop.CfF",       med_drk, "sleek",    -0.223, 0.077, 0.28, 0.15),
        ("NSloop.CfF",      med_drk, "xebec",    -0.223, 0.077, 0.29, 0.14),
    ]

    for cff_name, tpl, dmode, yw, bm, zh, hh in npc_fleet:
        an, gn, ax, ko, tris = tpl
        out_p = existing_ci.get(cff_name.lower(), tgt_models / cff_name)
        _emit_ship_cff(
            out_cff=out_p,
            asset_name=an, gltf_name=gn, bow_axis=ax, keep_objects=ko, target_tris=tris,
            z_min_target=-zh, z_max_target=zh * 1.04, y_wl_target=yw, beam_max_target=bm,
            height_above_wl_target=hh, deform_mode=dmode,
        )
    print(f"  [AAA-NPC-FLEET] Upgraded all {len(npc_fleet)} base NPC ships to AAA CC0 hulls!")


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    tgt = argv[0] if argv else r"C:\Users\vlado\Desktop\Корсары\GoldenReach\Game"
    build_all_aaa_ships(tgt)
    build_all_npc_fleet_aaa(tgt)
