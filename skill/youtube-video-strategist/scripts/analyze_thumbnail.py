#!/usr/bin/env python3
"""Métricas técnicas de una miniatura y vistas previas al tamaño en que se ve.

Uso:
  python3 analyze_thumbnail.py miniatura.jpg --out carpeta [--compare carpeta_con_miniaturas]

Requiere Pillow (pip install pillow). Mide: resolución, brillo, contraste,
saturación, colorido, colores dominantes, densidad de bordes (desorden visual),
distribución de la energía visual en una grilla 3x3, ocupación de la esquina donde
YouTube superpone la duración y legibilidad en escala de grises. Genera:
  thumb_mobile.png (≈ tamaño en feed móvil), thumb_small.png (sugeridos), thumb_gray.png
y, con --compare, comparison_grid.png para ver la miniatura entre competidores.

Estas cifras describen la imagen; no miden el texto, las caras ni la emoción. Mirá
siempre la miniatura y las vistas previas antes de opinar sobre su diseño.
"""
import argparse
import json
import math
import os
import sys

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageStat
except ImportError:  # el análisis principal sigue sin miniatura
    Image = None

MOBILE = (246, 138)   # ancho aproximado en un feed móvil a 1x
SMALL = (168, 94)     # sugeridos en escritorio
TILE = (320, 180)


def available():
    return Image is not None


def _px(img):
    get = getattr(img, 'get_flattened_data', None)
    return list(get() if get else img.getdata())


def _colorfulness(img):
    """Métrica de Hasler y Süsstrunk (2003). ~0 gris, >80 muy colorida."""
    px = _px(img.convert('RGB').resize((160, 90)))
    rg = [r - g for r, g, b in px]
    yb = [0.5 * (r + g) - b for r, g, b in px]

    def ms(v):
        m = sum(v) / len(v)
        return m, math.sqrt(sum((x - m) ** 2 for x in v) / len(v))
    (mrg, srg), (myb, syb) = ms(rg), ms(yb)
    return math.sqrt(srg ** 2 + syb ** 2) + 0.3 * math.sqrt(mrg ** 2 + myb ** 2)


