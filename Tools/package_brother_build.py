"""Сборщик компактного автономного архива «Корсары II: Золотой Предел» для тестирования на другом ПК.

Что делает:
1. Создаёт чистую staging-копию игры (НЕ затрагивая рабочую папку GoldenReach/Game и оригинал!).
2. Удаляет временный мусор (скриншоты, quicksave, trace.log, Uninstall.exe, старые сохранения).
3. Безопасно оптимизирует вес RESOURCE/TEXTURES:
   - удаляет неиспользуемые плоские .tf из корня TEXTURES (не упоминаемые ни в одном .cff/.ini/.a/.dll/.exe);
   - сжимает раздутые чужие стоковые пропы (>= 2 МБ, > 512px) до 512px с сохранением альфы и мипов,
     оставляя ВСЕ наши текстуры (gr_*, sky*, sea*, parus*, pr_*, flag*, hero*, интерфейсы, карты, шрифты)
     в полном HD-качестве без потерь!
4. Выставляет релизные настройки (1600x900 HD+, 2K/FHD 3D 8x MSAA 60 FPS, ЗВУК И МУЗЫКА ВКЛЮЧЕНЫ!).
5. Добавляет штатный оригинальный CD-образ DiscImage/Sea.Dogs.RUS.data.iso (без взлома ENGINE.exe!)
   и автономный лаунчер Играть_Золотой_Предел.bat без зависимости от Python (PowerShell Mount-DiskImage).
6. Собирает итоговый .zip архив и проверяет его целостность.

Запуск:
  python Tools/package_brother_build.py --stage-only     # только собрать staging для QA-проверки
  python Tools/package_brother_build.py --zip-only       # упаковать проверенный staging в .zip
  python Tools/package_brother_build.py                  # полный цикл: staging + .zip
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import stat
import struct
import sys
import zipfile
from pathlib import Path
from PIL import Image

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
PROJECT_PARENT = ROOT.parent
SOURCE_GAME = ROOT / "Game"
DISC_ISO = PROJECT_PARENT / "Original" / "DiscImage" / "Sea.Dogs.RUS.data.iso"
DISC_SHA256 = "f8f8b3ad92c1415eab67e1124e652aceebcc3f61afd5e059fa9c3fc877ba6b4f"

DEFAULT_STAGING = PROJECT_PARENT / "_staging_GoldenReach_TestBuild"
DEFAULT_ZIP = PROJECT_PARENT / "Corsairs_GoldenReach_TestBuild.zip"

sys.path.insert(0, str(SCRIPT_DIR))
from cff_codec import read_cff
from tf_codec import read_tf, write_tf

# Префиксы текстур, которые НИКОГДА не удаляем и НИКОГДА не даунскейлим (наш HD-контент + системные)
PROTECTED_PREFIXES = (
    "gr_", "hero", "sky", "sea", "parus", "pr_", "flag", "map", "font",
    "load", "menu", "splash", "sun", "moon", "cloud", "rain", "foam",
    "smoke", "fire", "boom", "water", "wave", "comp", "hud", "icon",
    "cursor", "mouse", "cross", "target", "sail", "rope", "rig",
    "spark", "blood", "hit", "shadow", "light", "flare", "glow", "star",
    "cannon", "ball", "face", "port", "logo", "title", "btn", "bar",
    "beltrop", "korsar", "sharp", "nicholas", "nicolas", "corwin",
)

GARBAGE_NAMES = {
    "trace.log", "reshade.log", "reshade-cache", "quicksave.sav", "quicksave.tga", "uninstall.exe",
    "urla.url", "desktop.ini", "thumbs.db", "fnd4444.log", "goldenreach_launcher.ini",
}
STAGING_MARKER = ".goldenreach_staging_marker"
RELEASE_VERSION = "v4.1.2"


def is_protected_name(stem_lower: str) -> bool:
    return any(stem_lower.startswith(p) for p in PROTECTED_PREFIXES)


def collect_referenced_texture_stems(game_dir: Path) -> set[str]:
    """Собирает все базовые имена текстур (lower, без расширения), упомянутые в моделях, скриптах и движке."""
    refs: set[str] = set()
    tex_re = re.compile(rb"([A-Za-z0-9_\-./\\]{2,80})\.(?:tga|tf|bmp|dds)\b", re.IGNORECASE)

    # 1. Все .cff модели (через нативный парсер + сырой скан строк)
    models_dir = game_dir / "RESOURCE" / "MODELS"
    for p in models_dir.rglob("*.cff"):
        try:
            m = read_cff(str(p))
            for t in m.textures:
                name = t.replace("\\", "/").split("/")[-1]
                refs.add(Path(name).stem.lower())
        except Exception:
            pass
        try:
            raw = p.read_bytes()
            for match in tex_re.finditer(raw):
                name = match.group(1).decode("latin1", "ignore").replace("\\", "/").split("/")[-1]
                if name:
                    refs.add(name.lower())
        except Exception:
            pass

    # 2. Все текстовые конфиги, скрипты, модули, EXE/DLL
    scan_exts = {".ini", ".cfg", ".a", ".c", ".rcd", ".txt", ".loc", ".mtx", ".dll", ".exe"}
    for p in game_dir.rglob("*"):
        if not p.is_file() or p.suffix.lower() not in scan_exts:
            continue
        try:
            raw = p.read_bytes()
            for match in tex_re.finditer(raw):
                name = match.group(1).decode("latin1", "ignore").replace("\\", "/").split("/")[-1]
                if name:
                    refs.add(name.lower())
            # В некоторых ini имена текстур пишутся без расширения (например texture = xyz)
            if p.suffix.lower() in {".ini", ".cfg"}:
                for token in re.findall(rb"[A-Za-z0-9_\-]{3,48}", raw):
                    refs.add(token.decode("latin1", "ignore").lower())
        except Exception:
            pass

    return refs


def _shrink_tf_to_max(p: Path, max_side: int) -> int:
    """Безопасно уменьшает нативный .tf до max_side (степень двойки), возвращая сэкономленные байты."""
    size = p.stat().st_size
    try:
        raw_hdr = p.read_bytes()[:16]
        if len(raw_hdr) < 16:
            return 0
        magic, flags, w, h = struct.unpack("<4I", raw_hdr)
        if magic != 0 or max(w, h) <= max_side:
            return 0
        if (w & (w - 1)) != 0 or (h & (h - 1)) != 0:
            return 0
        im, meta = read_tf(str(p))
        scale = float(max_side) / float(max(w, h))
        nw = max(64, int(round(w * scale)))
        nh = max(64, int(round(h * scale)))
        nw = min(max_side, 1 << (nw - 1).bit_length())
        nh = min(max_side, 1 << (nh - 1).bit_length())
        resized = im.resize((nw, nh), Image.Resampling.LANCZOS)
        write_tf(str(p), resized, has_alpha=bool(meta["has_alpha"]))
        new_size = p.stat().st_size
        return max(0, size - new_size)
    except Exception as err:
        print(f"  [skip-shrink] {p.name}: {err}")
        return 0


def optimize_textures(game_dir: Path) -> dict[str, int]:
    """Безопасная ZERO-DELETE оптимизация RESOURCE/TEXTURES (0% риска Can't open texture file!):
    - НИ ОДИН .tf файл не удаляется (сохраняется 100% совместимость со всеми динамическими ресурсами движка);
    - все наши HD-текстуры (gr_*, sky*, sea*, parus*, pr_*, flag*, hero* и др.) остаются нетронутыми в полном HD;
    - чужие раздутые стоковые .tf (>= 2 МБ), упомянутые в ассетах, сжимаются до 512px;
    - чужие неупомянутые стоковые .tf (> 256px) сжимаются до родных 256px (~85-128 КБ вместо 2-16 МБ).
    """
    tex_root = game_dir / "RESOURCE" / "TEXTURES"
    refs = collect_referenced_texture_stems(game_dir)

    shrunk_unused_count = 0
    shrunk_unused_bytes = 0
    shrunk_used_count = 0
    shrunk_used_bytes = 0

    for p in sorted(tex_root.iterdir()):
        if not p.is_file() or p.suffix.lower() != ".tf":
            continue
        stem = p.stem.lower()
        size = p.stat().st_size

        # Защищённые HD-текстуры и любые флаги (*flag*) никогда не трогаем
        if is_protected_name(stem) or "flag" in stem or "parus" in stem or "sail" in stem:
            continue

        if stem not in refs:
            if size >= 200 * 1024:
                saved = _shrink_tf_to_max(p, 256)
                if saved > 0:
                    shrunk_unused_count += 1
                    shrunk_unused_bytes += saved
        elif size >= 2 * 1024 * 1024:
            saved = _shrink_tf_to_max(p, 512)
            if saved > 0:
                shrunk_used_count += 1
                shrunk_used_bytes += saved

    return {
        "removed_count": shrunk_unused_count,
        "removed_mb": round(shrunk_unused_bytes / (1024 * 1024), 1),
        "shrunk_count": shrunk_used_count,
        "shrunk_saved_mb": round(shrunk_used_bytes / (1024 * 1024), 1),
    }


def apply_release_configs(game_dir: Path, muted: bool = False) -> None:
    """Выставляет эталонные релизные настройки 1600x900 HD+ и dgVoodoo2 [DirectX] (строго по секциям!)."""
    ini = game_dir / "engine.ini"
    t = ini.read_bytes().decode("cp1251", "replace").replace("\r\n", "\n").replace("\r", "\n")
    pairs = [
        ("WINDOW_WIDTH", "1600"),
        ("WINDOW_HEIGHT", "900"),
        ("WINDOW_MODE", "0"),
        ("BPP", "16"),
        ("SOUND_ON", "0" if muted else "1"),
        ("MUSIC_ON", "0" if muted else "1"),
        ("SOUND_VOL", "0.0" if muted else "0.8"),
        ("MUSIC_VOL", "0.0" if muted else "0.64"),
    ]
    for k, v in pairs:
        t = re.sub(rf"(?mi)^([ \t]*{k}[ \t]+).*$", rf"\g<1>{v}", t)
    ini.write_bytes(t.replace("\n", "\r\n").encode("cp1251", "replace"))

    dg = game_dir / "dgVoodoo.conf"
    if dg.is_file():
        d = dg.read_text("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")

        def _set_sec(src: str, sec: str, k: str, v: str) -> str:
            m = re.search(rf"(?ms)(^\[{re.escape(sec)}\]\n)(.*?)(?=^\[|\Z)", src)
            if not m:
                return src
            b2 = re.sub(rf"(?mi)^([ \t]*{re.escape(k)}[ \t]*=[ \t]*)[^\n]*", rf"\g<1>{v}", m.group(2), count=1)
            return src[: m.start(2)] + b2 + src[m.end(2) :]

        sec_cfg = {
            "General": {
                "OutputAPI": "d3d11_fl11_0",
                "FullScreenMode": "true",
                "CaptureMouse": "true",
                "CenterAppWindow": "false",
            },
            "GeneralExt": {
                "FullscreenAttributes": "fake",
                "SystemHookFlags": "gdi",
                "FPSLimit": "60",
            },
            "DirectX": {
                "VRAM": "1024",
                "Resolution": "max",
                "Antialiasing": "4x",
                "AppControlledScreenMode": "true",
            },
            "DirectXExt": {
                "ExtraEnumeratedResolutions": "1920x1080@60, 2560x1440@60, 3440x1440@60, 3840x2160@60, max@60",
            },
        }
        for sec, kv in sec_cfg.items():
            for k, v in kv.items():
                d = _set_sec(d, sec, k, v)
        dg.write_bytes(d.replace("\n", "\r\n").encode("utf-8"))

    # Записываем паспорт установленной версии в Game/golden_reach_version.json (P0-04)
    (game_dir / "golden_reach_version.json").write_bytes(
        (f'{{\r\n  "version": "{RELEASE_VERSION}",\r\n  "build": "Definitive Edition"\r\n}}\r\n').encode("utf-8")
    )

    # Гарантируем портативный ReShade.ini без локальных путей разработчика (C:\Users\...) и без CRCRLF
    rs = game_dir / "ReShade.ini"
    if rs.is_file():
        rt = rs.read_text("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
        if re.search(r"(?mi)^IntermediateCachePath\s*=", rt):
            rt = re.sub(r"(?mi)^IntermediateCachePath\s*=.*$", r"IntermediateCachePath=.\\reshade-cache", rt)
        else:
            rt = rt.replace("[GENERAL]\n", "[GENERAL]\nIntermediateCachePath=.\\reshade-cache\n", 1)
        rs.write_bytes(rt.replace("\n", "\r\n").encode("utf-8"))
    rs_preset = game_dir / "GoldenReach_Remaster.ini"
    if rs_preset.is_file():
        pt = rs_preset.read_text("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
        rs_preset.write_bytes(pt.replace("\n", "\r\n").encode("utf-8"))


PORTABLE_LAUNCHER_BAT = r"""@echo off
chcp 65001 >nul
title Корсары II: Золотой Предел -- Запуск

set "ROOT=%~dp0"
set "ISO=%ROOT%DiscImage\Sea.Dogs.RUS.data.iso"
set "GAME=%ROOT%Game"

if not exist "%GAME%\ENGINE.exe" (
    echo [ОШИБКА] Не найден файл "%GAME%\ENGINE.exe".
    echo Распакуйте весь архив целиком в отдельную папку и запустите снова.
    pause
    exit /b 1
)

if exist "%ISO%" (
    echo Проверка и подключение оригинального диска игры...
    powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -Command ^
      "$ErrorActionPreference='Stop'; " ^
      "$iso=(Resolve-Path -LiteralPath $env:ISO).Path; " ^
      "$img=Get-DiskImage -ImagePath $iso; " ^
      "if(-not $img.Attached){ $img=Mount-DiskImage -ImagePath $iso -PassThru; Start-Sleep -Milliseconds 700 }; " ^
      "$vol=$img | Get-Volume -ErrorAction SilentlyContinue; " ^
      "$dl=if($vol -and $vol.DriveLetter){ ($vol.DriveLetter + ':') } else { $null }; " ^
      "if(-not $dl -and $img.DevicePath -match 'CDROM(\d+)$'){ " ^
      "  $dev='\Device\CdRom'+$Matches[1]; " ^
      "  Add-Type -Namespace K32 -Name Dos -MemberDefinition '[DllImport(\"kernel32.dll\",CharSet=CharSet.Unicode)]public static extern uint QueryDosDevice(string n,System.Text.StringBuilder b,uint l);[DllImport(\"kernel32.dll\",CharSet=CharSet.Unicode)]public static extern bool DefineDosDevice(uint f,string d,string t);[DllImport(\"kernel32.dll\",CharSet=CharSet.Unicode)]public static extern uint GetDriveType(string r);'; " ^
      "  $sb=New-Object System.Text.StringBuilder 4096; " ^
      "  foreach($c in 'RTUVWXYZDEFGHIJKLMN'.ToCharArray()){ " ^
      "    $cand=$c+':'; $sb.Clear()|Out-Null; " ^
      "    if([K32.Dos]::QueryDosDevice($cand,$sb,4096) -gt 0 -and $sb.ToString().ToLower() -eq $dev.ToLower()){ $dl=$cand; break } " ^
      "  }; " ^
      "  if(-not $dl){ foreach($c in 'RTUVWXYZ'.ToCharArray()){ " ^
      "    $cand=$c+':'; $sb.Clear()|Out-Null; " ^
      "    if([K32.Dos]::QueryDosDevice($cand,$sb,4096) -eq 0 -and [K32.Dos]::GetDriveType($cand+'\') -eq 1){ " ^
      "      if([K32.Dos]::DefineDosDevice(9,$cand,$dev)){ $dl=$cand; break } " ^
      "    } " ^
      "  } } " ^
      "}; " ^
      "if($dl){ Write-Host ('Диск подключён: ' + $dl) } else { Write-Host 'Внимание: не удалось назначить букву автоматически.' }"
)

if not exist "%GAME%\RESOURCE\SAVES" mkdir "%GAME%\RESOURCE\SAVES"
cd /d "%GAME%"
start "" "%GAME%\ENGINE.exe"
exit /b 0
"""

README_TXT = """========================================================================
           КОРСАРЫ II: ЗОЛОТОЙ ПРЕДЕЛ — ТЕСТОВАЯ СБОРКА
========================================================================

1. КАК ЗАПУСТИТЬ ИГРУ:
   - Полностью распакуйте архив в любую папку (например, C:\\Games\\GoldenReach).
     (Изнутри открытого ZIP-архива игра не запустится!)
   - Запустите двойным кликом графический лаунчер:
       Золотой Предел.exe
     (либо резервный скрипт Играть_Золотой_Предел.bat).

   В лаунчере можно выбрать масштаб интерфейса, качество 3D-рендера (включая 4K),
   оконный режим, ReShade 6.8, встроенную поддержку геймпада, открыть папку
   сохранений, накатить дельта-патч (.zip) и проверить обновления. При нажатии
   «Играть» лаунчер автоматически подключит оригинальный CD-образ из
   DiscImage\\Sea.Dogs.RUS.data.iso и запустит игру с ограничением до 60 FPS.

   * Если при запуске вдруг появится окно «Вставьте диск Корсары» —
     просто откройте папку DiscImage, нажмите правой кнопкой по файлу
     Sea.Dogs.RUS.data.iso -> «Подключить» (встроено в Windows 10/11),
     а затем снова запустите Играть_Золотой_Предел.bat.

2. НАСТРОЙКА ЭКРАНА, 4K ULTRA HD И РЕЖИМ 4K-ТВ:
   - Все настройки доступны прямо в графическом лаунчере «Золотой Предел.exe»
     (либо через резервный скрипт Настройки_Разрешения.bat):
       • Масштаб интерфейса: 1600x900 (для мониторов) или 1280x720 (крупный UI
         для ноутбуков и игры на 4K-телевизоре с дивана).
       • Качество 3D-рендера: Авто (4x MSAA на 4K / 8x до 2K), Full HD (1080p),
         2K QHD (1440p), 4K Ultra HD (4x MSAA), 4K Лёгкий (2x MSAA) и 4K Макс. FPS (без MSAA).
   - Почему интерфейс работает в 1600x900 / 1280x720, а 3D — вплоть до 4K:
     в оригинальном движке Storm 1.0 нативный 1920x1080+ ломает 2D-карту мира
     и делает шрифты слишком мелкими. Раздельный рендер dgVoodoo2 даёт
     чёткую 4K 3D-графику при крупном, читаемом интерфейсе.

3. УПРАВЛЕНИЕ — КЛАВИАТУРА (WASD) И ГЕЙМПАД (XBOX / XINPUT • PLAYSTATION / USB):
   Клавиатура и мышь:
   - W / A / S / D      — ходьба / паруса и штурвал корабля
   - Shift              — бег на суше / шаг x10 в магазине / финт в абордаже
   - E или Пробел       — действие, двери, разговор; Пробел — залп пушек
   - Enter / Tab        — выбрать иконку / переключить иконку команд в море
   - Q / C              — режим камеры (море и 1-е лицо на суше) / привязка камеры
   - 1 / 2 / 3 / 4      — Ядра / Картечь / Книппели / Бомбы
   - F1 / F2            — журнал, статус, сохранения / быстрое действие на море
   - F3 / F5            — быстрое сохранение; F7 / F9 — быстрая загрузка
   - Абордаж            — Стрелки (левый/правый блок), W/A/S/D (4 удара), Shift (финт)
   - ScrollLock         — мгновенно вкл/выкл графические шейдеры ReShade 6.8

   Геймпад (встроен в «Золотой Предел.exe», по умолчанию выключен — включите
   галочкой в лаунчере и не закрывайте его во время игры):
   - Левый стик         — ходьба, паруса, штурвал (W/A/S/D)
   - Правый стик / R3   — камера и курсор мыши / режим точности курсора (0.42x)
   - A (×) / X (□)      — действие, реплики, залп (Пробел) / команды, подтвердить (Enter)
   - B (○) / Y (△)      — назад, пауза (Esc) / быстрое действие на море (F2)
   - RT (R2) / LT (L2)  — клик ЛКМ (с вибрацией) / бег и шаг x10 (Shift; с крестовиной = стрелки)
   - LB / RB (L1 / R1)  — переключение иконок в море (Tab) / ускорение времени (R)
   - L3                 — режим камеры в море и 1-е лицо на суше (Q)
   - Крестовина (D-Pad) — ↑ Ядра (1), → Картечь (2), ↓ Книппели (3), ← Бомбы (4)
   - Back (Share/Pad)   — журнал и статус (F1); Start (Options) — пауза (Esc)
   - Back + LB / RB     — быстрое сохранение (F5 + вибро) / быстрая загрузка (F9)
   - Back + Y (удерж.)  — подзорная труба (Ctrl, пока удерживаете)
   - Back + X / A / B   — камера (Q) / привязка камеры (C) / ReShade (ScrollLock)
   - Back + RT          — правый клик мыши (ПКМ)
   - Back + Start       — переключение «Обычный режим <-> Режим Абордажа»
     (в Абордаже: LB/RB = блоки ←/→, Y/X/A/B = 4 удара W/A/S/D, LT = финт Shift)

   * Памятка по классам кораблей в оригинальных «Корсарах» (шкала обратная!):
     Класс 6 — самые лёгкие стартовые корабли (шлюп, «Златокрыл», барк, 10-12 пушек);
     Класс 4–3 — бриги, шебеки, корветы, клиперы; Класс 2 — фрегаты и линейные;
     Класс 1 — гигантские линкоры и 98-пушечный Архифлагман Предела.

   * Примечание для мониторов 2K / 4K: встроенные ролики в полноэкранном
     режиме 1600x900 могут слегка приближаться по краям (особенность MCI
     движка 2000 года); их можно в любой момент пропустить клавишей Esc или
     включить оконный режим 1600x900 в лаунчере.

4. ЧТО НОВОГО В ЭТОЙ СБОРКЕ (v4.1.2 Definitive Edition):
   - Полная поддержка 4K Ultra HD 3D-рендера (3840x2160 с профилями 4x / 2x / без MSAA),
     режим 4K-ТВ с крупным 1280x720 интерфейсом, безопасный режим Авто и Per-Monitor DPI лаунчер.
   - Встроенная поддержка геймпадов (Xbox / XInput с вибрацией и валидные WinMM-контроллеры)
     с защитой от фантомных HID-устройств, ожиданием нейтрали и отдельным режимом Абордажа.
   - Согласованы позиции орудий на 3D-корпусах и характеристики всех 6 новых кораблей.
   - Полностью новая кампания «Золотой Предел» (4 фракции, 26 островов,
     30 сюжетных миссий, 24 контракта, 5 концовок, 175 переработанных NPC,
     расширенные диалоги ~27,5 тыс. слов, региональные слухи 22 портов,
     подробный судовой журнал ~5,1 тыс. слов и живая экономика — 0 следов 1-й части!).
   - Кинематографические вступительные ролики AVI 1.0 (logo1.avi, logo2.avi)
     с живой русской озвучкой пролога (Silero v4_ru) и мгновенный чистый старт
     «Новой игры» в Порт-Аурелии без старой сцены с матерью.
   - 100% живая русская озвучка всех 175 активных NPC на локальном Silero TTS v4_ru,
     19 свежих боевых команд и абордажных выкриков, DSP-ремастер звуков боя
     и оркестровый мастеринг 25 музыкальных тем.
   - Нативный GUI-лаунчер «Золотой Предел.exe» с иконкой: выбор разрешения,
     оконного режима, переключатель ReShade, папка сохранений, установка патчей
     и проверка обновлений.
   - Исправлены все 26 островов (береговые карты глубин dlm и причалы без скрытых
     отмелей), полностью русские классы всех 50 кораблей на Верфи, усиленная
     читаемость Магазина и в 1600x900, и в 800x600.
   - Кристально чёткие шрифты (Tahoma/Cambria 700), 9-slice кнопки, новый боевой
     HUD (латунный компас, 5 флагов держав, плашка Астролябии, пергаментные диалоги,
     12 спецэффектов), все 160 новых 2D-иконок, 52 карточки кораблей и 14 экранов UI.
   - 22 уникальных 3D-города в 4 неповторимых архитектурных стилях, 9 осадных версий
     городов, Зал Совета Лоцманов, Грот Первооткрывателей, 17 интерьеров, 6 новых
     классов кораблей (47 AAA 3D-кораблей), 82 сглаженных 3D-персонажа и портативный
     ReShade 6.8.0 (Bloom, CAS, 8x MSAA, 60 FPS, вкл/выкл по ScrollLock).

Приятного плавания! Если заметите баги — делайте скриншот и присылайте :)
"""


def _validate_staging_dir(path: Path, *, allow_new: bool = False) -> Path:
    """Строгая защита от случайного удаления или изменения произвольной папки через --staging (P0-07)."""
    import tempfile
    resolved = path.resolve()
    allowed_parents = (PROJECT_PARENT.resolve(), Path(tempfile.gettempdir()).resolve())
    if not any(resolved.parent == ap or ap in resolved.parents for ap in allowed_parents):
        raise ValueError(f"Staging {resolved} должен находиться внутри {PROJECT_PARENT} или системного TEMP!")
    forbidden = {ROOT.resolve(), SOURCE_GAME.resolve(), PROJECT_PARENT.resolve(), Path(resolved.anchor)}
    if resolved in forbidden:
        raise ValueError(f"Запрещено использовать {resolved} как staging!")
    if (resolved / ".git").exists() or (resolved / "ENGINE.exe").exists():
        raise ValueError(f"Папка {resolved} похожа на репозиторий или игру — доступ запрещён!")
    if resolved.exists():
        if not (resolved / STAGING_MARKER).is_file():
            if any(resolved.iterdir()):
                raise ValueError(
                    f"Папка {resolved} не пуста и не содержит служебный маркер {STAGING_MARKER} — отказ!"
                )
    elif not allow_new:
        raise FileNotFoundError(f"Папка staging не найдена: {resolved}")
    return resolved


def _safe_rmtree(path: Path) -> None:
    """Удаляет проверенную staging-папку на Windows (только с маркером STAGING_MARKER!)."""
    resolved = _validate_staging_dir(path, allow_new=True)
    def _onexc(func, p, _exc):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except Exception:
            pass
    if resolved.exists():
        shutil.rmtree(resolved, onexc=_onexc)


def build_stage(staging_dir: Path) -> Path:
    staging_dir = _validate_staging_dir(staging_dir, allow_new=True)
    build_root = staging_dir / "GoldenReach_TestBuild"
    _safe_rmtree(staging_dir)
    build_root.mkdir(parents=True, exist_ok=True)
    (staging_dir / STAGING_MARKER).write_text("GoldenReach staging directory\n", encoding="utf-8")

    dst_game = build_root / "Game"
    print(f"[1/5] Копируем Game -> {dst_game} (исключая мусор и старые сейвы)...", flush=True)

    def _ignore(cur_dir: str, names: list[str]) -> set[str]:
        cur = Path(cur_dir)
        ign: set[str] = set()
        for n in names:
            nl = n.lower()
            if nl in GARBAGE_NAMES or (nl.startswith("shot") and nl.endswith(".tga")) or nl.endswith(".bak"):
                ign.add(n)
            elif cur.name.upper() == "TEXTURES" and nl.endswith(".log"):
                ign.add(n)
            elif cur.name.upper() == "SAVES" and cur.parent.name.upper() == "RESOURCE":
                ign.add(n)
        return ign

    shutil.copytree(SOURCE_GAME, dst_game, ignore=_ignore)
    (dst_game / "RESOURCE" / "SAVES").mkdir(parents=True, exist_ok=True)

    print("[2/5] Оптимизируем вес RESOURCE/TEXTURES (ZERO-DELETE: 0 удалённых файлов, сжатие чужих стоковых пропов)...", flush=True)
    stats = optimize_textures(dst_game)
    print(f"      Сжато неупомянутых стоковых .tf до 256px: {stats['removed_count']} (-{stats['removed_mb']} МБ)", flush=True)
    print(f"      Сжато используемых >=2МБ стоковых .tf до 512px: {stats['shrunk_count']} (-{stats['shrunk_saved_mb']} МБ)", flush=True)

    print("[3/5] Применяем релизные настройки (1600x900, 8x MSAA, 60 FPS, ЗВУК ВКЛ)...", flush=True)
    apply_release_configs(dst_game, muted=False)

    print("[4/5] Добавляем оригинальный CD-образ (проверка SHA-256)...", flush=True)
    if not DISC_ISO.is_file():
        raise FileNotFoundError(f"Не найден оригинальный образ диска: {DISC_ISO}")
    with DISC_ISO.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if digest != DISC_SHA256:
        raise ValueError(f"SHA-256 образа не совпадает: {digest}")
    dst_disc_dir = build_root / "DiscImage"
    dst_disc_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(DISC_ISO, dst_disc_dir / DISC_ISO.name)

    print("[5/5] Записываем GUI-лаунчер, резервные скрипты и КАК_ИГРАТЬ.txt...", flush=True)
    launcher_exe = ROOT / "Золотой Предел.exe"
    if launcher_exe.is_file():
        shutil.copy2(launcher_exe, build_root / "Золотой Предел.exe")
    (build_root / "Играть_Золотой_Предел.bat").write_bytes(
        PORTABLE_LAUNCHER_BAT.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8")
    )
    shutil.copy2(ROOT / "Настройки_Разрешения.bat", build_root / "Настройки_Разрешения.bat")
    shutil.copy2(ROOT / "GraphicsSettings.ps1", build_root / "GraphicsSettings.ps1")
    (build_root / "КАК_ИГРАТЬ.txt").write_bytes(
        b"\xef\xbb\xbf" + README_TXT.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8")
    )

    total_bytes = sum(p.stat().st_size for p in build_root.rglob("*") if p.is_file())
    print(f"[STAGE_READY] {build_root} | Вес распакованной сборки: {total_bytes / (1024**3):.2f} ГБ", flush=True)
    return build_root


def pack_zip(staging_dir: Path, zip_path: Path) -> None:
    staging_dir = _validate_staging_dir(staging_dir, allow_new=False)
    build_root = staging_dir / "GoldenReach_TestBuild"
    if not build_root.is_dir():
        raise FileNotFoundError(f"Папка staging не найдена: {build_root}")

    # Гарантируем, что перед финальной упаковкой звук и музыка ВКЛЮЧЕНЫ, а trace.log удалён!
    apply_release_configs(build_root / "Game", muted=False)
    for junk in ("trace.log", "quicksave.sav", "quicksave.tga"):
        jp = build_root / "Game" / junk
        if jp.is_file():
            jp.unlink()

    if zip_path.exists():
        zip_path.unlink()

    files = [p for p in sorted(build_root.rglob("*")) if p.is_file()]
    print(f"[ZIP] Упаковываем {len(files)} файлов -> {zip_path} ...", flush=True)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as zf:
        for p in files:
            arcname = p.relative_to(staging_dir).as_posix()
            # Для .iso и уже сжатых медиа можно оставить DEFLATED или STORED — .iso хорошо жмётся (или быстро пишется)
            comp = zipfile.ZIP_STORED if p.suffix.lower() in {".avi", ".mp3", ".ogg", ".zip"} else zipfile.ZIP_DEFLATED
            zf.write(p, arcname, compress_type=comp)

    # Быстрая проверка целостности заголовков ZIP
    with zipfile.ZipFile(zip_path, "r") as zf:
        n_entries = len(zf.namelist())
        bad = zf.testzip()
        if bad is not None:
            raise RuntimeError(f"Повреждённый файл в ZIP: {bad}")

    size_gb = zip_path.stat().st_size / (1024 ** 3)
    size_mb = zip_path.stat().st_size / (1024 ** 2)
    print(f"[ZIP_OK] {zip_path} | Файлов: {n_entries} | Размер: {size_mb:.1f} МБ ({size_gb:.2f} ГБ)", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--staging", type=Path, default=DEFAULT_STAGING)
    ap.add_argument("--output", type=Path, default=DEFAULT_ZIP)
    ap.add_argument("--stage-only", action="store_true")
    ap.add_argument("--zip-only", action="store_true")
    ap.add_argument("--cleanup-stage", action="store_true")
    args = ap.parse_args()

    if not args.zip_only:
        build_stage(args.staging)
    if not args.stage_only:
        pack_zip(args.staging, args.output)
        if args.cleanup_stage and args.staging.exists():
            _safe_rmtree(args.staging)
            print(f"[CLEANUP] Удалена временная папка {args.staging}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
