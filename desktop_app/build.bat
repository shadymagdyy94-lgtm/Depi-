@echo off
REM Builds desktop_app\dist\FinTech360_Setup.exe (installer) from launcher.py + installer.py with PyInstaller.
cd /d "%~dp0"
set PY=..\.venv\Scripts\python.exe
%PY% make_icon.py || goto :fail
%PY% -m PyInstaller --noconfirm --onefile --noconsole --name FinTech360 --icon "%~dp0fintech360.ico" --distpath dist --workpath build --specpath build launcher.py || goto :fail
%PY% -m PyInstaller --noconfirm --onefile --noconsole --name FinTech360_Setup --icon "%~dp0fintech360.ico" --distpath dist --workpath build --specpath build ^
  --add-data "%~dp0dist\FinTech360.exe;." --add-data "%~dp0fintech360.ico;." installer.py || goto :fail
echo.
echo Built: %~dp0dist\FinTech360_Setup.exe
exit /b 0
:fail
echo BUILD FAILED
exit /b 1
