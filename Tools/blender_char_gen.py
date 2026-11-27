"""Генератор обновлённых 3D-персонажей в Blender 4.5.9 (новые 3D-шляпы, плюмажи, шлемы, эполеты, плащи)
с сохранением 100% нативной 531-кадровой анимации сегментов Sea Dogs 1.061.

Запуск:
  blender --background --python Tools/blender_char_gen.py -- <base_game_dir> <target_game_dir>
"""
from __future__ import annotations

import math
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import bpy
import bmesh

from cff_codec import CffMesh, read_cff, write_cff
from blender_poc import add_box, add_cone, add_cylinder, bake_vertex_lighting, _inv_transform_to_bone, clear_scene


def _bmesh_to_bone_mesh(bm, f0, tex_index: int, name: str, uv_regions: dict[int, tuple[float, float, float, float]]) -> CffMesh:
    """Конвертирует bmesh (мировые координаты SD) в локальный CffMesh, привязанный к кости с frame 0."""
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.normal_update()
    verts = []
    faces = []
    for f in bm.faces:
        if len(f.loops) != 3:
            continue
        idxs = []
        n_sd = (f.normal.x, f.normal.z, f.normal.y)
        u0, u1, v0, v1 = uv_regions.get(f.material_index, (0.08, 0.42, 0.24, 0.46))
        uv_pts = [(u0, v0), (u1, v0), (u1, v1)]
        rgb = bake_vertex_lighting((0.0, 0.72, 0.0), n_sd, lights=[], ambient=(0.46, 0.44, 0.42), sun_dir=(0.35, 0.85, -0.40), sun_col=(0.56, 0.54, 0.48))
        for k, lp in enumerate((f.loops[0], f.loops[2], f.loops[1])):
            co = lp.vert.co
            wpt = (co.x, co.z, co.y)  # SD world (x, y_up, z)
            lpt = _inv_transform_to_bone(wpt, f0)
            idxs.append(len(verts))
            verts.append((lpt[0], lpt[1], lpt[2], uv_pts[k][0], uv_pts[k][1], rgb[0], rgb[1], rgb[2]))
        faces.append((idxs[0], idxs[1], idxs[2]))
    return CffMesh(name=name, tex_index=tex_index, vertices=verts, faces=faces, anim_frames=[], unknown_flag=1)


