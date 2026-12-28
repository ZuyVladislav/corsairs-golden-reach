"""SDK сборки кампании «Корсары: Золотой Предел» для нативного движка Sea Dogs RU 1.061 (Storm 1.0).

Генерирует и валидирует:
- .d   (диалоги CP1251 + зеркало в INI/DIALOGS/)
- .a   (экшены с побайтовым циклическим сдвигом, строгий лимит <= 760 байт)
- .ql  (квестовые линии со всеми 6 нативными предикатами движка)
- .mtx (живые NPC, офицеры, трактирщики, торговцы, верфи и морские капитаны)
- .shp (корабли всех классов с проверенными инвариантами корпуса и экипажа)
- .rcd (записи судового журнала)
- .nme/.txt (переименование квестовых предметов)
- interface.ini и credits.ini (полный ребрендинг 4 новых сил + Пятый Флаг!)
"""
from __future__ import annotations

import hashlib
import re
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

CP = "cp1251"
FORBIDDEN_CHARS = {"Ё", "ё", "«", "»", "—", "–", "…", "“", "”", "„"}

PLAYSIDE_IDS = {
    "england": 0,   # Золотой Синдикат
    "synd": 0,
    "pirate": 1,    # Братство Туманов
    "mist": 1,
    "france": 2,    # Лига Маяков
    "leag": 2,
    "spain": 3,     # Железная Армада
    "arma": 3,
    "america": 4,   # Пятый Флаг (Вольная Флотилия)
    "fifth": 4,
}

LOC_TYPE_IDS = {
    "none": 0,
    "sea": 0,
    "street": 2,
    "tavern": 3,
    "store": 4,
    "shipyard": 5,
    "townhall": 6,
    "fort": 8,
}

SHIP_DONORS = {
    "sloop": "Disparo.shp",          # VI класс (850 HP, 40 crew)
    "pink": "Hector.shp",            # VI класс (800 HP, 40 crew)
    "barka": "Maur.shp",             # V класс (900 HP, 70 crew)
    "bark": "Weasel.shp",            # V класс (1400 HP, 90 crew)
    "brig": "Cleaver.shp",           # IV класс (1400 HP, 150 crew)
    "abrig": "Boulogne.shp",         # IV класс (2450 HP, 160 crew)
    "pinas": "Basilisk.shp",         # IV класс (2900 HP, 200 crew)
    "caravel": "Devastator.shp",     # IV класс (3200 HP, 230 crew)
    "fleit": "Jade Hamster.shp",     # IV класс (3200 HP, 180 crew)
    "fgaleon": "Blade.shp",          # III класс (3600 HP, 250 crew)
    "galleon": "galleon.shp",        # III класс (4200 HP, 160 crew)
    "corvette": "Avenger.shp",       # III класс (6500 HP, 280 crew)
    "wargalleon": "Aspirare.shp",    # II класс (7000 HP, 400 crew)
    "vfrigat": "Anaga.shp",          # II класс (8000 HP, 300 crew)
    "lineship": "Halberd.shp",       # II класс (10000 HP, 340 crew)
    "warship": "Arabella.shp",       # I класс (12000 HP, 425 crew)
    "battleship": "123.shp",         # I класс (14000 HP, 540 crew)
    "manowar": "Foch.shp",           # I класс (18000 HP, 800 crew)
    # 6 новых 3D-классов «Золотой Предел» (донор .shp с теми же пушками/слотами + подмена filename и ТТХ!)
    "gr_zlatokryl": "Disparo.shp",   # VI класс (1050 HP, 55 crew) — Златокрылый Шлюп
    "gr_xebec": "Boulogne.shp",      # IV класс (3400 HP, 195 crew) — Шебека Туманов
    "gr_clipper": "Avenger.shp",     # III класс (7400 HP, 290 crew) — Клипер Синдиката
    "gr_frigate": "Anaga.shp",       # II класс (9600 HP, 360 crew) — Фрегат Лиги Маяков
    "gr_ironclad": "Aspirare.shp",   # I класс (16800 HP, 480 crew) — Броненосный Галеон Армады
    "gr_flagship": "Foch.shp",       # I класс (22000 HP, 850 crew) — Архифлагман Предела
}

NEW_SHIP_STATS: dict[str, tuple[int, int, int]] = {
    # class_id: (hp_max, crew_max, crew_min)
    "gr_zlatokryl": (1050, 55, 15),
    "gr_xebec": (3400, 195, 38),
    "gr_clipper": (7400, 290, 55),
    "gr_frigate": (9600, 360, 70),
    "gr_ironclad": (16800, 480, 95),
    "gr_flagship": (22000, 850, 180),
}


def sanitize_text(text: str, *, for_action: bool = False) -> str:
    """Нормализовать текст под шрифты и CP1251 Sea Dogs RU 1.061."""
    q = "'" if for_action else '"'
    repl = (
        ("Ё", "Е"), ("ё", "е"), ("—", "--"), ("–", "-"), ("…", "..."),
        ("«", q), ("»", q), ("“", q), ("”", q), ("„", q), ("’", "'"), ("\u00a0", " "),
    )
    out = text
    for old, new in repl:
        out = out.replace(old, new)
    out.encode(CP)
    return out


