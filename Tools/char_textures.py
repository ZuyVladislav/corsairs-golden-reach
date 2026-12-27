"""Генератор новых HD-текстур (.tf) 3D-персонажей, капитанских камзолов, шляп, фартуков,
брони, униформ 4 новых сил, анимированных флажков на карте и UI «Корсары II: Золотой Предел».

Использует художественные мастер-текстуры (Assets/textures/master_char_*.jpg):
- master_char_captain_coat.jpg (морское сукно, золотое шитьё, латунные пуговицы, кожаная портупея)
- master_char_hat_atlas.jpg    (2x2: бархат/фетр, кожа с заклёпками, золотая парча, живое страусиное перо)
- master_char_npc_atlas.jpg    (2x2: кожаный фартук с пряжкой, лён, бордовый дамаск, кованая сталь)
"""
from __future__ import annotations

import math
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRIPT_DIR)
for p in (SCRIPT_DIR, ROOT_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from Design.WorldAtlas import FACTIONS
from tf_codec import encode_tga_16, read_tf, write_tf
from tex_procedural import make_banner_tex

ASSETS_TEX = Path(ROOT_DIR) / "Assets" / "textures"
CHAR_TEX_SIZE = 512  # Оптимальный чёткий размер на сегмент тела (512 КБ вместо 4-16 МБ!)


def _load_quadrant(master_name: str, qx: int, qy: int, size: int = 256) -> Image.Image | None:
    p = ASSETS_TEX / master_name
    if not p.is_file():
        return None
    im = Image.open(p).convert("RGB")
    w, h = im.size
    hw, hh = w // 2, h // 2
    crop = im.crop((qx * hw, qy * hh, (qx + 1) * hw, (qy + 1) * hh))
    return crop.resize((size, size), Image.Resampling.LANCZOS)


def _tint_image(im: Image.Image, target_rgb: tuple[int, int, int], strength: float = 0.72) -> Image.Image:
    arr = np.asarray(im.convert("RGB"), dtype=np.float32)
    lum = (0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]) / 255.0
    tinted = np.zeros_like(arr)
    for ch in range(3):
        tinted[:, :, ch] = np.clip(target_rgb[ch] * (0.25 + 1.25 * lum), 0, 255)
    out = np.clip(arr * (1.0 - strength) + tinted * strength, 0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGB")


def _blend_fabric_onto_tf(
    src_path: str,
    dst_path: str,
    target_rgb: tuple[int, int, int],
    fabric_tile: Image.Image | None = None,
    strength: float = 0.78,
    fabric_weight: float = 0.48,
    keep_skin: bool = True,
    gold_cuff_bottom: bool = False,
    force_opaque: bool = False,
) -> None:
    """Накладывает реальную фактуру ткани/кожи/бархата на текстуру сегмента персонажа с сохранением складок и кожи."""
    if not os.path.exists(src_path):
        return
    im, meta = read_tf(src_path)
    im = im.convert("RGB").resize((CHAR_TEX_SIZE, CHAR_TEX_SIZE), Image.Resampling.LANCZOS)
    arr = np.asarray(im, dtype=np.float32)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0

    # Базовое перекрашивание со светотенью складок
    new_arr = np.zeros_like(arr)
    for ch in range(3):
        new_arr[:, :, ch] = np.clip(target_rgb[ch] * (0.22 + 1.18 * lum), 0, 255)

    # Накладываем реальную микрофактуру ткани (твил / бархат / кожа / лён / сталь)
    if fabric_tile is not None:
        ft = fabric_tile.resize((CHAR_TEX_SIZE, CHAR_TEX_SIZE), Image.Resampling.LANCZOS)
        farr = np.asarray(ft, dtype=np.float32)
        f_lum = (0.299 * farr[:, :, 0] + 0.587 * farr[:, :, 1] + 0.114 * farr[:, :, 2]) / 255.0
        # Модулируем фактурой (сохраняем зерно и переплетение нитей!)
        detail_mult = np.clip(0.58 + 0.85 * f_lum, 0.45, 1.38)
        new_arr = np.clip(new_arr * ((1.0 - fabric_weight) + fabric_weight * detail_mult[:, :, None]), 0, 255)

    mask = np.full(r.shape, strength, dtype=np.float32)
    if keep_skin:
        # Оставляем открытую кожу лица/шеи/рук и яркий металл нетронутыми
        is_skin = (r > 132) & (r > g + 16) & (g > b + 6) & (b < 168)
        mask = np.where(is_skin, 0.05, mask)

    out = np.clip(arr * (1.0 - mask[:, :, None]) + new_arr * mask[:, :, None], 0, 255).astype(np.uint8)
    out_im = Image.fromarray(out, "RGB")

    # Опционально добавляем золотой капитанский галун/манжету внизу рукава/камзола
    if gold_cuff_bottom:
        gold_q = _load_quadrant("master_char_hat_atlas.jpg", 0, 1, 256)
        if gold_q is not None:
            band_h = 54
            strip = gold_q.resize((CHAR_TEX_SIZE, band_h), Image.Resampling.LANCZOS)
            out_im.paste(strip, (0, CHAR_TEX_SIZE - band_h - 14))

    write_tf(dst_path, out_im, has_alpha=(False if force_opaque else bool(meta["has_alpha"])), n_mips=6)


def build_character_accessory_atlases(target_tex_dir: str) -> None:
    """Создаёт 8 фотореалистичных 512x512 2x2 атласов для новых 3D-шляп, перьев, эполет, плащей, фартуков и шлемов.

    Раскладка квадрантов (совпадает с uv_regions в blender_char_gen.py):
      0 (верх-лево):  основная ткань шляпы / камзола / шлема / фартука
      1 (верх-право): кожа с заклёпками / ремень / льняная подкладка
      2 (низ-лево):   золотое/серебряное шитьё, парча, галун, эполеты
      3 (низ-право):  живое страусиное перо с тонкими ворсинками
    """
    velvet = _load_quadrant("master_char_hat_atlas.jpg", 0, 0, 256) or Image.new("RGB", (256, 256), (26, 40, 62))
    leather = _load_quadrant("master_char_hat_atlas.jpg", 1, 0, 256) or Image.new("RGB", (256, 256), (62, 42, 28))
    gold = _load_quadrant("master_char_hat_atlas.jpg", 0, 1, 256) or Image.new("RGB", (256, 256), (212, 172, 72))
    plume = _load_quadrant("master_char_hat_atlas.jpg", 1, 1, 256) or Image.new("RGB", (256, 256), (178, 32, 34))

    apron = _load_quadrant("master_char_npc_atlas.jpg", 0, 0, 256) or leather
    linen = _load_quadrant("master_char_npc_atlas.jpg", 1, 0, 256) or Image.new("RGB", (256, 256), (218, 208, 190))
    brocade = _load_quadrant("master_char_npc_atlas.jpg", 0, 1, 256) or velvet
    steel = _load_quadrant("master_char_npc_atlas.jpg", 1, 1, 256) or Image.new("RGB", (256, 256), (92, 96, 104))

    silver = _tint_image(gold, (206, 214, 224), 0.78)
    bronze = _tint_image(gold, (186, 134, 64), 0.55)

    atlases = {
        # Главный герой Николас Шарп: благородный флотский индиго + прошитая кожа + барочное золото + алое перо
        "gr_hat_nicolas.tf": (
            _tint_image(velvet, (24, 48, 76), 0.52),
            leather,
            gold,
            plume,
        ),
        # Золотой Синдикат: глубокий изумрудно-бирюзовый бархат + золото + светло-золотое/кремовое перо
        "gr_hat_synd.tf": (
            _tint_image(velvet, (22, 92, 88), 0.72),
            leather,
            gold,
            _tint_image(plume, (238, 206, 128), 0.76),
        ),
        # Лига Маяков: королевский лазурный бархат + серебряный галун + бело-лазурное перо
        "gr_hat_leag.tf": (
            _tint_image(velvet, (32, 68, 128), 0.72),
            leather,
            silver,
            _tint_image(plume, (224, 236, 248), 0.78),
        ),
        # Железная Армада: кованая тёмная сталь с заклёпками + старинная бронза/золото + карминовое перо
        "gr_hat_arma.tf": (
            steel,
            leather,
            bronze,
            _tint_image(plume, (168, 26, 28), 0.55),
        ),
        # Братство Туманов: угольно-бордовый бархат + потёртая кожа + бронза + дымчато-бирюзовое перо
        "gr_hat_mist.tf": (
            _tint_image(brocade, (64, 28, 36), 0.58),
            leather,
            bronze,
            _tint_image(plume, (156, 178, 182), 0.72),
        ),
        # Трактирщики: тёплый кожаный фартук с пряжкой + грубый лён + бронза + тёмно-оливковый берет
        "gr_hat_tavern.tf": (
            apron,
            linen,
            bronze,
            _tint_image(velvet, (76, 62, 42), 0.68),
        ),
        # Торговцы и корабелы: бордовый дамасский бархат + кожа + золото + бежевое перо
        "gr_hat_merch.tf": (
            brocade,
            leather,
            gold,
            _tint_image(plume, (218, 198, 152), 0.74),
        ),
        # Матросы и горожане: тёмно-коричневый фетр + лён + латунь + тёмная кожа
        "gr_hat_civil.tf": (
            _tint_image(velvet, (78, 58, 44), 0.65),
            linen,
            bronze,
            leather,
        ),
    }

    for fname, (q0, q1, q2, q3) in atlases.items():
        canvas = Image.new("RGB", (512, 512))
        canvas.paste(q0.resize((256, 256), Image.Resampling.LANCZOS), (0, 0))
        canvas.paste(q1.resize((256, 256), Image.Resampling.LANCZOS), (256, 0))
        canvas.paste(q2.resize((256, 256), Image.Resampling.LANCZOS), (0, 256))
        canvas.paste(q3.resize((256, 256), Image.Resampling.LANCZOS), (256, 256))
        write_tf(os.path.join(target_tex_dir, fname), canvas, has_alpha=False, n_mips=6)


def _rework_hero_textures(base_tex_dir: str, target_tex_dir: str):
    """Полностью преображает Николаса Шарпа: богатый капитанский мундир с золотым шитьём,
    прошитой кожей на ботфортах и чётким повзрослевшим лицом."""
    coat_p = ASSETS_TEX / "master_char_captain_coat.jpg"
    coat_im = Image.open(coat_p).convert("RGB") if coat_p.is_file() else None
    velvet = _load_quadrant("master_char_hat_atlas.jpg", 0, 0, 256)
    leather = _load_quadrant("master_char_hat_atlas.jpg", 1, 0, 256)
    gold = _load_quadrant("master_char_hat_atlas.jpg", 0, 1, 256)

    # 1. Камзол главного героя (hero_body.tf): перерисовываем белую рубаху в благородный мундир капитана!
    bsrc = os.path.join(base_tex_dir, "hero_body.tf")
    if os.path.exists(bsrc):
        im, meta = read_tf(bsrc)
        im = im.convert("RGB").resize((CHAR_TEX_SIZE, CHAR_TEX_SIZE), Image.Resampling.LANCZOS)
        arr = np.asarray(im, dtype=np.float32)
        r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
        lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0

        # Выделяем открытую шею/кожу сверху и чёрный ремень-портупею
        is_skin = (r > 138) & (r > g + 20) & (g > b + 8) & (b < 145)
        is_strap = (lum < 0.24) & (~is_skin)

        # Базовое благородное тёмно-синее сукно капитанского камзола с микрофактурой твила
        base_tile = (velvet or coat_im or im).resize((CHAR_TEX_SIZE, CHAR_TEX_SIZE), Image.Resampling.LANCZOS)
        tarr = np.asarray(base_tile, dtype=np.float32)
        tlum = (0.299 * tarr[:, :, 0] + 0.587 * tarr[:, :, 1] + 0.114 * tarr[:, :, 2]) / 255.0
        weave = np.clip(0.68 + 0.68 * tlum, 0.52, 1.32)

        coat_rgb = np.zeros_like(arr)
        for ch, cval in enumerate((24, 52, 82)):
            coat_rgb[:, :, ch] = np.clip(cval * (0.34 + 1.08 * lum) * weave, 0, 255)

        # Кожаный ремень и золотая пряжка (используем текстуру кожи с заклёпками!)
        if leather is not None:
            larr = np.asarray(leather.resize((CHAR_TEX_SIZE, CHAR_TEX_SIZE), Image.Resampling.LANCZOS), dtype=np.float32)
            strap_rgb = np.clip(larr * (0.55 + 0.70 * lum[:, :, None]), 0, 255)
        else:
            strap_rgb = arr * 0.85

        out = np.where(is_skin[:, :, None], arr, np.where(is_strap[:, :, None], strap_rgb, coat_rgb))
        out_im = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")

        # Пояс-кушак благородного золотисто-бордового цвета + тонкая золотая вышивка по канту камзола
        if gold is not None:
            g_strip = gold.resize((CHAR_TEX_SIZE, 28), Image.Resampling.LANCZOS)
            out_im.paste(g_strip, (0, int(CHAR_TEX_SIZE * 0.72)))
            out_im.paste(gold.resize((CHAR_TEX_SIZE, 16), Image.Resampling.LANCZOS), (0, int(CHAR_TEX_SIZE * 0.18)))

        write_tf(os.path.join(target_tex_dir, "hero_body.tf"), out_im, has_alpha=bool(meta["has_alpha"]), n_mips=6)

    # 2. Рукава с золотыми обшлагами, тёмные бриджи и кожаные ботфорты
    _blend_fabric_onto_tf(os.path.join(base_tex_dir, "hero_arm_top.tf"), os.path.join(target_tex_dir, "hero_arm_top.tf"), (24, 52, 82), velvet, 0.86, 0.52, keep_skin=False)
    _blend_fabric_onto_tf(os.path.join(base_tex_dir, "hero_arm_bottom.tf"), os.path.join(target_tex_dir, "hero_arm_bottom.tf"), (26, 56, 88), velvet, 0.84, 0.52, keep_skin=False, gold_cuff_bottom=True)
    _blend_fabric_onto_tf(os.path.join(base_tex_dir, "hero_leg_top.tf"), os.path.join(target_tex_dir, "hero_leg_top.tf"), (38, 36, 40), velvet, 0.82, 0.48, keep_skin=False)
    _blend_fabric_onto_tf(os.path.join(base_tex_dir, "hero_leg_bottom.tf"), os.path.join(target_tex_dir, "hero_leg_bottom.tf"), (54, 38, 28), leather, 0.85, 0.65, keep_skin=False)
    _blend_fabric_onto_tf(os.path.join(base_tex_dir, "hero_foot.tf"), os.path.join(target_tex_dir, "hero_foot.tf"), (46, 32, 24), leather, 0.85, 0.65, keep_skin=False)

    # 3. Лицо повзрослевшего Николаса (512x512, чёткое, благородный морской загар и контрастная щетина)
    hsrc = os.path.join(base_tex_dir, "hero_head.tf")
    if os.path.exists(hsrc):
        im, meta = read_tf(hsrc)
        im = im.convert("RGB").resize((CHAR_TEX_SIZE, CHAR_TEX_SIZE), Image.Resampling.LANCZOS)
        im = ImageEnhance.Contrast(im).enhance(1.14)
        im = ImageEnhance.Sharpness(im).enhance(1.25)
        arr = np.asarray(im, dtype=np.float32)
        h, w, _ = arr.shape
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32) / float(h)
        stubble = np.clip((yy - 0.55) * 3.2, 0.0, 1.0) * np.clip(1.0 - np.abs(xx - 0.35) * 2.4, 0.0, 1.0)
        arr[:, :, 0] = np.clip(arr[:, :, 0] * (1.0 - 0.18 * stubble), 0, 255)
        arr[:, :, 1] = np.clip(arr[:, :, 1] * (1.0 - 0.22 * stubble), 0, 255)
        arr[:, :, 2] = np.clip(arr[:, :, 2] * (1.0 - 0.25 * stubble), 0, 255)
        write_tf(os.path.join(target_tex_dir, "hero_head.tf"), Image.fromarray(arr.astype(np.uint8), "RGB"), has_alpha=bool(meta["has_alpha"]), n_mips=6)


