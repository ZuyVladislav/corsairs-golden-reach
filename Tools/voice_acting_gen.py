"""Генератор живой русской озвучки ключевых персонажей «Корсары II: Золотой Предел».

Использует 100% локальную оффлайн-модель Silero TTS v4_ru (48 kHz, 5 живых русских дикторов:
eugene, aidar, baya, xenia, kseniya) с явной расстановкой ударений '+', индивидуальным
питчем и темпом (asetrate + atempo), тембральной обработкой и акустикой 6 типов помещений
(зал, таверна, лавка, верфь, улица, эхо Грота Первооткрывателей).

Озвучивает всех 91 ключевых персонажей кампании (с кешированием в Assets/voices/*.wav):
  - 7 правителей/лидеров 4 держав (+ 6 Fake-двойников на случай захвата городов!),
  - Архилоцмана Корвина Вейла, Гектора Флинта, Калеба Варда, Магистра Ориона,
  - 4 вербуемых офицеров-соратников (Артур, Клер, Диего, Рейвен),
  - Всех 22 трактирщиков (вкл. Олдрика Крейна и новых 11 трактирщиков островов),
  - Всех 22 торговцев и всех 18 мастеров верфей (вкл. новые острова),
  - Всех 9 уличных жителей и гвардейцев стартовой столицы Порт-Аурелии!

Технические гарантии Storm 1.0:
  - Строгий нативный формат WAV: 1ch (mono), 22050 Hz, 16-bit PCM (pcm_s16le).
  - Нормализация loudnorm -15 LUFS, пик <= -0.5 dB, RMS > -35 dB, длительность 1.5..8.0 с.
  - Автоматическая регистрация всех новых персонажей GR_* в RESOURCE/SOUNDS/msound.ini
    и исправление бага оригинального msound.ini (gunreadystern -> _GunReadyS).
"""
from __future__ import annotations

import hashlib
import math
import os
import re
import shutil
import stat
import subprocess
import sys
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
VOICE_CACHE = ROOT_DIR / "Assets" / "voices"

SILERO_MODEL_URL = "https://models.silero.ai/models/tts/ru/v4_ru.pt"
SILERO_CANDIDATE_PATHS = [
    Path.home() / ".cache" / "torch" / "hub" / "snakers4_silero-models_master" / "src" / "silero" / "model" / "v4_ru.pt",
    ROOT_DIR / "Assets" / "models" / "v4_ru.pt",
]
SILERO_SR = 48000

# 5 живых русских дикторов Silero v4_ru
EUGENE = "eugene"    # Суровые капитаны, лидеры, Корвин Вейл, Вальдес, Орион, ветераны
AIDAR = "aidar"      # Ворн, Валуа, Олдрик Крейн, Калеб Вард, торговцы, интеллигенция
BAYA = "baya"        # Благородный властный женский — Консул Селина Делакруа
XENIA = "xenia"      # Уверенный женский — канонир Клер де Монфор, Клара Вэнс
KSENIYA = "kseniya"  # Живой звонкий женский — Елена Портовая


@dataclass(frozen=True)
class VoiceSpec:
    pid: str          # ID персонажа (имя .wav в RESOURCE/SOUNDS/<pid>.wav и ключ в msound.ini)
    text: str         # Реплика с явными ударениями '+' ПЕРЕД ударной гласной
    speaker: str      # eugene | aidar | baya | xenia | kseniya
    pitch: float      # множитель высоты тона (напр. 0.90 ниже .. 1.07 выше)
    speed: float      # множитель итогового темпа речи (напр. 0.90 медленнее .. 1.09 быстрее)
    acoustic: str     # hall | tavern | store | yard | street | grot
    bass_db: float = 0.0
    alias_of: str | None = None  # для Fake_* копируем готовый WAV оригинала


