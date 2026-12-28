"""Генератор 6 новых классов кораблей «Золотой Предел», текстур 512px всех корпусов/палуб и арены штурма форта.

Создаёт:
1. 6 совершенно новых классов кораблей в RESOURCE/WORLDS/Ships.idf (индексы 44..49, 0..43 нетронуты!):
   - gr_zlatokryl : Златокрылый Шлюп (класс 6, стартовый корабль Николаса Шарпа!)
   - gr_clipper   : Клипер Синдиката (класс 3, быстрейший рейдер Золотого Синдиката)
   - gr_frigate   : Фрегат Лиги Маяков (класс 2, элитный линейный фрегат Лиги)
   - gr_ironclad  : Броненосный Галеон Армады (класс 1, кованая броня и носовой таран)
   - gr_xebec     : Шебека Туманов (класс 4, маневренный корсарский охотник Братства)
   - gr_flagship  : Архифлагман Предела (класс 1, легендарный 98-пушечный флагман Пятого Флага)
2. 6 художественных карточек кораблей 231x193 16-bit TGA (IMAGES/GOODS/SHIPS/<id>_lg.tga).
3. Русские названия и описания (TEXTS/RUSSIAN/GOODS/SHIPS/<id>.nme/.txt).
4. Файлы сборки RESOURCE/DESC/<id>.def (на базе проверенных пушек/мачт/парусов донора + наш новый 3D-корпус <id>.cff).
5. Уникальные 512px текстуры корпусов, палуб и 3D-декора (gr_sdec_<id>.tf + перекрашенные наборы каждого корабля)
   + обновление базовых корабельных палуб/бортов и текстур арены штурма форта Fortus.CfF!
6. Добавление новых кораблей на верфи всех 26 островов (IMAGES/GOODS/ISLANDS/*.sht).
"""
from __future__ import annotations

