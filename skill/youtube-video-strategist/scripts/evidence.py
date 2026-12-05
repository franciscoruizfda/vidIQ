#!/usr/bin/env python3
"""Ejemplos reales que respaldan (o contradicen) cada recomendación.

Uso:
  python3 evidence.py carpeta            # usa video.json, channel.json, competitors.json y niche.json

Arma un «nicho» con los videos de la competencia, búsquedas del mismo tema
(niche.json, lo crea collect()) y los videos del propio canal. Para cada regla
(por ejemplo «mayúsculas solo para énfasis») compara el rendimiento de los videos
que la cumplen con el de los que no, y elige ejemplos concretos que funcionaron.

Rendimiento = vistas por día desde la publicación dividido por la mediana del
grupo (búsquedas) o vistas dividido por la mediana del canal (videos del canal).
Es una correlación con datos públicos, no una prueba de causa: tema, canal y
momento pesan más que el título. Por eso se informa el tamaño de la muestra y,
cuando el nicho hace lo contrario de la regla y le va bien, se dice.
"""
import argparse
import concurrent.futures as cf
import json
import os
import re
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analyze_thumbnail as thumbs  # noqa: E402
import textkit as tk  # noqa: E402
import ytlib  # noqa: E402


def median(vals):
    vals = [v for v in vals if v is not None]
    return st.median(vals) if vals else None


# ================================================================ recolección

def niche_queries(v, kw=None, variants=None, comp_query=None):
    """Búsquedas del mismo tema: el título (y los de las variantes en prueba) y tema + juego/categoría."""
    def clean(t):
        return re.sub(r'\s+', ' ', re.sub(r'[^\w\s#+]', ' ', t or '')).strip().lower()
    qs = [clean(v.get('title'))]
    for t in (variants or {}).get('titles', [])[:3]:
        qs.append(clean(t['title']))
    tags = [t for t in v.get('tags') or [] if len(t) > 2]
    if kw:
        base = tags[0].lower() if tags and tags[0].lower() not in kw.lower() else ''
        qs.append(f'{base} {kw}'.strip())
    if comp_query:
        qs = [q for q in qs if q != comp_query.lower()]
    return [q for q in dict.fromkeys(qs) if q][:4]


def _thumb_metrics(item, tdir):
    if not thumbs.available():
        return None
    p = os.path.join(tdir, f"{item['id']}.jpg")
    try:
        if not os.path.exists(p):
            data = ytlib.http_get(f"https://i.ytimg.com/vi/{item['id']}/mqdefault.jpg", raw=True, timeout=15)
            with open(p, 'wb') as fh:
                fh.write(data)
        m = thumbs.metrics(p)
        return {k: m[k] for k in ('brightness', 'contrast_small', 'saturation', 'colorfulness', 'edge_density', 'corner_busy')}
    except Exception:
        return None


def collect(out, v, kw=None, variants=None, comp_query=None, region=None, lang=None, max_thumbs=60):
    """Busca videos del mismo tema y mide sus miniaturas. Escribe niche.json; devuelve el detalle."""
    queries = niche_queries(v, kw, variants, comp_query)
    videos, errors = {}, []
    for q in queries:
        try:
            found, _ = ytlib.innertube_search(q, lang or 'es', region)
        except ytlib.FetchError as exc:
            errors.append(f'{q}: {exc}')
            continue
        for x in found:
            if x['id'] != v['id']:
                videos.setdefault(x['id'], dict(x, queries=[]))['queries'].append(q)
    items = list(videos.values())
    tdir = os.path.join(out, 'examples')
    os.makedirs(tdir, exist_ok=True)
    # medir miniaturas también de competidores y canal: así todas las reglas de miniatura tienen muestra
    extra = []
    for name in ('competitors.json', 'channel.json'):
        p = os.path.join(out, name)
        if os.path.exists(p):
            extra += [x for x in ytlib.load_json(p).get('videos', []) if x.get('id') and x['id'] != v['id']]
    todo = {x['id']: x for x in (items + extra)}
    ranked = sorted(todo.values(), key=lambda x: -(x.get('views') or 0))[:max_thumbs]
    metrics = {}
    with cf.ThreadPoolExecutor(8) as pool:
        for x, m in zip(ranked, pool.map(lambda x: _thumb_metrics(x, tdir), ranked)):
            if m:
                metrics[x['id']] = m
    data = {'queries': queries, 'region': region, 'lang': lang, 'videos': items, 'thumb_metrics': metrics,
            'errors': errors, 'fetched_at': ytlib.now_utc().isoformat(timespec='seconds')}
    ytlib.save_json(os.path.join(out, 'niche.json'), data)
    return data


