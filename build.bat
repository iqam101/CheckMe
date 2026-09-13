@echo off
title Build CheckMe
cd /d "%~dp0"

echo =========================================================
echo  Building CheckMe %~n0
echo =========================================================
echo.

if not exist ".venv\Scripts\pyinstaller.exe" (
    echo [ERROR] PyInstaller was not found in .venv.
    echo         Run: .venv\Scripts\python.exe -m pip install pyinstaller
    exit /b 1
)

echo [1/2] Building the application...
rmdir /s /q "dist\CheckMe" >nul 2>&1
.venv\Scripts\pyinstaller.exe --noconfirm --clean CheckMe.spec
if not exist "dist\CheckMe\CheckMe.exe" (
    echo.
    echo [ERROR] Application build failed.
    exit /b 1
)
echo       Application built: dist\CheckMe\CheckMe.exe
echo.

echo [2/2] Building the installer...
del /q "dist\Setup.exe" >nul 2>&1
.venv\Scripts\pyinstaller.exe --noconfirm --clean Setup.spec
if not exist "dist\Setup.exe" (
    echo.
    echo [ERROR] Installer build failed.
    exit /b 1
)

copy /y "dist\Setup.exe" "CheckMe-Setup.exe" >nul

echo.
echo =========================================================
echo  BUILD SUCCESSFUL
echo.
echo  Installer : %~dp0CheckMe-Setup.exe
echo  Portable  : %~dp0dist\CheckMe\
echo.
echo  Give CheckMe-Setup.exe to users - it is self-contained
echo  and needs no Python on the target machine.
echo =========================================================
exit /b 0
