@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "LOCAL_AUDIO=1"
echo Starting Maryada Ki Darar (LOCAL AUDIO) at http://127.0.0.1:4321/maryada-ki-darar/ ...
start "" "http://127.0.0.1:4321/maryada-ki-darar/"
npm run dev