import math
import os
import shutil
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
for p in (str(SCRIPT_DIR), str(ROOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from Design.WorldAtlas import ISLANDS
from cff_codec import read_cff
from tf_codec import encode_tga_16, read_tf, write_tf


@dataclass(frozen=True)
class NewShipSpec:
    id: str                     # filename в Ships.idf (и имя .def / .cff / .nme / .txt)
    tag: str                    # короткий префикс текстур (<=6 символов)
    donor_def: str              # базовый .def для пушек/мачт/парусов/такелажа
    donor_cff: str              # базовый .cff корпус донора
    icon: str                   # валидный нативный icon из Ships.idf (для HUD/статуса)
    art_file: str               # имя арта в Assets/ships/
    name_cat: str               # '1'=военный(0x62), '2'=торговый(0x64), '3'=универсальный(0x66)
    ship_class: int             # 1..6
    en_type: str                # type в Ships.idf
    ru_name: str                # .nme (без ё/«/»/—)
    ru_desc: str                # .txt (без ё/«/»/—)
    capacity: int
    maxcrew: int
    mincrew: int
    length: int
    speedrate: str
    turnrate: int
    hitpoint: int
    draft: str
    damagemin: int
    cannonback: str
    cannonforward: str
    cannonstotal: int
    buyprice: int
    sellprice: int
    deckcannons: str
    weapon_type: int
    # Палитра 3D-обшивки и декора (RGB)
    hull_rgb: tuple[int, int, int]      # основной цвет борта
    trim_rgb: tuple[int, int, int]      # металл/золото/броня/отделка
    glow_rgb: tuple[int, int, int]      # свет кормовых фонарей
    accent_rgb: tuple[int, int, int]    # флагманский акцент/полоса
    hull_strength: float                # сила тонировки корпуса (0..1)
    faction_style: str                  # synd / leag / arma / mist / fifth


NEW_SHIPS: tuple[NewShipSpec, ...] = (
    NewShipSpec(
        id="gr_zlatokryl",
        tag="grzk",
        donor_def="Sloop.def",
        donor_cff="Sloop.CfF",
        icon="sloop",
        art_file="gr_zlatokryl.jpg",
        name_cat="1",
        ship_class=6,
        en_type="Goldenwing Schooner",
        ru_name="Златокрылый Шхунер",
        ru_desc=(
            "Стремительный балтиморский клипер-шхунер новой постройки с бирюзово-золотым "
            "корпусом, резным носовым украшением и усиленным набором шпангоутов. "
            "Превосходит обычные шлюпы в скорости, маневренности и прочности корпуса."
        ),
        capacity=650, maxcrew=55, mincrew=15, length=18,
        speedrate="11.2", turnrate=56, hitpoint=1050, draft="5,7", damagemin=350,
        cannonback="2,0,0", cannonforward="0", cannonstotal=12,
        buyprice=11500, sellprice=9500, deckcannons="5,0,0", weapon_type=1,
        hull_rgb=(20, 128, 118), trim_rgb=(242, 198, 72), glow_rgb=(255, 214, 110), accent_rgb=(238, 192, 66),
        hull_strength=0.80, faction_style="synd",
    ),
    NewShipSpec(
        id="gr_clipper",
        tag="grcl",
        donor_def="Corvette.def",
        donor_cff="Corvette.CfF",
        icon="corvette",
        art_file="gr_clipper.jpg",
        name_cat="1",
        ship_class=3,
        en_type="Syndicate Clipper",
        ru_name="Клипер Синдиката",
        ru_desc=(
            "Фирменный трехмачтовый рейдер Золотого Синдиката с узким изумрудным корпусом, "
            "золотым астролябическим шпироном и роскошной кормовой галереей. Самый быстрый "
            "корабль третьего класса во всем Золотом Пределе."
        ),
        capacity=1900, maxcrew=290, mincrew=55, length=38,
        speedrate="14.2", turnrate=44, hitpoint=7400, draft="12,15", damagemin=2400,
        cannonback="0,0,2", cannonforward="0", cannonstotal=26,
        buyprice=46000, sellprice=41000, deckcannons="0,0,12", weapon_type=5,
        hull_rgb=(18, 124, 104), trim_rgb=(244, 202, 76), glow_rgb=(255, 222, 120), accent_rgb=(238, 194, 62),
        hull_strength=0.82, faction_style="synd",
    ),
    NewShipSpec(
        id="gr_frigate",
        tag="grfr",
        donor_def="VFrigat.def",
        donor_cff="VFrigat.CfF",
        icon="frigate",
        art_file="gr_frigate.jpg",
        name_cat="1",
        ship_class=2,
        en_type="Beacon League Frigate",
        ru_name="Фрегат Лиги Маяков",
        ru_desc=(
            "Парадный линейный фрегат Лиги Маяков с королевским лазурно-серебряным "
            "корпусом, высоким резным ютом и усиленной батареей. Сочетает тяжелый залп "
            "фрегата второго класса с отличной мореходностью в штормовых проливах."
        ),
        capacity=2400, maxcrew=360, mincrew=70, length=46,
        speedrate="12.2", turnrate=36, hitpoint=9600, draft="14,17", damagemin=3200,
        cannonback="0,0,2", cannonforward="0", cannonstotal=34,
        buyprice=56000, sellprice=50000, deckcannons="0,0,16", weapon_type=5,
        hull_rgb=(36, 86, 168), trim_rgb=(232, 238, 246), glow_rgb=(255, 228, 134), accent_rgb=(242, 240, 232),
        hull_strength=0.82, faction_style="leag",
    ),
    NewShipSpec(
        id="gr_ironclad",
        tag="grir",
        donor_def="Wargalleon.def",
        donor_cff="Wargaleon.cff",
        icon="wargalleon",
        art_file="gr_ironclad.jpg",
        name_cat="1",
        ship_class=1,
        en_type="Armada Ironclad Dreadnought",
        ru_name="Броненосный Дредноут",
        ru_desc=(
            "Тяжелый стальной броненосец Железной Армады с клепаной броневой обшивкой, "
            "наклонным казематом и интегрированным таранным форштевнем. Неспешен на "
            "поворотах, но выдерживает чудовищный огонь фортов и эскадр."
        ),
        capacity=3800, maxcrew=480, mincrew=95, length=38,
        speedrate="8.2", turnrate=22, hitpoint=16800, draft="14,18", damagemin=4800,
        cannonback="0,0,2", cannonforward="2", cannonstotal=40,
        buyprice=78000, sellprice=69000, deckcannons="0,0,18", weapon_type=7,
        hull_rgb=(44, 42, 48), trim_rgb=(88, 92, 102), glow_rgb=(255, 72, 42), accent_rgb=(156, 28, 32),
        hull_strength=0.78, faction_style="arma",
    ),
    NewShipSpec(
        id="gr_xebec",
        tag="grxb",
        donor_def="ABrig.def",
        donor_cff="ABrig.cff",
        icon="brig",
        art_file="gr_xebec.jpg",
        name_cat="1",
        ship_class=4,
        en_type="Mist Brotherhood Xebec",
        ru_name="Шебека Туманов",
        ru_desc=(
            "Хищный корсарский охотник Братства Туманов с угольно-черным корпусом, алой "
            "боевой полосой и бронзовыми абордажными шипами вдоль фальшборта. Создана для "
            "молниеносных перехватов и дерзкого абордажа."
        ),
        capacity=1350, maxcrew=195, mincrew=38, length=32,
        speedrate="13.4", turnrate=52, hitpoint=3400, draft="9,12", damagemin=1100,
        cannonback="0,2,0", cannonforward="0", cannonstotal=16,
        buyprice=29500, sellprice=26000, deckcannons="0,7,0", weapon_type=3,
        hull_rgb=(42, 34, 38), trim_rgb=(188, 138, 66), glow_rgb=(255, 168, 52), accent_rgb=(148, 24, 34),
        hull_strength=0.74, faction_style="mist",
    ),
    NewShipSpec(
        id="gr_flagship",
        tag="grfl",
        donor_def="Manowar.def",
        donor_cff="Manowar.CfF",
        icon="manowar",
        art_file="gr_flagship.jpg",
        name_cat="1",
        ship_class=1,
        en_type="Arch-Flagship of the Reach",
        ru_name="Архифлагман Предела",
        ru_desc=(
            "Легендарный 98-пушечный перворанговый гигант из черного эбенового дерева "
            "в богатой барочной позолоте с крылатой астролябией на носу и тройной кормовой "
            "галереей. Абсолютная вершина кораблестроения Золотого Предела."
        ),
        capacity=6500, maxcrew=850, mincrew=180, length=64,
        speedrate="12.2", turnrate=28, hitpoint=22000, draft="21,24", damagemin=7600,
        cannonback="0,0,6", cannonforward="0", cannonstotal=98,
        buyprice=135000, sellprice=118000, deckcannons="0,0,46", weapon_type=7,
        hull_rgb=(30, 32, 42), trim_rgb=(242, 198, 76), glow_rgb=(255, 212, 92), accent_rgb=(218, 174, 58),
        hull_strength=0.76, faction_style="fifth",
    ),
)

NEW_SHIP_BY_ID: dict[str, NewShipSpec] = {s.id: s for s in NEW_SHIPS}


def align_def_cannons_to_hull(def_data: bytearray, hull_cff: Path) -> tuple[int, int]:
    """Исправляет ошибочные ссылки Cannon.clf -> cannon.cff и проецирует бортовые точки пушек (flg=203)
    на реальную геометрию нового 3D-корпуса hull_cff (чтобы ни одна пушка не висела мимо борта)."""
    m = read_cff(str(hull_cff))
    tris: list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]] = []
    for mesh in m.meshes:
        verts = mesh.vertices
        for f in mesh.faces:
            tris.append((verts[f[0]], verts[f[1]], verts[f[2]]))

    def _ray_x_hits(y: float, z: float) -> list[float]:
        hits: list[float] = []
        for a, b, c in tris:
            ay, az = a[1], a[2]
            by, bz = b[1], b[2]
            cy, cz = c[1], c[2]
            v0y, v0z = cy - ay, cz - az
            v1y, v1z = by - ay, bz - az
            v2y, v2z = y - ay, z - az
            den = v0y * v1z - v1y * v0z
            if abs(den) < 1e-12:
                continue
            u = (v2y * v1z - v1y * v2z) / den
            v = (v0y * v2z - v2y * v0z) / den
            if u >= -1e-5 and v >= -1e-5 and (u + v) <= 1.0 + 1e-5:
                hits.append(a[0] + u * (c[0] - a[0]) + v * (b[0] - a[0]))
        return hits

    cnt = struct.unpack_from("<I", def_data, 0)[0]
    fixed_names = 0
    fixed_pos = 0
    for i in range(cnt):
        off = 4 + i * 296
        cid, flg, parent = struct.unpack_from("<III", def_data, off)
        if flg != 203:
            continue
        nm = bytes(def_data[off + 12 : off + 268]).split(b"\x00", 1)[0].decode("cp1251", "replace")
        if nm.lower() == "cannon.clf":
            def_data[off + 12 : off + 268] = b"cannon.cff".ljust(256, b"\x00")
            fixed_names += 1

        px, py, pz, rx, ry, rz = struct.unpack_from("<6f", def_data, off + 268)
        ang = ry % (2.0 * math.pi)
        if abs(math.sin(ang)) <= 0.7:
            continue
        hits = _ray_x_hits(py, pz)
        if hits:
            continue
        # Ищем ближайший уровень y (с шагом 0.005) в той же продольной координате pz (или с малым сдвигом z)
        best: tuple[float, float, float, float] | None = None
        side_sign = 1.0 if px >= 0.0 else -1.0
        for dz in (0.0, -0.015, 0.015, -0.03, 0.03, -0.05, 0.05):
            cand_z = pz + dz
            for step in range(1, 55):
                for sy in (-1.0, 1.0):
                    cand_y = py + sy * step * 0.005
                    chits = _ray_x_hits(cand_y, cand_z)
                    if not chits:
                        continue
                    same_side = [h for h in chits if h * side_sign > 0.005]
                    if not same_side:
                        continue
                    target_x = max(same_side) if side_sign > 0 else min(same_side)
                    dist = abs(cand_y - py) + abs(dz) * 1.5
                    if best is None or dist < best[0]:
                        best = (dist, target_x, cand_y, cand_z)
                if best is not None and best[0] <= step * 0.005:
                    break
            if best is not None and dz == 0.0:
                break
        if best is not None:
            _, nx, ny, nz = best
            struct.pack_into("<3f", def_data, off + 268, nx, ny, nz)
            fixed_pos += 1
    return fixed_names, fixed_pos