# Полный реестр всех 91 ключевых персонажей «Золотого Предела»
VOICE_CAST: list[VoiceSpec] = [
    # --- 1. ГЛАВНЫЕ ЛИДЕРЫ ДЕРЖАВ И СЮЖЕТНЫЕ ГЕРОИ ---
    VoiceSpec(
        "Desmond Ray Beltrop",
        "Проход+и к стол+у, Ш+арп. Я К+орвин В+ейл, Архил+оцман Бр+атства Тум+анов. Здесь реш+ают не корол+и, а те, кто зн+ает фарв+атер.",
        EUGENE, 0.93, 0.99, "hall", bass_db=3.5,
    ),
    VoiceSpec(
        "Samuel Mortons",
        "Добр+о пож+аловать в Б+иржу К+омпаса, капит+ан Ш+арп. Я Касси+ан В+орн, Дир+ектор Золот+ого Синдик+ата.",
        AIDAR, 0.95, 0.97, "hall", bass_db=2.5,
    ),
    VoiceSpec("Fake Mortons", "", AIDAR, 1.0, 1.0, "hall", alias_of="Samuel Mortons"),
    VoiceSpec(
        "John Clifford Brin",
        "Здр+авия жел+аю, капит+ан! Я адмир+ал Х+арлан Гр+ейвс, хран+итель Золот+ой Г+авани и фл+ота Синдик+ата.",
        EUGENE, 0.93, 1.00, "hall", bass_db=3.5,
    ),
    VoiceSpec("Fake Brin", "", EUGENE, 1.0, 1.0, "hall", alias_of="John Clifford Brin"),
    VoiceSpec(
        "Francois de Bijou",
        "Свет маяк+ов да хран+ит ваш к+иль, капит+ан Ш+арп. Я К+онсул Сел+ина Делакру+а из Ф+арос-Н+орда.",
        BAYA, 0.97, 0.96, "hall", bass_db=1.5,
    ),
    VoiceSpec("Fake de Bijou", "", BAYA, 1.0, 1.0, "hall", alias_of="Francois de Bijou"),
    VoiceSpec(
        "Nicolas de Montferrat",
        "Прив+етствую в обсерват+ории М+ыса Сол+ярис, капит+ан. Я маг+истр Анр+и Валу+а, гл+авный карт+ограф Л+иги Маяк+ов.",
        AIDAR, 0.98, 0.96, "hall", bass_db=1.0,
    ),
    VoiceSpec("Fake Montferrat", "", AIDAR, 1.0, 1.0, "hall", alias_of="Nicolas de Montferrat"),
    VoiceSpec(
        "Ricardo Ferrer de Mercadal",
        "Вы сто+ите в цитад+ели Басти+она Вулк+ан, капит+ан. Я Вел+икий Команд+ор Родр+иго де Вальд+ес, глав+а Жел+езной Арм+ады!",
        EUGENE, 0.92, 0.97, "hall", bass_db=3.8,
    ),
    VoiceSpec("Fake Mercadal", "", EUGENE, 1.0, 1.0, "hall", alias_of="Ricardo Ferrer de Mercadal"),
    VoiceSpec(
        "Guilabertus de Muntral",
        "Сан-Ф+ерро, к+узница Жел+езной Арм+ады, капит+ан. Я кастел+ян +Альваро де Корт+ес. Чем вы пол+езны н+ашему фл+оту?",
        EUGENE, 0.94, 0.99, "hall", bass_db=3.0,
    ),
    VoiceSpec("Fake Muntral", "", EUGENE, 1.0, 1.0, "hall", alias_of="Guilabertus de Muntral"),
    VoiceSpec(
        "Olaf Ulsson",
        "А, капит+ан со Златокр+ыла! Я Г+ектор Фл+инт, старшин+а Р+ифа В+ольных Парус+ов. Сад+ись, пок+а ром не в+ыдохся!",
        EUGENE, 0.95, 1.04, "tavern", bass_db=3.5,
    ),
    VoiceSpec(
        "GR_CalebWard",
        "Капит+ан Никол+ас Ш+арп! Не в+ерю сво+им глаз+ам, вы прошл+и сквозь З+ападный Разл+ом! Я К+алеб В+ард, карт+ограф экспед+иции.",
        AIDAR, 1.04, 1.05, "street", bass_db=0.0,
    ),
    VoiceSpec(
        "GR_MasterOrion",
        "Ты всё же дош+ёл до Гр+ота Первооткрыв+ателей, капит+ан Ш+арп. Я маг+истр Ори+он, посл+едний хран+итель Арх+ива.",
        EUGENE, 0.92, 0.95, "grot", bass_db=3.5,
    ),

    # --- 2. ЧЕТЫРЕ ВЕРБУЕМЫХ ОФИЦЕРА-СОРАТНИКА ---
    VoiceSpec(
        "GR_Off_Arthur",
        "Шт+урман Арт+ур Ст+ерлинг, б+ывший навиг+атор Золот+ого Синдик+ата. Зн+аю теч+ения Вн+утреннего М+оря как сво+и пять п+альцев!",
        AIDAR, 0.99, 1.02, "tavern", bass_db=1.5,
    ),
    VoiceSpec(
        "GR_Off_Claire",
        "Канон+ир Кл+ер де Монф+ор из артиллер+ийской шк+олы Ф+арос-Н+орда. С трёх к+абельтовых собь+ю гр+от-м+ачту в шторм!",
        XENIA, 1.01, 1.03, "tavern", bass_db=1.0,
    ),
    VoiceSpec(
        "GR_Off_Diego",
        "Аборд+ажный м+астер Ди+его де С+ото, ветер+ан Жел+езной Арм+ады. +Если дойд+ёт до клинк+ов на п+алубе, я ид+у п+ервым!",
        EUGENE, 0.91, 1.00, "tavern", bass_db=4.0,
    ),
    VoiceSpec(
        "GR_Off_Raven",
        "Р+ейвен Бл+эквуд, л+оцман и м+астер поч+инки Бр+атства Тум+анов. С мо+ими рук+ами ваш кор+абль пережив+ёт люб+ой шквал!",
        EUGENE, 0.97, 1.04, "tavern", bass_db=2.5,
    ),

    # --- 3. СТОКОВЫЕ ТРАКТИРЩИКИ (11) ---
    VoiceSpec(
        "Jeremy Windem",
        "Заход+и, капит+ан Ш+арп! Я +Олдрик Кр+ейн из Золот+ого К+омпаса. Прис+ядь, расскаж+у, кто пр+авит +этим оке+аном!",
        AIDAR, 0.94, 1.06, "tavern", bass_db=2.5,
    ),
    VoiceSpec(
        "Thomas Hancock",
        "Прив+етствую в +Якоре Акцион+ера, капит+ан! Я М+аркус Бл+ейк. Здесь пьют шк+иперы Золот+ой Г+авани и офиц+еры Синдик+ата.",
        AIDAR, 0.96, 1.07, "tavern", bass_db=2.0,
    ),
    VoiceSpec(
        "Alfred Stergen",
        "Кр+ужку +эля в Ф+орте-Казнач+ее, капит+ан? Я Т+обиас Гр+ей. Ч+ерез н+ашу г+авань прох+одят все конв+ои Вн+утреннего М+оря.",
        EUGENE, 0.96, 1.04, "tavern", bass_db=2.5,
    ),
    VoiceSpec(
        "Nuare Senaingan",
        "Добр+о пож+аловать в Ог+онь Ф+ароса, капит+ан! Я Жан-Л+юк Мор+о. В Ф+арос-Н+орде моряк+и д+елятся к+артами за вин+ом.",
        AIDAR, 1.02, 1.06, "tavern", bass_db=1.0,
    ),
    VoiceSpec(
        "Jean-Paul Brienne",
        "Д+обрый в+етер, капит+ан! Я Эть+ен Лор+ан, хоз+яин тав+ерны под обсерват+орией М+ыса Сол+ярис.",
        AIDAR, 1.04, 1.00, "tavern", bass_db=0.5,
    ),
    VoiceSpec(
        "Bruyant Nemours",
        "Заход+ите погр+еться, капит+ан! Я Пь+ер Вернь+е. В Б+елой Б+ухте стр+оят с+амые лёгкие бригант+ины Л+иги.",
        AIDAR, 0.99, 1.03, "tavern", bass_db=1.5,
    ),
    VoiceSpec(
        "Salvadore Engano",
        "Ж+арко н+ынче у подн+ожия вулк+ана, а, капит+ан? Я Мат+ео Сол+ано. Мо+ё вин+о остуд+ит д+аже пушкар+я Жел+езной Арм+ады!",
        EUGENE, 0.95, 1.03, "tavern", bass_db=3.0,
    ),
    VoiceSpec(
        "Arnau Manlleu",
        "Добр+о пож+аловать в тав+ерну Лит+ейный Двор в Сан-Ф+ерро, капит+ан! Я К+арлос Менд+оса.",
        EUGENE, 0.97, 1.00, "tavern", bass_db=2.5,
    ),
    VoiceSpec(
        "Nicolas Ponderabilidad",
        "Р+едкий гость в ск+альной б+ухте Порт-Баз+альта! Я Ди+его Нав+арро. Налив+аю ч+естно, спр+ашиваю пр+ямо.",
        EUGENE, 0.92, 0.99, "tavern", bass_db=3.5,
    ),
    VoiceSpec(
        "Francis Dullarse",
        "Х+ех, св+ежее лиц+о в При+юте Тум+анов! Я Б+арнаби Р+ок. +Если ид+ёшь к К+орвину В+ейлу, держ+и р+уку на эф+есе!",
        EUGENE, 0.93, 1.05, "tavern", bass_db=3.5,
    ),
    VoiceSpec(
        "Tommy Barkhead",
        "Добр+о пож+аловать на Риф В+ольных Парус+ов, капит+ан! Я Джек К+омпас. У нас тут к+аждый сам себ+е адмир+ал!",
        AIDAR, 0.95, 1.06, "tavern", bass_db=2.0,
    ),

    # --- 4. СТОКОВЫЕ ТОРГОВЦЫ (14) ---
    VoiceSpec(
        "George Havensile",
        "Прив+етствую в Биржев+ой л+авке Порт-Аур+елии, капит+ан! Я Г+енри Ф+олкнер. Куп+ить +или прод+ать груз?",
        AIDAR, 1.02, 1.03, "store", bass_db=0.5,
    ),
    VoiceSpec(
        "Christopher Offut",
        "Прив+етствую в факт+ории Золот+ой Г+авани, капит+ан! Я С+аймон В+уд. Чем мог+у быть пол+езен?",
        AIDAR, 0.99, 1.02, "store", bass_db=1.0,
    ),
    VoiceSpec(
        "Nigel Fester",
        "Добр+о пож+аловать на склад+ы Ф+орта-Казнач+ея, капит+ан! Я +Оливер Гр+ант. Жел+аете взглян+уть на тов+ары?",
        AIDAR, 1.05, 1.01, "store", bass_db=0.0,
    ),
    VoiceSpec(
        "John Burtons",
        "Прив+етствую в л+авке +Острова К+омпаса, капит+ан! Я +Уолтер Х+ейз. Дав+айте посм+отрим в+аши тр+юмы.",
        AIDAR, 0.97, 1.02, "store", bass_db=1.5,
    ),
    VoiceSpec(
        "Jean Neuville",
        "Прив+етствую в торг+овом д+оме Ф+арос-Н+орда, капит+ан! Я Анту+ан Дюбу+а. Л+учшие ц+ены Л+иги Маяк+ов к в+ашим усл+угам.",
        AIDAR, 1.06, 1.03, "store", bass_db=0.0,
    ),
    VoiceSpec(
        "Joseph Gaudonville",
        "Прив+етствую в факт+ории М+ыса Сол+ярис, капит+ан! Я Л+юк Март+ель. Что привезл+и с +южных прол+ивов?",
        AIDAR, 1.00, 1.03, "store", bass_db=1.0,
    ),
    VoiceSpec(
        "Yves Samois",
        "Прив+етствую в л+авке Б+елой Б+ухты, капит+ан! Я Рен+е Бом+онт. Чем мог+у быть пол+езен?",
        AIDAR, 1.03, 1.01, "store", bass_db=0.5,
    ),
    VoiceSpec(
        "Eustache Heumont",
        "Прив+етствую в л+авке Сент-+Астро, капит+ан! Я Габри+эль Леру+а. Куп+ить +или прод+ать груз?",
        AIDAR, 0.98, 1.00, "store", bass_db=1.0,
    ),
    VoiceSpec(
        "Lorenzo Marquez Avido",
        "Прив+етствую в торг+овой пал+ате Басти+она Вулк+ан, капит+ан! Я Эстеб+ан Ру+ис. Жел+езо и п+орох всегд+а в цен+е.",
        AIDAR, 0.93, 1.01, "store", bass_db=2.0,
    ),
    VoiceSpec(
        "Simon Benencasa",
        "Прив+етствую в арсен+альной л+авке Сан-Ф+ерро, капит+ан! Я Рафа+эль Тол+едо. Чем мог+у быть пол+езен?",
        AIDAR, 0.95, 1.02, "store", bass_db=2.0,
    ),
    VoiceSpec(
        "Valdrio Garcia",
        "Прив+етствую в л+авке Кр+епости +Алого Крест+а, капит+ан! Я Гонс+ало В+ега. Что в в+ашем тр+юме?",
        EUGENE, 0.97, 1.01, "store", bass_db=2.5,
    ),
    VoiceSpec(
        "Alonso Mentato",
        "Прив+етствую в факт+ории Порт-Баз+альта, капит+ан! Я Ферн+андо Кр+уз. Гот+овы к ч+естной торг+овле?",
        AIDAR, 0.94, 0.99, "store", bass_db=2.0,
    ),
    VoiceSpec(
        "Munito Hernando",
        "Прив+етствую в в+ольной л+авке При+юта Тум+анов, капит+ан! Я П+абло Рж+авый. Приним+аю люб+ой груз без л+ишних вопр+осов!",
        EUGENE, 0.95, 1.05, "store", bass_db=3.0,
    ),
    VoiceSpec(
        "Valentine Girardeau",
        "Прив+етствую в торг+овом д+оме Р+ифа В+ольных Парус+ов, капит+ан! Я В+иктор Ск+упщик. Пок+азывай доб+ычу!",
        AIDAR, 0.96, 1.05, "store", bass_db=2.0,
    ),

    # --- 5. СТОКОВЫЕ МАСТЕРА ВЕРФЕЙ (7) ---
    VoiceSpec(
        "Alexander Bishop",
        "Добр+о пож+аловать на верфь в Порт-Аур+елии, капит+ан! Я м+астер +Оуэн Х+илл. Поч+иним проб+оины +или подбер+ём св+ежий к+орпус?",
        EUGENE, 0.97, 1.01, "yard", bass_db=3.0,
    ),
    VoiceSpec(
        "Bertram Michaelson",
        "Добр+о пож+аловать на верфь в Золот+ой Г+авани, капит+ан! Я м+астер К+ент В+арнер. Осм+отрим в+аше с+удно?",
        EUGENE, 0.95, 1.00, "yard", bass_db=3.0,
    ),
    VoiceSpec(
        "Charles Wallincourt Versin",
        "Добр+о пож+аловать на верфь в Ф+арос-Н+орде, капит+ан! Я м+астер П+оль Риш+ар. Поч+иним парус+а +или присм+отрим фрег+ат Л+иги?",
        AIDAR, 0.98, 1.02, "yard", bass_db=1.5,
    ),
    VoiceSpec(
        "Christian Auberive",
        "Добр+о пож+аловать на верфь в М+ысе Сол+ярис, капит+ан! Я м+астер Ж+ан Клем+ан. Чем пом+очь в+ашему корабл+ю?",
        AIDAR, 1.00, 1.00, "yard", bass_db=1.5,
    ),
    VoiceSpec(
        "Pere Miry de Muntanyola",
        "Добр+о пож+аловать на верфь Басти+она Вулк+ан, капит+ан! Я м+астер Лу+ис Агил+ар. Н+аши д+оки ку+ют л+учшую брон+ю Арм+ады!",
        EUGENE, 0.92, 0.99, "yard", bass_db=4.0,
    ),
    VoiceSpec(
        "Juan Galliardes",
        "Добр+о пож+аловать на верфь в Сан-Ф+ерро, капит+ан! Я м+астер П+едро С+ильва. Поч+иним проб+оины +или подбер+ём н+овый к+орпус?",
        EUGENE, 0.96, 1.01, "yard", bass_db=3.0,
    ),
    VoiceSpec(
        "Johnny Biggs",
        "Добр+о пож+аловать на верфь Р+ифа В+ольных Парус+ов, капит+ан! Я м+астер С+эм Топ+ор. Залат+аем тв+ой борт в два сч+ёта!",
        EUGENE, 0.93, 1.05, "yard", bass_db=3.5,
    ),

    # --- 6. УЛИЧНЫЕ ЖИТЕЛИ И ГВАРДЕЙЦЫ СТОЛИЦЫ ПОРТ-АУРЕЛИИ (9) ---
    VoiceSpec(
        "Frederick - Town Guard",
        "Пор+ядок на пл+ощади Порт-Аур+елии под охр+аной Золот+ого Синдик+ата, капит+ан. В Б+иржу К+омпаса, пр+ямо на с+евер.",
        EUGENE, 0.96, 1.01, "street", bass_db=2.5,
    ),
    VoiceSpec(
        "Gregory - Town Guard",
        "Хор+оший бриз, капит+ан Ш+арп! Ваш Златокр+ыл у прич+ала. Карт+ограф К+алеб В+ард иск+ал вас на пл+ощади.",
        AIDAR, 0.97, 1.06, "street", bass_db=1.5,
    ),
    VoiceSpec(
        "Johnny - Town Guard",
        "Держ+ите шп+агу в н+ожнах, капит+ан! В Порт-Аур+елии сп+оры реш+ают з+олотом на Б+ирже, а не клинк+ами на брусч+атке.",
        EUGENE, 0.94, 1.02, "street", bass_db=3.0,
    ),
    VoiceSpec(
        "Howard Gordon",
        "Ах, так +это вы прорвал+ись сквозь З+ападный Разл+ом! В Порт-Аур+елии давн+о не в+идели суд+ов из Ст+арого Св+ета.",
        AIDAR, 1.03, 1.03, "street", bass_db=0.0,
    ),
    VoiceSpec(
        "Jason Turnstone",
        "Дв+адцать шесть остров+ов, чет+ыре держ+авы, и од+ин Грот Первооткрыв+ателей в ц+ентре оке+ана. Без трёх кол+ец туд+а не пройт+и!",
        EUGENE, 0.98, 1.01, "street", bass_db=2.0,
    ),
    VoiceSpec(
        "Julia Macmillan",
        "Д+обрый день, капит+ан! В+идели, как+ие фрег+аты сто+ят у н+ашей в+ерфи? М+астер +Оуэн Х+илл ч+инит корабл+и л+учше всех!",
        XENIA, 1.04, 1.03, "street", bass_db=0.0,
    ),
    VoiceSpec(
        "Molly",
        "Ой, как+ой в+идный капит+ан в н+овой треуг+олке! Заглян+ите в Золот+ой К+омпас к +Олдрику Кр+ейну, у нег+о сег+одня гор+ячие н+овости!",
        KSENIYA, 1.03, 1.04, "street", bass_db=0.0,
    ),
    VoiceSpec(
        "Sailor Penroof",
        "Слых+али, кэп? Архил+оцман К+орвин В+ейл в При+юте Тум+анов сн+ова собр+ал Сов+ет Бр+атства Тум+анов!",
        AIDAR, 0.95, 1.06, "street", bass_db=2.0,
    ),
    VoiceSpec(
        "Scott O'Bryan",
        "Кр+епкий шлюп у теб+я, капит+ан, хоть и потреп+ало в Разл+оме. Поговор+и с К+алебом В+ардом, с ним ж+иво разбогат+еешь!",
        EUGENE, 0.92, 1.04, "street", bass_db=3.5,
    ),

    # --- 7. НОВЫЕ ТРАКТИРЩИКИ, ТОРГОВЦЫ И КОРАБЕЛЫ НА НОВЫХ ОСТРОВАХ (30 GR_*) ---
    VoiceSpec("GR_Tav_GR_Birse",     "Добр+о пож+аловать в Порт-Мерк+урий, капит+ан! Я М+алкольм П+айк. Нал+ить кр+ужку и рассказ+ать н+овости?", AIDAR, 0.96, 1.02, "tavern", 2.0),
    VoiceSpec("GR_Tav_GR_Crown",     "Добр+о пож+аловать в тав+ерну Скал+ы Акцион+еров, капит+ан! Я Д+эвид Кл+арк. Что нал+ить?", AIDAR, 0.98, 1.01, "tavern", 1.5),
    VoiceSpec("GR_Tav_Itkal",        "Добр+о пож+аловать на +Остров К+омпаса, капит+ан! Я Арчиб+альд Фр+ост. Св+ежий эль и н+овости прол+ивов!", EUGENE, 0.98, 1.02, "tavern", 2.0),
    VoiceSpec("GR_Tav_Kerrat",       "Добр+о пож+аловать в тав+ерну Сент-+Астро, капит+ан! Я Бертр+ан Лакру+а. Заход+ите отдохн+уть!", AIDAR, 1.03, 1.01, "tavern", 0.5),
    VoiceSpec("GR_Tav_GR_Meridian",  "Добр+о пож+аловать в Форт Мериди+ан, капит+ан! Я Марс+ель Жир+о. Нал+ить стак+ан д+оброго вин+а?", AIDAR, 1.00, 1.02, "tavern", 1.0),
    VoiceSpec("GR_Tav_Tchia_Hoa",    "Добр+о пож+аловать в Порт-Вер+ити, капит+ан! Я Фил+ипп Мор+ен. Рассказ+ать св+ежие сл+ухи архипел+ага?", AIDAR, 1.04, 1.00, "tavern", 0.5),
    VoiceSpec("GR_Tav_GR_Caldera",   "Добр+о пож+аловать в Кальд+еру Жел+еза, капит+ан! Я Х+орхе Бл+анко. Проход+ите к ст+ойке!", EUGENE, 0.94, 1.00, "tavern", 3.0),
    VoiceSpec("GR_Tav_sinistra",     "Добр+о пож+аловать в Кр+епость +Алого Крест+а, капит+ан! Я +Эктор Мор+алес. Чем угост+ить?", EUGENE, 0.96, 1.01, "tavern", 2.5),
    VoiceSpec("GR_Tav_GR_Blackreef", "Х+ех, добр+о пож+аловать в Ч+ёрную Лаг+уну, капит+ан! Я Одногл+азый Б+илл. Нал+ить кр+епкого р+ома?", EUGENE, 0.91, 1.04, "tavern", 3.5),
    VoiceSpec("GR_Tav_GR_Siren",     "Т+ихо здесь на +Острове Сир+ен, капит+ан. Я Д+энни Ш+ёпот. Прис+ядь, есть о ч+ём поговор+ить.", EUGENE, 0.95, 0.96, "tavern", 2.5),
    VoiceSpec("GR_Tav_GR_Wreckbay",  "Добр+о пож+аловать в Б+ухту Обл+омков, капит+ан! Я Р+эд Б+энкс. Налив+аю ром и торг+ую слух+ами!", EUGENE, 0.95, 1.05, "tavern", 3.0),

    VoiceSpec("GR_St_GR_Birse",      "Прив+етствую в торг+овой л+авке Порт-Мерк+урия, капит+ан! Я +Эдвард Х+олл. Гот+овы к ч+естной сд+елке?", AIDAR, 1.01, 1.03, "store", 0.5),
    VoiceSpec("GR_St_GR_Crown",      "Прив+етствую в л+авке Скал+ы Акцион+еров, капит+ан! Я Р+ичард Ск+отт. Посм+отрим ваш груз?", AIDAR, 0.98, 1.02, "store", 1.0),
    VoiceSpec("GR_St_GR_Meridian",   "Прив+етствую в л+авке Ф+орта Мериди+ан, капит+ан! Я Кл+од Дюр+ан. Чем мог+у быть пол+езен?", AIDAR, 1.05, 1.01, "store", 0.0),
    VoiceSpec("GR_St_Tchia_Hoa",     "Прив+етствую в л+авке Порт-Вер+ити, капит+ан! Я Ден+и Шамб+он. Гот+овы торгов+ать?", AIDAR, 1.02, 1.02, "store", 0.5),
    VoiceSpec("GR_St_GR_Caldera",    "Прив+етствую в л+авке Кальд+еры Жел+еза, капит+ан! Я С+ерхио К+астро. Покуп+аю и прода+ю по д+елу!", AIDAR, 0.93, 1.01, "store", 2.0),
    VoiceSpec("GR_St_GR_Blackreef",  "Прив+етствую в л+авке Ч+ёрной Лаг+уны, капит+ан! Я С+эм Ш+ёлк. Приним+аю люб+ой троф+ейный груз!", AIDAR, 0.95, 1.04, "store", 2.0),
    VoiceSpec("GR_St_GR_Siren",      "Прив+етствую на +Острове Сир+ен, капит+ан! Я Лу+и Перлам+утр. Посм+отрим, что у вас в тр+юме?", AIDAR, 0.99, 1.03, "store", 1.0),
    VoiceSpec("GR_St_GR_Wreckbay",   "Прив+етствую в л+авке Б+ухты Обл+омков, капит+ан! Я Хь+юго Кр+юк. Хор+ошая цен+а за р+едкий тов+ар!", EUGENE, 0.94, 1.04, "store", 3.0),

    VoiceSpec("GR_Yd_GR_Birse",      "Верфь Порт-Мерк+урия к в+ашим усл+угам, капит+ан! Я м+астер Гр+эм К+иль. Осм+отрим к+орпус?", EUGENE, 0.98, 1.00, "yard", 2.5),
    VoiceSpec("GR_Yd_GR_Crown",      "Верфь Скал+ы Акцион+еров к в+ашим усл+угам, капит+ан! Я м+астер Бр+юс Д+уб. Поч+иним кор+абль?", EUGENE, 0.96, 0.99, "yard", 3.0),
    VoiceSpec("GR_Yd_Itkal",         "Верфь +Острова К+омпаса к в+ашим усл+угам, капит+ан! Я м+астер +Уильям П+арус. Осм+отрим такел+аж?", AIDAR, 0.96, 1.01, "yard", 2.0),
    VoiceSpec("GR_Yd_Kerrat",        "Верфь Сент-+Астро к в+ашим усл+угам, капит+ан! Я м+астер Ж+юль К+орпус. Чем пом+очь с+удну?", AIDAR, 0.99, 1.01, "yard", 1.5),
    VoiceSpec("GR_Yd_GR_Meridian",   "Верфь Ф+орта Мериди+ан к в+ашим усл+угам, капит+ан! Я м+астер Анр+и Штурв+ал. Осм+отрим ваш кор+абль?", AIDAR, 0.97, 1.00, "yard", 1.5),
    VoiceSpec("GR_Yd_Tchia_Hoa",     "Верфь Порт-Вер+ити к в+ашим усл+угам, капит+ан! Я м+астер +Ив М+ачта. Н+ужен рем+онт +или н+овое с+удно?", AIDAR, 1.01, 1.02, "yard", 1.0),
    VoiceSpec("GR_Yd_GR_Caldera",    "Верфь Кальд+еры Жел+еза к в+ашим усл+угам, капит+ан! Я м+астер Миг+ель Фу+эго. Ус+илим ваш борт!", EUGENE, 0.94, 0.99, "yard", 3.5),
    VoiceSpec("GR_Yd_sinistra",      "Верфь Кр+епости +Алого Крест+а к в+ашим усл+угам, капит+ан! Я м+астер Игн+асио Б+орт. Осм+отрим проб+оины?", EUGENE, 0.95, 1.00, "yard", 3.0),
    VoiceSpec("GR_Yd_GR_Blackreef",  "Верфь Ч+ёрной Лаг+уны к в+ашим усл+угам, капит+ан! Я м+астер Т+ом Смол+а. Залат+аем д+ыры б+ыстро!", EUGENE, 0.93, 1.03, "yard", 3.5),
    VoiceSpec("GR_Yd_GR_Siren",      "Верфь +Острова Сир+ен к в+ашим усл+угам, капит+ан! Я м+астер Г+арри Р+иф. Осм+отрим к+орпус в+ашего с+удна?", EUGENE, 0.97, 1.02, "yard", 2.5),
    VoiceSpec("GR_Yd_GR_Wreckbay",   "Верфь Б+ухты Обл+омков к в+ашим усл+угам, капит+ан! Я м+астер Н+ейт Доск+а. Кр+епкий лес, ч+естная раб+ота!", EUGENE, 0.92, 1.03, "yard", 3.5),
]


