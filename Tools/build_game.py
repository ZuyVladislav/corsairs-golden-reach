"""Единый мастер-сборщик под ключ «Корсары: Золотой Предел» (Total Conversion на Storm 1.0 / Sea Dogs 1.061).

Полностью и детерминированно собирает релизную папку игры из чистой базовой копии:
  1. 45 новых 3D-текстур (.tf) в tex_procedural.py
  2. Патч MAP.dll (1440x1080) + новая карта 26 островов + islands_x.idf + DGLMAPS + паруса/флаги 4 сил
  3. Blender 4.5.9: 26 новых 3D-островов, 22 новых 3D-города, 9 осадных городов, 17 новых 3D-интерьеров
  4. Blender 4.5.9: 25 обновлённых 3D-персонажей (вкл. Николаса Шарпа и Архилоцмана Корвина Вейла)
  5. Перерисовка .tf лиц/мундиров, 20 анимированных флажков на карте, map_rect=596, новое Главное меню и UI
  6. Полный сюжет «Золотой Предел» (30 миссий, 24 контракта, 5 концовок, 85 диалогов, interface.ini)
  7. Конфигурация engine.ini (SLEEP_TIME 0) и dgVoodoo.conf (60 FPS + CaptureMouse, без багов камеры!)
  8. Строгая статическая верификация verify_story.py

Использование:
  python Tools/build_game.py [--target <path_to_game>] [--windowed]
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
PROJECT_PARENT = ROOT_DIR.parent
DEFAULT_BASE = PROJECT_PARENT / "Game"
DEFAULT_TARGET = ROOT_DIR / "Game"
BLENDER_EXE = Path(r"C:\Tools\Blender\blender-4.5.9-windows-x64\blender.exe")


def _run_step(title: str, cmd: list[str]) -> None:
    t0 = time.perf_counter()
    print(f"\n=== [{title}] ===")
    res = subprocess.run(cmd, cwd=str(ROOT_DIR))
    if res.returncode != 0:
        raise RuntimeError(f"Шаг '{title}' завершился с кодом {res.returncode}")
    print(f"--- [{title}] OK ({time.perf_counter() - t0:.1f}s) ---")


def _configure_runtime(target_game: Path, *, windowed: bool = False) -> None:
    """Настраивает стабильный engine.ini и dgVoodoo.conf (60 FPS, захват мыши, без пролётов камеры)."""
    eng_ini = target_game / "engine.ini"
    if eng_ini.is_file():
        txt = eng_ini.read_bytes().decode("cp1251", "replace")
        if re.search(r"(?mi)^\s*SLEEP_TIME\s+", txt):
            txt = re.sub(r"(?mi)^\s*SLEEP_TIME\s+\d+", "SLEEP_TIME 0", txt)
        else:
            txt = txt.rstrip() + "\r\nSLEEP_TIME 0\r\n"
        eng_ini.write_bytes(txt.encode("cp1251", "replace"))

    dg = target_game / "dgVoodoo.conf"
    if dg.is_file():
        txt = dg.read_text(encoding="utf-8", errors="replace")
        updates = {
            "FullScreenMode": "false" if windowed else "true",
            "ScalingMode": "stretched_ar",
            "CaptureMouse": "false" if windowed else "true",
            "FreeMouse": "false",
            "FPSLimit": "60",
            "dgVoodooWatermark": "false",
        }
        for key, val in updates.items():
            if re.search(rf"(?m)^\s*{key}\s*=", txt):
                txt = re.sub(rf"(?m)^(\s*{key}\s*=\s*).*$", rf"\g<1>{val}", txt)
        dg.write_text(txt, encoding="utf-8")

    # Создаём чистую папку сохранений и удаляем старый trace.log
    (target_game / "RESOURCE" / "SAVES").mkdir(parents=True, exist_ok=True)
    trace = target_game / "trace.log"
    if trace.is_file():
        trace.unlink()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", default=str(DEFAULT_BASE), help="Чистая базовая копия Sea Dogs 1.061")
    ap.add_argument("--target", default=str(DEFAULT_TARGET), help="Целевая папка сборки GoldenReach/Game")
    ap.add_argument("--windowed", action="store_true", help="Собрать с оконным dgVoodoo.conf (для QA)")
    ap.add_argument("--skip-video", action="store_true", help="Пропустить рендер AVI-роликов (для быстрой пересборки)")
    args = ap.parse_args()

    base = Path(args.base).resolve()
    target = Path(args.target).resolve()
    py = sys.executable

    if target == base or base in target.parents:
        raise SystemExit("ОШИБКА: нельзя собирать поверх базовой оригинальной копии Game!")
    if not (target / "ENGINE.exe").is_file():
        raise SystemExit(f"ОШИБКА: не найден ENGINE.exe в {target}")
    if not BLENDER_EXE.is_file():
        raise SystemExit(f"ОШИБКА: не найден Blender по пути {BLENDER_EXE}")

    t_all = time.perf_counter()
    menu_art = ROOT_DIR / "Assets" / "art-golden-reach-menu.jpg"
    ui_art = ROOT_DIR / "Assets" / "art-golden-reach-ui.jpg"

    # 1. 45 высокодетализированных 1024px 3D-текстур (.tf) из AI-мастер-текстур
    _run_step("1/12 Генерация 45 1024px 3D-текстур (.tf)", [py, str(SCRIPT_DIR / "tex_procedural.py"), str(target)])

    # 2. Карта 1200x900 (оригинальный стабильный MAP.dll + 26 новых островов + DESC фортов)
    _run_step("2/12 Карта 1200x900, MAP.dll и 26 островов", [py, str(SCRIPT_DIR / "map_engine.py"), str(target), "--1200"])

    # 3. HD-окружение 1024px (12 небес, 7 морей, 19 парусов, 20 флагов 512px и 10 PBR-текстур CC0-пропсов)
    _run_step("3/12 HD-текстуры неба, моря, парусов 1024px и CC0-пропсов", [
        py, str(SCRIPT_DIR / "hd_environment_pack.py"), str(base), str(target),
    ])

    # 4. 6 новых классов кораблей + 1024px 2K-PBR текстуры всего флота (47 кораблей!) и верфи
    _run_step("4/12 Новые 6 классов кораблей, 1024px PBR-текстуры флота и верфи", [
        py, str(SCRIPT_DIR / "ships_engine.py"), str(base), str(target),
    ])

    # 5. 3D-мир в Blender (26 детализированных островов со скалами/пирсами, 22 города, 9 Dead-городов, 17 интерьеров с CC0-пропсами)
    _run_step("5/12 Компиляция HD 3D-мира с CC0-пропсами в Blender 4.5.9", [
        str(BLENDER_EXE), "--background", "--python", str(SCRIPT_DIR / "blender_world_gen.py"), "--", str(target),
    ])

    # 6. 47 AAA 3D-кораблей (6 флагманов + 41 базовый флот НПС) и 4 3D-форта держав с пушками в Blender 4.5.9
    _run_step("6/12 Компиляция 47 AAA 3D-кораблей и 4 3D-фортов в Blender 4.5.9", [
        str(BLENDER_EXE), "--background", "--python", str(SCRIPT_DIR / "blender_ships_forts_gen.py"), "--", str(base), str(target),
    ])

    # 7. 25 3D-персонажей в Blender (Николас, Корвин Вейл, лидеры и стража 4 сил)
    _run_step("7/12 Компиляция 25 3D-персонажей в Blender 4.5.9", [
        str(BLENDER_EXE), "--background", "--python", str(SCRIPT_DIR / "blender_char_gen.py"), "--", str(base), str(target),
    ])

    # 8. Перерисовка лиц/мундиров, 20 флажков на карте, новое Меню с подсказками и UI
    _run_step("8/12 Текстуры персонажей, анимированные флажки и UI", [
        py, str(SCRIPT_DIR / "char_textures.py"), str(target), str(menu_art), str(ui_art),
    ])

    # 9. Полная сюжетная кампания «Золотой Предел»
    _run_step("9/12 Сборка сюжета «Золотой Предел»", [
        py, str(SCRIPT_DIR / "story_builder.py"), str(base), str(target),
    ])

    # 10. Встроенное сюжетное видео-интро (logo1.avi + logo2.avi: что было после 1-й части -> 2-я часть!)
    if not args.skip_video:
        _run_step("10/12 Сборка встроенных сюжетных видеороликов (Cinepak AVI)", [
            py, str(SCRIPT_DIR / "intro_video_gen.py"), str(base), str(target),
        ])

    # 11. Управление WASD + M(Карта) + 16:9 1280x720 + Full HD/2K 8xMSAA 16xAF Phong dgVoodoo2
    ui_cmd = [py, str(SCRIPT_DIR / "controls_ui_patch.py"), str(target)]
    if args.windowed:
        ui_cmd.append("--windowed")
    _run_step("11/12 Управление WASD, 16:9 UI и Full HD/2K dgVoodoo2", ui_cmd)

    # 12. Строгая статическая валидация
    (target / "RESOURCE" / "SAVES").mkdir(parents=True, exist_ok=True)
    trace = target / "trace.log"
    if trace.is_file():
        trace.unlink()
    _run_step("12/12 Строгий статический аудит кампании", [
        py, str(SCRIPT_DIR / "verify_story.py"), str(base), str(target),
    ])

    print(f"\n============================================================")
    print(f"[BUILD] ГОТОВО! «Корсары: Золотой Предел» собраны в {target}")
    print(f"[BUILD] Время полной сборки: {time.perf_counter() - t_all:.1f}s")
    print(f"============================================================")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
