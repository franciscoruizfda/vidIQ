#!/usr/bin/env python3
"""Arma la carpeta de análisis a mano cuando no hay acceso de red a YouTube.

Uso (todos los campos son opcionales salvo --title):
  python3 manual_input.py --out carpeta --url URL --title "..." \
      [--description-file desc.txt] [--tags "a, b, c"] [--channel "Nombre"] \
      [--views "96.370 vistas"] [--likes 2919] [--comments 92] [--subs "134 mil"] \
      [--published 2026-03-08 | --published "hace 8 meses"] [--duration 9:41] \
      [--thumbnail imagen.jpg] [--transcript transcripcion.txt] \
      [--competitors-file competidores.txt] [--query "frase buscada"]

Las cifras aceptan el formato que muestra YouTube: «1,4 M», «134 mil», «371,315 vistas».
La transcripción acepta lo copiado de «Mostrar transcripción» (con o sin marcas de tiempo).
El archivo de competidores tiene una línea por video, campos separados por tabulador o «|»:
  título | canal | vistas | duración | antigüedad (p. ej. «hace 3 años») | suscriptores | URL
Si un título contiene «|», completá los 7 campos (dejá vacíos los que falten) o usá tabuladores.
"""
import argparse
import datetime as dt
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ytlib  # noqa: E402

UNITS = {'k': 1e3, 'mil': 1e3, 'm': 1e6, 'mill': 1e6, 'millones': 1e6, 'millón': 1e6, 'b': 1e9, 'mm': 1e9}
AGE = {'segundo': 1 / 86400, 'minuto': 1 / 1440, 'hora': 1 / 24, 'día': 1, 'dia': 1, 'semana': 7, 'mes': 30.4,
       'año': 365.25, 'ano': 365.25, 'second': 1 / 86400, 'minute': 1 / 1440, 'hour': 1 / 24, 'day': 1, 'week': 7,
       'month': 30.4, 'year': 365.25, 'a': 365.25, 'm': 30.4, 'd': 1, 'h': 1 / 24, 'sem': 7}


def human_number(text):
    """«1,4 M» → 1400000; «371,315 vistas» → 371315; «134 mil» → 134000."""
    if text is None:
        return None
    t = str(text).strip().lower().replace(' ', ' ')
    m = re.search(r'(\d[\d.,\s]*)\s*(k|mil|millones|millón|mill|mm|m|b)?\b', t)
    if not m:
        return None
    num, unit = m.group(1).strip().replace(' ', ''), m.group(2)
    if unit:
        num = num.replace(',', '.')
        if num.count('.') > 1:
            num = num.replace('.', '')
        return int(round(float(num) * UNITS[unit]))
    return int(re.sub(r'[.,]', '', num))


def human_age(text, now=None):
    """«hace 3 años» / «3 years ago» / «hace 8 m» → fecha ISO aproximada."""
    if not text:
        return None
    d = ytlib.parse_date(text.strip())
    if d:
        return d.isoformat()
    m = re.search(r'(\d+)\s*([a-zá-ú]+)', text.lower())
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2).rstrip('s')
    for key in sorted(AGE, key=len, reverse=True):
        if unit.startswith(key) or unit == key:
            days = n * AGE[key]
            return ((now or ytlib.now_utc()) - dt.timedelta(days=days)).isoformat(timespec='seconds')
    return None


def duration(text):
    if not text:
        return None
    if re.fullmatch(r'\d+', str(text)):
        return int(text)
    return ytlib.parse_ts(str(text).strip())


def read(path):
    with open(path, encoding='utf-8', errors='replace') as fh:
        return fh.read()