# Системные отсутствующие в оригинале голосовые реплики + 4 уличных NPC других городов со следами 1-й части
EXTRA_VOICE_FIXES: list[VoiceSpec] = [
    # Фикс бага msound.ini: gunreadystern,-GunReadyS,1 (файла не было в оригинале Sea Dogs 1.061)
    VoiceSpec(
        "_GunReadyS",
        "Кормов+ые ор+удия гот+овы к з+алпу!",
        EUGENE, 0.98, 1.02, "street", bass_db=2.5,
    ),
    # 4 уличных NPC других городов, в чьих старых WAV остались упоминания 1-й части (Исла Баллена, испанцы, губернатор)
    VoiceSpec(
        "Domingues - Town Guard",
        "Прив+етствую вас в Сан-Ф+ерро, капит+ан! К+узница Жел+езной Арм+ады не зн+ает пок+оя.",
        EUGENE, 0.96, 1.02, "street", bass_db=2.5,
    ),
    VoiceSpec(
        "Maximilian Ferguson",
        "Корабл+и Жел+езной Арм+ады у прол+ивов, +это пр+осто зв+ери! Бед+а торг+овым конв+оям!",
        AIDAR, 1.02, 1.04, "street", bass_db=0.5,
    ),
    VoiceSpec(
        "Gueri - Town Guard",
        "К+онсул Л+иги Маяк+ов зн+ает сво+ё д+ело, капит+ан. В Сент-+Астро тишин+а и пор+ядок.",
        AIDAR, 0.99, 1.01, "street", bass_db=1.0,
    ),
    VoiceSpec(
        "Patrick - Town Guard",
        "Б+иржа Синдик+ата плохов+ато пл+атит стр+аже в посл+еднее вр+емя, капит+ан.",
        EUGENE, 0.95, 1.01, "street", bass_db=2.0,
    ),
    # Отсутствующий в оригинале Sea Dogs 1.061 WAV для активного часового столицы Бастион Вулкан
    VoiceSpec(
        "Juan - Town Guard",
        "Стой, капит+ан! Вы в з+емлях Жел+езной Арм+ады, в п+орте Басти+он Вулк+ан. +Если по д+елу, проход+ите.",
        EUGENE, 0.94, 1.01, "street", bass_db=3.0,
    ),
]