def _safe_cp1251(text: str) -> bytes:
    repl = (("Ё", "Е"), ("ё", "е"), ("—", "-"), ("–", "-"), ("«", '"'), ("»", '"'), ("…", "..."))
    for a, b in repl:
        text = text.replace(a, b)
    return text.encode("cp1251", "replace")


def _load_master_tex(name: str, size: int = 512) -> np.ndarray | None:
    p = ROOT_DIR / "Assets" / "textures" / name
    if not p.is_file():
        return None
    im = Image.open(p).convert("RGB").resize((size, size), Image.Resampling.LANCZOS)
    return np.asarray(im, dtype=np.float32)


def _blend_wood_and_tint(
    orig_im: Image.Image,
    master_arr: np.ndarray | None,
    target_rgb: tuple[int, int, int] | None,
    tint_strength: float = 0.0,
    wood_detail: float = 0.28,
    accent_rgb: tuple[int, int, int] | None = None,
    is_stern: bool = False,
) -> Image.Image:
    """Апгрейдит текстуру корабля с сохранением пушечных портов, окон, резьбы и альфа-канала."""
    has_alpha = orig_im.mode == "RGBA"
    alpha_ch = orig_im.split()[3] if has_alpha else None
    rgb = orig_im.convert("RGB")
    w, h = rgb.size
    # Поднимаем низкое разрешение (64/128) до чётких 256px (512px для основных бортов/палуб <=512)
    tw = min(512, max(256, w * 2)) if max(w, h) <= 256 else min(512, w)
    th = min(512, max(256, h * 2)) if max(w, h) <= 256 else min(512, h)
    # Гарантируем степень двойки для DX7/Storm 1.0!
    tw = 1 << (tw - 1).bit_length()
    th = 1 << (th - 1).bit_length()
    tw = min(512, max(64, tw))
    th = min(512, max(64, th))
    if (tw, th) != (w, h):
        rgb = rgb.resize((tw, th), Image.Resampling.LANCZOS)
        if alpha_ch is not None:
            alpha_ch = alpha_ch.resize((tw, th), Image.Resampling.NEAREST)

    arr = np.asarray(rgb, dtype=np.float32)
    lum = (0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]) / 255.0

    # Сохраняем тёмные пушечные порты и очень яркие окна/резьбу (не закрашиваем их наглухо!)
    port_or_window = (lum < 0.14) | ((lum > 0.78) & is_stern)

    # 1. Деликатная фактура дерева высокого разрешения из мастер-текстуры (high-pass detail overlay)
    if master_arr is not None and wood_detail > 0.0:
        m_im = Image.fromarray(master_arr.astype(np.uint8), "RGB").resize((tw, th), Image.Resampling.LANCZOS)
        m_arr = np.asarray(m_im, dtype=np.float32)
        m_mean = m_arr.mean(axis=(0, 1), keepdims=True)
        # Переносим только фактуру волокон и швов (центрованную вокруг 1.0)
        detail = np.clip(m_arr / np.maximum(m_mean, 1.0), 0.55, 1.45)
        detail_mask = np.where(port_or_window, 0.08, wood_detail)[:, :, None]
        arr = np.clip(arr * (1.0 - detail_mask + detail_mask * detail), 0, 255)

    # 2. Фирменная окраска корпуса/борта (если задана для нового корабля)
    if target_rgb is not None and tint_strength > 0.0:
        lum2 = (0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]) / 255.0
        # Поднимаем средний тон тёмного оригинала, чтобы фирменный цвет державы был сочным и читаемым в море!
        lum_boost = np.clip(0.32 + 1.18 * np.power(np.clip(lum2, 0.0, 1.0), 0.82), 0.18, 1.45)
        tinted = np.zeros_like(arr)
        for ch in range(3):
            tinted[:, :, ch] = np.clip(target_rgb[ch] * lum_boost, 0, 255)
        # Если задан акцент (золотая/алая полоса на корме или верхнем фальшборте)
        if accent_rgb is not None and is_stern:
            gold_mask = (lum2 > 0.45) & (lum2 < 0.86)
            for ch in range(3):
                tinted[:, :, ch] = np.where(gold_mask, np.clip(accent_rgb[ch] * (0.55 + 0.65 * lum2), 0, 255), tinted[:, :, ch])
        eff_str = np.where(port_or_window, tint_strength * 0.12, tint_strength)[:, :, None]
        arr = np.clip(arr * (1.0 - eff_str) + tinted * eff_str, 0, 255)

    out_rgb = Image.fromarray(arr.astype(np.uint8), "RGB")
    if has_alpha and alpha_ch is not None:
        return Image.merge("RGBA", (*out_rgb.split(), alpha_ch))
    return out_rgb


