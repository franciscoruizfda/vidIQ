#!/usr/bin/env python3
"""Compara 2 o 3 variantes de título y miniatura (como las de «Probar y comparar» de YouTube).

Uso:
  python3 compare_variants.py analisis/ID --title "Variante A" --title "Variante B" \\
      [--thumb a.jpg --thumb b.jpg] [--keyword "frase"]

Cada --title/--thumb se empareja por orden (A, B, C). Un título vacío ("") o una miniatura
que falta usan los del video analizado. Necesita la carpeta de un análisis previo (video.json
y, para comparar en contexto, competitors.json y competitor_thumbs/).

Guarda variantes/variants.json y una copia de cada miniatura en variantes/A.jpg, B.jpg…

Las variantes de una prueba A/B de YouTube no son públicas: cada espectador ve una sola y
la API no las expone. Por eso se cargan a mano. El resultado es una rúbrica y un contraste con
lo que funciona en la muestra, no una predicción: el veredicto real lo da la prueba (YouTube
elige por proporción de tiempo de reproducción).
"""
import argparse
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analyze_thumbnail as thumbs  # noqa: E402
import analyze_video as av  # noqa: E402
import evidence  # noqa: E402
import textkit as tk  # noqa: E402
import ytlib  # noqa: E402

LABELS = 'ABC'


def _load(folder, name):
    p = os.path.join(folder, name)
    return ytlib.load_json(p) if os.path.exists(p) else None


def save_image(data, path):
    """Guarda una imagen subida como JPEG limpio (sin metadatos). Devuelve False si no es una imagen."""
    if thumbs.available():
        from PIL import Image
        try:
            img = Image.open(io.BytesIO(data))
            img.load()
        except Exception:
            return False
        img.convert('RGB').save(path, 'JPEG', quality=92)
        return True
    if data[:3] == b'\xff\xd8\xff':
        with open(path, 'wb') as fh:
            fh.write(data)
        return True
    return False


def _peer_thumbs(folder, comp):
    """Métricas de las miniaturas competidoras ya descargadas: {id: métricas}."""
    cdir = os.path.join(folder, 'competitor_thumbs')
    out = {}
    if not (thumbs.available() and os.path.isdir(cdir)):
        return out
    for name in sorted(os.listdir(cdir)):
        if name.endswith('.jpg') and '_' in name:
            try:
                out[name[3:-4]] = thumbs.metrics(os.path.join(cdir, name))
            except Exception:
                pass
    return out


def _feed(folder, comp, n=11):
    """Competidores para simular el feed: los que tienen miniatura descargada."""
    cdir = os.path.join(folder, 'competitor_thumbs')
    files = {f[3:-4]: f for f in os.listdir(cdir)} if os.path.isdir(cdir) else {}
    out = []
    for v in (comp or {}).get('videos', []):
        if v.get('id') in files:
            age = av.age_days(v)
            out.append({'id': v['id'], 'title': v.get('title'), 'channel': v.get('channel_title'),
                        'views': v.get('views'), 'age_days': round(age) if age else None,
                        'duration': ytlib.hms(v.get('duration_s')), 'thumb': files[v['id']]})
        if len(out) >= n:
            break
    return out


def _similarity(a, b):
    x, y = set(tk.content_words(a)), set(tk.content_words(b))
    return len(x & y) / len(x | y) if x and y else 0.0


