"""Pruebas del servidor de Lupa sin red: carga manual, informes y protecciones."""
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import server  # noqa: E402

TRANSCRIPT = ('0:00\n0 segundos\nHola a todos, bienvenidos. Suscríbete.\n0:20\n20 segundos\n'
              'Hoy te voy a mostrar cómo hacer pan casero.\n2:00\n2 minutos\nMezclamos harina y agua.\n'
              '5:00\n5 minutos\nEn resumen, eso es todo.\n9:30\n9 minutos y 30 segundos\nMirá este otro video.')


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        cls.app = server.Lupa(cls.dir)
        cls.httpd = ThreadingHTTPServer(('127.0.0.1', 0), None)
        port = cls.httpd.server_address[1]
        cls.httpd.RequestHandlerClass = server.make_handler(cls.app, port)
        cls.base = f'http://127.0.0.1:{port}'
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        shutil.rmtree(cls.dir)

    def req(self, path, data=None, token=None, headers=None):
        h = {'Content-Type': 'application/json', 'X-Lupa-Token': token or self.app.token, **(headers or {})}
        r = urllib.request.Request(self.base + path, data=json.dumps(data).encode() if data is not None else None, headers=h)
        try:
            with urllib.request.urlopen(r) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()

    def test_page_has_token(self):
        code, body = self.req('/')
        self.assertEqual(code, 200)
        self.assertIn(self.app.token.encode(), body)

    def test_manual_report_flow(self):
        code, body = self.req('/api/manual', {'url': 'https://youtu.be/dQw4w9WgXcQ', 'title': 'Cómo hacer pan casero',
                                              'views': '12,3 mil', 'duration': '10:00', 'published': 'hace 2 meses',
                                              'transcript': TRANSCRIPT,
                                              'competitors': 'Pan casero fácil | Canal | 1,2 M | 8:00 | hace 3 años'})
        self.assertEqual(code, 200, body)
        rid = json.loads(body)['report']
        code, body = self.req('/api/reports/' + rid)
        rep = json.loads(body)
        self.assertEqual(rep['video']['views'], 12300)
        self.assertTrue(any(r['area'] == 'gancho' and r['level'] == 'alta' for r in rep['recommendations']))
        self.assertIn('report.md', rep['files'])
        self.assertEqual(json.loads(self.req('/api/reports')[1])[0]['id'], rid)
        code, body = self.req(f'/files/{rid}/report.md')
        self.assertIn('Cómo hacer pan casero'.encode(), body)
        code, body = self.req(f'/api/reports/{rid}/reanalyze', {'keyword': 'pan casero'})
        self.assertEqual(json.loads(self.req('/api/reports/' + rid)[1])['keyword'], 'pan casero')
        self.assertEqual(self.req(f'/api/reports/{rid}/delete', {})[0], 200)
        self.assertEqual(self.req('/api/reports/' + rid)[0], 400)

    def test_compare_variants(self):
        import base64
        import io
        from PIL import Image
        buf = io.BytesIO()
        Image.new('RGB', (1280, 720), (230, 40, 40)).save(buf, 'PNG')
        png = 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode()
        code, body = self.req('/api/manual', {'url': 'https://youtu.be/dQw4w9WgXcQ', 'title': 'Cómo hacer pan casero',
                                              'views': '12000', 'duration': '10:00', 'published': 'hace 2 meses',
                                              'competitors': 'Pan casero fácil en 5 minutos | Canal | 1,2 M | 8:00 | hace 3 años\n'
                                                             'PAN CASERO SIN AMASAR | Otro | 3 mil | 8:00 | hace 3 años'})
        rid = json.loads(body)['report']
        self.assertEqual(self.req(f'/api/reports/{rid}/compare', {'variants': [{'title': 'x'}]})[0], 400)
        self.assertEqual(self.req(f'/api/reports/{rid}/compare', {'variants': [{}, {}]})[0], 400)
        self.assertEqual(self.req(f'/api/reports/{rid}/compare',
                                  {'variants': [{}, {'thumbnail': 'data:image/png;base64,bm9pbWFnZW4='}]})[0], 400)
        code, body = self.req(f'/api/reports/{rid}/compare', {'variants': [
            {'title': ''}, {'title': 'Pan casero en 5 minutos (sin amasar)', 'thumbnail': png},
            {'title': 'ESTE PAN ES INCREÍBLE NO VAS A CREER 😱😱😱'}]})
        self.assertEqual(code, 200, body)
        res = json.loads(body)
        self.assertEqual([v['label'] for v in res['variants']], ['A', 'B', 'C'])
        self.assertEqual(res['variants'][0]['title'], 'Cómo hacer pan casero')
        self.assertNotEqual(res['best'], 'C')
        self.assertTrue(res['verdict'])
        rep = json.loads(self.req('/api/reports/' + rid)[1])
        self.assertEqual(rep['comparador']['best'], res['best'])
        code, img = self.req(f'/files/{rid}/comparador/B.jpg')
        self.assertEqual((code, img[:3]), (200, b'\xff\xd8\xff'))
        self.assertEqual(self.req(f'/files/{rid}/comparador/comparador.json')[0], 400)
        self.assertFalse(os.path.exists(os.path.join(self.dir, 'analisis', rid, 'comparador', 'subidas')))

    def test_same_second_jobs(self):
        rid1, p1 = self.app.new_folder('dQw4w9WgXcQ')
        rid2, p2 = self.app.new_folder('dQw4w9WgXcQ')
        self.assertNotEqual(rid1, rid2)
        self.assertTrue(server.RID.match(rid2))
        shutil.rmtree(p1)
        shutil.rmtree(p2)

    def test_channel_report_routes(self):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'skill', 'youtube-video-strategist', 'tests'))
        import test_skill
        crid = 'UC' + 'x' * 22 + '-20261205-120000'
        folder = os.path.join(self.dir, 'canales', crid)
        os.makedirs(folder)
        test_skill.make_channel_fixture(folder)
        res = server.analyze_channel.build(folder)
        server.analyze_channel.save(folder, res)
        code, body = self.req('/api/channels')
        self.assertEqual(code, 200)
        listed = json.loads(body)
        self.assertEqual(listed[0]['id'], crid)
        code, body = self.req('/api/channels/' + crid)
        rep = json.loads(body)
        self.assertEqual(rep['id'], crid)
        self.assertEqual(rep['metrics']['n'], 40)
        if rep['thumbs']:
            self.assertEqual(self.req(f"/cfiles/{crid}/thumbs/{rep['thumbs'][0]}.jpg")[0], 200)
        self.assertEqual(self.req(f'/cfiles/{crid}/channel_report.md')[0], 200)
        self.assertEqual(self.req('/api/channels/../../etc')[0], 404)
        code, body = self.req('/api/channel', {'channel': 'https://www.youtube.com/watch?v=dQw4w9WgXcQ'})
        self.assertEqual(code, 400)
        # un segundo análisis del mismo canal reemplaza la tarjeta del inicio y deja el anterior en el historial
        crid2 = crid[:-16] + '-20261206-090000'
        folder2 = os.path.join(self.dir, 'canales', crid2)
        shutil.copytree(folder, folder2)
        a2 = os.path.join(folder2, 'channel_analysis.json')
        res2 = json.load(open(a2, encoding='utf-8'))
        res2['metrics']['score'] = (res['metrics']['score'] or 0) + 1
        res2['generated_at'] = '2026-12-06T09:00:00+00:00'
        json.dump(res2, open(a2, 'w', encoding='utf-8'))
        listed = json.loads(self.req('/api/channels')[1])
        mine = [c for c in listed if c['id'][:-16] == crid[:-16]]
        self.assertEqual(len(mine), 1)
        self.assertEqual(mine[0]['id'], crid2)
        self.assertEqual(mine[0]['runs'], 2)
        self.assertEqual(mine[0]['prev_score'], res['metrics']['score'])
        hist = json.loads(self.req('/api/channels/' + crid)[1])['history']
        self.assertEqual([h['id'] for h in hist], [crid2, crid])
        self.assertEqual(self.req(f'/api/channels/{crid2}/delete', {})[0], 200)
        self.assertEqual(self.req(f'/api/channels/{crid}/delete', {})[0], 200)
        self.assertFalse(os.path.exists(folder))

    def test_protections(self):
        self.assertEqual(self.req('/api/manual', {'title': 'x'}, token='mal')[0], 403)
        self.assertEqual(self.req('/api/status', headers={'Host': 'evil.example'})[0], 403)
        self.assertEqual(self.req('/api/manual', {'title': 'x'}, headers={'Origin': 'https://evil.example'})[0], 403)
        self.assertEqual(self.req('/files/x/../../config.json')[0], 404)
        self.assertEqual(self.req('/files/dQw4w9WgXcQ-20260101-000000/secret.txt')[0], 400)
        self.assertEqual(self.req('/api/analyze', {'url': 'no es un enlace'})[0], 400)
        self.assertEqual(self.req('/api/manual', {'title': ''})[0], 400)
        self.assertEqual(self.req('/api/settings', {'youtube_api_key': 'corta'})[0], 400)


    def test_google_client_and_connect(self):
        st = json.loads(self.req('/api/status')[1])
        self.assertEqual(st['google'], {'client': False, 'active': None, 'channels': []})
        self.assertEqual(self.req('/api/google/connect', {})[0], 400)  # sin cliente todavía
        self.assertEqual(self.req('/api/google/client', {'document': '{"web": {"client_id": "x"}}'})[0], 400)
        doc = {'installed': {'client_id': '123-abc.apps.googleusercontent.com', 'client_secret': 'GOCSPX-test'}}
        code, body = self.req('/api/google/client', {'document': json.dumps(doc)})
        self.assertEqual(code, 200, body)
        self.assertTrue(json.loads(body)['client'])
        # el secreto no queda en texto plano ni se devuelve al navegador
        with open(os.path.join(self.dir, 'secure.json'), encoding='utf-8') as fh:
            raw = fh.read()
        self.assertNotIn('GOCSPX-test', raw)
        self.assertNotIn('GOCSPX-test', self.req('/api/status')[1].decode())
        url = json.loads(self.req('/api/google/connect', {})[1])['url']
        self.assertTrue(url.startswith('https://accounts.google.com/o/oauth2/v2/auth?'))
        self.assertIn('code_challenge_method=S256', url)
        self.assertIn('redirect_uri=http%3A%2F%2F127.0.0.1%3A', url)
        # un callback con un state desconocido no conecta nada
        r = urllib.request.Request(self.base + '/oauth/callback?state=falso&code=x')
        opener = urllib.request.build_opener(NoRedirect)
        try:
            opener.open(r)
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 302)
            self.assertIn('/#/canales/error/', exc.headers['Location'])
        self.assertEqual(self.req('/files/dQw4w9WgXcQ-20260101-000000/variants/../x.jpg')[0], 404)

    def test_owner_data_mapping(self):
        from google_account import Google
        cfg = {'google_channels': [{'id': 'UC' + 'a' * 22, 'title': 'Mi canal', 'uploads': 'UU'}]}
        g = Google(self.dir, lambda: cfg, lambda c: None)
        calls = []

        def fake(cid, start, end, metrics, dimensions=None, video=None, **extra):
            calls.append(metrics)
            if metrics.startswith('views,estimated') and not dimensions:
                return {'columnHeaders': [{'name': 'views'}, {'name': 'averageViewPercentage'}], 'rows': [[100, 41.5]]}
            if dimensions == 'elapsedVideoTimeRatio':
                return {'columnHeaders': [{'name': 'elapsedVideoTimeRatio'}, {'name': 'audienceWatchRatio'},
                                          {'name': 'relativeRetentionPerformance'}],
                        'rows': [[i / 10, 1 - i / 15, 0.5] for i in range(1, 11)]}
            if dimensions == 'video':
                return {'columnHeaders': [{'name': 'video'}, {'name': 'views'}, {'name': 'averageViewPercentage'},
                                          {'name': 'averageViewDuration'}], 'rows': [['other1', 50, 30.0, 100], ['other2', 40, 50.0, 120]]}
            raise server.GoogleError('Google respondió 400 (consulta no admitida)')
        g.analytics = fake
        out = g.owner_data({'id': 'dQw4w9WgXcQ', 'channel_id': 'UC' + 'a' * 22, 'published_at': '2026-11-01T00:00:00Z'})
        self.assertEqual(out['totals']['averageViewPercentage'], 41.5)
        self.assertEqual(out['baseline']['averageViewPercentage'], 40.0)
        self.assertEqual(len(out['retention']), 10)
        self.assertTrue(out['errors'])  # impresiones no disponibles: se anota y sigue
        self.assertIsNone(g.owner_data({'id': 'x', 'channel_id': 'UCotro'}))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


if __name__ == '__main__':
    unittest.main()