def _make_tricorne_bm(cx, top_y, cz, scale=1.0, plume_side=-1, broad_brim=False):
    """Изящная анатомическая 3D-треуголка или широкополая капитанская шляпа с золотым кантом и изогнутым пером."""
    bm = bmesh.new()
    s = scale
    # Плавная тулья (14 граней)
    add_cone(bm, cx, top_y + 0.010 * s, cz, r1=0.043 * s, r2=0.035 * s, height=0.036 * s, segs=14, mat_idx=0)
    if broad_brim:
        # Широкополая корсарская шляпа с загнутым левым полем и серебряной пряжкой
        add_cylinder(bm, cx, top_y - 0.004 * s, cz, radius=0.088 * s, height=0.006 * s, segs=16, mat_idx=0)
        add_cylinder(bm, cx, top_y + 0.002 * s, cz, radius=0.045 * s, height=0.009 * s, segs=14, mat_idx=1)  # золотая лента
        # Подвёрнутое боковое крыло
        add_box(bm, cx + plume_side * 0.068 * s, top_y + 0.012 * s, cz + 0.004 * s, 0.012 * s, 0.034 * s, 0.072 * s, mat_idx=0, rot_z=math.radians(plume_side * 12))
    else:
        # Классическая капитанская треуголка: узкие аккуратные поля + золотая кайма
        # Передний острый угол (смотрит в -Z) + два боковых крыла + заднее крыло
        add_cylinder(bm, cx, top_y - 0.003 * s, cz, radius=0.056 * s, height=0.006 * s, segs=12, mat_idx=0)
        add_box(bm, cx - 0.028 * s, top_y + 0.010 * s, cz - 0.026 * s, 0.064 * s, 0.026 * s, 0.007 * s, mat_idx=0, rot_z=math.radians(34))
        add_box(bm, cx + 0.028 * s, top_y + 0.010 * s, cz - 0.026 * s, 0.064 * s, 0.026 * s, 0.007 * s, mat_idx=0, rot_z=math.radians(-34))
        add_box(bm, cx, top_y + 0.012 * s, cz + 0.044 * s, 0.098 * s, 0.028 * s, 0.007 * s, mat_idx=0)
        # Тонкий золотой галун по кромке
        add_box(bm, cx - 0.028 * s, top_y + 0.024 * s, cz - 0.026 * s, 0.066 * s, 0.004 * s, 0.009 * s, mat_idx=1, rot_z=math.radians(34))
        add_box(bm, cx + 0.028 * s, top_y + 0.024 * s, cz - 0.026 * s, 0.066 * s, 0.004 * s, 0.009 * s, mat_idx=1, rot_z=math.radians(-34))
        add_box(bm, cx, top_y + 0.027 * s, cz + 0.044 * s, 0.100 * s, 0.004 * s, 0.009 * s, mat_idx=1)

    # Пышное изогнутое перо из 4 плавных звеньев
    ps = plume_side
    add_box(bm, cx + ps * 0.044 * s, top_y + 0.026 * s, cz + 0.005 * s, 0.011 * s, 0.022 * s, 0.036 * s, mat_idx=2, rot_z=math.radians(-ps * 14))
    add_box(bm, cx + ps * 0.052 * s, top_y + 0.040 * s, cz + 0.038 * s, 0.010 * s, 0.020 * s, 0.042 * s, mat_idx=2, rot_z=math.radians(-ps * 22))
    add_box(bm, cx + ps * 0.058 * s, top_y + 0.042 * s, cz + 0.074 * s, 0.009 * s, 0.016 * s, 0.038 * s, mat_idx=2, rot_z=math.radians(-ps * 30))
    add_box(bm, cx + ps * 0.062 * s, top_y + 0.032 * s, cz + 0.104 * s, 0.007 * s, 0.012 * s, 0.028 * s, mat_idx=2, rot_z=math.radians(-ps * 38))
    return bm


def _make_morion_helmet_bm(cx, top_y, cz, scale=1.0):
    """3D-шлем-морион с высоким гребнем для командоров Железной Армады."""
    bm = bmesh.new()
    s = scale
    add_cone(bm, cx, top_y + 0.008 * s, cz, r1=0.046 * s, r2=0.028 * s, height=0.048 * s, segs=12, mat_idx=0)
    # Изогнутые поля мориона (нос и затылок вверх)
    add_cylinder(bm, cx, top_y - 0.008 * s, cz, radius=0.064 * s, height=0.007 * s, segs=14, mat_idx=0)
    # Высокий золотой гребень вдоль оси Z
    add_box(bm, cx, top_y + 0.036 * s, cz, 0.010 * s, 0.034 * s, 0.095 * s, mat_idx=1)
    # Алый султан сзади
    add_box(bm, cx, top_y + 0.030 * s, cz + 0.065 * s, 0.016 * s, 0.032 * s, 0.048 * s, mat_idx=2)
    return bm


def _make_epaulets_and_cloak_bm(body_top_y, with_cloak=False):
    """Аккуратные золотые 3D-эполеты плотно на плечах + опциональный плащ за спиной."""
    bm = bmesh.new()
    ey = body_top_y - 0.064
    for sx in (-1, 1):
        add_box(bm, sx * 0.074, ey, -0.004, 0.036, 0.010, 0.032, mat_idx=1, rot_z=math.radians(-sx * 8))
        add_cylinder(bm, sx * 0.092, ey - 0.004, -0.004, 0.015, 0.012, segs=8, mat_idx=1)
    if with_cloak:
        add_box(bm, 0.0, ey - 0.12, 0.055, 0.175, 0.24, 0.018, mat_idx=0)
        add_box(bm, 0.0, ey - 0.004, 0.032, 0.165, 0.018, 0.045, mat_idx=1)
    return bm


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
        t = model.textures[m.tex_index].lower()
        if any(k in t for k in keywords) and m.anim_frames:
            return i
    return None


