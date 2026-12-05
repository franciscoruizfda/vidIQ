"""Lupa: app local para analizar videos públicos de YouTube.

Servidor en 127.0.0.1 con la biblioteca estándar de Python. Usa los scripts de la
skill (skill/youtube-video-strategist/scripts) para obtener datos y analizarlos, y
sirve una interfaz web. Funciona en macOS, Windows y Linux.

  python3 server.py [--port 8770] [--no-browser]
"""
import argparse
import base64
import binascii
import datetime as dt
import json
import mimetypes
import os
import re
import secrets
import shutil
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import google_auth

ROOT = Path(__file__).resolve().parent
SCRIPTS = ROOT.parent / 'skill' / 'youtube-video-strategist' / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import analyze_thumbnail  # noqa: E402
import analyze_video  # noqa: E402
import compare_variants  # noqa: E402
import keyword_suggestions  # noqa: E402
import manual_input  # noqa: E402
import run_all  # noqa: E402
import ytlib  # noqa: E402

FILES = {'thumbnail.jpg', 'thumb_mobile.png', 'thumb_small.png', 'thumb_gray.png', 'comparison_grid.png',
         'report.md', 'analysis.json', 'transcript.json', 'video.json', 'channel.json', 'competitors.json'}
RID = re.compile(r'^[\w-]{11}-\d{8}-\d{6}$')


class AppError(Exception):
    pass


