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


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('query')
    ap.add_argument('--lang', default='es')
    ap.add_argument('--region')
    ap.add_argument('--deep', action='store_true')
    ap.add_argument('--out')
    args = ap.parse_args()
    seeds = [args.query]
    if args.deep:
        seeds += [f'{args.query} {c}' for c in string.ascii_lowercase]
        mods = MODIFIERS.get(args.lang, MODIFIERS['en'])
        seeds += [f'{m} {args.query}' for m in mods] + [f'{args.query} {m}' for m in mods]
    counter, first_rank = collections.Counter(), {}
    for seed in seeds:
        try:
            sugg = ytlib.suggestions(seed, args.lang, args.region)
        except ytlib.FetchError as exc:
            sys.exit(f'ERROR: {exc}')
        for i, s in enumerate(sugg):
            counter[s] += 1
            first_rank[s] = min(first_rank.get(s, 99), i)
        time.sleep(0.15)
    rows = sorted(counter, key=lambda s: (-counter[s], first_rank[s]))
    if args.out:
        os.makedirs(args.out, exist_ok=True)
        ytlib.save_json(os.path.join(args.out, 'keywords.json'),
                        {'seed': args.query, 'lang': args.lang, 'region': args.region,
                         'suggestions': [{'text': s, 'hits': counter[s], 'best_rank': first_rank[s]} for s in rows]})
    for s in rows:
        print(f'{counter[s]:>3}  {s}')


if __name__ == '__main__':
    main()
