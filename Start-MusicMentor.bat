@echo off
setlocal EnableExtensions
title Music Mentor V1.3 (Local 127.0.0.1:8085)
cd /d "%~dp0"

set "LOG=%~dp0music_mentor_startup.log"
echo === Music Mentor Startup (%date% %time%) === > "%LOG%"
echo Working dir: %~dp0 >> "%LOG%"

if not exist "%~dp0tools\mentor_web_server.py" (
    echo [ERROR] tools\mentor_web_server.py not found!
    echo Please EXTRACT ALL files from the ZIP archive before running Start-MusicMentor.bat.
    echo [ERROR] Missing tools\mentor_web_server.py (probably ran inside ZIP without extracting) >> "%LOG%"
    pause
    exit /b 1
)

set "VENV_PY=%~dp0.venv\Scripts\python.exe"
if exist "%VENV_PY%" goto :check_pygame

echo [1/3] Setting up local Python environment...
where uv >nul 2>&1
if not errorlevel 1 goto :setup_with_uv

where py >nul 2>&1
if not errorlevel 1 goto :setup_with_py

where python >nul 2>&1
if not errorlevel 1 goto :setup_with_python

echo [ERROR] Neither uv nor Python 3.12+ was found on this PC!
echo Please install Python 3.12+ from https://www.python.org/downloads/
echo (Check "Add python.exe to PATH" during installation), then run this file again.
echo [ERROR] No uv/py/python found on PATH >> "%LOG%"
pause
exit /b 1

:setup_with_uv
echo Using uv to create .venv and install pygame.midi...
echo Running: uv sync --extra midi >> "%LOG%"
uv sync --extra midi >> "%LOG%" 2>&1
if errorlevel 1 (
    echo [ERROR] uv sync failed. See %LOG% for details:
    type "%LOG%"
    pause
    exit /b 1
)
goto :check_pygame

:setup_with_py
echo Using Windows Python Launcher (py -3) to create .venv...
py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)" >> "%LOG%" 2>&1
if errorlevel 1 (
    echo [ERROR] Python 3.12 or newer is required.
    py -3 --version
    echo Please install Python 3.12+ from https://www.python.org/downloads/
    pause
    exit /b 1
)
py -3 -m venv "%~dp0.venv" >> "%LOG%" 2>&1
if errorlevel 1 goto :venv_failed
goto :install_pygame_pip

:setup_with_python
echo Using python to create .venv...
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)" >> "%LOG%" 2>&1
if errorlevel 1 (
    echo [ERROR] Python 3.12 or newer is required (or Windows Store python stub is enabled).
    python --version 2>&1
    echo Please install Python 3.12+ from https://www.python.org/downloads/
    echo (Check "Add python.exe to PATH" during installation).
    pause
    exit /b 1
)
python -m venv "%~dp0.venv" >> "%LOG%" 2>&1
if errorlevel 1 goto :venv_failed
goto :install_pygame_pip

:venv_failed
echo [ERROR] Failed to create .venv. Details from %LOG%:
type "%LOG%"
pause
exit /b 1

:install_pygame_pip
echo [2/3] Installing pygame (for live USB MIDI support)...
"%VENV_PY%" -m pip install --upgrade pip >> "%LOG%" 2>&1
"%VENV_PY%" -m pip install "pygame>=2.6" >> "%LOG%" 2>&1
if errorlevel 1 (
    echo [WARNING] Could not install pygame automatically (check internet connection).
    echo Details saved in %LOG%
)

:check_pygame
if not exist "%VENV_PY%" goto :venv_failed
"%VENV_PY%" -c "import pygame.midi" >nul 2>&1
if errorlevel 1 (
    echo [NOTE] pygame.midi not installed yet; attempting install...
    "%VENV_PY%" -m pip install "pygame>=2.6" >> "%LOG%" 2>&1
)

echo.
echo [3/3] Starting Music Mentor on http://127.0.0.1:8085/ (loopback only)...
echo Keep this window open while using Music Mentor. Press Ctrl+C to stop.
echo.

start "" /b powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 2; Start-Process 'http://127.0.0.1:8085/'"
"%VENV_PY%" "%~dp0tools\mentor_web_server.py" --host 127.0.0.1 --port 8085
if errorlevel 1 (
    echo.
    echo [ERROR] Music Mentor server stopped with an error. Check the message above or %LOG%.
    pause
)
endlocal
