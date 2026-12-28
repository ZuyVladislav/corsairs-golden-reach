"""Генератор встроенных сюжетных видеороликов и чистого старта «Корсары II: Золотой Предел».

1. Создаёт 2 нативных Cinepak AVI ролика для Storm 1.0 / Sea Dogs 1.061 (MCI avivideo, 640x480, cvid + PCM 22050Hz mono):
   - RESOURCE/WORLDS/logo1.avi (~4.5 сек, ~1.5-2.5 МБ) — Титульная заставка «КОРСАРЫ II: ЗОЛОТОЙ ПРЕДЕЛ»
   - RESOURCE/WORLDS/logo2.avi (~24-28 сек, ~7-10 МБ) — Кинематографический пролог «Золотого Предела»
     с живой русской озвучкой Silero TTS v4_ru (диктор eugene), оркестровой музыкой, звуками бури,
     плавным Ken Burns и золотыми субтитрами.
   - Пост-нормализация заголовков RIFF/AVI под стандарт оригинального logo1.avi
     (avih.dwFlags=0x810, strh(auds).fccHandler=0x00000000, корректные maxBytesSec/sugBuf/quality).

2. Полностью вырезает старую 3D-катсцену 1-й части 2000 года (мать Николаса в Портсмуте,
   отец Малькольм, испанский плен, Джереми Виндэм):
   - Пересобирает RESOURCE/DESC/Intro.ani, Intro_new.ani, Hero_depart.ani (и копии в SOUNDS/DESC/)
     в валидную 2-кадровую пустую сцену Cinema.dll (0.06 сек -> мгновенный чистый переход в Порт-Аурелию,
     без вылетов и без загрузки Scene1..Scene12 / Hero_dep1..2).
   - Заглушает устаревшие голосовые файлы 1-й части SOUNDS/Intro/Text*.wav и SOUNDS/Depart/Jeremy*.wav, Nick*.wav.
   - Записывает авторские тексты RESOURCE/TEXTS/RUSSIAN/intro/newgame.txt и gameover.txt.
"""
from __future__ import annotations

import os
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
INTRO_ART_DIR = ROOT_DIR / "Assets" / "intro"
INTRO_GEMINI_DIR = ROOT_DIR / "Assets" / "intro_gemini"
SILERO_MODEL_PT = (
    Path.home()
    / ".cache"
    / "torch"
    / "hub"
    / "snakers4_silero-models_master"
    / "src"
    / "silero"
    / "model"
    / "v4_ru.pt"
)

_SILERO_MODEL = None


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    cands = (
        r"C:\Windows\Fonts\georgiaz.ttf" if bold else r"C:\Windows\Fonts\georgia.ttf",
        r"C:\Windows\Fonts\palab.ttf" if bold else r"C:\Windows\Fonts\pala.ttf",
        r"C:\Windows\Fonts\timesbd.ttf" if bold else r"C:\Windows\Fonts\times.ttf",
    )
    for p in cands:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _get_silero_model():
    global _SILERO_MODEL
    if _SILERO_MODEL is not None:
        return _SILERO_MODEL
    if not SILERO_MODEL_PT.is_file():
        return None
    try:
        import torch

        importer = torch.package.PackageImporter(str(SILERO_MODEL_PT))
        model = importer.load_pickle("tts_models", "model")
        model.to(torch.device("cpu"))
        _SILERO_MODEL = model
        return model
    except Exception:
        return None


def _synth_silero_narration(text_accented: str, out_wav: Path, *, speaker: str = "eugene", speed: float = 1.06) -> bool:
    """Синтезирует живую закадровую озвучку через локальный Silero v4_ru (48kHz -> 22050Hz mono PCM)."""
    model = _get_silero_model()
    if model is None:
        return False
    raw_wav = out_wav.with_suffix(".silero.wav")
    try:
        audio = model.apply_tts(
            text=text_accented,
            speaker=speaker,
            sample_rate=48000,
            put_accent=False,
            put_yo=False,
        )
        pcm = np.clip(audio.numpy() * 32767.0, -32768, 32767).astype(np.int16)
        with wave.open(str(raw_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(48000)
            wf.writeframes(pcm.tobytes())
        # Кинематографическая баритональная обработка + темп + чистый 22050 Гц моно PCM
        af = (
            f"asetrate=48000*0.97,aresample=48000,atempo={speed:.3f},"
            "highpass=f=85,lowpass=f=7600,"
            "equalizer=f=180:width_type=o:width=1.2:g=2.5,"
            "acompressor=threshold=-16dB:ratio=3:attack=8:release=120,"
            "loudnorm=I=-15:TP=-1.5:LRA=8"
        )
        r = subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(raw_wav),
                "-af", af,
                "-ar", "22050", "-ac", "1", "-c:a", "pcm_s16le",
                str(out_wav),
            ],
            capture_output=True,
        )
        return r.returncode == 0 and out_wav.is_file()
    finally:
        if raw_wav.is_file():
            raw_wav.unlink()


def _synth_sapi_fallback(text: str, out_wav: Path, rate: int = 1) -> bool:
    """Запасной синтез через Windows System.Speech, если локальный Silero недоступен."""
    raw_wav = out_wav.with_suffix(".raw.wav")
    clean = text.replace("+", "").replace("'", "''")
    ps = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$v = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'ru*' } | Select-Object -First 1; "
        "if ($v) { $s.SelectVoice($v.VoiceInfo.Name) }; "
        f"$s.Rate = {rate}; $s.Volume = 100; "
        f"$s.SetOutputToWaveFile('{raw_wav}'); "
        f"$s.Speak('{clean}'); "
        "$s.Dispose()"
    )
    res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True)
    if res.returncode != 0 or not raw_wav.is_file():
        return False
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(raw_wav),
        "-af", "highpass=f=110,lowpass=f=7200,acompressor=threshold=-16dB:ratio=3,volume=1.35",
        "-ar", "22050", "-ac", "1", "-c:a", "pcm_s16le",
        str(out_wav),
    ]
    r2 = subprocess.run(cmd, capture_output=True)
    if raw_wav.is_file():
        raw_wav.unlink()
    return r2.returncode == 0 and out_wav.is_file()


