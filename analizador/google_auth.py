"""Inicio de sesión con Google para Lupa: canales propios y de marca, videos y Analytics del propietario.

OAuth 2.0 para apps de escritorio con redirección a 127.0.0.1 y PKCE. Lupa no trae credenciales
propias: el usuario importa el JSON de un cliente OAuth «App de escritorio» de su proyecto de Google
Cloud. Los tokens se guardan en la carpeta de datos, cifrados con DPAPI en Windows y con permisos
0600 en macOS/Linux. Solo se piden permisos de lectura.
"""
import base64
import datetime as dt
import hashlib
import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

SCOPES = ['https://www.googleapis.com/auth/youtube.readonly',
          'https://www.googleapis.com/auth/yt-analytics.readonly']
DATA = 'https://www.googleapis.com/youtube/v3/'
ANALYTICS = 'https://youtubeanalytics.googleapis.com/v2/reports'
TOKEN_URL = 'https://oauth2.googleapis.com/token'


class GoogleError(Exception):
    pass


# ---------------------------------------------------------------- almacenamiento protegido

def _dpapi(raw, decrypt=False):
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [('length', wintypes.DWORD), ('data', ctypes.POINTER(ctypes.c_byte))]
    buf = ctypes.create_string_buffer(raw, len(raw))
    src, out = Blob(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte))), Blob()
    crypt = ctypes.WinDLL('crypt32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    fn = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    ok = fn(ctypes.byref(src), None if decrypt else 'Lupa', None, None, None, 1, ctypes.byref(out))
    if not ok:
        raise GoogleError('Windows no pudo proteger o abrir las credenciales de Google de esta cuenta de usuario.')
    try:
        return ctypes.string_at(out.data, out.length)
    finally:
        kernel.LocalFree(ctypes.cast(out.data, ctypes.c_void_p))


class Vault:
    """Un archivo JSON con las credenciales. Cifrado con DPAPI en Windows; 0600 en el resto."""

    def __init__(self, path):
        self.path = path
        self.lock = threading.RLock()

    def load(self):
        with self.lock:
            if not os.path.exists(self.path):
                return {}
            with open(self.path, 'rb') as fh:
                raw = fh.read()
            if os.name == 'nt':
                raw = _dpapi(base64.b64decode(raw), decrypt=True)
            try:
                return json.loads(raw.decode('utf-8'))
            except ValueError:
                return {}

    def save(self, data):
        with self.lock:
            raw = json.dumps(data).encode('utf-8')
            if os.name == 'nt':
                raw = base64.b64encode(_dpapi(raw))
            tmp = self.path + '.tmp'
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, 'wb') as fh:
                fh.write(raw)
            os.replace(tmp, self.path)
            if os.name != 'nt':
                os.chmod(self.path, 0o600)


# ---------------------------------------------------------------- red

def request(url, payload=None, headers=None, timeout=60):
    data = urllib.parse.urlencode(payload).encode() if payload is not None else None
    heads = dict(headers or {})
    if data is not None:
        heads['Content-Type'] = 'application/x-www-form-urlencoded'
    req = urllib.request.Request(url, data=data, headers=heads)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read()
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read()).get('error')
            detail = detail.get('message') if isinstance(detail, dict) else detail
        except Exception:
            detail = None
        reasons = {400: 'consulta no admitida', 401: 'la sesión venció: volvé a iniciar sesión',
                   403: 'sin permiso, API no habilitada en tu proyecto o cuota agotada', 404: 'no encontrado',
                   429: 'demasiadas consultas; probá más tarde'}
        msg = reasons.get(exc.code, 'servicio no disponible')
        if exc.code == 400 and detail == 'invalid_grant':
            msg = 'Google revocó o venció la sesión (en modo «Prueba» dura 7 días): volvé a iniciar sesión'
        raise GoogleError(f'Google respondió {exc.code}: {msg}.' + (f' ({detail})' if detail and detail != 'invalid_grant' else '')) from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise GoogleError('No se pudo conectar con Google. Revisá internet.') from None


def rows(report):
    names = [h['name'] for h in report.get('columnHeaders', [])]
    return [dict(zip(names, r)) for r in report.get('rows', []) or []]