def _dominant(img, k=5):
    small = img.convert('RGB').resize((120, 68))
    q = small.quantize(colors=k, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()[:k * 3]
    counts = sorted(q.getcolors(), reverse=True)
    total = sum(c for c, _ in counts)
    out = []
    for c, idx in counts:
        r, g, b = pal[idx * 3: idx * 3 + 3]
        out.append({'hex': f'#{r:02x}{g:02x}{b:02x}', 'share': round(c / total, 3)})
    return out


def _edge_density(gray):
    edges = gray.resize((320, 180)).filter(ImageFilter.FIND_EDGES)
    px = _px(edges)
    return sum(1 for p in px if p > 40) / len(px)


def _grid_energy(gray):
    """Proporción de bordes por celda 3x3: dónde está la información visual."""
    edges = gray.resize((300, 168)).filter(ImageFilter.FIND_EDGES)
    w, h = edges.size
    cells = []
    for row in range(3):
        line = []
        for col in range(3):
            box = edges.crop((col * w // 3, row * h // 3, (col + 1) * w // 3, (row + 1) * h // 3))
            line.append(ImageStat.Stat(box).mean[0])
        cells.append(line)
    total = sum(sum(r) for r in cells) or 1
    return [[round(c / total, 3) for c in r] for r in cells]


def metrics(path):
    img = Image.open(path)
    img.load()
    rgb = img.convert('RGB')
    gray = rgb.convert('L')
    hsv = rgb.convert('HSV')
    w, h = img.size
    lum = ImageStat.Stat(gray)
    sat = ImageStat.Stat(hsv.split()[1]).mean[0] / 255
    # esquina inferior derecha: allí YouTube dibuja la duración (≈ 15% x 15%)
    corner = gray.crop((int(w * 0.82), int(h * 0.82), w, h)).filter(ImageFilter.FIND_EDGES)
    corner_busy = sum(1 for p in _px(corner) if p > 40) / max(1, corner.size[0] * corner.size[1])
    # contraste a tamaño móvil: se pierde detalle fino
    tiny = gray.resize(SMALL)
    return {
        'width': w, 'height': h, 'aspect': round(w / h, 3),
        'brightness': round(lum.mean[0], 1),          # 0-255
        'contrast': round(lum.stddev[0], 1),          # desviación de luminancia
        'contrast_small': round(ImageStat.Stat(tiny).stddev[0], 1),
        'saturation': round(sat, 3),                  # 0-1
        'colorfulness': round(_colorfulness(rgb), 1),
        'edge_density': round(_edge_density(gray), 3),
        'grid_energy': _grid_energy(gray),
        'corner_busy': round(corner_busy, 3),
        'dominant_colors': _dominant(rgb),
    }


def previews(path, out):
    img = Image.open(path).convert('RGB')
    files = {}
    for name, size in (('thumb_mobile.png', MOBILE), ('thumb_small.png', SMALL)):
        p = os.path.join(out, name)
        img.resize(size, Image.LANCZOS).save(p)
        files[name] = p
    p = os.path.join(out, 'thumb_gray.png')
    img.convert('L').resize(TILE, Image.LANCZOS).save(p)
    files['thumb_gray.png'] = p
    return files


def grid(target, others, out, labels=None, cols=4):
    """Mosaico estilo resultados: la miniatura analizada con borde rojo entre las demás."""
    paths = [target] + others
    rows = math.ceil(len(paths) / cols)
    pad = 8
    sheet = Image.new('RGB', (cols * (TILE[0] + pad) + pad, rows * (TILE[1] + 22 + pad) + pad), (15, 15, 15))
    draw = ImageDraw.Draw(sheet)
    for i, p in enumerate(paths):
        try:
            im = Image.open(p).convert('RGB').resize(TILE, Image.LANCZOS)
        except Exception:
            continue
        x = pad + (i % cols) * (TILE[0] + pad)
        y = pad + (i // cols) * (TILE[1] + 22 + pad)
        sheet.paste(im, (x, y))
        if i == 0:
            draw.rectangle((x - 3, y - 3, x + TILE[0] + 2, y + TILE[1] + 2), outline=(255, 40, 40), width=3)
        label = (labels[i] if labels and i < len(labels) else ('ANALIZADO' if i == 0 else f'#{i}'))[:48]
        draw.text((x, y + TILE[1] + 4), label, fill=(230, 230, 230))
    p = os.path.join(out, 'comparison_grid.png')
    sheet.save(p)
    return p


def flags(m, peers=None):
    """Señales para revisar. peers: lista de métricas de miniaturas competidoras."""
    out = []

    def add(level, msg, action):
        out.append({'level': level, 'area': 'miniatura', 'msg': msg, 'action': action})
    if m['width'] < 1280:
        add('media', f"Resolución {m['width']}x{m['height']}: por debajo de 1280x720.",
            'Subí la miniatura en 1280x720 o más (YouTube recomienda 3840x2160, 16:9). '
            'En pruebas A/B, una variante bajo 720p reduce todas a 480p.')
    if abs(m['aspect'] - 16 / 9) > 0.03:
        add('media', f"Proporción {m['aspect']} distinta de 16:9.", 'Usá 16:9 para evitar bandas o recortes.')
    if m['contrast_small'] < 45:
        add('alta', f"Contraste bajo a tamaño pequeño (desv. luminancia {m['contrast_small']}).",
            'Separá figura y fondo: fondo más oscuro o más claro que el sujeto, borde/halo, menos tonos medios.')
    if m['brightness'] < 55:
        add('media', f"Imagen muy oscura (brillo medio {m['brightness']}/255).",
            'Subí la exposición del sujeto principal; en el feed oscuro se pierde.')
    elif m['brightness'] > 205:
        add('media', f"Imagen muy clara (brillo medio {m['brightness']}/255).",
            'Revisá que no se funda con el fondo blanco de YouTube en modo claro.')
    if m['edge_density'] > 0.22:
        add('media', f"Mucho detalle o desorden visual (densidad de bordes {m['edge_density']}).",
            'Reducí elementos: un sujeto, un contraste, como máximo 3-4 palabras grandes.')
    if m['corner_busy'] > 0.18:
        add('baja', 'Hay información en la esquina inferior derecha, donde YouTube muestra la duración.',
            'Mové texto o el elemento clave fuera de esa esquina.')
    if peers:
        def med(k):
            vals = sorted(p[k] for p in peers if p.get(k) is not None)
            return vals[len(vals) // 2] if vals else None
        sb, sc, ss = med('brightness'), med('colorfulness'), med('saturation')
        if sb is not None:
            diff = abs(m['brightness'] - sb) / 255 + abs(m['saturation'] - ss) + abs(m['colorfulness'] - sc) / 150
            m['distinctiveness_vs_peers'] = round(diff, 3)
            if diff < 0.15:
                add('media', 'Brillo, saturación y colorido muy parecidos a los de las miniaturas competidoras.',
                    'Probá una paleta o valor (claro/oscuro) que contraste con lo que domina en esa búsqueda.')
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('image')
    ap.add_argument('--out', default='.')
    ap.add_argument('--compare', help='carpeta con miniaturas de competidores (.jpg/.png)')
    args = ap.parse_args()
    if not available():
        sys.exit('ERROR: falta Pillow (pip install pillow). Inspeccioná la imagen visualmente.')
    os.makedirs(args.out, exist_ok=True)
    m = metrics(args.image)
    result = {'metrics': m, 'previews': previews(args.image, args.out)}
    peers = []
    if args.compare:
        files = sorted(os.path.join(args.compare, f) for f in os.listdir(args.compare)
                       if f.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')))
        peers = [metrics(f) for f in files]
        result['grid'] = grid(args.image, files, args.out)
    result['flags'] = flags(m, peers)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
