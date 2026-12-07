"use strict";
// 5일 관찰: 질문·지표·규칙 정하기, 일차 기록, 2일차 뒤·3일차 앞의 계획 규칙 변경, 변경 전후 비교
// 날짜·일차·규칙 변경 순서는 서버(supabase/schema.sql의 트리거)가 정하고 지킨다. 이 화면은 보여 주기만 한다.

const $ = (selector) => document.querySelector(selector);
const observeMessage = $("#observe-message");
const setupForm = $("#setup-form");
const dayForm = $("#day-form");
const ruleForm = $("#rule-form");

const PRESETS = {
  actual_minutes: {
    metric: "하루 실행 시간",
    unit: "분",
    calc_rule: "그날(Asia/Seoul 날짜) Do에 남긴 실행 기록의 실제 시간(분)을 모두 더한다. 기록을 남기거나 고친 시점의 값으로 저장한다.",
  },
  done_rate: {
    metric: "마감 계획 완료율",
    unit: "%",
    calc_rule: "그날이 마감일인 계획 중 완료한 계획의 비율 = 완료 수 ÷ 전체 수 × 100 (소수 둘째 자리에서 반올림해 저장). 마감 계획이 0건이면 결측.",
  },
  done_count: {
    metric: "마감 계획 완료 수",
    unit: "건",
    calc_rule: "그날이 마감일인 계획 중 완료한 계획의 수를 센다. 기록을 남기거나 고친 시점의 값으로 저장한다.",
  },
  manual: { metric: "", unit: "", calc_rule: "" },
};
const DEFAULT_DUPLICATE = "같은 날짜에는 기록을 하나만 저장한다. 같은 날 다시 남기면 새 기록을 만들지 않고 그날 기록을 고친다.";
const DEFAULT_OUTLIER = "이상값도 지우지 않고 그대로 합계·평균에 넣는다. 평소와 크게 다른 날은 메모에 이유를 적는다.";
const SOURCE_LABEL = {
  actual_minutes: "다이어리 실행 기록에서 서버가 계산",
  done_rate: "다이어리 계획에서 서버가 계산",
  done_count: "다이어리 계획에서 서버가 계산",
  manual: "직접 입력",
};
const MISSING_LABEL = {
  exclude: "결측인 날은 합계·평균에서 뺀다(평균의 분모에서도 뺀다).",
  zero: "결측인 날은 0으로 보고 합계·평균에 넣는다.",
};
const ROUND_LABEL = ["합계·평균을 정수로 반올림해 보인다(0.5는 올림).",
  "합계·평균을 소수 첫째 자리까지 반올림해 보인다(0.05는 올림).",
  "합계·평균을 소수 둘째 자리까지 반올림해 보인다(0.005는 올림)."];
const WEEK_LABEL = { mon: "월요일", sun: "일요일" };

let observation = null;
let days = [];
let change = null;

function say(text, isError = false) {
  observeMessage.textContent = text;
  observeMessage.className = isError ? "status-line error" : "status-line";
}

const seoulToday = () => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Seoul" }).format(new Date());
const seoulTime = (value) => new Intl.DateTimeFormat("ko-KR", {
  timeZone: "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
}).format(new Date(value));

// 0.5는 0에서 먼 쪽으로 올린다(사람이 손으로 하는 반올림과 같게).
function roundHalfUp(x, digits) {
  const f = 10 ** digits;
  return (Math.sign(x) * Math.round(Math.abs(x) * f + 1e-9)) / f;
}
const fixed = (x, digits) => roundHalfUp(x, digits).toFixed(digits);
const plain = (v) => String(Number(v)); // 저장값 그대로 (뒤의 0은 뺀다)

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function fillFacts(list, rows) {
  list.replaceChildren();
  for (const [term, value] of rows) {
    list.append(element("dt", term), element("dd", value));
  }
}

async function busy(form, action) {
  const buttons = form.querySelectorAll("button");
  buttons.forEach((button) => { button.disabled = true; });
  try {
    await action();
  } catch (error) {
    say(error.message, true);
  } finally {
    buttons.forEach((button) => { button.disabled = false; });
  }
}

