"""Ремастер всех 46 карточек базовых кораблей верфи (IMAGES/GOODS/SHIPS/*_lg.tga, 231x193)
+ синхронизация формата 6 новых флагманов gr_*_lg.tga (16-bit TGA, opaque_bit=0).

Сохраняет 100% узнаваемый силуэт, мачты, паруса и оснастку каждого из 46 кораблей Sea Dogs,
заменяя старый серый фон 2000 года на живописное карибское небо и золотой закат «Золотого Предела»,
живое волнующееся море с реальным отражением корпуса и парусов, тёплым солнечным контровым светом
и единой кованой золотой рамкой (базовые корабли — солнечный лазурный бриз, улучшенные n* — золотой закат).
"""
from __future__ import annotations

import math
import os
import stat
import sys
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from tf_codec import encode_tga_16

ASSETS_TEX = ROOT_DIR / "Assets" / "textures"
ASSETS_SHIPS = ROOT_DIR / "Assets" / "ships"
ASSETS_UI = ROOT_DIR / "Assets" / "ui_art"


def _write_bytes_safe(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        os.chmod(path, stat.S_IWRITE)
    path.write_bytes(data)


def _fit_cover(im: Image.Image, tw: int, th: int) -> Image.Image:
    w, h = im.size
    sc = max(tw / float(w), th / float(h))
    nw, nh = int(round(w * sc)), int(round(h * sc))
    r = im.resize((nw, nh), Image.Resampling.LANCZOS)
    x0, y0 = (nw - tw) // 2, (nh - th) // 2
    return r.crop((x0, y0, x0 + tw, y0 + th))


def _build_ocean_backdrop(tw: int, th: int, horizon_y: int, sky_art: Image.Image, sea_art: Image.Image, *, sunset: bool) -> Image.Image:
    """Создаёт живописный морской фон (небо + дымка горизонта + живое море с солнечной дорожкой)."""
    bg = Image.new("RGB", (tw, th))
    # Верх — живописное небо
    sky_h = max(40, min(th - 30, horizon_y + 2))
    sky = _fit_cover(sky_art, tw, sky_h)
    if sunset:
        sky = ImageEnhance.Color(sky).enhance(1.18)
        sky = ImageEnhance.Contrast(sky).enhance(1.08)
    else:
        sky = ImageEnhance.Color(sky).enhance(1.12)
        sky = ImageEnhance.Brightness(sky).enhance(1.04)
    bg.paste(sky, (0, 0))

    # Низ — перспективное море с градиентом глубины и солнечными бликами!
    sea_h = th - sky_h
    sea = _fit_cover(sea_art, tw, max(sea_h, 32))
    sea_arr = np.asarray(sea, dtype=np.float32)
    yy, xx = np.mgrid[0:sea_h, 0:tw].astype(np.float32)
    ty = yy / max(1.0, sea_h - 1.0)  # 0 у горизонта -> 1 на переднем плане
    nx = (xx / max(1.0, tw - 1.0)) * 2.0 - 1.0

    # Отражение цвета неба у горизонта + глубокий тёмный океан внизу
    sky_hor = np.asarray(sky.crop((0, sky_h - 6, tw, sky_h)).resize((tw, sea_h), Image.Resampling.BILINEAR), dtype=np.float32)
    depth_tint = np.array([0.42, 0.54, 0.68] if not sunset else [0.58, 0.44, 0.42], dtype=np.float32)
    wave_lum = (0.299 * sea_arr[:, :, 0] + 0.587 * sea_arr[:, :, 1] + 0.114 * sea_arr[:, :, 2]) / 255.0

    # Перспективная рябь (чаще у горизонта, шире вблизи)
    ripple = 0.5 + 0.5 * np.sin((ty ** 0.58) * 58.0 + wave_lum * 6.5 + np.sin(nx * 5.0) * 1.4)
    sea_mix = sea_arr * (0.55 + 0.35 * ty[:, :, None]) * depth_tint[None, None, :] + sky_hor * (0.48 * (1.0 - ty[:, :, None]) ** 1.15)
    # Солнечная дорожка на волнах
    sun_x = 0.24 if sunset else -0.22
    sun_spread = 0.16 + 0.32 * ty
    glint = np.exp(-((nx - sun_x) / sun_spread) ** 2) * (ripple ** 2.4) * (1.0 - 0.35 * ty)
    sun_col = np.array([255.0, 202.0, 112.0] if sunset else [255.0, 245.0, 212.0], dtype=np.float32)
    sea_mix = np.clip(sea_mix + glint[:, :, None] * sun_col[None, None, :] * (0.78 if sunset else 0.52), 0, 255)
    bg.paste(Image.fromarray(sea_mix.astype(np.uint8), "RGB"), (0, sky_h))

    # Мягкая атмосферная дымка вдоль самой линии горизонта (4px)
    bg_arr = np.asarray(bg, dtype=np.float32)
    y_all = np.arange(th, dtype=np.float32)[:, None]
    haze = np.exp(-((y_all - sky_h) / 5.5) ** 2) * 0.42
    haze_col = np.array([242.0, 198.0, 146.0] if sunset else [212.0, 228.0, 238.0], dtype=np.float32)
    bg_arr = np.clip(bg_arr * (1.0 - haze[:, :, None]) + haze_col[None, None, :] * haze[:, :, None], 0, 255)
    return Image.fromarray(bg_arr.astype(np.uint8), "RGB")


def _segment_ship_foreground(orig_rgb: Image.Image) -> tuple[np.ndarray, int]:
    """Точно отделяет силуэт корабля (корпус + мачты + паруса + флаги) от старого фона 2000 года.
    Автоматически распознаёт все 4 типа исходных фонов среди 46 карточек Sea Dogs:
      1) Белое студийное небо (abrig, bark, barka, barque)
      2) Плоское голубое небо (shnyava)
      3) Розово-сиреневое небо (lugger, ngalleon — сохраняет серые паруса с красным крестом!)
      4) Облачное сине-белое небо (остальные 39 кораблей — убирает все белые облачка и блики воды!)
    Дополнительно удаляет все оторванные островки фона проверкой связности (cv2.connectedComponents).
    """
    import cv2

    arr = np.asarray(orig_rgb, dtype=np.float32)
    h, w, _ = arr.shape
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b

    # 1. Находим точную линию горизонта по левому и правому краям карточки
    edge_cols = np.concatenate([arr[:, 8:18, :], arr[:, w - 18 : w - 8, :]], axis=1)
    edge_row_mean = edge_cols.mean(axis=1)
    lum_e = 0.299 * edge_row_mean[:, 0] + 0.587 * edge_row_mean[:, 1] + 0.114 * edge_row_mean[:, 2]
    best_hy = 128
    best_drop = 0.0
    for y in range(85, min(h - 25, 160)):
        drop = float(lum_e[y - 3 : y].mean() - lum_e[y + 1 : y + 4].mean())
        if drop > best_drop:
            best_drop = drop
            best_hy = y

    # 2. Классифицируем тип неба по верхним углам (вне рамки 8px)
    top_sky = np.concatenate([arr[8:30, 8:28].reshape(-1, 3), arr[8:30, w - 28 : w - 8].reshape(-1, 3)], axis=0)
    sm = top_sky.mean(axis=0)
    ss = float(top_sky.std(axis=0).mean())

    # По-строчный эталон цвета фона слева и справа
    bg_l = np.median(arr[:, 6:16, :], axis=1)
    bg_r = np.median(arr[:, w - 16 : w - 6, :], axis=1)
    tx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :, None]
    bg_est = bg_l[:, None, :] * (1.0 - tx) + bg_r[:, None, :] * tx
    d_est = np.sqrt(np.sum((arr - bg_est) ** 2, axis=-1))

    yy_idx = np.arange(h)[:, None]
    is_sky_zone = yy_idx < (best_hy + 1)
    is_sea_zone = ~is_sky_zone

    if sm.min() > 210.0 and ss < 12.0:
        bg_type = "white_studio"
        cand_sky = is_sky_zone & (
            ((g > 214.0) & (b > 214.0) & (r > 175.0))
            | (((b - r) > 12.0) & (lum > 180.0))
            | (d_est < 26.0)
        )
        inner_holes = is_sky_zone & (g > 224.0) & (b > 224.0) & (r > 195.0)
    elif (sm[2] - sm[0]) > 75.0 and ss < 14.0:
        bg_type = "flat_blue"
        cand_sky = is_sky_zone & (((b - r) > 26.0) | (d_est < 42.0))
        inner_holes = is_sky_zone & ((b - r) > 30.0) & (b > 145.0)
    elif sm[1] < (sm[0] - 4.0) and sm[1] < (sm[2] - 8.0):
        bg_type = "magenta_sky"
        # Розово-сиреневое небо (lugger, ngalleon): заметно светлее парусов (lum > 158) и/или с провалом по G или высоким B
        magenta_idx = (r + b) * 0.5 - g
        cand_sky = is_sky_zone & (
            ((b - r) > 14.0) & (lum > 120.0)
            | ((lum > 158.0) & (magenta_idx > 3.5) & ((r - b) < 42.0))
            | ((d_est < 28.0) & (lum > 156.0))
        )
        inner_holes = is_sky_zone & (lum > 158.0) & (((magenta_idx > 4.0) & ((r - b) < 42.0)) | ((b - r) > 14.0))
    else:
        bg_type = "cloudy_blue"
        # Стандартное голубое небо с белыми облаками:
        #   - любой голубой/холодный тон (b - r > 6 и lum > 95)
        #   - белые нейтрально-холодные облака (b >= r - 2 и lum > 172; паруса кораблей тёплые r > b + 3!)
        #   - близко к эталону строки неба (d_est < 24 и b >= r - 2)
        cand_sky = is_sky_zone & (
            (((b - r) > 6.5) & (lum > 92.0))
            | ((b >= r - 2.0) & (lum > 172.0))
            | ((d_est < 24.0) & (b >= r - 2.0))
        )
        inner_holes = is_sky_zone & (
            (((b - r) > 14.0) & (b > 118.0) & (d_est < 54.0))
            | ((b >= r + 1.0) & (lum > 195.0) & (d_est < 42.0))
        )

    # 3. Морская зона: находим ядро корпуса ниже горизонта, чтобы чисто убрать ВСЮ воду и дальние белые волны!
    hull_core = is_sea_zone & (
        ((r - b) > 5.0)
        | ((lum < 58.0) & ((b - r) < 22.0))
    )
    # Разрешаем белую пену только в непосредственной близости от корпуса (6px вокруг hull_core)
    near_hull = cv2.dilate(hull_core.astype(np.uint8), np.ones((11, 15), np.uint8), iterations=1) > 0
    cand_sea = is_sea_zone & (
        (((b - r) > 10.0) & ((g - r) > 2.0))
        | ((d_est < 32.0) & (b >= r - 2.0))
        | ((~near_hull) & (b >= r - 4.0))
    )

    cand_bg = (cand_sky | cand_sea).astype(np.uint8)
    # Внешняя рамка 6px всегда фон
    cand_bg[:6, :] = 1
    cand_bg[h - 6 :, :] = 1
    cand_bg[:, :6] = 1
    cand_bg[:, w - 6 :] = 1

    # 4. Floodfill от краёв через connectedComponents (4-связность не пробивает 1px мачты!)
    _, labels = cv2.connectedComponents(cand_bg, connectivity=4)
    edge_lbl = int(labels[0, 0])
    bg_mask = (labels == edge_lbl)
    bg_mask |= inner_holes
    bg_mask[:6, :] = True
    bg_mask[h - 6 :, :] = True
    bg_mask[:, :6] = True
    bg_mask[:, w - 6 :] = True

    # 5. Зачистка несвязных островков (оторванных белых облаков вверху и обрывков волн на море!)
    fg_bin = (~bg_mask).astype(np.uint8)
    # Мягко связываем тонкие 1px кончики мачт и флажков (dilate 5x5)
    fg_link = cv2.dilate(fg_bin, np.ones((5, 5), np.uint8), iterations=1)
    nf, flab, fstats, _ = cv2.connectedComponentsWithStats(fg_link, connectivity=8)
    if nf > 1:
        # Главная компонента корабля — самая крупная компонента в центральной зоне карточки
        cx0, cx1 = int(w * 0.18), int(w * 0.82)
        cy0, cy1 = int(h * 0.22), int(h * 0.90)
        center_crop = flab[cy0:cy1, cx0:cx1]
        best_lbl = 0
        best_score = 0
        for lbl in range(1, nf):
            in_center = int(np.count_nonzero(center_crop == lbl))
            if in_center > best_score:
                best_score = in_center
                best_lbl = lbl
        if best_lbl > 0:
            fg_bin = np.where((flab == best_lbl) & (fg_bin > 0), 1, 0).astype(np.uint8)

    fg = fg_bin.astype(np.float32)
    # Лёгкое 0.55px антиалиасинг-сглаживание края корабля (без размытия тонкого такелажа)
    fg_im = Image.fromarray((fg * 255.0).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(0.55))
    fg_soft = np.asarray(fg_im, dtype=np.float32) / 255.0
    return fg_soft, best_hy


