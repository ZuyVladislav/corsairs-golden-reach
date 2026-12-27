"""Ремастер 2D-арта интерфейса, портрета капитана, экранов загрузки, абордажных панелей
и HD-текстур каюты абордажа (kayuta.cff) и арены штурма форта (Fortus.CfF).

Сохраняет точные координаты пергаментных панелей/таблиц оригинальных FONS/*.tga (16-bit ARGB1555),
заменяя старые размытые фоны 2000 года на новые живописные картины «Золотого Предела»!
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from tf_codec import encode_tga_16, read_tf, write_tf, write_tf_transparent

UI_ART_DIR = ROOT_DIR / "Assets" / "ui_art"
TEX_ART_DIR = ROOT_DIR / "Assets" / "textures"


def _fit_cover(im: Image.Image, tw: int, th: int) -> Image.Image:
    w, h = im.size
    sc = max(tw / float(w), th / float(h))
    nw, nh = int(round(w * sc)), int(round(h * sc))
    r = im.resize((nw, nh), Image.Resampling.LANCZOS)
    x0, y0 = (nw - tw) // 2, (nh - th) // 2
    return r.crop((x0, y0, x0 + tw, y0 + th))


def _upgrade_portrait(base_game: Path, target_game: Path) -> None:
    """Обновляет IMAGES/FACES/ourface.tga (256x256) новым портретом капитана в родной золотой рамке."""
    art_p = UI_ART_DIR / "portrait_nicolas.jpg"
    orig_p = base_game / "RESOURCE" / "IMAGES" / "FACES" / "ourface.tga"
    dst_p = target_game / "RESOURCE" / "IMAGES" / "FACES" / "ourface.tga"
    if not art_p.is_file() or not orig_p.is_file():
        return
    orig = Image.open(orig_p).convert("RGBA")
    w, h = orig.size
    art = _fit_cover(Image.open(art_p).convert("RGB"), w - 16, h - 16)
    art = ImageEnhance.Contrast(art).enhance(1.06)
    art = ImageEnhance.Sharpness(art).enhance(1.15)
    out = orig.copy()
    out.paste(art.convert("RGBA"), (8, 8))
    # Поверх возвращаем родную золотую окантовку шириной 9px по периметру
    orig_arr = np.asarray(orig)
    out_arr = np.asarray(out).copy()
    b = 9
    out_arr[:b, :, :] = orig_arr[:b, :, :]
    out_arr[-b:, :, :] = orig_arr[-b:, :, :]
    out_arr[:, :b, :] = orig_arr[:, :b, :]
    out_arr[:, -b:, :] = orig_arr[:, -b:, :]
    final = Image.fromarray(out_arr, "RGBA")
    dst_p.write_bytes(encode_tga_16(final, opaque_bit=0))
    print(f"  [UI-ART] Updated portrait {dst_p.name} ({w}x{h})")


def _smart_composite_fon(
    orig_rgb: Image.Image,
    bg_art: Image.Image,
    *,
    preserve_panels: bool = True,
    bg_brightness: float = 0.76,
    min_panel_area: int = 11000,
    strict_warm_parchment: bool = False,
) -> Image.Image:
    """Композитит новую живописную картину на фон 1024x768, аккуратно сохраняя ТОЛЬКО настоящие
    крупные пергаментные таблицы/панели и золотые рамки интерфейса из оригинала (без случайных
    островков вроде белых парусов на shipyard-fon!)."""
    import cv2

    w, h = orig_rgb.size
    bg = _fit_cover(bg_art.convert("RGB"), w, h)
    bg = ImageEnhance.Brightness(bg).enhance(bg_brightness)
    bg = ImageEnhance.Color(bg).enhance(1.08)

    if not preserve_panels:
        out = bg.copy()
        dr = ImageDraw.Draw(out)
        dr.rectangle((3, 3, w - 4, h - 4), outline=(198, 156, 74), width=3)
        dr.rectangle((8, 8, w - 9, h - 9), outline=(92, 66, 28), width=1)
        return out

    o = np.asarray(orig_rgb, dtype=np.float32)
    b = np.asarray(bg, dtype=np.float32)

    if strict_warm_parchment:
        # Для shipyard-fon: отсекаем нейтральные серо-белые чертежи/паруса на стене (у пергамента R-B > 25, G-B > 10!)
        is_parchment = (
            (o[:, :, 0] > 128) & (o[:, :, 1] > 98) & (o[:, :, 2] > 60)
            & ((o[:, :, 0] - o[:, :, 2]) > 24) & ((o[:, :, 1] - o[:, :, 2]) > 10)
        )
        m_bin = cv2.morphologyEx(is_parchment.astype(np.uint8) * 255, cv2.MORPH_CLOSE, np.ones((11, 11), np.uint8))
        # Оставляем только крупные прямоугольные панели (area >= min_panel_area) и добавляем 6px на родную рамку панели
        n_cc, cc_lab, cc_stats, _ = cv2.connectedComponentsWithStats((m_bin > 127).astype(np.uint8), connectivity=8)
        filtered = np.zeros_like(m_bin)
        for lbl in range(1, n_cc):
            if int(cc_stats[lbl, cv2.CC_STAT_AREA]) >= min_panel_area:
                filtered[cc_lab == lbl] = 255
        filtered = cv2.dilate(filtered, np.ones((11, 11), np.uint8), iterations=1)
    else:
        is_parchment = (o[:, :, 0] > 122) & (o[:, :, 1] > 98) & (o[:, :, 2] > 65) & (o[:, :, 0] >= o[:, :, 2] - 4)
        is_gold_frame = (o[:, :, 0] > 145) & (o[:, :, 1] > 110) & (o[:, :, 2] < 95) & ((o[:, :, 0] - o[:, :, 2]) > 45)
        mask = (is_parchment | is_gold_frame).astype(np.uint8) * 255

        m_im = Image.fromarray(mask, "L")
        m_closed = m_im.filter(ImageFilter.MaxFilter(25)).filter(ImageFilter.MinFilter(17))
        m_clean = m_closed.filter(ImageFilter.MinFilter(9)).filter(ImageFilter.MaxFilter(11))

        m_bin = (np.asarray(m_clean) > 127).astype(np.uint8)
        n_cc, cc_lab, cc_stats, _ = cv2.connectedComponentsWithStats(m_bin, connectivity=8)
        filtered = np.zeros_like(m_bin)
        for lbl in range(1, n_cc):
            if int(cc_stats[lbl, cv2.CC_STAT_AREA]) >= min_panel_area:
                filtered[cc_lab == lbl] = 255

    m_soft = Image.fromarray(filtered, "L").filter(ImageFilter.GaussianBlur(2.0))
    alpha = (np.asarray(m_soft, dtype=np.float32) / 255.0)[:, :, None]

    coverage = float(alpha.mean())
    if coverage < 0.05:
        comp = b
    else:
        # Слегка приглушаем и утепляем пергамент, чтобы тёмный текст на панелях читался идеально
        o_enh = np.clip(o * np.array([0.99, 0.96, 0.90], dtype=np.float32), 0, 255)
        comp = o_enh * alpha + b * (1.0 - alpha)

    out = Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), "RGB")
    dr = ImageDraw.Draw(out)
    dr.rectangle((2, 2, w - 3, h - 3), outline=(186, 146, 72), width=2)
    return out


def _replace_logbook_crests(logbook_im: Image.Image, target_game: Path) -> Image.Image:
    """Заменяет 3 устаревших герба 1-й части (Англия/Франция/Испания) на левых закладках книги logbook-fon.tga
    на новые гербы держав «Золотого Предела» (Золотой Синдикат, Лига Маяков, Железная Армада)."""
    g_dir = target_game / "RESOURCE" / "IMAGES" / "GOODS" / "GOODS"
    # Точные пиксельные координаты 3 старых щитов-закладок в оригинальном logbook-fon.tga (1024x768)
    slots = [
        ("Gerb-cl.tga", (26, 184, 108, 302)),   # Верхняя закладка: Золотой Синдикат (Nation 0)
        ("Gerb-ue.tga", (26, 330, 108, 446)),   # Средняя закладка: Лига Маяков (Nation 2)
        ("gerb-ia.tga", (26, 474, 108, 594)),   # Нижняя закладка: Железная Армада (Nation 3)
    ]
    out = logbook_im.convert("RGBA")
    dr = ImageDraw.Draw(out)
    for fn, (x0, y0, x1, y1) in slots:
        cp = g_dir / fn
        if not cp.is_file():
            continue
        # Аккуратно перекрываем старый щит тёмной кожей книжной закладки с тонким золотым кантом
        dr.rectangle((x0, y0, x1, y1), fill=(32, 20, 14, 255), outline=(128, 94, 42, 255), width=2)
        dr.rectangle((x0 + 3, y0 + 3, x1 - 3, y1 - 3), outline=(72, 48, 22, 255), width=1)
        crest = Image.open(cp).convert("RGBA")
        bw, bh = (x1 - x0) - 10, (y1 - y0) - 10
        crest.thumbnail((bw, bh), Image.Resampling.LANCZOS)
        px = x0 + 5 + (bw - crest.width) // 2
        py = y0 + 5 + (bh - crest.height) // 2
        out.alpha_composite(crest, (px, py))
    return out.convert("RGB")


def _upgrade_fons(base_game: Path, target_game: Path) -> int:
    """Перерисовывает все 14 игровых фонов FONS/*.tga (не трогая menu-fon-russian.tga и map-fon.tga)."""
    harbor = Image.open(UI_ART_DIR / "fon_harbor_sunset.jpg").convert("RGB")
    battle = Image.open(UI_ART_DIR / "fon_boarding_battle.jpg").convert("RGB")
    desk = Image.open(UI_ART_DIR / "fon_captain_desk.jpg").convert("RGB")

    plan = {
        "loadsave-fon.tga":        (harbor, True,  0.74),
        "options-fon.tga":         (harbor, False, 0.58),
        "controls-fon.tga":        (harbor, True,  0.74),
        "credits-fon-russian.tga": (harbor, False, 0.68),
        "ransack-fon.tga":         (battle, True,  0.74),
        "ransack-ship-fon.tga":    (battle, True,  0.74),
        "trade-fon.tga":           (desk,   True,  0.76),
        "shipyard-fon.tga":        (harbor, True,  0.74),
        "logbook-fon.tga":         (desk,   True,  0.76),
        "schest-fon.tga":          (desk,   True,  0.76),
        "sgoods-fon.tga":          (desk,   True,  0.76),
        "sship-fon.tga":           (harbor, True,  0.74),
        "sstuff-fon.tga":          (desk,   True,  0.76),
        "mes_fon.tga":             (desk,   True,  0.72),
    }

    done = 0
    for fn, (art, keep_panels, bg_br) in plan.items():
        src = base_game / "RESOURCE" / "IMAGES" / "FONS" / fn
        dst = target_game / "RESOURCE" / "IMAGES" / "FONS" / fn
        if not src.is_file():
            continue
        orig_rgb = Image.open(src).convert("RGB")
        res = _smart_composite_fon(
            orig_rgb,
            art,
            preserve_panels=keep_panels,
            bg_brightness=bg_br,
            strict_warm_parchment=(fn == "shipyard-fon.tga"),
        )
        if fn == "logbook-fon.tga":
            res = _replace_logbook_crests(res, target_game)
        dst.write_bytes(encode_tga_16(res, opaque_bit=0))
        done += 1
    print(f"  [UI-ART] Upgraded {done} FONS/*.tga screens in 16-bit ARGB1555")
    return done


def _upgrade_loading_and_boarding_ui(base_game: Path, target_game: Path) -> None:
    """Обновляет плашки загрузки loading0..2.tga и шкалы абордажа TEXTURES/boarding/brd_left/right.tf."""
    font = None
    for fp in (r"C:\Windows\Fonts\georgiab.ttf", r"C:\Windows\Fonts\timesbd.ttf", r"C:\Windows\Fonts\segoeuib.ttf"):
        if Path(fp).is_file():
            font = ImageFont.truetype(fp, 24)
            break
    if font is None:
        font = ImageFont.load_default()

    for i, dots in enumerate((".", "..", "...")):
        dst = target_game / "RESOURCE" / "IMAGES" / f"loading{i}.tga"
        im = Image.new("RGBA", (322, 50), (14, 18, 26, 255))
        dr = ImageDraw.Draw(im)
        dr.rectangle((1, 1, 320, 48), fill=(18, 22, 30, 255), outline=(212, 172, 82, 255), width=2)
        dr.rectangle((5, 5, 316, 44), outline=(112, 86, 38, 255), width=1)
        label = f"Золотой Предел{dots}"
        bb = dr.textbbox((0, 0), label, font=font)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        tx = (322 - tw) // 2
        ty = (50 - th) // 2 - 2
        dr.text((tx + 2, ty + 2), label, fill=(0, 0, 0, 255), font=font)
        dr.text((tx, ty), label, fill=(246, 214, 128, 255), font=font)
        dst.write_bytes(encode_tga_16(im, opaque_bit=0))

    # Облагораживаем шкалы абордажа brd_left.tf и brd_right.tf (alpha_mode=1 с нативной инверсией Storm 1.0!)
    for fn in ("brd_left.tf", "brd_right.tf"):
        src = base_game / "RESOURCE" / "TEXTURES" / "boarding" / fn
        dst = target_game / "RESOURCE" / "TEXTURES" / "boarding" / fn
        if src.is_file():
            im, meta = read_tf(str(src))
            rgba = im.convert("RGBA")
            rgb = ImageEnhance.Contrast(rgba.convert("RGB")).enhance(1.18)
            rgb = ImageEnhance.Color(rgb).enhance(1.22)
            rgb = ImageEnhance.Sharpness(rgb).enhance(1.30)
            if meta["has_alpha"] == 1:
                # В read_tf bit15=1 (прозрачный в Storm 1.0) прочитан как alpha=255 -> инвертируем в стандартную RGBA (255=видим)
                a_inv = Image.fromarray(255 - np.asarray(rgba.getchannel("A"), dtype=np.uint8), "L")
                out = Image.merge("RGBA", (*rgb.split(), a_inv))
                write_tf_transparent(str(dst), out, alpha_mode=1, n_mips=meta["n_mips"])
            else:
                write_tf(str(dst), rgb, has_alpha=False, n_mips=meta["n_mips"])
    print("  [UI-ART] Updated loading0..2.tga + boarding HUD bars")


def _upgrade_boarding_cabin_and_fort_textures(target_game: Path) -> int:
    """Заменяет устаревшие текстуры 2000 года в каюте абордажа (kayuta.cff) и арене штурма форта (Fortus.CfF)
    на наши фотореалистичные 512px HD-мастер-текстуры (дуб, балки, камень, черепица, железо, карта)!"""
    tex_dir = target_game / "RESOURCE" / "TEXTURES"

    def _load_src(name: str) -> Image.Image | None:
        # Сначала пробуем наши готовые .tf в target_game, затем Assets/textures/
        tf_p = tex_dir / f"{name}.tf"
        if tf_p.is_file():
            im, _ = read_tf(str(tf_p))
            return im.convert("RGB")
        for ext in (".jpg", ".png"):
            ap = TEX_ART_DIR / f"{name}{ext}"
            if ap.is_file():
                return Image.open(ap).convert("RGB")
        return None

    wood_oak = _load_src("gr_wood_oak")
    wood_dark = _load_src("gr_wood_dark")
    wood_beam = _load_src("gr_wood_beam")
    stone_warm = _load_src("gr_stone_warm")
    stone_dark = _load_src("gr_stone_dark")
    cobble = _load_src("gr_cobble")
    roof_terra = _load_src("gr_roof_terra")
    iron = _load_src("gr_iron_dark")
    gold = _load_src("gr_gold_metal")
    win_warm = _load_src("gr_window_warm")
    facade = _load_src("gr_facade_synd")
    desk_art = Image.open(UI_ART_DIR / "fon_captain_desk.jpg").convert("RGB") if (UI_ART_DIR / "fon_captain_desk.jpg").is_file() else None
    harbor_art = Image.open(UI_ART_DIR / "fon_harbor_sunset.jpg").convert("RGB") if (UI_ART_DIR / "fon_harbor_sunset.jpg").is_file() else None

    replacements: dict[str, tuple[Image.Image | None, int]] = {
        # Каюта абордажа kayuta.cff
        "paluba.tf":              (wood_oak,   512),
        "doska_main1.tf":         (wood_oak,   512),
        "stena.tf":               (wood_dark,  512),
        "Balka.tf":               (wood_beam,  512),
        "door1.tf":               (wood_dark,  512),
        "table.tf":               (wood_oak,   512),
        "mebel.tf":               (wood_dark,  512),
        "Abordage_table.tf":      (wood_oak,   512),
        "Abordage_tumba.tf":      (wood_dark,  512),
        "sunduk_side1.tf":        (wood_dark,  512),
        "sunduk_top1.tf":         (wood_dark,  512),
        "sunduk_face1.tf":        (wood_beam,  512),
        "abordage_kayuta_win.tf": (win_warm,   512),
        "gold01.tf":              (gold,       256),
        "gun.tf":                 (iron,       256),
        "karta.tf":               (desk_art,   512),
        "kartina1.tf":            (harbor_art, 512),
        # Арена штурма форта Fortus.CfF
        "O_Pirat2stena4.tf":      (stone_warm, 512),
        "O_Itk_fort_top.tf":      (stone_dark, 512),
        "O_E_most.tf":            (wood_beam,  512),
        "O_bash_fort.tf":         (stone_warm, 512),
        "O_doroga2.tf":           (cobble,     512),
        "O_cerepitsa 31.tf":      (roof_terra, 512),
        "O_cherep2.tf":           (roof_terra, 512),
        "O_dom_sheaksp.tf":       (facade,     512),
        "O_Rados_Dom.tf":         (facade,     512),
        "O_dom_2E.tf":            (facade,     512),
        "dver.tf":                (wood_dark,  512),
        "cann_optim_side.tf":     (iron,       256),
        "cann_optim_back.tf":     (iron,       256),
        "cann_back.tf":           (iron,       256),
        "cann_optim_top.tf":      (iron,       256),
    }

    cnt = 0
    for fn, (src_im, sz) in replacements.items():
        dst = tex_dir / fn
        if src_im is None or not dst.is_file():
            continue
        im = _fit_cover(src_im, sz, sz)
        write_tf(str(dst), im, has_alpha=False)
        cnt += 1
    print(f"  [BOARDING-3D] Upgraded {cnt} HD textures for boarding cabin (kayuta.cff) & fort siege (Fortus.CfF)")
    return cnt


def _nine_slice_resize(
    src_rgb: Image.Image,
    tw: int,
    th: int,
    *,
    left: int,
    right: int,
    top: int,
    bottom: int,
    preserve_colorkey: bool = False,
) -> Image.Image:
    """Чёткий 9-slice ресайз UI-спрайтов (кнопок и лент) без мыла на углах и рамках.
    При preserve_colorkey=True сохраняет строгий 0x0000 на прозрачных вырезах хвоста ласточки
    и гарантирует отсутствие случайного (0,0,0) внутри видимой части спрайта."""
    w, h = src_rgb.size
    arr = np.asarray(src_rgb.convert("RGB"), dtype=np.uint8)

    if preserve_colorkey:
        # В оригинальных лентах Storm 1.0 прозрачные вырезы по бокам имеют RGB==(0,0,0)
        is_ck = (arr[:, :, 0] < 8) & (arr[:, :, 1] < 8) & (arr[:, :, 2] < 8)
        # Заполняем вырезы ближайшим цветом ленты перед ресайзом RGB, чтобы LANCZOS не тянул чёрный ореол!
        fill_rgb = arr.copy()
        mid_col = arr[h // 2, w // 2]
        fill_rgb[is_ck] = mid_col
        src_clean = Image.fromarray(fill_rgb, "RGB")
        mask_im = Image.fromarray((~is_ck).astype(np.uint8) * 255, "L")
    else:
        src_clean = src_rgb.convert("RGB")
        mask_im = None

    def _slice_comp(im: Image.Image, resamp: Image.Resampling) -> Image.Image:
        out = Image.new(im.mode, (tw, th))
        l = min(left, w // 3, tw // 3)
        r = min(right, w // 3, tw // 3)
        t = min(top, h // 3, th // 3)
        b = min(bottom, h // 3, th // 3)
        mw_src, mh_src = w - l - r, h - t - b
        mw_dst, mh_dst = tw - l - r, th - t - b

        # Для лент по вертикали чуть масштабируем высоту с сохранением острых кромок (t, b)
        # 4 угла — 1:1 (или масштаб для боковых вырезов ленты по высоте)
        patches = [
            ((0, 0, l, t),             (0, 0, l, t)),
            ((l, 0, w - r, t),         (l, 0, tw - r, t)),
            ((w - r, 0, w, t),         (tw - r, 0, tw, t)),
            ((0, t, l, h - b),         (0, t, l, th - b)),
            ((l, t, w - r, h - b),     (l, t, tw - r, th - b)),
            ((w - r, t, w, h - b),     (tw - r, t, tw, th - b)),
            ((0, h - b, l, h),         (0, th - b, l, th)),
            ((l, h - b, w - r, h),     (l, th - b, tw - r, th)),
            ((w - r, h - b, w, h),     (tw - r, th - b, tw, th)),
        ]
        for sbox, dbox in patches:
            sw, sh = sbox[2] - sbox[0], sbox[3] - sbox[1]
            dw, dh = dbox[2] - dbox[0], dbox[3] - dbox[1]
            if sw <= 0 or sh <= 0 or dw <= 0 or dh <= 0:
                continue
            crop = im.crop(sbox)
            if (sw, sh) != (dw, dh):
                crop = crop.resize((dw, dh), resamp)
            out.paste(crop, (dbox[0], dbox[1]))
        return out

    res = _slice_comp(src_clean, Image.Resampling.LANCZOS)
    res = ImageEnhance.Sharpness(res).enhance(1.14)
    res_arr = np.asarray(res, dtype=np.uint8).copy()

    if preserve_colorkey and mask_im is not None:
        # Для лент масштабируем боковые вырезы по высоте плавно с порогом 128, чтобы ласточкин хвост был бритвенно острым
        m_out = np.asarray(_slice_comp(mask_im, Image.Resampling.BILINEAR), dtype=np.uint8) >= 128
        # Защита видимых пикселей ленты от случайного попадания в color-key 0x0000 (в 1555: >= 8 хотя бы в одном канале)
        vis_black = m_out & (res_arr[:, :, 0] < 8) & (res_arr[:, :, 1] < 8) & (res_arr[:, :, 2] < 8)
        res_arr[vis_black] = np.array([12, 8, 8], dtype=np.uint8)
        # Строгий (0,0,0) снаружи маски (прозрачные вырезы)
        res_arr[~m_out] = 0
    else:
        # Кнопки полностью непрозрачны — гарантируем отсутствие 0x0000
        too_dark = (res_arr[:, :, 0] < 8) & (res_arr[:, :, 1] < 8) & (res_arr[:, :, 2] < 8)
        res_arr[too_dark] = np.array([12, 8, 8], dtype=np.uint8)

    return Image.fromarray(res_arr, "RGB")


def _upgrade_ribbons_and_buttons(base_game: Path, target_game: Path) -> int:
    """Пересобирает ленточки (FRAMES/*.tga) и кнопки (BUTTONS/*.tga, STATUS/bsmall-*.tga) в чётком
    9-slice размере под 1600x900, плюс создаёт широкую золотую ленточку m_titles_ship.tga (360x30)
    для Верфи/Корабля, чтобы ВСЕ 50 названий кораблей (вкл. 24-символьные) помещались с большим запасом!
    НЕ трогает opt_scroll.tga (используется как ползунок 223x21 в Options)."""
    cnt = 0

    # 1. Ленты заголовков (с сохранением color-key 0x0000 на вырезах хвоста ласточки)
    ribbons = [
        ("RESOURCE/IMAGES/FRAMES/m_titles.tga",      "RESOURCE/IMAGES/FRAMES/m_titles.tga",      240, 28, 16, 16, 3, 3),
        ("RESOURCE/IMAGES/FRAMES/m_titles.tga",      "RESOURCE/IMAGES/FRAMES/m_titles_ship.tga", 360, 30, 16, 16, 3, 3),
        ("RESOURCE/IMAGES/FRAMES/m__n_titles.tga",   "RESOURCE/IMAGES/FRAMES/m__n_titles.tga",   204, 28, 16, 16, 3, 3),
        ("RESOURCE/IMAGES/FRAMES/m_titles_map.tga",  "RESOURCE/IMAGES/FRAMES/m_titles_map.tga",  220, 28, 16, 16, 3, 3),
    ]
    for src_rel, dst_rel, tw, th, l, r, t, b in ribbons:
        src = base_game / src_rel
        dst = target_game / dst_rel
        if not src.is_file():
            continue
        im = Image.open(src).convert("RGB")
        out = _nine_slice_resize(im, tw, th, left=l, right=r, top=t, bottom=b, preserve_colorkey=True)
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(encode_tga_16(out, opaque_bit=0))
        cnt += 1

    # 2. Кнопки (9-slice укрупнение под 1600x900 и 800x600 без наложения кнопок и наезда на рамки)
    btn_specs = [
        ("RESOURCE/IMAGES/BUTTONS", "bsmall",         88, 26,  8,  8, 4, 4),
        ("RESOURCE/IMAGES/STATUS",  "bsmall",         88, 26,  8,  8, 4, 4),
        ("RESOURCE/IMAGES/BUTTONS", "button",        156, 46, 22, 22, 9, 9),
        ("RESOURCE/IMAGES/BUTTONS", "button-status", 148, 44, 20, 20, 9, 9),
        ("RESOURCE/IMAGES/MAP",     "button",        156, 46, 22, 22, 9, 9),
    ]
    for folder, prefix, tw, th, l, r, t, b in btn_specs:
        for state in ("nor", "hi", "down", "dis"):
            src = base_game / folder / f"{prefix}-{state}.tga"
            dst = target_game / folder / f"{prefix}-{state}.tga"
            if not src.is_file():
                continue
            im = Image.open(src).convert("RGB")
            out = _nine_slice_resize(im, tw, th, left=l, right=r, top=t, bottom=b, preserve_colorkey=False)
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(encode_tga_16(out, opaque_bit=0))
            cnt += 1

    print(f"  [UI-ART] Upgraded {cnt} crisp 9-slice ribbons & buttons (incl. m_titles_ship.tga 360x30)")
    return cnt


def main() -> int:
    base = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent.parent / "Game"
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else (ROOT_DIR / "Game")
    _upgrade_portrait(base, target)
    _upgrade_fons(base, target)
    _upgrade_ribbons_and_buttons(base, target)
    _upgrade_loading_and_boarding_ui(base, target)
    _upgrade_boarding_cabin_and_fort_textures(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
