# 인증 구현 설명서 (T07)

> 【채우기】 표시가 있는 곳은 배포한 프로젝트에서 직접 확인한 값으로 바꿔 적습니다.
> 검증 기록은 `python tools/verify_auth.py …`가 만든 `docs/evidence/auth-check-*.md`에서 옮깁니다.
> 비밀번호·토큰·키는 원문을 적지 않습니다(예: `eyJhb…생략`). 심사용으로 실제 계정의 비밀번호를 적지 않습니다.

## 제출 정보

- 결과물: https://kesv95.github.io/diary-with-auth/ (첫 화면 = 로그인 화면, 계정 없이 열림)
- 소스: https://github.com/kesv95/diary-with-auth
- 이어서 사용한 T06 결과: 【채우기: T06 최종 제출 주소(https://kesv95.github.io/Diary/, https://github.com/kesv95/Diary)와 commit】
  - 참고: 이 작업을 시작할 때 `main`의 마지막 commit은 `610ea14455d6b135083523db102ef4aa45982fc3` ("Move Plan Do See navigation into manage dialog")입니다. T06 제출 commit과 같은지 확인하고, T07 commit들은 그 위에 쌓습니다(T07-C77, C78).

## 짧은 확인 방법

1. **어디로 가나요**: 새 시크릿 창에서 https://kesv95.github.io/diary-with-auth/ → 로그인 화면이 열립니다.
2. **세 단계 안에 무엇을 하나요**: ① `가입` 탭에서 아무 이메일 형식 주소와 8자 이상 비밀번호로 가입 → ② 다이어리에서 계획 하나를 저장 → ③ 머리말의 `로그아웃`을 누른 뒤 주소창에 `…/diary-with-auth/static/index.html#plan`을 직접 엽니다.
3. **무엇이 보이면 통과인가요**: ②에서 내가 쓴 계획만 보이고, ③에서 다이어리 대신 "로그인이 필요합니다." 문구가 있는 로그인 화면이 나옵니다.
4. **안 될 때는 무엇이 보이나요**: 가입 직후 "가입 확인 메일을 보냈습니다"가 보이면 Supabase의 Confirm email이 켜져 있는 것이고, 다이어리 상단에 "로그인이 끝났습니다"가 보이며 로그인 화면으로 돌아가면 토큰이 만료·무효화된 것입니다.

---

## ① 무엇으로 붙였나

| 항목 | 내용 |
|---|---|
| 구현 방식 | **인증 서비스**: Supabase Auth — 이메일·비밀번호 가입과, Google·GitHub·카카오 계정 로그인(OAuth 2.0 + PKCE) |
| 이름·버전 | Supabase Auth (GoTrue) 【채우기: 검증 기록 0절의 `version` 값, 예: v2.xxx.x】 |
| 화면 쪽 | 라이브러리 없이 `fetch`로 Supabase Auth REST API를 직접 부름 (`static/auth.js`). 소셜 로그인은 `/auth/v1/authorize`로 보내고, 돌아온 일회용 코드를 `/auth/v1/token?grant_type=pkce`로 토큰과 바꿈 |
| 비밀번호 저장 | 이메일 가입: Supabase Auth가 **bcrypt**로 해시해 `auth.users.encrypted_password`에 저장 (직접 만든 해시 코드 없음). 소셜 가입: 이 서비스에는 비밀번호가 아예 없고(`encrypted_password` 비어 있음) 각 제공자가 인증 |
| 로그인 유지 | **토큰** 방식: access token(JWT, 1시간) + refresh token. 요청마다 서버가 토큰 속 세션이 아직 살아 있는지 확인 |
| 접근 제어 | Postgres 함수 `diary_*`(`supabase/schema.sql`)가 요청마다 `auth.uid()`로 소유자를 확인. 표 직접 접근 권한은 회수, RLS는 2차 방어 |

## ② 왜 그걸 골랐나

- **고른 이유**: 결과물이 GitHub Pages(서버 코드를 돌릴 수 없음)에 있고 6번 자료가 이미 Supabase Postgres에 있어서, 같은 프로젝트의 Supabase Auth를 쓰면 토큰의 사용자 id(`auth.uid()`)를 DB 함수에서 바로 소유자 확인에 쓸 수 있기 때문입니다. 비밀번호 해시·솔트·토큰 서명을 직접 만들지 않고, 널리 쓰이는 서비스에 맡길 수 있다는 점도 컸습니다.
- **함께 검토했지만 고르지 않은 방법**
  - **직접 구현** (Python `server.py`에 `hashlib.scrypt` + 서버 세션 쿠키): GitHub Pages에서는 Python 서버를 돌릴 수 없어 따로 서버를 빌려야 하고, 비밀번호 저장과 세션 관리를 내가 책임져야 해서 고르지 않았습니다.
  - **supabase-js 라이브러리**: 토큰 갱신을 자동으로 해 주지만, 기존 코드가 `fetch`로 되어 있고 외부 스크립트가 하나 더 늘어나며, 토큰을 어디에 어떻게 두는지 직접 보여 주기 어려워 고르지 않았습니다.
  - **Firebase Auth·Auth0 같은 다른 인증 서비스**: 자료가 Supabase Postgres에 있어서, 다른 회사 토큰을 DB의 소유자 확인과 잇는 설정이 더 복잡해 고르지 않았습니다.
- **소셜 로그인을 더한 이유**: 비밀번호를 하나 더 만들지 않아도 되고, 이 다이어리가 비밀번호를 아예 보관하지 않는 계정이 생기기 때문입니다. Supabase Auth가 Google·GitHub·카카오를 같은 방식으로 지원해서, 어느 방식으로 들어와도 같은 `auth.uid()`와 같은 접근 제어 함수를 탑니다.
- **PKCE를 쓴 이유**: 기본(implicit) 방식은 돌아올 때 access token이 주소(`#access_token=…`)에 붙어 방문 기록·화면 공유로 새어 나갈 수 있습니다. PKCE는 주소에 일회용 코드만 붙고, 그 코드는 이 탭에만 있는 `code_verifier` 없이는 토큰으로 바꿀 수 없습니다. 코드도 받자마자 주소에서 지웁니다(T07-C112).
- **bcrypt를 쓴 이유**: Supabase Auth가 기본으로 쓰는 비밀번호 전용 해시이고, 계정마다 무작위 솔트를 자동으로 붙이며, 일부러 느리게 만들어(cost 10) 해시를 훔쳐도 대입해 보기 어렵게 하기 때문입니다.

## ③ 어디를 어떻게 고쳤나

### 네 흐름이 지나는 소스

| 흐름 | 지나는 곳 |
|---|---|
| **가입** | `static/login.html` `#signup-form` → `static/login.js` `signupForm` submit(109줄) → `static/auth.js` `signUp()`(101줄) → `POST /auth/v1/signup` (Supabase Auth가 bcrypt로 저장, 같은 이메일이면 422) → `save()`가 토큰을 localStorage에 저장 → `index.html` |
| **소셜 로그인** | `static/login.html` `button.social` → `static/login.js` 클릭 처리 → `static/auth.js` `startOAuth()`(167줄): `code_verifier`를 sessionStorage에 두고 SHA-256 값만 붙여 `GET /auth/v1/authorize?provider=…&code_challenge=…` → 제공자 로그인 → Supabase가 `login.html?code=…`로 돌려보냄 → `login.js` `start()`(53줄) → `auth.js` `finishOAuth()`(183줄): 주소의 code를 지우고 `POST /auth/v1/token?grant_type=pkce` → `save()` → 원래 화면 |
| **로그인** | `static/login.js` `loginForm` submit(97줄) → `static/auth.js` `signIn()`(95줄) → `POST /auth/v1/token?grant_type=password` → 실패 문구는 `authErrorMessage()`(57~62줄)가 이메일 없음·비밀번호 틀림을 구분하지 않고 하나로 바꿈 → `save()` → 원래 열려던 화면(`safeNext`로 허용 목록만) |
| **로그아웃** | `static/index.html` `#logout-button` → `static/app.js` 클릭 처리(22줄) → `static/auth.js` `signOut()`(126줄) → `POST /auth/v1/logout?scope=local` (서버의 `auth.sessions` 행 삭제) → 브라우저 토큰 삭제 → `login.html?reason=logout` |
| **자료 조회** | `static/index.html`의 `<html data-auth="required">` + `auth.js` 맨 아래(282줄~): 저장된 세션이 없으면 그리기 전에 로그인 화면으로 → `static/app.js` `loadTasks()`(327줄) → `supabaseApi()`(117줄) → `listOf()`(18줄) → `static/auth.js` `rpc()`(222줄)가 `Authorization: Bearer` 붙여 `POST /rest/v1/rpc/diary_list` → `supabase/schema.sql` `diary_list`(477줄) → `diary_require_session`(408줄, 세션 없으면 401) → `where t.user_id = $1`(490줄) → 401이 오면 `rpc()`가 토큰을 지우고 로그인 화면으로 |

### 바꾸거나 새로 만든 파일

| 파일 | 변경 |
|---|---|
| `supabase/schema.sql` | 표마다 `user_id`(→ `auth.users`, 계정 삭제 시 함께 삭제), 소유자 강제 트리거, 표 권한 회수, RLS 정책, 접근 제어 함수 `diary_*`, 5일 관찰 표 3개 |
| `supabase/migrate_t06_to_owner.sql` | 새 파일. 6번 기록(소유자 없음)을 내 계정으로 이관 |
| `static/auth.js` | 새 파일. 가입·로그인·로그아웃·토큰 갱신·비밀번호 변경·로그인 확인·자료 요청 |
| `static/login.html`, `login.js` | 새 파일. 로그인·가입 화면, 소셜 로그인 버튼과 돌아온 코드 처리 |
| `static/account.html`, `account.js` | 새 파일. 내보내기, 비밀번호 바꾸기(이메일 계정만), 계정 삭제 |
| `static/observe.html`, `observe.js` | 새 파일. 5일 관찰 |
| `static/app.js` | 자료 요청을 표 직접 호출에서 `diary_*` 함수 호출로 바꿈, 로그인 없는 로컬 API 경로 삭제, 로그아웃 버튼 |
| `static/index.html` | 로그인 확인(`data-auth`, `auth.js`), 머리말 계정 줄 |
| `index.html` | 첫 화면을 로그인 화면으로 |
| `server.py` | 6번의 로그인 없는 `/api` 라우팅 삭제, 화면 파일만 제공, CSP 갱신 |
| `tools/verify_auth.py`, `tests/test_api.py` | 검증 기록 스크립트, 로컬 서버 테스트 |

### 6번 기록 이관 (T07-C100)

【채우기: `migrate_t06_to_owner.sql` 실행 결과 두 표. 이메일은 `ke***@naver.com`처럼 가려 적습니다.】

```
email            | tasks | logs | reviews
ke***@naver.com  |   ?   |  ?   |   ?
tasks_without_owner | logs_without_owner | reviews_without_owner
                  0 |                  0 |                     0
```

### 비밀번호 저장 (카드 2)

- 방법: **bcrypt** (Supabase Auth 내부, 직접 만든 코드 없음 — T07-C107)
- 저장된 모습: 시험용 계정 두 개를 **같은 비밀번호로** 화면에서 가입한 뒤 SQL Editor에서 실행합니다.

```sql
select email, encrypted_password from auth.users where email in ('시험a@…', '시험b@…');
```

【채우기: 결과 두 줄을 그대로 붙입니다. 예시 형식: `$2a$10$` + 솔트 22자 + 해시 31자】

```
email          | encrypted_password
te***a@…       | $2a$10$………………
te***b@…       | $2a$10$………………
```

- 같은 비밀번호인데 두 값이 다른 이유: bcrypt가 계정마다 무작위 솔트(값의 `$2a$10$` 뒤 22자)를 만들어 함께 해시하기 때문입니다(T07-C104).
- 입력한 글자가 저장값에 보이지 않습니다(T07-C103). 로그인 요청·응답 기록(검증 기록 3절)에도 비밀번호 원문이 없습니다(T07-C105). 화면은 비밀번호를 `type="password"` 칸에서만 받고 저장·console 출력을 하지 않으며, 오류 문구에도 넣지 않습니다. 【채우기: Supabase 대시보드 Logs → Auth에서 로그인 요청 줄을 열어 비밀번호가 없는지 확인한 결과】 (T07-C106)

### 세션·토큰 (카드 3)

- 식별 방식: **토큰**. 로그인하면 Supabase Auth가 access token(JWT)과 refresh token을 줍니다. 화면은 요청마다 `Authorization: Bearer <access token>` 헤더로 보냅니다(T07-C108).
- 만료: access token은 발급 **3600초(1시간)** 뒤 만료(`exp`), 만료 60초 전부터 refresh token으로 새로 받습니다. 【채우기: 검증 기록 10절의 발급·만료 시각】 (T07-C111)
- 무효화: JWT는 서명만 맞으면 만료 전까지 통하는 값이라, 로그아웃해도 복사해 둔 토큰이 통할 수 있습니다. 그래서 `diary_session_ok()`(schema.sql 360줄)가 토큰 안의 `session_id`가 `auth.sessions`에 아직 있는지 매번 확인합니다. 로그아웃(`/logout`)과 비밀번호 변경(새 비밀번호 저장 후 `scope=global` 로그아웃)은 그 행을 지우므로, 이전 토큰은 바로 401입니다(T07-C114).
- 토큰 위치: 브라우저 localStorage(`diary.session`)에만 두고 URL에 넣지 않습니다(T07-C112). 이메일 확인 링크(토큰이 주소에 붙는 방식)도 쓰지 않습니다.
- 비밀키: 토큰 서명용 JWT secret은 Supabase 서버 안에만 있고, 브라우저에 가는 값은 Project URL과 publishable key(공개용)뿐입니다. 검증 기록 12절에서 작업 폴더와 Git 기록 전체에 `sb_secret_`·service_role JWT·JWT secret 패턴이 없음을 확인했습니다(T07-C113).

### 접근 제어 (카드 4) — 거절을 만드는 소스 위치 (T07-C126)

| 거절 | 위치 |
|---|---|
| 로그인 안 함 → 401 | `schema.sql` 401~403줄: 표 권한을 anon·authenticated에서 회수 / 함수 실행 권한은 authenticated만 (파일 끝 `revoke`·`grant`) |
| 로그아웃·비밀번호 변경 뒤 토큰 → 401 | `schema.sql` `diary_session_ok`(360줄, 378줄의 `auth.sessions` 확인) → `diary_require_session`(417줄 `PT401`) |
| 남의 자료 읽기 → 404 | `schema.sql` `diary_get` 509줄 `where t.id = $1 and t.user_id = $2`, 512줄 `PT404` |
| 남의 자료 수정 → 404 | `schema.sql` `diary_update` 571줄 `where t.id = $2 and t.user_id = $3`, 574줄 `PT404` |
| 남의 자료 삭제 → 404 | `schema.sql` `diary_delete` 610줄 `where t.id = $1 and t.user_id = $2`, 613줄 `PT404` |
| 목록에 남의 자료 → 없음 | `schema.sql` `diary_list` 490줄 `where t.user_id = $1` |
| 본문에 남의 user_id → 무시 | `schema.sql` `diary_set_owner`(204줄): 소유자를 `auth.uid()`로 덮어씀, `diary_columns`(441줄)에 `user_id` 없음 |
| 남의 할 일에 실행 기록 붙이기 → 409 | `schema.sql` `do_logs_task_owner_fk`: `(task_id, user_id)` → `tasks(id, user_id)` |

조건에 소유자가 들어 있어 남의 행은 애초에 수정·삭제 대상이 되지 않으므로, 거절할 때 앞서 바뀌는 자료가 없습니다(T07-C122).

## ④ 안 열리는 것을 확인한 기록

- 계정 두 개(A, B)를 새로 만들어 각각 계획·실행 기록·회고를 넣었습니다. 비밀번호는 적지 않습니다(T07-C116).
- 【채우기: 검증 기록의 "결과 요약" 표를 붙입니다.】

### 확인 다섯 가지: 성공 요청과 거절 요청

【채우기: 검증 기록의 "설명서 ④에 붙일 요약"을 그대로 붙입니다. ① 로그인하지 않은 직접 요청 ② 다른 계정 자료 읽기 ③ 수정 ④ 삭제 ⑤ 로그아웃 뒤 같은 토큰】

### 그 밖의 거절 기록 (검증 기록에서 옮김)

- 반대 방향(B → A) 읽기·수정·삭제: 검증 기록 6절 두 번째 (T07-C120)
- 거절 앞뒤 반대편 자료 건수: 검증 기록 6절 `자료 id(거절 전)`과 결과 요약의 T07-C122 줄
- 주소·헤더·본문에 다른 계정: 검증 기록 7절 (T07-C123)
- 목록 응답: 검증 기록 5절 (T07-C125)
- 로그아웃 전후 요청이 같은 주소·같은 방식·같은 토큰임: 검증 기록 9절 ①② (T07-C110)
- 화면: 로그인하지 않고 `static/index.html#plan`을 열면 로그인 화면이 나오는 캡처 (T07-C97) 【채우기: 캡처】
- 같은 이메일 두 번 가입(422), 로그인 실패 문구 비교: 검증 기록 1·2절 (T07-C98, C99)

## ⑤ AI와 나

1. **AI에게 맡긴 일**: Claude에게 과제 카드 1~5를 주고 구현을 맡겼습니다. Claude가 `schema.sql`의 소유자 열·접근 제어 함수·관찰 표, `auth.js`·로그인·계정·관찰 화면, `app.js`의 자료 요청 변경, `server.py` 정리, 검증 스크립트 `verify_auth.py`와 이 설명서의 초안을 작성했고, 로컬 Postgres와 가짜 Supabase 서버로 가입·교차 접근·로그아웃·비밀번호 변경·계정 삭제 흐름을 시험했습니다.
2. **내가 직접 판단한 일**: 【채우기: 예) 인증 서비스로 Supabase Auth를 쓰기로 한 것, Confirm email을 끄기로 한 것, 관찰 질문·지표·계획 규칙, 실제 배포 프로젝트에서 검증을 돌리고 결과를 확인한 것】
3. **AI 제안을 따르지 않은 일**: 【채우기: 따르지 않은 제안과 이유. 없다면 왜 없었는지(예: 제안을 하나씩 직접 실행해 확인했고 결과가 기준과 맞아 바꿀 이유가 없었다)】

