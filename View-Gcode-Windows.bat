@echo off
rem LoK Walls G-code viewer for Windows. Double-click, or drop a .gcode file on this file.
rem Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
rem Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 view.py %*
) else (
    python view.py %*
)
if errorlevel 1 (
    echo.
    echo The viewer stopped. If Python is missing, install it from
    echo https://www.python.org/downloads/windows/ and try again.
    pause
)
