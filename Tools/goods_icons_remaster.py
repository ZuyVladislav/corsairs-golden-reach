"""Ремастер 104 2D-иконок интерфейса (IMAGES/GOODS/):
  - 14 плашек офицеров (GOODS/OFFICERS: 7 ролей x 2 состояния, 213x54)
  - 18 плашек навыков (GOODS/SKILLS: 9 навыков x 2 состояния, 216x54)
  - 41 карточка товаров/орудий + 3 герба держав (GOODS/GOODS: 19 x 138/64 + 3 герба 108x86)
  - 31 карточка квестовых предметов и артефактов (GOODS/ITEMS: 242x181)

Все 16-bit TGA сохраняются с нативным opaque_bit=0 (100% как в оригинале Sea Dogs 1.061).
"""
from __future__ import annotations

import os
import stat
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from tf_codec import encode_tga_16, encode_tga_32

ART_DIR = ROOT_DIR / "Assets" / "goods_art"


def _write_bytes_safe(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        os.chmod(path, stat.S_IWRITE)
    path.write_bytes(data)


def _slice_grid(img: Image.Image, cols: int, rows: int, trim_frac: float = 0.032) -> list[list[Image.Image]]:
    """Нарезает ровную сетку cols x rows с аккуратной обрезкой тонких разделительных линий по краям ячейки."""
    w, h = img.size
    cw = w / cols
    ch = h / rows
    mx = cw * trim_frac
    my = ch * trim_frac
    grid: list[list[Image.Image]] = []
    for r in range(rows):
        row_cells = []
        for c in range(cols):
            x0 = int(round(c * cw + mx))
            y0 = int(round(r * ch + my))
            x1 = int(round((c + 1) * cw - mx))
            y1 = int(round((r + 1) * ch - my))
            row_cells.append(img.crop((x0, y0, x1, y1)))
        grid.append(row_cells)
    return grid


def _fit_cover(im: Image.Image, tw: int, th: int) -> Image.Image:
    w, h = im.size
    sc = max(tw / float(w), th / float(h))
    nw, nh = int(round(w * sc)), int(round(h * sc))
    r = im.resize((nw, nh), Image.Resampling.LANCZOS)
    x0, y0 = (nw - tw) // 2, (nh - th) // 2
    return r.crop((x0, y0, x0 + tw, y0 + th))


def _frame_card(art: Image.Image, tw: int, th: int, *, border_w: int = 2) -> Image.Image:
    """Вписывает иллюстрацию в чёткую золотую рамку с тёмной внутренней фаской (стиль Золотого Предела)."""
    im = _fit_cover(art.convert("RGB"), tw, th)
    im = ImageEnhance.Contrast(im).enhance(1.06)
    im = ImageEnhance.Sharpness(im).enhance(1.18)
    dr = ImageDraw.Draw(im)
    if border_w >= 2:
        dr.rectangle((0, 0, tw - 1, th - 1), outline=(112, 82, 30), width=1)
        dr.rectangle((1, 1, tw - 2, th - 2), outline=(228, 186, 86), width=1)
        dr.rectangle((2, 2, tw - 3, th - 3), outline=(42, 28, 14), width=1)
    else:
        dr.rectangle((0, 0, tw - 1, th - 1), outline=(212, 172, 78), width=1)
    return im


def _make_plaque(
    icon_art: Image.Image,
    tw: int,
    th: int,
    *,
    icon_on_left: bool,
    is_active: bool,
) -> Image.Image:
    """Собирает роскошную тёмно-бархатную плашку с золотым кантом и новым живописным портретом/иконкой
    для OFFICERS (213x54, иконка слева) и SKILLS (216x54, иконка справа).
    """
    canvas = Image.new("RGB", (tw, th), (0, 0, 0))
    dr = ImageDraw.Draw(canvas)

    # Лента плашки (высота ~26px по вертикали по центру, с фирменным вырезом-ласточкиным хвостом на свободном конце!)
    bar_y0 = 13
    bar_y1 = th - 14
    if icon_on_left:
        bx0, bx1 = 52, tw - 3
        poly = [(bx0, bar_y0), (bx1, bar_y0), (bx1 - 6, (bar_y0 + bar_y1) // 2), (bx1, bar_y1), (bx0, bar_y1)]
    else:
        bx0, bx1 = 2, tw - 53
        poly = [(bx0, bar_y0), (bx1, bar_y0), (bx1, bar_y1), (bx0, bar_y1), (bx0 + 6, (bar_y0 + bar_y1) // 2)]

    # Бархатная заливка ленты (активная — насыщенный рубиново-бронзовый + яркое золото; неактивная — приглушённый)
    fill_c = (46, 22, 18) if is_active else (28, 16, 14)
    gold_out = (242, 198, 92) if is_active else (142, 110, 52)
    gold_in = (132, 92, 34) if is_active else (74, 52, 22)
    dr.polygon(poly, fill=fill_c, outline=gold_out)
    # Внутренняя тонкая полоска в ленте
    dr.line([(bx0 + 4, bar_y0 + 2), (bx1 - 6, bar_y0 + 2)], fill=gold_in, width=1)
    dr.line([(bx0 + 4, bar_y1 - 2), (bx1 - 6, bar_y1 - 2)], fill=gold_in, width=1)

    # Квадратный медальон иконки 52x52
    isz = 52
    ix = 1 if icon_on_left else (tw - isz - 1)
    iy = (th - isz) // 2
    tile = _fit_cover(icon_art.convert("RGB"), isz - 6, isz - 6)
    if is_active:
        tile = ImageEnhance.Brightness(tile).enhance(1.12)
        tile = ImageEnhance.Color(tile).enhance(1.15)
        tile = ImageEnhance.Contrast(tile).enhance(1.10)
        tile = ImageEnhance.Sharpness(tile).enhance(1.25)
    else:
        tile = ImageEnhance.Brightness(tile).enhance(0.68)
        tile = ImageEnhance.Color(tile).enhance(0.62)
        tile = ImageEnhance.Sharpness(tile).enhance(1.10)

    # Кованая золотая рамка вокруг иконки
    dr.rectangle((ix, iy, ix + isz - 1, iy + isz - 1), fill=(36, 24, 12), outline=gold_out, width=2)
    dr.rectangle((ix + 2, iy + 2, ix + isz - 3, iy + isz - 3), outline=gold_in, width=1)
    canvas.paste(tile, (ix + 3, iy + 3))
    # Угловые золотые заклёпки
    riv = (255, 226, 138) if is_active else (160, 126, 60)
    for rx, ry in ((ix + 2, iy + 2), (ix + isz - 3, iy + 2), (ix + 2, iy + isz - 3), (ix + isz - 3, iy + isz - 3)):
        dr.point((rx, ry), fill=riv)
    return canvas


def build_officers_and_skills(target_game: Path) -> int:
    off_sheet = Image.open(ART_DIR / "sheet_officers_ai.jpg").convert("RGB")
    skl_sheet = Image.open(ART_DIR / "sheet_skills_ai.jpg").convert("RGB")
    og = _slice_grid(off_sheet, 3, 3, trim_frac=0.036)
    sg = _slice_grid(skl_sheet, 3, 3, trim_frac=0.032)

    # OFFICERS: 7 ролей -> *1.tga = неактивная (приглушённая), *2.tga = активная (яркая)!
    officers_map = [
        ("boatswain", og[0][0]),
        ("carpenter", og[0][1]),
        ("firstmate", og[0][2]),
        ("m_gunner",  og[1][0]),
        ("m_purser",  og[1][1]),
        ("s_maker",   og[1][2]),
        ("surgeon",   og[2][0]),
    ]
    off_dst = target_game / "RESOURCE" / "IMAGES" / "GOODS" / "OFFICERS"
    cnt = 0
    for stem, art in officers_map:
        im1 = _make_plaque(art, 213, 54, icon_on_left=True, is_active=False)
        im2 = _make_plaque(art, 213, 54, icon_on_left=True, is_active=True)
        _write_bytes_safe(off_dst / f"{stem}1.tga", encode_tga_16(im1, opaque_bit=0))
        _write_bytes_safe(off_dst / f"{stem}2.tga", encode_tga_16(im2, opaque_bit=0))
        cnt += 2

    # SKILLS: 9 навыков -> *1.tga = активная (яркая), *2.tga = неактивная (приглушённая)!
    skills_map = [
        ("accuracy",     sg[0][0]),
        ("combat",       sg[0][1]),
        ("commerce",     sg[0][2]),
        ("coordination", sg[1][0]),
        ("hooking",      sg[1][1]),
        ("reloadspeed",  sg[1][2]),
        ("repair",       sg[2][0]),
        ("sailing",      sg[2][1]),
        ("shielding",    sg[2][2]),
    ]
    skl_dst = target_game / "RESOURCE" / "IMAGES" / "GOODS" / "SKILLS"
    for stem, art in skills_map:
        im1 = _make_plaque(art, 216, 54, icon_on_left=False, is_active=True)
        im2 = _make_plaque(art, 216, 54, icon_on_left=False, is_active=False)
        _write_bytes_safe(skl_dst / f"{stem}1.tga", encode_tga_16(im1, opaque_bit=0))
        _write_bytes_safe(skl_dst / f"{stem}2.tga", encode_tga_16(im2, opaque_bit=0))
        cnt += 2

    # STATUS/: иконки команды (crew_icon 66x66, smallcrew 64x57, vse 87x57) и базовая плашка officer.tga (213x68)
    # Используем свободный геральдический арт og[2][2] (золотые сабли + роза ветров) и нового первого помощника og[0][2]!
    st_dst = target_game / "RESOURCE" / "IMAGES" / "STATUS"
    crew_art = og[2][2]
    _write_bytes_safe(st_dst / "crew_icon.tga", encode_tga_16(_frame_card(crew_art, 66, 66, border_w=2), opaque_bit=0))
    _write_bytes_safe(st_dst / "smallcrew.tga", encode_tga_16(_frame_card(crew_art, 64, 57, border_w=1), opaque_bit=0))
    _write_bytes_safe(st_dst / "vse.tga", encode_tga_16(_frame_card(crew_art, 87, 57, border_w=1), opaque_bit=0))
    off_default = _make_plaque(og[0][2], 213, 68, icon_on_left=True, is_active=True)
    _write_bytes_safe(st_dst / "officer.tga", encode_tga_16(off_default, opaque_bit=0))
    cnt += 4

    print(f"  [GOODS-UI] Upgraded 14 OFFICERS (213x54) + 18 SKILLS (216x54) + 4 STATUS icons = {cnt} files")
    return cnt


def _extract_crest_rgba(cell: Image.Image, tw: int, th: int) -> Image.Image:
    """Вырезает геральдический щит на прозрачном фоне 32-bit RGBA 108x86 (как Gerb-cl/ue/ia.tga).
    Чисто убирает тёмный градиентный фон и тени вокруг щита (вкл. gerb-ia Армады) без ореолов.
    """
    import cv2

    im = cell.convert("RGB")
    w, h = im.size
    arr = np.asarray(im, dtype=np.float32)
    lum = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    sat = arr.max(axis=2) - arr.min(axis=2)

    # Медиана всех 4 краёв ячейки (учитывает небольшой градиент фона)
    border_px = np.concatenate([
        arr[:8, :, :].reshape(-1, 3),
        arr[-8:, :, :].reshape(-1, 3),
        arr[:, :8, :].reshape(-1, 3),
        arr[:, -8:, :].reshape(-1, 3),
    ], axis=0)
    bg_col = np.median(border_px, axis=0)
    dist = np.sqrt(np.sum((arr - bg_col[None, None, :]) ** 2, axis=-1))

    # Фон: строго близок к цвету краёв (dist < 32) — гарантированно сохраняет тёмно-стальной контур щита Армады!
    is_bg = (dist < 32.0).astype(np.uint8)
    num_l, labels = cv2.connectedComponents(is_bg, connectivity=4)
    edge_labels = set(np.unique(np.concatenate([
        labels[0, :], labels[-1, :], labels[:, 0], labels[:, -1],
    ])))
    edge_labels.discard(0)
    bg_mask = np.isin(labels, list(edge_labels))

    fg = (~bg_mask).astype(np.uint8) * 255
    # Замыкаем тонкие тёмные участки стальной кромки щита и заливаем внутренность контура
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11)))
    nf, flab, fstats, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
    if nf > 1:
        best_c = 1 + int(np.argmax(fstats[1:, cv2.CC_STAT_AREA]))
        fg = np.where(flab == best_c, 255, 0).astype(np.uint8)
    cnts, _ = cv2.findContours(fg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if cnts:
        fg_filled = np.zeros_like(fg)
        cv2.drawContours(fg_filled, cnts, -1, 255, thickness=-1)
        fg = fg_filled

    # 2px эрозия убирает остаточную тёмную дымку вокруг контура щита, затем мягкий антиалиасинг
    fg = cv2.erode(fg, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)), iterations=1)
    a_soft = cv2.GaussianBlur(fg, (3, 3), 0.7)
    a_soft[a_soft < 24] = 0

    rgba = Image.merge("RGBA", (*im.split(), Image.fromarray(a_soft, "L")))
    bbox = rgba.getbbox()
    if bbox:
        rgba = rgba.crop(bbox)
    rgba.thumbnail((tw - 6, th - 4), Image.Resampling.LANCZOS)
    out = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    out.paste(rgba, ((tw - rgba.width) // 2, (th - rgba.height) // 2), rgba)
    return out


def build_goods_and_items(target_game: Path) -> int:
    g1 = _slice_grid(Image.open(ART_DIR / "sheet_goods1_ai.jpg").convert("RGB"), 3, 3, trim_frac=0.032)
    g2 = _slice_grid(Image.open(ART_DIR / "sheet_goods2_ai.jpg").convert("RGB"), 4, 3, trim_frac=0.028)
    i1 = _slice_grid(Image.open(ART_DIR / "sheet_items1_ai.jpg").convert("RGB"), 4, 3, trim_frac=0.028)
    i2 = _slice_grid(Image.open(ART_DIR / "sheet_items2_ai.jpg").convert("RGB"), 4, 3, trim_frac=0.028)
    i3 = _slice_grid(Image.open(ART_DIR / "sheet_items3_ai.jpg").convert("RGB"), 4, 3, trim_frac=0.028)

    # --- 1. GOODS (19 товаров x 2 размера 138/64 + 3 герба 108x86 = 41 файл) ---
    goods_map = [
        ("bombs",      g1[0][0]),
        ("cannonball", g1[0][1]),
        ("grapes",     g1[0][2]),
        ("knippel",    g1[1][0]),
        ("culverin",   g1[1][1]),
        ("demicann",   g1[1][2]),
        ("demiculv",   g1[2][0]),
        ("Planks",     g1[2][1]),
        ("Sailcloth",  g1[2][2]),
        ("rum",        g2[0][0]),
        ("wine",       g2[0][1]),
        ("chocolate",  g2[0][2]),
        ("coffee",     g2[0][3]),
        ("sugar",      g2[1][0]),
        ("tobacco",    g2[1][1]),
        ("wheat",      g2[1][2]),
        ("linen",      g2[1][3]),
        ("mahogany",   g2[2][0]),
        ("ebony",      g2[2][1]),
    ]
    g_dst = target_game / "RESOURCE" / "IMAGES" / "GOODS" / "GOODS"
    cnt = 0
    for stem, art in goods_map:
        im138 = _frame_card(art, 138, 138, border_w=2)
        im64 = _frame_card(art, 64, 64, border_w=1)
        _write_bytes_safe(g_dst / f"{stem}138.tga", encode_tga_16(im138, opaque_bit=0))
        _write_bytes_safe(g_dst / f"{stem}64.tga", encode_tga_16(im64, opaque_bit=0))
        cnt += 2

    # 3 герба 108x86 32-bit RGBA TGA (как в оригинале!): Синдикат (Gerb-cl), Лига (Gerb-ue), Армада (gerb-ia)
    crests = [
        ("Gerb-cl.tga", g2[2][2]),  # Золотой Синдикат
        ("Gerb-ue.tga", g2[2][3]),  # Лига Маяков
        ("gerb-ia.tga", i1[2][1]),  # Железная Армада
    ]
    for fn, art in crests:
        c_rgba = _extract_crest_rgba(art, 108, 86)
        _write_bytes_safe(g_dst / fn, encode_tga_32(c_rgba))
        cnt += 1

    # --- 2. ITEMS (31 предмет/артефакт 242x181, 16-bit TGA opaque_bit=0) ---
    items_map = {
        # Сюжетные артефакты «Золотого Предела»
        "medallion.tga":      i1[0][0],  # Астролябия Разлома
        "Map_Camentata.tga":  i1[0][1],  # Северное Кольцо Астролябии
        "Map_beltrop.tga":    i1[0][2],  # Западное Кольцо Астролябии
        "Map_False.tga":      i1[0][3],  # Южное Кольцо Астролябии
        "Treasure_map.tga":   i1[1][0],  # Собранная Звёздная Астролябия Предела
        "Shark_map.tga":      i1[1][1],  # Лоция Сердца Предела
        "Diary.tga":          i1[1][2],  # Кодекс Первооткрывателей
        "Logbook_open.tga":   i1[1][3],  # Раскрытый Кодекс / Судовой журнал
        "flag.tga":           i1[2][0],  # Знамя Пятого Флага
        "marque.tga":         i1[2][2],  # Хартия / Патент / Грамота
        "letter.tga":         i1[2][3],  # Секретное письмо / Шифровка Биржи
        # Инвентарь и артефакты
        "Black_mark.tga":     i2[0][0],
        "Bottle_r.tga":       i2[0][1],
        "Bottle_w.tga":       i2[0][2],
        "GreatGun.tga":       i2[0][3],
        "Quartz.tga":         i2[1][0],
        "Superior_glass.tga": i2[1][1],
        "books.tga":          i2[1][2],
        "brevno.tga":         i2[1][3],
        "dagger.tga":         i2[2][0],
        "grass.tga":          i2[2][1],
        "idol.tga":           i2[2][2],
        "papers.tga":         i2[2][3],
        # Подзорные трубы и личные вещи
        "spyglass.tga":       i3[0][0],
        "spyglass_2.tga":     i3[0][1],
        "spyglass_3.tga":     i3[0][2],
        "spyglass_4.tga":     i3[0][3],
        "ring.tga":           i3[1][0],
        "sack.tga":           i3[1][1],
        "svitok.tga":         i3[1][2],
        "no-head.tga":        i3[1][3],
    }
    it_dst = target_game / "RESOURCE" / "IMAGES" / "GOODS" / "ITEMS"
    for fn, art in items_map.items():
        card = _frame_card(art, 242, 181, border_w=2)
        _write_bytes_safe(it_dst / fn, encode_tga_16(card, opaque_bit=0))
        cnt += 1

    print(f"  [GOODS-UI] Upgraded 41 GOODS (19x2 + 3 faction crests) + 31 ITEMS = {cnt} files")
    return cnt


def remaster_all_goods_icons(target_game: Path) -> int:
    c1 = build_officers_and_skills(target_game)
    c2 = build_goods_and_items(target_game)
    print(f"[GOODS-UI] Total upgraded 2D icons: {c1 + c2}")
    return c1 + c2


def main() -> int:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else (ROOT_DIR / "Evidence" / "qa-poc" / "Game")
    remaster_all_goods_icons(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
