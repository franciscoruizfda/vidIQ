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

    def test_variants(self):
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
        self.assertEqual(self.req(f'/api/reports/{rid}/variants', {'variants': [{'title': 'x'}]})[0], 400)
        self.assertEqual(self.req(f'/api/reports/{rid}/variants', {'variants': [{}, {}]})[0], 400)
        self.assertEqual(self.req(f'/api/reports/{rid}/variants',
                                  {'variants': [{}, {'thumbnail': 'data:image/png;base64,bm9pbWFnZW4='}]})[0], 400)
        code, body = self.req(f'/api/reports/{rid}/variants', {'variants': [
            {'title': ''}, {'title': 'Pan casero en 5 minutos (sin amasar)', 'thumbnail': png},
            {'title': 'ESTE PAN ES INCREÍBLE NO VAS A CREER 😱😱😱'}]})
        self.assertEqual(code, 200, body)
        res = json.loads(body)
        self.assertEqual([v['label'] for v in res['variants']], ['A', 'B', 'C'])
        self.assertEqual(res['variants'][0]['title'], 'Cómo hacer pan casero')
        self.assertNotEqual(res['best'], 'C')
        self.assertTrue(res['verdict'])
        rep = json.loads(self.req('/api/reports/' + rid)[1])
        self.assertEqual(rep['variants']['best'], res['best'])
        code, img = self.req(f'/files/{rid}/variantes/B.jpg')
        self.assertEqual((code, img[:3]), (200, b'\xff\xd8\xff'))
        self.assertEqual(self.req(f'/files/{rid}/variantes/variants.json')[0], 400)
        self.assertFalse(os.path.exists(os.path.join(self.dir, 'analisis', rid, 'variantes', 'subidas')))

    def test_google_sign_in(self):
        import urllib.parse as up
        import google_auth
        g = self.app.google
        self.assertEqual(json.loads(self.req('/api/google')[1]), {'configured': False, 'channels': [], 'message': None})
        self.assertEqual(self.req('/api/google/login', {})[0], 400)  # sin cliente importado
        self.assertEqual(self.req('/api/google/config', {'client': '{"web": {}}'})[0], 400)
        client = {'installed': {'client_id': '123-abc.apps.googleusercontent.com', 'client_secret': 'GOCSPX-test'}}
        self.assertEqual(self.req('/api/google/config', {'client': json.dumps(client)})[0], 200)
        if os.name != 'nt':
            self.assertEqual(os.stat(g.vault.path).st_mode & 0o777, 0o600)
        url = json.loads(self.req('/api/google/login', {})[1])['url']
        q = up.parse_qs(up.urlsplit(url).query)
        self.assertEqual(q['redirect_uri'][0], self.base + '/oauth/callback')
        self.assertEqual(q['code_challenge_method'][0], 'S256')
        self.assertIn('yt-analytics.readonly', q['scope'][0])
        calls = []

        def fake(url, payload=None, headers=None, timeout=60):
            calls.append((url, payload))
            if url.endswith('/token'):
                if payload['grant_type'] == 'refresh_token':
                    return {'access_token': 'nuevo', 'expires_in': 3600}
                return {'access_token': 'acc', 'refresh_token': 'ref', 'expires_in': 3600, 'scope': ' '.join(google_auth.SCOPES)}
            if 'channels?' in url:
                return {'items': [{'id': 'UC' + 'a' * 22, 'snippet': {'title': 'Mi canal', 'customUrl': '@mi'},
                                   'statistics': {'subscriberCount': '1500', 'videoCount': '40'},
                                   'contentDetails': {'relatedPlaylists': {'uploads': 'UU' + 'a' * 22}}}]}
            if 'playlistItems?' in url:
                return {'items': [{'contentDetails': {'videoId': 'dQw4w9WgXcQ'}}]}
            if 'videos?' in url:
                return {'items': [{'id': 'dQw4w9WgXcQ', 'snippet': {'title': 'Oculto', 'publishedAt': '2026-11-01T00:00:00Z'},
                                   'status': {'privacyStatus': 'unlisted'}, 'statistics': {'viewCount': '10'}}]}
            if 'youtubeanalytics' in url:
                return {'columnHeaders': [{'name': 'views'}, {'name': 'averageViewPercentage'}], 'rows': [[100, 40.0]]}
            return {}
        orig = google_auth.request
        google_auth.request = fake
        try:
            code, _ = self.req('/oauth/callback?state=otro&code=x')
            st = json.loads(self.req('/api/google')[1])
            self.assertFalse(st['message']['ok'])  # state desconocido
            self.assertEqual(self.req('/oauth/callback?' + up.urlencode({'state': q['state'][0], 'code': 'x'}))[0], 200)
            st = json.loads(self.req('/api/google')[1])
            self.assertTrue(st['message']['ok'])
            self.assertEqual(st['channels'][0]['title'], 'Mi canal')
            self.assertNotIn('token', st['channels'][0])
            cid = st['channels'][0]['id']
            with open(g.vault.path, 'rb') as fh:
                self.assertNotIn(b'"title"', fh.read()) if os.name == 'nt' else None
            vids = json.loads(self.req('/api/google/videos?channel=' + cid)[1])
            self.assertEqual(vids['items'][0]['privacy'], 'unlisted')
            # vencida: se renueva con el refresh token y la Data API pública usa la sesión
            data = g.vault.load()
            data['channels'][cid]['token']['expires_at'] = 0
            g.vault.save(data)
            self.assertEqual(g.any_token(), 'nuevo')
            self.assertTrue(server.ytlib.api_available())
            rep = g.owner_report(cid, 'dQw4w9WgXcQ', '2026-11-01T00:00:00Z')
            self.assertEqual(rep['video']['averageViewPercentage'], 40.0)
            self.assertEqual(rep['period']['start'], '2026-11-01')
            self.assertEqual(json.loads(self.req('/api/google/disconnect', {'channel': cid})[1])['channels'], [])
            self.assertTrue(any('revoke' in u for u, _ in calls))
        finally:
            google_auth.request = orig
        self.assertIsNone(g.any_token())

    def test_job_adds_owner_data(self):
        import time as _t
        import google_auth
        cid = 'UC' + 'b' * 22
        analyze_video, ytlib = server.analyze_video, server.ytlib

        def fake_run(url, out, **kw):
            ytlib.save_json(os.path.join(out, 'video.json'), dict(ytlib.blank('dQw4w9WgXcQ'), title='Mi video', views=100,
                                                                  channel_id=cid, duration_s=300, published_at='2026-11-01'))
            kw['progress']('video', 'ok', 'listo')
            res = analyze_video.build(out)
            ytlib.save_json(os.path.join(out, 'analysis.json'), res)
            return res, []
        owner = {'channel_id': cid, 'period': {'start': '2026-11-01', 'end': '2026-12-01'}, 'errors': [],
                 'video': {'views': 100, 'averageViewPercentage': 50.0},
                 'retention': [{'ratio': r / 10, 'watch': 1 - r / 20, 'relative': 0.5} for r in range(11)],
                 'traffic': [{'source': 'YT_SEARCH', 'views': 80}, {'source': 'BROWSE', 'views': 20}]}
        g = self.app.google
        orig = (server.run_all.run, g.channel_ids, g.owner_report)
        server.run_all.run, g.channel_ids, g.owner_report = fake_run, (lambda: {cid}), (lambda *a: dict(owner))
        try:
            job = json.loads(self.req('/api/analyze', {'url': 'https://youtu.be/dQw4w9WgXcQ', 'owner_channel': cid})[1])
            for _ in range(50):
                j = json.loads(self.req('/api/jobs/' + job['id'])[1])
                if j['status'] in ('done', 'error'):
                    break
                _t.sleep(0.1)
            self.assertEqual(j['status'], 'done', j)
            self.assertEqual(j['steps'][-1]['step'], 'privado')
            rep = json.loads(self.req('/api/reports/' + j['report'])[1])
            self.assertTrue(rep['owner_connected'])
            self.assertEqual(rep['sections']['privado']['metrics']['traffic'][0]['source'], 'YT_SEARCH')
            self.assertIsNone(g.prefer)
            # un error de Google no borra el análisis público
            def boom(*a):
                raise google_auth.GoogleError('cuota agotada')
            g.owner_report = boom
            job = json.loads(self.req('/api/analyze', {'url': 'https://youtu.be/dQw4w9WgXcQ'})[1])
            for _ in range(50):
                j = json.loads(self.req('/api/jobs/' + job['id'])[1])
                if j['status'] in ('done', 'error'):
                    break
                _t.sleep(0.1)
            self.assertEqual(j['status'], 'done')
            self.assertEqual(j['steps'][-1]['status'], 'error')
            self.assertEqual(self.req(f"/api/reports/{j['report']}/owner", {})[0], 400)
        finally:
            server.run_all.run, g.channel_ids, g.owner_report = orig

    def test_protections(self):
        self.assertEqual(self.req('/api/manual', {'title': 'x'}, token='mal')[0], 403)
        self.assertEqual(self.req('/api/status', headers={'Host': 'evil.example'})[0], 403)
        self.assertEqual(self.req('/api/manual', {'title': 'x'}, headers={'Origin': 'https://evil.example'})[0], 403)
        self.assertEqual(self.req('/files/x/../../config.json')[0], 404)
        self.assertEqual(self.req('/files/dQw4w9WgXcQ-20260101-000000/secret.txt')[0], 400)
        self.assertEqual(self.req('/api/analyze', {'url': 'no es un enlace'})[0], 400)
        self.assertEqual(self.req('/api/manual', {'title': ''})[0], 400)
        self.assertEqual(self.req('/api/settings', {'youtube_api_key': 'corta'})[0], 400)


if __name__ == '__main__':
    unittest.main()
