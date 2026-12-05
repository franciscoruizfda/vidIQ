@echo off
rem Doble clic en Windows para abrir Lupa. La primera vez instala yt-dlp y Pillow.
setlocal
cd /d "%~dp0"
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo No se encontro Python. Instalalo desde https://www.python.org/downloads/
  echo y marca la opcion "Add python.exe to PATH" durante la instalacion.
  pause
  exit /b 1
)
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" || (
  echo Lupa necesita Python 3.9 o posterior.
  pause
  exit /b 1
)
rem Todo en un bloque: cmd lo lee completo antes de que la actualizacion cambie este archivo.
(
  %PY% update.py
  %PY% -c "import yt_dlp, PIL" 2>nul || %PY% -m pip install --user --upgrade yt-dlp pillow
  %PY% server.py %*
  if errorlevel 1 pause
  exit /b
)
