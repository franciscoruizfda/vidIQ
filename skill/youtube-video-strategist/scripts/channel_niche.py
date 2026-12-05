#!/usr/bin/env python3
"""Pruebas de otros canales para el análisis de un canal: qué funciona en su nicho.

Busca en YouTube los temas de los éxitos del canal (como un espectador anónimo) y junta
videos de OTROS canales del mismo tema: mismo público buscado. Con esos videos:

- arma las acciones de «Hacé esto primero», cada una respaldada por la comparación en el
  propio canal y en los otros canales, con ejemplos concretos;
- elige miniaturas de otros canales que rinden bien y se parecen en estética a los éxitos
  del canal (brillo, color, contraste, detalle).

Rendimiento de un video de otro canal = vistas por día desde la publicación dividido por la
mediana del grupo. Es una correlación con datos públicos, no una prueba de causa: se informa
el tamaño de la muestra y nunca se recomienda algo que el nicho contradice.
"""
import concurrent.futures as cf
import math
import os
import re
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analyze_thumbnail as thumbs  # noqa: E402
import evidence  # noqa: E402
import textkit as tk  # noqa: E402
import ytlib  # noqa: E402

THUMB_KEYS = ('brightness', 'contrast_small', 'saturation', 'colorfulness', 'edge_density', 'corner_busy')
TDIR = 'niche_thumbs'
# solo videos de otros canales publicados hace poco: el juego o el tema cambian y lo viejo ya no sirve de referencia
RECENT_DAYS = int(os.environ.get('LUPA_NICHE_DAYS') or 120)
MIN_RECENT = 15  # con menos de esto, se amplía a un año para no quedarse sin referencias

# acción concreta para cada regla de evidence.rules (qué hacer, área)
RULE_ACTION = {
    'caps': ('Escribí en MAYÚSCULAS solo 1 o 2 palabras del título', 'título'),
    'title_long': ('Mantené los títulos en 70 caracteres o menos', 'título'),
    'trigger': ('Poné en cada título un número, una pregunta o un resultado concreto', 'título'),
    'emoji': ('Usá como mucho un emoji por título', 'título'),
    'thumb_contrast': ('Subí el contraste de las miniaturas para que se lean a tamaño chico', 'miniatura'),
    'thumb_dark': ('Hacé miniaturas más luminosas', 'miniatura'),
    'thumb_clutter': ('Simplificá las miniaturas: menos elementos y un solo foco', 'miniatura'),
    'thumb_corner': ('Dejá libre la esquina de abajo a la derecha (ahí va la duración)', 'miniatura'),
}


# por qué funciona y cómo aplicarlo (para el detalle de cada acción)
WHY = {
    'caps': 'Un título todo en mayúsculas se lee como un grito y cuesta escanearlo. Resaltar 1 o 2 palabras guía la vista hacia lo importante.',
    'title_long': 'En el celular y en sugeridos los títulos largos se cortan: lo que pasa de unos 70 caracteres casi no se ve.',
    'trigger': 'Un número, una pregunta o un resultado concreto le dicen al espectador qué gana con el clic y abren curiosidad.',
    'emoji': 'Varios emojis ocupan lugar y le restan claridad al título; uno solo puede funcionar como marca.',
    'thumb_contrast': 'Las miniaturas se ven chiquitas en el celular: sin contraste, el sujeto se mezcla con el fondo.',
    'thumb_dark': 'En el feed, las miniaturas luminosas resaltan entre las demás; las oscuras se pierden.',
    'thumb_clutter': 'Con muchos elementos el ojo no sabe dónde mirar; un solo foco se entiende en medio segundo.',
    'thumb_corner': 'YouTube tapa la esquina de abajo a la derecha con la duración del video.',
    'duración': 'La duración define qué promesa podés cumplir y cuánto tiempo de reproducción suma cada vista.',
    'tema': 'Tu audiencia ya demostró que quiere este tema: repetirlo con otro ángulo es la apuesta más segura.',
    'tema nuevo': 'Si a varios canales del mismo tema les funciona, el público que buscás ya lo está pidiendo.',
}
HOW = {
    'caps': ['Elegí 1 o 2 palabras que cargan la promesa (MEJOR, GANÉ, PROS) y dejá el resto en minúsculas.',
             'Revisá cómo se ve en el celular: lo resaltado tiene que leerse primero.'],
    'title_long': ['Poné la idea principal en los primeros 40 caracteres.', 'Sacá lo que se repite en la miniatura.'],
    'trigger': ['Número: «5 ajustes…», «en 30 días».', 'Pregunta: «¿Cuál es la mejor…?».',
                'Resultado: «Así gané…», «Pasé de X a Y».'],
    'emoji': ['Si usás emoji, que sea uno y al final del título.'],
    'thumb_contrast': ['Separá figura y fondo: sujeto claro sobre fondo oscuro o al revés.', 'Sumá borde o halo al sujeto.'],
    'thumb_dark': ['Subí la exposición y la saturación.', 'Usá fondos claros o de color, no escenas nocturnas.'],
    'thumb_clutter': ['Un sujeto, una idea y como mucho 3 palabras.', 'Borrá elementos que no se entienden a tamaño chico.'],
    'thumb_corner': ['Dejá libre la esquina de abajo a la derecha: ahí va la duración.'],
    'duración': ['Planificá el guion para esa duración, sin estirar ni cortar de más.', 'Si el tema da para más, partilo en dos videos.'],
    'tema': ['Buscá un ángulo nuevo del mismo tema: otra pregunta, otra comparación, otro resultado.',
             'Tomá el título y la miniatura de tu éxito como base.'],
    'tema nuevo': ['Mirá cómo lo titularon y qué miniatura usaron los ejemplos, y hacé tu versión.',
                   'Sumale tu experiencia o tus resultados: es lo que te diferencia.'],
}


