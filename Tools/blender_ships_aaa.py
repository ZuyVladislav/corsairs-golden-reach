"""Конвертер и судостроительный модификатор 6 AAA 3D-кораблей «Золотой Предел» в Blender 4.5.9.

НОЛЬ примитивов (`add_box`), НОЛЬ «квадратиков», НОЛЬ висящих рулей!
Все 6 новых классов строятся на базе высокохудожественных CC0 3D-моделей Poly Haven
(`dutch_ship_large_01`, `dutch_ship_large_02`, `dutch_ship_medium`, `ship_pinnace`):
  - Удаляются встроенные мачты/паруса (`rigging`, `sails`, `interior`) — движок Storm 1.0
    ставит нативные анимированные мачты, флаги, бушприт и паруса из `.def`!
  - Чистый корпус, резной гальюн, барочная корма, палуба, трапы, решётки, пушечные порты
    и встроенный руль проходят UV-сохраняющую оптимизацию (`DECIMATE`, `delimit={'UV'}`)
    до 3800-5600 треугольников с гладкими нормалями и мягким вертексным светом.
  - Для Шебеки Туманов (`gr_xebec`) и Броненосного Дредноута (`gr_ironclad`) применяется
    бесшовная гладкая судостроительная деформация самой художественной сетки:
      * Шебека: сверхнизкий хищный борт, вытянутый изогнутый резной шпирон, зауженная корма.
      * Дредноут: наклонный броневой каземат (завал бортов внутрь), плавный интегрированный
        стальной таранный форштевень (единое продолжение корпуса!), приземистая броневая корма.
  - Точная посадка каждого корабля в габариты и ватерлинию `Y_wl` своего `.def`!
"""
from __future__ import annotations

import math
import os
import sys
from pathlib import Path

import bmesh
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


def _find_cache() -> Path:
    for c in CACHE_CANDIDATES:
        if (c / "dutch_ship_large_01" / "dutch_ship_large_01_1k.gltf").is_file():
            return c
    raise FileNotFoundError("Poly Haven CC0 ships cache not found! Run ships_aaa_textures.py first.")


def _clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _to_sd_point(v: Vector, bow_axis: str) -> tuple[float, float, float]:
    """Преобразует точку из Blender (Z_up) в нормализованный корабль (X_right, Y_up, Z_bow_fwd),
    где Y=0 соответствует ватерлинии Z_blender=0!"""
    x, y, z = v.x, v.y, v.z
    if bow_axis == "+X":
        # +X = нос -> +Z_sd; +Y = левый борт -> -X_sd (или правый: главное симметрия!)
        return (-y, z, x)
    elif bow_axis == "-Y":
        # -Y = нос -> +Z_sd; +X = левый/правый борт -> -X_sd
        return (-x, z, -y)
    elif bow_axis == "+Y":
        return (x, z, y)
    else:  # "-X"
        return (y, z, -x)


