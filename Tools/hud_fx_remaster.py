"""Ремастер боевого HUD (компас, орудия, ветер), рамок диалогов (town_toolbar) и спецэффектов
морского боя (пороховой дым, пламя, пожары фортов, факелы, всплески, луна) для «Золотого Предела».

Все прозрачные UI-текстуры (.tf alpha_mode 1/2) кодируются с нативной ИНВЕРТИРОВАННОЙ
прозрачностью Storm 1.0 (0 = видим, 1/15 = прозрачен), а аддитивные эффекты боя — на строго
чёрном фоне RGB(0,0,0) с ярким ядром под qUINT_bloom от ReShade 6.8.
"""
from __future__ import annotations

import math
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from tf_codec import encode_tga_16, encode_tga_32, read_tf, write_tf, write_tf_transparent

HUD_ART_DIR = ROOT_DIR / "Assets" / "hud_fx"


def _fit_cover(im: Image.Image, tw: int, th: int) -> Image.Image:
    w, h = im.size
    sc = max(tw / float(w), th / float(h))
    nw, nh = int(round(w * sc)), int(round(h * sc))
    r = im.resize((nw, nh), Image.Resampling.LANCZOS)
    x0, y0 = (nw - tw) // 2, (nh - th) // 2
    return r.crop((x0, y0, x0 + tw, y0 + th))


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for fp in (r"C:\Windows\Fonts\georgiab.ttf", r"C:\Windows\Fonts\timesbd.ttf", r"C:\Windows\Fonts\segoeuib.ttf"):
        if Path(fp).is_file():
            return ImageFont.truetype(fp, size)
    return ImageFont.load_default()


# ==============================================================================
# 1. КОМПАС И БОЕВОЙ МОРСКОЙ HUD
# ==============================================================================

