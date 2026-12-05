"""Pruebas sin red de la detección de pruebas A/B/C y de los ejemplos del tema."""
import datetime as dt
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))
import ab_test  # noqa: E402
import analyze_video  # noqa: E402
import evidence  # noqa: E402
import ytlib  # noqa: E402

VID = 'x1Wu91y99iQ'
VARIANTS = [('Abrí +100 COFRES EN UNA SOLA PARTIDA ¿Conseguí el TOKEN?', 'hq720_custom_1.jpg'),
            ('ROMPÍ el RÉCORD de MÁS COFRES en Fortnite', 'hq720_custom_2.jpg'),
            ('INTENTE ABRIR 100 COFRES EN UNA PARTIDA De Fortnite', 'hq720_custom_3.jpg')]


def renderer(vid, title, thumb, views='1.234 vistas', when='hace 3 meses', channel='Canal'):
    return {'videoId': vid, 'title': {'runs': [{'text': title}]},
            'thumbnail': {'thumbnails': [{'url': f'https://i.ytimg.com/vi/{vid}/{thumb}?sqp=abc', 'width': 720, 'height': 404}]},
            'ownerText': {'runs': [{'text': channel, 'navigationEndpoint': {'browseEndpoint': {'browseId': 'UC' + 'x' * 22}}}]},
            'viewCountText': {'simpleText': views}, 'publishedTimeText': {'simpleText': when},
            'lengthText': {'simpleText': '10:00'}}


class ParsingTest(unittest.TestCase):
    def test_relative_and_counts(self):
        self.assertEqual(ytlib.relative_days('hace 3 meses'), 3 * 30.4)
        self.assertEqual(ytlib.relative_days('2 years ago'), 730)
        self.assertEqual(ytlib.relative_days('Transmitido hace 5 días'), 5)
        self.assertAlmostEqual(ytlib.relative_days('hace 12 horas'), 0.5)
        self.assertEqual(ytlib.count_text('1.234.567 vistas'), 1234567)
        self.assertEqual(ytlib.count_text('1,234 views'), 1234)
        self.assertEqual(ytlib.count_text('Sin vistas'), 0)
        item = ytlib.from_renderer(renderer('abcdefghijk', 'Hola', 'hqdefault.jpg'))
        self.assertEqual(item['views'], 1234)
        self.assertEqual(item['duration_s'], 600)
        self.assertIsNotNone(item['published_at'])

    def test_transcript_prefers_own_language_original(self):
        tracks = {'manual': {}, 'auto': {k: [{'ext': 'vtt', 'url': k}] for k in ('ar-orig', 'en-orig', 'es', 'es-orig')}}
        self.assertEqual(ytlib.pick_track(tracks, ['es', 'en'])[1], 'es-orig')
        only_other = {'manual': {}, 'auto': {'ar-orig': [{'ext': 'vtt', 'url': 'x'}]}}
        self.assertEqual(ytlib.pick_track(only_other, ['es'])[1], 'ar-orig')


class ABTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_detects_three_paired_variants(self):
        calls = {'n': 0}

        def fake(endpoint, payload, hl='es', gl=None):
            t, th = VARIANTS[calls['n'] % 3]
            calls['n'] += 1
            return {'contents': [{'videoRenderer': renderer('zzzzzzzzzzz', 'otro', 'hqdefault.jpg')},
                                 {'videoRenderer': renderer(VID, t, th)}]}
        with mock.patch.object(ytlib, 'innertube', fake), \
                mock.patch.object(ytlib, 'http_get', lambda url, raw=False, timeout=30: b'\xff\xd8' + b'0' * 3000):
            res = ab_test.save(ab_test.detect(VID, samples=9, pause=0), self.dir, VARIANTS[1][0])
        self.assertTrue(res['test'])
        self.assertTrue(res['paired'])
        self.assertEqual(len(res['titles']), 3)
        self.assertEqual(res['titles'][0]['title'], VARIANTS[1][0])  # A = título de la página
        self.assertEqual([t['key'] for t in res['thumbnails']], [v[1] for v in VARIANTS])
        self.assertTrue(os.path.exists(os.path.join(self.dir, 'variants', 'thumb_1.jpg')))
        self.assertEqual(res['found'], 9)

    def test_no_test(self):
        fake = lambda *a, **k: {'x': [{'videoRenderer': renderer(VID, 'Siempre igual', 'hqdefault.jpg')}]}  # noqa: E731
        with mock.patch.object(ytlib, 'innertube', fake), mock.patch.object(ytlib, 'http_get', lambda *a, **k: b'x' * 3000):
            res = ab_test.save(ab_test.detect(VID, samples=4, pause=0), self.dir)
        self.assertFalse(res['test'])
        self.assertEqual(res['titles'][0]['count'], 4)


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        now = dt.datetime.now(dt.timezone.utc)
        v = ytlib.blank(VID)
        v.update(title=VARIANTS[0][0], tags=['fortnite', 'cofres'], description='Video', views=300,
                 published_at=(now - dt.timedelta(hours=12)).isoformat(), duration_s=1360, channel_id='UC' + 'c' * 22)
        ytlib.save_json(os.path.join(self.dir, 'video.json'), v)
        vids = []
        # en este nicho inventado, los títulos sin mayúsculas rinden mucho más
        for i in range(12):
            x = ytlib.blank(f'v{i:02d}aaaaaaaa')
            caps = i % 2 == 0
            x.update(title=('ABRÍ COFRES EN FORTNITE TOKEN' if caps else 'Abrí cofres en Fortnite para el token') + f' {i}',
                     views=(1000 if caps else 9000) + i, channel_title='Otro',
                     published_at=(now - dt.timedelta(days=30)).isoformat())
            vids.append(x)
        off = ytlib.blank('offtopic123')
        off.update(title='Receta de pan casero', views=10 ** 7, published_at=(now - dt.timedelta(days=30)).isoformat())
        ytlib.save_json(os.path.join(self.dir, 'niche.json'), {'videos': vids + [off], 'thumb_metrics': {}})

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_pool_and_rule(self):
        items = evidence.pool(self.dir, VID)
        self.assertEqual(len(items), 12)  # el video sin relación con el tema queda afuera
        ev = evaluate = evidence.evaluate('caps', items, 'token')
        self.assertEqual(evaluate['verdict'], 'apoya')
        self.assertEqual(ev['n_yes'], 6)
        self.assertTrue(all('Fortnite' in x['title'] for x in ev['examples']))
        self.assertIn('rinden', ev['summary'])

    def test_attached_to_report(self):
        res = analyze_video.build(self.dir)
        caps = next(r for r in res['recommendations'] if r.get('rule') == 'caps')
        self.assertEqual(caps['proof']['verdict'], 'apoya')
        self.assertTrue(res['references']['top_topic'])
        # un video de horas no se castiga contra la mediana de vida del canal
        self.assertFalse(any(r['area'] == 'canal' and r['level'] == 'alta' for r in res['recommendations']))


if __name__ == '__main__':
    unittest.main()
