@echo off
chcp 65001 >nul
title Корсары II: Золотой Предел -- Настройки экрана и графики
:menu
cls
set "RS_STATE=ВКЛ (dxgi.dll активен, в игре вкл/выкл клавишей ScrollLock)"
if not exist "%~dp0Game\dxgi.dll" set "RS_STATE=ВЫКЛ (чистый Storm 1.0 + dgVoodoo2)"
echo ========================================================================
echo      КОРСАРЫ II: ЗОЛОТОЙ ПРЕДЕЛ -- НАСТРОЙКИ ЭКРАНА И ГРАФИКИ (16:9)
echo ========================================================================
echo   1. Рекомендуемый (HD+): 1600x900 16:9 UI + Full HD/2K 3D (8x MSAA, 60 FPS)
echo   2. Крупный интерфейс:   1280x720 16:9 UI + Full HD/2K 3D (для ноутбуков)
echo   3. Оконный режим HD+:   1600x900 16:9 в окне (8x MSAA, 60 FPS)
echo   4. Оконный режим 720p:  1280x720 16:9 в окне (крупный шрифт, 60 FPS)
echo   5. Переключить ReShade 6.8 (сейчас: %RS_STATE%)
echo   6. Открыть расширенные настройки dgVoodooCpl
echo   7. Запустить игру прямо сейчас
echo   0. Выход
echo ========================================================================
echo  Примечание: 1600x900 -- максимальное 16:9 разрешение, в котором
echo  корректно работает глобальная карта архипелага в движке Storm 1.0.
echo  Внутри игры шейдеры ReShade можно сравнить «До/После» клавишей ScrollLock.
echo ========================================================================
set /p ch="Выберите вариант (0-7): "
if "%ch%"=="1" goto rec
if "%ch%"=="2" goto bigui
if "%ch%"=="3" goto win900
if "%ch%"=="4" goto win720
if "%ch%"=="5" goto toggle_rs
if "%ch%"=="6" goto cpl
if "%ch%"=="7" goto run
if "%ch%"=="0" exit /b 0
goto menu

:rec
powershell -NoProfile -Command "$e='%~dp0Game\engine.ini'; $t=Get-Content $e -Raw; $t=$t -replace '(?mi)^([ \t]*WINDOW_WIDTH[ \t]+).*','${1}1600' -replace '(?mi)^([ \t]*WINDOW_HEIGHT[ \t]+).*','${1}900' -replace '(?mi)^([ \t]*WINDOW_MODE[ \t]+).*','${1}0' -replace '(?mi)^([ \t]*BPP[ \t]+).*','${1}16'; Set-Content $e $t -NoNewline; $p='%~dp0Game\dgVoodoo.conf'; $d=Get-Content $p -Raw; $d=$d -replace '(?m)^([ \t]*OutputAPI[ \t]*=[ \t]*).*','${1}d3d11_fl11_0' -replace '(?m)^([ \t]*FullScreenMode[ \t]*=[ \t]*).*','${1}true' -replace '(?m)^([ \t]*AppControlledScreenMode[ \t]*=[ \t]*).*','${1}true' -replace '(?m)^([ \t]*FullscreenAttributes[ \t]*=[ \t]*).*','${1}fake' -replace '(?m)^([ \t]*CenterAppWindow[ \t]*=[ \t]*).*','${1}false' -replace '(?m)^([ \t]*SystemHookFlags[ \t]*=[ \t]*).*','${1}gdi' -replace '(?m)^([ \t]*CaptureMouse[ \t]*=[ \t]*).*','${1}true' -replace '(?m)^([ \t]*Resolution[ \t]*=[ \t]*).*','${1}max' -replace '(?m)^([ \t]*Antialiasing[ \t]*=[ \t]*).*','${1}8x' -replace '(?m)^([ \t]*FPSLimit[ \t]*=[ \t]*).*','${1}60'; Set-Content $p $d -Encoding UTF8 -NoNewline"
echo Готово: 1600x900 16:9 HD+ (полный экран, 2K/FHD 3D, 8x MSAA, 60 FPS, видео GDI).
pause
goto menu

:bigui
powershell -NoProfile -Command "$e='%~dp0Game\engine.ini'; $t=Get-Content $e -Raw; $t=$t -replace '(?mi)^([ \t]*WINDOW_WIDTH[ \t]+).*','${1}1280' -replace '(?mi)^([ \t]*WINDOW_HEIGHT[ \t]+).*','${1}720' -replace '(?mi)^([ \t]*WINDOW_MODE[ \t]+).*','${1}0' -replace '(?mi)^([ \t]*BPP[ \t]+).*','${1}16'; Set-Content $e $t -NoNewline; $p='%~dp0Game\dgVoodoo.conf'; $d=Get-Content $p -Raw; $d=$d -replace '(?m)^([ \t]*OutputAPI[ \t]*=[ \t]*).*','${1}d3d11_fl11_0' -replace '(?m)^([ \t]*FullScreenMode[ \t]*=[ \t]*).*','${1}true' -replace '(?m)^([ \t]*AppControlledScreenMode[ \t]*=[ \t]*).*','${1}true' -replace '(?m)^([ \t]*FullscreenAttributes[ \t]*=[ \t]*).*','${1}fake' -replace '(?m)^([ \t]*CenterAppWindow[ \t]*=[ \t]*).*','${1}false' -replace '(?m)^([ \t]*SystemHookFlags[ \t]*=[ \t]*).*','${1}gdi' -replace '(?m)^([ \t]*CaptureMouse[ \t]*=[ \t]*).*','${1}true' -replace '(?m)^([ \t]*Resolution[ \t]*=[ \t]*).*','${1}max' -replace '(?m)^([ \t]*Antialiasing[ \t]*=[ \t]*).*','${1}8x' -replace '(?m)^([ \t]*FPSLimit[ \t]*=[ \t]*).*','${1}60'; Set-Content $p $d -Encoding UTF8 -NoNewline"
echo Готово: 1280x720 16:9 (крупный интерфейс, полный экран, 2K/FHD 3D, 8x MSAA, видео GDI).
pause
goto menu

