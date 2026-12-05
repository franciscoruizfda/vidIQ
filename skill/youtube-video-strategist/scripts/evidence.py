"""Evidencia con ejemplos reales para las recomendaciones.

Para cada recomendación compara, entre videos comparables (competencia de la búsqueda y
videos del canal), cómo rinden los que hacen lo que se recomienda frente a los que no, y
muestra los mejores ejemplos que lo siguen. Es una correlación en una muestra chica: sirve
para ilustrar y justificar, no demuestra causa.
"""
import re
import statistics as st

import textkit as tk
import ytlib


def _age(v):
    d = ytlib.parse_date(v.get('published_at'))
    return max((ytlib.now_utc() - d).total_seconds() / 86400, 0.5) if d else None


def prepare(target, channel, comp, thumb_metrics=None):
    """Lista de pares comparables con métricas de rendimiento."""
    seen, peers = {target.get('id')}, []
    for origin, data in (('competencia', comp), ('canal', channel)):
        for v in (data or {}).get('videos', []):
            if not v.get('id') or v['id'] in seen or v.get('views') is None or not v.get('title'):
                continue
            seen.add(v['id'])
            age = _age(v)
            p = dict(v, origin=origin, age_days=round(age) if age else None,
                     vpd=v['views'] / age if age else None,
                     vps=v['views'] / v['channel_subscribers'] if v.get('channel_subscribers') else None)
            if thumb_metrics and v['id'] in thumb_metrics:
                p['thumb'] = thumb_metrics[v['id']]
            peers.append(p)
    dated = sum(1 for p in peers if p['vpd'] is not None)
    metric = 'vpd' if peers and dated >= 0.6 * len(peers) else 'views'
    for p in peers:
        p['perf'] = p['vpd'] if metric == 'vpd' else p['views']
    return [p for p in peers if p['perf'] is not None], metric


METRIC_LABEL = {'vpd': 'vistas por día', 'views': 'vistas'}


def _title_has_trigger(t):
    return bool(re.search(r'\d', t) or '?' in t or tk.find_terms(t, tk.CURIOSITY) or tk.find_terms(t, tk.EMOTION)
                or tk.MONEY.search(t))


def traits(kw):
    """clave → (descripción de quienes lo cumplen, función que devuelve True/False/None)."""
    kw_stems = [tk.stem(w) for w in tk.words(tk.norm(kw)) if w not in tk.STOP] if kw else []

    def kw_pos(v):
        """Posición (en caracteres) de la palabra clave en el título, aceptando variantes por raíz
        («pan sin amasar» cuenta para «pan sin amasado»). None si no está."""
        if not kw_stems:
            return None
        t = tk.norm(v['title'])
        exact = t.find(tk.norm(kw))
        if exact >= 0:
            return exact
        found = {}
        for m in re.finditer(r"[a-z0-9ñç']+", t):
            st_ = tk.stem(m.group())
            if st_ in kw_stems and st_ not in found:
                found[st_] = m.start()
        return min(found.values()) if len(found) == len(set(kw_stems)) else None

    def desc(v):
        return v.get('description') if v.get('description') is not None and v.get('source') != 'yt-dlp (lista)' else None

    def thumb(key, fn):
        return lambda v: fn(v['thumb'][key]) if v.get('thumb') else None

    return {
        'caps': ('usan mayúsculas con moderación (≤50% de palabras)', lambda v: tk.caps_ratio(v['title']) <= 0.5),
        'title_len': ('tienen títulos de hasta 70 caracteres', lambda v: len(v['title']) <= 70),
        'title_min': ('tienen títulos de al menos 20 caracteres', lambda v: len(v['title']) >= 20),
        'kw_in_title': (f'incluyen «{kw}» (o una variante) en el título', lambda v: kw_pos(v) is not None if kw else None),
        'kw_front': (f'ponen «{kw}» (o una variante) en los primeros 40 caracteres', lambda v: (kw_pos(v) is not None and kw_pos(v) <= 40) if kw else None),
        'trigger': ('tienen un disparador (número, pregunta, cifra, tensión o resultado)', lambda v: _title_has_trigger(v['title'])),
        'no_clickbait': ('evitan fórmulas de clickbait', lambda v: not tk.find_terms(v['title'], tk.CLICKBAIT_RISK)),
        'emoji': ('usan como máximo 2 emojis', lambda v: len(tk.EMOJI.findall(v['title'])) <= 2),
        'number': ('incluyen un número en el título', lambda v: bool(re.search(r'\d', v['title']))),
        'question': ('plantean una pregunta en el título', lambda v: '?' in v['title']),
        'first_person': ('hablan en primera persona («probé», «mi»…)', lambda v: bool(tk.find_terms(v['title'], tk.FIRST_PERSON))),
        'chapters': ('tienen capítulos', lambda v: bool(v.get('chapters')) if desc(v) is not None else None),
        'desc_len': ('tienen descripción de 200 caracteres o más', lambda v: len(desc(v)) >= 200 if desc(v) is not None else None),
        'desc_kw': (f'mencionan «{kw}» en las primeras líneas de la descripción',
                    lambda v: (tk.norm(kw) in tk.norm(desc(v)[:150])) if kw and desc(v) is not None else None),
        'hashtags': ('usan entre 1 y 15 hashtags', lambda v: 1 <= len(tk.HASHTAG.findall(desc(v))) <= 15 if desc(v) is not None else None),
        'tags': ('tienen etiquetas', lambda v: bool(v.get('tags')) if v.get('source') not in ('yt-dlp (lista)', 'aportado') else None),
        'thumb_contrast': ('tienen miniaturas con buen contraste a tamaño chico', thumb('contrast_small', lambda x: x >= 45)),
        'thumb_dark': ('tienen miniaturas no demasiado oscuras', thumb('brightness', lambda x: x >= 55)),
        'thumb_bright': ('tienen miniaturas no demasiado claras', thumb('brightness', lambda x: x <= 205)),
        'thumb_clean': ('tienen miniaturas simples (poco desorden visual)', thumb('edge_density', lambda x: x <= 0.22)),
        'thumb_corner': ('dejan libre la esquina de la duración', thumb('corner_busy', lambda x: x <= 0.18)),
    }