def _make_ship_decor_atlas(spec: NewShipSpec, hull_master: np.ndarray | None) -> Image.Image:
    """Генерирует 512x512 атлас для новых 3D-деталей корабля (носовая фигура, броня, галереи, светящиеся фонари):
      [0] Левый-верх (u 0..0.5, v 0..0.5): окрашенный борт / фальшборт / бронеплита с заклёпками
      [1] Правый-верх (u 0.5..1, v 0..0.5): золото / серебро / кованая бронза (носовые фигуры, карнизы, шипы)
      [2] Левый-низ (u 0..0.5, v 0.5..1): светящийся кормовой фонарь / витраж каюты
      [3] Правый-низ (u 0.5..1, v 0.5..1): гербовый акцент / знамённая полоса державы
    """
    S = 512
    H = 256
    canvas = Image.new("RGB", (S, S), (40, 40, 40))

    # [0] Основной борт / броня
    if hull_master is not None:
        q0 = Image.fromarray(hull_master.astype(np.uint8), "RGB").resize((H, H), Image.Resampling.LANCZOS)
        q0 = _blend_wood_and_tint(q0, None, spec.hull_rgb, tint_strength=0.72, wood_detail=0.0)
    else:
        q0 = Image.new("RGB", (H, H), spec.hull_rgb)
    dr0 = ImageDraw.Draw(q0)
    # Заклёпки и декоративная рейка
    for y in (40, 128, 216):
        dr0.line([(0, y), (H, y)], fill=tuple(max(0, c - 30) for c in spec.hull_rgb), width=3)
        for x in range(16, H, 32):
            dr0.ellipse([x - 3, y - 3, x + 3, y + 3], fill=spec.trim_rgb)
    canvas.paste(q0, (0, 0))

    # [1] Металл / золото / серебро с градиентным рельефом
    yy, xx = np.mgrid[0:H, 0:H].astype(np.float32) / float(H)
    sheen = 0.72 + 0.28 * np.sin((xx * 3.0 + yy * 2.0) * np.pi) + 0.12 * np.cos(yy * 14.0 * np.pi)
    q1 = np.zeros((H, H, 3), dtype=np.uint8)
    for ch in range(3):
        q1[:, :, ch] = np.clip(spec.trim_rgb[ch] * sheen, 0, 255).astype(np.uint8)
    q1_im = Image.fromarray(q1, "RGB")
    dr1 = ImageDraw.Draw(q1_im)
    for x in range(0, H, 32):
        dr1.line([(x, 0), (x, H)], fill=tuple(max(0, c - 45) for c in spec.trim_rgb), width=2)
    canvas.paste(q1_im, (H, 0))

    # [2] Светящийся кормовой витраж / фонарь (тёплый/алый свет + кованый переплёт!)
    q2 = Image.new("RGB", (H, H), spec.glow_rgb)
    dr2 = ImageDraw.Draw(q2)
    # Радиальное свечение в центре
    for r in range(120, 8, -8):
        t = 1.0 - r / 120.0
        col = tuple(min(255, int(spec.glow_rgb[c] * (0.65 + 0.50 * t))) for c in range(3))
        dr2.ellipse([128 - r, 128 - r, 128 + r, 128 + r], fill=col)
    # Тёмная кованая решётка фонаря
    frame_c = (28, 22, 18)
    dr2.rectangle([0, 0, H - 1, H - 1], outline=frame_c, width=14)
    for gx in (85, 170):
        dr2.line([(gx, 0), (gx, H)], fill=frame_c, width=7)
    for gy in (85, 170):
        dr2.line([(0, gy), (H, gy)], fill=frame_c, width=7)
    canvas.paste(q2, (0, H))

    # [3] Акцентная полоса / штандарт с золотой окантовкой
    q3 = Image.new("RGB", (H, H), spec.accent_rgb)
    dr3 = ImageDraw.Draw(q3)
    dr3.rectangle([8, 8, H - 9, H - 9], outline=spec.trim_rgb, width=10)
    dr3.rectangle([24, 24, H - 25, H - 25], outline=spec.hull_rgb, width=4)
    # Ромб-эмблема в центре
    dr3.polygon([(128, 44), (212, 128), (128, 212), (44, 128)], fill=spec.trim_rgb, outline=spec.hull_rgb)
    dr3.polygon([(128, 72), (184, 128), (128, 184), (72, 128)], fill=spec.accent_rgb)
    canvas.paste(q3, (H, H))
    return canvas