## ⑥ 아직 못 막은 것

| 못 막은 것 | 왜 위험한가 |
|---|---|
| **소셜 계정 보안은 제공자에 달림 · 같은 이메일 계정 자동 연결** | Google·GitHub·카카오 계정을 빼앗기면 이 다이어리도 함께 열립니다. 또 Supabase는 같은 이메일로 확인된 소셜 계정을 기존 계정에 자동으로 잇기 때문에, 이메일 확인을 끈 상태에서는 남이 내 이메일로 먼저 가입해 둔 계정과 섞일 수 있습니다. |
| **무차별 대입(brute force)·크리덴셜 스터핑** | 계정별 잠금이나 CAPTCHA가 없습니다. Supabase Auth의 IP별 요청 제한만 있어서, 여러 IP로 나눠 흔한 비밀번호를 대입하거나 다른 사이트에서 유출된 비밀번호를 넣어 보면 막지 못합니다. |
| **가입 화면에서 이미 가입된 이메일임을 알려 줌** | 로그인 실패 문구는 하나로 맞췄지만, 가입 시 "이미 가입된 이메일입니다"가 나와서 어떤 이메일이 이 다이어리를 쓰는지 알아낼 수 있습니다. |
| **이메일 확인을 끔 · 비밀번호 재설정 없음** | 남의 이메일 주소로도 가입할 수 있고, 비밀번호를 잊으면 스스로 복구할 방법이 없습니다(관리자가 대시보드에서 처리해야 함). 시간이 없어 재설정 메일 흐름은 만들지 못했습니다. |
| **다중 요소 인증(MFA) 없음** | 비밀번호 하나만 알면 로그인됩니다. |
| **토큰을 localStorage에 둠 · 외부 스크립트 무결성 검사 없음** | 화면에 악성 스크립트가 끼어들면(XSS, 또는 jsDelivr에서 받는 gsap·three.js가 바뀌면) 토큰을 읽어 갈 수 있습니다. 빼앗긴 토큰은 사용자가 로그아웃하거나 1시간이 지나기 전까지 통합니다. |
| **감사 로그 없음** | 누가 언제 어떤 자료를 고치거나 지웠는지 앱에서 남기지 않아, 사고가 나도 추적하기 어렵습니다. |
| **비밀번호 규칙이 8자 이상뿐** | 유출된 비밀번호 목록 검사가 없어 `password123` 같은 약한 비밀번호도 가입됩니다. |