def compare(folder, variants, keyword=None):
    """variants: lista de dicts {title?: str, thumb_path?: str}. Devuelve el resultado y lo guarda."""
    if not 2 <= len(variants) <= 3:
        raise ValueError('Se comparan 2 o 3 variantes.')
    v = ytlib.load_json(os.path.join(folder, 'video.json'))
    comp, channel = _load(folder, 'competitors.json'), _load(folder, 'channel.json')
    prev = _load(folder, 'analysis.json') or {}
    kw = keyword or prev.get('keyword')
    if not kw:
        kw, _ = av.infer_keyword(v, None, comp)
    out_dir = os.path.join(folder, 'variantes')
    os.makedirs(out_dir, exist_ok=True)
    peer_map = _peer_thumbs(folder, comp)
    peer_list = list(peer_map.values())
    peers, metric = evidence.prepare(v, channel, comp, peer_map)
    pats = [p for p in (evidence.patterns(peers, metric, kw) if peers else []) if p['lift'] >= 1.2]
    trait_fns = evidence.traits(kw)
    base_thumb = os.path.join(folder, 'thumbnail.jpg')

    res = {'keyword': kw, 'video_title': v.get('title'), 'metric': evidence.METRIC_LABEL[metric] if peers else None,
           'n_peers': len(peers), 'variants': [], 'feed': _feed(folder, comp),
           'generated_at': ytlib.now_utc().isoformat(timespec='seconds')}
    for i, var in enumerate(variants):
        label = LABELS[i]
        title = (var.get('title') or '').strip() or v.get('title') or ''
        src = var.get('thumb_path') or (base_thumb if os.path.exists(base_thumb) else None)
        thumb_file = None
        if src and os.path.exists(src):
            thumb_file = f'{label}.jpg'
            dst = os.path.join(out_dir, thumb_file)
            if os.path.abspath(src) != os.path.abspath(dst):
                with open(src, 'rb') as fh:
                    if not save_image(fh.read(), dst):
                        thumb_file = None
        t = av.analyze_title(dict(v, title=title), kw, comp)
        item = {'label': label, 'title': title, 'title_is_original': title == v.get('title'),
                'thumb': thumb_file, 'thumb_is_original': not var.get('thumb_path'),
                'title_metrics': {k: t['metrics'].get(k) for k in
                                  ('chars', 'words', 'caps_ratio', 'has_number', 'question', 'emoji', 'curiosity',
                                   'emotion', 'clickbait_risk', 'keyword_in_title', 'keyword_char_pos',
                                   'visible_mobile_aprox', 'max_similarity_to_competitor')},
                'title_flags': t['flags'], 'title_score': av.score(t['flags'])}
        tm = None
        if thumb_file and thumbs.available():
            tm = thumbs.metrics(os.path.join(out_dir, thumb_file))
            fl = thumbs.flags(tm, peer_list)
            item.update(thumb_metrics={k: tm.get(k) for k in ('width', 'height', 'brightness', 'contrast_small',
                                                                'saturation', 'colorfulness', 'edge_density',
                                                                'corner_busy', 'distinctiveness_vs_peers')},
                        thumb_flags=fl, thumb_score=av.score(fl))
        # ¿hace lo que hacen los que mejor rinden en la muestra?
        probe = {'title': title, 'thumb': tm}
        fit = []
        for p in pats:
            try:
                ok = trait_fns[p['trait']][1](probe)
            except Exception:
                ok = None
            if ok is not None:
                fit.append({'trait': p['trait'], 'label': p['label'], 'lift': p['lift'], 'follows': bool(ok),
                            'example': p['examples'][0] if p.get('examples') else None})
        item['fit'] = fit
        scores = [s for s in (item['title_score'], item.get('thumb_score')) if s is not None]
        bonus = 0.3 * sum(1 if f['follows'] else -1 for f in fit)
        item['total'] = round(sum(scores) / len(scores) + max(-1.5, min(1.5, bonus)), 2)
        res['variants'].append(item)

    V = res['variants']
    # ¿las variantes se diferencian lo suficiente como para que la prueba enseñe algo?
    notes = []
    for a in range(len(V)):
        for b in range(a + 1, len(V)):
            same_title = _similarity(V[a]['title'], V[b]['title']) >= 0.8
            ta, tb = V[a].get('thumb_metrics'), V[b].get('thumb_metrics')
            same_thumb = (V[a]['thumb_is_original'] and V[b]['thumb_is_original']) or (
                ta and tb and abs(ta['brightness'] - tb['brightness']) < 8 and abs(ta['saturation'] - tb['saturation']) < 0.04
                and abs(ta['edge_density'] - tb['edge_density']) < 0.02)
            if same_title and same_thumb:
                notes.append(f"{V[a]['label']} y {V[b]['label']} son casi iguales: la prueba no va a enseñar mucho. "
                             'Probá ideas distintas (otro ángulo, otra promesa, otra imagen), no retoques.')
    ranked = sorted(V, key=lambda x: -x['total'])
    best, second = ranked[0], ranked[1]
    gap = round(best['total'] - second['total'], 2)
    if gap < 0.5:
        verdict = (f"Sin diferencia clara en las señales ({best['label']} {best['total']} frente a "
                   f"{second['label']} {second['total']}). Es justo el caso para dejar que la prueba decida.")
    else:
        verdict = (f"La variante {best['label']} tiene mejores señales ({best['total']} frente a "
                   f"{second['label']} {second['total']}).")
    reasons = []
    for f in best['fit']:
        other = next((g for g in second['fit'] if g['trait'] == f['trait']), None)
        if f['follows'] and other and not other['follows']:
            reasons.append(f"{best['label']} sigue un patrón de los que mejor rinden en la muestra y {second['label']} no: "
                           f"{f['label']} ({f['lift']}× más {res['metric']}).")
    weak = {x['msg'] for x in best['title_flags'] + best.get('thumb_flags', []) if x['level'] in ('alta', 'media')}
    for x in second['title_flags'] + second.get('thumb_flags', []):
        if x['level'] in ('alta', 'media') and x['msg'] not in weak:
            reasons.append(f"{second['label']}: {x['msg']}")
    watch = [f"Ojo con {best['label']}: {x['msg']}" for x in best['title_flags'] + best.get('thumb_flags', [])
             if x['level'] in ('alta', 'media')]
    res.update(best=best['label'], gap=gap, verdict=verdict, reasons=reasons[:6] + watch[:3], notes=notes)
    ytlib.save_json(os.path.join(out_dir, 'variants.json'), res)
    return res


