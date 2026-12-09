@echo off
REM ============================================================================================
REM  FinTech Customer 360 - one-click setup on a NEW computer (Windows 10/11).
REM  1. Download the project:  https://github.com/shadymagdyy94-lgtm/Depi-  (Code -> Download ZIP, unzip)
REM     or: git clone https://github.com/shadymagdyy94-lgtm/Depi-.git
REM  2. Put the snowflake.env you received privately in this folder (or answer the questions in step 3).
REM  3. Double-click this file. It takes about 10-15 minutes the first time (internet needed).
REM  It: checks Python 3.14 (installs it with winget if missing), creates .venv, installs the packages,
REM  extracts the project data from Snowflake (FINTECH_DB, the source system since 2026-12-08),
REM  builds Bronze -> Silver -> Gold with all tests,
REM  creates the dashboard users and installs the desktop icon "FinTech Customer 360".
REM  Safe to run again: finished steps are skipped or redone without losing anything.
REM  Every step is written to setup_new_pc.log in this folder.
REM ============================================================================================
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set LOG=%~dp0setup_new_pc.log
echo ==== %date% %time% > "%LOG%"
set ROOT=%~dp0
set VPY=%ROOT%.venv\Scripts\python.exe

echo [1/8] Python 3.14
set PY=
py -3.14 -c "import sys" >nul 2>&1 && set PY=py -3.14
if not defined PY (
  python -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 14) else 1)" >nul 2>&1 && set PY=python
)
if not defined PY (
  echo     Python 3.14 not found - installing it with winget ...
  winget install -e --id Python.Python.3.14 --scope user --accept-package-agreements --accept-source-agreements >> "%LOG%" 2>&1
  py -3.14 -c "import sys" >nul 2>&1 && set PY=py -3.14
)
if not defined PY (
  echo     Could not install Python 3.14. Install it from https://www.python.org/downloads/ ^(tick "Add to PATH"^), then run this file again.
  goto :fail
)
echo     using %PY% >> "%LOG%"

echo [2/8] Virtual environment + packages (5-10 min)
if not exist "%VPY%" (
  %PY% -m venv .venv >> "%LOG%" 2>&1 || goto :fail
)
"%VPY%" -m pip install --upgrade pip >> "%LOG%" 2>&1
"%VPY%" -m pip install -r requirements.txt >> "%LOG%" 2>&1 || goto :fail

echo [3/8] Snowflake connection (snowflake.env, git-ignored)
if not exist "snowflake.env" (
  if defined SETUP_TEST ( echo     snowflake.env missing >> "%LOG%" & goto :fail )
  echo     snowflake.env not found - type the connection details you received ^(password is hidden^):
  "%VPY%" bronze\snowflake_sync.py --setup || goto :fail
)

echo [4/8] PII salt (random, stays on this PC)
if not exist "dbt\local_env.bat" (
  "%VPY%" bronze\set_pii_salt.py --rotate >> "%LOG%" 2>&1 || goto :fail
) else (
  "%VPY%" bronze\set_pii_salt.py >> "%LOG%" 2>&1 || goto :fail
)

echo [5/8] Snowflake extract -^> Bronze
set ASOF=
"%VPY%" bronze\snowflake_extract.py --print-as-of > "%TEMP%\fintech_asof.txt" 2>> "%LOG%" || goto :fail
for /f "usebackq delims=" %%d in ("%TEMP%\fintech_asof.txt") do set ASOF=%%d
if not defined ASOF goto :fail
echo     as of %ASOF% >> "%LOG%"
"%VPY%" bronze\ingest_bronze.py --extract-date %ASOF% --source-dir "landing\%ASOF%" >> "%LOG%" 2>&1 || goto :fail

echo [6/8] dbt: Silver + Gold with all tests (3-5 min)
pushd dbt
"%ROOT%.venv\Scripts\dbt.exe" deps --profiles-dir . >> "%LOG%" 2>&1 || (popd & goto :fail)
"%ROOT%.venv\Scripts\dbt.exe" build --profiles-dir . >> "%LOG%" 2>&1 || (popd & goto :fail)
"%ROOT%.venv\Scripts\dbt.exe" test --select marts tag:gold --profiles-dir . >> "%LOG%" 2>&1 || (popd & goto :fail)
popd

echo [7/8] Dashboard users
"%VPY%" dashboard\manage_users.py init >> "%LOG%" 2>&1 || goto :fail

echo [8/8] Desktop icon
call desktop_app\build.bat >> "%LOG%" 2>&1 || goto :fail
if defined SETUP_TEST (
  echo     SETUP_TEST: installer built, not installed >> "%LOG%"
  goto :done
)
"%ROOT%desktop_app\dist\FinTech360_Setup.exe" --project "%ROOT:~0,-1%" --quiet >> "%LOG%" 2>&1 || goto :fail

:done
echo.
echo ============================================================
echo  Done. Open "FinTech Customer 360" from the desktop.
echo  First sign-in: the user names and one-time passwords are in
echo  dashboard\config\initial_credentials.txt  (change at first login)
echo ============================================================
echo OK >> "%LOG%"
if not defined SETUP_TEST pause
exit /b 0

:fail
echo FAILED >> "%LOG%"
echo.
echo  FAILED - the last lines of setup_new_pc.log:
powershell -NoProfile -Command "Get-Content -Tail 25 '%LOG%'"
echo.
echo  Send setup_new_pc.log to the project owner.
if not defined SETUP_TEST pause
exit /b 1
