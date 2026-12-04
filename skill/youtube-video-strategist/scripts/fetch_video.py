#!/usr/bin/env python3
"""Descarga los datos públicos de un video: metadatos, miniatura y transcripción.

Uso:
  python3 fetch_video.py URL_O_ID --out carpeta [--langs es,en] [--transcript archivo.vtt]

Crea en la carpeta: video.json, thumbnail.jpg y transcript.json (si hay subtítulos
accesibles o se aporta un archivo). Declara en video.json qué se obtuvo y qué no.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ytlib  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('video')
    ap.add_argument('--out', default='analisis')
    ap.add_argument('--langs', default='es,en', help='idiomas preferidos de subtítulos, en orden')
    ap.add_argument('--transcript', help='archivo de transcripción propio (VTT, SRT, json3 o texto con marcas 0:00)')
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    try:
        item = ytlib.fetch_video(args.video)
    except ytlib.FetchError as exc:
        sys.exit(f'ERROR: {exc}\nSugerencia: definí YOUTUBE_API_KEY o instalá yt-dlp (pip install yt-dlp).')

    access = {'metadatos': item['source'], 'errores': item.pop('_errors', [])}
    thumb = ytlib.best_thumbnail(item, os.path.join(args.out, 'thumbnail.jpg'))
    access['miniatura'] = thumb or 'no disponible'

    segments, meta = None, None
    if args.transcript:
        with open(args.transcript, encoding='utf-8', errors='replace') as fh:
            segments = ytlib.parse_transcript(fh.read())
        meta = {'kind': 'aportada por el usuario', 'lang': None, 'format': os.path.splitext(args.transcript)[1]}
    else:
        try:
            segments, meta = ytlib.fetch_transcript(item, [l.strip() for l in args.langs.split(',') if l.strip()])
        except ytlib.FetchError as exc:
            access['errores'].append(f'subtítulos: {exc}')
    item.pop('_caption_tracks', None)
    if segments:
        ytlib.save_json(os.path.join(args.out, 'transcript.json'), {'meta': meta, 'segments': segments})
        access['transcripcion'] = f"{meta['kind']} ({meta.get('lang') or 'idioma n/d'}), {len(segments)} segmentos"
    else:
        access['transcripcion'] = 'no disponible: pedí al usuario un archivo o pegado de la transcripción'
    item['_access'] = access
    ytlib.save_json(os.path.join(args.out, 'video.json'), item)
    print(f"OK  {item['title']!r}  ({item['channel_title']})")
    for k, v in access.items():
        print(f'  {k}: {v}')


if __name__ == '__main__':
    main()
