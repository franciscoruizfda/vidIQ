#!/usr/bin/env python3
"""Detecta una prueba A/B/C de títulos y miniaturas («Probar y comparar») en un video público.

Uso:
  python3 ab_test.py URL --out carpeta [--samples 12] [--region AR] [--lang es]

Cómo funciona: YouTube muestra a cada espectador una de las variantes en prueba.
El script busca el video varias veces en la búsqueda pública, cada vez como un
visitante anónimo distinto, y anota qué título y qué miniatura le tocó. Con 12
muestras y 3 variantes repartidas en partes iguales, la probabilidad de no ver
alguna es de ~2%.

Lo que NO se puede saber desde afuera: qué variante va ganando. YouTube decide por
la proporción de tiempo de reproducción, y ese resultado solo lo ve el propietario
en YouTube Studio. Las veces que aparece cada variante en las muestras reflejan el
reparto (parejo), no el rendimiento.

Escribe variants.json y variants/thumb_N.jpg en la carpeta.
"""
import argparse
import hashlib
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ytlib  # noqa: E402

LETTERS = 'ABCDEFGH'


def _find(data, vid):
    for r in ytlib._walk(data, 'videoRenderer'):
        if r.get('videoId') == vid:
            return r
    return None


def _thumb_key(url):
    """hq720_custom_2.jpg, hqdefault.jpg… (sin la firma ?sqp=…, que cambia en cada consulta)."""
    return url.split('?')[0].rsplit('/', 1)[-1] if url else None


def detect(vid, samples=12, region=None, lang='es', title=None, pause=0.25, progress=None):
    """Devuelve {'samples', 'found', 'titles', 'thumbnails', 'combos', 'test'}."""
    queries = [vid] + ([title] if title else [])
    found, seen = 0, []
    errors = []
    qi = 0
    for i in range(samples):
        q = queries[min(qi, len(queries) - 1)]
        try:
            data = ytlib.innertube('search', {'query': q}, lang or 'es', region)
        except ytlib.FetchError as exc:
            errors.append(str(exc))
            if len(errors) >= 3:
                break
            continue
        r = _find(data, vid)
        if r is None:
            # buscar por ID casi siempre devuelve el video; si no, probar con el título
            if i >= 1 and qi < len(queries) - 1:
                qi += 1
            continue
        found += 1
        thumbs = (r.get('thumbnail') or {}).get('thumbnails') or []
        best = max(thumbs, key=lambda t: t.get('width', 0) * t.get('height', 0)) if thumbs else {}
        seen.append({'title': ytlib._text(r.get('title')), 'thumb_url': best.get('url'),
                     'thumb_key': _thumb_key(best.get('url'))})
        if progress:
            progress(i + 1, samples)
        if pause:
            time.sleep(pause)
    titles, thumbs, combos = {}, {}, {}
    for s in seen:
        titles[s['title']] = titles.get(s['title'], 0) + 1
        thumbs.setdefault(s['thumb_key'], {'key': s['thumb_key'], 'url': s['thumb_url'], 'count': 0})['count'] += 1
        k = (s['title'], s['thumb_key'])
        combos[k] = combos.get(k, 0) + 1
    custom = [k for k in thumbs if k and re.search(r'_custom_\d+', k)]
    kind = []
    if len(titles) > 1:
        kind.append('títulos')
    if len(thumbs) > 1:
        kind.append('miniaturas')
    return {'samples': samples, 'found': found, 'errors': errors[:3],
            'titles': [{'title': t, 'count': c} for t, c in sorted(titles.items(), key=lambda x: -x[1])],
            'thumbnails': sorted(thumbs.values(), key=lambda x: (x['key'] or '')),
            'combos': [{'title': t, 'thumb_key': k, 'count': c} for (t, k), c in sorted(combos.items(), key=lambda x: -x[1])],
            'test': bool(kind), 'test_kind': ' y '.join(kind) or None,
            'custom_thumbnails': len(custom)}


def save(res, out, main_title=None):
    """Descarga las miniaturas de cada variante y asigna letras (A = el título de la página del video)."""
    if main_title:
        res['titles'].sort(key=lambda t: t['title'] != main_title)
    vdir = os.path.join(out, 'variants')
    os.makedirs(vdir, exist_ok=True)
    for i, t in enumerate(res['thumbnails']):
        t['letter'] = LETTERS[i] if i < len(LETTERS) else str(i)
        t['file'] = None
        if not t.get('url'):
            continue
        try:
            data = ytlib.http_get(t['url'], raw=True)
        except ytlib.FetchError:
            continue
        name = f'thumb_{i + 1}.jpg'
        with open(os.path.join(vdir, name), 'wb') as fh:
            fh.write(data)
        t['file'] = name
        t['md5'] = hashlib.md5(data).hexdigest()[:12]
    for i, t in enumerate(res['titles']):
        t['letter'] = LETTERS[i] if i < len(LETTERS) else str(i)
    tl = {t['title']: t['letter'] for t in res['titles']}
    ml = {t['key']: t['letter'] for t in res['thumbnails']}
    for c in res['combos']:
        c['title_letter'], c['thumb_letter'] = tl.get(c['title']), ml.get(c['thumb_key'])
        c['thumb_file'] = next((t['file'] for t in res['thumbnails'] if t['key'] == c['thumb_key']), None)
    res['combos'].sort(key=lambda c: (c['title_letter'] or 'Z', c['thumb_letter'] or 'Z'))
    # Probar y comparar arma variantes título+miniatura fijas: si cada título va siempre con
    # la misma miniatura, se presentan como variantes combinadas A, B, C.
    res['paired'] = (len(res['combos']) == max(len(res['titles']), len(res['thumbnails']))
                     and len(res['titles']) > 1 and len(res['thumbnails']) > 1)
    res['fetched_at'] = ytlib.now_utc().isoformat(timespec='seconds')
    ytlib.save_json(os.path.join(out, 'variants.json'), res)
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('url')
    ap.add_argument('--out', required=True)
    ap.add_argument('--samples', type=int, default=12)
    ap.add_argument('--region')
    ap.add_argument('--lang', default='es')
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    res = save(detect(ytlib.video_id(args.url), args.samples, args.region, args.lang), args.out)
    print(f"Muestras con el video: {res['found']}/{res['samples']}")
    if res['test']:
        print(f"Prueba activa de {res['test_kind']}:")
    for t in res['titles']:
        print(f"  Título {t['letter']} ×{t['count']}: {t['title']}")
    for t in res['thumbnails']:
        print(f"  Miniatura {t['letter']} ×{t['count']}: {t['key']} → {t.get('file')}")


if __name__ == '__main__':
    main()
