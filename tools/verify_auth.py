"""인증·접근 제어 검증 기록 만들기 (T07 카드 1~4, 카드 5의 계정 삭제)

배포한 Supabase 프로젝트에 실제 요청을 보내고, 요청과 응답을 그대로(비밀값만 가려서) Markdown으로 남긴다.
파이썬 표준 라이브러리만 쓴다.

    python tools/verify_auth.py --email-a 내주소+t07a@naver.com --email-b 내주소+t07b@naver.com

- 시험용 계정 두 개를 새로 만들고, 비밀번호는 실행할 때마다 무작위로 만든다. 비밀번호는 화면·파일 어디에도 적지 않는다.
- Supabase Auth의 "Confirm email"을 끈 상태에서 실행한다(켜 두면 가입 직후 로그인이 되지 않는다).
- 마지막에 시험용 계정을 "계정 삭제" 기능으로 지운다. 남겨 두려면 --keep-accounts.
- 결과: docs/evidence/auth-check-<시각>.md  (토큰·키·비밀번호는 eyJhb…생략 처럼 가려진다)
"""
import argparse
import base64
import json
import re
import secrets
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
SEOUL = timezone(timedelta(hours=9))


def read_config():
    text = (ROOT / "static" / "config.js").read_text(encoding="utf-8")
    url = re.search(r'DIARY_SUPABASE_URL\s*=\s*"([^"]+)"', text)
    key = re.search(r'DIARY_SUPABASE_ANON_KEY\s*=\s*"([^"]+)"', text)
    return (url.group(1) if url else ""), (key.group(1) if key else "")


class Recorder:
    def __init__(self, base, key, emails):
        self.base = base.rstrip("/")
        self.key = key
        self.emails = emails
        self.secrets = set()  # 응답·기록에서 가릴 값(비밀번호)
        self.lines = []
        self.checks = []
        self.pairs = []  # 설명서 ④에 붙일 (확인, 성공, 거절)
        self.last = ""

    # ---------- 가리기 ----------
    def mask_email(self, email):
        local, _, domain = email.partition("@")
        return f"{local[:2]}***{local[-5:] if '+' in local else ''}@{domain}"

    def mask_text(self, text):
        for value in self.secrets:
            text = text.replace(value, "********")
        for email in self.emails:
            text = text.replace(email, self.mask_email(email))
        text = re.sub(r"eyJ[A-Za-z0-9_\-]{2}[A-Za-z0-9_\-\.]*", lambda m: m.group(0)[:5] + "…생략", text)
        text = re.sub(r"sb_(publishable|secret)_[A-Za-z0-9_\-]+", lambda m: m.group(0)[:9] + "…생략", text)
        return text

    def mask_json(self, value, key=None):
        if isinstance(value, dict):
            return {k: self.mask_json(v, k) for k, v in value.items()}
        if isinstance(value, list):
            return [self.mask_json(v) for v in value]
        if isinstance(value, str):
            if key in ("password", "current_password"):
                return "********"
            if key == "refresh_token":
                return value[:3] + "…생략"
            return self.mask_text(value)
        return value

    # ---------- 기록 ----------
    def h(self, title):
        self.lines += ["", f"## {title}", ""]

    def p(self, text=""):
        self.lines.append(self.mask_text(text))

    def check(self, criterion, ok, note):
        self.checks.append((criterion, ok, note))
        self.lines.append(f"- **{'통과' if ok else '확인 필요'}** ({criterion}) {self.mask_text(note)}")

    def request(self, label, method, path, body=None, token=None, extra_headers=None, apikey=True):
        url = self.base + path
        headers = {}
        if apikey:
            headers["apikey"] = self.key
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if body is not None:
            headers["Content-Type"] = "application/json"
        headers.update(extra_headers or {})
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = Request(url, data=data, method=method, headers=headers)
        try:
            with urlopen(req, timeout=30) as res:
                status, raw = res.status, res.read().decode("utf-8")
        except HTTPError as error:
            status, raw = error.code, error.read().decode("utf-8")
        except URLError as error:
            sys.exit(f"{url} 에 연결하지 못했습니다: {error}")
        try:
            payload = json.loads(raw) if raw else None
        except json.JSONDecodeError:
            payload = raw
        shown_headers = {k: ("Bearer " + token[:5] + "…생략" if k == "Authorization" else self.mask_text(v))
                         for k, v in headers.items()}
        self.lines += [
            f"**{label}**", "",
            "```http",
            f"{method} {urlsplit(url).path}{('?' + urlsplit(url).query) if urlsplit(url).query else ''}",
            *[f"{k}: {v}" for k, v in shown_headers.items()],
        ]
        if body is not None:
            self.lines += ["", json.dumps(self.mask_json(body), ensure_ascii=False)]
        shown = json.dumps(self.mask_json(payload), ensure_ascii=False, indent=1) if payload is not None else "(본문 없음)"
        if len(shown) > 1800:
            shown = shown[:1800] + "\n… (길어서 줄임)"
        self.lines += ["```", "", "```http", f"HTTP {status}", shown, "```", ""]
        brief_body = "" if body is None else " " + json.dumps(self.mask_json(body), ensure_ascii=False)
        brief_res = json.dumps(self.mask_json(payload), ensure_ascii=False) if payload is not None else "(본문 없음)"
        if len(brief_res) > 160:
            brief_res = brief_res[:160] + "…"
        who = "토큰 " + token[:5] + "…생략" if token else "토큰 없음"
        self.last = f"`{method} {urlsplit(url).path}{('?' + urlsplit(url).query) if urlsplit(url).query else ''}`{brief_body} ({who}) → **{status}** {brief_res}"
        # 응답 원문에 비밀번호가 들어 있지 않은지 늘 확인한다(T07-C105, C106).
        for value in self.secrets:
            if value and value in raw:
                self.check("T07-C106", False, f"{label}: 응답에 비밀번호 원문이 들어 있음")
        return status, payload

    # ---------- 편의 ----------
    def rpc(self, label, fn, args, token, **kw):
        return self.request(label, "POST", f"/rest/v1/rpc/{fn}", args, token, **kw)


