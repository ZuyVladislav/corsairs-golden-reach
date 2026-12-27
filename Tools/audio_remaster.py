"""Профессиональный DSP-ремастер звуков морского боя, абордажа и музыки «Золотой Предел».

Читает строго из чистого оригинала (base_game) и сохраняет в целевую сборку (target_game)
в 100% нативных форматах Storm 1.0:
  - Звуки (_*.wav): 1ch, 22050 Hz, 16-bit PCM WAV (глубокий суб-бас и ударная волна пушек,
    яркий стальной звон сабель, объёмный треск бортов, чистый шум моря и ветра без хрипов).
  - Музыка (RESOURCE/MUSIC/*.mp3): 44100 Hz, 192 kbps стерео (тёплый оркестровый EQ,
    расширение стереобазы и ровная динамическая громкость без изменения mmusic.ini).
"""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent


def _classify_wav_filter(name_lower: str) -> str | None:
    """Подбирает аккуратный мастеринг-фильтр ffmpeg по типу звука (0 клиппинга благодаря alimiter)."""
    # 1. Пушечные залпы, взрывы фортов/кораблей, раскаты грома и вулкана — мощный киношный суб-бас + удар!
    if any(k in name_lower for k in ("shipfire", "fortfire", "shipdestroy", "fortend", "thunder", "vulcano", "bombs")):
        return (
            "bass=g=6.5:f=90:w=0.7,"
            "equalizer=f=220:t=q:w=1.1:g=2.5,"
            "treble=g=2.8:f=4200:w=0.7,"
            "acompressor=threshold=-16dB:ratio=3.0:attack=4:release=140:makeup=3.0,"
            "alimiter=limit=0.93:level=false:attack=2:release=50"
        )
    # 2. Попадания ядер, треск корпуса/мачт/парусов, падение якоря
    if any(k in name_lower for k in ("hulldamage", "mastdamage", "fortdamage", "forthit", "earthhit", "shiponrock", "damage", "yakordrop", "saildamage", "balls", "chain", "grapes")):
        return (
            "bass=g=4.5:f=110:w=0.8,"
            "equalizer=f=1800:t=q:w=1.2:g=3.0,"
            "treble=g=2.2:f=4800:w=0.7,"
            "acompressor=threshold=-15dB:ratio=2.6:attack=3:release=110:makeup=2.2,"
            "alimiter=limit=0.92:level=false:attack=2:release=40"
        )
    # 3. Сабли, клинки, абордаж и звон монет — чистый металлический верх!
    if any(k in name_lower for k in ("sword", "swsw", "swair", "money", "paymoney")):
        return (
            "highpass=f=140,"
            "equalizer=f=3200:t=q:w=1.3:g=4.2,"
            "treble=g=3.2:f=6000:w=0.7,"
            "acompressor=threshold=-16dB:ratio=2.4:attack=2:release=80:makeup=2.0,"
            "alimiter=limit=0.91:level=false:attack=2:release=35"
        )
    # 3б. Боевые голосовые команды экипажа на палубе (_GunReadyL/R, _NotReady, _Set_Up, _strike_down, _Abandon*)
    if any(k in name_lower for k in ("gunready", "notready", "set_up", "strike_down", "gotcha", "abandon")):
        return (
            "highpass=f=90,"
            "bass=g=2.0:f=150:w=0.8,"
            "equalizer=f=2600:t=q:w=1.2:g=2.2,"
            "acompressor=threshold=-18dB:ratio=2.5:attack=4:release=110:makeup=2.5,"
            "alimiter=limit=0.89:level=false:attack=2:release=40"
        )
    # 4. Океан, ветер, дождь, огонь, камин, чайки — тёплый чистый эмбиент без «песка» 2000 года
    if any(k in name_lower for k in ("ocean", "rain", "wind", "fire", "fakel", "splash", "seagull", "sinking", "friction", "tornado")):
        return (
            "highpass=f=55,"
            "bass=g=2.5:f=110:w=0.8,"
            "equalizer=f=2800:t=q:w=1.0:g=-1.5,"
            "treble=g=1.4:f=5500:w=0.8,"
            "alimiter=limit=0.89:level=false:attack=5:release=80"
        )
    return None


def _process_wav(job: tuple[Path, Path, str]) -> bool:
    src, dst, af = job
    tmp = dst.with_suffix(".tmp.wav")
    r = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-af", af,
         "-ac", "1", "-ar", "22050", "-c:a", "pcm_s16le", str(tmp)],
        capture_output=True,
    )
    if r.returncode == 0 and tmp.is_file() and tmp.stat().st_size > 100:
        if dst.exists():
            os.chmod(dst, stat.S_IWRITE)
        tmp.replace(dst)
        return True
    if tmp.exists():
        tmp.unlink()
    return False


def _process_mp3(job: tuple[Path, Path]) -> bool:
    src, dst = job
    tmp = dst.with_suffix(".tmp.mp3")
    # Мягкий оркестровый мастеринг: тёплый бас, выразительная стереобаза, чистые скрипки/медь, ровная громкость
    af = (
        "bass=g=2.6:f=95:w=0.8,"
        "equalizer=f=260:t=q:w=1.2:g=-1.2,"
        "treble=g=2.2:f=7500:w=0.8,"
        "extrastereo=m=1.28,"
        "acompressor=threshold=-16dB:ratio=2.2:attack=12:release=180:makeup=1.6,"
        "alimiter=limit=0.93:level=false:attack=4:release=60"
    )
    r = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-af", af,
         "-ar", "44100", "-ac", "2", "-b:a", "192k", str(tmp)],
        capture_output=True,
    )
    if r.returncode == 0 and tmp.is_file() and tmp.stat().st_size > 1000:
        if dst.exists():
            os.chmod(dst, stat.S_IWRITE)
        tmp.replace(dst)
        return True
    if tmp.exists():
        tmp.unlink()
    return False


def remaster_audio(base_game: Path, target_game: Path) -> None:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg не найден в PATH — нужен для ремастера аудио")

    src_snd = base_game / "RESOURCE" / "SOUNDS"
    dst_snd = target_game / "RESOURCE" / "SOUNDS"
    wav_jobs: list[tuple[Path, Path, str]] = []
    for p in sorted(src_snd.glob("_*.wav")):
        af = _classify_wav_filter(p.name.lower())
        if af and (dst_snd / p.name).is_file():
            wav_jobs.append((p, dst_snd / p.name, af))

    src_mus = base_game / "RESOURCE" / "MUSIC"
    dst_mus = target_game / "RESOURCE" / "MUSIC"
    mp3_jobs = [(p, dst_mus / p.name) for p in sorted(src_mus.glob("*.mp3")) if (dst_mus / p.name).is_file()]

    with ThreadPoolExecutor(max_workers=6) as pool:
        wav_ok = sum(pool.map(_process_wav, wav_jobs))
        mp3_ok = sum(pool.map(_process_mp3, mp3_jobs))

    print(f"[AUDIO] Remastered {wav_ok}/{len(wav_jobs)} combat/ambient WAVs (1ch 22050Hz PCM16) + {mp3_ok}/{len(mp3_jobs)} music MP3s (44.1kHz 192k)")


def main() -> int:
    base = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent.parent / "Game"
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else (ROOT_DIR / "Game")
    remaster_audio(base, target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