def _synth_russian_narration(text_accented: str, out_wav: Path) -> bool:
    if _synth_silero_narration(text_accented, out_wav, speaker="eugene", speed=1.06):
        return True
    return _synth_sapi_fallback(text_accented, out_wav, rate=1)


def _wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def _draw_wrapped_caption(im: Image.Image, title: str, lines: list[str], alpha: float) -> Image.Image:
    """Рисует полупрозрачную кинематографическую полосу субтитров в безопасной зоне 640x480
    (полностью видна и в окне 1600x900, и на Full HD 1920x1080 в borderless fullscreen!)."""
    if alpha <= 0.01:
        return im
    W, H = im.size
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov)

    # Смещаем полосу на 56px вверх (y=282..392 <= 400), чтобы на 1920x1080 (83.3% = 400px) обе строки не обрезались!
    y_top = H - 198
    band_h = 118
    for y in range(band_h):
        edge = min(1.0, y / 18.0, (band_h - 1 - y) / 18.0)
        a = int(192 * alpha * edge)
        dr.line([(0, y_top + y), (W, y_top + y)], fill=(8, 10, 14, a))
    a_gold = int(230 * alpha)
    line_y = y_top + 32
    dr.line([(44, line_y), (W - 44, line_y)], fill=(224, 182, 82, a_gold), width=2)

    f_title = _load_font(18, bold=True)
    f_body = _load_font(15, bold=False)

    if title:
        for ox, oy in ((-1, 1), (1, 1), (0, 2)):
            dr.text((W // 2 + ox, y_top + 18 + oy), title, font=f_title, fill=(0, 0, 0, a_gold), anchor="mm")
        dr.text((W // 2, y_top + 18), title, font=f_title, fill=(246, 206, 98, int(255 * alpha)), anchor="mm")

    y0 = line_y + 22
    for idx, ln in enumerate(lines):
        yy = y0 + idx * 23
        for ox, oy in ((-1, 1), (1, 1), (0, 2)):
            dr.text((W // 2 + ox, yy + oy), ln, font=f_body, fill=(0, 0, 0, int(240 * alpha)), anchor="mm")
        dr.text((W // 2, yy), ln, font=f_body, fill=(242, 238, 224, int(255 * alpha)), anchor="mm")

    return Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")


def _ken_burns_frame(
    src: Image.Image,
    progress: float,
    z0: float,
    z1: float,
    px0: float,
    px1: float,
    py0: float,
    py1: float,
    out_w: int = 640,
    out_h: int = 480,
) -> Image.Image:
    """Плавный кинематографический зум и панорамирование."""
    sw, sh = src.size
    t = progress * progress * (3.0 - 2.0 * progress)
    z = z0 + (z1 - z0) * t
    cw = sw / z
    ch = cw * (out_h / float(out_w))
    if ch > sh:
        ch = sh / z
        cw = ch * (out_w / float(out_h))
    cx = sw * (px0 + (px1 - px0) * t)
    cy = sh * (py0 + (py1 - py0) * t)
    x0 = max(0.0, min(sw - cw, cx - cw * 0.5))
    y0 = max(0.0, min(sh - ch, cy - ch * 0.5))
    return src.crop((x0, y0, x0 + cw, y0 + ch)).resize((out_w, out_h), Image.Resampling.BILINEAR)


def _remux_to_strict_avi10(avi_path: Path) -> None:
    """Пересобирает выход FFmpeg в 100% классический AVI 1.0 (has_odml=False, без LIST odml / JUNK 4120 / ISFT),
    байт-в-байт структуры оригинального Sea Dogs logo1.avi для максимальной совместимости с Windows MCI avivideo:
      - avih: dwFlags=0x810 (HASINDEX | ISINTERLEAVED), корректные dwMaxBytesPerSec и dwSuggestedBufferSize
      - vids strh: handler='cvid', dwQuality=10000; strf: 40-байт BITMAPINFOHEADER
      - auds strh: handler=0x00000000 (вместо FFmpeg 0x00000001); strf: 18-байт WAVEFORMATEX (cbSize=0)
      - LIST movi + idx1 (индексы относительно начала movi, без OpenDML!)
    """
    raw = avi_path.read_bytes()
    sz = len(raw)
    if sz < 256 or raw[:4] != b"RIFF" or raw[8:12] != b"AVI ":
        raise ValueError(f"Некорректный RIFF AVI файл: {avi_path}")

    avih_body = None
    v_strh = v_strf = a_strh = a_strf = None
    movi_payload = None
    idx1_body = None

    def parse_chunks(off: int, end: int) -> None:
        nonlocal avih_body, v_strh, v_strf, a_strh, a_strf, movi_payload, idx1_body
        cur_stream_type = None
        while off + 8 <= end:
            cid = raw[off : off + 4]
            csz = struct.unpack_from("<I", raw, off + 4)[0]
            body_start = off + 8
            body_end = min(end, body_start + csz)
            if cid in (b"RIFF", b"LIST"):
                sub = raw[body_start : body_start + 4]
                if sub in (b"AVI ", b"hdrl"):
                    parse_chunks(body_start + 4, body_end)
                elif sub == b"strl":
                    # Разбираем strl отдельно
                    so = body_start + 4
                    st_type = None
                    st_h = st_f = None
                    while so + 8 <= body_end:
                        scid = raw[so : so + 4]
                        scsz = struct.unpack_from("<I", raw, so + 4)[0]
                        sb = raw[so + 8 : min(body_end, so + 8 + scsz)]
                        if scid == b"strh" and len(sb) >= 56:
                            st_type = sb[0:4]
                            st_h = bytearray(sb[:56])
                        elif scid == b"strf":
                            st_f = bytearray(sb)
                        so += 8 + scsz + (scsz & 1)
                    if st_type == b"vids":
                        v_strh, v_strf = st_h, st_f
                    elif st_type == b"auds":
                        a_strh, a_strf = st_h, st_f
                elif sub == b"movi":
                    movi_payload = raw[body_start + 4 : body_end]
            elif cid == b"avih" and csz >= 56:
                avih_body = bytearray(raw[body_start : body_start + 56])
            elif cid == b"idx1":
                idx1_body = raw[body_start:body_end]
            step = 8 + csz + (csz & 1)
            if step <= 0:
                break
            off += step

    parse_chunks(0, sz)
    if not (avih_body and v_strh and v_strf and movi_payload and idx1_body):
        raise ValueError(f"Не удалось разобрать чанки AVI 1.0 в {avi_path}")

    # Вычисляем max chunk size и убеждаемся, что idx1 указывает смещения относительно movi
    max_chunk = 44100
    mo = 0
    mlen = len(movi_payload)
    while mo + 8 <= mlen:
        mcid = movi_payload[mo : mo + 4]
        mcsz = struct.unpack_from("<I", movi_payload, mo + 4)[0]
        if mcid in (b"00dc", b"00db", b"01wb") and mcsz > max_chunk:
            max_chunk = mcsz
        step = 8 + mcsz + (mcsz & 1)
        if step <= 0:
            break
        mo += step

    # Обновляем поля avih под оригинал
    us_per_frame = struct.unpack_from("<I", avih_body, 0)[0]
    total_frames = struct.unpack_from("<I", avih_body, 16)[0]
    dur_s = max(0.5, (us_per_frame * total_frames) / 1_000_000.0)
    est_sz = len(movi_payload) + len(idx1_body) + 1024
    struct.pack_into("<I", avih_body, 4, int((est_sz / dur_s) * 1.25))  # dwMaxBytesPerSec
    struct.pack_into("<I", avih_body, 12, 0x810)                        # dwFlags = HASINDEX | ISINTERLEAVED
    struct.pack_into("<I", avih_body, 24, 2 if a_strh else 1)           # dwStreams
    struct.pack_into("<I", avih_body, 28, max_chunk)                    # dwSuggestedBufferSize

    # Обновляем strh(vids) и strh(auds)
    struct.pack_into("<I", v_strh, 40, 10000)                           # dwQuality = 10000
    if a_strh and a_strf:
        a_strh[4:8] = b"\x00\x00\x00\x00"                               # fccHandler = 0 для PCM
        if len(a_strf) == 16:
            a_strf += b"\x00\x00"                                       # WAVEFORMATEX cbSize = 0 (18 байт как в оригинале)

    def mk_chunk(cid: bytes, payload: bytes) -> bytes:
        pad = b"\x00" if (len(payload) & 1) else b""
        return cid + struct.pack("<I", len(payload)) + payload + pad

    def mk_list(list_type: bytes, payload: bytes) -> bytes:
        return mk_chunk(b"LIST", list_type + payload)

    v_strl = mk_list(b"strl", mk_chunk(b"strh", bytes(v_strh)) + mk_chunk(b"strf", bytes(v_strf)))
    streams_blob = v_strl
    if a_strh and a_strf:
        a_strl = mk_list(b"strl", mk_chunk(b"strh", bytes(a_strh)) + mk_chunk(b"strf", bytes(a_strf)))
        streams_blob += a_strl

    hdrl = mk_list(b"hdrl", mk_chunk(b"avih", bytes(avih_body)) + streams_blob)
    # Выравнивание LIST movi на границу 2048 байт (как в оригинальных Sea Dogs logo1.avi / logo2.avi!)
    pre_movi_len = 12 + len(hdrl)
    pad_target = 2048
    junk_total = (pad_target - ((pre_movi_len + 12) % pad_target)) % pad_target
    if junk_total >= 8:
        junk = mk_chunk(b"JUNK", b"\x00" * (junk_total - 8))
    else:
        junk = b""

    movi = mk_list(b"movi", movi_payload)
    idx1 = mk_chunk(b"idx1", idx1_body)

    # Проверяем формат смещений в idx1: если они были абсолютными (указывали на старый movi), переводим в относительные от movi!
    if len(idx1_body) >= 16:
        first_off = struct.unpack_from("<I", idx1_body, 8)[0]
        if first_off > 16:
            old_movi_data_pos = raw.find(b"movi")
            if old_movi_data_pos > 0 and first_off >= old_movi_data_pos:
                fixed_idx = bytearray(idx1_body)
                for io in range(0, len(fixed_idx) - 15, 16):
                    o_val = struct.unpack_from("<I", fixed_idx, io + 8)[0]
                    struct.pack_into("<I", fixed_idx, io + 8, o_val - old_movi_data_pos)
                idx1 = mk_chunk(b"idx1", bytes(fixed_idx))

    avi_body = b"AVI " + hdrl + junk + movi + idx1
    out = b"RIFF" + struct.pack("<I", len(avi_body)) + avi_body
    avi_path.write_bytes(out)


def _encode_cinepak_avi(
    frames_iter,
    fps: int,
    audio_wav: Path,
    out_avi: Path,
    *,
    qscale: int = 24,
    strips: int = 2,
) -> None:
    """Кодирует RGB24 поток + WAV в 100% нативный AVI 1.0 Cinepak (640x480, cvid + pcm_s16le 22050Hz mono, без OpenDML)."""
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "640x480", "-r", str(fps), "-i", "pipe:0",
        "-i", str(audio_wav),
        "-c:v", "cinepak",
        "-q:v", str(qscale),
        "-g", str(fps * 3),
        "-max_extra_cb_iterations", "0",
        "-min_strips", str(strips),
        "-max_strips", str(strips),
        "-strip_number_adaptivity", "0",
        "-c:a", "pcm_s16le", "-ar", "22050", "-ac", "1",
        "-write_channel_mask", "0",
        "-shortest",
        str(out_avi),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    for frame_im in frames_iter:
        proc.stdin.write(frame_im.convert("RGB").tobytes())
    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg cinepak failed with rc={rc} for {out_avi}")
    _remux_to_strict_avi10(out_avi)


def _make_silence_wav(dur: float, out_wav: Path, sr: int = 22050) -> None:
    n_samples = max(1, int(round(dur * sr)))
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(b"\x00\x00" * n_samples)


def _build_logo1_title_avi(base_game: Path, out_avi: Path, tmp: Path, *, silent_audio: bool = False) -> None:
    """logo1.avi (3.8 сек, 24 fps, ~1.8 МБ): яркая нативная титульная заставка «КОРСАРЫ II: ЗОЛОТОЙ ПРЕДЕЛ»."""
    fps = 24
    dur = 3.8
    n_frames = int(round(fps * dur))
    bg_src = Image.open(ROOT_DIR / "Assets" / "art-golden-reach-menu.jpg").convert("RGB")
    f_big = _load_font(54, bold=True)
    f_sub = _load_font(26, bold=True)
    f_tag = _load_font(17, bold=False)

    mus_src = base_game / "RESOURCE" / "SOUNDS" / "Intro" / "Mus.wav"
    aud_wav = tmp / "logo1_aud.wav"
    if silent_audio:
        _make_silence_wav(dur, aud_wav)
    elif mus_src.is_file():
        subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(mus_src), "-t", str(dur),
                "-af", f"afade=t=in:d=0.25,afade=t=out:st={dur - 0.6:.2f}:d=0.6,loudnorm=I=-16:TP=-2.0:LRA=8",
                "-ar", "22050", "-ac", "1", "-c:a", "pcm_s16le", str(aud_wav),
            ],
            check=True,
        )
    else:
        _make_silence_wav(dur, aud_wav)

    def gen():
        for i in range(n_frames):
            t = i / float(max(1, n_frames - 1))
            # Быстрый fade-in (0.20 сек = 5 кадров), без чёрной паузы в начале!
            fade = min(1.0, (i + 1) / 5.0, (n_frames - i) / 10.0)
            im = _ken_burns_frame(bg_src, t, 1.02, 1.08, 0.5, 0.5, 0.5, 0.48)
            arr = (np.asarray(im, dtype=np.float32) * (0.60 * fade)).astype(np.uint8)
            im = Image.fromarray(arr, "RGB")
            if fade > 0.05:
                ov = Image.new("RGBA", (640, 480), (0, 0, 0, 0))
                dr = ImageDraw.Draw(ov)
                a = int(255 * fade)
                dr.rectangle([14, 14, 626, 466], outline=(212, 172, 74, int(205 * fade)), width=2)
                for ox, oy in ((-2, 2), (2, 2), (0, 3)):
                    dr.text((320 + ox, 195 + oy), "КОРСАРЫ II", font=f_big, fill=(0, 0, 0, a), anchor="mm")
                dr.text((320, 195), "КОРСАРЫ II", font=f_big, fill=(248, 210, 98, a), anchor="mm")
                dr.line([(160, 238), (480, 238)], fill=(232, 188, 78, a), width=2)
                for ox, oy in ((-1, 1), (1, 1)):
                    dr.text((320 + ox, 268 + oy), "ЗОЛОТОЙ ПРЕДЕЛ", font=f_sub, fill=(0, 0, 0, a), anchor="mm")
                dr.text((320, 268), "ЗОЛОТОЙ ПРЕДЕЛ", font=f_sub, fill=(238, 232, 210, a), anchor="mm")
                dr.text(
                    (320, 326),
                    "Продолжение легенды Николаса Шарпа",
                    font=f_tag,
                    fill=(220, 210, 186, int(238 * fade)),
                    anchor="mm",
                )
                im = Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")
            yield im

    _encode_cinepak_avi(gen(), fps, aud_wav, out_avi, qscale=26, strips=2)


def _build_logo2_story_avi(base_game: Path, out_avi: Path, tmp: Path, *, silent_audio: bool = False) -> None:
    """logo2.avi (~15-17 сек, 18 fps, ~6-8 МБ): динамичный сюжетный пролог «Золотого Предела» в AVI 1.0."""
    fps = 18
    scenes = [
        (
            INTRO_ART_DIR / "scene1_aftermath.jpg",
            "ЗА КРАЕМ СТАРЫХ КАРТ",
            [
                "Древняя Астролябия повела капитана Шарпа",
                "за край известных карт, к Западному Разлому.",
            ],
            "Др+евняя Астрол+ябия повел+а капит+ана Ш+арпа за кр+ай к+арт, к З+ападному Разл+ому.",
            (1.02, 1.10, 0.48, 0.53, 0.48, 0.51),
        ),
        (
            INTRO_ART_DIR / "scene2_storm.jpg",
            "БУРЯ ЗАПАДНОГО РАЗЛОМА",
            [
                "Изумрудный шторм разметал эскадру.",
                "Сквозь стену молний прорвался лишь шлюп 'Златокрыл'.",
            ],
            "Изумр+удный шт+орм размет+ал эск+адру. Прорв+ался л+ишь шл+юп Златокр+ыл.",
            (1.10, 1.02, 0.54, 0.47, 0.51, 0.47),
        ),
        (
            INTRO_ART_DIR / "scene3_archipelago.jpg",
            "НОВЫЙ ОКЕАН: ЗОЛОТОЙ ПРЕДЕЛ",
            [
                "Двадцать шесть островов и четыре новые державы:",
                "Синдикат, Лига Маяков, Железная Армада и Братство Туманов.",
            ],
            "Откр+ылся Золот+ой Пред+ел: чет+ыре н+овые держ+авы в борьб+е за Гр+от Первооткрыв+ателей.",
            (1.02, 1.10, 0.47, 0.53, 0.50, 0.47),
        ),
        (
            INTRO_ART_DIR / "scene4_arrival.jpg",
            "КОРСАРЫ II: ЗОЛОТОЙ ПРЕДЕЛ",
            [
                "Течение выносит 'Златокрыл' к причалам Порт-Аурелии.",
                "Собери три Кольца Астролябии и реши судьбу Предела!",
            ],
            "Златокр+ыл приб+ило к П+орт-Аур+елии. Собери тр+и Кольц+а и реш+и судьб+у Пред+ела!",
            (1.02, 1.10, 0.50, 0.50, 0.53, 0.47),
        ),
    ]

    scene_durs: list[float] = []
    voice_wavs: list[Path | None] = []
    for idx, (_, _, _, narration, _) in enumerate(scenes):
        vw = tmp / f"voice_{idx}.wav"
        ok = _synth_silero_narration(narration, vw, speaker="eugene", speed=1.12)
        if not ok:
            ok = _synth_sapi_fallback(narration, vw, rate=2)
        if ok:
            dur = max(3.6, min(4.6, _wav_duration(vw) + 0.55))
        else:
            dur = 4.0
            vw = None
        scene_durs.append(dur)
        voice_wavs.append(vw)

    total_dur = sum(scene_durs)
    total_frames = int(round(total_dur * fps))

    sr = 22050
    total_samples = int(round(total_dur * sr))
    voice_mix = np.zeros(total_samples, dtype=np.float32)
    cur_s = 0
    for dur, vw in zip(scene_durs, voice_wavs):
        if vw and vw.is_file():
            with wave.open(str(vw), "rb") as wf:
                pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
            start = cur_s + int(0.22 * sr)
            end = min(total_samples, start + len(pcm))
            if end > start:
                voice_mix[start:end] += pcm[: end - start] * 0.96
        cur_s += int(round(dur * sr))

    voice_full = tmp / "voice_full.wav"
    with wave.open(str(voice_full), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(np.clip(voice_mix * 32767.0, -32768, 32767).astype(np.int16).tobytes())

    mus1 = base_game / "RESOURCE" / "SOUNDS" / "Intro" / "Mus1.wav"
    sea_fx = base_game / "RESOURCE" / "SOUNDS" / "Intro" / "More.wav"
    final_aud = tmp / "logo2_aud.wav"

    if silent_audio:
        _make_silence_wav(total_dur, final_aud)
    elif mus1.is_file() and sea_fx.is_file():
        subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(voice_full),
                "-stream_loop", "-1", "-i", str(mus1),
                "-stream_loop", "-1", "-i", str(sea_fx),
                "-filter_complex",
                f"[1:a]atrim=0:{total_dur:.2f},volume=0.32,afade=t=in:d=0.35,afade=t=out:st={total_dur - 0.9:.2f}:d=0.9[m];"
                f"[2:a]atrim=0:{total_dur:.2f},volume=0.16,afade=t=in:d=0.35,afade=t=out:st={total_dur - 0.9:.2f}:d=0.9[s];"
                f"[0:a][m][s]amix=inputs=3:duration=first:dropout_transition=2:normalize=0,alimiter=limit=0.92:level=false[out]",
                "-map", "[out]", "-ar", "22050", "-ac", "1", "-c:a", "pcm_s16le",
                str(final_aud),
            ],
            check=True,
        )
    else:
        final_aud = voice_full

    loaded = [Image.open(p).convert("RGB") for p, _, _, _, _ in scenes]
    fade_f = 9  # 0.5s плавный кроссфейд

    bounds = []
    acc = 0
    for idx, dur in enumerate(scene_durs):
        nf = int(round(dur * fps)) if idx < len(scene_durs) - 1 else (total_frames - acc)
        bounds.append((acc, acc + nf))
        acc += nf

    def gen():
        for fi in range(total_frames):
            si = 0
            for idx, (a, b) in enumerate(bounds):
                if a <= fi < b:
                    si = idx
                    break
            a, b = bounds[si]
            local_t = (fi - a) / float(max(1, b - a - 1))
            _, title, lines, _, kb = scenes[si]
            im = _ken_burns_frame(loaded[si], local_t, *kb)

            if si > 0 and (fi - a) < fade_f:
                w = (fi - a) / float(fade_f)
                _, _, _, _, prev_kb = scenes[si - 1]
                prev_im = _ken_burns_frame(loaded[si - 1], 1.0, *prev_kb)
                im = Image.blend(prev_im, im, w)

            cap_alpha = min(1.0, (fi - a + 2) / 6.0, (b - fi) / 6.0)
            im = _draw_wrapped_caption(im, title, lines, cap_alpha)

            # Быстрый fade-in (0.22 сек = 4 кадра), сразу видна яркая картинка!
            g_fade = min(1.0, (fi + 1) / 4.0, (total_frames - fi) / 12.0)
            if g_fade < 0.999:
                arr = (np.asarray(im, dtype=np.float32) * g_fade).astype(np.uint8)
                im = Image.fromarray(arr, "RGB")
            yield im

    _encode_cinepak_avi(gen(), fps, final_aud, out_avi, qscale=26, strips=2)


def _build_instant_clean_ani() -> bytes:
    """Собирает 100% валидный 84-байтный бинарный .ani для Cinema.dll (Storm 1.0):
    одиночная сцена (mode/nframes = 2 > 0) без 3D-моделей, без матери и без старых звуков.
    Cinema.dll создаёт валидный объект Scene[0], проигрывает 2 пустых кадра (~0.06 сек),
    штатно выставляет [Scene0+0xac] = 1 и мгновенно передаёт управление в Порт-Аурелию!
    """
    hdr = struct.pack("<4I", 16, 1, 28, 2)  # version=16, cmd_count=1, end_cmds=28, nframes=2
    cmd0 = struct.pack("<3I", 2, 0, 0)      # cmd type=2 (init no-op), ts=0, len=0
    cam_frame = struct.pack("<7f", 4.264, 1.241, 2.235, -0.141, 4.213, 0.0, 0.0)
    return hdr + cmd0 + cam_frame * 2


def _remove_part1_mother_intro(target_game: Path) -> dict:
    """Полностью удаляет старую 3D-катсцену 1-й части (мать Николаса в Портсмуте, Джереми Виндэм)
    и обновляет тексты старта (intro/newgame.txt, intro/gameover.txt)."""
    clean_ani = _build_instant_clean_ani()
    ani_targets = [
        target_game / "RESOURCE" / "DESC" / "Intro.ani",
        target_game / "RESOURCE" / "DESC" / "Intro_new.ani",
        target_game / "RESOURCE" / "SOUNDS" / "DESC" / "Intro.ani",
        target_game / "RESOURCE" / "DESC" / "Hero_depart.ani",
        target_game / "RESOURCE" / "SOUNDS" / "DESC" / "Hero_depart.ani",
    ]
    ani_written = 0
    for p in ani_targets:
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists():
            try:
                os.chmod(p, 0o666)
            except OSError:
                pass
        p.write_bytes(clean_ani)
        ani_written += 1

    # Заглушаем старые речевые реплики 1-й части (мать, отец Малькольм, Джереми)
    silenced = 0
    voice_globs = [
        (target_game / "RESOURCE" / "SOUNDS" / "Intro", "Text*.wav"),
        (target_game / "RESOURCE" / "SOUNDS" / "Depart", "Jeremy*.wav"),
        (target_game / "RESOURCE" / "SOUNDS" / "Depart", "Nick*.wav"),
    ]
    for folder, pat in voice_globs:
        if not folder.is_dir():
            continue
        for p in folder.glob(pat):
            try:
                os.chmod(p, 0o666)
            except OSError:
                pass
            with wave.open(str(p), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(22050)
                wf.writeframes(b"\x00\x00" * 2205)  # 0.1 сек тишины
            silenced += 1

    # Авторские тексты вступления для RESOURCE/WORLDS/introduction.idf (0 слов 1-й части, CP1251, без ё/«»/—)
    intro_txt_dir = target_game / "RESOURCE" / "TEXTS" / "RUSSIAN" / "intro"
    intro_txt_dir.mkdir(parents=True, exist_ok=True)
    newgame_txt = (
        "КОРСАРЫ II: ЗОЛОТОЙ ПРЕДЕЛ\r\n\r\n"
        "Минули годы после побед в Старом Архипелаге.\r\n"
        "Древняя бронзовая Астролябия повела капитана Николаса Шарпа за край карт,\r\n"
        "прямо в бурю Западного Разлома.\r\n\r\n"
        "Изумрудный шторм разметал эскадру, но верный шлюп 'Златокрыл'\r\n"
        "прорвался сквозь стену молний в неведомый океан -- Золотой Предел.\r\n\r\n"
        "Двадцать шесть островов и четыре новые морские державы:\r\n"
        "Золотой Синдикат, Лига Маяков, Железная Армада и Братство Туманов.\r\n"
        "Течение выносит 'Златокрыл' к причалам Порт-Аурелии.\r\n"
        "Собери три Кольца Астролябии и определи судьбу нового океана!\r\n"
    )
    gameover_txt = (
        "ПУТЬ ОБОРВАЛСЯ В ЗОЛОТОМ ПРЕДЕЛЕ\r\n\r\n"
        "Волны нового океана сомкнулись над палубой твоего корабля.\r\n"
        "Тайна Грота Первооткрывателей и трех Колец Астролябии\r\n"
        "остается нераскрытой...\r\n\r\n"
        "Загрузи сохранение или начни новую экспедицию!\r\n"
    )
    (intro_txt_dir / "newgame.txt").write_bytes(newgame_txt.encode("cp1251"))
    (intro_txt_dir / "gameover.txt").write_bytes(gameover_txt.encode("cp1251"))

    return {"ani_replaced": ani_written, "silenced_part1_voices": silenced}


def _extract_mp4_frames(mp4_path: Path, fps: int, out_w: int = 640, out_h: int = 480) -> list[Image.Image]:
    """Декодирует MP4 в список RGB-кадров 640x480 (заполнение кадра с центр-кропом без искажений)."""
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error",
        "-i", str(mp4_path),
        "-vf", f"fps={fps},scale={out_w}:{out_h}:force_original_aspect_ratio=increase,crop={out_w}:{out_h}",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1",
    ]
    res = subprocess.run(cmd, capture_output=True, check=True)
    raw = res.stdout
    frame_bytes = out_w * out_h * 3
    n = len(raw) // frame_bytes
    return [
        Image.frombytes("RGB", (out_w, out_h), raw[i * frame_bytes : (i + 1) * frame_bytes])
        for i in range(n)
    ]


def _build_logo1_from_gemini(mp4_path: Path, out_avi: Path, tmp: Path, *, silent_audio: bool = False) -> None:
    """logo1.avi (~5.5-6.0 сек, 20 fps, <=4.2 МБ): видеоклип астролябии над океаном + золотые русские титры."""
    fps = 20
    frames = _extract_mp4_frames(mp4_path, fps)
    if not frames:
        raise RuntimeError(f"Не удалось извлечь кадры из {mp4_path}")
    n_frames = len(frames)
    dur = n_frames / float(fps)

    aud_wav = tmp / "logo1_gemini_aud.wav"
    if silent_audio:
        _make_silence_wav(dur, aud_wav)
    else:
        subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(mp4_path), "-t", f"{dur:.3f}",
                "-af", f"afade=t=in:d=0.25,afade=t=out:st={max(0.1, dur - 0.6):.2f}:d=0.6,loudnorm=I=-16:TP=-2.0:LRA=8",
                "-ar", "22050", "-ac", "1", "-c:a", "pcm_s16le", str(aud_wav),
            ],
            check=True,
        )

    f_big = _load_font(52, bold=True)
    f_sub = _load_font(25, bold=True)
    f_tag = _load_font(16, bold=False)

    rendered: list[Image.Image] = []
    for i, base_im in enumerate(frames):
        t_s = i / float(fps)
        # Плавный fade-in/out видео
        v_fade = min(1.0, (i + 1) / 5.0, (n_frames - i) / 10.0)
        # Заголовок появляется с 0.4с и мягко гаснет за 0.5с до конца, не закрывая астролябию целиком
        txt_a = 0.0
        if t_s >= 0.35:
            txt_a = min(1.0, (t_s - 0.35) / 0.55, max(0.0, (dur - 0.45 - t_s) / 0.50))
        im = base_im
        if v_fade < 0.999:
            arr = (np.asarray(im, dtype=np.float32) * v_fade).astype(np.uint8)
            im = Image.fromarray(arr, "RGB")
        if txt_a > 0.02:
            ov = Image.new("RGBA", (640, 480), (0, 0, 0, 0))
            dr = ImageDraw.Draw(ov)
            # Полоса титров в безопасной зоне (y=266..374 <= 400): полностью видна и в 1600x900, и на Full HD 1920x1080!
            y_band = 252
            band_h = 136
            for y in range(band_h):
                edge = min(1.0, y / 22.0, (band_h - 1 - y) / 22.0)
                ba = int(172 * txt_a * edge)
                dr.line([(0, y_band + y), (640, y_band + y)], fill=(6, 9, 14, ba))
            a = int(255 * txt_a)
            dr.rectangle([14, 14, 626, 466], outline=(218, 176, 76, int(190 * txt_a)), width=2)
            for ox, oy in ((-2, 2), (2, 2), (0, 3)):
                dr.text((320 + ox, 286 + oy), "КОРСАРЫ II", font=f_big, fill=(0, 0, 0, a), anchor="mm")
            dr.text((320, 286), "КОРСАРЫ II", font=f_big, fill=(250, 212, 102, a), anchor="mm")
            dr.line([(168, 318), (472, 318)], fill=(232, 188, 78, a), width=2)
            for ox, oy in ((-1, 1), (1, 1)):
                dr.text((320 + ox, 340 + oy), "ЗОЛОТОЙ ПРЕДЕЛ", font=f_sub, fill=(0, 0, 0, a), anchor="mm")
            dr.text((320, 340), "ЗОЛОТОЙ ПРЕДЕЛ", font=f_sub, fill=(242, 236, 214, a), anchor="mm")
            dr.text(
                (320, 368),
                "Продолжение легенды Николаса Шарпа",
                font=f_tag,
                fill=(220, 210, 186, int(235 * txt_a)),
                anchor="mm",
            )
            im = Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")
        rendered.append(im)

    for qs in (26, 32, 38):
        _encode_cinepak_avi(rendered, fps, aud_wav, out_avi, qscale=qs, strips=2)
        if out_avi.stat().st_size <= 4_300_000:
            break


def _build_logo2_from_gemini(
    part1_mp4: Path,
    part2_mp4: Path,
    out_avi: Path,
    tmp: Path,
    *,
    silent_audio: bool = False,
) -> None:
    """logo2.avi (~19-20 сек, 16 fps, <=12.0 МБ): кинематографический пролог из 2 сцен Gemini + русская озвучка Silero."""
    fps = 16
    f1 = _extract_mp4_frames(part1_mp4, fps)
    f2 = _extract_mp4_frames(part2_mp4, fps)
    if not f1 or not f2:
        raise RuntimeError("Не удалось извлечь кадры из видеопролога Gemini")

    xfade_f = int(round(0.8 * fps))  # 0.8s кроссфейд между 1 и 2 клипом
    xfade_f = min(xfade_f, len(f1) // 3, len(f2) // 3)

    merged: list[Image.Image] = []
    merged.extend(f1[:-xfade_f])
    for k in range(xfade_f):
        w = (k + 1) / float(xfade_f + 1)
        merged.append(Image.blend(f1[len(f1) - xfade_f + k], f2[k], w))
    merged.extend(f2[xfade_f:])

    total_frames = len(merged)
    total_dur = total_frames / float(fps)
    dur1 = len(f1) / float(fps)
    xfade_s = xfade_f / float(fps)

    # 4 синхронизированные главы пролога (по времени кадров двух клипов)
    chapters = [
        (
            0.35, 5.25,
            "БУРЯ ЗАПАДНОГО РАЗЛОМА",
            [
                "Изумрудный шторм разметал эскадру за краем старых карт.",
                "Сквозь стену молний прорвался лишь верный шлюп 'Златокрыл'.",
            ],
            "Изумр+удный шт+орм размет+ал эск+адру за кр+аем ст+арых к+арт. Скв+озь ст+ену м+олний прорв+ался лишь шл+юп Златокр+ыл.",
        ),
        (
            5.45, 10.15,
            "НОВЫЙ ОКЕАН: ЗОЛОТОЙ ПРЕДЕЛ",
            [
                "За стеной бури открылся неведомый океан -- Золотой Предел.",
                "Двадцать шесть островов и огни Порт-Аурелии на горизонте.",
            ],
            "За стен+ой б+ури откр+ылся нев+едомый оке+ан -- Золот+ой Пред+ел, и огн+и П+орт-Аур+елии на гориз+онте.",
        ),
        (
            10.45, 15.10,
            "ЧЕТЫРЕ ДЕРЖАВЫ И ТАЙНА ГРОТА",
            [
                "Синдикат, Лига Маяков, Железная Армада и Братство Туманов",
                "ведут тайную войну за путь в Грот Первооткрывателей.",
            ],
            "Синдик+ат, Л+ига Маяк+ов, Жел+езная Арм+ада и Бр+атство Тум+анов вед+ут войн+у за Гр+от Первооткрыв+ателей.",
        ),
        (
            15.35, max(16.5, total_dur - 0.35),
            "СУДЬБА ПРЕДЕЛА В ТВОИХ РУКАХ",
            [
                "Собери три Золотых Кольца древней Астролябии,",
                "сокруши врагов и определи будущее Золотого Предела!",
            ],
            "Собер+и три Золот+ых Кольц+а Астрол+ябии и определ+и судьб+у Золот+ого Пред+ела!",
        ),
    ]

    sr = 22050
    total_samples = int(round(total_dur * sr))
    final_aud = tmp / "logo2_gemini_aud.wav"

    if silent_audio:
        _make_silence_wav(total_dur, final_aud)
    else:
        voice_mix = np.zeros(total_samples, dtype=np.float32)
        for idx, (t0, t1, _, _, narration) in enumerate(chapters):
            vw = tmp / f"gvoice_{idx}.wav"
            ok = _synth_silero_narration(narration, vw, speaker="eugene", speed=1.10)
            if not ok:
                ok = _synth_sapi_fallback(narration, vw, rate=2)
            if ok and vw.is_file():
                with wave.open(str(vw), "rb") as wf:
                    pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
                start = int(round((t0 + 0.12) * sr))
                max_len = int(round(max(1.0, (t1 - t0)) * sr))
                chunk = pcm[:max_len]
                end = min(total_samples, start + len(chunk))
                if end > start:
                    voice_mix[start:end] += chunk[: end - start] * 0.98

        voice_full = tmp / "gvoice_full.wav"
        with wave.open(str(voice_full), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(np.clip(voice_mix * 32767.0, -32768, 32767).astype(np.int16).tobytes())

        # Извлекаем и склеиваем оркестровые саундтреки из обоих клипов Gemini с кроссфейдом и ducking под диктора
        subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(voice_full),
                "-i", str(part1_mp4),
                "-i", str(part2_mp4),
                "-filter_complex",
                f"[1:a]atrim=0:{dur1:.3f},asetpts=PTS-STARTPTS[a1];"
                f"[2:a]asetpts=PTS-STARTPTS[a2];"
                f"[a1][a2]acrossfade=d={xfade_s:.2f}:c1=tri:c2=tri,atrim=0:{total_dur:.3f},"
                f"volume=0.38,afade=t=in:d=0.35,afade=t=out:st={max(0.2, total_dur - 0.9):.2f}:d=0.9[bg];"
                f"[0:a][bg]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
                f"alimiter=limit=0.92:level=false[out]",
                "-map", "[out]", "-ar", "22050", "-ac", "1", "-c:a", "pcm_s16le",
                str(final_aud),
            ],
            check=True,
        )

    rendered: list[Image.Image] = []
    for fi, base_im in enumerate(merged):
        t_s = fi / float(fps)
        im = base_im
        for t0, t1, title, lines, _ in chapters:
            if t0 <= t_s <= t1:
                cap_a = min(1.0, (t_s - t0) / 0.35, (t1 - t_s) / 0.35)
                im = _draw_wrapped_caption(im, title, lines, cap_a)
                break
        g_fade = min(1.0, (fi + 1) / 4.0, (total_frames - fi) / 10.0)
        if g_fade < 0.999:
            arr = (np.asarray(im, dtype=np.float32) * g_fade).astype(np.uint8)
            im = Image.fromarray(arr, "RGB")
        rendered.append(im)

    for qs in (26, 32, 38, 44):
        _encode_cinepak_avi(rendered, fps, final_aud, out_avi, qscale=qs, strips=2)
        if out_avi.stat().st_size <= 12_000_000:
            break


def build_intro_videos(base_game: str | Path, target_game: str | Path, *, silent_audio: bool = False) -> dict:
    base = Path(base_game).resolve()
    tgt = Path(target_game).resolve()
    wdir = tgt / "RESOURCE" / "WORLDS"
    wdir.mkdir(parents=True, exist_ok=True)
    g1 = INTRO_GEMINI_DIR / "logo1_raw.mp4"
    g2a = INTRO_GEMINI_DIR / "logo2_part1_raw.mp4"
    g2b = INTRO_GEMINI_DIR / "logo2_part2_raw.mp4"
    use_gemini = g1.is_file() and g2a.is_file() and g2b.is_file()
    with tempfile.TemporaryDirectory(prefix="gr_intro_") as td:
        tmp = Path(td)
        l1 = wdir / "logo1.avi"
        l2 = wdir / "logo2.avi"
        if use_gemini:
            _build_logo1_from_gemini(g1, l1, tmp, silent_audio=silent_audio)
            _build_logo2_from_gemini(g2a, g2b, l2, tmp, silent_audio=silent_audio)
        else:
            _build_logo1_title_avi(base, l1, tmp, silent_audio=silent_audio)
            _build_logo2_story_avi(base, l2, tmp, silent_audio=silent_audio)
    intro_fix = _remove_part1_mother_intro(tgt)
    return {
        "source": "gemini_mp4" if use_gemini else "ken_burns_jpg",
        "logo1_bytes": l1.stat().st_size,
        "logo2_bytes": l2.stat().st_size,
        "silent_audio": silent_audio,
        **intro_fix,
    }


if __name__ == "__main__":
    pos_args = [a for a in sys.argv[1:] if not a.startswith("--")]
    silent = "--silent-audio" in sys.argv[1:]
    base = pos_args[0] if len(pos_args) > 0 else str(Path(__file__).resolve().parent.parent.parent / "Game")
    target = pos_args[1] if len(pos_args) > 1 else str(Path(__file__).resolve().parent.parent / "Game")
    res = build_intro_videos(base, target, silent_audio=silent)
    print(f"[INTRO-AVI] Built native AVI 1.0 Cinepak sequel intro videos & clean New Game start! {res}")