def _build_compass_suite(base_game: Path, target_game: Path) -> int:
    tex_src = base_game / "RESOURCE" / "TEXTURES"
    tex_dst = target_game / "RESOURCE" / "TEXTURES"
    tb_dst = tex_dst / "toolbar"
    tb_dst.mkdir(parents=True, exist_ok=True)

    art_p = HUD_ART_DIR / "compass_brass_ring.jpg"
    if not art_p.is_file():
        print("  [HUD] WARNING: compass_brass_ring.jpg not found, skipping compass")
        return 0

    raw_ring = Image.open(art_p).convert("RGB")

    # --- 1A. compas-best.tf (256x256, alpha_mode=1, n_mips=2) ---
    # В оригинале кольцо: внешний радиус ~0.992, внутренний ~0.815.
    # У нашего барочного кольца N/E/S/W + филигрань сидят идеально на радиусе 0.69..0.99,
    # а мелкая шкала градусов (которую обрезаем!) сидит внутри < 0.66!
    S = 512  # рендерим в 2x суперсэмплинге и аккуратно даунсэмплим в 256x256
    ring_512 = raw_ring.resize((S, S), Image.Resampling.LANCZOS)
    ring_512 = ImageEnhance.Contrast(ring_512).enhance(1.10)
    ring_512 = ImageEnhance.Color(ring_512).enhance(1.12)
    ring_512 = ImageEnhance.Sharpness(ring_512).enhance(1.22)
    arr = np.asarray(ring_512, dtype=np.float32)

    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    cx = (S - 1) * 0.5
    cy = (S - 1) * 0.5
    rr = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / (S * 0.5)

    # Тонкая полированная золотая внутренняя фаска на r = 0.708..0.742, чтобы край кольца был ювелирным
    # и не перекрывал центральную зону компаса (стрелку ветра и иконку корабля)
    inner_bevel = (rr >= 0.708) & (rr <= 0.742)
    bevel_t = 1.0 - np.abs((rr - 0.725) / 0.017)
    bevel_t = np.clip(bevel_t, 0.0, 1.0)
    ang = np.arctan2(yy - cy, xx - cx)
    sheen = 0.78 + 0.25 * np.cos(ang + 0.75)
    gold_rim = np.stack([
        np.clip(232.0 * sheen * (0.62 + 0.42 * bevel_t), 0, 255),
        np.clip(186.0 * sheen * (0.58 + 0.42 * bevel_t), 0, 255),
        np.clip(86.0 * sheen * (0.52 + 0.40 * bevel_t), 0, 255),
    ], axis=-1)
    arr = np.where(inner_bevel[:, :, None], gold_rim, arr)

    # Чистая круговая маска кольца (внутри < 0.708 и снаружи > 0.992 -> строго прозрачно!)
    mask = ((rr >= 0.708) & (rr <= 0.992)).astype(np.uint8) * 255
    compas_rgba = Image.fromarray(np.dstack([np.clip(arr, 0, 255).astype(np.uint8), mask]), "RGBA")
    compas_256 = compas_rgba.resize((256, 256), Image.Resampling.LANCZOS)

    write_tf_transparent(str(tex_dst / "compas-best.tf"), compas_256, alpha_mode=1, n_mips=2)
    write_tf_transparent(str(tb_dst / "compas-best.tf"), compas_256, alpha_mode=1, n_mips=2)

    # --- 1B. toolbar/compas-new.tf (128x128, alpha_mode=2 ARGB4444, n_mips=1) ---
    # 8 чеканных золотых щитков румбов (N/E/S/W + 4 алмазных маркера NE/SE/SW/NW) с плавной альфой!
    C4 = 512
    cnew = Image.new("RGBA", (C4, C4), (0, 0, 0, 0))
    dr = ImageDraw.Draw(cnew)
    f_card = _load_font(44)
    # 4 главных щитка (N верх, E право, S низ, W лево) — строго в позициях оригинала!
    shields = [
        ("N", 256, 48, 0),
        ("E", 464, 256, -90),
        ("S", 256, 464, 0),
        ("W", 48, 256, 90),
    ]
    for ch, sx, sy, rot in shields:
        tile = Image.new("RGBA", (96, 96), (0, 0, 0, 0))
        tdr = ImageDraw.Draw(tile)
        # Щиток: тёмно-бронзовая подложка + двойная кованая золотая окантовка
        pts = [(16, 14), (80, 14), (84, 54), (48, 84), (12, 54)]
        tdr.polygon(pts, fill=(36, 24, 14, 248), outline=(244, 204, 96, 255))
        # Внутренняя тонкая золотая кайма
        pts2 = [(21, 19), (75, 19), (78, 52), (48, 77), (18, 52)]
        tdr.polygon(pts2, fill=(48, 32, 16, 246), outline=(188, 142, 54, 255))
        bb = tdr.textbbox((0, 0), ch, font=f_card)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        tx = (96 - tw) // 2 - bb[0]
        ty = (86 - th) // 2 - bb[1]
        tdr.text((tx + 2, ty + 2), ch, fill=(18, 10, 4, 255), font=f_card)
        tdr.text((tx, ty), ch, fill=(255, 224, 120, 255), font=f_card)
        if rot:
            tile = tile.rotate(rot, resample=Image.Resampling.BICUBIC, expand=False)
        cnew.alpha_composite(tile, (sx - 48, sy - 48))

    # 4 промежуточных золотых рубиново-латунных ромба (NE, SE, SW, NW)
    rad_d = 196
    for deg in (45, 135, 225, 315):
        ra = math.radians(deg)
        dx = int(round(256 + math.cos(ra) * rad_d))
        dy = int(round(256 + math.sin(ra) * rad_d))
        r_out = 26
        r_in = 14
        poly_out = [(dx, dy - r_out), (dx + r_out, dy), (dx, dy + r_out), (dx - r_out, dy)]
        poly_in = [(dx, dy - r_in), (dx + r_in, dy), (dx, dy + r_in), (dx - r_in, dy)]
        dr.polygon(poly_out, fill=(52, 34, 16, 245), outline=(242, 198, 86, 255))
        dr.polygon(poly_in, fill=(236, 188, 74, 255), outline=(255, 238, 168, 255))

    compas_new_128 = cnew.resize((128, 128), Image.Resampling.LANCZOS)
    write_tf_transparent(str(tb_dst / "compas-new.tf"), compas_new_128, alpha_mode=2, n_mips=1)

    # --- 1C. toolbar/obrooch4.tf (128x128, alpha_mode=1, n_mips=1) ---
    # Чеканное золотое обрамление компаса + нижняя табличка скорости в тёмно-бордовом/индиго с золотом
    O4 = 512
    yy4, xx4 = np.mgrid[0:O4, 0:O4].astype(np.float32)
    cx4, cy4 = (O4 - 1) * 0.5, (O4 - 1) * 0.5
    rr4 = np.sqrt((xx4 - cx4) ** 2 + (yy4 - cy4) ** 2) / (O4 * 0.5)
    ang4 = np.arctan2(yy4 - cy4, xx4 - cx4)

    # Нижняя табличка-лента (y в 0.87..0.995, вырезы-ласточкины хвосты по бокам как в оригинале!)
    yn = yy4 / O4
    xn = xx4 / O4
    in_ribbon = (yn >= 0.865) & (yn <= 0.992)
    # Вырезы-дуги по левому и правому краям таблички
    notch_l = np.sqrt((xn - 0.0) ** 2 + ((yn - 0.928) * 1.4) ** 2) < 0.055
    notch_r = np.sqrt((xn - 1.0) ** 2 + ((yn - 0.928) * 1.4) ** 2) < 0.055
    in_ribbon = in_ribbon & (~notch_l) & (~notch_r)
    ribbon_edge = in_ribbon & ((yn < 0.882) | (yn > 0.976) | (xn < 0.065) | (xn > 0.935))

    in_ring = (rr4 >= 0.900) & (rr4 <= 0.996)
    ring_mid = 1.0 - np.abs((rr4 - 0.948) / 0.048)
    ring_mid = np.clip(ring_mid, 0.0, 1.0)
    sh4 = 0.72 + 0.34 * np.cos(ang4 + 0.85) + 0.08 * np.sin(ang4 * 16.0)

    ob_arr = np.zeros((O4, O4, 4), dtype=np.uint8)
    # Тёмно-синий/бордовый бархат внутри таблички + золотой кант
    velvet_noise = 0.88 + 0.24 * np.sin(xx4 * 0.6) * np.cos(yy4 * 0.6)
    ob_arr[in_ribbon, 0] = np.clip(38 * velvet_noise[in_ribbon], 0, 255).astype(np.uint8)
    ob_arr[in_ribbon, 1] = np.clip(24 * velvet_noise[in_ribbon], 0, 255).astype(np.uint8)
    ob_arr[in_ribbon, 2] = np.clip(26 * velvet_noise[in_ribbon], 0, 255).astype(np.uint8)
    ob_arr[in_ribbon, 3] = 255
    ob_arr[ribbon_edge, :3] = (218, 174, 72)
    ob_arr[ribbon_edge, 3] = 255

    # Кованое объёмное золотое кольцо поверх таблички
    ob_arr[in_ring, 0] = np.clip(242 * sh4[in_ring] * (0.45 + 0.62 * ring_mid[in_ring]), 0, 255).astype(np.uint8)
    ob_arr[in_ring, 1] = np.clip(196 * sh4[in_ring] * (0.40 + 0.60 * ring_mid[in_ring]), 0, 255).astype(np.uint8)
    ob_arr[in_ring, 2] = np.clip(82 * sh4[in_ring] * (0.35 + 0.55 * ring_mid[in_ring]), 0, 255).astype(np.uint8)
    ob_arr[in_ring, 3] = 255

    obrooch_128 = Image.fromarray(ob_arr, "RGBA").resize((128, 128), Image.Resampling.LANCZOS)
    write_tf_transparent(str(tb_dst / "obrooch4.tf"), obrooch_128, alpha_mode=1, n_mips=1)

    # --- 1D. toolbar/wind.tf (128x128, alpha=0 аддитивная стрелка ветра) ---
    W4 = 512
    w_im = Image.new("RGB", (W4, W4), (0, 0, 0))
    wdr = ImageDraw.Draw(w_im)
    # Изящная светящаяся золотисто-бирюзовая стрела ветра по центру (как в оригинале, но чётче и благороднее!)
    cxw = W4 // 2
    # Внешнее мягкое сияние (под ReShade bloom)
    glow = Image.new("RGB", (W4, W4), (0, 0, 0))
    gdr = ImageDraw.Draw(glow)
    gdr.polygon([(cxw, 28), (cxw + 46, 138), (cxw + 20, 128), (cxw + 20, 390), (cxw, 355), (cxw - 20, 390), (cxw - 20, 128), (cxw - 46, 138)], fill=(48, 165, 220))
    glow = glow.filter(ImageFilter.GaussianBlur(14))
    w_im = Image.fromarray(np.clip(np.asarray(w_im, dtype=np.int16) + np.asarray(glow, dtype=np.int16), 0, 255).astype(np.uint8), "RGB")
    wdr = ImageDraw.Draw(w_im)
    # Яркий наконечник стрелы (бирюзово-белый с золотистым кантом)
    wdr.polygon([(cxw, 32), (cxw + 34, 132), (cxw + 14, 122), (cxw + 14, 224), (cxw - 14, 224), (cxw - 14, 122), (cxw - 34, 132)], fill=(96, 212, 255), outline=(255, 232, 150))
    wdr.polygon([(cxw, 48), (cxw + 16, 120), (cxw + 6, 114), (cxw + 6, 210), (cxw - 6, 210), (cxw - 6, 114), (cxw - 16, 120)], fill=(224, 248, 255))
    # Оперение хвоста внизу
    wdr.polygon([(cxw - 14, 340), (cxw + 14, 340), (cxw + 24, 476), (cxw, 438), (cxw - 24, 476)], fill=(64, 178, 232), outline=(235, 196, 98))
    wdr.polygon([(cxw - 6, 356), (cxw + 6, 356), (cxw + 10, 452), (cxw, 428), (cxw - 10, 452)], fill=(190, 238, 255))
    write_tf(str(tb_dst / "wind.tf"), w_im.resize((128, 128), Image.Resampling.LANCZOS), has_alpha=False, n_mips=4)

    # --- 1E. toolbar/guns_info / guns_ready / guns_empty / guns_status + синхронизация в ICONS/ ---
    icons_dst = tex_dst / "ICONS"
    icons_dst.mkdir(parents=True, exist_ok=True)
    # Копируем свежий obrooch4.tf в ICONS/ тоже
    write_tf_transparent(str(icons_dst / "obrooch4.tf"), obrooch_128, alpha_mode=1, n_mips=1)

    for fn, is_trans in (("guns_info.tf", False), ("guns_ready.tf", False), ("guns_empty.tf", False), ("guns_status.tf", True)):
        sp = tex_src / "toolbar" / fn
        if not sp.is_file():
            continue
        im, meta = read_tf(str(sp))
        rgb = im.convert("RGB")
        rgb = ImageEnhance.Contrast(rgb).enhance(1.20)
        rgb = ImageEnhance.Color(rgb).enhance(1.22)
        rgb = ImageEnhance.Sharpness(rgb).enhance(1.35)
        if is_trans:
            # guns_status.tf в оригинале полностью opaque (bit15=0), alpha_mode=1
            rgba = rgb.convert("RGBA")
            write_tf_transparent(str(tb_dst / fn), rgba, alpha_mode=1, n_mips=meta["n_mips"])
            if (icons_dst / fn).exists() or fn in ("guns_status.tf",):
                write_tf_transparent(str(icons_dst / fn), rgba, alpha_mode=1, n_mips=meta["n_mips"])
        else:
            write_tf(str(tb_dst / fn), rgb, has_alpha=False, n_mips=meta["n_mips"])
            if fn in ("guns_info.tf", "guns_empty.tf"):
                write_tf(str(icons_dst / fn), rgb, has_alpha=False, n_mips=meta["n_mips"])

    # --- 1F. 2D-флаги держав на карточке корабля в морском HUD (ICONS/tflag0..4.tf + toolbar/tflag0..3.tga + tflag0..3.tga) ---
    # КРИТИЧНО: движок Storm 1.0 берёт UV ровно (0..20, 0..18) из 32x32 текстуры!
    # Порядок держав 100% синхронизирован с 3D-флагами flag-england/pirat/france/spain.tf + Пятый Флаг:
    #   0: Золотой Синдикат (изумрудно-бирюзовый + золотая 8-лучевая звезда)
    #   1: Братство Туманов (угольно-чёрный + алый штурвал)
    #   2: Лига Маяков (королевский синий + белый маяк с золотыми лучами)
    #   3: Железная Армада (тёмно-багровый + золотой крест)
    #   4: Пятый Флаг (глубокий индиго + золотая роза ветров)
    flag_specs = [
        (0, (12, 86, 82),  (238, 198, 78),  "star"),    # Золотой Синдикат
        (1, (22, 22, 26),  (198, 46, 38),   "wheel"),   # Братство Туманов
        (2, (18, 48, 118), (242, 244, 248), "beacon"),  # Лига Маяков
        (3, (112, 16, 18), (238, 194, 72),  "cross"),   # Железная Армада
        (4, (20, 32, 74),  (248, 212, 92),  "compass"), # Пятый Флаг Предела
    ]
    for fid, bg_c, fg_c, emblem in flag_specs:
        # Рисуем флаг в 8x суперсэмплинге (160x144 -> 20x18) для бритвенной чёткости!
        FW, FH = 160, 144
        fim = Image.new("RGB", (FW, FH), bg_c)
        fdr = ImageDraw.Draw(fim)
        # Внутренняя тонкая кайма державы
        fdr.rectangle((10, 10, FW - 11, FH - 11), outline=fg_c, width=7)
        cx, cy = FW // 2, FH // 2
        if emblem == "star":
            # 8-лучевая золотая звезда Синдиката
            pts = []
            for k in range(16):
                ang = k * math.pi / 8.0 - math.pi / 2.0
                rad = (54 if k % 2 == 0 else 16)
                pts.append((cx + math.cos(ang) * rad, cy + math.sin(ang) * rad * 0.92))
            fdr.polygon(pts, fill=fg_c)
        elif emblem == "wheel":
            # Алый штурвал Братства
            fdr.ellipse((cx - 42, cy - 42, cx + 42, cy + 42), outline=fg_c, width=10)
            fdr.ellipse((cx - 14, cy - 14, cx + 14, cy + 14), outline=fg_c, width=8)
            for k in range(8):
                ang = k * math.pi / 4.0
                fdr.line([(cx, cy), (cx + math.cos(ang) * 56, cy + math.sin(ang) * 54)], fill=fg_c, width=8)
        elif emblem == "beacon":
            # Белый маяк + золотой фонарь и лучи Лиги
            fdr.polygon([(cx - 24, cy + 46), (cx + 24, cy + 46), (cx + 15, cy - 14), (cx - 15, cy - 14)], fill=(244, 246, 250))
            fdr.ellipse((cx - 16, cy - 36, cx + 16, cy - 8), fill=(255, 224, 102))
            for dy in (-32, -22, -12):
                fdr.line([(cx - 56, cy + dy), (cx - 16, cy - 22)], fill=(255, 232, 128), width=5)
                fdr.line([(cx + 16, cy - 22), (cx + 56, cy + dy)], fill=(255, 232, 128), width=5)
        elif emblem == "cross":
            # Золотой уширенный крест Армады
            fdr.polygon([(cx - 18, cy - 46), (cx + 18, cy - 46), (cx + 11, cy + 46), (cx - 11, cy + 46)], fill=fg_c)
            fdr.polygon([(cx - 48, cy - 17), (cx + 48, cy - 17), (cx + 48, cy + 17), (cx - 48, cy + 17)], fill=fg_c)
            fdr.rectangle((cx - 14, cy - 44, cx + 14, cy + 44), fill=fg_c)
        else:
            # Золотая роза ветров в кольце (Пятый Флаг)
            fdr.ellipse((cx - 40, cy - 40, cx + 40, cy + 40), outline=fg_c, width=7)
            pts = []
            for k in range(8):
                ang = k * math.pi / 4.0 - math.pi / 2.0
                rad = 50 if k % 2 == 0 else 15
                pts.append((cx + math.cos(ang) * rad, cy + math.sin(ang) * rad))
            fdr.polygon(pts, fill=fg_c)

        # Реалистичная волна развевающейся ткани (светотень складок как в оригинале!) + тёмная 1px кромка
        farr = np.asarray(fim, dtype=np.float32)
        yy_f, xx_f = np.mgrid[0:FH, 0:FW].astype(np.float32)
        wave = 0.86 + 0.22 * np.sin((xx_f / FW) * 2.0 * math.pi + 0.5) - 0.08 * (yy_f / FH)
        farr = np.clip(farr * wave[:, :, None], 0, 255).astype(np.uint8)
        f20 = Image.fromarray(farr, "RGB").resize((20, 18), Image.Resampling.LANCZOS)
        # Чёткая тёмная 1px обводка по краю 20x18 полотнища
        fdr20 = ImageDraw.Draw(f20)
        fdr20.rectangle((0, 0, 19, 17), outline=(22, 18, 14), width=1)

        # Собираем 32x32 текстуру: флаг в (0, 0)..(20, 18), остаток заполняем аккуратно растянутым краем (0 артефактов фильтрации)
        tex32 = Image.new("RGBA", (32, 32), (bg_c[0] // 2, bg_c[1] // 2, bg_c[2] // 2, 255))
        tex32.paste(f20.convert("RGBA"), (0, 0))
        # В ICONS/tflag*.tf (32x32 alpha_mode=1, bit15=0 полностью видимый как в оригинале!)
        write_tf_transparent(str(icons_dst / f"tflag{fid}.tf"), tex32, alpha_mode=1, n_mips=1)
        if fid < 4:
            # toolbar/tflag0..3.tga (32-bit TGA) и TEXTURES/tflag0..3.tga (16-bit TGA opaque_bit=0)
            (tb_dst / f"tflag{fid}.tga").write_bytes(encode_tga_32(tex32, alpha_val=255))
            (tex_dst / f"tflag{fid}.tga").write_bytes(encode_tga_16(tex32.convert("RGB"), opaque_bit=0))

    # --- 1G. Новая плашка локации и сообщений в левом верхнем углу (замена старого красного черепа!) ---
    # В оригинале ICONS/message_terminal.tf (1024x256), message_terminal_ext.tf (512x256), mt_segment.tf (256x256)
    # Активная область рамки строго y=3..203 (ниже y=204..255 чёрный запас).
    def _draw_gold_frame_bar(w: int, h: int, *, left_wall: bool, right_wall: bool, top_wall: bool, watermark: bool) -> Image.Image:
        bar = Image.new("RGB", (w, h), (0, 0, 0))
        arr_b = np.zeros((h, w, 3), dtype=np.float32)
        y_top, y_bot = 3, 203
        # Благородный тёмный полуночно-бронзовый бархатный градиент (высочайший контраст для белого/золотого текста!)
        yy_b, xx_b = np.mgrid[y_top : y_bot + 1, 0:w].astype(np.float32)
        tx = xx_b / max(1.0, float(w - 1))
        ty = (yy_b - y_top) / float(y_bot - y_top)
        # Слева глубже тёмно-сине-угольный под текст локации, справа мягкий тёплый бронзовый отлив + мягкий бархатный дизеринг (0 бандинга в RGB565!)
        v_shade = 0.78 + 0.30 * np.sin(ty * math.pi)
        rng_b = np.random.default_rng(701 + w)
        dith = rng_b.uniform(-2.6, 2.6, size=(y_bot - y_top + 1, w)).astype(np.float32)
        arr_b[y_top : y_bot + 1, :, 0] = (14.0 + 18.0 * tx) * v_shade + dith
        arr_b[y_top : y_bot + 1, :, 1] = (16.0 + 12.0 * tx) * v_shade + dith * 0.7
        arr_b[y_top : y_bot + 1, :, 2] = (24.0 - 6.0 * tx) * v_shade + dith
        bar = Image.fromarray(np.clip(arr_b, 0, 255).astype(np.uint8), "RGB")
        bdr = ImageDraw.Draw(bar)

        # Деликатный золотой водяной знак Звёздной Астролябии в правой половине (вместо старого красного черепа!)
        if watermark:
            cx_a, cy_a = int(w * 0.74), (y_top + y_bot) // 2
            wm_col1 = (66, 52, 26)
            wm_col2 = (48, 38, 20)
            for rad, col, wd in ((74, wm_col1, 3), (62, wm_col2, 2), (44, wm_col1, 2), (22, wm_col2, 2)):
                bdr.ellipse((cx_a - rad, cy_a - rad, cx_a + rad, cy_a + rad), outline=col, width=wd)
            # 8-лучевая роза ветров
            pts_w = []
            for k in range(16):
                ang = k * math.pi / 8.0 - math.pi / 2.0
                rad = 70 if k % 2 == 0 else (34 if k % 4 == 2 else 16)
                pts_w.append((cx_a + math.cos(ang) * rad, cy_a + math.sin(ang) * rad))
            bdr.polygon(pts_w, outline=wm_col1)
            # Тонкие горизонтальные декоративные румбовые линии вправо/влево
            bdr.line([(cx_a - 140, cy_a), (cx_a - 78, cy_a)], fill=wm_col2, width=2)
            bdr.line([(cx_a + 78, cy_a), (cx_a + 140, cy_a)], fill=wm_col2, width=2)

        # Кованая объёмная золотая рамка строго в координатах оригинала (y=3..203)
        gold_hi = (246, 208, 108)
        gold_md = (196, 152, 66)
        gold_lo = (96, 68, 26)
        # Нижняя перекладина (есть на всех 3 сегментах)
        bdr.rectangle((0, y_bot - 9, w - 1, y_bot), fill=gold_md)
        bdr.line([(0, y_bot - 9), (w - 1, y_bot - 9)], fill=gold_hi, width=2)
        bdr.line([(0, y_bot - 1), (w - 1, y_bot - 1)], fill=gold_lo, width=2)
        bdr.line([(0, y_bot - 13), (w - 1, y_bot - 13)], fill=gold_lo, width=1)
        if top_wall:
            bdr.rectangle((0, y_top, w - 1, y_top + 9), fill=gold_md)
            bdr.line([(0, y_top + 1), (w - 1, y_top + 1)], fill=gold_hi, width=2)
            bdr.line([(0, y_top + 9), (w - 1, y_top + 9)], fill=gold_lo, width=2)
            bdr.line([(0, y_top + 13), (w - 1, y_top + 13)], fill=gold_lo, width=1)
        if left_wall:
            bdr.rectangle((0, y_top, 10, y_bot), fill=gold_md)
            bdr.line([(1, y_top), (1, y_bot)], fill=gold_hi, width=2)
            bdr.line([(10, y_top), (10, y_bot)], fill=gold_lo, width=2)
        if right_wall:
            rx = w - 12
            bdr.rectangle((rx, y_top, w - 2, y_bot), fill=gold_md)
            bdr.line([(rx, y_top), (rx, y_bot)], fill=gold_hi, width=2)
            bdr.line([(w - 2, y_top), (w - 2, y_bot)], fill=gold_lo, width=2)
        # Угловые золотые заклёпки-квадраты
        corners = []
        if left_wall and top_wall:
            corners.append((6, y_top + 6))
        if left_wall:
            corners.append((6, y_bot - 5))
        if right_wall and top_wall:
            corners.append((w - 7, y_top + 6))
        if right_wall:
            corners.append((w - 7, y_bot - 5))
        for cx_c, cy_c in corners:
            bdr.rectangle((cx_c - 4, cy_c - 4, cx_c + 4, cy_c + 4), fill=gold_hi, outline=gold_lo, width=1)
        return bar

    mt_main = _draw_gold_frame_bar(1024, 256, left_wall=True, right_wall=True, top_wall=True, watermark=True)
    mt_ext = _draw_gold_frame_bar(512, 256, left_wall=False, right_wall=True, top_wall=False, watermark=False)
    mt_seg = _draw_gold_frame_bar(256, 256, left_wall=False, right_wall=False, top_wall=False, watermark=False)
    write_tf(str(icons_dst / "message_terminal.tf"), mt_main, has_alpha=False, n_mips=5)
    write_tf(str(icons_dst / "message_terminal_ext.tf"), mt_ext, has_alpha=False, n_mips=5)
    write_tf(str(icons_dst / "mt_segment.tf"), mt_seg, has_alpha=False, n_mips=5)
    (icons_dst / "message_terminal.tga").write_bytes(encode_tga_16(mt_main.resize((256, 64), Image.Resampling.LANCZOS), opaque_bit=0))
    (icons_dst / "mt_segment.tga").write_bytes(encode_tga_16(mt_seg.resize((64, 64), Image.Resampling.LANCZOS), opaque_bit=0))

    print("  [HUD] Upgraded compass, wind, gun bars, 5 Golden Reach HUD flags (tflag0..4) & location plaque (no skull!)")
    return 25


# ==============================================================================
# 2. РАМКИ ДИАЛОГОВ НА СУШЕ (town_toolbar + mes_toolbar + sle/border)
# ==============================================================================

def _build_dialog_ui_suite(target_game: Path) -> int:
    tex_dst = target_game / "RESOURCE" / "TEXTURES"
    tt_dst = tex_dst / "town_toolbar"
    sle_dst = tex_dst / "sle"
    tt_dst.mkdir(parents=True, exist_ok=True)
    sle_dst.mkdir(parents=True, exist_ok=True)

    art_p = HUD_ART_DIR / "dialog_parchment_gold.jpg"
    if not art_p.is_file():
        print("  [UI-DLG] WARNING: dialog_parchment_gold.jpg not found")
        return 0

    src_panel = Image.open(art_p).convert("RGB").resize((1024, 512), Image.Resampling.LANCZOS)
    # Раздельная обработка рамки и пергаментного поля:
    # В fonts.ini текст диалогов СВЕТЛЫЙ (rgb_npc_speech=225,240,191 и rgb_our_speech=255,255,255)!
    # Поэтому золотую резную рамку и угловые медальоны оставляем яркими и сияющими,
    # а внутренний пергамент благородно затемняем до глубокого антикварно-коньячного тона (lum ~ 85..95),
    # чтобы белый и кремовый шрифт читались с идеальным контрастом (> 7:1)!
    import cv2

    p_arr = np.asarray(src_panel, dtype=np.float32)
    r_c, g_c, b_c = p_arr[:, :, 0], p_arr[:, :, 1], p_arr[:, :, 2]
    # Внутреннее светлое кремовое поле пергамента вплоть до самого витого шнура и угловых медальонов
    inner_cand = ((r_c > 142) & (g_c > 118) & (b_c > 78) & ((r_c - b_c) < 84)).astype(np.uint8)
    # Запрещаем выход за пределы самой внешней золотой кромки
    inner_cand[:18, :] = 0
    inner_cand[-18:, :] = 0
    inner_cand[:, :22] = 0
    inner_cand[:, -22:] = 0
    num_l, labels = cv2.connectedComponents(inner_cand, connectivity=4)
    center_lbl = int(labels[256, 512])
    if center_lbl > 0:
        parch_mask = (labels == center_lbl).astype(np.uint8) * 255
    else:
        parch_mask = inner_cand * 255
    # Слегка расширяем на 3px под самый витой кант, чтобы не осталось светлой белой каймы по краям
    parch_mask = cv2.dilate(parch_mask, np.ones((7, 7), np.uint8), iterations=1)
    parch_w = (cv2.GaussianBlur(parch_mask, (9, 9), 2.0).astype(np.float32) / 255.0)[:, :, None]

    # Тёплая антикварная кожа/пергамент внутри + мягкая виньетка по краям текстового поля
    yy_p, xx_p = np.mgrid[0:512, 0:1024].astype(np.float32)
    vn_x = ((xx_p - 512.0) / 512.0) ** 2
    vn_y = ((yy_p - 256.0) / 256.0) ** 2
    vig = np.clip(1.0 - 0.24 * vn_y - 0.14 * vn_x, 0.68, 1.0)[:, :, None]
    # Благородный тёплый антикварный пергамент (средняя яркость ~93 — золотая середина между
    # белым/кремовым шрифтом NPC+активного ответа и тёмно-коричневыми неактивными вариантами!)
    dark_parch = p_arr * np.array([0.58, 0.50, 0.40], dtype=np.float32)[None, None, :] * vig
    # Рамка остаётся богатой золотой
    frame_rich = np.asarray(
        ImageEnhance.Color(ImageEnhance.Contrast(src_panel).enhance(1.10)).enhance(1.14),
        dtype=np.float32,
    )
    blended = np.clip(frame_rich * (1.0 - parch_w) + dark_parch * parch_w, 0, 255).astype(np.uint8)

    # Полная замкнутая панель 1024x512 -> mes_toolbar.tf
    full_1024 = Image.fromarray(blended, "RGB")
    write_tf(str(tex_dst / "mes_toolbar.tf"), full_1024, has_alpha=False, n_mips=6)

    # Растянутая 4-сегментная лента 4096x512 для dialog00..dialog03.tf!
    # ВАЖНО: в оригинале dialog00 = левый край (есть левая рамка),
    #        dialog01 / dialog02 = середина (только верхняя и нижняя золотые рамки!),
    #        dialog03 = правый край (есть правая рамка)!
    # Берём левый блок 180px с угловыми медальонами, правый блок 180px с угловыми медальонами,
    # а всю центральную часть (x=180..844) плавно растягиваем с зеркальным бесшовным тайлом на 3736px!
    bw = 180
    left_cap = full_1024.crop((0, 0, bw, 512))
    right_cap = full_1024.crop((1024 - bw, 0, 1024, 512))
    mid_strip = full_1024.crop((bw, 0, 1024 - bw, 512))  # 664x512
    mid_flip = mid_strip.transpose(Image.Transpose.FLIP_LEFT_RIGHT)

    # Собираем длинную бесшовную ленту (3736px внутри + 180 слева + 180 справа = 4096px)
    banner = Image.new("RGB", (4096, 512))
    banner.paste(left_cap, (0, 0))
    # 6 стыков зеркального mid_strip (6 * 664 = 3984 -> подгоним точно к 3736)
    inner = Image.new("RGB", (664 * 6, 512))
    for k in range(6):
        inner.paste(mid_strip if k % 2 == 0 else mid_flip, (k * 664, 0))
    inner_fit = inner.resize((4096 - bw * 2, 512), Image.Resampling.LANCZOS)
    banner.paste(inner_fit, (bw, 0))
    banner.paste(right_cap, (4096 - bw, 0))

    for i in range(4):
        seg = banner.crop((i * 1024, 0, (i + 1) * 1024, 512))
        write_tf(str(tt_dst / f"dialog0{i}.tf"), seg, has_alpha=False, n_mips=6)

    # --- town_toolbar/border.tf (512x512) и sle/border.tf (128x128) ---
    # Богатая чёткая чеканная 9-slice золотая рамка со светотенью фаски (как в оригинале, но HD!)
    B = 512
    b_im = Image.new("RGB", (B, B), (192, 152, 74))
    yy, xx = np.mgrid[0:B, 0:B].astype(np.float32)
    # Текстура кованого золота из фрагмента рамки
    gold_tex = full_1024.crop((220, 0, 732, 64)).resize((B, B), Image.Resampling.LANCZOS)
    gt = np.asarray(gold_tex, dtype=np.float32)
    glum = (0.299 * gt[:, :, 0] + 0.587 * gt[:, :, 1] + 0.114 * gt[:, :, 2]) / 255.0
    grain = np.clip(0.86 + 0.28 * glum, 0.72, 1.18)

    d_top = yy
    d_bot = (B - 1) - yy
    d_left = xx
    d_right = (B - 1) - xx
    d_min = np.minimum(np.minimum(d_top, d_bot), np.minimum(d_left, d_right))

    # Внешняя фаска (0..96px): светлая слева-сверху, тёмная бронза справа-снизу
    bevel = np.ones((B, B), dtype=np.float32)
    top_zone = (d_top == d_min) & (d_min < 98)
    left_zone = (d_left == d_min) & (d_min < 98)
    bot_zone = (d_bot == d_min) & (d_min < 98)
    right_zone = (d_right == d_min) & (d_min < 98)

    # Плавный металлический профиль фаски
    t_b = np.clip(d_min / 98.0, 0.0, 1.0)
    prof = 0.65 + 0.55 * np.sin(t_b * math.pi)
    bevel = np.where(top_zone, 1.24 * prof, bevel)
    bevel = np.where(left_zone, 1.14 * prof, bevel)
    bevel = np.where(bot_zone, 0.52 * prof, bevel)
    bevel = np.where(right_zone, 0.62 * prof, bevel)

    # Внутренняя канавка 98..118px и центральное тёплое золотое поле
    groove = (d_min >= 94) & (d_min <= 116)
    inner_f = d_min > 116
    bevel = np.where(groove, 0.42, bevel)
    bevel = np.where(inner_f, 0.94, bevel)

    # Тонкие тиснёные ободки
    rim1 = (d_min >= 4) & (d_min <= 10)
    rim2 = (d_min >= 116) & (d_min <= 126)
    bevel = np.where(rim1, 0.35, bevel)
    bevel = np.where(rim2, 1.28, bevel)

    base_gold = np.array([216.0, 174.0, 82.0], dtype=np.float32)
    b_arr = np.clip(base_gold[None, None, :] * bevel[:, :, None] * grain[:, :, None], 0, 255).astype(np.uint8)
    b_im = Image.fromarray(b_arr, "RGB")
    write_tf(str(tt_dst / "border.tf"), b_im, has_alpha=False, n_mips=6)
    write_tf(str(sle_dst / "border.tf"), b_im.resize((128, 128), Image.Resampling.LANCZOS), has_alpha=False, n_mips=5)

    # --- town_toolbar/knopki.tf (512x128, n_mips=4): 4 чеканные золотые кнопки-стрелки ---
    # 4 ячейки 128x128: [0] Вверх обыч., [1] Вверх активная, [2] Вниз обыч., [3] Вниз активная
    kn = Image.new("RGB", (512, 128), (168, 134, 68))
    # Фон — тёплая золотая панель из пергамента
    bg_strip = full_1024.crop((200, 180, 712, 308)).resize((512, 128), Image.Resampling.LANCZOS)
    bg_strip = ImageEnhance.Brightness(bg_strip).enhance(0.92)
    kn.paste(bg_strip, (0, 0))
    kdr = ImageDraw.Draw(kn)
    for idx, (is_down, is_active) in enumerate([(False, False), (False, True), (True, False), (True, True)]):
        ox = idx * 128
        if not is_down:
            p_out = [(ox + 64, 12), (ox + 116, 114), (ox + 12, 114)]
            p_mid = [(ox + 64, 24), (ox + 104, 106), (ox + 24, 106)]
            p_in = [(ox + 64, 38), (ox + 90, 98), (ox + 38, 98)]
        else:
            p_out = [(ox + 12, 14), (ox + 116, 14), (ox + 64, 116)]
            p_mid = [(ox + 24, 22), (ox + 104, 22), (ox + 64, 104)]
            p_in = [(ox + 38, 30), (ox + 90, 30), (ox + 64, 90)]
        # Тень
        sh = [(x + 3, y + 3) for (x, y) in p_out]
        kdr.polygon(sh, fill=(42, 28, 12))
        # Металлическая основа
        c_out = (248, 214, 112) if is_active else (196, 154, 68)
        c_mid = (128, 86, 28) if is_active else (96, 68, 26)
        c_in = (255, 238, 160) if is_active else (228, 192, 104)
        kdr.polygon(p_out, fill=c_out, outline=(62, 42, 14))
        kdr.polygon(p_mid, fill=c_mid)
        kdr.polygon(p_in, fill=c_in, outline=(255, 242, 185))
    write_tf(str(tt_dst / "knopki.tf"), kn, has_alpha=False, n_mips=4)

    print("  [UI-DLG] Upgraded dialog00..03, mes_toolbar, town_toolbar/border, sle/border & knopki")
    return 8


# ==============================================================================
# 3. ФИЗИЧЕСКИЕ СПЕЦЭФФЕКТЫ МОРСКОГО БОЯ (ДЫМ, ОГОНЬ, ПОЖАРЫ, ДОЖДЬ, ЛУНА)
# ==============================================================================

def _fbm_2d(h: int, w: int, octaves: list[tuple[int, float]], seed: int = 1, shift_y: float = 0.0, shift_x: float = 0.0) -> np.ndarray:
    """Быстрый мультиоктавный гладкий 2D-шум (на базе бикубической интерполяции случайных решёток)."""
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), dtype=np.float32)
    w_sum = 0.0
    for grid_n, amp in octaves:
        gn = max(2, grid_n)
        g = rng.random((gn, gn), dtype=np.float32)
        # Плавный бесшовный сдвиг по фазе для анимации восходящего огня/дыма
        im = Image.fromarray((g * 255.0).astype(np.uint8), "L")
        up = np.asarray(im.resize((w, h), Image.Resampling.BICUBIC), dtype=np.float32) / 255.0
        sy = int(round(shift_y * h)) % h
        sx = int(round(shift_x * w)) % w
        if sy or sx:
            up = np.roll(np.roll(up, sy, axis=0), sx, axis=1)
        acc += up * amp
        w_sum += amp
    return acc / max(w_sum, 1e-6)


