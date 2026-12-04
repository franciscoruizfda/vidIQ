"""Official YouTube APIs. No scraping and no fabricated private metrics."""
import base64
import datetime as dt
import hashlib
import json
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from core import AppError, duration_seconds, report_rows

DATA = 'https://www.googleapis.com/youtube/v3/'
ANALYTICS = 'https://youtubeanalytics.googleapis.com/v2/reports'
SCOPES = ['https://www.googleapis.com/auth/youtube.readonly',
          'https://www.googleapis.com/auth/yt-analytics.readonly']


def request(url, payload=None, headers=None, form=False, method=None, timeout=90):
    heads = dict(headers or {})
    data = None
    if payload is not None:
        heads['Content-Type'] = 'application/x-www-form-urlencoded' if form else 'application/json'
        data = (urllib.parse.urlencode(payload) if form else json.dumps(payload)).encode()
    req = urllib.request.Request(url, data=data, headers=heads, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            body = response.read()
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        reasons = {400: 'consulta o configuración no admitida', 401: 'sesión vencida; reconectá el canal',
                   403: 'permisos, API deshabilitada o cuota insuficiente', 404: 'recurso no disponible',
                   429: 'límite de solicitudes alcanzado'}
        raise AppError(f'Google respondió {exc.code}: {reasons.get(exc.code, "servicio no disponible")}.') from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise AppError('No se pudo completar la conexión con Google. Revisá internet e intentá nuevamente.') from None


def channel_locator(text):
    text = text.strip()
    if text.startswith(('https://', 'http://')):
        url = urllib.parse.urlsplit(text)
        if url.hostname not in ('youtube.com', 'www.youtube.com', 'm.youtube.com'):
            raise AppError('Usá un enlace de youtube.com, un @handle o un ID UC…')
        path = urllib.parse.unquote(url.path).strip('/').split('/')
        if len(path) >= 2 and path[0] == 'channel':
            text = path[1]
        elif path and path[0].startswith('@'):
            text = path[0]
        elif len(path) >= 2 and path[0] == 'user':
            return {'forUsername': path[1]}
        else:
            raise AppError('Usá el enlace con @handle o /channel/UC… del canal.')
    if re.fullmatch(r'UC[\w-]{22}', text):
        return {'id': text}
    if text.startswith('@') and 2 <= len(text) <= 101 and not any(c in text for c in '/?# '):
        return {'forHandle': text}
    raise AppError('Ingresá un @handle o el enlace del canal, no el de un video.')


class YouTube:
    def __init__(self, store):
        self.store = store
        self.pending = {}
        self.lock = threading.RLock()

    def configure(self, document):
        cfg = document.get('installed', {}) if isinstance(document, dict) else {}
        if not cfg.get('client_id', '').endswith('.apps.googleusercontent.com') or not cfg.get('client_secret'):
            raise AppError('Importá el JSON de un cliente OAuth de tipo Aplicación de escritorio.')
        self.store.secret('oauth', {'client_id': cfg['client_id'], 'client_secret': cfg['client_secret']})

    def authorize_url(self, origin):
        cfg = self.store.secret('oauth')
        if not cfg:
            raise AppError('Primero importá el JSON de Google en Configuración.')
        state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
        redirect = origin + '/oauth/callback'
        with self.lock:
            self.pending = {k: v for k, v in self.pending.items() if v['expires'] > time.time()}
            self.pending[state] = dict(verifier=verifier, redirect=redirect, expires=time.time() + 600)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
        params = dict(client_id=cfg['client_id'], redirect_uri=redirect, response_type='code',
                      scope=' '.join(SCOPES), state=state, code_challenge=challenge,
                      code_challenge_method='S256', access_type='offline', prompt='consent select_account')
        return 'https://accounts.google.com/o/oauth2/v2/auth?' + urllib.parse.urlencode(params)

    def complete(self, query):
        state = query.get('state', [''])[0]
        with self.lock:
            pending = self.pending.pop(state, None)
        if not pending or pending['expires'] < time.time():
            raise AppError('La conexión venció o no se inició en esta aplicación. Volvé a conectar.')
        if 'error' in query or not query.get('code'):
            raise AppError('No se concedió el acceso al canal.')
        cfg = self.store.secret('oauth')
        tokens = request('https://oauth2.googleapis.com/token', {
            **cfg, 'code': query['code'][0], 'code_verifier': pending['verifier'],
            'redirect_uri': pending['redirect'], 'grant_type': 'authorization_code'}, form=True)
        granted = set(tokens.get('scope', '').split())
        if granted and not set(SCOPES).issubset(granted):
            raise AppError('Falta el permiso de lectura de YouTube o Analytics. Conectá nuevamente y habilitá ambos.')
        headers = {'Authorization': 'Bearer ' + tokens['access_token']}
        channels, page = [], None
        while True:
            params = dict(part='snippet,contentDetails,statistics', mine='true', maxResults=50)
            if page:
                params['pageToken'] = page
            data = request(DATA + 'channels?' + urllib.parse.urlencode(params), headers=headers)
            channels.extend(data.get('items', []))
            page = data.get('nextPageToken')
            if not page:
                break
        if not channels:
            raise AppError('Google no devolvió un canal para esa cuenta. Elegí la cuenta o canal de marca correcto.')
        tokens['expires_at'] = time.time() + tokens.get('expires_in', 3600)
        for channel in channels:
            cid = channel['id']
            old = self.store.secret('token:' + cid) or {}
            credential = {**tokens, 'refresh_token': tokens.get('refresh_token', old.get('refresh_token')), 'oauth_client': cfg}
            self.store.secret('token:' + cid, credential)
            self.save_channel(channel, 'owned')
        return [c['id'] for c in channels]

    def token(self, cid):
        with self.lock:
            token = self.store.secret('token:' + cid)
            if not token:
                raise AppError('Reconectá este canal para acceder a sus estadísticas.')
            if token.get('expires_at', 0) < time.time() + 60:
                if not token.get('refresh_token'):
                    raise AppError('La sesión venció. Reconectá el canal.')
                cfg = token.get('oauth_client') or self.store.secret('oauth')
                new = request('https://oauth2.googleapis.com/token', {**cfg, 'grant_type': 'refresh_token',
                              'refresh_token': token['refresh_token']}, form=True)
                token.update(new)
                token['expires_at'] = time.time() + new.get('expires_in', 3600)
                self.store.secret('token:' + cid, token)
            return token['access_token']

    def data(self, endpoint, params, cid=None):
        headers = {}
        if cid:
            headers['Authorization'] = 'Bearer ' + self.token(cid)
        else:
            cfg = self.store.secret('keys') or {}
            key = cfg.get('youtube_key')
            if key:
                headers['X-Goog-Api-Key'] = key
            else:
                owned = next((c for c in self.store.all('channel') if c['mode'] == 'owned'), None)
                if not owned:
                    raise AppError('Conectá un canal propio o guardá una API key de YouTube para consultar canales públicos.')
                headers['Authorization'] = 'Bearer ' + self.token(owned['id'])
        return request(DATA + endpoint + '?' + urllib.parse.urlencode(params), headers=headers)

    def save_channel(self, raw, mode):
        old = self.store.get('channel', raw['id'], {})
        obj = {**old, 'id': raw['id'], 'title': raw['snippet']['title'], 'mode': mode,
               'thumbnail': raw['snippet'].get('thumbnails', {}).get('default', {}).get('url'),
               'playlist': raw.get('contentDetails', {}).get('relatedPlaylists', {}).get('uploads'),
               'statistics': raw.get('statistics', {})}
        self.store.put('channel', obj['id'], obj)
        return obj

    def add_public(self, locator):
        result = self.data('channels', {**channel_locator(locator), 'part': 'snippet,contentDetails,statistics'})
        if not result.get('items'):
            raise AppError('No se encontró ese canal.')
        raw = result['items'][0]
        old = self.store.get('channel', raw['id'])
        return self.save_channel(raw, old['mode'] if old else 'public')

    def analytics(self, cid, start, end, metrics, dimensions=None, video=None):
        params = dict(ids='channel==' + cid, startDate=start, endDate=end, metrics=metrics)
        if dimensions:
            params['dimensions'] = dimensions
        if video:
            params['filters'] = 'video==' + video
        return request(ANALYTICS + '?' + urllib.parse.urlencode(params),
                       headers={'Authorization': 'Bearer ' + self.token(cid)})

    def sync(self, cid, days, update):
        channel = self.store.get('channel', cid)
        if not channel:
            raise AppError('No se encontró el canal.')
        if channel['mode'] == 'disconnected':
            raise AppError('Reconectá este canal para actualizar su historial autorizado.')
        auth = cid if channel['mode'] == 'owned' else None
        latest = self.data('channels', {'id': cid, 'part': 'snippet,contentDetails,statistics'}, auth)
        if not latest.get('items'):
            raise AppError('El canal dejó de estar disponible.')
        channel = self.save_channel(latest['items'][0], channel['mode'])
        # Calendar-day windows, not "first N days". Leave 3 days for reporting latency.
        end = dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=3)
        start = end - dt.timedelta(days=days - 1)
        period = {'start': start.isoformat(), 'end': end.isoformat(), 'days': days,
                  'basis': 'Días de informe de YouTube; ventana común, no primeros días desde publicación'}
        ids, page, skipped = [], None, 0
        while True:
            update(f'Leyendo catálogo: {len(ids)} videos encontrados')
            args = dict(part='contentDetails', playlistId=channel['playlist'], maxResults=50)
            if page:
                args['pageToken'] = page
            result = self.data('playlistItems', args, auth)
            ids.extend(x['contentDetails']['videoId'] for x in result.get('items', []))
            page = result.get('nextPageToken')
            if not page:
                break
        ids = list(dict.fromkeys(ids))
        fetched = set()
        for i in range(0, len(ids), 50):
            update('Guardando títulos, miniaturas y estadísticas disponibles', i, len(ids))
            result = self.data('videos', dict(part='snippet,contentDetails,statistics,status,liveStreamingDetails',
                                              id=','.join(ids[i:i + 50])), auth)
            skipped += len(ids[i:i + 50]) - len(result.get('items', []))
            for raw in result.get('items', []):
                fetched.add(raw['id'])
                sn = raw['snippet']
                previous = self.store.get('video', raw['id'], {})
                obj = {**previous, 'id': raw['id'], 'channel_id': cid, 'title': sn['title'],
                       'description': sn.get('description', ''), 'published': sn['publishedAt'],
                       'thumbnail': sn.get('thumbnails', {}).get('medium', {}).get('url'),
                       'duration': duration_seconds(raw['contentDetails'].get('duration')),
                       'live': bool(raw.get('liveStreamingDetails')),
                       'privacy': raw.get('status', {}).get('privacyStatus'),
                       'statistics': raw.get('statistics', {}), 'captured_at': time.time(), 'available': True}
                self.store.put('video', obj['id'], obj)
        for old in self.store.all('video'):
            if old['channel_id'] == cid and old['id'] not in fetched:
                old['available'] = False
                self.store.put('video', old['id'], old)
        warnings = []
        videos = [self.store.get('video', vid) for vid in ids if vid in fetched]
        videos = [v for v in videos if v]
        if auth:
            for i, vid in enumerate(videos):
                update(f'Estadísticas {i + 1}/{len(videos)}: {vid["title"][:70]}', i, len(videos))
                try:
                    stats = self.analytics(cid, period['start'], period['end'],
                        'views,engagedViews,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,comments,shares,subscribersGained', video=vid['id'])
                    rows = report_rows(stats)
                    vid['analytics'] = {'period': period, 'metrics': rows[0] if rows else None,
                                        'status': 'ok' if rows else 'no_data', 'fetched_at': time.time()}
                except AppError as exc:
                    vid['analytics'] = {'period': period, 'status': 'error', 'error': str(exc)}
                    warnings.append({'video': vid['id'], 'error': str(exc)})
                self.store.put('video', vid['id'], vid)
                if len(warnings) >= 3:
                    raise AppError('Se guardó el catálogo, pero fallaron tres consultas de Analytics. Revisá permisos/cuota y volvé a sincronizar.')
            audience = {'period': period}
            for dim in ['country', 'insightTrafficSourceType']:
                update('Consultando procedencia de la audiencia')
                try:
                    audience[dim] = report_rows(self.analytics(cid, period['start'], period['end'], 'views,estimatedMinutesWatched', dim))
                except AppError as exc:
                    audience[dim] = {'error': str(exc)}
            channel['audience'] = audience
        channel.update(last_sync=time.time(), period=period, catalog_count=len(ids), unavailable=skipped, warnings=warnings)
        self.store.put('channel', cid, channel)
        return {'channel_id': cid, 'videos': len(videos), 'unavailable': skipped, 'warnings': warnings}

    def retention(self, video_id):
        video = self.store.get('video', video_id)
        if not video:
            raise AppError('Video no encontrado.')
        channel = self.store.get('channel', video['channel_id'])
        if channel['mode'] != 'owned':
            raise AppError('La retención requiere autorización del propietario de este canal.')
        period = video.get('analytics', {}).get('period') or channel.get('period')
        if not period:
            raise AppError('Sincronizá primero las estadísticas del canal.')
        result = self.analytics(channel['id'], period['start'], period['end'],
                                'audienceWatchRatio,relativeRetentionPerformance', 'elapsedVideoTimeRatio', video_id)
        video['retention'] = {'period': period, 'rows': report_rows(result), 'fetched_at': time.time()}
        self.store.put('video', video_id, video)
        return video['retention']