---

## 5일 관찰 (카드 5)

앱의 **5일 관찰** 화면(`static/observe.html`)에 내 계정으로 기록합니다. 날짜(Asia/Seoul)와 일차 번호, 규칙 변경 시각은 서버가 정하고, 3일차는 규칙 변경을 남긴 뒤에만 쓸 수 있습니다.

- 1일차에 정한 것 【채우기: 화면의 "정해 둔 질문·지표·규칙"을 옮김】
  - 질문: 
  - 지표 / 단위: 
  - 계산 규칙: 
  - 결측값 / 중복값 / 이상값 처리: 
  - 반올림 / 주 시작 요일: 
  - 처음 계획 규칙: 
- 5일 기록 【채우기: 일차·날짜·값 표】
- 계획 규칙 변경 【채우기: 바꾼 시각, 이전→새 규칙, 이유, 가리키는 1·2일차 기록】
- 전후 비교와 손 계산 대조 【채우기: 화면의 비교 표, 그리고 직접 더한 값. 예: 변경 전 30 + 45 = 75, 75 ÷ 2 = 37.5 → 화면 37.5와 같음】 (T07-C132)
- 규칙을 바꿨더니 나빠졌다면 그대로 적고, 왜 나빠졌는지 한 줄: 【채우기】
- 내보내기: `내 계정 → 내보내기 (.json)`로 받은 파일 하나 `plan-do-see-diary-export-YYYY-MM-DD.json` (T07-C133)
- 계정 삭제: `내 계정` 화면에 "계정을 지우면 … 모두 함께 지워지며 되돌릴 수 없습니다" 안내가 있고, 실제로 지우면 `on delete cascade`로 모든 자료가 지워집니다(검증 기록 13절) (T07-C134)