class Lupa:
    def __init__(self, data):
        self.data = Path(data)
        self.reports = self.data / 'analisis'
        self.reports.mkdir(parents=True, exist_ok=True)
        self.config_path = self.data / 'config.json'
        self.token = secrets.token_urlsafe(24)
        self.jobs = {}
        self.lock = threading.Lock()
        self.busy = threading.Semaphore(1)  # un análisis a la vez: menos riesgo de bloqueos de YouTube
        self.google = google_auth.Google(self.data)
        self.oauth_message = None
        # con sesión de Google, la Data API usa ese token (también ve los videos privados del propio canal)
        ytlib.set_bearer(self.google.any_token)
        key = self.config().get('youtube_api_key')
        if key and not os.environ.get('YOUTUBE_API_KEY'):
            os.environ['YOUTUBE_API_KEY'] = key

    # ------------------------------------------------------------ configuración
    def config(self):
        try:
            return json.loads(self.config_path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}

    def save_config(self, cfg):
        self.config_path.write_text(json.dumps(cfg, indent=2), encoding='utf-8')
        try:
            os.chmod(self.config_path, 0o600)
        except OSError:
            pass

    def status(self):
        return {'api_key': bool(ytlib.api_key()), 'ytdlp': bool(ytlib.ytdlp_available()),
                'pillow': analyze_thumbnail.available(), 'python': sys.version.split()[0],
                'api_key_source': 'variable de entorno' if os.environ.get('YOUTUBE_API_KEY') and
                not self.config().get('youtube_api_key') else ('configuración' if self.config().get('youtube_api_key') else None)}

    def google_status(self):
        st = self.google.status()
        st['message'], self.oauth_message = self.oauth_message, None
        return st

    def owner_data(self, path, cid=None):
        """Guarda owner_analytics.json si el video es de un canal con sesión iniciada. Devuelve el canal o None."""
        v = ytlib.load_json(str(path / 'video.json'))
        cid = cid or v.get('channel_id')
        if not cid or cid not in self.google.channel_ids():
            return None
        rep = self.google.owner_report(cid, v['id'], v.get('published_at'))
        if not rep.get('video') and not rep.get('retention'):
            raise google_auth.GoogleError('; '.join(rep['errors']) or 'YouTube Analytics no devolvió datos para este video.')
        ytlib.save_json(str(path / 'owner_analytics.json'), rep)
        return rep

    def refresh_owner(self, rid):
        path = self.folder(rid)
        try:
            rep = self.owner_data(path)
        except google_auth.GoogleError as exc:
            raise AppError(str(exc)) from None
        if not rep:
            raise AppError('Este video no es de un canal con sesión iniciada en Lupa.')
        res = json.loads((path / 'analysis.json').read_text(encoding='utf-8'))
        return self.reanalyze(rid, res.get('keyword') if res.get('keyword_source') == 'usuario' else None, res.get('goal') or 'ambos')

    def set_key(self, key):
        key = (key or '').strip()
        cfg = self.config()
        if key:
            if not re.fullmatch(r'[\w-]{20,60}', key):
                raise AppError('La clave no tiene el formato de una API key de Google.')
            cfg['youtube_api_key'] = key
            os.environ['YOUTUBE_API_KEY'] = key
        else:
            cfg.pop('youtube_api_key', None)
            os.environ.pop('YOUTUBE_API_KEY', None)
        self.save_config(cfg)

    # ------------------------------------------------------------ informes
    def new_folder(self, vid):
        when = dt.datetime.now()
        for _ in range(120):  # dos análisis del mismo video en el mismo segundo: correr el sello
            rid = f"{vid}-{when.strftime('%Y%m%d-%H%M%S')}"
            path = self.reports / rid
            try:
                path.mkdir(parents=True, exist_ok=False)
                return rid, path
            except FileExistsError:
                when += dt.timedelta(seconds=1)
        raise AppError('No se pudo crear la carpeta del informe.')

    def folder(self, rid):
        if not RID.match(rid or ''):
            raise AppError('Informe no válido.')
        path = self.reports / rid
        if not path.is_dir():
            raise AppError('Informe no encontrado.')
        return path

    def list_reports(self):
        out = []
        for p in sorted(self.reports.iterdir(), reverse=True):
            a = p / 'analysis.json'
            if not (p.is_dir() and RID.match(p.name) and a.exists()):
                continue
            try:
                res = json.loads(a.read_text(encoding='utf-8'))
            except ValueError:
                continue
            scores = [s for s in res.get('scorecard', {}).values() if s is not None]
            out.append({'id': p.name, 'title': res['video'].get('title'), 'channel': res['video'].get('channel_title'),
                        'views': res['video'].get('views'), 'created': res.get('generated_at'),
                        'thumbnail': (p / 'thumbnail.jpg').exists(), 'keyword': res.get('keyword'),
                        'average': round(sum(scores) / len(scores), 1) if scores else None,
                        'alerts': sum(1 for r in res.get('recommendations', []) if r['level'] == 'alta')})
        return out

    def report(self, rid):
        path = self.folder(rid)
        res = json.loads((path / 'analysis.json').read_text(encoding='utf-8'))
        t = path / 'transcript.json'
        res['transcript'] = json.loads(t.read_text(encoding='utf-8'))['segments'] if t.exists() else None
        res['files'] = sorted(f for f in FILES if (path / f).exists())
        res['competitor_thumbs'] = sorted(p.name for p in (path / 'competitor_thumbs').glob('*.jpg')) \
            if (path / 'competitor_thumbs').is_dir() else []
        try:
            res['owner_connected'] = ytlib.load_json(str(path / 'video.json')).get('channel_id') in self.google.channel_ids()
        except (OSError, ValueError):
            res['owner_connected'] = False
        vf = path / 'variantes' / 'variants.json'
        res['variants'] = json.loads(vf.read_text(encoding='utf-8')) if vf.exists() else None
        res['id'] = rid
        return res

    def delete(self, rid):
        shutil.rmtree(self.folder(rid))

    def reanalyze(self, rid, keyword, goal):
        path = self.folder(rid)
        res = analyze_video.build(str(path), keyword or None, goal)
        old = path / 'analysis.json'
        if old.exists():
            res['steps'] = json.loads(old.read_text(encoding='utf-8')).get('steps', [])
        ytlib.save_json(str(old), res)
        (path / 'report.md').write_text(analyze_video.render(res), encoding='utf-8')
        return rid

    # ------------------------------------------------------------ trabajos
    def start(self, body):
        url = (body.get('url') or '').strip()
        try:
            vid = ytlib.video_id(url)
        except ytlib.FetchError as exc:
            raise AppError(str(exc)) from None
        jid = secrets.token_hex(6)
        job = {'id': jid, 'status': 'queued', 'steps': [], 'report': None, 'error': None, 'url': url,
               'started': time.time()}
        with self.lock:
            self.jobs[jid] = job

        def progress(name, state, detail):
            with self.lock:
                for s in job['steps']:
                    if s['step'] == name:
                        s.update(status=state, detail=detail)
                        break
                else:
                    job['steps'].append({'step': name, 'status': state, 'detail': detail})

        def work():
            with self.busy:
                job['status'] = 'running'
                self.google.prefer = body.get('owner_channel') or None
                try:
                    rid, path = self.new_folder(vid)
                except (AppError, OSError) as exc:
                    job.update(status='error', error=str(exc))
                    return
                try:
                    res, _ = run_all.run(url, str(path), query=body.get('query') or None,
                                         keyword=body.get('keyword') or None, goal=body.get('goal') or 'ambos',
                                         channel=bool(body.get('channel', True)),
                                         competitors=bool(body.get('competitors', True)),
                                         limit=int(body.get('limit') or 20), region=body.get('region') or None,
                                         lang=body.get('lang') or None, progress=progress)
                    vch = ytlib.load_json(str(path / 'video.json')).get('channel_id') if res else None
                    if res and vch in self.google.channel_ids():
                        progress('privado', 'running', 'Consultando YouTube Analytics…')
                        try:
                            rep = self.owner_data(path, vch)
                            progress('privado', 'ok', 'retención, fuentes de tráfico y búsquedas'
                                     + (f" ({len(rep['errors'])} consultas fallaron)" if rep['errors'] else ''))
                            res = analyze_video.build(str(path), body.get('keyword') or None, body.get('goal') or 'ambos')
                            res['steps'] = [dict(s) for s in job['steps']]
                            ytlib.save_json(str(path / 'analysis.json'), res)
                            (path / 'report.md').write_text(analyze_video.render(res), encoding='utf-8')
                        except Exception as exc:  # el análisis público ya está guardado: no perderlo
                            progress('privado', 'error', str(exc) if isinstance(exc, google_auth.GoogleError)
                                     else f'{type(exc).__name__}: {exc}')
                except Exception as exc:  # nunca dejar el trabajo colgado
                    res = None
                    progress('error', 'error', f'{type(exc).__name__}: {exc}')
                finally:
                    self.google.prefer = None
                if res:
                    job.update(status='done', report=rid)
                else:
                    shutil.rmtree(path, ignore_errors=True)
                    failed = next((s['detail'] for s in job['steps'] if s['status'] == 'error'), 'error desconocido')
                    job.update(status='error', error=failed)
        threading.Thread(target=work, daemon=True).start()
        return job

    @staticmethod
    def image(data_url):
        if not data_url:
            return None
        try:
            img = base64.b64decode(data_url.split(',', 1)[-1], validate=True)
        except (binascii.Error, ValueError):
            raise AppError('No se pudo leer la miniatura.') from None
        if len(img) > 20 * 1024 * 1024:
            raise AppError('La miniatura supera 20 MB.')
        return img

    def variants(self, rid, body):
        path = self.folder(rid)
        items = body.get('variants') or []
        if not isinstance(items, list) or not 2 <= len(items) <= 3:
            raise AppError('Cargá 2 o 3 variantes.')
        tmp = path / 'variantes' / 'subidas'
        tmp.mkdir(parents=True, exist_ok=True)
        variants = []
        try:
            for i, it in enumerate(items):
                it = it if isinstance(it, dict) else {}
                var = {'title': str(it.get('title') or '')[:200]}
                img = self.image(it.get('thumbnail'))
                if img:
                    p = tmp / f'{i}.jpg'
                    if not compare_variants.save_image(img, str(p)):
                        raise AppError(f'La miniatura {"ABC"[i]} no es una imagen válida.')
                    var['thumb_path'] = str(p)
                elif it.get('keep_thumb') and (path / 'variantes' / f'{"ABC"[i]}.jpg').exists():
                    var['thumb_path'] = str(path / 'variantes' / f'{"ABC"[i]}.jpg')
                variants.append(var)
            if all(not v['title'] and not v.get('thumb_path') for v in variants[1:]):
                raise AppError('Las variantes B y C están vacías: cargá al menos otro título u otra miniatura.')
            return compare_variants.compare(str(path), variants, (body.get('keyword') or '').strip() or None)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def manual(self, body):
        if not (body.get('title') or '').strip():
            raise AppError('El título es obligatorio.')
        thumb = self.image(body.get('thumbnail'))
        try:
            vid = ytlib.video_id(body['url']) if (body.get('url') or '').strip() else 'manual00000'
        except ytlib.FetchError as exc:
            raise AppError(str(exc)) from None
        rid, path = self.new_folder(vid)
        try:
            manual_input.build(str(path), body, body.get('description') or '', body.get('transcript'), thumb,
                               body.get('competitors'), body.get('query'))
            res = analyze_video.build(str(path), body.get('keyword') or None, body.get('goal') or 'ambos')
            res['steps'] = [{'step': 'datos manuales', 'status': 'ok', 'detail': 'aportados en la app'}]
            ytlib.save_json(str(path / 'analysis.json'), res)
            (path / 'report.md').write_text(analyze_video.render(res), encoding='utf-8')
        except Exception:
            shutil.rmtree(path, ignore_errors=True)
            raise
        return rid


