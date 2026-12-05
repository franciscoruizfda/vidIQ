"""Utilidades compartidas: obtención de datos públicos de YouTube y lectura de transcripciones.

Solo usa la biblioteca estándar de Python. Backends, en este orden:
  1. YouTube Data API v3 si existe la variable YOUTUBE_API_KEY (oficial, recomendada).
  2. yt-dlp si está instalado (módulo de Python o comando), para metadatos y subtítulos públicos.
  3. oEmbed público de YouTube (solo título, canal y miniatura).
Nunca pide contraseñas ni accede a estadísticas privadas.
"""
import datetime as dt
import html
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

API = 'https://www.googleapis.com/youtube/v3/'
UA = 'Mozilla/5.0 (compatible; video-strategist-skill/1.0)'
# Idioma de títulos y descripciones. Muchos creadores cargan traducciones de sus títulos y YouTube muestra la del
# idioma de quien mira; yt-dlp pide inglés si no se le indica otro. Con esto se ven como en YouTube en español.
META_LANG = os.environ.get('LUPA_LANG') or 'es'


class FetchError(Exception):
    pass


def log(*args):
    print(*args, file=sys.stderr)


# ---------------------------------------------------------------- red

def http_get(url, timeout=30, raw=False):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'es,en;q=0.8'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read()
    except urllib.error.HTTPError as exc:
        raise FetchError(f'HTTP {exc.code} en {urllib.parse.urlsplit(url).netloc}') from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise FetchError(f'Sin conexión con {urllib.parse.urlsplit(url).netloc}: {exc}') from None
    return body if raw else body.decode('utf-8', 'replace')


def http_json(url, timeout=30):
    return json.loads(http_get(url, timeout))


def api_key():
    return os.environ.get('YOUTUBE_API_KEY', '').strip() or None


# Una app que tiene sesión de Google iniciada puede registrar aquí una función que
# devuelva el encabezado Authorization: la Data API funciona igual con OAuth que con clave.
AUTH_PROVIDER = None


def api_ready():
    return bool(api_key() or AUTH_PROVIDER)


def api(endpoint, **params):
    key = api_key()
    headers = {'User-Agent': UA}
    if key:
        params['key'] = key
    elif AUTH_PROVIDER:
        headers['Authorization'] = AUTH_PROVIDER()
    else:
        raise FetchError('Falta YOUTUBE_API_KEY')
    url = API + endpoint + '?' + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as resp:
            return json.loads(resp.read().decode('utf-8', 'replace'))
    except urllib.error.HTTPError as exc:
        raise FetchError(f'HTTP {exc.code} en la API de YouTube') from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise FetchError(f'Sin conexión con la API de YouTube: {exc}') from None


# ---------------------------------------------------------------- InnerTube (la API interna de la web)
# Se usa como un visitante anónimo más: búsqueda pública. Cada consulta es una visita
# nueva, sin cookies, por eso sirve para ver qué variante de una prueba A/B le toca a cada uno.

BROWSER_UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) '
              'Chrome/131.0 Safari/537.36')
WEB_CLIENT = {'clientName': 'WEB', 'clientVersion': '2.20241201.00.00'}


def innertube(endpoint, payload, hl='es', gl=None, timeout=30):
    client = dict(WEB_CLIENT, hl=hl or 'es')
    if gl:
        client['gl'] = gl.upper()
    body = json.dumps(dict(payload, context={'client': client})).encode()
    req = urllib.request.Request(f'https://www.youtube.com/youtubei/v1/{endpoint}?prettyPrint=false', data=body,
                                 headers={'User-Agent': BROWSER_UA, 'Content-Type': 'application/json',
                                          'Accept-Language': f'{hl or "es"},en;q=0.5'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode('utf-8', 'replace'))
    except urllib.error.HTTPError as exc:
        raise FetchError(f'HTTP {exc.code} en youtube.com') from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise FetchError(f'Sin conexión con youtube.com: {exc}') from None


def _walk(obj, key):
    if isinstance(obj, dict):
        if key in obj:
            yield obj[key]
        for v in obj.values():
            yield from _walk(v, key)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v, key)


def _text(node):
    if not node:
        return ''
    if 'simpleText' in node:
        return node['simpleText']
    return ''.join(r.get('text', '') for r in node.get('runs', []))