def encode_action(text: str) -> bytes:
    """Закодировать текст .a-скрипта побайтовым циклическим сдвигом влево."""
    out = bytearray(sanitize_text(text, for_action=True).encode(CP))
    for i, b in enumerate(out):
        k = i & 7
        out[i] = ((b << k) | (b >> (8 - k))) & 255
    return bytes(out)


def decode_action(data: bytes) -> str:
    return bytes(
        ((b >> (i & 7)) | (b << (8 - (i & 7)))) & 255
        for i, b in enumerate(data)
    ).decode(CP, errors="replace")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def resolve_ci(root: Path, relative: str) -> Path:
    direct = root / relative
    if direct.is_file():
        return direct
    parts = relative.replace("\\", "/").split("/")
    cur = root
    for seg in parts:
        cand = cur / seg
        if cand.exists():
            cur = cand
            continue
        low = seg.lower()
        found = [p for p in cur.iterdir() if p.name.lower() == low]
        if len(found) != 1:
            raise FileNotFoundError(f"Не найден ресурс {relative} (сегмент {seg}) в {root}")
        cur = found[0]
    return cur


@dataclass
class DialogChoice:
    link_id: str
    text: str
    target: str
    action: str | None = None
    active: int = 1
    once: int = 1


@dataclass
class DialogNode:
    node_id: str
    text: str
    choices: list[DialogChoice] = field(default_factory=list)


class DialogBuilder:
    """Построитель одного нативного диалога <person_id>_<dialog_name>.d."""

    def __init__(self, person_id: str, dialog_name: str = "common"):
        self.person_id = person_id
        self.dialog_name = dialog_name
        self.nodes: dict[str, DialogNode] = {}
        self.order: list[str] = []

    @property
    def full_name(self) -> str:
        return f"{self.person_id}_{self.dialog_name}"

    def _norm_node(self, name: str) -> str:
        if name == "exit":
            return "exit"
        return name if name.startswith("node_") else f"node_{name}"

    def _norm_link(self, name: str) -> str:
        return name if name.startswith("link_") else f"link_{name}"

    def add_node(self, node_id: str, text: str, choices: Iterable[DialogChoice] = ()) -> DialogNode:
        nid = self._norm_node(node_id)
        if nid in self.nodes:
            raise ValueError(f"Дубликат узла {nid} в {self.full_name}")
        node = DialogNode(nid, sanitize_text(text), [])
        self.nodes[nid] = node
        self.order.append(nid)
        for ch in choices:
            self.add_choice(nid, ch)
        return node

    def ensure_greeting(self, text: str) -> DialogNode:
        if "node_greeting" not in self.nodes:
            return self.add_node("node_greeting", text)
        return self.nodes["node_greeting"]

    def add_choice(self, node_id: str, choice: DialogChoice) -> None:
        nid = self._norm_node(node_id)
        node = self.nodes[nid]
        lid = self._norm_link(choice.link_id)
        if any(c.link_id == lid for c in node.choices):
            raise ValueError(f"Дубликат линка {lid} в {self.full_name}:{nid}")
        act_flag = int(bool(choice.active))
        node.choices.append(DialogChoice(
            link_id=lid,
            text=sanitize_text(choice.text),
            target=self._norm_node(choice.target),
            action=choice.action,
            active=act_flag,
            once=act_flag,
        ))

    def dlink_ref(self, node_id: str, link_id: str) -> str:
        return f"{self.full_name}:{self._norm_node(node_id)}:{self._norm_link(link_id)}"

    def add_topic(
        self,
        key: str,
        prompt: str,
        reply: str,
        options: list[tuple[str, str, str | None]],
        *,
        initial: bool = False,
        parent_node: str = "node_greeting",
    ) -> str:
        lid = self._norm_link(key)
        nid = self._norm_node(key)
        self.add_choice(parent_node, DialogChoice(
            link_id=lid,
            text=prompt,
            target=nid,
            action=None,
            active=1 if initial else 0,
        ))
        choices = []
        for idx, (ctext, ctarget, caction) in enumerate(options, 1):
            choices.append(DialogChoice(
                link_id=f"link_{key}_{idx}",
                text=ctext,
                target=ctarget,
                action=caction,
                active=1,
            ))
        self.add_node(nid, reply, choices)
        return self.dlink_ref(parent_node, lid)

    def add_subnode(
        self,
        key: str,
        reply: str,
        options: list[tuple[str, str, str | None]],
    ) -> str:
        nid = self._norm_node(key)
        choices = []
        for idx, (ctext, ctarget, caction) in enumerate(options, 1):
            choices.append(DialogChoice(
                link_id=f"link_{key}_{idx}",
                text=ctext,
                target=ctarget,
                action=caction,
                active=1,
            ))
        self.add_node(nid, reply, choices)
        return nid

    def ensure_exit(self, exit_text: str = "Пора идти. До встречи.", node_id: str = "node_greeting") -> None:
        nid = self._norm_node(node_id)
        node = self.nodes[nid]
        if not any(c.link_id == "link_exit" for c in node.choices):
            self.add_choice(nid, DialogChoice("link_exit", exit_text, "exit", None, active=1))

    def render(self) -> str:
        lines: list[str] = []
        for nid in self.order:
            node = self.nodes[nid]

            def _choice_rank(c: DialogChoice) -> int:
                if c.link_id == "link_exit":
                    return 4
                if c.link_id in ("link_store", "link_shipyard"):
                    return -1
                if "news" in c.link_id.lower() or "rumor" in c.link_id.lower():
                    return 2
                return 0

            ordered_choices = sorted(node.choices, key=_choice_rank)
            lines.append(f"<N {node.node_id}>")
            lines.append(f"<T {node.text}>")
            lines.append("")
            for ch in ordered_choices:
                if ch.target != "exit" and ch.target not in self.nodes:
                    raise ValueError(f"Неизвестная цель {ch.target} в {self.full_name}:{nid}:{ch.link_id}")
                lines.append(f"<L {ch.link_id},{ch.active},{ch.once},{ch.target}>")
                if ch.action:
                    lines.append(f"<A {ch.action}>")
                lines.append(f"<T {ch.text}>")
                lines.append("")
            lines.append("")
        return "\r\n".join(lines) + "\r\n"


