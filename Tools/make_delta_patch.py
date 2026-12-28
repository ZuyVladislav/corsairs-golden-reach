"""Генератор компактного дельта-патча (30-150 МБ вместо 1.9 ГБ) для быстрой отправки обновлений брату.

Использование:
  # 1. Сохранить снимок (манифест SHA-256) текущей раздачи (обычно сразу после сборки полного архива):
  python Tools/make_delta_patch.py --save-manifest

  # 2. Собрать дельта-патч только из изменённых/новых файлов относительно предыдущего манифеста:
  python Tools/make_delta_patch.py --build-patch --out Corsairs_GoldenReach_Patch.zip
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
PROJECT_PARENT = ROOT_DIR.parent
DEFAULT_GAME = ROOT_DIR / "Game"
DEFAULT_MANIFEST = ROOT_DIR / "Evidence" / "release_manifest.json"
DEFAULT_PATCH = PROJECT_PARENT / "Corsairs_GoldenReach_DeltaPatch.zip"

SKIP_NAMES = {"trace.log", "quicksave.sav", "quicksave.tga", "reshade.log", "reshade-cache", "uninstall.exe", "urla.url"}

APPLY_PATCH_BAT = r"""@echo off
chcp 65001 >nul
title Корсары II: Золотой Предел -- Установка обновления (Дельта-патч v4.0.1)

echo ========================================================================
echo    КОРСАРЫ II: ЗОЛОТОЙ ПРЕДЕЛ -- УСТАНОВКА ДЕЛЬТА-ПАТЧА (v3.1/3.2 -> v4.0.1)
echo ========================================================================
echo.
set "TARGET=%~dp0Game"
if exist "%TARGET%\ENGINE.exe" goto copy_now

echo Распакуйте этот архив прямо в папку GoldenReach_TestBuild (рядом с папкой Game)
echo и запустите Применить_Патч.bat снова, либо накатите архив через кнопку
echo "Применить патч (.zip)" в лаунчере Золотой Предел.exe!
echo.
set /p USERDIR="Или введите путь к папке с игрой (например C:\Games\GoldenReach_TestBuild): "
set "USERDIR=%USERDIR:"=%"
if exist "%USERDIR%\Game\ENGINE.exe" (
    set "TARGET=%USERDIR%\Game"
    goto copy_now
)
if exist "%USERDIR%\ENGINE.exe" (
    set "TARGET=%USERDIR%"
    goto copy_now
)
echo [ОШИБКА] Не найден ENGINE.exe по указанному пути!
pause
exit /b 1

:copy_now
if not exist "%TARGET%\RESOURCE\WORLDS\logo1.avi" (
    echo [ОШИБКА] Папка "%TARGET%" не похожа на установленную сборку GoldenReach v3.1/v3.2/v4.0!
    pause
    exit /b 1
)
echo Обновляю файлы в "%TARGET%" ...
xcopy "%~dp0patch_files\*" "%TARGET%\" /E /Y /I /Q
if errorlevel 1 (
    echo [ОШИБКА] Не удалось скопировать файлы патча (код %errorlevel%). Убедитесь, что игра закрыта!
    pause
    exit /b 1
)
if exist "%~dp0Золотой Предел.exe" copy /Y "%~dp0Золотой Предел.exe" "%TARGET%\..\Золотой Предел.exe" >nul
if errorlevel 1 echo [ПРЕДУПРЕЖДЕНИЕ] Не удалось обновить Золотой Предел.exe (возможно, лаунчер запущен).
if exist "%~dp0Настройки_Разрешения.bat" copy /Y "%~dp0Настройки_Разрешения.bat" "%TARGET%\..\Настройки_Разрешения.bat" >nul
if exist "%~dp0GraphicsSettings.ps1" copy /Y "%~dp0GraphicsSettings.ps1" "%TARGET%\..\GraphicsSettings.ps1" >nul
echo.
echo [ГОТОВО] Обновление v4.0.1 успешно установлено! Запускайте Золотой Предел.exe.
pause
exit /b 0
"""


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def scan_game_manifest(game_dir: Path) -> dict[str, str]:
    manifest: dict[str, str] = {}
    for p in sorted(game_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(game_dir).as_posix()
        nl = p.name.lower()
        if nl in SKIP_NAMES or nl.endswith(".bak") or (nl.startswith("shot") and nl.endswith(".tga")):
            continue
        if rel.lower().startswith("resource/saves/") or rel.lower().startswith("reshade-cache/"):
            continue
        manifest[rel] = _sha256(p)
    return manifest


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--game", type=Path, default=DEFAULT_GAME)
    ap.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    ap.add_argument("--out", type=Path, default=DEFAULT_PATCH)
    ap.add_argument("--save-manifest", action="store_true")
    ap.add_argument("--build-patch", action="store_true")
    args = ap.parse_args()

    cur = scan_game_manifest(args.game)
    if args.save_manifest or not args.manifest.is_file():
        args.manifest.parent.mkdir(parents=True, exist_ok=True)
        args.manifest.write_text(json.dumps(cur, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[DELTA] Saved release manifest: {len(cur)} files -> {args.manifest}")
        if not args.build_patch:
            return 0

    if args.build_patch:
        old = json.loads(args.manifest.read_text("utf-8"))
        changed = [rel for rel, h in cur.items() if old.get(rel) != h]
        if not changed:
            print("[DELTA] No changed files since last manifest!")
            return 0
        if args.out.exists():
            args.out.unlink()
        patch_meta = {
            "target_version": "v4.0.1",
            "min_base_version": "v3.1",
            "file_count": len(changed),
            "files_sha256": {rel: cur[rel] for rel in changed},
        }
        with zipfile.ZipFile(args.out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as zf:
            zf.writestr("patch_manifest.json", json.dumps(patch_meta, indent=2, ensure_ascii=False).encode("utf-8"))
            zf.writestr("Применить_Патч.bat", APPLY_PATCH_BAT.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))
            launcher_exe = ROOT_DIR / "Золотой Предел.exe"
            if launcher_exe.is_file():
                zf.write(launcher_exe, "Золотой Предел.exe")
            bat_res = ROOT_DIR / "Настройки_Разрешения.bat"
            if bat_res.is_file():
                zf.write(bat_res, "Настройки_Разрешения.bat")
                zf.write(ROOT_DIR / "GraphicsSettings.ps1", "GraphicsSettings.ps1")
            for rel in changed:
                zf.write(args.game / rel, f"patch_files/{rel}")
        mb = args.out.stat().st_size / (1024 * 1024)
        print(f"[DELTA_OK] {args.out} | Changed files: {len(changed)} | Size: {mb:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
