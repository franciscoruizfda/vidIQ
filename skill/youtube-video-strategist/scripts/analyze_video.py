#!/usr/bin/env python3
"""Análisis profundo y determinista de un video público de YouTube.

Uso:
  python3 analyze_video.py carpeta [--keyword "palabra clave"] [--goal busqueda|sugeridos|ambos]

Lee de la carpeta (creada por fetch_video.py y, opcionalmente, fetch_channel.py y
search_videos.py): video.json, thumbnail.jpg, transcript.json, channel.json,
competitors.json. Escribe analysis.json (todas las cifras) y report.md (informe base
que Claude completa con su lectura editorial de la miniatura y el contenido).

Todo lo que calcula este script son mediciones y señales heurísticas. No hay datos
privados (CTR, retención, impresiones) ni una predicción de vistas.
"""
import argparse
import datetime as dt
import os
import re
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analyze_thumbnail as thumbs  # noqa: E402
import evidence  # noqa: E402
import textkit as tk  # noqa: E402
import ytlib  # noqa: E402

LEVEL_W = {'alta': 3.0, 'media': 1.5, 'baja': 0.5, 'ok': 0.0, 'info': 0.0}
AREA_IMPACT = {'miniatura': 3, 'título': 3, 'gancho': 3, 'estructura': 2, 'contenido': 2,
               'posicionamiento': 2, 'descripción': 1, 'seo': 1, 'etiquetas': 0.5, 'engagement': 1, 'canal': 1}
EFFORT = {'título': 'bajo', 'miniatura': 'medio', 'descripción': 'bajo', 'etiquetas': 'bajo', 'seo': 'bajo',
          'gancho': 'alto (reedición o próximo video)', 'estructura': 'alto (próximo video)',
          'contenido': 'alto (próximo video)', 'posicionamiento': 'medio', 'engagement': 'bajo', 'canal': 'medio'}


def median(vals):
    vals = [v for v in vals if v is not None]
    return st.median(vals) if vals else None


def pct(a, b, scale=100):
    return round(scale * a / b, 3) if a is not None and b else None


def age_days(v, ref=None):
    pub = ytlib.parse_date(v.get('published_at'))
    if not pub:
        return None
    ref = ref or ytlib.now_utc()
    return max((ref - pub).total_seconds() / 86400, 0.5)


def flag(out, level, area, msg, action=None, evidence=None, rule=None):
    out.append({'level': level, 'area': area, 'msg': msg, 'action': action, 'evidence': evidence, 'rule': rule})


# ================================================================ palabra clave

KW_LEAD = {'sin', 'con', 'vs', 'para', 'without', 'with', 'for'}


def infer_keyword(v, segs, comp):
    """Frase clave probable: n-gramas del título, etiquetas y títulos competidores que coinciden con el título."""
    title_stems = {tk.stem(w) for w in tk.content_words(v['title'])}
    if not title_stems:
        return None, []
    tags = [t.lower() for t in v.get('tags') or []]
    desc = tk.norm((v.get('description') or '')[:300])
    speech = tk.norm(' '.join(s['text'] for s in (segs or [])[:600]))
    ctitles = [tk.norm(c.get('title') or '') for c in (comp or {}).get('videos', [])]
    cands = set()
    for source in [v['title']] + tags + [c.get('title') or '' for c in (comp or {}).get('videos', [])]:
        toks = tk.words(source)
        for n in (1, 2, 3, 4):
            for g in tk.ngrams(toks, n):
                parts = g.split()
                if (parts[0] in tk.STOP and parts[0] not in KW_LEAD) or parts[-1] in tk.STOP:
                    continue
                cands.add(g)
    scored = []
    for c in cands:
        content = [w for w in c.split() if w not in tk.STOP]
        if not content:
            continue
        overlap = sum(tk.stem(w) in title_stems for w in content) / len(content)
        if overlap < 0.66:
            continue
        nc = tk.norm(c)
        s = 2.0 * any(nc in tk.norm(t) for t in tags) + 1.5 * (nc in desc)
        s += 4.0 * (sum(nc in t for t in ctitles) / len(ctitles) if ctitles else 0)
        s += min(speech.count(nc), 5) * 0.2
        s *= overlap * (0.4 if len(content) == 1 else 1 + 0.3 * (len(content) - 1))
        scored.append((round(s, 2), c))
    scored.sort(key=lambda x: (-x[0], -len(x[1])))
    return (scored[0][1] if scored and scored[0][0] > 0 else None), scored[:8]


def kw_in(text, kw):
    return bool(kw) and tk.norm(kw) in tk.norm(text or '')


# ================================================================ título

def analyze_title(v, kw, comp):
    t = v.get('title') or ''
    f, m = [], {}
    ws = tk.words(t)
    m.update(chars=len(t), words=len(ws), has_number=bool(re.search(r'\d', t)), year=bool(tk.YEAR.search(t)),
             money=bool(tk.MONEY.search(t)), question='?' in t, brackets=bool(re.search(r'[\(\[]', t)),
             separator=bool(re.search(r'[|:–—-]\s', t)), emoji=len(tk.EMOJI.findall(t)),
             caps_ratio=round(tk.caps_ratio(t), 2), curiosity=tk.find_terms(t, tk.CURIOSITY),
             emotion=tk.find_terms(t, tk.EMOTION), clickbait_risk=tk.find_terms(t, tk.CLICKBAIT_RISK),
             second_person=bool(tk.find_terms(t, tk.SECOND_PERSON)), first_person=bool(tk.find_terms(t, tk.FIRST_PERSON)))
    visible = t[:60]
    m['visible_mobile_aprox'] = visible + ('…' if len(t) > 60 else '')
    if kw:
        pos = tk.norm(t).find(tk.norm(kw))
        m['keyword_in_title'] = pos >= 0
        m['keyword_char_pos'] = pos if pos >= 0 else None
    if len(t) > 70:
        flag(f, 'media', 'título', f'{len(t)} caracteres: es probable que se corte en búsqueda, sugeridos y móvil.',
             'Mové lo esencial (tema + gancho) a los primeros ~50 caracteres o acortalo.', m['visible_mobile_aprox'], rule='title_long')
    elif len(t) < 20:
        flag(f, 'media', 'título', f'Título muy corto ({len(t)} caracteres): poco contexto para búsqueda y para el espectador.',
             'Agregá el tema concreto o el beneficio, sin perder fuerza.', rule='title_short')
    if kw and not m.get('keyword_in_title'):
        flag(f, 'media', 'seo', f'La palabra clave inferida «{kw}» no aparece literalmente en el título.',
             'Si el objetivo es búsqueda, incluí la frase como la escribe la gente (usá keyword_suggestions.py).', rule='kw_in_title')
    elif kw and m.get('keyword_char_pos', 0) > 40:
        flag(f, 'baja', 'seo', f'La palabra clave aparece tarde en el título (carácter {m["keyword_char_pos"]}).',
             'Para búsqueda, adelantá la frase clave; para sugeridos, priorizá la curiosidad al inicio.', rule='kw_early')
    if m['caps_ratio'] > 0.5:
        flag(f, 'media', 'título', 'Más de la mitad de las palabras en MAYÚSCULAS.',
             'Reservá mayúsculas para una o dos palabras de énfasis; todo en mayúsculas se lee peor y parece spam.', rule='caps')
    if m['clickbait_risk']:
        flag(f, 'media', 'título', 'Fórmulas asociadas a clickbait: ' + ', '.join(m['clickbait_risk']) + '.',
             'Si el video no lo cumple de forma literal, la retención temprana lo castiga. Prometé algo específico y verificable.')
    if not (m['curiosity'] or m['emotion'] or m['has_number'] or m['question'] or m['money']):
        flag(f, 'baja', 'título', 'No hay un disparador evidente (número, resultado, tensión, pregunta, contraste).',
             'Probá variantes con un resultado concreto, una cifra, un antes/después o una tensión.', rule='trigger')
    if m['emoji'] > 2:
        flag(f, 'baja', 'título', f"{m['emoji']} emojis en el título.", 'Uno como máximo, si aporta significado.', rule='emoji')
    # comparación con competidores
    if comp and comp.get('videos'):
        ct = [c['title'] for c in comp['videos'] if c.get('title')]
        m['competitor_title_len_median'] = median([len(c) for c in ct])
        m['competitor_with_number'] = round(sum(bool(re.search(r'\d', c)) for c in ct) / len(ct), 2)
        m['competitor_with_question'] = round(sum('?' in c for c in ct) / len(ct), 2)
        sims = []
        tset = set(tk.content_words(t))
        for c in ct:
            cs = set(tk.content_words(c))
            if tset and cs:
                sims.append(len(tset & cs) / len(tset | cs))
        m['max_similarity_to_competitor'] = round(max(sims), 2) if sims else None
        if sims and max(sims) > 0.6:
            flag(f, 'media', 'posicionamiento', 'El título es casi igual a otro de los resultados competidores.',
                 'Diferenciá el ángulo: misma búsqueda, otra promesa (resultado, público, método, error, prueba).')
    return {'metrics': m, 'flags': f}


# ================================================================ descripción

