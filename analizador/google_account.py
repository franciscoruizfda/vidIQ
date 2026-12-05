"""Sesión de Google para Lupa: OAuth de aplicación de escritorio, canales y YouTube Analytics.

Solo lectura (youtube.readonly y yt-analytics.readonly): Lupa no publica, edita ni borra nada.
Los tokens se guardan en data/secure.json, cifrados con DPAPI en Windows (solo el mismo
usuario de Windows puede abrirlos) y con permisos de archivo 600 en macOS/Linux.

Qué canales aparecen: los que Google devuelve para la identidad elegida al conectar
(la cuenta personal o una cuenta de marca de la que seas propietario o administrador).
Un rol dado desde YouTube Studio → Permisos (editor, gerente) no da acceso por la API:
para esos canales, el propietario tiene que hacerte administrador de la cuenta de marca.
"""
import base64
import datetime as dt
import hashlib
import json
import os
import secrets
import statistics as st
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DATA = 'https://www.googleapis.com/youtube/v3/'
ANALYTICS = 'https://youtubeanalytics.googleapis.com/v2/reports'
SCOPES = ['https://www.googleapis.com/auth/youtube.readonly',
          'https://www.googleapis.com/auth/yt-analytics.readonly']


class GoogleError(Exception):
    pass


# ---------------------------------------------------------------- cifrado local

def _dpapi(value, decrypt=False):
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [('length', wintypes.DWORD), ('data', ctypes.POINTER(ctypes.c_byte))]
    raw = base64.b64decode(value) if decrypt else value.encode('utf-8')
    buf = ctypes.create_string_buffer(raw, len(raw))
    src, out = Blob(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte))), Blob()
    crypt = ctypes.WinDLL('crypt32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    fn = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    ok = fn(ctypes.byref(src), None if decrypt else 'Lupa', None, None, None, 1, ctypes.byref(out))
    if not ok:
        raise GoogleError('Windows no pudo abrir las credenciales guardadas (¿otro usuario de Windows?). Volvé a conectar.')
    try:
        data = ctypes.string_at(out.data, out.length)
        return data.decode('utf-8') if decrypt else base64.b64encode(data).decode('ascii')
    finally:
        kernel.LocalFree(ctypes.cast(out.data, ctypes.c_void_p))


class Vault:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.RLock()

    def _load(self):
        try:
            return json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}

    def _save(self, data):
        self.path.write_text(json.dumps(data, indent=1), encoding='utf-8')
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    def get(self, key):
        with self.lock:
            raw = self._load().get(key)
        if raw is None:
            return None
        if raw.startswith('dpapi:'):
            return json.loads(_dpapi(raw[6:], True))
        return json.loads(base64.b64decode(raw[6:]).decode('utf-8'))

    def put(self, key, value):
        text = json.dumps(value)
        raw = 'dpapi:' + _dpapi(text) if os.name == 'nt' else 'plain:' + base64.b64encode(text.encode()).decode()
        with self.lock:
            data = self._load()
            data[key] = raw
            self._save(data)

    def drop(self, key):
        with self.lock:
            data = self._load()
            data.pop(key, None)
            self._save(data)


# ---------------------------------------------------------------- red

def request(url, payload=None, headers=None, timeout=60):
    data = urllib.parse.urlencode(payload).encode() if payload is not None else None
    heads = dict(headers or {})
    if data:
        heads['Content-Type'] = 'application/x-www-form-urlencoded'
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=heads), timeout=timeout) as resp:
            body = resp.read()
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        detail = ''
        try:
            err = json.loads(exc.read() or b'{}').get('error')
            detail = err.get('message', '') if isinstance(err, dict) else str(err or '')
        except ValueError:
            pass
        reasons = {400: 'consulta no admitida', 401: 'sesión vencida: volvé a conectar',
                   403: 'sin permiso, API no habilitada en tu proyecto de Google Cloud o cuota agotada',
                   404: 'no encontrado', 429: 'demasiadas consultas'}
        raise GoogleError(f'Google respondió {exc.code} ({reasons.get(exc.code, "error")})'
                          + (f': {detail[:180]}' if detail else '')) from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise GoogleError('Sin conexión con Google.') from None