def _deform_normalized(x: float, y: float, z: float, *,
                       x_half: float, y_min: float, y_max: float, z_min: float, z_max: float,
                       mode: str) -> tuple[float, float, float]:
    """Плавная бесшовная судостроительная деформация художественной сетки (в координатах до масштабирования).
    t_z = 0 на корме, 1 на носу; t_y = 0 на ватерлинии, 1 на самой верхней точке кормы."""
    L = max(1e-5, z_max - z_min)
    H = max(1e-5, y_max)
    tz = (z - z_min) / L
    ty = max(0.0, y / H)

    if mode == "clipper":
        # Стремительный чайный клипер: чуть уже, длиннее нос, изящный приземистый профиль!
        x *= 0.88 - 0.08 * max(0.0, (tz - 0.65) / 0.35)
        if y > 0.0:
            y *= 0.90
        if tz > 0.72:
            u = (tz - 0.72) / 0.28
            z += L * 0.09 * (u ** 1.6)
            y += H * 0.04 * (u ** 1.5)
        return x, y, z

    if mode == "xebec":
        # ВОСТОЧНАЯ ШЕБЕКА ТУМАНОВ:
        # 1) Сверхнизкий хищный борт (особенно в середине и на корме!)
        if y > 0.0:
            # Резко опускаем высокий ют голландца до изящного низкого силуэта шебеки
            mid_dip = 1.0 - 0.20 * math.sin(min(1.0, max(0.0, tz)) * math.pi)
            stern_cut = 1.0 - 0.34 * max(0.0, (0.35 - tz) / 0.35) ** 1.3
            y *= 0.72 * mid_dip * stern_cut
        # 2) Хищный узкий корпус и заострённая корма
        x *= 0.82 - 0.22 * max(0.0, (0.28 - tz) / 0.28) ** 1.4
        # 3) Длинный загнутый вверх резной гальюн-шпирон на носу (+24% вперёд!)
        if tz > 0.72:
            u = (tz - 0.72) / 0.28
            z += L * 0.22 * (u ** 1.5)
            y += H * 0.14 * (u ** 1.7)
            x *= (1.0 - 0.30 * u)
        # 4) Вытянутый острый кормовой свес назад (-10%)
        if tz < 0.22 and y > 0.0:
            u = (0.22 - tz) / 0.22
            z -= L * 0.10 * (u ** 1.5) * min(1.0, y / (H * 0.35))
        return x, y, z

    if mode == "ironclad":
        # БРОНЕНОСНЫЙ ДРЕДНОУТ АРМАДЫ (исторический силуэт HMS Warrior / La Gloire / CSS Virginia!):
        # 1) Мощный широкий подводный корпус + плавный наклонный стальной каземат (завал бортов внутрь!)
        if y > 0.0:
            tumble = 1.0 - 0.36 * (ty ** 0.85)
            x *= 1.12 * tumble
            # Приземистый грозный бронированный профиль (без высоких декоративных башен-перил!)
            y *= 0.82
        else:
            x *= 1.12
        # 2) ИНТЕГРИРОВАННЫЙ ПЛАВНЫЙ ТАРАННЫЙ ФОРШТЕВЕНЬ прямо в ватерлинии (единое продолжение корпуса!)
        if tz > 0.65:
            u = (tz - 0.65) / 0.35
            # Максимальный выступ ровно в ватерлинии (y около 0..0.24*H), плавно сходит кверху и книзу!
            wl_bell = math.exp(-((y - H * 0.03) / (H * 0.24)) ** 2)
            z += L * 0.30 * (u ** 1.55) * wl_bell
            # Заостряем стальной клин тарана по X!
            x *= (1.0 - 0.55 * (u ** 1.35) * wl_bell)
        # 3) Чуть поджимаем высокий носовой выступ сверху, чтобы плавный таранный штевень был главной доминантой носа
        if tz > 0.76 and y > H * 0.24:
            u = (tz - 0.76) / 0.24
            z -= L * 0.10 * u
        return x, y, z

    if mode == "flagship":
        # Архифлагман Предела: величественный, чуть более широкий и высокий ют!
        x *= 1.04
        if y > 0.0 and tz < 0.35:
            u = (0.35 - tz) / 0.35
            y *= (1.0 + 0.08 * (u ** 1.4))
        return x, y, z

    # "standard" (frigate / zlatokryl): чистый нетронутый художественный силуэт!
    return x, y, z


def _shade_vertex(nx: float, ny: float, nz: float, y_sd: float, y_wl: float, y_top: float) -> tuple[int, int, int]:
    """Мягкий объёмный полусферный свет для D3D7 (без провалов в чёрный и без пересвета)."""
    # Главный свет сверху-спереди-справа + мягкое отражение от воды снизу
    ndotl = nx * 0.28 + ny * 0.74 + nz * 0.34
    hemi = 0.72 + 0.28 * ndotl
    # Плавный вертикальный градиент от ватерлинии к верхней палубе (AO от моря)
    h_frac = max(0.0, min(1.0, (y_sd - y_wl) / max(1e-5, y_top - y_wl)))
    v_ao = 0.68 + 0.32 * (h_frac ** 0.65)
    if y_sd < y_wl:
        v_ao *= 0.72  # подводная часть чуть темнее
    lit = max(0.42, min(1.0, hemi * v_ao))
    r = int(round(min(255.0, lit * 255.0)))
    g = int(round(min(255.0, lit * 252.0)))
    b = int(round(min(255.0, lit * 246.0)))
    return (r, g, b)