@dataclass
class QuestStage:
    name: str
    callback: str = ""
    condition: bytes = b""


def cond_void() -> bytes:
    return b""


def cond_kill(person_id: str) -> bytes:
    raw = person_id.encode("ascii") + b"\0"
    return struct.pack("<HI", 0x0002, len(raw)) + raw


def cond_has_item(item_name: str, count: int = 1) -> bytes:
    raw = item_name.encode("ascii") + b"\0"
    return struct.pack("<HI", 0x0301, len(raw)) + raw + struct.pack("<I", count)


def cond_has_goods(goods_name: str, count: int) -> bytes:
    raw = goods_name.encode("ascii") + b"\0"
    return struct.pack("<HI", 0x0401, len(raw)) + raw + struct.pack("<I", count)


def cond_rank(min_rank: int) -> bytes:
    return struct.pack("<HI", 0x0C01, min_rank)


def cond_reputation(min_rep: int) -> bytes:
    return struct.pack("<HI", 0x1401, min_rep)


def cond_deliver(person_id: str, island_id: str) -> bytes:
    p_raw = person_id.encode("ascii") + b"\0"
    i_raw = island_id.encode("ascii")
    if len(i_raw) >= 72:
        raise ValueError(f"Слишком длинное имя острова: {island_id}")
    return struct.pack("<HI", 0x0003, len(p_raw)) + p_raw + struct.pack("<BI", 0x07, 72) + i_raw.ljust(72, b"\0")


def build_ql(stages: list[QuestStage]) -> bytes:
    if not stages:
        raise ValueError("Квестовая линия должна иметь хотя бы одну стадию")
    out = bytearray(struct.pack("<4I", 0, len(stages), 0, 0))
    for idx, st in enumerate(stages):
        nm = st.name.encode("ascii")
        cb = st.callback.encode("ascii")
        if len(nm) >= 128 or len(cb) >= 128:
            raise ValueError(f"Слишком длинное имя стадии или колбэка: {st.name} / {st.callback}")
        out += struct.pack("<II", len(st.condition), 0)
        out += nm.ljust(128, b"\0")
        out += cb.ljust(128, b"\0")
        out += st.condition
        if idx < len(stages) - 1:
            out += struct.pack("<I", 0)
    return bytes(out)