/* ---------- 설정 ---------- */

function applyPreset(source, force = false) {
  const preset = PRESETS[source];
  for (const name of ["metric", "unit", "calc_rule"]) {
    const field = setupForm.elements[name];
    const isPreset = Object.values(PRESETS).some((item) => item[name] === field.value);
    if (force || !field.value || isPreset) field.value = preset[name];
  }
}

setupForm.elements.metric_source.addEventListener("change", (event) => applyPreset(event.target.value));

setupForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const form = setupForm.elements;
  const values = {
    question: form.question.value.trim(),
    metric_source: form.metric_source.value,
    metric: form.metric.value.trim(),
    unit: form.unit.value.trim(),
    calc_rule: form.calc_rule.value.trim(),
    missing_mode: form.missing_mode.value,
    round_digits: Number(form.round_digits.value),
    week_start: form.week_start.value,
    duplicate_rule: form.duplicate_rule.value.trim(),
    outlier_rule: form.outlier_rule.value.trim(),
    plan_rule: form.plan_rule.value.trim(),
  };
  const missing = Object.entries(values).find(([, value]) => value === "");
  if (missing) return say("모든 칸을 채우세요.", true);
  busy(setupForm, async () => {
    await DiaryAuth.rpc("diary_create", { p_kind: "observations", p_values: values });
    say("질문·지표·규칙을 정했습니다. 오늘 1일차 기록을 남기세요.");
    await load();
  });
});

$("#setup-reset").addEventListener("click", () => {
  if (!observation || !confirm("정해 둔 질문·지표·규칙을 지우고 다시 정할까요?")) return;
  busy($("#observation"), async () => {
    await DiaryAuth.rpc("diary_delete", { p_kind: "observations", p_id: observation.id });
    say("설정을 지웠습니다. 다시 정하세요.");
    await load();
  });
});

/* ---------- 일차 기록 ---------- */

const isAuto = () => observation && observation.metric_source !== "manual";
const todayRow = () => days.find((day) => day.obs_date === seoulToday());

dayForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const values = { note: dayForm.elements.note.value.trim() };
  if (!isAuto()) {
    const raw = dayForm.elements.value.value.trim();
    values.value = raw === "" ? null : Number(raw); // 비워 두면 결측
    if (raw !== "" && !Number.isFinite(values.value)) return say("값은 숫자로 입력하세요.", true);
  }
  const row = todayRow();
  busy(dayForm, async () => {
    if (row) {
      await DiaryAuth.rpc("diary_update", { p_kind: "observation_days", p_id: row.id, p_values: values });
      say(`${row.day_no}일차 기록을 고쳤습니다.`);
    } else {
      const saved = await DiaryAuth.rpc("diary_create", {
        p_kind: "observation_days", p_values: { observation_id: observation.id, ...values },
      });
      say(`${saved.day_no}일차 기록을 남겼습니다.`);
    }
    await load();
  });
});

$("#day-delete").addEventListener("click", () => {
  const row = todayRow();
  if (!row || !confirm(`${row.day_no}일차(오늘) 기록을 지울까요?`)) return;
  busy(dayForm, async () => {
    await DiaryAuth.rpc("diary_delete", { p_kind: "observation_days", p_id: row.id });
    say("오늘 기록을 지웠습니다.");
    await load();
  });
});

ruleForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const values = {
    observation_id: observation.id,
    new_rule: ruleForm.elements.new_rule.value.trim(),
    reason: ruleForm.elements.reason.value.trim(),
  };
  if (!values.new_rule || !values.reason) return say("새 규칙과 이유를 모두 적으세요.", true);
  busy(ruleForm, async () => {
    await DiaryAuth.rpc("diary_create", { p_kind: "rule_changes", p_values: values });
    ruleForm.reset();
    say("계획 규칙을 바꿨습니다. 3일차부터 새 규칙을 따릅니다.");
    await load();
  });
});

/* ---------- 그리기 ---------- */

