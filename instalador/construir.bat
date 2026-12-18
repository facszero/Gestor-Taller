@echo off
rem Doble clic: arma el instalador de GESTOR (ver construir.ps1).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0construir.ps1" %*
pause
