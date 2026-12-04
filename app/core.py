"""Local storage, Windows-protected credentials and explicit background jobs."""
import base64
import ctypes
import contextlib
import json
import os
import secrets
import sqlite3
import threading
import time
from pathlib import Path


class AppError(Exception):
    pass


def protect(value, decrypt=False):
    if os.name != 'nt':
        raise AppError('Esta versión protege las credenciales con Windows. Ejecutala en Windows.')
    from ctypes import wintypes
    class Blob(ctypes.Structure):
        _fields_ = [('length', wintypes.DWORD), ('data', ctypes.POINTER(ctypes.c_byte))]
    raw = base64.b64decode(value) if decrypt else value.encode('utf-8')
    buf = ctypes.create_string_buffer(raw)
    source = Blob(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)))
    result = Blob()
    crypt = ctypes.WinDLL('crypt32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    if decrypt:
        ok = crypt.CryptUnprotectData(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result))
    else:
        ok = crypt.CryptProtectData(ctypes.byref(source), 'Canal Lab', None, None, None, 1, ctypes.byref(result))
    if not ok:
        raise AppError('Windows no pudo abrir o proteger las credenciales de esta cuenta.')
    try:
        data = ctypes.string_at(result.data, result.length)
        return data.decode('utf-8') if decrypt else base64.b64encode(data).decode('ascii')
    finally:
        kernel.LocalFree(ctypes.cast(result.data, ctypes.c_void_p))


class Store:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / 'uploads').mkdir(exist_ok=True)
        self.path = self.root / 'library.sqlite3'
        self.lock = threading.RLock()
        with self.connect() as db:
            db.executescript('''
              PRAGMA journal_mode=WAL;
              CREATE TABLE IF NOT EXISTS records(kind TEXT, id TEXT, data TEXT,
                PRIMARY KEY(kind,id));
              CREATE TABLE IF NOT EXISTS secrets(id TEXT PRIMARY KEY, value TEXT);
            ''')

    @contextlib.contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        try:
            with db:
                yield db
        finally:
            db.close()

    def put(self, kind, key, value):
        with self.connect() as db:
            db.execute('INSERT OR REPLACE INTO records VALUES (?,?,?)', (kind, key, json.dumps(value, ensure_ascii=False)))

    def get(self, kind, key, default=None):
        with self.connect() as db:
            row = db.execute('SELECT data FROM records WHERE kind=? AND id=?', (kind, key)).fetchone()
        return json.loads(row[0]) if row else default

    def all(self, kind):
        with self.connect() as db:
            rows = db.execute('SELECT data FROM records WHERE kind=? ORDER BY rowid DESC', (kind,)).fetchall()
        return [json.loads(row[0]) for row in rows]

    def delete(self, kind, key):
        with self.connect() as db:
            db.execute('DELETE FROM records WHERE kind=? AND id=?', (kind, key))

    def secret(self, key, value=None):
        with self.lock, self.connect() as db:
            if value is not None:
                db.execute('INSERT OR REPLACE INTO secrets VALUES (?,?)', (key, protect(json.dumps(value))))
                return None
            row = db.execute('SELECT value FROM secrets WHERE id=?', (key,)).fetchone()
        return json.loads(protect(row[0], True)) if row else None

    def drop_secret(self, key):
        with self.lock, self.connect() as db:
            db.execute('DELETE FROM secrets WHERE id=?', (key,))


class Jobs:
    def __init__(self):
        self.items = {}
        self.lock = threading.RLock()

    def start(self, key, label, fn):
        with self.lock:
            for item in self.items.values():
                if item['key'] == key and item['status'] == 'running':
                    return item['id']
            jid = secrets.token_hex(8)
            self.items[jid] = dict(id=jid, key=key, label=label, status='running', message='Preparando…',
                                   created=time.time(), progress=0, total=0, cancel=False)
        def update(message, progress=0, total=0):
            with self.lock:
                if self.items[jid]['cancel']:
                    raise AppError('Tarea detenida. Los resultados ya guardados se conservan.')
                self.items[jid].update(message=message, progress=progress, total=total)
        def work():
            try:
                result = fn(update)
                with self.lock:
                    self.items[jid].update(status='done', message='Completado', result=result)
            except Exception as exc:
                # Never expose raw network exceptions, URLs or credential-bearing requests.
                msg = str(exc) if isinstance(exc, AppError) else 'Error interno. Revisá la configuración y volvé a intentar.'
                with self.lock:
                    self.items[jid].update(status='cancelled' if self.items[jid]['cancel'] else 'error', message=msg)
        threading.Thread(target=work, daemon=True).start()
        return jid

    def list(self):
        with self.lock:
            return [dict(x) for x in list(self.items.values())[-20:]][::-1]

    def cancel(self, jid):
        with self.lock:
            if jid not in self.items:
                raise AppError('La tarea ya no existe.')
            self.items[jid]['cancel'] = True


def report_rows(report):
    names = [x['name'] for x in report.get('columnHeaders', [])]
    return [dict(zip(names, row)) for row in report.get('rows', [])]


def duration_seconds(value):
    import re
    m = re.fullmatch(r'P(?:(\d+)D)?T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?', value or '')
    if not m:
        return None
    return sum(float(v or 0) * scale for v, scale in zip(m.groups(), [86400, 3600, 60, 1]))


def nearest_retention(rows, seconds, duration):
    if not duration or seconds > duration or not rows:
        return None
    point = min(rows, key=lambda r: abs(float(r['elapsedVideoTimeRatio']) * duration - seconds))
    return {'seconds': float(point['elapsedVideoTimeRatio']) * duration,
            'percent': float(point['audienceWatchRatio']) * 100}
