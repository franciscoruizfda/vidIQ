#!/usr/bin/env python3
"""Ejecuta el flujo completo sobre un video: datos, canal, competencia y análisis.

Uso:
  python3 run_all.py URL --out carpeta [--query "frase"] [--keyword "frase"] [--goal ambos]
                     [--no-channel] [--no-competitors] [--limit 20] [--channel-limit 30]
                     [--region AR] [--lang es] [--langs es,en]

Cada paso que falla se registra y el análisis sigue con lo disponible.
También lo usa la app local (analizador/) para correr el análisis en segundo plano.
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analyze_video  # noqa: E402
import ytlib  # noqa: E402


def run(url, out, query=None, keyword=None, goal='ambos', channel=True, competitors=True, limit=20,
        channel_limit=30, region=None, lang=None, langs=('es', 'en'), transcript_file=None, progress=None,
        enrich=15):
    """Devuelve (resultado de analyze_video.build, lista de pasos). progress(paso, estado, detalle)."""
    os.makedirs(out, exist_ok=True)
    steps = []

    def step(name, fn):
        if progress:
            progress(name, 'running', '')
        t = time.time()
        try:
            detail = fn() or ''
            steps.append({'step': name, 'status': 'ok', 'detail': detail, 'seconds': round(time.time() - t, 1)})
            if progress:
                progress(name, 'ok', detail)
            return True
        except Exception as exc:  # cada paso es opcional salvo el primero
            msg = str(exc) if isinstance(exc, ytlib.FetchError) else f'{type(exc).__name__}: {exc}'
            steps.append({'step': name, 'status': 'error', 'detail': msg, 'seconds': round(time.time() - t, 1)})
            if progress:
                progress(name, 'error', msg)
            return False

    state = {}

    def get_video():
        item = ytlib.fetch_video(url)
        access = {'metadatos': item['source'], 'errores': item.pop('_errors', [])}
        thumb = ytlib.best_thumbnail(item, os.path.join(out, 'thumbnail.jpg'))
        access['miniatura'] = thumb or 'no disponible'
        segs, meta = None, None
        if transcript_file:
            with open(transcript_file, encoding='utf-8', errors='replace') as fh:
                segs = ytlib.parse_transcript(fh.read())
            meta = {'kind': 'aportada por el usuario', 'lang': None}
        else:
            try:
                segs, meta = ytlib.fetch_transcript(item, list(langs))
            except ytlib.FetchError as exc:
                access['errores'].append(f'subtítulos: {exc}')
        item.pop('_caption_tracks', None)
        if segs:
            ytlib.save_json(os.path.join(out, 'transcript.json'), {'meta': meta, 'segments': segs})
            access['transcripcion'] = f"{meta['kind']} ({meta.get('lang') or 'idioma n/d'}), {len(segs)} segmentos"
        else:
            access['transcripcion'] = 'no disponible'
        item['_access'] = access
        ytlib.save_json(os.path.join(out, 'video.json'), item)
        state['video'] = item
        return f"{item['title']} · {access['transcripcion']}"

    if not step('video', get_video):
        return None, steps
    v = state['video']

    if channel and v.get('channel_id'):
        def get_channel():
            meta, videos = ytlib.fetch_channel_videos(v['channel_id'], channel_limit)
            ytlib.save_json(os.path.join(out, 'channel.json'), {'channel': meta, 'videos': videos,
                                                                'fetched_at': ytlib.now_utc().isoformat()})
            return f'{len(videos)} videos de referencia'
        step('canal', get_channel)

    if competitors:
        def get_comp():
            q = query or keyword
            if not q:
                segs = None
                tpath = os.path.join(out, 'transcript.json')
                if os.path.exists(tpath):
                    segs = ytlib.load_json(tpath)['segments']
                q, _ = analyze_video.infer_keyword(v, segs, None)
            if not q:
                raise ytlib.FetchError('no se pudo inferir una búsqueda: indicala a mano')
            videos = [x for x in ytlib.search_videos(q, limit, region, lang)]
            for rank, x in enumerate(videos, 1):
                x['rank'] = rank
            if progress:
                progress('competencia', 'running', f'{len(videos)} resultados; completando fechas y suscriptores…')
            enriched = ytlib.enrich_videos(videos, enrich)
            ytlib.save_json(os.path.join(out, 'competitors.json'),
                            {'query': q, 'region': region, 'lang': lang, 'videos': videos,
                             'fetched_at': ytlib.now_utc().isoformat()})
            return f'{len(videos)} resultados para «{q}»' + (f', {enriched} con detalle' if enriched else '')
        step('competencia', get_comp)

    result = {}

    def analyze():
        res = analyze_video.build(out, keyword, goal)
        res['steps'] = steps
        ytlib.save_json(os.path.join(out, 'analysis.json'), res)
        with open(os.path.join(out, 'report.md'), 'w', encoding='utf-8') as fh:
            fh.write(analyze_video.render(res))
        result['res'] = res
        return f"{len(res['recommendations'])} recomendaciones"
    step('análisis', analyze)
    if 'res' in result:
        result['res']['steps'] = steps
        ytlib.save_json(os.path.join(out, 'analysis.json'), result['res'])
    return result.get('res'), steps


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('url')
    ap.add_argument('--out', required=True)
    ap.add_argument('--query')
    ap.add_argument('--keyword')
    ap.add_argument('--goal', choices=['busqueda', 'sugeridos', 'ambos'], default='ambos')
    ap.add_argument('--no-channel', action='store_true')
    ap.add_argument('--no-competitors', action='store_true')
    ap.add_argument('--limit', type=int, default=20)
    ap.add_argument('--channel-limit', type=int, default=30)
    ap.add_argument('--region')
    ap.add_argument('--lang')
    ap.add_argument('--langs', default='es,en')
    ap.add_argument('--transcript')
    args = ap.parse_args()
    res, steps = run(args.url, args.out, args.query, args.keyword, args.goal, not args.no_channel,
                     not args.no_competitors, args.limit, args.channel_limit, args.region, args.lang,
                     [x.strip() for x in args.langs.split(',') if x.strip()], args.transcript,
                     progress=lambda s, st, d: print(f'[{st}] {s} {d}', file=sys.stderr) if st != 'running' else None)
    if not res:
        sys.exit('No se pudo completar el análisis.')
    print(f"OK  {os.path.join(args.out, 'report.md')}")


if __name__ == '__main__':
    main()
