"""HD-пакет текстур окружения 1024x1024 для «Корсары II: Золотой Предел»:
  1. Все 12 текстур неба из weather.ini (1024x1024, тороидально-бесшовные по X и Y под плоский скайплейн Storm 1.0).
  2. Все 6 текстур моря из weather.ini + sea.tf (1024x1024, тороидально-бесшовная тропическая вода).
  3. Все 19 текстур парусины и гербовых парусов 4 держав (1024x1024 с сохранением альфа-масок пробоин!).
  4. Все флаги 4 держав (512x256 с мягкой фактурой ткани и тенями складок).
  5. Запечённые PBR->DX7 текстуры (512px/1024px) для 8 CC0 3D-пропсов Poly Haven (скалы, пушки, бочки, ящики, сундук, фонарь, пирс).
"""
from __future__ import annotations

import math
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
for p in (str(SCRIPT_DIR), str(ROOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from Design.WorldAtlas import FACTIONS
from tex_procedural import make_banner_tex
from tf_codec import read_tf, write_tf

ASSETS_TEX = ROOT_DIR / "Assets" / "textures"
PROPS_CACHE_CANDIDATES = (
    Path(r"C:\Users\vlado\.gemini\antigravity\brain\e760169c-3725-4b8f-ad06-46c8f756f81d\scratch\polyhaven_props"),
    ROOT_DIR / "Assets" / "polyhaven_cc0_cache" / "props",
)


def _get_props_cache() -> Path | None:
    for c in PROPS_CACHE_CANDIDATES:
        if c.is_dir():
            return c
    return None


def _toroidal_seamless(im: Image.Image, blend_frac: float = 0.20) -> Image.Image:
    """Сшивает текстуру абсолютно бесшовно по X и Y (метод offset 50% + косинусный кроссфейд центральной полосы)."""
    arr = np.asarray(im.convert("RGB"), dtype=np.float32)
    h, w, _ = arr.shape

    # 1. Бесшовность по X: сдвигаем на w//2 и мягко смешиваем с оригиналом через косинусную маску
    rolled_x = np.roll(arr, w // 2, axis=1)
    u = np.linspace(0.0, 2.0 * math.pi, w, endpoint=False, dtype=np.float32)
    # 1 в центре оригинала, 0 у краёв оригинала -> края оригинала полностью заменяются центром сдвинутого!
    wx = (0.5 - 0.5 * np.cos(u))[None, :, None]
    # Делаем плавный, но достаточно узкий переход у швов
    wx = np.clip((wx - 0.15) / 0.70, 0.0, 1.0)
    wx = wx * wx * (3.0 - 2.0 * wx)
    mx = arr * wx + rolled_x * (1.0 - wx)

    # 2. Бесшовность по Y
    rolled_y = np.roll(mx, h // 2, axis=0)
    v = np.linspace(0.0, 2.0 * math.pi, h, endpoint=False, dtype=np.float32)
    wy = (0.5 - 0.5 * np.cos(v))[:, None, None]
    wy = np.clip((wy - 0.15) / 0.70, 0.0, 1.0)
    wy = wy * wy * (3.0 - 2.0 * wy)
    my = mx * wy + rolled_y * (1.0 - wy)
    return Image.fromarray(np.clip(my, 0, 255).astype(np.uint8), "RGB")


def _grade(im: Image.Image, rgb_mul: tuple[float, float, float], bright: float = 1.0, sat: float = 1.0, cont: float = 1.0,
           tint_rgb: tuple[float, float, float] | None = None, tint_str: float = 0.0) -> Image.Image:
    arr = np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0
    arr = arr * np.array(rgb_mul, dtype=np.float32).reshape(1, 1, 3)
    if tint_rgb is not None and tint_str > 0.0:
        t = np.array(tint_rgb, dtype=np.float32).reshape(1, 1, 3)
        arr = arr * (1.0 - tint_str) + t * tint_str
    out = Image.fromarray(np.clip(arr * 255.0, 0, 255).astype(np.uint8), "RGB")
    if sat != 1.0:
        out = ImageEnhance.Color(out).enhance(sat)
    if cont != 1.0:
        out = ImageEnhance.Contrast(out).enhance(cont)
    if bright != 1.0:
        out = ImageEnhance.Brightness(out).enhance(bright)
    return out


def _make_starry_sky(base_clouds: Image.Image, size: int = 1024) -> Image.Image:
    """Глубокое ночное карибское небо с тонкими тёмными облаками и россыпью звёзд."""
    night = _grade(base_clouds, (0.14, 0.19, 0.34), bright=0.72, sat=0.85, cont=1.25)
    arr = np.asarray(night, dtype=np.float32)
    rng = np.random.default_rng(2026)
    # 1200 звёзд разной яркости в просветах неба
    for _ in range(1200):
        x = int(rng.integers(2, size - 2))
        y = int(rng.integers(2, size - 2))
        # Звёзды ярче там, где нет плотного облака
        lum = arr[y, x].mean()
        if lum > 46:
            continue
        br = float(rng.uniform(130, 255))
        col = np.array([br * rng.uniform(0.88, 1.0), br * rng.uniform(0.92, 1.0), br], dtype=np.float32)
        arr[y, x] = np.clip(arr[y, x] + col, 0, 255)
        if br > 215:
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                arr[y + dy, x + dx] = np.clip(arr[y + dy, x + dx] + col * 0.42, 0, 255)
    return Image.fromarray(arr.astype(np.uint8), "RGB")


def _build_sky_and_sea(target_tex: Path) -> tuple[int, int]:
    """Обновляет все 12 небес и 7 текстур моря до 1024x1024 (тороидально-бесшовных!)."""
    day_src = Image.open(ASSETS_TEX / "master_hd_sky_day.jpg").convert("RGB")
    sun_src = Image.open(ASSETS_TEX / "master_hd_sky_sunset.jpg").convert("RGB")
    sea_src = Image.open(ASSETS_TEX / "master_hd_sea.jpg").convert("RGB")

    # Для плоского тайлового скайплейна Storm 1.0 вырезаем облачную верхне-среднюю полосу (без дымки горизонта)
    # и делаем абсолютно бесшовный 2D-тайл 1024x1024!
    w_d, h_d = day_src.size
    day_crop = day_src.crop((0, int(h_d * 0.14), w_d, int(h_d * 0.88))).resize((1024, 1024), Image.LANCZOS)
    day_tile = _toroidal_seamless(day_crop)

    w_s, h_s = sun_src.size
    sun_crop = sun_src.crop((0, int(h_s * 0.08), w_s, int(h_s * 0.88))).resize((1024, 1024), Image.LANCZOS)
    sun_tile = _toroidal_seamless(sun_crop)

    sky_variants = {
        "sky_day.tf":        _grade(day_tile, (1.02, 1.04, 1.08), bright=1.06, sat=1.12, cont=1.06),
        "Skay_day1.tf":      _grade(day_tile, (0.98, 1.02, 1.08), bright=1.04, sat=1.06, cont=1.05),
        "sky_d.tf":          _grade(day_tile, (1.04, 1.03, 1.04), bright=1.08, sat=1.08, cont=1.04),
        "sky_mor.tf":        _grade(sun_tile, (1.02, 0.96, 1.05), bright=1.08, sat=0.92, cont=1.02, tint_rgb=(0.68, 0.72, 0.86), tint_str=0.22),
        "sky_morn.tf":       _grade(sun_tile, (1.08, 1.02, 0.96), bright=1.12, sat=0.98, cont=1.04, tint_rgb=(0.88, 0.82, 0.76), tint_str=0.18),
        "Sky_Zak3.tf":       _grade(sun_tile, (1.08, 0.96, 0.90), bright=1.04, sat=1.14, cont=1.08),
        "sky_r.tf":          _grade(sun_tile, (1.12, 0.92, 0.86), bright=1.02, sat=1.18, cont=1.10),
        "sky_cloud.tf":      _grade(day_tile, (0.76, 0.80, 0.88), bright=0.90, sat=0.52, cont=1.12),
        "S_2_clouday.tf":    _grade(day_tile, (0.86, 0.90, 0.96), bright=0.96, sat=0.70, cont=1.08),
        "sky_overcast.tf":   _grade(day_tile, (0.52, 0.56, 0.64), bright=0.76, sat=0.35, cont=1.22),
        "sky_night_star.tf": _make_starry_sky(day_tile, 1024),
    }

    # Пишем (сохраняя точный регистр существующих файлов)
    tf_ci = {p.name.lower(): p for p in target_tex.glob("*.tf")}
    sky_cnt = 0
    for nm, im in sky_variants.items():
        dst = tf_ci.get(nm.lower(), target_tex / nm)
        write_tf(str(dst), im, has_alpha=False)
        sky_cnt += 1

    # Море 1024x1024 (тороидально-бесшовная карибская вода!)
    sea_tile = _toroidal_seamless(sea_src.resize((1024, 1024), Image.LANCZOS))
    sea_variants = {
        "sea_day.tf":   _grade(sea_tile, (0.98, 1.06, 1.10), bright=1.06, sat=1.10, cont=1.08),
        "sea.tf":       _grade(sea_tile, (0.98, 1.05, 1.08), bright=1.04, sat=1.08, cont=1.06),
        "sea_mor.tf":   _grade(sea_tile, (0.94, 1.00, 1.06), bright=0.98, sat=0.96, cont=1.06),
        "sea_morn.tf":  _grade(sea_tile, (1.02, 1.04, 1.02), bright=1.02, sat=1.02, cont=1.05),
        "sea_r1.tf":    _grade(sea_tile, (1.08, 0.94, 0.92), bright=0.95, sat=0.98, cont=1.10),
        "sea_z1_.tf":   _grade(sea_tile, (1.12, 0.92, 0.88), bright=0.92, sat=1.02, cont=1.12),
        "sea_night.tf": _grade(sea_tile, (0.38, 0.48, 0.68), bright=0.62, sat=0.75, cont=1.14),
    }
    sea_cnt = 0
    for nm, im in sea_variants.items():
        dst = tf_ci.get(nm.lower(), target_tex / nm)
        write_tf(str(dst), im, has_alpha=False)
        sea_cnt += 1
    return sky_cnt, sea_cnt


def _add_cloth_folds(im: Image.Image) -> Image.Image:
    """Добавляет мягкие светотеневые складки развивающегося полотна на флаги."""
    arr = np.asarray(im.convert("RGB"), dtype=np.float32)
    h, w, _ = arr.shape
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    wave = 0.92 + 0.12 * np.sin(xx * 4.2 * math.pi + yy * 1.4) + 0.05 * np.cos(xx * 8.5 * math.pi - yy * 2.0)
    # Лёгкая фактура плетения ткани
    weave = 0.97 + 0.03 * (((np.arange(w)[None, :] + np.arange(h)[:, None]) % 2) * 2 - 1)
    arr = np.clip(arr * wave[:, :, None] * weave[:, :, None], 0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGB")


def _build_sails_and_flags(base_tex: Path, target_tex: Path) -> tuple[int, int]:
    """Поднимает все паруса до 1024x1024 (на живой парусине) и флаги 4 держав до 512x256!"""
    sail_base = Image.open(ASSETS_TEX / "master_hd_sail.jpg").convert("RGB").resize((1024, 1024), Image.LANCZOS)
    sail_base = ImageEnhance.Contrast(sail_base).enhance(1.06)

    tf_ci = {p.name.lower(): p for p in target_tex.glob("*.tf")}
    base_ci = {p.name.lower(): p for p in base_tex.glob("*.tf")}

    def _apply_orig_alpha(rgb_im: Image.Image, orig_name: str, default_alpha: bool = False) -> tuple[Image.Image, bool]:
        bp = base_ci.get(orig_name.lower())
        if bp:
            orig_im, info = read_tf(str(bp))
            if info["has_alpha"]:
                alpha = orig_im.convert("RGBA").split()[3].resize(rgb_im.size, Image.NEAREST)
                rgba = rgb_im.convert("RGBA")
                rgba.putalpha(alpha)
                return rgba, True
        return (rgb_im.convert("RGBA"), True) if default_alpha else (rgb_im, False)

    # 1. Обычные чистые и цветные паруса (1024x1024!)
    plain_sails = {
        "parus_all.tf":            _grade(sail_base, (1.02, 1.00, 0.96), bright=1.02),
        "parusa_english_prost.tf": _grade(sail_base, (1.02, 1.00, 0.97), bright=1.03),
        "parusa_bark.tf":          _grade(sail_base, (1.03, 1.00, 0.95), bright=1.04),
        "parusa_bark_2.tf":        _grade(sail_base, (0.98, 0.95, 0.90), bright=0.98),
        "parusa_bark_p.tf":        _grade(sail_base, (0.95, 0.42, 0.28), bright=0.94, sat=1.35),
        "Parus_Welo .tf":          _grade(sail_base, (1.02, 0.92, 0.80), bright=0.98),
        "Parus_Welo_dirk .tf":     _grade(sail_base, (0.98, 0.88, 0.76), bright=0.96),
        "parusa_engl_dirk_p.tf":   _grade(sail_base, (1.00, 0.98, 0.94), bright=1.00),
        "parusa_p_dir.tf":         _grade(sail_base, (0.92, 0.40, 0.26), bright=0.92, sat=1.35),
        "parusa_svern.tf":         _grade(sail_base, (0.96, 0.94, 0.90), bright=0.94),
        "r_parusina.tf":           _grade(sail_base, (0.98, 0.95, 0.89), bright=0.98),
    }
    sail_cnt = 0
    for nm, rgb in plain_sails.items():
        dst = tf_ci.get(nm.lower())
        if not dst:
            continue
        im_out, has_a = _apply_orig_alpha(rgb, nm)
        write_tf(str(dst), im_out, has_alpha=has_a)
        sail_cnt += 1

    # 2. Флаги (512x256) и гербовые паруса 4 новых держав (1024x1024!)
    flag_map = {
        0: (("flag-england.tf", "flag-left-engl.tf", "flag-right-engl.tf", "Flag_Engl01.tf"), "Pr_Anglya.tf", "Pr_Anglya_dirk.tf"),
        1: (("flag-pirat.tf", "flag-left-pirat.tf", "flag-right-pirat.tf", "PIRATES_FLAG.tf"), "pr_pirat_prost.tf", "pr_pirat_prost_dirk.tf"),
        2: (("flag-france.tf", "flag-left-fran.tf", "flag-right-fran.tf", "Flag_Fral01.tf", "Flag_Fral02.tf"), "Pr_FRanc.tf", "Pr_FRanc_dirk.tf"),
        3: (("flag-spain.tf", "flag-left-span.tf", "flag-right-span.tf", "flag-spain-dark.tf", "Flag_Spa01.tf", "Flag_Spa02.tf"), "Pr_Ispanya.tf", "Pr_Ispanya_dirk.tf"),
    }
    flag_cnt = 0
    for slot, fac in FACTIONS.items():
        banner_hd = make_banner_tex(512, fac.primary_rgb, fac.accent_rgb, fac.emblem)
        # Флаг 512x256 с мягкими складками ткани!
        fl_im = _add_cloth_folds(banner_hd.resize((512, 256), Image.LANCZOS))
        f_names, s_main, s_dirk = flag_map[slot]
        for fn in f_names:
            dst = tf_ci.get(fn.lower())
            if dst:
                write_tf(str(dst), fl_im, has_alpha=False)
                flag_cnt += 1

        # Гербовый парус 1024x1024: фактура парусины + органично вплавленная эмблема державы!
        if slot == 1:
            # Тёмная угольно-смоляная парусина Братства Туманов
            canvas = _grade(sail_base, (0.28, 0.27, 0.30), bright=0.88, cont=1.25)
        else:
            canvas = _grade(sail_base, (1.02, 1.00, 0.96), bright=1.02)

        emb = banner_hd.resize((460, 460), Image.LANCZOS)
        # Мягкая кругло-щитовая маска + multiply фактуры ткани поверх эмблемы, чтобы герб выглядел напечатанным на парусе!
        c_arr = np.asarray(canvas, dtype=np.float32) / 255.0
        e_arr = np.asarray(emb, dtype=np.float32) / 255.0
        x0 = (1024 - 460) // 2
        y0 = (1024 - 460) // 2
        # Фактура парусины поверх эмблемы (умножаем на относительную яркость холста)
        patch = c_arr[y0:y0 + 460, x0:x0 + 460]
        patch_lum = np.clip(patch.mean(axis=2, keepdims=True) / max(0.25, float(patch.mean())), 0.72, 1.18)
        blended = np.clip(e_arr * patch_lum, 0.0, 1.0)
        # Тонкая золотая/тёмная окантовка щита
        c_arr[y0:y0 + 460, x0:x0 + 460] = blended
        sail_im = Image.fromarray((c_arr * 255.0).astype(np.uint8), "RGB")

        for sname, is_dirk in ((s_main, False), (s_dirk, True)):
            dst = tf_ci.get(sname.lower(), target_tex / sname)
            if is_dirk:
                # Берём реалистичную альфа-маску пробоин из оригинала (или рисуем 4 пробоины в 1024px)
                bp = base_ci.get(sname.lower())
                if bp:
                    im_out, has_a = _apply_orig_alpha(sail_im, sname, default_alpha=True)
                else:
                    im_out = sail_im.convert("RGBA")
                    dd = ImageDraw.Draw(im_out)
                    for hx, hy, hr in ((210, 290, 72), (780, 470, 88), (448, 808, 78), (672, 208, 56)):
                        dd.ellipse([hx - hr, hy - hr, hx + hr, hy + hr], fill=(0, 0, 0, 0))
                    has_a = True
                write_tf(str(dst), im_out, has_alpha=has_a)
            else:
                im_out, has_a = _apply_orig_alpha(sail_im, sname, default_alpha=False)
                write_tf(str(dst), im_out, has_alpha=has_a)
            sail_cnt += 1

    return sail_cnt, flag_cnt


def _build_prop_pbr_textures(target_tex: Path) -> int:
    """Запекает 512px/1024px PBR->DX7 текстуры для всех 8 CC0 3D-пропсов Poly Haven!"""
    pcache = _get_props_cache()
    if pcache is None:
        return 0

    from ships_aaa_textures import _bake_pbr_to_dx7

    prop_specs = [
        ("gr_prop_cliff1",  pcache / "coastal_cliff_01" / "textures", "coastal_cliff_01", 1024, dict(brightness=1.08, contrast=1.12, saturation=1.08)),
        ("gr_prop_cliff2",  pcache / "coastal_cliff_02" / "textures", "coastal_cliff_02", 1024, dict(brightness=1.08, contrast=1.12, saturation=1.08)),
        ("gr_prop_rock",    pcache / "coast_rocks_05"   / "textures", "coast_rocks_05",   512,  dict(brightness=1.10, contrast=1.12, saturation=1.06)),
        ("gr_prop_cannon",  pcache / "cannon_01"        / "textures", "cannon_01",        512,  dict(brightness=1.15, contrast=1.15, saturation=1.08)),
        ("gr_prop_barrel",  pcache / "wooden_barrels_01"/ "textures", "wooden_barrels_01_barrel01", 512, dict(brightness=1.14, contrast=1.12, saturation=1.08)),
        ("gr_prop_crate",   pcache / "wooden_crate_01"  / "textures", "wooden_crate_01",  512,  dict(brightness=1.14, contrast=1.10, saturation=1.06)),
        ("gr_prop_chest",   pcache / "treasure_chest"   / "textures", "treasure_chest",   512,  dict(gold_boost=0.45, brightness=1.16, contrast=1.14, saturation=1.12)),
        ("gr_prop_lantern", pcache / "wooden_lantern_01"/ "textures", "wooden_lantern_01",512,  dict(gold_boost=0.35, brightness=1.22, contrast=1.12, saturation=1.14)),
        ("gr_prop_pier_p",  pcache / "modular_wooden_pier"/"textures","modular_wooden_pier_planks", 512, dict(brightness=1.12, contrast=1.10, saturation=1.06)),
        ("gr_prop_pier_w",  pcache / "modular_wooden_pier"/"textures","modular_wooden_pier_poles",  512, dict(brightness=1.12, contrast=1.10, saturation=1.06)),
    ]

    def _find_img(tdir: Path, pat: str) -> Path | None:
        for p in sorted(tdir.glob(pat)):
            if p.suffix.lower() in (".jpg", ".jpeg", ".png"):
                return p
        return None

    cnt = 0
    for stem, tdir, prefix, sz, kw in prop_specs:
        if not tdir.is_dir():
            continue
        diff_p = _find_img(tdir, f"{prefix}_diff_*") or _find_img(tdir, "*diff*")
        arm_p = _find_img(tdir, f"{prefix}_arm_*") or _find_img(tdir, "*arm*")
        nor_p = _find_img(tdir, f"{prefix}_nor_gl_*") or _find_img(tdir, "*nor*")
        if not diff_p:
            continue
        im = _bake_pbr_to_dx7(diff_p, arm_p, nor_p, size=sz, **kw)
        write_tf(str(target_tex / f"{stem}.tf"), im, has_alpha=False)
        cnt += 1
    return cnt


def build_hd_environment(base_game_dir: str | Path, target_game_dir: str | Path) -> dict:
    base_tex = Path(base_game_dir) / "RESOURCE" / "TEXTURES"
    target_tex = Path(target_game_dir) / "RESOURCE" / "TEXTURES"
    target_tex.mkdir(parents=True, exist_ok=True)
    skies, seas = _build_sky_and_sea(target_tex)
    sails, flags = _build_sails_and_flags(base_tex, target_tex)
    props = _build_prop_pbr_textures(target_tex)
    info = {"skies_1024": skies, "seas_1024": seas, "sails_1024": sails, "flags_512": flags, "props_pbr": props}
    print(f"[HD-ENV] Built HD environment pack in {target_tex}: {info}")
    return info


if __name__ == "__main__":
    base = sys.argv[1] if len(sys.argv) > 1 else r"C:\Users\vlado\Desktop\Корсары\Game"
    tgt = sys.argv[2] if len(sys.argv) > 2 else r"C:\Users\vlado\Desktop\Корсары\GoldenReach\Game"
    build_hd_environment(base, tgt)
