@echo off
chcp 65001 >nul
title Корсары: Золотой Предел -- Настройки экрана и графики
:menu
cls
echo ============================================================
echo        КОРСАРЫ: ЗОЛОТОЙ ПРЕДЕЛ -- НАСТРОЙКИ ГРАФИКИ
echo ============================================================
echo   1. Полноэкранный режим 60 FPS, захват мыши (Рекомендуется)
echo   2. Оконный режим 60 FPS (удобно переключаться Alt+Tab)
echo   3. Открыть расширенные настройки dgVoodooCpl
echo   4. Запустить игру прямо сейчас
echo   0. Выход
echo ============================================================
set /p ch="Выберите вариант (0-4): "
if "%ch%"=="1" goto full
if "%ch%"=="2" goto win
if "%ch%"=="3" goto cpl
if "%ch%"=="4" goto run
if "%ch%"=="0" exit /b 0
goto menu

:full
powershell -NoProfile -Command "$p='%~dp0Game\dgVoodoo.conf'; $t=Get-Content $p -Raw; $t=$t -replace '(?m)^(\s*FullScreenMode\s*=\s*).*','$1true' -replace '(?m)^(\s*CaptureMouse\s*=\s*).*','$1true' -replace '(?m)^(\s*FPSLimit\s*=\s*).*','$160'; Set-Content $p $t -Encoding UTF8"
echo Готово: включен Полноэкранный режим 60 FPS с захватом мыши.
pause
goto menu

:win
powershell -NoProfile -Command "$p='%~dp0Game\dgVoodoo.conf'; $t=Get-Content $p -Raw; $t=$t -replace '(?m)^(\s*FullScreenMode\s*=\s*).*','$1false' -replace '(?m)^(\s*CaptureMouse\s*=\s*).*','$1false' -replace '(?m)^(\s*FPSLimit\s*=\s*).*','$160'; Set-Content $p $t -Encoding UTF8"
echo Готово: включен Оконный режим 60 FPS.
pause
goto menu

:cpl
if exist "%~dp0Game\dgVoodooCpl.exe" start "" "%~dp0Game\dgVoodooCpl.exe"
goto menu

:run
call "%~dp0Играть_Золотой_Предел.bat"
exit /b 0
