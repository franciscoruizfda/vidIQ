#!/usr/bin/env python3
"""Análisis de un canal completo (sin elegir un video): qué le funciona y qué no.

Uso:
  python3 analyze_channel.py @handle|URL|UC… --out carpeta [--limit 50]
  python3 analyze_channel.py --rebuild carpeta     (recalcula desde channel.json)

Mide, con los últimos videos públicos: rendimiento típico y éxitos (múltiplo de la mediana del
canal), tendencia reciente, ritmo de publicación, qué duraciones rinden más, día de publicación,
qué tienen en común los títulos y las miniaturas que mejor funcionan, y frases que se repiten en
los éxitos. Escribe channel.json, channel_analysis.json, channel_report.md y thumbs/<id>.jpg.

Las vistas acumuladas favorecen a los videos más viejos: por eso los de menos de 7 días quedan
fuera de la línea base y las comparaciones son entre videos del mismo canal.
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analyze_thumbnail as thumbs  # noqa: E402
import channel_niche  # noqa: E402
import evidence  # noqa: E402
import textkit as tk  # noqa: E402
import ytlib  # noqa: E402

SHORT_MAX = 180
WEEKDAYS = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']
BUCKETS = [('Shorts (hasta 3 min)', 0, SHORT_MAX), ('3 a 8 min', SHORT_MAX, 480), ('8 a 15 min', 480, 900),
           ('15 a 30 min', 900, 1800), ('Más de 30 min', 1800, 10 ** 9)]


def median(vals):
    vals = [v for v in vals if v is not None]
    return st.median(vals) if vals else None


def _age(v):
    d = ytlib.parse_date(v.get('published_at'))
    return max((ytlib.now_utc() - d).total_seconds() / 86400, 0.5) if d else None


# ---------------------------------------------------------------- obtención

def enrich(videos, n=30, workers=6):
    """La lista plana trae fecha aproximada o ninguna: completar la exacta (y likes/comentarios) de los más recientes."""
    todo = [v for v in videos[:n] if v.get('id') and (not v.get('published_at') or v.get('date_approx'))]
    if not todo or not ytlib.ytdlp_available():
        return 0

    def one(v):
        try:
            return v, ytlib.from_ytdlp(ytlib.ytdlp_info(f"https://www.youtube.com/watch?v={v['id']}"))
        except ytlib.FetchError:
            return v, None
    done = 0
    with cf.ThreadPoolExecutor(max_workers=workers) as pool:
        for v, full in pool.map(one, todo):
            if full:
                for k in ('published_at', 'likes', 'comments', 'tags', 'duration_s', 'views'):
                    if full.get(k) not in (None, '', []):
                        v[k] = full[k]
                if full.get('published_at'):
                    v['date_approx'] = False
                done += 1
    return done


def fetch_thumbs(folder, videos, n=100):
    tdir = os.path.join(folder, 'thumbs')
    os.makedirs(tdir, exist_ok=True)

    def get(v):
        p = os.path.join(tdir, f"{v['id']}.jpg")
        if not os.path.exists(p):
            try:
                data = ytlib.http_get(f"https://i.ytimg.com/vi/{v['id']}/mqdefault.jpg", raw=True, timeout=15)
                with open(p, 'wb') as fh:
                    fh.write(data)
            except ytlib.FetchError:
                return
    with cf.ThreadPoolExecutor(8) as pool:
        list(pool.map(get, videos[:n]))


def run(ref, out, limit=50, progress=None, include_shorts=False):
    """Descarga y analiza. progress(paso, estado, detalle). Por defecto solo videos largos (sin Shorts)."""
    def say(step, state, detail=''):
        if progress:
            progress(step, state, detail)
    os.makedirs(out, exist_ok=True)
    say('canal', 'running', 'Leyendo la lista de videos…')
    meta, videos = ytlib.fetch_channel_videos(ref, limit, include_shorts=include_shorts)
    if not videos:
        raise ytlib.FetchError('El canal no tiene videos largos públicos.' if not include_shorts else 'El canal no tiene videos públicos.')
    meta['include_shorts'] = include_shorts
    say('canal', 'ok', f"{meta.get('title') or 'canal'}: {len(videos)} videos{'' if include_shorts else ' largos'}")
    missing = sum(1 for v in videos[:30] if not v.get('published_at') or v.get('date_approx'))
    if missing:
        say('fechas', 'running', f'Fecha exacta de los {missing} más recientes…')
        n = enrich(videos)
        say('fechas', 'ok', f'{n} videos con fecha exacta')
    ytlib.save_json(os.path.join(out, 'channel.json'), {'channel': meta, 'videos': videos,
                                                       'fetched_at': ytlib.now_utc().isoformat(timespec='seconds')})
    say('miniaturas', 'running', 'Descargando miniaturas…')
    fetch_thumbs(out, videos)
    say('miniaturas', 'ok', '')
    say('nicho', 'running', 'Buscando videos de otros canales del mismo tema…')
    try:
        base = [dict(v) for v in videos if v.get('views') is not None]
        _group(base)
        niche = channel_niche.collect(out, meta, base, include_shorts=include_shorts)
        say('nicho', 'ok', f"{len(niche['videos'])} videos de otros canales ({len(niche['queries'])} búsquedas)")
    except Exception as exc:  # el análisis del canal sirve igual sin el nicho
        say('nicho', 'error', f'No se pudo armar la comparación con otros canales: {exc}')
    say('análisis', 'running', '')
    res = build(out)
    save(out, res)
    say('análisis', 'ok', f"{len(res['recommendations'])} recomendaciones")
    return res


def save(out, res):
    ytlib.save_json(os.path.join(out, 'channel_analysis.json'), res)
    with open(os.path.join(out, 'channel_report.md'), 'w', encoding='utf-8') as fh:
        fh.write(render(res))


# ---------------------------------------------------------------- análisis

def flag(out, level, area, msg, action=None, examples=None):
    out.append({'level': level, 'area': area, 'msg': msg, 'action': action, 'examples': examples or []})


def _ex(v):
    return {'id': v['id'], 'title': v.get('title'), 'views': v.get('views'), 'perf': v.get('perf'),
            'age_days': v.get('age_days'), 'duration': ytlib.hms(v.get('duration_s')),
            'url': f"https://www.youtube.com/watch?v={v['id']}"}


def _group(vids):
    """Agrega 'perf' (vistas / mediana del grupo, sin los de menos de 7 días) y 'age_days'."""
    for v in vids:
        a = _age(v)
        v['age_days'] = round(a) if a is not None else None
    mature = [v for v in vids if v.get('views') is not None and (v['age_days'] is None or v['age_days'] >= 7)]
    base = median([v['views'] for v in mature])
    for v in vids:
        v['perf'] = round(v['views'] / base, 2) if base and v.get('views') is not None else None
        v['recent'] = v['age_days'] is not None and v['age_days'] < 7
    return mature, base


def build(folder):
    data = ytlib.load_json(os.path.join(folder, 'channel.json'))
    meta, videos = data.get('channel') or {}, [v for v in data.get('videos', []) if v.get('id')]
    tdir = os.path.join(folder, 'thumbs')
    shorts = [dict(v) for v in videos if v.get('duration_s') is not None and v['duration_s'] <= SHORT_MAX]
    longs = [dict(v) for v in videos if not (v.get('duration_s') is not None and v['duration_s'] <= SHORT_MAX)]
    main = longs if len(longs) >= 5 or len(longs) >= len(shorts) else shorts
    main_label = 'videos largos' if main is longs else 'Shorts'
    mature, base = _group(main)
    if shorts and main is not shorts:
        _group(shorts)
    f, m = [], {'channel': meta, 'n': len(videos), 'n_long': len(longs), 'n_shorts': len(shorts),
                'main_group': main_label, 'median_views': base}
    m['median_views_shorts'] = median([v['views'] for v in shorts if v.get('views') is not None]) if shorts else None
    m['median_views_long'] = median([v['views'] for v in longs if v.get('views') is not None]) if longs else None
    if meta.get('subscribers') and base:
        m['views_per_sub'] = round(base / meta['subscribers'], 3)

    # ---- ritmo de publicación
    dated = sorted([v for v in videos if ytlib.parse_date(v.get('published_at'))],
                   key=lambda v: ytlib.parse_date(v['published_at']))
    if len(dated) >= 3:
        dates = [ytlib.parse_date(v['published_at']) for v in dated]
        gaps = [(b - a).total_seconds() / 86400 for a, b in zip(dates, dates[1:])]
        m['median_gap_days'] = round(median(gaps), 1)
        m['days_since_last'] = round((ytlib.now_utc() - dates[-1]).total_seconds() / 86400, 1)
        last90 = [d for d in dates if (ytlib.now_utc() - d).days <= 90]
        m['uploads_90d'] = len(last90)
        m['per_week_90d'] = round(len(last90) / (90 / 7), 1)
        if m['median_gap_days'] and m['days_since_last'] > max(14, 2.5 * m['median_gap_days']):
            flag(f, 'alta', 'ritmo', f"Hace {round(m['days_since_last'])} días que no hay un video nuevo; "
                 f"lo habitual del canal es cada {m['median_gap_days']:g} días.",
                 'Retomá el ritmo habitual: la audiencia y las recomendaciones responden a la constancia.')
        spread = st.pstdev(gaps) / st.mean(gaps) if len(gaps) >= 5 and st.mean(gaps) else None
        if spread is not None:
            m['gap_variability'] = round(spread, 2)
            if spread > 1.2:
                flag(f, 'baja', 'ritmo', 'Publicación irregular: hay rachas y huecos largos.',
                     'Un calendario fijo (mismo día cada semana o cada dos) ayuda a que el público vuelva.')

    # ---- tendencia: últimos 10 maduros frente a los 10 anteriores
    chron = sorted([v for v in mature if v.get('perf') is not None and v.get('age_days') is not None],
                   key=lambda v: v['age_days'])
    if len(chron) >= 12:
        k = min(10, len(chron) // 2)
        recent, older = chron[:k], chron[k:2 * k]
        r, o = median([v['views'] for v in recent]), median([v['views'] for v in older])
        if r and o:
            m['trend'] = {'recent_median': r, 'older_median': o, 'change': round(r / o - 1, 2), 'n': k}
            if r / o < 0.7:
                flag(f, 'media', 'tendencia', f'Los últimos {k} videos rinden {round((1 - r / o) * 100)}% menos que los {k} anteriores.',
                     'Mirá qué cambió (tema, formato, duración, miniaturas) frente a los éxitos de abajo.')
            elif r / o > 1.3:
                flag(f, 'ok', 'tendencia', f'Los últimos {k} videos rinden {round((r / o - 1) * 100)}% más que los {k} anteriores.',
                     'Lo que estás haciendo ahora funciona: sostenelo.')

    # ---- éxitos y flojos
    ranked = sorted([v for v in mature if v.get('perf') is not None], key=lambda v: -v['perf'])
    m['top'] = [_ex(v) for v in ranked[:6]]
    m['bottom'] = [_ex(v) for v in ranked[-3:]] if len(ranked) >= 9 else []
    m['recent'] = [_ex(v) for v in sorted(main, key=lambda v: v.get('age_days') or 0)[:3] if v.get('recent')]
    hits = [v for v in ranked if v['perf'] >= 2]
    m['n_hits'] = len(hits)
    if hits:
        flag(f, 'ok', 'éxitos', f"{len(hits)} {'video rinde' if len(hits) == 1 else 'videos rinden'} el doble o más que la mediana del canal.",
             'Hacé variaciones de esos temas y ángulos: ya demostraron que tu audiencia los quiere.', [_ex(v) for v in hits[:3]])

    # ---- duración
    buckets = []
    for label, lo, hi in BUCKETS:
        group = [v for v in videos if v.get('duration_s') is not None and lo < v['duration_s'] <= hi and v.get('views') is not None]
        if group:
            buckets.append({'label': label, 'n': len(group), 'median_views': median([v['views'] for v in group])})
    m['durations'] = buckets
    comparable = [b for b in buckets if b['n'] >= 3]
    if len(comparable) >= 2:
        best = max(comparable, key=lambda b: b['median_views'])
        worst = min(comparable, key=lambda b: b['median_views'])
        if worst['median_views'] and best['median_views'] / worst['median_views'] >= 1.5:
            flag(f, 'media', 'duración', f"Los videos de {best['label'].lower()} rinden {round(best['median_views'] / worst['median_views'], 1)}× "
                 f"más que los de {worst['label'].lower()} (mediana de vistas).",
                 f"Priorizá {best['label'].lower()} o revisá por qué los de {worst['label'].lower()} no enganchan.")
    if longs and shorts and m['median_views_long'] and m['median_views_shorts']:
        m['shorts_vs_long'] = round(m['median_views_shorts'] / m['median_views_long'], 2)

    # ---- día de publicación
    exact = [v for v in dated if not v.get('date_approx')]
    if len(exact) >= 12:
        days = {}
        for v in exact:
            if v.get('views') is not None:
                days.setdefault(ytlib.parse_date(v['published_at']).weekday(), []).append(v['views'])
        m['weekdays'] = [{'day': WEEKDAYS[d], 'n': len(vs), 'median_views': median(vs)} for d, vs in sorted(days.items())]

    # ---- títulos y miniaturas: qué comparten los que mejor rinden (reglas de evidence.py)
    for v in main:
        p = os.path.join(tdir, f"{v['id']}.jpg")
        if thumbs.available() and os.path.exists(p):
            try:
                v['thumb'] = thumbs.metrics(p)
            except Exception:
                pass
        v['source'], v['perf_label'] = 'tu canal', 'vistas vs mediana del canal'
    items = [v for v in main if v.get('perf') is not None and not v.get('recent')]
    patterns = []
    for rid in ('caps', 'title_long', 'trigger', 'emoji', 'thumb_contrast', 'thumb_dark', 'thumb_clutter', 'thumb_corner'):
        ev = evidence.evaluate(rid, items, None)
        if ev and ev.get('ratio'):
            ev['summary'] = ev['summary'].replace('videos del mismo tema', 'videos de tu canal')
            patterns.append(ev)
    patterns.sort(key=lambda e: -abs((e['ratio'] or 1) - 1))
    m['patterns'] = patterns
    for ev in patterns[:3]:
        if ev['verdict'] == 'apoya' and ev['ratio'] >= 1.3:
            flag(f, 'media', 'título' if not ev['rule'].startswith('thumb') else 'miniatura',
                 f"En tu canal, los videos que {ev['do']} rinden {ev['ratio']}× más que los que {ev['dont']}.",
                 'Aplicalo como regla en los próximos videos.', ev['examples'][:3])
        elif ev['verdict'] == 'contradice' and ev['ratio'] <= 0.75:
            flag(f, 'info', 'título' if not ev['rule'].startswith('thumb') else 'miniatura',
                 f"En tu canal, los que {ev['dont']} rinden mejor ({round(1 / ev['ratio'], 1)}×): la regla general no aplica acá.",
                 'Mantené tu estilo en ese punto.', ev['counter'][:3])
    # miniaturas: cuartil superior frente al inferior
    with_t = [v for v in ranked if v.get('thumb')]
    if len(with_t) >= 8:
        q = max(2, len(with_t) // 4)
        top, bot = with_t[:q], with_t[-q:]
        m['thumb_profile'] = {k: {'top': round(median([v['thumb'][k] for v in top]), 3),
                                  'bottom': round(median([v['thumb'][k] for v in bot]), 3)}
                              for k in ('brightness', 'contrast_small', 'colorfulness', 'saturation', 'edge_density')}
    # frases que se repiten en los éxitos
    if len(ranked) >= 8:
        q = max(3, len(ranked) // 4)
        top_t = [v['title'] for v in ranked[:q] if v.get('title')]
        rest = ' '.join(tk.norm(v.get('title') or '') for v in ranked[q:])
        m['hit_phrases'] = [(p, n) for p, n in tk.top_phrases(top_t, limit=12) if tk.norm(p) not in rest][:8]
        m['title_len'] = {'top': median([len(v['title']) for v in ranked[:q]]), 'bottom': median([len(v['title']) for v in ranked[-q:]])}

    # ---- otros canales del mismo tema: acciones con prueba y miniaturas parecidas que funcionan
    npath = os.path.join(folder, 'niche.json')
    res_actions, m['look_alikes'], m['niche'], m['reference_channels'], m['packaging'], m['sketches'] = [], [], None, [], None, []
    if os.path.exists(npath):
        niche = ytlib.load_json(npath)
        others = channel_niche.niche_items(niche, main)
        chans = {x.get('channel_title') for x in others if x.get('channel_title')}
        m['niche'] = {'n': len(others), 'n_channels': len(chans), 'queries': niche.get('queries', []),
                      'days': others[0]['window'] if others else channel_niche.RECENT_DAYS}
        for ev in patterns:
            nev = evidence.evaluate(ev['rule'], others, None)
            if nev and nev.get('ratio'):
                ev['niche'] = {'ratio': nev['ratio'], 'verdict': nev['verdict'], 'n': nev['n_yes'] + nev['n_no'],
                               'examples': nev['examples'][:3] if nev['verdict'] == 'apoya' else nev['counter'][:3]}
        res_actions = channel_niche.actions(items, others, m)
        m['look_alikes'] = channel_niche.look_alikes([v for v in ranked[:6]], others)
        m['reference_channels'] = channel_niche.reference_channels(others)
        m['packaging'] = channel_niche.packaging(items, others)
        m['sketches'] = channel_niche.sketches(res_actions, m['packaging'], items, others)
    m['score'] = _score(m, f)
    order = {'alta': 0, 'media': 1, 'baja': 2, 'info': 3, 'ok': 4}
    recs = sorted([x for x in f if x['level'] in ('alta', 'media', 'baja')], key=lambda x: order[x['level']])
    return {'type': 'channel', 'channel': meta, 'metrics': m, 'actions': res_actions, 'recommendations': recs,
            'strengths': [x for x in f if x['level'] == 'ok'], 'observations': [x for x in f if x['level'] == 'info'],
            'generated_at': ytlib.now_utc().isoformat(timespec='seconds')}


def _score(m, flags):
    """Pulso del canal, 0-10: rúbrica simple (constancia, tendencia, éxitos), no una predicción."""
    s = 7.0
    s -= sum({'alta': 2.5, 'media': 1.0, 'baja': 0.5}.get(x['level'], 0) for x in flags)
    s += min(2.0, 0.5 * m.get('n_hits', 0))
    ch = (m.get('trend') or {}).get('change')
    if ch is not None:
        s += max(-1.5, min(1.5, ch * 2))
    return round(max(0.0, min(10.0, s)), 1)


# ---------------------------------------------------------------- informe

def fmt(n):
    if n is None:
        return 'n/d'
    if isinstance(n, float) and not n.is_integer():
        return f'{n:,.1f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    return f'{int(n):,}'.replace(',', '.')


def render(res):
    m, ch = res['metrics'], res['channel']
    L = [f"# Canal: {ch.get('title') or ''}", '',
         f"- {fmt(ch.get('subscribers'))} suscriptores · {m['n']} videos analizados" + (f" ({m['n_long']} largos, {m['n_shorts']} Shorts)" if m['n_shorts'] else ' (solo videos largos)'),
         f"- Mediana de vistas ({m['main_group']}): {fmt(m.get('median_views'))}"
         + (f" · {fmt(m.get('per_week_90d'))} videos por semana (90 días) · último hace {fmt(m.get('days_since_last'))} días"
            if m.get('days_since_last') is not None else ''), '']
    if res.get('actions'):
        nm = m.get('niche') or {}
        L.append(f"## Hacé esto primero (con prueba en tu canal y en {nm.get('n_channels', 0)} canales del mismo tema)")
        for i, a in enumerate(res['actions'], 1):
            ev = []
            if a.get('own'):
                ev.append(f"en tu canal {a['own']['ratio']}×")
            if a.get('niche'):
                ev.append(f"en otros canales del tema {a['niche']['ratio']}×")
            L.append(f"{i}. **{a['title']}.** {a['why']} ({' · '.join(ev)})")
            det = a.get('detail') or {}
            if det.get('why_long'):
                L.append(f"   - Por qué: {det['why_long']}")
            for c in det.get('compare') or []:
                if c.get('yes') is not None and c.get('no') is not None:
                    L.append(f"   - {c['label']}: los que lo hacen {c['yes']}× ({c['n_yes']}) frente a {c['no']}× ({c['n_no']})")
            L += [f"   - Cómo: {h}" for h in det.get('how') or []]
            L += [f"   - Ejemplo: {x['title']} ({x.get('channel') or 'tu canal'}, {x['perf']}×) {x['url']}" for x in a['examples'][:2]]
        L.append('')
    if m.get('sketches'):
        L.append('## Bocetos de títulos y miniaturas')
        for x in m['sketches']:
            L.append(f"- **{x['source']}** · texto de miniatura: «{x['thumb']['text']}»")
            L += [f"   - {t}" for t in x['titles']]
        L.append('')
    pk = m.get('packaging') or {}
    if pk.get('ideas'):
        L.append('## Packaging de referencia: ideas para próximos videos')
        L += [f"- {x['title']} — {x.get('channel') or ''}, {x['perf']}× · {x['url']}" for x in pk['ideas']]
        L.append('')
    if pk.get('redo'):
        L.append('## Para rehacer tus videos')
        for r in pk['redo']:
            L.append(f"- **{r['video']['title']}** ({r['video']['perf']}×) → referencias:")
            L += [f"   - {x['title']} — {x.get('channel') or ''}, {x['perf']}× · {x['url']}" for x in r['refs']]
        L.append('')
    if m.get('reference_channels'):
        L.append('## Canales de referencia')
        L += [f"- {c['title']}: {c['n']} videos del tema, mediana {c['median_perf']}×" for c in m['reference_channels']]
        L.append('')
    if res['recommendations']:
        L.append('## Señales del canal')
        for r in res['recommendations']:
            L.append(f"- **[{r['level']} · {r['area']}]** {r['msg']} → {r['action']}")
        L.append('')
    if m.get('top'):
        L.append('## Éxitos (× mediana del canal)')
        L += [f"- {x['title']} — {fmt(x['views'])} vistas, {x['perf']}× · {x['url']}" for x in m['top']]
        L.append('')
    if m.get('patterns'):
        L.append('## Qué comparten los que mejor rinden')
        L += [f"- {e['summary']}" for e in m['patterns']]
        L.append('')
    if m.get('durations'):
        L.append('## Duración')
        L += [f"- {b['label']}: {b['n']} videos, mediana {fmt(b['median_views'])} vistas" for b in m['durations']]
        L.append('')
    L.append('_Vistas acumuladas: los videos viejos tienen ventaja; los de menos de 7 días no entran en la línea base._')
    return '\n'.join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('channel', nargs='?')
    ap.add_argument('--out', default='analisis-canal')
    ap.add_argument('--limit', type=int, default=50)
    ap.add_argument('--rebuild', help='carpeta con channel.json')
    ap.add_argument('--shorts', action='store_true', help='incluir también los Shorts')
    args = ap.parse_args()
    if args.rebuild:
        res = build(args.rebuild)
        save(args.rebuild, res)
    elif args.channel:
        try:
            res = run(args.channel, args.out, args.limit, lambda s, st_, d: print(f'[{st_}] {s} {d}', file=sys.stderr),
                      include_shorts=args.shorts)
        except ytlib.FetchError as exc:
            sys.exit(f'ERROR: {exc}')
    else:
        ap.error('indicá un canal o --rebuild')
    print(render(res))


if __name__ == '__main__':
    main()
