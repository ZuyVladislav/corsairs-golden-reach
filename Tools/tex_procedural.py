"""Процедурный генератор качественных 3D-текстур (.tf) для новых городов, интерьеров, островов и персонажей."""
from __future__ import annotations

import os
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from tf_codec import write_tf


def _noise(h: int, w: int, seed: int, scale: float = 1.0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    gh = max(4, int(h // max(1, scale)))
    gw = max(4, int(w // max(1, scale)))
    small = rng.random((gh, gw), dtype=np.float32)
    img = Image.fromarray((small * 255).astype(np.uint8), "L").resize((w, h), Image.Resampling.BICUBIC)
    return np.asarray(img, dtype=np.float32) / 255.0


def make_stone_wall(size: int = 256, base_rgb=(138, 128, 112), mortar_rgb=(74, 68, 58), seed: int = 10) -> Image.Image:
    h = w = size
    n1 = _noise(h, w, seed, 8)
    n2 = _noise(h, w, seed + 1, 2)
    arr = np.zeros((h, w, 3), dtype=np.float32)
    rows = 8
    row_h = h // rows
    rng = np.random.default_rng(seed + 99)
    for r in range(rows):
        y0, y1 = r * row_h, (r + 1) * row_h
        cols = 4
        col_w = w // cols
        shift = (col_w // 2) if (r % 2 == 1) else 0
        for c in range(-1, cols + 1):
            x0 = max(0, c * col_w + shift)
            x1 = min(w, (c + 1) * col_w + shift)
            if x1 <= x0:
                continue
            tone = rng.uniform(0.84, 1.15)
            for ch in range(3):
                arr[y0:y1, x0:x1, ch] = base_rgb[ch] * tone
            # Швы раствора + фаска
            arr[y0:min(y0 + 3, y1), x0:x1, :] = mortar_rgb
            arr[y0:y1, x0:min(x0 + 3, x1), :] = mortar_rgb
            if y0 + 5 < y1:
                arr[y0 + 3 : y0 + 5, x0 + 3 : x1, :] *= 1.12
            if y1 - 2 > y0 + 3:
                arr[y1 - 2 : y1, x0 + 3 : x1, :] *= 0.80
    # Добавляем шероховатость камня
    grain = (n1 * 0.6 + n2 * 0.4 - 0.5) * 34.0
    arr = np.clip(arr + grain[:, :, None], 0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGB")


def make_wood_planks(size: int = 256, base_rgb=(112, 74, 42), planks: int = 6, seed: int = 20) -> Image.Image:
    h = w = size
    n_long = _noise(h, w, seed, 16)
    n_fine = _noise(h, w, seed + 2, 2)
    # Растягиваем волокна вдоль X
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    grain = np.sin(yy * 0.55 + n_long * 9.0) * 0.5 + 0.5
    arr = np.zeros((h, w, 3), dtype=np.float32)
    ph = h // planks
    rng = np.random.default_rng(seed + 55)
    for p in range(planks):
        y0, y1 = p * ph, (p + 1) * ph if p < planks - 1 else h
        tone = rng.uniform(0.82, 1.16)
        for ch in range(3):
            arr[y0:y1, :, ch] = base_rgb[ch] * tone * (0.85 + 0.28 * grain[y0:y1, :])
        arr[y0:min(y0 + 2, y1), :, :] *= 0.35
        arr[max(y0, y1 - 2):y1, :, :] *= 0.65
        # Стык доски
        jx = int(rng.integers(24, w - 24))
        arr[y0:y1, jx:min(jx + 2, w), :] *= 0.40
    arr = np.clip(arr + (n_fine - 0.5)[:, :, None] * 18.0, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGB")


def make_marble_checker(size: int = 256, c1=(205, 196, 178), c2=(62, 76, 86), tiles: int = 4, seed: int = 30) -> Image.Image:
    h = w = size
    n1 = _noise(h, w, seed, 12)
    n2 = _noise(h, w, seed + 1, 4)
    yy, xx = np.mgrid[0:h, 0:w]
    vein = np.abs(np.sin((xx * 0.06 + yy * 0.04) + n1 * 6.0))
    vein = np.power(vein, 0.35)
    tw = w // tiles
    th = h // tiles
    arr = np.zeros((h, w, 3), dtype=np.float32)
    for ty in range(tiles):
        for tx in range(tiles):
            y0, y1 = ty * th, (ty + 1) * th
            x0, x1 = tx * tw, (tx + 1) * tw
            col = c1 if (tx + ty) % 2 == 0 else c2
            for ch in range(3):
                arr[y0:y1, x0:x1, ch] = col[ch] * (0.84 + 0.22 * vein[y0:y1, x0:x1])
            # Шов плитки
            arr[y0:y0 + 2, x0:x1, :] *= 0.55
            arr[y0:y1, x0:x0 + 2, :] *= 0.55
    arr = np.clip(arr + (n2 - 0.5)[:, :, None] * 12.0, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGB")


def make_plaster_facade(size: int = 256, base_rgb=(218, 202, 168), trim_rgb=(96, 62, 38), win_rgb=(235, 192, 108), seed: int = 40) -> Image.Image:
    """Колониальный фасад с оштукатуренной стеной, деревянным поясом и тёплыми окнами."""
    h = w = size
    n1 = _noise(h, w, seed, 10)
    n2 = _noise(h, w, seed + 3, 3)
    arr = np.zeros((h, w, 3), dtype=np.float32)
    for ch in range(3):
        arr[:, :, ch] = base_rgb[ch] * (0.88 + 0.18 * n1 + 0.08 * n2)
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    dr = ImageDraw.Draw(img)
    # Нижний каменный цоколь
    dr.rectangle([0, int(h * 0.78), w, h], fill=(108, 100, 90))
    # Горизонтальные балки фахверка/карниза
    dr.rectangle([0, 0, w, 12], fill=trim_rgb)
    dr.rectangle([0, int(h * 0.44), w, int(h * 0.49)], fill=trim_rgb)
    dr.rectangle([0, int(h * 0.75), w, int(h * 0.79)], fill=trim_rgb)
    # 2 арочных окна сверху и 2 прямоугольных снизу
    for cx in [w // 4, 3 * w // 4]:
        # Верхнее окно
        x0, y0, x1, y1 = cx - 26, 28, cx + 26, int(h * 0.39)
        dr.rectangle([x0 - 5, y0 - 5, x1 + 5, y1 + 5], fill=trim_rgb)
        dr.rectangle([x0, y0, x1, y1], fill=win_rgb)
        dr.line([cx, y0, cx, y1], fill=trim_rgb, width=4)
        dr.line([x0, (y0 + y1) // 2, x1, (y0 + y1) // 2], fill=trim_rgb, width=4)
        # Нижнее окно
        y0b, y1b = int(h * 0.53), int(h * 0.72)
        dr.rectangle([x0 - 4, y0b - 4, x1 + 4, y1b + 4], fill=trim_rgb)
        dr.rectangle([x0, y0b, x1, y1b], fill=(int(win_rgb[0] * 0.75), int(win_rgb[1] * 0.75), int(win_rgb[2] * 0.75)))
        dr.line([cx, y0b, cx, y1b], fill=trim_rgb, width=3)
    return img


def make_roof_tiles(size: int = 256, base_rgb=(156, 68, 44), seed: int = 50) -> Image.Image:
    h = w = size
    n1 = _noise(h, w, seed, 6)
    arr = np.zeros((h, w, 3), dtype=np.float32)
    rows = 10
    cols = 12
    rh = h // rows
    cw = w // cols
    rng = np.random.default_rng(seed + 7)
    for r in range(rows):
        y0, y1 = r * rh, (r + 1) * rh if r < rows - 1 else h
        for c in range(cols):
            x0, x1 = c * cw, (c + 1) * cw if c < cols - 1 else w
            tone = rng.uniform(0.82, 1.15)
            # Выпуклый профиль черепицы по X
            xs = np.linspace(-1.0, 1.0, x1 - x0)
            shade = 0.78 + 0.32 * np.cos(xs * math.pi * 0.5)
            ys = np.linspace(0.75, 1.12, y1 - y0)[:, None]
            for ch in range(3):
                arr[y0:y1, x0:x1, ch] = base_rgb[ch] * tone * shade[None, :] * ys
            arr[y1 - 2 : y1, x0:x1, :] *= 0.45
    arr = np.clip(arr + (n1 - 0.5)[:, :, None] * 18.0, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGB")


def make_stained_window(size: int = 256, glow_rgb=(245, 200, 120), frame_rgb=(54, 36, 22)) -> Image.Image:
    h = w = size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = w * 0.5, h * 0.5
    dist = np.sqrt(((xx - cx) / (w * 0.5)) ** 2 + ((yy - cy) / (h * 0.5)) ** 2)
    grad = np.clip(1.18 - dist * 0.55, 0.35, 1.15)
    arr = np.zeros((h, w, 3), dtype=np.float32)
    for ch in range(3):
        arr[:, :, ch] = glow_rgb[ch] * grad
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    dr = ImageDraw.Draw(img)
    # Внешняя рама и ромбическая раскладка витража
    dr.rectangle([0, 0, w - 1, h - 1], outline=frame_rgb, width=16)
    for step in range(-h, w + h, 36):
        dr.line([(step, 0), (step + h, h)], fill=frame_rgb, width=4)
        dr.line([(step, h), (step + h, 0)], fill=frame_rgb, width=4)
    dr.line([(w // 2, 0), (w // 2, h)], fill=frame_rgb, width=8)
    dr.line([(0, h // 2), (w, h // 2)], fill=frame_rgb, width=8)
    return img


def make_banner_tex(size: int = 256, bg_rgb=(18, 72, 78), trim_rgb=(220, 178, 72), emblem: str = "compass") -> Image.Image:
    h = w = size
    n1 = _noise(h, w, 77, 8)
    arr = np.zeros((h, w, 3), dtype=np.float32)
    for ch in range(3):
        arr[:, :, ch] = bg_rgb[ch] * (0.85 + 0.25 * n1)
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    dr = ImageDraw.Draw(img)
    dr.rectangle([10, 10, w - 11, h - 11], outline=trim_rgb, width=8)
    cx, cy = w // 2, h // 2
    if emblem == "compass":
        # 8-лучевая звезда-компас Золотого Синдиката
        pts = []
        for i in range(16):
            ang = i * math.pi / 8.0
            rad = 78 if i % 2 == 0 else 26
            pts.append((cx + math.cos(ang) * rad, cy + math.sin(ang) * rad))
        dr.polygon(pts, fill=trim_rgb)
        dr.ellipse([cx - 18, cy - 18, cx + 18, cy + 18], fill=bg_rgb, outline=trim_rgb, width=5)
    elif emblem == "lighthouse":
        dr.polygon([(cx - 26, cy + 70), (cx - 14, cy - 55), (cx + 14, cy - 55), (cx + 26, cy + 70)], fill=trim_rgb)
        dr.ellipse([cx - 20, cy - 75, cx + 20, cy - 35], fill=(255, 240, 180))
    elif emblem == "cross":
        dr.rectangle([cx - 18, cy - 75, cx + 18, cy + 75], fill=trim_rgb)
        dr.rectangle([cx - 65, cy - 18, cx + 65, cy + 18], fill=trim_rgb)
    else:
        # Штурвал Братства Туманов
        dr.ellipse([cx - 56, cy - 56, cx + 56, cy + 56], outline=trim_rgb, width=14)
        for i in range(8):
            ang = i * math.pi / 4.0
            dr.line([(cx, cy), (cx + math.cos(ang) * 78, cy + math.sin(ang) * 78)], fill=trim_rgb, width=10)
    return img


def make_cloth_hat_tex(size: int = 128, cloth_rgb=(28, 34, 48), gold_rgb=(225, 182, 72), feather_rgb=(205, 52, 48)) -> Image.Image:
    """Атлас 3D-треуголки: нижняя половина = тёмно-синий/чёрный фетр с золотым галуном по краю, верхняя левая = золото, верхняя правая = перо."""
    h = w = size
    n = _noise(h, w, 91, 4)
    arr = np.zeros((h, w, 3), dtype=np.float32)
    for ch in range(3):
        arr[:, :, ch] = cloth_rgb[ch] * (0.85 + 0.30 * n)
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    dr = ImageDraw.Draw(img)
    # Нижняя полоса — золотой галун (v in [0.0..0.15])
    dr.rectangle([0, 0, w, int(h * 0.18)], fill=gold_rgb)
    # Правый верхний квадрант (u in [0.5..1.0], v in [0.55..1.0]) — текстура пера
    for y in range(int(h * 0.55), h):
        t = (y - h * 0.55) / (h * 0.45)
        col = tuple(int(feather_rgb[k] * (0.75 + 0.35 * (1 - t)) + 30 * t) for k in range(3))
        dr.line([(w // 2, y), (w, y)], fill=tuple(min(255, c) for c in col))
    # Левый верхний квадрант — золото-латунь (для эполет и пуговиц)
    dr.rectangle([0, int(h * 0.55), w // 2, h], fill=gold_rgb)
    for y in range(int(h * 0.55), h, 6):
        dr.line([(0, y), (w // 2, y)], fill=(175, 132, 40), width=2)
    return img


def make_cobble_ground(size: int = 256, base_rgb=(132, 124, 108), seed: int = 60) -> Image.Image:
    return make_stone_wall(size=size, base_rgb=base_rgb, mortar_rgb=(76, 70, 60), seed=seed)


def make_grass_terrain(size: int = 256, base_rgb=(76, 112, 54), seed: int = 70) -> Image.Image:
    h = w = size
    n1 = _noise(h, w, seed, 12)
    n2 = _noise(h, w, seed + 5, 3)
    arr = np.zeros((h, w, 3), dtype=np.float32)
    for ch in range(3):
        arr[:, :, ch] = base_rgb[ch] * (0.76 + 0.32 * n1 + 0.16 * n2)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def generate_core_texture_pack(tex_dir: str) -> list[str]:
    """Генерирует базовый набор свежих 3D-текстур Golden Reach (gr_*.tf)."""
    os.makedirs(tex_dir, exist_ok=True)
    specs = {
        "gr_stone_warm.tf": make_stone_wall(256, (152, 138, 114), (82, 74, 62), 11),
        "gr_stone_dark.tf": make_stone_wall(256, (96, 94, 96), (48, 46, 48), 12),
        "gr_stone_white.tf": make_stone_wall(256, (206, 200, 186), (126, 122, 112), 13),
        "gr_stone_volc.tf": make_stone_wall(256, (88, 72, 68), (42, 32, 30), 14),
        "gr_wood_dark.tf": make_wood_planks(256, (94, 58, 34), 6, 21),
        "gr_wood_oak.tf": make_wood_planks(256, (132, 92, 52), 8, 22),
        "gr_wood_beam.tf": make_wood_planks(256, (66, 42, 24), 4, 23),
        "gr_marble_floor.tf": make_marble_checker(256, (210, 198, 174), (58, 74, 82), 4, 31),
        "gr_marble_gold.tf": make_marble_checker(256, (224, 214, 192), (146, 116, 68), 4, 32),
        "gr_facade_synd.tf": make_plaster_facade(256, (216, 202, 170), (34, 72, 74), (242, 206, 128), 41),
        "gr_facade_leag.tf": make_plaster_facade(256, (228, 226, 216), (48, 74, 118), (225, 214, 155), 42),
        "gr_facade_arma.tf": make_plaster_facade(256, (186, 156, 132), (108, 36, 32), (245, 176, 96), 43),
        "gr_facade_mist.tf": make_plaster_facade(256, (148, 124, 96), (62, 40, 26), (240, 184, 92), 44),
        "gr_roof_terra.tf": make_roof_tiles(256, (162, 68, 42), 51),
        "gr_roof_slate.tf": make_roof_tiles(256, (64, 78, 96), 52),
        "gr_roof_jade.tf": make_roof_tiles(256, (44, 102, 92), 53),
        "gr_roof_crimson.tf": make_roof_tiles(256, (128, 38, 36), 54),
        "gr_window_warm.tf": make_stained_window(256, (248, 204, 118), (48, 32, 20)),
        "gr_window_blue.tf": make_stained_window(256, (148, 194, 224), (38, 46, 62)),
        "gr_banner_synd.tf": make_banner_tex(256, (18, 76, 78), (228, 186, 76), "compass"),
        "gr_banner_leag.tf": make_banner_tex(256, (30, 58, 112), (235, 232, 218), "lighthouse"),
        "gr_banner_arma.tf": make_banner_tex(256, (116, 24, 26), (226, 184, 78), "cross"),
        "gr_banner_mist.tf": make_banner_tex(256, (34, 34, 40), (212, 64, 52), "helm"),
        "gr_hat_nicolas.tf": make_cloth_hat_tex(128, (24, 38, 56), (232, 188, 76), (214, 54, 48)),
        "gr_hat_synd.tf": make_cloth_hat_tex(128, (18, 66, 68), (236, 196, 82), (240, 236, 224)),
        "gr_hat_leag.tf": make_cloth_hat_tex(128, (28, 52, 98), (224, 224, 232), (82, 168, 230)),
        "gr_hat_arma.tf": make_cloth_hat_tex(128, (88, 22, 24), (228, 182, 68), (242, 198, 72)),
        "gr_hat_mist.tf": make_cloth_hat_tex(128, (32, 30, 34), (192, 146, 68), (198, 46, 46)),
        "gr_cobble.tf": make_cobble_ground(256, (142, 134, 118), 61),
        "gr_grass.tf": make_grass_terrain(256, (72, 112, 54), 71),
        "gr_sand.tf": make_grass_terrain(256, (208, 188, 136), 72),
        "gr_rock.tf": make_stone_wall(256, (94, 88, 82), (62, 58, 54), 73),
        "gr_water_fnt.tf": make_stained_window(128, (86, 168, 196), (52, 118, 146)),
        "gr_gold_metal.tf": make_marble_checker(128, (226, 186, 76), (186, 144, 48), 2, 81),
        "gr_sea_port.tf": make_grass_terrain(256, (34, 92, 116), 82),
        "gr_foliage.tf": make_grass_terrain(128, (46, 98, 42), 83),
        "gr_iron_dark.tf": make_stone_wall(128, (54, 56, 62), (32, 34, 38), 84),
        "gr_tent_gold.tf": make_marble_checker(128, (218, 196, 146), (166, 48, 42), 4, 85),
        "gr_tent_blue.tf": make_marble_checker(128, (226, 224, 212), (38, 72, 128), 4, 86),
        "gr_carpet_royal.tf": make_banner_tex(256, (118, 28, 34), (222, 178, 74), "compass"),
        "gr_ruins_char.tf": make_stone_wall(256, (66, 60, 56), (28, 24, 22), 87),
        "gr_cave_rock.tf": make_stone_wall(256, (76, 84, 92), (34, 40, 48), 88),
        "gr_cave_glow.tf": make_stained_window(128, (96, 216, 212), (34, 92, 98)),
        "gr_brick_warm.tf": make_stone_wall(256, (148, 86, 64), (82, 68, 56), 89),
        "gr_volcano_lava.tf": make_grass_terrain(128, (186, 68, 28), 90),
    }
    written = []
    for fname, im in specs.items():
        write_tf(os.path.join(tex_dir, fname), im, has_alpha=False)
        written.append(fname)
    return written


if __name__ == "__main__":
    import sys
    target_dir = sys.argv[1] if len(sys.argv) > 1 else r"C:\Users\vlado\Desktop\Корсары\GoldenReach\Game"
    tex_out = os.path.join(target_dir, "RESOURCE", "TEXTURES") if os.path.isdir(os.path.join(target_dir, "RESOURCE")) else target_dir
    files = generate_core_texture_pack(tex_out)
    print(f"[TEX] Generated {len(files)} procedural 3D textures in {tex_out}")
