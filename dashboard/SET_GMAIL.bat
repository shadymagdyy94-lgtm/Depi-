@echo off
cd /d "%~dp0.."
".venv\Scripts\python.exe" dashboard\set_gmail.py
pause
