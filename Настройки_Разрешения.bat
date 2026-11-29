@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
title Золотой Предел - Настройки графики

:menu
cls
set "RS_STATE=файл отсутствует"
if exist "%~dp0Game\dxgi.dll.disabled" set "RS_STATE=выключен"
if exist "%~dp0Game\dxgi.dll" set "RS_STATE=включен"
echo.
echo   ЗОЛОТОЙ ПРЕДЕЛ - НАСТРОЙКИ ГРАФИКИ
echo.
echo   1. Полный экран 1600x900
echo   2. Полный экран 1280x720
echo   3. Окно 1600x900
echo   4. Окно 1280x720
echo   5. Переключить ReShade ^(%RS_STATE%^)
echo   6. Открыть расширенные настройки dgVoodoo
echo   7. Запустить игру
echo   0. Выход
echo.
choice /c 12345670 /n /m "Выберите вариант (0-7) "
if errorlevel 9 exit /b 1
if errorlevel 8 exit /b 0
if errorlevel 7 goto run
if errorlevel 6 goto cpl
if not errorlevel 1 exit /b 1
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -File "%~dp0GraphicsSettings.ps1" -Preset %errorlevel%
if errorlevel 1 echo Не удалось изменить настройки.
pause
goto menu

:cpl
if exist "%~dp0Game\dgVoodooCpl.exe" (
    start "" "%~dp0Game\dgVoodooCpl.exe"
) else (
    echo dgVoodooCpl.exe отсутствует в папке Game.
    pause
)
goto menu

:run
call "%~dp0Играть_Золотой_Предел.bat"
exit /b %errorlevel%
