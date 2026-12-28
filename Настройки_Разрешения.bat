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
echo   6. Full HD 1080p: Полный экран 1920x1080 3D + 1600x900 UI (8x MSAA)
echo   7. 2K QHD 1440p:  Полный экран 2560x1440 3D + 1600x900 UI (8x MSAA)
echo   8. 4K Ultra HD:   Полный экран 3840x2160 3D + 1600x900 UI (2x MSAA)
echo   9. 4K-ТВ (диван): Полный экран 3840x2160 3D + крупный 1280x720 UI
echo   0. Выход
echo.
choice /c 1234567890 /n /m "Выберите вариант (0-9) "
if errorlevel 11 exit /b 1
if errorlevel 10 exit /b 0
if not errorlevel 1 exit /b 1
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "%~dp0GraphicsSettings.ps1" -Preset %errorlevel%
if errorlevel 1 echo Не удалось изменить настройки.
pause
goto menu
