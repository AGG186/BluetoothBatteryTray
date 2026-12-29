@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -m battery_tray.main %*
if errorlevel 1 pause
