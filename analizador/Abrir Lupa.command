#!/bin/bash
# Doble clic en macOS para abrir Lupa. La primera vez instala yt-dlp y Pillow para tu usuario.
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  echo "Falta Python 3. Instalalo desde https://www.python.org/downloads/ y volvé a abrir este archivo."
  read -r -p "Enter para cerrar"; exit 1
fi
# Todo en un bloque: bash lo lee completo antes de que la actualización cambie este archivo.
{
  python3 update.py
  python3 -c "import yt_dlp, PIL" 2>/dev/null || python3 -m pip install --user --upgrade yt-dlp pillow
  python3 server.py "$@"
  exit
}