def _fire_palette(intensity: np.ndarray) -> np.ndarray:
    """Физическая цветовая кривая пламени (чёрное тело -> раскалённое жёлто-белое ядро для qUINT_bloom)."""
    t = np.clip(intensity, 0.0, 1.0)
    # R быстро выходит к 255, G растёт с середины, B вспыхивает в самом горячем ядре!
    r = np.clip(np.power(t, 0.55) * 320.0, 0, 255)
    g = np.clip(np.power(np.clip((t - 0.14) / 0.86, 0.0, 1.0), 1.15) * 295.0, 0, 255)
    b = np.clip(np.power(np.clip((t - 0.56) / 0.44, 0.0, 1.0), 1.45) * 255.0, 0, 255)
    return np.stack([r, g, b], axis=-1).astype(np.uint8)


def _render_smoke_sheet(size: int, *, dense_gunpowder: bool = True, seed: int = 101) -> Image.Image:
    """16-кадровый (4x4) спрайт-лист объёмного порохового дыма на строго чёрном аддитивном фоне."""
    cell = size // 4
    canvas = np.zeros((size, size, 3), dtype=np.uint8)
    yy, xx = np.mgrid[0:cell, 0:cell].astype(np.float32)
    nx = (xx / (cell - 1)) * 2.0 - 1.0
    ny = (yy / (cell - 1)) * 2.0 - 1.0
    r = np.sqrt(nx * nx + ny * ny)
    # Гарантированное затухание в 0 к границе ячейки (0 швов!)
    edge_fade = np.clip((0.92 - r) / 0.30, 0.0, 1.0)
    edge_fade = edge_fade * edge_fade * (3.0 - 2.0 * edge_fade)

    for idx in range(16):
        row, col = divmod(idx, 4)
        age = idx / 15.0  # 0.0 = свежий залп, 1.0 = рассеявшийся дым
        n1 = _fbm_2d(cell, cell, [(4, 0.50), (8, 0.30), (16, 0.15), (32, 0.05)], seed=seed + idx * 7, shift_y=-age * 0.25)
        n2 = _fbm_2d(cell, cell, [(6, 0.55), (12, 0.30), (24, 0.15)], seed=seed + 500 + idx * 11, shift_x=age * 0.2)

        # Облако расширяется со временем и мягко тает
        rad_cur = 0.42 + 0.44 * age
        blob = np.clip(1.0 - (r / rad_cur) ** 1.75, 0.0, 1.0)
        # Клубы дыма (объёмный контраст)
        billow = np.clip((n1 * 0.68 + n2 * 0.32 - 0.18) * 1.45, 0.0, 1.0)
        opacity = (1.0 - 0.84 * (age ** 1.15)) if dense_gunpowder else (0.92 - 0.86 * (age ** 1.05))
        dens = np.clip(blob * (0.45 + 0.85 * billow) * edge_fade * opacity, 0.0, 1.0)

        # Внутренняя 3D-подсветка облака сверху-слева + лёгкий тёплый отблеск пороха на первых 4 кадрах!
        light = np.clip(0.74 - 0.26 * ny - 0.18 * nx + 0.35 * (n1 - 0.5), 0.35, 1.25)
        flash = max(0.0, 1.0 - age * 4.2) * np.exp(-(r * r) / 0.12)
        base_gray = dens * light * (228.0 if dense_gunpowder else 205.0)

        cr = np.clip(base_gray * 1.03 + flash * 165.0, 0, 255)
        cg = np.clip(base_gray * 0.99 + flash * 102.0, 0, 255)
        cb = np.clip(base_gray * 0.94 + flash * 32.0, 0, 255)

        y0, x0 = row * cell, col * cell
        canvas[y0 : y0 + cell, x0 : x0 + cell] = np.stack([cr, cg, cb], axis=-1).astype(np.uint8)
    return Image.fromarray(canvas, "RGB")


