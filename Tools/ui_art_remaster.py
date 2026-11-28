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

from tf_codec import encode_tga_16, read_tf, write_tf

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
    dst_p.write_bytes(encode_tga_16(final))
    print(f"  [UI-ART] Updated portrait {dst_p.name} ({w}x{h})")


def _smart_composite_fon(orig_rgb: Image.Image, bg_art: Image.Image, *, preserve_panels: bool = True) -> Image.Image:
    """Композитит новую живописную картину на фон 1024x768, аккуратно сохраняя пергаментные таблицы
    и золотые рамки интерфейса из оригинала (где движок рисует текст, кнопки и слоты)."""
    w, h = orig_rgb.size
    bg = _fit_cover(bg_art.convert("RGB"), w, h)
    # Мягко приглушаем и слегка виньетируем картину на фоне, чтобы текст и панели читались идеально
    bg = ImageEnhance.Brightness(bg).enhance(0.76)
    bg = ImageEnhance.Color(bg).enhance(1.08)

    if not preserve_panels:
        # Для полноэкранных фонов (credits / mes_fon) — чистый арт с тонкой золотой рамкой по краю
        out = bg.copy()
        dr = ImageDraw.Draw(out)
        dr.rectangle((3, 3, w - 4, h - 4), outline=(198, 156, 74), width=3)
        dr.rectangle((8, 8, w - 9, h - 9), outline=(92, 66, 28), width=1)
        return out

    o = np.asarray(orig_rgb, dtype=np.float32)
    b = np.asarray(bg, dtype=np.float32)

    # Пергаментные/светлые UI-панели и золотые рамки в оригинальных FONS Sea Dogs:
    # 1) Светлый тёплый пергамент (R > 128, G > 105, B > 70 и R >= B)
    # 2) Внутренние тёмно-бордовые/чёрные полосы заголовков внутри пергаментных окон (определяем по bbox панелей!)
    # 3) Тонкая рваная коричневая/чёрная обводка самого внешнего края 14px
    luma = 0.299 * o[:, :, 0] + 0.587 * o[:, :, 1] + 0.114 * o[:, :, 2]
    is_parchment = (o[:, :, 0] > 122) & (o[:, :, 1] > 98) & (o[:, :, 2] > 65) & (o[:, :, 0] >= o[:, :, 2] - 4)
    is_gold_frame = (o[:, :, 0] > 145) & (o[:, :, 1] > 110) & (o[:, :, 2] < 95) & ((o[:, :, 0] - o[:, :, 2]) > 45)
    mask = (is_parchment | is_gold_frame).astype(np.uint8) * 255

    # Морфологически замыкаем внутренние заголовки таблиц и кнопки внутри панелей (dilate -> erode)
    m_im = Image.fromarray(mask, "L")
    m_closed = m_im.filter(ImageFilter.MaxFilter(25)).filter(ImageFilter.MinFilter(17))
    # Убираем случайные мелкие островки в фоновой картине (менее ~25px)
    m_clean = m_closed.filter(ImageFilter.MinFilter(9)).filter(ImageFilter.MaxFilter(11))
    # Мягкое сглаживание границы 3px для бесшовной вклейки панелей на новый фон
    m_soft = m_clean.filter(ImageFilter.GaussianBlur(2.0))
    alpha = (np.asarray(m_soft, dtype=np.float32) / 255.0)[:, :, None]

    # Если экран не содержит светлых пергаментных панелей (маска < 12% экрана, как в controls/loadsave/options)
    # — смешиваем наш новый фон мягко на 78% с оригиналом, сохраняя всю разметку слотов/кнопок!
    coverage = float(alpha.mean())
    if coverage < 0.12:
        # Оставляем яркие элементы/рамки оригинала, а тёмный мутный фон заменяем нашей картиной
        panel_w = np.clip((luma - 55.0) / 110.0, 0.0, 0.82)[:, :, None]
        comp = b * (1.0 - panel_w * 0.65) + o * (panel_w * 0.65)
    else:
        # Слегка облагораживаем сам пергамент (чуть теплее и контрастнее)
        o_enh = np.clip(o * np.array([1.03, 1.01, 0.96], dtype=np.float32), 0, 255)
        comp = o_enh * alpha + b * (1.0 - alpha)

    out = Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), "RGB")
    # Аккуратная благородная золотая рамка по периметру экрана (в духе «Золотого Предела»)
    dr = ImageDraw.Draw(out)
    dr.rectangle((2, 2, w - 3, h - 3), outline=(186, 146, 72), width=2)
    return out


def _upgrade_fons(base_game: Path, target_game: Path) -> int:
    """Перерисовывает все 14 игровых фонов FONS/*.tga (не трогая menu-fon-russian.tga и map-fon.tga)."""
    harbor = Image.open(UI_ART_DIR / "fon_harbor_sunset.jpg").convert("RGB")
    battle = Image.open(UI_ART_DIR / "fon_boarding_battle.jpg").convert("RGB")
    desk = Image.open(UI_ART_DIR / "fon_captain_desk.jpg").convert("RGB")

    plan = {
        "loadsave-fon.tga":        (harbor, True),
        "options-fon.tga":         (harbor, True),
        "controls-fon.tga":        (harbor, True),
        "credits-fon-russian.tga": (harbor, False),
        "ransack-fon.tga":         (battle, True),
        "ransack-ship-fon.tga":    (battle, True),
        "trade-fon.tga":           (desk,   True),
        "shipyard-fon.tga":        (harbor, True),
        "logbook-fon.tga":         (desk,   True),
        "schest-fon.tga":          (desk,   True),
        "sgoods-fon.tga":          (desk,   True),
        "sship-fon.tga":           (harbor, True),
        "sstuff-fon.tga":          (desk,   True),
        "mes_fon.tga":             (desk,   False),
    }

    done = 0
    for fn, (art, keep_panels) in plan.items():
        src = base_game / "RESOURCE" / "IMAGES" / "FONS" / fn
        dst = target_game / "RESOURCE" / "IMAGES" / "FONS" / fn
        if not src.is_file():
            continue
        orig_rgb = Image.open(src).convert("RGB")
        res = _smart_composite_fon(orig_rgb, art, preserve_panels=keep_panels)
        dst.write_bytes(encode_tga_16(res))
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
        dst.write_bytes(encode_tga_16(im))

    # Облагораживаем шкалы абордажа brd_left.tf и brd_right.tf (контраст, золотистая насыщенность, сохраняя альфу!)
    for fn in ("brd_left.tf", "brd_right.tf"):
        src = base_game / "RESOURCE" / "TEXTURES" / "boarding" / fn
        dst = target_game / "RESOURCE" / "TEXTURES" / "boarding" / fn
        if src.is_file():
            im, meta = read_tf(str(src))
            rgba = im.convert("RGBA")
            rgb = ImageEnhance.Contrast(rgba.convert("RGB")).enhance(1.18)
            rgb = ImageEnhance.Color(rgb).enhance(1.22)
            rgb = ImageEnhance.Sharpness(rgb).enhance(1.30)
            out = Image.merge("RGBA", (*rgb.split(), rgba.getchannel("A")))
            write_tf(str(dst), out, has_alpha=bool(meta["has_alpha"]), n_mips=meta["n_mips"])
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


def main() -> int:
    base = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(r"C:\Users\vlado\Desktop\Корсары\Game")
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else (ROOT_DIR / "Game")
    _upgrade_portrait(base, target)
    _upgrade_fons(base, target)
    _upgrade_loading_and_boarding_ui(base, target)
    _upgrade_boarding_cabin_and_fort_textures(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