UNITS = {'second': 1 / 86400, 'segundo': 1 / 86400, 'minute': 1 / 1440, 'minuto': 1 / 1440, 'hour': 1 / 24,
         'hora': 1 / 24, 'day': 1, 'día': 1, 'dia': 1, 'week': 7, 'semana': 7, 'month': 30.4, 'mes': 30.4,
         'year': 365, 'año': 365, 'ano': 365}


def relative_days(text):
    """«hace 3 meses», «2 years ago», «Transmitido hace 5 días» → días aproximados."""
    m = re.search(r'(\d+)\s*(second|segundo|minute|minuto|hour|hora|day|d[ií]a|week|semana|month|mes|year|a[ñn]o)',
                  (text or '').lower())
    return int(m.group(1)) * UNITS[m.group(2)] if m else None


def count_text(text):
    """«1.234.567 vistas», «1,234,567 views», «Sin vistas» → entero. Ignora formatos compactos."""
    text = (text or '').strip()
    if not text:
        return None
    if re.match(r'(sin|no)\s', text, re.I):
        return 0
    m = re.match(r'([\d.,\s ]+)', text)
    if not m:
        return None
    digits = re.sub(r'\D', '', m.group(1))
    return int(digits) if digits else None


def from_renderer(r):
    vid = r.get('videoId')
    item = blank(vid)
    owner = (r.get('ownerText') or r.get('longBylineText') or {}).get('runs') or [{}]
    thumbs = (r.get('thumbnail') or {}).get('thumbnails') or []
    days = relative_days(_text(r.get('publishedTimeText')))
    item.update(title=_text(r.get('title')), channel_title=owner[0].get('text'),
                channel_id=(owner[0].get('navigationEndpoint') or {}).get('browseEndpoint', {}).get('browseId'),
                views=count_text(_text(r.get('viewCountText'))),
                duration_s=parse_ts(_text(r.get('lengthText'))) if re.fullmatch(r'[\d:]+', _text(r.get('lengthText'))) else None,
                published_at=(now_utc() - dt.timedelta(days=days)).isoformat(timespec='seconds') if days is not None else None,
                thumbnail_url=thumbs[-1]['url'] if thumbs else f'https://i.ytimg.com/vi/{vid}/hqdefault.jpg',
                source='youtube.com (búsqueda pública)')
    item['published_approx'] = _text(r.get('publishedTimeText')) or None
    return item


SEARCH_RELEVANCE = 'EgIQAQ%3D%3D'  # solo videos, por relevancia
SEARCH_THIS_YEAR = 'EgQIBRAB'      # solo videos subidos este año, por relevancia
SEARCH_NEWEST = 'CAISAhAB'         # solo videos, los más nuevos primero


def innertube_search(query, hl='es', gl=None, only_videos=True, params=None):
    """Primera página de resultados de búsqueda (≈20 videos) como los ve un visitante anónimo."""
    payload = {'query': query}
    if params or only_videos:
        payload['params'] = params or SEARCH_RELEVANCE  # filtro «Videos» (y orden o fecha, si se pide)
    data = innertube('search', payload, hl, gl)
    out, seen = [], set()
    for r in _walk(data, 'videoRenderer'):
        if r.get('videoId') and r['videoId'] not in seen:
            seen.add(r['videoId'])
            out.append(from_renderer(r))
    return out, data


# ---------------------------------------------------------------- identificadores

def video_id(text):
    text = text.strip()
    if re.fullmatch(r'[\w-]{11}', text):
        return text
    url = urllib.parse.urlsplit(text if '://' in text else 'https://' + text)
    host = (url.hostname or '').lower()
    if host.endswith('youtu.be'):
        cand = url.path.strip('/').split('/')[0]
    elif 'youtube' in host:
        query = urllib.parse.parse_qs(url.query)
        if 'v' in query:
            cand = query['v'][0]
        else:
            parts = url.path.strip('/').split('/')
            cand = parts[1] if len(parts) > 1 and parts[0] in ('shorts', 'live', 'embed', 'v') else ''
    else:
        cand = ''
    if not re.fullmatch(r'[\w-]{11}', cand or ''):
        raise FetchError(f'No reconozco un ID de video en: {text}')
    return cand