def _render_flame_sheet(size: int, *, mode: str = "tall", seed: int = 202) -> Image.Image:
    """16-кадровый (4x4) спрайт-лист живого огня с искрами на строго чёрном фоне.
    mode: 'tall' (fire1), 'wall' (fire2 / fire_fort), 'torch' (fire3 / fire4).
    """
    cell = size // 4
    canvas = np.zeros((size, size, 3), dtype=np.uint8)
    yy, xx = np.mgrid[0:cell, 0:cell].astype(np.float32)
    u = xx / (cell - 1)   # 0..1 слева направо
    v = yy / (cell - 1)   # 0..1 сверху вниз (0 = вершина языка, 1 = основание огня)
    nx = u * 2.0 - 1.0

    # Безопасное затухание по краям ячейки
    ex = np.clip((0.95 - np.abs(nx)) / 0.16, 0.0, 1.0)
    ey = np.clip(np.minimum(v / 0.14, (1.0 - v) / 0.08), 0.0, 1.0)
    border_fade = ex * ey

    rng = np.random.default_rng(seed)

    for idx in range(16):
        row, col = divmod(idx, 4)
        phase = idx / 16.0
        # Восходящая турбулентность (пламя тянется вверх!)
        n_low = _fbm_2d(cell, cell, [(4, 0.55), (8, 0.30), (16, 0.15)], seed=seed + 10, shift_y=-phase * 1.0, shift_x=0.04 * math.sin(phase * 2 * math.pi))
        n_hi = _fbm_2d(cell, cell, [(8, 0.45), (16, 0.35), (32, 0.20)], seed=seed + 77, shift_y=-phase * 2.0, shift_x=-0.05 * math.cos(phase * 2 * math.pi))
        turb = n_low * 0.62 + n_hi * 0.38

        if mode == "tall":
            # Высокий сужающийся факел/костёр огня по центру
            sway = 0.12 * np.sin(phase * 2 * math.pi + (1.0 - v) * 3.8) * (1.0 - v)
            width = 0.14 + 0.32 * np.power(v, 0.72)
            dx = (nx - sway + (turb - 0.5) * 0.34 * (1.0 - v * 0.5)) / np.maximum(width, 0.05)
            shape = np.exp(-1.65 * dx * dx) * np.power(np.clip(v * 1.15, 0.0, 1.0), 0.75) * np.clip((1.02 - v) / 0.12, 0.0, 1.0)
            inten = np.clip((shape * (0.62 + 0.92 * turb) - 0.16) * 1.42, 0.0, 1.0) * border_fade
        elif mode == "wall":
            # Широкий фронт горящих языков пламени по низу (корабль/форт в огне!)
            # 3–4 отдельных танцующих языка пламени по ширине ячейки
            tongues = np.zeros_like(u)
            for ti, (tx, tw, th, ph) in enumerate([(0.20, 0.16, 0.68, 0.0), (0.43, 0.18, 0.86, 1.7), (0.66, 0.17, 0.78, 3.4), (0.84, 0.14, 0.62, 5.1)]):
                sw = 0.05 * np.sin(phase * 2 * math.pi + ph + (1.0 - v) * 4.5) * (1.0 - v)
                h_cur = th * (0.86 + 0.16 * math.sin(phase * 2 * math.pi + ph))
                # v от 1 (низ) до 1 - h_cur (верх языка)
                vn = np.clip((v - (1.0 - h_cur)) / max(h_cur, 0.1), 0.0, 1.0)
                w_local = tw * (0.35 + 0.85 * np.power(vn, 0.65))
                d = (u - tx - sw + (turb - 0.5) * 0.12 * (1.0 - vn)) / np.maximum(w_local, 0.03)
                tongues = np.maximum(tongues, np.exp(-1.8 * d * d) * np.power(vn, 0.65))
            # Жаркое основание пожара
            base_glow = np.exp(-((1.0 - v) / 0.24) ** 2) * 0.85 * ex
            inten = np.clip((np.maximum(tongues, base_glow) * (0.55 + 0.98 * turb) - 0.15) * 1.48, 0.0, 1.0) * border_fade
        else:
            # Огненный факел / вспышка fire3 / fire4 (живой каплевидный язык огня вверх с тёплым ореолом!)
            ny = (v - 0.56) * 2.0
            sway = 0.14 * np.sin(phase * 2 * math.pi + (0.7 - ny) * 3.4) * np.clip(0.8 - ny, 0.0, 1.4)
            # Сужается кверху как реальное пламя факела (шире внизу, острый кончик сверху)
            w_t = 0.24 + 0.26 * np.clip((ny + 0.7) / 1.4, 0.0, 1.0)
            dx = (nx - sway + (turb - 0.5) * 0.26 * np.clip(0.5 - ny, 0.0, 1.0)) / np.maximum(w_t, 0.08)
            dy = (ny + 0.05) / 0.68
            core = np.exp(-(1.55 * dx * dx + 1.45 * dy * dy)) * np.clip((0.92 - ny) / 0.22, 0.0, 1.0)
            halo = np.exp(-0.85 * ((nx * 1.45) ** 2 + (ny * 1.15) ** 2)) * 0.30
            inten = np.clip((core * (0.64 + 0.78 * turb) + halo - 0.12) * 1.38, 0.0, 1.0) * border_fade

        rgb = _fire_palette(inten)

        # Летящие яркие искры (оживляют огонь под ReShade Bloom!)
        n_sparks = 14 if mode == "wall" else (9 if mode == "tall" else 4)
        for sp in range(n_sparks):
            sp_phase = (phase + sp * 0.193) % 1.0
            sx = int(round((0.18 + 0.64 * ((sp * 0.371 + 0.12 * math.sin(sp_phase * 6.28 + sp)) % 1.0)) * cell))
            sy = int(round((0.88 - sp_phase * (0.72 if mode != "torch" else 0.45)) * cell))
            if 4 <= sx < cell - 4 and 4 <= sy < cell - 4:
                rad_s = 2 if (sp % 3 == 0) else 1
                bright = int(255 * (1.0 - sp_phase * 0.55))
                y1, y2 = max(0, sy - rad_s), min(cell, sy + rad_s + 1)
                x1, x2 = max(0, sx - rad_s), min(cell, sx + rad_s + 1)
                rgb[y1:y2, x1:x2, 0] = np.maximum(rgb[y1:y2, x1:x2, 0], bright)
                rgb[y1:y2, x1:x2, 1] = np.maximum(rgb[y1:y2, x1:x2, 1], int(bright * 0.82))
                rgb[y1:y2, x1:x2, 2] = np.maximum(rgb[y1:y2, x1:x2, 2], int(bright * 0.38))

        y0, x0 = row * cell, col * cell
        canvas[y0 : y0 + cell, x0 : x0 + cell] = rgb
    return Image.fromarray(canvas, "RGB")