def build_new_ship_textures_and_cards(base_game: Path, target_game: Path) -> dict[str, dict[str, str]]:
    """Генерирует:
    1) Уникальные .tf текстуры для каждого из 6 новых кораблей (возвращает карту old_tga -> new_tga для Blender).
    2) 6 карточек кораблей 231x193 16-bit TGA (IMAGES/GOODS/SHIPS/<id>_lg.tga).
    3) Русские названия и описания (TEXTS/RUSSIAN/GOODS/SHIPS/<id>.nme/.txt).
    4) Файлы сборки RESOURCE/DESC/<id>.def.
    5) Апгрейд базовых текстур палуб, бортов и арены штурма форта Fortus.CfF!
    """
    base_tex = base_game / "RESOURCE" / "TEXTURES"
    tgt_tex = target_game / "RESOURCE" / "TEXTURES"
    tgt_cards = target_game / "RESOURCE" / "IMAGES" / "GOODS" / "SHIPS"
    tgt_txt = target_game / "RESOURCE" / "TEXTS" / "RUSSIAN" / "GOODS" / "SHIPS"
    tgt_desc = target_game / "RESOURCE" / "DESC"
    for d in (tgt_tex, tgt_cards, tgt_txt, tgt_desc):
        d.mkdir(parents=True, exist_ok=True)

    hull_master = _load_master_tex("master_hull_wood.jpg", 512)
    deck_master = _load_master_tex("master_deck_planks.jpg", 512)
    armor_master = _load_master_tex("master_ironclad_armor.jpg", 512)
    baroque_master = _load_master_tex("master_baroque_gold_hull.jpg", 512)
    stone_master = _load_master_tex("master_stone.jpg", 512)
    cobble_master = _load_master_tex("master_cobble.jpg", 512)
    roof_master = _load_master_tex("master_roof.jpg", 512)

    # 0. Специализированные 512x512 бесшовные текстуры для наших 6 ПОЛНОСТЬЮ НОВЫХ 3D-корпусов с нуля!
    if deck_master is not None:
        write_tf(str(tgt_tex / "gr_ship_deck.tf"), Image.fromarray(deck_master.astype(np.uint8), "RGB"), has_alpha=False)
    if armor_master is not None:
        im_arm = Image.fromarray(armor_master.astype(np.uint8), "RGB")
        write_tf(str(tgt_tex / "gr_hull_ironclad.tf"), im_arm, has_alpha=False)
        # Тёмная стальная палуба броненосца (чуть приглушённый металлический тон без красной полосы)
        arr_di = np.clip(armor_master * np.array([0.62, 0.66, 0.72]), 0, 255).astype(np.uint8)
        write_tf(str(tgt_tex / "gr_ship_deck_iron.tf"), Image.fromarray(arr_di, "RGB"), has_alpha=False)
    if baroque_master is not None:
        write_tf(str(tgt_tex / "gr_hull_flagship.tf"), Image.fromarray(baroque_master.astype(np.uint8), "RGB"), has_alpha=False)
    if hull_master is not None:
        im_hm = Image.fromarray(hull_master.astype(np.uint8), "RGB")
        # Изумрудно-бирюзовый борт Синдиката и Златокрыла
        im_sy = _blend_wood_and_tint(im_hm, None, (18, 128, 114), tint_strength=0.76, wood_detail=0.0)
        write_tf(str(tgt_tex / "gr_hull_synd.tf"), im_sy, has_alpha=False)
        # Королевский лазурный борт Лиги Маяков
        im_le = _blend_wood_and_tint(im_hm, None, (32, 86, 174), tint_strength=0.78, wood_detail=0.0)
        write_tf(str(tgt_tex / "gr_hull_leag.tf"), im_le, has_alpha=False)
        # Угольно-смоляной борт Братства Туманов
        im_mi = _blend_wood_and_tint(im_hm, None, (42, 34, 38), tint_strength=0.80, wood_detail=0.0)
        write_tf(str(tgt_tex / "gr_hull_mist.tf"), im_mi, has_alpha=False)

    # Помощник поиска .tf без учёта регистра
    base_tf_map = {f.name.lower(): f for f in base_tex.iterdir() if f.is_file() and f.suffix.lower() == ".tf"}

    ship_tex_remaps: dict[str, dict[str, str]] = {}

    for spec in NEW_SHIPS:
        # 1. Атлас 3D-декора нового корабля (512x512)
        dec_im = _make_ship_decor_atlas(spec, hull_master)
        write_tf(str(tgt_tex / f"gr_sdec_{spec.id}.tf"), dec_im, has_alpha=False)

        # 2. Уникальные перекрашенные + обогащённые деревом копии текстур корпуса донора
        donor_cff_path = base_game / "RESOURCE" / "MODELS" / spec.donor_cff
        model = read_cff(str(donor_cff_path))
        remap: dict[str, str] = {}
        uniq_texs = sorted(set(model.textures))
        for idx, tga_name in enumerate(uniq_texs):
            tl = tga_name.lower()
            # Пропускаем мелкие универсальные бочки/ящики/чёрный фон — им не нужна отдельная копия
            if any(skip in tl for skip in ("bochka", "yashik", "black", "reshetka", "podstav")):
                continue
            tf_key = os.path.splitext(tl)[0] + ".tf"
            src_tf = base_tf_map.get(tf_key)
            if not src_tf:
                continue
            im, meta = read_tf(str(src_tf))
            is_deck = any(k in tl for k in ("palub", "napol", "lestn"))
            is_stern = any(k in tl for k in ("korm", "zhopa", "zad", "balkon", "kauta", "dver"))
            is_hull = any(k in tl for k in ("body", "bort", "nos", "morda", "torec", "nov-bok", "corpus", "otdel"))

            if is_deck:
                out_im = _blend_wood_and_tint(im, deck_master, None, tint_strength=0.0, wood_detail=0.45)
            elif is_stern:
                out_im = _blend_wood_and_tint(
                    im, hull_master, spec.hull_rgb,
                    tint_strength=spec.hull_strength * 0.85, wood_detail=0.30,
                    accent_rgb=spec.trim_rgb, is_stern=True,
                )
            elif is_hull:
                out_im = _blend_wood_and_tint(
                    im, hull_master, spec.hull_rgb,
                    tint_strength=spec.hull_strength, wood_detail=0.38,
                    accent_rgb=spec.accent_rgb, is_stern=False,
                )
            else:
                # Мачты / реи / мелочь — слегка тонируем деревом
                out_im = _blend_wood_and_tint(im, hull_master, spec.hull_rgb, tint_strength=0.25, wood_detail=0.25)

            new_stem = f"{spec.tag}_{idx:02d}"
            write_tf(str(tgt_tex / f"{new_stem}.tf"), out_im, has_alpha=bool(meta["has_alpha"]))
            remap[tga_name] = f"{new_stem}.tga"
        ship_tex_remaps[spec.id] = remap

        # 3. Карточка корабля 231x193 16-bit TGA для Верфи и экрана Корабля!
        art_p = ROOT_DIR / "Assets" / "ships" / spec.art_file
        if art_p.is_file():
            raw_card = Image.open(art_p).convert("RGB")
            if spec.id == "gr_zlatokryl":
                rw, rh = raw_card.size
                raw_card = raw_card.crop((48, 42, rw - 48, rh - 44))
            card = raw_card.resize((231, 193), Image.Resampling.LANCZOS)
        else:
            card = Image.new("RGB", (231, 193), spec.hull_rgb)
        cdr = ImageDraw.Draw(card)
        cdr.rectangle([0, 0, 230, 192], outline=(218, 178, 86), width=2)
        cdr.rectangle([2, 2, 228, 190], outline=(48, 34, 18), width=1)
        (tgt_cards / f"{spec.id}_lg.tga").write_bytes(encode_tga_16(card, opaque_bit=0))

        # 4. Русское имя и описание (.nme / .txt)
        (tgt_txt / f"{spec.id}.nme").write_bytes(_safe_cp1251(spec.ru_name))
        (tgt_txt / f"{spec.id}.txt").write_bytes(_safe_cp1251(spec.ru_desc))

        # 5. Файл сборки DESC/<id>.def (подменяем слот [1] на <id>.cff, чиним Cannon.clf и выравниваем пушки по корпусу!)
        src_def = base_game / "RESOURCE" / "DESC" / spec.donor_def
        def_data = bytearray(src_def.read_bytes())
        # Слот 1 (cid=1, flg=200) начинается со смещения 4 + 1*296 = 300; имя файла на +12 = 312 (256 байт)
        cff_bytes = f"{spec.id}.cff".encode("cp1251")[:255].ljust(256, b"\x00")
        def_data[312 : 312 + 256] = cff_bytes
        hull_path = tgt_models / f"{spec.id}.cff"
        if hull_path.is_file():
            align_def_cannons_to_hull(def_data, hull_path)
        (tgt_desc / f"{spec.id}.def").write_bytes(bytes(def_data))

    # 6. Апгрейд палуб и корпусов ВСЕХ базовых кораблей (без смены цвета, чтобы сохранить узнаваемость, но с чётким деревом!)
    upgraded_base = 0
    for low_name, src_tf in base_tf_map.items():
        if any(k in low_name for k in ("palub", "af_napol")):
            im, meta = read_tf(str(src_tf))
            out_im = _blend_wood_and_tint(im, deck_master, None, tint_strength=0.0, wood_detail=0.48)
            write_tf(str(tgt_tex / src_tf.name), out_im, has_alpha=bool(meta["has_alpha"]))
            upgraded_base += 1
        elif any(k in low_name for k in ("_bort", "body", "korma", "shnyav_", "nov-bok", "mwbody", "mwbort", "ws_v_body", "fr_body")):
            # Не трогаем текстуры персонажей (hero_body, bell_body, hub_*_body, sol*body, pirat_body, traktir_body, dama_body, maur_body, ulsson_body)
            if any(ch in low_name for ch in ("hero_", "bell_", "hub_", "sol-", "soldier", "pirat_", "traktir", "dama_", "maur_", "ulsson", "admiral", "man_", "citiz", "devka", "gub")):
                continue
            im, meta = read_tf(str(src_tf))
            out_im = _blend_wood_and_tint(im, hull_master, None, tint_strength=0.0, wood_detail=0.35)
            write_tf(str(tgt_tex / src_tf.name), out_im, has_alpha=bool(meta["has_alpha"]))
            upgraded_base += 1

    # 7. Апгрейд текстур арены штурма форта (Fortus.CfF) новыми 512px камнем, брусчаткой и черепицей!
    fortus_retex = [
        ("o_pirat2stena4.tf", stone_master, 0.55),
        ("o_bash_fort.tf", stone_master, 0.55),
        ("o_itk_fort_top.tf", stone_master, 0.50),
        ("o_siol_bash_w_m.tf", stone_master, 0.50),
        ("bashenki-f-star3.tf", stone_master, 0.50),
        ("o_doroga2.tf", cobble_master, 0.58),
        ("o_e_most.tf", cobble_master, 0.50),
        ("o_cerepitsa 31.tf", roof_master, 0.55),
        ("o_cerepitsa _1_old.tf", roof_master, 0.55),
        ("o_cherep2.tf", roof_master, 0.55),
    ]
    upgraded_fortus = 0
    for low_k, m_arr, wd in fortus_retex:
        src_tf = base_tf_map.get(low_k)
        if src_tf and m_arr is not None:
            im, meta = read_tf(str(src_tf))
            out_im = _blend_wood_and_tint(im, m_arr, None, tint_strength=0.0, wood_detail=wd)
            write_tf(str(tgt_tex / src_tf.name), out_im, has_alpha=bool(meta["has_alpha"]))
            upgraded_fortus += 1

    print(f"[SHIPS-TEX] 6 new ship texture packs + cards + DEFs | upgraded base ship textures={upgraded_base} | Fortus arena={upgraded_fortus}")
    return ship_tex_remaps