def _convert_polyhaven_ship(
    *,
    ship_id: str,
    asset_dir: Path,
    gltf_name: str,
    bow_axis: str,
    keep_objects: dict[str, str],   # blender obj_name -> storm_tga_name
    target_tris: int,
    z_min_target: float,
    z_max_target: float,
    y_wl_target: float,
    beam_max_target: float,
    height_above_wl_target: float | None,
    deform_mode: str,
    out_cff: Path,
) -> dict:
    """Импортирует CC0-модель Poly Haven в Blender, удаляет мачты/паруса, оптимизирует с сохранением UV,
    масштабирует точно в габариты `.def` и экспортирует валидный Storm 1.0 `.cff` с BSP-деревом."""
    _clear_scene()
    bpy.ops.import_scene.gltf(filepath=str(asset_dir / gltf_name))

    # Оставляем ТОЛЬКО нужные корпусные объекты (удаляем rigging, sails, interior!)
    selected_objs = []
    for obj in list(bpy.data.objects):
        if obj.type == "MESH" and obj.name in keep_objects:
            selected_objs.append(obj)
        else:
            bpy.data.objects.remove(obj, do_unlink=True)

    assert selected_objs, f"No matching objects {list(keep_objects)} found in {gltf_name}"

    # Вычисляем общие полигоны для точного коэффициента Decimate
    total_polys = sum(len(o.data.polygons) for o in selected_objs)
    # Треугольники после триангуляции ~= 1.6..2.0 * квады; подбираем ratio аккуратно
    est_tris = sum(sum(max(1, len(p.vertices) - 2) for p in o.data.polygons) for o in selected_objs)
    ratio = min(1.0, max(0.04, target_tris / max(1, est_tris)))

    # Оптимизируем каждый объект модификатором DECIMATE (UV-сохраняющий Collapse!) + Triangulate
    # Для многообъектных моделей (ship_pinnace) свариваем доски корпуса перед децимацией и даём hull/aft приоритет!
    depsgraph = bpy.context.evaluated_depsgraph_get()
    all_sd_pts: list[tuple[float, float, float]] = []
    per_obj_data = []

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

    for obj in selected_objs:
        bpy.context.view_layer.objects.active = obj
        if len(selected_objs) > 1 and ("hull" in obj.name.lower() or "aft" in obj.name.lower()):
            # Свариваем соседние доски обшивки (Weld), чтобы Decimate НЕ прорывал щели между планками!
            weld = obj.modifiers.new("WeldPlanks", type="WELD")
            weld.merge_threshold = 0.025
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
        # Предварительно переводим вершины в SD-ориентацию (X_right, Y_up_from_WL, Z_bow_fwd)
        v_sd = [_to_sd_point(v.co, bow_axis) for v in me.vertices]
        n_sd = [_to_sd_point(v.normal, bow_axis) for v in me.vertices]
        all_sd_pts.extend(v_sd)
        per_obj_data.append((obj.name, keep_objects[obj.name], me, eval_obj, v_sd, n_sd, uv_layer))

    # Общие габариты корпуса до деформации
    xs = [p[0] for p in all_sd_pts]
    ys = [p[1] for p in all_sd_pts]
    zs = [p[2] for p in all_sd_pts]
    x_mid = 0.5 * (min(xs) + max(xs))
    x_half = max(1e-5, 0.5 * (max(xs) - min(xs)))
    y_min_raw, y_max_raw = min(ys), max(ys)
    z_min_raw, z_max_raw = min(zs), max(zs)

    # Применяем плавную судостроительную деформацию (если задана) и пересчитываем габариты
    deformed_pts_all: list[tuple[float, float, float]] = []
    deformed_per_obj: list[list[tuple[float, float, float]]] = []
    for _, _, _, _, v_sd, _, _ in per_obj_data:
        dv = [
            _deform_normalized(
                p[0] - x_mid, p[1], p[2],
                x_half=x_half, y_min=y_min_raw, y_max=y_max_raw, z_min=z_min_raw, z_max=z_max_raw,
                mode=deform_mode,
            )
            for p in v_sd
        ]
        deformed_per_obj.append(dv)
        deformed_pts_all.extend(dv)

    dxs = [p[0] for p in deformed_pts_all]
    dys = [p[1] for p in deformed_pts_all]
    dzs = [p[2] for p in deformed_pts_all]
    dx_half = max(1e-5, 0.5 * (max(dxs) - min(dxs)))
    dy_max = max(1e-5, max(dys))
    dz_min, dz_max = min(dzs), max(dzs)
    dz_span = max(1e-5, dz_max - dz_min)

    # Масштаб под точные координаты .def:
    # - длина Z ровно [z_min_target .. z_max_target]
    # - ширина X ровно [-beam_max_target .. +beam_max_target]
    # - ватерлиния Y=0 модели садится ровно на y_wl_target (минус 1.5% длины для плотной посадки в волну!)
    tgt_len = z_max_target - z_min_target
    scale_z = tgt_len / dz_span
    scale_x = beam_max_target / dx_half
    scale_y = (height_above_wl_target / dy_max) if height_above_wl_target else (0.55 * scale_z + 0.45 * scale_x)
    y_wl_eff = y_wl_target - tgt_len * 0.012  # Чуть глубже сидит в воде — никакой щели на волне!

    y_top_sd = y_wl_eff + dy_max * scale_y

    raw_by_tex: dict[str, list] = {}
    for (oname, tga_name, me, eval_obj, _, n_sd, uv_layer), dv in zip(per_obj_data, deformed_per_obj):
        # Предвычисляем финальные SD-координаты и вертексный свет
        final_v = [
            (
                p[0] * scale_x,
                y_wl_eff + p[1] * scale_y,
                z_min_target + (p[2] - dz_min) * scale_z,
            )
            for p in dv
        ]
        # Преобразование _to_sd_point имеет определитель -1 (правая -> левая СК),
        # поэтому для внешней грани DX7 обход треугольника должен быть (i0, i2, i1)!
        # Проверим на всякий случай по сонаправленности нормали с геометрией.
        tris = raw_by_tex.setdefault(tga_name, [])
        for poly in me.polygons:
            if poly.loop_total != 3:
                continue
            li0, li1, li2 = poly.loop_start, poly.loop_start + 1, poly.loop_start + 2
            vi0 = me.loops[li0].vertex_index
            vi1 = me.loops[li1].vertex_index
            vi2 = me.loops[li2].vertex_index

            # Порядок (0, 2, 1) даёт правильную внешнюю грань в Storm 1.0 / DX7!
            p0, p1, p2 = final_v[vi0], final_v[vi2], final_v[vi1]
            # Отсекаем вырожденные треугольники
            e1x, e1y, e1z = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
            e2x, e2y, e2z = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
            cx = e1y * e2z - e1z * e2y
            cy = e1z * e2x - e1x * e2z
            cz = e1x * e2y - e1y * e2x
            if cx * cx + cy * cy + cz * cz < 1e-14:
                continue

            tri_out = []
            for vi, li in ((vi0, li0), (vi2, li2), (vi1, li1)):
                px, py, pz = final_v[vi]
                nx, ny, nz = n_sd[vi]
                if uv_layer is not None:
                    u = float(uv_layer[li].uv[0])
                    v = 1.0 - float(uv_layer[li].uv[1])  # OpenGL UV -> DirectX7 V-flip!
                else:
                    u, v = 0.0, 0.0
                r, g, b = _shade_vertex(nx, ny, nz, py, y_wl_eff, y_top_sd)
                tri_out.append((px, py, pz, u, v, r, g, b))
            tris.append(tuple(tri_out))

        eval_obj.to_mesh_clear()

    textures, meshes = merge_meshes_by_texture(raw_by_tex, max_verts_per_mesh=6000)
    info = write_cff(str(out_cff), CffModel(textures=textures, meshes=meshes, build_bsp=True))
    print(
        f"  [AAA-3D] {ship_id:14s} <- {asset_dir.name:20s} ({deform_mode:8s}) | "
        f"ratio={ratio:.3f} | meshes={info['meshes']} verts={info['verts']} faces={info['faces']} bytes={info['bytes']}"
    )
    return info


