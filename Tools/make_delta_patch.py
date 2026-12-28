"""Генератор компактного дельта-патча и эталонного манифеста релиза «Золотой Предел».

Использование:
  # 1. Сохранить эталонный манифест SHA-256 строго по финальному проверенному TestBuild.zip:
  python Tools/make_delta_patch.py --from-zip F:/Корсары/Corsairs_GoldenReach_TestBuild.zip --save-manifest

  # 2. Собрать дельта-патч от предыдущего эталонного манифеста (по финальному ZIP или папке Game):
  python Tools/make_delta_patch.py --from-zip F:/Корсары/Corsairs_GoldenReach_TestBuild.zip --min-base-version v4.1 --target-version v4.1.2 --build-patch --out F:/Корсары/Corsairs_GoldenReach_DeltaPatch.zip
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

USER_CONFIG_REL_PATHS = {
    "engine.ini",
    "dgvoodoo.conf",
    "reshade.ini",
}

APPLY_PATCH_PS1 = r"""param(
    [Parameter(Mandatory)] [string]$PatchDir,
    [Parameter(Mandatory)] [string]$TargetInput
)
$ErrorActionPreference = 'Stop'

$patchFull = [IO.Path]::GetFullPath($PatchDir)
$manifestPath = Join-Path $patchFull 'patch_manifest.json'
if (-not (Test-Path -LiteralPath $manifestPath)) {
    throw 'Отсутствует обязательный patch_manifest.json — установка отменена.'
}
$mf = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json

$cand = $TargetInput.Trim().Trim('"')
if (Test-Path -LiteralPath (Join-Path $cand 'Game\ENGINE.exe')) {
    $gameDir = [IO.Path]::GetFullPath((Join-Path $cand 'Game'))
    $rootDir = [IO.Path]::GetFullPath($cand)
} elseif (Test-Path -LiteralPath (Join-Path $cand 'ENGINE.exe')) {
    $gameDir = [IO.Path]::GetFullPath($cand)
    $rootDir = [IO.Path]::GetFullPath((Split-Path -Parent $gameDir))
} else {
    throw "Не найден ENGINE.exe по пути: $cand"
}

