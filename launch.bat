@echo off
setlocal enabledelayedexpansion

:: ============================================================
::  SovereignAI Edge Launcher for Windows
::  - Requires CPython 3.10+ (PyPy is NOT supported)
::  - Uses uv if available, otherwise falls back to pip + venv
::  - Starts the backend and (if Node.js is installed) the frontend
:: ============================================================

title SovereignAI Edge

echo.
echo ╔═══════════════════════════════════════╗
echo ║       SovereignAI Edge v1.0.0         ║
echo ║   Portable Offline AI Platform        ║
echo ╚═══════════════════════════════════════╝
echo.

:: ---------- Script directory ----------
set "SCRIPT_DIR=%~dp0"
cd /d "%SCRIPT_DIR%"

:: ---------- Check Python (must be CPython 3.10+) ----------
where python >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python is required but not installed.
    echo         Install CPython 3.10+ from https://www.python.org/downloads/
    echo         and make sure "python" is on your PATH.
    pause
    exit /b 1
)

python -c "import sys, platform; sys.exit(0 if platform.python_implementation() == 'CPython' and sys.version_info >= (3, 10) else 1)" >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] CPython 3.10 or newer is required. PyPy is not supported.
    echo         Found:
    python -c "import platform; print('        ', platform.python_implementation(), platform.python_version())"
    echo         Install CPython 3.10+ from https://www.python.org/downloads/
    pause
    exit /b 1
)

for /f "tokens=*" %%i in ('python -c "import platform; print(platform.python_implementation() + ' ' + platform.python_version())"') do set "PYTHON_INFO=%%i"
echo [OK] %PYTHON_INFO% found