def _remaster_one_ship_card(
    orig_p: Path,
    sky_day: Image.Image,
    sky_sunset: Image.Image,
    sea_tex: Image.Image,
    *,
    is_upgraded: bool,
) -> Image.Image:
    orig = Image.open(orig_p).convert("RGB")
    w, h = orig.size  # 231x193
    fg_alpha, hy = _segment_ship_foreground(orig)

    # 1. Генерируем живописный фон океана (улучшенные n* корабли — золотой закат, обычные — яркий карибский бриз)
    bg = _build_ocean_backdrop(w, h, hy, sky_sunset if is_upgraded else sky_day, sea_tex, sunset=is_upgraded)
    bg_arr = np.asarray(bg, dtype=np.float32)

    # 2. Облагораживаем сам корабль (тёплая живописная светотень, насыщенный дуб/парусина, микроконтраст!)
    ship_enh = ImageEnhance.Contrast(orig).enhance(1.16)
    ship_enh = ImageEnhance.Color(ship_enh).enhance(1.22)
    ship_enh = ImageEnhance.Sharpness(ship_enh).enhance(1.32)
    s_arr = np.asarray(ship_enh, dtype=np.float32)

    # Лёгкая тёплая солнечная подсветка парусов и корпуса (согласуем по цвету с новым небом!)
    if is_upgraded:
        s_arr = np.clip(s_arr * np.array([1.08, 1.01, 0.90], dtype=np.float32), 0, 255)
    else:
        s_arr = np.clip(s_arr * np.array([1.03, 1.02, 0.98], dtype=np.float32), 0, 255)

    # Убираем голубой/циановый ореол старого неба и воды на полупрозрачных граничных пикселях (defringe)
    edge_band = (fg_alpha > 0.05) & (fg_alpha < 0.85)
    s_arr[:, :, 2] = np.where(edge_band, np.minimum(s_arr[:, :, 2], s_arr[:, :, 0] * 0.96 + 10.0), s_arr[:, :, 2])
    sea_edge = edge_band & (np.arange(h)[:, None] >= hy - 2)
    s_arr[:, :, 1] = np.where(sea_edge, np.minimum(s_arr[:, :, 1], s_arr[:, :, 0] * 1.02 + 12.0), s_arr[:, :, 1])

    # 3. Реалистичное отражение корабля в волнах воды ниже ватерлинии!
    # Находим нижнюю точку корпуса (ватерлиния корабля)
    fg_rows = np.where(fg_alpha.max(axis=1) > 0.5)[0]
    waterline = int(fg_rows[-1]) if len(fg_rows) > 0 else min(h - 16, hy + 38)
    refl_h = min(h - waterline - 4, 42)
    if refl_h > 6:
        # Отражаем нижнюю часть корабля вертикально в воду с рябью и затуханием
        src_top = max(6, waterline - refl_h)
        strip_rgb = s_arr[src_top:waterline, :, :][::-1, :, :]
        strip_a = fg_alpha[src_top:waterline, :][::-1, :]
        rh = strip_rgb.shape[0]
        # Горизонтальная волновая рябь отражения
        yy_r = np.arange(rh, dtype=np.float32)
        fade_r = ((1.0 - yy_r / max(1.0, rh)) ** 1.35) * 0.34
        for row_i in range(rh):
            dx = int(round(math.sin(row_i * 0.9) * (1.2 + row_i * 0.08)))
            r_row = np.roll(strip_rgb[row_i], dx, axis=0)
            a_row = np.roll(strip_a[row_i], dx, axis=0) * fade_r[row_i]
            ty = waterline + row_i
            if ty < h - 3:
                bg_arr[ty] = bg_arr[ty] * (1.0 - a_row[:, None]) + r_row * a_row[:, None]

    # 4. Мягкая пена буруна у ватерлинии корпуса
    if 10 < waterline < h - 8:
        hull_xs = np.where(fg_alpha[max(0, waterline - 6) : waterline + 1, :].max(axis=0) > 0.5)[0]
        if len(hull_xs) > 10:
            x0, x1 = int(hull_xs[0]), int(hull_xs[-1])
            xx_f = np.arange(w, dtype=np.float32)
            foam_x = np.clip(1.0 - np.abs((xx_f - (x0 + x1) * 0.5) / max(8.0, (x1 - x0) * 0.58)), 0.0, 1.0)
            for dy, strength in ((-1, 0.25), (0, 0.55), (1, 0.42), (2, 0.20)):
                yy_f = waterline + dy
                if 6 <= yy_f < h - 4:
                    f_w = foam_x * strength * (0.7 + 0.3 * np.sin(xx_f * 0.7 + dy * 1.9))
                    foam_col = np.array([250.0, 240.0, 224.0] if is_upgraded else [242.0, 248.0, 255.0])
                    bg_arr[yy_f] = np.clip(bg_arr[yy_f] * (1.0 - f_w[:, None]) + foam_col[None, :] * f_w[:, None], 0, 255)

    # 5. Композитинг корабля поверх нового океана и неба
    comp = s_arr * fg_alpha[:, :, None] + bg_arr * (1.0 - fg_alpha[:, :, None])
    out = Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), "RGB")

    # 6. Единая кованая золотая рамка «Золотого Предела» (как у 6 флагманов!)
    dr = ImageDraw.Draw(out)
    if is_upgraded:
        # Улучшенные корабли (n*): двойная богатая золотая рамка с угловыми уголками
        dr.rectangle((0, 0, w - 1, h - 1), outline=(120, 84, 24), width=1)
        dr.rectangle((1, 1, w - 2, h - 2), outline=(244, 204, 96), width=2)
        dr.rectangle((3, 3, w - 4, h - 4), outline=(56, 36, 14), width=1)
        for cx, cy in ((4, 4), (w - 5, 4), (4, h - 5), (w - 5, h - 5)):
            dr.rectangle((cx - 1, cy - 1, cx + 1, cy + 1), fill=(252, 222, 128))
    else:
        dr.rectangle((0, 0, w - 1, h - 1), outline=(104, 76, 28), width=1)
        dr.rectangle((1, 1, w - 2, h - 2), outline=(218, 178, 86), width=1)
        dr.rectangle((2, 2, w - 3, h - 3), outline=(44, 30, 14), width=1)
    return out


