"""Единый канонический атлас нового мира «Корсары: Золотой Предел» (26 островов, 4 новые силы, карта 2400x1800).

Карта 2400x1800 (в 4 раза больше площади оригинала 1200x900) разбита на нативную сетку 20x15 ячеек (каждая 120x120 px).
Индекс ячейки: cell = (y // 120) * 20 + (x // 120).
Координаты островов полностью новые (совершенно новая география: Западный Разлом, Архипелаг Маяков,
Вулканическая Дуга Железной Армады, Внутреннее Море Синдиката, Южный Туманный Пояс и Сердце Предела).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FactionSpec:
    slot: int           # 0..3 в движке (nations.idf)
    key: str            # england / pirate / france / spain (совместимость движка)
    ru_name: str        # Название новой силы
    ru_adj: str         # Прилагательное
    emblem: str         # compass / helm / lighthouse / cross
    primary_rgb: tuple[int, int, int]
    accent_rgb: tuple[int, int, int]
    arch_style: str     # synd / mist / leag / arma
    motto: str


FACTIONS: dict[int, FactionSpec] = {
    0: FactionSpec(
        slot=0,
        key="england",
        ru_name="Золотой Синдикат",
        ru_adj="Синдиката",
        emblem="compass",
        primary_rgb=(18, 86, 88),
        accent_rgb=(232, 188, 72),
        arch_style="synd",
        motto="Золото, компас и монополия проливов",
    ),
    1: FactionSpec(
        slot=1,
        key="pirate",
        ru_name="Братство Туманов",
        ru_adj="Братства",
        emblem="helm",
        primary_rgb=(36, 36, 44),
        accent_rgb=(212, 64, 52),
        arch_style="mist",
        motto="Тайные фарватеры и вольный флаг",
    ),
    2: FactionSpec(
        slot=2,
        key="france",
        ru_name="Лига Маяков",
        ru_adj="Лиги",
        emblem="lighthouse",
        primary_rgb=(28, 62, 122),
        accent_rgb=(236, 234, 224),
        arch_style="leag",
        motto="Свет башен и союз вольных полисов",
    ),
    3: FactionSpec(
        slot=3,
        key="spain",
        ru_name="Железная Армада",
        ru_adj="Армады",
        emblem="cross",
        primary_rgb=(122, 26, 28),
        accent_rgb=(228, 184, 74),
        arch_style="arma",
        motto="Бастионы из базальта и тяжёлые залпы",
    ),
}


@dataclass(frozen=True)
class IslandSpec:
    id: str                  # Ключ в islands_x.idf (первые 14 совместимы с ядром, +12 полностью новых!)
    ru_name: str             # Новое русское название острова/порта (без Ё, «», —)
    region: str              # Регион нового океана
    nation: int              # 0=Синдикат, 1=Братство, 2=Лига, 3=Армада, -1=Необитаемый/Тайный
    x: int                   # Пиксель X на карте 2400x1800
    y: int                   # Пиксель Y на карте 2400x1800
    fort_guns: int           # Кол-во орудий форта
    fort_lvl: int            # Уровень гарнизона
    pop: int                 # Базовый масштаб торговли
    city_id: str             # Имя .loc города (City_...) или ""
    arch_style: str          # synd / leag / arma / mist / ruins
    layout_variant: int      # 0..5 — уникальная 3D-планировка города в Blender!
    island_shape: str        # crescent / volcano / twin / plateau / atoll / spire
    island_radius: float     # Размер острова на карте (в пикселях)
    seed: int                # Детерминированный seed для 3D-геометрии и контура берега
    exports: tuple[str, ...]
    imports: tuple[str, ...]
    desc: str
    has_dead_version: bool = False
    is_major_shipyard: bool = False
    coast_template: str | None = None

    @property
    def map_cell(self) -> int:
        cx = max(0, min(19, self.x // 120))
        cy = max(0, min(14, self.y // 120))
        return cy * 20 + cx

    def map_cell_scaled(self, map_w: int, map_h: int) -> tuple[int, int, int]:
        sx = int(round(self.x * map_w / 2400.0))
        sy = int(round(self.y * map_h / 1800.0))
        cell_w = map_w // 20
        cell_h = map_h // 15
        cx = max(0, min(19, sx // cell_w))
        cy = max(0, min(14, sy // cell_h))
        return cy * 20 + cx, sx, sy


# 26 ПОЛНОСТЬЮ НОВЫХ ОСТРОВОВ ЗОЛОТОГО ПРЕДЕЛА (новая география 2400x1800)
# 0..19 покрывают базовые слоты движка (с новыми координатами, городами и именами),
# 20..25 — 6 дополнительных новых островов-колоний нового океана (итого 26 живых островов, 22 города + 4 тайных острова!)
ISLANDS: list[IslandSpec] = [
    # --- СЕВЕРО-ЗАПАД: Архипелаг Маяков (Лига Маяков, nation=2) ---
    IslandSpec(
        id="Belflor", ru_name="Фарос-Норд", region="Архипелаг Маяков", nation=2,
        x=310, y=260, fort_guns=34, fort_lvl=8, pop=120,
        city_id="City_IsleBelflor", arch_style="leag", layout_variant=0,
        island_shape="crescent", island_radius=54, seed=101,
        exports=("Silk", "Wine", "Linen"), imports=("Coffee", "Mahogany", "Spices"),
        desc="Северная столица Лиги Маяков. Мраморная гавань под трехъярусным маяком, где собираются картографы и вольные купцы.",
        has_dead_version=True, is_major_shipyard=True,
        coast_template="Belflor",
    ),
    IslandSpec(
        id="d'Orange", ru_name="Мыс Солярис", region="Архипелаг Маяков", nation=2,
        x=670, y=195, fort_guns=26, fort_lvl=7, pop=105,
        city_id="City_IsleDOrange", arch_style="leag", layout_variant=1,
        island_shape="plateau", island_radius=46, seed=102,
        exports=("Wine", "Fruits", "Wheat"), imports=("Rum", "Ebony", "Cinnamon"),
        desc="Солнечный террасный полис Лиги. Известен обсерваторией на скале и виноградниками у самой воды.",
        has_dead_version=True,
        coast_template="d'Orange",
    ),
    IslandSpec(
        id="Omory", ru_name="Белая Бухта", region="Архипелаг Маяков", nation=2,
        x=480, y=475, fort_guns=20, fort_lvl=5, pop=95,
        city_id="City_IsleOmory", arch_style="leag", layout_variant=2,
        island_shape="atoll", island_radius=42, seed=103,
        exports=("Linen", "Cotton", "Wheat"), imports=("Tobacco", "Gold", "Weapons"),
        desc="Тихая лагуна с меловыми утесами и верфями легких бригантин Лиги Маяков.",
        has_dead_version=True,
        coast_template="Omory",
    ),
    IslandSpec(
        id="Kerrat", ru_name="Сент-Астро", region="Архипелаг Маяков", nation=2,
        x=940, y=310, fort_guns=22, fort_lvl=6, pop=100,
        city_id="City_IsleTelKerrat", arch_style="leag", layout_variant=3,
        island_shape="twin", island_radius=44, seed=104,
        exports=("Silk", "Sandal", "Wine"), imports=("Sugar", "Wood", "Rum"),
        desc="Двойной остров, соединенный каменным виадуком. Форпост Лиги на границе с владениями Синдиката.",
        coast_template="Kerrat",
    ),
    IslandSpec(
        id="Tchia Hoa", ru_name="Порт-Верити", region="Архипелаг Маяков", nation=2,
        x=215, y=615, fort_guns=18, fort_lvl=5, pop=90,
        city_id="City_Tenuenaka", arch_style="leag", layout_variant=4,
        island_shape="crescent", island_radius=40, seed=105,
        exports=("Fruits", "Wood", "Linen"), imports=("Chocolate", "Coffee", "Silk"),
        desc="Западный приграничный порт Лиги, откуда уходят экспедиции в Туманный Пояс.",
        coast_template="Tchia Hoa",
    ),

    # --- СЕВЕРО-ВОСТОК И ЦЕНТР: Внутреннее Море Золотого Синдиката (nation=0) ---
    IslandSpec(
        id="Highrock", ru_name="Порт-Аурелия", region="Внутреннее Море", nation=0,
        x=1390, y=420, fort_guns=42, fort_lvl=9, pop=135,
        city_id="City_HighRock", arch_style="synd", layout_variant=0,
        island_shape="crescent", island_radius=58, seed=201,
        exports=("Spices", "Silk", "Tea"), imports=("Wood", "Wheat", "Rum"),
        desc="Главная торговая цитадель Золотого Синдиката. Здесь возвышается Биржа Компаса, а на рейде стоят лучшие фрегаты.",
        has_dead_version=True, is_major_shipyard=True,
        coast_template="Highrock",
    ),
    IslandSpec(
        id="Tendales", ru_name="Золотая Гавань", region="Внутреннее Море", nation=0,
        x=1760, y=260, fort_guns=38, fort_lvl=8, pop=125,
        city_id="City_Tendales", arch_style="synd", layout_variant=1,
        island_shape="plateau", island_radius=54, seed=202,
        exports=("Gold", "Coffee", "Tobacco"), imports=("Linen", "Wine", "Fruits"),
        desc="Богатейшая фактория северо-востока с двойной стеной бастионов и сухими доками Синдиката.",
        has_dead_version=True, is_major_shipyard=True,
        coast_template="Tendales",
    ),
    IslandSpec(
        id="DeadIsland", ru_name="Форт-Казначей", region="Внутреннее Море", nation=0,
        x=1580, y=690, fort_guns=28, fort_lvl=7, pop=105,
        city_id="City_DeadIsland", arch_style="synd", layout_variant=2,
        island_shape="twin", island_radius=46, seed=203,
        exports=("Mahogany", "Sugar", "Rum"), imports=("Silk", "Wine", "Chocolate"),
        desc="Укрепленный складской остров в центре архипелага, через который идут конвои с пряностями.",
        has_dead_version=True,
        coast_template="Deadisland",
    ),
    IslandSpec(
        id="Itkal", ru_name="Остров Компаса", region="Внутреннее Море", nation=0,
        x=2110, y=440, fort_guns=24, fort_lvl=6, pop=100,
        city_id="City_ItkalIsland", arch_style="synd", layout_variant=3,
        island_shape="spire", island_radius=44, seed=204,
        exports=("Cinnamon", "Coffee", "Cotton"), imports=("Wood", "Wheat", "Wine"),
        desc="Восточный аванпост Золотого Синдиката у Внешнего Течения. Славится верфью быстроходных корветов.",
        coast_template="Itkal",
    ),
    IslandSpec(
        id="GR_Birse", ru_name="Порт-Меркурий", region="Внутреннее Море", nation=0,
        x=1190, y=185, fort_guns=26, fort_lvl=6, pop=110,
        city_id="City_GR_Birse", arch_style="synd", layout_variant=4,
        island_shape="atoll", island_radius=44, seed=205,
        exports=("Rum", "Sugar", "Tobacco"), imports=("Silk", "Ebony", "Spices"),
        desc="Северный торговый узел Синдиката на перекрестке ветров, окруженный коралловым рифом.",
        coast_template="Highrock",
    ),
    IslandSpec(
        id="GR_Crown", ru_name="Скала Акционеров", region="Внутреннее Море", nation=0,
        x=2160, y=795, fort_guns=30, fort_lvl=7, pop=100,
        city_id="City_GR_Crown", arch_style="synd", layout_variant=5,
        island_shape="plateau", island_radius=48, seed=206,
        exports=("Ebony", "Mahogany", "Wood"), imports=("Wine", "Linen", "Coffee"),
        desc="Восточная крепость Синдиката, охраняющая судоходные проливы от флотилий Железной Армады.",
        coast_template="Tendales",
    ),

    # --- ЮГО-ВОСТОК: Вулканическая Дуга Железной Армады (nation=3) ---
    IslandSpec(
        id="avilia", ru_name="Бастион Вулкан", region="Вулканическая Дуга", nation=3,
        x=1980, y=1260, fort_guns=44, fort_lvl=9, pop=130,
        city_id="City_GrandaAvilia", arch_style="arma", layout_variant=0,
        island_shape="volcano", island_radius=60, seed=301,
        exports=("Weapons", "Ebony", "Rum"), imports=("Wheat", "Fruits", "Linen"),
        desc="Цитадель Железной Армады у подножия дымящегося конуса. Черный базальт стен и сорок четыре орудия на бастионах.",
        has_dead_version=True, is_major_shipyard=True,
        coast_template="Avilia",
    ),
    IslandSpec(
        id="Ballena", ru_name="Сан-Ферро", region="Вулканическая Дуга", nation=3,
        x=1590, y=1180, fort_guns=36, fort_lvl=8, pop=120,
        city_id="City_IslaBallena", arch_style="arma", layout_variant=1,
        island_shape="crescent", island_radius=54, seed=302,
        exports=("Chocolate", "Sugar", "Tobacco"), imports=("Silk", "Wood", "Wine"),
        desc="Главная арсенальная гавань Армады с литейными мастерскими и мощными линкорами на рейде.",
        has_dead_version=True, is_major_shipyard=True,
        coast_template="Ballena",
    ),
    IslandSpec(
        id="sinistra", ru_name="Крепость Алого Креста", region="Вулканическая Дуга", nation=3,
        x=1840, y=1560, fort_guns=32, fort_lvl=7, pop=105,
        city_id="City_CostaSinistra", arch_style="arma", layout_variant=2,
        island_shape="spire", island_radius=50, seed=303,
        exports=("Cinnamon", "Coffee", "Gold"), imports=("Wheat", "Cotton", "Wood"),
        desc="Юго-восточный форт-монастырь Армады, возведенный на отвесной скале над проливом Штормов.",
        has_dead_version=True,
        coast_template="sinistra",
    ),
    IslandSpec(
        id="Caimano", ru_name="Порт-Базальт", region="Вулканическая Дуга", nation=3,
        x=1360, y=1480, fort_guns=26, fort_lvl=6, pop=95,
        city_id="City_IslaElKaimano", arch_style="arma", layout_variant=3,
        island_shape="volcano", island_radius=46, seed=304,
        exports=("Mahogany", "Tobacco", "Rum"), imports=("Silk", "Wine", "Fruits"),
        desc="Военная фактория Армады с узким скальным входом в бухту, удобным для обороны.",
        coast_template="Caimano",
    ),
    IslandSpec(
        id="GR_Caldera", ru_name="Кальдера Железа", region="Вулканическая Дуга", nation=3,
        x=2190, y=1540, fort_guns=34, fort_lvl=8, pop=100,
        city_id="City_GR_Caldera", arch_style="arma", layout_variant=4,
        island_shape="volcano", island_radius=50, seed=305,
        exports=("Gold", "Ebony", "Cinnamon"), imports=("Wheat", "Linen", "Fruits"),
        desc="Крайний юго-восточный оплот Железной Армады, охраняющий подступы к далеким рифам.",
        coast_template="Ballena",
    ),

    # --- ЮГО-ЗАПАД: Туманный Пояс Братства Туманов (nation=1) ---
    IslandSpec(
        id="Gray Sails", ru_name="Приют Туманов", region="Туманный Пояс", nation=1,
        x=430, y=1290, fort_guns=32, fort_lvl=8, pop=130,
        city_id="City_GraySails", arch_style="mist", layout_variant=0,
        island_shape="crescent", island_radius=56, seed=401,
        exports=("Rum", "Gold", "Spices"), imports=("Wood", "Wheat", "Linen"),
        desc="Сердце Братства Туманов. Скрытая за стеной скал вольная гавань, где правят Совет Лоцманов и кодекс капитанов.",
        is_major_shipyard=True,
        coast_template="Gray Sails",
    ),
    IslandSpec(
        id="Shark Island", ru_name="Риф Вольных Парусов", region="Туманный Пояс", nation=1,
        x=820, y=1460, fort_guns=28, fort_lvl=7, pop=120,
        city_id="City_SharkIsland", arch_style="mist", layout_variant=1,
        island_shape="twin", island_radius=50, seed=402,
        exports=("Tobacco", "Rum", "Silk"), imports=("Wheat", "Fruits", "Wood"),
        desc="Многоярусная пиратская бухта между двух зубцов скал. Здесь чинят самые быстрые шхуны и корветы архипелага.",
        is_major_shipyard=True,
        coast_template="Shark Island",
    ),
    IslandSpec(
        id="GR_Blackreef", ru_name="Черная Лагуна", region="Туманный Пояс", nation=1,
        x=245, y=1545, fort_guns=24, fort_lvl=6, pop=110,
        city_id="City_GR_Blackreef", arch_style="mist", layout_variant=2,
        island_shape="atoll", island_radius=46, seed=403,
        exports=("Chocolate", "Coffee", "Rum"), imports=("Linen", "Wine", "Cotton"),
        desc="Дальняя контрабандная база Братства на юго-западном краю карты, окруженная коварными банками.",
        coast_template="Omory",
    ),
    IslandSpec(
        id="GR_Wreckbay", ru_name="Бухта Обломков", region="Туманный Пояс", nation=1,
        x=675, y=1040, fort_guns=22, fort_lvl=6, pop=105,
        city_id="City_GR_Wreckbay", arch_style="mist", layout_variant=3,
        island_shape="spire", island_radius=44, seed=404,
        exports=("Wood", "Mahogany", "Rum"), imports=("Wine", "Silk", "Spices"),
        desc="Скалистая стоянка охотников за кладами, построенная из корпусов старых галеонов.",
        coast_template="d'Orange",
    ),

    # --- ЦЕНТР И СПОРНЫЕ ПРОЛИВЫ: Новые Вольные Города и Секретные Острова ---
    IslandSpec(
        id="GR_Meridian", ru_name="Форт Меридиан", region="Сердце Предела", nation=2,
        x=990, y=735, fort_guns=30, fort_lvl=7, pop=115,
        city_id="City_GR_Meridian", arch_style="leag", layout_variant=5,
        island_shape="plateau", island_radius=48, seed=501,
        exports=("Silk", "Wine", "Coffee"), imports=("Gold", "Rum", "Wood"),
        desc="Нейтральный торговый порт на перекрестке всех четырех флотов, под протекторатом Лиги Маяков.",
        coast_template="Avilia",
    ),
    IslandSpec(
        id="GR_Siren", ru_name="Остров Сирен", region="Сердце Предела", nation=1,
        x=1145, y=1110, fort_guns=20, fort_lvl=5, pop=95,
        city_id="City_GR_Siren", arch_style="mist", layout_variant=4,
        island_shape="crescent", island_radius=42, seed=502,
        exports=("Sandal", "Cinnamon", "Fruits"), imports=("Wheat", "Rum", "Weapons"),
        desc="Поющий ветрами остров на границе Армады и Братства, славящийся тайными аукционами карт.",
        coast_template="Belflor",
    ),

    # --- 4 ТАЙНЫХ / НЕОБИТАЕМЫХ ОСТРОВА ЭКСПЕДИЦИЙ И ФИНАЛА (nation=-1) ---
    IslandSpec(
        id="Telltak", ru_name="Грот Первооткрывателей", region="Сердце Предела", nation=-1,
        x=1225, y=875, fort_guns=0, fort_lvl=0, pop=50,
        city_id="Grot", arch_style="ruins", layout_variant=0,
        island_shape="spire", island_radius=38, seed=601,
        coast_template="Telltak",
        exports=(), imports=(),
        desc="Затерянный каменный грот в самом сердце Золотого Предела. По легендам, здесь скрыт вход в Архив Первооткрывателей.",
    ),
    IslandSpec(
        id="Emuno", ru_name="Атолл Заката", region="Западный Разлом", nation=-1,
        x=190, y=975, fort_guns=0, fort_lvl=0, pop=40,
        city_id="", arch_style="ruins", layout_variant=0,
        island_shape="atoll", island_radius=36, seed=602,
        coast_template="Emuno",
        exports=(), imports=(),
        desc="Пустынный коралловый атолл на краю Западного Разлома, где находят обломки древних каравелл.",
    ),
    IslandSpec(
        id="Inachetla", ru_name="Пик Буревестника", region="Северные Течения", nation=-1,
        x=1485, y=165, fort_guns=0, fort_lvl=0, pop=40,
        city_id="", arch_style="ruins", layout_variant=0,
        island_shape="spire", island_radius=36, seed=603,
        exports=(), imports=(),
        coast_template="Inachetla",
        desc="Неприступный скальный шпиль на крайнем севере, ориентир для прорывов сквозь шторм.",
    ),
    IslandSpec(
        id="Aliando", ru_name="Кольцо Кораллов", region="Южные Рифы", nation=-1,
        x=1030, y=1665, fort_guns=0, fort_lvl=0, pop=40,
        city_id="", arch_style="ruins", layout_variant=0,
        island_shape="atoll", island_radius=38, seed=604,
        coast_template="Aliando",
        exports=(), imports=(),
        desc="Кольцеобразный необитаемый риф на крайнем юге, место тайных встреч контрабандистов.",
    ),
]