def _rework_beltrop_to_corvin(base_tex_dir: str, target_tex_dir: str):
    """Архилоцман Корвин Вейл: бордово-угольный дамасский кафтан, кожаные сапоги, шрам и седина."""
    brocade = _load_quadrant("master_char_npc_atlas.jpg", 0, 1, 256)
    leather = _load_quadrant("master_char_hat_atlas.jpg", 1, 0, 256)
    for fn, col, tile, cuff in [
        ("bell_body.tf",    (76, 24, 32), brocade, False),
        ("bell_arm_top.tf", (42, 34, 42), brocade, False),
        ("bell_arm_bot.tf", (78, 28, 36), brocade, True),
        ("bell_leg_top.tf", (34, 30, 36), brocade, False),
        ("bell_leg_bot.tf", (46, 32, 26), leather, False),
        ("bell_foot.tf",    (38, 26, 22), leather, False),
    ]:
        _blend_fabric_onto_tf(os.path.join(base_tex_dir, fn), os.path.join(target_tex_dir, fn), col, tile, 0.86, 0.56, keep_skin=False, gold_cuff_bottom=cuff)

    bsrc = os.path.join(base_tex_dir, "bell_head.tf")
    if os.path.exists(bsrc):
        im, meta = read_tf(bsrc)
        rgb = im.convert("RGB").resize((CHAR_TEX_SIZE, CHAR_TEX_SIZE), Image.Resampling.LANCZOS)
        dr = ImageDraw.Draw(rgb)
        dr.line([(int(CHAR_TEX_SIZE * 0.18), int(CHAR_TEX_SIZE * 0.54)), (int(CHAR_TEX_SIZE * 0.36), int(CHAR_TEX_SIZE * 0.68))], fill=(142, 74, 62), width=3)
        rgb = ImageEnhance.Sharpness(rgb).enhance(1.2)
        write_tf(os.path.join(target_tex_dir, "bell_head.tf"), rgb, has_alpha=bool(meta["has_alpha"]), n_mips=6)