:win900
powershell -NoProfile -Command "$e='%~dp0Game\engine.ini'; $t=Get-Content $e -Raw; $t=$t -replace '(?mi)^([ \t]*WINDOW_WIDTH[ \t]+).*','${1}1600' -replace '(?mi)^([ \t]*WINDOW_HEIGHT[ \t]+).*','${1}900' -replace '(?mi)^([ \t]*WINDOW_MODE[ \t]+).*','${1}0' -replace '(?mi)^([ \t]*BPP[ \t]+).*','${1}16'; Set-Content $e $t -NoNewline; $p='%~dp0Game\dgVoodoo.conf'; $d=Get-Content $p -Raw; $d=$d -replace '(?m)^([ \t]*OutputAPI[ \t]*=[ \t]*).*','${1}d3d11_fl11_0' -replace '(?m)^([ \t]*FullScreenMode[ \t]*=[ \t]*).*','${1}false' -replace '(?m)^([ \t]*AppControlledScreenMode[ \t]*=[ \t]*).*','${1}false' -replace '(?m)^([ \t]*FullscreenAttributes[ \t]*=[ \t]*).*','${1}' -replace '(?m)^([ \t]*CenterAppWindow[ \t]*=[ \t]*).*','${1}false' -replace '(?m)^([ \t]*SystemHookFlags[ \t]*=[ \t]*).*','${1}gdi' -replace '(?m)^([ \t]*CaptureMouse[ \t]*=[ \t]*).*','${1}false' -replace '(?m)^([ \t]*Resolution[ \t]*=[ \t]*).*','${1}max' -replace '(?m)^([ \t]*Antialiasing[ \t]*=[ \t]*).*','${1}8x' -replace '(?m)^([ \t]*FPSLimit[ \t]*=[ \t]*).*','${1}60'; Set-Content $p $d -Encoding UTF8 -NoNewline"
echo Готово: Оконный режим 1600x900 16:9 (60 FPS, видео GDI).
pause
goto menu

:win720
powershell -NoProfile -Command "$e='%~dp0Game\engine.ini'; $t=Get-Content $e -Raw; $t=$t -replace '(?mi)^([ \t]*WINDOW_WIDTH[ \t]+).*','${1}1280' -replace '(?mi)^([ \t]*WINDOW_HEIGHT[ \t]+).*','${1}720' -replace '(?mi)^([ \t]*WINDOW_MODE[ \t]+).*','${1}0' -replace '(?mi)^([ \t]*BPP[ \t]+).*','${1}16'; Set-Content $e $t -NoNewline; $p='%~dp0Game\dgVoodoo.conf'; $d=Get-Content $p -Raw; $d=$d -replace '(?m)^([ \t]*OutputAPI[ \t]*=[ \t]*).*','${1}d3d11_fl11_0' -replace '(?m)^([ \t]*FullScreenMode[ \t]*=[ \t]*).*','${1}false' -replace '(?m)^([ \t]*AppControlledScreenMode[ \t]*=[ \t]*).*','${1}false' -replace '(?m)^([ \t]*FullscreenAttributes[ \t]*=[ \t]*).*','${1}' -replace '(?m)^([ \t]*CenterAppWindow[ \t]*=[ \t]*).*','${1}false' -replace '(?m)^([ \t]*SystemHookFlags[ \t]*=[ \t]*).*','${1}gdi' -replace '(?m)^([ \t]*CaptureMouse[ \t]*=[ \t]*).*','${1}false' -replace '(?m)^([ \t]*Resolution[ \t]*=[ \t]*).*','${1}max' -replace '(?m)^([ \t]*Antialiasing[ \t]*=[ \t]*).*','${1}8x' -replace '(?m)^([ \t]*FPSLimit[ \t]*=[ \t]*).*','${1}60'; Set-Content $p $d -Encoding UTF8 -NoNewline"
echo Готово: Оконный режим 1280x720 16:9 (крупный шрифт, 60 FPS, видео GDI).
pause
goto menu

:toggle_rs
if exist "%~dp0Game\dxgi.dll" (
    ren "%~dp0Game\dxgi.dll" "dxgi.dll.disabled"
    echo ReShade 6.8 ОТКЛЮЧЕН.
) else if exist "%~dp0Game\dxgi.dll.disabled" (
    ren "%~dp0Game\dxgi.dll.disabled" "dxgi.dll"
    echo ReShade 6.8 ВКЛЮЧЕН.
) else (
    echo Файл ReShade dxgi.dll не найден в папке Game.
)
pause
goto menu

:cpl
if exist "%~dp0Game\dgVoodooCpl.exe" start "" "%~dp0Game\dgVoodooCpl.exe"
goto menu

:run
call "%~dp0Играть_Золотой_Предел.bat"
exit /b 0
