"""Генератор новой большой карты «Золотой Предел» (2400x1800 с патчем MAP.dll или 1200x900 fallback) + 26 островов.

Создаёт:
1. Точечный патч MAP.dll (12 байт: 1/60->1/120, -1/60->-1/120, 4x shl reg,2 -> shl reg,3) под 2400x1800!
2. Новую художественную морскую карту мира с нуля (map_open.tga, map_close.tga, map.dat, mapparam.ini).
3. Обновлённый islands_x.idf с 26 новыми островами (+ разрушенные версии для штурмов) и nations.idf.
4. Тексты островов (.nme, .txt), экономику (.gst, .sht), DGLMAPS (.dlm, .dlt), гербы (gerb0..3.tga) и флаги/паруса 4 новых сил.
"""
from __future__ import annotations

import argparse
import math
import os
import shutil
import struct
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

from Design.WorldAtlas import FACTIONS, ISLANDS, IslandSpec
from tf_codec import encode_tga_16, encode_tga_32, write_tf


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    cands = [
        r"C:\Windows\Fonts\georgiaz.ttf" if bold else r"C:\Windows\Fonts\georgia.ttf",
        r"C:\Windows\Fonts\palab.ttf" if bold else r"C:\Windows\Fonts\pala.ttf",
        r"C:\Windows\Fonts\timesbd.ttf" if bold else r"C:\Windows\Fonts\times.ttf",
    ]
    for p in cands:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


# ==============================================================================
# 1. ПАТЧ MAP.DLL ПОД 1800x1350 (2.25x ПЛОЩАДИ ОРИГИНАЛА, ВНУТРИ 2048px DX7)
# ==============================================================================

def patch_map_dll_expanded(base_game_dir: str, target_game_dir: str, map_w: int = 1800) -> bool:
    """Копирует оригинальный MAP.dll и при map_w > 1200 применяет чистый патч шага ячеек (60 -> cell_px) и ShowIslandCell."""
    src = os.path.join(base_game_dir, "MODULES", "MAP.dll")
    dst = os.path.join(target_game_dir, "MODULES", "MAP.dll")
    data = bytearray(open(src, "rb").read())

    if map_w == 1200:
        open(dst, "wb").write(data)
        return False

    cell_px = map_w // 20  # 72 для 1440x1080, 90 для 1800x1350, 120 для 2400x1800
    assert cell_px in (72, 90, 120), f"Unsupported map_w={map_w}"

    # Проверяем эталонные байты перед патчем (безопасность 100%)
    f_pos = struct.unpack_from("<f", data, 0x1BAA8)[0]
    f_neg = struct.unpack_from("<f", data, 0x1BAAC)[0]
    assert abs(f_pos - (1.0 / 60.0)) < 1e-6, f"Unexpected 1/60 float: {f_pos}"
    assert abs(f_neg - (-1.0 / 60.0)) < 1e-6, f"Unexpected -1/60 float: {f_neg}"

    # Проверяем 4 блока умножения на 60 (каждый ровно 9 байт)
    assert data[0x47DF:0x47E8] == bytes.fromhex("8d 0c 7f 8d 14 89 c1 e2 02")
    assert data[0x4800:0x4809] == bytes.fromhex("8d 04 40 8d 04 80 c1 e0 02")
    assert data[0x6EB3:0x6EBC] == bytes.fromhex("8d 0c 76 8d 0c 89 c1 e1 02")
    assert data[0x6EE0:0x6EE9] == bytes.fromhex("8d 04 40 8d 14 80 c1 e2 02")

    # Проверяем ShowIslandCell + Init fog loop + SaveAllFiles fog write
    assert data[0x39F5] == 0x75 and data[0x39F6] == 0x32
    assert data[0x3A3B:0x3A43] == bytes([0xC6, 0x84, 0x1A, 0x80, 0x68, 0x05, 0x00, 0x01])
    assert data[0x17E8:0x17EF] == bytes.fromhex("88 94 31 80 68 05 00")
    assert data[0x27DD:0x27F2] == bytes.fromhex("8d 0c bf 8d 0c 89 8d 0c c9 8d 14 8a 33 c9 8a 8c 1a 80 68 05 00")
    assert data[0x2845:0x286E] == bytes.fromhex(
        "8b c1 0f af c6 8d 04 80 8d 04 80 8d 14 c0 a1 4c e0 01 10 0f af c7 8b cb 03 c8 33 c0 80 bc 91 80 68 05 00 ff 0f 94 c0 8b c8"
    )

    # 1. Обновляем 1/cell_px и -1/cell_px
    struct.pack_into("<f", data, 0x1BAA8, 1.0 / float(cell_px))
    struct.pack_into("<f", data, 0x1BAAC, -1.0 / float(cell_px))

    # 2. Заменяем 4 блока *60 на *cell_px (imul reg, src, imm8 + NOPs)
    c = cell_px & 0xFF
    data[0x47DF:0x47E8] = bytes([0x6B, 0xCF, c, 0x8B, 0xD1, 0x90, 0x90, 0x90, 0x90])
    data[0x4800:0x4809] = bytes([0x6B, 0xC0, c, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90])
    data[0x6EB3:0x6EBC] = bytes([0x6B, 0xCE, c, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90])
    data[0x6EE0:0x6EE9] = bytes([0x6B, 0xD0, c, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90])

    # 3. Устраняем все выходы за статический буфер fog[1200][900] (0x56880) при размере карты > 1200x900:
    # - ShowIslandCell: пропускаем запись сырых пикселей в fog (блиттинг открытой области сохраняется)
    data[0x39F5] = 0xEB
    data[0x3A2F:0x3A43] = bytes([0x90] * (0x3A43 - 0x3A2F))
    # - Init (0x27dd): ставим alpha = 0xFF (открытая карта) без чтения fog[x*900+y]
    data[0x27DD:0x27F2] = bytes([0xB9, 0xFF, 0x00, 0x00, 0x00]) + bytes([0x90] * (0x27F2 - 0x27DD - 5))
    # - Init (0x2845): все ячейки сетки помечаем открытыми (ecx = 1) без чтения fog[(x*16)*900+(y*16)]
    data[0x2845:0x286E] = bytes([0xB9, 0x01, 0x00, 0x00, 0x00]) + bytes([0x90] * (0x286E - 0x2845 - 5))
    # - SaveAllFiles (0x17e8): пропускаем попиксельную запись в fog[x*900+y]
    data[0x17E8:0x17EF] = bytes([0x90] * 7)
    # - SaveAllFiles (0x1846..0x186e): ставим dl=1 без чтения fog[(ecx*16)*900+(edi*16)]
    assert data[0x1863:0x186E] == bytes.fromhex("80 bc 83 80 68 05 00 ff 0f 94 c2")
    data[0x1846:0x186E] = bytes([0xB2, 0x01]) + bytes([0x90] * (0x186E - 0x1846 - 2))

    open(dst, "wb").write(data)
    return True


