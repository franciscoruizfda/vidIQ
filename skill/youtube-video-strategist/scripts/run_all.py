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
import ab_test  # noqa: E402
import analyze_video  # noqa: E402
import evidence  # noqa: E402
import ytlib  # noqa: E402


def run(url, out, query=None, keyword=None, goal='ambos', channel=True, competitors=True, limit=20,
        channel_limit=30, region=None, lang=None, langs=('es', 'en'), transcript_file=None, progress=None,
        variants=True, examples=True, private=None):
    """Devuelve (resultado de analyze_video.build, lista de pasos). progress(paso, estado, detalle).

    variants: buscar una prueba A/B/C activa. examples: armar el nicho para los ejemplos.
    private: función opcional video → dict con Analytics del propietario (la app la provee
    cuando hay una sesión de Google con acceso al canal del video)."""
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
                own = (item.get('audio_language') or item.get('language') or '').split('-')[0].lower()
                segs, meta = ytlib.fetch_transcript(item, list(dict.fromkeys(([own] if own else []) + list(langs))))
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

    if variants:
        def get_variants():
            res = ab_test.save(ab_test.detect(v['id'], 12, region, lang or 'es', v.get('title'), pause=0.15),
                               out, v.get('title'))
            state['variants'] = res
            if not res['found']:
                return 'el video no apareció en la búsqueda pública'
            if res['test']:
                return (f"prueba activa: {len(res['titles'])} títulos y {len(res['thumbnails'])} miniaturas "
                        f"({res['found']} visitas)")
            return f"sin prueba activa ({res['found']} visitas, siempre la misma versión)"
        step('variantes', get_variants)

    if private:
        def get_private():
            data = private(v)
            if not data:
                return 'el video no es de un canal conectado'
            ytlib.save_json(os.path.join(out, 'owner.json'), data)
            return f"Analytics de {data.get('channel_title') or 'tu canal'}" + (
                f" ({len(data['errors'])} consultas sin datos)" if data.get('errors') else '')
        step('privado', get_private)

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
                # una sola palabra («token») trae resultados de cualquier tema: sumar el juego o tema principal
                tags = [t for t in v.get('tags') or [] if len(t) > 2]
                if q and len(q.split()) == 1 and tags and tags[0].lower() not in q.lower():
                    q = f'{tags[0].lower()} {q}'
            if not q:
                raise ytlib.FetchError('no se pudo inferir una búsqueda: indicala a mano')
            state['comp_query'] = q
            videos = [x for x in ytlib.search_videos(q, limit, region, lang)]
            for rank, x in enumerate(videos, 1):
                x['rank'] = rank
            ytlib.save_json(os.path.join(out, 'competitors.json'),
                            {'query': q, 'region': region, 'lang': lang, 'videos': videos,
                             'fetched_at': ytlib.now_utc().isoformat()})
            return f'{len(videos)} resultados para «{q}»'
        step('competencia', get_comp)

    if examples:
        def get_niche():
            segs = None
            tpath = os.path.join(out, 'transcript.json')
            if os.path.exists(tpath):
                segs = ytlib.load_json(tpath)['segments']
            kw = keyword or analyze_video.infer_keyword(v, segs, None)[0]
            data = evidence.collect(out, v, kw, state.get('variants'), state.get('comp_query'), region, lang)
            return f"{len(data['videos'])} videos del mismo tema ({len(data['queries'])} búsquedas)"
        step('ejemplos', get_niche)

    result = {}

    def analyze():
        res = analyze_video.build(out, keyword, goal)
        res['steps'] = steps
        evidence.fetch_thumbs(out, res.get('example_ids') or [])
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
