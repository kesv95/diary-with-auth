# Supabase 연결 (T07: 로그인과 사용자별 접근 제어)

GitHub Pages는 서버 코드를 실행할 수 없으므로, 화면이 Supabase의 인증(Auth)과 DB(PostgREST)를 직접 부릅니다.
접근 제어는 DB 함수(`supabase/schema.sql`)가 요청마다 합니다. 화면에서 숨기는 것만으로 막지 않습니다.

## 1. Auth 설정 (Supabase 대시보드)

1. **Authentication → Sign In / Providers → Email**: Email 로그인을 켭니다.
2. 같은 화면의 **Confirm email**을 끕니다. (켜 두면 가입 직후 로그인이 되지 않고, 검증 스크립트도 멈춥니다. 끈 데 따른 한계는 인증 구현 설명서 ⑥에 적었습니다.)
3. **Minimum password length**를 8로 둡니다. 화면도 8자 미만을 막습니다.
4. **JWT expiry**(access token 유효 기간)는 기본값 3600초(1시간)를 그대로 씁니다. 바꾸면 설명서의 유효 기간도 고칩니다.

## 2. 테이블·함수 만들기

SQL Editor에서 `supabase/schema.sql` 전체를 실행합니다. 여러 번 실행해도 됩니다.

- 표마다 소유자 열(`user_id`)이 생기고, 6번의 "누구나 읽고 쓰기" 정책은 지워집니다.
- 표를 직접 읽고 쓰는 권한은 모두 회수되고, 화면은 `diary_*` 함수로만 자료를 다룹니다.
- 이 시점부터 6번 기록은 소유자가 없어 **아무에게도 보이지 않습니다.** 3번에서 내 계정으로 옮깁니다.

## 3. 6번 기록을 내 계정으로 옮기기 (T07-C100)

1. 배포한 화면(로그인 화면)의 **가입** 탭에서 내 계정을 만듭니다.
2. `supabase/migrate_t06_to_owner.sql`의 `YOUR-EMAIL@example.com`을 내 가입 이메일로 바꿔 SQL Editor에서 실행합니다. (이메일을 바꾼 이 파일은 커밋하지 않아도 됩니다.)
3. 마지막 결과 표에 내 계정의 건수가, 그 아래에 `0 | 0 | 0`(소유자 없는 행 없음)이 나오면 끝입니다. 이 두 표를 제출문에 옮깁니다.

## 4. 설정 넣기

Project URL과 publishable key(구형 프로젝트는 anon key)를 `static/config.js`에 넣습니다.

```js
window.DIARY_SUPABASE_URL = "https://YOUR-PROJECT.supabase.co";
window.DIARY_SUPABASE_ANON_KEY = "YOUR-PUBLISHABLE-OR-ANON-KEY";
```

publishable/anon key는 브라우저에 공개되는 키입니다. **secret 또는 service_role 키, JWT secret은 절대 넣지 마세요.**
이 키로 할 수 있는 일은 가입·로그인과, 로그인한 뒤 내 자료를 함수로 다루는 것뿐입니다.

## 5. 배포와 확인

`main`에 푸시하면 GitHub Pages가 배포합니다. 결과물 주소의 첫 화면은 로그인 화면입니다.

## 6. 검증 기록 만들기 (설명서 ④의 근거)

내 PC에서 다음을 실행하면 실제 Supabase에 요청을 보내 요청·응답을 `docs/evidence/`에 남깁니다.
시험용 계정 두 개를 새로 만들었다가 마지막에 "계정 삭제"로 지웁니다. 비밀번호는 무작위로 만들고 어디에도 적지 않습니다.

```powershell
python tools/verify_auth.py --email-a 내아이디+t07a@naver.com --email-b 내아이디+t07b@naver.com
```

- 이메일은 실제로 메일이 가지 않으므로(Confirm email 끔) 형식만 맞으면 되지만, 남의 주소 대신 **내 주소에 `+별칭`** 을 붙여 씁니다.
- 결과 파일 맨 위의 **결과 요약**과 **설명서 ④에 붙일 요약**을 `docs/AUTH_REPORT.md`에 옮깁니다.
- 같은 이메일로 다시 실행하면 "이미 가입" 때문에 멈춥니다. 별칭을 바꿔 실행합니다.