def patch_ships_idf(base_game: Path, target_game: Path) -> int:
    """Добавляет 6 новых классов кораблей в RESOURCE/WORLDS/Ships.idf (индексы 44..49, 0..43 без сдвигов!)
    и русифицирует отображаемое поле `type` для всех 49 игровых кораблей из GOODS/SHIPS/<filename>.nme,
    чтобы на Верфи, в экране Корабля и при абордаже никогда не вылезали английские классы вроде 'Corvette'."""
    src = base_game / "RESOURCE" / "WORLDS" / "Ships.idf"
    dst = target_game / "RESOURCE" / "WORLDS" / "Ships.idf"
    nme_dirs = (
        target_game / "RESOURCE" / "TEXTS" / "RUSSIAN" / "GOODS" / "SHIPS",
        base_game / "RESOURCE" / "TEXTS" / "RUSSIAN" / "GOODS" / "SHIPS",
    )
    ru_by_fn: dict[str, str] = {}
    for nd in reversed(nme_dirs):
        if nd.is_dir():
            for p in nd.glob("*.nme"):
                val = p.read_bytes().decode("cp1251", "replace").strip()
                val = val.replace("ё", "е").replace("Ё", "Е")
                if val:
                    ru_by_fn[p.stem.lower()] = val

    raw = src.read_bytes()
    mn, cnt, pcount = struct.unpack_from("<III", raw, 0)
    off = 12
    records: list[list[tuple[int, str, str]]] = []
    for _ in range(cnt):
        pc = struct.unpack_from("<I", raw, off)[0]
        off += 4
        rec = []
        for _ in range(pc):
            unk = struct.unpack_from("<I", raw, off)[0]
            k = raw[off + 4 : off + 68].split(b"\x00", 1)[0].decode("cp1251", "replace")
            v = raw[off + 68 : off + 132].split(b"\x00", 1)[0].decode("cp1251", "replace")
            rec.append((unk, k, v))
            off += 132
        fn_val = next((v for _, k, v in rec if k == "filename"), "")
        ru_type = ru_by_fn.get(fn_val.lower())
        if ru_type and fn_val.lower() != "fort":
            rec = [(unk, k, ru_type if k == "type" else v) for unk, k, v in rec]
        # Фикс стокового эксплойта Люггера (barque/nbarque: buyprice=10500 < sellprice=11500)
        bp = next((int(v) for _, k, v in rec if k == "buyprice" and v.isdigit()), 0)
        sp = next((int(v) for _, k, v in rec if k == "sellprice" and v.isdigit()), 0)
        if bp > 0 and sp >= bp:
            fixed_sp = str(int(bp * 0.8))
            rec = [(unk, k, fixed_sp if k == "sellprice" else v) for unk, k, v in rec]
        records.append(rec)

    cat_unk = {"1": 0x62, "2": 0x64, "3": 0x66}
    for s in NEW_SHIPS:
        ru_label = s.ru_name.replace("ё", "е").replace("Ё", "Е")
        records.append([
            (cat_unk.get(s.name_cat, 0x62), "name", s.name_cat),
            (0, "class", str(s.ship_class)),
            (0, "type", ru_label),
            (0, "capacity", str(s.capacity)),
            (0, "maxcrew", str(s.maxcrew)),
            (0, "mincrew", str(s.mincrew)),
            (0, "length", str(s.length)),
            (0, "speedrate", s.speedrate),
            (0, "turnrate", str(s.turnrate)),
            (0, "hitpoint", str(s.hitpoint)),
            (0, "draft", s.draft),
            (0, "damagemin", str(s.damagemin)),
            (0, "cannonback", s.cannonback),
            (0, "cannonforward", s.cannonforward),
            (0, "cannonstotal", str(s.cannonstotal)),
            (0, "buyprice", str(s.buyprice)),
            (0, "sellprice", str(s.sellprice)),
            (0, "deckcannons", s.deckcannons),
            (0, "filename", s.id),
            (0, "icon", s.icon),
            (0, "weapon_type", str(s.weapon_type)),
        ])

    new_pcount = max(pcount, max(len(r) for r in records))
    out = bytearray(struct.pack("<III", mn, len(records), new_pcount))
    for rec in records:
        out += struct.pack("<I", len(rec))
        for unk, k, v in rec:
            kb = k.encode("cp1251", "replace")[:63].ljust(64, b"\x00")
            vb = v.encode("cp1251", "replace")[:63].ljust(64, b"\x00")
            out += struct.pack("<I", unk) + kb + vb
    dst.write_bytes(bytes(out))
    print(f"[SHIPS-IDF] Wrote {len(records)} ships ({cnt} stock + {len(NEW_SHIPS)} Golden Reach new classes, ALL 49 localized RU types)")
    return len(records)


