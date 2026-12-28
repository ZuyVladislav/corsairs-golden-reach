"""Баланс торговой экономики 26 островов (4 державы) и тактических характеристик орудий/товаров
для «Корсары II: Золотой Предел».

Настраивает:
1. RESOURCE/IMAGES/GOODS/ISLANDS/*.gst — живые двусторонние торговые маршруты между 4 державами:
   - Золотой Синдикат: +Chocolate, +Coffee, +Sugar, +Linen | -Ebony, -Mahogany, -Rum, -Bombs
   - Лига Маяков:      +Wine, +Linen, +Sailcloth, +Wheat  | -Coffee, -Chocolate, -Tobacco, -Ebony
   - Железная Армада:  +Bombs, +Knippels, +Grapes, +Ebony | -Wheat, -Wine, -Sugar, -Linen
   - Братство Туманов: +Rum, +Tobacco, +Mahogany, +Ebony  | -Bombs, -Sailcloth, -Planks, -Wine
2. RESOURCE/WORLDS/Cannons.idf и Goods.idf — чёткая тактическая разница между 3 классами пушек
   (12ф быстрые, 16ф дальнобойные кулеврины, 24ф сокрушительные полупушки) и сочная торговая маржа.
"""
from __future__ import annotations

import os
import stat
import struct
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
for p in (str(SCRIPT_DIR), str(ROOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from Design.WorldAtlas import ISLANDS


def _read_idf(path: Path) -> tuple[int, int, list[list[tuple[int, str, str]]]]:
    raw = path.read_bytes()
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
        records.append(rec)
    return mn, pcount, records


def _write_idf(path: Path, mn: int, pcount: int, records: list[list[tuple[int, str, str]]]) -> None:
    new_pc = max(pcount, max((len(r) for r in records), default=0))
    out = bytearray(struct.pack("<III", mn, len(records), new_pc))
    for rec in records:
        out += struct.pack("<I", len(rec))
        for unk, k, v in rec:
            kb = k.encode("cp1251", "replace")[:63].ljust(64, b"\x00")
            vb = v.encode("cp1251", "replace")[:63].ljust(64, b"\x00")
            out += struct.pack("<I", unk) + kb + vb
    if path.exists():
        os.chmod(path, stat.S_IWRITE)
    path.write_bytes(bytes(out))


def _patch_record_fields(records: list[list[tuple[int, str, str]]], updates_by_name: dict[str, dict[str, str]]) -> int:
    patched = 0
    for ri, rec in enumerate(records):
        name = next((v for _, k, v in rec if k == "name"), "")
        if name not in updates_by_name:
            continue
        upd = updates_by_name[name]
        records[ri] = [(u, k, upd.get(k, v)) for (u, k, v) in rec]
        patched += 1
    return patched


def patch_cannons_and_goods(base_game: Path, target_game: Path) -> None:
    # 1. Тактический баланс 3 классов орудий в Cannons.idf (12ф скорострельные / 16ф дальнобойные / 24ф бронебойные)
    mn, pc, recs = _read_idf(base_game / "RESOURCE" / "WORLDS" / "Cannons.idf")
    n_c = _patch_record_fields(recs, {
        "Demi-culverins": {"reloadtime": "32.0", "firerange": "13.5", "damage": "11", "price": "460"},
        "Culverins":      {"reloadtime": "40.0", "firerange": "16.5", "damage": "14", "price": "680"},
        "Demi-cannons":   {"reloadtime": "46.0", "firerange": "15.5", "damage": "20", "price": "920"},
    })
    _write_idf(target_game / "RESOURCE" / "WORLDS" / "Cannons.idf", mn, pc, recs)

    # 2. Живая торговая маржа товаров и боеприпасов в Goods.idf (усиливаем смысл торговых рейсов!)
    mn_g, pc_g, recs_g = _read_idf(base_game / "RESOURCE" / "WORLDS" / "Goods.idf")
    n_g = _patch_record_fields(recs_g, {
        "Demi-culverins": {"reloadtime": "32.0", "firerange": "13.5", "price": "130"},
        "Culverins":      {"reloadtime": "40.0", "firerange": "16.5", "price": "185"},
        "Demi-cannons":   {"reloadtime": "46.0", "firerange": "15.5", "price": "240"},
        "Chocolate":      {"price": "22"},
        "Coffee":         {"price": "20"},
        "Ebony":          {"price": "34"},
        "Mahogany":       {"price": "24"},
        "Wine":           {"price": "16"},
        "Tobacco":        {"price": "15"},
        "Linen":          {"price": "11"},
        "Rum":            {"price": "9"},
        "Sugar":          {"price": "9"},
        "Wheat":          {"price": "5"},
    })
    _write_idf(target_game / "RESOURCE" / "WORLDS" / "Goods.idf", mn_g, pc_g, recs_g)
    print(f"[ECONOMY] Patched Cannons.idf ({n_c} classes) + Goods.idf ({n_g} goods/ammo)")


# (экспорт/дёшево, импорт/дорого) строго по реальным товарам RESOURCE/WORLDS/Goods.idf!
FACTION_TRADE_PROFILES: dict[int, tuple[list[str], list[str]]] = {
    0: (["Chocolate", "Coffee", "Sugar", "Linen"],       ["Ebony", "Mahogany", "Rum", "Bombs"]),          # Синдикат
    2: (["Wine", "Linen", "Sailcloth", "Wheat"],         ["Coffee", "Chocolate", "Tobacco", "Ebony"]),     # Лига Маяков
    3: (["Bombs", "Knippels", "Grapes", "Ebony"],        ["Wheat", "Wine", "Sugar", "Linen"]),             # Железная Армада
    1: (["Rum", "Tobacco", "Mahogany", "Ebony"],         ["Bombs", "Sailcloth", "Planks", "Wine"]),        # Братство Туманов
    -1:(["Rum", "Coffee", "Mahogany"],                   ["Planks", "Sailcloth", "Wheat", "Wine"]),        # Вольные / тайные
}

ISLAND_TRADE_EXTRAS: list[tuple[list[str], list[str]]] = [
    (["Sugar"], ["Tobacco"]),
    (["Planks"], ["Chocolate"]),
    (["Sailcloth"], ["Rum"]),
    (["Wheat"], ["Coffee"]),
    (["Tobacco"], ["Wine"]),
]


def get_island_trade_profile(idx: int, isl) -> tuple[list[str], list[str]]:
    """Единый источник правды (exports, imports) для *.gst и торговых подсказок в диалогах."""
    exp, imp = FACTION_TRADE_PROFILES.get(isl.nation, FACTION_TRADE_PROFILES[-1])
    ex_p, ex_m = ISLAND_TRADE_EXTRAS[idx % len(ISLAND_TRADE_EXTRAS)]
    exp_set = list(dict.fromkeys(exp + [g for g in ex_p if g not in imp]))
    imp_set = list(dict.fromkeys(imp + [g for g in ex_m if g not in exp_set]))
    return exp_set, imp_set


def patch_island_trade_profiles(target_game: Path) -> None:
    """Создаёт богатую региональную торговую специализацию всех 26 островов в IMAGES/GOODS/ISLANDS/*.gst."""
    econ_dir = target_game / "RESOURCE" / "IMAGES" / "GOODS" / "ISLANDS"
    econ_dir.mkdir(parents=True, exist_ok=True)

    for idx, isl in enumerate(ISLANDS):
        exp_set, imp_set = get_island_trade_profile(idx, isl)
        lines = [f"+{g}" for g in exp_set] + [f"-{g}" for g in imp_set]
        # В движке Storm 1.0 имя файла может быть как HighRock.gst (case-insensitive на Windows)
        gst_p = econ_dir / f"{isl.id}.gst"
        if gst_p.exists():
            os.chmod(gst_p, stat.S_IWRITE)
        gst_p.write_bytes(("\r\n".join(lines) + "\r\n").encode("cp1251", "replace"))

    print(f"[ECONOMY] Generated 4-faction trade specialization for all {len(ISLANDS)} islands (*.gst)")


def main() -> int:
    base = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent.parent / "Game"
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else (ROOT_DIR / "Game")
    patch_cannons_and_goods(base, target)
    patch_island_trade_profiles(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