def upgrade_character_3d(
    base_game_dir: str,
    target_game_dir: str,
    cff_name: str,
    hat_tex: str,
    hat_style: str = "tricorne",
    with_epaulets: bool = True,
    with_cloak: bool = False,
    replace_ponytail: bool = False,
):
    """Апгрейдит 3D-персонажа в Blender, добавляя новую 3D-шляпу/шлем, эполеты и/или плащ на нативной анимации."""
    src_p = os.path.join(base_game_dir, "RESOURCE", "MODELS", "CHARACTERS", cff_name)
    if not os.path.exists(src_p):
        return None
    model = read_cff(src_p)
    head_idx = _find_segment(model, ("head", "face"))
    body_idx = _find_segment(model, ("body",))
    if head_idx is None:
        return None

    tex_idx = len(model.textures)
    model.textures.append(hat_tex)
    if model.materials is not None:
        model.materials.append(((0, 0, 0, 0, 0, 0, 0, 0xFFFFFFFF, 0, 1), [(tex_idx, 1.0, 2, 0, 4)]))

    uv_regions = {
        0: (0.08, 0.42, 0.24, 0.46),  # основная ткань/металл
        1: (0.08, 0.42, 0.62, 0.90),  # золото/галун
        2: (0.56, 0.94, 0.60, 0.94),  # перо/плюмаж
    }

    # Вычисляем точный мировой bbox головы в кадре 0 (посадка шляпы плотно на макушку!)
    hx0, hx1, hy0, hy1, hz0, hz1 = _world_bbox_of_mesh(model.meshes[head_idx])
    hcx = (hx0 + hx1) * 0.5
    hcz = (hz0 + hz1) * 0.5 - 0.004
    top_y = hy1 - 0.025

    if hat_style == "morion":
        bm_hat = _make_morion_helmet_bm(hcx, top_y, hcz, scale=1.02)
    elif hat_style == "broad":
        bm_hat = _make_tricorne_bm(hcx, top_y, hcz, scale=1.05, plume_side=-1, broad_brim=True)
    else:
        bm_hat = _make_tricorne_bm(hcx, top_y, hcz, scale=1.02, plume_side=-1, broad_brim=False)

    # Для Архилоцмана Корвина Вейла (Beltrop.cff) добавляем настоящую 3D-повязку на один глаз прямо на голову!
    if cff_name.lower() == "beltrop.cff":
        eye_y = hy0 + (hy1 - hy0) * 0.55
        eye_z = hz0 - 0.004  # лицевая сторона (-Z)
        add_box(bm_hat, hcx - 0.015, eye_y, eye_z, 0.022, 0.016, 0.007, mat_idx=0)
        add_box(bm_hat, hcx, eye_y + 0.014, hcz, 0.072, 0.005, 0.076, mat_idx=0, rot_z=math.radians(16))

    head_mesh = model.meshes[head_idx]
    hat_m = _bmesh_to_bone_mesh(bm_hat, head_mesh.anim_frames[0], tex_idx, "Hat3", uv_regions)
    hat_m.anim_frames = head_mesh.anim_frames
    bm_hat.free()

    # Убираем старую шляпу/хвостик если она была, либо добавляем новый сегмент шляпы!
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
            # Удаляем только старое перо на шляпе (не трогая гусиное перо pero.tga в руке губернатора!)
            old_pl = _find_segment(model, ("plumage", "admiral-pero", "fither"))
            if old_pl is not None and old_pl != old_hat:
                model.meshes.pop(old_pl)
    if not replaced:
        model.meshes.append(hat_m)

    if (with_epaulets or with_cloak) and body_idx is not None:
        # Повторно ищем body_idx на случай pop выше
        body_idx = _find_segment(model, ("body",))
        if body_idx is not None:
            bmesh_body = model.meshes[body_idx]
            _, _, _, by1, _, _ = _world_bbox_of_mesh(bmesh_body)
            bm_ep = _make_epaulets_and_cloak_bm(by1, with_cloak=with_cloak)
            ep_m = _bmesh_to_bone_mesh(bm_ep, bmesh_body.anim_frames[0], tex_idx, "Epol", uv_regions)
            ep_m.anim_frames = bmesh_body.anim_frames
            bm_ep.free()
            model.meshes.append(ep_m)

    out_p = os.path.join(target_game_dir, "RESOURCE", "MODELS", "CHARACTERS", cff_name)
    st = write_cff(out_p, model, character_mode=True)
    return st


