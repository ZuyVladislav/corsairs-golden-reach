"""Настройка управления WASD везде (суша + море + абордаж), крупного не-мелкого UI (800x600 натив
+ Full HD 3D суперсэмплинг 4x MSAA + 16x AF + FastVideoMemoryAccess в dgVoodoo2) и подсказок карты."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path


def patch_controls_wasd(target_game: Path) -> None:
    """Прописывает WASD + Стрелки для ВСЕХ режимов (суша, море, абордаж), E/Space=действие, M/F2=Карта в море."""
    ctrl_path = target_game / "RESOURCE" / "INI" / "controls.ini"
    if not ctrl_path.is_file():
        return
    txt = ctrl_path.read_bytes().decode("cp1251", "replace")

    # Формат: control#=mode,defaultkey1,defaultkey2,currentkey1,currentkey2
    overrides = {
        # Море (mode 0): A/Left, D/Right, W/Up, S/Down, M/F2 = Карта/Быстрое действие, Enter/E = Выбрать иконку, F1/J = Журнал
        "control0":  "0,65,37,65,37",     # A / Left — руль влево
        "control1":  "0,68,39,68,39",     # D / Right — руль вправо
        "control2":  "0,87,38,87,38",     # W / Up — поднять паруса
        "control3":  "0,83,40,83,40",     # S / Down — убрать паруса
        "control13": "0,13,69,13,69",     # Enter / E — выполнить иконку (Карта / Порт)
        "control14": "0,77,113,77,113",   # M / F2 — быстрое действие (мгновенно Карта в море / Швартовка!)
        "control20": "0,112,74,112,74",   # F1 / J — Экран статуса и Судовой журнал
        # Суша / Город / Интерьеры (mode 1): ПОЛНЫЙ WASD + Стрелки + E/Space действие + Q/V вид от 1-го лица!
        "control24": "1,87,38,87,38",     # W / Up — идти вперед
        "control25": "1,83,40,83,40",     # S / Down — пятиться назад
        "control26": "1,16,-1,16,-1",     # Shift — бежать
        "control27": "1,32,69,32,69",     # Space / E — действие, диалог, вход в двери и выход в море!
        "control38": "1,65,37,65,37",     # A / Left — поворот влево
        "control39": "1,68,39,68,39",     # D / Right — поворот вправо
        "control41": "1,81,86,81,86",     # Q / V — вид от 1-го лица
    }
    out_lines = []
    for ln in txt.splitlines():
        m = re.match(r"^\s*(control\d+)\s*=", ln, re.I)
        if m and m.group(1).lower() in overrides:
            key = m.group(1).lower()
            out_lines.append(f"{key}={overrides[key]}")
        else:
            out_lines.append(ln)
    ctrl_path.write_bytes(("\r\n".join(out_lines) + "\r\n").encode("cp1251", "replace"))


def patch_runtime_and_ui_scale(target_game: Path, *, windowed: bool = False) -> None:
    """Настраивает золотой стандарт 16:9 HD+ (1600x900 в engine.ini: на 56% резче 720p, крупный читаемый UI
    и 100% рабочая карта мира 596x484 без почернения 1080p) + нативный 2K/FullHD 3D-рендер (max + 8x MSAA
    + 16x AF + Phong + pure32bit/argb8888) в dgVoodoo2!"""
    eng_ini = target_game / "engine.ini"
    if eng_ini.is_file():
        txt = eng_ini.read_bytes().decode("cp1251", "replace")
        params = {
            "WINDOW_WIDTH": "1600",
            "WINDOW_HEIGHT": "900",
            "BPP": "16",
            "GAMMA": "1.08",
            "TEXTURE_DETAIL": "0",
            "SLEEP_TIME": "0",
        }
        for k, v in params.items():
            if re.search(rf"(?mi)^\s*{k}\s+", txt):
                txt = re.sub(rf"(?mi)^(\s*{k}\s+).*$", rf"\g<1>{v}", txt)
            else:
                txt = txt.rstrip() + f"\r\n{k} {v}\r\n"
        eng_ini.write_bytes(txt.encode("cp1251", "replace"))

    # Укрупняем диалоговый шрифт под 1600x900 (было 23 -> 25), чтобы текст диалогов читался с комфортом
    fonts_ini = target_game / "RESOURCE" / "INI" / "fonts.ini"
    if fonts_ini.is_file():
        ftxt = fonts_ini.read_bytes().decode("cp1251", "replace")
        ftxt = re.sub(r"(?m)^(\s*font\s*=\s*)23(,5,log-russ-Italic)", r"\g<1>25\g<2>", ftxt)
        fonts_ini.write_bytes(ftxt.encode("cp1251", "replace"))

    # Рамка map-fon.tga масштабируется движком в 1600x900 — 592x482 сидит идеально внутри золотой рамки!
    map_ini = target_game / "RESOURCE" / "INI" / "map.ini"
    if map_ini.is_file():
        txt = map_ini.read_bytes().decode("cp1251", "replace")
        txt = re.sub(r"(?m)^map_rect\s*=.*$", "map_rect\t= 0,0,592,482", txt)
        map_ini.write_bytes(txt.encode("cp1251", "replace"))

    # dgVoodoo.conf: 3D-графика рендерится в нативном Full HD/2K (max) с 8x MSAA, 16x AF, Phong и 32-bit!
    dg = target_game / "dgVoodoo.conf"
    if dg.is_file():
        txt = dg.read_text(encoding="utf-8", errors="replace")
        updates = {
            "FullScreenMode": "false" if windowed else "true",
            "ScalingMode": "stretched_ar",
            "Brightness": "102",
            "Color": "108",
            "Contrast": "104",
            "CaptureMouse": "false" if windowed else "true",
            "FreeMouse": "false",
            "FPSLimit": "60",
            "dgVoodooWatermark": "false",
            "Resolution": "max",
            "Antialiasing": "8x",
            "Filtering": "16",
            "TMUFiltering": "16",
            "PhongShadingWhenPossible": "true",
            "Default3DRenderFormat": "argb8888",
            "DitheringEffect": "pure32bit",
            "FastVideoMemoryAccess": "false",
            "DisableMipmapping": "false",
        }
        for key, val in updates.items():
            if re.search(rf"(?m)^\s*{key}\s*=", txt):
                txt = re.sub(rf"(?m)^(\s*{key}\s*=\s*).*$", rf"\g<1>{val}", txt)
        dg.write_text(txt, encoding="utf-8")

    # Понятные подсказки клавиш прямо в interface.ini (Карта, Журнал, WASD)
    iface = target_game / "RESOURCE" / "TEXTS" / "RUSSIAN" / "INI" / "interface.ini"
    if iface.is_file():
        txt = iface.read_bytes().decode("cp1251", "replace")
        txt = re.sub(r"(?m)^ControlExecuteFastAction\s*=.*$", "ControlExecuteFastAction= Карта мира / Порт (M или F2)", txt)
        txt = re.sub(r"(?m)^ControlStatusScreen\s*=.*$", "ControlStatusScreen\t= Журнал и Статус (F1)", txt)
        txt = re.sub(r"(?m)^sea_map\s*=.*$", "sea_map\t\t\t= Карта мира [M / F2]", txt)
        iface.write_bytes(txt.encode("cp1251", "replace"))


def apply_all(target_game: str | Path, *, windowed: bool = False) -> None:
    tg = Path(target_game).resolve()
    patch_controls_wasd(tg)
    patch_runtime_and_ui_scale(tg, windowed=windowed)
    print(f"[CONTROLS-UI] Applied WASD + M(Map) + 1600x900 16:9 HD+ UI + FullHD/2K 8xMSAA Phong dgVoodoo in {tg}")


if __name__ == "__main__":
    tgt = sys.argv[1] if len(sys.argv) > 1 else r"C:\Users\vlado\Desktop\Корсары\GoldenReach\Game"
    win = "--windowed" in sys.argv
    apply_all(tgt, windowed=win)
