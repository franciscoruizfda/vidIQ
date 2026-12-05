#!/usr/bin/env python3
"""Busca videos competidores para una palabra clave (resultado de búsqueda público).

Uso:
  python3 search_videos.py "palabra clave" --out carpeta [--limit 20] [--region AR] [--lang es] [--enrich 15]
  python3 search_videos.py --ids ID1,ID2,... --out carpeta    (competidores elegidos a mano)

Guarda competitors.json. Los resultados dependen de idioma, país, historial y momento:
son una muestra de lo que compite, no «el ranking» universal.

--enrich N (por defecto 15) completa fecha, suscriptores, descripción y etiquetas de los
primeros N con yt-dlp: la búsqueda plana no los trae y sin ellos no hay vistas por día ni
ejemplos comparables bien normalizados. --enrich 0 lo desactiva (más rápido).
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ytlib  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('query', nargs='?')
    ap.add_argument('--ids', help='lista de URLs o IDs separados por coma')
    ap.add_argument('--out', default='analisis')
    ap.add_argument('--limit', type=int, default=20)
    ap.add_argument('--region')
    ap.add_argument('--lang')
    ap.add_argument('--enrich', type=int, default=15, help='completar el detalle de los primeros N (0 = no)')
    ap.add_argument('--exclude', help='ID del video analizado, para no compararlo consigo mismo')
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    try:
        if args.ids:
            videos = []
            for ref in args.ids.split(','):
                item = ytlib.fetch_video(ref)
                item.pop('_caption_tracks', None)
                item.pop('_errors', None)
                videos.append(item)
            query = 'selección manual'
        elif args.query:
            videos = ytlib.search_videos(args.query, args.limit, args.region, args.lang)
            query = args.query
            if args.enrich:
                n = ytlib.enrich_videos(videos, args.enrich)
                if n:
                    print(f'  detalle completado en {n} videos')
        else:
            ap.error('indicá una búsqueda o --ids')
    except ytlib.FetchError as exc:
        sys.exit(f'ERROR: {exc}')
    if args.exclude:
        ex = ytlib.video_id(args.exclude)
        videos = [v for v in videos if v['id'] != ex]
    for rank, v in enumerate(videos, 1):
        v['rank'] = rank
    ytlib.save_json(os.path.join(args.out, 'competitors.json'),
                    {'query': query, 'region': args.region, 'lang': args.lang, 'videos': videos,
                     'fetched_at': ytlib.now_utc().isoformat()})
    print(f'OK  {len(videos)} videos para {query!r}')
    for v in videos[:10]:
        print(f"  {v['rank']:>2}. {v['title']}  [{v.get('channel_title')}]  vistas={v.get('views')}")


if __name__ == '__main__':
    main()
