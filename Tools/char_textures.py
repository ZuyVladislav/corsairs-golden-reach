"""Перерисовка 3D-текстур (.tf) персонажей, униформ 4 новых сил, анимированных флажков на карте
и экранов UI/Главного меню «Корсары: Золотой Предел»."""
from __future__ import annotations

import math
import os
import sys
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


def _tint_fabric_tf(src_path: str, dst_path: str, target_rgb: tuple[int, int, int], strength: float = 0.72, keep_skin: bool = False):
    """Тонирует ткань 3D-текстуры персонажа в новый фирменный цвет, сохраняя светотень складок и фактуру!"""
    if not os.path.exists(src_path):
        return
    im, meta = read_tf(src_path)
    arr = np.asarray(im.convert("RGB"), dtype=np.float32)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0

    # Вычисляем новый окрашенный слой с сохранением контраста светотени
    new_arr = np.zeros_like(arr)
    for ch in range(3):
        new_arr[:, :, ch] = np.clip(target_rgb[ch] * (0.22 + 1.18 * lum), 0, 255)

    mask = np.full(r.shape, strength, dtype=np.float32)
    if keep_skin:
        # Оставляем открытую кожу и золотые детали нетронутыми
        is_skin = (r > 135) & (r > g + 18) & (g > b + 6) & (b < 165)
        mask = np.where(is_skin, 0.08, mask)

    out = np.clip(arr * (1.0 - mask[:, :, None]) + new_arr * mask[:, :, None], 0, 255).astype(np.uint8)
    write_tf(dst_path, Image.fromarray(out, "RGB"), has_alpha=bool(meta["has_alpha"]), n_mips=meta["n_mips"])


def _rework_hero_textures(base_tex_dir: str, target_tex_dir: str):
    """Преображает повзрослевшего Николаса Шарпа: тёмно-синий капитанский камзол с золотом, тёмные брюки, лёгкая бородка."""
    # Камзол/тело и рукава -> благородный морской индиго-стальной цвет (уходим от детской белой рубахи!)
    for fn, col, st in [
        ("hero_body.tf",       (26, 52, 84),  0.78),
        ("hero_arm_top.tf",    (26, 52, 84),  0.80),
        ("hero_arm_bottom.tf", (32, 60, 94),  0.76),
        ("hero_leg_top.tf",    (42, 36, 34),  0.72),
        ("hero_leg_bottom.tf", (36, 28, 24),  0.65),
        ("hero_foot.tf",       (32, 24, 20),  0.60),
    ]:
        _tint_fabric_tf(os.path.join(base_tex_dir, fn), os.path.join(target_tex_dir, fn), col, strength=st, keep_skin=False)

    # Лицо повзрослевшего Николаса: чуть более загорелый тон, лёгкая тёмная бородка/щетина по нижней челюсти
    hsrc = os.path.join(base_tex_dir, "hero_head.tf")
    if os.path.exists(hsrc):
        im, meta = read_tf(hsrc)
        im = ImageEnhance.Contrast(im.convert("RGB")).enhance(1.12)
        arr = np.asarray(im, dtype=np.float32)
        h, w, _ = arr.shape
        # Лёгкое затемнение нижней части лица (щетина) и более глубокий загар
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32) / float(h)
        stubble = np.clip((yy - 0.56) * 3.5, 0.0, 1.0) * np.clip(1.0 - np.abs(xx - 0.5) * 2.8, 0.0, 1.0)
        arr[:, :, 0] = np.clip(arr[:, :, 0] * (1.0 - 0.24 * stubble), 0, 255)
        arr[:, :, 1] = np.clip(arr[:, :, 1] * (1.0 - 0.28 * stubble), 0, 255)
        arr[:, :, 2] = np.clip(arr[:, :, 2] * (1.0 - 0.30 * stubble), 0, 255)
        write_tf(os.path.join(target_tex_dir, "hero_head.tf"), Image.fromarray(arr.astype(np.uint8), "RGB"), has_alpha=bool(meta["has_alpha"]), n_mips=meta["n_mips"])


