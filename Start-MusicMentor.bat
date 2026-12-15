@echo off
setlocal EnableExtensions
title Music Mentor V1.3 - Local 127.0.0.1:8085
cd /d "%~dp0"

set "LOG=%~dp0music_mentor_startup.log"
echo === Music Mentor Startup %date% %time% === > "%LOG%"
echo Working dir: %~dp0 >> "%LOG%"

if not exist "%~dp0tools\mentor_web_server.py" goto :missing_files

set "VENV_PY=%~dp0.venv\Scripts\python.exe"
if not exist "%VENV_PY%" goto :need_venv

echo Checking existing .venv... >> "%LOG%"
"%VENV_PY%" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)" >> "%LOG%" 2>&1
if not errorlevel 1 goto :check_pygame

echo Existing .venv is invalid or from another PC - recreating...
echo Existing .venv failed validation - removing and recreating >> "%LOG%"
rmdir /s /q "%~dp0.venv" >> "%LOG%" 2>&1

:need_venv
echo [1/3] Setting up local Python environment...
where uv >nul 2>&1
if not errorlevel 1 goto :setup_with_uv

where py >nul 2>&1
if not errorlevel 1 goto :setup_with_py

where python >nul 2>&1
if not errorlevel 1 goto :setup_with_python

echo [ERROR] Neither uv nor Python 3.12+ was found on this PC.
echo Please install Python 3.12+ from https://www.python.org/downloads/
echo Check "Add python.exe to PATH" during installation, then run this file again.
echo [ERROR] No uv, py, or python found on PATH >> "%LOG%"
pause
exit /b 1

:setup_with_uv
echo Using uv to create .venv and install optional pygame.midi...
echo Running: uv sync --extra midi >> "%LOG%"
uv sync --extra midi >> "%LOG%" 2>&1
if not errorlevel 1 goto :check_pygame
echo [NOTE] uv sync --extra midi skipped - falling back to base .venv with native Windows WinMM MIDI...
echo Fallback: uv sync >> "%LOG%"
uv sync >> "%LOG%" 2>&1
if not errorlevel 1 goto :check_pygame
echo [NOTE] uv sync failed - trying system Python...
where py >nul 2>&1
if not errorlevel 1 goto :setup_with_py
where python >nul 2>&1
if not errorlevel 1 goto :setup_with_python
goto :uv_failed

:uv_failed
echo [ERROR] uv sync failed. Details from %LOG%:
type "%LOG%"
pause
exit /b 1

:setup_with_py
echo Using Windows Python Launcher py -3 to create .venv...
py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)" >> "%LOG%" 2>&1
if errorlevel 1 goto :py_too_old
py -3 -m venv "%~dp0.venv" >> "%LOG%" 2>&1
if errorlevel 1 goto :venv_failed
goto :install_pygame_pip

:py_too_old
echo [ERROR] Python 3.12 or newer is required.
py -3 --version
echo Please install Python 3.12+ from https://www.python.org/downloads/
echo [ERROR] py -3 version is below 3.12 >> "%LOG%"
pause
exit /b 1

:setup_with_python
echo Using python to create .venv...
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)" >> "%LOG%" 2>&1
if errorlevel 1 goto :python_too_old
python -m venv "%~dp0.venv" >> "%LOG%" 2>&1
if errorlevel 1 goto :venv_failed
goto :install_pygame_pip

:python_too_old
echo [ERROR] Python 3.12 or newer is required, or Windows Store python stub is enabled.
python --version 2>&1
echo Please install Python 3.12+ from https://www.python.org/downloads/
echo Check "Add python.exe to PATH" during installation.
echo [ERROR] python version check failed >> "%LOG%"
pause
exit /b 1

:venv_failed
echo [ERROR] Failed to create .venv. Details from %LOG%:
type "%LOG%"
pause
exit /b 1

:install_pygame_pip
echo [2/3] Installing optional pygame MIDI backend (native Windows WinMM MIDI is already built-in)...
"%VENV_PY%" -m pip install "pygame>=2.6" >> "%LOG%" 2>&1
if not errorlevel 1 goto :check_pygame
echo [NOTE] pygame was not installed - Music Mentor will use built-in Windows WinMM MIDI automatically.
echo [NOTE] pip install pygame skipped; native WinMM fallback active >> "%LOG%"

:check_pygame
if not exist "%VENV_PY%" goto :venv_failed
"%VENV_PY%" -c "import pygame.midi" >nul 2>&1
if not errorlevel 1 goto :run_server
echo [NOTE] Using built-in Windows WinMM MIDI (no extra install required).
echo [NOTE] Using native WinMM MIDI backend >> "%LOG%"

:run_server
echo.
echo [3/3] Starting Music Mentor on http://127.0.0.1:8085/ ...
echo Keep this window open while using Music Mentor. Press Ctrl+C to stop.
echo.
echo Launching mentor_web_server.py on 127.0.0.1:8085 >> "%LOG%"

start "" /b powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 2; Start-Process 'http://127.0.0.1:8085/'"
"%VENV_PY%" "%~dp0tools\mentor_web_server.py" --host 127.0.0.1 --port 8085
if errorlevel 1 goto :server_failed
endlocal
exit /b 0

:server_failed
echo.
echo [ERROR] Music Mentor server stopped with an error. Check the message above or %LOG%.
echo [ERROR] mentor_web_server.py exited with non-zero status >> "%LOG%"
pause
endlocal
exit /b 1

:missing_files
echo [ERROR] tools\mentor_web_server.py was not found!
echo Please EXTRACT ALL files from the ZIP archive before running Start-MusicMentor.bat.
echo [ERROR] Missing tools\mentor_web_server.py >> "%LOG%"
pause
endlocal
exit /b 1