def patch_shipyards_sht(target_game: Path) -> None:
    """Добавляет новые классы кораблей на верфи всех 26 островов (IMAGES/GOODS/ISLANDS/*.sht)."""
    econ_dir = target_game / "RESOURCE" / "IMAGES" / "GOODS" / "ISLANDS"
    econ_dir.mkdir(parents=True, exist_ok=True)

    faction_ships = {
        0: ["gr_clipper", "gr_zlatokryl"],       # Золотой Синдикат
        2: ["gr_frigate", "gr_zlatokryl"],       # Лига Маяков
        3: ["gr_ironclad"],                      # Железная Армада
        1: ["gr_xebec", "gr_zlatokryl"],         # Братство Туманов
        -1: ["gr_xebec", "gr_zlatokryl"],        # Свободные острова
    }

    for isl in ISLANDS:
        sht_p = econ_dir / f"{isl.id}.sht"
        existing = []
        if sht_p.is_file():
            existing = [ln.strip() for ln in sht_p.read_bytes().decode("cp1251", "replace").splitlines() if ln.strip()]
        # Убираем старые вхождения новых кораблей во избежание дублей
        existing = [x for x in existing if not x.startswith("gr_")]

        add: list[str] = []
        if isl.id == "Highrock":
            # На главной стартовой верфи Порт-Аурелии — сразу выставка новинок (4 класса + флагман на крупных верфях!)
            add = ["gr_flagship", "gr_clipper", "gr_frigate", "gr_xebec", "gr_zlatokryl"]
        else:
            if isl.is_major_shipyard:
                add.append("gr_flagship")
            add.extend(faction_ships.get(isl.nation, ["gr_zlatokryl"]))

        final_list = add + existing
        sht_p.write_bytes(("\r\n".join(final_list) + "\r\n").encode("cp1251", "replace"))

    print(f"[SHIPYARDS] Updated {len(ISLANDS)} island .sht files with 6 new Golden Reach ship classes!")


def build_all(base_game_dir: str, target_game_dir: str) -> dict[str, dict[str, str]]:
    base = Path(base_game_dir).resolve()
    target = Path(target_game_dir).resolve()
    remaps = build_new_ship_textures_and_cards(base, target)
    from ships_aaa_textures import build_all_aaa_ship_textures
    build_all_aaa_ship_textures(target)
    patch_ships_idf(base, target)
    patch_shipyards_sht(target)
    return remaps


if __name__ == "__main__":
    base_arg = sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).resolve().parent.parent.parent / "Game")
    tgt_arg = sys.argv[2] if len(sys.argv) > 2 else str(Path(__file__).resolve().parent.parent / "Evidence" / "qa-poc" / "Game")
    build_all(base_arg, tgt_arg)
