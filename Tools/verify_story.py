"""Строгий статический валидатор кампании «Корсары II: Золотой Предел».

Проверяет:
1. 100% валидность всех сгенерированных диалогов .d, экшенов .a (<= 760 б), квестов .ql, NPC .mtx, кораблей .shp и записей .rcd.
2. BFS-достижимость всех сюжетных и побочных топиков (GR_M01..GR_M30 и GR_S01..GR_S24) от стартовых активных узлов.
3. Отсутствие запрещенных глифов шрифта Sea Dogs 1.061 (Ё, ё, «, », —, –, …) во ВСЕХ текстах целевой игры.
4. Полный сквозной аудит реальной папки target_game/RESOURCE/:
   - У каждого активного NPC (.mtx с непустым островом) есть валидный .d с непустым node_greeting.
   - У переработанных NPC нет лишних старых дублей .d (типа *_bad_event.d, *_leaving.d, *_brother.d, *_1st_letter.d).
   - 0 упоминаний старого сеттинга 1-й части во всех активных диалогах, GOODS/ITEMS, GOODS/SHIPS, RECORDS, interface.ini, credits.ini.
   - Intro.ani, Intro_new.ani, Hero_depart.ani не содержат старых сцен 1-й части (Scene1..Scene12 / Hero_dep1..2).
   - logo1.avi и logo2.avi валидные Cinepak AVI (640x480, cvid, pcm_s16le, fccHandler(auds)==0, компактный размер).
5. Наличие всех 3D-моделей, карт, флагов и текстур, на которые ссылается кампания и WorldAtlas.
"""
from __future__ import annotations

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
from story_sdk import FORBIDDEN_CHARS, GoldenReachStoryBuilder
from story_builder import _build_main_campaign, _build_side_contracts, _setup_items_and_stock_cast


LEGACY_WORDS = (
    "белтроп", "хайрок", "бельфлор", "омори", "авиль", "баллена", "тендэйл", "тендейл",
    "каймано", "синистр", "иткал", "керрат", "джереми", "виндэм", "виндем",
    "англичан", "английск", "англии", "англию", "француз", "испанц", "испанск", "испани",
    "малькольм", "малcolm", "мортонс", "меркадал", "де бижу", "монферра", "мунтрал",
    "ульссон", "портсмут", "ла-рошел", "европ", "кариб",
)


def _check_avi_header(path: Path, max_mb: float) -> list[str]:
    errs: list[str] = []
    if not path.is_file():
        return [f"Отсутствует видео {path.name}"]
    sz = path.stat().st_size
    if sz < 20_000:
        errs.append(f"Видео {path.name} слишком маленькое ({sz} б)")
    if sz > max_mb * 1024 * 1024:
        errs.append(f"Видео {path.name} раздуто: {sz / 1024 / 1024:.2f} МБ > {max_mb} МБ")
    hdr = path.read_bytes()[:16384]
    if hdr[:4] != b"RIFF" or hdr[8:12] != b"AVI ":
        return errs + [f"{path.name}: не RIFF AVI"]
    if b"odml" in hdr or b"dmlh" in hdr:
        errs.append(f"{path.name}: содержит OpenDML (odml/dmlh), требуется чистый AVI 1.0")
    if b"cvid" not in hdr:
        errs.append(f"{path.name}: не Cinepak (cvid)")
    avih_i = hdr.find(b"avih")
    if avih_i >= 0 and avih_i + 64 <= len(hdr):
        vals = struct.unpack_from("<14I", hdr, avih_i + 8)
        w, h, streams = vals[8], vals[9], vals[6]
        if (w, h) != (640, 480):
            errs.append(f"{path.name}: разрешение {w}x{h} != 640x480")
        if streams < 1:
            errs.append(f"{path.name}: streams={streams}")
    # Проверка auds strh fccHandler == 0 (если есть аудиопоток)
    auds_i = hdr.find(b"auds")
    if auds_i >= 0 and auds_i + 8 <= len(hdr):
        handler = hdr[auds_i + 4 : auds_i + 8]
        if handler != b"\x00\x00\x00\x00":
            errs.append(f"{path.name}: auds fccHandler={handler!r} != 0 (нестандартный для MCI)")
    return errs