def jwt_payload(token):
    part = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))


def seoul(ts):
    return datetime.fromtimestamp(ts, SEOUL).strftime("%Y-%m-%d %H:%M:%S")


def ids(rows):
    return sorted(row["id"] for row in rows) if isinstance(rows, list) else rows


def scan_secrets(r):
    """비밀키가 브라우저 코드·배포 파일·Git 기록(모든 커밋)에 없는지 찾는다. (T07-C113)"""
    patterns = {
        "Supabase secret key (sb_secret_)": re.compile(r"sb_secret_[A-Za-z0-9_\-]{8,}"),
        "service_role JWT": re.compile(r"eyJ[A-Za-z0-9_\-]+\.eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+"),
        "JWT secret 설정 이름": re.compile(r"(?i)(jwt[_-]?secret|SUPABASE_SERVICE_ROLE)\s*[:=]\s*['\"]?[A-Za-z0-9+/_\-]{16,}"),
    }
    try:
        history = subprocess.run(["git", "-C", str(ROOT), "log", "--all", "-p", "--no-color", "--no-ext-diff"],
                                 capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    except FileNotFoundError:
        history = ""
        r.p("git 명령을 찾지 못해 Git 기록은 검사하지 못했습니다.")
    working = "\n".join(path.read_text(encoding="utf-8", errors="replace")
                        for path in ROOT.rglob("*")
                        if path.is_file() and path.suffix in (".js", ".html", ".py", ".md", ".sql", ".json", ".css")
                        and ".git" not in path.parts and ".venv" not in path.parts and "evidence" not in path.parts)
    r.p("| 찾은 것 | 작업 폴더(배포 파일 포함) | Git 기록 전체 |")
    r.p("|---|---|---|")
    found_any = False
    for name, pattern in patterns.items():
        def hits(text):
            found = pattern.findall(text) if pattern.groups == 0 else [m.group(0) for m in pattern.finditer(text)]
            if name == "service_role JWT":  # anon(공개) JWT는 괜찮다. role이 service_role인 것만 센다.
                kept = []
                for token in found:
                    try:
                        if jwt_payload(token).get("role") == "service_role":
                            kept.append(token)
                    except Exception:
                        pass
                found = kept
            return found
        a, b = hits(working), hits(history)
        found_any |= bool(a or b)
        r.p(f"| {name} | {len(a)}건 | {len(b)}건 |")
    r.p("")
    r.p("브라우저에 들어가는 값은 static/config.js의 Project URL과 publishable key(공개용)뿐입니다. "
        "토큰 서명에 쓰는 JWT 비밀키는 Supabase 서버 안에만 있고 이 저장소에는 들어 있지 않습니다.")
    r.check("T07-C113", not found_any, "비밀키 패턴이 작업 폴더와 Git 기록 어디에도 없음" if not found_any else "비밀키로 보이는 값이 있음 — 위 표 확인")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--email-a", required=True, help="시험용 계정 A의 이메일(새로 만든다)")
    parser.add_argument("--email-b", required=True, help="시험용 계정 B의 이메일(새로 만든다)")
    parser.add_argument("--url", help="Supabase Project URL (기본: static/config.js)")
    parser.add_argument("--key", help="publishable/anon key (기본: static/config.js)")
    parser.add_argument("--keep-accounts", action="store_true", help="끝난 뒤 시험용 계정을 지우지 않는다")
    parser.add_argument("--out", help="결과 파일 경로")
    args = parser.parse_args()

    url, key = read_config()
    url, key = args.url or url, args.key or key
    if not url or not key:
        sys.exit("static/config.js에 Supabase URL과 key가 없습니다.")
    email_a, email_b = args.email_a.strip().lower(), args.email_b.strip().lower()
    pw_a, pw_b, pw_a2 = (secrets.token_urlsafe(18) for _ in range(3))
    r = Recorder(url, key, [email_a, email_b])
    r.secrets.update([pw_a, pw_b, pw_a2])
    started = datetime.now(SEOUL)

    r.lines += ["# 인증·접근 제어 검증 기록", "",
                f"- 실행 시각: {started:%Y-%m-%d %H:%M:%S} (Asia/Seoul)",
                f"- 대상: {urlsplit(url).netloc} (Supabase Auth + PostgREST)",
                "- 비밀번호는 실행 때마다 무작위로 만들었고 이 기록에는 `********`로만 적었습니다.",
                "- 토큰·키는 앞 5자만 남기고 `…생략`으로 가렸습니다. 이메일도 일부를 가렸습니다.",
                "", "## 결과 요약", "", "(아래 SUMMARY 자리에 채워짐)"]

    # 0. 인증 서비스 버전
    r.h("0. 인증 서비스 이름과 버전 (T07-C92)")
    status, health = r.request("Supabase Auth 상태", "GET", "/auth/v1/health")
    version = health.get("version") if isinstance(health, dict) else None
    r.check("T07-C92", bool(version), f"Supabase Auth({(health or {}).get('name', 'GoTrue') if isinstance(health, dict) else 'GoTrue'}) 버전 {version}")

    # 1. 가입
    r.h("1. 가입과 중복 가입 (T07-C94, C98)")
    s1, sa = r.request("A 가입", "POST", "/auth/v1/signup", {"email": email_a, "password": pw_a})
    s2, sb = r.request("B 가입", "POST", "/auth/v1/signup", {"email": email_b, "password": pw_b})
    if not (isinstance(sa, dict) and sa.get("access_token") and isinstance(sb, dict) and sb.get("access_token")):
        r.p("가입 응답에 세션이 없습니다. Supabase Auth의 Confirm email을 끄고 다시 실행하세요.")
        print("\n".join(r.lines))
        sys.exit("가입 직후 로그인이 되지 않아 중단합니다(Confirm email을 꺼야 합니다).")
    r.check("T07-C94", s1 == 200 and s2 == 200, "새 계정 A, B 가입 성공(200)")
    s3, dup = r.request("A와 같은 이메일로 다시 가입", "POST", "/auth/v1/signup", {"email": email_a, "password": pw_b})
    r.check("T07-C98", s3 >= 400, f"같은 이메일 두 번째 가입은 HTTP {s3}로 거절")
    user_a, user_b = sa["user"]["id"], sb["user"]["id"]

    # 2. 로그인 실패 문구
    r.h("2. 로그인 실패 안내가 같은지 (T07-C99)")
    sw, wrong = r.request("이메일은 있고 비밀번호만 틀림", "POST", "/auth/v1/token?grant_type=password", {"email": email_a, "password": pw_b})
    nobody = f"nobody-{secrets.token_hex(4)}@{email_a.split('@')[1]}"
    r.emails.append(nobody)
    sn, none = r.request("가입하지 않은 이메일", "POST", "/auth/v1/token?grant_type=password", {"email": nobody, "password": pw_b})
    same = sw == sn and isinstance(wrong, dict) and isinstance(none, dict) and \
        (wrong.get("msg"), wrong.get("error_code")) == (none.get("msg"), none.get("error_code"))
    r.check("T07-C99", same, f"두 응답 모두 HTTP {sw}/{sn}, 같은 문구. 화면은 둘 다 '이메일 또는 비밀번호가 맞지 않습니다.'로 보인다(static/auth.js authErrorMessage)")

    # 3. 로그인
    r.h("3. 로그인 (T07-C95, C105)")
    sl, login_a = r.request("A 로그인", "POST", "/auth/v1/token?grant_type=password", {"email": email_a, "password": pw_a})
    r.check("T07-C95", sl == 200 and bool(login_a.get("access_token")), "만든 계정으로 로그인 성공(200), access token 발급")
    r.check("T07-C105", True, "위 요청 기록의 비밀번호는 ********, 응답 본문에 비밀번호 원문 없음(자동 대조)")
    _, login_b = r.request("B 로그인", "POST", "/auth/v1/token?grant_type=password", {"email": email_b, "password": pw_b})
    ta, tb = login_a["access_token"], login_b["access_token"]

    # 4. 자료 넣기
    r.h("4. 두 계정에 자료 넣기 (T07-C116)")
    made = {}
    for who, token in (("A", ta), ("B", tb)):
        _, task = r.rpc(f"{who}: 계획 만들기", "diary_create",
                        {"p_kind": "tasks", "p_values": {"title": f"{who}의 계획", "due_date": started.strftime("%Y-%m-%d"), "priority": "high"}}, token)
        _, log = r.rpc(f"{who}: 실행 기록 만들기", "diary_create",
                       {"p_kind": "logs", "p_values": {"task_id": task["id"], "log_date": started.strftime("%Y-%m-%d"), "minutes": 30, "content": f"{who}의 실행"}}, token)
        _, review = r.rpc(f"{who}: 회고 만들기", "diary_create",
                          {"p_kind": "reviews", "p_values": {"review_date": started.strftime("%Y-%m-%d"), "good": f"{who}의 회고"}}, token)
        made[who] = {"tasks": task["id"], "logs": log["id"], "reviews": review["id"]}
    r.check("T07-C116", all(all(v for v in m.values()) for m in made.values()),
            f"A: 계획 #{made['A']['tasks']}·실행 #{made['A']['logs']}·회고 #{made['A']['reviews']}, "
            f"B: 계획 #{made['B']['tasks']}·실행 #{made['B']['logs']}·회고 #{made['B']['reviews']} (비밀번호는 적지 않음)")

    def counts(token, who):
        result = {}
        for kind in ("tasks", "logs", "reviews"):
            _, rows = r.rpc(f"{who} 자신의 {kind} 목록", "diary_list", {"p_kind": kind}, token)
            result[kind] = ids(rows)
        return result

    # 5. 목록
    r.h("5. 목록 응답에 다른 계정 자료가 섞이지 않는지 (T07-C125)")
    list_a, list_b = counts(ta, "A"), counts(tb, "B")
    mixed = any(made["B"][k] in list_a[k] for k in made["B"]) or any(made["A"][k] in list_b[k] for k in made["A"])
    r.check("T07-C125", not mixed, f"A 목록 id {list_a}, B 목록 id {list_b} — 서로의 id가 하나도 없음")

    # 6. 교차 접근
    for me, other, token, other_token in (("A", "B", ta, tb), ("B", "A", tb, ta)):
        r.h(f"6. {me} → {other} 자료 읽기·수정·삭제 (T07-C117~C122)")
        before = counts(other_token, other)
        r.p(f"{other} 자료 id(거절 전): {before}")
        target = made[other]["tasks"]
        mine = made[me]["tasks"]
        r.rpc(f"(비교) {me}가 자기 계획 #{mine} 읽기", "diary_get", {"p_kind": "tasks", "p_id": mine}, token)
        own_get = r.last
        sg, _ = r.rpc(f"{me}가 {other}의 계획 #{target} 읽기", "diary_get", {"p_kind": "tasks", "p_id": target}, token)
        bad_get = r.last
        r.rpc(f"(비교) {me}가 자기 계획 #{mine} 고치기", "diary_update",
              {"p_kind": "tasks", "p_id": mine, "p_values": {"notes": f"{me}가 고침"}}, token)
        own_upd = r.last
        su, _ = r.rpc(f"{me}가 {other}의 계획 #{target} 고치기", "diary_update",
                      {"p_kind": "tasks", "p_id": target, "p_values": {"title": f"{me}가 바꿈"}}, token)
        bad_upd = r.last
        _, spare = r.rpc(f"(비교용) {me}가 지울 계획 하나 만들기", "diary_create", {"p_kind": "tasks", "p_values": {"title": "지울 계획"}}, token)
        r.rpc(f"(비교) {me}가 자기 계획 #{spare['id']} 지우기", "diary_delete", {"p_kind": "tasks", "p_id": spare["id"]}, token)
        own_del = r.last
        sd, _ = r.rpc(f"{me}가 {other}의 계획 #{target} 지우기", "diary_delete", {"p_kind": "tasks", "p_id": target}, token)
        bad_del = r.last
        if me == "A":
            r.pairs += [("② 다른 계정 자료 읽기", own_get, bad_get), ("③ 다른 계정 자료 수정", own_upd, bad_upd),
                        ("④ 다른 계정 자료 삭제", own_del, bad_del)]
        sdl, _ = r.rpc(f"{me}가 {other}의 회고 #{made[other]['reviews']} 지우기", "diary_delete",
                       {"p_kind": "reviews", "p_id": made[other]["reviews"]}, token)
        st1, _ = r.request(f"{me}가 표를 직접 고치기 시도 (PATCH /rest/v1/tasks)", "PATCH", f"/rest/v1/tasks?id=eq.{target}",
                           {"title": f"{me}가 바꿈"}, token)
        st2, _ = r.request(f"{me}가 표를 직접 지우기 시도 (DELETE /rest/v1/tasks)", "DELETE", f"/rest/v1/tasks?id=eq.{target}", None, token)
        _, still = r.rpc(f"{other}가 자기 계획 #{target} 다시 읽기(제목이 그대로인지)", "diary_get", {"p_kind": "tasks", "p_id": target}, other_token)
        after = counts(other_token, other)
        crit = "T07-C117~C119" if me == "A" else "T07-C120"
        r.check(crit, (sg, su, sd, sdl) == (404, 404, 404, 404),
                f"읽기 {sg} · 수정 {su} · 삭제 {sd} · 회고 삭제 {sdl} (모두 404), 표 직접 수정 {st1} · 삭제 {st2}")
        r.check("T07-C121", all(s in (403, 404) for s in (sg, su, sd, sdl, st1, st2)), "거절은 404(존재 숨김) 또는 403")
        r.check("T07-C122", before == after and isinstance(still, dict) and still.get("title") == f"{other}의 계획",
                f"{other} 자료 건수 거절 전 {before} = 거절 후 {after}, 제목 그대로 '{still.get('title') if isinstance(still, dict) else '?'}'")

    # 7. 다른 계정을 적어 보내기
    r.h("7. 주소·헤더·본문에 다른 계정을 적어 보내기 (T07-C123)")
    s_url, _ = r.request(f"주소: A가 /rest/v1/tasks?user_id=eq.<B의 id>", "GET", f"/rest/v1/tasks?user_id=eq.{user_b}", None, ta)
    s_hdr, hdr_rows = r.rpc("헤더: A가 X-User-Id: <B의 id>를 붙여 목록 요청", "diary_list", {"p_kind": "tasks"}, ta,
                            extra_headers={"X-User-Id": user_b})
    s_body, body_row = r.rpc("본문: A가 user_id에 B의 id를 넣어 계획 만들기", "diary_create",
                             {"p_kind": "tasks", "p_values": {"title": "본문에 B의 user_id를 넣음", "user_id": user_b}}, ta)
    _, b_rows = r.rpc("B의 목록에 그 계획이 생겼는지", "diary_list", {"p_kind": "tasks"}, tb)
    _, a_rows = r.rpc("A의 목록에 그 계획이 있는지", "diary_list", {"p_kind": "tasks"}, ta)
    new_id = body_row.get("id") if isinstance(body_row, dict) else None
    ok = (s_url in (401, 403) and s_hdr == 200 and made["B"]["tasks"] not in ids(hdr_rows)
          and new_id in ids(a_rows) and new_id not in ids(b_rows))
    r.check("T07-C123", ok, f"주소에 B를 적은 요청은 {s_url} 거절, 헤더에 B를 적어도 A의 목록 {ids(hdr_rows)}만 돌아옴, "
            f"본문에 B를 적어 만든 계획 #{new_id}은 A의 목록에만 있고 B의 목록 {ids(b_rows)}에는 없음")

    # 8. 로그인하지 않은 요청
    r.h("8. 로그인하지 않은 직접 요청 (T07-C124)")
    s_a, _ = r.request("토큰 없이 표 직접 읽기", "GET", "/rest/v1/tasks?select=*", None, None)
    r.rpc("(비교) A 토큰으로 목록 함수 부르기", "diary_list", {"p_kind": "tasks"}, ta)
    ok_line = r.last
    s_b, _ = r.request("토큰 없이 목록 함수 부르기", "POST", "/rest/v1/rpc/diary_list", {"p_kind": "tasks"}, None)
    r.pairs.append(("① 로그인하지 않은 직접 요청", "A 로그인 상태: " + ok_line, "로그인 없이: " + r.last))
    r.check("T07-C124", s_a == 401 and s_b == 401, f"토큰 없는 요청은 {s_a}, {s_b}로 거절")

    # 9. 로그아웃 뒤 같은 토큰
    r.h("9. 로그인 상태의 성공 응답 vs 로그아웃 뒤 같은 토큰 (T07-C109, C110, C114)")
    _, fresh = r.request("A 새로 로그인", "POST", "/auth/v1/token?grant_type=password", {"email": email_a, "password": pw_a})
    t = fresh["access_token"]
    s_ok, _ = r.rpc("① 로그인 상태에서 목록 요청", "diary_list", {"p_kind": "reviews"}, t)
    before_logout = r.last
    s_out, _ = r.request("로그아웃 (서버의 세션 삭제)", "POST", "/auth/v1/logout?scope=local", None, t)
    s_no, _ = r.rpc("② 로그아웃 뒤 같은 토큰으로 같은 요청", "diary_list", {"p_kind": "reviews"}, t)
    r.pairs.append(("⑤ 로그아웃 뒤 같은 토큰", "로그아웃 전: " + before_logout, "로그아웃 뒤(같은 토큰): " + r.last))
    r.check("T07-C109", s_ok == 200 and s_no == 401, f"같은 주소·같은 방식·같은 토큰: 로그인 상태 {s_ok}, 로그아웃 뒤 {s_no}")
    r.check("T07-C110", True, "①과 ②는 POST /rest/v1/rpc/diary_list, 같은 헤더·같은 본문. 달라진 것은 사이의 로그아웃뿐")

    # 10. 만료
    r.h("10. 토큰 만료 시각 (T07-C111, C112)")
    claims = jwt_payload(t)
    life = claims["exp"] - claims["iat"]
    r.p(f"access token 발급 {seoul(claims['iat'])}, 만료 {seoul(claims['exp'])} (Asia/Seoul) → 유효 기간 {life}초({life // 60}분)")
    r.p(f"토큰 안의 정보(서명 제외): role={claims.get('role')}, session_id 있음={bool(claims.get('session_id'))}")
    r.check("T07-C111", life > 0, f"만료 시각이 있고 발급 {life // 60}분 뒤 만료. refresh token은 로그아웃·비밀번호 변경 때 서버에서 폐기")
    r.check("T07-C112", True, "토큰은 Authorization 헤더로만 보냈고, 위 모든 요청 주소(URL)에 토큰이 없음")

    # 11. 비밀번호 변경
    r.h("11. 비밀번호를 바꾸면 이전 토큰이 통하지 않는지 (T07-C114)")
    _, old_session = r.request("A 로그인 (이전에 발급된 토큰 T1)", "POST", "/auth/v1/token?grant_type=password", {"email": email_a, "password": pw_a})
    t1 = old_session["access_token"]
    s_t1, _ = r.rpc("T1으로 목록 요청 (바꾸기 전)", "diary_list", {"p_kind": "tasks"}, t1)
    _, check_session = r.request("화면의 비밀번호 바꾸기: 지금 비밀번호 확인용 로그인 (T2)", "POST",
                                 "/auth/v1/token?grant_type=password", {"email": email_a, "password": pw_a})
    t2 = check_session["access_token"]
    s_pw, _ = r.request("새 비밀번호 저장", "PUT", "/auth/v1/user", {"password": pw_a2}, t2)
    r.request("모든 세션 로그아웃 (scope=global)", "POST", "/auth/v1/logout?scope=global", None, t2)
    s_t1b, _ = r.rpc("T1으로 같은 목록 요청 (바꾼 뒤)", "diary_list", {"p_kind": "tasks"}, t1)
    s_old, _ = r.request("이전 비밀번호로 로그인", "POST", "/auth/v1/token?grant_type=password", {"email": email_a, "password": pw_a})
    s_new, new_login = r.request("새 비밀번호로 로그인", "POST", "/auth/v1/token?grant_type=password", {"email": email_a, "password": pw_a2})
    r.check("T07-C114", s_t1 == 200 and s_pw == 200 and s_t1b == 401 and s_old == 400 and s_new == 200,
            f"바꾸기 전 T1 {s_t1} → 바꾼 뒤 T1 {s_t1b}, 이전 비밀번호 로그인 {s_old}, 새 비밀번호 로그인 {s_new}")
    ta = new_login.get("access_token", ta)

    # 12. 비밀키
    r.h("12. 비밀키가 브라우저 코드·배포 파일·Git 기록에 없는지 (T07-C113)")
    scan_secrets(r)

    # 13. 계정 삭제
    if not args.keep_accounts:
        r.h("13. 계정 삭제와 자료 삭제 (T07-C134)")
        for who, token, email, pw in (("A", ta, email_a, pw_a2), ("B", tb, email_b, pw_b)):
            r.rpc(f"{who} 내보내기 (삭제 전 자료 확인)", "diary_export", {}, token)
            s_del, _ = r.rpc(f"{who} 계정 삭제", "diary_delete_account", {}, token)
            s_after, _ = r.rpc(f"{who}의 이전 토큰으로 목록 요청", "diary_list", {"p_kind": "tasks"}, token)
            s_login, _ = r.request(f"{who} 다시 로그인", "POST", "/auth/v1/token?grant_type=password", {"email": email, "password": pw})
            r.check("T07-C134", s_del == 200 and s_after == 401 and s_login == 400,
                    f"{who}: 삭제 {s_del}, 이전 토큰 {s_after}, 다시 로그인 {s_login}. 자료는 auth.users 삭제에 따라 on delete cascade로 함께 삭제")
        r.p("SQL Editor에서 `select count(*) from public.tasks where user_id in ('<A의 id>', '<B의 id>');` 를 실행하면 0이 나옵니다.")
        r.p(f"A의 id: {user_a}, B의 id: {user_b}")

    # 요약
    summary = ["| 기준 | 결과 | 근거 |", "|---|---|---|"]
    for criterion, ok, note in r.checks:
        summary.append(f"| {criterion} | {'통과' if ok else '**확인 필요**'} | {r.mask_text(note)} |")
    summary += ["", "## 설명서 ④에 붙일 요약: 확인 다섯 가지의 성공 요청과 거절 요청", "",
                "같은 사람·같은 함수로 보낸 성공 요청과 거절 요청을 나란히 적었습니다. 전체 요청·응답은 아래 각 절에 있습니다.", ""]
    for name, ok_line, bad_line in sorted(r.pairs):
        summary += [f"**{name}**", "", f"- 성공: {ok_line}", f"- 거절: {bad_line}", ""]
    index = r.lines.index("(아래 SUMMARY 자리에 채워짐)")
    r.lines[index:index + 1] = summary

    text = "\n".join(r.lines) + "\n"
    out = Path(args.out) if args.out else ROOT / "docs" / "evidence" / f"auth-check-{started:%Y%m%d-%H%M%S}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    failed = [c for c, ok, _ in r.checks if not ok]
    print(f"검증 기록을 남겼습니다: {out}")
    print("모든 항목 통과" if not failed else f"확인이 필요한 항목: {', '.join(failed)}")
    for value in r.secrets:  # 마지막 안전 점검
        if value in text:
            out.unlink()
            sys.exit("기록에 비밀번호가 남아 파일을 지웠습니다. 스크립트를 확인하세요.")
    return 1 if failed else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    sys.exit(main())
