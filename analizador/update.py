"""Busca actualizaciones de Lupa en GitHub cada vez que se abre.

Solo actúa si la carpeta es una copia de git sin cambios locales en archivos versionados,
y únicamente avanza (git pull --ff-only): nunca borra ni sobrescribe trabajo propio.
Tus datos (analizador/data/) no están en git y no se tocan. Sin internet, abre la versión actual.
Para desactivarlo, definí la variable de entorno LUPA_NO_UPDATE=1.
"""
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def git(*args, timeout=20):
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0')
    return subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True, timeout=timeout, env=env)


def main():
    if os.environ.get('LUPA_NO_UPDATE'):
        return
    try:
        if git('rev-parse', '--is-inside-work-tree').returncode:
            return
        if git('status', '--porcelain', '--untracked-files=no').stdout.strip():
            print('Lupa: hay cambios locales en la carpeta; no se actualiza para no pisarlos.')
            return
        before = git('rev-parse', 'HEAD').stdout.strip()
        print('Lupa: buscando actualizaciones…')
        if git('pull', '--ff-only', '--quiet', timeout=90).returncode:
            print('Lupa: no se pudo actualizar (¿sin internet?). Se abre la versión que ya tenés.')
            return
        after = git('rev-parse', 'HEAD').stdout.strip()
        if before != after:
            print('Lupa se actualizó: ' + git('log', '-1', '--format=%s').stdout.strip())
        else:
            print('Lupa: ya tenés la última versión.')
    except (OSError, subprocess.SubprocessError):
        print('Lupa: no se pudo buscar actualizaciones. Se abre la versión que ya tenés.')


if __name__ == '__main__':
    main()
