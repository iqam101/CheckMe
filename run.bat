@echo off
title CheckMe - Hardware & Laptop Pre-Purchase Inspector
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" (
    start "" ".venv\Scripts\python.exe" main.py
) else (
    start "" python main.py
)
exit /b 0
