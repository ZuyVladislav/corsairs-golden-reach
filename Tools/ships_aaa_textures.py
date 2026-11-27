"""Генератор 512px DX7-текстур (.tf) для 6 новых AAA 3D-кораблей «Золотой Предел»
из CC0 PBR-материалов Poly Haven (diffuse + AO + normal-to-diffuse рельеф + палитра державы).

В движке Storm 1.0 (DX7, 2000) нет пиксельных шейдеров, поэтому впекание
Ambient Occlusion (arm.R), металлического блика (arm.B) и рельефа нормалей (nor_gl)
прямо в 512x512 .tf даёт кинематографичную детализацию каждой доски, резьбы и окна!
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
for p in (str(SCRIPT_DIR), str(ROOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from tf_codec import write_tf

# Кэш CC0-моделей Poly Haven (ищем сначала в scratch, иначе в Assets/polyhaven_cc0_cache)
DEFAULT_CACHE_CANDIDATES = (
    Path(r"C:\Users\vlado\.gemini\antigravity\brain\e760169c-3725-4b8f-ad06-46c8f756f81d\scratch\polyhaven_ships"),
    ROOT_DIR / "Assets" / "polyhaven_cc0_cache",
)

POLYHAVEN_ASSETS = ("dutch_ship_large_01", "dutch_ship_large_02", "dutch_ship_medium", "ship_pinnace")


def get_polyhaven_cache_dir() -> Path:
    for cand in DEFAULT_CACHE_CANDIDATES:
        if (cand / "dutch_ship_large_01" / "dutch_ship_large_01_1k.gltf").is_file() and (
            cand / "ship_pinnace" / "ship_pinnace_1k.gltf"
        ).is_file():
            return cand
    return ROOT_DIR / "Assets" / "polyhaven_cc0_cache"


def ensure_polyhaven_assets(cache_dir: Path | None = None) -> Path:
    """Гарантирует наличие 4 CC0-кораблей Poly Haven (1k glTF + PBR) в локальном кэше."""
    cdir = cache_dir or get_polyhaven_cache_dir()
    hdr = {"User-Agent": "GoldenReach-AssetBuilder/1.0"}

    def _fetch(url: str, dst: Path) -> None:
        if dst.is_file() and dst.stat().st_size > 0:
            return
        dst.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(4):
            try:
                data = urllib.request.urlopen(urllib.request.Request(url, headers=hdr), timeout=45).read()
                dst.write_bytes(data)
                return
            except Exception:
                if attempt == 3:
                    raise
                time.sleep(1.5 * (attempt + 1))

    for aid in POLYHAVEN_ASSETS:
        adir = cdir / aid
        gltf_p = adir / f"{aid}_1k.gltf"
        if gltf_p.is_file() and (adir / "textures").is_dir():
            continue
        adir.mkdir(parents=True, exist_ok=True)
        meta = json.loads(
            urllib.request.urlopen(urllib.request.Request(f"https://api.polyhaven.com/files/{aid}", headers=hdr), timeout=20).read().decode()
        )
        g = meta["gltf"]["1k"]["gltf"]
        _fetch(g["url"], adir / Path(g["url"]).name)
        for rel_p, info in g.get("include", {}).items():
            _fetch(info["url"], adir / rel_p)
    return cdir


def _bake_pbr_to_dx7(
    diff_path: Path,
    arm_path: Path | None,
    nor_path: Path | None,
    *,
    size: int = 512,
    tint_rgb: tuple[float, float, float] = (1.0, 1.0, 1.0),
    tint_strength: float = 0.0,
    metal_tint_rgb: tuple[float, float, float] | None = None,
    brightness: float = 1.08,
    contrast: float = 1.12,
    saturation: float = 1.08,
    armor_overlay_path: Path | None = None,
    armor_blend: float = 0.0,
    gold_boost: float = 0.0,
    dark_ebony: bool = False,
    crimson_stripe: bool = False,
) -> Image.Image:
    """Смешивает PBR diffuse + AO + normal-рельеф + стилистику державы в чёткую 512px текстуру для Storm 1.0."""
    diff = Image.open(diff_path).convert("RGB").resize((size, size), Image.LANCZOS)
    arr = np.asarray(diff, dtype=np.float32) / 255.0

    ao = np.ones((size, size, 1), dtype=np.float32)
    metal = np.zeros((size, size, 1), dtype=np.float32)
    if arm_path and arm_path.is_file():
        arm = np.asarray(Image.open(arm_path).convert("RGB").resize((size, size), Image.LANCZOS), dtype=np.float32) / 255.0
        ao = arm[:, :, 0:1]
        metal = arm[:, :, 2:3]

    # Впекаем объёмный микрорельеф из карты нормалей (свет сверху-спереди-справа!)
    n_shade = np.ones((size, size, 1), dtype=np.float32)
    if nor_path and nor_path.is_file():
        nor = np.asarray(Image.open(nor_path).convert("RGB").resize((size, size), Image.LANCZOS), dtype=np.float32) / 255.0
        nx = nor[:, :, 0] * 2.0 - 1.0
        ny = nor[:, :, 1] * 2.0 - 1.0
        nz = nor[:, :, 2] * 2.0 - 1.0
        # Направленный свет сверху-спереди: мягкий барельеф досок и резьбы
        ndotl = np.clip(nx * 0.28 + ny * 0.42 + nz * 0.86, 0.45, 1.30)
        n_shade = (0.72 + 0.34 * ndotl)[:, :, None]

    # Если это стальной броненосец — накладываем текстуру клёпаной стальной брони поверх деревянных досок,
    # сохраняя 100% AO, портов и конструктивного рельефа оригинальной UV-развёртки!
    if armor_overlay_path and armor_overlay_path.is_file() and armor_blend > 0.0:
        ov = np.asarray(Image.open(armor_overlay_path).convert("RGB").resize((size, size), Image.LANCZOS), dtype=np.float32) / 255.0
        # Сохраняем яркость/структуру оригинальных деталей (окна, порты, рамы) через multiply + overlay
        lum_orig = np.mean(arr, axis=2, keepdims=True)
        steel = ov * np.clip(0.55 + lum_orig * 0.95, 0.35, 1.25)
        arr = arr * (1.0 - armor_blend) + steel * armor_blend

    # Художественная тонировка державы (через luma-preserving multiply/blend — сохраняет фактуру дерева!)
    if tint_strength > 0.0:
        tr = np.array(tint_rgb, dtype=np.float32).reshape(1, 1, 3)
        lum = (0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2])[:, :, None]
        tinted = np.clip(lum * 1.45 * tr, 0.0, 1.0)
        # Сохраняем тёплые золотые/жёлтые резные орнаменты и светлые акценты не перекрашенными!
        warm_orn = np.clip((arr[:, :, 0] - arr[:, :, 2]) * 2.2 - 0.15, 0.0, 1.0)[:, :, None]
        eff_str = tint_strength * (1.0 - warm_orn * 0.55) * (1.0 - metal * 0.65)
        arr = arr * (1.0 - eff_str) + tinted * eff_str

    # Эбеновый чёрно-золотой режим (Архифлагман Предела)
    if dark_ebony:
        warm_orn = np.clip((arr[:, :, 0] - arr[:, :, 2]) * 2.8 - 0.10, 0.0, 1.0)[:, :, None]
        lum = (0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2])[:, :, None]
        # Тёмный лакированный эбен на древесине + сверкающее золото на резьбе/украшениях!
        ebony = np.clip(arr * np.array([0.36, 0.38, 0.46], dtype=np.float32), 0.0, 1.0)
        gold = np.clip(lum * np.array([1.55, 1.22, 0.45], dtype=np.float32) + np.array([0.12, 0.08, 0.0], dtype=np.float32), 0.0, 1.0)
        mask_gold = np.clip(warm_orn * 0.85 + metal * 0.90 + np.clip((lum - 0.46) * 3.0, 0.0, 1.0) * 0.55, 0.0, 1.0)
        arr = ebony * (1.0 - mask_gold) + gold * mask_gold

    # Бронзово-золотой блеск на резьбе и металлических деталях
    if gold_boost > 0.0:
        warm_orn = np.clip((arr[:, :, 0] - arr[:, :, 2]) * 2.5 - 0.08, 0.0, 1.0)[:, :, None]
        m = np.clip(metal + warm_orn * 0.65, 0.0, 1.0) * gold_boost
        gold_col = np.array([0.96, 0.78, 0.30], dtype=np.float32).reshape(1, 1, 3)
        arr = arr * (1.0 - m * 0.65) + np.clip(arr * 0.5 + gold_col * 0.7, 0.0, 1.0) * (m * 0.65)

    # Багровая подсветка тёплых акцентов (для Шебеки Туманов / Броненосца Армады)
    if crimson_stripe:
        red_acc = np.clip((arr[:, :, 0] - arr[:, :, 1]) * 3.0 - 0.06, 0.0, 1.0)[:, :, None]
        crim = np.array([0.78, 0.12, 0.14], dtype=np.float32).reshape(1, 1, 3)
        arr = arr * (1.0 - red_acc * 0.75) + crim * (red_acc * 0.75)

    if metal_tint_rgb is not None:
        mt = np.array(metal_tint_rgb, dtype=np.float32).reshape(1, 1, 3)
        arr = arr * (1.0 - metal * 0.6) + np.clip(arr * 0.4 + mt * 0.6, 0.0, 1.0) * (metal * 0.6)

    # Применяем мягкий AO (не проваливаем тени в чёрный, min=0.48) и рельеф нормалей
    ao_soft = 0.48 + 0.52 * ao
    arr = np.clip(arr * ao_soft * n_shade, 0.0, 1.0)

    im = Image.fromarray((arr * 255.0).astype(np.uint8), "RGB")
    if brightness != 1.0:
        im = ImageEnhance.Brightness(im).enhance(brightness)
    if contrast != 1.0:
        im = ImageEnhance.Contrast(im).enhance(contrast)
    if saturation != 1.0:
        im = ImageEnhance.Color(im).enhance(saturation)
    return im


def build_all_aaa_ship_textures(target_game_dir: str | Path, preview_png_dir: str | Path | None = None) -> list[str]:
    """Генерирует все 512px .tf текстуры для 6 AAA-кораблей в RESOURCE/TEXTURES/."""
    cache = ensure_polyhaven_assets()
    tgt_tex = Path(target_game_dir) / "RESOURCE" / "TEXTURES"
    tgt_tex.mkdir(parents=True, exist_ok=True)
    png_out = Path(preview_png_dir) if preview_png_dir else None
    if png_out:
        png_out.mkdir(parents=True, exist_ok=True)

    armor_tex = ROOT_DIR / "Assets" / "textures" / "master_ironclad_armor.jpg"
    written: list[str] = []

    def _emit(stem: str, im: Image.Image) -> None:
        write_tf(str(tgt_tex / f"{stem}.tf"), im, has_alpha=False)
        if png_out:
            im.save(png_out / f"{stem}.png")
        written.append(f"{stem}.tf")

    # 1. Архифлагман Предела (gr_flagship <- dutch_ship_large_01): чёрный эбен + барочное золото!
    d1 = cache / "dutch_ship_large_01" / "textures"
    _emit(
        "gr_aaa_flagship",
        _bake_pbr_to_dx7(
            d1 / "dutch_ship_large_01_hull_diff_1k.jpg",
            d1 / "dutch_ship_large_01_hull_arm_1k.jpg",
            d1 / "dutch_ship_large_01_hull_nor_gl_1k.jpg",
            dark_ebony=True,
            gold_boost=0.55,
            brightness=1.18,
            contrast=1.16,
            saturation=1.18,
        ),
    )

    # 2. Фрегат Лиги Маяков (gr_frigate <- dutch_ship_large_02): королевский лазурно-белый + серебро!
    d2 = cache / "dutch_ship_large_02" / "textures"
    _emit(
        "gr_aaa_frigate",
        _bake_pbr_to_dx7(
            d2 / "dutch_ship_large_02_hull_diff_1k.jpg",
            d2 / "dutch_ship_large_02_hull_arm_1k.jpg",
            d2 / "dutch_ship_large_02_hull_nor_gl_1k.jpg",
            tint_rgb=(0.24, 0.56, 0.98),
            tint_strength=0.68,
            metal_tint_rgb=(0.92, 0.95, 1.0),
            brightness=1.22,
            contrast=1.14,
            saturation=1.30,
        ),
    )

    # 3. Броненосный Дредноут Армады (gr_ironclad <- dutch_ship_large_02 + стальная броня + алые акценты!)
    _emit(
        "gr_aaa_ironclad",
        _bake_pbr_to_dx7(
            d2 / "dutch_ship_large_02_hull_diff_1k.jpg",
            d2 / "dutch_ship_large_02_hull_arm_1k.jpg",
            d2 / "dutch_ship_large_02_hull_nor_gl_1k.jpg",
            armor_overlay_path=armor_tex,
            armor_blend=0.68,
            tint_rgb=(0.34, 0.36, 0.42),
            tint_strength=0.45,
            crimson_stripe=True,
            brightness=1.12,
            contrast=1.22,
            saturation=1.05,
        ),
    )

    # 4. Златокрылый Шхунер (gr_zlatokryl <- dutch_ship_medium): бирюзово-золотой «Златокрыл»!
    dm = cache / "dutch_ship_medium" / "textures"
    _emit(
        "gr_aaa_zlatokryl",
        _bake_pbr_to_dx7(
            dm / "dutch_ship_medium_hull_diff_1k.jpg",
            dm / "dutch_ship_medium_hull_arm_1k.jpg",
            dm / "dutch_ship_medium_hull_nor_gl_1k.jpg",
            tint_rgb=(0.20, 0.72, 0.66),
            tint_strength=0.52,
            gold_boost=0.55,
            brightness=1.14,
            contrast=1.12,
            saturation=1.18,
        ),
    )

    # 5. Восточная Шебека Туманов (gr_xebec <- dutch_ship_medium деформированный): уголь + алый + бронза!
    _emit(
        "gr_aaa_xebec",
        _bake_pbr_to_dx7(
            dm / "dutch_ship_medium_hull_diff_1k.jpg",
            dm / "dutch_ship_medium_hull_arm_1k.jpg",
            dm / "dutch_ship_medium_hull_nor_gl_1k.jpg",
            tint_rgb=(0.24, 0.20, 0.22),
            tint_strength=0.66,
            crimson_stripe=True,
            gold_boost=0.40,
            brightness=1.12,
            contrast=1.18,
            saturation=1.14,
        ),
    )

    # 6. Золотой Клипер Синдиката (gr_clipper <- ship_pinnace: 4 отдельные 512px текстуры: hull, aft, deck, details!)
    dp = cache / "ship_pinnace" / "textures"
    _emit(
        "gr_aaa_clip_hull",
        _bake_pbr_to_dx7(
            dp / "ship_pinnace_hull_diff_1k.jpg",
            dp / "ship_pinnace_hull_arm_1k.jpg",
            dp / "ship_pinnace_hull_nor_gl_1k.jpg",
            tint_rgb=(0.16, 0.62, 0.50),
            tint_strength=0.42,
            gold_boost=0.45,
            brightness=1.14,
            contrast=1.12,
            saturation=1.15,
        ),
    )
    _emit(
        "gr_aaa_clip_aft",
        _bake_pbr_to_dx7(
            dp / "ship_pinnace_aft_diff_1k.jpg",
            dp / "ship_pinnace_aft_arm_1k.jpg",
            dp / "ship_pinnace_aft_nor_gl_1k.jpg",
            tint_rgb=(0.18, 0.68, 0.56),
            tint_strength=0.32,
            gold_boost=0.58,
            brightness=1.16,
            contrast=1.14,
            saturation=1.20,
        ),
    )
    _emit(
        "gr_aaa_clip_deck",
        _bake_pbr_to_dx7(
            dp / "ship_pinnace_deck_diff_1k.jpg",
            dp / "ship_pinnace_deck_arm_1k.jpg",
            dp / "ship_pinnace_deck_nor_gl_1k.jpg",
            brightness=1.15,
            contrast=1.10,
            saturation=1.08,
        ),
    )
    _emit(
        "gr_aaa_clip_det",
        _bake_pbr_to_dx7(
            dp / "ship_pinnace_details_diff_1k.jpg",
            dp / "ship_pinnace_details_arm_1k.jpg",
            dp / "ship_pinnace_details_nor_gl_1k.jpg",
            gold_boost=0.50,
            brightness=1.14,
            contrast=1.12,
            saturation=1.12,
        ),
    )

    print(f"[AAA-TEX] Baked {len(written)} 512px PBR->DX7 .tf textures into {tgt_tex}")
    return written


if __name__ == "__main__":
    tgt = sys.argv[1] if len(sys.argv) > 1 else r"C:\Users\vlado\Desktop\Корсары\GoldenReach\Game"
    prev = sys.argv[2] if len(sys.argv) > 2 else None
    build_all_aaa_ship_textures(tgt, prev)
