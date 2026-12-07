"""Plan-Do-See 다이어리 로컬 미리보기 서버. 실행: python server.py

T07부터 자료는 모두 Supabase(로그인한 사용자 본인 것만)에 저장한다.
이 서버는 static/ 화면 파일만 보내 주며, 6번의 로그인 없는 /api(SQLite)는 더 이상 열지 않는다.
(인증 없이 누구나 읽고 쓰던 길이 남지 않도록 라우팅을 지웠다. diary.py·db.py는 6번 기록용으로만 남아 있다.)
"""
import gzip
import os
import socket
import sys
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

STATIC_DIR = Path(__file__).resolve().parent / "static"
JS = "text/javascript; charset=utf-8"
HTML = "text/html; charset=utf-8"
# 이 목록에 있는 파일만 제공한다. (소스 코드나 DB 파일이 노출되지 않도록)
STATIC_FILES = {
    "/": ("login.html", HTML),
    "/login.html": ("login.html", HTML),
    "/index.html": ("index.html", HTML),
    "/account.html": ("account.html", HTML),
    "/observe.html": ("observe.html", HTML),
    "/app.js": ("app.js", JS),
    "/auth.js": ("auth.js", JS),
    "/login.js": ("login.js", JS),
    "/account.js": ("account.js", JS),
    "/observe.js": ("observe.js", JS),
    "/config.js": ("config.js", JS),
    "/pageturn.js": ("pageturn.js", JS),
    "/memo-wind.js": ("memo-wind.js", JS),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/auth.css": ("auth.css", "text/css; charset=utf-8"),
    "/paper.svg": ("paper.svg", "image/svg+xml"),
    "/leather.svg": ("leather.svg", "image/svg+xml"),
    "/fonts/GowunBatang-Regular.ttf": ("fonts/GowunBatang-Regular.ttf", "font/ttf"),
    "/fonts/GowunBatang-Bold.ttf": ("fonts/GowunBatang-Bold.ttf", "font/ttf"),
    "/fonts/GowunBatang-OFL.txt": ("fonts/GowunBatang-OFL.txt", "text/plain; charset=utf-8"),
}
# 외부 접속은 글꼴·화면 효과 라이브러리(jsDelivr)와 Supabase(로그인·자료)만 허용한다.
CSP = (
    "default-src 'self'; script-src 'self' https://cdn.jsdelivr.net; "
    "font-src 'self' https://cdn.jsdelivr.net; connect-src 'self' https://*.supabase.co; "
    "img-src 'self' data: blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)


# 글꼴은 파일이 커서 압축해 보낸다. 압축에 시간이 걸리므로 결과를 보관해 한 번만 압축한다.
@lru_cache(maxsize=None)
def compressed(name):
    return gzip.compress((STATIC_DIR / name).read_bytes(), 6, mtime=0)


class Handler(BaseHTTPRequestHandler):
    server_version = "PlanDoSee"

    def do_GET(self):
        path = urlsplit(self.path).path
        if path not in STATIC_FILES:
            self._send(404, "없는 주소입니다.".encode("utf-8"), "text/plain; charset=utf-8")
            return
        name, content_type = STATIC_FILES[path]
        # 글꼴은 크고 바뀌지 않으므로 브라우저에 보관해 새로고침 때 글자가 깜빡이지 않게 한다.
        cache = "max-age=604800" if content_type.startswith("font/") else "no-store"
        zipped = content_type.startswith("font/") and "gzip" in self.headers.get("Accept-Encoding", "")
        data = compressed(name) if zipped else (STATIC_DIR / name).read_bytes()
        self._send(200, data, content_type, cache, "gzip" if zipped else None)

    def _refuse(self):
        self._send(405, "이 서버는 화면 파일만 제공합니다.".encode("utf-8"), "text/plain; charset=utf-8")

    do_POST = do_PATCH = do_PUT = do_DELETE = _refuse

    def _send(self, status, data, content_type, cache="no-store", encoding=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if encoding:
            self.send_header("Content-Encoding", encoding)
            self.send_header("Vary", "Accept-Encoding")
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CSP)
        self.end_headers()
        self.wfile.write(data)


class Server(ThreadingHTTPServer):
    # Windows에서는 기본 설정(주소 재사용)이면 같은 포트에 서버가 두 개 떠도 오류가 나지 않고,
    # 요청이 이전 서버로 갈 수 있다. 그래서 Windows에서는 포트를 혼자만 쓰도록 잠근다.
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    # 기본값은 이 PC에서만 접속 가능. 외부에 열려면 HOST=0.0.0.0 을 지정한다.
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    try:
        server = Server((host, port), Handler)
    except OSError as error:
        sys.exit(
            f"{port} 포트로 서버를 시작할 수 없습니다. 이미 실행 중인 서버가 있으면 먼저 종료하거나, "
            f"PORT 환경변수로 다른 포트를 지정하세요. ({error})"
        )
    print("자료 저장소: Supabase (static/config.js)")
    print(f"http://{host}:{port}  (종료: Ctrl+C)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