def make_handler(app, port):
    allowed_hosts = {f'127.0.0.1:{port}', f'localhost:{port}'}

    class Handler(BaseHTTPRequestHandler):
        server_version = 'Lupa'

        def log_message(self, fmt, *args):
            pass

        def guard(self, write=False):
            # Bloquea DNS rebinding y pedidos de otros sitios.
            if self.headers.get('Host') not in allowed_hosts:
                raise PermissionError('host')
            if write:
                origin = self.headers.get('Origin')
                if origin and urllib.parse.urlsplit(origin).netloc not in allowed_hosts:
                    raise PermissionError('origin')
                if self.headers.get('X-Lupa-Token') != app.token:
                    raise PermissionError('token')

        def send(self, content, status=200, mime='application/json; charset=utf-8', extra=None):
            if not isinstance(content, (bytes, str)):
                content = json.dumps(content, ensure_ascii=False, default=str)
            if isinstance(content, str):
                content = content.encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(content)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Security-Policy', "default-src 'self'; img-src 'self' data: https://i.ytimg.com https://yt3.ggpht.com; "
                             "style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(content)

        def body(self):
            size = int(self.headers.get('Content-Length') or 0)
            if not 0 < size <= 30 * 1024 * 1024:
                raise AppError('Pedido vacío o demasiado grande.')
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise AppError('Se esperaba un objeto JSON.')
            return data

        def do_GET(self):
            try:
                self.guard()
                url = urllib.parse.urlsplit(self.path)
                path, q = url.path, urllib.parse.parse_qs(url.query)
                if path == '/':
                    html = (ROOT / 'static' / 'index.html').read_text(encoding='utf-8')
                    return self.send(html.replace('__TOKEN__', app.token), mime='text/html; charset=utf-8')
                if path in ('/app.js', '/style.css'):
                    f = ROOT / 'static' / path[1:]
                    return self.send(f.read_bytes(), mime='text/javascript; charset=utf-8' if f.suffix == '.js'
                                     else 'text/css; charset=utf-8')
                if path == '/api/status':
                    return self.send(app.status())
                if path == '/api/google':
                    return self.send(app.google_status())
                if path == '/api/google/videos':
                    try:
                        return self.send(app.google.videos((q.get('channel') or [''])[0], (q.get('page') or [None])[0]))
                    except google_auth.GoogleError as exc:
                        raise AppError(str(exc)) from None
                if path == '/oauth/callback':
                    try:
                        ids = app.google.complete(q)
                        app.oauth_message = {'ok': True, 'text': f'Sesión iniciada: {len(ids)} canal(es) conectado(s).'}
                    except google_auth.GoogleError as exc:
                        app.oauth_message = {'ok': False, 'text': str(exc)}
                    return self.send(b'', 302, mime='text/plain', extra={'Location': '/#/cuenta'})
                if path == '/api/reports':
                    return self.send(app.list_reports())
                m = re.fullmatch(r'/api/reports/([\w-]+)', path)
                if m:
                    return self.send(app.report(m.group(1)))
                m = re.fullmatch(r'/api/jobs/(\w+)', path)
                if m:
                    with app.lock:
                        job = app.jobs.get(m.group(1))
                        if not job:
                            raise AppError('Trabajo no encontrado.')
                        return self.send(dict(job, steps=[dict(s) for s in job['steps']]))
                m = re.fullmatch(r'/files/([\w-]+)/(?:(competitor_thumbs|variantes)/)?([\w.-]+)', path)
                if m:
                    folder = app.folder(m.group(1))
                    name = m.group(3)
                    if m.group(2) == 'variantes':
                        if not re.fullmatch(r'[ABC]\.jpg', name):
                            raise AppError('Archivo no válido.')
                        f = folder / 'variantes' / name
                    elif m.group(2):
                        if not re.fullmatch(r'\d{2}_[\w-]{11}\.jpg', name):
                            raise AppError('Archivo no válido.')
                        f = folder / 'competitor_thumbs' / name
                    else:
                        if name not in FILES:
                            raise AppError('Archivo no válido.')
                        f = folder / name
                    if not f.exists():
                        return self.send({'error': 'No encontrado'}, 404)
                    mime = mimetypes.guess_type(f.name)[0] or 'application/octet-stream'
                    if f.suffix in ('.md', '.json'):
                        mime += '; charset=utf-8'
                    extra = {'Content-Disposition': f'attachment; filename="{m.group(1)}-{name}"'} if 'download' in q else None
                    return self.send(f.read_bytes(), mime=mime, extra=extra)
                return self.send({'error': 'No encontrado'}, 404)
            except PermissionError:
                self.send({'error': 'Acceso no permitido.'}, 403)
            except (BrokenPipeError, ConnectionResetError):
                pass
            except AppError as exc:
                self.send({'error': str(exc)}, 400)
            except Exception as exc:
                self.send({'error': f'Error interno: {type(exc).__name__}'}, 500)

        def do_POST(self):
            try:
                self.guard(True)
                path = urllib.parse.urlsplit(self.path).path
                data = self.body()
                if path == '/api/analyze':
                    return self.send(app.start(data))
                if path == '/api/manual':
                    return self.send({'report': app.manual(data)})
                if path == '/api/settings':
                    app.set_key(data.get('youtube_api_key'))
                    return self.send(app.status())
                if path == '/api/keywords':
                    q = (data.get('query') or '').strip()
                    if not q:
                        raise AppError('Escribí un tema.')
                    try:
                        rows = keyword_suggestions.expand(q, data.get('lang') or 'es', data.get('region') or None,
                                                          bool(data.get('deep')), pause=0.1)
                    except ytlib.FetchError as exc:
                        raise AppError(str(exc)) from None
                    return self.send(rows)
                if path.startswith('/api/google/'):
                    action = path.rsplit('/', 1)[1]
                    try:
                        if action == 'config':
                            app.google.configure(data.get('client'))
                            return self.send(app.google_status())
                        if action == 'login':
                            return self.send({'url': app.google.authorize_url('http://' + self.headers['Host'])})
                        if action == 'disconnect':
                            app.google.disconnect(data.get('channel'))
                            return self.send(app.google_status())
                    except google_auth.GoogleError as exc:
                        raise AppError(str(exc)) from None
                m = re.fullmatch(r'/api/reports/([\w-]+)/owner', path)
                if m:
                    return self.send({'report': app.refresh_owner(m.group(1))})
                m = re.fullmatch(r'/api/reports/([\w-]+)/variants', path)
                if m:
                    return self.send(app.variants(m.group(1), data))
                m = re.fullmatch(r'/api/reports/([\w-]+)/(reanalyze|delete)', path)
                if m:
                    if m.group(2) == 'delete':
                        app.delete(m.group(1))
                        return self.send({'ok': True})
                    return self.send({'report': app.reanalyze(m.group(1), data.get('keyword'), data.get('goal') or 'ambos')})
                return self.send({'error': 'No encontrado'}, 404)
            except PermissionError:
                self.send({'error': 'Acceso no permitido.'}, 403)
            except (BrokenPipeError, ConnectionResetError):
                pass
            except (AppError, ValueError) as exc:
                self.send({'error': str(exc)}, 400)
            except Exception as exc:
                self.send({'error': f'Error interno: {type(exc).__name__}: {exc}'}, 500)

    return Handler


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--port', type=int, default=8770)
    ap.add_argument('--data', default=str(ROOT / 'data'))
    ap.add_argument('--no-browser', action='store_true')
    args = ap.parse_args()
    app = Lupa(args.data)
    server = ThreadingHTTPServer(('127.0.0.1', args.port), make_handler(app, args.port))
    url = f'http://127.0.0.1:{args.port}/'
    st = app.status()
    print(f'Lupa está abierta en {url}  (Ctrl+C para cerrar)')
    print(f"  yt-dlp: {'sí' if st['ytdlp'] else 'no (pip3 install yt-dlp)'} · "
          f"Pillow: {'sí' if st['pillow'] else 'no (pip3 install pillow)'} · "
          f"API key de YouTube: {'sí' if st['api_key'] else 'no (opcional)'}")
    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nCerrado.')


if __name__ == '__main__':
    main()