def _render_fire_explosion_512(seed: int = 303) -> Image.Image:
    """fire.tf (512x512, 4x4): 1-й ряд — языки взрыва, 2-й ряд — огненный шар, 3-й — дым, 4-й — чистый чёрный (без 'EMPTY'!)."""
    cell = 128
    canvas = np.zeros((512, 512, 3), dtype=np.uint8)
    yy, xx = np.mgrid[0:cell, 0:cell].astype(np.float32)
    nx = (xx / (cell - 1)) * 2.0 - 1.0
    ny = (yy / (cell - 1)) * 2.0 - 1.0
    r = np.sqrt(nx * nx + ny * ny)
    ef = np.clip((0.92 - r) / 0.25, 0.0, 1.0)

    # Ряд 0: нарастающее пламя взрыва (4 фазы)
    for col in range(4):
        t = (col + 1) / 4.0
        n = _fbm_2d(cell, cell, [(4, 0.5), (8, 0.3), (16, 0.2)], seed=seed + col * 13)
        v = yy / (cell - 1)
        shape = np.exp(-2.2 * (nx / (0.45 + 0.35 * t)) ** 2) * np.power(v, 0.8) * (0.45 + 0.65 * t)
        inten = np.clip((shape * (0.5 + 1.1 * n) - 0.12) * 1.45, 0.0, 1.0) * ef
        canvas[0:cell, col * cell : (col + 1) * cell] = _fire_palette(inten)

    # Ряд 1: огненный взрывной шар, переходящий в жаркий дым
    for col in range(4):
        cool = col / 3.0
        n = _fbm_2d(cell, cell, [(4, 0.45), (8, 0.35), (16, 0.20)], seed=seed + 100 + col * 17)
        ball = np.clip(1.0 - r / (0.78 + 0.12 * cool), 0.0, 1.0)
        inten = np.clip((ball * (0.55 + 0.85 * n) - 0.10) * (1.28 - 0.55 * cool), 0.0, 1.0) * ef
        rgb = _fire_palette(inten).astype(np.float32)
        # Примешиваем тёплый дым по мере остывания
        smoke_g = np.clip(ball * n * ef * 155.0 * cool, 0, 255)
        rgb[:, :, 0] = np.clip(rgb[:, :, 0] + smoke_g * 0.9, 0, 255)
        rgb[:, :, 1] = np.clip(rgb[:, :, 1] + smoke_g * 0.85, 0, 255)
        rgb[:, :, 2] = np.clip(rgb[:, :, 2] + smoke_g * 0.80, 0, 255)
        canvas[cell : 2 * cell, col * cell : (col + 1) * cell] = rgb.astype(np.uint8)

    # Ряд 2: рассеивающийся пороховой дым
    for col in range(4):
        fade = 1.0 - col * 0.24
        n = _fbm_2d(cell, cell, [(4, 0.45), (8, 0.35), (16, 0.20)], seed=seed + 200 + col * 19)
        ball = np.clip(1.0 - r / 0.86, 0.0, 1.0)
        g = np.clip(ball * (0.35 + 0.90 * n) * ef * fade * 200.0, 0, 255).astype(np.uint8)
        canvas[2 * cell : 3 * cell, col * cell : (col + 1) * cell] = np.stack([g, g, g], axis=-1)

    return Image.fromarray(canvas, "RGB")