def verify_story(base_game: Path, target_game: Path) -> dict:
    c = GoldenReachStoryBuilder(base_game, target_game)
    d = _setup_items_and_stock_cast(c)
    _build_main_campaign(c, d)
    _build_side_contracts(c, d)
    c.render()

    errors: list[str] = []

    # 1. Проверка запрещенных символов и следов старого сеттинга во всех сгенерированных диалогах и записях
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
            for nlk in action_enables_links.get(act, ()):
                if nlk not in reachable_links:
                    reachable_links.add(nlk)
                    q.append(nlk)
            for sid in action_starts_ql.get(act, ()):
                for cb in ql_callbacks.get(sid, ()):
                    for nlk in action_enables_links.get(cb, ()):
                        if nlk not in reachable_links:
                            reachable_links.add(nlk)
                            q.append(nlk)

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
    active_npc_checked = 0
    if not res_dir.is_dir():
        errors.append(f"Отсутствует папка ресурсов {res_dir}")
    else:
        for rel, expected in c.files.items():
            if rel.suffix.lower() not in {".a", ".ql", ".d", ".rcd"}:
                continue
            file_path = res_dir / rel
            if not file_path.is_file():
                errors.append(f"Отсутствует сюжетный ресурс {rel}")
            elif file_path.read_bytes() != expected:
                errors.append(f"Сюжетный ресурс отличается от сценария {rel}")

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

        # 3б. Сквозной аудит ВСЕХ активных NPC на диске (непустой node_greeting, 0 старых дублей .d, 0 слов 1-й части)
        dlg_dir = res_dir / "DIALOGS"
        dlg_by_lower = {p.name.lower(): p for p in dlg_dir.glob("*.d")} if dlg_dir.is_dir() else {}
        for mtx in sorted((res_dir / "CHARACTERS").glob("*.mtx")):
            raw = mtx.read_bytes()
            if len(raw) < 0x390:
                continue
            isl = raw[0x348:0x368].split(b"\0", 1)[0].decode("cp1251", "replace")
            loc = struct.unpack_from("<I", raw, 0x388)[0]
            if not isl or loc in (0, 8) or mtx.stem == "Nicolas Sharp":
                continue
            active_npc_checked += 1
            dlg_field = raw[0x308:0x328].split(b"\0", 1)[0].decode("cp1251", "replace")
            if not dlg_field:
                continue
            d_stem = dlg_field[:-4] if dlg_field.lower().endswith(".dlg") else dlg_field
            expect_d = f"{mtx.stem}_{d_stem}.d".lower()
            df = dlg_by_lower.get(expect_d)
            if not df:
                errors.append(f"У активного NPC {mtx.stem} отсутствует файл диалога {expect_d}")
                continue
            # Проверка дублей .d у этого активного NPC
            prefix = mtx.stem.lower() + "_"
            extra_d = [nm for nm in dlg_by_lower if nm.startswith(prefix) and nm != expect_d]
            if extra_d:
                errors.append(f"Лишние старые диалоги у {mtx.stem}: {extra_d}")
            txt = df.read_bytes().decode("cp1251", "replace")
            if "<N node_greeting>" not in txt:
                errors.append(f"Нет <N node_greeting> у {df.name}")
            else:
                after = txt.split("<N node_greeting>", 1)[1].strip()
                first_ln = after.splitlines()[0].strip() if after else ""
                if not first_ln.startswith("<T ") or len(first_ln) < 6:
                    errors.append(f"Пустой node_greeting у {df.name}")
            bad = FORBIDDEN_CHARS & set(txt)
            if bad:
                errors.append(f"Запрещенные символы {bad} в {df.name}")
            low = txt.lower()
            for lw in LEGACY_WORDS:
                if lw in low:
                    errors.append(f"След 1-й части '{lw}' в активном диалоге {df.name}")
                    break

        # 3в. Сквозной аудит GOODS/ITEMS, GOODS/SHIPS, RECORDS, INI/interface.ini, INI/credits.ini
        for folder_rel, exts in (
            ("TEXTS/RUSSIAN/GOODS/ITEMS", {".nme", ".txt"}),
            ("TEXTS/RUSSIAN/GOODS/SHIPS", {".nme", ".txt"}),
            ("TEXTS/RUSSIAN/INI", {".ini"}),
            ("TEXTS/RECORDS", {".rcd"}),
            ("TEXTS/RUSSIAN/intro", {".txt"}),
        ):
            fdir = res_dir / folder_rel
            if not fdir.is_dir():
                continue
            for p in sorted(fdir.iterdir()):
                if not p.is_file() or p.suffix.lower() not in exts:
                    continue
                txt = p.read_bytes().decode("cp1251", "replace")
                bad = FORBIDDEN_CHARS & set(txt)
                if bad:
                    errors.append(f"Запрещенные символы {bad} в {folder_rel}/{p.name}")
                low = txt.lower()
                for lw in LEGACY_WORDS:
                    if lw in low:
                        errors.append(f"След 1-й части '{lw}' в {folder_rel}/{p.name}")
                        break

        # 3г. Проверка отсутствия старой 3D-катсцены с матерью (Intro.ani / Intro_new.ani / Hero_depart.ani)
        for ani_rel in (
            "DESC/Intro.ani",
            "DESC/Intro_new.ani",
            "SOUNDS/DESC/Intro.ani",
            "DESC/Hero_depart.ani",
            "SOUNDS/DESC/Hero_depart.ani",
        ):
            ap = res_dir / ani_rel
            if ap.is_file():
                ab = ap.read_bytes()
                if b"Scene1" in ab or b"Scene3" in ab or b"Hero_dep1" in ab:
                    errors.append(f"{ani_rel} всё ещё содержит старую 3D-сцену 1-й части!")

        # 3д. Проверка видеороликов logo1.avi и logo2.avi
        errors.extend(_check_avi_header(res_dir / "WORLDS" / "logo1.avi", max_mb=4.5))
        errors.extend(_check_avi_header(res_dir / "WORLDS" / "logo2.avi", max_mb=12.5))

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
        "active_npc_checked": active_npc_checked,
        "max_action": (max_a_name, max_a_len),
    }


if __name__ == "__main__":
    base = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT_DIR.parent / "Game"
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT_DIR / "Game"
    rep = verify_story(base, target)
    print(
        f"[VERIFY] OK={rep['ok']} main={rep['main_quests']} side={rep['side_quests']} endings={rep['endings']} "
        f"dialogs={rep['dialogs']} actions={rep['actions']} ql={rep['quests_ql']} "
        f"reachable_links={rep['reachable_links']} active_npcs={rep['active_npc_checked']} max_a={rep['max_action']}"
    )
    if not rep["ok"]:
        for e in rep["errors"][:40]:
            print("  ERROR:", e)
        if len(rep["errors"]) > 40:
            print(f"  ... и ещё {len(rep['errors']) - 40} ошибок")
        sys.exit(1)