# ================================================================ rendimiento

def stems(text):
    return {tk.stem(tk.strip_accents(w)) for w in tk.content_words(text or '')}


def topic_stems(video, variants=None):
    s = stems(video.get('title'))
    for t in (variants or {}).get('titles', []):
        s |= stems(t['title'])
    for tag in (video.get('tags') or [])[:3]:
        s |= stems(tag)
    return s


def _age(x):
    pub = ytlib.parse_date(x.get('published_at'))
    return max((ytlib.now_utc() - pub).total_seconds() / 86400, 0.5) if pub else None


def pool(folder, target_id):
    """Lista de videos con 'perf' (múltiplo de la mediana de su grupo) y 'source'."""
    def load(name):
        p = os.path.join(folder, name)
        return ytlib.load_json(p) if os.path.exists(p) else {}
    niche, comp, channel = load('niche.json'), load('competitors.json'), load('channel.json')
    video, variants = load('video.json'), load('variants.json')
    topic = topic_stems(video, variants)
    main = stems(' '.join((video.get('tags') or [])[:1]))
    tm = niche.get('thumb_metrics', {})
    out, seen = [], {target_id}
    # búsquedas: vistas por día; se excluyen videos de menos de 3 días (todavía no estabilizan)
    # y los que no comparten ninguna palabra con el tema (la búsqueda por título trae ruido)
    search = []
    for x in comp.get('videos', []) + niche.get('videos', []):
        if x['id'] in seen or x.get('views') is None:
            continue
        shared = stems(x.get('title')) & topic
        if topic and not (len(shared) >= 2 or shared & main):
            continue
        seen.add(x['id'])
        age = _age(x)
        if age is None or age < 3:
            continue
        search.append(dict(x, vpd=x['views'] / age, age_days=round(age), source='búsqueda'))
    base = median([x['vpd'] for x in search])
    for x in search:
        x['perf'] = round(x['vpd'] / base, 2) if base else None
        x['perf_label'] = 'vistas/día vs mediana del tema'
    out += search
    own = [x for x in channel.get('videos', []) if x['id'] not in seen and x.get('views') is not None]
    cbase = median([x['views'] for x in own])
    for x in own:
        seen.add(x['id'])
        age = _age(x)
        out.append(dict(x, perf=round(x['views'] / cbase, 2) if cbase else None, source='tu canal',
                        perf_label='vistas vs mediana del canal', age_days=round(age) if age else None))
    for x in out:
        x['thumb'] = tm.get(x['id'])
    return [x for x in out if x.get('perf') is not None]


# ================================================================ reglas

def _title_triggers(t):
    return bool(re.search(r'\d', t) or '?' in t or tk.find_terms(t, tk.CURIOSITY) or tk.find_terms(t, tk.EMOTION)
                or tk.MONEY.search(t))


