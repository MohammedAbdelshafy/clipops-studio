"""Caption review is an authenticated, individual server action."""
from http.client import HTTPConnection
from http.cookies import SimpleCookie
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import Mock, patch

from studio import DeskServer


class CaptionReviewHTTPTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.engine = Mock()
        self.server = DeskServer(0, self.root, self.engine)
        self.addCleanup(self.server.server_close)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.server.shutdown)
        self.path = '/api/projects/' + 'b' * 32 + '/review-caption'

    def request(self, method, path, body=None, headers=None):
        conn = HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            response = conn.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            conn.close()

    def auth(self):
        _, headers, _ = self.request('GET', '/')
        cookies = SimpleCookie(headers['Set-Cookie'])
        cookie = '; '.join(f'{name}={value.value}' for name, value in cookies.items())
        _, _, body = self.request('GET', '/api/session', headers={'Cookie': cookie})
        return {'Cookie': cookie, 'Origin': f'http://127.0.0.1:{self.server.server_port}',
                'X-ClipOps-CSRF': json.loads(body)['csrf'], 'Content-Type': 'application/json'}

    def test_review_route_requires_session_and_one_named_cue(self):
        payload = {'index': 3, 'cue_key': 'a' * 64, 'reviewer': 'Editor'}
        self.assertEqual(self.request('POST', self.path, json.dumps(payload),
                                      {'Content-Type': 'application/json'})[0], 403)
        auth = self.auth()
        for invalid in ({**payload, 'approved': True}, {**payload, 'index': True},
                        {**payload, 'cue_key': 'stale'}, {**payload, 'reviewer': 4}):
            self.assertEqual(self.request('POST', self.path, json.dumps(invalid), auth)[0], 400)
        self.engine.review_caption.assert_not_called()
        with patch('studio.studio_tools.schedule_project_autosave') as autosave:
            self.assertEqual(self.request('POST', self.path, json.dumps(payload), auth)[0], 200)
        self.engine.review_caption.assert_called_once_with(self.root, 'b' * 32, 3, 'a' * 64, 'Editor')
        autosave.assert_called_once()


if __name__ == '__main__':
    unittest.main()
