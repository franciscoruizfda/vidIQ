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

ROOT = Path(__file__).resolve().parent
SCRIPTS = ROOT.parent / 'skill' / 'youtube-video-strategist' / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import analyze_thumbnail  # noqa: E402
import analyze_channel  # noqa: E402
import analyze_video  # noqa: E402
import compare_variants  # noqa: E402
import evidence  # noqa: E402
import keyword_suggestions  # noqa: E402
import manual_input  # noqa: E402
import run_all  # noqa: E402
import ytlib  # noqa: E402
from google_account import Google, GoogleError  # noqa: E402

FILES = {'thumbnail.jpg', 'thumb_mobile.png', 'thumb_small.png', 'thumb_gray.png', 'comparison_grid.png',
         'report.md', 'analysis.json', 'transcript.json', 'video.json', 'channel.json', 'competitors.json',
         'variants.json', 'niche.json', 'owner.json'}
RID = re.compile(r'^[\w-]{11}-\d{8}-\d{6}$')


def _stamp(name):
    """Fecha del análisis según el nombre de la carpeta (…-AAAAMMDD-HHMMSS), para ordenar por más reciente."""
    return name[-15:]


def latest_per_key(items, score_key):
    """Una entrada por video o canal: la más reciente, con cuántas veces se analizó y el puntaje anterior."""
    groups = {}
    for it in sorted(items, key=lambda x: _stamp(x['id']), reverse=True):
        groups.setdefault(it['id'][:-16], []).append(it)
    out = []
    for runs in groups.values():
        first = dict(runs[0])
        first['runs'] = len(runs)
        first['prev_score'] = runs[1].get(score_key) if len(runs) > 1 else None
        first['history'] = [{'id': r['id'], 'created': r.get('created'), 'score': r.get(score_key)} for r in runs[:12]]
        out.append(first)
    return out
CRID = re.compile(r'^UC[\w-]{22}-\d{8}-\d{6}$')


class AppError(Exception):
    pass