def _rework_tavernkeepers_and_npcs(base_tex_dir: str, target_tex_dir: str):
    """Полностью перерабатывает трактирщиков (убираем полосатые чулки и лысину!), торговцев, корабелов и горожан."""
    apron = _load_quadrant("master_char_npc_atlas.jpg", 0, 0, 256)
    linen = _load_quadrant("master_char_npc_atlas.jpg", 1, 0, 256)
    brocade = _load_quadrant("master_char_npc_atlas.jpg", 0, 1, 256)
    leather = _load_quadrant("master_char_hat_atlas.jpg", 1, 0, 256)
    velvet = _load_quadrant("master_char_hat_atlas.jpg", 0, 0, 256)

    # 1. Трактирщики: кожаный фартук/жилет, льняные рукава, ТЁМНЫЕ САПОГИ вместо клоунских полосатых гольф!
    for suf in ("", "_2", "_3"):
        _blend_fabric_onto_tf(os.path.join(base_tex_dir, f"Traktir_Body{suf}.tf"), os.path.join(target_tex_dir, f"Traktir_Body{suf}.tf"), (92, 62, 38), apron, 0.84, 0.62, keep_skin=True)
        _blend_fabric_onto_tf(os.path.join(base_tex_dir, f"Traktir_Arm_top{suf}.tf"), os.path.join(target_tex_dir, f"Traktir_Arm_top{suf}.tf"), (192, 180, 158), linen, 0.80, 0.55, keep_skin=False)
        for ab in (f"Traktir_Arm_bottom{suf}.tf", f"Traktir_Arm_bot{suf}.tf"):
            _blend_fabric_onto_tf(os.path.join(base_tex_dir, ab), os.path.join(target_tex_dir, ab), (186, 174, 152), linen, 0.78, 0.55, keep_skin=True)
        _blend_fabric_onto_tf(os.path.join(base_tex_dir, f"Traktir_Leg_top{suf}.tf"), os.path.join(target_tex_dir, f"Traktir_Leg_top{suf}.tf"), (54, 46, 38), velvet, 0.88, 0.52, keep_skin=False)
        for lb in (f"Traktir_Leg_Bottom{suf}.tf", f"Traktir_Leg_Bot{suf}.tf"):
            _blend_fabric_onto_tf(os.path.join(base_tex_dir, lb), os.path.join(target_tex_dir, lb), (48, 34, 24), leather, 0.94, 0.65, keep_skin=False)
        _blend_fabric_onto_tf(os.path.join(base_tex_dir, f"Traktir_Foot{suf}.tf"), os.path.join(target_tex_dir, f"Traktir_Foot{suf}.tf"), (42, 28, 20), leather, 0.92, 0.65, keep_skin=False)

        # Голова трактирщика: добавляем тёмные густые волосы по верху/вискам и аккуратную бородку!
        hsrc = os.path.join(base_tex_dir, f"Traktir_head{suf}.tf")
        if os.path.exists(hsrc):
            im, meta = read_tf(hsrc)
            im = im.convert("RGB").resize((CHAR_TEX_SIZE, CHAR_TEX_SIZE), Image.Resampling.LANCZOS)
            arr = np.asarray(im, dtype=np.float32)
            h, w, _ = arr.shape
            yy, xx = np.mgrid[0:h, 0:w].astype(np.float32) / float(h)
            # Волосы на макушке и затылке (убираем блестящую лысину!) + густая бородка на подбородке
            hair_mask = np.clip((0.30 - yy) * 6.0, 0.0, 1.0) + np.clip((xx - 0.62) * 3.2, 0.0, 1.0) * np.clip((0.76 - yy) * 3.0, 0.0, 1.0)
            hair_mask = np.clip(hair_mask, 0.0, 0.88)
            beard_mask = np.clip((yy - 0.64) * 4.5, 0.0, 1.0) * np.clip(1.0 - np.abs(xx - 0.22) * 2.8, 0.0, 1.0) * 0.65
            dark_hair = np.array([58.0, 42.0, 30.0], dtype=np.float32) if suf != "_2" else np.array([86.0, 74.0, 62.0], dtype=np.float32)
            hm = np.maximum(hair_mask, beard_mask)[:, :, None]
            # Лёгкая штриховка прядей волос
            strand = 0.85 + 0.30 * np.sin(xx * 180.0 + yy * 30.0)
            out = np.clip(arr * (1.0 - hm) + (dark_hair[None, None, :] * strand[:, :, None]) * hm, 0, 255).astype(np.uint8)
            write_tf(os.path.join(target_tex_dir, f"Traktir_head{suf}.tf"), Image.fromarray(out, "RGB"), has_alpha=bool(meta["has_alpha"]), n_mips=6)

    # 2. Торговцы и корабелы: богатый дамасский бархат и тёмно-синее сукно
    for fn, col, tile, cuff in [
        ("Nego_Body.tf",          (88, 36, 44),  brocade, False),
        ("Nego_Arm_top.tf",       (88, 36, 44),  brocade, False),
        ("Nego_Arm_bottom.tf",    (96, 42, 50),  brocade, True),
        ("Nego_Body_3.tf",        (44, 72, 66),  brocade, False),
        ("Nego_Arm_top_3.tf",     (44, 72, 66),  brocade, False),
        ("Nego_Arm_bottom_3.tf",  (50, 80, 74),  brocade, True),
        ("Negoc2_body.tf",        (72, 56, 40),  velvet,  False),
        ("Negoc2_arm_top.tf",     (72, 56, 40),  velvet,  False),
        ("shipmaster-Body.tf",    (38, 60, 78),  apron,   False),
        ("shipmaster-Arm-top.tf", (184, 174, 154), linen, False),
        ("shipmaster-Arm-bottom.tf",(178, 168, 148), linen, False),
    ]:
        _blend_fabric_onto_tf(os.path.join(base_tex_dir, fn), os.path.join(target_tex_dir, fn), col, tile, 0.82, 0.56, keep_skin=True, gold_cuff_bottom=cuff)

    # 3. Дамы (обновлённые шёлковые/бархатные платья в стиле Золотого Предела — force_opaque=True чинит битую 98% alpha=0 у Devka1_yubka.tf!)
    for fn, col in [
        ("Dama_Body.tf",     (28, 96, 94)),
        ("Dama_Yubka_sr.tf", (28, 96, 94)),
        ("Dama_Bottom.tf",   (24, 82, 82)),
        ("Dama_Plecho.tf",   (32, 102, 98)),
        ("Devka_torse.tf",   (112, 42, 54)),
        ("Devka_yubka.tf",   (96, 36, 46)),
        ("Devka1_torse.tf",  (124, 38, 46)),
        ("Devka1_yubka.tf",  (102, 32, 42)),
    ]:
        _blend_fabric_onto_tf(os.path.join(base_tex_dir, fn), os.path.join(target_tex_dir, fn), col, brocade, 0.78, 0.52, keep_skin=True, force_opaque=True)


