@echo off
rem FlatLock + Shift-LoK installer for Windows. Double-click this file.
rem Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
rem Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 install.py %*
) else (
    python install.py %*
)
if errorlevel 1 (
    echo.
    echo The installer stopped. If Python is missing, install it from
    echo https://www.python.org/downloads/windows/ and double-click this file again.
    pause
)
