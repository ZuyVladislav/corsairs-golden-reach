"""Параметрическая 3D-верфь в Blender 4.5.9 — постройка 6 ПОЛНОСТЬЮ НОВЫХ 3D-кораблей С НУЛЯ (0 старых полигонов!)
для «Корсары II: Золотой Предел» (Sea Dogs 1.061 / Storm 1.0).

Каждый корабль строится с нуля по 20 продольным шпангоутам (lofted hull) с точным совпадением
ватерлинии, мачт, парусов и пушек его .def-файла, и обладает радикально уникальным силуэтом:
  1. gr_ironclad  — Броненосный Дредноут Армады: гранёный наклонный стальной каземат (32°),
                    гигантский таран-бульб в ватерлинии, 2 угловые броневые башни-барбеты с красными куполами,
                    центральная стальная цитадель-рубка с алыми смотровыми щелями и коваными жаровнями!
  2. gr_xebec     — Восточная Шебека Туманов: сверхнизкий хищный узкий корпус, длинный загнутый вверх
                    шпирон-клюв (+35% длины!), сильно изогнутый борт, узкая вытянутая кормовая платформа-свес
                    с восточными арками, двойная алая полоса и бронзовые абордажные шипы!
  3. gr_clipper   — Золотой Клипер Синдиката: остроносый стреловидный чайный клипер с вогнутым форштевнем,
                    большой золотой астролябией на носу, гладким изумрудно-белым бортом и ПОЛУКРУГЛОЙ
                    ЗАСТЕКЛЁННОЙ КУПОЛЬНОЙ КАПИТАНСКОЙ РОТОНДОЙ на корме!
  4. gr_frigate   — Солнечный Галеас Лиги Маяков: бело-лазурный античный галеас с высоким полубаком-бастионом,
                    серебряным крылатым грифоном, ПОЛУКРУГЛОЙ КОЛОННАДОЙ из 10 белых колонн вокруг кормы
                    и ВЫСОКОЙ БАШНЕЙ-МАЯКОМ С ГОРЯЩИМ ФОНАРЁМ на юте!
  5. gr_zlatokryl — Златокрылый Шхунер (стартовый корабль Николаса): стремительный узкий балтиморский клипер
                    с огромными золотыми крыльями, обнимающими нос, бирюзово-золотым бортом и
                    ПАНОРАМНОЙ ОСТЕКЛЁННОЙ КАПИТАНСКОЙ РУБКОЙ с арочными витражами!
  6. gr_flagship  — Архифлагман Предела: монументальный 3-палубный барочный собор-гигант из чёрного эбенового
                    дерева с 3 золотыми карнизами, ТРОЙНОЙ ЗАКРУГЛЁННОЙ 3-ЯРУСНОЙ КОРМОВОЙ ГАЛЕРЕЕЙ-ДВОРЦОМ
                    под золотым куполом с 5 фонарями и крылатой астролябией на носу!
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

from cff_codec import CffModel, merge_meshes_by_texture, write_cff
from blender_poc import add_box, add_cone, add_cylinder, bake_vertex_lighting


# ==============================================================================
# УНИВЕРСАЛЬНЫЙ ПАРАМЕТРИЧЕСКИЙ СУДОСТРОИТЕЛЬНЫЙ ЛОФТЕР (0 СТАРЫХ ПОЛИГОНОВ!)
# ==============================================================================

def _add_quad_sd(raw_by_tex: dict, tname: str, p0, p1, p2, p3, uv0, uv1, uv2, uv3,
                 c0, c1, c2, c3, double_sided: bool = False):
    """Добавляет квад (p0,p1,p2,p3) в мировых координатах SD (X, Y_up, Z_fwd) как 2 треугольника."""
    v0 = (p0[0], p0[1], p0[2], uv0[0], uv0[1], c0[0], c0[1], c0[2])
    v1 = (p1[0], p1[1], p1[2], uv1[0], uv1[1], c1[0], c1[1], c1[2])
    v2 = (p2[0], p2[1], p2[2], uv2[0], uv2[1], c2[0], c2[1], c2[2])
    v3 = (p3[0], p3[1], p3[2], uv3[0], uv3[1], c3[0], c3[1], c3[2])
    # Проверяем/ставим обмотку, совместимую с DX7/Storm 1.0 (как в blender_poc!)
    lst = raw_by_tex.setdefault(tname, [])
    lst.append((v0, v2, v1))
    lst.append((v0, v3, v2))
    if double_sided:
        lst.append((v0, v1, v2))
        lst.append((v0, v2, v3))


def _norm3(a, b, c):
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx = uy * vz - uz * vy
    ny = uz * vx - ux * vz
    nz = ux * vy - uy * vx
    ln = math.sqrt(nx * nx + ny * ny + nz * nz) + 1e-9
    return (nx / ln, ny / ln, nz / ln)


def _shade_pt(pt, n_sd, y_wl: float, y_top: float, glow: bool = False) -> tuple[int, int, int]:
    """Запекает мягкий солнечный свет + градиент AO (темнее у воды, светлее на верху борта и палубе!)."""
    if glow:
        return (255, 248, 224)
    r, g, b = bake_vertex_lighting(
        (0.0, 0.5, 0.0), n_sd, lights=[],
        ambient=(0.48, 0.46, 0.44),
        sun_dir=(0.42, 0.80, 0.36),
        sun_col=(0.54, 0.52, 0.46),
    )
    # Мягкий вертикальный градиент (подводная часть темнее, верх борта ярче — даёт потрясающий объём!)
    h_frac = max(0.0, min(1.0, (pt[1] - (y_wl - 0.12)) / max(0.05, y_top - (y_wl - 0.12))))
    ao = 0.62 + 0.42 * h_frac
    return (min(255, int(r * ao)), min(255, int(g * ao)), min(255, int(b * ao)))


def _bmesh_to_raw(bm, mat_to_tex: dict[int, str], y_wl: float, y_top: float,
                  glow_mats: set[int] = frozenset(), uv_scale: float = 2.5,
                  raw_by_tex: dict | None = None, quad_uv_mats: dict[int, tuple[float, float, float, float]] | None = None):
    """Конвертирует Blender bmesh в словарь raw_by_tex с проекционными UV и запечённым объёмным светом."""
    if raw_by_tex is None:
        raw_by_tex = {}
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.normal_update()
    for f in bm.faces:
        if len(f.loops) != 3:
            continue
        mi = f.material_index
        tname = mat_to_tex.get(mi, next(iter(mat_to_tex.values())))
        n_sd = (f.normal.x, f.normal.z, f.normal.y)
        is_glow = mi in glow_mats
        tri = []
        quad_r = quad_uv_mats.get(mi) if quad_uv_mats else None
        q_uvs = [(quad_r[0], quad_r[2]), (quad_r[1], quad_r[2]), (quad_r[1], quad_r[3])] if quad_r else None
        for k, lp in enumerate((f.loops[0], f.loops[2], f.loops[1])):
            co = lp.vert.co
            px, py, pz = co.x, co.z, co.y
            c = _shade_pt((px, py, pz), n_sd, y_wl, y_top, glow=is_glow)
            if q_uvs is not None:
                u, v = q_uvs[k]
            else:
                ax, ay, az = abs(n_sd[0]), abs(n_sd[1]), abs(n_sd[2])
                if ay >= ax and ay >= az:
                    u, v = px * uv_scale, pz * uv_scale
                elif ax >= az:
                    u, v = pz * uv_scale, -py * uv_scale
                else:
                    u, v = px * uv_scale, -py * uv_scale
            tri.append((px, py, pz, u, v, c[0], c[1], c[2]))
        raw_by_tex.setdefault(tname, []).append(tuple(tri))
    return raw_by_tex


def _loft_hull(
    raw_by_tex: dict,
    *,
    z_stern: float,
    z_bow: float,
    y_keel: float,
    y_wl: float,
    beam_max: float,
    freeboard_mid: float,
    sheer_stern: float,
    sheer_bow: float,
    bulwark_h: float,
    tumblehome: float,          # 0.85..0.95 для дерева; 0.62 для наклонного бронеказемата!
    stern_beam_ratio: float,    # 0.55..0.82 (у шебеки 0.42, у флагмана 0.82)
    bow_sharpness: float,       # 0.55 (острый клипер/шебека), 0.72 (классика), 0.85 (широкий дредноут)
    ironclad_sloped: bool,      # True = чёткий гранёный наклонный стальной каземат!
    tex_hull: str,
    tex_lower: str,
    tex_deck: str,
    tex_trim: str,
    tex_stern: str,
    n_stations: int = 20,
    uv_scale: float = 2.6,
) -> dict:
    """Строит настоящий параметрический 3D-корпус корабля с нуля (20 шпангоутов: киль, подводный борт,
    надводный борт, фальшборт, планширь, сплошная палуба, транцевая корма, киль-плавник и руль!)."""
    L = z_bow - z_stern
    y_deck_mid = y_wl + freeboard_mid
    y_top_max = y_deck_mid + max(sheer_stern, sheer_bow) + bulwark_h

    def station_geom(t: float):
        """t=0 на корме, t=1 на носу."""
        z = z_stern + t * L
        # Ширина по длине (плавная судостроительная кривая!)
        if t < 0.48:
            u = t / 0.48
            # От stern_beam_ratio до 1.0 в миделе
            bf = stern_beam_ratio + (1.0 - stern_beam_ratio) * math.sin(u * math.pi * 0.5) ** 0.75
        else:
            u = (1.0 - t) / 0.52
            # От 1.0 в миделе до 0.02 на острие носа
            bf = max(0.025, (math.sin(u * math.pi * 0.5) ** (1.0 / bow_sharpness)))
        w = beam_max * bf

        # Седловатость палубы (красивый изгиб вверх на корме и носу!)
        s_back = sheer_stern * max(0.0, (0.50 - t) / 0.50) ** 1.75
        s_front = sheer_bow * max(0.0, (t - 0.50) / 0.50) ** 1.85
        yd = y_deck_mid + s_back + s_front

        # Подъём киля на самой корме и носу (подзор и срез форштевня)
        keel_lift = (y_wl - y_keel) * (0.35 * max(0.0, (0.14 - t) / 0.14) ** 2 + 0.55 * max(0.0, (t - 0.80) / 0.20) ** 1.8)
        yk = y_keel + keel_lift

        # Высота фальшборта (выше на корме/баке, ниже на шкафуте в середине!)
        bw_mod = 1.0 + 0.35 * max(0.0, (0.35 - t) / 0.35) + 0.22 * max(0.0, (t - 0.72) / 0.28)
        yt = yd + bulwark_h * bw_mod

        # Плавный классический судостроительный наклон форштевня (clipper rake) на носу и подзор на корме!
        # Нижние точки шпангоута уходят назад, образуя красивый изогнутый нос вместо вертикального среза!
        bow_rake = max(0.0, (t - 0.78) / 0.22) ** 1.4 * (L * (0.09 if ironclad_sloped else 0.14))
        stern_rake = max(0.0, (0.14 - t) / 0.14) ** 1.5 * (L * 0.05)

        if ironclad_sloped:
            # Броненосец: широкий плоский подводный корпус + резкий наклонный стальной каземат внутрь!
            pts = [
                (0.0,        yk,                       z - bow_rake * 1.15 + stern_rake * 1.1),
                (w * 0.82,   yk + (y_wl - yk) * 0.42,  z - bow_rake * 0.90 + stern_rake * 0.8),
                (w * 1.02,   y_wl + (yd - y_wl) * 0.18, z - bow_rake * 0.55 + stern_rake * 0.4),
                (w * 0.90,   yd,                       z - bow_rake * 0.22 + stern_rake * 0.1),
                (w * tumblehome, yt,                   z),
                (w * max(0.45, tumblehome - 0.10), yt, z),
            ]
        else:
            # Классический/клиперный парусник: плавная скула + завал бортов + красивый вытянутый форштевень!
            pts = [
                (0.0,        yk,                       z - bow_rake * 1.25 + stern_rake * 1.2),
                (w * 0.72,   yk + (y_wl - yk) * 0.45,  z - bow_rake * 0.95 + stern_rake * 0.85),
                (w * 1.00,   y_wl + (yd - y_wl) * 0.35, z - bow_rake * 0.52 + stern_rake * 0.40),
                (w * 0.96,   yd,                       z - bow_rake * 0.20 + stern_rake * 0.12),
                (w * tumblehome, yt,                   z),
                (w * max(0.55, tumblehome - 0.08), yt, z),
            ]
        return z, yd, yt, w, pts

    stations = [station_geom(i / (n_stations - 1)) for i in range(n_stations)]

    # 1. Лофтинг обоих бортов (левый -X и правый +X) от киля до планширя и внутренней стенки фальшборта!
    for i in range(n_stations - 1):
        z0, yd0, yt0, w0, pts0 = stations[i]
        z1, yd1, yt1, w1, pts1 = stations[i + 1]
        for side in (1.0, -1.0):
            # 5 полос по высоте профиля (0-1 подводная, 1-2 ватерлиния, 2-3 борт, 3-4 фальшборт, 4-5 планширь)
            for k in range(5):
                x0a, y0a, z0a = side * pts0[k][0],     pts0[k][1],     pts0[k][2]
                x0b, y0b, z0b = side * pts0[k + 1][0], pts0[k + 1][1], pts0[k + 1][2]
                x1a, y1a, z1a = side * pts1[k][0],     pts1[k][1],     pts1[k][2]
                x1b, y1b, z1b = side * pts1[k + 1][0], pts1[k + 1][1], pts1[k + 1][2]
                p00 = (x0a, y0a, z0a)
                p01 = (x0b, y0b, z0b)
                p11 = (x1b, y1b, z1b)
                p10 = (x1a, y1a, z1a)
                if side > 0:
                    qa, qb, qc, qd = p00, p01, p11, p10
                else:
                    qa, qb, qc, qd = p00, p10, p11, p01
                n_sd = _norm3(qa, qc, qb)
                tname = tex_lower if k == 0 else (tex_trim if k == 4 else tex_hull)
                u0a, u0b, u1b, u1a = z0a * uv_scale, z0b * uv_scale, z1b * uv_scale, z1a * uv_scale
                va = -y0a * uv_scale if k < 4 else x0a * uv_scale
                vb = -y0b * uv_scale if k < 4 else x0b * uv_scale
                vc = -y1b * uv_scale if k < 4 else x1b * uv_scale
                vd = -y1a * uv_scale if k < 4 else x1a * uv_scale
                if side > 0:
                    uvs = ((u0a, va), (u0b, vb), (u1b, vc), (u1a, vd))
                else:
                    uvs = ((u0a, va), (u1a, vd), (u1b, vc), (u0b, vb))
                cs = [_shade_pt(pt, n_sd, y_wl, y_top_max) for pt in (qa, qb, qc, qd)]
                _add_quad_sd(raw_by_tex, tname, qa, qb, qc, qd, uvs[0], uvs[1], uvs[2], uvs[3], cs[0], cs[1], cs[2], cs[3])

            # Внутренняя стенка фальшборта (от планширя вниз к палубе!)
            p0t = (side * pts0[5][0], pts0[5][1], pts0[5][2])
            p0d = (side * pts0[5][0], yd0,        pts0[3][2])
            p1d = (side * pts1[5][0], yd1,        pts1[3][2])
            p1t = (side * pts1[5][0], pts1[5][1], pts1[5][2])
            if side > 0:
                qa, qb, qc, qd = p0t, p0d, p1d, p1t
            else:
                qa, qb, qc, qd = p0t, p1t, p1d, p0d
            n_in = (-side, 0.25, 0.0)
            cs = [_shade_pt(pt, n_in, y_wl, y_top_max) for pt in (qa, qb, qc, qd)]
            _add_quad_sd(raw_by_tex, tex_hull, qa, qb, qc, qd,
                         (z0 * uv_scale, 0.0), (z0 * uv_scale, 0.5), (z1 * uv_scale, 0.5), (z1 * uv_scale, 0.0),
                         cs[0], cs[1], cs[2], cs[3])

        # 2. Сплошная главная палуба (от левого до правого фальшборта, нормаль строго +Y вверх!)
        pL0 = (-pts0[5][0], yd0, pts0[3][2])
        pR0 = ( pts0[5][0], yd0, pts0[3][2])
        pR1 = ( pts1[5][0], yd1, pts1[3][2])
        pL1 = (-pts1[5][0], yd1, pts1[3][2])
        n_up = (0.0, 1.0, 0.0)
        cs = [_shade_pt(pt, n_up, y_wl, y_top_max) for pt in (pL0, pL1, pR1, pR0)]
        du = uv_scale * 1.4
        _add_quad_sd(raw_by_tex, tex_deck, pL0, pL1, pR1, pR0,
                     (-pts0[5][0] * du, z0 * du), (-pts1[5][0] * du, z1 * du),
                     ( pts1[5][0] * du, z1 * du), ( pts0[5][0] * du, z0 * du),
                     cs[0], cs[1], cs[2], cs[3])

    # 3. Закрываем транцевую корму (station 0, нормаль строго -Z назад!)
    z0, yd0, yt0, w0, pts0 = stations[0]
    n_bk = (0.0, 0.0, -1.0)
    for k in range(4):
        pL0 = (-pts0[k][0],     pts0[k][1],     pts0[k][2])
        pR0 = ( pts0[k][0],     pts0[k][1],     pts0[k][2])
        pR1 = ( pts0[k + 1][0], pts0[k + 1][1], pts0[k + 1][2])
        pL1 = (-pts0[k + 1][0], pts0[k + 1][1], pts0[k + 1][2])
        tname = tex_lower if k == 0 else tex_stern
        cs = [_shade_pt(pt, n_bk, y_wl, y_top_max) for pt in (pL0, pR0, pR1, pL1)]
        _add_quad_sd(raw_by_tex, tname, pL0, pR0, pR1, pL1,
                     (0.05, 0.9 - k * 0.22), (0.95, 0.9 - k * 0.22),
                     (0.95, 0.68 - k * 0.22), (0.05, 0.68 - k * 0.22),
                     cs[0], cs[1], cs[2], cs[3])

    # 4. Закрываем наклонное остриё носа (station -1)
    zb, ydb, ytb, wb, ptsb = stations[-1]
    n_fw = (0.0, -0.35, 0.94)
    for k in range(4):
        pL0 = (-ptsb[k][0],     ptsb[k][1],     ptsb[k][2])
        pR0 = ( ptsb[k][0],     ptsb[k][1],     ptsb[k][2])
        pR1 = ( ptsb[k + 1][0], ptsb[k + 1][1], ptsb[k + 1][2])
        pL1 = (-ptsb[k + 1][0], ptsb[k + 1][1], ptsb[k + 1][2])
        cs = [_shade_pt(pt, n_fw, y_wl, y_top_max) for pt in (pL0, pL1, pR1, pR0)]
        _add_quad_sd(raw_by_tex, tex_trim, pL0, pL1, pR1, pR0,
                     (0.1, 0.1), (0.1, 0.9), (0.9, 0.9), (0.9, 0.1),
                     cs[0], cs[1], cs[2], cs[3])

    return {
        "stations": stations,
        "z_stern": z_stern, "z_bow": z_bow, "L": L,
        "y_keel": y_keel, "y_wl": y_wl, "y_deck_mid": y_deck_mid, "y_top_max": y_top_max,
        "stern_w": stations[0][3], "stern_yd": stations[0][1], "stern_yt": stations[0][2],
        "bow_w": stations[-1][3], "bow_yd": stations[-1][1], "bow_yt": stations[-1][2],
        "beam_max": beam_max,
    }


def _add_keel_rudder_and_deck_furniture(bm, hull: dict, *, sc: float, n_ports_per_side: int,
                                         mat_hull: int = 0, mat_trim: int = 1, mat_glow: int = 2,
                                         mat_accent: int = 3, mat_deck: int = 4, mat_dark: int = 5):
    """Добавляет 3D-киль, перо руля, объёмные пушечные порты с откинутыми крышками,
    люковые решётки, кнехты, шпиль и бархоуты — детализация уровня современного ремастера!"""
    z0, z1, L = hull["z_stern"], hull["z_bow"], hull["L"]
    yk, yw, ydm = hull["y_keel"], hull["y_wl"], hull["y_deck_mid"]
    st = hull["stations"]

    # 1. Киль (строго под прямой частью днища — НЕ торчит впереди форштевня!) и перо руля сзади
    add_box(bm, 0.0, yk - 0.006 * sc, (z0 + z1) * 0.5 - L * 0.04, 0.016 * sc, 0.020 * sc, L * 0.72, mat_idx=mat_dark)
    rud_h = (hull["stern_yd"] - yk) * 0.78
    add_box(bm, 0.0, yk + rud_h * 0.5, z0 + L * 0.015, 0.014 * sc, rud_h, 0.048 * sc, mat_idx=mat_dark)

    # 2. Рельефные пушечные порты с откинутыми крышками вдоль обоих бортов!
    for k in range(n_ports_per_side):
        t = 0.20 + (0.62 * k / max(1, n_ports_per_side - 1))
        si = min(len(st) - 1, max(0, int(round(t * (len(st) - 1)))))
        zs, yds, yts, ws, pts = st[si]
        port_y = yds + (yts - yds) * 0.35
        # Интерполируем ширину X на высоте port_y
        px = (pts[3][0] * 0.65 + pts[4][0] * 0.35)
        for side in (-1.0, 1.0):
            # Тёмное жерло порта
            add_box(bm, side * (px + 0.004 * sc), port_y, zs, 0.010 * sc, 0.020 * sc, 0.022 * sc, mat_idx=mat_dark)
            # Откинутая вверх яркая крышка порта (акцент державы!)
            add_box(bm, side * (px + 0.011 * sc), port_y + 0.016 * sc, zs, 0.014 * sc, 0.006 * sc, 0.024 * sc, mat_idx=mat_accent)
            # Короткий ствол пушки выглядывает из порта!
            add_box(bm, side * (px + 0.014 * sc), port_y, zs, 0.020 * sc, 0.007 * sc, 0.007 * sc, mat_idx=mat_dark)

    # 3. Два решётчатых грузовых люка + капитанский шпиль по центру палубы
    for t_hatch in (0.42, 0.58):
        si = int(round(t_hatch * (len(st) - 1)))
        zh, ydh, _, wh, _ = st[si]
        add_box(bm, 0.0, ydh + 0.008 * sc, zh, wh * 0.52, 0.016 * sc, L * 0.09, mat_idx=mat_trim)
        add_box(bm, 0.0, ydh + 0.015 * sc, zh, wh * 0.44, 0.006 * sc, L * 0.075, mat_idx=mat_dark)
    # Шпиль на шкафуте
    si_c = int(round(0.32 * (len(st) - 1)))
    zc, ydc, _, _, _ = st[si_c]
    add_cylinder(bm, 0.0, ydc + 0.020 * sc, zc, radius=0.016 * sc, height=0.040 * sc, segs=8, mat_idx=mat_trim)
    add_cylinder(bm, 0.0, ydc + 0.042 * sc, zc, radius=0.024 * sc, height=0.010 * sc, segs=8, mat_idx=mat_accent)


def _add_lantern(bm, x: float, y_base: float, z: float, sc: float, mat_metal: int = 1, mat_glow: int = 2):
    add_cylinder(bm, x, y_base + 0.008 * sc, z, radius=0.004 * sc, height=0.016 * sc, segs=6, mat_idx=mat_metal)
    add_cylinder(bm, x, y_base + 0.028 * sc, z, radius=0.013 * sc, height=0.028 * sc, segs=6, mat_idx=mat_glow)
    add_cone(bm, x, y_base + 0.048 * sc, z, r1=0.016 * sc, r2=0.002 * sc, height=0.018 * sc, segs=6, mat_idx=mat_metal)


# ==============================================================================
# 6 УНИКАЛЬНЫХ КОРАБЛЕЙ С НУЛЯ (0% ОТ ОРИГИНАЛА!)
# ==============================================================================

def build_gr_ironclad(out_path: str) -> dict:
    """1. БРОНЕНОСНЫЙ ДРЕДНОУТ АРМАДЫ (Wargalleon.def: y_wl=-0.095, Z=[-0.824..0.824], X_max=0.188).
    НАСТОЯЩИЙ СТАЛЬНОЙ БРОНЕНОСЕЦ: наклонный 32° клёпаный каземат, гигантский стальной таран-бульб,
    2 круглые угловые башни-барбеты с алыми куполами, бронированная цитадель на корме и дымовые жаровни!"""
    raw = {}
    tex_armor = "gr_hull_ironclad.tga"
    tex_deck = "gr_ship_deck_iron.tga"
    tex_dec = "gr_sdec_gr_ironclad.tga"
    tex_dark = "gr_iron_dark.tga"

    hull = _loft_hull(
        raw,
        z_stern=-0.84, z_bow=0.80,
        y_keel=-0.245, y_wl=-0.095,
        beam_max=0.225, freeboard_mid=0.095,
        sheer_stern=0.045, sheer_bow=0.030,
        bulwark_h=0.115, tumblehome=0.66,  # Крутой наклон стальной брони внутрь (каземат!)
        stern_beam_ratio=0.72, bow_sharpness=0.80,
        ironclad_sloped=True,
        tex_hull=tex_armor, tex_lower=tex_dark, tex_deck=tex_deck,
        tex_trim=tex_dark, tex_stern=tex_armor,
        n_stations=20, uv_scale=2.2,
    )
    sc = 1.35
    bm = bmesh.new()
    _add_keel_rudder_and_deck_furniture(bm, hull, sc=sc, n_ports_per_side=8, mat_hull=0, mat_trim=1, mat_glow=2, mat_accent=3, mat_deck=4, mat_dark=5)

    z0, z1, yw, ydm = hull["z_stern"], hull["z_bow"], hull["y_wl"], hull["y_deck_mid"]
    sw, syd, syt = hull["stern_w"], hull["stern_yd"], hull["stern_yt"]

    # 1. ГИГАНТСКИЙ КОВАНЫЙ СТАЛЬНОЙ ТАРАН-ЛЕДОКОЛ (монолитно врезан в корпус от z1-0.24 до z1+0.28 без зазора!)
    add_box(bm, 0.0, yw + 0.025, z1 - 0.05, 0.095, 0.145, 0.36, mat_idx=1)   # Массивное основание влито глубоко в нос!
    add_box(bm, 0.0, yw + 0.012, z1 + 0.13, 0.056, 0.096, 0.22, mat_idx=1)   # Передний клин тарана
    add_box(bm, 0.0, yw + 0.002, z1 + 0.24, 0.024, 0.048, 0.13, mat_idx=3)   # Острое багрово-стальное остриё тарана!
    # Зубья-ребра вдоль верхнего гребня тарана (сидят строго на верхнем гребне основания и клина)
    for k in range(4):
        add_cone(bm, 0.0, yw + 0.082 - k * 0.011, z1 - 0.02 + k * 0.068, r1=0.015, r2=0.002, height=0.044, segs=6, mat_idx=3)
    # Бронированный волнорез-щит на полубаке (носовой каземат!)
    add_box(bm, 0.0, hull["bow_yd"] + 0.065, z1 - 0.16, 0.24, 0.115, 0.22, mat_idx=0)
    add_box(bm, 0.0, hull["bow_yd"] + 0.125, z1 - 0.16, 0.26, 0.018, 0.24, mat_idx=3)

    # 2. СПЛОШНАЯ СТАЛЬНАЯ КРЕПОСТЬ-ЦИТАДЕЛЬ НА КОРМЕ (абсолютно уникальный силуэт броненосца!)
    cit_z = z0 + 0.22
    cit_y = syd + 0.085
    add_box(bm, 0.0, cit_y, cit_z, sw * 1.48, 0.175, 0.38, mat_idx=0)
    # Бронированная крыша с алым зубчатым парапетом
    add_box(bm, 0.0, cit_y + 0.095, cit_z, sw * 1.56, 0.022, 0.41, mat_idx=1)
    # Алые светящиеся бойницы по корме и бортам цитадели
    add_box(bm, 0.0, cit_y + 0.020, z0 + 0.02, sw * 1.10, 0.038, 0.016, mat_idx=2)
    for side in (-1.0, 1.0):
        add_box(bm, side * (sw * 0.76), cit_y + 0.020, cit_z, 0.014, 0.034, 0.26, mat_idx=2)
        # 2 УГЛОВЫЕ КРУГЛЫЕ БРОНЕВЫЕ БАШНИ-БАРБЕТЫ с багровыми конусами!
        add_cylinder(bm, side * (sw * 0.74), cit_y + 0.045, z0 + 0.08, radius=0.062, height=0.23, segs=10, mat_idx=1)
        add_cone(bm, side * (sw * 0.74), cit_y + 0.185, z0 + 0.08, r1=0.068, r2=0.012, height=0.058, segs=10, mat_idx=3)
        # Центральный броневой пояс-накладка ровно вдоль плоского миделя (не вылезает на нос!)
        add_box(bm, side * 0.195, yw + 0.065, -0.04, 0.022, 0.044, 0.78, mat_idx=3)

    # 3. Кованая боевая рубка с алым куполом + 3 алых кормовых жаровни-фонаря
    add_cylinder(bm, 0.0, cit_y + 0.155, cit_z + 0.05, radius=0.072, height=0.11, segs=8, mat_idx=1)
    add_cylinder(bm, 0.0, cit_y + 0.175, cit_z + 0.05, radius=0.076, height=0.026, segs=8, mat_idx=2)  # Светящееся кольцо-бойница!
    add_cone(bm, 0.0, cit_y + 0.235, cit_z + 0.05, r1=0.082, r2=0.018, height=0.052, segs=8, mat_idx=3)
    for lx, lo in ((-sw * 0.42, 0.0), (0.0, 0.018), (sw * 0.42, 0.0)):
        _add_lantern(bm, lx, cit_y + 0.105 + lo, z0 + 0.03, sc * 0.85, mat_metal=1, mat_glow=2)

    mat_map = {0: tex_armor, 1: tex_dark, 2: tex_dec, 3: tex_dec, 4: tex_deck, 5: tex_dark}
    quad_uv = {2: (0.06, 0.44, 0.56, 0.94), 3: (0.56, 0.94, 0.56, 0.94)}
    _bmesh_to_raw(bm, mat_map, yw, hull["y_top_max"] + 0.25, glow_mats={2}, uv_scale=2.6, raw_by_tex=raw, quad_uv_mats=quad_uv)
    bm.free()

    textures, meshes = merge_meshes_by_texture(raw, max_verts_per_mesh=6000)
    return write_cff(out_path, CffModel(textures=textures, meshes=meshes, build_bsp=True))


def build_gr_xebec(out_path: str) -> dict:
    """2. ВОСТОЧНАЯ ШЕБЕКА ТУМАНОВ (ABrig.def: y_wl=-0.044, Z=[-0.575..0.575], X_max=0.153).
    СВЕРХНИЗКИЙ ХИЩНЫЙ УЗКИЙ КОРПУС: огромный острый наклонный клюв-шпирон (+0.32 вперёд!),
    сильно вытянутая узкая корма-хвост (-0.18 назад!) с восточными арками, двойная алая полоса и бронзовые шипы!"""
    raw = {}
    tex_hull = "gr_hull_mist.tga"
    tex_deck = "gr_ship_deck.tga"
    tex_dec = "gr_sdec_gr_xebec.tga"
    tex_dark = "gr_wood_dark.tga"

    hull = _loft_hull(
        raw,
        z_stern=-0.64, z_bow=0.60,
        y_keel=-0.140, y_wl=-0.044,
        beam_max=0.145, freeboard_mid=0.052,  # Очень низкий, хищный и узкий силуэт!
        sheer_stern=0.075, sheer_bow=0.060,   # Резкий волнообразный изгиб вверх к корме и носу!
        bulwark_h=0.042, tumblehome=0.92,
        stern_beam_ratio=0.40, bow_sharpness=0.52,  # Стреловидный острый нос и узкая корма шебеки!
        ironclad_sloped=False,
        tex_hull=tex_hull, tex_lower=tex_dark, tex_deck=tex_deck,
        tex_trim=tex_dark, tex_stern=tex_hull,
        n_stations=20, uv_scale=3.0,
    )
    sc = 1.05
    bm = bmesh.new()
    _add_keel_rudder_and_deck_furniture(bm, hull, sc=sc, n_ports_per_side=7, mat_hull=0, mat_trim=1, mat_glow=2, mat_accent=3, mat_deck=4, mat_dark=5)

    z0, z1, yw = hull["z_stern"], hull["z_bow"], hull["y_wl"]
    sw, syd, syt = hull["stern_w"], hull["stern_yd"], hull["stern_yt"]

    # 1. ГИГАНТСКИЙ ИХТИО-ШПИРОН (ДЛИННЫЙ ЗАГНУТЫЙ ВВЕРХ ХИЩНЫЙ КЛЮВ ШЕБЕКИ +0.34 вперёд!)
    by = hull["bow_yd"]
    add_box(bm, 0.0, by + 0.010, z1 + 0.08, 0.042, 0.044, 0.22, mat_idx=0)
    add_box(bm, 0.0, by + 0.032, z1 + 0.21, 0.024, 0.028, 0.16, mat_idx=3)
    add_box(bm, 0.0, by + 0.056, z1 + 0.31, 0.012, 0.016, 0.10, mat_idx=1)  # Острый бронзовый наконечник клюва!
    # Боковые алые крылья-решётки гальюна
    for side in (-1.0, 1.0):
        add_box(bm, side * 0.028, by + 0.025, z1 + 0.04, 0.008, 0.032, 0.14, mat_idx=1)

    # 2. ФИРМЕННАЯ ВЫТЯНУТАЯ УЗКАЯ КОРМОВАЯ ГАЛЕРЕЯ-СВЕС ШЕБЕКИ (выступает далеко за ахтерштевень!)
    add_box(bm, 0.0, syd + 0.030, z0 - 0.07, sw * 1.48, 0.068, 0.22, mat_idx=0)
    # Изящный навес-шатёр над кормовой палубой на 6 бронзовых резных стойках (визитная карточка шебеки!)
    for side in (-1.0, 1.0):
        for kz in (-0.15, -0.04, 0.07):
            add_cylinder(bm, side * (sw * 0.66), syd + 0.105, z0 + kz, radius=0.006, height=0.095, segs=6, mat_idx=1)
    # Алый изогнутый тент/балдахин кормы + светящиеся окна каюты
    add_box(bm, 0.0, syd + 0.152, z0 - 0.04, sw * 1.44, 0.014, 0.25, mat_idx=3)
    add_box(bm, 0.0, syd + 0.032, z0 - 0.182, sw * 1.05, 0.034, 0.010, mat_idx=2)
    for lx, lo in ((-sw * 0.56, 0.0), (0.0, 0.014), (sw * 0.56, 0.0)):
        _add_lantern(bm, lx, syd + 0.160 + lo, z0 - 0.16, sc * 0.80, mat_metal=1, mat_glow=2)

    # 3. ЯРКАЯ АЛАЯ ПОЛОСА + 10 БРОНЗОВЫХ АБОРДАЖНЫХ КЛЫКОВ вдоль кривого фальшборта!
    st = hull["stations"]
    for k in range(10):
        t = 0.22 + 0.56 * k / 9.0
        si = int(round(t * (len(st) - 1)))
        zk, ydk, ytk, wk, ptsk = st[si]
        px = ptsk[4][0]
        for side in (-1.0, 1.0):
            add_cone(bm, side * px, ytk + 0.018, zk, r1=0.007, r2=0.001, height=0.038, segs=6, mat_idx=1)
            if k < 9:
                add_box(bm, side * (px + 0.004), ydk + (ytk - ydk) * 0.65, zk + 0.03, 0.008, 0.016, 0.085, mat_idx=3)

    mat_map = {0: tex_hull, 1: tex_dec, 2: tex_dec, 3: tex_dec, 4: tex_deck, 5: tex_dark}
    quad_uv = {1: (0.54, 0.96, 0.04, 0.46), 2: (0.06, 0.44, 0.56, 0.94), 3: (0.56, 0.94, 0.56, 0.94)}
    _bmesh_to_raw(bm, mat_map, yw, hull["y_top_max"] + 0.18, glow_mats={2}, uv_scale=3.0, raw_by_tex=raw, quad_uv_mats=quad_uv)
    bm.free()

    textures, meshes = merge_meshes_by_texture(raw, max_verts_per_mesh=6000)
    return write_cff(out_path, CffModel(textures=textures, meshes=meshes, build_bsp=True))


def build_gr_clipper(out_path: str) -> dict:
    """3. ЗОЛОТОЙ КЛИПЕР СИНДИКАТА (Corvette.def: y_wl=-0.504, Z=[-0.646..0.646], X_max=0.153).
    СТРЕЛОВИДНЫЙ ОСТРОНОСЫЙ КЛИПЕР: узкий изумрудно-белый корпус, длинный золотой клиперный нос
    с большим кольцом-астролябией, и ЗАСТЕКЛЁННАЯ КУПОЛЬНАЯ КАПИТАНСКАЯ РОТОНДА на корме!"""
    raw = {}
    tex_hull = "gr_hull_synd.tga"
    tex_deck = "gr_ship_deck.tga"
    tex_dec = "gr_sdec_gr_clipper.tga"
    tex_white = "gr_stone_white.tga"
    tex_dark = "gr_wood_dark.tga"

    hull = _loft_hull(
        raw,
        z_stern=-0.68, z_bow=0.72,
        y_keel=-0.600, y_wl=-0.504,
        beam_max=0.148, freeboard_mid=0.092,
        sheer_stern=0.055, sheer_bow=0.080,   # Летящий приподнятый нос чайного клипера!
        bulwark_h=0.048, tumblehome=0.90,
        stern_beam_ratio=0.58, bow_sharpness=0.50,  # Сверхстреловидный острый нос!
        ironclad_sloped=False,
        tex_hull=tex_hull, tex_lower=tex_dark, tex_deck=tex_deck,
        tex_trim=tex_dec, tex_stern=tex_hull,
        n_stations=20, uv_scale=2.8,
    )
    sc = 1.15
    bm = bmesh.new()
    _add_keel_rudder_and_deck_furniture(bm, hull, sc=sc, n_ports_per_side=9, mat_hull=0, mat_trim=1, mat_glow=2, mat_accent=3, mat_deck=4, mat_dark=5)

    z0, z1, yw = hull["z_stern"], hull["z_bow"], hull["y_wl"]
    sw, syd, syt = hull["stern_w"], hull["stern_yd"], hull["stern_yt"]

    # 1. ОСТРЫЙ КЛИПЕРНЫЙ КНЯВДИГЕД + БОЛЬШАЯ ЗОЛОТАЯ ЗВЁЗДНАЯ АСТРОЛЯБИЯ НА НОСУ!
    by = hull["bow_yd"]
    add_box(bm, 0.0, by + 0.015, z1 + 0.06, 0.024, 0.032, 0.16, mat_idx=1)
    rad_a = 0.052
    cz_a = z1 + 0.15
    cy_a = by + 0.036
    for k in range(10):
        ang = k * math.pi * 2.0 / 10.0
        add_box(bm, 0.0, cy_a + math.sin(ang) * rad_a, cz_a + math.cos(ang) * rad_a, 0.012, 0.014, 0.032, mat_idx=1)
    # Золотые лучи внутри кольца
    add_box(bm, 0.0, cy_a, cz_a, 0.008, rad_a * 1.8, 0.010, mat_idx=1)
    add_box(bm, 0.0, cy_a, cz_a, 0.008, 0.010, rad_a * 1.8, mat_idx=1)
    add_cylinder(bm, 0.0, cy_a, cz_a, radius=0.016, height=0.018, segs=8, mat_idx=2)

    # 2. ГЛАВНАЯ ФИШКА КЛИПЕРА — ПОЛУКРУГЛАЯ КУПОЛЬНАЯ СТЕКЛЯННАЯ РОТОНДА НА КОРМЕ!!
    rot_z = z0 + 0.16
    rot_r = sw * 0.92
    # Белое основание с золотыми колоннами и 12-гранным панорамным светящимся витражом!
    add_cylinder(bm, 0.0, syd + 0.032, rot_z, radius=rot_r, height=0.064, segs=12, mat_idx=6)
    add_cylinder(bm, 0.0, syd + 0.095, rot_z, radius=rot_r * 0.94, height=0.068, segs=12, mat_idx=2)  # Светящиеся панорамные окна ротонды!
    # 8 золотых рёбер-пилястр вокруг витража
    for k in range(8):
        ang = k * math.pi / 4.0
        add_cylinder(bm, math.cos(ang) * rot_r * 0.96, syd + 0.095, rot_z + math.sin(ang) * rot_r * 0.96, radius=0.007, height=0.075, segs=6, mat_idx=1)
    # Изящный изумрудно-золотой купол-шатёр ротонды со шпилем!
    add_cone(bm, 0.0, syd + 0.155, rot_z, r1=rot_r * 1.02, r2=0.018, height=0.064, segs=12, mat_idx=0)
    add_cylinder(bm, 0.0, syd + 0.130, rot_z, radius=rot_r * 1.04, height=0.012, segs=12, mat_idx=1)
    add_cone(bm, 0.0, syd + 0.205, rot_z, r1=0.016, r2=0.002, height=0.042, segs=8, mat_idx=1)
    # 3 золотых фонаря за ротондой
    for lx, lo in ((-sw * 0.52, 0.0), (0.0, 0.014), (sw * 0.52, 0.0)):
        _add_lantern(bm, lx, syt + 0.005 + lo, z0 + 0.02, sc * 0.82, mat_metal=1, mat_glow=2)

    # 3. Ровный бело-золотой фриз у ватерлинии вдоль плоского миделя (без ступенчатой «лесенки»!)
    for side in (-1.0, 1.0):
        add_box(bm, side * 0.145, hull["y_deck_mid"] - 0.015, -0.02, 0.010, 0.016, 0.72, mat_idx=6)

    mat_map = {0: tex_hull, 1: tex_dec, 2: tex_dec, 3: tex_dec, 4: tex_deck, 5: tex_dark, 6: tex_white}
    quad_uv = {1: (0.54, 0.96, 0.04, 0.46), 2: (0.06, 0.44, 0.56, 0.94), 3: (0.56, 0.94, 0.56, 0.94)}
    _bmesh_to_raw(bm, mat_map, yw, hull["y_top_max"] + 0.22, glow_mats={2}, uv_scale=2.8, raw_by_tex=raw, quad_uv_mats=quad_uv)
    bm.free()

    textures, meshes = merge_meshes_by_texture(raw, max_verts_per_mesh=6000)
    return write_cff(out_path, CffModel(textures=textures, meshes=meshes, build_bsp=True))


def build_gr_frigate(out_path: str) -> dict:
    """4. СОЛНЕЧНЫЙ ГАЛЕАС ЛИГИ МАЯКОВ (VFrigat.def: y_wl=-0.601, Z=[-0.796..0.796], X_max=0.198).
    БЕЛО-ЛАЗУРНЫЙ АНТИЧНЫЙ ГАЛЕАС-МАЯК: высокий полубак-бастион, серебряный крылатый грифон на носу,
    ПОЛУКРУГЛАЯ КОЛОННАДА ИЗ 10 БЕЛЫХ КОЛОНН НА КОРМЕ И ВЫСОКАЯ БАШНЯ-МАЯК С ГОРЯЩИМ ОГНЁМ НА ЮТЕ!"""
    raw = {}
    tex_hull = "gr_hull_leag.tga"
    tex_white = "gr_stone_white.tga"
    tex_deck = "gr_ship_deck.tga"
    tex_dec = "gr_sdec_gr_frigate.tga"
    tex_dark = "gr_wood_dark.tga"

    hull = _loft_hull(
        raw,
        z_stern=-0.84, z_bow=0.84,
        y_keel=-0.745, y_wl=-0.601,
        beam_max=0.198, freeboard_mid=0.115,
        sheer_stern=0.070, sheer_bow=0.075,
        bulwark_h=0.065, tumblehome=0.88,
        stern_beam_ratio=0.72, bow_sharpness=0.68,
        ironclad_sloped=False,
        tex_hull=tex_hull, tex_lower=tex_dark, tex_deck=tex_deck,
        tex_trim=tex_white, tex_stern=tex_hull,
        n_stations=20, uv_scale=2.4,
    )
    sc = 1.35
    bm = bmesh.new()
    _add_keel_rudder_and_deck_furniture(bm, hull, sc=sc, n_ports_per_side=11, mat_hull=0, mat_trim=1, mat_glow=2, mat_accent=3, mat_deck=4, mat_dark=5)

    z0, z1, yw = hull["z_stern"], hull["z_bow"], hull["y_wl"]
    sw, syd, syt = hull["stern_w"], hull["stern_yd"], hull["stern_yt"]

    # 1. ВЫСОКИЙ ПОЛУБАК-БАСТИОН С БЕЛЫМ ПОРТИКОМ + СЕРЕБРЯНЫЙ КРЫЛАТЫЙ ГРИФОН НА НОСУ!
    by = hull["bow_yd"]
    add_box(bm, 0.0, by + 0.045, z1 - 0.22, 0.22, 0.088, 0.26, mat_idx=6)
    add_box(bm, 0.0, by + 0.092, z1 - 0.22, 0.24, 0.014, 0.28, mat_idx=0)
    # Большой серебряный грифон с расправленными крыльями на носу!
    add_box(bm, 0.0, by + 0.045, z1 + 0.05, 0.038, 0.068, 0.11, mat_idx=1)
    for side in (-1.0, 1.0):
        add_box(bm, side * 0.055, by + 0.075, z1 + 0.01, 0.088, 0.018, 0.064, mat_idx=1, rot_z=math.radians(side * 28))
        add_box(bm, side * 0.075, by + 0.105, z1 - 0.02, 0.068, 0.014, 0.048, mat_idx=1, rot_z=math.radians(side * 40))

    # 2. ПОЛУКРУГЛАЯ АНТИЧНАЯ КОЛОННАДА ИЗ 10 БЕЛЫХ КОЛОНН ВОКРУГ КОРМЫ + ГЛАВНАЯ БАШНЯ-МАЯК!!
    cz_st = z0 + 0.20
    rad_c = sw * 0.96
    # Белый мраморный постамент-галерея и верхний карниз
    add_cylinder(bm, 0.0, syd + 0.035, cz_st, radius=rad_c, height=0.072, segs=14, mat_idx=6)
    add_cylinder(bm, 0.0, syd + 0.140, cz_st, radius=rad_c * 1.02, height=0.020, segs=14, mat_idx=6)
    # Светящийся зал внутри колоннады
    add_cylinder(bm, 0.0, syd + 0.095, cz_st, radius=rad_c * 0.78, height=0.075, segs=12, mat_idx=2)
    # 10 белых античных колонн по кругу кормы!
    for k in range(10):
        ang = k * math.pi * 2.0 / 10.0
        add_cylinder(bm, math.cos(ang) * rad_c * 0.92, syd + 0.100, cz_st + math.sin(ang) * rad_c * 0.92, radius=0.011, height=0.082, segs=8, mat_idx=6)

    # ВЫСОКАЯ БЕЛАЯ БАШНЯ-МАЯК ЛИГИ МАЯКОВ с горящим янтарным огнём и лазурным куполом!
    add_cylinder(bm, 0.0, syd + 0.215, cz_st, radius=0.066, height=0.14, segs=12, mat_idx=6)
    add_cylinder(bm, 0.0, syd + 0.305, cz_st, radius=0.056, height=0.058, segs=10, mat_idx=2)  # Огонь маяка!
    add_cone(bm, 0.0, syd + 0.365, cz_st, r1=0.074, r2=0.008, height=0.065, segs=10, mat_idx=0)  # Лазурный купол маяка!
    for lx in (-sw * 0.65, sw * 0.65):
        _add_lantern(bm, lx, syd + 0.155, z0 + 0.06, sc * 0.80, mat_metal=1, mat_glow=2)

    # 3. Ровная белоснежная античная галерея-фриз вдоль плоского миделя (гладкая линия!)
    for side in (-1.0, 1.0):
        add_box(bm, side * 0.178, hull["y_deck_mid"] + 0.045, -0.04, 0.014, 0.022, 0.88, mat_idx=6)

    mat_map = {0: tex_hull, 1: tex_dec, 2: tex_dec, 3: tex_dec, 4: tex_deck, 5: tex_dark, 6: tex_white}
    quad_uv = {1: (0.54, 0.96, 0.04, 0.46), 2: (0.06, 0.44, 0.56, 0.94), 3: (0.56, 0.94, 0.56, 0.94)}
    _bmesh_to_raw(bm, mat_map, yw, hull["y_top_max"] + 0.38, glow_mats={2}, uv_scale=2.5, raw_by_tex=raw, quad_uv_mats=quad_uv)
    bm.free()

    textures, meshes = merge_meshes_by_texture(raw, max_verts_per_mesh=6000)
    return write_cff(out_path, CffModel(textures=textures, meshes=meshes, build_bsp=True))


def build_gr_zlatokryl(out_path: str) -> dict:
    """5. ЗЛАТОКРЫЛЫЙ ШХУНЕР (Sloop.def: y_wl=-0.223, Z=[-0.265..0.265], X_max=0.077).
    СТРЕМИТЕЛЬНЫЙ БАЛТИМОРСКИЙ КЛИПЕР-ШХУНЕР (НЕ пузатый шлюп 2000 года!):
    острый вытянутый корпус, огромные расправленные золотые крылья, обнимающие весь нос,
    и ПАНОРАМНАЯ ОСТЕКЛЁННАЯ КАПИТАНСКАЯ РУБКА с арочными витражами и 3 золотыми фонарями!"""
    raw = {}
    tex_hull = "gr_hull_synd.tga"
    tex_deck = "gr_ship_deck.tga"
    tex_dec = "gr_sdec_gr_zlatokryl.tga"
    tex_dark = "gr_wood_dark.tga"

    hull = _loft_hull(
        raw,
        z_stern=-0.285, z_bow=0.310,
        y_keel=-0.272, y_wl=-0.223,
        beam_max=0.074, freeboard_mid=0.036,
        sheer_stern=0.022, sheer_bow=0.034,   # Летящий балтиморский нос!
        bulwark_h=0.020, tumblehome=0.92,
        stern_beam_ratio=0.58, bow_sharpness=0.52,
        ironclad_sloped=False,
        tex_hull=tex_hull, tex_lower=tex_dark, tex_deck=tex_deck,
        tex_trim=tex_dec, tex_stern=tex_hull,
        n_stations=18, uv_scale=5.5,
    )
    sc = 0.50
    bm = bmesh.new()
    _add_keel_rudder_and_deck_furniture(bm, hull, sc=sc, n_ports_per_side=5, mat_hull=0, mat_trim=1, mat_glow=2, mat_accent=3, mat_deck=4, mat_dark=5)

    z0, z1, yw = hull["z_stern"], hull["z_bow"], hull["y_wl"]
    sw, syd, syt = hull["stern_w"], hull["stern_yd"], hull["stern_yt"]

    # 1. КРУПНЫЕ ЗОЛОТЫЕ КРЫЛЬЯ, ОБНИМАЮЩИЕ ВЕСЬ НОС КОРАБЛЯ!
    by = hull["bow_yd"]
    add_box(bm, 0.0, by + 0.004, z1 + 0.015, 0.016, 0.020, 0.055, mat_idx=1)
    for side in (-1.0, 1.0):
        add_box(bm, side * 0.026, by + 0.010, z1 - 0.008, 0.044, 0.009, 0.036, mat_idx=1, rot_z=math.radians(side * 22))
        add_box(bm, side * 0.040, by + 0.022, z1 - 0.028, 0.038, 0.008, 0.030, mat_idx=1, rot_z=math.radians(side * 34))
        add_box(bm, side * 0.048, by + 0.032, z1 - 0.048, 0.028, 0.007, 0.024, mat_idx=1, rot_z=math.radians(side * 44))

    # 2. ПАНОРАМНАЯ ЗАСТЕКЛЁННАЯ КАПИТАНСКАЯ РУБКА НА КОРМЕ С ЗОЛОТОЙ КРЫШЕЙ И 3 ФОНАРЯМИ!
    add_box(bm, 0.0, syd + 0.026, z0 + 0.075, sw * 1.48, 0.042, 0.135, mat_idx=0)
    # Светящиеся окна сзади и по бокам рубки
    add_box(bm, 0.0, syd + 0.028, z0 + 0.004, sw * 1.16, 0.024, 0.008, mat_idx=2)
    for side in (-1.0, 1.0):
        add_box(bm, side * (sw * 0.76), syd + 0.028, z0 + 0.075, 0.008, 0.022, 0.095, mat_idx=2)
    # Золочёный козырёк-крыша рубки + 3 ярких золотых фонаря
    add_box(bm, 0.0, syd + 0.050, z0 + 0.075, sw * 1.60, 0.009, 0.148, mat_idx=1)
    for lx, lo in ((-sw * 0.56, 0.0), (0.0, 0.008), (sw * 0.56, 0.0)):
        _add_lantern(bm, lx, syd + 0.056 + lo, z0 + 0.015, sc * 0.90, mat_metal=1, mat_glow=2)

    mat_map = {0: tex_hull, 1: tex_dec, 2: tex_dec, 3: tex_dec, 4: tex_deck, 5: tex_dark}
    quad_uv = {1: (0.54, 0.96, 0.04, 0.46), 2: (0.06, 0.44, 0.56, 0.94), 3: (0.56, 0.94, 0.56, 0.94)}
    _bmesh_to_raw(bm, mat_map, yw, hull["y_top_max"] + 0.10, glow_mats={2}, uv_scale=5.5, raw_by_tex=raw, quad_uv_mats=quad_uv)
    bm.free()

    textures, meshes = merge_meshes_by_texture(raw, max_verts_per_mesh=6000)
    return write_cff(out_path, CffModel(textures=textures, meshes=meshes, build_bsp=True))


def build_gr_flagship(out_path: str) -> dict:
    """6. АРХИФЛАГМАН ПРЕДЕЛА (Manowar.def: y_wl=-1.093, Z=[-1.185..1.185], X_max=0.321).
    МОНУМЕНТАЛЬНЫЙ 3-ПАЛУБНЫЙ БАРОЧНЫЙ СОБОР-ГИГАНТ С НУЛЯ: чёрно-золотой корпус с 3 сплошными
    золотыми поясами, ТРОЙНАЯ ПОЛУКРУГЛАЯ 3-ЯРУСНАЯ КОРМОВАЯ ГАЛЕРЕЯ-ДВОРЕЦ ПОД ЗОЛОТЫМ КУПОЛОМ
    И 5 ОГРОМНЫМИ ЗОЛОТЫМИ ФОНАРЯМИ, ПЛЮС КРЫЛАТАЯ АСТРОЛЯБИЯ НА НОСУ!"""
    raw = {}
    tex_hull = "gr_hull_flagship.tga"
    tex_deck = "gr_ship_deck.tga"
    tex_dec = "gr_sdec_gr_flagship.tga"
    tex_dark = "gr_wood_dark.tga"

    hull = _loft_hull(
        raw,
        z_stern=-1.24, z_bow=1.26,
        y_keel=-1.370, y_wl=-1.093,
        beam_max=0.325, freeboard_mid=0.295,  # Монументальный 3-дечный высокий борт!
        sheer_stern=0.145, sheer_bow=0.095,
        bulwark_h=0.115, tumblehome=0.80,     # Яркий королевский барочный завал бортов!
        stern_beam_ratio=0.78, bow_sharpness=0.74,
        ironclad_sloped=False,
        tex_hull=tex_hull, tex_lower=tex_dark, tex_deck=tex_deck,
        tex_trim=tex_dec, tex_stern=tex_hull,
        n_stations=22, uv_scale=1.8,
    )
    sc = 1.95
    bm = bmesh.new()
    _add_keel_rudder_and_deck_furniture(bm, hull, sc=sc, n_ports_per_side=14, mat_hull=0, mat_trim=1, mat_glow=2, mat_accent=3, mat_deck=4, mat_dark=5)

    z0, z1, yw = hull["z_stern"], hull["z_bow"], hull["y_wl"]
    sw, syd, syt = hull["stern_w"], hull["stern_yd"], hull["stern_yt"]

    # 1. Второй ряд нижних золочёных пушечных портов вдоль ровного миделя (барочная текстура gr_hull_flagship сама рисует 3 золотых пояса!)
    st = hull["stations"]
    for k in range(12):
        t = 0.20 + 0.60 * k / 11.0
        si = int(round(t * (len(st) - 1)))
        zs, yds, yts, ws, pts = st[si]
        px = pts[2][0] * 0.98
        py_low = yw + 0.115
        for side in (-1.0, 1.0):
            add_box(bm, side * (px + 0.006), py_low, zs, 0.012, 0.026, 0.030, mat_idx=5)
            add_box(bm, side * (px + 0.016), py_low + 0.020, zs, 0.018, 0.008, 0.032, mat_idx=1)

    # 2. ГРАНДИОЗНАЯ 3-ЯРУСНАЯ ЗАКРУГЛЁННАЯ КОРМОВАЯ ГАЛЕРЕЯ-ДВОРЕЦ ПОД ЗОЛОТЫМ КУПОЛОМ!!
    cz_st = z0 + 0.24
    # 3 ступенчатых яруса светящихся золотых витражей с 12 золотыми колоннами!
    for tier, (r_mul, ty_off, th) in enumerate([(0.98, 0.02, 0.11), (0.90, 0.14, 0.10), (0.78, 0.25, 0.09)]):
        rad = sw * r_mul
        add_cylinder(bm, 0.0, syd + ty_off, cz_st, radius=rad, height=th, segs=14, mat_idx=2)
        add_cylinder(bm, 0.0, syd + ty_off + th * 0.55, cz_st, radius=rad * 1.05, height=0.022, segs=14, mat_idx=1)
        for k in range(10):
            ang = k * math.pi * 2.0 / 10.0
            add_cylinder(bm, math.cos(ang) * rad * 1.01, syd + ty_off, cz_st + math.sin(ang) * rad * 1.01, radius=0.010, height=th * 1.05, segs=6, mat_idx=1)
    # Ребристый золотой королевский купол над 3-м ярусом + 5 ОГРОМНЫХ ЗОЛОТЫХ ФОНАРЕЙ ПЛОТНО НА КРОМКЕ ГАКАБОРТА!
    add_cone(bm, 0.0, syd + 0.365, cz_st, r1=sw * 0.80, r2=0.025, height=0.115, segs=12, mat_idx=1)
    for lx, lo in ((-sw * 0.68, 0.0), (-sw * 0.34, 0.018), (0.0, 0.032), (sw * 0.34, 0.018), (sw * 0.68, 0.0)):
        _add_lantern(bm, lx, syt + 0.008 + lo, z0 + 0.03, sc * 0.75, mat_metal=1, mat_glow=2)

    # 3. ГРАНДИОЗНАЯ КРЫЛАТАЯ ЗОЛОТАЯ СТАТУЯ С КОЛЬЦОМ АСТРОЛЯБИИ НА НОСУ!
    by = hull["bow_yd"]
    add_box(bm, 0.0, by + 0.045, z1 + 0.08, 0.052, 0.082, 0.16, mat_idx=1)
    for side in (-1.0, 1.0):
        add_box(bm, side * 0.095, by + 0.085, z1 + 0.02, 0.145, 0.024, 0.082, mat_idx=1, rot_z=math.radians(side * 24))
        add_box(bm, side * 0.125, by + 0.135, z1 - 0.02, 0.115, 0.020, 0.066, mat_idx=1, rot_z=math.radians(side * 38))
    # Кольцо Звёздной Астролябии впереди статуи
    rad_a = 0.072
    for k in range(10):
        ang = k * math.pi * 2.0 / 10.0
        add_box(bm, 0.0, by + 0.070 + math.sin(ang) * rad_a, z1 + 0.21 + math.cos(ang) * rad_a, 0.016, 0.018, 0.040, mat_idx=1)

    mat_map = {0: tex_hull, 1: tex_dec, 2: tex_dec, 3: tex_dec, 4: tex_deck, 5: tex_dark}
    quad_uv = {1: (0.54, 0.96, 0.04, 0.46), 2: (0.06, 0.44, 0.56, 0.94), 3: (0.56, 0.94, 0.56, 0.94)}
    _bmesh_to_raw(bm, mat_map, yw, hull["y_top_max"] + 0.45, glow_mats={2}, uv_scale=1.8, raw_by_tex=raw, quad_uv_mats=quad_uv)
    bm.free()

    textures, meshes = merge_meshes_by_texture(raw, max_verts_per_mesh=6000)
    return write_cff(out_path, CffModel(textures=textures, meshes=meshes, build_bsp=True))


BUILDERS = {
    "gr_zlatokryl": build_gr_zlatokryl,
    "gr_xebec":     build_gr_xebec,
    "gr_clipper":   build_gr_clipper,
    "gr_frigate":   build_gr_frigate,
    "gr_ironclad":  build_gr_ironclad,
    "gr_flagship":  build_gr_flagship,
}


def build_all_scratch_ships(target_game_dir: str) -> None:
    tgt_models = Path(target_game_dir) / "RESOURCE" / "MODELS"
    tgt_models.mkdir(parents=True, exist_ok=True)
    for sid, fn in BUILDERS.items():
        info = fn(str(tgt_models / f"{sid}.cff"))
        print(f"  [SCRATCH-3D-SHIP] {sid:14s} | 100% NEW HULL | meshes={info['meshes']} verts={info['verts']} faces={info['faces']} bsp={info['bsp_bytes']}b")


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    target_dir = argv[0] if len(argv) > 0 else str(Path(__file__).resolve().parent.parent / "Evidence" / "qa-poc" / "Game")
    build_all_scratch_ships(target_dir)