def _spec_hash(sp: VoiceSpec) -> str:
    s = f"silero_v4_ru_v4|{sp.speaker}|{sp.pitch:.3f}|{sp.speed:.3f}|{sp.acoustic}|{sp.bass_db:.1f}|{sp.text}"
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:12]


def _resolve_silero_model_path() -> Path:
    for cand in SILERO_CANDIDATE_PATHS:
        if cand.is_file() and cand.stat().st_size > 10_000_000:
            return cand
    dst = SILERO_CANDIDATE_PATHS[0]
    dst.parent.mkdir(parents=True, exist_ok=True)
    print(f"[VOICES] Скачивание Silero v4_ru в локальный кэш: {dst}")
    torch.hub.download_url_to_file(SILERO_MODEL_URL, str(dst), progress=False)
    return dst


def _load_silero_model():
    model_path = _resolve_silero_model_path()
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    torch.set_num_threads(min(8, os.cpu_count() or 4))
    imp = torch.package.PackageImporter(str(model_path))
    model = imp.load_pickle("tts_models", "model")
    try:
        model.to(device)
    except Exception:
        device = torch.device("cpu")
        model.to(device)
    return model, device


def _write_pcm16_wav(path: Path, samples: np.ndarray, sr: int) -> None:
    arr = np.asarray(samples, dtype=np.float32).reshape(-1)
    peak = float(np.max(np.abs(arr))) if arr.size else 0.0
    if peak > 0.98:
        arr = arr * (0.95 / peak)
    pcm = np.clip(arr * 32767.0, -32768.0, 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def _acoustic_filter(pitch: float, speed: float, acoustic: str, bass_db: float) -> str:
    """Индивидуальный питч/темп + тембральный EQ + акустика сцены + loudnorm -15 LUFS + лимитер."""
    parts: list[str] = []
    # Питч и темп через asetrate + atempo на исходных 48 kHz
    if abs(pitch - 1.0) > 1e-4 or abs(speed - 1.0) > 1e-4:
        new_rate = int(round(SILERO_SR * pitch))
        tempo = max(0.55, min(1.85, speed / pitch))
        parts.append(f"asetrate={new_rate}")
        parts.append(f"aresample={SILERO_SR}")
        parts.append(f"atempo={tempo:.4f}")

    parts.extend([
        "highpass=f=85",
        f"bass=g={bass_db:.1f}:f=145:w=0.8",
        "equalizer=f=2800:t=q:w=1.2:g=2.0",
        "equalizer=f=6500:t=q:w=1.0:g=-1.2",
    ])
    if acoustic == "hall":
        parts.append("aecho=0.80:0.86:28|56:0.22|0.12")
    elif acoustic == "grot":
        parts.append("aecho=0.82:0.85:48|105|165:0.26|0.16|0.09")
    elif acoustic == "tavern":
        parts.append("aecho=0.85:0.88:18|36:0.15|0.08")
    elif acoustic == "yard":
        parts.append("aecho=0.84:0.88:24|50:0.17|0.09")
    elif acoustic == "store":
        parts.append("aecho=0.88:0.88:14:0.11")
    # street: сухой открытый воздух без эха

    parts.extend([
        "acompressor=threshold=-18dB:ratio=2.6:attack=5:release=120:makeup=2.8",
        "loudnorm=I=-15:TP=-1.5:LRA=7",
        "aresample=22050",
        # level=false отключает авто-нормализацию обратно к 0 dB -> гарантирует peak <= -1.1 dB (запас к -0.5 dB)
        "alimiter=limit=0.87:level=false:attack=2:release=40",
    ])
    return ",".join(parts)


def _master_one_ffmpeg(job: tuple[VoiceSpec, Path, Path]) -> tuple[str, Path]:
    sp, raw_wav, cached_wav = job
    safe = re.sub(r"[^A-Za-z0-9_\- ]", "_", sp.pid).strip()
    tmp_out = cached_wav.with_name(f"_tmp_out_{safe}_{_spec_hash(sp)}.wav")
    af = _acoustic_filter(sp.pitch, sp.speed, sp.acoustic, sp.bass_db)
    r = subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(raw_wav),
            "-af", af,
            "-ac", "1", "-ar", "22050", "-c:a", "pcm_s16le",
            str(tmp_out),
        ],
        capture_output=True,
    )
    if raw_wav.exists():
        raw_wav.unlink()
    if r.returncode != 0 or not tmp_out.is_file() or tmp_out.stat().st_size < 1000:
        if tmp_out.exists():
            tmp_out.unlink()
        raise RuntimeError(f"ffmpeg failed for {sp.pid}: {r.stderr.decode('utf-8', 'ignore')}")
    for old in VOICE_CACHE.glob(f"{safe}__*.wav"):
        if old != cached_wav:
            old.unlink()
    tmp_out.replace(cached_wav)
    return sp.pid, cached_wav


