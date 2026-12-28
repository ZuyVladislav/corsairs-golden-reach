# Сторонние компоненты и лицензии (Third-Party Notices)

Авторский код модификации **«Корсары II: Золотой Предел»** (скрипты в `Tools/`, сюжетные и дизайнерские файлы в `Design/`, исходники C#-лаунчера и геймпад-моста в `Launcher/`) распространяется по лицензии **MIT** (см. `LICENSE`).

Следующие сторонние программы, библиотеки и шейдеры **не входят в публичный GitHub-репозиторий** и при локальной сборке загружаются отдельно со страниц их авторов с соблюдением их оригинальных лицензий:

1. **Sea Dogs / «Корсары: Проклятье дальних морей» (1.061, 2000)**
   - Правообладатель: «Акелла» / правообладатели оригинальной игры.
   - Требуется собственная легально приобретённая копия оригинальной игры (файлы `ENGINE.exe`, `MODULES/*.dll`, оригинальные ресурсы и CD-образ в репозиторий не входят).

2. **dgVoodoo2 (v2.87.x)**
   - Автор: Dege (`https://dege.freeweb.hu/dgVoodoo2/`).
   - Используется для запуска DirectDraw / Direct3D 7 на современных системах Windows и 4K-мониторах.
   - Условия распространения определяются лицензией автора dgVoodoo2.

3. **ReShade (v6.8.x)**
   - Автор: Patrick Mours (`https://github.com/crosire/reshade`).
   - Лицензия: **BSD 3-Clause** (`https://github.com/crosire/reshade/blob/main/LICENSE.md`).
   - В репозитории хранятся только авторские настройки пресета (`Tools/reshade_install.py`). Сам `ReShade32.dll` загружается пользователем с официального сайта `https://reshade.me/`.

4. **Шейдеры ReShade**
   - **Standard / SweetFX (`CAS.fx`, `Curves.fx`, `LiftGammaGain.fx`, `Vibrance.fx`, `ReShade.fxh`, `ReShadeUI.fxh`)**: `https://github.com/crosire/reshade-shaders` и `https://github.com/CeeJayDK/SweetFX`.
   - **qUINT (`qUINT_bloom.fx`, `qUINT_common.fxh`)**: автор Pascal Gilcher / Marty McFly (`https://github.com/martymcmodding/qUINT`), распространяется по условиям автора (в публичный репозиторий не включается).

5. **Silero Models (`v4_ru`)**
   - Используется локально на этапе сборки для генерации русской озвучки (`https://github.com/snakers4/silero-models`, лицензия MIT).

6. **Blender (v4.5+)**
   - Используется локально для пересборки 3D-моделей (`https://www.blender.org/`, лицензия GNU GPL).
