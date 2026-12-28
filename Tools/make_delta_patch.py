"""Генератор компактного дельта-патча и эталонного манифеста релиза «Золотой Предел».

Использование:
  # 1. Сохранить эталонный манифест SHA-256 по финальному проверенному ZIP (или папке Game):
  python Tools/make_delta_patch.py --from-zip F:/Корсары/Corsairs_GoldenReach_TestBuild.zip --save-manifest

  # 2. Собрать дельта-патч от предыдущего эталонного манифеста (строго требует существующий манифест):
  python Tools/make_delta_patch.py --game F:/Корсары/GoldenReach/Game --min-base-version v4.1 --target-version v4.1.1 --build-patch --out F:/Корсары/Corsairs_GoldenReach_DeltaPatch.zip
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

SKIP_NAMES = {
    "trace.log", "quicksave.sav", "quicksave.tga", "reshade.log",
    "reshade-cache", "uninstall.exe", "urla.url", "fnd4444.log",
    "goldenreach_launcher.ini",
}

# Пользовательские конфиги графики, которые дельта-патч НЕ перезатирает поверх настроек игрока (P1-32)
USER_CONFIG_REL_PATHS = {
    "engine.ini",
    "dgvoodoo.conf",
    "reshade.ini",
}


def build_apply_patch_bat(min_base: str, target_ver: str) -> str:
    return rf"""@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
title Корсары II: Золотой Предел -- Установка обновления {target_ver}

echo ========================================================================
echo    КОРСАРЫ II: ЗОЛОТОЙ ПРЕДЕЛ -- ДЕЛЬТА-ПАТЧ ({min_base} -^> {target_ver})
echo ========================================================================
echo.
echo ВАЖНО:
echo   - Этот патч предназначен только для базы версии не ниже {min_base}.
echo   - Распакуйте архив патча в ОТДЕЛЬНУЮ временную папку (не поверх игры!).
echo   - Если у вас стоял лаунчер v4.0, обновляйте через этот BAT-файл.
echo.

set "SRC=%~dp0"
set "TARGET="
if exist "%SRC%..\Game\ENGINE.exe" set "TARGET=%SRC%..\Game"
if not defined TARGET (
    set /p "USERDIR=Введите путь к папке GoldenReach_TestBuild (где лежит папка Game): "
)
if defined USERDIR (
    set "USERDIR=%USERDIR:"=%"
    if exist "%USERDIR%\Game\ENGINE.exe" set "TARGET=%USERDIR%\Game"
    if not defined TARGET if exist "%USERDIR%\ENGINE.exe" set "TARGET=%USERDIR%"
)

if not defined TARGET (
    echo [ОШИБКА] Не найден ENGINE.exe по указанному пути!
    pause
    exit /b 1
)

if /I "%SRC%Game"=="%TARGET%" (
    echo [ОШИБКА] Нельзя запускать патч, распакованный прямо поверх папки с игрой!
    echo Распакуйте архив патча в отдельную временную папку и запустите снова.
    pause
    exit /b 1
)

if not exist "%TARGET%\RESOURCE\DESC\gr_zlatokryl.def" (
    echo [ОШИБКА] Папка "%TARGET%" не является установленной сборкой Золотого Предела!
    pause
    exit /b 1
)

if exist "%SRC%patch_files" (
    echo Обновляю игровые файлы в "%TARGET%" ...
    xcopy "%SRC%patch_files\*" "%TARGET%\" /E /Y /I /Q
    if errorlevel 1 (
        echo [ОШИБКА] Сбой копирования файлов патча. Убедитесь, что игра закрыта!
        pause
        exit /b 1
    )
)

set "ROOT_DST=%TARGET%\.."
if exist "%SRC%Золотой Предел.exe" (
    copy /Y "%SRC%Золотой Предел.exe" "%ROOT_DST%\Золотой Предел.exe" >nul
    if errorlevel 1 (
        echo [ОШИБКА] Не удалось обновить Золотой Предел.exe. Закройте лаунчер и повторите!
        pause
        exit /b 1
    )
)
if exist "%SRC%Настройки_Разрешения.bat" (
    copy /Y "%SRC%Настройки_Разрешения.bat" "%ROOT_DST%\Настройки_Разрешения.bat" >nul
    if errorlevel 1 (
        echo [ОШИБКА] Не удалось обновить Настройки_Разрешения.bat!
        pause
        exit /b 1
    )
)
if exist "%SRC%GraphicsSettings.ps1" (
    copy /Y "%SRC%GraphicsSettings.ps1" "%ROOT_DST%\GraphicsSettings.ps1" >nul
    if errorlevel 1 (
        echo [ОШИБКА] Не удалось обновить GraphicsSettings.ps1!
        pause
        exit /b 1
    )
)