def _render_spl_rain_1024(seed: int = 404) -> Image.Image:
    """spl_rain.tf (1024x1024, 4x4): кристальные всплески воды/брызг от ядер и дождя (аддитивные)."""
    size = 1024
    cell = 256
    canvas = np.zeros((size, size, 3), dtype=np.uint8)
    yy, xx = np.mgrid[0:cell, 0:cell].astype(np.float32)
    u = xx / (cell - 1)
    v = yy / (cell - 1)
    nx = u * 2.0 - 1.0

    for idx in range(16):
        row, col = divmod(idx, 4)
        # Повторяем прогрессию оригинала: от низкой короны брызг (верхние ряды) к высокому столбу всплеска (нижний ряд)
        t = idx / 15.0
        h_plume = 0.14 + 0.78 * (t ** 1.15)
        w_plume = 0.24 - 0.12 * t + 0.06 * math.sin(t * math.pi)
        n = _fbm_2d(cell, cell, [(8, 0.45), (16, 0.35), (32, 0.20)], seed=seed + idx * 23)

        # Вертикальная координата от низа ячейки (v=0.96 -> 0, вершина -> 1)
        vy = (0.96 - v) / max(h_plume, 0.08)
        in_v = (vy >= 0.0) & (vy <= 1.0)
        # Сужение к вершине + корона-веер брызг
        local_w = w_plume * (0.42 + 0.72 * np.clip(1.0 - vy * 0.65, 0.0, 1.0))
        dx = nx / np.maximum(local_w, 0.02)
        plume = np.where(in_v, np.exp(-2.1 * dx * dx) * np.power(np.maximum(0.0, np.sin(np.clip(vy, 0.0, 1.0) * math.pi)), 0.55), 0.0)
        # Струйки и капли
        streaks = np.clip((n - 0.22) * 1.75, 0.0, 1.0)
        # Водяное кольцо у основания всплеска
        ring_v = np.exp(-((v - 0.92) / 0.045) ** 2) * np.exp(-((np.abs(nx) - (0.14 + 0.12 * (1.0 - t))) / 0.08) ** 2)
        val = np.clip((plume * (0.55 + 0.95 * streaks) + ring_v * 0.75) * 1.15, 0.0, 1.0)

        cr = np.clip(val * 188.0 + (val ** 2) * 55.0, 0, 255).astype(np.uint8)
        cg = np.clip(val * 228.0 + (val ** 2) * 28.0, 0, 255).astype(np.uint8)
        cb = np.clip(val * 248.0 + (val ** 2) * 10.0, 0, 255).astype(np.uint8)
        y0, x0 = row * cell, col * cell
        canvas[y0 : y0 + cell, x0 : x0 + cell] = np.stack([cr, cg, cb], axis=-1)
    return Image.fromarray(canvas, "RGB")