def _ensure_all_cached() -> dict[str, Path]:
    VOICE_CACHE.mkdir(parents=True, exist_ok=True)
    # Очищаем зависшие временные файлы прежних прогонов (например, _tmp_*.mp3 от edge_tts)
    for stale in list(VOICE_CACHE.glob("_tmp_*")):
        try:
            stale.unlink()
        except OSError:
            pass

    wav_map: dict[str, Path] = {}
    to_synth: list[tuple[VoiceSpec, Path]] = []
    valid_cache_names: set[str] = set()

    primary = [sp for sp in VOICE_CAST if not sp.alias_of] + list(EXTRA_VOICE_FIXES)
    for sp in primary:
        safe = re.sub(r"[^A-Za-z0-9_\- ]", "_", sp.pid).strip()
        h = _spec_hash(sp)
        cached_wav = VOICE_CACHE / f"{safe}__{h}.wav"
        valid_cache_names.add(cached_wav.name)
        if cached_wav.is_file() and cached_wav.stat().st_size > 2000:
            wav_map[sp.pid] = cached_wav
        else:
            to_synth.append((sp, cached_wav))

    if to_synth:
        t0 = time.perf_counter()
        model, device = _load_silero_model()
        print(f"[VOICES] Silero v4_ru ({device}) синтезирует {len(to_synth)} реплик (48 kHz -> DSP 22050 Hz)...")
        ffmpeg_jobs: list[tuple[VoiceSpec, Path, Path]] = []
        for sp, cached_wav in to_synth:
            safe = re.sub(r"[^A-Za-z0-9_\- ]", "_", sp.pid).strip()
            raw_wav = VOICE_CACHE / f"_tmp_raw_{safe}_{_spec_hash(sp)}.wav"
            audio = model.apply_tts(
                text=sp.text,
                speaker=sp.speaker,
                sample_rate=SILERO_SR,
                put_accent=True,
                put_yo=True,
            )
            _write_pcm16_wav(raw_wav, audio.detach().cpu().numpy(), SILERO_SR)
            ffmpeg_jobs.append((sp, raw_wav, cached_wav))

        with ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 4)) as pool:
            for pid, out_wav in pool.map(_master_one_ffmpeg, ffmpeg_jobs):
                wav_map[pid] = out_wav
        print(f"[VOICES] Синтез и DSP-мастеринг {len(to_synth)} реплик завершены за {time.perf_counter() - t0:.1f}s")

    # Удаляем устаревшие кэш-файлы других версий/движков
    for existing in VOICE_CACHE.glob("*__*.wav"):
        if existing.name not in valid_cache_names:
            try:
                existing.unlink()
            except OSError:
                pass

    for sp in VOICE_CAST:
        if sp.alias_of:
            wav_map[sp.pid] = wav_map[sp.alias_of]
    return wav_map


