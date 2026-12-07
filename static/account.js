"use strict";
// 내 계정: 내보내기, 비밀번호 바꾸기, 계정 삭제, 로그아웃

const accountMessage = document.getElementById("account-message");
const passwordForm = document.getElementById("password-form");
const deleteForm = document.getElementById("delete-form");

const PROVIDER_LABEL = { email: "이메일", google: "Google", github: "GitHub", kakao: "카카오" };
const providers = DiaryAuth.user()?.providers || ["email"];
document.getElementById("account-email").textContent = DiaryAuth.user()?.email || "(이메일 없음)";
document.getElementById("account-provider").textContent = `· ${providers.map((p) => PROVIDER_LABEL[p] || p).join(", ")}로 로그인`;
if (!DiaryAuth.canChangePassword()) {
  passwordFormHidden();
}
function passwordFormHidden() {
  document.getElementById("password-form").hidden = true;
  const note = document.getElementById("password-social");
  note.hidden = false;
  note.textContent = "소셜 계정으로 가입해 이 다이어리에는 비밀번호가 없습니다. 비밀번호는 해당 서비스(Google·GitHub·카카오)에서 관리하세요. 로그아웃하면 이 기기의 세션은 서버에서도 끝납니다.";
}
passwordForm.elements.username.value = DiaryAuth.user()?.email || "";

function say(text, isError = false) {
  accountMessage.textContent = text;
  accountMessage.className = isError ? "status-line error" : "status-line";
}

async function busy(element, action) {
  const buttons = element.querySelectorAll ? element.querySelectorAll("button") : [element];
  buttons.forEach((button) => { button.disabled = true; });
  try {
    await action();
  } catch (error) {
    say(error.message, true);
  } finally {
    buttons.forEach((button) => { button.disabled = false; });
  }
}

document.getElementById("logout-button").addEventListener("click", (event) => busy(event.currentTarget, async () => {
  await DiaryAuth.signOut();
  location.replace("login.html?reason=logout");
}));

// 브라우저 시간대의 오늘 날짜(파일 이름용)
function todayText() {
  const now = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

document.getElementById("export-button").addEventListener("click", (event) => busy(event.currentTarget, async () => {
  const data = await DiaryAuth.rpc("diary_export");
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = `plan-do-see-diary-export-${todayText()}.json`;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  const counts = ["tasks", "logs", "reviews", "observation_days"].map((key) => (data[key] || []).length);
  say(`내보냈습니다: 계획 ${counts[0]}건, 실행 기록 ${counts[1]}건, 회고 ${counts[2]}건, 관찰 기록 ${counts[3]}일.`);
}));

passwordForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const current = passwordForm.elements.current.value;
  const next = passwordForm.elements.next.value;
  if (!current) return say("지금 비밀번호를 입력하세요.", true);
  if (next.length < 8) return say("새 비밀번호는 8자 이상이어야 합니다.", true);
  if (next !== passwordForm.elements.next2.value) return say("새 비밀번호 확인이 다릅니다.", true);
  busy(passwordForm, async () => {
    await DiaryAuth.changePassword(current, next);
    passwordForm.reset();
    location.replace("login.html?reason=password");
  });
});

deleteForm.addEventListener("submit", (event) => {
  event.preventDefault();
  if (deleteForm.elements.confirm.value.trim() !== "계정 삭제") {
    return say("확인 칸에 '계정 삭제'라고 정확히 입력하세요.", true);
  }
  busy(deleteForm, async () => {
    await DiaryAuth.rpc("diary_delete_account");
    DiaryAuth.clear(); // 계정과 함께 서버의 세션도 지워졌으므로 브라우저의 토큰도 버린다.
    location.replace("login.html?reason=deleted");
  });
});