def _render_moons(base_game: Path, target_game: Path) -> None:
    """Облагораживает moon_m.tf и moon_pl.tf (1024x1024): чёткие кратеры + благородное серебристое сияние."""
    for fn in ("moon_m.tf", "moon_pl.tf"):
        src = base_game / "RESOURCE" / "TEXTURES" / fn
        dst = target_game / "RESOURCE" / "TEXTURES" / fn
        if not src.is_file():
            continue
        im, meta = read_tf(str(src))
        rgb = im.convert("RGB")
        # Усиливаем микроконтраст кратеров, добавляем мягкий лунный ореол и чистый чёрный космос по краям
        sharp = ImageEnhance.Sharpness(rgb).enhance(1.65)
        sharp = ImageEnhance.Contrast(sharp).enhance(1.16)
        glow = sharp.filter(ImageFilter.GaussianBlur(18))
        s_arr = np.asarray(sharp, dtype=np.float32)
        g_arr = np.asarray(glow, dtype=np.float32)
        # Лёгкий серебристо-голубой оттенок ореола
        g_tint = g_arr * np.array([0.84, 0.92, 1.12], dtype=np.float32)
        out = np.clip(s_arr * 0.96 + g_tint * 0.28, 0, 255)
        # Зануляем фон < 5 чтобы не было квадратного стыка на ночном небе
        lum = 0.299 * out[:, :, 0] + 0.587 * out[:, :, 1] + 0.114 * out[:, :, 2]
        fade = np.clip((lum - 4.0) / 10.0, 0.0, 1.0)[:, :, None]
        out = (out * fade).astype(np.uint8)
        write_tf(str(dst), Image.fromarray(out, "RGB"), has_alpha=False, n_mips=meta["n_mips"])