echo.
echo [ГОТОВО] Обновление {target_ver} успешно установлено! Запускайте Золотой Предел.exe.
pause
exit /b 0
"""


def _sha256_path(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _should_skip(rel_posix: str) -> bool:
    low = rel_posix.lower()
    name = low.rsplit("/", 1)[-1]
    if name in SKIP_NAMES or name.endswith(".bak") or (name.startswith("shot") and name.endswith(".tga")):
        return True
    if low.startswith("resource/saves/") or low.startswith("reshade-cache/"):
        return True
    if low.startswith("resource/textures/") and name.endswith(".log"):
        return True
    return False


def scan_game_manifest(game_dir: Path) -> dict[str, str]:
    manifest: dict[str, str] = {}
    for p in sorted(game_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(game_dir).as_posix()
        if _should_skip(rel):
            continue
        manifest[rel] = _sha256_path(p)
    return manifest


def scan_zip_manifest(zip_path: Path) -> dict[str, str]:
    """Строит эталонный манифест строго по финальному проверенному TestBuild.zip (P1-29)."""
    manifest: dict[str, str] = {}
    prefix = "GoldenReach_TestBuild/Game/"
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in sorted(zf.infolist(), key=lambda x: x.filename):
            if info.is_dir() or not info.filename.startswith(prefix):
                continue
            rel = info.filename[len(prefix):]
            if _should_skip(rel):
                continue
            manifest[rel] = _sha256_bytes(zf.read(info.filename))
    return manifest


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--game", type=Path, default=DEFAULT_GAME)
    ap.add_argument("--from-zip", type=Path, default=None, help="Снять эталонный манифест из финального TestBuild.zip")
    ap.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    ap.add_argument("--out", type=Path, default=DEFAULT_PATCH)
    ap.add_argument("--min-base-version", default="v4.1")
    ap.add_argument("--target-version", default="v4.1.1")
    ap.add_argument("--save-manifest", action="store_true")
    ap.add_argument("--build-patch", action="store_true")
    args = ap.parse_args()

    if args.save_manifest and args.build_patch:
        raise SystemExit("[ERROR] Нельзя совмещать --save-manifest и --build-patch в одном вызове (P1-30).")

    if args.save_manifest:
        if args.from_zip is not None:
            if not args.from_zip.is_file():
                raise SystemExit(f"[ERROR] ZIP не найден: {args.from_zip}")
            cur = scan_zip_manifest(args.from_zip)
            src_label = str(args.from_zip)
        else:
            cur = scan_game_manifest(args.game)
            src_label = str(args.game)
        args.manifest.parent.mkdir(parents=True, exist_ok=True)
        args.manifest.write_text(json.dumps(cur, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[DELTA] Saved release manifest: {len(cur)} files from {src_label} -> {args.manifest}")
        return 0

    if args.build_patch:
        if not args.manifest.is_file():
            raise SystemExit(f"[ERROR] Не найден эталонный манифест предыдущей базы: {args.manifest}")
        old = json.loads(args.manifest.read_text("utf-8"))
        cur = scan_game_manifest(args.game)

        # Исключаем пользовательские графические конфиги, чтобы не сбрасывать настройки игрока (P1-32)
        # И не включаем оптимизированные текстуры, если они не менялись в исходнике по имени/содержимому
        changed_game = [
            rel for rel, h in cur.items()
            if old.get(rel) != h and rel.lower() not in USER_CONFIG_REL_PATHS
        ]
        # Учитываем также обязательные корневые файлы (лаунчер и скрипты графики)
        root_files = [
            ("Золотой Предел.exe", ROOT_DIR / "Золотой Предел.exe"),
            ("Настройки_Разрешения.bat", ROOT_DIR / "Настройки_Разрешения.bat"),
            ("GraphicsSettings.ps1", ROOT_DIR / "GraphicsSettings.ps1"),
        ]
        present_root = [(nm, p) for nm, p in root_files if p.is_file()]
        if not changed_game and not present_root:
            raise SystemExit("[ERROR] Нет изменений для сборки дельта-патча.")

        if args.out.exists():
            args.out.unlink()

        patch_meta = {
            "target_version": args.target_version,
            "min_base_version": args.min_base_version,
            "file_count": len(changed_game),
            "root_files": [nm for nm, _ in present_root],
            "files_sha256": {rel: cur[rel] for rel in changed_game},
        }
        bat_text = build_apply_patch_bat(args.min_base_version, args.target_version)

        with zipfile.ZipFile(args.out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as zf:
            zf.writestr("patch_manifest.json", json.dumps(patch_meta, indent=2, ensure_ascii=False).encode("utf-8"))
            zf.writestr("Применить_Патч.bat", bat_text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))
            for nm, p in present_root:
                zf.write(p, nm)
            for rel in changed_game:
                zf.write(args.game / rel, f"patch_files/{rel}")

        mb = args.out.stat().st_size / (1024 * 1024)
        print(f"[DELTA_OK] {args.out} | Game files: {len(changed_game)} | Root files: {len(present_root)} | Size: {mb:.2f} MB")
        return 0

    ap.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
