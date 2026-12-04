"""Canal Lab: private Windows app on loopback; Python standard library only."""
import argparse
import html
import json
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from analysis import Analyst
from core import AppError, Jobs, Store
from youtube import YouTube

ROOT = Path(__file__).resolve().parent
MAX_UPLOAD = 2 * 1024 ** 3


def probe(path):
    exe = shutil.which('ffprobe')
    if not exe:
        return {'status': 'unavailable', 'note': 'ffprobe no está instalado; no hay inspección técnica local.'}
    try:
        run = subprocess.run([exe, '-v', 'error', '-show_format', '-show_streams', '-of', 'json', str(path)],
                             capture_output=True, timeout=45, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if run.returncode:
            raise ValueError()
        data = json.loads(run.stdout)
        video = next((x for x in data.get('streams', []) if x.get('codec_type') == 'video'), {})
        if not video:
            raise ValueError()
        return {'status': 'ok', 'duration': float(data.get('format', {}).get('duration') or 0),
                'width': video.get('width'), 'height': video.get('height'), 'codec': video.get('codec_name'),
                'audio': any(x.get('codec_type') == 'audio' for x in data.get('streams', []))}
    except Exception:
        return {'status': 'error', 'note': 'No se pudo inspeccionar el archivo. Revisá que sea un video o imagen válido.'}


class Application:
    def __init__(self, data):
        self.store = Store(data)
        self.youtube = YouTube(self.store)
        self.analyst = Analyst(self.store)
        self.jobs = Jobs()
        self.csrf = secrets.token_urlsafe(32)
        self.origin = ''

    def settings(self):
        keys = self.store.secret('keys') or {}
        config = self.store.get('settings', 'main', {})
        return {**config, 'oauth_ready': bool(self.store.secret('oauth')),
                'youtube_key_ready': bool(keys.get('youtube_key')), 'gemini_ready': bool(keys.get('gemini_key')),
                'ffprobe_ready': bool(shutil.which('ffprobe'))}

    def sync(self, cid, days=90):
        if days not in (28, 90, 365):
            raise AppError('Elegí un período de 28, 90 o 365 días.')
        return self.jobs.start('sync:' + cid, 'Sincronizar canal', lambda update: self.youtube.sync(cid, days, update))


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        server_version = 'CanalLab/0.1'

        def log_message(self, fmt, *args):
            pass  # OAuth codes, file names and tokens never enter HTTP logs.

        def guard(self, write=False):
            if self.headers.get('Host') != urllib.parse.urlsplit(app.origin).netloc:
                raise AppError('Origen local no válido.')
            if write:
                if self.headers.get('Origin') not in (None, app.origin):
                    raise AppError('La operación debe iniciarse dentro de Canal Lab.')
                if not secrets.compare_digest(self.headers.get('X-App-Token', ''), app.csrf):
                    raise AppError('Sesión local vencida. Recargá la aplicación.')

        def send(self, content, status=200, mime='application/json; charset=utf-8', extras=None):
            raw = json.dumps(content, ensure_ascii=False).encode() if isinstance(content, (dict, list)) else content
            if isinstance(raw, str):
                raw = raw.encode()
            self.send_response(status)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(raw)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
            self.send_header('Content-Security-Policy', "default-src 'self'; img-src 'self' data: https://i.ytimg.com https://yt3.ggpht.com https://yt3.googleusercontent.com; media-src 'self' blob:; style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            for k, v in (extras or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(raw)

        def json_body(self):
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 2 * 1024 * 1024:
                raise AppError('El pedido JSON está vacío o es demasiado grande.')
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise AppError('Se esperaba un objeto JSON.')
            return body

        def do_GET(self):
            try:
                self.guard()
                url = urllib.parse.urlsplit(self.path)
                path, q = url.path, urllib.parse.parse_qs(url.query)
                if path == '/api/state':
                    return self.send({'token': app.csrf, 'settings': app.settings(), 'channels': app.store.all('channel'),
                                      'assets': app.store.all('asset'), 'reports': app.store.all('report'), 'jobs': app.jobs.list(), 'notices': app.store.all('notice')})
                if path == '/api/jobs':
                    return self.send(app.jobs.list())
                if path == '/api/videos':
                    cid = q.get('channel', [''])[0]
                    return self.send(sorted([x for x in app.store.all('video') if x['channel_id'] == cid], key=lambda v: v['published'], reverse=True))
                if path == '/api/export':
                    rid = q.get('report', [''])[0]
                    result = app.store.get('report', rid)
                    if not result:
                        raise AppError('Informe no encontrado.')
                    return self.send(result, extras={'Content-Disposition': 'attachment; filename="informe-canal-lab.json"'})
                if path == '/api/export-channel':
                    cid = q.get('channel', [''])[0]
                    channel = app.store.get('channel', cid)
                    if not channel:
                        raise AppError('Canal no encontrado.')
                    result = {'exported_at': time.time(), 'channel': channel,
                              'videos': [v for v in app.store.all('video') if v['channel_id'] == cid],
                              'scope': 'Metadatos y métricas guardadas. No incluye archivos audiovisuales ni credenciales.'}
                    return self.send(result, extras={'Content-Disposition': 'attachment; filename="historial-canal-lab.json"'})
                if path == '/oauth/callback':
                    try:
                        ids = app.youtube.complete(q)
                        for cid in ids:
                            app.sync(cid)
                        message = 'Canal conectado. La sincronización del catálogo ya comenzó.'
                    except AppError as exc:
                        message = str(exc)
                    return self.send('<!doctype html><html lang="es"><meta charset="utf-8"><link rel="stylesheet" href="/style.css"><title>Conexión · Canal Lab</title><main class="callback"><h1>' + html.escape(message) + '</h1><a class="button" href="/">Volver a Canal Lab</a></main></html>', mime='text/html; charset=utf-8')
                if path.startswith('/media/'):
                    return self.serve_media(path.split('/')[-1])
                files = {'/': 'index.html', '/app.js': 'app.js', '/style.css': 'style.css'}
                if path not in files:
                    return self.send({'error': 'No encontrado'}, 404)
                file = ROOT / 'static' / files[path]
                return self.send(file.read_bytes(), mime={'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8'}[file.suffix])
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception as exc:
                self.send({'error': str(exc) if isinstance(exc, AppError) else 'No se pudo leer el recurso.'}, 400)

        def serve_media(self, aid):
            asset = app.store.get('asset', aid)
            if not asset:
                raise AppError('Archivo no encontrado.')
            file = app.store.root / 'uploads' / asset['stored_name']
            size = file.stat().st_size
            start, end, status = 0, size - 1, 200
            rng = self.headers.get('Range')
            if rng:
                match = re.fullmatch(r'bytes=(\d+)-(\d*)', rng)
                if not match:
                    return self.send({'error': 'Rango no admitido'}, 416, extras={'Content-Range': f'bytes */{size}'})
                start = int(match[1])
                end = min(int(match[2]) if match[2] else end, end)
                if start > end:
                    return self.send({'error': 'Rango fuera del archivo'}, 416, extras={'Content-Range': f'bytes */{size}'})
                status = 206
            self.send_response(status)
            self.send_header('Content-Type', asset['mime'])
            self.send_header('Content-Length', str(end - start + 1))
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
            self.send_header('X-Content-Type-Options', 'nosniff')
            if status == 206:
                self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
            self.end_headers()
            with file.open('rb') as stream:
                stream.seek(start)
                remaining = end - start + 1
                while remaining > 0:
                    chunk = stream.read(min(1024 * 1024, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)

        def do_POST(self):
            try:
                self.guard(True)
                path = urllib.parse.urlsplit(self.path).path
                if path == '/api/upload':
                    return self.upload()
                body = self.json_body()
                if path == '/api/settings':
                    if body.get('oauth_json'):
                        app.youtube.configure(body['oauth_json'])
                    keys = app.store.secret('keys') or {}
                    for key in ['youtube_key', 'gemini_key']:
                        if body.get(key):
                            keys[key] = str(body[key]).strip()
                    app.store.secret('keys', keys)
                    config = app.store.get('settings', 'main', {})
                    if 'model' in body:
                        config['model'] = str(body['model'])
                    app.store.put('settings', 'main', config)
                    return self.send(app.settings())
                if path == '/api/models':
                    return self.send(app.analyst.models())
                if path == '/api/connect':
                    return self.send({'url': app.youtube.authorize_url(app.origin)})
                if path == '/api/public':
                    c = app.youtube.add_public(str(body.get('locator', '')))
                    return self.send({'channel': c, 'job_id': app.sync(c['id'])})
                if path == '/api/sync':
                    return self.send({'job_id': app.sync(body.get('channel_id'), int(body.get('days', 90)))})
                if path == '/api/disconnect':
                    cid = body.get('channel_id')
                    if any(j['status'] == 'running' for j in app.jobs.list()):
                        raise AppError('Esperá a que finalicen las tareas antes de desconectar.')
                    channel = app.store.get('channel', cid)
                    if not channel:
                        raise AppError('Canal no encontrado.')
                    app.store.drop_secret('token:' + cid)
                    channel['mode'] = 'disconnected'
                    app.store.put('channel', cid, channel)
                    return self.send({'ok': True})
                if path == '/api/retention':
                    vid = body.get('video_id')
                    return self.send({'job_id': app.jobs.start('retention:' + str(vid), 'Consultar retención', lambda update: app.youtube.retention(vid))})
                if path == '/api/analyze':
                    if body.get('consent') is not True:
                        raise AppError('Confirmá en la aplicación el envío del material a Gemini.')
                    if any(j['status'] == 'running' and j['key'].startswith('analysis:') for j in app.jobs.list()):
                        raise AppError('Ya hay un análisis de IA en curso. Esperá a que finalice.')
                    app.analyst.credentials()
                    return self.send({'job_id': app.jobs.start('analysis:' + str(body.get('id')), 'Analizar con Gemini', lambda update: app.analyst.analyze(body, update))})
                if path == '/api/cancel':
                    app.jobs.cancel(body.get('job_id'))
                    return self.send({'ok': True})
                return self.send({'error': 'Ruta no encontrada'}, 404)
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception as exc:
                self.send({'error': str(exc) if isinstance(exc, AppError) else 'No se pudo completar el pedido. Revisá los campos.'}, 400)

        def upload(self):
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= MAX_UPLOAD:
                raise AppError('Elegí un archivo de hasta 2 GB para esta primera versión.')
            name = urllib.parse.unquote(self.headers.get('X-File-Name', 'video.mp4')).replace('\\', '/').split('/')[-1][:200]
            ext = Path(name).suffix.lower()
            types = {'.mp4': 'video/mp4', '.mov': 'video/quicktime', '.webm': 'video/webm', '.mkv': 'video/x-matroska',
                     '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp'}
            if ext not in types:
                raise AppError('Formatos admitidos: MP4, MOV, WEBM, MKV, JPG, PNG o WEBP.')
            if types[ext].startswith('image/') and size > 20 * 1024 ** 2:
                raise AppError('La miniatura debe pesar menos de 20 MB.')
            if shutil.disk_usage(app.store.root).free < size + 200 * 1024 ** 2:
                raise AppError('No hay suficiente espacio libre para guardar el archivo.')
            aid = secrets.token_hex(12)
            saved = app.store.root / 'uploads' / (aid + ext)
            try:
                with saved.open('xb') as out:
                    remaining = size
                    while remaining:
                        chunk = self.rfile.read(min(1024 * 1024, remaining))
                        if not chunk:
                            raise AppError('La carga se interrumpió. Volvé a seleccionar el archivo.')
                        out.write(chunk)
                        remaining -= len(chunk)
                metadata = probe(saved)
                if metadata['status'] == 'error':
                    raise AppError(metadata['note'])
                asset = {'id': aid, 'name': name, 'stored_name': saved.name, 'mime': types[ext],
                         'size': size, 'created': time.time(), 'probe': metadata}
                app.store.put('asset', aid, asset)
            except Exception:
                saved.unlink(missing_ok=True)
                raise
            self.send(asset)
    return Handler


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--data-dir', default=str(ROOT / 'data'))
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args()
    app = Application(args.data_dir)
    try:
        server = ThreadingHTTPServer(('127.0.0.1', args.port), make_handler(app))
    except OSError:
        print('El puerto está ocupado. Cerrá la otra instancia o iniciá con --port 8766.')
        return
    app.origin = 'http://127.0.0.1:' + str(server.server_port)
    print('Canal Lab: ' + app.origin, flush=True)
    print('Solo accesible desde esta computadora. Cerrá con Ctrl+C.', flush=True)
    if not args.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(app.origin)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