def render(res):
    L = [f"# Variantes para «{res['video_title']}»", '', res['verdict'], '']
    for r in res['reasons']:
        L.append(f'- {r}')
    for n in res['notes']:
        L.append(f'- ⚠ {n}')
    L.append('')
    for x in res['variants']:
        L.append(f"## {x['label']}: {x['title']}")
        L.append(f"Título {x['title_score']}/10 · miniatura {x.get('thumb_score', 'n/d')}/10 · total {x['total']}")
        for f in x['title_flags'] + x.get('thumb_flags', []):
            L.append(f"- [{f['level']}] {f['msg']}")
        for f in x['fit']:
            L.append(f"- {'✓' if f['follows'] else '✗'} {f['label']} ({f['lift']}× en la muestra)")
        L.append('')
    L.append('Rúbrica y contraste con la muestra, no una predicción: el veredicto lo da la prueba de YouTube.')
    return '\n'.join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('folder')
    ap.add_argument('--title', action='append', default=[])
    ap.add_argument('--thumb', action='append', default=[])
    ap.add_argument('--keyword')
    ap.add_argument('--json', action='store_true', help='imprimir el JSON en lugar del resumen')
    args = ap.parse_args()
    n = max(len(args.title), len(args.thumb))
    variants = [{'title': args.title[i] if i < len(args.title) else '',
                 'thumb_path': args.thumb[i] if i < len(args.thumb) else None} for i in range(n)]
    try:
        res = compare(args.folder, variants, args.keyword)
    except (ValueError, FileNotFoundError) as exc:
        sys.exit(f'ERROR: {exc}')
    print(json.dumps(res, ensure_ascii=False, indent=2) if args.json else render(res))


if __name__ == '__main__':
    main()