def _update_msound_ini(base_game: Path, target_game: Path, pids: list[str]) -> int:
    """Гарантирует регистрацию всех озвученных NPC (вкл. GR_*) до ;end_of_file и чинит gunreadystern."""
    src_ini = base_game / "RESOURCE" / "SOUNDS" / "msound.ini"
    dst_ini = target_game / "RESOURCE" / "SOUNDS" / "msound.ini"
    base_txt = (dst_ini if dst_ini.is_file() else src_ini).read_bytes().decode("cp1251", "replace")
    raw_lines = base_txt.splitlines()

    # Убираем ранее добавленный блок GOLDEN REACH (если был после ;end_of_file) и пересобираем чисто
    lines: list[str] = []
    eof_line: str | None = None
    in_gr_block = False
    for ln in raw_lines:
        s = ln.strip()
        if s == ";-------GOLDEN REACH VOICES-------":
            in_gr_block = True
            continue
        if in_gr_block:
            if s.lower() == ";end_of_file":
                in_gr_block = False
                eof_line = ln
            continue
        if s.lower() == ";end_of_file":
            eof_line = ln
            continue
        lines.append(ln)

    while lines and lines[-1].strip() == "":
        lines.pop()

    existing_keys: set[str] = set()
    for idx, ln in enumerate(lines):
        s = ln.strip()
        sl = s.lower()
        # Фикс 3 багов оригинального Sea Dogs 1.061 msound.ini:
        if sl == "gunreadystern,-gunreadys,1":
            lines[idx] = "gunreadystern,_GunReadyS,1"
            s = lines[idx]
        elif sl == "tornado,tornado,1":
            lines[idx] = "tornado,_Tornado,1"
            s = lines[idx]
        elif sl == "rain,rain,1":
            lines[idx] = ";rain,rain,1"
            s = lines[idx]
        if s and not s.startswith(";") and "," in s:
            existing_keys.add(s.split(",", 1)[0].strip().lower())

    added: list[str] = []
    for pid in pids:
        if pid.lower() not in existing_keys:
            added.append(f"{pid},{pid},1")
            existing_keys.add(pid.lower())

    if added:
        lines.append("")
        lines.append(";-------GOLDEN REACH VOICES-------")
        lines.extend(added)

    if eof_line is not None:
        lines.append(eof_line)

    new_bytes = ("\r\n".join(lines) + "\r\n").encode("cp1251", "replace")
    if not dst_ini.is_file() or dst_ini.read_bytes() != new_bytes:
        if dst_ini.exists():
            os.chmod(dst_ini, stat.S_IWRITE)
        dst_ini.write_bytes(new_bytes)
    return len(added)