def analyze_description(v, kw):
    d = v.get('description') or ''
    f, m = [], {}
    lines = [l for l in d.splitlines() if l.strip()]
    first = re.sub(r'\s+', ' ', d.strip())[:150]
    links = tk.URL.findall(d)
    domains = sorted({re.sub(r'^www\.', '', l.split('/')[2]) for l in links if l.count('/') >= 2})
    hashtags = tk.HASHTAG.findall(d)
    chapters = v.get('chapters') or []
    m.update(chars=len(d), words=len(tk.words(d)), lines=len(lines), first_150=first, links=len(links),
             link_domains=domains, hashtags=hashtags[:30], hashtag_count=len(hashtags),
             chapters=len(chapters), cta=tk.find_terms(d, tk.CTA), emojis=len(tk.EMOJI.findall(d)),
             keyword_in_first_150=kw_in(first, kw), keyword_mentions=tk.norm(d).count(tk.norm(kw)) if kw else None,
             disclosure=bool(re.search(r'afiliad|patrocin|sponsor|affiliate|#ad\b|publicidad|colaboraci', d, re.I)))
    if not d.strip():
        flag(f, 'alta', 'descripción', 'Descripción vacía.',
             'Escribí 2-3 frases iniciales que resuman el valor del video con la frase clave, más capítulos y enlaces útiles.')
        return {'metrics': m, 'flags': f}
    if len(d) < 200:
        flag(f, 'media', 'descripción', f'Descripción breve ({len(d)} caracteres).',
             'Ampliá con un resumen en lenguaje natural (términos que la gente busca), capítulos y recursos mencionados.')
    if kw and not m['keyword_in_first_150']:
        flag(f, 'media', 'seo', 'La palabra clave no aparece en las primeras líneas visibles de la descripción.',
             'Reescribí la primera frase para que diga de qué trata el video con esa frase; es lo que se ve sin desplegar.')
    if first and (tk.URL.match(first) or first.lower().startswith(('sígueme', 'follow', 'instagram', 'suscr', 'subscribe'))):
        flag(f, 'media', 'descripción', 'La descripción empieza con enlaces o redes, no con el contenido.',
             'Mové redes y enlaces abajo; arriba va el resumen del valor del video.')
    if len(hashtags) > 60:
        flag(f, 'alta', 'seo', f'{len(hashtags)} hashtags: con más de 60, YouTube ignora todos.',
             'Dejá 2-5 hashtags relevantes.')
    elif len(hashtags) > 15:
        flag(f, 'baja', 'seo', f'{len(hashtags)} hashtags: exceso que diluye relevancia.', 'Dejá 2-5 relevantes.')
    elif not hashtags:
        flag(f, 'baja', 'seo', 'Sin hashtags.', 'Agregá 2-3 hashtags específicos: hasta 3 pueden mostrarse junto al título.', rule='hashtags')
    if (v.get('duration_s') or 0) >= 300:
        ch = chapter_check(chapters, v.get('duration_s'))
        m['chapter_check'] = ch
        if not chapters:
            flag(f, 'media', 'estructura', 'Video de más de 5 minutos sin capítulos.',
                 'Agregá capítulos en la descripción (0:00 primero, al menos 3, cada uno ≥10 s) con títulos descriptivos que incluyan términos de búsqueda.', rule='chapters')
        elif ch['problems']:
            flag(f, 'media', 'estructura', 'Capítulos con problemas: ' + '; '.join(ch['problems']) + '.',
                 'Corregí las marcas para que YouTube los muestre.')
    if links and not m['disclosure'] and any(x in ' '.join(domains) for x in ('amzn', 'amazon', 'bit.ly', 'geni.us', 'linktr')):
        flag(f, 'baja', 'descripción', 'Hay enlaces que podrían ser de afiliado/acortados sin aviso visible.',
             'Si hay relación comercial, declarala (y marcá «incluye promoción pagada» en Studio).')
    words = tk.content_words(d)
    if words:
        top = max(set(words), key=words.count)
        m['top_word'] = (top, words.count(top))
        if len(words) > 50 and words.count(top) / len(words) > 0.08:
            flag(f, 'media', 'seo', f'Repetición excesiva de «{top}» en la descripción (posible relleno de palabras clave).',
                 'Escribí para personas; las listas de palabras repetidas pueden infringir las políticas de spam.')
    return {'metrics': m, 'flags': f}


def chapter_check(chapters, duration):
    problems = []
    if not chapters:
        return {'count': 0, 'problems': problems}
    if chapters[0]['start'] not in (0, 0.0):
        problems.append('el primero no empieza en 0:00')
    if len(chapters) < 3:
        problems.append('menos de 3 marcas')
    starts = [c['start'] for c in chapters]
    if starts != sorted(starts):
        problems.append('no están en orden ascendente')
    lengths = []
    for c in chapters:
        end = c.get('end') if c.get('end') is not None else duration
        if end is not None:
            lengths.append(end - c['start'])
    if any(l < 10 for l in lengths):
        problems.append('algún capítulo dura menos de 10 s')
    generic = [c['title'] for c in chapters if re.fullmatch(r'(intro(ducci[oó]n)?|parte \d+|cap[ií]tulo \d+|outro|final|fin|conclusi[oó]n)', (c['title'] or '').strip(), re.I)]
    return {'count': len(chapters), 'avg_len_s': round(sum(lengths) / len(lengths)) if lengths else None,
            'problems': problems, 'generic_titles': generic,
            'list': [f"{ytlib.hms(c['start'])} {c['title']}" for c in chapters]}


# ================================================================ etiquetas

def analyze_tags(v, kw):
    tags = v.get('tags') or []
    f = []
    total = sum(len(t) + (2 if ' ' in t else 0) for t in tags) + max(0, len(tags) - 1)
    low = [tk.norm(t) for t in tags]
    m = {'count': len(tags), 'chars_aprox': total, 'tags': tags,
         'duplicates': sorted({t for t in low if low.count(t) > 1}),
         'keyword_in_tags': any(tk.norm(kw) in t for t in low) if kw else None,
         'single_words': sum(1 for t in tags if ' ' not in t.strip())}
    if (v.get('source') or '').startswith('oembed'):
        m['note'] = 'Etiquetas no disponibles con este método de obtención.'
        return {'metrics': m, 'flags': f}
    if not tags:
        flag(f, 'baja', 'etiquetas', 'Sin etiquetas públicas.',
             'Las etiquetas pesan poco; sirven sobre todo para errores ortográficos comunes y variantes del tema. Agregá 5-10.')
    if total > 500:
        flag(f, 'baja', 'etiquetas', f'≈{total} caracteres: superan el límite de 500.', 'Recortá las menos relevantes.')
    if m['duplicates']:
        flag(f, 'baja', 'etiquetas', 'Etiquetas duplicadas: ' + ', '.join(m['duplicates']), 'Eliminá las repetidas.')
    if tags and kw and not m['keyword_in_tags']:
        flag(f, 'baja', 'etiquetas', f'La palabra clave «{kw}» no está entre las etiquetas.', 'Agregala como primera etiqueta.')
    return {'metrics': m, 'flags': f}


# ================================================================ engagement

def ratios(v):
    a = age_days(v)
    return {'age_days': round(a, 1) if a else None,
            'views_per_day_lifetime': round(v['views'] / a, 1) if v.get('views') is not None and a else None,
            'likes_per_100_views': pct(v.get('likes'), v.get('views')),
            'comments_per_1000_views': pct(v.get('comments'), v.get('views'), 1000),
            'comments_per_100_likes': pct(v.get('comments'), v.get('likes')),
            'views_per_subscriber': round(v['views'] / v['channel_subscribers'], 3)
            if v.get('views') is not None and v.get('channel_subscribers') else None}


def analyze_engagement(v, channel, comp):
    f = []
    m = ratios(v)
    m.update(views=v.get('views'), likes=v.get('likes'), comments=v.get('comments'),
             subscribers=v.get('channel_subscribers'), duration=ytlib.hms(v.get('duration_s')))
    groups = {}
    if channel and channel.get('videos'):
        groups['canal'] = [x for x in channel['videos'] if x['id'] != v['id']]
    if comp and comp.get('videos'):
        groups['competencia'] = [x for x in comp['videos'] if x['id'] != v['id']]
    bench = {}
    for name, vids in groups.items():
        rs = [ratios(x) for x in vids]
        bench[name] = {k: median([r[k] for r in rs]) for k in
                       ('likes_per_100_views', 'comments_per_1000_views', 'views_per_day_lifetime', 'views_per_subscriber')}
        bench[name]['n'] = len(vids)
    m['benchmarks'] = bench
    ref = bench.get('canal') or bench.get('competencia')
    if ref and ref.get('n', 0) >= 5:
        name = 'canal' if 'canal' in bench else 'competencia'
        for key, label in (('likes_per_100_views', 'likes cada 100 vistas'),
                           ('comments_per_1000_views', 'comentarios cada 1000 vistas')):
            val, base = m.get(key), ref.get(key)
            if val is None or not base:
                continue
            ratio = val / base
            m[key + '_vs_' + name] = round(ratio, 2)
            if ratio < 0.6:
                flag(f, 'media', 'engagement', f'{label}: {val:.2f} vs mediana {base:.2f} ({name}, n={ref["n"]}).',
                     'Revisá si la promesa del título/miniatura se cumple y si el video pide una acción concreta '
                     '(una pregunta específica para comentar funciona mejor que «comentá»).')
            elif ratio > 1.5:
                flag(f, 'ok', 'engagement', f'{label}: {val:.2f}, {ratio:.1f}× la mediana del {name}.',
                     'Identificá qué generó la respuesta (tema, postura, pregunta) y repetilo.')
    if v.get('comments') == 0 and (v.get('views') or 0) > 1000:
        flag(f, 'info', 'engagement', 'Sin comentarios visibles: pueden estar desactivados.', None)
    return {'metrics': m, 'flags': f}


