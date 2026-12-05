"""Pruebas sin red: datos simulados de un video, canal, competencia y transcripción.

Ejecutar desde la carpeta de la skill:  python3 -m unittest discover -s tests -v
"""
import datetime as dt
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
import analyze_video  # noqa: E402
import manual_input  # noqa: E402
import fetch_channel  # noqa: E402
import ytlib  # noqa: E402
import compare_variants  # noqa: E402
import analyze_channel  # noqa: E402

NOW = dt.datetime.now(dt.timezone.utc)


def iso(days):
    return (NOW - dt.timedelta(days=days)).isoformat()


VTT = """WEBVTT

00:00:00.000 --> 00:00:04.000
hola a todos bienvenidos de nuevo al canal

00:00:04.000 --> 00:00:09.000
antes de empezar suscríbete y activa la campanita

00:00:09.000 --> 00:00:20.000
hoy te voy a mostrar cómo hacer pan casero sin amasar en casa

00:00:20.000 --> 00:00:40.000
pero el problema es que casi todos cometen el mismo error con la harina, más adelante te lo cuento

00:00:40.000 --> 00:02:00.000
primero mezclamos harina agua sal y levadura en un bol grande y dejamos reposar

00:02:00.000 --> 00:04:00.000
después de doce horas la masa tiene burbujas y está lista para formar el pan

00:04:00.000 --> 00:05:30.000
en resumen eso es todo, pero ahora vamos a hornear en olla de hierro

00:05:30.000 --> 00:07:50.000
horneamos cuarenta minutos y el pan casero sale crujiente

00:07:50.000 --> 00:08:00.000
gracias por ver, mirá este otro video sobre masa madre
"""


def video(**kw):
    base = ytlib.blank('abcdefghijk')
    base.update(title='Cómo hacer PAN CASERO sin amasar (receta fácil)', description=(
        'Receta de pan casero sin amasar, fácil y crujiente.\n\n0:00 Intro\n0:40 Mezcla\n2:00 Reposo\n5:30 Horneado\n'
        '#pan #recetas https://amzn.to/x'), tags=['pan casero', 'pan sin amasar', 'receta pan'],
        channel_id='UCxxxxxxxxxxxxxxxxxxxxxx', channel_title='Cocina Test', channel_subscribers=20000,
        published_at=iso(30), duration_s=480, views=30000, likes=1200, comments=90, source='test')
    base['chapters'] = ytlib.chapters_from_description(base['description'], 480)
    base.update(kw)
    return base


class SkillTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir)

    def write(self, name, data):
        ytlib.save_json(os.path.join(self.dir, name), data)

    def test_ids(self):
        for u in ('https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=1', 'https://youtu.be/dQw4w9WgXcQ',
                  'youtube.com/shorts/dQw4w9WgXcQ', 'dQw4w9WgXcQ', 'https://m.youtube.com/live/dQw4w9WgXcQ?si=a'):
            self.assertEqual(ytlib.video_id(u), 'dQw4w9WgXcQ')
        with self.assertRaises(ytlib.FetchError):
            ytlib.video_id('https://example.com/x')
        self.assertEqual(ytlib.channel_ref('https://www.youtube.com/@canal/videos'), ('handle', '@canal'))
        self.assertEqual(ytlib.iso_duration('PT1H2M3S'), 3723)

    def test_transcript_formats(self):
        segs = ytlib.parse_transcript(VTT)
        self.assertEqual(segs[0]['start'], 0)
        self.assertEqual(len(segs), 9)
        rolling = 'WEBVTT\n\n00:00:00.000 --> 00:00:02.000\nhola\n\n00:00:02.000 --> 00:00:04.000\nhola\nque tal\n'
        self.assertEqual([s['text'] for s in ytlib.parse_transcript(rolling)], ['hola', 'que tal'])
        srt = '1\n00:00:01,000 --> 00:00:02,500\nuno\n\n2\n00:00:03,000 --> 00:00:04,000\ndos\n'
        self.assertEqual(ytlib.parse_transcript(srt)[1]['start'], 3.0)
        j3 = json.dumps({'events': [{'tStartMs': 1500, 'dDurationMs': 1000, 'segs': [{'utf8': 'hola'}]}]})
        self.assertEqual(ytlib.parse_transcript(j3)[0]['start'], 1.5)
        txt = ytlib.parse_transcript('0:00 hola\n1:05 chau')
        self.assertEqual(txt[1]['start'], 65)

    def test_chapters(self):
        ch = analyze_video.chapter_check(ytlib.chapters_from_description('0:05 a\n0:10 b', 60), 60)
        self.assertIn('el primero no empieza en 0:00', ch['problems'])
        self.assertIn('menos de 3 marcas', ch['problems'])
        self.assertIn('algún capítulo dura menos de 10 s', ch['problems'])

    def test_full_report(self):
        self.write('video.json', video())
        self.write('transcript.json', {'meta': {'kind': 'test'}, 'segments': ytlib.parse_transcript(VTT)})
        vids = [dict(ytlib.blank(f'chan{i:07d}'), title=f'Receta {i} de pan casero', views=v, likes=v // 30,
                     comments=v // 400, published_at=iso(40 + i * 10), duration_s=600)
                for i, v in enumerate([5000, 8000, 10000, 12000, 9000, 7000, 15000, 60000])]
        self.write('channel.json', {'channel': {'title': 'Cocina Test'}, 'videos': vids})
        comp = [dict(ytlib.blank(f'comp{i:07d}'), title=t, views=v, published_at=iso(d), duration_s=700,
                     channel_subscribers=s, rank=i + 1, channel_title=f'c{i}')
                for i, (t, v, d, s) in enumerate([('Pan casero sin amasar fácil', 900000, 900, 2000000),
                                                  ('Pan sin amasar en olla de hierro', 300000, 1200, 50000),
                                                  ('El mejor pan casero sin amasar', 120000, 2000, 300000),
                                                  ('Pan casero fácil para principiantes', 80000, 1500, 10000)])]
        self.write('competitors.json', {'query': 'pan casero sin amasar', 'videos': comp})
        res = analyze_video.build(self.dir)
        self.assertIn('pan casero', res['keyword'])
        S = res['sections']
        hook = S['transcripcion']['metrics']['hook']
        self.assertIn('hola a todos', hook['intro_fluff_30s'])
        areas = {(r['area'], r['level']) for r in res['recommendations']}
        self.assertIn(('gancho', 'alta'), areas)  # relleno inicial
        msgs = ' '.join(r['msg'] for r in res['recommendations'])
        self.assertIn('Señales de cierre', msgs)  # «en resumen» a mitad del video
        self.assertIn('Pedido de suscripción', msgs)
        self.assertEqual(S['canal']['metrics']['median_views'], 9500.0)
        self.assertAlmostEqual(S['engagement']['metrics']['likes_per_100_views'], 4.0)
        self.assertTrue(S['competencia']['metrics']['small_channel_breakouts'])
        md = analyze_video.render(res)
        self.assertIn('## Recomendaciones priorizadas', md)
        self.assertIn('pan casero', md)
        # sin transcripción, canal ni competencia, igual produce un informe
        for n in ('transcript.json', 'channel.json', 'competitors.json'):
            os.remove(os.path.join(self.dir, n))
        res2 = analyze_video.build(self.dir, keyword='pan casero')
        self.assertIsNone(res2['scorecard']['gancho'])
        self.assertIn('Sin transcripción', analyze_video.render(res2))

    def test_empty_description_and_caps(self):
        self.write('video.json', video(title='ESTO ES INCREÍBLE NO VAS A CREER LO QUE PASÓ', description='', tags=[], chapters=[]))
        res = analyze_video.build(self.dir)
        msgs = ' '.join(r['msg'] for r in res['recommendations'])
        self.assertIn('Descripción vacía', msgs)
        self.assertIn('MAYÚSCULAS', msgs)
        self.assertIn('clickbait', msgs)

    def test_pasted_transcript_and_manual_values(self):
        pasted = ('Transcripción\nBuscar en transcripción\n0:00\n0 segundos\nEste pan no se amasa.\n'
                  '1:02\n1 minuto y 2 segundos\n[música]\n1:09\n1 minuto y 9 segundos\nSuelen calcular\nque sí')
        segs = ytlib.parse_transcript(pasted)
        self.assertEqual([(s['start'], s['text']) for s in segs], [(0, 'Este pan no se amasa.'), (69, 'Suelen calcular que sí')])
        self.assertEqual(manual_input.human_number('371,315 vistas'), 371315)
        self.assertEqual(manual_input.human_number('1,4 M de vistas'), 1400000)
        self.assertEqual(manual_input.human_number('134 mil suscriptores'), 134000)
        self.assertEqual(manual_input.human_number('96.370'), 96370)
        age = ytlib.parse_date(manual_input.human_age('hace 3 años'))
        self.assertAlmostEqual((NOW - age).days, 1095, delta=3)
        self.assertEqual(manual_input.duration('1:02:03'), 3723)

    def test_backend_normalization(self):
        api = {'id': 'abcdefghijk', 'snippet': {'title': 'T', 'description': 'd', 'tags': ['x'], 'channelId': 'UC1',
               'channelTitle': 'C', 'publishedAt': '2026-01-01T00:00:00Z', 'categoryId': '27',
               'thumbnails': {'high': {'url': 'h'}, 'maxres': {'url': 'm'}}},
               'statistics': {'viewCount': '10', 'likeCount': '2', 'commentCount': '1'},
               'contentDetails': {'duration': 'PT10M5S', 'caption': 'true'}}
        v = ytlib.from_api(api)
        self.assertEqual((v['views'], v['duration_s'], v['category'], v['thumbnail_url']), (10, 605, 'Educación', 'm'))
        info = {'id': 'abcdefghijk', 'title': 'T', 'description': 'd', 'timestamp': 1767225600, 'duration': 60,
                'view_count': 5, 'channel_follower_count': 100, 'uploader_id': '@c',
                'chapters': [{'start_time': 0, 'end_time': 30, 'title': 'a'}],
                'automatic_captions': {'es-orig': [{'ext': 'json3', 'url': 'u'}]}, 'subtitles': {}}
        y = ytlib.from_ytdlp(info)
        self.assertEqual((y['channel_handle'], y['chapters'][0]['title']), ('@c', 'a'))
        self.assertEqual(ytlib.pick_track(y['_caption_tracks'], ['es']), ('auto', 'es-orig', 'u', 'json3'))

    def test_canal_lab_export(self):
        data = {'channel': {'id': 'UC1', 'title': 'X', 'statistics': {'subscriberCount': '1000'}},
                'videos': [{'id': f'v{i:010d}', 'channel_id': 'UC1', 'title': f'T{i}', 'published': iso(200 - i * 20),
                            'duration': 600, 'statistics': {'viewCount': str(1000 * (i + 1))},
                            'analytics': {'status': 'ok', 'period': {}, 'metrics': {'averageViewPercentage': 50 - (i == 0) * 30}}}
                           for i in range(6)]}
        meta, vids = fetch_channel.from_export(data)
        self.assertEqual(meta['subscribers'], 1000)
        self.write('channel.json', {'channel': meta, 'videos': vids})
        self.write('video.json', dict(vids[0], description='x'))
        res = analyze_video.build(self.dir)
        self.assertEqual(res['sections']['canal']['metrics']['owner_analytics']['avp_vs_median'], 0.4)
        self.assertTrue(any('Porcentaje medio visto' in r['msg'] for r in res['recommendations']))

    @unittest.skipUnless(__import__('analyze_thumbnail').available(), 'Pillow no instalado')
    def test_thumbnail(self):
        from PIL import Image, ImageDraw
        import analyze_thumbnail as th
        p = os.path.join(self.dir, 'thumbnail.jpg')
        img = Image.new('RGB', (1280, 720), (128, 128, 128))
        ImageDraw.Draw(img).rectangle((400, 200, 880, 520), fill=(250, 220, 0))
        img.save(p)
        m = th.metrics(p)
        self.assertEqual((m['width'], m['height']), (1280, 720))
        self.assertGreater(m['grid_energy'][1][1] + m['grid_energy'][0][1], 0)
        files = th.previews(p, self.dir)
        self.assertTrue(os.path.exists(files['thumb_mobile.png']))
        low = os.path.join(self.dir, 'low.jpg')
        Image.new('RGB', (640, 360), (120, 120, 120)).save(low)
        fl = th.flags(th.metrics(low))
        self.assertTrue(any('Contraste bajo' in f['msg'] for f in fl))
        self.assertTrue(any('Resolución' in f['msg'] for f in fl))
        grid = th.grid(p, [low, low], self.dir)
        self.assertTrue(os.path.exists(grid))

    def test_compare_variants(self):
        self.write('video.json', video(title='ESTO ES PAN CASERO SIN AMASAR INCREÍBLE'))
        titles = [('Pan casero sin amasar en 5 minutos', 400000), ('Mi pan sin amasar favorito', 250000),
                  ('Pan casero crujiente en olla', 180000), ('Pan sin amasar en 10 pasos', 150000),
                  ('PAN CASERO SIN AMASAR FACIL', 9000), ('EL MEJOR PAN DEL MUNDO', 6000), ('PAN RAPIDO SIN AMASAR', 4000)]
        comp = [dict(ytlib.blank(f'comp{i:07d}'), title=t, views=v, published_at=iso(100), duration_s=600,
                     channel_subscribers=50000, rank=i + 1) for i, (t, v) in enumerate(titles)]
        self.write('competitors.json', {'query': 'pan casero sin amasar', 'videos': comp})
        with self.assertRaises(ValueError):
            compare_variants.compare(self.dir, [{'title': 'x'}])
        res = compare_variants.compare(self.dir, [{'title': ''}, {'title': 'Pan casero sin amasar en 3 pasos'}],
                                       keyword='pan casero sin amasar')
        A, B = res['variants']
        self.assertEqual(A['title'], 'ESTO ES PAN CASERO SIN AMASAR INCREÍBLE')
        self.assertTrue(A['title_is_original'])
        self.assertEqual(res['best'], 'B')
        self.assertTrue(any(f['rule'] == 'caps' and f['follows'] for f in B['fit']))
        self.assertTrue(any(f['rule'] == 'caps' and not f['follows'] for f in A['fit']))
        self.assertTrue(os.path.exists(os.path.join(self.dir, 'comparador', 'comparador.json')))
        self.assertIn('## B:', compare_variants.render(res))
        same = compare_variants.compare(self.dir, [{'title': 'Pan casero sin amasar'}, {'title': 'Pan casero sin amasar!'}])
        self.assertTrue(same['notes'])

    def test_owner_search_terms_and_traffic(self):
        self.write('video.json', video())
        self.write('owner.json', {'channel_title': 'Cocina Test', 'period': {'start': '2026-11-01', 'end': '2026-12-01'},
                                  'totals': {'views': 1000, 'averageViewPercentage': 40.0}, 'errors': [],
                                  'traffic': [{'insightTrafficSourceType': 'YT_SEARCH', 'views': 700},
                                              {'insightTrafficSourceType': 'BROWSE', 'views': 300}],
                                  'search_terms': [{'term': 'pan casero sin amasar', 'views': 400},
                                                   {'term': 'pan en olla de hierro', 'views': 90}],
                                  'suggested_from': [{'id': 'zzzzzzzzzzz', 'views': 50}]})
        res = analyze_video.build(self.dir)
        P = res['sections']['privado']
        self.assertEqual(P['metrics']['traffic'][0]['label'], 'Búsqueda de YouTube')
        self.assertEqual(P['metrics']['traffic'][0]['share'], 0.7)
        msgs = ' '.join(f['msg'] for f in P['flags'])
        self.assertIn('70% de las vistas viene de la búsqueda', msgs)
        self.assertIn('«pan en olla de hierro»', msgs)
        self.assertNotIn('«pan casero sin amasar»', msgs)
        self.assertTrue(P['metrics']['suggested_from'][0]['url'].endswith('zzzzzzzzzzz'))


def make_channel_fixture(folder, n=40):
    """Canal sintético: cada 5.º video rinde mucho más y tiene miniatura clara."""
    now = dt.datetime.now(dt.timezone.utc)
    videos = []
    for i in range(n):
        hit = i % 5 == 0 and i
        videos.append({'id': f'v{i:010d}', 'url': f'https://www.youtube.com/watch?v=v{i:010d}',
                       'title': f'Abrí {i} cofres en una partida' if hit else 'ROMPÍ EL RÉCORD DE COFRES EN FORTNITE',
                       'published_at': (now - dt.timedelta(days=4 * i + 3)).isoformat(),
                       'duration_s': 45 if i % 7 == 0 else 600 + 60 * i, 'views': 60000 + 1000 * i if hit else 9000 + 300 * (i % 9)})
    ytlib.save_json(os.path.join(folder, 'channel.json'), {'channel': {'id': 'UC' + 'x' * 22, 'title': 'Canal', 'subscribers': 50000},
                                                         'videos': videos})
    try:
        from PIL import Image
    except ImportError:
        return
    os.makedirs(os.path.join(folder, 'thumbs'), exist_ok=True)
    for i, v in enumerate(videos):
        light = i % 5 == 0 and i
        Image.new('RGB', (320, 180), (240, 210, 40) if light else (25, 25, 30)).save(os.path.join(folder, 'thumbs', v['id'] + '.jpg'))


def make_niche_fixture(folder, n=60):
    """Otros canales del mismo tema: miniaturas luminosas y «mejor configuración» rinden más."""
    now = dt.datetime.now(dt.timezone.utc)
    vids, tm = [], {}
    for i in range(n):
        light, config = i % 3 == 0, i % 5 == 0
        title = ('La mejor configuración de Fortnite' if config else f'Abrí {i} cofres en Fortnite') if i % 2 else f'COFRES Y RÉCORDS EN FORTNITE {i}'
        vid = f'n{i:010d}'
        vids.append({'id': vid, 'title': title, 'channel_id': f'UCother{i % 6:017d}', 'channel_title': f'Otro canal {i % 6}',
                     'views': (40000 if light else 9000) * (3 if config else 1) + 100 * i, 'duration_s': 1200 if i % 4 else 300,
                     'published_at': (now - dt.timedelta(days=10 + i)).isoformat()})
        tm[vid] = {'brightness': 200 if light else 40, 'contrast_small': 50, 'saturation': 0.6 if light else 0.2,
                   'colorfulness': 100 if light else 10, 'edge_density': 0.05, 'corner_busy': 0.1}
    ytlib.save_json(os.path.join(folder, 'niche.json'), {'queries': ['cofres fortnite'], 'videos': vids, 'thumb_metrics': tm})


class ChannelAnalysisTest(unittest.TestCase):
    def test_actions_backed_by_other_channels(self):
        d = tempfile.mkdtemp()
        try:
            make_channel_fixture(d)
            make_niche_fixture(d)
            res = analyze_channel.build(d)
            acts = res['actions']
            self.assertTrue(1 <= len(acts) <= 6)
            for a in acts:
                self.assertTrue(a['own'] or a['niche'])
                self.assertTrue(a['title'])
            self.assertTrue(any(a['niche'] and a['examples'] for a in acts))
            self.assertTrue(all(x.get('channel', '').startswith('Otro canal') for a in acts for x in a['examples']))
            self.assertEqual(res['metrics']['niche']['n_channels'], 6)
            if os.path.isdir(os.path.join(d, 'thumbs')):
                self.assertIn('thumb_dark', [a['id'] for a in acts])
                self.assertTrue(res['metrics']['look_alikes'])
                self.assertGreaterEqual(res['metrics']['look_alikes'][0]['perf'], 1.3)
            self.assertIn('nuevo:mejor configuración', [a['id'] for a in acts])
            pk = res['metrics']['packaging']
            self.assertTrue(pk['ideas'])
            self.assertTrue(all(x['perf'] >= 1.3 for x in pk['ideas']))
            self.assertTrue(pk['redo'])
            for r in pk['redo']:
                self.assertLess(r['video']['perf'], 1)
                self.assertTrue(all(x['perf'] >= 1.2 and x['channel'].startswith('Otro canal') for x in r['refs']))
                self.assertEqual(len({x['channel'] for x in r['refs']}), len(r['refs']))
            self.assertTrue(res['metrics']['reference_channels'])
            # detalle desplegable de cada acción
            for a in acts:
                det = a['detail']
                self.assertTrue(det['why_long'] and det['how'])
                self.assertTrue(det['compare'])
                for c in det['compare']:
                    self.assertGreater(c['n_yes'] + c['n_no'], 0)
                self.assertTrue(all(x.get('channel', '').startswith('Otro canal') for x in det['videos']))
            nuevo = next(a for a in acts if a['id'] == 'nuevo:mejor configuración')
            self.assertGreater(nuevo['detail']['compare'][0]['yes'], nuevo['detail']['compare'][0]['no'])
            # bocetos: tres títulos cortos y una miniatura basada en una referencia real del tema
            sk = res['metrics']['sketches']
            self.assertTrue(sk)
            self.assertIn('rehacer', [x['kind'] for x in sk])
            ids = {x['id'] for a in acts for x in a['examples']} | {x['id'] for r in pk['redo'] for x in r['refs']}
            for x in sk:
                self.assertGreaterEqual(len(x['titles']), 3)
                self.assertTrue(all(len(t) <= 70 for t in x['titles']))
                self.assertTrue(x['thumb']['text'] and x['thumb']['text'] == x['thumb']['text'].upper())
                self.assertLessEqual(len(x['thumb']['text'].split()), 2)
                self.assertIn(x['thumb']['ref'], ids)
        finally:
            shutil.rmtree(d)

    def test_build(self):
        d = tempfile.mkdtemp()
        try:
            make_channel_fixture(d)
            res = analyze_channel.build(d)
            analyze_channel.save(d, res)
            m = res['metrics']
            self.assertEqual(res['type'], 'channel')
            self.assertEqual(m['n'], 40)
            self.assertTrue(0 <= m['score'] <= 10)
            self.assertGreaterEqual(m['top'][0]['perf'], m['top'][-1]['perf'])
            self.assertTrue(m['top'][0]['title'].startswith('Abrí'))
            self.assertTrue(m['durations'] and m['weekdays'])
            self.assertIn('change', m['trend'])
            for f in res['recommendations'] + res['strengths'] + res['observations']:
                self.assertIn(f['level'], ('alta', 'media', 'baja', 'ok', 'info'))
                self.assertTrue(f['msg'])
            if os.path.isdir(os.path.join(d, 'thumbs')):
                rules = {p['rule']: p for p in m['patterns']}
                self.assertEqual(rules['thumb_dark']['verdict'], 'apoya')
                self.assertGreater(m['thumb_profile']['brightness']['top'], m['thumb_profile']['brightness']['bottom'])
            self.assertTrue(os.path.exists(os.path.join(d, 'channel_report.md')))
        finally:
            shutil.rmtree(d)


class SketchTextTest(unittest.TestCase):
    """Bocetos: tildes, mayúsculas de nombres propios y siglas, frases naturales."""

    TITLES = ["Así se VIVIÓ el Mundial de Fortnite (increíble final)", "Dejé que la IA decidiera TODO en Fortnite",
              "Todo lo que Tenes que Saber del Nuevo Meta Competitivo", "INTENTE GANAR la FNCS con edicion simple en fortnite",
              "Queasy gana la final del Mundial", "Mejor configuración de Fortnite para PC", "La IA juega Fortnite"]

    def test_casing_and_accents(self):
        import channel_niche as cn
        c = cn.Casing(self.TITLES)
        fix = lambda t: c.text(cn._short(t.lower(), 56))  # noqa: E731
        self.assertEqual(fix(self.TITLES[1]), 'Dejé que la IA decidiera todo en Fortnite')
        self.assertEqual(fix(self.TITLES[2]), 'Todo lo que tenés que saber del nuevo meta competitivo')
        self.assertEqual(fix(self.TITLES[3]), 'Intenté ganar la FNCS con edición simple en Fortnite')
        self.assertEqual(fix(self.TITLES[0]), 'Así se vivió el Mundial de Fortnite')

    def test_titles_natural(self):
        import channel_niche as cn
        c = cn.Casing(self.TITLES)
        story = cn._story_titles(self.TITLES[1], c)
        self.assertTrue(all(t.startswith('Dejé que la IA decidiera todo en Fortnite') for t in story))
        self.assertTrue(cn._is_story('Intente ganar la FNCS'))
        self.assertFalse(cn._is_story('final del Mundial'))
        self.assertFalse(cn._is_story('Así se vivió el Mundial'))  # «Así…» es una crónica, no una historia propia
        self.assertFalse(cn._good_phrase('Competir'))
        self.assertFalse(cn._good_phrase('jugaron Queasy y su trío'))
        self.assertTrue(cn._good_phrase('final del Mundial'))
        ev = cn._titles('final del Mundial', c)
        self.assertEqual(len(ev), 3)
        self.assertTrue(all(t.startswith('Final del Mundial') for t in ev))
        self.assertNotIn('ERRORES', ' '.join(ev))  # un evento no lleva fórmulas de guía
        a, b = cn._titles('configuración para mando', c, offset=0), cn._titles('configuración para mando', c, offset=2)
        self.assertFalse(set(a) & set(b) == set(a))  # tarjetas distintas, fórmulas distintas
        self.assertEqual(cn._thumb_text(self.TITLES[1], '', set(), c), 'IA DECIDIERA')


class NicheRecencyTest(unittest.TestCase):
    """Las referencias de otros canales son recientes: el juego cambia y lo de hace años ya no sirve."""

    def test_only_recent_niche_videos(self):
        import channel_niche as cn
        d = tempfile.mkdtemp()
        try:
            make_channel_fixture(d)
            make_niche_fixture(d)
            niche = ytlib.load_json(os.path.join(d, 'niche.json'))
            own = ytlib.load_json(os.path.join(d, 'channel.json'))['videos']
            old = dict(niche['videos'][1], id='old00000001', views=5_000_000,
                       published_at=(dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=3 * 365)).isoformat())
            niche['videos'].append(old)
            items = cn.niche_items(niche, own)
            self.assertNotIn('old00000001', [x['id'] for x in items])
            self.assertTrue(all(x['age_days'] <= cn.RECENT_DAYS and x['window'] == cn.RECENT_DAYS for x in items))
            # con muy pocos videos recientes se amplía a un año, nunca más
            for x in niche['videos'][:-1]:
                x['published_at'] = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=200)).isoformat()
            items = cn.niche_items(niche, own)
            self.assertTrue(items)
            self.assertTrue(all(x['window'] == 365 and x['age_days'] <= 365 for x in items))
        finally:
            shutil.rmtree(d)