def rules(kw):
    """id → (qué hacen los que siguen la regla, qué hacen los que no, predicado)."""
    nkw = tk.norm(kw) if kw else None

    def kw_pos(x):
        if not nkw:
            return None
        p = tk.norm(x.get('title') or '').find(nkw)
        return p if p >= 0 else None

    def thumb(key, op):
        return lambda x: op(x['thumb'][key]) if x.get('thumb') else None

    def desc(fn):
        return lambda x: fn(x) if isinstance(x.get('description'), str) and x.get('source_has_desc', True) else None
    return {
        'caps': ('usan mayúsculas solo en 1-2 palabras', 'escriben más de la mitad en MAYÚSCULAS',
                 lambda x: tk.caps_ratio(x.get('title') or '') <= 0.5),
        'title_long': ('tienen títulos de hasta 70 caracteres', 'pasan de 70 caracteres',
                       lambda x: len(x.get('title') or '') <= 70),
        'title_short': ('tienen títulos de 20 caracteres o más', 'tienen títulos de menos de 20 caracteres',
                        lambda x: len(x.get('title') or '') >= 20),
        'trigger': ('incluyen un número, pregunta, resultado o tensión', 'no tienen ningún disparador',
                    lambda x: _title_triggers(x.get('title') or '')),
        'emoji': ('usan como mucho un emoji', 'usan dos o más emojis',
                  lambda x: len(tk.EMOJI.findall(x.get('title') or '')) <= 1),
        'kw_in_title': (f'incluyen «{kw}» en el título', f'no incluyen «{kw}»',
                        lambda x: (kw_pos(x) is not None) if nkw else None),
        'kw_early': (f'ponen «{kw}» en los primeros 40 caracteres', f'ponen «{kw}» después del carácter 40',
                     lambda x: (kw_pos(x) <= 40) if kw_pos(x) is not None else None),
        'chapters': ('tienen capítulos', 'no tienen capítulos',
                     desc(lambda x: bool(x.get('chapters')) or bool(ytlib.chapters_from_description(x['description'])))),
        'hashtags': ('usan hashtags', 'no usan hashtags', desc(lambda x: bool(tk.HASHTAG.findall(x['description'])))),
        'thumb_contrast': ('tienen miniaturas con buen contraste a tamaño chico', 'tienen contraste bajo',
                           thumb('contrast_small', lambda c: c >= 45)),
        'thumb_dark': ('tienen miniaturas luminosas', 'tienen miniaturas muy oscuras', thumb('brightness', lambda b: b >= 55)),
        'thumb_clutter': ('tienen miniaturas limpias (poco detalle)', 'tienen miniaturas muy cargadas',
                          thumb('edge_density', lambda e: e <= 0.22)),
        'thumb_corner': ('dejan libre la esquina de la duración', 'ponen información en esa esquina',
                         thumb('corner_busy', lambda c: c <= 0.18)),
    }


def _example(x):
    return {'id': x['id'], 'title': x.get('title'), 'channel': x.get('channel_title'), 'views': x.get('views'),
            'age_days': x.get('age_days'), 'perf': x['perf'], 'perf_label': x.get('perf_label'), 'source': x['source'],
            'url': f"https://www.youtube.com/watch?v={x['id']}"}


def evaluate(rule_id, items, kw):
    spec = rules(kw).get(rule_id)
    if not spec:
        return None
    do, dont, pred = spec
    yes, no = [], []
    for x in items:
        try:
            r = pred(x)
        except Exception:
            r = None
        if r is True:
            yes.append(x)
        elif r is False:
            no.append(x)
    my, mn = median([x['perf'] for x in yes]), median([x['perf'] for x in no])
    out = {'rule': rule_id, 'do': do, 'dont': dont, 'n_yes': len(yes), 'n_no': len(no),
           'median_yes': round(my, 2) if my is not None else None, 'median_no': round(mn, 2) if mn is not None else None}
    if len(yes) >= 3 and len(no) >= 3 and my and mn:
        ratio = my / mn
        out['ratio'] = round(ratio, 2)
        out['verdict'] = 'apoya' if ratio >= 1.15 else 'contradice' if ratio <= 0.87 else 'neutral'
    else:
        out['verdict'] = 'pocos datos'
    best = sorted(yes, key=lambda x: -x['perf'])
    out['examples'] = [_example(x) for x in best if x['perf'] >= 1][:4] or [_example(x) for x in best[:3]]
    out['counter'] = [_example(x) for x in sorted(no, key=lambda x: -x['perf']) if x['perf'] >= 1][:3]
    n = len(yes) + len(no)
    if out['verdict'] == 'pocos datos':
        if not n and rule_id in ('chapters', 'hashtags'):
            out['summary'] = ('Los resultados de búsqueda no traen la descripción de cada video: con tu cuenta de '
                              'Google conectada (o una API key) Lupa la obtiene y puede comparar.')
        else:
            out['summary'] = (f'Solo {len(yes)} de {n} videos del tema {do}: muy pocos para comparar.' if n
                              else 'Sin videos comparables para esta regla.')
    else:
        out['summary'] = (f'En {n} videos del mismo tema, los que {do} rinden {out["median_yes"]}× la mediana; '
                          f'los que {dont}, {out["median_no"]}× ({len(yes)} vs {len(no)} videos).')
        if out['verdict'] == 'contradice':
            out['summary'] += ' En este nicho, a los que no siguen la regla les va mejor: tomala como prueba, no como norma.'
        elif out['verdict'] == 'neutral':
            out['summary'] += ' No hay diferencia clara: el resto del empaquetado pesa más.'
    return out