# ================================================================ canal

def analyze_channel(v, channel):
    f = []
    vids = [x for x in channel.get('videos', []) if x['id'] != v['id']]
    m = {'channel': channel.get('channel', {}), 'n': len(vids)}
    if len(vids) < 3:
        m['note'] = 'Muy pocos videos para una línea base.'
        return {'metrics': m, 'flags': f}
    views = [x['views'] for x in vids if x.get('views') is not None]
    m['median_views'] = median(views)
    target_age = age_days(v)
    older = [x['views'] for x in vids if x.get('views') is not None and target_age and (age_days(x) or 0) >= target_age]
    m['median_views_older_than_target'] = median(older)
    m['n_older'] = len(older)
    if v.get('views') is not None and m['median_views']:
        m['outlier_vs_median'] = round(v['views'] / m['median_views'], 2)
    if v.get('views') is not None and m['median_views_older_than_target'] and len(older) >= 5:
        m['outlier_vs_older'] = round(v['views'] / m['median_views_older_than_target'], 2)
    durations = [x['duration_s'] for x in vids if x.get('duration_s')]
    m['median_duration'] = ytlib.hms(median(durations)) if durations else None
    dates = sorted(d for d in (ytlib.parse_date(x.get('published_at')) for x in vids) if d)
    if len(dates) > 2:
        gaps = [(b - a).days for a, b in zip(dates, dates[1:])]
        m['median_days_between_uploads'] = median(gaps)
        m['last_upload_days_ago'] = round(age_days({'published_at': dates[-1].isoformat()}))
    ranked = sorted([x for x in vids if x.get('views') is not None], key=lambda x: x['views'], reverse=True)
    m['top'] = [{'title': x['title'], 'views': x['views'], 'age_days': round(age_days(x) or 0),
                 'x_median': round(x['views'] / m['median_views'], 1) if m['median_views'] else None} for x in ranked[:5]]
    m['bottom'] = [{'title': x['title'], 'views': x['views'], 'age_days': round(age_days(x) or 0)} for x in ranked[-5:]]
    # patrones de título en el cuartil superior vs inferior
    q = max(1, len(ranked) // 4)
    def pat(group):
        ts = [x['title'] or '' for x in group]
        return {'len': median([len(t) for t in ts]), 'number': round(sum(bool(re.search(r'\d', t)) for t in ts) / len(ts), 2),
                'question': round(sum('?' in t for t in ts) / len(ts), 2),
                'first_person': round(sum(bool(tk.find_terms(t, tk.FIRST_PERSON)) for t in ts) / len(ts), 2)}
    m['title_patterns'] = {'top_25': pat(ranked[:q]), 'bottom_25': pat(ranked[-q:]),
                           'top_phrases': tk.top_phrases([x['title'] for x in ranked[:q]], limit=8)}
    # métricas autorizadas del propietario (exportación de Canal Lab), si existen
    owned = [x for x in channel.get('videos', []) if x.get('analytics')]
    if owned:
        keys = ('averageViewPercentage', 'averageViewDuration', 'views', 'subscribersGained')
        m['owner_analytics'] = {
            'n': len(owned), 'period': owned[0]['analytics'].get('period'),
            'median': {k: median([x['analytics'].get(k) for x in owned]) for k in keys},
            'target': next((x['analytics'] for x in owned if x['id'] == v['id']), None)}
        t, med = m['owner_analytics']['target'], m['owner_analytics']['median']
        if t and t.get('averageViewPercentage') is not None and med.get('averageViewPercentage'):
            r = t['averageViewPercentage'] / med['averageViewPercentage']
            m['owner_analytics']['avp_vs_median'] = round(r, 2)
            if r < 0.8:
                flag(f, 'alta', 'gancho', f"Porcentaje medio visto {t['averageViewPercentage']:.1f}% vs mediana del canal "
                     f"{med['averageViewPercentage']:.1f}% (datos del propietario, mismo período de consulta).",
                     'Consultá la curva de retención de este video y alineá las caídas con la transcripción.')
            elif r > 1.2:
                flag(f, 'ok', 'gancho', f"Porcentaje medio visto {t['averageViewPercentage']:.1f}%, {r:.1f}× la mediana del canal.",
                     'Usá su estructura de apertura y ritmo como plantilla.')
    out = m.get('outlier_vs_older') or m.get('outlier_vs_median')
    if out is not None and target_age is not None and target_age < 7 and not m.get('outlier_vs_older'):
        # un video de horas o días contra vistas de toda la vida de los demás no es comparable
        flag(f, 'info', 'canal', f'El video tiene {target_age:.1f} días: compararlo con las vistas acumuladas del canal '
             f'({out}× la mediana) todavía no dice nada.',
             'Volvé a analizarlo después de 7 días, o conectá tu cuenta de Google para ver sus primeras horas frente a otros videos.')
    elif out is not None:
        if out >= 3:
            flag(f, 'ok', 'canal', f'Rinde {out}× la mediana del canal: es un outlier positivo.',
                 'Estudiá qué lo diferenció (tema, título, miniatura, momento) y producí variaciones de ese ángulo.')
        elif out <= 0.4:
            flag(f, 'alta', 'canal', f'Rinde {out}× la mediana del canal (muy por debajo).',
                 'Priorizá título+miniatura (empaquetado) y, si es posible, una prueba A/B; revisá si el tema encaja con la audiencia del canal.')
        elif out < 0.8:
            flag(f, 'media', 'canal', f'Rinde {out}× la mediana del canal.', 'Hay margen en empaquetado o tema.')
    return {'metrics': m, 'flags': f}


# ================================================================ competencia

def analyze_competition(v, comp, kw):
    f = []
    vids = [x for x in comp.get('videos', []) if x['id'] != v['id']]
    m = {'query': comp.get('query'), 'n': len(vids)}
    if not vids:
        return {'metrics': m, 'flags': f}
    m['target_rank'] = next((x.get('rank') for x in comp.get('videos', []) if x['id'] == v['id']), None)
    m['median_views'] = median([x.get('views') for x in vids])
    m['median_duration'] = ytlib.hms(median([x.get('duration_s') for x in vids]))
    ages = [age_days(x) for x in vids]
    known = [a for a in ages if a]
    m['share_published_last_year'] = round(sum(a < 365 for a in known) / len(known), 2) if known else None
    m['median_age_days'] = round(median(known)) if known else None
    small = []
    for x in vids:
        if x.get('views') and x.get('channel_subscribers'):
            r = x['views'] / x['channel_subscribers']
            if r >= 1 and x['channel_subscribers'] < 100000:
                small.append({'title': x['title'], 'channel': x.get('channel_title'), 'views': x['views'],
                              'subs': x['channel_subscribers'], 'views_per_sub': round(r, 1)})
    m['small_channel_breakouts'] = sorted(small, key=lambda s: -s['views_per_sub'])[:5]
    titles = [x.get('title') or '' for x in vids]
    m['common_title_phrases'] = tk.top_phrases(titles, limit=15)
    own = tk.norm(' '.join([v.get('title') or '', v.get('description') or '', ' '.join(v.get('tags') or [])]))
    m['missing_phrases'] = [p for p, c in m['common_title_phrases'] if tk.norm(p) not in own][:10]
    if kw:
        m['competitors_with_keyword_in_title'] = round(sum(kw_in(t, kw) for t in titles) / len(titles), 2)
    if v.get('duration_s') and median([x.get('duration_s') for x in vids]):
        md = median([x.get('duration_s') for x in vids])
        m['duration_vs_median'] = round(v['duration_s'] / md, 2)
    top = sorted([x for x in vids if x.get('views')], key=lambda x: -x['views'])[:5]
    m['top_by_views'] = [{'title': x['title'], 'channel': x.get('channel_title'), 'views': x['views'],
                          'age_days': round(age_days(x) or 0), 'duration': ytlib.hms(x.get('duration_s'))} for x in top]
    if m['missing_phrases']:
        flag(f, 'info', 'posicionamiento', 'Frases frecuentes en títulos competidores que tu metadata no usa: '
             + ', '.join(m['missing_phrases'][:6]) + '.',
             'Si describen tu contenido, incorporalas en descripción, capítulos o etiquetas (no fuerces el título).')
    if m['share_published_last_year'] is not None and m['share_published_last_year'] < 0.3:
        flag(f, 'ok', 'posicionamiento', f"Solo {int(m['share_published_last_year'] * 100)}% de los resultados es del último año.",
             'Oportunidad: una versión actualizada (año, versión, cambios recientes) puede diferenciarse.')
    if m['small_channel_breakouts']:
        flag(f, 'ok', 'posicionamiento', f"{len(m['small_channel_breakouts'])} canales chicos superan sus suscriptores en vistas en esta búsqueda.",
             'Hay demanda que no depende del tamaño del canal: estudiá su ángulo y empaquetado.')
    return {'metrics': m, 'flags': f}


# ================================================================ transcripción

def _segments_in(segs, a, b):
    return [s for s in segs if s['start'] is not None and a <= s['start'] < b]


def _text(segs):
    return ' '.join(s['text'] for s in segs)


def _times(segs, terms, limit=12):
    out = []
    for s in segs:
        if s['start'] is not None and tk.find_terms(s['text'], terms):
            out.append(ytlib.hms(s['start']))
    return out[:limit]


def analyze_transcript(v, segs, kw):
    f = []
    timed = [s for s in segs if s.get('start') is not None]
    text = _text(segs)
    toks = tk.words(text)
    m = {'segments': len(segs), 'words': len(toks), 'timed': bool(timed)}
    dur = v.get('duration_s') or (timed[-1]['end'] or timed[-1]['start'] if timed else None)
    if timed and dur:
        m['wpm'] = round(len(toks) / (dur / 60), 1)
    m['filler_per_100w'] = round(100 * tk.count_terms(text, tk.FILLERS) / len(toks), 2) if toks else None
    m['contrast_per_100w'] = round(100 * tk.count_terms(text, tk.CONTRAST) / len(toks), 2) if toks else None
    m['questions'] = text.count('?')
    m['lexical_diversity'] = round(tk.lexical_diversity(toks[:3000]), 3)
    # cobertura de la promesa del título
    promise = []
    for w in dict.fromkeys(tk.content_words(v.get('title') or '')):
        st_w = tk.stem(w)
        first = next((s['start'] for s in timed if any(tk.stem(x) == st_w for x in tk.words(s['text']))), None)
        promise.append({'word': w, 'count': sum(tk.stem(x) == st_w for x in toks),
                        'first_at': ytlib.hms(first) if first is not None else None})
    m['title_words_in_speech'] = promise
    if not timed:
        m['note'] = 'Transcripción sin tiempos: análisis de gancho y ritmo aproximado por posición.'
        hook_text = ' '.join(toks[:75])
        m['hook_first_75_words'] = hook_text
        fl = tk.find_terms(hook_text, tk.INTRO_FLUFF)
        if fl:
            flag(f, 'alta', 'gancho', 'Relleno en la apertura: ' + ', '.join(fl) + '.', 'Empezá por la promesa o el conflicto.')
        return {'metrics': m, 'flags': f}

    # ---- gancho
    h15, h30, h60 = (_text(_segments_in(timed, 0, t)) for t in (15, 30, 60))
    m['hook'] = {'first_15s': h15, 'first_30s': h30, 'words_30s': len(tk.words(h30)),
                 'intro_fluff_30s': tk.find_terms(h30, tk.INTRO_FLUFF),
                 'promise_60s': tk.find_terms(h60, tk.PROMISE), 'open_loops_60s': tk.find_terms(h60, tk.OPEN_LOOP),
                 'question_30s': '?' in h30, 'number_30s': bool(re.search(r'\d', h30)),
                 'second_person_30s': bool(tk.find_terms(h30, tk.SECOND_PERSON))}
    title_words = {tk.stem(w) for w in tk.content_words(v.get('title') or '')}
    first_topic = next((s['start'] for s in timed if title_words & {tk.stem(w) for w in tk.words(s['text'])}), None)
    m['hook']['first_title_word_at'] = ytlib.hms(first_topic) if first_topic is not None else None
    if kw:
        kt = next((s['start'] for s in timed if tk.norm(kw) in tk.norm(s['text'])), None)
        m['hook']['keyword_first_at'] = ytlib.hms(kt) if kt is not None else None
    first_speech = timed[0]['start']
    m['hook']['first_speech_at'] = ytlib.hms(first_speech)
    if m['hook']['intro_fluff_30s']:
        flag(f, 'alta', 'gancho', 'Relleno en los primeros 30 s: ' + ', '.join(m['hook']['intro_fluff_30s']) + '.',
             'Abrí con el conflicto, el resultado o la pregunta del título. Saludos, presentación y pedidos de suscripción van después del primer valor.',
             h30[:200])
    if first_topic is None or first_topic > 30:
        flag(f, 'alta' if first_topic is None or first_topic > 60 else 'media', 'gancho',
             f"El tema del título se menciona por primera vez en {m['hook']['first_title_word_at'] or 'ningún momento'}.",
             'Confirmá la promesa del título/miniatura en los primeros 5-15 s para que quien hizo clic sepa que está en el lugar correcto.')
    if not (m['hook']['promise_60s'] or m['hook']['open_loops_60s'] or m['hook']['question_30s']):
        flag(f, 'media', 'gancho', 'No se detecta promesa explícita, pregunta ni bucle abierto en el primer minuto.',
             'Agregá una razón para quedarse: qué va a obtener, qué se va a revelar y cuándo.')
    if first_speech > 8:
        flag(f, 'info', 'gancho', f'La primera frase hablada aparece en {ytlib.hms(first_speech)}.',
             'Si antes hay intro/música/logo, verificá en la retención si hay caída temprana.')

    # ---- ritmo por segmentos
    n_bins = 10
    size = dur / n_bins
    bins = []
    # repartir las palabras de cada segmento a lo largo de su duración (los subtítulos largos abarcan varios tramos)
    word_times = []
    for a, b in zip(timed, timed[1:] + [None]):
        ws = tk.words(a['text'])
        end = a['end'] if a['end'] is not None else (b['start'] if b else a['start'] + 2)
        end = min(end, b['start']) if b and b['start'] > a['start'] else end
        span = max(end - a['start'], 0.1)
        word_times += [a['start'] + span * (k + 0.5) / len(ws) for k in range(len(ws))]
    for i in range(n_bins):
        seg = _segments_in(timed, i * size, (i + 1) * size)
        w = sum(1 for t in word_times if i * size <= t < (i + 1) * size)
        bins.append({'from': ytlib.hms(i * size), 'to': ytlib.hms((i + 1) * size), 'words': w,
                     'wpm': round(w / (size / 60), 1) if size else None,
                     'contrast': tk.count_terms(_text(seg), tk.CONTRAST),
                     'questions': _text(seg).count('?')})
    m['pace_deciles'] = bins
    med_wpm = median([b['wpm'] for b in bins if b['wpm']])
    slow = [b for b in bins if med_wpm and b['wpm'] is not None and b['wpm'] < 0.6 * med_wpm]
    if slow:
        flag(f, 'info', 'estructura', 'Tramos con mucha menos voz que el resto: ' +
             ', '.join(f"{b['from']}-{b['to']}" for b in slow) + '.',
             'Pueden ser demostraciones visuales (bien) o tiempos muertos (recortar). Revisá esos tramos en la retención.')
    # silencios largos
    gaps = []
    for a, b in zip(timed, timed[1:]):
        end = a['end'] if a['end'] is not None else a['start']
        if b['start'] - end > 6:
            gaps.append({'at': ytlib.hms(end), 'seconds': round(b['start'] - end, 1)})
    m['speech_gaps_over_6s'] = gaps[:15]

    # ---- llamados a la acción, bucles, cierres
    m['cta_at'] = _times(timed, tk.CTA)
    m['open_loops_at'] = _times(timed, tk.OPEN_LOOP)
    outro = [s['start'] for s in timed if tk.find_terms(s['text'], tk.OUTRO)]
    m['outro_signals_at'] = [ytlib.hms(t) for t in outro[:8]]
    early_cta = [s['start'] for s in timed if s['start'] < 60 and tk.find_terms(s['text'], tk.CTA)]
    if early_cta:
        flag(f, 'media', 'gancho', f'Pedido de suscripción/like antes del minuto ({ytlib.hms(early_cta[0])}).',
             'Pedí la acción después de entregar valor (por ejemplo, tras el primer hallazgo).')
    premature = [t for t in outro if t < dur * 0.85]
    if premature:
        flag(f, 'media', 'estructura', 'Señales de cierre antes del final: ' +
             ', '.join(ytlib.hms(t) for t in premature[:4]) + '.',
             'Frases como «para terminar» o «en resumen» avisan que el valor terminó y aceleran el abandono. '
             'Si quedan más de unos segundos, reemplazalas por un puente al siguiente punto o al video sugerido.')
    tail = _text(_segments_in(timed, dur - 30, dur + 5))
    m['last_30s'] = tail[-400:]
    if not re.search(r'video|mira|mirá|watch|siguiente|next|playlist', tail, re.I):
        flag(f, 'baja', 'estructura', 'Los últimos 30 s no dirigen a otro video.',
             'Cerrá con un puente específico a un video relacionado (pantalla final) para sumar sesión.')
    if not m['open_loops_at'] and dur > 300:
        flag(f, 'baja', 'estructura', 'No se detectan bucles abiertos («más adelante», «al final te muestro»).',
             'Anticipá algo valioso para más adelante en los puntos donde suele caer la retención.')
    if m['filler_per_100w'] and m['filler_per_100w'] > 4:
        flag(f, 'baja', 'contenido', f"Muletillas frecuentes ({m['filler_per_100w']} cada 100 palabras).",
             'Recortalas en edición o con guion; aceleran el ritmo percibido.')
    if m.get('wpm'):
        if m['wpm'] < 110:
            flag(f, 'info', 'estructura', f"Ritmo de habla bajo ({m['wpm']} palabras/min en promedio del video).",
                 'Normal si hay mucho contenido visual; si es un video hablado, ajustá cortes y pausas.')
        elif m['wpm'] > 190:
            flag(f, 'info', 'estructura', f"Ritmo de habla muy alto ({m['wpm']} palabras/min).",
                 'Verificá que las ideas clave tengan respiro y apoyo visual.')
    missing = [p['word'] for p in promise if p['count'] == 0]
    if missing and len(missing) >= max(1, len(promise) // 2):
        flag(f, 'media', 'contenido', 'Palabras del título que no aparecen en lo hablado: ' + ', '.join(missing) + '.',
             'Comprobá que el video cumpla literalmente la promesa del título (o ajustá el título a lo que entrega).')
    # repeticiones
    tri = tk.ngrams([w for w in toks if w not in tk.STOP], 3)
    common = [(g, tri.count(g)) for g in dict.fromkeys(tri) if tri.count(g) >= 4][:8]
    m['repeated_phrases'] = common
    # capítulos
    if v.get('chapters'):
        rows = []
        for c in v['chapters']:
            end = c.get('end') or dur
            seg = _segments_in(timed, c['start'], end)
            w = len(tk.words(_text(seg)))
            rows.append({'title': c['title'], 'start': ytlib.hms(c['start']), 'len': ytlib.hms(end - c['start']),
                         'share': round((end - c['start']) / dur, 2) if dur else None, 'words': w})
        m['chapters'] = rows
        if rows and rows[0]['share'] and rows[0]['share'] > 0.15 and dur > 300:
            flag(f, 'media', 'estructura', f"El primer capítulo ocupa {int(rows[0]['share'] * 100)}% del video.",
                 'Una introducción larga demora el primer valor; acortala o dividila.')
    return {'metrics': m, 'flags': f}


# ================================================================ miniatura

def analyze_thumb(folder, comp):
    path = os.path.join(folder, 'thumbnail.jpg')
    if not os.path.exists(path):
        return {'metrics': {'available': False}, 'flags': []}
    if not thumbs.available():
        return {'metrics': {'available': False, 'note': 'Instalá Pillow para métricas; inspeccioná la imagen visualmente.',
                            'path': path}, 'flags': []}
    m = thumbs.metrics(path)
    m['previews'] = thumbs.previews(path, folder)
    peers, files, labels = [], [], ['ANALIZADO']
    if comp and comp.get('videos'):
        cdir = os.path.join(folder, 'competitor_thumbs')
        os.makedirs(cdir, exist_ok=True)
        for x in comp['videos'][:15]:
            p = os.path.join(cdir, f"{x.get('rank', 0):02d}_{x['id']}.jpg")
            if not os.path.exists(p):
                try:
                    data = ytlib.http_get(f"https://i.ytimg.com/vi/{x['id']}/hqdefault.jpg", raw=True)
                    with open(p, 'wb') as fh:
                        fh.write(data)
                except ytlib.FetchError:
                    continue
            try:
                peers.append(thumbs.metrics(p))
                files.append(p)
                labels.append(f"#{x.get('rank')} {x.get('views') or ''} vistas")
            except Exception:
                pass
        if files:
            m['grid'] = thumbs.grid(path, files, folder, labels)
            m['peer_medians'] = {k: median([p[k] for p in peers]) for k in
                                 ('brightness', 'contrast', 'saturation', 'colorfulness', 'edge_density')}
    fl = thumbs.flags(m, peers)
    for x in fl:
        x['rule'] = next((r for prefix, r in THUMB_RULES if x['msg'].startswith(prefix)), None)
    return {'metrics': m, 'flags': fl}


THUMB_RULES = [('Contraste bajo', 'thumb_contrast'), ('Imagen muy oscura', 'thumb_dark'),
               ('Mucho detalle', 'thumb_clutter'), ('Hay información en la esquina', 'thumb_corner')]


# ================================================================ prueba A/B/C

def analyze_variants(folder, v, kw, comp):
    """Compara las variantes de título y miniatura detectadas por ab_test.py."""
    p = os.path.join(folder, 'variants.json')
    if not os.path.exists(p):
        return None
    data = ytlib.load_json(p)
    f = []
    m = {k: data.get(k) for k in ('samples', 'found', 'test', 'test_kind', 'paired', 'fetched_at')}
    if not data.get('found'):
        m['note'] = 'El video no apareció en la búsqueda pública: no se pudo comprobar si hay una prueba activa.'
        return {'metrics': m, 'flags': f}
    titles = []
    for t in data.get('titles', []):
        a = analyze_title(dict(v, title=t['title']), kw, comp)
        titles.append({'letter': t.get('letter'), 'title': t['title'], 'count': t['count'],
                       'metrics': {k: a['metrics'].get(k) for k in ('chars', 'words', 'caps_ratio', 'has_number', 'question',
                                                                    'first_person', 'second_person', 'keyword_in_title',
                                                                    'keyword_char_pos', 'curiosity', 'emotion',
                                                                    'visible_mobile_aprox', 'max_similarity_to_competitor')},
                       'flags': [{'level': x['level'], 'msg': x['msg'], 'rule': x.get('rule')} for x in a['flags']
                                 if x['area'] in ('título', 'seo')]})
    thumbs_ = []
    for t in data.get('thumbnails', []):
        row = {'letter': t.get('letter'), 'key': t.get('key'), 'count': t.get('count'), 'file': t.get('file')}
        path = os.path.join(folder, 'variants', t['file']) if t.get('file') else None
        if path and os.path.exists(path) and thumbs.available():
            try:
                mt = thumbs.metrics(path)
                row['metrics'] = {k: mt[k] for k in ('width', 'height', 'brightness', 'contrast_small', 'saturation',
                                                     'colorfulness', 'edge_density', 'corner_busy')}
                row['flags'] = [{'level': x['level'], 'msg': x['msg']} for x in thumbs.flags(mt)]
            except Exception:
                pass
        thumbs_.append(row)
    m.update(titles=titles, thumbnails=thumbs_, combos=data.get('combos', []))
    if data.get('test'):
        n = max(len(titles), len(thumbs_))
        flag(f, 'info', 'título', f"Prueba A/B activa: {n} variantes de {data.get('test_kind')} detectadas en "
             f"{data['found']} visitas anónimas.",
             'YouTube elige la ganadora por proporción de tiempo de reproducción (no por clics) y solo el propietario ve '
             'el resultado en Studio → Probar y comparar. Las apariciones en las muestras reflejan el reparto, no quién gana.')
        # (las miniaturas de la búsqueda llegan a 720 px: no sirven para juzgar la resolución original)
        # qué diferencia a las variantes entre sí (para leer la hipótesis de cada una)
        diffs = []
        for t in titles:
            tm = t['metrics']
            bits = [f"{tm['chars']} car.", f"{int(tm['caps_ratio'] * 100)}% mayúsculas"]
            if tm['has_number']:
                bits.append('número')
            if tm['question']:
                bits.append('pregunta')
            if tm['first_person']:
                bits.append('1.ª persona')
            if tm.get('keyword_in_title'):
                bits.append('palabra clave')
            diffs.append(f"{t['letter']}: {', '.join(bits)}")
        m['title_differences'] = diffs
    else:
        m['note'] = (f"En {data['found']} visitas anónimas siempre apareció el mismo título y la misma miniatura: "
                     'no se detecta una prueba activa (o terminó).')
    return {'metrics': m, 'flags': f}


# ================================================================ datos del propietario (sesión de Google)

TRAFFIC_LABEL = {'YT_SEARCH': 'Búsqueda de YouTube', 'RELATED_VIDEO': 'Videos sugeridos', 'SUBSCRIBER': 'Feed de suscripciones',
                 'BROWSE': 'Inicio y exploración', 'EXT_URL': 'Externas', 'NO_LINK_OTHER': 'Directo o desconocido',
                 'PLAYLIST': 'Playlists', 'YT_CHANNEL': 'Páginas del canal', 'NOTIFICATION': 'Notificaciones',
                 'SHORTS': 'Feed de Shorts', 'END_SCREEN': 'Pantallas finales', 'ANNOTATION': 'Tarjetas',
                 'YT_OTHER_PAGE': 'Otras páginas de YouTube', 'HASHTAGS': 'Hashtags', 'ADVERTISING': 'Publicidad',
                 'LIVE_REDIRECT': 'Redirección de directos', 'PRODUCT_PAGE': 'Páginas de producto',
                 'VIDEO_REMIXES': 'Remixes', 'SOUND_PAGE': 'Páginas de sonido', 'CAMPAIGN_CARD': 'Tarjetas de campaña'}


def analyze_owner(folder, v, segs):
    """Lee owner.json (Analytics del propietario) y cruza la curva de retención con la transcripción."""
    p = os.path.join(folder, 'owner.json')
    if not os.path.exists(p):
        return None
    o = ytlib.load_json(p)
    f, m = [], {k: o.get(k) for k in ('channel_title', 'period', 'totals', 'baseline', 'traffic', 'errors', 'impressions')}
    tot, base = o.get('totals') or {}, o.get('baseline') or {}
    avp, bavp = tot.get('averageViewPercentage'), base.get('averageViewPercentage')
    if avp is not None and bavp:
        r = avp / bavp
        m['avp_vs_channel'] = round(r, 2)
        if r < 0.8:
            flag(f, 'alta', 'gancho', f'Porcentaje medio visto {avp:.1f}% vs {bavp:.1f}% de mediana en tus videos recientes.',
                 'Mirá en la curva de abajo dónde se va la gente y qué se dice en ese momento.')
        elif r > 1.2:
            flag(f, 'ok', 'gancho', f'Porcentaje medio visto {avp:.1f}%, {r:.1f}× la mediana de tus videos recientes.',
                 'Usá su apertura y ritmo como plantilla.')
    ctr, bctr = (o.get('impressions') or {}).get('ctr'), (o.get('impressions') or {}).get('baseline_ctr')
    if ctr is not None and bctr:
        if ctr < 0.8 * bctr:
            flag(f, 'alta', 'miniatura', f'CTR de impresiones {ctr:.1f}% vs {bctr:.1f}% de mediana del canal.',
                 'El empaquetado (título + miniatura) atrae menos clics que lo habitual: probá variantes con Probar y comparar.')
        elif ctr > 1.2 * bctr:
            flag(f, 'ok', 'miniatura', f'CTR de impresiones {ctr:.1f}%, por encima de la mediana del canal ({bctr:.1f}%).',
                 'El empaquetado funciona: si las vistas no acompañan, el límite está en la retención o el tema.')
    tr = o.get('traffic') or []
    total = sum(x.get('views') or 0 for x in tr)
    if total:
        m['traffic'] = [dict(x, label=TRAFFIC_LABEL.get(x.get('insightTrafficSourceType'),
                                                       str(x.get('insightTrafficSourceType', '')).replace('_', ' ').lower()),
                             share=round((x.get('views') or 0) / total, 3)) for x in tr]
        share = {x.get('insightTrafficSourceType'): x['share'] for x in m['traffic']}
        if share.get('YT_SEARCH', 0) >= 0.4:
            flag(f, 'info', 'seo', f"El {round(share['YT_SEARCH'] * 100)}% de las vistas viene de la búsqueda de YouTube.",
                 'Cuidá que título, descripción y capítulos digan lo que la gente busca (ver términos).')
        if share.get('RELATED_VIDEO', 0) + share.get('BROWSE', 0) >= 0.5:
            flag(f, 'info', 'posicionamiento', f"El {round((share.get('RELATED_VIDEO', 0) + share.get('BROWSE', 0)) * 100)}% "
                 'de las vistas viene de Inicio y sugeridos.',
                 'Ahí pesan más la miniatura, la curiosidad del título y la retención que las palabras clave.')
    terms = [t for t in o.get('search_terms') or [] if t.get('term')]
    if terms:
        m['search_terms'] = terms[:25]
        title_stems = {tk.stem(w) for w in tk.words(tk.norm(v.get('title') or ''))}
        missing = [t for t in terms[:10] if not all(tk.stem(w) in title_stems for w in tk.content_words(tk.norm(t['term'])))]
        if missing:
            flag(f, 'info', 'seo', 'Búsquedas con las que ya te encuentran y que el título no menciona: '
                 + ', '.join(f"«{t['term']}»" for t in missing[:5]) + '.',
                 'Si describen el video, sumalas a la descripción, los capítulos o el título.')
    if o.get('suggested_from'):
        m['suggested_from'] = [dict(x, url=f"https://www.youtube.com/watch?v={x['id']}") for x in o['suggested_from'][:10]]
    curve = o.get('retention') or []
    dur = v.get('duration_s')
    if curve and dur:
        pts = [(float(r['elapsedVideoTimeRatio']) * dur, float(r['audienceWatchRatio']) * 100,
                r.get('relativeRetentionPerformance')) for r in curve]
        m['retention'] = [{'t': round(t, 1), 'pct': round(p, 1), 'rel': rel} for t, p, rel in pts]
        at30 = min(pts, key=lambda x: abs(x[0] - 30))
        m['retention_30s'] = round(at30[1], 1)
        if at30[1] < 60:
            flag(f, 'alta', 'gancho', f'A los 30 s queda el {at30[1]:.0f}% de la audiencia.',
                 'La apertura no confirma la promesa: mostrá el resultado o el conflicto en los primeros 5-15 s.')
        drops = []
        for a, b in zip(pts, pts[1:]):
            if a[0] > 20 and a[1] - b[1] > 0:
                drops.append((a[1] - b[1], a[0], b[0]))
        drops.sort(reverse=True)
        timed = [s for s in (segs or []) if s.get('start') is not None]
        rows = []
        for d, t0, t1 in drops[:5]:
            said = ' '.join(s['text'] for s in timed if t0 - 5 <= s['start'] <= t1 + 2)[:240]
            rows.append({'from': ytlib.hms(t0), 'to': ytlib.hms(t1), 'drop_pts': round(d, 1), 'said': said})
        m['biggest_drops'] = sorted(rows, key=lambda r: ytlib.parse_ts(r['from']))
        if rows:
            worst = max(rows, key=lambda r: r['drop_pts'])
            flag(f, 'media', 'estructura', f"La mayor caída de audiencia (después del inicio) es en {worst['from']}–{worst['to']} "
                 f"(−{worst['drop_pts']} puntos).", 'Revisá ese tramo: si es relleno o repetición, recortalo; si es '
                 'una transición, anticipá lo que viene antes de llegar ahí.', worst['said'] or None)
    return {'metrics': m, 'flags': f}


# ================================================================ resultado

def score(flags):
    s = 10 - sum(LEVEL_W.get(x['level'], 0) for x in flags)
    return round(max(0.0, min(10.0, s)), 1)


def build(folder, keyword=None, goal='ambos'):
    v = ytlib.load_json(os.path.join(folder, 'video.json'))
    tpath, cpath, kpath = (os.path.join(folder, n) for n in ('transcript.json', 'channel.json', 'competitors.json'))
    tr = ytlib.load_json(tpath) if os.path.exists(tpath) else None
    segs = tr['segments'] if tr else None
    channel = ytlib.load_json(cpath) if os.path.exists(cpath) else None
    comp = ytlib.load_json(kpath) if os.path.exists(kpath) else None
    kw, kw_cands = (keyword, []) if keyword else infer_keyword(v, segs, comp)
    res = {'video': {k: v.get(k) for k in ('id', 'url', 'title', 'channel_title', 'channel_subscribers', 'published_at',
                                              'duration_s', 'views', 'likes', 'comments', 'category', 'language', 'topics')},
           'access': v.get('_access', {}), 'keyword': kw, 'keyword_source': 'usuario' if keyword else 'inferida',
           'keyword_candidates': kw_cands, 'goal': goal,
           'generated_at': ytlib.now_utc().isoformat(timespec='seconds'), 'sections': {}}
    res['video']['duration'] = ytlib.hms(v.get('duration_s'))
    res['video']['format'] = ('Short probable' if (v.get('duration_s') or 999) <= 180 else
                              'video largo' if (v.get('duration_s') or 0) >= 480 else 'video medio')
    S = res['sections']
    S['titulo'] = analyze_title(v, kw, comp)
    S['miniatura'] = analyze_thumb(folder, comp)
    S['descripcion'] = analyze_description(v, kw)
    S['etiquetas'] = analyze_tags(v, kw)
    S['engagement'] = analyze_engagement(v, channel, comp)
    if channel:
        S['canal'] = analyze_channel(v, channel)
    if comp:
        S['competencia'] = analyze_competition(v, comp, kw)
    if segs:
        S['transcripcion'] = analyze_transcript(v, segs, kw)
    variants = analyze_variants(folder, v, kw, comp)
    if variants:
        S['variantes'] = variants
    owner = analyze_owner(folder, v, segs)
    if owner:
        S['privado'] = owner
    all_flags = [fl for sec in S.values() for fl in sec['flags']]
    by_area = {}
    for fl in all_flags:
        by_area.setdefault(fl['area'], []).append(fl)
    areas = ['título', 'miniatura', 'gancho', 'estructura', 'contenido', 'seo', 'descripción', 'etiquetas',
             'engagement', 'posicionamiento', 'canal']
    covered = {'título': True, 'miniatura': S['miniatura']['metrics'].get('available', True) is not False,
               'gancho': bool(segs), 'estructura': True, 'contenido': bool(segs), 'seo': True, 'descripción': True,
               'etiquetas': True, 'engagement': v.get('views') is not None, 'posicionamiento': bool(comp), 'canal': bool(channel)}
    res['scorecard'] = {a: (score(by_area.get(a, [])) if covered[a] else None) for a in areas}
    goal_w = dict(AREA_IMPACT)
    if goal == 'busqueda':
        goal_w.update(seo=2.5, descripción=1.5)
    elif goal == 'sugeridos':
        goal_w.update(seo=0.5, descripción=0.5)
    recs = [dict(fl, impact=goal_w.get(fl['area'], 1), effort=EFFORT.get(fl['area'], 'medio'))
            for fl in all_flags if fl['level'] in ('alta', 'media', 'baja') and fl.get('action')]
    recs.sort(key=lambda r: (-LEVEL_W[r['level']] * r['impact'], r['area']))
    res['recommendations'] = recs
    res['strengths'] = [fl for fl in all_flags if fl['level'] == 'ok']
    res['observations'] = [fl for fl in all_flags if fl['level'] == 'info']
    # ejemplos reales del mismo tema que respaldan (o no) cada recomendación
    try:
        res['example_ids'] = sorted(evidence.attach(res, folder))
        recs.sort(key=lambda r: (-LEVEL_W[r['level']] * r['impact'], r['area']))
    except Exception as exc:  # los ejemplos suman, nunca deben romper el informe
        res['references'] = {'error': f'{type(exc).__name__}: {exc}'}
    return res


# ================================================================ informe markdown

def fmt(n):
    if n is None:
        return 'n/d'
    if isinstance(n, float) and not n.is_integer():
        return f'{n:,.2f}'.replace(',', '_').replace('.', ',').replace('_', '.')
    return f'{int(n):,}'.replace(',', '.')


def render(res):
    v, S = res['video'], res['sections']
    L = []
    add = L.append
    add(f"# Análisis: {v['title']}\n")
    add(f"[{v['url']}]({v['url']}) · Canal: **{v.get('channel_title') or 'n/d'}** · "
        f"Publicado: {(v.get('published_at') or 'n/d')[:10]} · Duración: {v['duration']} ({v['format']}) · "
        f"Generado: {res['generated_at'][:16]} UTC\n")
    add('> Informe base calculado automáticamente con datos públicos. Las puntuaciones son una rúbrica editorial '
        '(10 = sin señales de problema), no una probabilidad de éxito. CTR, impresiones y retención solo existen '
        'en YouTube Studio del propietario.\n')
    add('## Material analizado\n')
    for k, val in res['access'].items():
        add(f'- **{k}**: {val if not isinstance(val, list) else ("; ".join(val) or "ninguno")}')
    add(f"- **palabra clave** ({res['keyword_source']}): {res['keyword'] or 'no determinada'}")
    if res['keyword_candidates']:
        add('  - candidatas: ' + ', '.join(f'{c} ({s})' for s, c in res['keyword_candidates'][:5]))
    add('')
    add('## Tablero\n')
    add('| Área | Puntaje |')
    add('|---|---|')
    for a, s in res['scorecard'].items():
        add(f"| {a} | {s if s is not None else 'sin datos'} |")
    add('')
    add('## Recomendaciones priorizadas\n')
    if not res['recommendations']:
        add('Sin señales de problema detectadas automáticamente. Completar con la revisión editorial.\n')
    for i, r in enumerate(res['recommendations'][:20], 1):
        add(f"{i}. **[{r['level'].upper()} · {r['area']} · esfuerzo {r['effort']}]** {r['msg']}  \n   → {r['action']}")
        if r.get('evidence'):
            add(f"   \n   _Evidencia:_ «{str(r['evidence'])[:220]}»")
        pr = r.get('proof')
        if pr:
            add(f"   \n   _Ejemplos del tema ({pr['verdict']}):_ {pr['summary']}")
            for x in pr['examples'][:3]:
                add(f"   - {x['title']} — {x.get('channel') or ''} · {fmt(x.get('views'))} vistas · {x['perf']}× ({x['source']}) · {x['url']}")
            if pr['verdict'] == 'contradice':
                for x in pr['counter'][:2]:
                    add(f"   - (no sigue la regla) {x['title']} — {fmt(x.get('views'))} vistas · {x['perf']}× · {x['url']}")
    add('')
    va = S.get('variantes')
    if va:
        vm = va['metrics']
        add('## Prueba A/B/C de título y miniatura\n')
        if vm.get('note'):
            add(vm['note'] + '\n')
        if vm.get('test'):
            add(f"Detectada en {vm['found']} de {vm['samples']} visitas anónimas a la búsqueda pública. "
                'La ganadora la decide YouTube por tiempo de reproducción y solo se ve en Studio.\n')
            add('| Variante | Título | Car. | Mayúsculas | Veces vista |')
            add('|---|---|---|---|---|')
            for t in vm.get('titles', []):
                add(f"| {t['letter']} | {t['title']} | {t['metrics']['chars']} | {int(t['metrics']['caps_ratio'] * 100)}% | {t['count']} |")
            add('')
            for t in vm.get('titles', []):
                sim = t.get('similar') or {}
                if sim.get('items'):
                    add(f"- Variante {t['letter']}: los {sim['n']} videos del tema con títulos más parecidos rinden "
                        f"{sim['median_perf']}× la mediana. Ej.: " + ' | '.join(
                            f"{x['title']} ({fmt(x.get('views'))} vistas, {x['perf']}×)" for x in sim['items']))
            add('')
            for t in vm.get('thumbnails', []):
                mt = t.get('metrics') or {}
                add(f"- Miniatura {t['letter']} ({t['key']}): brillo {mt.get('brightness', 'n/d')} · contraste chico "
                    f"{mt.get('contrast_small', 'n/d')} · colorido {mt.get('colorfulness', 'n/d')} · detalle {mt.get('edge_density', 'n/d')}")
            add('')
    ref = res.get('references') or {}
    if ref.get('top_topic'):
        add('## Videos del mismo tema que funcionan\n')
        for x in ref['top_topic']:
            add(f"- {x['title']} — {x.get('channel') or ''} · {fmt(x.get('views'))} vistas · {x['perf']}× la mediana del tema · {x['url']}")
        add('')
    po = S.get('privado')
    if po:
        pm = po['metrics']
        add('## Datos privados del canal (YouTube Analytics)\n')
        tot = pm.get('totals') or {}
        add(f"- Período: {(pm.get('period') or {}).get('start')} a {(pm.get('period') or {}).get('end')} · vistas {fmt(tot.get('views'))} · "
            f"% medio visto {fmt(tot.get('averageViewPercentage'))} (mediana del canal {fmt((pm.get('baseline') or {}).get('averageViewPercentage'))})")
        if pm.get('retention_30s') is not None:
            add(f"- Audiencia a los 30 s: {pm['retention_30s']}%")
        for d in pm.get('biggest_drops') or []:
            add(f"- Caída {d['from']}–{d['to']} (−{d['drop_pts']} pts): «{d['said']}»")
        add('')
    if res['strengths']:
        add('## Fortalezas detectadas\n')
        for r in res['strengths']:
            add(f"- **{r['area']}**: {r['msg']} {r.get('action') or ''}")
        add('')
    if res['observations']:
        add('## Observaciones para verificar\n')
        for r in res['observations']:
            add(f"- **{r['area']}**: {r['msg']} {r.get('action') or ''}")
        add('')
    e = S['engagement']['metrics']
    add('## Métricas públicas\n')
    add('| Métrica | Valor |')
    add('|---|---|')
    for k, label in (('views', 'Vistas'), ('likes', 'Likes'), ('comments', 'Comentarios'), ('subscribers', 'Suscriptores del canal'),
                     ('age_days', 'Antigüedad (días)'), ('views_per_day_lifetime', 'Vistas/día (promedio de vida)'),
                     ('likes_per_100_views', 'Likes cada 100 vistas'), ('comments_per_1000_views', 'Comentarios cada 1000 vistas'),
                     ('comments_per_100_likes', 'Comentarios cada 100 likes'), ('views_per_subscriber', 'Vistas por suscriptor')):
        add(f'| {label} | {fmt(e.get(k))} |')
    for name, b in e.get('benchmarks', {}).items():
        add(f"| Mediana {name} (n={b['n']}): likes/100 · coment./1000 · vistas/día | "
            f"{fmt(b.get('likes_per_100_views'))} · {fmt(b.get('comments_per_1000_views'))} · {fmt(b.get('views_per_day_lifetime'))} |")
    add('\n_Vistas/día es un promedio de vida, no velocidad actual. Comparar solo con videos de antigüedad similar._\n')
    t = S['titulo']['metrics']
    add('## Título\n')
    add(f"- {t['chars']} caracteres, {t['words']} palabras. Visible aprox. en móvil: «{t['visible_mobile_aprox']}»")
    add(f"- Número: {'sí' if t['has_number'] else 'no'} · pregunta: {'sí' if t['question'] else 'no'} · "
        f"2.ª persona: {'sí' if t['second_person'] else 'no'} · 1.ª persona: {'sí' if t['first_person'] else 'no'} · "
        f"mayúsculas: {int(t['caps_ratio'] * 100)}%")
    if t['curiosity'] or t['emotion']:
        add(f"- Disparadores: {', '.join(t['curiosity'] + t['emotion'])}")
    if 'competitor_title_len_median' in t:
        add(f"- Competencia: largo mediano {fmt(t['competitor_title_len_median'])} car., "
            f"{int(t['competitor_with_number'] * 100)}% con números, {int(t['competitor_with_question'] * 100)}% con pregunta; "
            f"similitud máxima con un competidor {t['max_similarity_to_competitor']}")
    add('')
    mt = S['miniatura']['metrics']
    add('## Miniatura (métricas técnicas)\n')
    if mt.get('available') is False:
        add(f"No disponible. {mt.get('note', '')}\n")
    else:
        add(f"- {mt['width']}x{mt['height']} · brillo {mt['brightness']}/255 · contraste {mt['contrast']} "
            f"(a tamaño chico {mt['contrast_small']}) · saturación {mt['saturation']} · colorido {mt['colorfulness']} · "
            f"densidad de bordes {mt['edge_density']}")
        add('- Colores dominantes: ' + ', '.join(f"{c['hex']} ({int(c['share'] * 100)}%)" for c in mt['dominant_colors']))
        add('- Energía visual 3x3 (filas arriba→abajo): ' + ' / '.join(' '.join(f'{c:.2f}' for c in r) for r in mt['grid_energy']))
        if mt.get('peer_medians'):
            pm = mt['peer_medians']
            add(f"- Mediana competidores: brillo {fmt(pm['brightness'])} · contraste {fmt(pm['contrast'])} · "
                f"saturación {fmt(pm['saturation'])} · colorido {fmt(pm['colorfulness'])}")
        add('- Vistas previas: ' + ', '.join(os.path.basename(p) for p in mt['previews'].values()) +
            (', comparison_grid.png' if mt.get('grid') else ''))
        add('\n**Pendiente (Claude):** mirar thumbnail.jpg, thumb_mobile.png y comparison_grid.png y evaluar sujeto, '
            'emoción, texto (≤4 palabras), legibilidad, curiosidad y coherencia con el título, según references/miniaturas.md.\n')
    d = S['descripcion']['metrics']
    add('## Descripción, capítulos y etiquetas\n')
    add(f"- {d['chars']} caracteres · {d['links']} enlaces · {d['hashtag_count']} hashtags · capítulos: {d['chapters']}")
    add(f"- Primeras líneas: «{d['first_150']}»")
    if d.get('chapter_check', {}).get('list'):
        add('- Capítulos: ' + ' | '.join(d['chapter_check']['list'][:15]))
    tg = S['etiquetas']['metrics']
    add(f"- Etiquetas ({tg['count']}, ≈{tg['chars_aprox']} car.): {', '.join(tg['tags'][:25]) or 'ninguna'}")
    add('')
    if 'transcripcion' in S:
        m = S['transcripcion']['metrics']
        add('## Gancho, estructura y ritmo (desde la transcripción)\n')
        add(f"- {fmt(m['words'])} palabras · {fmt(m.get('wpm'))} palabras/min · preguntas: {m['questions']} · "
            f"contrastes cada 100 palabras: {fmt(m['contrast_per_100w'])} · muletillas cada 100: {fmt(m['filler_per_100w'])}")
        h = m.get('hook')
        if h:
            add(f"- Primera voz: {h['first_speech_at']} · tema del título mencionado en: {h['first_title_word_at'] or 'nunca'}"
                + (f" · palabra clave en: {h.get('keyword_first_at') or 'nunca'}" if 'keyword_first_at' in h else ''))
            add(f"- Primeros 30 s: «{h['first_30s'][:500]}»")
            add(f"- Promesa en 1 min: {', '.join(h['promise_60s']) or 'no'} · bucles abiertos: {', '.join(h['open_loops_60s']) or 'no'}")
        if m.get('pace_deciles'):
            add('\n| Tramo | Palabras/min | Contrastes | Preguntas |')
            add('|---|---|---|---|')
            for b in m['pace_deciles']:
                add(f"| {b['from']}–{b['to']} | {fmt(b['wpm'])} | {b['contrast']} | {b['questions']} |")
            add('')
        if m.get('cta_at'):
            add(f"- Llamados a la acción: {', '.join(m['cta_at'])}")
        if m.get('open_loops_at'):
            add(f"- Bucles abiertos: {', '.join(m['open_loops_at'])}")
        if m.get('outro_signals_at'):
            add(f"- Señales de cierre: {', '.join(m['outro_signals_at'])}")
        if m.get('speech_gaps_over_6s'):
            add('- Silencios de voz >6 s: ' + ', '.join(f"{g['at']} ({g['seconds']} s)" for g in m['speech_gaps_over_6s']))
        add('- Palabras del título en lo hablado: ' + ', '.join(
            f"{p['word']} ×{p['count']}" + (f" (desde {p['first_at']})" if p['first_at'] else '') for p in m['title_words_in_speech']))
        add('\n**Pendiente (Claude):** leer la transcripción completa y evaluar promesa, entrega, progresión, pruebas, '
            'tensión y cierre según references/gancho-y-retencion.md. La transcripción no muestra edición, imagen ni música.\n')
    else:
        add('## Gancho y estructura\n\nSin transcripción: pedí al usuario el guion o la transcripción (YouTube → «Mostrar transcripción») '
            'para analizar el gancho y la estructura.\n')
    if 'canal' in S:
        c = S['canal']['metrics']
        add('## Contexto del canal\n')
        add(f"- Videos de referencia: {c['n']} · mediana de vistas: {fmt(c.get('median_views'))} · "
            f"multiplicador vs mediana: {fmt(c.get('outlier_vs_median'))} · vs videos más antiguos (n={c.get('n_older')}): "
            f"{fmt(c.get('outlier_vs_older'))}")
        add(f"- Duración mediana: {c.get('median_duration')} · días entre subidas (mediana): {fmt(c.get('median_days_between_uploads'))} · "
            f"última subida hace {fmt(c.get('last_upload_days_ago'))} días")
        if c.get('top'):
            add('- Mejores videos: ' + ' | '.join(f"{x['title']} ({fmt(x['views'])}, {x['x_median']}×)" for x in c['top']))
        if c.get('title_patterns'):
            tp = c['title_patterns']
            add(f"- Títulos cuartil superior vs inferior: largo {fmt(tp['top_25']['len'])} vs {fmt(tp['bottom_25']['len'])}; "
                f"con número {tp['top_25']['number']} vs {tp['bottom_25']['number']}; pregunta {tp['top_25']['question']} vs "
                f"{tp['bottom_25']['question']}; 1.ª persona {tp['top_25']['first_person']} vs {tp['bottom_25']['first_person']}")
            if tp['top_phrases']:
                add('- Frases repetidas en los mejores títulos: ' + ', '.join(f'{p} ({n})' for p, n in tp['top_phrases']))
        oa = c.get('owner_analytics')
        if oa:
            add(f"- Analytics del propietario ({oa['n']} videos, período {oa.get('period')}): mediana % visto "
                f"{fmt(oa['median'].get('averageViewPercentage'))}, duración media vista {fmt(oa['median'].get('averageViewDuration'))} s"
                + (f"; este video: {fmt(oa['target'].get('averageViewPercentage'))}% visto" if oa.get('target') else ''))
        add('\n_Sesgo: vistas acumuladas favorecen videos antiguos; la muestra es la lista reciente accesible._\n')
    if 'competencia' in S:
        c = S['competencia']['metrics']
        add(f"## Competencia: «{c['query']}»\n")
        add(f"- {c['n']} videos · vistas medianas {fmt(c.get('median_views'))} · duración mediana {c.get('median_duration')} · "
            f"publicados en el último año: {int((c.get('share_published_last_year') or 0) * 100)}% · "
            f"posición del video analizado: {c.get('target_rank') or 'no aparece'}")
        if c.get('duration_vs_median'):
            add(f"- Duración del video vs mediana competidora: {c['duration_vs_median']}×")
        if c.get('common_title_phrases'):
            add('- Frases comunes en títulos: ' + ', '.join(f'{p} ({n})' for p, n in c['common_title_phrases']))
        for x in c.get('top_by_views', []):
            add(f"  - {x['title']} — {x['channel']} · {fmt(x['views'])} vistas · {x['age_days']} días · {x['duration']}")
        if c.get('small_channel_breakouts'):
            add('- Canales chicos que superan sus suscriptores: ' + '; '.join(
                f"{x['title']} ({fmt(x['views'])} vistas / {fmt(x['subs'])} subs)" for x in c['small_channel_breakouts']))
        add('')
    add('## Siguiente paso\n')
    add('Claude completa: lectura visual de la miniatura, lectura editorial del guion, 3 combinaciones título+miniatura '
        'con hipótesis distintas, apertura reescrita y un plan de prueba (A/B nativo: hasta 3 variantes, gana por '
        'proporción de tiempo de reproducción).')
    return '\n'.join(L) + '\n'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('folder')
    ap.add_argument('--keyword')
    ap.add_argument('--goal', choices=['busqueda', 'sugeridos', 'ambos'], default='ambos')
    args = ap.parse_args()
    res = build(args.folder, args.keyword, args.goal)
    ytlib.save_json(os.path.join(args.folder, 'analysis.json'), res)
    with open(os.path.join(args.folder, 'report.md'), 'w', encoding='utf-8') as fh:
        fh.write(render(res))
    print(f"OK  report.md y analysis.json en {args.folder}")
    print('Puntajes: ' + ', '.join(f'{a}={s}' for a, s in res['scorecard'].items() if s is not None))
    for r in res['recommendations'][:5]:
        print(f"  [{r['level']}] {r['area']}: {r['msg']}")


if __name__ == '__main__':
    main()