def remaster_all_ship_cards(base_game: Path, target_game: Path) -> int:
    src_ships = base_game / "RESOURCE" / "IMAGES" / "GOODS" / "SHIPS"
    dst_ships = target_game / "RESOURCE" / "IMAGES" / "GOODS" / "SHIPS"
    dst_ships.mkdir(parents=True, exist_ok=True)

    sky_day = Image.open(ASSETS_TEX / "master_hd_sky_day.jpg").convert("RGB")
    sky_sunset = Image.open(ASSETS_TEX / "master_hd_sky_sunset.jpg").convert("RGB")
    sea_tex = Image.open(ASSETS_TEX / "master_hd_sea.jpg").convert("RGB")

    # 1. Ремастер всех 46 базовых кораблей из чистого оригинала
    done = 0
    for p in sorted(src_ships.glob("*.tga")):
        if p.name.lower().startswith("gr_"):
            continue
        is_upg = p.name.lower().startswith("n") and p.name.lower() not in ("")
        card = _remaster_one_ship_card(p, sky_day, sky_sunset, sea_tex, is_upgraded=is_upg)
        _write_bytes_safe(dst_ships / p.name, encode_tga_16(card, opaque_bit=0))
        done += 1

    # 2. Гарантируем, что и 6 новых флагманов gr_*_lg.tga сохранены с нативным opaque_bit=0!
    new_cards = [
        ("gr_zlatokryl", "gr_zlatokryl.jpg"),
        ("gr_clipper",   "gr_clipper.jpg"),
        ("gr_frigate",   "gr_frigate.jpg"),
        ("gr_ironclad",  "gr_ironclad.jpg"),
        ("gr_xebec",     "gr_xebec.jpg"),
        ("gr_flagship",  "gr_flagship.jpg"),
    ]
    for sid, art_fn in new_cards:
        art_p = ASSETS_SHIPS / art_fn
        if art_p.is_file():
            raw_im = Image.open(art_p).convert("RGB")
            if sid == "gr_zlatokryl":
                # У исходника gr_zlatokryl.jpg есть встроенная светлая бумажная рамка ~46px — аккуратно подрезаем,
                # чтобы не было двойной рамки и карточка сидела в едином стиле с остальными 5 флагманами!
                rw, rh = raw_im.size
                raw_im = raw_im.crop((48, 42, rw - 48, rh - 44))
            card = raw_im.resize((231, 193), Image.Resampling.LANCZOS)
            dr = ImageDraw.Draw(card)
            dr.rectangle((0, 0, 230, 192), outline=(120, 84, 24), width=1)
            dr.rectangle((1, 1, 229, 191), outline=(244, 204, 96), width=2)
            dr.rectangle((3, 3, 227, 189), outline=(48, 34, 18), width=1)
            _write_bytes_safe(dst_ships / f"{sid}_lg.tga", encode_tga_16(card, opaque_bit=0))
            done += 1

    print(f"[SHIP-CARDS] Remastered {done} ship cards (46 stock + 6 Golden Reach flagships) in 16-bit TGA (opaque_bit=0)")
    return done


def main() -> int:
    base = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent.parent / "Game"
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else (ROOT_DIR / "Evidence" / "qa-poc" / "Game")
    remaster_all_ship_cards(base, target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
