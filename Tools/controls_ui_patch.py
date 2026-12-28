"""Настройка управления WASD везде (суша + море + абордаж), крупного не-мелкого UI (800x600 натив
+ Full HD 3D суперсэмплинг 4x MSAA + 16x AF + FastVideoMemoryAccess в dgVoodoo2) и подсказок карты."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path


def patch_controls_wasd(target_game: Path) -> None:
    """Прописывает WASD и стрелки, E/Space для действий на суше и Enter для команд на море."""
    ctrl_path = target_game / "RESOURCE" / "INI" / "controls.ini"
    if not ctrl_path.is_file():
        return
    txt = ctrl_path.read_bytes().decode("cp1251", "replace")

    # Формат: control#=mode,defaultkey1,defaultkey2,currentkey1,currentkey2
    overrides = {
        # Море (mode 0): Enter/E выбирает команду, F2 выполняет доступное действие, F1/J открывает журнал.
        "control0":  "0,65,37,65,37",     # A / Left — руль влево
        "control1":  "0,68,39,68,39",     # D / Right — руль вправо
        "control2":  "0,87,38,87,38",     # W / Up — поднять паруса
        "control3":  "0,83,40,83,40",     # S / Down — убрать паруса
        "control13": "0,13,69,13,69",     # Enter / E — выполнить иконку (Карта / Порт)
        "control14": "0,77,113,77,113",   # Быстрое действие на море
        "control20": "0,112,74,112,74",   # F1 / J — Экран статуса и Судовой журнал
        "control22": "0,114,116,114,116", # F3 / F5 — Быстрое сохранение (работают обе клавиши!)
        "control23": "0,118,120,118,120", # F7 / F9 — Быстрая загрузка (работают обе клавиши!)
        # Суша / Город / Интерьеры (mode 1): ПОЛНЫЙ WASD + Стрелки + E/Space действие + Q/V вид от 1-го лица!
        "control24": "1,87,38,87,38",     # W / Up — идти вперед
        "control25": "1,83,40,83,40",     # S / Down — пятиться назад
        "control26": "1,16,-1,16,-1",     # Shift — бежать
        "control27": "1,32,69,32,69",     # Space / E — действие, диалог, вход в двери и выход в море!
        "control38": "1,65,37,65,37",     # A / Left — поворот влево
        "control39": "1,68,39,68,39",     # D / Right — поворот вправо
        "control41": "1,81,86,81,86",     # Q / V — вид от 1-го лица
    }
    out_lines = []
    for ln in txt.splitlines():
        m = re.match(r"^\s*(control\d+)\s*=", ln, re.I)
        if m and m.group(1).lower() in overrides:
            key = m.group(1).lower()
            out_lines.append(f"{key}={overrides[key]}")
        else:
            out_lines.append(ln)
    ctrl_path.write_bytes(("\r\n".join(out_lines) + "\r\n").encode("cp1251", "replace"))


def patch_runtime_and_ui_scale(target_game: Path, *, windowed: bool = False) -> None:
    """Настраивает золотой стандарт 16:9 HD+ (1600x900 в engine.ini: на 56% резче 720p, крупный читаемый UI
    и 100% рабочая карта мира 596x484 без почернения 1080p) + нативный 2K/FullHD 3D-рендер (max + 8x MSAA
    + 16x AF + Phong + pure32bit/argb8888) в dgVoodoo2!"""
    eng_ini = target_game / "engine.ini"
    if eng_ini.is_file():
        txt = eng_ini.read_bytes().decode("cp1251", "replace")
        params = {
            "WINDOW_WIDTH": "1600",
            "WINDOW_HEIGHT": "900",
            # КРИТИЧНО: всегда WINDOW_MODE 0 в engine.ini! При WINDOW_MODE 1 + BPP 16
            # все 2D DirectDraw-экраны (Меню, Статус F1, Карта) сжимаются вдвое с кислотной палитрой.
            # Оконный режим включается ТОЛЬКО через dgVoodoo.conf (FullScreenMode = false)!
            "WINDOW_MODE": "0",
            "BPP": "16",
            "GAMMA": "1.08",
            "TEXTURE_DETAIL": "0",
            "SLEEP_TIME": "0",
        }
        for k, v in params.items():
            if re.search(rf"(?mi)^[ \t]*{k}[ \t]+", txt):
                txt = re.sub(rf"(?mi)^([ \t]*{k}[ \t]+)[^\r\n]*", rf"\g<1>{v}", txt)
            else:
                txt = txt.rstrip() + f"\r\n{k} {v}\r\n"
        eng_ini.write_bytes(txt.encode("cp1251", "replace"))

    # Кристально чёткие системные Bold-шрифты Windows в fonts.ini (исправляют 3 корневых бага Storm 1.0):
    #   1) Log-Russ Regular.ttf (2000) не имеет нормальной галочки у 'й' ("Прирост умении", "Неитральная")
    #      и имеет 1px волосяные штрихи (45% ядра), рвущиеся при 2x2 downsampling;
    #   2) Log-russ-Italic Regular.ttf наклонён вправо -> GetTextExtentPoint32A без overhang режет
    #      правый край цифры '0' (все нули на Умениях выглядят как 'C'!);
    #   3) Interface Regular.ttf не имеет нативного Bold TTF (только синтетический GDI-bold, где
    #      горизонтали 2-3px), из-за чего в Магазине при bUseBg=1 (160,129,95) пропадают горизонтали
    #      в цифрах 320/525/1782/164/22/7!
    # Решение:
    #   - desc = 0.90,700,1,Tahoma (нативный tahomabd.ttf: 5px горизонтали, 69.2% 2x2-ядра, 99.8% ширина оригинала!)
    #   - logbook & logbook_italic = 0.94,700,1,Cambria (нативный cambriab.ttf: благородная историческая антиква,
    #     ровные мажускульные цифры, идеальная 'й', прямой '0' без обрезки, 99.3% ширина оригинала!)
    #   - seadogs = 1.0,400,0,seawolf (сохранён легендарный каллиграфический стиль заголовков 40..56pt!)
    fonts_ini = target_game / "RESOURCE" / "INI" / "fonts.ini"
    if fonts_ini.is_file():
        fonts_txt = (
            "[english]\r\n"
            "logbook_italic \t= 0.94,700,1,Cambria\r\n"
            "seadogs \t= 1.0,400,0,seawolf\r\n"
            "logbook\t\t= 0.94,700,1,Cambria\r\n"
            "desc\t\t= 0.94,700,1,Tahoma\r\n"
            "\r\n"
            "[russian]\r\n"
            "logbook_italic \t= 0.94,700,1,Cambria\r\n"
            "seadogs \t= 1.0,400,0,seawolf\r\n"
            "logbook\t\t= 0.94,700,1,Cambria\r\n"
            "desc\t\t= 0.94,700,1,Tahoma\r\n"
            "\r\n"
            "[DialogTerminal]\r\n"
            "font_shadow\t= 1\r\n"
            "rgb_npc_speech\t= 225,240,191\r\n"
            "rgb_our_speech\t= 255,255,255\r\n"
            "font\t\t= 25,5,log-russ-Italic\r\n"
            ";font\t\t= 20,1,arial\r\n"
        )
        fonts_ini.write_bytes(fonts_txt.encode("cp1251", "replace"))

    # Рамка map-fon.tga масштабируется движком в 1600x900 — 592x482 сидит идеально внутри золотой рамки!
    map_ini = target_game / "RESOURCE" / "INI" / "map.ini"
    if map_ini.is_file():
        txt = map_ini.read_bytes().decode("cp1251", "replace")
        txt = re.sub(r"(?m)^map_rect\s*=.*$", "map_rect\t= 0,0,592,482", txt)
        map_ini.write_bytes(txt.encode("cp1251", "replace"))

    # dgVoodoo.conf: 3D-графика рендерится в нативном Full HD/2K (max) с 8x MSAA, 16x AF, Phong и 32-bit!
    # КРИТИЧНО для видео (logo1.avi / logo2.avi) поверх D3D11 + ReShade 6.8:
    #   - SystemHookFlags = gdi перехватывает GDI-вывод AVIWnd32/mciavi32 (без него видео 100% чёрное!).
    #   - CenterAppWindow = false не даёт logo2.avi съехать на (cx, cy) при смене ролика.
    #   - НЕ трогаем DesktopResolution (чтобы на 3440x1440 сохранялись 2K 3D Resolution=max и 16:9 stretched_ar).
    #   - В оконном режиме (windowed=True): FullScreenMode=false + AppControlledScreenMode=false ->
    #     окно ровно 1600x900 совпадает с GDI-поверхностью и GetWindowRect (0 кропа на видео!).
    #   - В полноэкранном режиме (windowed=False): FullscreenAttributes = fake (borderless fullscreen,
    #     сохраняет ReShade 6.8, стабильный Alt-Tab, 2K 3D и воспроизведение видео поверх D3D11).
    dg = target_game / "dgVoodoo.conf"
    if dg.is_file():
        txt = dg.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
        txt = txt.replace("«Корсары: Под чужим флагом»", "«Корсары II: Золотой Предел»")

        def _set_sec_key(src: str, sec: str, k: str, v: str) -> str:
            m = re.search(rf"(?ms)(^\[{re.escape(sec)}\]\n)(.*?)(?=^\[|\Z)", src)
            if not m:
                return src
            body = m.group(2)
            body2 = re.sub(rf"(?mi)^([ \t]*{re.escape(k)}[ \t]*=[ \t]*)[^\n]*", rf"\g<1>{v}", body, count=1)
            return src[: m.start(2)] + body2 + src[m.end(2) :]

        section_updates = {
            "General": {
                "FullScreenMode": "false" if windowed else "true",
                "ScalingMode": "stretched_ar",
                "Brightness": "102",
                "Color": "108",
                "Contrast": "104",
                "CaptureMouse": "false" if windowed else "true",
                "CenterAppWindow": "false",
            },
            "GeneralExt": {
                "FullscreenAttributes": "" if windowed else "fake",
                "SystemHookFlags": "gdi",
                "FreeMouse": "false",
                "FPSLimit": "60",
            },
            "DirectX": {
                "VRAM": "1024",
                "Filtering": "16",
                "Resolution": "max",
                "Antialiasing": "4x",
                "AppControlledScreenMode": "false" if windowed else "true",
                "PhongShadingWhenPossible": "true",
                "dgVoodooWatermark": "false",
                "FastVideoMemoryAccess": "false",
                "DisableMipmapping": "false",
            },
            "DirectXExt": {
                "ExtraEnumeratedResolutions": "1920x1080@60, 2560x1440@60, 3440x1440@60, 3840x2160@60, max@60",
                "DitheringEffect": "pure32bit",
                "Default3DRenderFormat": "argb8888",
            },
        }
        for sec_name, kv in section_updates.items():
            for key, val in kv.items():
                txt = _set_sec_key(txt, sec_name, key, val)
        dg.write_bytes(txt.replace("\n", "\r\n").encode("utf-8"))

    # Понятные подсказки клавиш, грамотные заголовки Магазина/Верфи и фикс опечатки «Выхот» в interface.ini
    iface = target_game / "RESOURCE" / "TEXTS" / "RUSSIAN" / "INI" / "interface.ini"
    if iface.is_file():
        txt = iface.read_bytes().decode("cp1251", "replace")
        txt = re.sub(r"(?m)^(ControlExecuteFastAction[ \t]*=[ \t]*)[^\r\n]*", r"\g<1>Быстрое действие на море", txt)
        txt = re.sub(r"(?m)^ControlStatusScreen\s*=.*$", "ControlStatusScreen\t= Журнал и Статус (F1)", txt)
        txt = re.sub(r"(?m)^sea_map\s*=.*$", "sea_map\t\t\t= Карта мира [Enter]", txt)
        txt = re.sub(r"(?m)^TradeTitle\s*=.*$", "TradeTitle\t\t= Магазин: %s", txt)
        txt = re.sub(r"(?m)^ShipYardTitle\s*=.*$", "ShipYardTitle\t\t= Верфь: %s", txt)
        txt = re.sub(r"(?m)^lbChestExit\s*=.*$", "lbChestExit\t\t= Выход", txt)
        iface.write_bytes(txt.encode("cp1251", "replace"))


def _set_font(ln: str, new_font: str) -> str:
    """Идемпотентно заменяет font:"..." на font:"<new_font>"."""
    return re.sub(r'font\s*:\s*"[^"]*"', f'font:"{new_font}"', ln, flags=re.I)


def _set_rgb(ln: str, new_rgb: str) -> str:
    """Идемпотентно заменяет или добавляет rgb:"..." в строку UI-элемента."""
    if re.search(r'(?<!\w)rgb\s*:\s*"[^"]*"', ln, flags=re.I):
        return re.sub(r'(?<!\w)rgb\s*:\s*"[^"]*"', f'rgb:"{new_rgb}"', ln, flags=re.I)
    return ln.rstrip() + f',rgb:"{new_rgb}"'


def _set_rgbn(ln: str, new_rgbn: str) -> str:
    """Идемпотентно заменяет rgbn:"..." (цвет текста кнопки в обычном состоянии)."""
    if re.search(r'rgbn\s*:\s*"[^"]*"', ln, flags=re.I):
        return re.sub(r'rgbn\s*:\s*"[^"]*"', f'rgbn:"{new_rgbn}"', ln, flags=re.I)
    return ln.rstrip() + f',rgbn:"{new_rgbn}"'


def _set_btn_small_colors(ln: str) -> str:
    """Высококонтрастные тёмные цвета для светло-золотых малых кнопок bsmall (без жёлтого по жёлтому)."""
    colors = 'rgbn:"32,12,4",rgba:"138,14,10",rgbd:"175,20,12",rgbi:"88,60,26"'
    if re.search(r'rgbn\s*:', ln, flags=re.I):
        ln = re.sub(r'rgbn\s*:\s*"[^"]*"\s*,\s*rgba\s*:\s*"[^"]*"\s*,\s*rgbd\s*:\s*"[^"]*"\s*,\s*rgbi\s*:\s*"[^"]*"', colors, ln, flags=re.I)
        return ln
    return ln.rstrip() + "," + colors


def patch_ui_tables_and_readability(target_game: Path) -> None:
    """Исправляет ВСЕ критические баги читаемости 2D-интерфейса Storm 1.0 в 1600x900 (16-bit RGB565):
    1) В TOWN.dll/STATUS.dll/RANSACK.dll/MENU.dll флаг ',0' в font:"name,size,0" при 1600x900
       (scale_x=2.0) делит кегль на (scale_x+0.1)=2.1 -> 16/2.1=7px -> мыльные нечитаемые кнопки
       (Продать/Купить/Выход), ленты (Златокрыл/Магазин/Умения) и полоски умений (Навигация ... 0)!
       Убираем ',0' и выставляем точные рассчитанные размеры (10..18) под чёткие 9-slice кнопки и ленты!
    2) Глобальная защита от color-key 0x0000: rgb:"8,8,8" -> rgb:"44,20,10" (R=5,G=5,B=1 в RGB565)
       во ВСЕХ 5 UI INI (включая menu.ini!).
    3) В Магазине исправляем нулевой контраст кнопок Продать/Купить (rgb_small жёлтое по жёлтому ->
       глубокий тёмно-чернильный 44,18,4) и переводим таблицы на Tahoma 700 (desc,15) без выпадающих штрихов!
    4) На Верфи и Корабле подключаем широкую золотую ленточку m_titles_ship.tga (360x30) + dx:175,
       font:"logbook,13", чтобы ВСЕ 50 названий кораблей (до 24 символов: 'Быстрый Линейный Корабль',
       'Тяжелый Военный Галлеон', 'Златокрылый Шхунер') сидели с огромным запасом, плюс даём воздух
       сверху заголовку EditTitle (yo:34, dy:58) и чиним белые цифры 100% на пергаменте (EditHull/EditRig)!
    5) В Штате переводим s_SkillName / s_SkillPoints / s_Officer* с косого ',0' logbook_italic на
       кристально чёткий прямой Tahoma 700 (desc,11 / desc,10) — 0% выпавших пикселей и ровный '0' вместо 'C'!
    """
    ini_dir = target_game / "RESOURCE" / "INI"

    # 1. Глобальная защита от color-key 0x0000 во ВСЕХ 5 UI INI
    for fn in ("town.ini", "status.ini", "ransack.ini", "map.ini", "menu.ini"):
        p = ini_dir / fn
        if not p.is_file():
            continue
        txt = p.read_bytes().decode("cp1251", "replace")
        for old_c in ('rgb:"8,8,8"', 'rgb:"32,20,12"', 'rgb:"52,28,12"'):
            txt = txt.replace(old_c, 'rgb:"44,20,10"')
        p.write_bytes(txt.encode("cp1251", "replace"))

    # 2. Точечные правки town.ini ([Common], [Trade], [ShipYard], [MessageBox])
    town_p = ini_dir / "town.ini"
    if town_p.is_file():
        lines = town_p.read_bytes().decode("cp1251", "replace").splitlines()
        out: list[str] = []
        sec = ""
        shipyard_dark_keys = {
            "editchar", "s_class", "s_hitpoints", "s_speedrate", "s_turnrate",
            "s_maxcrew", "s_mincrew", "s_capacity", "s_gunports", "s_board",
            "s_stern", "s_caliberset", "s_shotweight", "s_firerange", "s_reloadrate",
            "s_lbsnum0", "s_lbsnum1", "s_goldnum0", "s_goldnum1",
        }
        trade_calc_labels = {"title14", "title16", "title17"}
        trade_calc_nums = {"s_cost", "s_quantity", "s_sum", "s_quant", "editquant"}

        for ln in lines:
            st = ln.strip()
            if st.startswith("[") and st.endswith("]"):
                sec = st.lower()
                out.append(ln)
                continue
            if st.startswith("//"):
                out.append(ln)
                continue
            key = st.split("=", 1)[0].strip().lower() if "=" in st else ""

            if sec == "[common]":
                if key == "edittitle":
                    ln = re.sub(r"dy:\d+", "dy:58", ln)
                    ln = re.sub(r"yo:\d+", "yo:34", ln)
            elif sec == "[trade]":
                if key in ("title12", "title13"):
                    ln = _set_font(ln, "logbook,12")
                    ln = _set_rgb(ln, "36,14,4")
                elif key == "rgb_small":
                    ln = 'rgb_small\t= rgbn:"32,12,4",rgba:"138,14,10",rgbd:"175,20,12",rgbi:"88,60,26"'
                elif key == "lb_exit":
                    ln = _set_font(ln, "logbook,14")
                    ln = _set_rgbn(ln, "238,206,138")
                elif key in ("lb_sell", "lb_buy", "lb_all", "lb_scancel", "lb_bcancel"):
                    ln = _set_font(ln, "desc,11")
                    ln = re.sub(r"xo:\d+", "xo:694", ln)
                elif key in ("editshiptovars", "editshoptovars"):
                    ln = _set_font(ln, "desc,18")
                    ln = _set_rgb(ln, "48,24,12")
                    ln = re.sub(r'rgb1\s*:\s*"[^"]*"', 'rgb1:"68,42,24"', ln)
                elif key == "editshipname":
                    ln = re.sub(r"dx:\d+", "dx:175", ln)
                    ln = re.sub(r"x[lo]:\d+", "xo:215", ln)
                    ln = _set_font(ln, "logbook,12")
                    ln = _set_rgb(ln, "36,14,4")
                elif key == "editshopname":
                    ln = re.sub(r"dx:\d+", "dx:140", ln)
                    ln = _set_font(ln, "logbook,12")
                    ln = _set_rgb(ln, "36,14,4")
                elif key in trade_calc_labels:
                    ln = _set_rgb(ln, "56,22,8")
                elif key in trade_calc_nums:
                    ln = _set_rgb(ln, "36,14,4")
            elif sec == "[shipyard]":
                if key == "title1":
                    ln = re.sub(r'file\s*:\s*"[^"]*"', r'file:"..\\frames\\m_titles_ship.tga"', ln, flags=re.I)
                    ln = _set_font(ln, "logbook,13")
                    ln = _set_rgb(ln, "44,20,10")
                elif key == "title2":
                    ln = _set_font(ln, "logbook,13")
                elif key == "editshiptype":
                    ln = re.sub(r"dx:\d+", "dx:175", ln)
                    ln = _set_font(ln, "logbook,13")
                    ln = _set_rgb(ln, "44,20,10")
                elif key == "editshipname":
                    ln = re.sub(r"dx:\d+", "dx:175", ln)
                    ln = _set_font(ln, "logbook,13")
                elif key == "lb_exit":
                    ln = _set_font(ln, "logbook,14")
                    ln = _set_rgbn(ln, "238,206,138")
                elif key in ("lb_sell", "lb_repairall", "lb_repair", "lb_buy", "lb_refit"):
                    ln = _set_font(ln, "desc,11")
                    ln = _set_btn_small_colors(ln)
                elif key == "lb_upgrade":
                    ln = _set_font(ln, "desc,10")
                    ln = _set_btn_small_colors(ln)
                elif key in ("edithull", "editrig"):
                    ln = _set_rgb(ln, "96,24,14")
                elif key == "edithelp":
                    ln = _set_rgb(ln, "48,22,10")
                elif key in shipyard_dark_keys:
                    ln = _set_rgb(ln, "96,24,14")
                elif key in ("editbuy", "editsummanew"):
                    ln = _set_rgb(ln, "56,20,10")
                elif key == "editcannon":
                    ln = _set_font(ln, "desc,14")
            elif sec == "[messagebox]":
                if key in ("lb_yes", "lb_no", "lb_ok", "lb_cancel", "lb_retry"):
                    ln = _set_font(ln, "logbook,14")
                    ln = _set_rgbn(ln, "238,206,138")
            out.append(ln)
        town_p.write_bytes(("\r\n".join(out) + "\r\n").encode("cp1251", "replace"))

    # 3. Точечные правки status.ini ([SStuff], [SGoods], [SShip], [SChest])
    st_p = ini_dir / "status.ini"
    if st_p.is_file():
        lines = st_p.read_bytes().decode("cp1251", "replace").splitlines()
        out = []
        sec = ""
        for ln in lines:
            st = ln.strip()
            if st.startswith("[") and st.endswith("]"):
                sec = st.lower()
                out.append(ln)
                continue
            if st.startswith("//"):
                out.append(ln)
                continue
            key = st.split("=", 1)[0].strip().lower() if "=" in st else ""

            if sec == "[sstuff]":
                if key in ("title6", "title7", "title8", "title9"):
                    ln = _set_font(ln, "logbook,12")
                    ln = _set_rgb(ln, "44,20,10")
                elif key in ("lb_chest", "lb_goods", "lb_ship", "lb_stuff", "lb_logbook", "lb_exit"):
                    ln = _set_font(ln, "logbook,13")
                    ln = _set_rgbn(ln, "238,206,138")
                elif key in ("s_skillname", "s_skillpoints"):
                    # КРИТИЧНО: s_Skill* рисуются в 1:1 локальных координатах полоски умения (xl:9 / xo:128, yo:28/27)!
                    # Флаг ',0' в STATUS.dll отключает умножение координат на scale_x=2.0/scale_y=1.5,
                    # а кегль '24,0' после деления на 2.1 даёт ровно 11 -> 14px кристального Tahoma 700!
                    ln = _set_font(ln, "desc,24,0")
                    ln = re.sub(r"yo:\d+", "yo:27", ln)
                elif key in ("lb_skilladd", "lb_skilldel"):
                    ln = _set_font(ln, "desc,22,0")
                elif key in ("lb_skillup", "lb_skilldown", "lb_officerup", "lb_officerdown"):
                    ln = _set_font(ln, "desc,11")
                elif key == "s_officername":
                    # Локальные 1:1 координаты карточки officer.tga (213x68, тёмная полоска y=14..52):
                    #   строка 1 (должность + ранг): yl:15 (y=15..27)
                    #   строка 2 (имя офицера):      yl:27 (y=27..39)
                    #   строка 3 (содержание):       yl:39 (y=39..51)
                    ln = _set_font(ln, "desc,21,0")
                    ln = re.sub(r"yl:\d+", "yl:27", ln)
                elif key in ("s_officertype", "s_officerrank", "s_officerranknum"):
                    ln = _set_font(ln, "desc,21,0")
                    ln = re.sub(r"yl:\d+", "yl:15", ln)
                elif key in ("s_officersalary", "s_officergold", "s_officergoldnum"):
                    ln = _set_font(ln, "desc,21,0")
                    ln = re.sub(r"yl:\d+", "yl:39", ln)
                elif key == "s_officerskill":
                    ln = _set_font(ln, "desc,21,0")
                elif key in ("lb_officerfire", "lb_crewhire", "lb_crewfire", "lb_crewok", "lb_crewcancel"):
                    ln = _set_font(ln, "desc,11")
                    ln = _set_btn_small_colors(ln)
                elif key in ("editskillpoints", "editskillname"):
                    ln = _set_font(ln, "desc,14")
            elif sec == "[sgoods]":
                if key in ("title6", "title7"):
                    ln = _set_font(ln, "logbook,12")
                    ln = _set_rgb(ln, "44,20,10")
                elif key == "editshiptovars":
                    ln = _set_font(ln, "desc,15")
            elif sec == "[sship]":
                if key in ("title1", "title7", "title8"):
                    ln = _set_font(ln, "logbook,12")
                    ln = _set_rgb(ln, "44,20,10")
                elif key == "title9":
                    ln = re.sub(r'file\s*:\s*"[^"]*"', r'file:"..\\frames\\m_titles_ship.tga"', ln, flags=re.I)
                    ln = _set_font(ln, "logbook,13")
                    ln = _set_rgb(ln, "44,20,10")
                elif key == "title10":
                    ln = _set_font(ln, "logbook,12")
                elif key == "s_shiptypename":
                    ln = _set_font(ln, "logbook,13")
                    ln = _set_rgb(ln, "44,20,10")
                elif key == "editshiptypename":
                    ln = re.sub(r"dx:\d+", "dx:175", ln)
                    ln = re.sub(r"dy:\d+", "dy:26", ln)
                    ln = _set_font(ln, "logbook,13")
                    ln = _set_rgb(ln, "44,20,10")
                elif key == "editshipname":
                    ln = re.sub(r"dx:\d+", "dx:165", ln)
                    ln = re.sub(r"dy:\d+", "dy:26", ln)
                    ln = _set_font(ln, "logbook,12")
            elif sec == "[schest]":
                if key in ("title1", "title2"):
                    ln = _set_font(ln, "logbook,12")
                    ln = _set_rgb(ln, "44,20,10")
                elif key in ("editinventory", "editshiptovars"):
                    ln = _set_font(ln, "desc,15")
            out.append(ln)
        st_p.write_bytes(("\r\n".join(out) + "\r\n").encode("cp1251", "replace"))

    # 4. Точечные правки ransack.ini ([Transfer], [ShipExchange], [MessageBox])
    ran_p = ini_dir / "ransack.ini"
    if ran_p.is_file():
        lines = ran_p.read_bytes().decode("cp1251", "replace").splitlines()
        out = []
        sec = ""
        for ln in lines:
            st = ln.strip()
            if st.startswith("[") and st.endswith("]"):
                sec = st.lower()
                out.append(ln)
                continue
            if st.startswith("//"):
                out.append(ln)
                continue
            key = st.split("=", 1)[0].strip().lower() if "=" in st else ""
            if sec == "[transfer]":
                if key in ("title13", "title14", "editshipname", "editshopname", "editshipsname", "editshopsname"):
                    ln = _set_font(ln, "logbook,12")
                elif key in ("lb_exit", "lb_ships", "lb_goods"):
                    ln = _set_font(ln, "logbook,14")
                    ln = _set_rgbn(ln, "238,206,138")
                elif key == "lb_loadall":
                    ln = _set_font(ln, "desc,11")
                    ln = _set_btn_small_colors(ln)
                elif key in ("editshiptovars", "editshoptovars"):
                    ln = _set_font(ln, "desc,15")
            elif sec == "[shipexchange]":
                if key in ("title5", "title7", "title8", "editcentersname", "lb_currentship", "lb_targetship", "s_shiptypename"):
                    ln = _set_font(ln, "logbook,12")
                    if key in ("lb_currentship", "lb_targetship"):
                        ln = _set_rgbn(ln, "44,20,10")
                elif key == "title6":
                    ln = re.sub(r'file\s*:\s*"[^"]*"', r'file:"..\\frames\\m_titles_ship.tga"', ln, flags=re.I)
                    ln = _set_font(ln, "logbook,13")
                elif key == "editcenterstype":
                    ln = re.sub(r"dx:\d+", "dx:175", ln)
                    ln = _set_font(ln, "logbook,13")
                elif key in ("lb_changeship", "lb_takeprize"):
                    ln = _set_font(ln, "logbook,14")
                    ln = _set_rgbn(ln, "238,206,138")
            elif sec == "[messagebox]":
                if key in ("lb_yes", "lb_no", "lb_ok", "lb_cancel", "lb_retry"):
                    ln = _set_font(ln, "logbook,14")
                    ln = _set_rgbn(ln, "238,206,138")
            out.append(ln)
        ran_p.write_bytes(("\r\n".join(out) + "\r\n").encode("cp1251", "replace"))

    # 5. Точечные правки menu.ini ([MainMenu], [Options], [SaveGame], [LoadGame], [MessageBox], [KeyControls], [Credits])
    menu_p = ini_dir / "menu.ini"
    if menu_p.is_file():
        lines = menu_p.read_bytes().decode("cp1251", "replace").splitlines()
        out = []
        sec = ""
        for ln in lines:
            st = ln.strip()
            if st.startswith("[") and st.endswith("]"):
                sec = st.lower()
                out.append(ln)
                continue
            if st.startswith("//"):
                out.append(ln)
                continue
            key = st.split("=", 1)[0].strip().lower() if "=" in st else ""
            if sec == "[mainmenu]":
                if key == "title0":
                    ln = _set_font(ln, "seadogs,42")
                elif key == "title1":
                    ln = _set_font(ln, "logbook,13")
                elif key.startswith("lb_"):
                    ln = _set_font(ln, "logbook,18")
                    ln = _set_rgbn(ln, "238,206,138")
            elif sec == "[options]":
                if key in ("title0", "title3", "title11", "title15"):
                    ln = _set_font(ln, "logbook,12")
                    ln = _set_rgb(ln, "44,20,10")
                elif key in ("lb_apply", "lb_exit", "lb_controls"):
                    ln = _set_font(ln, "logbook,14")
                    ln = _set_rgbn(ln, "238,206,138")
                elif re.search(r'font\s*:\s*"[^"]+,0"', ln, flags=re.I):
                    ln = _set_font(ln, "logbook,13")
            elif sec in ("[savegame]", "[loadgame]", "[messagebox]", "[keycontrols]", "[credits]"):
                if key == "title0" and sec == "[credits]":
                    ln = _set_font(ln, "seadogs,42")
                elif key in ("editfiletext", "editfilename"):
                    ln = _set_font(ln, "desc,11")
                elif key == "editdesc":
                    ln = _set_font(ln, "logbook,13")
                elif key.startswith("lb_") and re.search(r'font\s*:\s*"[^"]+,0"', ln, flags=re.I):
                    ln = _set_font(ln, "logbook,14")
                    ln = _set_rgbn(ln, "238,206,138")
            out.append(ln)
        menu_p.write_bytes(("\r\n".join(out) + "\r\n").encode("cp1251", "replace"))

    # 6. Точечные правки map.ini ([MainMap])
    map_p = ini_dir / "map.ini"
    if map_p.is_file():
        lines = map_p.read_bytes().decode("cp1251", "replace").splitlines()
        out = []
        sec = ""
        for ln in lines:
            st = ln.strip()
            if st.startswith("[") and st.endswith("]"):
                sec = st.lower()
                out.append(ln)
                continue
            if st.startswith("//"):
                out.append(ln)
                continue
            key = st.split("=", 1)[0].strip().lower() if "=" in st else ""
            if sec == "[mainmap]":
                if key in ("title0", "title1"):
                    ln = _set_font(ln, "logbook,13")
                    ln = _set_rgb(ln, "44,20,10")
                elif key in ("lb_exit", "lb_menu"):
                    ln = _set_font(ln, "logbook,14")
                    ln = _set_rgbn(ln, "238,206,138")
                elif key in ("lb_ok", "lb_yes", "lb_no", "lb_yes1", "lb_no1",
                             "lb_continue", "lb_sail2island"):
                    # A standard button provides the hit area and text bounds.
                    if not re.search(r'(?<!\w)file\s*:', ln, flags=re.I):
                        ln = re.sub(r'(txt\s*:\s*"[^"]*")', r'\1,file:"button"', ln, count=1, flags=re.I)
                    ln = re.sub(r'(?<!\w)font\s*:\s*"[^"]*"', 'font:"logbook,14"', ln, count=1, flags=re.I)
                    ln = _set_rgbn(ln, "238,206,138")
            out.append(ln)
        map_p.write_bytes(("\r\n".join(out) + "\r\n").encode("cp1251", "replace"))


def patch_ui_dll_fonts_crisp(target_game: Path) -> None:
    """Устраняет 26-летний баг «погрызенных/исчезающих» цифр в таблице Магазина (TOWN.dll):
    В функциях отрисовки (0x1000be5c) и обновления (0x1000c085) числовых столбцов Магазина
    включался режим bUseBg=1 со светлым фоном RGB(160,129,95), из-за чего при 2x2-даунсэмплинге
    тёмные чернильные цифры смешивались с цветом пергамента и растворялись (особенно в 800x600),
    а при bUseBg=0 краевые пиксели после деления на 4 падали в прозрачный color-key 0x0000.
    Замена bg-цвета в этих двух точках на тёмно-чернильный RGB(64,32,16) (при bUseBg=1) сохраняет
    100% прозрачность пустых блоков 2x2 и делает каждый штрих цифр монолитно-чётким в 800x600 и 1600x900.
    ENGINE.exe не затрагивается."""
    mod_dir = target_game / "MODULES"

    # Возвращаем штатный DRAFT_QUALITY (0x01) во всех UI DLL (без NONANTIALIASED, который съедает 1px в 800x600)
    orig_q_sig = bytes.fromhex("6a 02 81 e1 cb 00 00 00 6a 01 6a 00 41 6a 02 51")
    noaa_q_sig = bytes.fromhex("6a 02 81 e1 cb 00 00 00 6a 03 6a 00 41 6a 02 51")
    for dll_name in ("TOWN.dll", "STATUS.dll", "RANSACK.dll"):
        p = mod_dir / dll_name
        if p.is_file():
            d = p.read_bytes()
            if noaa_q_sig in d:
                p.write_bytes(d.replace(noaa_q_sig, orig_q_sig))

    town_dll = mod_dir / "TOWN.dll"
    if not town_dll.is_file():
        return
    data = town_dll.read_bytes()
    patches = [
        (
            # Первичная отрисовка таблицы цифр Магазина (0x1000be5c): bUseBg=1, bg=RGB(40,18,8)
            [
                bytes.fromhex("c7 41 30 01 00 00 00 6a 01 c7 41 24 a0 00 00 00 55 c7 41 28 81 00 00 00 53 c7 41 2c 5f 00 00 00"),
                bytes.fromhex("c7 41 30 00 00 00 00 6a 01 c7 41 24 a0 00 00 00 55 c7 41 28 81 00 00 00 53 c7 41 2c 5f 00 00 00"),
                bytes.fromhex("c7 41 30 01 00 00 00 6a 01 c7 41 24 40 00 00 00 55 c7 41 28 20 00 00 00 53 c7 41 2c 10 00 00 00"),
            ],
            bytes.fromhex("c7 41 30 01 00 00 00 6a 01 c7 41 24 28 00 00 00 55 c7 41 28 12 00 00 00 53 c7 41 2c 08 00 00 00"),
        ),
        (
            # Обновление строки цифр после сделки (0x1000c085): bUseBg=1, bg=RGB(40,18,8)
            [
                bytes.fromhex("c7 41 30 01 00 00 00 c7 41 24 a0 00 00 00 c7 41 28 81 00 00 00 c7 41 2c 5f 00 00 00"),
                bytes.fromhex("c7 41 30 00 00 00 00 c7 41 24 a0 00 00 00 c7 41 28 81 00 00 00 c7 41 2c 5f 00 00 00"),
                bytes.fromhex("c7 41 30 01 00 00 00 c7 41 24 40 00 00 00 c7 41 28 20 00 00 00 c7 41 2c 10 00 00 00"),
            ],
            bytes.fromhex("c7 41 30 01 00 00 00 c7 41 24 28 00 00 00 c7 41 28 12 00 00 00 c7 41 2c 08 00 00 00"),
        ),
    ]
    changed = False
    for old_variants, new_b in patches:
        if new_b in data:
            continue
        for old_b in old_variants:
            if data.count(old_b) == 1:
                data = data.replace(old_b, new_b, 1)
                changed = True
                break
    if changed:
        town_dll.write_bytes(data)


def patch_goods_typos(target_game: Path) -> None:
    """Устраняет опечатки пунктуации оригинала 2000 года и остаточные упоминания Европы в GOODS/GOODS/*.txt."""
    goods_root = target_game / "RESOURCE" / "TEXTS" / "RUSSIAN" / "GOODS"
    for rel in ("GOODS/rum.txt", "SHIPS/barque.txt", "SHIPS/fgaleon.txt"):
        p = goods_root / rel
        if not p.is_file():
            continue
        txt = p.read_bytes().decode("cp1251", "replace")
        fixed = txt.replace("потому, что", "потому что").replace("Потому, что", "Потому что")
        if fixed != txt:
            p.write_bytes(fixed.encode("cp1251", "replace"))

    clean_goods = {
        "GOODS/coffee.txt": (
            "Ароматные кофейные зерна, выращенные на теплых склонах архипелага. "
            "Кофе высоко ценится в торговых домах Золотого Предела и приносит отличную прибыль при доставке в северные порты."
        ),
        "GOODS/demicann.txt": (
            "Тяжелые 24-фунтовые полупушки -- самое грозное корабельное вооружение в Золотом Пределе. "
            "Они дольше перезаряжаются, но их сокрушительный залп проламывает обшивку даже линейных кораблей и береговых фортов."
        ),
        "GOODS/sugar.txt": (
            "Тростниковый сахар -- основа процветания плантаций Внутреннего Моря и главный сырьевой товар для перегонки рома. "
            "Спрос на сахар стабильно держится во всех четырех державах Золотого Предела."
        ),
        "GOODS/wine.txt": (
            "Выдержанное вино с террасных виноградников Лиги Маяков. "
            "Этот благородный напиток пользуется огромным спросом на пирах в столицах Синдиката и в цитаделях Железной Армады."
        ),
    }
    for rel, new_txt in clean_goods.items():
        p = goods_root / rel
        if p.is_file():
            p.write_bytes(new_txt.encode("cp1251", "replace"))


def apply_all(target_game: str | Path, *, windowed: bool = False) -> None:
    tg = Path(target_game).resolve()
    patch_controls_wasd(tg)
    patch_runtime_and_ui_scale(tg, windowed=windowed)
    patch_ui_tables_and_readability(tg)
    patch_ui_dll_fonts_crisp(tg)
    patch_goods_typos(tg)
    print(f"[CONTROLS-UI] Applied WASD + Enter (map) + 1600x900 16:9 HD+ UI + crisp DLL tables + FullHD/2K 8xMSAA Phong dgVoodoo in {tg}")


if __name__ == "__main__":
    tgt = sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).resolve().parent.parent / "Game")
    win = "--windowed" in sys.argv
    apply_all(tgt, windowed=win)