:: ---------- Detect uv (optional, faster) ----------
set "HAS_UV=0"
where uv >nul 2>&1
if %errorlevel% equ 0 set "HAS_UV=1"
if "%HAS_UV%"=="1" (
    echo [OK] uv detected - using uv for environment setup
) else (
    echo [INFO] uv not found - using pip + venv ^(install uv for faster setup: https://docs.astral.sh/uv/^)
)

:: ---------- Create virtual environment ----------
set "VENV_DIR=%SCRIPT_DIR%.venv"
set "REQ_FILE=%SCRIPT_DIR%backend\requirements.txt"
set "REQ_STAMP=%VENV_DIR%\requirements.installed.txt"

if not exist "%VENV_DIR%\Scripts\activate.bat" (
    echo [INFO] Creating virtual environment with CPython...
    if "%HAS_UV%"=="1" (
        uv venv --python 3.10 "%VENV_DIR%"
        if !errorlevel! neq 0 (
            echo [WARN] uv could not create the venv, falling back to python -m venv
            python -m venv "%VENV_DIR%"
        )
    ) else (
        python -m venv "%VENV_DIR%"
    )
    if not exist "%VENV_DIR%\Scripts\activate.bat" (
        echo [ERROR] Failed to create the virtual environment.
        pause
        exit /b 1
    )
)

:: ---------- Activate virtual environment ----------
call "%VENV_DIR%\Scripts\activate.bat"

:: ---------- Install dependencies (only when requirements.txt changed) ----------
set "NEED_INSTALL=1"
if exist "%REQ_STAMP%" (
    fc /b "%REQ_FILE%" "%REQ_STAMP%" >nul 2>&1
    if !errorlevel! equ 0 set "NEED_INSTALL=0"
)

if "%NEED_INSTALL%"=="1" (
    echo [INFO] Installing backend dependencies...
    if "%HAS_UV%"=="1" (
        uv pip install -r "%REQ_FILE%"
    ) else (
        python -m pip install --upgrade pip
        pip install -r "%REQ_FILE%"
    )
    if !errorlevel! neq 0 (
        echo [ERROR] Dependency installation failed. See the output above.
        pause
        exit /b 1
    )
    copy /y "%REQ_FILE%" "%REQ_STAMP%" >nul
)
echo [OK] Backend dependencies ready

:: ---------- Create runtime directories (all storage lives in workspace\) ----------
for %%d in (sessions documents logs plugins models database) do (
    if not exist "%SCRIPT_DIR%workspace\%%d" mkdir "%SCRIPT_DIR%workspace\%%d"
)

:: ---------- Resolve host:port from the settings DB ----------
set "API_ADDR=127.0.0.1:8000"
for /f "usebackq tokens=*" %%i in (`python -c "import sys; sys.path.insert(0, 'backend'); from main import get_server_config; h, p = get_server_config(); h = '127.0.0.1' if h == '0.0.0.0' else h; print(f'{h}:{p}')" 2^>nul`) do set "API_ADDR=%%i"
for /f "tokens=2 delims=:" %%p in ("!API_ADDR!") do set "API_PORT=%%p"
echo [OK] API will listen on !API_ADDR!

:: ---------- Handle a port that is already in use ----------
set "PORT_PID="
for /f "tokens=5" %%a in ('netstat -ano ^| findstr /R /C:":!API_PORT! .*LISTENING"') do set "PORT_PID=%%a"
if defined PORT_PID (
    echo [WARN] Port !API_PORT! is already in use by process !PORT_PID!
    choice /c YN /m "Stop that process and continue"
    if !errorlevel! equ 1 (
        taskkill /F /PID !PORT_PID! >nul 2>&1
        timeout /t 2 >nul
    ) else (
        echo [INFO] Aborting. Free the port or change security.api_port in the settings.
        pause
        exit /b 1
    )
)

:: ---------- Start backend ----------
echo [INFO] Starting backend server...
cd /d "%SCRIPT_DIR%backend"
start "SovereignAI Backend" /b python main.py
cd /d "%SCRIPT_DIR%"

:: ---------- Wait for backend (max ~90s) ----------
echo [INFO] Waiting for backend...
set /a WAIT_COUNT=0
:wait_loop
timeout /t 1 >nul
curl -s "http://!API_ADDR!/health" >nul 2>&1
if %errorlevel% equ 0 goto backend_ready
set /a WAIT_COUNT+=1
if !WAIT_COUNT! geq 90 (
    echo [ERROR] Backend did not become ready within 90 seconds.
    echo         Check workspace\logs for details.
    pause
    exit /b 1
)
goto wait_loop

:backend_ready
echo [OK] Backend is ready

:: ---------- Start frontend (optional, needs Node.js 20.9+) ----------
set "FRONTEND_URL="
where node >nul 2>&1
if %errorlevel% equ 0 (
    if exist "%SCRIPT_DIR%frontend\package.json" (
        if not exist "%SCRIPT_DIR%frontend\node_modules" (
            echo [INFO] Installing frontend dependencies...
            pushd "%SCRIPT_DIR%frontend"
            call npm ci
            popd
        )
        echo [INFO] Starting frontend dev server...
        start "SovereignAI Frontend" cmd /k "cd /d "%SCRIPT_DIR%frontend" && npm run dev"
        set "FRONTEND_URL=http://localhost:3000"
    )
) else (
    echo [INFO] Node.js not found - skipping frontend ^(install Node 20.9+ to enable the Web UI^)
)

:: ---------- Summary ----------
echo.
echo ═══════════════════════════════════════
echo   SovereignAI Edge is running!
echo.
echo   API:  http://!API_ADDR!
echo   Docs: http://!API_ADDR!/docs
if defined FRONTEND_URL echo   Web:  !FRONTEND_URL!
echo.
echo   CLI:  sovereign --help   ^(or: cd backend\app ^&^& python -m cli.main --help^)
echo.
echo ═══════════════════════════════════════
echo.

:: ---------- Open browser ----------
if defined FRONTEND_URL (
    timeout /t 5 >nul
    start "" "!FRONTEND_URL!"
) else (
    start "" "http://!API_ADDR!/docs"
)

echo Press Ctrl+C to stop the backend.
echo.

:: ---------- Keep window open ----------
:loop
timeout /t 60 >nul
goto loop
