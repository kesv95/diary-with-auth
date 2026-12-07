"use strict";
// 로그인·가입 화면. 로그인에 성공하면 원래 열려던 화면(next)으로 돌아간다.

const params = new URLSearchParams(location.search);
const nextPage = DiaryAuth.safeNext(params.get("next"));
const message = document.getElementById("auth-message");
const loginForm = document.getElementById("login-form");
const signupForm = document.getElementById("signup-form");

const REASONS = {
  required: "로그인이 필요합니다.",
  expired: "로그인이 끝났습니다. 다시 로그인하세요.",
  logout: "로그아웃했습니다.",
  password: "비밀번호를 바꿨습니다. 모든 기기에서 로그아웃되었으니 새 비밀번호로 다시 로그인하세요.",
  deleted: "계정과 모든 기록을 지웠습니다.",
};

function show(text, isError = false) {
  message.textContent = text;
  message.className = isError ? "status-line error" : "status-line";
}

function selectTab(name) {
  const login = name === "login";
  document.getElementById("tab-login").setAttribute("aria-selected", String(login));
  document.getElementById("tab-signup").setAttribute("aria-selected", String(!login));
  loginForm.hidden = !login;
  signupForm.hidden = login;
  show("");
  (login ? loginForm : signupForm).querySelector("input").focus();
}

document.getElementById("tab-login").addEventListener("click", () => selectTab("login"));
document.getElementById("tab-signup").addEventListener("click", () => selectTab("signup"));

const socialButtons = document.querySelectorAll("button.social");

function setBusy(busy) {
  document.querySelectorAll("button").forEach((button) => { button.disabled = busy; });
}

// 소셜 로그인: 버튼을 누르면 Supabase를 거쳐 Google·GitHub·Kakao 로그인 화면으로 간다.
socialButtons.forEach((button) => button.addEventListener("click", async () => {
  setBusy(true);
  try {
    await DiaryAuth.startOAuth(button.dataset.provider, nextPage);
  } catch (error) {
    show(error.message, true);
    setBusy(false);
  }
}));

async function start() {
  // 소셜 로그인에서 돌아온 경우(?code=… 또는 ?error=…)
  if (params.has("code") || params.has("error")) {
    setBusy(true);
    show("로그인하는 중입니다…");
    try {
      const result = await DiaryAuth.finishOAuth();
      location.replace(result.next);
    } catch (error) {
      show(error.message, true);
      setBusy(false);
    }
    return;
  }
  // 이미 로그인한 브라우저면 바로 다이어리로 (토큰이 무효면 다이어리의 첫 요청이 다시 이 화면으로 보낸다)
  if (DiaryAuth.read() && !params.has("reason")) {
    location.replace(nextPage);
    return;
  }
  if (REASONS[params.get("reason")]) {
    show(REASONS[params.get("reason")], params.get("reason") === "expired");
  }
  // 주소에 남은 안내용 값(reason)은 지운다. next는 로그인 뒤 돌아갈 곳이라 남긴다.
  history.replaceState(null, "", `login.html?${new URLSearchParams({ next: nextPage })}`);
}

start();

function emailOf(form) {
  return form.elements.email.value.trim();
}

async function submitWith(form, action) {
  const buttons = form.querySelectorAll("button");
  buttons.forEach((button) => { button.disabled = true; });
  try {
    await action();
  } catch (error) {
    show(error.message, true);
  } finally {
    buttons.forEach((button) => { button.disabled = false; });
  }
}

loginForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const email = emailOf(loginForm);
  const password = loginForm.elements.password.value;
  if (!email || !password) return show("이메일과 비밀번호를 입력하세요.", true);
  submitWith(loginForm, async () => {
    await DiaryAuth.signIn(email, password);
    loginForm.reset();
    location.replace(nextPage);
  });
});

signupForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const email = emailOf(signupForm);
  const password = signupForm.elements.password.value;
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return show("이메일 주소를 확인하세요.", true);
  if (password.length < 8) return show("비밀번호는 8자 이상이어야 합니다.", true);
  if (password !== signupForm.elements.password2.value) return show("비밀번호 확인이 다릅니다.", true);
  submitWith(signupForm, async () => {
    const { session } = await DiaryAuth.signUp(email, password);
    signupForm.reset();
    if (session) {
      location.replace(nextPage);
    } else {
      selectTab("login");
      show("가입 확인 메일을 보냈습니다. 메일의 링크로 확인한 뒤 로그인하세요.");
    }
  });
});
