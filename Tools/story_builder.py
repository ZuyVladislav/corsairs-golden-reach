"""Генератор полной авторской кампании «Корсары: Золотой Предел» (Sea Dogs 1.061).

Создаёт с нуля весь нарратив нового 26-островного архипелага:
- Полный ребрендинг 7 стоковых правителей (включая Beltrop -> Архилоцман Корвин Вейл),
  11 трактирщиков (включая Jeremy Windem -> Олдрик Крейн), всех торговцев и верфей.
- Заселение всех 7 совершенно новых островов (GR_Birse, GR_Crown, GR_Caldera,
  GR_Blackreef, GR_Wreckbay, GR_Meridian, GR_Siren) трактирщиками, торговцами и верфями.
- 4 вербуемых офицера-соратника (по одному от каждой силы).
- 30 основных сюжетных миссий (GR_M01..GR_M30), 3 Кольца Звёздной Астролябии,
  Архив Первооткрывателей в новом 3D-Гроте и 5 уникальных концовок (включая Пятый Флаг!).
- 24 побочных контракта (GR_S01..GR_S24) — 14 морских боёв + 10 торговых заказов.
- 100% локализация interface.ini и credits.ini под 4 новые силы + Пятый Флаг.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
for p in (str(SCRIPT_DIR), str(ROOT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from Design.WorldAtlas import FACTIONS, ISLANDS
from Design.LoreAndDialogs import build_citizen_dialog, enrich_all_dialogs_and_records
from story_sdk import (
    GoldenReachStoryBuilder,
    DialogChoice,
    QuestStage,
    cond_has_goods,
    cond_kill,
)

CORVETTE_REWARD_NAME = "Стрела Предела"


# Стоковые квестовые NPC оригинала, которых убираем в void (0 следов старого сюжета 2000 года!)
RETIRED_STOCK_NPCS = [
    "Albrecht Zalpfer", "Eugene Huckster", "Jacon Ashton", "Julius Ironcast",
    "Old Fencer", "Old Sailor", "Old Gunner", "Roberto Gorrando",
    "Bartholomew Olster", "Catalina", "Andreas Fickler", "Gavrila Dubinin",
    "Maugis Saubruic", "Beuve Hainault", "Ronald The Lawer", "Philippe Vilene",
    "Alex Bigot", "Dreyfus the Fuse", "Jaque Dullarse", "William the Marlinespike",
    "Irvine Godson", "Galien Bracieux", "Pablo Loco", "Raymnod Ibelin",
    "Hugo Lumbermill", "James Callow", "Adam Mullen", "Andrew Shoo",
    "Padre Ignacio", "Artois de Moulette", "Diego Salvatore", "Edmundo Marques",
    "Maurikio Camentata", "Billy - Town Guard", "Theodore",
    # Дополнительные остатки 1-й части (старые квесты/инквизиция/работорговля/осады/несуществующие острова)
    "Pegleg Berquist", "Vivienne Bordue", "Julio Nederedas",
    "English Guard", "French Guard", "Spanish Guard",
    "Priest", "Inquisitor", "Slave-driver", "Beggar", "Henry Malcolm",
]


def _setup_items_and_stock_cast(c: GoldenReachStoryBuilder) -> dict:
    """Переименовываем артефакты, стартовый корабль, всех правителей, трактирщиков, торговцев и верфи."""
    c.rename_start_ship("Златокрыл", ship_class="gr_zlatokryl")

    # 1. Новые названия артефактов и документов Золотого Предела
    items = [
        ("Medallion", "Medallion", "Астролябия Разлома",
         "Старинная бронзовая астролябия, уцелевшая на борту 'Златокрыла' после шторма в Западном Разломе. На ободе не хватает трех золотых колец."),
        ("Piece of treasure map", "First_map", "Северное Кольцо Астролябии",
         "Первое золотое кольцо Звездной Астролябии, добытое у Пика Буревестника. Выгравированы широты Архипелага Маяков."),
        ("Another piece of treasure map", "Second_map", "Западное Кольцо Астролябии",
         "Второе золотое кольцо Астролябии, отбитое у эскадры призраков близ Атолла Заката."),
        ("False piece of treasure map", "False_map", "Южное Кольцо Астролябии",
         "Третье золотое кольцо с гравировкой подводных рифов Кольца Кораллов."),
        ("Treasure map", "map", "Звездная Астролябия Предела",
         "Полностью собранная Звездная Астролябия Первооткрывателей. Указывает чистый фарватер к Гроту Первооткрывателей."),
        ("Map of Shark Island", "Shark_map", "Лоция Сердца Предела",
         "Секретная лоция течений вокруг Грота Первооткрывателей и Форта Меридиан."),
        ("Malcolm Sharp's Diary", "Diary", "Кодекс Первооткрывателей",
         "Древний судовой кодекс из Архива в Гроте Первооткрывателей с картами ветров и проходов из Золотого Предела."),
        ("English Letter of Marque", "E_marque", "Хартия Золотого Синдиката",
         "Акционерный патент Биржи Компаса, дающий права старшего капитана Золотого Синдиката."),
        ("French Letter of Marque", "F_marque", "Патент Лиги Маяков",
         "Официальная хартия Верховного Консула Фарос-Норда и вольных полисов Лиги Маяков."),
        ("Spanish Letter of Marque", "S_marque", "Грамота Железной Армады",
         "Воинский указ Великого Командора Бастиона Вулкан, открывающий арсеналы Железной Армады."),
        ("Letter of Marque for Lumbermill", "Lumbermill_marque", "Знак Совета Туманов",
         "Медный медальон со штурвалом от Архилоцмана Корвина Вейла — пропуск в любой порт Братства Туманов."),
        ("Malcolm Sharp's Flag", "flag", "Знамя Пятого Флага",
         "Новый золотой вымпел Вольной Флотилии Предела, объединяющий капитанов вне диктата четырех держав."),
        ("Note", "Note", "Шифровка Биржи",
         "Запечатанный пакет Биржи Компаса с координатами мятежного рейдера у Порт-Меркурия."),
        ("Beltrop's Note", "Beltrop_note", "Лоцманская Метка",
         "Знак доверия Братства Туманов для прохода сквозь рифы Бухты Обломков и Черной Лагуны."),
        ("French Secret Documents", "French_Secret_docs", "Звездные Таблицы Соляриса",
         "Астрономические таблицы обсерватории Мыса Солярис, вычисляющие положение Грота Первооткрывателей."),
        ("Logbook of 'Nemesis'", "Nemesis_log", "Реестр Кальдеры",
         "Опись военных поставок и тайных маршрутов ренегата адмирала Виктора Кранца."),
        ("Ultimatum", "Ultimatum", "Ультиматум Проливов",
         "Требование Совета Предела о снятии блокады с центральных проливов архипелага."),
    ]
    for iid, stem, rname, rdesc in items:
        c.rename_item(iid, stem, rname, rdesc)

    # 1б. Зачистка всех оставшихся описаний предметов и кораблей от следов 1-й части
    legacy_items_clean = [
        ("Araines_ring", "Перстень Капитана",
         "Тяжелый золотой перстень с морским компасом, найденный среди трофеев в проливах Золотого Предела."),
        ("Bijou_note", "Депеша Консула",
         "Запечатанная депеша Консула Селины Делакруа из Фарос-Норда для обсерватории Мыса Солярис."),
        ("Black_mark", "Метка Совета Туманов",
         "Выжженный на пергаменте знак Совета Лоцманов -- суровое предупреждение нарушителям кодекса Братства."),
        ("bottle_rum", "Бутылка Рома",
         "Крепкий душистый ром Золотого Предела, купленный в таверне Порт-Аурелии."),
        ("bottle_wine", "Бутылка Вина",
         "Бутыль выдержанного вина из погребов Лиги Маяков."),
        ("Brin_letter", "Депеша Адмирала Грейвса",
         "Запечатанный приказ Адмирала Харлана Грейвса из Золотой Гавани о патрулировании Внутреннего Моря."),
        ("Bromont_note", "Донесение Лиги",
         "Тайное донесение разведчика Лиги Маяков о движении эскадр в центральных проливах."),
        ("Camentata_letter", "Записка контрабандиста",
         "Мятая записка с шифрованными координатами тайной бухты в Туманном Поясе."),
        ("cannons", "Крепостные Орудия",
         "Тяжелые 48-фунтовые крепостные пушки с бастионов Белой Бухты. Слишком массивны для обычных портов корабля."),
        ("crystal", "Горный Хрусталь",
         "Прозрачный горный хрусталь для шлифовки линз маяков и навигационных приборов Золотого Предела."),
        ("dagger", "Золоченый Кинжал",
         "Старинный кортик из закаленной стали, украшенный золотом и гранеными рубинами мастеров Вулканической Дуги."),
        ("F_ring", "Фамильный Перстень",
         "Изящное серебряное кольцо с жемчужиной -- памятная реликвия капитанов Архипелага Маяков."),
        ("Grass", "Целебные Травы Предела",
         "Пучок редких горных трав с вулканических склонов, из которых судовые лекари готовят настойки."),
        ("Idol", "Золотой Идол Первооткрывателей",
         "Тяжелая золотая статуэтка древних мореходов, найденная у подводных рифов Золотого Предела."),
        ("lubber_head", "Черная Метка Братства",
         "Трофейный знак поверженного капитана-ренегата, добытый в водах Приюта Туманов."),
        ("McMellon_first", "Сводка Разведки Предела",
         "Срочная сводка о переброске флотов в центральных проливах Золотого Предела."),
        ("McMellon_second", "Приказ Совета Капитанов",
         "Послание вольных капитанов с призывом собраться в гавани Порт-Аурелии."),
        ("Medallion_2", "Астролябия Разлома (с кольцами)",
         "Древняя бронзовая астролябия Первооткрывателей с сияющей гравировкой звездного неба Золотого Предела."),
        ("Mercadal_to_muntral", "Приказ Командора",
         "Воинское предписание Великого Командора Родриго де Вальдеса из Бастиона Вулкан в арсенал Сан-Ферро."),
        ("mortons_to_beltrop", "Письмо Биржи Братству",
         "Закрытое послание Директора Кассиана Ворна Архилоцману Корвину Вейлу о перемирии в проливах."),
        ("Mortons_to_Brin", "Директива Синдиката",
         "Официальный циркуляр Биржи Компаса для Адмирала Харлана Грейвса в Золотой Гавани."),
        ("Promissory", "Вексель Биржи",
         "Именной торговый вексель, заверенный печатью конторы Фарос-Норда."),
        ("sack", "Мешок с товаром",
         "Плотно перевязанный холщовый мешок с образцами груза из складов Золотой Гавани."),
        ("Sertificate", "Грамота Союза",
         "Торжественное свидетельство о союзе, скрепленное печатью ратуши Фарос-Норда."),
        ("Sketches", "Чертежи Корабела",
         "Детальные чертежи парусов и рангоута, выполненные лучшими мастерами верфей Золотого Предела."),
        ("Spyglass_1", "Потертая Подзорная Труба",
         "Медная подзорная труба, уцелевшая в каюте 'Златокрыла' после прорыва сквозь Западный Разлом. Помогает разглядеть флаги и силуэты кораблей на горизонте."),
        ("T_wood", "Редкая Древесина Предела",
         "Прочная благородная древесина из дальних бухт архипелага, высоко ценимая мастерами-корабелами."),
        ("Treasure_map", "Старинная Лоция",
         "Выцветшая карта морских течений Золотого Предела с пометками о тайных якорных стоянках."),
    ]
    for stem, rname, rdesc in legacy_items_clean:
        c.set_item_text(stem, rname, rdesc)

    legacy_ships_clean = [
        ("battleship",
         "Мощный боевой линкор первого ранга. Такие громадные суда составляют основу ударных эскадр четырех держав Золотого Предела и несут сокрушительную бортовую артиллерию."),
        ("caravel",
         "Проворное и мореходное парусное судно, любимое исследователями и купцами Золотого Предела. Отлично держит волну в узких проливах и на открытой воде."),
        ("galleon",
         "Тяжелый и надежный грузовой галеон, способный перевозить огромные партии пряностей и золота через Внутреннее Море. Из-за грузности требует умелого прикрытия."),
        ("nBilander",
         "Улучшенный быстроходный биландер верфей Лиги Маяков. Корабелы облегчили рангоут и расширили трюм, сделав его идеальным для рейсов между островами."),
        ("ncaravel",
         "Модернизированная каравелла с усиленным корпусом и вместительным трюмом. Создана для дальних торговых переходов между четырьмя регионами архипелага."),
        ("VFrigat",
         "Быстрый и маневренный военный фрегат, гордость флотов Золотого Предела. Сочетает высокую скорость с мощным залпом и опасен даже для линейных кораблей."),
        ("wargalleon",
         "Тяжеловооруженный военный галеон с усиленной обшивкой и многочисленной командой. Настоящая плавучая батарея, незаменимая при штурме береговых фортов."),
    ]
    for sstem, sdesc in legacy_ships_clean:
        c.set_ship_text(sstem, sdesc)

    for pid in RETIRED_STOCK_NPCS:
        c.retire_stock_npc(pid)

    # 2. Переименование и чистые диалоги 6 Fake-двойников губернаторов (на случай осад/захватов городов движком!)
    for fake_id, new_nm, port_ru in [
        ("Fake Mortons",    "Директор Кассиан Ворн",   "Порт-Аурелии"),
        ("Fake Brin",       "Адмирал Харлан Грейвс",   "Золотой Гавани"),
        ("Fake de Bijou",   "Консул Селина Делакруа",  "Фарос-Норда"),
        ("Fake Montferrat", "Магистр Анри Валуа",      "Мыса Солярис"),
        ("Fake Mercadal",   "Командор Родриго Вальдес","Бастиона Вулкан"),
        ("Fake Muntral",    "Кастелян Альваро Кортес", "Сан-Ферро"),
    ]:
        fb = c.rework_stock_npc(fake_id, new_nm, "common")
        fb.ensure_greeting(
            f"Гарнизон {port_ru} сложил оружие, капитан Шарп. Я {new_nm}. "
            f"Город в вашей власти -- распоряжайтесь им с честью в водах Золотого Предела."
        )

    # 2б. Переименование 9 комендантов фортов с английского "Fort Commandant" на русский
    for fort_pid in (
        "E_Highrock", "E_Tendales", "E_deadisland",
        "F_Belflor", "F_Omory", "F_Orange",
        "S_GA", "S_Ballena", "S_Caimano",
    ):
        c.rework_stock_npc(fort_pid, "Комендант форта", None)

    # 3. 7 главных лидеров держав + Гектор Флинт (бывший Olaf Ulsson) — 100% новые имена и новые диалоги!
    d = {}
    d["vorn"] = c.rework_stock_npc("Samuel Mortons", "Директор Кассиан Ворн", "Common")
    d["vorn"].ensure_greeting(
        "Добро пожаловать в Биржу Компаса, капитан Шарп. Я Кассиан Ворн, Директор Золотого Синдиката. "
        "В Золотом Пределе побеждает не тот, кто громче стреляет, а тот, кто держит проливы и слово."
    )

    d["graves"] = c.rework_stock_npc("John Clifford Brin", "Адмирал Харлан Грейвс", "Common")
    d["graves"].ensure_greeting(
        "Здравия желаю, капитан. Я Адмирал Харлан Грейвс, хранитель Золотой Гавани и флота Синдиката. "
        "Мои сухие доки работают день и ночь, но пираты и Армада не дают конвоям покоя."
    )

    d["selina"] = c.rework_stock_npc("Francois de Bijou", "Консул Селина Делакруа", "Common")
    d["selina"].ensure_greeting(
        "Свет маяков да хранит ваш киль, капитан Шарп. Я Консул Селина Делакруа из Фарос-Норда. "
        "Лига Маяков ценит умных мореходов больше, чем грубую силу. Что привело вас к нам?"
    )

    d["valois"] = c.rework_stock_npc("Nicolas de Montferrat", "Магистр Анри Валуа", "common")
    d["valois"].ensure_greeting(
        "Приветствую в обсерватории Мыса Солярис, капитан. Я Магистр Анри Валуа, главный картограф Лиги Маяков. "
        "Звезды над Золотым Пределом движутся не так, как в Старом Свете, но расчет не лжет."
    )

    d["valdes"] = c.rework_stock_npc("Ricardo Ferrer de Mercadal", "Командор Родриго Вальдес", "Common")
    d["valdes"].ensure_greeting(
        "Вы стоите в цитадели Бастиона Вулкан, капитан. Я Великий Командор Родриго де Вальдес, глава Железной Армады. "
        "Говорите прямо и без уверток: чем вы полезны нашим бастионам?"
    )

    d["cortes"] = c.rework_stock_npc("Guilabertus de Muntral", "Кастелян Альваро Кортес", "common")
    d["cortes"].ensure_greeting(
        "Сан-Ферро -- кузница Железной Армады, капитан. Я Кастелян Альваро де Кортес. "
        "Если ваш корабль крепок, а порох сух, у моих арсеналов найдется достойное дело."
    )

    d["corvin"] = c.rework_stock_npc("Desmond Ray Beltrop", "Архилоцман Корвин Вейл", "common")
    d["corvin"].ensure_greeting(
        "Проходи к столу, Шарп. Я Корвин Вейл, Архилоцман Братства Туманов. "
        "Не смотри на мою повязку -- одним глазом я вижу на три лиги дальше любого адмирала Синдиката. "
        "Здесь, в Зале Совета Приюта Туманов, решают не короли, а те, кто знает фарватер."
    )

    d["flint"] = c.rework_stock_npc("Olaf Ulsson", "Гектор Флинт", "common")
    d["flint"].ensure_greeting(
        "А, капитан с 'Златокрыла'! Я Гектор Флинт, старшина Рифа Вольных Парусов. "
        "Садись, пока ром не выдохся. У нас здесь чинят лучшие шхуны и знают все слухи Туманного Пояса."
    )

    # 4. ВСЕ 11 стоковых трактирщиков -> новые имена и свежие диалоги Золотого Предела!
    stock_taverns = [
        ("Jeremy Windem",          "common", "Олдрик Крейн",    "Порт-Аурелии",
         "Заходи, капитан Шарп! Я Олдрик Крейн, держу 'Золотой Компас' в Порт-Аурелии. "
         "Вся гавань гудит о том, как твой 'Златокрыл' вынырнул из Западного Разлома с живым экипажем! "
         "Присядь -- расскажу, кто правит этим океаном и где добыть первое золото."),
        ("Thomas Hancock",         "Common", "Маркус Блейк",    "Золотой Гавани",
         "Приветствую в 'Якоре Акционера', капитан! Я Маркус Блейк. Здесь пьют шкиперы Золотой Гавани и офицеры Синдиката."),
        ("Alfred Stergen",         "common", "Тобиас Грей",     "Форте-Казначее",
         "Кружку эля в Форте-Казначее, капитан? Я Тобиас Грей. Через нашу гавань проходят все конвои Внутреннего Моря."),
        ("Nuare Senaingan",        "common", "Жан-Люк Моро",    "Фарос-Норде",
         "Добро пожаловать в 'Огонь Фароса', капитан! Я Жан-Люк Моро. В Фарос-Норде моряки Лиги Маяков всегда делятся картами за стаканом вина."),
        ("Jean-Paul Brienne",      "common", "Этьен Лоран",     "Мысе Солярис",
         "Добрый ветер, капитан! Я Этьен Лоран, хозяин таверны под обсерваторией Мыса Солярис."),
        ("Bruyant Nemours",        "common", "Пьер Вернье",     "Белой Бухте",
         "Заходите погреться, капитан! Я Пьер Вернье. В Белой Бухте строят самые легкие бригантины Лиги."),
        ("Salvadore Engano",       "common", "Матео Солано",    "Бастионе Вулкан",
         "Жарко нынче у подножия вулкана, а, капитан? Я Матео Солано. Мое вино остудит даже пушкаря Железной Армады."),
        ("Arnau Manlleu",          "common", "Карлос Мендоса",  "Сан-Ферро",
         "Добро пожаловать в таверну 'Литейный Двор' в Сан-Ферро, капитан! Я Карлос Мендоса."),
        ("Nicolas Ponderabilidad", "Common", "Диего Наварро",   "Порт-Базальте",
         "Редкий гость в скальной бухте Порт-Базальта! Я Диего Наварро. Наливаю честно, спрашиваю прямо."),
        ("Francis Dullarse",       "common", "Барнаби Рок",     "Приюте Туманов",
         "Хех, свежее лицо в Приюте Туманов! Я Барнаби Рок. Если идешь к Архилоцману Корвину Вейлу -- держи руку на эфесе, а язык за зубами."),
        ("Tommy Barkhead",         "common", "Джек Компас",     "Рифе Вольных Парусов",
         "Добро пожаловать на Риф Вольных Парусов, капитан! Я Джек Компас. У нас тут каждый сам себе адмирал."),
    ]
    for pid, dname, rname, port_loc, greet in stock_taverns:
        tb = c.rework_stock_npc(pid, rname, dname)
        tb.ensure_greeting(greet)
        tb.add_topic(
            "rumor",
            "Какие новости ходят по проливам Золотого Предела?",
            f"В {port_loc} говорят одно: все четыре державы -- Золотой Синдикат, Лига Маяков, Железная Армада и Братство Туманов -- "
            f"ищут путь к Гроту Первооткрывателей в самом сердце океана. А еще берегись ренегата Виктора Кранца на черном мановаре.",
            [("Спасибо за вести.", "node_greeting", None), ("Пора идти.", "exit", None)],
            initial=True,
        )
        d[f"tav_{pid}"] = tb

    # 5. Переименование и обновление диалогов ВСЕХ стоковых торговцев (<A STORE>) и верфей (<A SHIPYARD>)
    stock_stores = [
        ("George Havensile",    "Common", "Генри Фолкнер",   "Биржевой лавке Порт-Аурелии"),
        ("Christopher Offut",   "Common", "Саймон Вуд",      "фактории Золотой Гавани"),
        ("Nigel Fester",        "First_meeting", "Оливер Грант", "складах Форта-Казначея"),
        ("John Burtons",        "common", "Уолтер Хейз",     "лавке Острова Компаса"),
        ("Jean Neuville",       "common", "Антуан Дюбуа",    "торговом доме Фарос-Норда"),
        ("Joseph Gaudonville",  "common", "Люк Мартель",     "фактории Мыса Солярис"),
        ("Yves Samois",         "common", "Рене Бомонт",     "лавке Белой Бухты"),
        ("Eustache Heumont",    "common", "Габриэль Леруа",  "лавке Сент-Астро"),
        ("Lorenzo Marquez Avido", "common", "Эстебан Руис",  "торговой палате Бастиона Вулкан"),
        ("Simon Benencasa",     "common", "Рафаэль Толедо",  "арсенальной лавке Сан-Ферро"),
        ("Valdrio Garcia",      "Common", "Гонсало Вега",    "лавке Крепости Алого Креста"),
        ("Alonso Mentato",      "Common", "Фернандо Круз",   "фактории Порт-Базальта"),
        ("Munito Hernando",     "common", "Пабло Ржавый",    "вольной лавке Приюта Туманов"),
        ("Valentine Girardeau", "common", "Виктор Скупщик",  "торговом доме Рифа Вольных Парусов"),
    ]
    for pid, dname, rname, place in stock_stores:
        sb = c.rework_stock_npc(pid, rname, dname)
        sb.ensure_greeting(f"Приветствую в {place}, капитан! Я {rname}. Чем могу быть полезен -- купить или продать груз?")
        sb.add_choice("node_greeting", DialogChoice("link_store", "Покажите ваши товары и цены.", "exit", action="STORE", active=1))
        d[f"store_{pid}"] = sb

    stock_shipyards = [
        ("Alexander Bishop",           "Common", "Мастер Оуэн Хилл",   "Порт-Аурелии"),
        ("Bertram Michaelson",         "Common", "Мастер Кент Варнер", "Золотой Гавани"),
        ("Charles Wallincourt Versin", "common", "Мастер Поль Ришар",  "Фарос-Норде"),
        ("Christian Auberive",         "common", "Мастер Жан Клеман",  "Мысе Солярис"),
        ("Pere Miry de Muntanyola",    "Common", "Мастер Луис Агилар", "Бастионе Вулкан"),
        ("Juan Galliardes",            "common", "Мастер Педро Сильва","Сан-Ферро"),
        ("Johnny Biggs",               "common", "Мастер Сэм Топор",   "Рифе Вольных Парусов"),
    ]
    for pid, dname, rname, port in stock_shipyards:
        yb = c.rework_stock_npc(pid, rname, dname)
        yb.ensure_greeting(f"Добро пожаловать на верфь в {port}, капитан! Я {rname}. Починим пробоины или подберем свежий корпус?")
        yb.add_choice("node_greeting", DialogChoice("link_shipyard", "Осмотреть верфь, ремонт и корабли.", "exit", action="SHIPYARD", active=1))
        d[f"yard_{pid}"] = yb

    # 5б. Переименование и новые диалоги всех 9 уличных жителей и гвардейцев стартовой столицы Порт-Аурелии!
    aurelia_citizens = [
        ("Frederick - Town Guard", "common", "Гвардеец Синдиката",
         "Порядок на площади Порт-Аурелии под охраной Золотого Синдиката, капитан. "
         "В Биржу Компаса к Директору Ворну -- прямо на север через площадь, таверна 'Золотой Компас' -- слева."),
        ("Gregory - Town Guard", "common", "Дозорный гавани",
         "Хороший сегодня бриз, капитан Шарп! Ваш 'Златокрыл' стоит у причала за южными воротами. "
         "Говорят, картограф Калеб Вард искал вас прямо здесь, на площади."),
        ("Johnny - Town Guard", "common", "Стражник Биржи",
         "Держите шпагу в ножнах, капитан. В Порт-Аурелии споры решают золотом на Бирже, а не клинками на брусчатке!"),
        ("Howard Gordon", "common", "Купец Эдвин Марш",
         "Ах, так это вы прорвались сквозь Западный Разлом! В Порт-Аурелии давно не видели судов из Старого Света. "
         "Если повезете товары в Фарос-Норд или Бастион Вулкан -- остерегайтесь рейдеров у проливов."),
        ("Jason Turnstone", "common", "Лоцман Питер Стоун",
         "Двадцать шесть островов, четыре державы -- и один Грот Первооткрывателей в центре океана. "
         "Но без трех Колец Астролябии туда ни один лоцман судно не проведет!"),
        ("Julia Macmillan", "common", "Клара Вэнс",
         "Добрый день, капитан! Видели, какие фрегаты стоят у нашей верфи? Мастер Оуэн Хилл чинит корабли лучше всех во Внутреннем Море."),
        ("Molly", "common", "Елена Портовая",
         "Ой, какой видный капитан в новой треуголке! Загляните в 'Золотой Компас' к Олдрику Крейну -- у него сегодня свежий ром и горячие новости."),
        ("Sailor Penroof", "common", "Матрос Томми Риф",
         "Слыхали, кэп? Архилоцман Корвин Вейл в Приюте Туманов снова собрал Совет Братства Туманов. "
         "Говорят, Железная Армада готовит флот, а Лига Маяков зажгла все северные башни!"),
        ("Scott O'Bryan", "common", "Боцман Скотт",
         "Крепкий шлюп у тебя, капитан, хоть и потрепало в Разломе. "
         "Поговори с Калебом Вардом -- с ним живо разбогатеешь и пересядешь на боевой корвет!"),
    ]
    for pid, dname, rname, greet in aurelia_citizens:
        cb = c.rework_stock_npc(pid, rname, dname)
        cb.ensure_greeting(greet)
        cb.add_topic(
            "city_guide",
            "Подскажите, что где находится в Порт-Аурелии?",
            "На севере -- Биржа Компаса, где сидит Директор Кассиан Ворн. Слева -- таверна 'Золотой Компас' и лавка Генри Фолкнера. "
            "Справа -- верфь Оуэна Хилла, а на юге за аркой -- пирс и выход в море!",
            [("Спасибо за подсказку.", "exit", None)],
            initial=True,
        )
        d[f"cit_{pid}"] = cb

    # 5в. Переработка ВСЕХ оставшихся уличных горожан и стражников в других 13 городах под мир Золотого Предела!
    # Ни одного упоминания Англии/Франции/Испании/Европы/Хайрока/Бельфлора/Белтропа/Мортонса/матери!
    isl_by_id = {isl.id.lower(): isl for isl in ISLANDS}
    other_city_npcs = [
        # (person_id, new_ru_name, island_id, is_guard)
        # Фарос-Норд (Belflor, Лига Маяков)
        ("Antuan Nanet",           "Портной Антуан",        "Belflor", False),
        ("Aurel - Town Guard",     "Стражник Фароса",       "Belflor", True),
        ("Bruyant - Town Guard",   "Дозорный Маяка",        "Belflor", True),
        ("Diana Merle",            "Диана Мерле",           "Belflor", False),
        ("Fromony",                "Картограф Фромони",     "Belflor", False),
        ("Gaumardas Troyes",       "Купец Гамардас",        "Belflor", False),
        ("Girars - Town Guard",    "Гвардеец Лиги",         "Belflor", True),
        ("Hervisse - Town Guard",  "Часовой гавани",        "Belflor", True),
        ("Josef Touriet",          "Матрос Жозеф",          "Belflor", False),
        ("Tavern Girl",            "Служанка Жанна",        "Belflor", False),
        # Мыс Солярис (d'Orange, Лига Маяков)
        ("Beuve Pomponne",         "Художник Беве",         "d'Orange", False),
        ("Hugues Ronnay",          "Шкипер Хьюго",          "d'Orange", False),
        ("Jean Mello",             "Винодел Жан",           "d'Orange", False),
        ("Margarita Chappes",      "Маргарита Шаппе",       "d'Orange", False),
        ("Old Woman",              "Травница Агнес",        "d'Orange", False),
        ("Pepin - Town Guard",     "Стражник Соляриса",     "d'Orange", True),
        ("Pierre Samois",          "Купец Пьер",            "d'Orange", False),
        ("Raoul - Town Guard",     "Гвардеец Лиги",         "d'Orange", True),
        ("Raymond Gotier",         "Ювелир Раймонд",        "d'Orange", False),
        ("Tancrede - Town Guard",  "Дозорный обсерватории", "d'Orange", True),
        ("Vincent - Town Guard",   "Часовой Лиги",          "d'Orange", True),
        # Белая Бухта (Omory, Лига Маяков)
        ("Beaudonnier - Town Guard", "Стражник Белой Бухты","Omory", True),
        ("Blacksmith",             "Кузнец Марсель",        "Omory", False),
        ("Fromondin Dampierre",    "Корабел Дампьер",       "Omory", False),
        ("Housewife",              "Горожанка Клер",        "Omory", False),
        ("Philippe - Town Guard",  "Гвардеец Лиги",         "Omory", True),
        # Сент-Астро (Kerrat, Лига Маяков)
        ("Gueri - Town Guard",     "Стражник виадука",      "Kerrat", True),
        ("Huidemar Forez",         "Лоцман Гидемар",        "Kerrat", False),
        ("Renouart - Town Guard",  "Дозорный Сент-Астро",   "Kerrat", True),
        # Порт-Верити (Tchia Hoa, Лига Маяков)
        ("Abelard Chalon",         "Разведчик Абелар",      "Tchia Hoa", False),
        # Золотая Гавань (Tendales, Золотой Синдикат)
        ("Catherine Kenneth",      "Катрин Кеннет",         "Tendales", False),
        ("Docker",                 "Портовый грузчик",      "Tendales", False),
        ("Maximilian Ferguson",    "Маклер Фергюсон",       "Tendales", False),
        ("Merchant",               "Купец Синдиката",       "Tendales", False),
        ("Patrick - Town Guard",   "Гвардеец Синдиката",    "Tendales", True),
        ("Pete - Town Guard",      "Стражник доков",        "Tendales", True),
        ("Timothy - Town Guard",   "Дозорный Гавани",       "Tendales", True),
        ("Tommy - Town Guard",     "Часовой Биржи",         "Tendales", True),
        ("William Shakesbeer",     "Летописец Вильям",      "Tendales", False),
        # Форт-Казначей (DeadIsland, Золотой Синдикат)
        ("Carl - Town Guard",      "Гвардеец Казначея",     "DeadIsland", True),
        ("Poor man",               "Бывший матрос",         "DeadIsland", False),
        ("Robert - Town Guard",    "Стражник складов",      "DeadIsland", True),
        ("Worker",                 "Плотник верфи",         "DeadIsland", False),
        # Остров Компаса (Itkal, Золотой Синдикат)
        ("Jane",                   "Горожанка Джейн",       "Itkal", False),
        ("Jeffrey - Town Guard",   "Стражник Компаса",      "Itkal", True),
        ("Peasant",                "Рыбак Острова",         "Itkal", False),
        ("Richard - Town Guard",   "Гвардеец Синдиката",    "Itkal", True),
        # Бастион Вулкан (avilia, Железная Армада)
        ("Alejandro Hondureno",    "Оружейник Алехандро",   "avilia", False),
        ("Carlos - Town Guard",    "Гвардеец Армады",       "avilia", True),
        ("Cecilia Kahero",         "Сесилия Кахеро",        "avilia", False),
        ("Claudio Tonto",          "Матрос Клаудио",        "avilia", False),
        ("Emilia Gozaro",          "Эмилия Гозаро",         "avilia", False),
        ("Enrique Taponaro",       "Боцман Энрике",         "avilia", False),
        ("Ernesto Hoccilius",      "Литейщик Эрнесто",      "avilia", False),
        ("Jose - Town Guard",      "Стражник Бастиона",     "avilia", True),
        ("Juan - Town Guard",      "Часовой цитадели",      "avilia", True),
        ("Rinaldo - Town Guard",   "Дозорный Вулкана",      "avilia", True),
        # Сан-Ферро (Ballena, Железная Армада)
        ("Alonso - Town Guard",    "Гвардеец Сан-Ферро",    "Ballena", True),
        ("Benito Stanozzi",        "Ювелир Бенито",         "Ballena", False),
        ("Carlotta Fellidad",      "Карлотта Фелидад",      "Ballena", False),
        ("Domingues - Town Guard", "Стражник арсенала",     "Ballena", True),
        ("Geraldo Estimosa",       "Купец Геральдо",        "Ballena", False),
        ("Gonzalo - Town Guard",   "Часовой Армады",        "Ballena", True),
        ("Isabel Cercpalido",      "Изабель Керпалидо",     "Ballena", False),
        ("Jaime Zingermann",       "Инженер Хайме",         "Ballena", False),
        ("Mathias Kandido",        "Мастер Матиас",         "Ballena", False),
        ("Miguel - Town Guard",    "Дозорный причала",      "Ballena", True),
        ("Rodolfo Pensativo",      "Канонир Родольфо",      "Ballena", False),
        # Крепость Алого Креста (sinistra, Железная Армада)
        ("Adoncia Villabajo",      "Адонисия",              "sinistra", False),
        ("Baltasar - Town Guard",  "Стражник Крепости",     "sinistra", True),
        ("Fisherman",              "Рыбак пролива",         "sinistra", False),
        ("Lencho Di Capina",       "Матрос Ленчо",          "sinistra", False),
        ("Leon",                   "Кузнец Леон",           "sinistra", False),
        ("Manuel - Town Guard",    "Гвардеец Армады",       "sinistra", True),
        # Порт-Базальт (Caimano, Железная Армада)
        ("Fiscal Official",        "Сборщик пошлин",        "Caimano", False),
        ("Gabriel - Town Guard",   "Стражник Базальта",     "Caimano", True),
        ("Peralta de Riveira",     "Шкипер Перальта",       "Caimano", False),
        ("Rodrigo - Town Guard",   "Гвардеец Армады",       "Caimano", True),
        # Приют Туманов (Gray Sails, Братство Туманов)
        ("Bill Powdersack",        "Канонир Билл",          "Gray Sails", False),
        ("Fence",                  "Скупщик трофеев",       "Gray Sails", False),
        ("Pirate",                 "Корсар Братства",       "Gray Sails", False),
        # Риф Вольных Парусов (Shark Island, Братство Туманов)
        ("Farmer",                 "Островитянин Сэм",      "Shark Island", False),
        ("Invalid",                "Старый боцман",         "Shark Island", False),
        ("Member of Brotherhood",  "Лоцман Братства",       "Shark Island", False),
    ]
    for idx_n, (pid, rname, isl_id, is_guard) in enumerate(other_city_npcs):
        spec = isl_by_id[isl_id.lower()]
        nb = c.rework_stock_npc(pid, rname, "common")
        build_citizen_dialog(nb, pid, rname, spec, is_guard, idx_n)
        d[f"cit_{pid}"] = nb

    # 6. Заселение 7 СОВЕРШЕННО НОВЫХ ОСТРОВОВ (+ портов без таверны/верфи) живыми трактирщиками, торговцами и корабелами!
    new_ports = [
        ("GR_Birse",     "england", "Порт-Меркурии",     "Мартин Пайк",    "Эдвард Холл",    "Грэм Киль"),
        ("GR_Crown",     "england", "Скале Акционеров",  "Дэвид Кларк",    "Ричард Скотт",   "Брюс Дуб"),
        ("GR_Caldera",   "spain",   "Кальдере Железа",   "Хорхе Бланко",   "Серхио Кастро",  "Мигель Фуэго"),
        ("GR_Blackreef", "pirate",  "Черной Лагуне",     "Одноглазый Билл","Сэм Шелк",       "Том Смола"),
        ("GR_Wreckbay",  "pirate",  "Бухте Обломков",    "Рэд Бэнкс",      "Хьюго Крюк",     "Нейт Доска"),
        ("GR_Meridian",  "france",  "Форте Меридиан",    "Марсель Жиро",   "Клод Дюран",     "Анри Штурвал"),
        ("GR_Siren",     "pirate",  "Острове Сирен",     "Дэнни Шепот",    "Луи Перламутр",  "Гарри Риф"),
        ("Kerrat",       "france",  "Сент-Астро",        "Бертран Лакруа", None,             "Жюль Корпус"),
        ("Tchia Hoa",    "france",  "Порт-Верити",       "Филипп Морен",   "Дени Шамбон",    "Ив Мачта"),
        ("Itkal",        "england", "Острове Компаса",   "Арчибальд Фрост",None,             "Уильям Парус"),
        ("sinistra",     "spain",   "Крепости Алого Креста", "Эктор Моралес", None,          "Игнасио Борт"),
    ]
    for isl_id, ps, loc_ru, tav_n, st_n, yd_n in new_ports:
        tag = isl_id.replace(" ", "_")
        if tav_n:
            mdl_t = r"CHARACTERS\traktir_pir.cff" if ps == "pirate" else (r"CHARACTERS\traktirman2.cff" if ps in ("france", "spain") else r"CHARACTERS\traktir_man.cff")
            tb = c.add_npc(f"GR_Tav_{tag}", tav_n, mdl_t, island=isl_id, loc_type="tavern", dialog="common", playside=ps, rank=4)
            tb.ensure_greeting(f"Добро пожаловать в таверну в {loc_ru}, капитан! Я {tav_n}. Налить кружку и рассказать новости проливов?")
            tb.add_topic(
                "rumor", "Что слышно в этих водах?",
                f"В {loc_ru} сейчас неспокойно: эскадры четырех держав рыщут по проливам, и каждый капитан ищет след Звездной Астролябии.",
                [("Благодарю.", "node_greeting", None), ("Мне пора.", "exit", None)],
                initial=True,
            )
            d[f"tav_{isl_id}"] = tb
        if st_n:
            mdl_s = r"CHARACTERS\shopman_pir.cff" if ps == "pirate" else r"CHARACTERS\negotiant3.cff"
            sb = c.add_npc(f"GR_St_{tag}", st_n, mdl_s, island=isl_id, loc_type="store", dialog="common", playside=ps, rank=4)
            sb.ensure_greeting(f"Приветствую в торговой лавке в {loc_ru}, капитан! Я {st_n}. Готовы к честной сделке?")
            sb.add_choice("node_greeting", DialogChoice("link_store", "Показать товары и цены.", "exit", action="STORE", active=1))
            d[f"store_{isl_id}"] = sb
        if yd_n:
            mdl_y = r"CHARACTERS\shipmas_pir.cff" if ps == "pirate" else r"CHARACTERS\shipmaster.cff"
            yb = c.add_npc(f"GR_Yd_{tag}", yd_n, mdl_y, island=isl_id, loc_type="shipyard", dialog="common", playside=ps, rank=4)
            yb.ensure_greeting(f"Верфь в {loc_ru} к вашим услугам, капитан! Я мастер {yd_n}. Осмотрим корпус вашего судна?")
            yb.add_choice("node_greeting", DialogChoice("link_shipyard", "Перейти к ремонту и покупке кораблей.", "exit", action="SHIPYARD", active=1))
            d[f"yard_{isl_id}"] = yb

    # 7. Главные новые сюжетные NPC + 4 вербуемых офицера-соратника!
    d["caleb"] = c.add_npc(
        "GR_CalebWard", "Калеб Вард", r"CHARACTERS\Maurikio.cff",
        island="Highrock", loc_type="street", dialog="common", playside="england", rank=6,
    )
    d["caleb"].ensure_greeting(
        "Капитан Николас Шарп! Не верю своим глазам -- вы прошли сквозь Западный Разлом и уцелели! "
        "Я Калеб Вард, бывший картограф экспедиции. То, что висит у вас на груди -- Астролябия Разлома -- ключ ко всему этому океану."
    )

    d["orion"] = c.add_npc(
        "GR_MasterOrion", "Магистр Орион", r"CHARACTERS\Admiral.cff",
        island="Telltak", loc_type="street", dialog="common", playside="america", rank=10,
    )
    d["orion"].ensure_greeting(
        "Ты все же дошел до Грота Первооткрывателей, капитан Шарп. Я Магистр Орион, последний хранитель Архива. "
        "Звездная Астролябия собрана -- теперь судьба Золотого Предела и прохода в Старый Свет в твоих руках."
    )

    # 4 уникальных офицера-соратника (один от каждой державы, сразу с честным наймом за 500 золотых или бесплатно по квесту!)
    officers = [
        ("GR_Off_Arthur", "Артур Стерлинг", r"CHARACTERS\Soldier_Eng1.cff", "Highrock",   "tavern", "england", 0, (6, 4, 5, 5, 6, 4, 5, 5, 5),
         "Штурман Артур Стерлинг, бывший навигатор Золотого Синдиката. Знаю течения Внутреннего Моря как свои пять пальцев. Возьмете на борт за 400 золотых?", 400),
        ("GR_Off_Claire", "Клер де Монфор", r"CHARACTERS\Devka3.cff",       "Belflor",    "tavern", "france",  3, (4, 7, 5, 6, 4, 5, 4, 5, 5),
         "Канонир Клер де Монфор из артиллерийской школы Фарос-Норда. С трех кабельтовых собью грот-мачту в шторм. Наймете за 500 золотых?", 500),
        ("GR_Off_Diego",  "Диего де Сото",  r"CHARACTERS\Soldier_Spa1.cff", "avilia",     "tavern", "spain",   1, (4, 5, 7, 5, 4, 5, 7, 4, 5),
         "Абордажный мастер Диего де Сото, ветеран Железной Армады. Если дойдет до клинков на палубе -- я иду первым. 600 золотых и я ваш офицер.", 600),
        ("GR_Off_Raven",  "Рейвен Блэквуд", r"CHARACTERS\Pirat3.cff",       "Gray Sails", "tavern", "pirate",  5, (6, 5, 5, 6, 6, 6, 5, 6, 5),
         "Рейвен Блэквуд, лоцман и мастер починки Братства Туманов. С моими руками ваш корабль переживет любой шквал. 500 золотых и по рукам.", 500),
    ]
    for oid, onm, omdl, oisl, oloc, ops, orole, osk, ogreet, ocost in officers:
        ob = c.add_npc(oid, onm, omdl, island=oisl, loc_type=oloc, dialog="common", playside=ops, rank=6, officer_role=orole, skills=osk)
        ob.ensure_greeting(ogreet)
        act_h = f"GR_Hire_{oid}"
        lk = ob.dlink_ref("node_greeting", f"link_hire_{oid}")
        c.action(
            act_h,
            f'DELETE Item "money" "{ocost}"',
            f'ADD Officer "{oid}"',
            f'SET_FOR Person "{oid}" Location ""',
            c.dlink_set(lk, 0),
            'ADD Expirience "200"',
        )
        ob.add_topic(
            f"hire_{oid}",
            f"Договорились! Вот {ocost} золотых -- добро пожаловать на борт!",
            "Честь служить под вашим началом, капитан Шарп! Переношу сундук на ваш корабль.",
            [("Отлично, увидимся на палубе.", "exit", act_h)],
            initial=True,
        )
        d[f"off_{oid}"] = ob

    # 8. Особые наградные флагманы I-III класса для игрока!
    corvette_id = c.add_ship("GR_Ship_Corvette", CORVETTE_REWARD_NAME, "corvette", hull=6500, crew=280)
    # Движок подставляет имя файла в уведомление о вручении корабля.
    c.files[Path("SHIPS") / f"{CORVETTE_REWARD_NAME}.shp"] = c.files[Path("SHIPS") / f"{corvette_id}.shp"]
    c.add_ship("GR_Ship_Synd",     "Золотой Соверен",  "gr_clipper",  hull=7400,  crew=290)
    c.add_ship("GR_Ship_Leag",     "Свет Фароса",      "gr_frigate",  hull=9600,  crew=360)
    c.add_ship("GR_Ship_Arma",     "Вулкан Армады",    "gr_ironclad", hull=16800, crew=480)
    c.add_ship("GR_Ship_Mist",     "Хозяин Туманов",   "gr_xebec",    hull=3400,  crew=195)
    c.add_ship("GR_Ship_Fifth",    "Владыка Предела",  "gr_flagship", hull=22000, crew=850)

    return d


def _build_main_campaign(c: GoldenReachStoryBuilder, d: dict) -> None:
    """30 основных сюжетных миссий (GR_M01..GR_M30) — 3 акта + 5 уникальных концовок."""

    def add_battle_mission(
        mid: str,
        title: str,
        giver_dlg,
        island_sea: str,
        enemies_spec: list[tuple[str, str, str, str, str, int, int, str, int]],
        *,
        initial: bool,
        start_prompt: str,
        start_reply: str,
        finish_prompt: str,
        finish_reply: str,
        gold: int,
        xp: int,
        rep: int = 2,
        start_record_body: str,
        done_record_body: str,
        extra_start_cmds: list[str] | None = None,
        extra_done_cmds: list[str] | None = None,
        unlock_dlinks_on_done: list[str] | None = None,
        giver_finish_dlg=None,
    ) -> tuple[str, str]:
        """Создаёт полноценную боевую миссию: выдача -> спавн 1..3 кораблей -> QL -> колбэк -> сдача и награда."""
        fin_dlg = giver_finish_dlg or giver_dlg
        ql_id = f"{mid}_QL"
        act_start = f"{mid}_Start"
        act_cb = f"{mid}_Won"
        act_done = f"{mid}_Done"

        enemy_pairs = []
        spawn_cmds = []
        for idx, (epid, ename, sid, sname, scls, hull, crew, ps, rnk) in enumerate(enemies_spec, 1):
            c.add_sea_captain(epid, ename, sid, sname, scls, hull=hull, crew=crew, playside=ps, rank=rnk)
            enemy_pairs.append((f"{mid}_E{idx}", epid))
            spawn_cmds.append(f'SET_FOR Person "{epid}" Location "{island_sea}.ship"')

        lk_start = giver_dlg.add_topic(
            f"{mid}_start",
            start_prompt,
            start_reply,
            [("Принимаю задание. Выхожу в море!", "exit", act_start), ("Сначала подготовлю корабль.", "exit", None)],
            initial=initial,
        )
        lk_done = fin_dlg.add_topic(
            f"{mid}_done",
            finish_prompt,
            finish_reply,
            [("Благодарю. Идем дальше.", "exit", act_done)],
            initial=False,
        )

        rec_s = c.record(f"{mid}_StartRec", f"{title}", start_record_body)
        rec_w = c.record(f"{mid}_WonRec", f"{title} -- победа на море", f"Бой у цели завершен! Вернитесь с докладом, чтобы завершить задание '{title}'.")
        rec_d = c.record(f"{mid}_DoneRec", f"{title} -- выполнено", done_record_body)

        c.action(
            act_start,
            c.dlink_set(lk_start, 0),
            *spawn_cmds,
            f'LAUNCH Story_line "{ql_id}"',
            f'SET_FOR Story_line "{ql_id}" Quest "{enemy_pairs[0][0]}"',
            *(extra_start_cmds or []),
            rec_s,
        )
        c.action(
            act_cb,
            f'SET_FOR Story_line "{ql_id}" Quest "void_end"',
            c.dlink_set(lk_done, 1),
            'ADD Expirience "200"',
            rec_w,
        )
        c.sink_quest(ql_id, enemy_pairs, act_cb)

        done_cmds = [
            c.dlink_set(lk_done, 0),
            f'ADD Item "money" "{gold}"',
            f'ADD Expirience "{xp}"',
            f'ADD Reputation "{rep}"',
            *(extra_done_cmds or []),
            *[c.dlink_set(u, 1) for u in (unlock_dlinks_on_done or [])],
            rec_d,
        ]
        c.action(act_done, *done_cmds)
        c.register_tag(mid, kind="main_battle", title=title, island=island_sea, enemies=len(enemies_spec))
        return lk_start, lk_done

    # ==========================================================================
    # ПРЕДВАРИТЕЛЬНО СОЗДАЕМ ВЕХИ АКТА III И ФИНАЛОВ (чтобы знать их DLink!)
    # ==========================================================================

    # --- 5 УНИКАЛЬНЫХ КОНЦОВОК (GR_M26..GR_M30) ---
    endings = [
        ("GR_M26", "Финал: Золотой Век Синдиката", d["vorn"], "england", "GR_Ship_Synd",
         "Директор Ворн, Ключи Архива и Кодекс Первооткрывателей у меня. Я передаю их Золотому Синдикату.",
         "Блестяще, капитан Шарп! Золотой Синдикат берет под защиту все проливы Предела, а вы становитесь Великим Адмиралом Биржи. "
         "Примите флагманский линкор 'Золотой Соверен' и 50000 золотых!",
         "Вы передали Архив Первооткрывателей Золотому Синдикату. Торговые проливы объединены, а Николас Шарп провозглашен Великим Адмиралом Биржи."),
        ("GR_M27", "Финал: Союз Свободных Маяков", d["selina"], "france", "GR_Ship_Leag",
         "Консул Селина, Кодекс Первооткрывателей ваш. Пусть Лига Маяков откроет карты миру.",
         "Это величайший день для Фарос-Норда! Маяки Лиги осветят путь сквозь Разлом для всех честных мореходов. "
         "Флагман 'Свет Фароса' и 50000 золотых -- ваши по праву, капитан!",
         "Вы отдали Архив Лиге Маяков. Вольные полисы объединились в морскую конфедерацию и открыли свободный путь сквозь Разлом."),
        ("GR_M28", "Финал: Железный Порядок Армады", d["valdes"], "spain", "GR_Ship_Arma",
         "Командор Вальдес, Кодекс Первооткрывателей в ваших руках. Железная Армада наведет порядок в Пределе.",
         "Воинская честь торжествует, Шарп! Бастионы Армады станут несокрушимым щитом нового океана. "
         "Примите могучий 'Вулкан Армады' и 50000 золотых из казны цитадели!",
         "Вы передали Архив Железной Армаде. Океан взят под жесткую дисциплину вулканических бастионов, а Шарп стал Первым Командором."),
        ("GR_M29", "Финал: Вольная Республика Туманов", d["corvin"], "pirate", "GR_Ship_Mist",
         "Архилоцман Корвин, Кодекс Первооткрывателей твой. Пусть Братство Туманов хранит свободу этого моря!",
         "Ха-ха! Я знал, что в тебе бьется сердце настоящего корсара, Шарп! Ни королям, ни бирже нас не сломить! "
         "Бери флагман 'Хозяин Туманов' и 50000 золотых -- Совет Туманов клянется тебе в верности!",
         "Вы передали Архив Братству Туманов. Весь архипелаг стал вольной морской республикой свободных капитанов и лоцманов."),
        ("GR_M30", "Финал: Пятый Флаг -- Владыка Предела", d["caleb"], "america", "GR_Ship_Fifth",
         "Калеб, ни одна из четырех держав не достойна монополии. Мы поднимаем Пятый Флаг над Золотым Пределом!",
         "Смелее решения этот океан еще не видел, капитан! Вольные капитаны всех двадцати шести островов встают под Знамя Пятого Флага! "
         "Трофейный мановар 'Владыка Предела' и 50000 золотых готовы -- веди свой флот, Владыка Золотого Предела!",
         "Вы отвергли диктат всех четырех держав и подняли независимый Пятый Флаг. Николас Шарп стал Владыкой Золотого Предела!"),
    ]
    ending_links: list[str] = []
    for eid, etitle, edlg, e_ps, e_ship, eprompt, ereply, erec in endings:
        act_e = f"{eid}_Finale"
        lk_e = edlg.add_topic(
            f"{eid}_end", eprompt, ereply,
            [("Поднять знамя и вписать имя в историю!", "exit", act_e)],
            initial=False,
        )
        ending_links.append(lk_e)
        c.register_tag(eid, kind="ending", title=etitle, playside=e_ps)

    # Привязываем экшены концовок (каждая закрывает остальные 4 концовки, выдаёт флагман, флаг, опыт и 50000!)
    for idx, (eid, etitle, edlg, e_ps, e_ship, _, _, erec) in enumerate(endings):
        rec_e = c.record(f"{eid}_Rec", etitle, erec)
        ship_name = c.ships[e_ship]["name"]
        # The reward notification uses the ship filename as its label.
        c.files[Path("SHIPS") / f"{ship_name}.shp"] = c.files[Path("SHIPS") / f"{e_ship}.shp"]
        cmds = [c.dlink_set(lk, 0) for lk in ending_links]
        cmds += [
            f'SET_FOR Person "Nicolas Sharp" Playside "{e_ps}"',
            f'SET_FOR Person "Nicolas Sharp" Ship "{ship_name}"',
            'ADD Item "money" "50000"',
            'ADD Expirience "5000"',
            'ADD Reputation "10"',
            rec_e,
        ]
        if e_ps == "america":
            cmds.append('ADD Item "Malcolm Sharp\'s Flag" "1"')
        c.action(f"{eid}_Finale", *cmds)

    # --- GR_M25: Совет Судьбы (открывается после получения Кодекса) ---
    lk_m25 = d["caleb"].add_topic(
        "GR_M25_choice",
        "Калеб, Кодекс Первооткрывателей у нас. Пора решить судьбу Золотого Предела.",
        "Пять дорог открыты перед тобой, Николас! Отнеси Кодекс Директору Ворну (Синдикат), Консулу Селине (Лига Маяков), "
        "Командору Вальдесу (Армада), Архилоцману Корвину (Братство) -- или оставайся здесь и подними со мной Пятый Флаг!",
        [("Я услышал тебя. Сейчас сделаю свой выбор!", "exit", "GR_M25_Unlock")],
        initial=False,
    )
    c.register_tag("GR_M25", kind="main_story", title="Совет Судьбы")

    # --- GR_M24: Кодекс можно получить у Ориона в Гроте или у Калеба в Порт-Аурелии ---
    lk_m24_orion = d["orion"].add_topic(
        "GR_M24_archive",
        "Магистр Орион, я разбил мановар Виктора Кранца и принес Звездную Астролябию!",
        "Великое свершение, капитан Шарп! Ты доказал, что достоин наследия тех, кто первым пересек Разлом. "
        "Прими Кодекс Первооткрывателей -- в нем карты всех ветров Предела и путь обратно в Старый Свет. Отправляйся к Калебу Варду в Порт-Аурелию и реши, кому доверить будущее!",
        [("Принимаю Кодекс Первооткрывателей!", "exit", "GR_M24_Take")],
        initial=False,
    )
    lk_m24_caleb = d["caleb"].add_topic(
        "GR_M24_archive_caleb",
        "Калеб, как получить Кодекс после победы над Кранцем?",
        "Орион прислал с гонцом запечатанный Кодекс Первооткрывателей. Вот он, Николас. Теперь можно созвать Совет Судьбы.",
        [("Принимаю Кодекс Первооткрывателей!", "exit", "GR_M24_Take")],
        initial=False,
    )
    c.action(
        "GR_M24_Take",
        c.dlink_set(lk_m24_orion, 0),
        c.dlink_set(lk_m24_caleb, 0),
        'ADD Item "Malcolm Sharp\'s Diary" "1"',
        'ADD Expirience "2000"',
        c.dlink_set(lk_m25, 1),
        c.record("GR_M24_Rec", "Архив Первооткрывателей открыт",
                 "У вас Кодекс Первооткрывателей. Поговорите с Калебом Вардом в Порт-Аурелии о Совете Судьбы."),
    )
    c.register_tag("GR_M24", kind="main_story", title="Хранитель Грота Первооткрывателей")
    c.action(
        "GR_M25_Unlock",
        c.dlink_set(lk_m25, 0),
        c.dlink_set(lk_m24_orion, 0),
        c.dlink_set(lk_m24_caleb, 0),
        *[c.dlink_set(lk, 1) for lk in ending_links],
        c.record("GR_M25_Rec", "Выбор судьбы Золотого Предела",
                 "Вы можете передать Кодекс Первооткрывателей любому из четырех правителей или поднять Пятый Флаг вместе с Калебом Вардом в Порт-Аурелии."),
    )

    # --- GR_M23: Финальная морская битва — Флагман Тьмы (Мановар «Властелин Разлома» у Telltak!) ---
    lk_m23_start, _ = add_battle_mission(
        "GR_M23", "Флагман Тьмы: Властелин Разлома", d["caleb"], "Telltak",
        [
            ("GR_M23_Esc1", "Гвардеец Кранца",        "GR_M23_S1", "Черный Бастион",   "warship",  11000, 390, "pirate", 10),
            ("GR_M23_Boss", "Адмирал Виктор Кранц",   "GR_M23_S2", "Властелин Разлома","manowar",  16500, 680, "pirate", 10),
        ],
        initial=False,
        start_prompt="Калеб, авангард разбит! Где главный корабль Виктора Кранца?",
        start_reply="Сам ренегат Виктор Кранц на чудовищном мановаре 'Властелин Разлома' уже блокирует бухту Грота Первооткрывателей! "
                    "Сотри его в пыль, Николас -- и высаживайся прямо в Грот к Магистру Ориону!",
        finish_prompt="Адмирал Кранц и его мановар пошли на дно у Грота Первооткрывателей!",
        finish_reply="Невероятная победа! Грот Первооткрывателей свободен. Кодекс можно забрать у Магистра Ориона в Гроте или у меня в Порт-Аурелии. "
                     "После этого созовем Совет Судьбы.",
        gold=12000, xp=2500, rep=5,
        start_record_body="Решающий бой у Грота Первооткрывателей (центр карты): уничтожьте мановар 'Властелин Разлома' адмирала Виктора Кранца и его эскорт.",
        done_record_body="Мановар Кранца потоплен! Получите Кодекс Первооткрывателей у Магистра Ориона в Гроте или у Калеба Варда в Порт-Аурелии.",
        extra_start_cmds=['OPEN Location "Telltak.ship"'],
        unlock_dlinks_on_done=[lk_m24_orion, lk_m24_caleb],
    )

    # --- GR_M22: Прорыв к Сердцу Предела (открывает Telltak!) ---
    lk_m22_start, _ = add_battle_mission(
        "GR_M22", "Прорыв к Сердцу Предела", d["caleb"], "Telltak",
        [
            ("GR_M22_E1", "Авангард Разлома",  "GR_M22_S1", "Грозовой Щит",   "lineship", 9200, 320, "pirate", 9),
            ("GR_M22_E2", "Охотник Архива",    "GR_M22_S2", "Ночной Клинок",  "vfrigat",  7400, 270, "pirate", 8),
        ],
        initial=False,
        start_prompt="Калеб, все три Кольца собраны! Звездная Астролябия указывает путь к Гроту!",
        start_reply="Я нанес координаты на лоцию -- Грот Первооткрывателей открыт прямо в Сердце Предела! "
                    "Но люди ренегата Виктора Кранца уже выставили там заслон из двух тяжелых кораблей. Прорви их строй!",
        finish_prompt="Заслон у Грота Первооткрывателей уничтожен!",
        finish_reply="Отличная работа! Готовь порох и ядра -- впереди сам флагман Виктора Кранца!",
        gold=6500, xp=1400, rep=3,
        start_record_body="Звездная Астролябия открыла Грот Первооткрывателей на карте! Уничтожьте авангард Кранца у берегов Грота.",
        done_record_body="Подступы к Гроту расчищены. Готовьтесь к решающей схватке с мановаром Виктора Кранца.",
        extra_start_cmds=['OPEN Location "Telltak.ship"', 'ADD Item "Treasure map" "1"', 'ADD Item "Map of Shark Island" "1"'],
        unlock_dlinks_on_done=[lk_m23_start],
    )

    # ==========================================================================
    # АКТ II — ВОЙНА ЗА КЛЮЧИ ПРЕДЕЛА (GR_M10..GR_M21)
    # ==========================================================================

    # 4 финальные фракционные операции (GR_M18..GR_M21)
    lk_m18, _ = add_battle_mission(
        "GR_M18", "Ультиматум Синдиката", d["vorn"], "Itkal",
        [("GR_M18_E1", "Корсар Внешнего Течения", "GR_M18_S1", "Алый Вихрь", "vfrigat", 7200, 270, "pirate", 8)],
        initial=False,
        start_prompt="Директор Ворн, есть ли решающая операция Золотого Синдиката?",
        start_reply="У Острова Компаса вражеский тяжелый фрегат перерезал Внешнее Течение. Уничтожьте его -- и получите Хартию Синдиката!",
        finish_prompt="Остров Компаса свободен, фрегат 'Алый Вихрь' потоплен!",
        finish_reply="Вы достойны высшего доверия Биржи Компаса! Примите Хартию Золотого Синдиката и награду.",
        gold=5000, xp=1100,
        start_record_body="Отправляйтесь к Острову Компаса на востоке и потопите тяжелый фрегат 'Алый Вихрь'.",
        done_record_body="Операция Синдиката завершена. Вы получили Хартию Золотого Синдиката.",
        extra_done_cmds=['ADD Item "English Letter of Marque" "1"'],
    )

    lk_m19, _ = add_battle_mission(
        "GR_M19", "Наступление Лиги Маяков", d["selina"], "Tchia Hoa",
        [("GR_M19_E1", "Блокадный галеон", "GR_M19_S1", "Темный Риф", "wargalleon", 6800, 320, "pirate", 8)],
        initial=False,
        start_prompt="Консул Селина, нужна ли помощь флоту Лиги на западных рубежах?",
        start_reply="Да, капитан! Военный галеон держит в осаде наш западный порт Порт-Верити. Снимите блокаду -- и Патент Лиги Маяков ваш!",
        finish_prompt="Блокада Порт-Верити снята, галеон 'Темный Риф' уничтожен!",
        finish_reply="Фарос-Норд не забудет этой услуги! Примите Патент Лиги Маяков и заслуженное золото.",
        gold=5000, xp=1100,
        start_record_body="Снимите блокаду с западного порта Лиги -- Порт-Верити, уничтожив галеон 'Темный Риф'.",
        done_record_body="Западный рубеж Лиги защищен. Вам вручен Патент Лиги Маяков.",
        extra_done_cmds=['ADD Item "French Letter of Marque" "1"'],
    )

    lk_m20, _ = add_battle_mission(
        "GR_M20", "Гром Железной Армады", d["valdes"], "avilia",
        [("GR_M20_E1", "Рейдер-поджигатель", "GR_M20_S1", "Пепельный Лев", "lineship", 8600, 310, "pirate", 9)],
        initial=False,
        start_prompt="Командор Вальдес, готов выполнить главный боевой приказ Армады.",
        start_reply="Наглец на линейном корабле жжет наши транспорты прямо на подступах к Бастиону Вулкан! Покарайте его -- и получите Грамоту Армады!",
        finish_prompt="Линейный корабль 'Пепельный Лев' пошел на дно у Бастиона Вулкан!",
        finish_reply="Вот это удар настоящего воина! Примите Грамоту Железной Армады и награду арсенала.",
        gold=5500, xp=1200,
        start_record_body="Потопите вражеский линейный корабль 'Пепельный Лев' в водах Бастиона Вулкан.",
        done_record_body="Приказ Командора выполнен. Вам пожалована Грамота Железной Армады.",
        extra_done_cmds=['ADD Item "Spanish Letter of Marque" "1"'],
    )

    lk_m21, _ = add_battle_mission(
        "GR_M21", "Вольный Удар Братства", d["corvin"], "GR_Siren",
        [("GR_M21_E1", "Каратель Острова Сирен", "GR_M21_S1", "Железная Цепь", "vfrigat", 7500, 280, "pirate", 8)],
        initial=False,
        start_prompt="Корвин, пора нанести решающий удар за Братство Туманов!",
        start_reply="У Острова Сирен стоит карательный фрегат, охотящийся за нашими лоцманами. Потопи его, Шарп -- и Знак Совета Туманов навеки твой!",
        finish_prompt="Карательный фрегат у Острова Сирен уничтожен!",
        finish_reply="Красиво сработано! Держи Знак Совета Туманов -- любой пиратский форт откроет тебе ворота!",
        gold=5200, xp=1150,
        start_record_body="Уничтожьте карательный фрегат 'Железная Цепь' у Острова Сирен.",
        done_record_body="Остров Сирен очищен. Архилоцман вручил вам Знак Совета Туманов.",
        extra_done_cmds=['ADD Item "Letter of Marque for Lumbermill" "1"'],
    )

    # --- GR_M17: Третье Кольцо (Южное — тайный остров Кольцо Кораллов Aliando -> открывает GR_M22!) ---
    lk_m17, _ = add_battle_mission(
        "GR_M17", "Южное Кольцо Астролябии", d["caleb"], "Aliando",
        [
            ("GR_M17_E1", "Страж Кораллов",      "GR_M17_S1", "Коралловый Рок", "wargalleon", 6400, 300, "pirate", 8),
            ("GR_M17_E2", "Хранитель Юга",       "GR_M17_S2", "Южная Буря",     "corvette",   5800, 240, "pirate", 7),
        ],
        initial=False,
        start_prompt="Калеб, Второе Кольцо у меня! Где скрыто третье, последнее Кольцо Астролябии?",
        start_reply="Я открыл на твоей карте Кольцо Кораллов на крайнем юге! Там дежурят два тяжелых корабля Хранителей. "
                    "Добудь Южное Кольцо -- и мы соберем полную Звездную Астролябию!",
        finish_prompt="Хранители у Кольца Кораллов повержены, Южное Кольцо у меня!",
        finish_reply="Все три Кольца сошлись воедино! Звездная Астролябия ожила -- пора прорываться к Сердцу Предела!",
        gold=6000, xp=1300,
        start_record_body="Отправляйтесь к тайному острову Кольцо Кораллов на крайнем юге карты и отбейте Южное Кольцо Астролябии у двух кораблей Хранителей.",
        done_record_body="Третье Кольцо добыто! Поговорите с Калебом Вардом, чтобы открыть Грот Первооткрывателей.",
        extra_start_cmds=['OPEN Location "Aliando.ship"'],
        extra_done_cmds=['ADD Item "False piece of treasure map" "1"'],
        unlock_dlinks_on_done=[lk_m22_start],
    )

    # --- GR_M16: Клятва Рифа Вольных Парусов (Гектор Флинт -> бой у Порт-Базальта Caimano) ---
    lk_m16, _ = add_battle_mission(
        "GR_M16", "Клятва Рифа Вольных Парусов", d["flint"], "Caimano",
        [("GR_M16_E1", "Командир эскадры зачистки", "GR_M16_S1", "Базальтовый Кулак", "corvette", 5600, 235, "pirate", 7)],
        initial=False,
        start_prompt="Гектор, я слышал, вольные капитаны Рифа собирают силы против блокады?",
        start_reply="Верно, Шарп! У Порт-Базальта стоит корвет зачистки, который не пускает наши шхуны на юг. Убери его с дороги -- и Риф поддержит тебя!",
        finish_prompt="Корвет у Порт-Базальта потоплен, путь на юг открыт!",
        finish_reply="Настоящая работа! Вот твоя доля золота, капитан, и слово всех вольных шкиперов Рифа!",
        gold=4200, xp=950,
        start_record_body="Потопите корвет 'Базальтовый Кулак' у берегов Порт-Базальта по просьбе Гектора Флинта.",
        done_record_body="Вольные капитаны Рифа Вольных Парусов поддержали вас.",
    )

    # --- GR_M15: Осада Форта-Казначея (DeadIsland) ---
    lk_m15, _ = add_battle_mission(
        "GR_M15", "Осада Форта-Казначея", d["graves"], "DeadIsland",
        [
            ("GR_M15_E1", "Осадный капитан",   "GR_M15_S1", "Черный Ястреб", "corvette", 5400, 230, "pirate", 7),
            ("GR_M15_E2", "Второй рейдер",     "GR_M15_S2", "Свинцовый Град","fgaleon",  3600, 200, "pirate", 6),
        ],
        initial=False,
        start_prompt="Адмирал Грейвс, дошли слухи о нападении на Форт-Казначей!",
        start_reply="Не слухи, а беда! Две корсарские посудины заперли Форт-Казначей в центре Внутреннего Моря. Разгоните их -- и Биржа щедро заплатит!",
        finish_prompt="Осада Форта-Казначея снята, оба рейдера на дне!",
        finish_reply="Превосходно, капитан Шарп! Вы спасли годовой запас пряностей Синдиката!",
        gold=4800, xp=1050,
        start_record_body="Снимите морскую осаду с Форта-Казначея в центре Внутреннего Моря (2 вражеских корабля).",
        done_record_body="Форт-Казначей освобожден. Адмирал Грейвс наградил вас.",
    )

    # --- Опциональный подарочный корвет «Стрела Предела» (открывается после GR_M14!) ---
    lk_corvette = d["caleb"].add_topic(
        "GR_Corvette_Gift",
        "Калеб, я готов принять подарочный корвет 'Стрела Предела'!",
        "Он уже снаряжен и ждет на рейде! Перевожу 'Стрелу Предела' под ваш флаг, капитан Шарп!",
        [("Пересаживаюсь на 'Стрелу Предела'!", "exit", "GR_Take_Corvette"), ("Пока останусь на своем корабле.", "exit", None)],
        initial=False,
    )
    c.action(
        "GR_Take_Corvette",
        c.dlink_set(lk_corvette, 0),
        f'SET_FOR Person "Nicolas Sharp" Ship "{CORVETTE_REWARD_NAME}"',
        c.record("GR_Corvette_Rec", "Новый корабль: 'Стрела Предела'", "Вы приняли в командование быстроходный корвет III класса 'Стрела Предела'."),
    )

    # --- GR_M14: Второе Кольцо (Западное — тайный остров Атолл Заката Emuno -> открывает GR_M17 и выбор корвета!) ---
    lk_m14, _ = add_battle_mission(
        "GR_M14", "Западное Кольцо Астролябии", d["caleb"], "Emuno",
        [
            ("GR_M14_E1", "Капитан Веймар",   "GR_M14_S1", "Морской Призрак", "corvette", 5800, 240, "pirate", 7),
            ("GR_M14_E2", "Эскорт Призрака",  "GR_M14_S2", "Серая Тень",      "abrig",    2400, 140, "pirate", 6),
        ],
        initial=False,
        start_prompt="Калеб, я готов отправиться за Вторым Кольцом Астролябии!",
        start_reply="Я открыл на карте Атолл Заката у Западного Разлома. Старый корсар Веймар на корвете 'Морской Призрак' охраняет обломки древней каравеллы с Вторым Кольцом. Удачи!",
        finish_prompt="Эскадра Веймара разбита, Западное Кольцо Астролябии у меня!",
        finish_reply="Два Кольца из трех уже на месте! В награду держи 5000 золотых, а когда захочешь пересесть на быстроходный корвет 'Стрела Предела' -- просто скажи мне!",
        gold=5000, xp=1100,
        start_record_body="Отправляйтесь к тайному Атоллу Заката на западе карты и добудьте Западное Кольцо Астролябии в бою с капитаном Веймаром.",
        done_record_body="Западное Кольцо добыто! Вы можете в любой момент забрать у Калеба корвет 'Стрела Предела' и отправиться за Южным Кольцом.",
        extra_start_cmds=['OPEN Location "Emuno.ship"'],
        extra_done_cmds=['ADD Item "Another piece of treasure map" "1"'],
        unlock_dlinks_on_done=[lk_m17, lk_corvette],
    )

    # --- GR_M13: Контрабанда Черной Лагуны (GR_Blackreef, Корвин Вейл) ---
    lk_m13, _ = add_battle_mission(
        "GR_M13", "Шифры Черной Лагуны", d["corvin"], "GR_Blackreef",
        [("GR_M13_E1", "Патрульный капитан", "GR_M13_S1", "Гончая Проливов", "fgaleon", 3600, 210, "pirate", 6)],
        initial=False,
        start_prompt="Корвин, есть новое дело для Братства в Туманном Поясе?",
        start_reply="У нашей дальней базы в Черной Лагуне кружит перехватчик с шифровальными книгами Кранца. Потопи его -- и узнаем, где прячется ренегат!",
        finish_prompt="Перехватчик в Черной Лагуне потоплен, шифры у нас!",
        finish_reply="Вот это добыча! Держи золото и готовься к главному удару Братства у Острова Сирен!",
        gold=3800, xp=850,
        start_record_body="Отправляйтесь к далекой Черной Лагуне на юго-западе и потопите перехватчик 'Гончая Проливов'.",
        done_record_body="Шифры Кранца захвачены. Архилоцман открыл вам финальную операцию Братства.",
        extra_done_cmds=['ADD Item "Beltrop\'s Note" "1"'],
        unlock_dlinks_on_done=[lk_m21],
    )

    # --- GR_M12: Железный заслон Сан-Ферро (Альваро Кортес -> sinistra) ---
    lk_m12, _ = add_battle_mission(
        "GR_M12", "Железный заслон Сан-Ферро", d["cortes"], "sinistra",
        [("GR_M12_E1", "Мятежный капитан", "GR_M12_S1", "Железный Колос", "wargalleon", 6400, 300, "pirate", 7)],
        initial=False,
        start_prompt="Кастелян Кортес, чем помочь арсеналам Сан-Ферро?",
        start_reply="У Крепости Алого Креста на юго-востоке бесчинствует военный галеон 'Железный Колос', похитивший груз пушек. Сравняйте его с водой!",
        finish_prompt="Галеон 'Железный Колос' уничтожен у Крепости Алого Креста!",
        finish_reply="Хвала Армаде! Командор Вальдес в Бастионе Вулкан уже ждет вас с главным боевым поручением!",
        gold=4400, xp=950,
        start_record_body="Потопите похищенный военный галеон 'Железный Колос' у Крепости Алого Креста.",
        done_record_body="Арсеналы Сан-Ферро отомщены. Великий Командор Вальдес открыл вам финальное поручение Армады.",
        extra_done_cmds=['ADD Item "Logbook of \'Nemesis\'" "1"'],
        unlock_dlinks_on_done=[lk_m20],
    )

    # --- GR_M11: Звездные таблицы Соляриса (Анри Валуа -> Kerrat) ---
    lk_m11, _ = add_battle_mission(
        "GR_M11", "Звездные таблицы Соляриса", d["valois"], "Kerrat",
        [("GR_M11_E1", "Шпион Кранца", "GR_M11_S1", "Быстрая Тень", "caravel", 3200, 190, "pirate", 6)],
        initial=False,
        start_prompt="Магистр Валуа, правда ли, что из обсерватории похитили звездные таблицы?",
        start_reply="Увы, да! Быстрая каравелла шпиона скрылась у двойного острова Сент-Астро. Перехватите ее -- таблицы укажут путь к Гроту!",
        finish_prompt="Каравелла у Сент-Астро потоплена, таблицы спасены!",
        finish_reply="Бесценная помощь науке и Лиге Маяков! Консул Селина в Фарос-Норде ждет вас с высшим поручением!",
        gold=3600, xp=850,
        start_record_body="Перехватите и потопите шпионскую каравеллу 'Быстрая Тень' у острова Сент-Астро.",
        done_record_body="Звездные таблицы возвращены. Консул Селина открыла вам решающую миссию Лиги Маяков.",
        extra_done_cmds=['ADD Item "French Secret Documents" "1"'],
        unlock_dlinks_on_done=[lk_m19],
    )

    # --- GR_M10: Золотой конвой Синдиката (Харлан Грейвс -> GR_Crown) ---
    lk_m10, _ = add_battle_mission(
        "GR_M10", "Золотой конвой Синдиката", d["graves"], "GR_Crown",
        [("GR_M10_E1", "Налетчик Скалы", "GR_M10_S1", "Черный Парус", "fgaleon", 3500, 200, "pirate", 6)],
        initial=False,
        start_prompt="Адмирал Грейвс, каково мое задание в восточных водах Синдиката?",
        start_reply="У восточной крепости Скала Акционеров засел корсарский галеон, грабящий наши торговые суда. Потопите его -- и Синдикат оценит ваш вклад!",
        finish_prompt="Налетчик у Скалы Акционеров уничтожен, путь чист!",
        finish_reply="Великолепно, Шарп! Теперь помогите нам с Фортом-Казначеем, а Директор Ворн уже готовит для вас Хартию Синдиката!",
        gold=3800, xp=850,
        start_record_body="Отправляйтесь к восточной крепости Скала Акционеров и уничтожьте галеон 'Черный Парус'.",
        done_record_body="Торговый маршрут Синдиката защищен. Открыты операции 'Осада Форта-Казначея' и 'Ультиматум Синдиката'.",
        unlock_dlinks_on_done=[lk_m15, lk_m18],
    )

    # ==========================================================================
    # АКТ I — ЧУЖАК ЗА РАЗЛОМОМ (GR_M01..GR_M09)
    # ==========================================================================

    # --- GR_M09: Распутье Предела (переход в Акт II — открывает всю географию Акта II!) ---
    lk_m09 = d["caleb"].add_topic(
        "GR_M09_crossroads",
        "Калеб, засада у Острова Сирен раскрыла заговор! Что делаем дальше?",
        "Теперь ты знаешь расклад всего Золотого Предела! Ренегат Виктор Кранц пытается перехватить оба оставшихся Кольца Астролябии. "
        "Я открываю тебе все маршруты Акта II: можешь сразу идти со мной за Вторым Кольцом к Атоллу Заката -- и заодно укрепить флот, "
        "выполняя крупные операции для Адмирала Грейвса (Золотая Гавань), Магистра Валуа (Мыс Солярис), Кастеляна Кортеса (Сан-Ферро), "
        "Архилоцмана Корвина (Приют Туманов) и Гектора Флинта (Риф Вольных Парусов)!",
        [("Отлично! Начинаем большую охоту за Кольцами!", "exit", "GR_M09_StartAct2")],
        initial=False,
    )
    c.action(
        "GR_M09_StartAct2",
        c.dlink_set(lk_m09, 0),
        c.dlink_set(lk_m10, 1),
        c.dlink_set(lk_m11, 1),
        c.dlink_set(lk_m12, 1),
        c.dlink_set(lk_m13, 1),
        c.dlink_set(lk_m14, 1),
        c.dlink_set(lk_m16, 1),
        'ADD Item "Ultimatum" "1"',
        'ADD Expirience "600"',
        c.record("GR_M09_Rec", "Акт II: Война за Ключи Предела",
                 "Перед вами открыт весь 26-островной архипелаг! Найдите Второе Кольцо у Атолла Заката (через Калеба Варда) и выполните операции четырех держав, чтобы заработать золото, флот и союзников."),
    )
    c.register_tag("GR_M09", kind="main_story", title="Распутье Предела")

    # --- GR_M08: Перекресток четырех ветров (Форт Меридиан -> бой у Острова Сирен GR_Siren) ---
    lk_m08, _ = add_battle_mission(
        "GR_M08", "Перекресток четырех ветров", d["tav_GR_Meridian"], "GR_Siren",
        [("GR_M08_E1", "Агент Кранца", "GR_M08_S1", "Двойной Вымпел", "pinas", 2700, 160, "pirate", 5)],
        initial=False,
        start_prompt="Мне передали, что на Форте Меридиан раскрыт заговор против всех четырех держав!",
        start_reply="Тише, капитан! У соседнего Острова Сирен стоит пинас наемников адмирала-ренегата Кранца. Они скупают сведения об Астролябии. Перехватите его!",
        finish_prompt="Пинас наемников у Острова Сирен потоплен!",
        finish_reply="Вот бумаги с их шлюпки! Спешите к Калебу Варду в Порт-Аурелию -- начинается большая война за Ключи Предела!",
        gold=2600, xp=650,
        start_record_body="Перехватите и потопите пинас агентов Кранца 'Двойной Вымпел' у Острова Сирен.",
        done_record_body="Заговор раскрыт! Вернитесь к Калебу Варду в Порт-Аурелию для перехода во II акт.",
        unlock_dlinks_on_done=[lk_m09],
    )

    # --- GR_M07: Первое Кольцо (Северное — тайный Пик Буревестника Inachetla) ---
    lk_m07, _ = add_battle_mission(
        "GR_M07", "Северное Кольцо Астролябии", d["caleb"], "Inachetla",
        [("GR_M07_E1", "Капитан Ледяной Хват", "GR_M07_S1", "Ледяной Клык", "abrig", 2300, 135, "pirate", 5)],
        initial=False,
        start_prompt="Калеб, я побывал у держав и узнал координаты Первого Кольца Астролябии!",
        start_reply="Блестяще! Я отметил на карте северный Пик Буревестника. Там в скальной тени прячется вооруженный бриг 'Ледяной Клык' с Северным Кольцом. Добудь его!",
        finish_prompt="'Ледяной Клык' повержен, Северное Кольцо Астролябии у меня!",
        finish_reply="Первое Кольцо идеально вошло в паз твоей Астролябии! Теперь иди в центр карты -- в таверну Форта Меридиан, там перехватили агента ренегатов!",
        gold=2500, xp=600,
        start_record_body="Отправляйтесь к тайному Пику Буревестника на севере карты и отбейте Северное Кольцо Астролябии у брига 'Ледяной Клык'.",
        done_record_body="Северное Кольцо добыто! Посетите трактирщика Марселя Жиро на нейтральном острове Форт Меридиан.",
        extra_start_cmds=['OPEN Location "Inachetla.ship"'],
        extra_done_cmds=['ADD Item "Piece of treasure map" "1"'],
        unlock_dlinks_on_done=[lk_m08],
    )

    # --- GR_M06: Зал Совета Туманов (Архилоцман Корвин Вейл, Приют Туманов -> Бухта Обломков GR_Wreckbay) ---
    lk_m06, _ = add_battle_mission(
        "GR_M06", "Зал Совета Туманов", d["corvin"], "GR_Wreckbay",
        [("GR_M06_E1", "Охотник за головами", "GR_M06_S1", "Крюк Тумана", "brig", 1400, 100, "pirate", 4)],
        initial=False,
        start_prompt="Архилоцман Корвин, я пришел узнать правду о Братстве Туманов и Астролябии.",
        start_reply="Смелость у тебя есть, Шарп, раз сам явился в мой Зал Совета. Покажи, на что способен: у Бухты Обломков рыщет охотник за нашими судами. Потопи его -- и поговорим как равные!",
        finish_prompt="Охотник у Бухты Обломков пошел на корм рыбам!",
        finish_reply="Ха! Уважаю дело, а не болтовню. Запомни, Шарп: Первое Кольцо Астролябии спрятано далеко на севере -- у Пика Буревестника! Возвращайся к своему картографу!",
        gold=1800, xp=450,
        start_record_body="Архилоцман Корвин Вейл поручил испытать себя в бою против брига 'Крюк Тумана' у Бухты Обломков.",
        done_record_body="Испытание Братства пройдено! Корвин Вейл открыл наводку на Северное Кольцо у Пика Буревестника. Сообщите Калебу Варду!",
        unlock_dlinks_on_done=[lk_m07],
    )

    # --- GR_M05: Пепел Бастиона Вулкан (Родриго Вальдес -> Кальдера Железа GR_Caldera) ---
    lk_m05, _ = add_battle_mission(
        "GR_M05", "Пепел Бастиона Вулкан", d["valdes"], "GR_Caldera",
        [("GR_M05_E1", "Мятежный шкипер", "GR_M05_S1", "Багровый Молот", "brig", 1450, 105, "pirate", 4)],
        initial=False,
        start_prompt="Командор Вальдес, я капитан Шарп. Ищу сведения о древнем Архиве и готов доказать делом свою силу.",
        start_reply="Слова ничего не стоят. У нашей восточной цитадели Кальдера Железа дезертир захватил бриг. Уничтожьте предателя -- и Железная Армада запомнит ваше имя!",
        finish_prompt="Мятежник у Кальдеры Железа наказан!",
        finish_reply="Достойно! Моя разведка доносит, что ниточка к Северному Кольцу тянется к Архилоцману Корвину Вейлу в Приюте Туманов. Держите золото!",
        gold=1700, xp=420,
        start_record_body="Потопите мятежный бриг 'Багровый Молот' у юго-восточного острова Кальдера Железа.",
        done_record_body="Железная Армада оценила вашу доблесть. Можно идти на переговоры к Архилоцману Корвину Вейлу в Приют Туманов или к Калебу Варду.",
        unlock_dlinks_on_done=[lk_m06, lk_m07],
    )

    # --- GR_M04: Свет Фарос-Норда (Консул Селина Делакруа -> Мыс Солярис d'Orange) ---
    lk_m04, _ = add_battle_mission(
        "GR_M04", "Свет Фарос-Норда", d["selina"], "d'Orange",
        [("GR_M04_E1", "Северный капер", "GR_M04_S1", "Северный Волк", "bark", 1300, 80, "pirate", 4)],
        initial=False,
        start_prompt="Консул Делакруа, я прибыл из Порт-Аурелии. Правда ли, что Лига Маяков знает о тайне Астролябии Разлома?",
        start_reply="Астролябия Разлома?! Ее не видели полвека! Помогите нам сначала: капер 'Северный Волк' грабит ученые барки у Мыса Солярис. Прогоните его -- и я открою архивы Лиги!",
        finish_prompt="Капер 'Северный Волк' у Мыса Солярис потоплен!",
        finish_reply="Благодарю, Шарп! Наши картографы уверены: первое кольцо скрыто у Пика Буревестника, но вам стоит также посетить Командора Вальдеса в Бастионе Вулкан и Корвина Вейла в Приюте Туманов!",
        gold=1600, xp=400,
        start_record_body="Уничтожьте капера 'Северный Волк' у берегов Мыса Солярис по поручению Консула Селины Делакруа.",
        done_record_body="Лига Маяков стала вашим союзником. Открыты визиты к Командору Вальдесу (Бастион Вулкан), Корвину Вейлу (Приют Туманов) и поход за Северным Кольцом.",
        unlock_dlinks_on_done=[lk_m05, lk_m06, lk_m07],
    )

    # --- GR_M03: Аудиенция в Бирже Компаса (Директор Кассиан Ворн -> Порт-Меркурий GR_Birse) ---
    lk_m03, _ = add_battle_mission(
        "GR_M03", "Биржа Компаса", d["vorn"], "GR_Birse",
        [("GR_M03_E1", "Курьер-налетчик", "GR_M03_S1", "Ртутный Шквал", "bark", 1150, 68, "pirate", 3)],
        initial=False,
        start_prompt="Директор Ворн, я расчистил рейд Порт-Аурелии. Готов взять первое поручение Золотого Синдиката.",
        start_reply="О вас уже доложили, Шарп. У северного порта Синдиката -- Порт-Меркурия -- перехватчик украл нашу шифровку. Потопите его, и Биржа оплатит вам экспедицию к другим державам!",
        finish_prompt="Налетчик у Порт-Меркурия уничтожен, шифровка Биржи в безопасности!",
        finish_reply="Отличная хватка! Теперь отправляйтесь на северо-запад, в Фарос-Норд, к Консулу Селине Делакруа -- у Лиги Маяков есть ключ к загадке вашей Астролябии. "
                     "А если потянет к вольным корсарам -- можете заглянуть и в Приют Туманов к Корвину Вейлу!",
        gold=1500, xp=350,
        start_record_body="Отправляйтесь к Порт-Меркурию на севере Внутреннего Моря и потопите барк 'Ртутный Шквал'.",
        done_record_body="Директор Ворн наградил вас. Путь открыт к Лиге Маяков (Фарос-Норд), Железной Армаде (Бастион Вулкан) и Братству Туманов (Приют Туманов)!",
        extra_start_cmds=['ADD Item "Note" "1"'],
        unlock_dlinks_on_done=[lk_m04, lk_m05, lk_m06],
    )

    # --- GR_M02: Проба парусов (первый морской бой прямо у Порт-Аурелии Highrock!) ---
    lk_m02, _ = add_battle_mission(
        "GR_M02", "Проба парусов", d["caleb"], "Highrock",
        [("GR_M02_E1", "Ганс Ворон", "GR_M02_S1", "Черный Скат", "sloop", 720, 34, "pirate", 2)],
        initial=False,
        start_prompt="Калеб, с чего мне начать в этом новом океане? Мне нужны деньги и уважение в порту!",
        start_reply="Прямо на внешнем рейде Порт-Аурелии наглеет рейдер Ганс Ворон на шлюпе 'Черный Скат'. "
                    "Выйди в море, потопи его -- и Директор Кассиан Ворн в Бирже Компаса сразу примет тебя с почетом!",
        finish_prompt="Шлюп 'Черный Скат' пошел на дно прямо у маяка Порт-Аурелии!",
        finish_reply="Вот это хватка настоящего капитана! Бери 1000 золотых, загляни в таверну 'Золотой Компас' к штурману Артуру Стерлингу и ступай в Биржу Компаса к Директору Кассиану Ворну!",
        gold=1000, xp=300,
        start_record_body="Выйдите в море из Порт-Аурелии и потопите вражеский шлюп 'Черный Скат' (капитан Ганс Ворон).",
        done_record_body="Первый бой в Золотом Пределе выигран! Направляйтесь в Биржу Компаса (Резиденция Порт-Аурелии) к Директору Кассиану Ворну.",
        unlock_dlinks_on_done=[lk_m03],
    )

    # --- GR_M01: Берег Порт-Аурелии (Стартовый квест — доступен с 1-й секунды у Олдрика Крейна И у Калеба Варда!) ---
    lk_m01_tav = d["tav_Jeremy Windem"].add_topic(
        "GR_M01_start",
        "Олдрик, что это за архипелаг и кому мне здесь доверять?",
        "Ты в Золотом Пределе, капитан -- за стеной Западного Разлома! Здесь двадцать шесть островов и четыре державы: "
        "Золотой Синдикат здесь в Порт-Аурелии, Лига Маяков на северо-западе, Железная Армада на вулканах юго-востока и Братство Туманов в рифах юга. "
        "Выйди на площадь к картографу Калебу Варду -- он сразу узнал твою Астролябию и даст первое боевое дело. А в углу сидит штурман Артур Стерлинг, если нужен офицер!",
        [("Спасибо, Олдрик! Сейчас же найду Калеба Варда!", "exit", "GR_M01_FromTav")],
        initial=True,
    )
    lk_m01_cal = d["caleb"].add_topic(
        "GR_M01_meet",
        "Откуда вы знаете мое имя и что это за Астролябия у меня на груди?",
        "Ваше имя гремело еще в Старом Свете, капитан Шарп! А эта бронзовая Астролябия -- реликвия Первооткрывателей, "
        "которые первыми нашли путь в Золотой Предел. Если собрать три недостающих Золотых Кольца, она откроет Архив Первооткрывателей в центре океана! "
        "Давайте начнем с малого -- помогите гавани Порт-Аурелии и заработайте имя!",
        [("Звучит как достойное приключение! Готов к первому заданию.", "node_GR_M02_start", "GR_M01_FromCal")],
        initial=True,
    )
    rec_m01 = c.record(
        "GR_M01_Rec",
        "Берег Порт-Аурелии",
        "Шторм Западного Разлома принес ваш шлюп 'Златокрыл' в Порт-Аурелию -- столицу Золотого Синдиката. "
        "Картограф Калеб Вард на площади знает тайну вашей Астролябии Разлома и готов дать первое боевое поручение. "
        "В таверне 'Золотой Компас' можно нанять штурмана Артура Стерлинга.",
    )
    # Любой из двух собеседников завершает вводное задание один раз.
    for action_name in ("GR_M01_FromTav", "GR_M01_FromCal"):
        c.action(
            action_name,
            c.dlink_set(lk_m01_cal, 0),
            c.dlink_set(lk_m01_tav, 0),
            c.dlink_set(lk_m02, 1),
            'ADD Item "money" "500"',
            'ADD Expirience "150"',
            rec_m01,
        )
    c.register_tag("GR_M01", kind="main_story", title="Берег Порт-Аурелии")

    # Быстрый выход к текущему кораблю у Калеба и Олдрика.
    c.action("GR_QuickSail_PortAurelia", 'SET_FOR Person "Nicolas Sharp" Location "Highrock.ship"')
    d["caleb"].add_topic(
        "quick_sail_cal",
        "Проводите меня к кораблю. Хочу выйти в море.",
        "Ваш корабль готов к отплытию на рейде Порт-Аурелии! В море нажмите Enter, выберите значок карты и нажмите Enter еще раз.",
        [("Отправляемся в море!", "exit", "GR_QuickSail_PortAurelia"), ("Еще пройдусь по городу.", "exit", None)],
        initial=True,
    )
    d["tav_Jeremy Windem"].add_topic(
        "quick_sail_tav",
        "Пора на борт. Выходим в море.",
        "Попутного ветра, капитан! В море жми Enter (иконка карты) и еще раз Enter -- сразу попадешь на Глобальную Карту Золотого Предела!",
        [("Поднять паруса! (Выйти в море)", "exit", "GR_QuickSail_PortAurelia"), ("Останусь пока в таверне.", "exit", None)],
        initial=True,
    )

    # Стартовый boot-скрипт add_medallion.a: сразу пишет в журнал вводную запись про Золотой Предел + шпаргалку управления!
    rec_intro = c.record(
        "GR_Intro_Log",
        "Золотой Предел: Новое начало (Управление и Карта)",
        "После шторма в Западном Разломе ваш шлюп 'Златокрыл' прибило к Порт-Аурелии -- столице Золотого Синдиката. "
        "Поговорите с картографом Калебом Вардом на площади или с Олдриком Крейном в таверне 'Золотой Компас'!\n"
        "ПОДСКАЗКА: WASD -- шаг и паруса, Shift -- бег, E или Пробел -- разговор / двери / пирс за южной аркой. "
        "КАК ОТКРЫТЬ КАРТУ: выйдите в море (через южные ворота или диалог с Калебом/Олдриком), затем в море нажмите Enter (меню действий) -> иконка Карты -> Enter! "
        "СУДОВОЙ ЖУРНАЛ: нажмите F1 и выберите вкладку 'Журнал'.",
    )
    c.boot_commands.append(rec_intro)


def _build_side_contracts(c: GoldenReachStoryBuilder, d: dict) -> None:
    """24 побочных контракта (GR_S01..GR_S24): 14 морских боёв + 10 торговых заказов по всем 26 островам."""

    # --- 14 БОЕВЫХ ПОБОЧНЫХ КОНТРАКТОВ (GR_S01..GR_S14) ---
    combat_sides = [
        ("GR_S01", "Охота на налетчика Порт-Аурелии",  d["tav_Jeremy Windem"],        "Highrock",     "Грег Косой",       "Хромой Краб",    "pink",     780,  36, 900,  220),
        ("GR_S02", "Контрабандист Золотой Гавани",     d["tav_Thomas Hancock"],       "Tendales",     "Дэнни Мрак",       "Тихий Барк",     "bark",     1100, 60, 1200, 280),
        ("GR_S03", "Корсар пролива Казначея",          d["tav_Alfred Stergen"],       "DeadIsland",   "Фредди Шрам",      "Ржавый Клин",    "brig",     1400, 95, 1600, 350),
        ("GR_S04", "Налетчик рифов Порт-Меркурия",     d["tav_GR_Birse"],             "GR_Birse",     "Бернард Пек",      "Пена Рифа",      "bark",     1200, 70, 1400, 320),
        ("GR_S05", "Морской волк Скалы Акционеров",    d["tav_GR_Crown"],             "GR_Crown",     "Кевин Стервятник", "Острый Мыс",     "abrig",    2100, 130,2200, 460),
        ("GR_S06", "Разбойник Фарос-Норда",            d["tav_Nuare Senaingan"],      "Belflor",      "Жак Бешеный",      "Темный Фонарь",  "brig",     1350, 90, 1500, 340),
        ("GR_S07", "Пират Мыса Солярис",               d["tav_Jean-Paul Brienne"],    "d'Orange",     "Анри Резвый",      "Кривой Парус",   "bark",     1250, 75, 1400, 310),
        ("GR_S08", "Охотник Белой Бухты",              d["tav_Bruyant Nemours"],      "Omory",        "Лоран Гром",       "Белая Акула",    "abrig",    2000, 120,2000, 420),
        ("GR_S09", "Дезертир Бастиона Вулкан",         d["tav_Salvadore Engano"],     "avilia",       "Рауль Пепел",      "Огненный Хвост", "pinas",    2600, 155,2600, 520),
        ("GR_S10", "Капер пролива Сан-Ферро",          d["tav_Arnau Manlleu"],        "Ballena",      "Мануэль Коготь",   "Черный Молот",   "caravel",  2900, 175,2800, 560),
        ("GR_S11", "Корсар Кальдеры Железа",           d["tav_GR_Caldera"],           "GR_Caldera",   "Томас Клык",       "Лавовый Ветер",  "gr_ironclad", 9000,  260,3800, 720),
        ("GR_S12", "Предатель Приюта Туманов",         d["tav_Francis Dullarse"],     "Gray Sails",   "Билли Крыса",      "Гнилой Трюм",    "gr_xebec",    2900,  150,2400, 500),
        ("GR_S13", "Соперник из Бухты Обломков",       d["tav_GR_Wreckbay"],          "GR_Wreckbay",  "Спайк Якорь",      "Обломок Судьбы", "gr_xebec",    3200,  170,2700, 540),
        ("GR_S14", "Призрак Черной Лагуны",            d["tav_GR_Blackreef"],         "GR_Blackreef", "Хьюго Туман",      "Ночная Волна",   "gr_clipper",  6200,  240,4500, 880),
    ]
    for sid, title, gdlg, isl, cap_nm, shp_nm, shp_cls, hull, crew, gold, xp in combat_sides:
        epid = f"{sid}_Boss"
        c.add_sea_captain(epid, cap_nm, f"{sid}_Shp", shp_nm, shp_cls, hull=hull, crew=crew, playside="pirate", rank=5)
        ql_id = f"{sid}_QL"
        act_s = f"{sid}_Start"
        act_cb = f"{sid}_Won"
        act_d = f"{sid}_Done"

        lk_s = gdlg.add_topic(
            f"{sid}_take",
            f"Есть ли боевой контракт в местных водах?",
            f"Как раз ищем смелого капитана! У берегов рыщет {cap_nm} на корабле '{shp_nm}'. Потопите его -- заплачу {gold} золотых!",
            [("Берусь за контракт!", "exit", act_s), ("Может позже.", "exit", None)],
            initial=True,
        )
        lk_d = gdlg.add_topic(
            f"{sid}_claim",
            f"Контракт выполнен: '{shp_nm}' пошел ко дну!",
            f"Отличная работа, капитан Шарп! Держите честно заработанные {gold} золотых!",
            [("Спасибо, приятно иметь дело.", "exit", act_d)],
            initial=False,
        )
        rec_s = c.record(f"{sid}_RecS", f"Контракт: {title}", f"Выйдите в море у порта и потопите корабль '{shp_nm}' (капитан {cap_nm}). Награда: {gold} золотых.")
        rec_d = c.record(f"{sid}_RecD", f"Контракт выполнен: {title}", f"Корабль '{shp_nm}' уничтожен, награда {gold} золотых получена.")

        c.action(
            act_s,
            c.dlink_set(lk_s, 0),
            f'SET_FOR Person "{epid}" Location "{isl}.ship"',
            f'LAUNCH Story_line "{ql_id}"',
            f'SET_FOR Story_line "{ql_id}" Quest "{sid}_Kill"',
            rec_s,
        )
        c.action(
            act_cb,
            f'SET_FOR Story_line "{ql_id}" Quest "void_end"',
            c.dlink_set(lk_d, 1),
            'ADD Expirience "100"',
        )
        c.sink_quest(ql_id, [(f"{sid}_Kill", epid)], act_cb)
        c.action(
            act_d,
            c.dlink_set(lk_d, 0),
            f'ADD Item "money" "{gold}"',
            f'ADD Expirience "{xp}"',
            'ADD Reputation "1"',
            rec_d,
        )
        c.register_tag(sid, kind="side_battle", title=title, island=isl)

    # --- 10 ТОРГОВЫХ КОНТРАКТОВ (GR_S15..GR_S24, нативный cond_has_goods!) ---
    trade_sides = [
        ("GR_S15", "Поставка рома в Порт-Аурелию",      d["store_George Havensile"],      "Rum",       18, "рома",           1400, 260),
        ("GR_S16", "Кофе для Фарос-Норда",              d["store_Jean Neuville"],         "Coffee",    20, "кофе",           1800, 300),
        ("GR_S17", "Какао для Бастиона Вулкан",         d["store_Lorenzo Marquez Avido"], "Chocolate", 20, "какао",          1900, 320),
        ("GR_S18", "Полотно для Приюта Туманов",        d["store_Munito Hernando"],       "Linen",     22, "полотна",        1600, 280),
        ("GR_S19", "Красное дерево для Форта Меридиан", d["store_GR_Meridian"],           "Mahogany",  16, "красного дерева",2200, 360),
        ("GR_S20", "Эбен для Острова Сирен",            d["store_GR_Siren"],              "Ebony",     14, "черного дерева", 2600, 400),
        ("GR_S21", "Вино для Сент-Астро",               d["store_Eustache Heumont"],      "Wine",      20, "вина",           1700, 290),
        ("GR_S22", "Табак для Порт-Верити",             d["store_Tchia Hoa"],             "Tobacco",   22, "табака",         1650, 290),
        ("GR_S23", "Сахар для Острова Компаса",         d["store_John Burtons"],          "Sugar",     24, "сахара",         1500, 270),
        ("GR_S24", "Доски для Крепости Алого Креста",   d["store_Valdrio Garcia"],        "Planks",    25, "досок",          1450, 260),
    ]
    for sid, title, sdlg, goods_id, qty, goods_ru, gold, xp in trade_sides:
        ql_id = f"{sid}_QL"
        act_s = f"{sid}_Start"
        act_cb = f"{sid}_Ready"
        act_d = f"{sid}_Done"

        lk_s = sdlg.add_topic(
            f"{sid}_take",
            "Нужна ли срочная поставка какого-нибудь груза?",
            f"Очень кстати, капитан! Мне срочно нужно {qty} ц {goods_ru}. Доставите в мой порт -- сверху рынка заплачу премию {gold} золотых!",
            [("Договорились, доставлю груз!", "exit", act_s), ("Пока трюм занят.", "exit", None)],
            initial=True,
        )
        lk_d = sdlg.add_topic(
            f"{sid}_claim",
            f"Я привез {qty} ц {goods_ru} по нашему договору.",
            f"Точно в срок и отличного качества! Забирайте ваши {gold} золотых премии, капитан Шарп!",
            [("Приятно торговать!", "exit", act_d)],
            initial=False,
        )
        rec_s = c.record(f"{sid}_RecS", f"Торговый заказ: {title}", f"Привезите {qty} ц {goods_ru} и сдайте торговцу. Премия: {gold} золотых.")
        rec_d = c.record(f"{sid}_RecD", f"Заказ выполнен: {title}", f"Вы доставили {qty} ц {goods_ru} и получили премию {gold} золотых.")

        c.action(
            act_s,
            c.dlink_set(lk_s, 0),
            f'LAUNCH Story_line "{ql_id}"',
            f'SET_FOR Story_line "{ql_id}" Quest "{sid}_HasGoods"',
            rec_s,
        )
        c.action(
            act_cb,
            f'SET_FOR Story_line "{ql_id}" Quest "void_end"',
            c.dlink_set(lk_d, 1),
        )
        c.quest_line(ql_id, [QuestStage(f"{sid}_HasGoods", act_cb, cond_has_goods(goods_id, qty))])
        c.action(
            act_d,
            c.dlink_set(lk_d, 0),
            f'DELETE Goods "{goods_id}" "{qty}"',
            f'ADD Item "money" "{gold}"',
            f'ADD Expirience "{xp}"',
            'ADD Reputation "1"',
            rec_d,
        )
        c.register_tag(sid, kind="side_trade", title=title, goods=goods_id, qty=qty)

    isl_by_id = {isl.id.lower(): isl for isl in ISLANDS}
    enrich_all_dialogs_and_records(c, d, isl_by_id)


def build_golden_reach_story(base_game: str | Path, target_game: str | Path) -> dict:
    c = GoldenReachStoryBuilder(Path(base_game), Path(target_game))
    d = _setup_items_and_stock_cast(c)
    _build_main_campaign(c, d)
    _build_side_contracts(c, d)
    return c.build()


if __name__ == "__main__":
    base = sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).resolve().parent.parent.parent / "Game")
    target = sys.argv[2] if len(sys.argv) > 2 else str(Path(__file__).resolve().parent.parent / "Evidence" / "qa-poc" / "Game")
    res = build_golden_reach_story(base, target)
    print(
        f"[STORY] OK! files={res['files_written']} new_npcs={res['npcs']} "
        f"reworked_stock={res['reworked_stock_npcs']} retired_stock={res['retired_stock_npcs']} "
        f"ships={res['ships']} dialogs={res['dialogs']} actions={res['actions']} "
        f"quests={res['quests']} records={res['records']} tags={len(res['tags'])}"
    )
