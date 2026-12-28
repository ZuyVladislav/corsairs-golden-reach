"""Единый мастер-сборщик под ключ «Корсары II: Золотой Предел» v3.1 Remaster (Storm 1.0 / Sea Dogs 1.061).

Полностью и детерминированно собирает релизную папку игры из чистой базовой копии:
  1. 67 высокодетализированных 1024px 3D-текстур (.tf) из 19+ мастер-текстур 4 держав (tex_procedural.py)
  2. Карта 1200x900 (оригинальный стабильный MAP.dll + 26 новых островов + DESC фортов)
  3. HD-окружение 1024px (небо, море, паруса, флаги 4 держав и CC0-пропсы)
  4. 6 новых классов кораблей + 1024px PBR-текстуры всего флота (47 кораблей) и верфи
  5. Blender 4.5.9: 26 островов, 22 разнообразных города 4 держав (уникальные центры/фасады/деревья), 9 осадных городов, 17 интерьеров
  6. Blender 4.5.9: 47 AAA 3D-кораблей и 4 3D-форта держав с пушками
  7. Blender 4.5.9: все 82 сглаженных 3D-персонажа с нативными signed int8 нормалями
  8. Текстуры персонажей (вкл. force_opaque Devka1), анимированные флажки и базовое Меню
  9. Ремастер 108 2D-иконок GOODS/STATUS (офицеры, навыки, товары, 3 герба, предметы, команда)
 10. Ремастер 2D-арта UI, портрета капитана, 14 экранов FONS, 9-slice кнопок, широкой ленты m_titles_ship.tga и абордажа
 11. Боевой HUD (латунный компас, 5 новых флагов держав, плашка Астролябии), пергаментные диалоги и 12 FX
 12. Ремастер всех 52 карточек кораблей верфи (46 базовых + 6 флагманов Золотого Предела)
 13. Полная сюжетная кампания «Золотой Предел» (30 миссий, 24 контракта, 5 концовок, 175 NPC, 0 следов 1-й части)
 14. Живая торговая экономика 26 островов и тактический баланс орудий/товаров
 15. DSP-ремастер боевых/морских звуков и оркестровый мастеринг 25 музыкальных тем
 16. Живая русская озвучка 91+6 NPC на локальном Silero TTS v4_ru + патчи msound.ini
 17. Нативные AVI 1.0 ролики (logo1.avi + logo2.avi с озвучкой Silero eugene) и вырезка старой 3D-сцены с матерью
 18. Управление WASD, 1600x900 HD+ UI, чёткие шрифты Tahoma/Cambria 700, патч таблиц TOWN/STATUS и dgVoodoo2 (SystemHookFlags=gdi)
 19. Портативный ReShade 6.8.0 (qUINT Bloom + CAS + цветокор, вкл/выкл по ScrollLock)
 20. Строгая статическая валидация verify_story.py (диск, 175 NPC, 0 дублей, 0 следов 1-й части, AVI 1.0, .ani)

Использование:
  python Tools/build_game.py [--target <path_to_game>] [--windowed] [--skip-video]
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
PROJECT_PARENT = ROOT_DIR.parent
DEFAULT_BASE = PROJECT_PARENT / "Game"
DEFAULT_TARGET = ROOT_DIR / "Game"


def _resolve_blender() -> Path:
    env_b = os.environ.get("BLENDER_EXE", "").strip()
    if env_b:
        return Path(env_b)
    w = shutil.which("blender")
    if w:
        return Path(w)
    return Path(r"C:\Tools\Blender\blender-4.5.9-windows-x64\blender.exe")


BLENDER_EXE = _resolve_blender()


def _run_step(title: str, cmd: list[str]) -> None:
    t0 = time.perf_counter()
    print(f"\n=== [{title}] ===", flush=True)
    res = subprocess.run(cmd, cwd=str(ROOT_DIR))
    if res.returncode != 0:
        raise RuntimeError(f"Шаг '{title}' завершился с кодом {res.returncode}")
    print(f"--- [{title}] OK ({time.perf_counter() - t0:.1f}s) ---", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", default=str(DEFAULT_BASE), help="Чистая базовая копия Sea Dogs 1.061")
    ap.add_argument("--target", default=str(DEFAULT_TARGET), help="Целевая папка сборки GoldenReach/Game")
    ap.add_argument("--windowed", action="store_true", help="Собрать с оконным dgVoodoo.conf (для QA)")
    ap.add_argument("--skip-video", action="store_true", help="Пропустить рендер AVI-роликов (для быстрой пересборки)")
    ap.add_argument("--silent-video", action="store_true", help="Собрать беззвучные 2-потоковые AVI 1.0 (для QA-стенда)")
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

    # 1. 67 высокодетализированных 1024px 3D-текстур (.tf) из 19+ мастер-текстур 4 держав
    _run_step("1/20 Генерация 67 1024px 3D-текстур 4 держав (.tf)", [py, str(SCRIPT_DIR / "tex_procedural.py"), str(target)])

    # 2. Карта 1200x900 (оригинальный стабильный MAP.dll + 26 новых островов + DESC фортов)
    _run_step("2/20 Карта 1200x900, MAP.dll и 26 островов", [
        py, str(SCRIPT_DIR / "map_engine.py"), str(target), "--1200", "--base", str(base),
    ])

    # 3. HD-окружение 1024px (12 небес, 7 морей, 19 парусов, 20 флагов 512px и 10 PBR-текстур CC0-пропсов)
    _run_step("3/20 HD-текстуры неба, моря, парусов 1024px и CC0-пропсов", [
        py, str(SCRIPT_DIR / "hd_environment_pack.py"), str(base), str(target),
    ])

    # 4. 6 новых классов кораблей + 1024px 2K-PBR текстуры всего флота (47 кораблей!) и верфи
    _run_step("4/20 Новые 6 классов кораблей, 1024px PBR-текстуры флота и верфи", [
        py, str(SCRIPT_DIR / "ships_engine.py"), str(base), str(target),
    ])

    # 5. 3D-мир в Blender (26 островов, 22 города с доминантами 4 держав + Raytraced AO, 9 Dead-городов, 17 интерьеров)
    _run_step("5/20 Компиляция HD 3D-мира (4 державы, Совет Лоцманов, Грот, 17 интерьеров) в Blender 4.5.9", [
        str(BLENDER_EXE), "--background", "--python", str(SCRIPT_DIR / "blender_world_gen.py"), "--", str(target),
    ])

    # 6. 47 AAA 3D-кораблей (6 флагманов + 41 базовый флот НПС) и 4 3D-форта держав с пушками в Blender 4.5.9
    _run_step("6/20 Компиляция 47 AAA 3D-кораблей и 4 3D-фортов в Blender 4.5.9", [
        str(BLENDER_EXE), "--background", "--python", str(SCRIPT_DIR / "blender_ships_forts_gen.py"), "--", str(base), str(target),
    ])

    # 7. Все 82 человеческих 3D-персонажа в Blender (Catmull-Clark + signed int8 нормали + скульптурные костюмы)
    _run_step("7/20 Компиляция 82 сглаженных 3D-персонажей в Blender 4.5.9", [
        str(BLENDER_EXE), "--background", "--python", str(SCRIPT_DIR / "blender_char_gen.py"), "--", str(base), str(target),
    ])

    # 8. Перерисовка лиц/мундиров (вкл. Devka1 force_opaque), 20 флажков на карте, новое Меню и базовый UI
    _run_step("8/20 Текстуры персонажей, анимированные флажки и Меню", [
        py, str(SCRIPT_DIR / "char_textures.py"), str(target), str(menu_art), str(ui_art),
    ])

    # 9. Ремастер 108 2D-иконок GOODS + STATUS (строго ДО ui_art_remaster.py ради новых гербов в logbook-fon.tga!)
    _run_step("9/20 Ремастер 108 2D-иконок GOODS и STATUS (офицеры, навыки, товары, гербы, предметы)", [
        py, str(SCRIPT_DIR / "goods_icons_remaster.py"), str(target),
    ])

    # 10. Ремастер 2D-арта UI, портрета капитана, 14 экранов FONS, плашек загрузки и HD-текстур абордажа/штурма
    _run_step("10/20 Ремастер 2D-арта UI, портрета капитана, 14 FONS и абордажа", [
        py, str(SCRIPT_DIR / "ui_art_remaster.py"), str(base), str(target),
    ])

    # 11. Боевой HUD (латунный компас, 5 новых флагов держав, плашка Астролябии), пергаментные диалоги и 12 FX
    _run_step("11/20 Боевой HUD, флаги держав, плашка Астролябии, диалоги и 12 спецэффектов боя", [
        py, str(SCRIPT_DIR / "hud_fx_remaster.py"), str(base), str(target),
    ])

    # 12. Ремастер всех 52 карточек кораблей верфи (46 базовых + 6 флагманов Золотого Предела)
    _run_step("12/20 Ремастер всех 52 карточек кораблей верфи (16-bit TGA)", [
        py, str(SCRIPT_DIR / "ships_cards_remaster.py"), str(base), str(target),
    ])

    # 13. Полная сюжетная кампания «Золотой Предел» (175 NPC, 0 дублей .d, 0 следов 1-й части)
    _run_step("13/20 Сборка сюжета «Золотой Предел» (30 миссий, 24 контракта, 175 NPC)", [
        py, str(SCRIPT_DIR / "story_builder.py"), str(base), str(target),
    ])

    # 14. Живая торговая экономика 26 островов и тактический баланс орудий/товаров
    _run_step("14/20 Экономика 4 держав (26 островов) и баланс орудий", [
        py, str(SCRIPT_DIR / "economy_balance.py"), str(base), str(target),
    ])

    # 15. DSP-ремастер боевых/морских звуков и оркестровый мастеринг 25 музыкальных тем
    _run_step("15/20 DSP-ремастер звуков морского боя и оркестровый мастеринг музыки", [
        py, str(SCRIPT_DIR / "audio_remaster.py"), str(base), str(target),
    ])

    # 16. Живая русская озвучка 175/175 NPC + 19 боевых выкриков (Silero TTS v4_ru) + патчи msound.ini
    _run_step("16/20 Русская озвучка 175/175 NPC + 19 боевых команд (Silero TTS v4_ru)", [
        py, str(SCRIPT_DIR / "voice_acting_gen.py"), str(base), str(target),
    ])

    # 17. Встроенные сюжетные ролики AVI 1.0 (logo1 + logo2 с озвучкой Silero eugene) и вырезка старой 3D-сцены с матерью
    if not args.skip_video:
        vid_cmd = [py, str(SCRIPT_DIR / "intro_video_gen.py"), str(base), str(target)]
        if args.silent_video:
            vid_cmd.append("--silent-audio")
        _run_step("17/20 Нативные видео AVI 1.0 (Silero eugene) и чистый старт Новой игры без матери", vid_cmd)

    # 18. Управление WASD + M(Карта) + 1600x900 HD+ UI + патч color-key таблиц + dgVoodoo2 (SystemHookFlags=gdi, 8x MSAA)
    ui_cmd = [py, str(SCRIPT_DIR / "controls_ui_patch.py"), str(target)]
    if args.windowed:
        ui_cmd.append("--windowed")
    _run_step("18/20 Управление WASD, 1600x900 UI, патч таблиц и dgVoodoo2 (SystemHookFlags=gdi)", ui_cmd)

    # 19. Портативный ReShade 6.8.0 (опционально: при сборке из чистого GitHub-клона файлы скачиваются отдельно, см. THIRD_PARTY_LICENSES.md)
    if (ROOT_DIR / "Assets" / "reshade" / "ReShade32.dll").is_file():
        _run_step("19/20 Установка портативного ReShade 6.8.0 поверх dgVoodoo2", [
            py, str(SCRIPT_DIR / "reshade_install.py"), str(target),
        ])
    else:
        print("\n=== [19/20 ReShade пропущен: Assets/reshade/ReShade32.dll отсутствует (см. THIRD_PARTY_LICENSES.md)] ===", flush=True)

    # 20. Строгая сквозная статическая валидация
    (target / "RESOURCE" / "SAVES").mkdir(parents=True, exist_ok=True)
    trace = target / "trace.log"
    if trace.is_file():
        trace.unlink()
    _run_step("20/20 Строгий сквозной аудит кампании, диалогов, .ani и AVI 1.0", [
        py, str(SCRIPT_DIR / "verify_story.py"), str(base), str(target),
    ])

    # Записываем паспорт версии
    (target / "golden_reach_version.json").write_text(
        '{\n  "version": "v4.1.2",\n  "build": "Definitive Edition"\n}\n', encoding="utf-8"
    )

    print(f"\n============================================================")
    print(f"[BUILD] ГОТОВО! «Корсары II: Золотой Предел» v4.1.2 Definitive Edition собраны в {target}")
    print(f"[BUILD] Время полной сборки: {time.perf_counter() - t_all:.1f}s")
    print(f"============================================================")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