def _example(p, metric):
    return {'id': p['id'], 'title': p['title'], 'channel': p.get('channel_title'), 'views': p.get('views'),
            'age_days': p.get('age_days'), 'vpd': round(p['vpd'], 1) if p.get('vpd') else None,
            'vps': round(p['vps'], 2) if p.get('vps') else None, 'origin': p['origin'],
            'url': f"https://www.youtube.com/watch?v={p['id']}"}


def compare(peers, metric, key, kw, desired=True):
    label, fn = traits(kw)[key]
    yes, no = [], []
    for p in peers:
        try:
            val = fn(p)
        except Exception:
            val = None
        if val is None:
            continue
        (yes if val == desired else no).append(p)
    if len(yes) + len(no) < 4 or not yes:
        return None
    med = lambda g: st.median([x['perf'] for x in g]) if g else None  # noqa: E731
    out = {'trait': key, 'label': label, 'metric': METRIC_LABEL[metric], 'n_follow': len(yes), 'n_other': len(no),
           'median_follow': round(med(yes), 1), 'median_other': round(med(no), 1) if no else None,
           'examples': [_example(p, metric) for p in sorted(yes, key=lambda x: -x['perf'])[:3]]}
    if out['median_other']:
        out['lift'] = round(out['median_follow'] / out['median_other'], 2)
    top = sorted(peers, key=lambda x: -x['perf'])[:max(3, len(peers) // 4)]
    top_known = [p for p in top if p in yes or p in no]
    if top_known:
        out['share_top_follow'] = round(sum(p in yes for p in top_known) / len(top_known), 2)
        out['n_top'] = len(top_known)
    return out


# qué rasgo respalda cada recomendación: (clave, valor que se recomienda)
FLAG_TRAITS = [
    (r'MAYÚSCULAS', 'caps'), (r'probable que se corte', 'title_len'), (r'Título muy corto', 'title_min'),
    (r'no aparece literalmente en el título', 'kw_in_title'), (r'aparece tarde en el título', 'kw_front'),
    (r'No hay un disparador', 'trigger'), (r'clickbait', 'no_clickbait'), (r'emojis en el título', 'emoji'),
    (r'sin capítulos', 'chapters'), (r'Descripción breve|Descripción vacía', 'desc_len'),
    (r'primeras líneas visibles de la descripción', 'desc_kw'), (r'Sin hashtags|hashtags: exceso|YouTube ignora todos', 'hashtags'),
    (r'Sin etiquetas públicas', 'tags'), (r'Contraste bajo', 'thumb_contrast'), (r'muy oscura', 'thumb_dark'),
    (r'muy clara', 'thumb_bright'), (r'desorden visual', 'thumb_clean'), (r'esquina inferior derecha', 'thumb_corner'),
]


def attach(flags, peers, metric, kw):
    """Agrega 'evidence_data' a las recomendaciones que tienen un rasgo comparable."""
    for f in flags:
        for pattern, key in FLAG_TRAITS:
            if re.search(pattern, f['msg']):
                ev = compare(peers, metric, key, kw)
                if ev:
                    f['evidence_data'] = ev
                break


def patterns(peers, metric, kw, target=None):
    """Rasgos que más separan a los videos que mejor rinden en esta muestra."""
    out = []
    for key in traits(kw):
        ev = compare(peers, metric, key, kw)
        if ev and ev.get('lift') and ev['n_follow'] >= 3 and ev['n_other'] >= 3:
            if target is not None:
                try:
                    ev['target_follows'] = traits(kw)[key][1](target)
                except Exception:
                    ev['target_follows'] = None
            out.append(ev)
    out.sort(key=lambda e: -abs(e['lift'] - 1))
    # rasgos que parten la muestra exactamente igual (p. ej. «incluye la palabra clave» y «la pone
    # al principio») dicen lo mismo: se deja solo el primero
    seen, uniq = set(), []
    for e in out:
        sig = (e['n_follow'], e['n_other'], e['median_follow'], e['median_other'])
        if sig not in seen:
            seen.add(sig)
            uniq.append(e)
    return uniq[:6]


def winners(peers, metric, n=8):
    """Videos comparables que mejor funcionaron, normalizando por tamaño de canal cuando se puede."""
    with_subs = [p for p in peers if p.get('vps')]
    if len(with_subs) >= max(4, len(peers) // 2):
        ranked = sorted(with_subs, key=lambda p: -p['vps'])
        basis = 'vistas por suscriptor del canal'
    else:
        ranked = sorted(peers, key=lambda p: -p['perf'])
        basis = METRIC_LABEL[metric]
    vals = [p['perf'] for p in peers]
    med = st.median(vals) if vals else None
    items = []
    for p in ranked[:n]:
        e = _example(p, metric)
        e['x_median'] = round(p['perf'] / med, 1) if med else None
        e['duration'] = ytlib.hms(p.get('duration_s'))
        e['title_len'] = len(p['title'])
        items.append(e)
    return {'basis': basis, 'items': items, 'n': len(peers)}
