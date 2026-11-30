@echo off
REM FinTech Customer 360 dashboard - opens http://localhost:8501 (local only)
cd /d "%~dp0"
start "" http://localhost:8501
"..\.venv\Scripts\streamlit.exe" run app.py
