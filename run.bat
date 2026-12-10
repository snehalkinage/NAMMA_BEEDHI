@echo off
setlocal
set "PY_EXE="

if exist "%LOCALAPPDATA%\Programs\Python\Python314\python.exe" (
    set "PY_EXE=%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
) else (
    where python >nul 2>nul
    if %errorlevel%==0 (
        python -c "import sys" >nul 2>nul && set "PY_EXE=python"
    )
)

if "%PY_EXE%"=="" (
    where py >nul 2>nul
    if %errorlevel%==0 set "PY_EXE=py -3"
)

if "%PY_EXE%"=="" (
    echo Python 3 not found. Please install Python 3.10+ from python.org.
    pause
    exit /b 1
)

echo Starting Namma Beedhi using %PY_EXE% ...
"%PY_EXE%" "%~dp0backend\app.py"
