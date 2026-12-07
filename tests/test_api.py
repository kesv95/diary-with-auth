"""로컬 미리보기 서버 검증. 실행: python -m unittest discover -s tests -v

T07부터 자료는 Supabase(로그인한 본인 것만)에 있고, server.py는 화면 파일만 보낸다.
6번의 로그인 없는 /api가 다시 열리지 않았는지, 첫 화면이 로그인 화면인지, 비밀키가 화면 파일에 없는지 확인한다.
인증·접근 제어 자체의 검증은 tools/verify_auth.py가 실제 Supabase에 요청을 보내 기록한다.
"""
import base64
import json
import os
import re
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class StaticServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = free_port()
        env = {**os.environ, "PORT": str(cls.port), "HOST": "127.0.0.1"}
        cls.proc = subprocess.Popen([sys.executable, str(ROOT / "server.py")], env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        for _ in range(50):
            try:
                with socket.create_connection(("127.0.0.1", cls.port), timeout=0.2):
                    return
            except OSError:
                time.sleep(0.1)
        raise RuntimeError("서버가 시작되지 않았습니다.")

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(5)
        cls.proc.stdout.close()
        cls.proc.stderr.close()

    def get(self, path, method="GET", body=None):
        req = Request(f"http://127.0.0.1:{self.port}{path}", method=method, data=body,
                      headers={"Content-Type": "application/json"} if body else {})
        try:
            with urlopen(req, timeout=5) as res:
                return res.status, res.read().decode("utf-8"), dict(res.headers)
        except HTTPError as error:
            return error.code, error.read().decode("utf-8"), dict(error.headers)

    def test_first_screen_is_login(self):
        status, body, headers = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn('id="login-form"', body)
        self.assertIn("connect-src 'self' https://*.supabase.co", headers["Content-Security-Policy"])

    def test_diary_page_requires_login(self):
        status, body, _ = self.get("/index.html")
        self.assertEqual(status, 200)
        self.assertIn('data-auth="required"', body)
        self.assertIn('<script src="auth.js"></script>', body)

    def test_old_api_is_closed(self):
        for path in ("/api/tasks", "/api/logs", "/api/reviews", "/api/day?date=2026-12-07"):
            self.assertEqual(self.get(path)[0], 404, path)
        self.assertEqual(self.get("/api/tasks", "POST", b'{"title":"x"}')[0], 405)
        self.assertEqual(self.get("/api/tasks/1", "DELETE")[0], 405)

    def test_source_files_are_not_served(self):
        for path in ("/server.py", "/../server.py", "/supabase/schema.sql", "/data/diary.db"):
            self.assertEqual(self.get(path)[0], 404, path)


class SecretTest(unittest.TestCase):
    def test_no_secret_key_in_browser_files(self):
        for path in (ROOT / "static").glob("*.js"):
            text = path.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"sb_secret_[A-Za-z0-9_\-]{8,}", path.name)
            for token in re.findall(r"eyJ[A-Za-z0-9_\-]+\.(eyJ[A-Za-z0-9_\-]+)\.[A-Za-z0-9_\-]+", text):
                claims = json.loads(base64.urlsafe_b64decode(token + "=" * (-len(token) % 4)))
                self.assertNotEqual(claims.get("role"), "service_role", path.name)


if __name__ == "__main__":
    unittest.main()