# ==============================================================================
# 2. РЕНДЕР НОВОЙ БОЛЬШОЙ КАРТЫ МИРА (2400x1800 ИЛИ 1200x900)
# ==============================================================================

def _island_polygon(cx: float, cy: float, radius: float, shape: str, seed: int, n_pts: int = 36) -> list[tuple[float, float]]:
    rng = np.random.default_rng(seed)
    phases = rng.uniform(0, 2 * math.pi, size=5)
    amps = [0.22, 0.14, 0.08, 0.05, 0.03]
    pts = []
    for i in range(n_pts):
        ang = 2.0 * math.pi * i / n_pts
        r = 1.0
        for k in range(5):
            r += amps[k] * math.sin((k + 2) * ang + phases[k])
        if shape == "crescent":
            r *= 0.85 + 0.35 * math.cos(ang - phases[0])
        elif shape == "twin":
            r *= 0.65 + 0.48 * abs(math.cos(ang - phases[0]))
        elif shape == "volcano":
            r *= 0.92 + 0.15 * math.cos(3 * ang + phases[1])
        elif shape == "atoll":
            r *= 0.95 + 0.10 * math.sin(4 * ang + phases[0])
        elif shape == "spire":
            r *= 0.78 + 0.30 * math.cos(2 * ang + phases[2])
        px = cx + math.cos(ang) * radius * r
        py = cy + math.sin(ang) * radius * r
        pts.append((px, py))
    return pts