function renderFacts() {
  const o = observation;
  fillFacts($("#facts"), [
    ["질문", o.question],
    ["지표", `${o.metric} (${SOURCE_LABEL[o.metric_source]})`],
    ["단위", o.unit],
    ["계산 규칙", o.calc_rule],
    ["결측값", MISSING_LABEL[o.missing_mode]],
    ["중복값", o.duplicate_rule],
    ["이상값", o.outlier_rule],
    ["반올림", ROUND_LABEL[o.round_digits]],
    ["주 시작 요일", WEEK_LABEL[o.week_start]],
    ["처음 계획 규칙", o.plan_rule],
    ["정한 시각", `${seoulTime(o.created_at)} (Asia/Seoul)`],
  ]);
  $("#setup-reset-wrap").hidden = days.length > 0;
}

function renderDays() {
  const body = $("#day-rows");
  body.replaceChildren();
  if (!days.length) {
    const tr = element("tr");
    const td = element("td", "아직 기록이 없습니다.");
    td.colSpan = 6;
    tr.append(td);
    body.append(tr);
  }
  for (const day of days) {
    const tr = element("tr");
    tr.append(
      element("td", `${day.day_no}일차`),
      element("td", day.obs_date),
      element("td", day.value === null ? "결측" : `${plain(day.value)} ${observation.unit}`, "num"),
      element("td", day.detail || "직접 입력"),
      element("td", day.note || ""),
      element("td", seoulTime(day.created_at)),
    );
    body.append(tr);
    if (change && day.day_no === 2) {
      const ruleRow = element("tr", undefined, "rule-row");
      const td = element("td", `계획 규칙 변경 (${seoulTime(change.changed_at)}): "${change.old_rule}" → "${change.new_rule}"`);
      td.colSpan = 6;
      ruleRow.append(td);
      body.append(ruleRow);
    }
  }
}

function renderDayForm() {
  const row = todayRow();
  const wait = $("#day-wait");
  let reason = "";
  if (!row && days.length >= 5) reason = "5일 기록을 모두 남겼습니다.";
  else if (!row && days.length === 2 && !change) reason = "3일차 기록 전에 아래에서 계획 규칙을 먼저 바꾸세요.";
  dayForm.hidden = Boolean(reason);
  wait.hidden = !reason;
  wait.textContent = reason;
  if (reason) return;

  const dayNo = row ? row.day_no : days.length + 1;
  $("#day-legend").textContent = `${dayNo}일차 기록 · ${seoulToday()}${row ? " (오늘 남긴 기록 고치기)" : ""}`;
  $("#day-submit").textContent = row ? (isAuto() ? "오늘 값 다시 계산해 저장" : "오늘 기록 고치기") : `${dayNo}일차 기록 남기기`;
  $("#value-label").hidden = isAuto();
  $("#value-label").firstChild.textContent = `값 (${observation.unit}, 비워 두면 결측) `;
  $("#auto-hint").hidden = !isAuto();
  $("#auto-hint").textContent = "값은 저장할 때 서버가 오늘 다이어리 기록으로 계산합니다(1일차와 같은 계산 규칙). 하루를 마칠 때 남기고, 그 뒤에 기록이 늘었으면 같은 날 안에 '다시 계산'을 누르세요.";
  dayForm.elements.value.value = row && row.value !== null ? plain(row.value) : "";
  dayForm.elements.note.value = row ? row.note : "";
  const last = days[days.length - 1];
  $("#day-delete").hidden = !(row && row === last && !(row.day_no <= 2 && change));
}

function renderRuleChange() {
  ruleForm.hidden = !(days.length === 2 && !change);
  $("#rule-change").hidden = !change;
  if (!change) return;
  const day1 = days.find((day) => day.id === change.day1_id);
  const day2 = days.find((day) => day.id === change.day2_id);
  const day3 = days.find((day) => day.day_no === 3);
  fillFacts($("#rule-facts"), [
    ["바꾼 시각", `${seoulTime(change.changed_at)} (Asia/Seoul)`],
    ["이전 규칙", change.old_rule],
    ["새 규칙", change.new_rule],
    ["바꾼 이유", change.reason],
    ["가리키는 기록", `1일차 ${day1?.obs_date || "?"} (기록 #${change.day1_id}) · 2일차 ${day2?.obs_date || "?"} (기록 #${change.day2_id})`],
    ["놓인 위치", `2일차 기록(${day2 ? seoulTime(day2.created_at) : "?"}) 뒤 · 3일차 기록(${day3 ? seoulTime(day3.created_at) : "아직 없음"}) 앞`],
  ]);
}

