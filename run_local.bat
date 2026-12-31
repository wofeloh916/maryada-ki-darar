@echo off
setlocal EnableExtensions
cd /d "%~dp0"
echo Starting Maryada Ki Darar at http://127.0.0.1:4321 ...
start "" "http://127.0.0.1:4321"
npm run preview
