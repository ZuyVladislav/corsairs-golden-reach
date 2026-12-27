@echo off
chcp 65001 >nul
title Корсары II: Золотой Предел -- Запуск
if exist "%~dp0Золотой Предел.exe" (
    start "" "%~dp0Золотой Предел.exe"
    exit /b 0
)
cd /d "%~dp0Game"
start "" "ENGINE.exe"
exit /b 0