def _build_fx_suite(base_game: Path, target_game: Path) -> int:
    tex_dst = target_game / "RESOURCE" / "TEXTURES"

    write_tf(str(tex_dst / "smoke.tf"), _render_smoke_sheet(512, dense_gunpowder=True, seed=101), has_alpha=False, n_mips=6)
    write_tf(str(tex_dst / "smoke_n.tf"), _render_smoke_sheet(1024, dense_gunpowder=False, seed=141), has_alpha=False, n_mips=7)
    write_tf(str(tex_dst / "fire.tf"), _render_fire_explosion_512(seed=303), has_alpha=False, n_mips=6)
    write_tf(str(tex_dst / "fire1.tf"), _render_flame_sheet(1024, mode="tall", seed=202), has_alpha=False, n_mips=7)
    write_tf(str(tex_dst / "fire2.tf"), _render_flame_sheet(1024, mode="wall", seed=233), has_alpha=False, n_mips=7)
    write_tf(str(tex_dst / "fire_fort.tf"), _render_flame_sheet(1024, mode="wall", seed=277), has_alpha=False, n_mips=7)
    write_tf(str(tex_dst / "fire3.tf"), _render_flame_sheet(1024, mode="torch", seed=311), has_alpha=False, n_mips=7)
    write_tf(str(tex_dst / "fire4.tf"), _render_flame_sheet(1024, mode="torch", seed=347), has_alpha=False, n_mips=7)
    write_tf(str(tex_dst / "spl_rain.tf"), _render_spl_rain_1024(seed=404), has_alpha=False, n_mips=7)

    # fakel_fire.tf (256x256): богатый вертикальный огненный градиент для 3D-факелов
    yy, xx = np.mgrid[0:256, 0:256].astype(np.float32)
    v = 1.0 - yy / 255.0  # 1 вверху, 0 внизу
    n = _fbm_2d(256, 256, [(6, 0.55), (12, 0.30), (24, 0.15)], seed=512)
    # Яркое тёплое золото сверху -> горячий оранжевый -> чёрное затухание в самом низу
    inten = np.clip((v ** 1.25) * (0.72 + 0.36 * n) - 0.08, 0.0, 0.92)
    f_arr = _fire_palette(inten)
    write_tf(str(tex_dst / "fakel_fire.tf"), Image.fromarray(f_arr, "RGB"), has_alpha=False, n_mips=5)

    _render_moons(base_game, target_game)
    print("  [FX] Upgraded smoke, smoke_n, fire, fire1..4, fire_fort, fakel_fire, spl_rain, moon_m & moon_pl")
    return 12


def remaster_hud_and_fx(base_game: Path, target_game: Path) -> None:
    c1 = _build_compass_suite(base_game, target_game)
    c2 = _build_dialog_ui_suite(target_game)
    c3 = _build_fx_suite(base_game, target_game)
    print(f"[HUD-FX] Completed all {c1 + c2 + c3} HUD, dialog frame & sea-battle FX textures!")


def main() -> int:
    base = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent.parent / "Game"
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else (ROOT_DIR / "Evidence" / "qa-poc" / "Game")
    remaster_hud_and_fx(base, target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