def validate_voices(target_game: Path) -> dict:
    """Строгая техническая валидация всех 91 ключевых WAV + 5 аудио-фиксов и записей msound.ini."""
    dst_snd = target_game / "RESOURCE" / "SOUNDS"
    ini_path = dst_snd / "msound.ini"
    ini_keys: set[str] = set()
    errors: list[str] = []
    if ini_path.is_file():
        ini_lines = ini_path.read_bytes().decode("cp1251", "replace").splitlines()
        eof_seen = False
        for ln in ini_lines:
            s = ln.strip()
            sl = s.lower()
            if sl == ";end_of_file":
                eof_seen = True
                continue
            if sl in ("gunreadystern,-gunreadys,1", "tornado,tornado,1", "rain,rain,1"):
                errors.append(f"msound.ini unfixed bug line: {s}")
            if s and not s.startswith(";") and "," in s:
                key = s.split(",", 1)[0].strip().lower()
                if eof_seen:
                    errors.append(f"msound.ini entry after ;end_of_file: {s}")
                ini_keys.add(key)
    else:
        errors.append("msound.ini missing")

    stats: list[dict] = []
    all_specs = list(VOICE_CAST) + list(EXTRA_VOICE_FIXES)
    for sp in all_specs:
        wp = dst_snd / f"{sp.pid}.wav"
        if not sp.pid.startswith("_") and sp.pid.lower() not in ini_keys:
            errors.append(f"msound.ini missing key: {sp.pid}")
        if not wp.is_file():
            errors.append(f"WAV missing: {wp.name}")
            continue
        with wave.open(str(wp), "rb") as wf:
            ch = wf.getnchannels()
            sr = wf.getframerate()
            sw = wf.getsampwidth()
            nframes = wf.getnframes()
            raw = wf.readframes(nframes)
        dur = nframes / sr if sr else 0.0
        pcm = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
        rms = float(np.sqrt(np.mean(pcm * pcm))) if pcm.size else 0.0
        peak = float(np.max(np.abs(pcm))) if pcm.size else 0.0
        rms_db = 20.0 * math.log10(max(rms, 1e-12))
        peak_db = 20.0 * math.log10(max(peak, 1e-12))
        stats.append({
            "pid": sp.pid, "speaker": sp.speaker, "dur": round(dur, 2),
            "rms_db": round(rms_db, 2), "peak_db": round(peak_db, 2),
        })
        if ch != 1 or sr != 22050 or sw != 2:
            errors.append(f"{sp.pid}: bad format ch={ch} sr={sr} sw={sw}")
        if not (1.5 <= dur <= 8.0):
            errors.append(f"{sp.pid}: dur={dur:.2f}s out of [1.5, 8.0]")
        if rms_db <= -35.0:
            errors.append(f"{sp.pid}: rms={rms_db:.2f}dB <= -35dB")
        if peak_db > -0.5:
            errors.append(f"{sp.pid}: peak={peak_db:.2f}dB > -0.5dB")

    return {
        "ok": len(errors) == 0,
        "count": len(stats),
        "errors": errors,
        "min_dur": min((s["dur"] for s in stats), default=0.0),
        "max_dur": max((s["dur"] for s in stats), default=0.0),
        "min_rms": min((s["rms_db"] for s in stats), default=-99.0),
        "max_peak": max((s["peak_db"] for s in stats), default=0.0),
        "stats": stats,
    }