def parse_competitors(text):
    videos = []
    lines = [l for l in (text or '').splitlines() if l.strip() and ('|' in l or '\t' in l)]
    for i, line in enumerate(lines):
        f = [x.strip() for x in line.split('\t' if '\t' in line else '|')]
        if len(f) > 7:  # el título contenía «|»: los 6 campos finales son fijos
            f = [' | '.join(f[:len(f) - 6])] + f[len(f) - 6:]
        f += [''] * 7
        try:
            cid = ytlib.video_id(f[6]) if f[6] else f'comp{i:07d}'
        except ytlib.FetchError:
            cid = f'comp{i:07d}'
        c = ytlib.blank(cid)
        c.update(title=f[0], channel_title=f[1] or None, views=human_number(f[2]), duration_s=duration(f[3]),
                 published_at=human_age(f[4]), channel_subscribers=human_number(f[5]) if f[5] else None,
                 rank=i + 1, source='aportado')
        videos.append(c)
    return videos


def build(out, fields, description='', transcript_text=None, thumbnail_bytes=None, competitors_text=None, query=None):
    """Escribe video.json, transcript.json, thumbnail.jpg y competitors.json con datos aportados."""
    os.makedirs(out, exist_ok=True)
    url = (fields.get('url') or '').strip()
    vid = ytlib.video_id(url) if url else 'manual00000'
    item = ytlib.blank(vid)
    item.update(title=fields['title'], description=description or '',
                tags=[t.strip() for t in (fields.get('tags') or '').split(',') if t.strip()],
                channel_title=fields.get('channel') or None, views=human_number(fields.get('views')),
                likes=human_number(fields.get('likes')), comments=human_number(fields.get('comments')),
                channel_subscribers=human_number(fields.get('subs')), published_at=human_age(fields.get('published')),
                duration_s=duration(fields.get('duration')), source='datos aportados por el usuario')
    item['chapters'] = ytlib.chapters_from_description(item['description'], item['duration_s'])
    access = {'metadatos': 'aportados manualmente', 'errores': []}
    if thumbnail_bytes:
        with open(os.path.join(out, 'thumbnail.jpg'), 'wb') as fh:
            fh.write(thumbnail_bytes)
        access['miniatura'] = 'aportada'
    else:
        access['miniatura'] = 'no disponible'
    if transcript_text and transcript_text.strip():
        segs = ytlib.parse_transcript(transcript_text)
        ytlib.save_json(os.path.join(out, 'transcript.json'),
                        {'meta': {'kind': 'aportada por el usuario'}, 'segments': segs})
        access['transcripcion'] = f'aportada, {len(segs)} segmentos'
    else:
        access['transcripcion'] = 'no disponible'
    item['_access'] = access
    ytlib.save_json(os.path.join(out, 'video.json'), item)
    videos = parse_competitors(competitors_text)
    if videos:
        ytlib.save_json(os.path.join(out, 'competitors.json'),
                        {'query': query or 'selección manual', 'videos': videos,
                         'fetched_at': ytlib.now_utc().isoformat()})
    return item, len(videos)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out', required=True)
    ap.add_argument('--url')
    ap.add_argument('--title', required=True)
    ap.add_argument('--description-file')
    for name in ('tags', 'channel', 'views', 'likes', 'comments', 'subs', 'published', 'duration'):
        ap.add_argument('--' + name)
    ap.add_argument('--thumbnail')
    ap.add_argument('--transcript')
    ap.add_argument('--competitors-file')
    ap.add_argument('--query')
    args = ap.parse_args()
    fields = {k: getattr(args, k) for k in ('url', 'title', 'tags', 'channel', 'views', 'likes', 'comments',
                                            'subs', 'published', 'duration')}
    thumb = open(args.thumbnail, 'rb').read() if args.thumbnail else None
    item, n = build(args.out, fields, read(args.description_file) if args.description_file else '',
                    read(args.transcript) if args.transcript else None, thumb,
                    read(args.competitors_file) if args.competitors_file else None, args.query)
    if n:
        print(f'  competidores: {n}')
    print(f"OK  {item['title']!r} → {args.out}")


if __name__ == '__main__':
    main()
