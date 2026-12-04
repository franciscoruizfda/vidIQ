import base64
import hashlib
import http.client
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import Application, make_handler
from core import AppError, Store, Jobs, duration_seconds, nearest_retention, protect, report_rows
from youtube import YouTube, channel_locator
from analysis import Analyst, history_context
from http.server import ThreadingHTTPServer

CID = 'UC' + 'a' * 22


class StoreCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = Store(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_dpapi_and_persistence(self):
        secret = 'prueba-local-no-es-una-credencial'
        self.store.secret('test', {'secret': secret})
        self.assertEqual(Store(self.temp.name).secret('test')['secret'], secret)
        with self.store.connect() as db:
            encrypted = db.execute('SELECT value FROM secrets').fetchone()[0]
        self.assertNotIn(secret, encrypted)
        self.store.drop_secret('test')
        self.assertIsNone(self.store.secret('test'))

    def test_missing_is_not_zero_and_retention_above_100(self):
        rows = report_rows({'columnHeaders': [{'name': 'likes'}, {'name': 'views'}], 'rows': [[0, 10]]})
        self.assertEqual(rows, [{'likes': 0, 'views': 10}])
        self.assertEqual(report_rows({}), [])
        self.assertEqual(duration_seconds('PT1H2M3S'), 3723)
        self.assertIsNone(duration_seconds('invalid'))
        value = nearest_retention([{'elapsedVideoTimeRatio': .5, 'audienceWatchRatio': 1.2}], 30, 60)
        self.assertEqual(value, {'seconds': 30.0, 'percent': 120.0})

    def test_channel_urls_are_not_arbitrary_requests(self):
        self.assertEqual(channel_locator('https://youtube.com/@ejemplo/videos'), {'forHandle': '@ejemplo'})
        self.assertEqual(channel_locator('https://youtube.com/channel/' + CID), {'id': CID})
        for bad in ['https://evil.test/@example', 'https://youtube.com/watch?v=abc', 'http://127.0.0.1:80', '/etc/passwd']:
            with self.assertRaises(AppError):
                channel_locator(bad)

    def test_oauth_pkce_state_and_replay(self):
        yt = YouTube(self.store)
        yt.configure({'installed': {'client_id': 'test.apps.googleusercontent.com', 'client_secret': 'test-only'}})
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(yt.authorize_url('http://127.0.0.1:8765')).query)
        state = query['state'][0]
        verifier = yt.pending[state]['verifier']
        expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
        self.assertEqual(query['code_challenge'], [expected])
        self.assertEqual(query['code_challenge_method'], ['S256'])
        with self.assertRaises(AppError):
            yt.complete({'state': ['unknown'], 'code': ['bad']})
        calls = []
        def fake(url, payload=None, **kw):
            calls.append((url,payload))
            if 'oauth2' in url:
                self.assertEqual(payload['code_verifier'], verifier)
                return {'access_token': 'test-only', 'refresh_token': 'refresh-test', 'expires_in': 3600}
            return {'items': [{'id': CID, 'snippet': {'title': 'Canal de prueba'}, 'contentDetails': {'relatedPlaylists': {'uploads': 'UUtest'}}}]}
        with patch('youtube.request', side_effect=fake):
            self.assertEqual(yt.complete({'state': [state], 'code': ['test-code']}), [CID])
            with self.assertRaises(AppError):
                yt.complete({'state': [state], 'code': ['test-code']})
        self.assertEqual(self.store.get('channel', CID)['mode'], 'owned')

    def test_sync_paginates_and_does_not_call_private_apis_for_public(self):
        yt = YouTube(self.store)
        raw = {'id': CID, 'snippet': {'title': 'Referencia'}, 'contentDetails': {'relatedPlaylists': {'uploads': 'UUtest'}}}
        yt.save_channel(raw, 'public')
        calls = []
        def fake(endpoint, params, cid=None):
            calls.append((endpoint, params))
            if endpoint == 'channels':
                return {'items': [raw]}
            if endpoint == 'playlistItems':
                if params.get('pageToken') == 'second':
                    return {'items': [{'contentDetails': {'videoId': 'v2'}}]}
                return {'items': [{'contentDetails': {'videoId': 'v1'}}], 'nextPageToken': 'second'}
            return {'items': [{'id': i, 'snippet': {'title': i, 'publishedAt': '2026-01-01T00:00:00Z'},
                               'contentDetails': {'duration': 'PT10M'}, 'statistics': {'viewCount': '0'}} for i in params['id'].split(',')]}
        with patch.object(yt, 'data', side_effect=fake), patch.object(yt, 'analytics') as private:
            result = yt.sync(CID, 90, lambda *a: None)
            self.assertEqual(result['videos'], 2)
            private.assert_not_called()
        self.assertEqual(len([x for x in calls if x[0] == 'playlistItems']), 2)
        self.assertEqual(self.store.get('video', 'v1')['statistics']['viewCount'], '0')
        self.assertNotIn('analytics', self.store.get('video', 'v1'))

    def test_public_retention_is_blocked(self):
        self.store.put('channel', CID, {'id': CID, 'mode': 'public'})
        self.store.put('video', 'v', {'id': 'v', 'channel_id': CID})
        with self.assertRaises(AppError):
            YouTube(self.store).retention('v')

    def test_owned_sync_preserves_missing_metrics_and_stores_period(self):
        yt = YouTube(self.store)
        raw = {'id': CID, 'snippet': {'title': 'Propio'}, 'contentDetails': {'relatedPlaylists': {'uploads': 'UUtest'}}}
        yt.save_channel(raw, 'owned')
        def data(endpoint, params, cid=None):
            self.assertEqual(cid, CID)
            if endpoint == 'channels': return {'items': [raw]}
            if endpoint == 'playlistItems': return {'items': [{'contentDetails': {'videoId': 'v1'}}, {'contentDetails': {'videoId': 'v2'}}]}
            return {'items': [{'id': vid, 'snippet': {'title': vid, 'publishedAt': '2026-01-01T00:00:00Z'},
                              'contentDetails': {'duration': 'PT10M'}} for vid in ['v1','v2']]}
        def analytics(cid, start, end, metrics, dimensions=None, video=None):
            if video == 'v1': return {'columnHeaders': [{'name':'views'},{'name':'likes'}], 'rows': [[100,0]]}
            return {'columnHeaders': [{'name':'views'}]}
        with patch.object(yt, 'data', side_effect=data), patch.object(yt, 'analytics', side_effect=analytics):
            yt.sync(CID, 28, lambda *a:None)
        one, two = self.store.get('video','v1'), self.store.get('video','v2')
        self.assertEqual(one['analytics']['metrics']['likes'], 0)
        self.assertEqual(two['analytics']['status'], 'no_data')
        self.assertIsNone(two['analytics']['metrics'])
        self.assertEqual(one['analytics']['period']['days'], 28)
        self.assertEqual(one['analytics']['period'], two['analytics']['period'])

    def test_refresh_uses_client_that_issued_token(self):
        self.store.secret('oauth', {'client_id':'new-client','client_secret':'new-secret'})
        self.store.secret('token:'+CID, {'expires_at':0,'refresh_token':'test-refresh',
                                       'oauth_client':{'client_id':'original-client','client_secret':'original-secret'}})
        with patch('youtube.request', return_value={'access_token':'refreshed','expires_in':3600}) as remote:
            self.assertEqual(YouTube(self.store).token(CID),'refreshed')
            self.assertEqual(remote.call_args.args[1]['client_id'],'original-client')

    def test_uploaded_media_referenced_and_remote_copy_deleted(self):
        self.store.secret('keys', {'gemini_key':'fake'})
        self.store.put('settings','main',{'model':'models/test-model'})
        self.store.put('asset','asset',{'id':'asset','mime':'video/mp4','name':'prueba.mp4','probe':{'duration':600}})
        result={'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':'{"summary":"Revisar la apertura"}'}]}}]}
        with patch.object(Analyst,'upload_remote',return_value={'name':'files/test','uri':'https://generativelanguage.googleapis.com/file-test','state':'ACTIVE'}), patch('analysis.request',side_effect=[result,{}]) as remote:
            output=Analyst(self.store).analyze({'target':'upload','id':'asset'},lambda *a:None)
        self.assertTrue(self.store.get('report',output['report_id']))
        generate=remote.call_args_list[0]
        self.assertEqual(generate.args[1]['contents'][0]['parts'][0]['fileData']['mimeType'],'video/mp4')
        self.assertEqual(remote.call_args_list[1].kwargs['method'],'DELETE')

    def test_context_has_both_ends_and_discloses_sampling(self):
        self.store.put('channel', CID, {'id': CID, 'title': 'Prueba', 'mode': 'owned'})
        for i in range(100):
            self.store.put('video', str(i), {'id': str(i), 'channel_id': CID, 'title': str(i), 'published': f'{i:04}',
                                           'duration': 600, 'statistics': {'viewCount': i}})
        context = history_context(self.store, CID, 600)
        self.assertEqual(context['catalog_videos'], 100)
        self.assertEqual(context['sample_size'], 60)
        self.assertIn('0', [v['id'] for v in context['videos']])
        self.assertIn('99', [v['id'] for v in context['videos']])

    def test_ai_output_saved_without_claiming_prediction(self):
        self.store.secret('keys', {'gemini_key': 'fake'})
        self.store.put('settings', 'main', {'model': 'models/test-model'})
        self.store.put('channel', CID, {'id': CID, 'title': 'Prueba', 'mode': 'public'})
        output = {'candidates': [{'finishReason': 'STOP', 'content': {'parts': [{'text': json.dumps({'summary': 'Faltan datos para decidir.'})}]}}]}
        with patch('analysis.request', return_value=output) as remote:
            result = Analyst(self.store).analyze({'target': 'channel', 'id': CID}, lambda *a: None)
        report = self.store.get('report', result['report_id'])
        self.assertIn('Sin precisión predictiva', report['validation'])
        self.assertEqual(remote.call_count, 1)


class HTTPCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.app = Application(self.temp.name)
        self.server = ThreadingHTTPServer(('127.0.0.1',0), make_handler(self.app))
        self.port = self.server.server_port
        self.app.origin = f'http://127.0.0.1:{self.port}'
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def call(self, path, body=None, headers=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.port)
        conn.request('GET' if body is None else 'POST', path, body, headers or {})
        result = conn.getresponse()
        status, data, heads = result.status, result.read(), dict(result.getheaders())
        conn.close()
        return status, data, heads

    def test_origin_and_csrf(self):
        self.assertEqual(self.call('/api/state')[0], 200)
        self.assertEqual(self.call('/api/state', headers={'Host':'evil.test'})[0], 400)
        self.assertEqual(self.call('/api/settings', b'{}')[0], 400)
        self.assertEqual(self.call('/api/settings', b'{}', {'X-App-Token':self.app.csrf, 'Origin':'https://evil.test'})[0], 400)
        self.assertEqual(self.call('/api/settings', b'{}', {'X-App-Token':self.app.csrf, 'Origin':self.app.origin})[0], 200)

    def test_upload_traversal_and_byte_range(self):
        content=b'fake-file-used-only-with-mocked-probe'
        with patch('app.probe', return_value={'status':'ok','duration':10,'width':320,'height':180}):
            status, data, _ = self.call('/api/upload',content,{'X-App-Token':self.app.csrf, 'X-File-Name':'..%2F..%2Ftest.mp4'})
        self.assertEqual(status,200)
        asset=json.loads(data)
        self.assertEqual(asset['name'],'test.mp4')
        self.assertTrue((Path(self.temp.name)/'uploads'/asset['stored_name']).is_file())
        status, data, heads=self.call('/media/'+asset['id'],headers={'Range':'bytes=3-6'})
        self.assertEqual(status,206)
        self.assertEqual(data,content[3:7])
        self.assertEqual(heads['Content-Range'],f'bytes 3-6/{len(content)}')
        self.assertEqual(self.call('/media/'+asset['id'],headers={'Range':'bytes=999-1000'})[0],416)

    def test_no_analysis_without_explicit_send(self):
        with patch.object(self.app.analyst,'analyze') as model:
            status, _, _=self.call('/api/analyze',json.dumps({'target':'upload','id':'fake'}),{'X-App-Token':self.app.csrf})
            self.assertEqual(status,400)
            model.assert_not_called()

    def test_channel_export_includes_history_but_no_secrets(self):
        self.app.store.put('channel',CID,{'id':CID,'title':'Test','mode':'owned'})
        self.app.store.put('video','v1',{'id':'v1','channel_id':CID})
        self.app.store.secret('token:'+CID,{'access_token':'must-not-be-exported'})
        status,raw,headers=self.call('/api/export-channel?channel='+CID)
        self.assertEqual(status,200)
        data=json.loads(raw)
        self.assertEqual(data['videos'][0]['id'],'v1')
        self.assertNotIn(b'must-not-be-exported',raw)
        self.assertIn('attachment',headers['Content-Disposition'])


if __name__ == '__main__':
    unittest.main()
