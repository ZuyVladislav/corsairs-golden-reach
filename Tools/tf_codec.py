"""Нативный кодек текстур Sea Dogs 1.061: .tf (RGB565/ARGB1555 + палитра + мип-уровни) и .tga."""
from __future__ import annotations

import math
import struct
import numpy as np
from PIL import Image


def encode_tga_16(img: Image.Image, alpha_mask: np.ndarray | None = None, *, opaque_bit: int = 1) -> bytes:
    """Кодирует PIL.Image в 16-bit ARGB1555 TGA (bottom-left, desc=0x01, как в Storm 1.0).
    Для оригинальных карточек IMAGES/GOODS/* в Sea Dogs 1.061 bit15=0 (opaque_bit=0).
    """
    rgba = img.convert("RGBA")
    w, h = rgba.size
    arr = np.asarray(rgba, dtype=np.uint16)[::-1, :, :]
    r = (arr[:, :, 0] >> 3) & 0x1F
    g = (arr[:, :, 1] >> 3) & 0x1F
    b = (arr[:, :, 2] >> 3) & 0x1F
    if alpha_mask is None:
        if opaque_bit == 0:
            a = np.where(arr[:, :, 3] >= 128, 0, 1).astype(np.uint16)
        else:
            a = np.where(arr[:, :, 3] >= 128, 1, 0).astype(np.uint16)
    else:
        if opaque_bit == 0:
            a = (alpha_mask[::-1, :] == 0).astype(np.uint16)
        else:
            a = (alpha_mask[::-1, :] > 0).astype(np.uint16)
    px = (a << 15) | (r << 10) | (g << 5) | b
    header = struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, w, h, 16, 0x01)
    footer = b"\x00" * 8 + b"TRUEVISION-XFILE.\x00"
    return header + px.astype("<u2").tobytes() + footer


def encode_tga_32(img: Image.Image, alpha_val: int | None = None) -> bytes:
    """Кодирует PIL.Image в 32-bit BGRA TGA (bottom-up).
    Для map_open.tga движок требует alpha=0.
    """
    rgba = np.asarray(img.convert("RGBA"), dtype=np.uint8).copy()
    if alpha_val is not None:
        rgba[:, :, 3] = alpha_val
    bgra = rgba[:, :, [2, 1, 0, 3]][::-1, :]
    h, w, _ = bgra.shape
    header = struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, w, h, 32, 0x08)
    footer = b"\x00" * 8 + b"TRUEVISION-XFILE.\x00"
    return header + bgra.tobytes() + footer


