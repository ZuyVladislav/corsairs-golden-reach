@echo off
chcp 65001 >nul
title Корсары: Золотой Предел -- Запуск
set "PY=C:\Codex\System\runtimes\toolhub-python-3.14.7\pythonw.exe"
if exist "%PY%" (
    start "" "%PY%" "%~dp0Tools\launch_golden_reach.pyw"
) else (
    cd /d "%~dp0Game"
    start "" "ENGINE.exe"
)
