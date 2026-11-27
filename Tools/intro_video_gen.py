"""Генератор встроенных сюжетных видеороликов «Корсары II: Золотой Предел» (нативный Cinepak AVI).

Создаёт 2 встроенных ролика движка Sea Dogs 1.061 (640x480, 24 fps, codec=cinepak/cvid, PCM 22050Hz):
  1. RESOURCE/WORLDS/logo1.avi (5.5 сек) — Титульная заставка «КОРСАРЫ II: ЗОЛОТОЙ ПРЕДЕЛ»
  2. RESOURCE/WORLDS/logo2.avi (34 сек)  — Кинематографический пролог с русской озвучкой,
     нативной оркестровой музыкой, звуками бури, плавным Ken Burns и золотыми субтитрами:
     что случилось после 1-й части и как началась 2-я часть в Золотом Пределе!

Также заменяет устаревшие речевые реплики старой 1-й части (RESOURCE/SOUNDS/Intro/Text*.wav)
на тишину, чтобы при нажатии «Новая Игра» не звучал старый рассказ 2000 года.
"""
from __future__ import annotations

import math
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


def _synth_russian_narration(text: str, out_wav: Path, rate: int = -1) -> bool:
    """Синтезирует русскую закадровую озвучку через встроенный Windows System.Speech (Irina)
    и обогащает её в ffmpeg тёплым кинематографическим тембром."""
    raw_wav = out_wav.with_suffix(".raw.wav")
    ps_text = text.replace("'", "''")
    ps = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$v = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'ru*' } | Select-Object -First 1; "
        "if ($v) { $s.SelectVoice($v.VoiceInfo.Name) }; "
        f"$s.Rate = {rate}; $s.Volume = 100; "
        f"$s.SetOutputToWaveFile('{raw_wav}'); "
        f"$s.Speak('{ps_text}'); "
        "$s.Dispose()"
    )
    res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True)
    if res.returncode != 0 or not raw_wav.is_file():
        return False
    # Лёгкая кино-обработка голоса: тёплый эквалайзер, чистый 22050 Гц моно PCM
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