def rework_all_character_textures(base_game_dir: str, target_game_dir: str):
    base_tex = os.path.join(base_game_dir, "RESOURCE", "TEXTURES")
    tgt_tex = os.path.join(target_game_dir, "RESOURCE", "TEXTURES")

    velvet = _load_quadrant("master_char_hat_atlas.jpg", 0, 0, 256)
    brocade = _load_quadrant("master_char_npc_atlas.jpg", 0, 1, 256)
    steel = _load_quadrant("master_char_npc_atlas.jpg", 1, 1, 256)
    leather = _load_quadrant("master_char_hat_atlas.jpg", 1, 0, 256)

    # 0. Фотореалистичные 512px атласы для всех новых 3D-аксессуаров (шляпы, перья, эполеты, плащи, фартуки)
    build_character_accessory_atlases(tgt_tex)

    # 1. Главный герой, Архилоцман Корвин, трактирщики, торговцы, корабелы и горожане
    _rework_hero_textures(base_tex, tgt_tex)
    _rework_beltrop_to_corvin(base_tex, tgt_tex)
    _rework_tavernkeepers_and_npcs(base_tex, tgt_tex)

    # 2. Униформы 4 новых сил с реальной фактурой ткани/бархата/стали:
    # Золотой Синдикат (изумрудно-бирюзовый бархат с золотыми обшлагами)
    for fn in [
        "sol-ehg-body.tf", "sol-eng-arm-top.tf", "sol-eng-arm-bot.tf",
        "Hub_Eng_Body.tf", "Hub_Eng_Arm_top.tf", "Hub_Eng_Arm_bottom.tf",
        "Hub_Eng_Body1.tf", "Hub_Eng_Arm_top1.tf", "Hub_Eng_Arm_bottom1.tf",
        "admiral-body.tf", "admiral-arm-top.tf", "admiral-arm-bot.tf",
    ]:
        _blend_fabric_onto_tf(os.path.join(base_tex, fn), os.path.join(tgt_tex, fn), (22, 92, 90), velvet, 0.82, 0.52, keep_skin=False, gold_cuff_bottom=("bot" in fn.lower()))

    # Лига Маяков (глубокий лазурно-серебристый)
    for fn in [
        "sol-fran-body.tf", "sol-fran-arm-top.tf", "sol-fran-arm-bot.tf",
        "Hub_Fra_Body.tf", "Hub_Fra_Arm_top.tf", "Hub_Fra_Arm_bottom.tf",
        "Hub_Fra_Body_01.tf", "Hub_Fra_Arm_top_01.tf", "Hub_Fra_Arm_bottom_01.tf",
        "maur_Body.tf", "maur_Arm_top.tf", "maur_Arm_bot.tf",
    ]:
        _blend_fabric_onto_tf(os.path.join(base_tex, fn), os.path.join(tgt_tex, fn), (34, 68, 128), velvet, 0.80, 0.52, keep_skin=False, gold_cuff_bottom=("bot" in fn.lower()))

    # Железная Армада (тёмно-багровый бархат + кованая сталь)
    for fn in [
        "soldier_spa_body.tf", "soldier_spa_arm_top.tf", "soldier_spa_arm_bottom.tf", "soldier_spa_shlem.tf",
        "hub-spa-body.tf", "hub-spa-arm-top.tf", "hub-spa-arm-bot.tf",
        "hub-spa-body_01.tf", "hub-spa-arm-top_01.tf", "hub-spa-arm-bot_01.tf",
    ]:
        tile = steel if "shlem" in fn.lower() or "soldier" in fn.lower() else brocade
        _blend_fabric_onto_tf(os.path.join(base_tex, fn), os.path.join(tgt_tex, fn), (116, 28, 30), tile, 0.82, 0.56, keep_skin=False)

    # Братство Туманов (угольно-бордовый дамаск и потёртая кожа)
    for fn in [
        "Pirat_body.tf", "Pirat_rukav_top.tf", "pirat_body_01.tf", "pirat_arm_top_01.tf",
        "pirat_body_03.tf", "pirat_arm_top_02.tf", "Ulsson_Body.tf", "Ulsson_Arm_bottom.tf",
    ]:
        _blend_fabric_onto_tf(os.path.join(base_tex, fn), os.path.join(tgt_tex, fn), (62, 36, 44), leather if "pirat" in fn.lower() else brocade, 0.78, 0.54, keep_skin=True)


