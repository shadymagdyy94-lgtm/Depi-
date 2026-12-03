@echo off
REM Phase 9 - Power BI on this PC: export the tested Gold to Parquet, write the PBIP (model + report), open it.
REM Then in Power BI Desktop: Refresh (Home > Refresh). Needs Power BI Desktop (free, Microsoft Store).
cd /d "%~dp0.."
".venv\Scripts\python.exe" powerbi\export_gold.py || exit /b 1
".venv\Scripts\python.exe" powerbi\build_model.py || exit /b 1
".venv\Scripts\python.exe" powerbi\build_report.py || exit /b 1
if /i "%1"=="nobrowse" goto :eof
start "" "%~dp0FinTech360.pbip"