def median(vals):
    vals = [v for v in vals if v is not None]
    return st.median(vals) if vals else None


def _clean(t):
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\s#+]', ' ', t or '')).strip().lower()


def anchor_stems(videos, k=12):
    """Raíces de las palabras más frecuentes en los títulos del canal: definen «el tema»."""
    cnt = {}
    for v in videos:
        for s in evidence.stems(v.get('title')):
            cnt[s] = cnt.get(s, 0) + 1
    return {s for s, _ in sorted(cnt.items(), key=lambda kv: -kv[1])[:k]}


def dominants(videos, share=0.4):
    """Palabras que aparecen en buena parte de los títulos del canal (p. ej. el juego): [(palabra, raíz)], la más común primero."""
    cnt, n = {}, 0
    for v in videos:
        n += 1
        for w in set(tk.content_words(_clean(v.get('title')))):
            cnt[w] = cnt.get(w, 0) + 1
    # orden fijo (frecuencia y después alfabético): el resultado no puede depender del orden interno de Python
    return [(w, tk.stem(tk.strip_accents(w))) for w, c in sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0])) if n and c >= share * n]


def queries(videos, limit=8):
    """Búsquedas del tema: títulos de los mayores éxitos (recortados) y frases frecuentes de los éxitos."""
    ranked = sorted([v for v in videos if v.get('perf') is not None], key=lambda v: -v['perf'])
    qs = []
    for v in ranked[:5]:
        ws = tk.content_words(_clean(v.get('title')))[:6]
        if len(ws) >= 2:
            qs.append(' '.join(ws))
    top_t = [v.get('title') or '' for v in ranked[:max(6, len(ranked) // 3)]]
    dom = dominants(videos)
    for p, _ in tk.top_phrases([_clean(t) for t in top_t], limit=12, min_count=2):
        if len(p.split()) < 2 or any(p in q for q in qs):
            continue
        qs.append(p)
        if len(qs) >= limit:
            break
    if dom:  # sin la palabra del tema (p. ej. el juego) la búsqueda trae videos de otra cosa
        qs = [q if {d[1] for d in dom} & evidence.stems(q) else f'{q} {dom[0][0]}' for q in qs]
    return list(dict.fromkeys(q for q in qs if q))[:limit]


def redo_queries(videos, k=5):
    """Búsquedas con los títulos de los videos propios que rindieron menos: referencias específicas para rehacerlos."""
    weak = sorted([v for v in videos if v.get('perf') is not None and v['perf'] < 1 and (v.get('age_days') or 99) >= 7],
                  key=lambda v: (v['perf'], v['id']))
    dom = dominants(videos)
    qs = []
    for v in weak:
        ws = tk.content_words(_clean(v.get('title')))[:6]
        if len(ws) < 2:
            continue
        q = ' '.join(ws)
        if dom and not ({d[1] for d in dom} & evidence.stems(q)):
            q += ' ' + dom[0][0]
        if q not in qs:
            qs.append(q)
        if len(qs) >= k:
            break
    return qs


def _thumb(item, tdir):
    p = os.path.join(tdir, f"{item['id']}.jpg")
    try:
        if not os.path.exists(p):
            data = ytlib.http_get(f"https://i.ytimg.com/vi/{item['id']}/mqdefault.jpg", raw=True, timeout=15)
            with open(p, 'wb') as fh:
                fh.write(data)
        if not thumbs.available():
            return None
        m = thumbs.metrics(p)
        return {k: m[k] for k in THUMB_KEYS}
    except Exception:
        return None


def collect(out, meta, videos, lang=None, region=None, include_shorts=False, max_thumbs=140):
    """Busca videos de otros canales del mismo tema. Escribe niche.json y niche_thumbs/."""
    qs = queries(videos)
    qs += [q for q in redo_queries(videos) if q not in qs]
    own = meta.get('id')
    found, errors = {}, []

    def search(job):
        q, params = job
        try:
            return q, ytlib.innertube_search(q, lang or ytlib.META_LANG, region, params=params)[0], None
        except ytlib.FetchError as exc:
            return q, [], str(exc)
    # cada búsqueda tres veces: por relevancia, lo relevante de este año y lo más nuevo (para tener videos recientes)
    jobs = [(q, p) for q in qs for p in (ytlib.SEARCH_RELEVANCE, ytlib.SEARCH_THIS_YEAR, ytlib.SEARCH_NEWEST)]
    with cf.ThreadPoolExecutor(8) as pool:
        for q, items, err in pool.map(search, jobs):
            if err:
                errors.append(f'{q}: {err}')
            for x in items:
                if x.get('channel_id') and x['channel_id'] == own:
                    continue
                if not include_shorts and x.get('duration_s') is not None and x['duration_s'] <= 180:
                    continue
                qq = found.setdefault(x['id'], dict(x, queries=[]))['queries']
                if q not in qq:
                    qq.append(q)
    items = list(found.values())
    tdir = os.path.join(out, TDIR)
    os.makedirs(tdir, exist_ok=True)
    ranked = sorted(items, key=lambda x: (not _recent(x, RECENT_DAYS), -(x.get('views') or 0)))[:max_thumbs]
    metrics = {}
    with cf.ThreadPoolExecutor(8) as pool:
        for x, m in zip(ranked, pool.map(lambda x: _thumb(x, tdir), ranked)):
            if m:
                metrics[x['id']] = m
    data = {'queries': qs, 'videos': items, 'thumb_metrics': metrics, 'errors': errors,
            'fetched_at': ytlib.now_utc().isoformat(timespec='seconds')}
    ytlib.save_json(os.path.join(out, 'niche.json'), data)
    return data


def _age_days(x):
    pub = ytlib.parse_date(x.get('published_at'))
    return max((ytlib.now_utc() - pub).total_seconds() / 86400, 0.5) if pub else None


def _recent(x, days):
    age = _age_days(x)
    return age is not None and age <= days


def niche_items(niche, channel_videos, days=None):
    """Videos de otros canales del tema con 'perf' (vistas/día frente a la mediana del grupo)."""
    anchor = anchor_stems(channel_videos)
    dom = {d[1] for d in dominants(channel_videos)}
    tm = niche.get('thumb_metrics') or {}
    out = []
    for x in niche.get('videos') or []:
        if x.get('views') is None:
            continue
        st_ = evidence.stems(x.get('title'))
        if dom and not (dom & st_) and len(st_ & anchor) < 2:
            continue  # la búsqueda trae ruido: debe nombrar el tema principal del canal o compartir varias palabras
        if anchor and not (st_ & anchor):
            continue
        pub = ytlib.parse_date(x.get('published_at'))
        age = max((ytlib.now_utc() - pub).total_seconds() / 86400, 0.5) if pub else None
        if age is None or age < 3:
            continue
        out.append(dict(x, vpd=x['views'] / age, age_days=round(age), source='otro canal', thumb=tm.get(x['id'])))
    # solo lo reciente (por defecto, los últimos 4 meses); si casi no hay, se amplía a un año
    days = days or RECENT_DAYS
    recent = [x for x in out if x['age_days'] <= days]
    if len(recent) < MIN_RECENT and days < 365:
        days = 365
        recent = [x for x in out if x['age_days'] <= days]
    out = [dict(x, window=days) for x in recent]
    base = median([x['vpd'] for x in out])
    for x in out:
        x['perf'] = round(x['vpd'] / base, 2) if base else None
        x['perf_label'] = 'vistas/día vs mediana del tema'
    return [x for x in out if x.get('perf') is not None]


def _ex(x):
    e = evidence._example(x)
    e['duration'] = ytlib.hms(x.get('duration_s')) if x.get('duration_s') else None
    return e


def _proof(ev):
    if not ev or ev.get('verdict') in (None, 'pocos datos'):
        return None
    return {'ratio': ev.get('ratio'), 'verdict': ev['verdict'], 'n': ev['n_yes'] + ev['n_no'], 'n_yes': ev['n_yes'],
            'n_no': ev['n_no'], 'summary': ev.get('summary')}


def _has(title, phrase):
    return re.search(r'(?<!\w)' + re.escape(tk.norm(phrase)) + r'(?!\w)', tk.norm(_clean(title))) is not None


def _cmp(label, yes, no):
    """Comparación para el detalle: mediana de rendimiento de los que lo hacen y de los que no."""
    my, mn = median([x['perf'] for x in yes]), median([x['perf'] for x in no])
    return {'label': label, 'yes': round(my, 2) if my is not None else None, 'no': round(mn, 2) if mn is not None else None,
            'n_yes': len(yes), 'n_no': len(no)}


def _split(items, fn):
    yes, no = [], []
    for x in items:
        try:
            r = fn(x)
        except Exception:
            r = None
        if r is True:
            yes.append(x)
        elif r is False:
            no.append(x)
    return yes, no


def _phrase_ratio(items, phrase):
    yes = [x['perf'] for x in items if _has(x.get('title'), phrase)]
    no = [x['perf'] for x in items if not _has(x.get('title'), phrase)]
    if len(yes) < 3 or len(no) < 3:
        return None, len(yes)
    my, mn = median(yes), median(no)
    return (round(my / mn, 2) if mn else None), len(yes)


def actions(own, others, m, recent_n=10):
    """Acciones concretas, ordenadas por respaldo: en el canal y en otros canales del tema.

    own: videos del canal con 'perf' (y 'thumb'); others: niche_items(); m: métricas del canal.
    Si salen menos de 3, se aceptan reglas que ya cumple parte de los últimos videos y más temas nuevos.
    """
    out = _actions(own, others, m, recent_n)
    if len(out) < 3:
        more = _actions(own, others, m, recent_n, loose=True)
        seen = {a['id'] for a in out}
        out += [a for a in more if a['id'] not in seen][:3 - len(out)]
    return out


def _actions(own, others, m, recent_n=10, loose=False):
    min_gap, n_new = (0.15, 4) if loose else (0.3, 2)
    acts = []
    recent = sorted([v for v in own if v.get('age_days') is not None], key=lambda v: v['age_days'])[:recent_n]

    # ---- empaquetado (título y miniatura): reglas comparables
    for rid, (title, area) in RULE_ACTION.items():
        ev_own = evidence.evaluate(rid, own, None)
        ev_niche = evidence.evaluate(rid, others, None)
        po, pn = _proof(ev_own), _proof(ev_niche)
        if (po and po['verdict'] == 'contradice') or (pn and pn['verdict'] == 'contradice'):
            continue
        sup = [p for p in (po, pn) if p and p['verdict'] == 'apoya']
        if not sup:
            continue
        pred = evidence.rules(None)[rid][2]
        flags = [r for r in (pred(v) for v in recent) if r is not None]
        if not flags:
            continue
        gap = 1 - sum(flags) / len(flags)  # parte de los últimos videos que NO lo hace
        if gap < min_gap:
            continue
        score = gap * (sum(math.log(p['ratio']) for p in sup) + (0.4 if len(sup) == 2 else 0))
        do, dont = evidence.rules(None)[rid][:2]
        detail = {'do': do, 'dont': dont, 'why_long': WHY.get(rid), 'how': HOW.get(rid, []),
                  'compare': [_cmp('Tu canal', *_split(own, pred)), _cmp('Otros canales del tema', *_split(others, pred))],
                  'missing': [_ex(v) for v in recent if pred(v) is False][:4],
                  'videos': [_ex(x) for x in sorted(_split(others, pred)[0], key=lambda x: (-x['perf'], x['id']))[:8]]}
        acts.append({'id': rid, 'kind': 'regla', 'area': area, 'title': title, 'detail': detail,
                     'why': f"{round(gap * 100)}% de tus últimos {len(flags)} videos no lo hace.",
                     'own': po if po and po['verdict'] == 'apoya' else None,
                     'niche': pn if pn and pn['verdict'] == 'apoya' else None,
                     'examples': (ev_niche or {}).get('examples', [])[:4] if pn and pn['verdict'] == 'apoya' else [],
                     'own_examples': (ev_own or {}).get('examples', [])[:3] if po and po['verdict'] == 'apoya' else [],
                     'score': round(score, 3)})

    # ---- temas que ya funcionan en el canal: hacer más
    common_niche = {p for p, c in tk.top_phrases([_clean(x.get('title')) for x in others], limit=40, min_count=2)
                    if others and c > 0.6 * len(others)}
    for phrase, _ in (m.get('hit_phrases') or [])[:5]:
        if phrase in common_niche:
            continue
        r_own, n_own = _phrase_ratio(own, phrase)
        r_n, n_n = _phrase_ratio(others, phrase)
        if not r_own or r_own < (1.15 if loose else 1.3) or (r_n is not None and r_n < (0.85 if loose else 0.9)):
            continue
        sup = math.log(r_own) + (math.log(r_n) if r_n and r_n > 1 else 0)
        ex_n = sorted([x for x in others if _has(x.get('title'), phrase) and x['perf'] >= 1], key=lambda x: -x['perf'])[:4]
        ex_o = sorted([x for x in own if _has(x.get('title'), phrase)], key=lambda x: -x['perf'])[:3]
        has = lambda x: _has(x.get('title'), phrase)  # noqa: E731
        detail = {'do': f'hablan de «{phrase}»', 'dont': 'tratan otros temas', 'why_long': WHY['tema'], 'how': HOW['tema'],
                  'compare': [_cmp('Tu canal', *_split(own, has)), _cmp('Otros canales del tema', *_split(others, has))],
                  'missing': [],
                  'videos': [_ex(x) for x in sorted([x for x in others if has(x)], key=lambda x: (-x['perf'], x['id']))[:8]]}
        acts.append({'id': 'tema:' + phrase, 'kind': 'tema', 'area': 'tema', 'title': f'Hacé más videos sobre «{phrase}»', 'detail': detail,
                     'why': f'Es lo que más se repite en tus éxitos ({n_own} videos).',
                     'own': {'ratio': r_own, 'verdict': 'apoya', 'n': len(own), 'n_yes': n_own},
                     'niche': {'ratio': r_n, 'verdict': 'apoya', 'n': len(others), 'n_yes': n_n} if r_n and r_n > 1 else None,
                     'examples': [_ex(x) for x in ex_n], 'own_examples': [_ex(x) for x in ex_o],
                     'score': round(sup * 0.9, 3)})

    # ---- temas que funcionan en otros canales y el canal no tocó
    for idea in new_topics(own, others, common_niche, min_ratio=1.25 if loose else 1.4)[:n_new]:
        acts.append(idea)

    # ---- duración
    def bucket(sec):
        for label, lo, hi in (('menos de 8 min', 180, 480), ('8 a 15 min', 480, 900), ('15 a 30 min', 900, 1800), ('más de 30 min', 1800, 10 ** 9)):
            if sec is not None and lo < sec <= hi:
                return label
    def by_bucket(items):
        g = {}
        for x in items:
            b = bucket(x.get('duration_s'))
            if b:
                g.setdefault(b, []).append(x['perf'])
        return {b: (median(v), len(v)) for b, v in g.items() if len(v) >= 3}
    bo, bn = by_bucket(own), by_bucket(others)
    if bo:
        best = max(bo, key=lambda b: bo[b][0])
        rest_o = median([x['perf'] for x in own if bucket(x.get('duration_s')) not in (best, None)])
        r_own = round(bo[best][0] / rest_o, 2) if rest_o else None
        rest_n = median([x['perf'] for x in others if bucket(x.get('duration_s')) not in (best, None)])
        r_n = round(bn[best][0] / rest_n, 2) if best in bn and rest_n else None
        share = sum(1 for v in recent if bucket(v.get('duration_s')) == best) / len(recent) if recent else 1
        if r_own and r_own >= (1.12 if loose else 1.25) and share < (0.75 if loose else 0.6) and (r_n is None or r_n >= 0.9):
            ex_n = sorted([x for x in others if bucket(x.get('duration_s')) == best and x['perf'] >= 1], key=lambda x: -x['perf'])[:4]
            inb = lambda x: bucket(x.get('duration_s')) == best if bucket(x.get('duration_s')) else None  # noqa: E731
            order = ['menos de 8 min', '8 a 15 min', '15 a 30 min', 'más de 30 min']
            detail = {'do': f'duran {best}', 'dont': 'tienen otra duración', 'why_long': WHY['duración'], 'how': HOW['duración'],
                      'compare': [_cmp('Tu canal', *_split(own, inb)), _cmp('Otros canales del tema', *_split(others, inb))],
                      'buckets': [{'label': b, 'own': round(bo[b][0], 2) if b in bo else None, 'n_own': bo[b][1] if b in bo else 0,
                                   'niche': round(bn[b][0], 2) if b in bn else None, 'n_niche': bn[b][1] if b in bn else 0} for b in order],
                      'missing': [_ex(v) for v in recent if bucket(v.get('duration_s')) not in (best, None)][:4],
                      'videos': [_ex(x) for x in ex_n]}
            acts.append({'id': 'duracion', 'kind': 'duración', 'area': 'duración', 'title': f'Apuntá a videos de {best}', 'detail': detail,
                         'why': f'Solo {round(share * 100)}% de tus últimos videos dura eso.',
                         'own': {'ratio': r_own, 'verdict': 'apoya', 'n': len(own), 'n_yes': bo[best][1]},
                         'niche': {'ratio': r_n, 'verdict': 'apoya', 'n': len(others), 'n_yes': bn[best][1]} if r_n and r_n > 1 else None,
                         'examples': [_ex(x) for x in ex_n], 'own_examples': [],
                         'score': round((1 - share) * (math.log(r_own) + (math.log(r_n) if r_n and r_n > 1 else 0)), 3)})

    for a in acts:
        a['level'] = 'alta' if a['own'] and a['niche'] else 'media'
    acts.sort(key=lambda a: (-(a['own'] is not None and a['niche'] is not None), -a['score']))
    # variedad: como mucho 2 acciones por área
    out, per = [], {}
    for a in acts:
        if per.get(a['area'], 0) >= 2:
            continue
        per[a['area']] = per.get(a['area'], 0) + 1
        out.append(a)
    return out[:6]


def _idea_label(vids, skip):
    """Nombre de una idea: palabras del mejor título que se repiten en al menos la mitad de los videos del grupo."""
    count = {}
    for x in vids:
        for s_ in evidence.stems(x.get('title')):
            count[s_] = count.get(s_, 0) + 1
    best = max(vids, key=lambda x: (x['perf'], x['id']))
    words = []
    for pos, w in enumerate(tk.content_words(_clean(best.get('title')))):
        s_ = tk.stem(tk.strip_accents(w))
        if s_ in skip or count.get(s_, 0) < max(2, len(vids) / 2) or w in [x[2] for x in words]:
            continue
        words.append((-count[s_], pos, w))
    keep = sorted(sorted(words)[:4], key=lambda x: x[1])  # las 4 más repetidas, en el orden del título
    label = ' '.join(w for _, _, w in keep)
    # dicho como en el título («conseguir la tienda gratis»), no como lista de palabras («mejores conseguir tienda gratis»)
    span = _natural(best.get('title'), {tk.stem(tk.strip_accents(w)) for _, _, w in keep}).lower()
    return span if len(span.split()) >= 2 and len(_content(span)) >= 2 else label


def new_topics(own, others, common=(), min_ratio=1.4):
    """Ideas que rinden en varios canales del nicho y el canal no hizo, como acciones."""
    skip = {d[1] for d in dominants(own)} | {d[1] for d in dominants(others)}
    stars = [x for x in others if x['perf'] >= 1.5]
    cands = []
    for phrase, _ in tk.top_phrases([_clean(x.get('title')) for x in stars], limit=30, min_count=2):
        if phrase in common or len(phrase.split()) < 2:
            continue
        ids = {x['id'] for x in others if _has(x.get('title'), phrase)}
        if len(ids) >= 2:
            cands.append(ids)
    clusters = []
    for ids in sorted(cands, key=lambda c: (-len(c), sorted(c))):
        for cl in clusters:
            if len(cl & ids) >= 0.5 * min(len(cl), len(ids)):
                cl |= ids
                break
        else:
            clusters.append(set(ids))
    own_stems = [evidence.stems(v.get('title')) for v in own]
    case = Casing([x.get('title') for x in list(own) + list(others)])
    out = []
    for cl in clusters:
        vids = [x for x in others if x['id'] in cl]
        rest = [x['perf'] for x in others if x['id'] not in cl]
        if len(vids) < 3 or len(rest) < 3:
            continue
        r = median([x['perf'] for x in vids]) / (median(rest) or 1)
        chans = {x.get('channel_title') for x in vids if x.get('channel_title')}
        label = case.text(_idea_label(vids, skip), first=False)  # con tildes: «configuración»
        if r < min_ratio or len(chans) < 2 or len(label.split()) < 2:
            continue
        ls = evidence.stems(label)
        overlap = sorted(((len(ls & o) / len(ls), i) for i, o in enumerate(own_stems)), reverse=True)
        if overlap and overlap[0][0] >= 0.75:
            continue  # el canal ya hizo un video así
        close = own[overlap[0][1]] if overlap and overlap[0][0] >= 0.4 else None
        why = (f"Tenés «{close.get('title')}», pero no esta variante, que funciona en {len(chans)} canales de tu tema." if close
               else f'Funciona en {len(chans)} canales de tu tema y vos todavía no lo hiciste.')
        ex = sorted(vids, key=lambda x: (-x['perf'], x['id']))[:4]
        detail = {'do': f'tratan «{label}»', 'dont': 'tratan otros temas', 'why_long': WHY['tema nuevo'], 'how': HOW['tema nuevo'],
                  'compare': [_cmp('Otros canales del tema', vids, [x for x in others if x['id'] not in cl])],
                  'closest': _ex(close) if close else None, 'missing': [],
                  'videos': [_ex(x) for x in sorted(vids, key=lambda x: (-x['perf'], x['id']))[:8]]}
        out.append({'id': 'nuevo:' + label, 'kind': 'tema nuevo', 'area': 'tema', 'title': f'Probá un video sobre «{label}»', 'detail': detail,
                    'label': label,
                    'why': why,
                    'own': None, 'niche': {'ratio': round(r, 2), 'verdict': 'apoya', 'n': len(others), 'n_yes': len(vids)},
                    'examples': [_ex(x) for x in ex], 'own_examples': [], 'score': round(math.log(r) * 0.8, 3)})
    return sorted(out, key=lambda a: -a['score'])


def _topic_stems(title, skip):
    """Palabras del título sin las que comparte todo el tema (p. ej. el juego); si no queda ninguna, todas."""
    full = evidence.stems(title)
    return (full - skip) or full


def _sim(a, b):
    return len(a & b) / len(a | b) if a and b else 0.0


def reference_channels(others, k=12):
    """Canales del mismo tema que más se destacan: cuántos videos aparecieron y cómo rinden."""
    by = {}
    for x in others:
        key = x.get('channel_id') or x.get('channel_title')
        if key:
            by.setdefault(key, []).append(x)
    rows = []
    for key, vids in by.items():
        med = median([x['perf'] for x in vids])
        best = max(vids, key=lambda x: (x['perf'], x['id']))
        rows.append({'id': vids[0].get('channel_id'), 'title': vids[0].get('channel_title'), 'n': len(vids),
                     'median_perf': round(med, 2), 'best': _ex(best),
                     'url': f"https://www.youtube.com/channel/{vids[0]['channel_id']}" if vids[0].get('channel_id') else None,
                     'score': med * math.log(1 + len(vids))})
    rows.sort(key=lambda r: (-r['score'], r['title'] or ''))
    return [r for r in rows if r['median_perf'] >= 0.8][:k]


def packaging(own, others, k_ideas=12, k_redo=5):
    """Cómo empaquetan otros canales del tema: ideas para próximos videos y referencias para rehacer videos propios."""
    skip = {d[1] for d in dominants(own)} | {d[1] for d in dominants(others)}
    own_st = [(v, _topic_stems(v.get('title'), skip)) for v in own]
    # ideas: lo que mejor rinde en otros canales, variado (máx. 2 por canal) y distinto de lo que el canal ya hizo
    ideas, per, seen = [], {}, set()
    for x in sorted(others, key=lambda x: (-x['perf'], x['id'])):
        if x['perf'] < 1.3:
            break
        c = x.get('channel_title') or x['id']
        if per.get(c, 0) >= 2 or tk.norm(x.get('title')) in seen:
            continue
        seen.add(tk.norm(x.get('title')))
        st_ = _topic_stems(x.get('title'), skip)
        near = max(((_sim(st_, o), v) for v, o in own_st), key=lambda t: t[0], default=(0, None))
        per[c] = per.get(c, 0) + 1
        ideas.append(dict(_ex(x), done=near[0] >= 0.5, like=near[1].get('title') if near[0] >= 0.5 else None))
        if len(ideas) >= k_ideas:
            break
    ideas.sort(key=lambda i: i['done'])  # primero las que el canal todavía no hizo
    # rehacer: videos propios que rindieron por debajo de lo normal, con versiones del mismo tema que funcionan
    redo, done_t, used = [], set(), set()
    weak = sorted([v for v in own if v.get('perf') is not None and v['perf'] < 1], key=lambda v: (v['perf'], v['id']))
    for v, st_ in [(v, _topic_stems(v.get('title'), skip)) for v in weak]:
        if tk.norm(v.get('title')) in done_t:
            continue
        done_t.add(tk.norm(v.get('title')))
        # parecido al video, que rinda, y variado: un video por canal y sin repetir los ya usados si hay alternativas
        refs = sorted(((_sim(st_, _topic_stems(x.get('title'), skip)) - (0.12 if x['id'] in used else 0), x)
                       for x in others if x['perf'] >= 1.5), key=lambda t: (-t[0], -t[1]['perf'], t[1]['id']))
        picked, titles, chans = [], set(), set()
        for sim, x in refs:
            c = x.get('channel_title') or x['id']
            if sim < 0.12 or tk.norm(x.get('title')) in titles or c in chans:
                continue
            titles.add(tk.norm(x.get('title')))
            chans.add(c)
            used.add(x['id'])
            picked.append(dict(_ex(x), similarity=round(max(sim, 0), 2)))
            if len(picked) >= 3:
                break
        refs = picked
        if refs:
            redo.append({'video': _ex(v), 'refs': refs})
        if len(redo) >= k_redo:
            break
    return {'ideas': ideas, 'redo': redo}


def look_alikes(own_top, others, k=8):
    """Miniaturas de otros canales que rinden bien y se parecen en estética a los éxitos del canal."""
    ref = [v['thumb'] for v in own_top if v.get('thumb')]
    good = [x for x in others if x.get('thumb') and x['perf'] >= 1.3]
    if not good:
        return []
    keys = ('brightness', 'saturation', 'colorfulness', 'contrast_small', 'edge_density')
    spread = {kk: (st.pstdev([x['thumb'][kk] for x in good]) or 1) for kk in keys}
    centre = {kk: median([t[kk] for t in ref]) for kk in keys} if ref else None

    def dist(x):
        if not centre:
            return 0
        return math.sqrt(sum(((x['thumb'][kk] - centre[kk]) / spread[kk]) ** 2 for kk in keys) / len(keys))
    near = [x for x in good if dist(x) <= 1.2]
    pool_ = near if len(near) >= 4 else good  # primero las de estética parecida; si son pocas, las que mejor rinden
    scored = sorted(pool_, key=lambda x: -(x['perf'] / (1 + dist(x))))
    out, chans = [], {}
    for x in scored:
        c = x.get('channel_title') or x['id']
        if chans.get(c, 0) >= 2:
            continue
        chans[c] = chans.get(c, 0) + 1
        out.append(dict(_ex(x), similarity=round(1 / (1 + dist(x)), 2)))
        if len(out) >= k:
            break
    return out


# ================================================================ bocetos de título y miniatura

FILLER = {'mejor', 'mejores', 'nuevo', 'nueva', 'como', 'cómo', 'todo', 'toda', 'todos', 'así', 'asi', 'tenés', 'tenes',
          'tienes', 'saber', 'hacer', 'tener', 'aprende', 'aprendé'}
INFINITIVE = re.compile(r'^[a-záéíóúñ]{3,}(ar|er|ir)$')


def _content(phrase):
    return [w for w in re.findall(r"[\wáéíóúüñÁÉÍÓÚÜÑ']+", phrase) if w.lower() not in FILLER and w.lower() not in tk.STOP and len(w) > 1]


def _good_phrase(phrase):
    """Una frase sirve de tema si tiene 2 palabras con contenido y no es una acción suelta («Competir», «Ganar»)."""
    c = _content(phrase or '')
    first = (re.findall(WORD, phrase or '') or [''])[0].lower()
    conjugated = re.search(r'(aron|ieron|ó)$', first) is not None  # «jugaron Queasy…», «ganó…»: es una oración, no un tema
    return len(c) >= 2 and not all(INFINITIVE.match(w.lower()) for w in c) and not _is_story(phrase) and not conjugated
# tildes que faltan a menudo en títulos (las de -ción/-sión salen por regla)
ACCENTS = {'tenes': 'tenés', 'sabes': 'sabés', 'podes': 'podés', 'queres': 'querés', 'intente': 'intenté', 'gane': 'gané',
           'jugue': 'jugué', 'probe': 'probé', 'deje': 'dejé', 'compre': 'compré', 'rompi': 'rompí', 'perdi': 'perdí',
           'facil': 'fácil', 'dificil': 'difícil', 'rapido': 'rápido', 'ultimo': 'último', 'ultima': 'última',
           'numero': 'número', 'tactica': 'táctica', 'tacticas': 'tácticas', 'guia': 'guía', 'increible': 'increíble',
           'tecnica': 'técnica', 'tecnicas': 'técnicas', 'basico': 'básico', 'basicos': 'básicos', 'metodo': 'método',
           'record': 'récord', 'campeon': 'campeón', 'clasico': 'clásico', 'aqui': 'aquí', 'asi': 'así', 'despues': 'después',
           'jamas': 'jamás', 'demas': 'demás', 'tambien': 'también', 'aun': 'aún', 'version': 'versión'}
WORD = r"[\wáéíóúüñÁÉÍÓÚÜÑ']+"
# primera persona en pasado al empezar el título: es una historia («Dejé que…», «Rompí…»), no un tema
_STORY_START = re.compile(r'^([a-záéíóúñ]{2,}[éí]|intente|gane|jugue|probe|deje|compre|rompi|perdi|hice|tuve|fui|estuve)$')


class Casing:
    """Mayúsculas y tildes aprendidas de los títulos del tema: «Fortnite», «Xbox», «IA», «configuración»."""

    def __init__(self, titles):
        forms, accented = {}, {}
        for t in titles:
            toks = re.findall(WORD, t or '')
            caps_title = sum(w.isupper() for w in toks) > 0.7 * max(len(toks), 1)
            mid = [w for w in toks[1:] if len(w) > 3 and not w.isupper()]
            title_case = len(mid) >= 2 and sum(w[:1].isupper() for w in mid) > 0.6 * len(mid)  # «Todo lo que Tenés Que Saber»
            for i, w in enumerate(toks):
                k = w.lower()
                bare = tk.strip_accents(k)
                if bare != k and len(k) > 3:
                    accented.setdefault(bare, {}).setdefault(k, 0)
                    accented[bare][k] += 1
                if i == 0 or caps_title or (title_case and not w.isupper()):
                    continue
                kind = 'upper' if w.isupper() and len(w) > 1 else 'cap' if w[:1].isupper() else 'lower'
                forms.setdefault(bare, {}).setdefault(kind, 0)
                forms[bare][kind] += 1
        self.forms, self.accented = forms, accented

    def word(self, w, first=False):
        k = w.lower()
        bare = tk.strip_accents(k)
        if k == bare and len(k) > 3:
            if bare in self.accented:
                k = max(self.accented[bare].items(), key=lambda x: (x[1], x[0]))[0]
            elif bare in ACCENTS:
                k = ACCENTS[bare]
            elif re.search(r'[cs]ion$', k):
                k = k[:-3] + 'ión'
        f = self.forms.get(bare, {})
        up, cap, low = f.get('upper', 0), f.get('cap', 0), f.get('lower', 0)
        if 1 < len(w) <= 4 and k not in tk.STOP and k not in FILLER and (w.isupper() or up > cap + low) and up >= cap + low:
            return k.upper()  # sigla: IA, FNCS, PC
        if cap > low and k not in tk.STOP:
            return k[:1].upper() + k[1:]
        return k[:1].upper() + k[1:] if first else k

    def text(self, t, first=True):
        out, i = [], 0
        for m_ in re.finditer(WORD, t):
            out.append(t[i:m_.start()])
            out.append(self.word(m_.group(0), first=first and not ''.join(out).strip(' ¿¡"«')))
            i = m_.end()
        out.append(t[i:])
        return ''.join(out)


def _natural(title, stems_, max_words=5):
    """Tramo natural del título que contiene las palabras de la idea, con sus conectores («sensibilidad para mando en Xbox»)."""
    toks = re.findall(WORD, title or '')
    hit = [tk.stem(tk.strip_accents(t.lower())) in stems_ for t in toks]
    idx = [i for i, h in enumerate(hit) if h]
    if not idx:
        return ''
    best = None
    for a in idx:  # la ventana de hasta max_words palabras que junta más palabras de la idea
        for b in idx:
            if a <= b < a + max_words:
                cand = (sum(hit[a:b + 1]), -(b - a), -a, a, b)
                best = max(best, cand) if best else cand
    a, b = best[3], best[4]
    while a < b and (toks[a].lower() in FILLER or toks[a].lower() in tk.STOP or _is_story(toks[a])):
        a += 1
    while b > a and toks[b].lower() in tk.STOP:
        b -= 1
    return ' '.join(toks[a:b + 1])


def _short(title, limit=56):
    """Corta un título largo en una pausa natural o entre palabras, sin dejar conectores colgando."""
    t = re.split(r'\s+[|(\[]|\s+-\s+|[!?¡¿]', title.strip())[0].strip() or title.strip()
    if len(t) <= limit:
        return t
    toks = t.split()
    while toks and len(' '.join(toks)) > limit:
        toks.pop()
    while len(toks) > 2 and toks[-1].lower() in tk.STOP:
        toks.pop()
    return ' '.join(toks)


# fórmulas: todas empiezan por el tema y llevan UNA palabra de énfasis (lo que rinde en el canal y en el nicho)
TEMPLATES = ['{P}: lo que NADIE te cuenta', '{P}: 5 claves que tenés que SABER', '{P}: lo que usan los PROS',
             '{P}: guía FÁCIL paso a paso', '{P}: los ERRORES que más se repiten', '{P}: guía rápida para MEJORAR']
EVENT_TEMPLATES = ['{P}: así se VIVIÓ', '{P}: lo que NADIE vio', '{P}: las jugadas CLAVE', '{P}: reacción y ANÁLISIS',
                   '{P}: lo MEJOR en 10 minutos']
EVENT = {'mundial', 'final', 'finales', 'torneo', 'copa', 'fncs', 'campeonato', 'liga', 'temporada', 'evento', 'actualizacion',
         'update', 'parche', 'season', 'cup', 'major', 'clasificatoria', 'clasificatorias', 'mundiales', 'competencia',
         'campeon', 'campeones', 'campeona', 'partido', 'partida', 'cash', 'lan'}
STORY = ['{T} y pasó ESTO', '{T}: ¿FUNCIONÓ?', '{T} (el RESULTADO)']


def _titles(phrase, case, offset=0, n=3):
    P = case.text(_short(phrase, 34))
    is_event = any(tk.strip_accents(w.lower()) in EVENT for w in re.findall(WORD, phrase))
    pool = EVENT_TEMPLATES if is_event else TEMPLATES
    return [pool[(offset + j) % len(pool)].format(P=P) for j in range(n)]


def _story_titles(title, case, offset=0, n=2):
    T = case.text(_short(title.lower(), 50))
    return [STORY[(offset + j) % len(STORY)].format(T=T) for j in range(n)]


NOT_VERB = {'así', 'asi', 'aquí', 'allí', 'ahí', 'sí', 'tú', 'mí', 'él', 'qué', 'fácil', 'café', 'bebé', 'ranked', 'speed'}


def _is_story(title):
    toks = re.findall(WORD, (title or '').lower())
    return bool(toks) and toks[0] not in NOT_VERB and bool(_STORY_START.match(toks[0]))


def _thumb_text(src_title, phrase, skip, case):
    """2 o 3 palabras grandes (máx. ~20 letras): las que el creador ya resaltó en MAYÚSCULAS si son al menos 2,
    si no las del tema, en el orden del título."""
    def ok(w):
        lw = w.lower()
        return lw not in tk.STOP and lw not in FILLER and len(w) > 1 and not _is_story(lw)
    toks = re.findall(WORD, src_title or '')
    caps_title = sum(w.isupper() for w in toks) > 0.7 * max(len(toks), 1)
    pick = [] if caps_title else [w for w in toks if w.isupper() and ok(w)]
    if len(pick) < 2:
        def words(src):
            ws = [w for w in src if ok(w)]
            return [w for w in ws if tk.stem(tk.strip_accents(w.lower())) not in skip] or ws  # sin el tema de todo el canal, si queda algo
        ws = words(re.findall(WORD, phrase or '') or toks)
        nouns = [w for w in ws if not INFINITIVE.match(w.lower())]
        ws = nouns if len(nouns) >= 2 else ws  # «TIENDA GRATIS» dice más que «CONSEGUIR TIENDA»
        if len(ws) < 2:  # una sola palabra no dice nada: tomar las del título original
            ws = words(toks) if len(words(toks)) >= 2 else ws
        pick = ws
    out, seen = [], set()
    for w in pick:
        W = case.word(w).upper()
        if W.lower() in seen or len(' '.join(out + [W])) > 20:
            continue
        seen.add(W.lower())
        out.append(W)
        if len(out) == 3:
            break
    return ' '.join(out)


def sketches(acts, pk, own, others, k=6):
    """Bocetos de título y miniatura para las ideas (temas) y para rehacer videos propios, basados en referencias."""
    skip = {d[1] for d in dominants(own)}
    case = Casing([x.get('title') for x in list(own) + list(others)])
    out = []
    for a in acts:
        if a['kind'] not in ('tema', 'tema nuevo') or not a.get('examples'):
            continue
        ref = a['examples'][0]
        stems_ = evidence.stems(a.get('label') or a['title'].split('«')[-1].rstrip('»')) - skip
        phrase = next((c for c in (_natural(ref['title'], stems_), a.get('label') or '') if _good_phrase(c)), '')
        if not phrase:
            phrase = _natural(ref['title'], stems_) or a.get('label') or ''
        if not phrase:
            continue
        out.append({'source': a['title'], 'kind': a['kind'], 'titles': _titles(phrase, case, offset=len(out) * 2),
                    'thumb': {'text': _thumb_text('', phrase, skip, case), 'ref': ref['id']}, 'refs': a['examples'][:3]})
    for r in (pk or {}).get('redo', []):
        ref, mine = r['refs'][0], r['video']['title']
        st_own = _topic_stems(mine, skip)
        shared = st_own & evidence.stems(ref['title']) or st_own  # el tema que comparten, no todo el título propio
        story = _is_story(mine)
        # en una historia («Dejé que…») el tema sale solo de la referencia; partir el título propio da frases rotas
        cands = [_natural(ref['title'], shared)] + ([] if story else [_natural(mine, shared), _natural(mine, st_own)])
        phrase = next((c for c in cands if _good_phrase(c)), '')
        titles = _story_titles(mine, case, offset=len(out), n=(2 if phrase else 3)) if story else []
        if phrase:
            titles += _titles(phrase, case, offset=len(out) * 2, n=3 - len(titles))
        if len(titles) < 3:
            continue
        out.append({'source': f"Rehacer «{case.text(_short(mine.lower(), 60))}»", 'kind': 'rehacer', 'video': r['video'],
                    'titles': titles, 'thumb': {'text': _thumb_text(mine, phrase, skip, case), 'ref': ref['id']},
                    'refs': r['refs'][:3]})
        if len(out) >= k:
            break
    return out[:k]
