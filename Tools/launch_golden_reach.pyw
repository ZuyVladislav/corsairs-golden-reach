"""Лаунчер «Корсары: Золотой Предел» — проверка ресурсов, монтирование диска и чистый запуск ENGINE.exe."""
from __future__ import annotations

import argparse
import datetime
import json
import subprocess
import sys
from pathlib import Path

CAMPAIGN = Path(__file__).resolve().parents[1]
PROJECT = CAMPAIGN.parent
GAME = CAMPAIGN / "Game"
if (PROJECT / "Tools").is_dir():
    sys.path.insert(0, str(PROJECT / "Tools"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    result: dict = {"time": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}

    try:
        game = GAME.resolve()
        exe = game / "ENGINE.exe"
        if CAMPAIGN.resolve() not in game.parents or not exe.is_file():
            raise FileNotFoundError(exe)
        if not (game / "RESOURCE" / "TEXTS" / "RECORDS" / "GR_Intro_Log.rcd").is_file():
            raise RuntimeError("Ресурсы кампании «Золотой Предел» не собраны в папке Game.")

        # Если есть вспомогательный скрипт монтирования оригинального диска — используем его
        try:
            from mount_original_disc import ensure_disc
            result["disc"] = ensure_disc()
        except Exception as disc_err:
            result["disc_note"] = str(disc_err)

        (game / "RESOURCE" / "SAVES").mkdir(parents=True, exist_ok=True)
        result["executable"] = str(exe)

        if args.prepare_only:
            result["status"] = "ready"
        else:
            child = subprocess.Popen([str(exe)], cwd=str(game), creationflags=subprocess.CREATE_NO_WINDOW)
            result.update(status="started", pid=child.pid)
    except Exception as error:
        result.update(status="failed", error=str(error))

    ev_dir = CAMPAIGN / "Evidence"
    ev_dir.mkdir(parents=True, exist_ok=True)
    log = ev_dir / ("launcher-preflight.json" if args.prepare_only else "last-user-launch.json")
    log.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return int(result["status"] == "failed")


if __name__ == "__main__":
    raise SystemExit(main())