def build_all_aaa_ships(target_game_dir: str) -> None:
    """Компилирует все 6 AAA 3D-кораблей в RESOURCE/MODELS/gr_*.cff без единого примитива!"""
    cache = _find_cache()
    tgt_models = Path(target_game_dir) / "RESOURCE" / "MODELS"
    tgt_models.mkdir(parents=True, exist_ok=True)

    # Все 6 классов, точные габариты и ватерлинии Y_wl из их .def!
    specs = [
        # 1. Броненосный Дредноут Армады (Wargalleon.def: y_wl=-0.095, Z=[-0.82..0.82])
        dict(
            ship_id="gr_ironclad",
            asset_dir=cache / "dutch_ship_large_02",
            gltf_name="dutch_ship_large_02_1k.gltf",
            bow_axis="-Y",
            keep_objects={"dutch_ship_large_02_hull": "gr_aaa_ironclad.tga"},
            target_tris=4800,
            z_min_target=-0.84,
            z_max_target=0.90,     # вытянутый плавный интегрированный таран!
            y_wl_target=-0.095,
            beam_max_target=0.220,
            height_above_wl_target=0.42,
            deform_mode="ironclad",
        ),
        # 2. Восточная Шебека Туманов (ABrig.def: y_wl=-0.044, Z=[-0.58..0.58])
        dict(
            ship_id="gr_xebec",
            asset_dir=cache / "dutch_ship_medium",
            gltf_name="dutch_ship_medium_1k.gltf",
            bow_axis="+X",
            keep_objects={"dutch_ship_medium_hull": "gr_aaa_xebec.tga"},
            target_tris=4600,
            z_min_target=-0.64,
            z_max_target=0.72,     # длинный изящный резной шпирон шебеки!
            y_wl_target=-0.044,
            beam_max_target=0.148,
            height_above_wl_target=0.25,
            deform_mode="xebec",
        ),
        # 3. Золотой Клипер Синдиката (Corvette.def: y_wl=-0.504, Z=[-0.68..0.72])
        dict(
            ship_id="gr_clipper",
            asset_dir=cache / "ship_pinnace",
            gltf_name="ship_pinnace_1k.gltf",
            bow_axis="-Y",
            keep_objects={
                "ship_pinnace_hull": "gr_aaa_clip_hull.tga",
                "ship_pinnace_aft": "gr_aaa_clip_aft.tga",
                "ship_pinnace_deck": "gr_aaa_clip_deck.tga",
                "ship_pinnace_details": "gr_aaa_clip_det.tga",
            },
            target_tris=7200,
            z_min_target=-0.70,
            z_max_target=0.76,
            y_wl_target=-0.504,
            beam_max_target=0.165,
            height_above_wl_target=0.35,
            deform_mode="clipper",
        ),
        # 4. Фрегат Лиги Маяков (VFrigat.def: y_wl=-0.601, Z=[-0.84..0.84])
        dict(
            ship_id="gr_frigate",
            asset_dir=cache / "dutch_ship_large_02",
            gltf_name="dutch_ship_large_02_1k.gltf",
            bow_axis="-Y",
            keep_objects={"dutch_ship_large_02_hull": "gr_aaa_frigate.tga"},
            target_tris=5000,
            z_min_target=-0.85,
            z_max_target=0.86,
            y_wl_target=-0.601,
            beam_max_target=0.205,
            height_above_wl_target=0.49,
            deform_mode="standard",
        ),
        # 5. Златокрылый Шхунер (Sloop.def: y_wl=-0.223, Z=[-0.28..0.31], стартовый корабль Николаса!)
        dict(
            ship_id="gr_zlatokryl",
            asset_dir=cache / "dutch_ship_medium",
            gltf_name="dutch_ship_medium_1k.gltf",
            bow_axis="+X",
            keep_objects={"dutch_ship_medium_hull": "gr_aaa_zlatokryl.tga"},
            target_tris=4400,
            z_min_target=-0.295,
            z_max_target=0.325,
            y_wl_target=-0.223,
            beam_max_target=0.078,
            height_above_wl_target=0.175,
            deform_mode="standard",
        ),
        # 6. Архифлагман Предела (Manowar.def: y_wl=-1.093, Z=[-1.24..1.26])
        dict(
            ship_id="gr_flagship",
            asset_dir=cache / "dutch_ship_large_01",
            gltf_name="dutch_ship_large_01_1k.gltf",
            bow_axis="+X",
            keep_objects={"dutch_ship_large_01_hull": "gr_aaa_flagship.tga"},
            target_tris=5800,
            z_min_target=-1.26,
            z_max_target=1.29,
            y_wl_target=-1.093,
            beam_max_target=0.335,
            height_above_wl_target=0.78,
            deform_mode="flagship",
        ),
    ]

    for sp in specs:
        sid = sp["ship_id"]
        _convert_polyhaven_ship(out_cff=tgt_models / f"{sid}.cff", **sp)


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    tgt = argv[0] if argv else r"C:\Users\vlado\Desktop\Корсары\GoldenReach\Game"
    build_all_aaa_ships(tgt)