def rebuild_map_animated_flags_and_rect(base_game_dir: str, target_game_dir: str):
    """Перерисовывает все 20 анимированных флажков на карте (IMAGES/MAP/flags/gerb0..3-0..4.tga) под 4 новые силы
    и настраивает map_rect в INI/map.ini под 1600x900 16:9!"""
    base_fdir = os.path.join(base_game_dir, "RESOURCE", "IMAGES", "MAP", "flags")
    tgt_fdir = os.path.join(target_game_dir, "RESOURCE", "IMAGES", "MAP", "flags")
    os.makedirs(tgt_fdir, exist_ok=True)

    for slot, fac in FACTIONS.items():
        banner = make_banner_tex(128, fac.primary_rgb, fac.accent_rgb, fac.emblem)
        for frame in range(5):
            ref = os.path.join(base_fdir, f"gerb{slot}-{frame}.tga")
            if os.path.exists(ref):
                ref_im = Image.open(ref)
                w, h = ref_im.size
            else:
                w, h = 32, 32
            canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            dr = ImageDraw.Draw(canvas)
            dr.rectangle([2, 2, 4, h - 2], fill=(210, 175, 86, 255))
            fw = max(12, w - 7)
            fh = max(10, int(h * 0.56))
            flag_small = banner.resize((fw, fh), Image.Resampling.LANCZOS).convert("RGBA")
            farr = np.asarray(flag_small, dtype=np.uint8)
            carr = np.asarray(canvas, dtype=np.uint8).copy()
            for x in range(fw):
                dy = int(round(math.sin(x * 0.35 + frame * 1.25) * 2.0))
                y_start = max(1, min(h - fh - 1, 3 + dy))
                carr[y_start : y_start + fh, 5 + x, :] = farr[:, x, :]
            out_tga = encode_tga_16(Image.fromarray(carr, "RGBA"))
            open(os.path.join(tgt_fdir, f"gerb{slot}-{frame}.tga"), "wb").write(out_tga)

    map_ini = os.path.join(target_game_dir, "RESOURCE", "INI", "map.ini")
    if os.path.exists(map_ini):
        txt = open(map_ini, "rb").read().decode("cp1251", "replace")
        txt = txt.replace("map_rect\t= 0,0,500,484", "map_rect\t= 0,0,592,482")
        txt = txt.replace("map_rect\t= 0,0,596,484", "map_rect\t= 0,0,592,482")
        open(map_ini, "wb").write(txt.encode("cp1251", "replace"))


