#!/usr/bin/env python3
"""Ideas de palabras clave desde el autocompletado público de YouTube.

Uso:
  python3 keyword_suggestions.py "palabra clave" [--lang es] [--region AR] [--deep] [--out carpeta]

--deep expande con letras (a-z) y modificadores de intención ("cómo", "mejor", "vs"...).
El autocompletado refleja búsquedas frecuentes, pero no da volumen: el orden y la
repetición entre expansiones son solo señales relativas. El endpoint no es una API
documentada y puede dejar de responder.
"""
import argparse
import collections
import os
import string
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ytlib  # noqa: E402

MODIFIERS = {
    'es': ['cómo', 'qué es', 'por qué', 'mejor', 'mejores', 'vs', 'para principiantes', 'tutorial',
           'errores', 'trucos', 'guía', 'gratis', '2026', 'sin', 'con', 'paso a paso'],
    'en': ['how to', 'what is', 'why', 'best', 'vs', 'for beginners', 'tutorial', 'mistakes', 'tips',
           'guide', 'free', '2026', 'without', 'with', 'step by step'],
}


def expand(query, lang='es', region=None, deep=False, pause=0.15):
    """Devuelve [{'text', 'hits', 'best_rank'}] ordenado por repetición entre expansiones."""
    seeds = [query]
    if deep:
        seeds += [f'{query} {c}' for c in string.ascii_lowercase]
        mods = MODIFIERS.get(lang, MODIFIERS['en'])
        seeds += [f'{m} {query}' for m in mods] + [f'{query} {m}' for m in mods]
    counter, first_rank = collections.Counter(), {}
    for seed in seeds:
        for i, sug in enumerate(ytlib.suggestions(seed, lang, region)):
            counter[sug] += 1
            first_rank[sug] = min(first_rank.get(sug, 99), i)
        time.sleep(pause)
    rows = sorted(counter, key=lambda x: (-counter[x], first_rank[x]))
    return [{'text': x, 'hits': counter[x], 'best_rank': first_rank[x]} for x in rows]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('query')
    ap.add_argument('--lang', default='es')
    ap.add_argument('--region')
    ap.add_argument('--deep', action='store_true')
    ap.add_argument('--out')
    args = ap.parse_args()
    try:
        rows = expand(args.query, args.lang, args.region, args.deep)
    except ytlib.FetchError as exc:
        sys.exit(f'ERROR: {exc}')
    if args.out:
        os.makedirs(args.out, exist_ok=True)
        ytlib.save_json(os.path.join(args.out, 'keywords.json'),
                        {'seed': args.query, 'lang': args.lang, 'region': args.region, 'suggestions': rows})
    for r in rows:
        print(f"{r['hits']:>3}  {r['text']}")


if __name__ == '__main__':
    main()