def render_world_map(target_game_dir: str, map_w: int = 2400, map_h: int = 1800) -> None:
    """Рисует полностью новую художественную карту «Золотой Предел» (open + close + map.dat + mapparam.ini)."""
    rng = np.random.default_rng(2026)

    # 1. Основа старинного морского атласа: теплый океанский пергамент с батиметрией и зерном бумаги
    low_w, low_h = map_w // 8, map_h // 8
    n_coarse = np.asarray(
        Image.fromarray((rng.random((low_h // 4, low_w // 4)) * 255).astype(np.uint8), "L")
        .resize((map_w, map_h), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0
    n_fine = np.asarray(
        Image.fromarray((rng.random((low_h, low_w)) * 255).astype(np.uint8), "L")
        .resize((map_w, map_h), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0

    yy, xx = np.mgrid[0:map_h, 0:map_w].astype(np.float32)
    # Виньетка к краям карты (глубокие края старинного морского пергамента)
    nx = (xx / map_w - 0.5) * 2.0
    ny = (yy / map_h - 0.5) * 2.0
    vig = np.clip(1.0 - 0.24 * (nx * nx + ny * ny), 0.72, 1.0)

    # Тёплый морской пергамент (бирюзово-сепийный оттенок старинных портуланов)
    base_r = (196.0 + 22.0 * (n_coarse - 0.5) + 12.0 * (n_fine - 0.5)) * vig
    base_g = (182.0 + 20.0 * (n_coarse - 0.5) + 10.0 * (n_fine - 0.5)) * vig
    base_b = (146.0 + 18.0 * (n_coarse - 0.5) + 9.0 * (n_fine - 0.5)) * vig

    # Лёгкая сине-бирюзовая тонировка глубины океана вдали от островов
    ocean_tint = np.clip(0.55 + 0.35 * n_coarse, 0.3, 0.9)
    arr = np.stack(
        [
            np.clip(base_r * (1.0 - 0.14 * ocean_tint), 0, 255),
            np.clip(base_g * (1.0 - 0.05 * ocean_tint), 0, 255),
            np.clip(base_b * (1.0 + 0.08 * ocean_tint), 0, 255),
        ],
        axis=-1,
    ).astype(np.uint8)
    img_open = Image.fromarray(arr, "RGB")
    dr = ImageDraw.Draw(img_open, "RGBA")

    # 2. Румбовые линии (портуланная сетка компаса!) из 3 центров роз ветров
    scale = map_w / 2400.0
    roses = [
        (int(620 * scale), int(760 * scale), int(125 * scale)),
        (int(1760 * scale), int(910 * scale), int(145 * scale)),
        (int(1210 * scale), int(1520 * scale), int(105 * scale)),
    ]
    for rcx, rcy, rrad in roses:
        for k in range(16):
            ang = k * math.pi / 8.0
            x2 = rcx + math.cos(ang) * map_w * 1.1
            y2 = rcy + math.sin(ang) * map_w * 1.1
            col = (108, 86, 56, 48) if k % 2 == 0 else (120, 98, 68, 28)
            dr.line([(rcx, rcy), (x2, y2)], fill=col, width=1)
        # Роза ветров (8-лучевая звезда)
        dr.ellipse([rcx - rrad, rcy - rrad, rcx + rrad, rcy + rrad], outline=(98, 72, 42, 110), width=max(1, int(2 * scale)))
        dr.ellipse([rcx - rrad * 0.88, rcy - rrad * 0.88, rcx + rrad * 0.88, rcy + rrad * 0.88], outline=(98, 72, 42, 75), width=1)
        pts = []
        for i in range(16):
            ang = i * math.pi / 8.0 - math.pi / 2
            rad = rrad * (0.85 if i % 2 == 0 else 0.24)
            pts.append((rcx + math.cos(ang) * rad, rcy + math.sin(ang) * rad))
        dr.polygon(pts, fill=(138, 96, 44, 95), outline=(74, 48, 24, 150))

    # Тонкая координатная сетка широт/долгот + декоративная рамка по краю
    grid_step = int(240 * scale)
    for gx in range(grid_step, map_w, grid_step):
        dr.line([(gx, 0), (gx, map_h)], fill=(96, 78, 52, 36), width=1)
    for gy in range(grid_step, map_h, grid_step):
        dr.line([(0, gy), (map_w, gy)], fill=(96, 78, 52, 36), width=1)

    # 3. Морские течения и торговые пути пунктиром между регионами
    routes = [
        ((310, 260), (940, 310), (1390, 420), (1760, 260)),
        ((430, 1290), (820, 1460), (1360, 1480), (1980, 1260)),
        ((990, 735), (1225, 875), (1580, 690), (1590, 1180)),
        ((480, 475), (675, 1040), (430, 1290)),
    ]
    for route in routes:
        for i in range(len(route) - 1):
            x0, y0 = route[i][0] * scale, route[i][1] * scale
            x1, y1 = route[i + 1][0] * scale, route[i + 1][1] * scale
            steps = 28
            for s in range(0, steps, 2):
                t0, t1 = s / steps, min(1.0, (s + 1) / steps)
                dr.line(
                    [(x0 + (x1 - x0) * t0, y0 + (y1 - y0) * t0), (x0 + (x1 - x0) * t1, y0 + (y1 - y0) * t1)],
                    fill=(112, 74, 38, 85),
                    width=max(1, int(2 * scale)),
                )

    # 4. Декоративные береговые гряды и отмели по углам (ощущение огромного нового океана!)
    reefs = [
        (80, 85, 90, 911), (2320, 110, 85, 912), (105, 1720, 95, 913), (2310, 1715, 90, 914),
        (1140, 505, 34, 915), (760, 790, 30, 916), (1790, 930, 36, 917), (1440, 1050, 28, 918),
    ]
    for rx, ry, rr, rseed in reefs:
        poly = _island_polygon(rx * scale, ry * scale, rr * scale, "atoll", rseed, 24)
        dr.polygon(poly, fill=(172, 166, 134, 90), outline=(120, 102, 74, 100))

    # 5. Рисуем ВСЕ 26 НОВЫХ ОСТРОВОВ (с шельфом, береговой штриховкой, горами/вулканами и красивой каллиграфией!)
    font_isl = _load_font(max(13, int(21 * scale)), bold=True)
    font_reg = _load_font(max(16, int(30 * scale)), bold=True)
    font_title = _load_font(max(18, int(34 * scale)), bold=True)
    font_sub = _load_font(max(11, int(18 * scale)), bold=False)

    # Названия 5 великих морей/регионов (полупрозрачная картографическая типографика, без пересечения с картушем)
    region_labels = [
        ("АРХИПЕЛАГ МАЯКОВ", 740, 108),
        ("ВНУТРЕННЕЕ МОРЕ СИНДИКАТА", 1740, 120),
        ("ТУМАННЫЙ ПОЯС", 470, 1690),
        ("ВУЛКАНИЧЕСКАЯ ДУГА", 1760, 1715),
        ("СЕРДЦЕ ПРЕДЕЛА", 1070, 965),
    ]
    for rtxt, rx, ry in region_labels:
        dr.text((int(rx * scale), int(ry * scale)), rtxt, font=font_reg, fill=(84, 62, 38, 125), anchor="mm")

    for isl in ISLANDS:
        _, sx, sy = isl.map_cell_scaled(map_w, map_h)
        rad = isl.island_radius * scale

        # Мелководье / бирюзовый шельф вокруг острова (2 концентрических ореола)
        poly_sh2 = _island_polygon(sx, sy, rad * 1.48, isl.island_shape, isl.seed, 36)
        dr.polygon(poly_sh2, fill=(134, 168, 158, 72))
        poly_sh1 = _island_polygon(sx, sy, rad * 1.22, isl.island_shape, isl.seed, 36)
        dr.polygon(poly_sh1, fill=(148, 176, 152, 105), outline=(104, 132, 124, 95))

        # Тело острова — цвет зависит от биома/стиля
        if isl.arch_style == "arma":
            land_fill = (146, 122, 92, 245)
            hill_fill = (108, 82, 62, 220)
        elif isl.arch_style == "leag":
            land_fill = (176, 166, 122, 245)
            hill_fill = (142, 134, 94, 210)
        elif isl.arch_style == "mist":
            land_fill = (138, 138, 102, 245)
            hill_fill = (98, 104, 78, 215)
        elif isl.arch_style == "ruins":
            land_fill = (158, 146, 114, 240)
            hill_fill = (118, 106, 82, 210)
        else:
            land_fill = (162, 154, 106, 245)
            hill_fill = (122, 116, 78, 215)

        poly_land = _island_polygon(sx, sy, rad, isl.island_shape, isl.seed, 36)
        dr.polygon(poly_land, fill=land_fill, outline=(66, 46, 26, 235))
        # Внутренний рельеф / горная гряда
        poly_hill = _island_polygon(sx - rad * 0.08, sy - rad * 0.06, rad * 0.56, isl.island_shape, isl.seed + 7, 24)
        dr.polygon(poly_hill, fill=hill_fill)

        # Пиктограмма вулкана / крепости / бухты
        if isl.island_shape == "volcano":
            dr.polygon([(sx - 9 * scale, sy + 5 * scale), (sx, sy - 11 * scale), (sx + 9 * scale, sy + 5 * scale)], fill=(86, 48, 34, 230))
            dr.ellipse([sx - 3 * scale, sy - 13 * scale, sx + 3 * scale, sy - 8 * scale], fill=(214, 92, 42, 220))
        elif isl.city_id:
            fac = FACTIONS.get(isl.nation)
            dot_col = fac.primary_rgb + (240,) if fac else (90, 70, 50, 220)
            r_dot = max(4, int(7 * scale))
            dr.ellipse([sx - r_dot, sy - r_dot, sx + r_dot, sy + r_dot], fill=dot_col, outline=(245, 222, 150, 255), width=max(1, int(2 * scale)))

        # Подпись острова (под островом с мягкой подложкой, чтобы 100% читалось)
        ly = sy + int(rad * 1.18) + int(8 * scale)
        if ly > map_h - int(42 * scale):
            ly = sy - int(rad * 1.18) - int(14 * scale)
        # Обводка текста для читаемости на карте
        for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            dr.text((sx + ox, ly + oy), isl.ru_name, font=font_isl, fill=(238, 224, 192, 210), anchor="mm")
        txt_col = (52, 32, 16, 255) if isl.nation >= 0 else (76, 52, 34, 225)
        dr.text((sx, ly), isl.ru_name, font=font_isl, fill=txt_col, anchor="mm")

    # 6. Красивый картуш названия карты в левом верхнем углу с отступом сверху (чтобы не подрезался рамкой в 1600x900!)
    bx0, by0, bx1, by1 = int(34 * scale), int(54 * scale), int(536 * scale), int(156 * scale)
    dr.rectangle([bx0, by0, bx1, by1], fill=(224, 206, 168, 232), outline=(88, 58, 28, 255), width=max(2, int(3 * scale)))
    dr.rectangle([bx0 + int(6 * scale), by0 + int(6 * scale), bx1 - int(6 * scale), by1 - int(6 * scale)], outline=(146, 108, 54, 210), width=1)
    dr.text(((bx0 + bx1) // 2, by0 + int(36 * scale)), "ЗОЛОТОЙ ПРЕДЕЛ", font=font_title, fill=(64, 38, 16, 255), anchor="mm")
    dr.text(((bx0 + bx1) // 2, by0 + int(76 * scale)), "Карта Четырех Сил и 26 Островов", font=font_sub, fill=(96, 66, 36, 240), anchor="mm")

    # Рамка по периметру карты
    dr.rectangle([4, 4, map_w - 5, map_h - 5], outline=(76, 52, 26, 245), width=max(3, int(6 * scale)))

    # 7. Сохраняем map_open.tga (32-bit RGBA, alpha=0, нативным PIL TGA как в UnderFalseColors!) в ОБА пути!
    map_dir = os.path.join(target_game_dir, "RESOURCE", "IMAGES", "MAP")
    map_ru_dir = os.path.join(map_dir, "RUSSIAN")
    os.makedirs(map_ru_dir, exist_ok=True)

    r_ch, g_ch, b_ch = img_open.convert("RGB").split()
    a_zero = Image.new("L", (map_w, map_h), 0)
    open_rgba = Image.merge("RGBA", (r_ch, g_ch, b_ch, a_zero))
    p_ru = os.path.join(map_ru_dir, "map_open.tga")
    p_root = os.path.join(map_dir, "map_open.tga")
    open_rgba.save(p_ru, format="TGA", compression=None)
    shutil.copy2(p_ru, p_root)

    # map_close.tga — та же география, но в приглушённой старинной сепии
    arr_close = np.asarray(img_open, dtype=np.float32)
    gray = arr_close.mean(axis=2, keepdims=True)
    sepia = np.concatenate([gray * 0.88, gray * 0.78, gray * 0.62], axis=2)
    arr_close = np.clip(arr_close * 0.45 + sepia * 0.55, 0, 255).astype(np.uint8)
    img_close = Image.fromarray(arr_close, "RGB")
    open(os.path.join(map_dir, "map_close.tga"), "wb").write(encode_tga_16(img_close))

    # map.dat (1 080 000 байт = 0xFF — вся карта открыта сразу!)
    open(os.path.join(map_dir, "map.dat"), "wb").write(b"\xff" * 1080000)

    # Чистый mapparam.ini БЕЗ старых спрайтов 2000 года (WhaleShoal, goldway и т.д.!) — 100% чистая новая карта!
    ini_path = os.path.join(target_game_dir, "RESOURCE", "INI", "mapparam.ini")
    old_txt = open(ini_path, "rb").read().decode("cp1251", "replace")
    # Оставляем секции [Anchors] и [Messages] из оригинала, заменяя [Common], [Sprites] и [Islands]
    anchors_idx = old_txt.find("[Anchors]")
    tail = old_txt[anchors_idx:] if anchors_idx != -1 else ""
    start_x = int(1390 * scale)
    start_y = int(420 * scale)
    new_ini = (
        "[Common]\r\n"
        "first_start=1\r\n"
        "map_shift=0.000,0.000\r\n"
        f"pnt={start_x:.1f},{start_y:.1f}\r\n"
        "crew_angry_event_message=0\r\n\r\n"
        "[Sprites]\r\n"
        "numsprites=0\r\n\r\n"
        "[Islands]\r\n\r\n"
        + tail
    )
    open(ini_path, "wb").write(new_ini.encode("cp1251", "replace"))


# ==============================================================================
# 3. IDF-КОДЕК И ГЕНЕРАЦИЯ islands_x.idf (26 ОСТРОВОВ + DEAD), nations.idf, .gst, .sht, .nme/.txt, DGLMAPS
# ==============================================================================

def write_idf(path: str, mn: int, records: list[list[tuple[int, str, str]]]) -> None:
    pcount = max((len(r) for r in records), default=0)
    out = bytearray(struct.pack("<III", mn, len(records), pcount))
    for rec in records:
        out += struct.pack("<I", len(rec))
        for unk, k, v in rec:
            kb = k.encode("cp1251", "replace")[:63].ljust(64, b"\x00")
            vb = v.encode("cp1251", "replace")[:63].ljust(64, b"\x00")
            out += struct.pack("<I", unk) + kb + vb
    with open(path, "wb") as f:
        f.write(out)


def _hash_name(name: str) -> int:
    """Match the case-sensitive island key recorded in the native IDF table."""
    value = 0
    for shift, byte in enumerate(name.encode("cp1251", "replace")):
        value = ((value + byte) * (1 + (1 << shift))) & 0xFFFFFFFF
    return value


def build_islands_and_world_data(base_game_dir: str, target_game_dir: str, map_w: int = 2400, map_h: int = 1800) -> None:
    """Генерирует islands_x.idf (26 островов + разрушенные версии), тексты, экономику, DGLMAPS и .def."""
    # Считаем исходные хэши существующих островов, чтобы на 100% сохранить совместимость с движком
    orig_hashes: dict[str, int] = {}
    src_idf = open(os.path.join(base_game_dir, "RESOURCE", "WORLDS", "islands_x.idf"), "rb").read()
    mn, cnt, _ = struct.unpack_from("<III", src_idf, 0)
    off = 12
    for _ in range(cnt):
        pc = struct.unpack_from("<I", src_idf, off)[0]
        off += 4
        h0 = struct.unpack_from("<I", src_idf, off)[0]
        nm0 = src_idf[off + 68 : off + 132].split(b"\x00", 1)[0].decode("cp1251", "replace")
        orig_hashes[nm0] = h0
        off += pc * 132

    records: list[list[tuple[int, str, str]]] = []
    # Сначала 26 живых островов
    for isl in ISLANDS:
        cell, sx, sy = isl.map_cell_scaled(map_w, map_h)
        h = orig_hashes.get(isl.id, _hash_name(isl.id))
        records.append([
            (h, "name", isl.id),
            (0, "class", isl.id),  # 3D-модель острова = <id>.cff и DESC/<id>.def!
            (0, "map_cell", f"{cell},{sx},{sy}"),
            (0, "type", f"{isl.fort_guns},{isl.fort_lvl},{isl.pop}"),
            (0, "trade_name", "Warehouse"),
            (0, "town", isl.city_id),
            (0, "nation", str(isl.nation)),
        ])

    # The map stops reading ports at the first negative cell. Keep the original
    # ruin entries for the siege logic after that boundary.
    hidden_ruins = {"Highrock", "Tendales"}
    ruins = [isl for isl in ISLANDS if isl.has_dead_version and isl.city_id]
    ruins.sort(key=lambda isl: isl.id not in hidden_ruins)
    for index, isl in enumerate(ruins):
        did = isl.id + "_"
        cell, _, _ = isl.map_cell_scaled(map_w, map_h)
        map_cell = -1 if index == 0 or isl.id in hidden_ruins else cell
        h = orig_hashes.get(did, _hash_name(did))
        records.append([
            (h, "name", did),
            (0, "class", isl.id),
            (0, "map_cell", str(map_cell)),
            (0, "type", "4,3,10"),
            (0, "trade_name", "Warehouse"),
            (0, "town", f"Dead_{isl.city_id}"),
            (0, "nation", str(isl.nation)),
        ])

    assert len(records) <= 64, f"Exceeded 64-island native limit: {len(records)}"
    write_idf(os.path.join(target_game_dir, "RESOURCE", "WORLDS", "islands_x.idf"), mn, records)

    # Тексты островов (.nme, .txt) в TEXTS/RUSSIAN/GOODS/ISLANDS/ (и подпапке 1/)
    txt_dir = os.path.join(target_game_dir, "RESOURCE", "TEXTS", "RUSSIAN", "GOODS", "ISLANDS")
    txt_dir1 = os.path.join(txt_dir, "1")
    os.makedirs(txt_dir1, exist_ok=True)

    # Экономика и верфи в IMAGES/GOODS/ISLANDS/
    econ_dir = os.path.join(target_game_dir, "RESOURCE", "IMAGES", "GOODS", "ISLANDS")
    os.makedirs(econ_dir, exist_ok=True)

    # DGLMAPS и DESC для новых 6+ островов (сначала гарантируем валидные базовые шаблоны, а Blender перезапишет 3D-острова!)
    dgl_dir = os.path.join(target_game_dir, "RESOURCE", "DGLMAPS")
    desc_dir = os.path.join(target_game_dir, "RESOURCE", "DESC")
    model_dir = os.path.join(target_game_dir, "RESOURCE", "MODELS")
    base_dgl = os.path.join(base_game_dir, "RESOURCE", "DGLMAPS")
    base_desc = os.path.join(base_game_dir, "RESOURCE", "DESC")
    base_models = os.path.join(base_game_dir, "RESOURCE", "MODELS")

    all_goods = ["Wheat", "Linen", "Tobacco", "Mahogany", "Coffee", "Chocolate", "Wood", "Sugar", "Rum", "Silk", "Wine", "Fruits", "Cotton", "Cinnamon", "Ebony", "Sandal"]
    major_ships = [
        "nbattleship", "battleship", "nlineship", "lineship", "nwarship", "warship",
        "ncorvette", "corvette", "nvfrigat", "vfrigat", "nbrig", "brig",
        "nabrig", "abrig", "nbarque", "barque", "npinas", "pinas",
        "bark", "bilander", "nsloop", "sloop", "npink", "pink",
    ]
    minor_ships = [
        "ncorvette", "corvette", "nbrig", "brig", "nabrig", "abrig",
        "nbarque", "barque", "npinas", "pinas", "bark", "bilander", "nsloop", "sloop", "npink", "pink",
    ]

    for isl in ISLANDS:
        # 1. Названия и описания (запрещены Ё, ё, «, », —)
        safe_name = isl.ru_name.replace("ё", "е").replace("Ё", "Е")
        safe_desc = isl.desc.replace("ё", "е").replace("Ё", "Е")
        for d in (txt_dir, txt_dir1):
            open(os.path.join(d, f"{isl.id}.nme"), "wb").write(safe_name.encode("cp1251"))
            open(os.path.join(d, f"{isl.id}.txt"), "wb").write(safe_desc.encode("cp1251"))

        # 2. Экономика (.gst) и верфь (.sht)
        gst_lines = []
        for g in all_goods[:9]:
            if g in isl.exports:
                gst_lines.append(f"+{g}")
            elif g in isl.imports:
                gst_lines.append(f"-{g}")
        if not gst_lines:
            gst_lines = ["+Rum", "+Tobacco", "-Wheat", "-Wood"]
        open(os.path.join(econ_dir, f"{isl.id}.gst"), "wb").write(("\r\n".join(gst_lines) + "\r\n").encode("cp1251"))

        sht_list = major_ships if isl.is_major_shipyard else minor_ships
        open(os.path.join(econ_dir, f"{isl.id}.sht"), "wb").write(("\r\n".join(sht_list) + "\r\n").encode("cp1251"))

        # 3. Уникальная морская карта глубин DGLMAPS/<id>.dlm (256x256) + <id>.dlt
        dlm_path = os.path.join(dgl_dir, f"{isl.id}.dlm")
        dlt_path = os.path.join(dgl_dir, f"{isl.id}.dlt")
        coast_model_name: str | None = None
        if isl.coast_template:
            # Береговая модель, .def и карта глубин должны 100% соответствовать нативному шаблону (0 невидимых отмелей).
            with open(os.path.join(base_desc, f"{isl.coast_template}.def"), "rb") as coast_desc:
                coast_desc.seek(16)
                source_model_name = coast_desc.read(256).split(b"\x00", 1)[0].decode("cp1251")
            source_model = os.path.join(base_models, source_model_name)
            if not os.path.isfile(source_model):
                # В оригинальном Storm 1.0 старые .def ссылаются на .CLF, а на диске файл лежит как .CfF
                alt_model = os.path.join(base_models, os.path.splitext(source_model_name)[0] + ".CfF")
                if os.path.isfile(alt_model):
                    source_model = alt_model
            coast_model_name = f"{isl.id}.CfF"
            shutil.copy2(source_model, os.path.join(model_dir, coast_model_name))
            shutil.copy2(os.path.join(base_dgl, f"{isl.coast_template}.dlm"), dlm_path)
            shutil.copy2(os.path.join(base_dgl, f"{isl.coast_template}.dlt"), dlt_path)
        else:
            _generate_island_dlm_dlt(isl, dlm_path, dlt_path, base_dgl)

        # 4. Описание 3D-острова DESC/<id>.def (нативный причал/форт шаблона + привязка к модели острова)
        _generate_island_def(isl, base_desc, desc_dir, coast_model_name=coast_model_name)

    # Обновляем названия 4 новых фракций в TEXTS/RUSSIAN/INI/interface.ini
    _update_faction_texts_and_graphics(target_game_dir)


def _generate_island_dlm_dlt(isl: IslandSpec, dlm_path: str, dlt_path: str, base_dgl: str) -> None:
    """Резервный генератор карты глубин .dlm (256x256) в нативном диапазоне Storm 1.0 (0..30)."""
    ref_dlt = os.path.join(base_dgl, "Highrock.dlt")
    if not os.path.exists(dlt_path) and os.path.exists(ref_dlt):
        shutil.copy2(ref_dlt, dlt_path)

    yy, xx = np.mgrid[0:256, 0:256].astype(np.float32)
    dx = (xx - 128.0) / 38.0
    dy = (yy - 124.0) / 38.0
    ang = np.arctan2(dy, dx)
    dist = np.sqrt(dx * dx + dy * dy)
    r_mod = 1.0 + 0.14 * np.sin(3 * ang + isl.seed * 0.7) + 0.08 * np.cos(5 * ang + isl.seed * 1.3)
    bay = np.exp(-((dx / 0.35) ** 2 + ((dy - 0.78) / 0.45) ** 2)) * 0.75
    h = np.clip((r_mod - dist - bay) * 24.0, 0, 28).astype(np.uint8)
    open(dlm_path, "wb").write(h.tobytes())


def _generate_island_def(
    isl: IslandSpec, base_desc: str, desc_dir: str, coast_model_name: str | None = None
) -> None:
    """Создает описание береговой модели, форта и пристани острова."""
    if isl.coast_template:
        # Берём родной .def именно от coast_template — координаты причала, форта и батарей совпадают 1-в-1!
        tmpl_path = os.path.join(base_desc, f"{isl.coast_template}.def")
        data = bytearray(open(tmpl_path, "rb").read())
        model_fn = (coast_model_name or f"{isl.id}.CfF").encode("cp1251")[:255].ljust(256, b"\x00")
        data[16 : 16 + 256] = model_fn
        # На Highrock / GR_Birse ставим наш проверенный фирменный 3D-форт державы в слот [24]
        if isl.coast_template.lower() == "highrock" and isl.fort_guns > 0:
            fort_style = isl.arch_style if isl.arch_style in ("synd", "leag", "arma", "mist") else "mist"
            fort_cff = f"GR_Fort_{fort_style}.cff".encode("cp1251")[:255].ljust(256, b"\x00")
            slot24_off = 4 + 24 * 296 + 12
            if slot24_off + 256 <= len(data):
                data[slot24_off : slot24_off + 256] = fort_cff
        open(os.path.join(desc_dir, f"{isl.id}.def"), "wb").write(data)
        return

    # Фолбэк для сгенерированных островов без шаблона
    tmpl_name = "Highrock.def" if isl.fort_guns > 0 else "Aliando2.def"
    data = bytearray(open(os.path.join(base_desc, tmpl_name), "rb").read())
    cff_name = f"{isl.id}.cff".encode("cp1251")[:255].ljust(256, b"\x00")
    data[16 : 16 + 256] = cff_name
    if isl.fort_guns > 0:
        fort_style = isl.arch_style if isl.arch_style in ("synd", "leag", "arma", "mist") else "mist"
        fort_cff = f"GR_Fort_{fort_style}.cff".encode("cp1251")[:255].ljust(256, b"\x00")
        slot24_off = 4 + 24 * 296 + 12
        if slot24_off + 256 <= len(data):
            data[slot24_off : slot24_off + 256] = fort_cff
        _locate_harbor_in_generated_bay(data)
    open(os.path.join(desc_dir, f"{isl.id}.def"), "wb").write(data)


def _locate_harbor_in_generated_bay(data: bytearray) -> None:
    records = range(4, len(data), 296)
    dock = next(offset for offset in records if struct.unpack_from("<I", data, offset + 4)[0] == 210)
    dock_x, _, dock_z = struct.unpack_from("<3f", data, dock + 268)
    # The generated terrain opens to the sea along positive Z.
    shift_x = -dock_x
    shift_z = 22.0 - dock_z
    for offset in records:
        role, subtype = struct.unpack_from("<2I", data, offset + 4)
        if role in (203, 204, 210) or (role, subtype) == (200, 223):
            x, y, z = struct.unpack_from("<3f", data, offset + 268)
            struct.pack_into("<3f", data, offset + 268, x + shift_x, y, z + shift_z)


def _update_faction_texts_and_graphics(target_game_dir: str) -> None:
    """Обновляет названия 4 новых сил в interface.ini, гербы gerb0..3.tga, флаги и паруса с эмблемами!"""
    # 1. Тексты наций в interface.ini
    iface = os.path.join(target_game_dir, "RESOURCE", "TEXTS", "RUSSIAN", "INI", "interface.ini")
    if os.path.exists(iface):
        txt = open(iface, "rb").read().decode("cp1251", "replace")
        replacements = [
            ("Англия", "Золотой Синдикат"),
            ("Англичане", "Синдикат"),
            ("английский", "синдикатский"),
            ("Английский", "Синдикатский"),
            ("Франция", "Лига Маяков"),
            ("Французы", "Лига Маяков"),
            ("французский", "лиговский"),
            ("Французский", "Лиговский"),
            ("Испания", "Железная Армада"),
            ("Испанцы", "Армада"),
            ("испанский", "армадный"),
            ("Испанский", "Армадный"),
            ("Пираты", "Братство Туманов"),
            ("пиратский", "вольный"),
            ("Пиратский", "Вольный"),
        ]
        # Меняем только значения после '=' (чтобы не сломать ключи!)
        out_lines = []
        for ln in txt.splitlines():
            if "=" in ln:
                k, v = ln.split("=", 1)
                for old, new in replacements:
                    v = v.replace(old, new)
                out_lines.append(f"{k}={v}")
            else:
                out_lines.append(ln)
        open(iface, "wb").write(("\r\n".join(out_lines) + "\r\n").encode("cp1251", "replace"))

    # 2. Новые гербы на глобальной карте (gerb0..3.tga: 42x38 16bpp) + 3D-флаги + паруса с эмблемами!
    from tex_procedural import make_banner_tex
    map_dir = os.path.join(target_game_dir, "RESOURCE", "IMAGES", "MAP")
    tex_dir = os.path.join(target_game_dir, "RESOURCE", "TEXTURES")

    flag_map = {
        0: ("flag-england.tf", "flag-left-engl.tf", "flag-right-engl.tf", "Pr_Anglya.tf", "Pr_Anglya_dirk.tf", "Flag_Engl01.tf"),
        1: ("flag-pirat.tf", "flag-left-pirat.tf", "flag-right-pirat.tf", "pr_pirat_prost.tf", "pr_pirat_prost_dirk.tf", "PIRATES_FLAG.tf"),
        2: ("flag-france.tf", "flag-left-fran.tf", "flag-right-fran.tf", "Pr_FRanc.tf", "Pr_FRanc_dirk.tf", "Flag_Fral01.tf"),
        3: ("flag-spain.tf", "flag-left-span.tf", "flag-right-span.tf", "Pr_Ispanya.tf", "Pr_Ispanya_dirk.tf", "Flag_Spa01.tf"),
    }

    for slot, fac in FACTIONS.items():
        banner = make_banner_tex(256, fac.primary_rgb, fac.accent_rgb, fac.emblem)
        # Герб на карте (42x38, скругленный щит на прозрачном фоне)
        gerb = banner.resize((42, 38), Image.Resampling.LANCZOS).convert("RGBA")
        # Маска щита
        mask = Image.new("L", (42, 38), 0)
        md = ImageDraw.Draw(mask)
        md.polygon([(4, 2), (37, 2), (37, 22), (21, 36), (4, 22)], fill=255)
        gerb_arr = np.asarray(gerb, dtype=np.uint8).copy()
        gerb_arr[:, :, 3] = np.asarray(mask, dtype=np.uint8)
        open(os.path.join(map_dir, f"gerb{slot}.tga"), "wb").write(encode_tga_16(Image.fromarray(gerb_arr, "RGBA")))

        # Флаги и эмблемные паруса в TEXTURES/
        f_main, f_l, f_r, s_main, s_dirk, f_town = flag_map[slot]
        fl_img = banner.resize((128, 64), Image.Resampling.LANCZOS)
        for fn in (f_main, f_l, f_r, f_town):
            p = os.path.join(tex_dir, fn)
            if os.path.exists(p):
                write_tf(p, fl_img, has_alpha=False)

        # Парус с новой эмблемой фракции (на светлой/темной парусине)
        sail_bg = (228, 220, 200) if slot != 1 else (48, 46, 52)
        sail = Image.new("RGB", (256, 256), sail_bg)
        sdr = ImageDraw.Draw(sail)
        # Швы парусины
        for sy in range(32, 256, 32):
            sdr.line([(0, sy), (256, sy)], fill=(sail_bg[0] - 24, sail_bg[1] - 22, sail_bg[2] - 20), width=2)
        emb = banner.resize((136, 136), Image.Resampling.LANCZOS)
        sail.paste(emb, (60, 60))
        write_tf(os.path.join(tex_dir, s_main), sail, has_alpha=False)
        # Простреленный парус (dirk)
        sail_d = sail.convert("RGBA")
        dd = ImageDraw.Draw(sail_d)
        for hx, hy, hr in ((52, 74, 18), (195, 118, 22), (112, 202, 20), (168, 52, 14)):
            dd.ellipse([hx - hr, hy - hr, hx + hr, hy + hr], fill=(0, 0, 0, 0))
        write_tf(os.path.join(tex_dir, s_dirk), sail_d, has_alpha=True)


def build_full_map_system(base_game_dir: str, target_game_dir: str, map_w: int = 1800, map_h: int = 1350) -> dict:
    patched = patch_map_dll_expanded(base_game_dir, target_game_dir, map_w=map_w)
    render_world_map(target_game_dir, map_w=map_w, map_h=map_h)
    build_islands_and_world_data(base_game_dir, target_game_dir, map_w=map_w, map_h=map_h)
    return {"map_size": f"{map_w}x{map_h}", "patched_map_dll": patched, "islands": len(ISLANDS)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", nargs="?", default=os.path.join(ROOT_DIR, "Evidence", "qa-poc", "Game"))
    parser.add_argument("--base", default=os.path.join(os.path.dirname(ROOT_DIR), "Game"))
    size = parser.add_mutually_exclusive_group()
    for width in (1200, 1440, 2400):
        size.add_argument(f"--{width}", dest="width", action="store_const", const=width)
    parser.set_defaults(width=1200)
    args = parser.parse_args()
    res = build_full_map_system(args.base, args.target, map_w=args.width, map_h=args.width * 3 // 4)
    print("MAP SYSTEM BUILT:", res)