def _rework_beltrop_to_corvin(base_tex_dir: str, target_tex_dir: str):
    """Полностью меняет бывшего Белтропа в Архилоцмана Корвина Вейла (угольно-багровый кафтан, повязка на глаз, седая борода!)."""
    for fn, col, st in [
        ("bell_body.tf",    (72, 24, 30), 0.85),
        ("bell_arm_top.tf", (38, 34, 42), 0.84),
        ("bell_arm_bot.tf", (78, 28, 34), 0.82),
        ("bell_leg_top.tf", (32, 30, 36), 0.82),
        ("bell_leg_bot.tf", (26, 24, 28), 0.80),
        ("bell_foot.tf",    (22, 20, 22), 0.78),
    ]:
        _tint_fabric_tf(os.path.join(base_tex_dir, fn), os.path.join(target_tex_dir, fn), col, strength=st)

    # Лицо Корвина Вейла (bell_head.tf): 3D-повязка на один глаз добавлена в Blender, а на текстуре даём суровый морской загар и шрам на щеке
    bsrc = os.path.join(base_tex_dir, "bell_head.tf")
    if os.path.exists(bsrc):
        im, meta = read_tf(bsrc)
        rgb = im.convert("RGB")
        w, h = rgb.size
        dr = ImageDraw.Draw(rgb)
        # Выразительный тонкий шрам на щеке и потемневшая седая бородка
        dr.line([(int(w * 0.18), int(h * 0.54)), (int(w * 0.36), int(h * 0.68))], fill=(142, 74, 62), width=max(2, w // 256))
        arr = np.asarray(rgb, dtype=np.float32)
        arr[:, :, 0] = np.clip(arr[:, :, 0] * 0.94, 0, 255)
        arr[:, :, 1] = np.clip(arr[:, :, 1] * 0.85, 0, 255)
        arr[:, :, 2] = np.clip(arr[:, :, 2] * 0.78, 0, 255)
        write_tf(os.path.join(target_tex_dir, "bell_head.tf"), Image.fromarray(arr.astype(np.uint8), "RGB"), has_alpha=bool(meta["has_alpha"]), n_mips=meta["n_mips"])


def rework_all_character_textures(base_game_dir: str, target_game_dir: str):
    base_tex = os.path.join(base_game_dir, "RESOURCE", "TEXTURES")
    tgt_tex = os.path.join(target_game_dir, "RESOURCE", "TEXTURES")

    _rework_hero_textures(base_tex, tgt_tex)
    _rework_beltrop_to_corvin(base_tex, tgt_tex)

    # Униформы 4 новых сил:
    # 0 = Золотой Синдикат (бирюзово-изумрудные с золотом)
    for fn in [
        "sol-ehg-body.tf", "sol-eng-arm-top.tf", "sol-eng-arm-bot.tf",
        "Hub_Eng_Body.tf", "Hub_Eng_Arm_top.tf", "Hub_Eng_Arm_bottom.tf",
        "Hub_Eng_Body1.tf", "Hub_Eng_Arm_top1.tf", "Hub_Eng_Arm_bottom1.tf",
        "admiral-body.tf", "admiral-arm-top.tf", "admiral-arm-bot.tf",
    ]:
        _tint_fabric_tf(os.path.join(base_tex, fn), os.path.join(tgt_tex, fn), (22, 92, 90), 0.78)
    # 2 = Лига Маяков (глубокий лазурно-серебристый)
    for fn in [
        "sol-fran-body.tf", "sol-fran-arm-top.tf", "sol-fran-arm-bot.tf",
        "Hub_Fra_Body.tf", "Hub_Fra_Arm_top.tf", "Hub_Fra_Arm_bottom.tf",
        "Hub_Fra_Body_01.tf", "Hub_Fra_Arm_top_01.tf", "Hub_Fra_Arm_bottom_01.tf",
        "maur_Body.tf", "maur_Arm_top.tf", "maur_Arm_bot.tf",
    ]:
        _tint_fabric_tf(os.path.join(base_tex, fn), os.path.join(tgt_tex, fn), (34, 68, 128), 0.76)
    # 3 = Железная Армада (тёмно-багровый + черная сталь)
    for fn in [
        "soldier_spa_body.tf", "soldier_spa_arm_top.tf", "soldier_spa_arm_bottom.tf", "soldier_spa_shlem.tf",
        "hub-spa-body.tf", "hub-spa-arm-top.tf", "hub-spa-arm-bot.tf",
        "hub-spa-body_01.tf", "hub-spa-arm-top_01.tf", "hub-spa-arm-bot_01.tf",
    ]:
        _tint_fabric_tf(os.path.join(base_tex, fn), os.path.join(tgt_tex, fn), (118, 28, 30), 0.78)
    # 1 = Братство Туманов (угольно-бордовый)
    for fn in [
        "Pirat_body.tf", "Pirat_rukav_top.tf", "pirat_body_01.tf", "pirat_arm_top_01.tf",
        "Ulsson_Body.tf", "Ulsson_Arm_bottom.tf",
    ]:
        _tint_fabric_tf(os.path.join(base_tex, fn), os.path.join(tgt_tex, fn), (56, 36, 44), 0.74)
    # Трактирщики (новый тёплый оливково-бронзовый стиль)
    for fn in [
        "Traktir_Body.tf", "Traktir_Arm_top.tf", "Traktir_Arm_bottom.tf",
        "Traktir_Body_2.tf", "Traktir_Arm_top_2.tf", "Traktir_Body_3.tf", "Traktir_Arm_top_3.tf",
    ]:
        _tint_fabric_tf(os.path.join(base_tex, fn), os.path.join(tgt_tex, fn), (84, 72, 46), 0.72)


def rebuild_map_animated_flags_and_rect(base_game_dir: str, target_game_dir: str):
    """Перерисовывает все 20 анимированных флажков на карте (IMAGES/MAP/flags/gerb0..3-0..4.tga) под 4 новые силы
    и расширяет окно карты map_rect в INI/map.ini под 1440x1080!"""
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
            # Создаём волнистый развивающийся флажок с древком и прозрачным фоном!
            canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            dr = ImageDraw.Draw(canvas)
            # Тонкое золотое древко слева
            dr.rectangle([2, 2, 4, h - 2], fill=(210, 175, 86, 255))
            # Полотнище флага с синусоидальной волной по фазе frame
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

    # На нативном крупном UI (800x600) ставим полную ширину рамки map-fon.tga (596x484) без чёрной полосы справа!
    map_ini = os.path.join(target_game_dir, "RESOURCE", "INI", "map.ini")
    if os.path.exists(map_ini):
        txt = open(map_ini, "rb").read().decode("cp1251", "replace")
        txt = txt.replace("map_rect\t= 0,0,500,484", "map_rect\t= 0,0,596,484")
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

    # 1. Главное меню (1024x768 16-bit ARGB1555)
    if menu_art_path and os.path.exists(menu_art_path):
        menu_im = Image.open(menu_art_path).convert("RGB").resize((1024, 768), Image.Resampling.LANCZOS)
    else:
        menu_im = Image.new("RGB", (1024, 768), (28, 42, 54))

    # Затемняем мягкую вертикальную полосу по центру и верхнюю шапку для идеальной читаемости логотипа и кнопок
    overlay = Image.new("RGBA", (1024, 768), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for y in range(195):
        a = int(175 * (1.0 - y / 195.0))
        od.line([(0, y), (1024, y)], fill=(12, 16, 24, a))
    # Декоративная рамка по краям экрана
    od.rectangle([6, 6, 1017, 761], outline=(196, 152, 68, 220), width=4)
    od.rectangle([13, 13, 1010, 754], outline=(112, 82, 36, 180), width=2)

    menu_rgba = Image.alpha_composite(menu_im.convert("RGBA"), overlay)
    md = ImageDraw.Draw(menu_rgba)
    f_big = _load_serif(66, bold=True)
    f_sub = _load_serif(28, bold=True)
    f_hint = _load_serif(18, bold=True)
    # Красивый рельефный заголовок «КОРСАРЫ II» и подзаголовок «ЗОЛОТОЙ ПРЕДЕЛ»
    title = "КОРСАРЫ II"
    subtitle = "ЗОЛОТОЙ ПРЕДЕЛ"
    for ox, oy in ((-3, 3), (3, 3), (0, 4), (-2, -2), (2, -2)):
        md.text((512 + ox, 54 + oy), title, font=f_big, fill=(18, 12, 6, 235), anchor="mm")
    md.text((512, 54), title, font=f_big, fill=(246, 206, 98, 255), anchor="mm")

    # Золотая декоративная черта
    md.line([(295, 98), (729, 98)], fill=(230, 186, 82, 230), width=2)
    for ox, oy in ((-2, 2), (2, 2), (0, 2)):
        md.text((512 + ox, 122 + oy), subtitle, font=f_sub, fill=(16, 12, 8, 240), anchor="mm")
    md.text((512, 122), subtitle, font=f_sub, fill=(232, 224, 196, 255), anchor="mm")

    # Чёткая и полезная подсказка управления внизу экрана (не накладывается на кнопки и края 800x600!)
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

    # 2. Фоны loadsave / options / controls / credits / logbook
    if ui_bg_path and os.path.exists(ui_bg_path):
        bg_im = Image.open(ui_bg_path).convert("RGB").resize((1024, 768), Image.Resampling.LANCZOS)
        bg_tga = encode_tga_16(bg_im)
        for fn in ("loadsave-fon.tga", "options-fon.tga", "controls-fon.tga", "credits-fon-russian.tga", "logbook-fon.tga"):
            p = os.path.join(fons_dir, fn)
            if os.path.exists(p):
                open(p, "wb").write(bg_tga)

    # 3. Очищаем старый MenuTitle поверх нашего нового логотипа в interface.ini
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
    base = r"C:\Users\vlado\Desktop\Корсары\Game"
    target = sys.argv[1] if len(sys.argv) > 1 else r"C:\Users\vlado\Desktop\Корсары\GoldenReach\Evidence\qa-poc\Game"
    menu_art = sys.argv[2] if len(sys.argv) > 2 else None
    ui_bg = sys.argv[3] if len(sys.argv) > 3 else None
    rework_all_character_textures(base, target)
    rebuild_map_animated_flags_and_rect(base, target)
    build_ui_screens(target, menu_art, ui_bg)
    print("CHARACTER TEXTURES, ANIMATED FLAGS & UI SCREENS BUILT!")
