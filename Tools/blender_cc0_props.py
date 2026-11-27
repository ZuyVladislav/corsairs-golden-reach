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
            mod.delimit = {"UV"}
        tri_m = o.modifiers.new("TriProp", type="TRIANGULATE")
        tri_m.quad_method = "BEAUTY"

        deps.update()
        eo = o.evaluated_get(deps)
        me = eo.to_mesh()
        me.transform(o.matrix_world)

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


def get_prop_template(prop_key: str) -> list[tuple[str, list]]:
    """Возвращает (и кэширует) пред-децимированный художественный CC0-проп."""
    if prop_key in _PROP_CACHE:
        return _PROP_CACHE[prop_key]

    pdir = _find_dir(PROPS_CANDIDATES)
    sdir = _find_dir(SHIPS_CANDIDATES)

    if prop_key == "cliff1" and pdir:
        res = _import_and_bake_template(
            pdir / "coastal_cliff_01" / "coastal_cliff_01_1k.gltf",
            default_tga="gr_prop_cliff1.tga", target_tris=420, normalize_mode="unit_span",
        )
    elif prop_key == "cliff2" and pdir:
        res = _import_and_bake_template(
            pdir / "coastal_cliff_02" / "coastal_cliff_02_1k.gltf",
            default_tga="gr_prop_cliff2.tga", target_tris=420, normalize_mode="unit_span",
        )
    elif prop_key == "rock" and pdir:
        res = _import_and_bake_template(
            pdir / "coast_rocks_05" / "coast_rocks_05_1k.gltf",
            default_tga="gr_prop_rock.tga", target_tris=240, normalize_mode="unit_span",
        )
    elif prop_key == "cannon" and pdir:
        res = _import_and_bake_template(
            pdir / "cannon_01_fbx" / "cannon_01_1k.fbx",
            is_fbx=True, default_tga="gr_prop_cannon.tga", target_tris=380, normalize_mode="unit_height",
        )
    elif prop_key == "barrel" and pdir:
        res = _import_and_bake_template(
            pdir / "wooden_barrels_01" / "wooden_barrels_01_1k.gltf",
            keep_objs={"wooden_barrels_01_barrel01": "gr_prop_barrel.tga"},
            target_tris=180, normalize_mode="unit_height",
        )
    elif prop_key == "crate" and pdir:
        res = _import_and_bake_template(
            pdir / "wooden_crate_01" / "wooden_crate_01_1k.gltf",
            default_tga="gr_prop_crate.tga", target_tris=180, normalize_mode="unit_height",
        )
    elif prop_key == "chest" and pdir:
        res = _import_and_bake_template(
            pdir / "treasure_chest" / "treasure_chest_1k.gltf",
            default_tga="gr_prop_chest.tga", target_tris=240, normalize_mode="unit_height",
        )
    elif prop_key == "lantern" and pdir:
        res = _import_and_bake_template(
            pdir / "wooden_lantern_01" / "wooden_lantern_01_1k.gltf",
            default_tga="gr_prop_lantern.tga", target_tris=160, normalize_mode="unit_height",
        )
    elif prop_key == "pier" and pdir:
        res = _import_and_bake_template(
            pdir / "modular_wooden_pier" / "modular_wooden_pier_1k.gltf",
            keep_objs={
                "modular_wooden_pier_section_01": "gr_prop_pier_p.tga",
                "modular_wooden_pier_section_02": "gr_prop_pier_p.tga",
            },
            target_tris=340, normalize_mode="unit_span",
        )
    elif prop_key == "moored_ship" and sdir:
        res = _import_and_bake_template(
            sdir / "dutch_ship_medium" / "dutch_ship_medium_1k.gltf",
            keep_objs={"dutch_ship_medium_hull": "gr_npc_trade_med.tga"},
            target_tris=950, normalize_mode="unit_span",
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