def install_voices(base_game: Path, target_game: Path) -> None:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg не найден в PATH")
    wav_map = _ensure_all_cached()
    dst_snd = target_game / "RESOURCE" / "SOUNDS"
    dst_snd.mkdir(parents=True, exist_ok=True)
    copied = 0
    for sp in list(VOICE_CAST) + list(EXTRA_VOICE_FIXES):
        src_w = wav_map[sp.pid]
        dst_w = dst_snd / f"{sp.pid}.wav"
        if dst_w.exists():
            os.chmod(dst_w, stat.S_IWRITE)
        shutil.copy2(src_w, dst_w)
        copied += 1
    added_ini = _update_msound_ini(base_game, target_game, [sp.pid for sp in VOICE_CAST])
    rep = validate_voices(target_game)
    print(
        f"[VOICES] Installed {copied} Silero v4_ru voices (91 campaign + {len(EXTRA_VOICE_FIXES)} fixes, 1ch 22050Hz PCM16) | "
        f"msound.ini +{added_ini} | dur={rep['min_dur']:.2f}..{rep['max_dur']:.2f}s | "
        f"min_RMS={rep['min_rms']:.1f}dB | max_Peak={rep['max_peak']:.2f}dB | valid={rep['ok']}"
    )
    if not rep["ok"]:
        for err in rep["errors"]:
            print(f"  [VOICES-ERR] {err}")
        raise RuntimeError(f"Валидация озвучки не пройдена: {len(rep['errors'])} ошибок")


def main() -> int:
    base = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(r"C:\Users\vlado\Desktop\Корсары\Game")
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else (ROOT_DIR / "Evidence" / "qa-poc" / "Game")
    install_voices(base, target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