class Google:
    def __init__(self, data_dir):
        self.vault = Vault(os.path.join(str(data_dir), 'google.json'))
        self.pending = {}
        self.lock = threading.RLock()
        self.prefer = None  # canal cuyo token se usa para consultas públicas durante un análisis

    # ------------------------------------------------------------ configuración y estado
    def configure(self, document):
        if isinstance(document, str):
            try:
                document = json.loads(document)
            except ValueError:
                raise GoogleError('El archivo no es un JSON válido.') from None
        cfg = (document or {}).get('installed') if isinstance(document, dict) else None
        if not cfg and isinstance(document, dict) and document.get('web'):
            raise GoogleError('Ese cliente es de tipo «Aplicación web». Creá uno de tipo «App de escritorio».')
        if not cfg or not str(cfg.get('client_id', '')).endswith('.apps.googleusercontent.com') or not cfg.get('client_secret'):
            raise GoogleError('Importá el JSON de un cliente OAuth de tipo «App de escritorio».')
        data = self.vault.load()
        data['client'] = {'client_id': cfg['client_id'], 'client_secret': cfg['client_secret']}
        self.vault.save(data)

    def status(self):
        data = self.vault.load()
        chans = [{k: c.get(k) for k in ('id', 'title', 'handle', 'thumbnail', 'subscribers', 'videos', 'connected_at')}
                 for c in data.get('channels', {}).values()]
        return {'configured': bool(data.get('client')), 'channels': sorted(chans, key=lambda c: c['title'] or '')}

    def channel_ids(self):
        try:
            return set(self.vault.load().get('channels', {}))
        except GoogleError:
            return set()

    # ------------------------------------------------------------ flujo OAuth
    def authorize_url(self, origin):
        cfg = self.vault.load().get('client')
        if not cfg:
            raise GoogleError('Primero importá el JSON del cliente OAuth en Ajustes.')
        state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(64)
        redirect = origin + '/oauth/callback'
        with self.lock:
            self.pending = {k: v for k, v in self.pending.items() if v['expires'] > time.time()}
            self.pending[state] = {'verifier': verifier, 'redirect': redirect, 'expires': time.time() + 600}
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
        return 'https://accounts.google.com/o/oauth2/v2/auth?' + urllib.parse.urlencode({
            'client_id': cfg['client_id'], 'redirect_uri': redirect, 'response_type': 'code', 'scope': ' '.join(SCOPES),
            'state': state, 'code_challenge': challenge, 'code_challenge_method': 'S256', 'access_type': 'offline',
            'prompt': 'consent select_account'})

    def complete(self, query):
        state = (query.get('state') or [''])[0]
        with self.lock:
            pending = self.pending.pop(state, None)
        if not pending or pending['expires'] < time.time():
            raise GoogleError('El inicio de sesión venció o no empezó en esta ventana de Lupa. Probá de nuevo.')
        if query.get('error') or not query.get('code'):
            raise GoogleError('No se concedió el acceso.')
        data = self.vault.load()
        cfg = data.get('client')
        tok = request(TOKEN_URL, {**cfg, 'code': query['code'][0], 'code_verifier': pending['verifier'],
                                  'redirect_uri': pending['redirect'], 'grant_type': 'authorization_code'})
        granted = set((tok.get('scope') or '').split())
        if granted and not set(SCOPES) <= granted:
            raise GoogleError('Faltan permisos: marcá las dos casillas (YouTube y YouTube Analytics) al iniciar sesión.')
        tok['expires_at'] = time.time() + int(tok.get('expires_in', 3600))
        found = request(DATA + 'channels?' + urllib.parse.urlencode(
            {'part': 'snippet,contentDetails,statistics', 'mine': 'true', 'maxResults': 50}),
            headers={'Authorization': 'Bearer ' + tok['access_token']}).get('items', [])
        if not found:
            raise GoogleError('Esa cuenta no tiene un canal de YouTube. Si administrás un canal de marca, elegilo en la '
                              'pantalla de Google «Elegir una cuenta o una cuenta de marca».')
        chans = data.setdefault('channels', {})
        for c in found:
            old = chans.get(c['id'], {})
            sn, stt = c.get('snippet', {}), c.get('statistics', {})
            chans[c['id']] = {
                'id': c['id'], 'title': sn.get('title'), 'handle': sn.get('customUrl'),
                'thumbnail': (sn.get('thumbnails', {}).get('default') or {}).get('url'),
                'subscribers': int(stt['subscriberCount']) if stt.get('subscriberCount') else None,
                'videos': int(stt['videoCount']) if stt.get('videoCount') else None,
                'uploads': c.get('contentDetails', {}).get('relatedPlaylists', {}).get('uploads'),
                'connected_at': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),
                'token': {**tok, 'refresh_token': tok.get('refresh_token') or old.get('token', {}).get('refresh_token')}}
        self.vault.save(data)
        return [c['id'] for c in found]

    def disconnect(self, cid):
        data = self.vault.load()
        c = data.get('channels', {}).pop(cid, None)
        if c is None:
            raise GoogleError('Ese canal no está conectado.')
        self.vault.save(data)
        tok = c.get('token', {}).get('refresh_token') or c.get('token', {}).get('access_token')
        if tok and not any(x.get('token', {}).get('refresh_token') == tok for x in data.get('channels', {}).values()):
            try:  # revocar en Google si ningún otro canal usa la misma sesión
                request('https://oauth2.googleapis.com/revoke', {'token': tok})
            except GoogleError:
                pass

    def token(self, cid):
        with self.lock:
            data = self.vault.load()
            c = data.get('channels', {}).get(cid)
            if not c:
                raise GoogleError('Ese canal no está conectado.')
            tok = c['token']
            if tok.get('expires_at', 0) < time.time() + 60:
                if not tok.get('refresh_token'):
                    raise GoogleError('La sesión venció: volvé a iniciar sesión.')
                new = request(TOKEN_URL, {**data['client'], 'grant_type': 'refresh_token',
                                          'refresh_token': tok['refresh_token']})
                tok.update(new, expires_at=time.time() + int(new.get('expires_in', 3600)))
                # la misma sesión puede cubrir varios canales (cuenta y canales de marca elegidos a la vez)
                for other in data['channels'].values():
                    if other['token'].get('refresh_token') == tok['refresh_token']:
                        other['token'] = dict(tok)
                self.vault.save(data)
            return tok['access_token']

    def any_token(self):
        """Token para consultas públicas de la Data API: el del canal preferido o el primero que responda."""
        ids = list(self.channel_ids())
        if self.prefer in ids:
            ids.remove(self.prefer)
            ids.insert(0, self.prefer)
        for cid in ids:
            try:
                return self.token(cid)
            except GoogleError:
                continue
        return None

    # ------------------------------------------------------------ datos
    def data(self, cid, endpoint, **params):
        return request(DATA + endpoint + '?' + urllib.parse.urlencode(params),
                       headers={'Authorization': 'Bearer ' + self.token(cid)})

    def videos(self, cid, page=None):
        """Subidas del canal (incluye ocultos y privados: la sesión es del propietario)."""
        ch = self.vault.load().get('channels', {}).get(cid)
        if not ch:
            raise GoogleError('Ese canal no está conectado.')
        args = {'part': 'contentDetails', 'playlistId': ch['uploads'], 'maxResults': 24}
        if page:
            args['pageToken'] = page
        pl = self.data(cid, 'playlistItems', **args)
        ids = [x['contentDetails']['videoId'] for x in pl.get('items', [])]
        items = []
        if ids:
            raw = self.data(cid, 'videos', part='snippet,contentDetails,statistics,status', id=','.join(ids)).get('items', [])
            by = {r['id']: r for r in raw}
            for vid in ids:
                r = by.get(vid)
                if not r:
                    continue
                sn, st = r['snippet'], r.get('statistics', {})
                items.append({'id': vid, 'title': sn.get('title'), 'published_at': sn.get('publishedAt'),
                              'privacy': r.get('status', {}).get('privacyStatus'),
                              'views': int(st['viewCount']) if st.get('viewCount') else None,
                              'duration': r.get('contentDetails', {}).get('duration'),
                              'thumbnail': (sn.get('thumbnails', {}).get('medium') or {}).get('url')})
        return {'items': items, 'next': pl.get('nextPageToken'), 'channel': {k: ch.get(k) for k in ('id', 'title')}}

    def analytics(self, cid, start, end, metrics, dimensions=None, filters=None, sort=None, max_results=None):
        params = {'ids': 'channel==' + cid, 'startDate': start, 'endDate': end, 'metrics': metrics}
        for k, v in (('dimensions', dimensions), ('filters', filters), ('sort', sort), ('maxResults', max_results)):
            if v:
                params[k] = v
        return rows(request(ANALYTICS + '?' + urllib.parse.urlencode(params),
                            headers={'Authorization': 'Bearer ' + self.token(cid)}))

    def owner_report(self, cid, video_id, published_at=None):
        """Analytics de un video del canal conectado, en el formato de owner_analytics.json de la skill."""
        today = dt.date.today()
        start = (published_at or '')[:10] or (today - dt.timedelta(days=365)).isoformat()
        end = today.isoformat()
        f = 'video==' + video_id
        out = {'channel_id': cid, 'video_id': video_id, 'period': {'start': start, 'end': end},
               'fetched_at': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'), 'errors': []}

        def safe(name, fn):
            try:
                return fn()
            except GoogleError as exc:
                out['errors'].append(f'{name}: {exc}')
                return None
        tot = safe('totales', lambda: self.analytics(
            cid, start, end, 'views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,'
                             'subscribersGained,likes,comments,shares', filters=f))
        out['video'] = tot[0] if tot else None

        def retention():
            try:
                return self.analytics(cid, start, end, 'audienceWatchRatio,relativeRetentionPerformance',
                                      'elapsedVideoTimeRatio', f + ';audienceType==ORGANIC')
            except GoogleError:
                return self.analytics(cid, start, end, 'audienceWatchRatio,relativeRetentionPerformance',
                                      'elapsedVideoTimeRatio', f)
        ret = safe('retención', retention) or []
        out['retention'] = [{'ratio': r.get('elapsedVideoTimeRatio'), 'watch': r.get('audienceWatchRatio'),
                             'relative': r.get('relativeRetentionPerformance')} for r in ret
                            if r.get('elapsedVideoTimeRatio') is not None]
        tr = safe('fuentes de tráfico', lambda: self.analytics(
            cid, start, end, 'views,estimatedMinutesWatched', 'insightTrafficSourceType', f, '-views')) or []
        out['traffic'] = [{'source': r['insightTrafficSourceType'], 'views': r.get('views'),
                           'minutes': r.get('estimatedMinutesWatched')} for r in tr if r.get('insightTrafficSourceType')]
        st = safe('términos de búsqueda', lambda: self.analytics(
            cid, start, end, 'views', 'insightTrafficSourceDetail', f + ';insightTrafficSourceType==YT_SEARCH',
            '-views', 25)) or []
        out['search_terms'] = [{'term': r['insightTrafficSourceDetail'], 'views': r.get('views')}
                               for r in st if r.get('insightTrafficSourceDetail')]
        sg = safe('videos que lo sugieren', lambda: self.analytics(
            cid, start, end, 'views', 'insightTrafficSourceDetail', f + ';insightTrafficSourceType==RELATED_VIDEO',
            '-views', 10)) or []
        out['suggested_from'] = [{'id': r['insightTrafficSourceDetail'], 'views': r.get('views'),
                                  'url': 'https://www.youtube.com/watch?v=' + r['insightTrafficSourceDetail']}
                                 for r in sg if r.get('insightTrafficSourceDetail')]
        # línea base: los videos con más vistas del canal en los últimos 12 meses
        bstart = (today - dt.timedelta(days=365)).isoformat()
        base = safe('línea base del canal', lambda: self.analytics(
            cid, bstart, end, 'views,averageViewPercentage,averageViewDuration', 'video', None, '-views', 50)) or []
        base = [r for r in base if r.get('video') and r['video'] != video_id and (r.get('views') or 0) >= 50]
        if len(base) >= 3:
            def med(k):
                vals = sorted(r[k] for r in base if r.get(k) is not None)
                return vals[len(vals) // 2] if vals else None
            out['channel_baseline'] = {'n': len(base), 'label': 'últimos 12 meses',
                                       'averageViewPercentage': med('averageViewPercentage'),
                                       'averageViewDuration': med('averageViewDuration')}
        return out