class Lupa:
    def __init__(self, data):
        self.data = Path(data)
        self.reports = self.data / 'analisis'
        self.reports.mkdir(parents=True, exist_ok=True)
        self.channel_reports = self.data / 'canales'
        self.channel_reports.mkdir(parents=True, exist_ok=True)
        self.config_path = self.data / 'config.json'
        self.token = secrets.token_urlsafe(24)
        self.jobs = {}
        self.lock = threading.Lock()
        self.busy = threading.Semaphore(1)  # un análisis a la vez: menos riesgo de bloqueos de YouTube
        key = self.config().get('youtube_api_key')
        if key and not os.environ.get('YOUTUBE_API_KEY'):
            os.environ['YOUTUBE_API_KEY'] = key
        self.google = Google(self.data, self.config, self.save_config)
        self.sync_auth()

    def sync_auth(self):
        # con un canal conectado, la Data API funciona con el token de Google aunque no haya API key
        def provider():
            try:
                return self.google.auth_header()
            except GoogleError as exc:
                raise ytlib.FetchError(str(exc)) from None
        ytlib.AUTH_PROVIDER = provider if self.google.channels() else None

    def google_status(self):
        active = self.google.active()
        return {'client': self.google.has_client(), 'active': active['id'] if active else None,
                'channels': self.google.channels()}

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
                not self.config().get('youtube_api_key') else ('configuración' if self.config().get('youtube_api_key') else None),
                'google': self.google_status()}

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

    def list_reports(self, grouped=True):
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
        return latest_per_key(out, 'average') if grouped else out

    def report(self, rid):
        path = self.folder(rid)
        res = json.loads((path / 'analysis.json').read_text(encoding='utf-8'))
        t = path / 'transcript.json'
        res['transcript'] = json.loads(t.read_text(encoding='utf-8'))['segments'] if t.exists() else None
        res['files'] = sorted(f for f in FILES if (path / f).exists())
        res['competitor_thumbs'] = sorted(p.name for p in (path / 'competitor_thumbs').glob('*.jpg')) \
            if (path / 'competitor_thumbs').is_dir() else []
        res['example_thumbs'] = sorted(p.stem for p in (path / 'examples').glob('*.jpg')) \
            if (path / 'examples').is_dir() else []
        cf = path / 'comparador' / 'comparador.json'
        res['comparador'] = json.loads(cf.read_text(encoding='utf-8')) if cf.exists() else None
        res['id'] = rid
        res['history'] = next((r['history'] for r in self.list_reports() if r['id'][:-16] == rid[:-16]), [])
        return res

    def delete(self, rid):
        shutil.rmtree(self.folder(rid))

    def reanalyze(self, rid, keyword, goal):
        path = self.folder(rid)
        res = analyze_video.build(str(path), keyword or None, goal)
        evidence.fetch_thumbs(str(path), res.get('example_ids') or [])
        old = path / 'analysis.json'
        if old.exists():
            res['steps'] = json.loads(old.read_text(encoding='utf-8')).get('steps', [])
        ytlib.save_json(str(old), res)
        (path / 'report.md').write_text(analyze_video.render(res), encoding='utf-8')
        return rid

    # ------------------------------------------------------------ trabajos
    # ------------------------------------------------------------ canales
    def channel_folder(self, crid):
        if not CRID.match(crid or ''):
            raise AppError('Informe de canal no válido.')
        path = self.channel_reports / crid
        if not path.is_dir():
            raise AppError('Informe de canal no encontrado.')
        return path

    def list_channels(self, grouped=True):
        out = []
        for p in sorted(self.channel_reports.iterdir(), reverse=True):
            a = p / 'channel_analysis.json'
            if not (p.is_dir() and CRID.match(p.name) and a.exists()):
                continue
            try:
                res = json.loads(a.read_text(encoding='utf-8'))
            except ValueError:
                continue
            m = res.get('metrics', {})
            top = (m.get('top') or [{}])[0].get('id')
            out.append({'id': p.name, 'title': res['channel'].get('title'), 'subscribers': res['channel'].get('subscribers'),
                        'n': m.get('n'), 'score': m.get('score'), 'created': res.get('generated_at'),
                        'thumb': top if top and (p / 'thumbs' / f'{top}.jpg').exists() else None})
        return latest_per_key(out, 'score') if grouped else out

    def channel_report(self, crid):
        path = self.channel_folder(crid)
        res = json.loads((path / 'channel_analysis.json').read_text(encoding='utf-8'))
        res['thumbs'] = sorted(p.stem for p in (path / 'thumbs').glob('*.jpg')) if (path / 'thumbs').is_dir() else []
        res['niche_thumbs'] = sorted(p.stem for p in (path / 'niche_thumbs').glob('*.jpg')) if (path / 'niche_thumbs').is_dir() else []
        res['id'] = crid
        res['history'] = next((c['history'] for c in self.list_channels() if c['id'][:-16] == crid[:-16]), [])
        return res

    def start_channel(self, body):
        ref = (body.get('channel') or '').strip()
        if not ref or ' ' in ref:
            raise AppError('Pegá el enlace del canal, su @handle o su ID (UC…).')
        if re.search(r'(watch\?v=|youtu\.be/|/shorts/)', ref):
            raise AppError('Ese es el enlace de un video. Para un canal usá el enlace del canal o su @handle.')
        jid = secrets.token_hex(6)
        job = {'id': jid, 'kind': 'channel', 'status': 'queued', 'steps': [], 'report': None, 'error': None,
               'url': ref, 'started': time.time()}
        with self.lock:
            self.jobs[jid] = job

        def progress(name, state, detail):
            with self.lock:
                for st_ in job['steps']:
                    if st_['step'] == name:
                        st_.update(status=state, detail=detail)
                        break
                else:
                    job['steps'].append({'step': name, 'status': state, 'detail': detail})

        def work():
            with self.busy:
                job['status'] = 'running'
                tmp = self.channel_reports / f'tmp-{jid}'
                try:
                    res = analyze_channel.run(ref, str(tmp), max(5, min(int(body.get('limit') or 50), 200)), progress,
                                             include_shorts=bool(body.get('shorts')))
                    cid = res['channel'].get('id') or ''
                    if not re.fullmatch(r'UC[\w-]{22}', cid):
                        raise ytlib.FetchError('No se pudo identificar el canal.')
                    when = dt.datetime.now()
                    for _ in range(120):
                        crid = f"{cid}-{when.strftime('%Y%m%d-%H%M%S')}"
                        if not (self.channel_reports / crid).exists():
                            break
                        when += dt.timedelta(seconds=1)
                    tmp.rename(self.channel_reports / crid)
                    job.update(status='done', report=crid)
                except Exception as exc:  # nunca dejar el trabajo colgado
                    shutil.rmtree(tmp, ignore_errors=True)
                    msg = str(exc) if isinstance(exc, (ytlib.FetchError, AppError)) else f'{type(exc).__name__}: {exc}'
                    progress('error', 'error', msg)
                    job.update(status='error', error=msg)
        threading.Thread(target=work, daemon=True).start()
        return job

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
                                         lang=body.get('lang') or None, progress=progress,
                                         variants=bool(body.get('variants', True)),
                                         examples=bool(body.get('examples', True)),
                                         private=self.google.owner_data if self.google.channels() else None)
                except Exception as exc:  # nunca dejar el trabajo colgado
                    res = None
                    progress('error', 'error', f'{type(exc).__name__}: {exc}')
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
            img = base64.b64decode(str(data_url).split(',', 1)[-1], validate=True)
        except (binascii.Error, ValueError):
            raise AppError('No se pudo leer la miniatura.') from None
        if len(img) > 20 * 1024 * 1024:
            raise AppError('La miniatura supera 20 MB.')
        return img

    def compare(self, rid, body):
        """Comparador de variantes: 2 o 3 títulos y miniaturas cargados a mano o detectados en la prueba."""
        path = self.folder(rid)
        items = body.get('variants') or []
        if not isinstance(items, list) or not 2 <= len(items) <= 3:
            raise AppError('Cargá 2 o 3 variantes.')
        tmp = path / 'comparador' / 'subidas'
        tmp.mkdir(parents=True, exist_ok=True)
        variants = []
        try:
            for i, it in enumerate(items):
                it = it if isinstance(it, dict) else {}
                var = {'title': str(it.get('title') or '')[:200]}
                img = self.image(it.get('thumbnail'))
                det = str(it.get('detected') or '')
                prev = path / 'comparador' / f'{"ABC"[i]}.jpg'
                if img:
                    p = tmp / f'{i}.jpg'
                    if not compare_variants.save_image(img, str(p)):
                        raise AppError(f'La miniatura {"ABC"[i]} no es una imagen válida.')
                    var['thumb_path'] = str(p)
                elif re.fullmatch(r'thumb_\d\.jpg', det) and (path / 'variants' / det).exists():
                    var['thumb_path'] = str(path / 'variants' / det)
                elif it.get('keep_thumb') and prev.exists():
                    p = tmp / f'prev{i}.jpg'
                    shutil.copyfile(prev, p)
                    var['thumb_path'] = str(p)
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
                if path == '/api/channels':
                    return self.send(app.list_channels())
                m = re.fullmatch(r'/api/channels/([\w-]+)', path)
                if m:
                    return self.send(app.channel_report(m.group(1)))
                m = re.fullmatch(r'/cfiles/([\w-]+)/(thumbs|niche_thumbs)/([\w-]{11})\.jpg', path)
                if m:
                    f = app.channel_folder(m.group(1)) / m.group(2) / f'{m.group(3)}.jpg'
                    if not f.exists():
                        return self.send({'error': 'No encontrado'}, 404)
                    return self.send(f.read_bytes(), mime='image/jpeg')
                m = re.fullmatch(r'/cfiles/([\w-]+)/channel_report\.md', path)
                if m:
                    f = app.channel_folder(m.group(1)) / 'channel_report.md'
                    return self.send(f.read_bytes(), mime='text/markdown; charset=utf-8',
                                     extra={'Content-Disposition': f'attachment; filename="{m.group(1)}.md"'})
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
                if path == '/oauth/callback':
                    try:
                        res = app.google.complete(q)
                        app.sync_auth()
                        dest = '/#/canales/ok' + ('-sin-analytics' if res['missing_scopes'] else '')
                    except GoogleError as exc:
                        dest = '/#/canales/error/' + urllib.parse.quote(str(exc)[:300])
                    self.send_response(302)
                    self.send_header('Location', dest)
                    self.send_header('Content-Length', '0')
                    self.end_headers()
                    return
                if path == '/api/google/videos':
                    try:
                        return self.send(app.google.videos((q.get('channel') or [''])[0], (q.get('page') or [None])[0]))
                    except GoogleError as exc:
                        raise AppError(str(exc)) from None
                m = re.fullmatch(r'/files/([\w-]+)/(?:(competitor_thumbs|variants|examples|comparador)/)?([\w.-]+)', path)
                if m:
                    folder = app.folder(m.group(1))
                    name = m.group(3)
                    patterns = {'competitor_thumbs': r'\d{2}_[\w-]{11}\.jpg', 'variants': r'thumb_\d\.jpg',
                                'examples': r'[\w-]{11}\.jpg', 'comparador': r'[ABC]\.jpg'}
                    if m.group(2):
                        if not re.fullmatch(patterns[m.group(2)], name):
                            raise AppError('Archivo no válido.')
                        f = folder / m.group(2) / name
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
                if path.startswith('/api/google/'):
                    try:
                        action = path.rsplit('/', 1)[-1]
                        if action == 'client':
                            app.google.configure(data.get('document'))
                        elif action == 'connect':
                            return self.send({'url': app.google.authorize_url('http://' + self.headers.get('Host'))})
                        elif action == 'disconnect':
                            app.google.disconnect(data.get('id') or '')
                            app.sync_auth()
                        elif action == 'active':
                            app.google.set_active(data.get('id') or '')
                        else:
                            return self.send({'error': 'No encontrado'}, 404)
                        return self.send(app.google_status())
                    except GoogleError as exc:
                        raise AppError(str(exc)) from None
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
                if path == '/api/channel':
                    return self.send(app.start_channel(data))
                m = re.fullmatch(r'/api/channels/([\w-]+)/delete', path)
                if m:
                    shutil.rmtree(app.channel_folder(m.group(1)))
                    return self.send({'ok': True})
                m = re.fullmatch(r'/api/reports/([\w-]+)/compare', path)
                if m:
                    return self.send(app.compare(m.group(1), data))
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