def _load_serif(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    for p in (
        r"C:\Windows\Fonts\georgiaz.ttf" if bold else r"C:\Windows\Fonts\georgia.ttf",
        r"C:\Windows\Fonts\palab.ttf" if bold else r"C:\Windows\Fonts\pala.ttf",
    ):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def build_ui_screens(target_game_dir: str, menu_art_path: str | None, ui_bg_path: str | None):
    """Собирает новое главное меню (menu-fon-russian.tga) и фоны всех UI-экранов в нативном 16-bit ARGB1555 TGA."""
    fons_dir = os.path.join(target_game_dir, "RESOURCE", "IMAGES", "FONS")
    os.makedirs(fons_dir, exist_ok=True)

    if menu_art_path and os.path.exists(menu_art_path):
        menu_im = Image.open(menu_art_path).convert("RGB").resize((1024, 768), Image.Resampling.LANCZOS)
    else:
        menu_im = Image.new("RGB", (1024, 768), (28, 42, 54))

    overlay = Image.new("RGBA", (1024, 768), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for y in range(195):
        a = int(175 * (1.0 - y / 195.0))
        od.line([(0, y), (1024, y)], fill=(12, 16, 24, a))
    od.rectangle([6, 6, 1017, 761], outline=(196, 152, 68, 220), width=4)
    od.rectangle([13, 13, 1010, 754], outline=(112, 82, 36, 180), width=2)

    menu_rgba = Image.alpha_composite(menu_im.convert("RGBA"), overlay)
    md = ImageDraw.Draw(menu_rgba)
    f_big = _load_serif(66, bold=True)
    f_sub = _load_serif(28, bold=True)
    title = "КОРСАРЫ II"
    subtitle = "ЗОЛОТОЙ ПРЕДЕЛ"
    for ox, oy in ((-3, 3), (3, 3), (0, 4), (-2, -2), (2, -2)):
        md.text((512 + ox, 54 + oy), title, font=f_big, fill=(18, 12, 6, 235), anchor="mm")
    md.text((512, 54), title, font=f_big, fill=(246, 206, 98, 255), anchor="mm")

    md.line([(295, 98), (729, 98)], fill=(230, 186, 82, 230), width=2)
    for ox, oy in ((-2, 2), (2, 2), (0, 2)):
        md.text((512 + ox, 122 + oy), subtitle, font=f_sub, fill=(16, 12, 8, 240), anchor="mm")
    md.text((512, 122), subtitle, font=f_sub, fill=(232, 224, 196, 255), anchor="mm")

    f_hint = _load_serif(15, bold=True)
    bar = Image.new("RGBA", (1024, 768), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bar)
    bd.rectangle([24, 728, 1000, 758], fill=(10, 14, 22, 205), outline=(196, 152, 68, 210), width=1)
    hint_txt = "WASD: ход/паруса  |  Shift: бег  |  E / Пробел: вход и диалог  |  В море: Enter - КАРТА / Порт  |  F1: Журнал"
    bd.text((512, 743), hint_txt, font=f_hint, fill=(244, 228, 182, 255), anchor="mm")
    menu_rgba = Image.alpha_composite(menu_rgba, bar)

    menu_tga = encode_tga_16(menu_rgba.convert("RGB"))
    for fn in ("menu-fon-russian.tga", "menu-fon.tga"):
        p = os.path.join(fons_dir, fn)
        if os.path.exists(p) or fn == "menu-fon-russian.tga":
            open(p, "wb").write(menu_tga)

    if ui_bg_path and os.path.exists(ui_bg_path):
        bg_im = Image.open(ui_bg_path).convert("RGB").resize((1024, 768), Image.Resampling.LANCZOS)
        bg_tga = encode_tga_16(bg_im)
        for fn in ("loadsave-fon.tga", "options-fon.tga", "controls-fon.tga", "credits-fon-russian.tga", "logbook-fon.tga"):
            p = os.path.join(fons_dir, fn)
            if os.path.exists(p):
                open(p, "wb").write(bg_tga)

    iface = os.path.join(target_game_dir, "RESOURCE", "TEXTS", "RUSSIAN", "INI", "interface.ini")
    if os.path.exists(iface):
        txt = open(iface, "rb").read().decode("cp1251", "replace")
        out_l = []
        for ln in txt.splitlines():
            if ln.strip().startswith("MenuTitle"):
                out_l.append("MenuTitle\t=  ")
            else:
                out_l.append(ln)
        open(iface, "wb").write(("\r\n".join(out_l) + "\r\n").encode("cp1251", "replace"))


if __name__ == "__main__":
    base = str(Path(__file__).resolve().parent.parent.parent / "Game")
    target = sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).resolve().parent.parent / "Game")
    menu_art = sys.argv[2] if len(sys.argv) > 2 else None
    ui_bg = sys.argv[3] if len(sys.argv) > 3 else None
    rework_all_character_textures(base, target)
    rebuild_map_animated_flags_and_rect(base, target)
    build_ui_screens(target, menu_art, ui_bg)
    print("CHARACTER HD TEXTURES, ACCESSORY ATLASES, FLAGS & UI SCREENS BUILT!")