DOWN = {'alta': 'media', 'media': 'baja', 'baja': 'baja'}


def attach(res, folder):
    """Agrega 'proof' a cada recomendación con regla y una sección 'referentes'. Devuelve los ids de ejemplo."""
    items = pool(folder, res['video']['id'])
    used = set()
    for r in res.get('recommendations', []) + res.get('strengths', []):
        rule = r.get('rule')
        if not rule:
            continue
        ev = evaluate(rule, items, res.get('keyword'))
        if not ev:
            continue
        r['proof'] = ev
        if ev['verdict'] == 'contradice' and r['level'] in DOWN:
            r['level_original'] = r['level']
            r['level'] = DOWN[r['level']]
        used.update(x['id'] for x in ev['examples'] + ev['counter'])
    # referentes: los videos del tema que más se destacan, para inspirarse
    search = sorted([x for x in items if x['source'] == 'búsqueda'], key=lambda x: -x['perf'])
    own = sorted([x for x in items if x['source'] == 'tu canal'], key=lambda x: -x['perf'])
    res['references'] = {'n': len(items), 'n_search': len(search), 'n_channel': len(own),
                         'top_topic': [_example(x) for x in search[:8]], 'top_channel': [_example(x) for x in own[:5]]}
    used.update(x['id'] for x in search[:8] + own[:5])
    # prueba A/B/C: a qué videos del tema se parece cada variante y cómo les fue
    va = (res.get('sections') or {}).get('variantes')
    if va and va['metrics'].get('titles') and len(va['metrics']['titles']) > 1:
        for t in va['metrics']['titles']:
            t['similar'] = similar(t['title'], items)
            used.update(x['id'] for x in t['similar']['items'])
    return used


def similar(title, items, k=3):
    """Videos del tema con títulos más parecidos (palabras en común) y su rendimiento."""
    mine = stems(title)
    scored = []
    for x in items:
        other = stems(x.get('title'))
        if mine and other:
            j = len(mine & other) / len(mine | other)
            if j >= 0.12:
                scored.append((j, x))
    scored.sort(key=lambda s: -s[0])
    top = [x for _, x in scored[:8]]
    return {'n': len(top), 'median_perf': round(median([x['perf'] for x in top]), 2) if top else None,
            'items': [dict(_example(x), shared=list(dict.fromkeys(
                w for w in tk.content_words(x.get('title')) if tk.stem(tk.strip_accents(w)) in mine)))
                      for x in sorted(top, key=lambda x: -x['perf'])[:k]]}


def fetch_thumbs(folder, ids):
    tdir = os.path.join(folder, 'examples')
    os.makedirs(tdir, exist_ok=True)

    def get(i):
        p = os.path.join(tdir, f'{i}.jpg')
        if os.path.exists(p):
            return
        try:
            data = ytlib.http_get(f'https://i.ytimg.com/vi/{i}/mqdefault.jpg', raw=True, timeout=15)
            with open(p, 'wb') as fh:
                fh.write(data)
        except ytlib.FetchError:
            pass
    with cf.ThreadPoolExecutor(8) as pool_:
        list(pool_.map(get, ids))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('folder')
    ap.add_argument('--keyword')
    args = ap.parse_args()
    v = ytlib.load_json(os.path.join(args.folder, 'video.json'))
    items = pool(args.folder, v['id'])
    print(f'{len(items)} videos comparables')
    for rid in rules(args.keyword):
        ev = evaluate(rid, items, args.keyword)
        print(json.dumps({k: ev[k] for k in ('rule', 'verdict', 'summary')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