if ([string]::Equals($patchFull, $rootDir, [StringComparison]::OrdinalIgnoreCase) -or
    [string]::Equals($patchFull, $gameDir, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Нельзя запускать патч, распакованный прямо поверх папки с игрой! Распакуйте его в отдельную временную папку.'
}

if (-not (Test-Path -LiteralPath (Join-Path $gameDir 'RESOURCE\DESC\gr_zlatokryl.def'))) {
    throw "Папка $gameDir не является установленной сборкой Золотого Предела."
}

if (Get-Process -Name ENGINE -ErrorAction SilentlyContinue) {
    throw 'Закройте игру (ENGINE.exe) перед установкой патча.'
}

# Проверка минимальной версии базы (включая распознавание штатной v4.1 без паспорта)
function Get-Sha256Hex([string]$path) {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    $fs = [System.IO.File]::OpenRead($path)
    try {
        return ([System.BitConverter]::ToString($sha.ComputeHash($fs)) -replace '-', '').ToLowerInvariant()
    } finally {
        $fs.Dispose()
        $sha.Dispose()
    }
}

function Parse-Ver([string]$s) {
    if ($s -match '(\d+)\.(\d+)(?:\.(\d+))?') {
        $p = if ($Matches[3]) { [int]$Matches[3] } else { 0 }
        return [Version]::new([int]$Matches[1], [int]$Matches[2], $p)
    }
    return $null
}

$verFile = Join-Path $gameDir 'golden_reach_version.json'
$installedVer = $null
if (Test-Path -LiteralPath $verFile) {
    $vj = Get-Content -LiteralPath $verFile -Raw -Encoding UTF8 | ConvertFrom-Json
    $installedVer = [string]$vj.version
} else {
    $ctrl = Join-Path $gameDir 'RESOURCE\INI\controls.ini'
    $dg = Join-Path $gameDir 'dgVoodoo.conf'
    $hasF5 = (Test-Path -LiteralPath $ctrl) -and ((Get-Content -LiteralPath $ctrl -Raw) -like '*114,116*')
    $has4k = (Test-Path -LiteralPath $dg) -and ((Get-Content -LiteralPath $dg -Raw) -like '*3840x2160@60*')
    if ($hasF5 -and $has4k) { $installedVer = 'v4.1' }
    elseif ($hasF5) { $installedVer = 'v4.0.1' }
    else { $installedVer = 'v3.1' }
}

$vMin = Parse-Ver ([string]$mf.min_base_version)
$vInst = Parse-Ver $installedVer
if ($null -eq $vMin -or $null -eq $vInst -or $vInst -lt $vMin) {
    throw "Неподходящая версия базы: определена $installedVer, а патч требует минимум $($mf.min_base_version)."
}

# Обязательная двусторонняя проверка полноты манифеста (files_sha256 + root_files_sha256)
if ($null -eq $mf.files_sha256 -or $null -eq $mf.root_files_sha256) {
    throw 'В patch_manifest.json отсутствует обязательный блок files_sha256 или root_files_sha256.'
}
$gameProps = @($mf.files_sha256.PSObject.Properties)
$rootProps = @($mf.root_files_sha256.PSObject.Properties)
if ($null -ne $mf.file_count -and [int]$mf.file_count -ne $gameProps.Count) {
    throw "Несоответствие file_count ($($mf.file_count)) и числа записей files_sha256 ($($gameProps.Count))."
}
if ($null -ne $mf.root_files -and @($mf.root_files).Count -ne $rootProps.Count) {
    throw "Несоответствие root_files и числа записей root_files_sha256."
}
if ($gameProps.Count -eq 0 -and $rootProps.Count -eq 0) {
    throw 'В patch_manifest.json нет ни одной записи SHA-256.'
}

# Проверяем, что в patch_files нет неучтённых файлов, а все заявленные присутствуют
$patchFilesDir = Join-Path $patchFull 'patch_files'
$declaredGameSet = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
$plan = @()
foreach ($prop in $gameProps) {
    $rel = ([string]$prop.Name) -replace '\\', '/'
    $expSha = ([string]$prop.Value).ToLowerInvariant()
    if ($expSha -notmatch '^[0-9a-f]{64}$') { throw "Некорректный SHA-256 в манифесте для $rel" }
    [void]$declaredGameSet.Add($rel)
    $src = Join-Path $patchFilesDir ($rel -replace '/', '\')
    $dst = Join-Path $gameDir ($rel -replace '/', '\')
    if (-not (Test-Path -LiteralPath $src)) { throw "В папке патча отсутствует заявленный файл: $rel" }
    $srcSha = Get-Sha256Hex $src
    if ($srcSha -ne $expSha) { throw "Повреждён файл патча $rel (несовпадение SHA-256)." }
    $plan += [pscustomobject]@{ Src = $src; Dst = $dst; ExpSha = $expSha }
}
if (Test-Path -LiteralPath $patchFilesDir) {
    foreach ($f in (Get-ChildItem -LiteralPath $patchFilesDir -Recurse -File)) {
        $relActual = $f.FullName.Substring($patchFilesDir.Length).TrimStart('\', '/') -replace '\\', '/'
        if (-not $declaredGameSet.Contains($relActual)) {
            throw "В patch_files обнаружен неучтённый в манифесте файл: $relActual"
        }
    }
}
foreach ($prop in $rootProps) {
    $nm = [string]$prop.Name
    $expSha = ([string]$prop.Value).ToLowerInvariant()
    if ($expSha -notmatch '^[0-9a-f]{64}$') { throw "Некорректный SHA-256 в манифесте для $nm" }
    $src = Join-Path $patchFull $nm
    if (-not (Test-Path -LiteralPath $src)) { throw "В папке патча отсутствует заявленный корневой файл: $nm" }
    $srcSha = Get-Sha256Hex $src
    if ($srcSha -ne $expSha) { throw "Повреждён корневой файл $nm (несовпадение SHA-256)." }
    $dst = Join-Path $rootDir $nm
    if ($nm -eq 'Золотой Предел.exe' -and -not (Test-Path -LiteralPath $dst) -and (Test-Path -LiteralPath (Join-Path $rootDir 'GoldenReach_Launcher.exe'))) {
        $dst = Join-Path $rootDir 'GoldenReach_Launcher.exe'
    }
    $plan += [pscustomobject]@{ Src = $src; Dst = $dst; ExpSha = $expSha }
}
if ($plan.Count -eq 0) { throw 'План обновления пуст — отмена.' }

# Транзакционная установка с резервным копированием и полным откатом при любой ошибке
$bakDir = Join-Path ([IO.Path]::GetTempPath()) ('gr_bat_bak_' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $bakDir -Force | Out-Null
$applied = New-Object System.Collections.Generic.List[object]
try {
    $idx = 0
    foreach ($item in $plan) {
        $parent = Split-Path -Parent $item.Dst
        if (-not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
        $bakFile = $null
        if (Test-Path -LiteralPath $item.Dst) {
            $bakFile = Join-Path $bakDir ("$idx.bak")
            Copy-Item -LiteralPath $item.Dst -Destination $bakFile -Force
            $idx++
        }
        $applied.Add([pscustomobject]@{ Dst = $item.Dst; Bak = $bakFile })
        Copy-Item -LiteralPath $item.Src -Destination $item.Dst -Force
        $gotSha = Get-Sha256Hex $item.Dst
        if ($gotSha -ne $item.ExpSha) { throw "Ошибка проверки SHA-256 после записи: $($item.Dst)" }
    }
    Remove-Item -LiteralPath $bakDir -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host "[ГОТОВО] Обновление $($mf.target_version) установлено ($($plan.Count) файлов проверено по SHA-256)!"
    exit 0
} catch {
    $errMsg = $_.Exception.Message
    $rbErrors = @()
    for ($i = $applied.Count - 1; $i -ge 0; $i--) {
        $a = $applied[$i]
        try {
            if ($null -ne $a.Bak -and (Test-Path -LiteralPath $a.Bak)) {
                Copy-Item -LiteralPath $a.Bak -Destination $a.Dst -Force
            } elseif (Test-Path -LiteralPath $a.Dst) {
                Remove-Item -LiteralPath $a.Dst -Force
            }
        } catch {
            $rbErrors += "$($a.Dst): $($_.Exception.Message)"
        }
    }
    if ($rbErrors.Count -eq 0) {
        Remove-Item -LiteralPath $bakDir -Recurse -Force -ErrorAction SilentlyContinue
        throw "$errMsg (все изменения отменены)."
    } else {
        throw "$errMsg | Ошибка отката: $($rbErrors -join '; '). Бэкапы сохранены в: $bakDir"
    }
}
"""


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
echo   - Этот патч предназначен только для базы не ниже {min_base}.
echo   - Распакуйте архив патча в ОТДЕЛЬНУЮ временную папку (не поверх игры!).
echo   - Установка проверяет версию базы, SHA-256 всех файлов и делает откат при сбое.
echo.

set "SRC=%~dp0"
set "TARGET="
if exist "%SRC%..\Game\ENGINE.exe" set "TARGET=%SRC%.."
if not defined TARGET (
    set /p "TARGET=Введите путь к папке GoldenReach_TestBuild (рядом с папкой Game): "
)
if not defined TARGET (
    echo [ОШИБКА] Путь не указан!
    pause
    exit /b 1
)
set "TARGET=%TARGET:"=%"

"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%SRC%ApplyPatch.ps1" -PatchDir "%SRC%." -TargetInput "%TARGET%"
if errorlevel 1 (
    echo.
    echo [ОШИБКА] Установка обновления не выполнена.
    pause
    exit /b 1
)
echo.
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
    ap.add_argument("--from-zip", type=Path, default=None, help="Использовать финальный TestBuild.zip (исключает расхождения сжатых текстур!)")
    ap.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    ap.add_argument("--out", type=Path, default=DEFAULT_PATCH)
    ap.add_argument("--min-base-version", default="v4.1")
    ap.add_argument("--target-version", default="v4.1.3")
    ap.add_argument("--save-manifest", action="store_true")
    ap.add_argument("--build-patch", action="store_true")
    args = ap.parse_args()

    if args.save_manifest and args.build_patch:
        raise SystemExit("[ERROR] Нельзя совмещать --save-manifest и --build-patch в одном вызове.")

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

        # Считываем новые файлы из финального ZIP (предпочтительно — 0 ложных срабатываний на сжатых текстурах!) или из Game
        game_bytes: dict[str, bytes] = {}
        root_bytes: dict[str, bytes] = {}
        if args.from_zip is not None:
            if not args.from_zip.is_file():
                raise SystemExit(f"[ERROR] ZIP не найден: {args.from_zip}")
            cur = scan_zip_manifest(args.from_zip)
            changed_game = [
                rel for rel, h in cur.items()
                if old.get(rel) != h and rel.lower() not in USER_CONFIG_REL_PATHS
            ]
            with zipfile.ZipFile(args.from_zip, "r") as zsrc:
                for rel in changed_game:
                    game_bytes[rel] = zsrc.read(f"GoldenReach_TestBuild/Game/{rel}")
                for rnm in ("Золотой Предел.exe", "Настройки_Разрешения.bat", "GraphicsSettings.ps1", "КАК_ИГРАТЬ.txt"):
                    arc = f"GoldenReach_TestBuild/{rnm}"
                    if arc in zsrc.namelist():
                        root_bytes[rnm] = zsrc.read(arc)
        else:
            cur = scan_game_manifest(args.game)
            changed_game = [
                rel for rel, h in cur.items()
                if old.get(rel) != h and rel.lower() not in USER_CONFIG_REL_PATHS
            ]
            for rel in changed_game:
                game_bytes[rel] = (args.game / rel).read_bytes()
            for rnm in ("Золотой Предел.exe", "Настройки_Разрешения.bat", "GraphicsSettings.ps1"):
                rp = ROOT_DIR / rnm
                if rp.is_file():
                    root_bytes[rnm] = rp.read_bytes()

        if not changed_game and not root_bytes:
            raise SystemExit("[ERROR] Нет изменений для сборки дельта-патча.")

        if args.out.exists():
            args.out.unlink()

        patch_meta = {
            "target_version": args.target_version,
            "min_base_version": args.min_base_version,
            "file_count": len(changed_game),
            "root_files": sorted(root_bytes.keys()),
            "files_sha256": {rel: cur[rel] for rel in changed_game},
            "root_files_sha256": {nm: _sha256_bytes(data) for nm, data in sorted(root_bytes.items())},
        }
        bat_text = build_apply_patch_bat(args.min_base_version, args.target_version)

        with zipfile.ZipFile(args.out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as zf:
            zf.writestr("patch_manifest.json", json.dumps(patch_meta, indent=2, ensure_ascii=False).encode("utf-8"))
            zf.writestr("Применить_Патч.bat", bat_text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))
            zf.writestr("ApplyPatch.ps1", b"\xef\xbb\xbf" + APPLY_PATCH_PS1.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))
            for nm, data in sorted(root_bytes.items()):
                zf.writestr(nm, data)
            for rel in changed_game:
                zf.writestr(f"patch_files/{rel}", game_bytes[rel])

        mb = args.out.stat().st_size / (1024 * 1024)
        print(f"[DELTA_OK] {args.out} | Game files: {len(changed_game)} | Root files: {len(root_bytes)} | Size: {mb:.2f} MB")
        return 0

    ap.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
