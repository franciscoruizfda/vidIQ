#!/usr/bin/env python3
"""Obtiene los videos recientes de un canal para construir su línea base.

Uso:
  python3 fetch_channel.py @handle|URL|UC... --out carpeta [--limit 50] [--shorts]
  python3 fetch_channel.py --from-export historial-canal-lab.json --out carpeta

--from-export convierte el historial que exporta la aplicación Canal Lab (app/ de este
repositorio), que puede incluir métricas autorizadas de Analytics del propietario.

Guarda channel.json con metadatos del canal y la lista de videos. Con la API se
excluyen por defecto los videos de 3 minutos o menos (probables Shorts).
yt-dlp en modo lista plana puede no traer fecha ni likes: el análisis lo declara.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ytlib  # noqa: E402


def from_export(data):
    ch = data.get('channel', {})
    stats = ch.get('statistics', {})
    meta = {'id': ch.get('id'), 'title': ch.get('title'), 'subscribers': ytlib.to_int(stats.get('subscriberCount')),
            'total_views': ytlib.to_int(stats.get('viewCount')), 'video_count': ytlib.to_int(stats.get('videoCount')),
            'period': ch.get('period'), 'audience': ch.get('audience'), 'source': 'exportación Canal Lab'}
    videos = []
    for raw in data.get('videos', []):
        if raw.get('available') is False:
            continue
        st = raw.get('statistics', {})
        v = ytlib.blank(raw['id'])
        v.update(title=raw.get('title'), description=raw.get('description', ''), channel_id=raw.get('channel_id'),
                 channel_title=ch.get('title'), published_at=raw.get('published'), duration_s=raw.get('duration'),
                 views=ytlib.to_int(st.get('viewCount')), likes=ytlib.to_int(st.get('likeCount')),
                 comments=ytlib.to_int(st.get('commentCount')), live=raw.get('live'),
                 thumbnail_url=raw.get('thumbnail'), source='exportación Canal Lab')
        an = raw.get('analytics') or {}
        if an.get('status') == 'ok' and an.get('metrics'):
            v['analytics'] = {'period': an.get('period'), **an['metrics']}
        if raw.get('retention'):
            v['retention'] = raw['retention']
        videos.append(v)
    return meta, videos


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('channel', nargs='?')
    ap.add_argument('--from-export', help='JSON exportado por Canal Lab («Exportar historial para la skill»)')
    ap.add_argument('--out', default='analisis')
    ap.add_argument('--limit', type=int, default=50)
    ap.add_argument('--shorts', action='store_true', help='incluir videos de 3 minutos o menos')
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    if args.from_export:
        meta, videos = from_export(ytlib.load_json(args.from_export))
        ytlib.save_json(os.path.join(args.out, 'channel.json'), {'channel': meta, 'videos': videos,
                                                                 'fetched_at': ytlib.now_utc().isoformat()})
        print(f"OK  {meta.get('title')}: {len(videos)} videos (exportación de Canal Lab)")
        return
    if not args.channel:
        ap.error('indicá el canal o --from-export')
    try:
        meta, videos = ytlib.fetch_channel_videos(args.channel, args.limit, args.shorts)
    except ytlib.FetchError as exc:
        sys.exit(f'ERROR: {exc}')
    ytlib.save_json(os.path.join(args.out, 'channel.json'), {'channel': meta, 'videos': videos,
                                                             'fetched_at': ytlib.now_utc().isoformat()})
    print(f"OK  {meta.get('title')}: {len(videos)} videos ({meta.get('source')})")


if __name__ == '__main__':
    main()
