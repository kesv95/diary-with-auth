"use strict";
/* 로그인 상태 관리 (Supabase Auth)
 *
 * - 가입·로그인·로그아웃·비밀번호 변경은 Supabase Auth(GoTrue)의 REST API를 fetch로 부른다.
 *   비밀번호는 HTTPS 본문으로만 보내고, 이 파일은 비밀번호를 저장하거나 console에 남기지 않는다.
 *   서버(Supabase Auth)가 bcrypt로 해시해 auth.users.encrypted_password에 저장한다.
 * - 로그인하면 받은 access token(JWT, 1시간)과 refresh token을 localStorage에만 둔다. URL에는 넣지 않는다.
 * - 자료는 DiaryAuth.rpc()로만 다룬다. 매 요청에 Authorization: Bearer <access token>을 붙이고,
 *   DB 함수(supabase/schema.sql의 diary_*)가 토큰의 사용자·세션을 확인한다.
 * - 로그아웃은 서버의 /logout을 불러 세션을 지운 뒤 브라우저의 토큰도 지운다.
 *   (브라우저에서만 지우면 복사해 둔 토큰으로 계속 접근할 수 있으므로 서버 쪽이 핵심이다.)
 */
(function () {
  const STORAGE_KEY = "diary.session";
  const REFRESH_MARGIN_SEC = 60; // 만료 60초 전부터는 새 토큰을 받아 쓴다.
  // 로그인 뒤 돌아갈 수 있는 화면(다른 사이트로 보내지 않도록 목록으로 제한한다)
  const SAFE_PAGES = ["index.html", "observe.html", "account.html"];

  function settings() {
    const url = (window.DIARY_SUPABASE_URL || "").replace(/\/+$/, "");
    const key = window.DIARY_SUPABASE_ANON_KEY || "";
    if (!url || !key) throw new Error("Supabase 프로젝트 URL과 publishable(anon) key를 static/config.js에 설정하세요.");
    return { url, key };
  }

  function read() {
    try {
      const value = JSON.parse(localStorage.getItem(STORAGE_KEY) || "null");
      return value && value.access_token && value.refresh_token ? value : null;
    } catch {
      return null;
    }
  }

  function save(data) {
    const session = {
      access_token: data.access_token,
      refresh_token: data.refresh_token,
      expires_at: data.expires_at || Math.floor(Date.now() / 1000) + (data.expires_in || 3600),
      user: {
        id: data.user?.id,
        email: data.user?.email || "",
        // 가입·로그인에 쓴 방식(email, google, github, kakao). 비밀번호 변경은 email 계정에서만 된다.
        providers: data.user?.app_metadata?.providers || [data.user?.app_metadata?.provider || "email"],
      },
    };
    localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
    return session;
  }

  function clear() {
    localStorage.removeItem(STORAGE_KEY);
  }

  // Supabase Auth 응답 → 화면 문구.
  // 로그인 실패는 "이메일이 없음"과 "비밀번호가 틀림"을 구분하지 않고 같은 문구를 쓴다(T07-C99).
  function authErrorMessage(data, status, purpose) {
    const code = data?.error_code || data?.code || "";
    if (status === 429 || code === "over_request_rate_limit" || code === "over_email_send_rate_limit") {
      return "요청이 너무 많습니다. 잠시 뒤에 다시 시도하세요.";
    }
    if (purpose === "login") return "이메일 또는 비밀번호가 맞지 않습니다.";
    if (purpose === "oauth") return "소셜 로그인을 마치지 못했습니다. 다시 시도하세요.";
    if (code === "user_already_exists" || code === "email_exists") return "이미 가입된 이메일입니다. 로그인하세요.";
    if (code === "weak_password") return "비밀번호가 너무 약합니다. 8자 이상으로, 쉽게 짐작할 수 없게 정하세요.";
    if (code === "same_password") return "지금과 다른 비밀번호를 입력하세요.";
    if (code === "email_address_invalid" || code === "validation_failed") return "이메일 주소를 확인하세요.";
    if (code === "signup_disabled") return "지금은 가입을 받지 않습니다.";
    if (status === 401 || status === 403) return "로그인이 필요합니다. 다시 로그인하세요.";
    return `요청에 실패했습니다. (${status})`;
  }

  async function authFetch(path, { method = "POST", body, token, purpose } = {}) {
    const { url, key } = settings();
    const headers = { apikey: key };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    if (token) headers.Authorization = `Bearer ${token}`;
    let response;
    try {
      response = await fetch(`${url}/auth/v1/${path}`, {
        method, headers, ...(body === undefined ? {} : { body: JSON.stringify(body) }),
      });
    } catch {
      throw new Error("서버에 연결하지 못했습니다. 인터넷 연결을 확인하세요.");
    }
    const data = await response.json().catch(() => null);
    if (!response.ok) {
      const error = new Error(authErrorMessage(data, response.status, purpose));
      error.status = response.status;
      throw error;
    }
    return data;
  }

  async function signIn(email, password) {
    const data = await authFetch("token?grant_type=password", { body: { email, password }, purpose: "login" });
    return save(data);
  }

  // 가입. 이메일 확인을 끈 프로젝트는 바로 세션을 주고, 켠 프로젝트는 확인 메일을 보낸 뒤 세션 없이 돌아온다.
  async function signUp(email, password) {
    const data = await authFetch("signup", { body: { email, password }, purpose: "signup" });
    if (data?.access_token) return { session: save(data) };
    return { session: null };
  }

  async function refresh(session) {
    try {
      const data = await authFetch("token?grant_type=refresh_token", { body: { refresh_token: session.refresh_token } });
      return save(data);
    } catch (error) {
      if (error.status) clear(); // 서버가 거절했으면(로그아웃·만료) 저장된 값도 버린다.
      return null;
    }
  }

  // 지금 쓸 수 있는 access token. 없거나 새로 받지 못하면 null.
  async function accessToken() {
    let session = read();
    if (!session) return null;
    if (session.expires_at - REFRESH_MARGIN_SEC <= Date.now() / 1000) session = await refresh(session);
    return session ? session.access_token : null;
  }

  // scope=local: 이 브라우저의 세션만 서버에서 지운다. global: 이 계정의 모든 세션을 지운다.
  async function signOut(scope = "local") {
    const session = read();
    try {
      if (session) await authFetch(`logout?scope=${scope}`, { token: session.access_token });
    } catch {
      // 이미 만료·무효인 토큰이면 서버에 지울 세션도 없다.
    } finally {
      clear();
    }
  }

  // 비밀번호 변경: 지금 비밀번호를 한 번 더 확인하고, 바꾼 뒤에는 모든 세션을 끝내 다시 로그인하게 한다.
  async function changePassword(currentPassword, newPassword) {
    const session = read();
    if (!session?.user?.email) throw new Error("로그인이 필요합니다.");
    let fresh;
    try {
      fresh = await signIn(session.user.email, currentPassword);
    } catch (error) {
      if (error.status === 429) throw error;
      throw new Error("지금 비밀번호가 맞지 않습니다.");
    }
    await authFetch("user", { method: "PUT", body: { password: newPassword }, token: fresh.access_token, purpose: "password" });
    await signOut("global"); // 이전에 발급한 모든 세션·토큰을 서버에서 무효화한다.
  }


  /* ---------- 소셜 로그인 (Google·GitHub·Kakao) ----------
   * Supabase Auth의 OAuth를 PKCE 방식으로 쓴다.
   * 1) 무작위 code_verifier를 만들어 이 탭의 sessionStorage에만 두고, 그 SHA-256 값(code_challenge)만 서버에 보낸다.
   * 2) 제공자 로그인 뒤 Supabase가 login.html?code=<일회용 코드>로 돌려보낸다. 주소에는 토큰이 아니라 코드만 붙는다.
   * 3) code + code_verifier를 본문으로 보내 토큰을 받고, 주소의 code는 바로 지운다.
   *    (코드를 가로채도 code_verifier가 없으면 토큰으로 바꿀 수 없다.)
   */
  const VERIFIER_KEY = "diary.pkce";
  const PROVIDERS = ["google", "github", "kakao"];

  function base64url(bytes) {
    return btoa(String.fromCharCode(...new Uint8Array(bytes))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  }

  async function startOAuth(provider, next) {
    if (!PROVIDERS.includes(provider)) throw new Error("지원하지 않는 로그인 방식입니다.");
    const { url } = settings();
    const verifier = base64url(crypto.getRandomValues(new Uint8Array(48)));
    const challenge = base64url(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier)));
    sessionStorage.setItem(VERIFIER_KEY, JSON.stringify({ verifier, next: safeNext(next) }));
    const back = new URL("login.html", location.href);
    back.search = "";
    back.hash = "";
    const params = new URLSearchParams({
      provider, redirect_to: back.href, code_challenge: challenge, code_challenge_method: "s256",
    });
    location.assign(`${url}/auth/v1/authorize?${params}`);
  }

  // login.html이 ?code=... 또는 ?error=...로 열렸을 때 부른다. 처리할 것이 없으면 null.
  async function finishOAuth() {
    const params = new URLSearchParams(location.search);
    const code = params.get("code");
    const error = params.get("error_description") || params.get("error");
    if (!code && !error) return null;
    const saved = JSON.parse(sessionStorage.getItem(VERIFIER_KEY) || "null");
    sessionStorage.removeItem(VERIFIER_KEY);
    history.replaceState(null, "", "login.html"); // 일회용 코드를 주소창·방문 기록에서 지운다
    if (error) throw new Error("소셜 로그인을 마치지 못했습니다. 다시 시도하세요.");
    if (!saved?.verifier) throw new Error("로그인을 시작한 탭에서 다시 시도하세요.");
    const data = await authFetch("token?grant_type=pkce", {
      body: { auth_code: code, code_verifier: saved.verifier }, purpose: "oauth",
    });
    save(data);
    return { next: saved.next };
  }

  const canChangePassword = () => (read()?.user?.providers || ["email"]).includes("email");

  function loginUrl(reason) {
    const page = location.pathname.split("/").pop() || "index.html";
    const next = SAFE_PAGES.includes(page) ? page + location.hash : "index.html";
    const params = new URLSearchParams({ next });
    if (reason) params.set("reason", reason);
    return `login.html?${params}`;
  }

  function goLogin(reason) {
    location.replace(loginUrl(reason));
  }

  // login.html?next=... 의 값 가운데 허용한 화면만 돌려준다.
  function safeNext(value) {
    const [page, hash = ""] = String(value || "").split("#");
    if (!SAFE_PAGES.includes(page)) return "index.html";
    return hash && /^[a-z-]{1,20}$/.test(hash) ? `${page}#${hash}` : page;
  }

  // 자료 요청. 함수 이름과 인자를 받아 /rest/v1/rpc/<함수>로 보낸다.
  async function rpc(fn, args = {}) {
    const { url, key } = settings();
    const token = await accessToken();
    if (!token) {
      goLogin("required");
      throw new Error("로그인이 필요합니다.");
    }
    let response;
    try {
      response = await fetch(`${url}/rest/v1/rpc/${fn}`, {
        method: "POST",
        headers: { apikey: key, Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify(args),
      });
    } catch {
      throw new Error("서버에 연결하지 못했습니다. 인터넷 연결을 확인하세요.");
    }
    const data = await response.json().catch(() => null);
    if (response.status === 401) {
      clear(); // 로그아웃·만료된 세션: 저장된 토큰을 버리고 로그인 화면으로
      goLogin("expired");
      throw new Error("로그인이 끝났습니다. 다시 로그인하세요.");
    }
    if (!response.ok) {
      const error = new Error(dataErrorMessage(data, response.status));
      error.status = response.status;
      error.code = data?.code;
      throw error;
    }
    return data;
  }

  // DB가 거절한 이유를 화면에 보여 줄 말로 바꾼다.
  function dataErrorMessage(data, status) {
    const message = data?.message || "";
    const code = data?.code || "";
    if (code.startsWith("PT")) return message || `요청이 거절되었습니다. (${status})`; // 함수가 직접 쓴 한국어 문구
    if (code === "23505") {
      if (message.includes("reviews_user_date_unique")) return "그 날짜의 회고가 이미 있습니다. 기존 회고를 수정하세요.";
      if (message.includes("rule_changes_one_per_observation")) return "계획 규칙 변경은 한 번만 남길 수 있습니다.";
      if (message.includes("observations_one_per_user")) return "관찰 설정이 이미 있습니다.";
      if (message.includes("observation_days")) return "오늘 기록이 이미 있습니다.";
      return "이미 같은 기록이 있습니다.";
    }
    if (code === "23503") return "연결할 기록을 찾을 수 없습니다.";
    if (code === "23514" || code === "22P02" || code === "22007" || code === "22008") {
      if (message.includes('"reviews"')) return "회고 내용을 한 항목 이상 입력하세요.";
      return "입력값을 확인하세요. 필수 항목, 글자 수, 날짜 순서를 확인해 주세요.";
    }
    if (code === "P0001") return message;
    if (status === 403) return "접근이 거절되었습니다.";
    return message || `요청에 실패했습니다. (${status})`;
  }

  window.DiaryAuth = {
    read, clear, signIn, signUp, signOut, changePassword, accessToken, rpc,
    goLogin, safeNext, user: () => read()?.user || null,
    startOAuth, finishOAuth, canChangePassword,
  };

  // 로그인이 필요한 화면(<html data-auth="required">)은 저장된 세션이 없으면 그리기 전에 로그인 화면으로 보낸다.
  // 세션이 있어도 실제 확인은 첫 자료 요청에서 서버가 한다(만료·로그아웃된 토큰이면 401 → 로그인 화면).
  if (document.documentElement.dataset.auth === "required") {
    if (!read()) {
      goLogin("required");
    } else {
      document.documentElement.classList.remove("auth-pending");
    }
  }
})();
