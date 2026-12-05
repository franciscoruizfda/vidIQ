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
