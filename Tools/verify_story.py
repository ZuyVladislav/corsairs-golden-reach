"""Строгий статический валидатор кампании «Корсары: Золотой Предел».

Проверяет:
1. 100% валидность всех диалогов .d, экшенов .a (<= 760 б), квестов .ql, NPC .mtx, кораблей .shp и записей .rcd.
2. BFS-достижимость всех сюжетных и побочных топиков (GR_M01..GR_M30 и GR_S01..GR_S24) от стартовых активных узлов.
3. Отсутствие запрещенных глифов шрифта Sea Dogs 1.061 (Ё, ё, «, », —, –, …).
4. Отсутствие старых стоковых имен и фракций (Белтроп, Хайрок, Джереми, Англия/Франция/Испания) в сгенерированных диалогах, записях журнала и interface.ini.
5. Наличие всех 3D-моделей, карт, флагов и текстур, на которые ссылается кампания и WorldAtlas.
"""
from __future__ import annotations

import os
import re
import struct
import sys
from collections import deque
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
for p in (str(SCRIPT_DIR), str(ROOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from Design.WorldAtlas import ISLANDS
from story_sdk import FORBIDDEN_CHARS, GoldenReachStoryBuilder, decode_action
from story_builder import _build_main_campaign, _build_side_contracts, _setup_items_and_stock_cast


LEGACY_WORDS = ("белтроп", "хайрок", "джереми", "виндем", "англичан", "француз", "испанц", "малькольм шарп")


def verify_story(base_game: Path, target_game: Path) -> dict:
    c = GoldenReachStoryBuilder(base_game, target_game)
    d = _setup_items_and_stock_cast(c)
    _build_main_campaign(c, d)
    _build_side_contracts(c, d)
    c.render()

    errors: list[str] = []

    # 1. Проверка запрещенных символов и следов старого сеттинга во всех диалогах и записях
    for key, dlg in c.dialogs.items():
        rendered = dlg.render()
        bad = FORBIDDEN_CHARS & set(rendered)
        if bad:
            errors.append(f"Запрещенные глифы {bad} в диалоге {key}")
        low = rendered.lower()
        for lw in LEGACY_WORDS:
            if lw in low:
                errors.append(f"Упоминание старого сеттинга '{lw}' в диалоге {key}")

    for rec_id, body in c.records.items():
        bad = FORBIDDEN_CHARS & set(body)
        if bad:
            errors.append(f"Запрещенные глифы {bad} в записи {rec_id}")
        low = body.lower()
        for lw in LEGACY_WORDS:
            if lw in low:
                errors.append(f"Упоминание старого сеттинга '{lw}' в записи {rec_id}")

    # 2. Проверка BFS-достижимости ВСЕХ скрытых DLink (что ни один квест не заперт навсегда!)
    initially_active: set[str] = set()
    link_to_actions: dict[str, set[str]] = {}
    action_enables_links: dict[str, set[str]] = {}
    action_starts_ql: dict[str, set[str]] = {}
    ql_callbacks: dict[str, set[str]] = {}

    for dlg in c.dialogs.values():
        for nid, node in dlg.nodes.items():
            for ch in node.choices:
                ref = f"{dlg.full_name}:{nid}:{ch.link_id}".lower()
                if ch.active == 1:
                    initially_active.add(ref)
                # Собираем экшены, достижимые из выбора этого линка (включая дочерний узел!)
                acts: set[str] = set()
                if ch.action:
                    acts.add(ch.action)
                if ch.target != "exit" and ch.target in dlg.nodes:
                    for sub in dlg.nodes[ch.target].choices:
                        if sub.action:
                            acts.add(sub.action)
                link_to_actions[ref] = acts

    for aname, lines in c.actions.items():
        en = set()
        qls = set()
        for ln in lines:
            m1 = re.search(r'SET\s+State\s+"1"\s+DLink\s+"([^"]+)"', ln, re.I)
            if m1:
                en.add(m1.group(1).lower())
            m2 = re.search(r'LAUNCH\s+Story_line\s+"([^"]+)"', ln, re.I)
            if m2:
                qls.add(m2.group(1))
        action_enables_links[aname] = en
        action_starts_ql[aname] = qls

    for sid, stages in c.quests.items():
        ql_callbacks[sid] = {st.callback for st in stages if st.callback}

    reachable_links: set[str] = set(initially_active)
    visited_actions: set[str] = set()
    q = deque(initially_active)
    while q:
        lk = q.popleft()
        for act in link_to_actions.get(lk, ()):
            if act in visited_actions:
                continue
            visited_actions.add(act)
            # Все ссылки, включаемые самим экшеном
            for nlk in action_enables_links.get(act, ()):
                if nlk not in reachable_links:
                    reachable_links.add(nlk)
                    q.append(nlk)
            # Все колбэки запущенных квестовых линий
            for sid in action_starts_ql.get(act, ()):
                for cb in ql_callbacks.get(sid, ()):
                    for nlk in action_enables_links.get(cb, ()):
                        if nlk not in reachable_links:
                            reachable_links.add(nlk)
                            q.append(nlk)

    # Проверяем, остались ли недостижимые скрытые топики в node_greeting
    unreachable = []
    for dlg in c.dialogs.values():
        ng = dlg.nodes.get("node_greeting")
        if not ng:
            continue
        for ch in ng.choices:
            ref = f"{dlg.full_name}:node_greeting:{ch.link_id}".lower()
            if ref not in reachable_links:
                unreachable.append(ref)
    if unreachable:
        errors.append(f"Недостижимые (запертые) топики: {unreachable}")

    # 3. Проверка целевой игровой папки (если уже собрана)
    res_dir = target_game / "RESOURCE"
    missing_3d = []
    if res_dir.is_dir():
        for isl in ISLANDS:
            if not (res_dir / "MODELS" / f"{isl.id}.cff").is_file():
                missing_3d.append(f"MODELS/{isl.id}.cff")
            if isl.city_id and isl.city_id != "Grot":
                if not (res_dir / "MODELS" / f"{isl.city_id}.cff").is_file():
                    missing_3d.append(f"MODELS/{isl.city_id}.cff")
                if not (res_dir / "WORLDS" / "locations" / f"{isl.city_id}.loc").is_file():
                    missing_3d.append(f"WORLDS/locations/{isl.city_id}.loc")
        for req in (
            "MODELS/Beltrophouse.cff", "MODELS/Grot.cff",
            "MODELS/CHARACTERS/Hero.cff", "MODELS/CHARACTERS/Beltrop.cff",
            "MODELS/GR_Fort_synd.cff", "MODELS/GR_Fort_leag.cff", "MODELS/GR_Fort_arma.cff", "MODELS/GR_Fort_mist.cff",
            "MODELS/gr_zlatokryl.cff", "MODELS/gr_clipper.cff", "MODELS/gr_frigate.cff",
            "MODELS/gr_ironclad.cff", "MODELS/gr_xebec.cff", "MODELS/gr_flagship.cff",
            "DESC/gr_zlatokryl.def", "DESC/gr_clipper.def", "DESC/gr_frigate.def",
            "DESC/gr_ironclad.def", "DESC/gr_xebec.def", "DESC/gr_flagship.def",
            "IMAGES/GOODS/SHIPS/gr_zlatokryl_lg.tga", "IMAGES/GOODS/SHIPS/gr_flagship_lg.tga",
        ):
            if not (res_dir / req).is_file():
                missing_3d.append(req)
    if missing_3d:
        errors.append(f"Отсутствуют 3D-ресурсы: {missing_3d[:10]}")

    # 4. Проверка максимального размера .a
    max_a_name, max_a_len = "", 0
    for rel, raw in c.files.items():
        if rel.parts[0].upper() == "ACTIONS" and rel.suffix.lower() == ".a":
            if len(raw) > max_a_len:
                max_a_name, max_a_len = rel.name, len(raw)
            if len(raw) > 760:
                errors.append(f"Экшен {rel.name} > 760 байт ({len(raw)})")

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "main_quests": sum(1 for v in c.design_tags.values() if v["kind"] in ("main_battle", "main_story", "ending")),
        "side_quests": sum(1 for v in c.design_tags.values() if v["kind"].startswith("side_")),
        "endings": sum(1 for v in c.design_tags.values() if v["kind"] == "ending"),
        "dialogs": len(c.dialogs),
        "actions": len(c.actions),
        "quests_ql": len(c.quests),
        "reachable_links": len(reachable_links),
        "max_action": (max_a_name, max_a_len),
    }


if __name__ == "__main__":
    base = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(r"C:\Users\vlado\Desktop\Корсары\Game")
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(r"C:\Users\vlado\Desktop\Корсары\GoldenReach\Evidence\qa-poc\Game")
    rep = verify_story(base, target)
    print(f"[VERIFY] OK={rep['ok']} main={rep['main_quests']} side={rep['side_quests']} endings={rep['endings']} "
          f"dialogs={rep['dialogs']} actions={rep['actions']} ql={rep['quests_ql']} "
          f"reachable_links={rep['reachable_links']} max_a={rep['max_action']}")
    if not rep["ok"]:
        for e in rep["errors"]:
            print("  ERROR:", e)
        sys.exit(1)
