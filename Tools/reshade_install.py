"""Установщик портативного ReShade 6.8.0 (dxgi.dll + 5 шейдеров qUINT/SweetFX) поверх dgVoodoo2 DX11.

Не затрагивает движок ENGINE.exe, сохраняет 8x MSAA и 60 FPS, отключается в игре клавишей ScrollLock.
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
ASSETS_RESHADE = ROOT_DIR / "Assets" / "reshade"

RESHADE_INI = """[GENERAL]
EffectSearchPaths=.\\reshade-shaders\\Shaders\\**
TextureSearchPaths=.\\reshade-shaders\\Textures\\**
IntermediateCachePath=.\\reshade-cache
PresetPath=.\\GoldenReach_Remaster.ini
CurrentPresetPath=.\\GoldenReach_Remaster.ini
PerformanceMode=1
NoReloadOnInit=0
SkipLoadingDisabledEffects=1

[OVERLAY]
TutorialProgress=4
ShowFPS=0
ShowClock=0
ShowFrameTime=0
ShowScreenshotMessage=0
NoFontScaling=0

[INPUT]
KeyOverlay=36,0,0,0
KeyEffects=145,0,0,0
"""

PRESET_INI = """PreprocessorDefinitions=
Techniques=Bloom@qUINT_bloom.fx,LiftGammaGain@LiftGammaGain.fx,Curves@Curves.fx,Vibrance@Vibrance.fx,ContrastAdaptiveSharpen@CAS.fx
TechniqueSorting=Bloom@qUINT_bloom.fx,LiftGammaGain@LiftGammaGain.fx,Curves@Curves.fx,Vibrance@Vibrance.fx,ContrastAdaptiveSharpen@CAS.fx

[qUINT_bloom.fx]
BLOOM_ADAPT_EXPOSURE=0.000000
BLOOM_ADAPT_MODE=0
BLOOM_ADAPT_SPEED=2.000000
BLOOM_ADAPT_STRENGTH=0.000000
BLOOM_CURVE=2.350000
BLOOM_INTENSITY=0.520000
BLOOM_SAT=1.300000
BLOOM_LAYER_MULT_1=0.050000
BLOOM_LAYER_MULT_2=0.120000
BLOOM_LAYER_MULT_3=0.350000
BLOOM_LAYER_MULT_4=0.750000
BLOOM_LAYER_MULT_5=0.900000
BLOOM_LAYER_MULT_6=0.650000
BLOOM_LAYER_MULT_7=0.300000

[LiftGammaGain.fx]
RGB_Gain=1.045000,1.020000,0.985000
RGB_Gamma=1.010000,1.005000,0.995000
RGB_Lift=0.965000,0.975000,0.995000

[Curves.fx]
Contrast=0.220000
Formula=4
Mode=2

[Vibrance.fx]
Vibrance=0.180000
VibranceRGBBalance=1.050000,1.020000,1.080000

[CAS.fx]
Contrast=0.300000
Sharpening=0.720000
"""


def install_reshade(target_game: Path) -> None:
    dll_src = ASSETS_RESHADE / "ReShade32.dll"
    sh_src = ASSETS_RESHADE / "Shaders"
    if not dll_src.is_file() or not sh_src.is_dir():
        raise FileNotFoundError(f"Не найдены файлы ReShade в {ASSETS_RESHADE}")

    shutil.copy2(dll_src, target_game / "dxgi.dll")
    sh_dst = target_game / "reshade-shaders" / "Shaders"
    tx_dst = target_game / "reshade-shaders" / "Textures"
    sh_dst.mkdir(parents=True, exist_ok=True)
    tx_dst.mkdir(parents=True, exist_ok=True)
    copied = 0
    for p in sh_src.iterdir():
        if p.is_file():
            shutil.copy2(p, sh_dst / p.name)
            copied += 1

    (target_game / "ReShade.ini").write_bytes(RESHADE_INI.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))
    (target_game / "GoldenReach_Remaster.ini").write_bytes(PRESET_INI.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))

    # Переключаем dgVoodoo2 на явный d3d11_fl11_0, сохраняя 8x MSAA и 60 FPS
    dg_p = target_game / "dgVoodoo.conf"
    if dg_p.is_file():
        dg_t = dg_p.read_text("utf-8", errors="replace")
        dg_t = re.sub(r"(?m)^(\s*OutputAPI\s*=\s*).*$", r"\g<1>d3d11_fl11_0", dg_t)
        dg_p.write_text(dg_t, encoding="utf-8")

    print(f"[RESHADE] Installed dxgi.dll + {copied} shaders + GoldenReach_Remaster.ini -> {target_game}")


def main() -> int:
    tgt = Path(sys.argv[1]) if len(sys.argv) > 1 else (ROOT_DIR / "Game")
    install_reshade(tgt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
