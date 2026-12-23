@echo off
rem LoK Walls EpoxyLoK tubes window for Windows. Double-click, or drop a model .stl on this file.
rem Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
rem Licensed under the PolyForm Noncommercial License 1.0.0. No warranty.
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 epoxy.py %*
) else (
    python epoxy.py %*
)
if errorlevel 1 (
    echo.
    echo EpoxyLoK stopped. If Python is missing, install it from
    echo https://www.python.org/downloads/windows/ and try again.
    pause
)