def read_tf(path: str) -> tuple[Image.Image, dict]:
    """Читает .tf текстуру Sea Dogs 1.061 (заголовок <4I: 0, flags, w, h)."""
    data = open(path, "rb").read()
    _, flags, w, h = struct.unpack_from("<4I", data, 0)
    has_alpha = data[5]
    n_mips = data[6]
    arr = np.frombuffer(data, dtype="<u2", count=w * h, offset=16).reshape((h, w))
    if has_alpha:
        a = np.where((arr >> 15) & 1, 255, 0).astype(np.uint8)
        r = (((arr >> 10) & 31).astype(np.uint16) * 255 // 31).astype(np.uint8)
        g = (((arr >> 5) & 31).astype(np.uint16) * 255 // 31).astype(np.uint8)
        b = ((arr & 31).astype(np.uint16) * 255 // 31).astype(np.uint8)
        im = Image.fromarray(np.stack([r, g, b, a], axis=-1), "RGBA")
    else:
        r = (((arr >> 11) & 31).astype(np.uint16) * 255 // 31).astype(np.uint8)
        g = (((arr >> 5) & 63).astype(np.uint16) * 255 // 63).astype(np.uint8)
        b = ((arr & 31).astype(np.uint16) * 255 // 31).astype(np.uint8)
        im = Image.fromarray(np.stack([r, g, b], axis=-1), "RGB")
    return im, {"flags": flags, "w": w, "h": h, "has_alpha": has_alpha, "n_mips": n_mips}


def write_tf(path: str, img: Image.Image, has_alpha: bool = False, n_mips: int | None = None) -> None:
    """Записывает PIL.Image в 100% нативный .tf (0, flags, w, h + 16-bit mips + 1024b palette + 8-bit mips)."""
    w, h = img.size
    assert (w & (w - 1)) == 0 and (h & (h - 1)) == 0, f"TF size must be power-of-two, got {w}x{h}"
    if n_mips is None:
        # В оригинале Sea Dogs для 256x256 -> 6..9 мипов, 128x128 -> 6..8 мипов
        n_mips = int(math.log2(min(w, h))) + 1
        n_mips = max(1, min(n_mips, 8))

    flags = (n_mips << 24) | (n_mips << 16) | ((1 if has_alpha else 0) << 8)
    hdr = struct.pack("<4I", 0, flags, w, h)

    mips: list[Image.Image] = []
    cur = img.convert("RGBA" if has_alpha else "RGB")
    mw, mh = w, h
    for i in range(n_mips):
        if i == 0:
            mips.append(cur)
        else:
            mw = max(1, mw // 2)
            mh = max(1, mh // 2)
            mips.append(cur.resize((mw, mh), Image.Resampling.LANCZOS))

    chunks_16: list[bytes] = []
    for m in mips:
        arr = np.asarray(m, dtype=np.uint16)
        if has_alpha:
            r = (arr[:, :, 0] >> 3) & 0x1F
            g = (arr[:, :, 1] >> 3) & 0x1F
            b = (arr[:, :, 2] >> 3) & 0x1F
            a = np.where(arr[:, :, 3] >= 128, 1, 0).astype(np.uint16)
            v = (a << 15) | (r << 10) | (g << 5) | b
        else:
            r = (arr[:, :, 0] >> 3) & 0x1F
            g = (arr[:, :, 1] >> 2) & 0x3F
            b = (arr[:, :, 2] >> 3) & 0x1F
            v = (r << 11) | (g << 5) | b
        chunks_16.append(v.astype("<u2").tobytes())

    q_ref = mips[0].convert("RGB").quantize(colors=256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
    raw_pal = q_ref.getpalette()[:768]
    if len(raw_pal) < 768:
        raw_pal = raw_pal + [0] * (768 - len(raw_pal))
    pal_arr = np.zeros((256, 4), dtype=np.uint8)
    pal_arr[:, :3] = np.array(raw_pal, dtype=np.uint8).reshape((256, 3))
    pal_bytes = pal_arr.tobytes()

    chunks_8: list[bytes] = []
    for i, m in enumerate(mips):
        if i == 0:
            chunks_8.append(q_ref.tobytes())
        else:
            chunks_8.append(m.convert("RGB").quantize(palette=q_ref, dither=Image.Dither.NONE).tobytes())

    with open(path, "wb") as f:
        f.write(hdr + b"".join(chunks_16) + pal_bytes + b"".join(chunks_8))


def write_tf_transparent(path: str, img: Image.Image, *, alpha_mode: int = 1, n_mips: int = 1) -> None:
    """Записывает .tf с НАТИВНОЙ ИНВЕРТИРОВАННОЙ прозрачностью Storm 1.0 (compas-best, compas-new, obrooch4, guns_status):
    - alpha_mode=1 (ARGB1555): bit15=0 -> ВИДИМЫЙ пиксель, bit15=1 -> ПРОЗРАЧНЫЙ пиксель.
    - alpha_mode=2 (ARGB4444): nibble 0 -> 100% ВИДИМЫЙ, nibble 15 -> 100% ПРОЗРАЧНЫЙ.
    На входе img — стандартный RGBA PIL.Image (255 = непрозрачный, 0 = прозрачный).
    """
    rgba0 = img.convert("RGBA")
    w, h = rgba0.size
    assert (w & (w - 1)) == 0 and (h & (h - 1)) == 0, f"TF size must be power-of-two, got {w}x{h}"
    assert alpha_mode in (1, 2), f"alpha_mode must be 1 or 2, got {alpha_mode}"

    flags = (n_mips << 24) | (n_mips << 16) | (alpha_mode << 8)
    hdr = struct.pack("<4I", 0, flags, w, h)

    mips: list[Image.Image] = []
    mw, mh = w, h
    for i in range(n_mips):
        if i == 0:
            mips.append(rgba0)
        else:
            mw = max(1, mw // 2)
            mh = max(1, mh // 2)
            mips.append(rgba0.resize((mw, mh), Image.Resampling.LANCZOS))

    chunks_16: list[bytes] = []
    for m in mips:
        arr = np.asarray(m, dtype=np.uint16)
        a_op = arr[:, :, 3]
        if alpha_mode == 1:
            # bit15 = 0 (opaque), bit15 = 1 (transparent)
            t_bit = np.where(a_op >= 128, 0, 1).astype(np.uint16)
            vis = (t_bit == 0)
            r = np.where(vis, (arr[:, :, 0] >> 3) & 0x1F, 0).astype(np.uint16)
            g = np.where(vis, (arr[:, :, 1] >> 3) & 0x1F, 0).astype(np.uint16)
            b = np.where(vis, (arr[:, :, 2] >> 3) & 0x1F, 0).astype(np.uint16)
            v = (t_bit << 15) | (r << 10) | (g << 5) | b
        else:
            # ARGB4444: 0 = opaque, 15 = transparent
            t4 = np.clip(15 - np.rint(a_op.astype(np.float32) * 15.0 / 255.0), 0, 15).astype(np.uint16)
            vis = (t4 < 15)
            r = np.where(vis, (arr[:, :, 0] >> 4) & 0x0F, 0).astype(np.uint16)
            g = np.where(vis, (arr[:, :, 1] >> 4) & 0x0F, 0).astype(np.uint16)
            b = np.where(vis, (arr[:, :, 2] >> 4) & 0x0F, 0).astype(np.uint16)
            v = (t4 << 12) | (r << 8) | (g << 4) | b
        chunks_16.append(v.astype("<u2").tobytes())

    q_ref = mips[0].convert("RGB").quantize(colors=256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
    raw_pal = q_ref.getpalette()[:768]
    if len(raw_pal) < 768:
        raw_pal = raw_pal + [0] * (768 - len(raw_pal))
    pal_arr = np.zeros((256, 4), dtype=np.uint8)
    pal_arr[:, :3] = np.array(raw_pal, dtype=np.uint8).reshape((256, 3))
    pal_bytes = pal_arr.tobytes()

    chunks_8: list[bytes] = []
    for i, m in enumerate(mips):
        if i == 0:
            chunks_8.append(q_ref.tobytes())
        else:
            chunks_8.append(m.convert("RGB").quantize(palette=q_ref, dither=Image.Dither.NONE).tobytes())

    with open(path, "wb") as f:
        f.write(hdr + b"".join(chunks_16) + pal_bytes + b"".join(chunks_8))