def main():
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    base_game = args[0] if len(args) > 0 else r"C:\Users\vlado\Desktop\Корсары\Game"
    target_game = args[1] if len(args) > 1 else r"C:\Users\vlado\Desktop\Корсары\GoldenReach\Game"

    clear_scene()
    plan = [
        # Главный герой: повзрослевший Николас Шарп (изящная 3D-треуголка с пером + золотые эполеты)
        ("Hero.cff",        "gr_hat_nicolas.tga", "tricorne", True,  False, True),
        ("Hero1.cff",       "gr_hat_nicolas.tga", "tricorne", True,  False, True),
        # Архилоцман Корвин Вейл (БЫВШИЙ Beltrop.cff — широкополая корсарская шляпа + плащ-пелерина + эполеты!)
        ("Beltrop.cff",     "gr_hat_mist.tga",    "broad",    True,  True,  False),
        # Адмирал и Советники Золотого Синдиката
        ("Admiral.cff",     "gr_hat_synd.tga",    "tricorne", True,  True,  False),
        ("hubernator1.cff", "gr_hat_synd.tga",    "tricorne", True,  False, False),
        ("hubernator2.cff", "gr_hat_synd.tga",    "tricorne", True,  True,  False),
        # Консулы Лиги Маяков
        ("hubernator3.cff", "gr_hat_leag.tga",    "broad",    True,  False, False),
        ("hubernator4.cff", "gr_hat_leag.tga",    "broad",    True,  True,  False),
        # Командоры Железной Армады (3D-шлем-морион с гребнем + плащ!)
        ("hubernator5.cff", "gr_hat_arma.tga",    "morion",   True,  True,  False),
        ("hubernator6.cff", "gr_hat_arma.tga",    "morion",   True,  True,  False),
        # Особые капитаны и союзники
        ("Maurikio.cff",    "gr_hat_leag.tga",    "broad",    True,  True,  False),
        ("Ulsson.cff",      "gr_hat_mist.tga",    "broad",    False, True,  False),
        # Гвардия и солдаты 4 новых сил
        ("Soldier_Eng.cff", "gr_hat_synd.tga",    "tricorne", True,  False, False),
        ("Soldier_Eng1.cff","gr_hat_synd.tga",    "tricorne", True,  False, False),
        ("Soldier_Eng2.cff","gr_hat_synd.tga",    "tricorne", True,  False, False),
        ("Soldier_Fra.cff", "gr_hat_leag.tga",    "tricorne", True,  False, False),
        ("Soldier_Fra1.cff","gr_hat_leag.tga",    "tricorne", True,  False, False),
        ("Soldier_Fra2.cff","gr_hat_leag.tga",    "tricorne", True,  False, False),
        ("Soldier_Spa.cff", "gr_hat_arma.tga",    "morion",   True,  False, False),
        ("Soldier_Spa1.cff","gr_hat_arma.tga",    "morion",   True,  False, False),
        ("Soldier_Spa2.cff","gr_hat_arma.tga",    "morion",   True,  False, False),
        # Корсары Братства Туманов
        ("Pirat.cff",       "gr_hat_mist.tga",    "broad",    False, True,  False),
        ("Pirat1.cff",      "gr_hat_mist.tga",    "tricorne", False, False, False),
        ("Pirat2.cff",      "gr_hat_mist.tga",    "broad",    False, False, False),
        ("Pirat3.cff",      "gr_hat_mist.tga",    "tricorne", True,  True,  False),
    ]
    done = 0
    for cff_n, htex, hstyle, ep, cl, rpt in plan:
        st = upgrade_character_3d(base_game, target_game, cff_n, htex, hstyle, ep, cl, rpt)
        if st:
            done += 1
            print(f"[CHAR3D] {cff_n:18s} -> style={hstyle:8s} cloak={cl} meshes={st['meshes']} faces={st['faces']}")
    print(f"[CHAR3D] Total upgraded 3D characters: {done}")


if __name__ == "__main__":
    main()