def rows(report):
    names = [c['name'] for c in report.get('columnHeaders', [])]
    return [dict(zip(names, r)) for r in report.get('rows', [])]


# ---------------------------------------------------------------- cuenta

class Google:
    def __init__(self, data_dir, config_get, config_set):
        self.vault = Vault(Path(data_dir) / 'secure.json')
        self.config_get, self.config_set = config_get, config_set
        self.pending = {}
        self.lock = threading.RLock()

    # cliente OAuth (lo crea el usuario en su proyecto de Google Cloud)
    def configure(self, document):
        if isinstance(document, str):
            try:
                document = json.loads(document)
            except ValueError:
                raise GoogleError('Eso no es un JSON válido. Pegá el archivo que descargaste de Google Cloud.') from None
        cfg = (document or {}).get('installed') or {}
        if (document or {}).get('web'):
            raise GoogleError('Ese cliente es de tipo «Aplicación web». Creá uno de tipo «App de escritorio».')
        if not str(cfg.get('client_id', '')).endswith('.apps.googleusercontent.com') or not cfg.get('client_secret'):
            raise GoogleError('Falta client_id o client_secret: descargá el JSON de un cliente «App de escritorio».')
        self.vault.put('client', {'client_id': cfg['client_id'], 'client_secret': cfg['client_secret']})

    def has_client(self):
        try:
            return bool(self.vault.get('client'))
        except GoogleError:
            return False

    def channels(self):
        return self.config_get().get('google_channels', [])

    def active(self):
        chans = self.channels()
        want = self.config_get().get('google_active')
        return next((c for c in chans if c['id'] == want), chans[0] if chans else None)

    def set_active(self, cid):
        if not any(c['id'] == cid for c in self.channels()):
            raise GoogleError('Ese canal no está conectado.')
        cfg = self.config_get()
        cfg['google_active'] = cid
        self.config_set(cfg)

    def authorize_url(self, origin):
        client = self.vault.get('client')
        if not client:
            raise GoogleError('Primero cargá el cliente OAuth (JSON) en Ajustes.')
        state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(64)
        redirect = origin.rstrip('/') + '/oauth/callback'
        with self.lock:
            self.pending = {k: v for k, v in self.pending.items() if v['expires'] > time.time()}
            self.pending[state] = {'verifier': verifier, 'redirect': redirect, 'expires': time.time() + 600}
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
        params = {'client_id': client['client_id'], 'redirect_uri': redirect, 'response_type': 'code',
                  'scope': ' '.join(SCOPES), 'state': state, 'code_challenge': challenge,
                  'code_challenge_method': 'S256', 'access_type': 'offline', 'prompt': 'consent select_account'}
        return 'https://accounts.google.com/o/oauth2/v2/auth?' + urllib.parse.urlencode(params)

    def complete(self, query):
        state = (query.get('state') or [''])[0]
        with self.lock:
            pending = self.pending.pop(state, None)
        if not pending or pending['expires'] < time.time():
            raise GoogleError('La conexión venció o no se inició desde Lupa. Volvé a intentar.')
        if query.get('error') or not query.get('code'):
            raise GoogleError('No se concedió el acceso.')
        client = self.vault.get('client')
        tokens = request('https://oauth2.googleapis.com/token', dict(
            client, code=query['code'][0], code_verifier=pending['verifier'],
            redirect_uri=pending['redirect'], grant_type='authorization_code'))
        granted = set(tokens.get('scope', '').split())
        missing = [s.rsplit('/', 1)[-1] for s in SCOPES if granted and s not in granted]
        tokens['expires_at'] = time.time() + tokens.get('expires_in', 3600)
        found = []
        page = None
        while True:
            params = {'part': 'snippet,statistics,contentDetails', 'mine': 'true', 'maxResults': 50}
            if page:
                params['pageToken'] = page
            data = request(DATA + 'channels?' + urllib.parse.urlencode(params),
                           headers={'Authorization': 'Bearer ' + tokens['access_token']})
            found += data.get('items', [])
            page = data.get('nextPageToken')
            if not page:
                break
        if not found:
            raise GoogleError('Esa cuenta de Google no tiene un canal de YouTube. Si administrás una cuenta de marca, '
                              'elegila en la pantalla de Google al conectar.')
        cfg = self.config_get()
        chans = {c['id']: c for c in cfg.get('google_channels', [])}
        for ch in found:
            old = self.vault.get('token:' + ch['id']) or {}
            self.vault.put('token:' + ch['id'], dict(tokens, refresh_token=tokens.get('refresh_token') or old.get('refresh_token')))
            sn, stt = ch['snippet'], ch.get('statistics', {})
            chans[ch['id']] = {'id': ch['id'], 'title': sn.get('title'), 'handle': sn.get('customUrl'),
                               'thumbnail': (sn.get('thumbnails', {}).get('default') or {}).get('url'),
                               'subscribers': None if stt.get('hiddenSubscriberCount') else int(stt.get('subscriberCount', 0)),
                               'videos': int(stt.get('videoCount', 0)),
                               'uploads': ch.get('contentDetails', {}).get('relatedPlaylists', {}).get('uploads'),
                               'analytics': not missing, 'connected_at': ytnow()}
        cfg['google_channels'] = list(chans.values())
        cfg.setdefault('google_active', found[0]['id'])
        self.config_set(cfg)
        return {'channels': [c['id'] for c in found], 'missing_scopes': missing}

    def disconnect(self, cid):
        self.vault.drop('token:' + cid)
        cfg = self.config_get()
        cfg['google_channels'] = [c for c in cfg.get('google_channels', []) if c['id'] != cid]
        if cfg.get('google_active') == cid:
            cfg.pop('google_active', None)
        self.config_set(cfg)

    def token(self, cid):
        with self.lock:
            tok = self.vault.get('token:' + cid)
            if not tok:
                raise GoogleError('Ese canal no está conectado.')
            if tok.get('expires_at', 0) < time.time() + 60:
                if not tok.get('refresh_token'):
                    raise GoogleError('La sesión venció: volvé a conectar el canal.')
                new = request('https://oauth2.googleapis.com/token', dict(
                    self.vault.get('client') or {}, grant_type='refresh_token', refresh_token=tok['refresh_token']))
                tok.update(new)
                tok['expires_at'] = time.time() + new.get('expires_in', 3600)
                self.vault.put('token:' + cid, tok)
            return tok['access_token']

    def auth_header(self, cid=None):
        ch = next((c for c in self.channels() if c['id'] == cid), None) if cid else self.active()
        if not ch:
            raise GoogleError('No hay canales conectados.')
        return 'Bearer ' + self.token(ch['id'])

    def data(self, endpoint, cid=None, **params):
        return request(DATA + endpoint + '?' + urllib.parse.urlencode(params),
                       headers={'Authorization': self.auth_header(cid)})

    def analytics(self, cid, start, end, metrics, dimensions=None, video=None, **extra):
        params = {'ids': 'channel==' + cid, 'startDate': start, 'endDate': end, 'metrics': metrics}
        if dimensions:
            params['dimensions'] = dimensions
        if video:
            params['filters'] = 'video==' + video
        params.update(extra)
        return request(ANALYTICS + '?' + urllib.parse.urlencode(params), headers={'Authorization': self.auth_header(cid)})

    # ------------------------------------------------------------ videos del canal
    def videos(self, cid, page=None):
        ch = next((c for c in self.channels() if c['id'] == cid), None)
        if not ch:
            raise GoogleError('Ese canal no está conectado.')
        params = {'part': 'contentDetails', 'playlistId': ch['uploads'], 'maxResults': 25}
        if page:
            params['pageToken'] = page
        lst = self.data('playlistItems', cid, **params)
        ids = [i['contentDetails']['videoId'] for i in lst.get('items', [])]
        out = []
        if ids:
            det = self.data('videos', cid, part='snippet,statistics,contentDetails,status', id=','.join(ids))
            for v in det.get('items', []):
                sn, stt = v['snippet'], v.get('statistics', {})
                out.append({'id': v['id'], 'title': sn.get('title'), 'published_at': sn.get('publishedAt'),
                            'privacy': v.get('status', {}).get('privacyStatus'),
                            'views': int(stt['viewCount']) if 'viewCount' in stt else None,
                            'likes': int(stt['likeCount']) if 'likeCount' in stt else None,
                            'comments': int(stt['commentCount']) if 'commentCount' in stt else None,
                            'duration': v.get('contentDetails', {}).get('duration'),
                            'thumbnail': ((sn.get('thumbnails') or {}).get('medium') or {}).get('url')})
        return {'videos': out, 'next': lst.get('nextPageToken'), 'total': lst.get('pageInfo', {}).get('totalResults')}

    # ------------------------------------------------------------ datos privados de un video
    def owner_data(self, v):
        """Analytics del propietario para el análisis. None si el video no es de un canal conectado."""
        cid = v.get('channel_id')
        ch = next((c for c in self.channels() if c['id'] == cid), None)
        if not ch:
            return None
        today = dt.datetime.now(dt.timezone.utc).date()
        pub = (v.get('published_at') or '')[:10] or (today - dt.timedelta(days=28)).isoformat()
        start, end = pub, today.isoformat()
        out = {'channel_id': cid, 'channel_title': ch['title'], 'period': {'start': start, 'end': end},
               'errors': [], 'fetched_at': ytnow()}

        def ask(name, *args, **kw):
            try:
                return rows(self.analytics(cid, *args, **kw))
            except GoogleError as exc:
                out['errors'].append(f'{name}: {exc}')
                return None
        base_metrics = 'views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,comments,shares,subscribersGained'
        r = ask('totales', start, end, base_metrics, video=v['id'])
        out['totals'] = r[0] if r else None
        if r == []:
            out['note'] = 'YouTube todavía no procesó datos de este video (suele demorar 1-2 días).'
        # impresiones y CTR: no todos los proyectos/cuentas los reciben por la API
        imp = ask('impresiones', start, end, 'videoThumbnailImpressions,videoThumbnailImpressionsClickRate', video=v['id'])
        if imp:
            out['impressions'] = {'impressions': imp[0].get('videoThumbnailImpressions'),
                                  'ctr': imp[0].get('videoThumbnailImpressionsClickRate')}
        out['retention'] = ask('retención', start, end, 'audienceWatchRatio,relativeRetentionPerformance',
                               'elapsedVideoTimeRatio', v['id']) or []
        out['traffic'] = ask('fuentes de tráfico', start, end, 'views,estimatedMinutesWatched',
                             'insightTrafficSourceType', v['id'], sort='-views') or []
        # con qué búsquedas llega la gente y junto a qué videos lo sugiere YouTube
        out['search_terms'] = [{'term': x.get('insightTrafficSourceDetail'), 'views': x.get('views')} for x in
                               ask('términos de búsqueda', start, end, 'views', 'insightTrafficSourceDetail',
                                   filters=f"video=={v['id']};insightTrafficSourceType==YT_SEARCH",
                                   sort='-views', maxResults=25) or [] if x.get('insightTrafficSourceDetail')]
        out['suggested_from'] = [{'id': x.get('insightTrafficSourceDetail'), 'views': x.get('views')} for x in
                                 ask('videos que lo sugieren', start, end, 'views', 'insightTrafficSourceDetail',
                                     filters=f"video=={v['id']};insightTrafficSourceType==RELATED_VIDEO",
                                     sort='-views', maxResults=10) or [] if x.get('insightTrafficSourceDetail')]
        # línea base: otros videos del canal en los últimos 90 días
        b_start = (today - dt.timedelta(days=90)).isoformat()
        base = ask('línea base del canal', b_start, end, 'views,averageViewPercentage,averageViewDuration', 'video',
                   sort='-views', maxResults=25) or []
        others = [x for x in base if x.get('video') != v['id']]
        if others:
            out['baseline'] = {'n': len(others), 'period': {'start': b_start, 'end': end},
                               'averageViewPercentage': round(st.median(x['averageViewPercentage'] for x in others), 1),
                               'averageViewDuration': round(st.median(x['averageViewDuration'] for x in others))}
        if out.get('impressions'):
            bimp = ask('CTR del canal', b_start, end, 'videoThumbnailImpressions,videoThumbnailImpressionsClickRate',
                       'video', sort='-videoThumbnailImpressions', maxResults=25) or []
            vals = [x['videoThumbnailImpressionsClickRate'] for x in bimp if x.get('video') != v['id']]
            if vals:
                out['impressions']['baseline_ctr'] = round(st.median(vals), 2)
        return out


def ytnow():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
