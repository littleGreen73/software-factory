@echo off
rem Arranca el dashboard de la Software Factory en http://127.0.0.1:5680 y lo abre en el navegador.
rem Si ya estaba en marcha, solo abre la pagina.
netstat -ano | findstr /C:"127.0.0.1:5680" | findstr LISTENING >nul
if errorlevel 1 (
  start "Factory dashboard" /min node "%~dp0engine\dashboard\server.js"
  timeout /t 2 /nobreak >nul
)
start "" "http://127.0.0.1:5680"