// 한 구간의 합계·평균. 값은 100배 정수로 더해 소수 오차를 없앤다.
function summarize(label, rows) {
  const o = observation;
  const digits = o.round_digits;
  const missing = rows.filter((row) => row.value === null).length;
  const used = o.missing_mode === "zero" ? rows.map((row) => (row.value === null ? 0 : Number(row.value)))
    : rows.filter((row) => row.value !== null).map((row) => Number(row.value));
  const cents = used.reduce((sum, value) => sum + Math.round(value * 100), 0);
  const sum = cents / 100;
  const avg = used.length ? cents / used.length / 100 : null;
  const unit = o.unit;
  let calc;
  if (!rows.length) calc = `${label}: 아직 기록이 없습니다.`;
  else if (!used.length) calc = `${label}: 계산할 값이 없습니다(모두 결측).`;
  else {
    const terms = used.map(plain).join(" + ");
    const note = missing && o.missing_mode === "exclude" ? ` (결측 ${missing}일 제외)` : missing ? ` (결측 ${missing}일은 0)` : "";
    const sumText = used.length > 1 ? `${terms} = ${plain(sum)}` : terms;
    calc = `${label}: 합계 = ${sumText} → ${fixed(sum, digits)}${unit}, `
      + `평균 = ${plain(sum)} ÷ ${used.length} = ${plain(roundHalfUp(sum / used.length, 6))} → ${fixed(avg, digits)}${unit}${note}`;
  }
  return {
    label, recorded: rows.length, missing,
    sum: used.length ? `${fixed(sum, digits)} ${unit}` : "-",
    avg: avg === null ? "-" : `${fixed(avg, digits)} ${unit}`,
    calc,
  };
}

function renderCompare() {
  $("#compare").hidden = days.length === 0;
  if (!days.length) return;
  const o = observation;
  $("#compare-basis").textContent = `같은 지표(${o.metric}) · 같은 단위(${o.unit}) · 같은 계산 규칙으로 비교합니다. ${MISSING_LABEL[o.missing_mode]} ${ROUND_LABEL[o.round_digits]}`;
  const parts = [
    summarize("변경 전 (1~2일차)", days.filter((day) => day.day_no <= 2)),
    summarize("변경 후 (3~5일차)", days.filter((day) => day.day_no >= 3)),
    summarize("전체", days),
  ];
  const body = $("#compare-rows");
  body.replaceChildren();
  for (const part of parts) {
    const tr = element("tr");
    tr.append(element("td", part.label), element("td", `${part.recorded}일`, "num"), element("td", `${part.missing}일`, "num"),
      element("td", part.sum, "num"), element("td", part.avg, "num"));
    body.append(tr);
  }
  $("#compare-calc").replaceChildren(...parts.map((part) => element("p", part.calc, "calc")));
}

async function load() {
  const [observations, dayRows, changes] = await Promise.all([
    DiaryAuth.rpc("diary_list", { p_kind: "observations" }),
    DiaryAuth.rpc("diary_list", { p_kind: "observation_days" }),
    DiaryAuth.rpc("diary_list", { p_kind: "rule_changes" }),
  ]);
  observation = observations[0] || null;
  days = dayRows.sort((a, b) => a.day_no - b.day_no);
  change = changes[0] || null;
  setupForm.hidden = Boolean(observation);
  $("#observation").hidden = !observation;
  if (!observation) {
    if (!setupForm.elements.duplicate_rule.value) setupForm.elements.duplicate_rule.value = DEFAULT_DUPLICATE;
    if (!setupForm.elements.outlier_rule.value) setupForm.elements.outlier_rule.value = DEFAULT_OUTLIER;
    applyPreset(setupForm.elements.metric_source.value);
    return;
  }
  renderFacts();
  renderDays();
  renderDayForm();
  renderRuleChange();
  renderCompare();
}

load().catch((error) => say(error.message, true));