class ChannelFetchTest(unittest.TestCase):
    def test_long_only_spanish_titles_and_approx_dates(self):
        calls = []

        def fake_info(url, flat=False, approx_dates=False):
            calls.append((url, flat, approx_dates))
            ents = [{'id': f'a{i:010d}', 'title': f'Video {i}', 'duration': 60 if i % 4 == 0 else 900, 'view_count': 100 + i,
                     'timestamp': 1_760_000_000 - i * 86400} for i in range(40)]
            return {'channel_id': 'UC' + 'y' * 22, 'channel': 'Canal', 'entries': ents}
        old_info, old_api = ytlib.ytdlp_info, ytlib.api_ready
        ytlib.ytdlp_info, ytlib.api_ready = fake_info, lambda: False
        try:
            meta, vids = ytlib.fetch_channel_videos('@canal', 20)
        finally:
            ytlib.ytdlp_info, ytlib.api_ready = old_info, old_api
        self.assertEqual(len(vids), 20)
        self.assertTrue(all(v['duration_s'] > 180 for v in vids))
        self.assertTrue(all(v['date_approx'] for v in vids))
        self.assertEqual(calls, [('https://www.youtube.com/@canal/videos', True, True)])

    def test_ytdlp_cli_asks_spanish_metadata(self):
        seen = {}

        class Out:
            returncode, stdout, stderr = 0, '{}', ''

        def fake_run(cmd, **kw):
            seen['cmd'] = cmd
            return Out()
        old_avail, old_run = ytlib.ytdlp_available, ytlib.subprocess.run
        ytlib.ytdlp_available, ytlib.subprocess.run = (lambda: 'cli'), fake_run
        try:
            ytlib.ytdlp_info('https://www.youtube.com/@c/videos', flat=True, approx_dates=True)
        finally:
            ytlib.ytdlp_available, ytlib.subprocess.run = old_avail, old_run
        self.assertIn(f'youtube:lang={ytlib.META_LANG}', seen['cmd'])
        self.assertIn('youtubetab:approximate_date', seen['cmd'])


if __name__ == '__main__':
    unittest.main()
