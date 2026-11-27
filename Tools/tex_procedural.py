"""Генератор высокодетализированных 512x512 3D-текстур (.tf) для «Корсары: Золотой Предел».

Использует 5 живописных бесшовных AI-мастер-текстур (брусчатка, колониальный фасад с арочными
окнами и ставнями, крепостная каменная кладка, средиземноморская черепица, состаренные дубовые
доски) с тороидальной бесшовной сшивкой и цветовой адаптацией под 4 новые державы.
Никакой «квадратной пиксельной сетки» — богатый ручной RPG-рельеф!
"""
from __future__ import annotations

import math
import os
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRIPT_DIR)
ASSETS_TEX = os.path.join(ROOT_DIR, "Assets", "textures")
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from tf_codec import write_tf


def _noise(h: int, w: int, seed: int, scale: int = 8) -> np.ndarray:
    rng = np.random.default_rng(seed)
    gh = max(2, h // scale)
    gw = max(2, w // scale)
    grid = rng.uniform(0.0, 1.0, (gh, gw)).astype(np.float32)
    im = Image.fromarray((grid * 255).astype(np.uint8), "L").resize((w, h), Image.Resampling.BICUBIC)
    return np.asarray(im, dtype=np.float32) / 255.0


def _make_seamless_toroidal(im: Image.Image, blend_frac: float = 0.14, tile_y: bool = True) -> Image.Image:
    """Мягко сшивает противоположные края текстуры, убирая видимые швы на стыках тайлов."""
    arr = np.asarray(im.convert("RGB"), dtype=np.float32)
    h, w, _ = arr.shape
    # Сшивка по X (лево-право)
    bx = max(8, int(w * blend_frac))
    out = arr.copy()
    alpha_x = np.linspace(0.0, 1.0, bx, dtype=np.float32)[None, :, None]
    left_src = arr[:, :bx, :]
    right_src = arr[:, w - bx :, :]
    mid_seam = left_src * (1.0 - alpha_x) + right_src * alpha_x
    # Плавно вливаем края к среднему шву
    half = bx // 2
    t_l = np.linspace(0.5, 1.0, half, dtype=np.float32)[None, :, None]
    t_r = np.linspace(1.0, 0.5, half, dtype=np.float32)[None, :, None]
    out[:, :half, :] = arr[:, :half, :] * t_l + arr[:, w - half :, :] * (1.0 - t_l)
    out[:, w - half :, :] = arr[:, w - half :, :] * t_r + arr[:, :half, :] * (1.0 - t_r)
    if tile_y:
        by = max(8, int(h * blend_frac))
        hy = by // 2
        t_t = np.linspace(0.5, 1.0, hy, dtype=np.float32)[:, None, None]
        t_b = np.linspace(1.0, 0.5, hy, dtype=np.float32)[:, None, None]
        tmp = out.copy()
        out[:hy, :, :] = tmp[:hy, :, :] * t_t + tmp[h - hy :, :, :] * (1.0 - t_t)
        out[h - hy :, :, :] = tmp[h - hy :, :, :] * t_b + tmp[:hy, :, :] * (1.0 - t_b)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")


def _load_master(name: str, size: int = 512, tile_y: bool = True) -> Image.Image:
    p = os.path.join(ASSETS_TEX, name)
    im = Image.open(p).convert("RGB").resize((size, size), Image.Resampling.LANCZOS)
    return _make_seamless_toroidal(im, blend_frac=0.12, tile_y=tile_y)


def _tint_master(
    im: Image.Image,
    tint_rgb: tuple[int, int, int],
    strength: float = 0.35,
    contrast: float = 1.05,
    brightness: float = 1.0,
    saturation: float = 1.0,
) -> Image.Image:
    """Тонирует богатую мастер-текстуру в фирменную палитру державы с полным сохранением рельефа и фактуры."""
    arr = np.asarray(im.convert("RGB"), dtype=np.float32)
    lum = (0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]) / 255.0
    tinted = np.zeros_like(arr)
    for ch in range(3):
        tinted[:, :, ch] = np.clip(tint_rgb[ch] * (0.25 + 1.25 * lum), 0, 255)
    mixed = np.clip(arr * (1.0 - strength) + tinted * strength, 0, 255).astype(np.uint8)
    out = Image.fromarray(mixed, "RGB")
    if saturation != 1.0:
        out = ImageEnhance.Color(out).enhance(saturation)
    if contrast != 1.0:
        out = ImageEnhance.Contrast(out).enhance(contrast)
    if brightness != 1.0:
        out = ImageEnhance.Brightness(out).enhance(brightness)
    return out


def _tint_facade_preserve_warm_windows(
    im: Image.Image,
    wall_tint: tuple[int, int, int],
    strength: float = 0.32,
    brightness: float = 1.0,
) -> Image.Image:
    """Тонирует штукатурку и камень фасада, сохраняя тёплый золотой свет в окнах и дерево ставен."""
    arr = np.asarray(im.convert("RGB"), dtype=np.float32)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
    # Не перекрашиваем тёплое жёлтое свечение свечей и очень тёмные ставни/решётки
    is_glow = (r > 180) & (g > 130) & (b < 110)
    is_dark = lum < 0.24
    mask = np.where(is_glow | is_dark, 0.04, strength).astype(np.float32)
    tinted = np.zeros_like(arr)
    for ch in range(3):
        tinted[:, :, ch] = np.clip(wall_tint[ch] * (0.30 + 1.15 * lum), 0, 255)
    out = np.clip((arr * (1.0 - mask[:, :, None]) + tinted * mask[:, :, None]) * brightness, 0, 255).astype(np.uint8)
    return ImageEnhance.Contrast(Image.fromarray(out, "RGB")).enhance(1.06)


def make_organic_terrain(size: int, c1: tuple[int, int, int], c2: tuple[int, int, int], seed: int) -> Image.Image:
    """Плавная органическая текстура травы, песка, воды или листвы без единого жёсткого квадрата."""
    n1 = _noise(size, size, seed, 24)
    n2 = _noise(size, size, seed + 13, 8)
    n3 = _noise(size, size, seed + 29, 3)
    mix = np.clip(0.55 * n1 + 0.30 * n2 + 0.15 * n3, 0.0, 1.0)
    arr = np.zeros((size, size, 3), dtype=np.float32)
    for ch in range(3):
        arr[:, :, ch] = c1[ch] * (1.0 - mix) + c2[ch] * mix
    return _make_seamless_toroidal(Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB"), 0.16)


def make_water_ripple(size: int, deep_rgb: tuple[int, int, int], bright_rgb: tuple[int, int, int], seed: int) -> Image.Image:
    """Живая переливающаяся морская вода или вода фонтана с мягкими волнами и бликами."""
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / float(size)
    n1 = _noise(size, size, seed, 16)
    n2 = _noise(size, size, seed + 7, 6)
    wave = 0.5 + 0.5 * np.sin((xx * 6.0 + n1 * 2.2) * math.pi * 2.0) * np.cos((yy * 4.0 + n2 * 1.8) * math.pi * 2.0)
    caustic = np.clip((wave * 0.65 + n2 * 0.35) ** 1.4, 0.0, 1.0)
    arr = np.zeros((size, size, 3), dtype=np.float32)
    for ch in range(3):
        arr[:, :, ch] = deep_rgb[ch] * (1.0 - caustic) + bright_rgb[ch] * caustic
    return _make_seamless_toroidal(Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB"), 0.15)


def make_marble_floor(size: int, c1: tuple[int, int, int], c2: tuple[int, int, int], seed: int) -> Image.Image:
    """Благородный мраморный пол с мягкими природными прожилками (для интерьеров и резиденций)."""
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / float(size)
    n1 = _noise(size, size, seed, 20)
    n2 = _noise(size, size, seed + 11, 6)
    vein = np.abs(np.sin((xx * 3.0 + yy * 2.0 + n1 * 1.8 + n2 * 0.6) * math.pi))
    vein = np.clip(vein ** 0.45, 0.0, 1.0)
    tile = ((np.floor(xx * 4) + np.floor(yy * 4)) % 2).astype(np.float32)
    arr = np.zeros((size, size, 3), dtype=np.float32)
    for ch in range(3):
        base = c1[ch] * (1.0 - tile * 0.38) + c2[ch] * (tile * 0.38)
        arr[:, :, ch] = base * (0.72 + 0.32 * vein)
    return _make_seamless_toroidal(Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB"), 0.08)


def make_stained_window(size: int, glow_rgb=(245, 198, 108), frame_rgb=(44, 34, 26)) -> Image.Image:
    """Арочный витраж с мягким ромбовидным переплётом и тёплым светом."""
    im = Image.new("RGB", (size, size), glow_rgb)
    n = _noise(size, size, 91, 10)
    arr = np.asarray(im, dtype=np.float32)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / float(size)
    rad = np.sqrt((xx - 0.5) ** 2 + (yy - 0.5) ** 2)
    arr = np.clip(arr * (1.12 - rad[:, :, None] * 0.55) * (0.88 + 0.24 * n[:, :, None]), 0, 255).astype(np.uint8)
    im = Image.fromarray(arr, "RGB")
    dr = ImageDraw.Draw(im)
    step = size // 6
    for k in range(-size, size * 2, step):
        dr.line([(k, 0), (k + size, size)], fill=frame_rgb, width=max(2, size // 64))
        dr.line([(k, size), (k + size, 0)], fill=frame_rgb, width=max(2, size // 64))
    dr.rectangle([0, 0, size - 1, size - 1], outline=frame_rgb, width=max(6, size // 28))
    return im


def make_banner_tex(size: int, bg_rgb: tuple[int, int, int], acc_rgb: tuple[int, int, int], emblem: str) -> Image.Image:
    """Тканый флаг / штандарт 4 новых держав с мягкой текстурой ткани и эмблемой."""
    im = make_organic_terrain(size, bg_rgb, (max(0, bg_rgb[0] - 18), max(0, bg_rgb[1] - 18), max(0, bg_rgb[2] - 18)), seed=120)
    dr = ImageDraw.Draw(im)
    m = max(6, size // 24)
    dr.rectangle([m, m, size - m, size - m], outline=acc_rgb, width=max(3, size // 48))
    cx, cy = size // 2, size // 2
    r = int(size * 0.28)
    if emblem == "compass":
        for k in range(8):
            ang = k * math.pi / 4.0
            rl = r * (1.05 if k % 2 == 0 else 0.58)
            ang_l = ang - 0.22
            ang_r = ang + 0.22
            pts = [
                (cx, cy),
                (cx + math.cos(ang_l) * r * 0.24, cy + math.sin(ang_l) * r * 0.24),
                (cx + math.cos(ang) * rl, cy + math.sin(ang) * rl),
                (cx + math.cos(ang_r) * r * 0.24, cy + math.sin(ang_r) * r * 0.24),
            ]
            dr.polygon(pts, fill=acc_rgb)
    elif emblem == "lighthouse":
        dr.polygon([(cx - r // 3, cy + r), (cx + r // 3, cy + r), (cx + r // 5, cy - r // 2), (cx - r // 5, cy - r // 2)], fill=acc_rgb)
        dr.ellipse([cx - r // 4, cy - r, cx + r // 4, cy - r // 2], fill=(252, 232, 140))
        for ang in (-0.35, 0.0, 0.35, math.pi - 0.35, math.pi, math.pi + 0.35):
            dr.line([(cx, cy - int(r * 0.75)), (cx + math.cos(ang) * r * 1.15, cy - int(r * 0.75) + math.sin(ang) * r * 0.55)], fill=(252, 232, 140), width=max(2, size // 64))
    elif emblem == "cross":
        w = max(8, r // 3)
        dr.polygon([(cx - w, cy - r), (cx + w, cy - r), (cx + w // 2, cy), (cx - w // 2, cy)], fill=acc_rgb)
        dr.polygon([(cx - w, cy + r), (cx + w, cy + r), (cx + w // 2, cy), (cx - w // 2, cy)], fill=acc_rgb)
        dr.polygon([(cx - r, cy - w), (cx - r, cy + w), (cx, cy + w // 2), (cx, cy - w // 2)], fill=acc_rgb)
        dr.polygon([(cx + r, cy - w), (cx + r, cy + w), (cx, cy + w // 2), (cx, cy - w // 2)], fill=acc_rgb)
    else:  # helm
        dr.ellipse([cx - r, cy - r, cx + r, cy + r], outline=acc_rgb, width=max(4, size // 32))
        dr.ellipse([cx - r // 3, cy - r // 3, cx + r // 3, cy + r // 3], outline=acc_rgb, width=max(3, size // 42))
        for k in range(8):
            ang = k * math.pi / 4.0
            dr.line([(cx, cy), (cx + math.cos(ang) * r * 1.24, cy + math.sin(ang) * r * 1.24)], fill=acc_rgb, width=max(3, size // 44))
    return im


def make_cloth_hat_tex(size: int, base_rgb: tuple[int, int, int], trim_rgb: tuple[int, int, int], plume_rgb: tuple[int, int, int]) -> Image.Image:
    """Атлас ткани шляпы, золотого галуна и пера для 3D-персонажей."""
    im = Image.new("RGB", (size, size), base_rgb)
    n = _noise(size, size, 150, 6)
    arr = np.asarray(im, dtype=np.float32)
    arr = np.clip(arr * (0.84 + 0.30 * n[:, :, None]), 0, 255).astype(np.uint8)
    im = Image.fromarray(arr, "RGB")
    dr = ImageDraw.Draw(im)
    # Нижняя левая четверть = золото/галун, нижняя правая = перо/плюмаж
    dr.rectangle([0, size // 2, size // 2, size], fill=trim_rgb)
    dr.rectangle([size // 2, size // 2, size, size], fill=plume_rgb)
    return im


def make_striped_tent(size: int, c1: tuple[int, int, int], c2: tuple[int, int, int]) -> Image.Image:
    """Мягкая полосатая парусина для рыночных шатров."""
    n = _noise(size, size, 177, 8)
    arr = np.zeros((size, size, 3), dtype=np.float32)
    stripe = (np.arange(size) // max(1, size // 8)) % 2
    for ch in range(3):
        row = np.where(stripe == 0, c1[ch], c2[ch]).astype(np.float32)
        arr[:, :, ch] = row[None, :] * (0.82 + 0.30 * n)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def generate_core_texture_pack(tex_dir: str) -> list[str]:
    """Генерирует все 45 3D-текстур Golden Reach (1024x1024 для архитектуры/брусчатки/фасадов/дерева и 512px для деталей!)."""
    os.makedirs(tex_dir, exist_ok=True)

    m_cobble = _load_master("master_cobble.jpg", 1024, tile_y=True)
    # В Sea Dogs V=0 — верх текстуры, а в bmesh боксов V растёт вверх, поэтому переворачиваем фасад арками вверх!
    m_facade = _load_master("master_facade.jpg", 1024, tile_y=False).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    m_stone  = _load_master("master_stone.jpg",  1024, tile_y=True)
    m_roof   = _load_master("master_roof.jpg",   1024, tile_y=True)
    m_wood   = _load_master("master_wood.jpg",   1024, tile_y=True)

    # Если есть новая HD-текстура моря — используем её для портовой воды и фонтанов (512x512)
    sea_master_p = os.path.join(ASSETS_TEX, "master_hd_sea.jpg")
    m_sea = _load_master("master_hd_sea.jpg", 512, tile_y=True) if os.path.isfile(sea_master_p) else None

    specs = {
        # Брусчатка и мощение улиц (1024x1024 живые камни со мхом!)
        "gr_cobble.tf":      _tint_master(m_cobble, (186, 172, 146), 0.14, contrast=1.08),
        "gr_stone_white.tf": _tint_master(m_stone,  (228, 224, 212), 0.36, brightness=1.12),
        "gr_stone_warm.tf":  _tint_master(m_stone,  (204, 180, 142), 0.24, contrast=1.08),
        "gr_stone_dark.tf":  _tint_master(m_stone,  (96, 98, 108),   0.52, brightness=0.84),
        "gr_stone_volc.tf":  _tint_master(m_stone,  (88, 66, 62),    0.58, brightness=0.78, contrast=1.16),
        "gr_rock.tf":        _tint_master(m_stone,  (118, 110, 100), 0.35, brightness=0.90),
        "gr_cave_rock.tf":   _tint_master(m_stone,  (74, 92, 104),   0.56, brightness=0.80),
        "gr_ruins_char.tf":  _tint_master(m_stone,  (68, 56, 52),    0.66, brightness=0.68),
        "gr_brick_warm.tf":  _tint_master(m_stone,  (168, 96, 72),   0.46),

        # Дерево (1024x1024 состаренный дуб с гвоздями и сучками!)
        "gr_wood_oak.tf":    _tint_master(m_wood,   (164, 118, 72),  0.22, brightness=1.10),
        "gr_wood_dark.tf":   _tint_master(m_wood,   (98, 66, 44),    0.34, brightness=0.88),
        "gr_wood_beam.tf":   _tint_master(m_wood,   (74, 48, 32),    0.45, brightness=0.78),

        # Фасады 4 держав (1024x1024 арочные окна, ставни, ковка и штукатурка!)
        "gr_facade_synd.tf": _tint_facade_preserve_warm_windows(m_facade, (226, 206, 166), 0.16, 1.04),
        "gr_facade_leag.tf": _tint_facade_preserve_warm_windows(m_facade, (218, 226, 236), 0.34, 1.08),
        "gr_facade_arma.tf": _tint_facade_preserve_warm_windows(m_facade, (186, 134, 118), 0.38, 0.96),
        "gr_facade_mist.tf": _tint_facade_preserve_warm_windows(m_facade, (152, 136, 118), 0.42, 0.90),

        # Крыши 4 держав (1024x1024 волнистая средиземноморская черепица!)
        "gr_roof_terra.tf":  _tint_master(m_roof,   (186, 86, 52),   0.18, contrast=1.10),
        "gr_roof_jade.tf":   _tint_master(m_roof,   (48, 128, 114),  0.62, contrast=1.12),
        "gr_roof_slate.tf":  _tint_master(m_roof,   (66, 88, 116),   0.64, contrast=1.10),
        "gr_roof_crimson.tf":_tint_master(m_roof,   (152, 46, 42),   0.56, contrast=1.12),

        # Интерьерный мрамор, металл, окна, органика и вода (512x512!)
        "gr_marble_floor.tf":make_marble_floor(512, (216, 206, 186), (76, 92, 102), 31),
        "gr_marble_gold.tf": make_marble_floor(512, (228, 216, 190), (156, 126, 74), 32),
        "gr_window_warm.tf": make_stained_window(512, (248, 202, 116), (48, 34, 22)),
        "gr_window_blue.tf": make_stained_window(512, (142, 192, 226), (34, 42, 58)),
        "gr_water_fnt.tf":   _tint_master(m_sea, (80, 195, 225), 0.30, brightness=1.18) if m_sea else make_water_ripple(512, (34, 118, 148), (124, 214, 232), 77),
        "gr_sea_port.tf":    _tint_master(m_sea, (38, 126, 152), 0.18, brightness=1.06) if m_sea else make_water_ripple(512, (24, 78, 104),  (68, 148, 168), 82),
        "gr_grass.tf":       make_organic_terrain(512, (58, 98, 44), (92, 134, 62), 71),
        "gr_sand.tf":        make_organic_terrain(512, (210, 190, 140), (178, 154, 108), 72),
        "gr_foliage.tf":     make_organic_terrain(512, (34, 84, 34), (76, 136, 50), 83),
        "gr_gold_metal.tf":  make_organic_terrain(256, (232, 190, 78), (168, 126, 42), 81),
        "gr_iron_dark.tf":   make_organic_terrain(256, (54, 58, 64), (28, 32, 36), 84),
        "gr_cave_glow.tf":   make_water_ripple(256, (36, 112, 118), (118, 238, 230), 88),
        "gr_volcano_lava.tf":make_water_ripple(256, (148, 36, 18), (242, 126, 36), 90),
        "gr_tent_gold.tf":   make_striped_tent(512, (226, 204, 154), (156, 46, 40)),
        "gr_tent_blue.tf":   make_striped_tent(512, (230, 228, 218), (38, 72, 128)),
        "gr_carpet_royal.tf":make_banner_tex(512, (118, 26, 32), (226, 182, 76), "compass"),

        # Штандарты и атласы 3D-шляп 4 держав (512x512 / 256x256)
        "gr_banner_synd.tf": make_banner_tex(512, (18, 76, 78), (228, 186, 76), "compass"),
        "gr_banner_leag.tf": make_banner_tex(512, (30, 58, 112), (235, 232, 218), "lighthouse"),
        "gr_banner_arma.tf": make_banner_tex(512, (116, 24, 26), (226, 184, 78), "cross"),
        "gr_banner_mist.tf": make_banner_tex(512, (34, 34, 40), (212, 64, 52), "helm"),
        "gr_hat_nicolas.tf": make_cloth_hat_tex(256, (24, 38, 56), (232, 188, 76), (214, 54, 48)),
        "gr_hat_synd.tf":    make_cloth_hat_tex(256, (18, 66, 68), (236, 196, 82), (240, 236, 224)),
        "gr_hat_leag.tf":    make_cloth_hat_tex(256, (28, 52, 98), (224, 224, 232), (82, 168, 230)),
        "gr_hat_arma.tf":    make_cloth_hat_tex(256, (88, 22, 24), (228, 182, 68), (242, 198, 72)),
        "gr_hat_mist.tf":    make_cloth_hat_tex(256, (32, 30, 34), (192, 146, 68), (198, 46, 46)),
    }
    written = []
    for fname, im in specs.items():
        write_tf(os.path.join(tex_dir, fname), im, has_alpha=False)
        written.append(fname)
    return written


if __name__ == "__main__":
    target_dir = sys.argv[1] if len(sys.argv) > 1 else r"C:\Users\vlado\Desktop\Корсары\GoldenReach\Game"
    tex_out = os.path.join(target_dir, "RESOURCE", "TEXTURES") if os.path.isdir(os.path.join(target_dir, "RESOURCE")) else target_dir
    files = generate_core_texture_pack(tex_out)
    print(f"[TEX-HD] Generated {len(files)} high-res 512px painterly 3D textures in {tex_out}")