def channel_ref(text):
    """Devuelve ('id', UC...) | ('handle', '@x') | ('user', name) | ('url', url)."""
    text = text.strip()
    if re.fullmatch(r'UC[\w-]{22}', text):
        return 'id', text
    if text.startswith('@'):
        return 'handle', text
    url = urllib.parse.urlsplit(text if '://' in text else 'https://' + text)
    parts = [p for p in urllib.parse.unquote(url.path).split('/') if p]
    if parts and parts[0] == 'channel' and len(parts) > 1:
        return 'id', parts[1]
    if parts and parts[0].startswith('@'):
        return 'handle', parts[0]
    if parts and parts[0] in ('user', 'c') and len(parts) > 1:
        return 'user', parts[1]
    return 'url', text


# ---------------------------------------------------------------- formatos

def iso_duration(value):
    m = re.fullmatch(r'P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?', value or '')
    if not m:
        return None
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def hms(seconds):
    if seconds is None:
        return 'n/d'
    seconds = int(round(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f'{h}:{m:02d}:{s:02d}' if h else f'{m}:{s:02d}'


def parse_ts(text):
    parts = [int(p) for p in text.split(':')]
    total = 0
    for p in parts:
        total = total * 60 + p
    return total


def now_utc():
    return dt.datetime.now(dt.timezone.utc)


def parse_date(value):
    if not value:
        return None
    value = str(value)
    if re.fullmatch(r'\d{8}', value):
        return dt.datetime.strptime(value, '%Y%m%d').replace(tzinfo=dt.timezone.utc)
    try:
        d = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- normalización

FIELDS = ['id', 'url', 'title', 'description', 'tags', 'channel_id', 'channel_title', 'channel_handle',
          'channel_subscribers', 'published_at', 'duration_s', 'views', 'likes', 'comments',
          'category', 'language', 'audio_language', 'captions', 'live', 'made_for_kids',
          'thumbnail_url', 'chapters', 'topics', 'source', 'fetched_at']


def blank(vid):
    item = {k: None for k in FIELDS}
    item.update(id=vid, url=f'https://www.youtube.com/watch?v={vid}', tags=[], chapters=[], topics=[],
                fetched_at=now_utc().isoformat(timespec='seconds'))
    return item


CATEGORIES = {'1': 'Cine y animación', '2': 'Autos y vehículos', '10': 'Música', '15': 'Mascotas y animales',
              '17': 'Deportes', '19': 'Viajes y eventos', '20': 'Videojuegos', '22': 'Personas y blogs',
              '23': 'Comedia', '24': 'Entretenimiento', '25': 'Noticias y política', '26': 'Consejos y estilo',
              '27': 'Educación', '28': 'Ciencia y tecnología', '29': 'ONG y activismo'}


def from_api(raw):
    sn, st, cd = raw.get('snippet', {}), raw.get('statistics', {}), raw.get('contentDetails', {})
    item = blank(raw['id'])
    thumbs = sn.get('thumbnails', {})
    best = next((thumbs[k]['url'] for k in ('maxres', 'standard', 'high', 'medium', 'default') if k in thumbs), None)
    item.update(title=sn.get('title'), description=sn.get('description', ''), tags=sn.get('tags', []),
                channel_id=sn.get('channelId'), channel_title=sn.get('channelTitle'),
                published_at=sn.get('publishedAt'), duration_s=iso_duration(cd.get('duration')),
                views=to_int(st.get('viewCount')), likes=to_int(st.get('likeCount')),
                comments=to_int(st.get('commentCount')),
                category=CATEGORIES.get(sn.get('categoryId'), sn.get('categoryId')),
                language=sn.get('defaultLanguage'), audio_language=sn.get('defaultAudioLanguage'),
                captions=cd.get('caption') == 'true', live=sn.get('liveBroadcastContent') not in (None, 'none'),
                made_for_kids=raw.get('status', {}).get('madeForKids'), thumbnail_url=best,
                topics=[t.rsplit('/', 1)[-1].replace('_', ' ') for t in raw.get('topicDetails', {}).get('topicCategories', [])],
                source='youtube-data-api')
    return item


def from_ytdlp(info):
    item = blank(info['id'])
    ts = info.get('timestamp')
    published = (dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat() if ts
                 else (parse_date(info.get('upload_date')) or None))
    if isinstance(published, dt.datetime):
        published = published.isoformat()
    item.update(title=info.get('title'), description=info.get('description') or '', tags=info.get('tags') or [],
                channel_id=info.get('channel_id'), channel_title=info.get('channel') or info.get('uploader'),
                channel_handle=info.get('uploader_id') if str(info.get('uploader_id', '')).startswith('@') else None,
                channel_subscribers=info.get('channel_follower_count'), published_at=published,
                duration_s=info.get('duration'), views=info.get('view_count'), likes=info.get('like_count'),
                comments=info.get('comment_count'),
                category=(info.get('categories') or [None])[0], language=info.get('language'),
                captions=bool(info.get('subtitles')), live=bool(info.get('is_live') or info.get('was_live')),
                thumbnail_url=info.get('thumbnail'),
                chapters=[{'start': c.get('start_time'), 'end': c.get('end_time'), 'title': c.get('title')}
                          for c in info.get('chapters') or []],
                source='yt-dlp')
    item['_caption_tracks'] = {
        'manual': {k: v for k, v in (info.get('subtitles') or {}).items()},
        'auto': {k: v for k, v in (info.get('automatic_captions') or {}).items()},
    }
    return item


# ---------------------------------------------------------------- yt-dlp

def ytdlp_available():
    try:
        import yt_dlp  # noqa: F401
        return 'module'
    except ImportError:
        return 'cli' if shutil.which('yt-dlp') else None


def ytdlp_info(url, flat=False, approx_dates=False):
    """approx_dates: en listas planas de canal, pedir la fecha aproximada («hace 3 semanas») sin abrir cada video."""
    mode = ytdlp_available()
    if not mode:
        raise FetchError('yt-dlp no está instalado (pip install yt-dlp)')
    xargs = {'youtube': {'lang': [META_LANG]}}
    if approx_dates:
        xargs['youtubetab'] = {'approximate_date': ['']}
    if mode == 'module':
        import yt_dlp
        opts = {'quiet': True, 'no_warnings': True, 'skip_download': True, 'extractor_args': xargs}
        if flat:
            opts['extract_flat'] = 'in_playlist'
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                return ydl.sanitize_info(ydl.extract_info(url, download=False))
        except Exception as exc:  # yt-dlp lanza tipos propios
            raise FetchError(f'yt-dlp no pudo leer {url}: {str(exc)[:200]}') from None
    cmd = ['yt-dlp', '-J', '--skip-download', '--no-warnings', '--extractor-args', f'youtube:lang={META_LANG}']
    cmd += (['--flat-playlist'] if flat else []) + (['--extractor-args', 'youtubetab:approximate_date'] if approx_dates else []) + [url]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    except subprocess.TimeoutExpired:
        raise FetchError('yt-dlp tardó demasiado') from None
    if out.returncode:
        raise FetchError(f'yt-dlp falló: {out.stderr.strip()[:200]}')
    return json.loads(out.stdout)


# ---------------------------------------------------------------- video

def fetch_video(text):
    vid = video_id(text)
    errors = []
    item = None
    if api_ready():
        try:
            data = api('videos', part='snippet,contentDetails,statistics,status,topicDetails', id=vid)
            if not data.get('items'):
                raise FetchError('El video no existe, es privado o fue eliminado')
            item = from_api(data['items'][0])
            ch = api('channels', part='statistics,snippet', id=item['channel_id']).get('items', [])
            if ch:
                stats = ch[0].get('statistics', {})
                item['channel_subscribers'] = None if stats.get('hiddenSubscriberCount') else to_int(stats.get('subscriberCount'))
                item['channel_handle'] = ch[0].get('snippet', {}).get('customUrl')
                item['_channel_videos'] = to_int(stats.get('videoCount'))
                item['_channel_views'] = to_int(stats.get('viewCount'))
        except FetchError as exc:
            errors.append(f'API: {exc}')
            item = None
    if ytdlp_available():
        try:
            info = ytdlp_info(f'https://www.youtube.com/watch?v={vid}')
            extra = from_ytdlp(info)
            if item is None:
                item = extra
            else:  # la API no da capítulos ni pistas de subtítulos: completarlos
                item['chapters'] = extra['chapters']
                item['_caption_tracks'] = extra['_caption_tracks']
                item['channel_subscribers'] = item['channel_subscribers'] or extra['channel_subscribers']
                item['source'] += '+yt-dlp'
        except FetchError as exc:
            errors.append(f'yt-dlp: {exc}')
    if item is None:
        try:
            emb = http_json('https://www.youtube.com/oembed?format=json&url=' +
                            urllib.parse.quote(f'https://www.youtube.com/watch?v={vid}'))
            item = blank(vid)
            item.update(title=emb.get('title'), channel_title=emb.get('author_name'),
                        thumbnail_url=f'https://i.ytimg.com/vi/{vid}/maxresdefault.jpg', source='oembed (parcial)')
        except FetchError as exc:
            errors.append(f'oEmbed: {exc}')
    if item is None:
        raise FetchError('No se pudo obtener el video. ' + ' | '.join(errors))
    if not item['chapters']:
        item['chapters'] = chapters_from_description(item.get('description') or '', item.get('duration_s'))
    item['_errors'] = errors
    return item


def best_thumbnail(item, dest):
    vid = item['id']
    candidates = [item.get('thumbnail_url')] + [f'https://i.ytimg.com/vi/{vid}/{n}.jpg'
                                                for n in ('maxresdefault', 'sddefault', 'hqdefault')]
    for url in filter(None, candidates):
        try:
            data = http_get(url, raw=True)
        except FetchError:
            continue
        if len(data) > 2000:  # maxres inexistente devuelve un gris diminuto
            with open(dest, 'wb') as fh:
                fh.write(data)
            return url
    return None


# ---------------------------------------------------------------- subtítulos

def pick_track(tracks, langs):
    """Devuelve (tipo, idioma, url, ext) priorizando subtítulos manuales en los idiomas pedidos."""
    for kind in ('manual', 'auto'):
        available = tracks.get(kind) or {}
        order = [l for l in langs if l in available]
        order += [l for l in available if any(l.startswith(p + '-') for p in langs) and l not in order]
        if kind == 'auto':
            # el original autogenerado termina en -orig; con doblaje automático hay varios
            # (ar-orig, en-orig, es-orig…): primero el del idioma pedido, después cualquiera
            origs = [l for l in available if l.endswith('-orig')]
            mine = [f'{p}-orig' for p in langs if f'{p}-orig' in available]
            order = mine + [l for l in order if l not in mine] + ([] if mine or order else origs)
        for lang in order:
            formats = {f.get('ext'): f.get('url') for f in available[lang]}
            for ext in ('json3', 'vtt', 'srv1', 'ttml'):
                if formats.get(ext):
                    return kind, lang, formats[ext], ext
    return None


def fetch_transcript(item, langs=('es', 'en')):
    tracks = item.get('_caption_tracks') or {}
    choice = pick_track(tracks, list(langs))
    if not choice:
        return None, None
    kind, lang, url, ext = choice
    raw = http_get(url)
    segments = parse_transcript(raw, ext)
    return segments, {'kind': 'manual' if kind == 'manual' else 'automático', 'lang': lang, 'format': ext}


def _clean(text):
    text = html.unescape(re.sub(r'<[^>]+>', '', text))
    text = re.sub(r'\[[^\]]{1,30}\]', ' ', text)  # [música], [aplausos], [Music]
    return re.sub(r'\s+', ' ', text).strip()


def _ts(value):
    value = value.replace(',', '.')
    parts = value.split(':')
    total = 0.0
    for p in parts:
        total = total * 60 + float(p)
    return total


def parse_transcript(raw, fmt=None):
    """Convierte json3, VTT, SRT o texto en [{'start': s, 'end': s, 'text': str}]."""
    raw = raw.lstrip('\ufeff')
    fmt = fmt or ('json3' if raw.lstrip().startswith('{') else 'vtt' if raw.startswith('WEBVTT')
                  else 'srt' if re.search(r'^\d+\s*\n\d\d:\d\d:\d\d,\d+ -->', raw, re.M) else 'txt')
    segs = []
    if fmt == 'json3':
        data = json.loads(raw)
        for ev in data.get('events', []):
            text = ''.join(s.get('utf8', '') for s in ev.get('segs') or [])
            if text.strip():
                start = ev.get('tStartMs', 0) / 1000
                segs.append({'start': start, 'end': start + ev.get('dDurationMs', 0) / 1000, 'text': _clean(text)})
    elif fmt in ('vtt', 'srt'):
        blocks = re.split(r'\n\s*\n', raw.replace('\r', ''))
        last = ''
        for block in blocks:
            m = re.search(r'(\d*:?\d\d:\d\d[.,]\d+)\s*-->\s*(\d*:?\d\d:\d\d[.,]\d+)', block)
            if not m:
                continue
            lines = block[m.end():].split('\n')[1:]
            text = _clean(' '.join(lines))
            if not text:
                continue
            # los VTT autogenerados repiten la línea anterior (subtítulos «rodantes»)
            if last and text.startswith(last):
                text = text[len(last):].strip()
            if not text or text == last:
                continue
            last = _clean(lines[-1]) if lines else text
            segs.append({'start': _ts(m.group(1)), 'end': _ts(m.group(2)), 'text': text})
    else:
        # texto plano, con o sin marcas. Admite lo que se copia de «Mostrar transcripción»:
        # «0:11» en una línea, «11 segundos» (texto accesible) en otra y el texto después.
        spoken = re.compile(r'^\d+\s+(segundos?|minutos?|horas?|seconds?|minutes?|hours?)(,?\s+(y|and)?\s*\d+\s+\w+)*$', re.I)
        pending = None
        for line in raw.splitlines():
            line = line.strip()
            if not line or spoken.match(line) or line.lower() in ('transcripción', 'transcript', 'buscar en transcripción',
                                                                    'search in video', 'search transcript'):
                continue
            m = re.match(r'\[?((?:\d+:)?\d{1,2}:\d{2})\]?\s*[-–]?\s*(.*)', line)
            if m and not m.group(2).strip():
                pending = parse_ts(m.group(1))
            elif m:
                segs.append({'start': parse_ts(m.group(1)), 'end': None, 'text': _clean(m.group(2))})
                pending = None
            elif pending is not None and segs and segs[-1]['start'] == pending:
                segs[-1]['text'] += ' ' + _clean(line)
            else:
                segs.append({'start': pending, 'end': None, 'text': _clean(line)})
        segs = [s for s in segs if s['text']]
        for a, b in zip(segs, segs[1:]):
            if a['start'] is not None and b['start'] is not None:
                a['end'] = b['start']
    return segs


# ---------------------------------------------------------------- capítulos

TS_LINE = re.compile(r'^\s*[\(\[]?((?:\d{1,2}:)?\d{1,2}:\d{2})[\)\]]?\s*[-–—:|·]?\s*(.+?)\s*$')


def chapters_from_description(desc, duration=None):
    chapters = []
    for line in (desc or '').splitlines():
        m = TS_LINE.match(line)
        if m:
            chapters.append({'start': parse_ts(m.group(1)), 'end': None, 'title': m.group(2)})
    for a, b in zip(chapters, chapters[1:]):
        a['end'] = b['start']
    if chapters:
        chapters[-1]['end'] = duration
    return chapters


# ---------------------------------------------------------------- canal y búsqueda

def flat_entry(e):
    item = blank(e.get('id'))
    item.update(title=e.get('title'), duration_s=e.get('duration'), views=e.get('view_count'),
                channel_id=e.get('channel_id'), channel_title=e.get('channel') or e.get('uploader'),
                published_at=(parse_date(e.get('upload_date')).isoformat() if e.get('upload_date') else None),
                thumbnail_url=f"https://i.ytimg.com/vi/{e.get('id')}/hqdefault.jpg", source='yt-dlp (lista)')
    if e.get('timestamp'):
        item['published_at'] = dt.datetime.fromtimestamp(e['timestamp'], dt.timezone.utc).isoformat()
    return item


def api_videos(ids):
    out = []
    for i in range(0, len(ids), 50):
        data = api('videos', part='snippet,contentDetails,statistics', id=','.join(ids[i:i + 50]))
        out += [from_api(v) for v in data.get('items', [])]
    return out


def fetch_channel_videos(ref, limit=50, include_shorts=False):
    kind, value = channel_ref(ref)
    if api_ready():
        params = {'part': 'snippet,contentDetails,statistics'}
        if kind == 'id':
            params['id'] = value
        elif kind == 'handle':
            params['forHandle'] = value
        elif kind == 'user':
            params['forUsername'] = value
        else:
            raise FetchError('Con la API usá @handle o /channel/UC…')
        ch = api('channels', **params).get('items', [])
        if not ch:
            raise FetchError('Canal no encontrado')
        ch = ch[0]
        uploads = ch['contentDetails']['relatedPlaylists']['uploads']
        ids, token = [], None
        want = limit if include_shorts else min(limit * 3, 300)  # los Shorts se descartan después
        while len(ids) < want:
            page = api('playlistItems', part='contentDetails', playlistId=uploads, maxResults=50,
                       **({'pageToken': token} if token else {}))
            ids += [i['contentDetails']['videoId'] for i in page.get('items', [])]
            token = page.get('nextPageToken')
            if not token:
                break
        videos = api_videos(ids[:want])
        stats = ch.get('statistics', {})
        meta = {'id': ch['id'], 'title': ch['snippet'].get('title'), 'handle': ch['snippet'].get('customUrl'),
                'description': ch['snippet'].get('description'), 'created_at': ch['snippet'].get('publishedAt'),
                'country': ch['snippet'].get('country'),
                'subscribers': None if stats.get('hiddenSubscriberCount') else to_int(stats.get('subscriberCount')),
                'total_views': to_int(stats.get('viewCount')), 'video_count': to_int(stats.get('videoCount')),
                'source': 'youtube-data-api'}
        if not include_shorts:
            videos = [v for v in videos if (v['duration_s'] or 0) > 180 or v['duration_s'] is None]
        return meta, videos[:limit]
    base = {'id': f'https://www.youtube.com/channel/{value}', 'handle': f'https://www.youtube.com/{value}',
            'user': f'https://www.youtube.com/user/{value}', 'url': value}[kind]
    # la pestaña «Videos» ya deja afuera los Shorts; la de Shorts solo se suma si se pide
    info = ytdlp_info(base.rstrip('/') + '/videos', flat=True, approx_dates=True)
    entries = [e for e in info.get('entries') or [] if e.get('id')][:limit + 20]
    if include_shorts:
        try:
            short = ytdlp_info(base.rstrip('/') + '/shorts', flat=True, approx_dates=True)
            entries += [e for e in short.get('entries') or [] if e.get('id')][:limit]
        except FetchError:
            pass
    videos = [flat_entry(e) for e in entries]
    for v in videos:
        v['date_approx'] = bool(v['published_at'])
    if not include_shorts:
        videos = [v for v in videos if v['duration_s'] is None or v['duration_s'] > 180]
    videos.sort(key=lambda v: v['published_at'] or '', reverse=True)
    videos = videos[:limit]
    meta = {'id': info.get('channel_id'), 'title': info.get('channel') or info.get('title'),
            'handle': info.get('uploader_id'), 'description': info.get('description'),
            'subscribers': info.get('channel_follower_count'), 'source': 'yt-dlp (lista plana)'}
    for v in videos:
        v['channel_id'], v['channel_title'] = meta['id'], meta['title']
    return meta, videos


def search_videos(query, limit=20, region=None, lang=None, order='relevance'):
    if api_ready():
        params = {'part': 'snippet', 'type': 'video', 'q': query, 'maxResults': min(limit, 50), 'order': order}
        if region:
            params['regionCode'] = region
        if lang:
            params['relevanceLanguage'] = lang
        data = api('search', **params)
        ids = [i['id']['videoId'] for i in data.get('items', [])]
        videos = api_videos(ids)
        rank = {v: i for i, v in enumerate(ids)}
        videos.sort(key=lambda v: rank.get(v['id'], 99))
        ch_ids = sorted({v['channel_id'] for v in videos if v['channel_id']})
        subs = {}
        for i in range(0, len(ch_ids), 50):
            for c in api('channels', part='statistics', id=','.join(ch_ids[i:i + 50])).get('items', []):
                st = c.get('statistics', {})
                subs[c['id']] = None if st.get('hiddenSubscriberCount') else to_int(st.get('subscriberCount'))
        for v in videos:
            v['channel_subscribers'] = subs.get(v['channel_id'])
        return videos
    try:  # la búsqueda web trae antigüedad aproximada; la lista plana de yt-dlp no
        videos, _ = innertube_search(query, lang or 'es', region)
        if videos:
            return videos[:limit]
    except FetchError:
        pass
    info = ytdlp_info(f'ytsearch{limit}:{query}', flat=True)
    return [flat_entry(e) for e in info.get('entries') or [] if e.get('id')]


def suggestions(query, lang='es', region=None):
    """Autocompletado público de búsqueda en YouTube (endpoint no documentado; puede cambiar)."""
    params = {'client': 'firefox', 'ds': 'yt', 'q': query, 'hl': lang}
    if region:
        params['gl'] = region
    data = json.loads(http_get('https://suggestqueries.google.com/complete/search?' + urllib.parse.urlencode(params)))
    return data[1] if isinstance(data, list) and len(data) > 1 else []


def save_json(path, data):
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2, default=str)


def load_json(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)
