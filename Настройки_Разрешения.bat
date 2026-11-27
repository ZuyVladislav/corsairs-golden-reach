@echo off
chcp 65001 >nul
title Корсары II: Золотой Предел -- Настройки экрана и графики
:menu
cls
echo ====================================================================
echo      КОРСАРЫ II: ЗОЛОТОЙ ПРЕДЕЛ -- НАСТРОЙКИ ЭКРАНА И ГРАФИКИ
echo ====================================================================
echo   1. Рекомендуемый: Крупный UI (800x600) + Full HD 3D (4x MSAA, 60 FPS)
echo   2. Оконный режим: Крупный UI + Full HD 3D (4x MSAA, 60 FPS)
echo   3. Высокий UI 1024x768 + Full HD 3D (чуть мельче шрифт, 60 FPS)
echo   4. Открыть расширенные настройки dgVoodooCpl
echo   5. Запустить игру прямо сейчас
echo   0. Выход
echo ====================================================================
set /p ch="Выберите вариант (0-5): "
if "%ch%"=="1" goto rec
if "%ch%"=="2" goto win
if "%ch%"=="3" goto hiui
if "%ch%"=="4" goto cpl
if "%ch%"=="5" goto run
if "%ch%"=="0" exit /b 0
goto menu

:rec
powershell -NoProfile -Command "$e='%~dp0Game\engine.ini'; $t=Get-Content $e -Raw; $t=$t -replace '(?mi)^(\s*WINDOW_WIDTH\s+).*','$1800' -replace '(?mi)^(\s*WINDOW_HEIGHT\s+).*','$1600' -replace '(?mi)^(\s*BPP\s+).*','$116'; Set-Content $e $t; $p='%~dp0Game\dgVoodoo.conf'; $d=Get-Content $p -Raw; $d=$d -replace '(?m)^(\s*FullScreenMode\s*=\s*).*','$1true' -replace '(?m)^(\s*CaptureMouse\s*=\s*).*','$1true' -replace '(?m)^(\s*FastVideoMemoryAccess\s*=\s*).*','$1false' -replace '(?m)^(\s*Resolution\s*=\s*).*','$1max_fhd' -replace '(?m)^(\s*FPSLimit\s*=\s*).*','$160'; Set-Content $p $d -Encoding UTF8"
echo Готово: Крупный UI (800x600) + Full HD 3D (4x MSAA, 16x AF, 60 FPS).
pause
goto menu

:win
powershell -NoProfile -Command "$e='%~dp0Game\engine.ini'; $t=Get-Content $e -Raw; $t=$t -replace '(?mi)^(\s*WINDOW_WIDTH\s+).*','$1800' -replace '(?mi)^(\s*WINDOW_HEIGHT\s+).*','$1600' -replace '(?mi)^(\s*BPP\s+).*','$116'; Set-Content $e $t; $p='%~dp0Game\dgVoodoo.conf'; $d=Get-Content $p -Raw; $d=$d -replace '(?m)^(\s*FullScreenMode\s*=\s*).*','$1false' -replace '(?m)^(\s*CaptureMouse\s*=\s*).*','$1false' -replace '(?m)^(\s*FastVideoMemoryAccess\s*=\s*).*','$1false' -replace '(?m)^(\s*FPSLimit\s*=\s*).*','$160'; Set-Content $p $d -Encoding UTF8"
echo Готово: Оконный режим 60 FPS.
pause
goto menu

:hiui
powershell -NoProfile -Command "$e='%~dp0Game\engine.ini'; $t=Get-Content $e -Raw; $t=$t -replace '(?mi)^(\s*WINDOW_WIDTH\s+).*','$11024' -replace '(?mi)^(\s*WINDOW_HEIGHT\s+).*','$1768' -replace '(?mi)^(\s*BPP\s+).*','$116'; Set-Content $e $t; $p='%~dp0Game\dgVoodoo.conf'; $d=Get-Content $p -Raw; $d=$d -replace '(?m)^(\s*FullScreenMode\s*=\s*).*','$1true' -replace '(?m)^(\s*CaptureMouse\s*=\s*).*','$1true' -replace '(?m)^(\s*FastVideoMemoryAccess\s*=\s*).*','$1false' -replace '(?m)^(\s*Resolution\s*=\s*).*','$1max_fhd' -replace '(?m)^(\s*FPSLimit\s*=\s*).*','$160'; Set-Content $p $d -Encoding UTF8"
echo Готово: 1024x768 UI + Full HD 3D.
pause
goto menu

:cpl
if exist "%~dp0Game\dgVoodooCpl.exe" start "" "%~dp0Game\dgVoodooCpl.exe"
goto menu

:run
call "%~dp0Играть_Золотой_Предел.bat"
exit /b 0