def _wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def _draw_wrapped_caption(im: Image.Image, title: str, lines: list[str], alpha: float) -> Image.Image:
    """Рисует полупрозрачную кинематографическую полосу субтитров и заголовок главы внизу кадра 640x480."""
    if alpha <= 0.01:
        return im
    W, H = im.size
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov)

    # Мягкий градиент снизу под субтитры
    band_h = 128
    for y in range(band_h):
        a = int(205 * alpha * ((y / float(band_h)) ** 0.75))
        dr.line([(0, H - band_h + y), (W, H - band_h + y)], fill=(8, 10, 14, a))
    # Тонкая золотая разделительная линия
    a_gold = int(225 * alpha)
    dr.line([(56, H - 104), (W - 56, H - 104)], fill=(224, 182, 82, a_gold), width=2)

    f_title = _load_font(19, bold=True)
    f_body = _load_font(16, bold=False)

    if title:
        for ox, oy in ((-1, 1), (1, 1), (0, 2)):
            dr.text((W // 2 + ox, H - 116 + oy), title, font=f_title, fill=(0, 0, 0, a_gold), anchor="mm")
        dr.text((W // 2, H - 116), title, font=f_title, fill=(246, 206, 98, int(255 * alpha)), anchor="mm")

    y0 = H - 82
    for idx, ln in enumerate(lines):
        yy = y0 + idx * 24
        for ox, oy in ((-1, 1), (1, 1), (0, 2)):
            dr.text((W // 2 + ox, yy + oy), ln, font=f_body, fill=(0, 0, 0, int(240 * alpha)), anchor="mm")
        dr.text((W // 2, yy), ln, font=f_body, fill=(242, 238, 224, int(255 * alpha)), anchor="mm")

    return Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")


def _ken_burns_frame(src: Image.Image, progress: float, z0: float, z1: float, px0: float, px1: float, py0: float, py1: float, out_w=640, out_h=480) -> Image.Image:
    """Плавный кинематографический зум и панорамирование без рывков."""
    sw, sh = src.size
    # Плавная S-кривая (smoothstep)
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


def _encode_cinepak_avi(frames_iter, total_frames: int, fps: int, audio_wav: Path, out_avi: Path) -> None:
    """Кодирует поток RGB24 кадров + WAV в 100% нативный Sea Dogs Cinepak AVI (640x480, cvid + pcm_s16le)."""
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "640x480", "-r", str(fps), "-i", "pipe:0",
        "-i", str(audio_wav),
        "-c:v", "cinepak",
        "-max_extra_cb_iterations", "0",
        "-min_strips", "3",
        "-max_strips", "3",
        "-strip_number_adaptivity", "0",
        "-c:a", "pcm_s16le", "-ar", "22050", "-ac", "1",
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


def _build_logo1_title_avi(base_game: Path, out_avi: Path, tmp: Path) -> None:
    """logo1.avi (4.5 сек): Стильная титульная заставка «КОРСАРЫ II: ЗОЛОТОЙ ПРЕДЕЛ»."""
    fps = 12
    dur = 4.5
    n_frames = int(fps * dur)
    bg_src = Image.open(ROOT_DIR / "Assets" / "art-golden-reach-menu.jpg").convert("RGB")
    f_big = _load_font(54, bold=True)
    f_sub = _load_font(26, bold=True)
    f_tag = _load_font(17, bold=False)

    # Музыкальный аккорд из SOUNDS/Intro/Mus.wav
    mus_src = base_game / "RESOURCE" / "SOUNDS" / "Intro" / "Mus.wav"
    aud_wav = tmp / "logo1_aud.wav"
    if mus_src.is_file():
        subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(mus_src), "-t", str(dur),
            "-af", f"afade=t=in:d=0.6,afade=t=out:st={dur-1.0}:d=1.0,volume=0.85",
            "-ar", "22050", "-ac", "1", "-c:a", "pcm_s16le", str(aud_wav),
        ], check=True)
    else:
        subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", f"anullsrc=r=22050:cl=mono", "-t", str(dur),
            "-c:a", "pcm_s16le", str(aud_wav),
        ], check=True)

    def gen():
        for i in range(n_frames):
            t = i / float(n_frames - 1)
            fade = min(1.0, i / 20.0, (n_frames - 1 - i) / 20.0)
            im = _ken_burns_frame(bg_src, t, 1.02, 1.12, 0.5, 0.5, 0.5, 0.48)
            arr = (np.asarray(im, dtype=np.float32) * (0.48 * fade)).astype(np.uint8)
            im = Image.fromarray(arr, "RGB")
            if fade > 0.05:
                ov = Image.new("RGBA", (640, 480), (0, 0, 0, 0))
                dr = ImageDraw.Draw(ov)
                a = int(255 * fade)
                dr.rectangle([14, 14, 626, 466], outline=(212, 172, 74, int(190 * fade)), width=2)
                for ox, oy in ((-2, 2), (2, 2), (0, 3)):
                    dr.text((320 + ox, 195 + oy), "КОРСАРЫ II", font=f_big, fill=(0, 0, 0, a), anchor="mm")
                dr.text((320, 195), "КОРСАРЫ II", font=f_big, fill=(248, 210, 98, a), anchor="mm")
                dr.line([(160, 238), (480, 238)], fill=(232, 188, 78, a), width=2)
                for ox, oy in ((-1, 1), (1, 1)):
                    dr.text((320 + ox, 268 + oy), "ЗОЛОТОЙ ПРЕДЕЛ", font=f_sub, fill=(0, 0, 0, a), anchor="mm")
                dr.text((320, 268), "ЗОЛОТОЙ ПРЕДЕЛ", font=f_sub, fill=(238, 232, 210, a), anchor="mm")
                dr.text((320, 326), "Продолжение легенды Николаса Шарпа", font=f_tag, fill=(210, 200, 176, int(230 * fade)), anchor="mm")
                im = Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")
            yield im

    _encode_cinepak_avi(gen(), n_frames, fps, aud_wav, out_avi)


def _build_logo2_story_avi(base_game: Path, out_avi: Path, tmp: Path) -> None:
    """logo2.avi (~32 сек): Полноценный сюжетный синематик — что случилось после 1-й части и начало 2-й части!"""
    fps = 12
    scenes = [
        (
            INTRO_ART_DIR / "scene1_aftermath.jpg",
            "ПОСЛЕ ПЕРВОЙ ЧАСТИ",
            ["Минули годы после побед в Старом Архипелаге.", "Древняя Астролябия повела капитана Шарпа за край карт..."],
            "Минули годы после великих сражений первой части. Легендарный капитан Николас Шарп обрел славу, но древняя бронзовая Астролябия позвала его за край известных карт, к Западному Разлому.",
            (1.02, 1.15, 0.48, 0.54, 0.48, 0.52),
        ),
        (
            INTRO_ART_DIR / "scene2_storm.jpg",
            "БУРЯ ЗАПАДНОГО РАЗЛОМА",
            ["Изумрудный шторм разорвал эскадру на части.", "Флагман сгинул в пучине — уцелел лишь шлюп 'Златокрыл'."],
            "На границе мира разразился невиданный изумрудный шторм. Флагман Шарпа пошел ко дну, и лишь потрепанный шлюп Златокрыл сумел прорваться сквозь стену молний.",
            (1.14, 1.02, 0.55, 0.46, 0.52, 0.46),
        ),
        (
            INTRO_ART_DIR / "scene3_archipelago.jpg",
            "НОВЫЙ ОКЕАН — ЗОЛОТОЙ ПРЕДЕЛ",
            ["Двадцать шесть островов и четыре новые морские державы:", "Синдикат, Лига Маяков, Железная Армада и Братство Туманов."],
            "За стеной туманов открылся неведомый океан — Золотой Предел. Двадцать шесть островов, где четыре могучие державы ведут войну за проливы и тайный Грот Первооткрывателей.",
            (1.02, 1.16, 0.46, 0.54, 0.50, 0.46),
        ),
        (
            INTRO_ART_DIR / "scene4_arrival.jpg",
            "КОРСАРЫ II: ЗОЛОТОЙ ПРЕДЕЛ",
            ["Течение приносит 'Златокрыл' в гавань Порт-Аурелии.", "Собери три Кольца Астролябии и выбери судьбу Предела!"],
            "Течение вынесло Златокрыл к мраморной гавани Порт-Аурелии. Без флота и покровителей, но с Астролябией в руках — твоя новая история начинается здесь!",
            (1.02, 1.14, 0.50, 0.50, 0.54, 0.46),
        ),
    ]

    # 1. Генерируем озвучку каждой сцены и точно замеряем её длительность
    scene_durs: list[float] = []
    voice_wavs: list[Path] = []
    for idx, (_, _, _, narration, _) in enumerate(scenes):
        vw = tmp / f"voice_{idx}.wav"
        ok = _synth_russian_narration(narration, vw, rate=0)
        if ok:
            dur = max(6.8, _wav_duration(vw) + 1.0)
        else:
            dur = 7.5
            vw = None
        scene_durs.append(dur)
        voice_wavs.append(vw)

    total_dur = sum(scene_durs)
    total_frames = int(round(total_dur * fps))

    # 2. Собираем единую звуковую дорожку: нативная оркестровая музыка + волны + голос рассказчика!
    # Склеиваем голос с нужными паузами-отступами через numpy/wave
    sr = 22050
    total_samples = int(round(total_dur * sr))
    voice_mix = np.zeros(total_samples, dtype=np.float32)
    cur_s = 0
    for dur, vw in zip(scene_durs, voice_wavs):
        if vw and vw.is_file():
            with wave.open(str(vw), "rb") as wf:
                pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
            start = cur_s + int(0.45 * sr)
            end = min(total_samples, start + len(pcm))
            if end > start:
                voice_mix[start:end] += pcm[: end - start] * 0.95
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

    if mus1.is_file() and sea_fx.is_file():
        subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(voice_full),
            "-stream_loop", "-1", "-i", str(mus1),
            "-stream_loop", "-1", "-i", str(sea_fx),
            "-filter_complex",
            f"[1:a]atrim=0:{total_dur:.2f},volume=0.34,afade=t=in:d=1.0,afade=t=out:st={total_dur-1.5:.2f}:d=1.5[m];"
            f"[2:a]atrim=0:{total_dur:.2f},volume=0.18,afade=t=in:d=1.0,afade=t=out:st={total_dur-1.5:.2f}:d=1.5[s];"
            f"[0:a][m][s]amix=inputs=3:duration=first:dropout_transition=2,alimiter=limit=0.95[out]",
            "-map", "[out]", "-ar", "22050", "-ac", "1", "-c:a", "pcm_s16le",
            str(final_aud),
        ], check=True)
    else:
        final_aud = voice_full

    # 3. Загружаем 4 мастер-иллюстрации и рендерим плавный поток кадров с кроссфейдами!
    loaded = [Image.open(p).convert("RGB") for p, _, _, _, _ in scenes]
    fade_f = 16  # 0.67s плавный перекрёстный переход между сценами

    # Вычисляем границы сцен в кадрах
    bounds = []
    acc = 0
    for idx, dur in enumerate(scene_durs):
        nf = int(round(dur * fps)) if idx < len(scene_durs) - 1 else (total_frames - acc)
        bounds.append((acc, acc + nf))
        acc += nf

    def gen():
        for fi in range(total_frames):
            # Определяем активную сцену
            si = 0
            for idx, (a, b) in enumerate(bounds):
                if a <= fi < b:
                    si = idx
                    break
            a, b = bounds[si]
            local_t = (fi - a) / float(max(1, b - a - 1))
            _, title, lines, _, kb = scenes[si]
            im = _ken_burns_frame(loaded[si], local_t, *kb)

            # Перекрёстное растворение с предыдущей сценой
            if si > 0 and (fi - a) < fade_f:
                w = (fi - a) / float(fade_f)
                _, _, _, _, prev_kb = scenes[si - 1]
                prev_im = _ken_burns_frame(loaded[si - 1], 1.0, *prev_kb)
                im = Image.blend(prev_im, im, w)

            # Плавное проявление/уход субтитров
            cap_alpha = min(1.0, (fi - a) / 14.0, (b - 1 - fi) / 14.0)
            im = _draw_wrapped_caption(im, title, lines, cap_alpha)

            # Общий fade-in в самом начале и fade-out в самом конце
            g_fade = min(1.0, fi / 18.0, (total_frames - 1 - fi) / 24.0)
            if g_fade < 0.999:
                arr = (np.asarray(im, dtype=np.float32) * g_fade).astype(np.uint8)
                im = Image.fromarray(arr, "RGB")
            yield im

    _encode_cinepak_avi(gen(), total_frames, fps, final_aud, out_avi)


def _silence_legacy_part1_intro_voice(target_game: Path) -> int:
    """Убирает устаревшие голосовые фразы 1-й части (про отца Малькольма в SOUNDS/Intro/Text*.wav),
    заменяя их тишиной 0.2 сек, чтобы при нажатии 'Новая Игра' не звучал старый рассказ 2000 года."""
    intro_snd = target_game / "RESOURCE" / "SOUNDS" / "Intro"
    if not intro_snd.is_dir():
        return 0
    cnt = 0
    # 0.2 сек тишины 22050 Гц 16-bit моно PCM
    for p in intro_snd.glob("Text*.wav"):
        try:
            os.chmod(p, 0o666)
        except OSError:
            pass
        with wave.open(str(p), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(22050)
            wf.writeframes(b"\x00\x00" * 4410)
        cnt += 1
    return cnt


def build_intro_videos(base_game: str | Path, target_game: str | Path) -> dict:
    base = Path(base_game).resolve()
    tgt = Path(target_game).resolve()
    wdir = tgt / "RESOURCE" / "WORLDS"
    wdir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="gr_intro_") as td:
        tmp = Path(td)
        l1 = wdir / "logo1.avi"
        l2 = wdir / "logo2.avi"
        _build_logo1_title_avi(base, l1, tmp)
        _build_logo2_story_avi(base, l2, tmp)
    silenced = _silence_legacy_part1_intro_voice(tgt)
    return {
        "logo1_bytes": l1.stat().st_size,
        "logo2_bytes": l2.stat().st_size,
        "silenced_part1_voices": silenced,
    }


if __name__ == "__main__":
    base = sys.argv[1] if len(sys.argv) > 1 else r"C:\Users\vlado\Desktop\Корсары\Game"
    target = sys.argv[2] if len(sys.argv) > 2 else r"C:\Users\vlado\Desktop\Корсары\GoldenReach\Game"
    res = build_intro_videos(base, target)
    print(f"[INTRO-AVI] Built native Cinepak sequel intro videos! {res}")
