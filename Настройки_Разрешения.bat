@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
title Золотой Предел - Настройки графики и 4K

:menu
cls
set "RS_STATE=файл отсутствует"
if exist "%~dp0Game\dxgi.dll.disabled" set "RS_STATE=выключен"
if exist "%~dp0Game\dxgi.dll" set "RS_STATE=включен"
echo.
echo   ЗОЛОТОЙ ПРЕДЕЛ - НАСТРОЙКИ ГРАФИКИ И 4K
echo.
echo   1. Полный экран 1600x900 UI (3D Авто, Рекомендуется)
echo   2. Полный экран 1280x720 UI (Крупный интерфейс, 3D Авто)
echo   3. Окно 1600x900
echo   4. Окно 1280x720
echo   5. Переключить ReShade ^(%RS_STATE%^)
echo   6. 4K Ultra HD: Полный экран 3840x2160 3D + 1600x900 UI (4x MSAA)
echo   7. 4K-ТВ (с дивана): Полный экран 3840x2160 3D + крупный 1280x720 UI
echo   8. Запустить игру / лаунчер (с поддержкой геймпада)
echo   0. Выход
echo.
choice /c 123456780 /n /m "Выберите вариант (0-8) "
if errorlevel 10 exit /b 1
if errorlevel 9 exit /b 0
if errorlevel 8 goto run
if not errorlevel 1 exit /b 1
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "%~dp0GraphicsSettings.ps1" -Preset %errorlevel%
if errorlevel 1 echo Не удалось изменить настройки.
pause
goto menu

:run
if exist "%~dp0Золотой Предел.exe" (
    start "" "%~dp0Золотой Предел.exe"
    exit /b 0
)
call "%~dp0Играть_Золотой_Предел.bat"
exit /b %errorlevel%
