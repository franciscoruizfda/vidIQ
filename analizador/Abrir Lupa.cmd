@echo off
rem Doble clic en Windows para abrir Lupa. La primera vez instala yt-dlp y Pillow.
cd /d "%~dp0"
py -3 -c "import yt_dlp, PIL" 2>nul || py -3 -m pip install --user --upgrade yt-dlp pillow
py -3 server.py %*
if errorlevel 1 pause
