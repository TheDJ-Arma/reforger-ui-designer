@echo off
REM Builds dist\ReforgerUIDesigner.exe (a single file that runs without Python installed).
REM Needs Python 3 from python.org on the PC that builds it. Double-click this file to run it.
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (set PY=py) else (set PY=python)

echo Installing PyInstaller and Pillow...
%PY% -m pip install --upgrade pyinstaller pillow
if errorlevel 1 goto :fail

echo Building...
%PY% -m PyInstaller --onefile --windowed --clean --name ReforgerUIDesigner reforger_ui_designer.py
if errorlevel 1 goto :fail

echo.
echo Done: dist\ReforgerUIDesigner.exe
pause
exit /b 0

:fail
echo.
echo Build failed. Is Python 3 installed from python.org (with "Add python.exe to PATH" ticked)?
pause
exit /b 1