class GoldenReachStoryBuilder:
    """Главный сборщик сюжетных и диалоговых ресурсов «Корсары: Золотой Предел»."""

    def __init__(self, base_game: Path, target_game: Path):
        self.base = base_game.resolve()
        self.game = target_game.resolve()
        self.src = self.base / "RESOURCE"
        self.dst = self.game / "RESOURCE"

        self.files: dict[Path, bytes] = {}
        self.dialogs: dict[str, DialogBuilder] = {}
        self.actions: dict[str, list[str]] = {}
        self.quests: dict[str, list[QuestStage]] = {}
        self.records: dict[str, str] = {}
        self.npcs: dict[str, dict] = {}
        self.ships: dict[str, dict] = {}
        self.items_meta: dict[str, tuple[str, str, str]] = {}
        self.boot_commands: list[str] = []
        self.retired_npcs: list[str] = []
        self.renamed_stock_npcs: dict[str, tuple[str, str | None]] = {}  # pid -> (new_ru_name, optional_dlg_stem)
        self.cleanup_dialog_prefixes: set[str] = set()
        self.cleanup_stock_records: bool = True
        self.design_tags: dict[str, dict] = {}
        self.start_ship_name: str | None = None

        self._donor_npc_bytes = resolve_ci(self.src, "CHARACTERS/Jeremy Windem.mtx").read_bytes()
        self._donor_sea_bytes = resolve_ci(self.src, "CHARACTERS/Smugglers.mtx").read_bytes()
        self._donor_officer_bytes = resolve_ci(self.src, "CHARACTERS/Adam Mullen.mtx").read_bytes()
        self._ship_donors: dict[str, bytes] = {}

    def _get_ship_donor(self, ship_class: str) -> bytes:
        key = ship_class.lower()
        if key not in self._ship_donors:
            fname = SHIP_DONORS[key]
            self._ship_donors[key] = resolve_ci(self.src, f"SHIPS/{fname}").read_bytes()
        return self._ship_donors[key]

    def rename_item(self, item_id: str, desc_stem: str, ru_name: str, ru_desc: str) -> None:
        ru_name = sanitize_text(ru_name)
        ru_desc = sanitize_text(ru_desc)
        self.items_meta[item_id] = (desc_stem, ru_name, ru_desc)
        nme_src = resolve_ci(self.src, f"TEXTS/RUSSIAN/GOODS/ITEMS/{desc_stem}.nme")
        rel_dir = nme_src.parent.relative_to(self.src)
        stem = nme_src.stem
        self.files[rel_dir / f"{stem}.nme"] = ru_name.encode(CP)
        self.files[rel_dir / f"{stem}.txt"] = ru_desc.encode(CP)

    def set_item_text(self, desc_stem: str, ru_name: str | None, ru_desc: str | None) -> None:
        """Обновить .nme/.txt предмета в TEXTS/RUSSIAN/GOODS/ITEMS без привязки к item_id."""
        if ru_name is not None:
            nme_src = resolve_ci(self.src, f"TEXTS/RUSSIAN/GOODS/ITEMS/{desc_stem}.nme")
            self.files[nme_src.relative_to(self.src)] = sanitize_text(ru_name).encode(CP)
        if ru_desc is not None:
            txt_src = resolve_ci(self.src, f"TEXTS/RUSSIAN/GOODS/ITEMS/{desc_stem}.txt")
            self.files[txt_src.relative_to(self.src)] = sanitize_text(ru_desc).encode(CP)

    def set_ship_text(self, ship_stem: str, ru_desc: str) -> None:
        """Обновить описание корабля в TEXTS/RUSSIAN/GOODS/SHIPS/<ship_stem>.txt."""
        txt_src = resolve_ci(self.src, f"TEXTS/RUSSIAN/GOODS/SHIPS/{ship_stem}.txt")
        self.files[txt_src.relative_to(self.src)] = sanitize_text(ru_desc).encode(CP)

    def rename_start_ship(self, ru_name: str, ship_class: str | None = None) -> None:
        clean = sanitize_text(ru_name)
        enc = clean.encode(CP)
        if len(enc) >= 32:
            raise ValueError(f"Имя стартового корабля >= 32 байт: {clean!r}")
        self.start_ship_name = clean
        self.start_ship_class = ship_class.lower() if ship_class else None

    def add_ship(
        self,
        ship_id: str,
        ship_name: str,
        ship_class: str,
        hull: int | None = None,
        crew: int | None = None,
    ) -> str:
        ship_name = sanitize_text(ship_name)
        key = ship_class.lower()
        raw = bytearray(self._get_ship_donor(key))
        assert len(raw) == 792
        hp_max, hp_cur, _, crew_max, crew_min, crew_cur, _ = struct.unpack_from("<IIfIIIf", raw, 0x48)
        if key in NEW_SHIP_STATS:
            hp_max, crew_max, crew_min = NEW_SHIP_STATS[key]
            raw[40:72] = key.encode("ascii").ljust(32, b"\0")
        target_hp = hp_max if hull is None else max(100, min(hp_max, hull))
        target_crew = crew_max if crew is None else max(crew_min, min(crew_max, crew))
        enc_name = ship_name.encode(CP)
        if len(enc_name) >= 32:
            raise ValueError(f"Имя корабля >= 32 байт: {ship_name!r} ({len(enc_name)})")
        raw[8:40] = enc_name.ljust(32, b"\0")
        struct.pack_into(
            "<IIfIIIf", raw, 0x48,
            hp_max, target_hp, target_hp / hp_max,
            crew_max, crew_min, target_crew, target_crew / crew_max,
        )
        self.files[Path("SHIPS") / f"{ship_id}.shp"] = bytes(raw)
        self.ships[ship_id] = {
            "name": ship_name, "class": ship_class,
            "hp_max": hp_max, "hull": target_hp,
            "crew_max": crew_max, "crew_min": crew_min, "crew": target_crew,
        }
        return ship_id

    def add_npc(
        self,
        person_id: str,
        ru_name: str,
        model_cff: str,
        island: str = "",
        loc_type: str = "street",
        dialog: str = "common",
        playside: str = "england",
        ship_id: str = "",
        rank: int = 3,
        officer_role: int = -1,
        is_sea_captain: bool = False,
        skills: tuple[int, ...] | None = None,
    ) -> DialogBuilder | None:
        ru_name = sanitize_text(ru_name)
        enc_name = ru_name.encode(CP)
        enc_id = person_id.encode("ascii")
        enc_model = model_cff.encode("ascii")
        enc_ship = (f"{ship_id}.shp" if ship_id and not ship_id.endswith(".shp") else ship_id).encode("ascii")
        enc_dlg = (f"{dialog}.dlg" if dialog and not dialog.endswith(".dlg") else dialog).encode("ascii")
        enc_isl = island.encode("ascii")
        for label, val in (
            ("name", enc_name), ("id", enc_id), ("model", enc_model),
            ("ship", enc_ship), ("dlg", enc_dlg), ("island", enc_isl),
        ):
            if len(val) >= 32:
                raise ValueError(f"Поле {label} >= 32 байт у {person_id}: {val!r}")

        if is_sea_captain:
            raw = bytearray(self._donor_sea_bytes)
        elif officer_role >= 0:
            raw = bytearray(self._donor_officer_bytes)
        else:
            raw = bytearray(self._donor_npc_bytes)

        raw[0x58:0x78] = enc_name.ljust(32, b"\0")
        raw[0x78:0x98] = enc_id.ljust(32, b"\0")
        struct.pack_into("<I", raw, 0x0A8, PLAYSIDE_IDS[playside.lower()])
        struct.pack_into("<I", raw, 0x0AC, rank)
        struct.pack_into("<I", raw, 0x2B4, 2 if is_sea_captain else 0)
        raw[0x2C8:0x2E8] = enc_model.ljust(32, b"\0")
        raw[0x2E8:0x308] = enc_ship.ljust(32, b"\0")
        raw[0x308:0x328] = enc_dlg.ljust(32, b"\0")
        raw[0x348:0x368] = enc_isl.ljust(32, b"\0")
        struct.pack_into("<I", raw, 0x388, LOC_TYPE_IDS[loc_type.lower()])
        if skills is not None:
            for idx, sval in enumerate(skills[:9]):
                struct.pack_into("<I", raw, 0x734 + idx * 4, int(sval))
        struct.pack_into("<i", raw, 0x934, officer_role)

        self.files[Path("CHARACTERS") / f"{person_id}.mtx"] = bytes(raw)
        self.npcs[person_id] = {
            "name": ru_name, "model": model_cff, "island": island,
            "loc_type": loc_type, "dialog": dialog, "playside": playside,
            "ship": ship_id, "officer_role": officer_role, "is_sea_captain": is_sea_captain,
        }
        if dialog:
            return self.dialog(person_id, dialog)
        return None

    def add_sea_captain(
        self,
        person_id: str,
        ru_name: str,
        ship_id: str,
        ship_name: str,
        ship_class: str,
        hull: int | None = None,
        crew: int | None = None,
        playside: str = "pirate",
        rank: int = 4,
        model_cff: str = r"CHARACTERS\Pirat3.cff",
        skills: tuple[int, ...] = (3, 3, 4, 3, 3, 3, 3, 3, 3),
    ) -> tuple[str, str]:
        self.add_ship(ship_id, ship_name, ship_class, hull=hull, crew=crew)
        self.add_npc(
            person_id=person_id, ru_name=ru_name, model_cff=model_cff,
            island="", loc_type="sea", dialog="", playside=playside,
            ship_id=ship_id, rank=rank, is_sea_captain=True, skills=skills,
        )
        return person_id, ship_id

    def retire_stock_npc(self, person_id: str) -> None:
        if person_id not in self.retired_npcs:
            self.retired_npcs.append(person_id)
        self.cleanup_dialog_prefixes.add(person_id.lower())

    def rework_stock_npc(self, person_id: str, new_ru_name: str, dialog_name: str | None = None) -> DialogBuilder | None:
        """Переименовать стокового NPC прямо в .mtx и при необходимости создать для него полностью новый диалог .d."""
        clean = sanitize_text(new_ru_name)
        enc = clean.encode(CP)
        if len(enc) >= 32:
            raise ValueError(f"Новое имя >= 32 байт для {person_id}: {clean!r}")
        self.renamed_stock_npcs[person_id] = (clean, dialog_name)
        if dialog_name:
            self.cleanup_dialog_prefixes.add(person_id.lower())
            return self.dialog(person_id, dialog_name)
        return None

    def dialog(self, person_id: str, dialog_name: str = "common") -> DialogBuilder:
        key = f"{person_id}_{dialog_name}"
        if key not in self.dialogs:
            self.dialogs[key] = DialogBuilder(person_id, dialog_name)
        return self.dialogs[key]

    def action(self, name: str, *commands: str) -> str:
        if name in self.actions:
            raise ValueError(f"Дубликат экшена {name}")
        clean = [sanitize_text(c.strip()) for c in commands if c and c.strip()]
        self.actions[name] = clean
        return name

    def record(self, rec_id: str, title: str, body: str) -> str:
        full = f"{sanitize_text(title).strip()}\n\n{sanitize_text(body).strip()}\n"
        if rec_id in self.records and self.records[rec_id] != full:
            raise ValueError(f"Конфликт содержимого записи журнала {rec_id}")
        self.records[rec_id] = full
        return f'ADD Record "{rec_id}"'

    def quest_line(self, story_id: str, stages: list[QuestStage]) -> str:
        if story_id in self.quests:
            raise ValueError(f"Дубликат квестовой линии {story_id}")
        full_stages = [QuestStage("void")] + list(stages) + [QuestStage("void_end")]
        self.quests[story_id] = full_stages
        return story_id

    def sink_quest(self, story_id: str, enemies: list[tuple[str, str]], final_callback: str) -> str:
        stages: list[QuestStage] = []
        for idx, (stage_name, enemy_id) in enumerate(enemies):
            if idx < len(enemies) - 1:
                next_stage = enemies[idx + 1][0]
                step_cb = f"{story_id}_Step{idx + 1}"
                self.action(
                    step_cb,
                    f'SET_FOR Story_line "{story_id}" Quest "{next_stage}"',
                    'ADD Expirience "150"',
                )
                stages.append(QuestStage(stage_name, step_cb, cond_kill(enemy_id)))
            else:
                stages.append(QuestStage(stage_name, final_callback, cond_kill(enemy_id)))
        return self.quest_line(story_id, stages)

    def dlink_set(self, dlink_ref: str, state: int) -> str:
        return f'SET State "{int(bool(state))}" DLink "{dlink_ref}"'

    def register_tag(self, qid: str, **meta) -> None:
        self.design_tags[qid] = meta

    def _collect_all_dlinks(self) -> set[str]:
        all_links: set[str] = set()
        for dlg in self.dialogs.values():
            for nid, node in dlg.nodes.items():
                for ch in node.choices:
                    all_links.add(f"{dlg.full_name}:{nid}:{ch.link_id}")
        return all_links

    def _validate(self) -> None:
        all_dlinks = self._collect_all_dlinks()
        all_dlinks_lower = {x.lower() for x in all_dlinks}
        all_quests = {qid: {s.name for s in stages} for qid, stages in self.quests.items()}
        builtin_actions = {"STORE", "SHIPYARD"}

        for dlg in self.dialogs.values():
            for nid, node in dlg.nodes.items():
                if FORBIDDEN_CHARS & set(node.text):
                    raise ValueError(f"Запрещенный символ в {dlg.full_name}:{nid}")
                for ch in node.choices:
                    if FORBIDDEN_CHARS & set(ch.text):
                        raise ValueError(f"Запрещенный символ в {dlg.full_name}:{nid}:{ch.link_id}")
                    if ch.action and ch.action not in self.actions and ch.action not in builtin_actions:
                        raise ValueError(f"Отсутствует экшен {ch.action} из {dlg.full_name}:{nid}:{ch.link_id}")

        for act_name, cmds in self.actions.items():
            for line in cmds:
                if FORBIDDEN_CHARS & set(line):
                    raise ValueError(f"Запрещенный символ в экшене {act_name}: {line}")
                m_dl = re.search(r'DLink\s+"([^"]+)"', line)
                if m_dl:
                    ref = m_dl.group(1)
                    if ref.lower() not in all_dlinks_lower:
                        raise ValueError(f"Битый DLink {ref!r} в экшене {act_name}")
                m_rec = re.search(r'ADD\s+Record\s+"([^"]+)"', line)
                if m_rec:
                    rec = m_rec.group(1)
                    if rec not in self.records:
                        raise ValueError(f"Отсутствует запись журнала {rec!r} в экшене {act_name}")
                m_st = re.search(r'SET_FOR\s+Story_line\s+"([^"]+)"\s+Quest\s+"([^"]+)"', line)
                if m_st:
                    sid, stg = m_st.group(1), m_st.group(2)
                    if sid not in all_quests:
                        raise ValueError(f"Неизвестная Story_line {sid!r} в {act_name}")
                    if stg not in all_quests[sid]:
                        raise ValueError(f"Неизвестная стадия {stg!r} в {sid} (экшен {act_name})")
                m_lch = re.search(r'LAUNCH\s+Story_line\s+"([^"]+)"', line)
                if m_lch:
                    sid = m_lch.group(1)
                    if sid not in all_quests:
                        raise ValueError(f"LAUNCH неизвестной Story_line {sid!r} в {act_name}")
                m_per = re.search(r'SET_FOR\s+Person\s+"([^"]+)"\s+(Location|Dialog|Ship|Playside)', line)
                if m_per:
                    pid, kind = m_per.group(1), m_per.group(2)
                    if pid != "Nicolas Sharp" and pid not in self.npcs and pid not in self.retired_npcs:
                        try:
                            resolve_ci(self.src, f"CHARACTERS/{pid}.mtx")
                        except FileNotFoundError:
                            raise ValueError(f"Неизвестный Person {pid!r} в экшене {act_name}")
                    if kind == "Dialog":
                        m_d = re.search(r'Dialog\s+"([^"]+)"', line)
                        if m_d and pid in self.npcs:
                            dkey = f"{pid}_{m_d.group(1)}"
                            if dkey not in self.dialogs:
                                raise ValueError(f"Неизвестный диалог {dkey!r} в экшене {act_name}")

        for sid, stages in self.quests.items():
            for st in stages:
                if st.callback and st.callback not in self.actions:
                    raise ValueError(f"Неизвестный callback {st.callback!r} в {sid}:{st.name}")
                if len(st.condition) >= 6 and struct.unpack_from("<H", st.condition, 0)[0] == 0x0002:
                    plen = struct.unpack_from("<I", st.condition, 2)[0]
                    subj = st.condition[6 : 6 + plen - 1].decode("ascii")
                    if subj not in self.npcs:
                        raise ValueError(f"Неизвестная цель {subj!r} в квесте {sid}:{st.name}")

    def _build_interface_and_credits(self) -> None:
        """Полный ребрендинг interface.ini и credits.ini под 4 новые силы и «Корсары: Золотой Предел»."""
        iface_src = resolve_ci(self.src, "TEXTS/RUSSIAN/INI/interface.ini")
        txt = iface_src.read_bytes().decode(CP, "replace")

        replacements = [
            (r"(?m)^SeaDogsVersion\s*=.*$", "SeaDogsVersion\t\t=  "),
            (r"(?m)^MenuTitle\s*=.*$", "MenuTitle\t\t=  "),
            (r"(?m)^mapEnglish1\s*=.*$", "mapEnglish1\t\t= Синдикат"),
            (r"(?m)^mapPirates1\s*=.*$", "mapPirates1\t\t= Братство"),
            (r"(?m)^mapFrench1\s*=.*$", "mapFrench1\t\t= Лига"),
            (r"(?m)^mapSpanish1\s*=.*$", "mapSpanish1\t\t= Армада"),
            (r"(?m)^mapEnglish\s*=.*$", "mapEnglish\t\t= синдикатск"),
            (r"(?m)^mapPirates\s*=.*$", "mapPirates\t\t= корсарск"),
            (r"(?m)^mapFrench\s*=.*$", "mapFrench\t\t= лигийск"),
            (r"(?m)^mapSpanish\s*=.*$", "mapSpanish\t\t= армадск"),
            (r"(?m)^mapEngland\s*=.*$", "mapEngland\t\t= Золотому Синдикату"),
            (r"(?m)^mapPirate\s*=.*$", "mapPirate\t\t= Братству Туманов"),
            (r"(?m)^mapFrance\s*=.*$", "mapFrance\t\t= Лиге Маяков"),
            (r"(?m)^mapSpain\s*=.*$", "mapSpain\t\t= Железной Армаде"),
            (r"(?m)^mapAmerica\s*=.*$", "mapAmerica\t\t= Пятому Флагу"),
            (r"(?m)^Mapparammessage2\s*=.*$", "Mapparammessage2\t= Парус! Корсары Братства на горизонте!"),
            (r"(?m)^Mapparammessage4\s*=.*$", "Mapparammessage4\t= Нас атакуют корсары Братства!"),
            (r"(?m)^targetEnglish\s*=.*$", "targetEnglish\t\t= Синдикат,"),
            (r"(?m)^targetPirates\s*=.*$", "targetPirates\t\t= Братство,"),
            (r"(?m)^targetFrench\s*=.*$", "targetFrench\t\t= Лига,"),
            (r"(?m)^targetSpanish\s*=.*$", "targetSpanish\t\t= Армада,"),
            (r"(?m)^targetEnglishBoat\s*=.*$", "targetEnglishBoat\t= Синдиката"),
            (r"(?m)^targetPiratesBoat\s*=.*$", "targetPiratesBoat\t= Братства"),
            (r"(?m)^targetFrenchBoat\s*=.*$", "targetFrenchBoat\t= Лиги"),
            (r"(?m)^targetSpanishBoat\s*=.*$", "targetSpanishBoat\t= Армады"),
        ]
        for pat, rep in replacements:
            txt = re.sub(pat, rep, txt)

        self.files[iface_src.relative_to(self.src)] = sanitize_text(txt).encode(CP)

        credits_src = resolve_ci(self.src, "TEXTS/RUSSIAN/INI/credits.ini")
        credits_txt = (
            "КОРСАРЫ II: ЗОЛОТОЙ ПРЕДЕЛ\r\n\r\n"
            "Полная пересборка мира на движке Storm 1.0\r\n\r\n"
            "26 островов, 22 уникальных 3D-города и 9 осадных версий\r\n"
            "6 новых классов 3D-кораблей с 1024px PBR-текстурами\r\n"
            "17 обновленных 3D-интерьеров и 82 сглаженных 3D-персонажа\r\n"
            "4 новые морские державы и независимый путь Пятого Флага\r\n"
            "30 сюжетных миссий, 24 контракта, 5 концовок и 175 озвученных NPC\r\n\r\n"
            "Движок: Sea Dogs 1.061 (Storm 1.0)\r\n"
            "Сборка и авторский мир: Golden Reach Project (v4.0.1)\r\n"
        )
        self.files[credits_src.relative_to(self.src)] = sanitize_text(credits_txt).encode(CP)

    def render(self) -> None:
        self._validate()

        # 1. Записи журнала .rcd
        r_dir = Path("TEXTS/RECORDS")
        for rec_id, content in self.records.items():
            self.files[r_dir / f"{rec_id}.rcd"] = content.replace("\n", "\r\n").encode(CP)

        # 2. Экшены .a (жёсткий предел <= 760 байт!)
        a_dir = Path("ACTIONS")
        for act_name, lines in self.actions.items():
            enc = encode_action("\r\n".join(lines) + "\r\n")
            if len(enc) > 760:
                raise ValueError(f"Экшен {act_name}.a превышает лимит 760 байт: {len(enc)} байт")
            self.files[a_dir / f"{act_name}.a"] = enc

        # 3. Убираем мешающих стоковых квестовых NPC оригинала в void (island='', loc_type=0)
        for pid in self.retired_npcs:
            src_mtx = resolve_ci(self.src, f"CHARACTERS/{pid}.mtx")
            raw = bytearray(src_mtx.read_bytes())
            assert len(raw) == 2384
            raw[0x348:0x368] = b"\0" * 32
            struct.pack_into("<I", raw, 0x388, 0)
            self.files[src_mtx.relative_to(self.src)] = bytes(raw)

        # 4. Переименование и обновление диалогов стоковых NPC (губернаторы, трактирщики, торговцы, верфи!)
        for pid, (new_name, dlg_stem) in self.renamed_stock_npcs.items():
            src_mtx = resolve_ci(self.src, f"CHARACTERS/{pid}.mtx")
            raw = bytearray(src_mtx.read_bytes())
            assert len(raw) == 2384
            raw[0x58:0x78] = new_name.encode(CP).ljust(32, b"\0")
            if dlg_stem:
                enc_dlg = f"{dlg_stem}.dlg".encode("ascii")
                raw[0x308:0x328] = enc_dlg.ljust(32, b"\0")
            self.files[src_mtx.relative_to(self.src)] = bytes(raw)

        # 5. Переименование и апгрейд стартового корабля Principio.shp (новый 3D-класс gr_zlatokryl!)
        if self.start_ship_name:
            src_shp = resolve_ci(self.src, "SHIPS/Principio.shp")
            if getattr(self, "start_ship_class", None) and self.start_ship_class in NEW_SHIP_STATS:
                key = self.start_ship_class
                raw = bytearray(self._get_ship_donor(key))
                hp_max, crew_max, crew_min = NEW_SHIP_STATS[key]
                raw[40:72] = key.encode("ascii").ljust(32, b"\0")
                cur_crew = min(crew_max, max(crew_min, 45))
                struct.pack_into(
                    "<IIfIIIf", raw, 0x48,
                    hp_max, hp_max, 1.0,
                    crew_max, crew_min, cur_crew, cur_crew / crew_max,
                )
            else:
                raw = bytearray(src_shp.read_bytes())
            raw[8:40] = self.start_ship_name.encode(CP).ljust(32, b"\0")
            self.files[src_shp.relative_to(self.src)] = bytes(raw)

        # 6. Стартовый скрипт add_medallion.a
        boot_src = resolve_ci(self.src, "ACTIONS/add_medallion.a")
        boot_base = decode_action(boot_src.read_bytes()).rstrip("\r\n\0")
        boot_full = "\r\n".join([boot_base] + self.boot_commands) + "\r\n"
        boot_enc = encode_action(boot_full)
        if len(boot_enc) > 760:
            raise ValueError(f"add_medallion.a превышает лимит 760 байт: {len(boot_enc)} байт")
        self.files[a_dir / "add_medallion.a"] = boot_enc

        # 7. Квестовые линии .ql
        q_dir = Path("QUESTS")
        for sid, stages in self.quests.items():
            self.files[q_dir / f"{sid}.ql"] = build_ql(stages)

        # 8. Все диалоги .d + зеркало INI/DIALOGS/
        for dlg in self.dialogs.values():
            dlg.ensure_exit()
            payload = dlg.render().encode(CP)
            fname = f"{dlg.full_name}.d"
            try:
                rel_d = resolve_ci(self.src, f"DIALOGS/{fname}").relative_to(self.src)
            except FileNotFoundError:
                rel_d = Path("DIALOGS") / fname
            self.files[rel_d] = payload
            try:
                rel_ini_d = resolve_ci(self.src, f"INI/DIALOGS/{fname}").relative_to(self.src)
            except FileNotFoundError:
                rel_ini_d = Path("INI/DIALOGS") / rel_d.name
            self.files[rel_ini_d] = payload

        # 9. interface.ini & credits.ini
        self._build_interface_and_credits()

    def build(self) -> dict:
        if self.game == self.base or self.base in self.game.parents:
            raise ValueError("Целевая папка должна быть отдельной копией игры")
        if not (self.game / "ENGINE.exe").is_file() or not self.dst.is_dir():
            raise ValueError(f"Не найдена игровая копия: {self.game}")
        (self.dst / "SAVES").mkdir(exist_ok=True)
        self.render()

        written = 0
        for rel, payload in sorted(self.files.items(), key=lambda kv: kv[0].as_posix()):
            dst_path = self.dst / rel
            dst_path.parent.mkdir(parents=True, exist_ok=True)
            if not dst_path.is_file() or dst_path.read_bytes() != payload:
                tmp = dst_path.with_name(dst_path.name + ".gr-tmp")
                tmp.write_bytes(payload)
                tmp.replace(dst_path)
            written += 1

        # Полная очистка всех старых и лишних .d файлов 1-й части (DIALOGS/ и INI/DIALOGS/)
        # Все активные NPC кампании генерируют свои .d; мёртвые/дублирующие файлы 1-й части удаляются.
        keep_dialogs_lower = {
            rel.name.lower()
            for rel in self.files
            if rel.suffix.lower() == ".d"
        }
        removed_old_dialogs = 0
        for dsub in (self.dst / "DIALOGS", self.dst / "INI" / "DIALOGS"):
            if not dsub.is_dir():
                continue
            for p in list(dsub.glob("*.d")):
                if p.name.lower() not in keep_dialogs_lower:
                    try:
                        p.chmod(0o666)
                    except OSError:
                        pass
                    p.unlink()
                    removed_old_dialogs += 1

        # Очистка устаревших неиспользуемых записей журнала 1-й части в TEXTS/RECORDS/
        removed_old_records = 0
        if self.cleanup_stock_records:
            rec_dir = self.dst / "TEXTS" / "RECORDS"
            keep_rec_lower = {f"{rid}.rcd".lower() for rid in self.records}
            if rec_dir.is_dir():
                for p in list(rec_dir.glob("*.rcd")):
                    if p.name.lower() not in keep_rec_lower:
                        try:
                            p.chmod(0o666)
                        except OSError:
                            pass
                        p.unlink()
                        removed_old_records += 1

        return {
            "files_written": written,
            "npcs": len(self.npcs),
            "reworked_stock_npcs": len(self.renamed_stock_npcs),
            "retired_stock_npcs": len(self.retired_npcs),
            "removed_old_dialogs": removed_old_dialogs,
            "removed_old_records": removed_old_records,
            "ships": len(self.ships),
            "dialogs": len(self.dialogs),
            "actions": len(self.actions),
            "quests": len(self.quests),
            "records": len(self.records),
            "items_renamed": len(self.items_meta),
            "tags": self.design_tags,
        }
