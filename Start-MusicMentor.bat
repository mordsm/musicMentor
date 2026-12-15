@echo off
setlocal
title Music Mentor V1.3 (Local 127.0.0.1:8085)
cd /d "%~dp0"

set "VENV_PY=%~dp0.venv\Scripts\python.exe"

if not exist "%VENV_PY%" (
    echo [Music Mentor] Setting up local Python environment with pygame.midi...
    where uv >nul 2>&1
    if %errorlevel%==0 (
        uv sync --extra midi
    ) else (
        where py >nul 2>&1
        if %errorlevel%==0 (
            py -3 -m venv "%~dp0.venv"
        ) else (
            python -m venv "%~dp0.venv"
        )
        "%VENV_PY%" -m pip install --upgrade pip
        "%VENV_PY%" -m pip install "pygame>=2.6"
    )
)

if not exist "%VENV_PY%" (
    echo [ERROR] Could not create .venv. Please install Python 3.12+ or uv and try again.
    pause
    exit /b 1
)

echo.
echo Starting Music Mentor on http://127.0.0.1:8085/ (loopback only)...
echo Press Ctrl+C in this window to stop the server.
echo.

start "" cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:8085/"
"%VENV_PY%" "%~dp0tools\mentor_web_server.py" --host 127.0.0.1 --port 8085
endlocal
