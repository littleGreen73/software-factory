@echo off
powershell -NoProfile -File "%~dp0engine\scripts\open-dashboard.ps1"
if errorlevel 1 pause
