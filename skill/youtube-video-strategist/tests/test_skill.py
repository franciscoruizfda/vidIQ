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
import evidence  # noqa: E402
import compare_variants  # noqa: E402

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

    def test_evidence_caps_examples(self):
        """La recomendación de mayúsculas viene con cifras y ejemplos reales de la muestra."""
        self.write('video.json', video(title='ESTO ES PAN CASERO SIN AMASAR INCREÍBLE'))
        titles = [('Pan casero sin amasar en 5 minutos', 400000), ('Mi pan sin amasar favorito', 250000),
                  ('Pan casero crujiente en olla', 180000), ('Pan sin amasar para principiantes', 150000),
                  ('PAN CASERO SIN AMASAR FACIL', 9000), ('EL MEJOR PAN DEL MUNDO', 6000), ('PAN RAPIDO SIN AMASAR', 4000)]
        comp = [dict(ytlib.blank(f'comp{i:07d}'), title=t, views=v, published_at=iso(100), duration_s=600,
                     channel_subscribers=50000, rank=i + 1, channel_title=f'c{i}') for i, (t, v) in enumerate(titles)]
        self.write('competitors.json', {'query': 'pan casero sin amasar', 'videos': comp})
        res = analyze_video.build(self.dir, keyword='pan casero sin amasar')
        caps = next(r for r in res['recommendations'] if 'MAYÚSCULAS' in r['msg'])
        ev = caps['evidence_data']
        self.assertEqual((ev['n_follow'], ev['n_other']), (4, 3))
        self.assertGreater(ev['lift'], 10)
        self.assertEqual(ev['examples'][0]['title'], 'Pan casero sin amasar en 5 minutos')
        self.assertTrue(ev['examples'][0]['url'].endswith('comp0000000'))
        E = res['evidence']
        self.assertEqual(E['n'], 7)
        self.assertEqual(E['winners']['basis'], 'vistas por suscriptor del canal')
        self.assertEqual(E['winners']['items'][0]['id'], 'comp0000000')
        caps_pat = next(p for p in E['patterns'] if p['trait'] == 'caps')
        self.assertFalse(caps_pat['target_follows'])
        md = analyze_video.render(res)
        self.assertIn('Videos similares que funcionaron', md)
        self.assertIn('https://www.youtube.com/watch?v=comp0000000', md)

    def test_evidence_keyword_variants_and_dedupe(self):
        peers = [dict(id=f'v{i}', title=t, views=v, published_at=iso(50), channel_subscribers=None)
                 for i, (t, v) in enumerate([('Pan sin amasar fácil', 9000), ('Receta: pan sin amasado', 8000),
                                             ('Pan de molde', 100), ('Focaccia casera', 200), ('Pizza al molde', 150)])]
        ps, metric = evidence.prepare({'id': 'x'}, None, {'videos': peers})
        self.assertEqual(metric, 'vpd')
        ev = evidence.compare(ps, metric, 'kw_in_title', 'pan sin amasado')
        self.assertEqual(ev['n_follow'], 2)  # «sin amasar» cuenta como variante
        pats = evidence.patterns(ps, metric, 'pan sin amasado')
        sigs = [(p['n_follow'], p['n_other'], p['median_follow'], p['median_other']) for p in pats]
        self.assertEqual(len(sigs), len(set(sigs)))

    def test_enrich_videos(self):
        vids = [dict(ytlib.blank('aaaaaaaaaaa'), title='a', views=10, source='yt-dlp (lista)'),
                dict(ytlib.blank('bbbbbbbbbbb'), title='b', views=10, published_at=iso(3), channel_subscribers=5,
                     source='yt-dlp (lista)')]
        full = dict(ytlib.blank('aaaaaaaaaaa'), published_at=iso(10), channel_subscribers=1234,
                    description='0:00 a\n1:00 b\n2:00 c', duration_s=300, views=11)
        orig = (ytlib.ytdlp_available, ytlib.ytdlp_info, ytlib.from_ytdlp)
        calls = []
        ytlib.ytdlp_available = lambda: True
        ytlib.ytdlp_info = lambda url: calls.append(url) or {}
        ytlib.from_ytdlp = lambda info: dict(full)
        try:
            self.assertEqual(ytlib.enrich_videos(vids), 1)
        finally:
            ytlib.ytdlp_available, ytlib.ytdlp_info, ytlib.from_ytdlp = orig
        self.assertEqual(len(calls), 1)
        self.assertEqual(vids[0]['channel_subscribers'], 1234)
        self.assertEqual(vids[0]['views'], 11)
        self.assertEqual(len(vids[0]['chapters']), 3)
        self.assertEqual(vids[0]['source'], 'yt-dlp (detalle)')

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
        self.assertTrue(any(f['trait'] == 'caps' and f['follows'] for f in B['fit']))
        self.assertTrue(any(f['trait'] == 'caps' and not f['follows'] for f in A['fit']))
        self.assertTrue(os.path.exists(os.path.join(self.dir, 'variantes', 'variants.json')))
        self.assertIn('## B:', compare_variants.render(res))
        same = compare_variants.compare(self.dir, [{'title': 'Pan casero sin amasar'}, {'title': 'Pan casero sin amasar!'}])
        self.assertTrue(same['notes'])

    def test_owner_analytics(self):
        self.write('video.json', video())
        self.write('transcript.json', {'meta': {'kind': 'test'}, 'segments': ytlib.parse_transcript(VTT)})
        # 480 s: cae fuerte al inicio y otra vez cerca de 2:00
        curve = [(0.0, 1.0), (0.02, 0.8), (0.04, 0.55), (0.06, 0.5), (0.1, 0.48), (0.2, 0.46), (0.25, 0.45),
                 (0.26, 0.36), (0.5, 0.33), (0.75, 0.3), (0.9, 0.2), (1.0, 0.1)]
        self.write('owner_analytics.json', {
            'channel_id': 'UCxxxxxxxxxxxxxxxxxxxxxx', 'period': {'start': '2026-11-01', 'end': '2026-12-01'},
            'video': {'views': 30000, 'averageViewPercentage': 28.0, 'averageViewDuration': 134, 'estimatedMinutesWatched': 67000},
            'channel_baseline': {'n': 20, 'label': 'últimos 12 meses', 'averageViewPercentage': 41.0},
            'retention': [{'ratio': r, 'watch': w, 'relative': 0.3} for r, w in curve],
            'traffic': [{'source': 'YT_SEARCH', 'views': 18000}, {'source': 'RELATED_VIDEO', 'views': 9000},
                        {'source': 'BROWSE', 'views': 3000}],
            'search_terms': [{'term': 'pan casero sin amasar', 'views': 5000}, {'term': 'pan en olla de hierro', 'views': 900}]})
        res = analyze_video.build(self.dir)
        P = res['sections']['privado']
        m = P['metrics']
        self.assertEqual(m['kept_30s'], 0.499)
        self.assertEqual(m['avp_vs_channel'], 0.68)
        self.assertEqual(m['traffic'][0]['label'], 'Búsqueda de YouTube')
        msgs = ' '.join(f['msg'] for f in P['flags'])
        self.assertIn('primeros 30 s se va el 50%', msgs)
        self.assertIn('28.0% frente a 41.0%', msgs)
        self.assertIn('«pan en olla de hierro»', msgs)
        self.assertNotIn('«pan casero sin amasar»', msgs)
        self.assertIn('Retención relativa 0.3', msgs)
        worst = next(d for d in m['drops'] if d['at'] == '2:00')
        self.assertIn('caída más fuerte después del inicio es en 2:00', msgs)
        self.assertIn('doce horas', worst['text'])
        self.assertIn('analytics', res['access'])
        self.assertIn('## Datos del propietario', analyze_video.render(res))


if __name__ == '__main__':
    unittest.main()
