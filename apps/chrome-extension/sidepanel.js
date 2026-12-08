import { CHAT_PATH, DEFAULT_API_BASE, originPattern, validApiBase } from "./status.js";
import {
  buildActionRequest,
  describeActionPreview,
  describeRecheck,
  describeStep,
  describeVerification,
  observePage,
  parseActionPlan,
  performStep,
  snapshotPage,
} from "./actions.js";

// Side panel: read the tab the user invoked Optimus on → ask Optimus for a plan → the user runs
// each step with its own click → the result is checked. Nothing here runs on a timer or
// in a loop, and page text never decides what happens: only validated steps the user
// approves touch the page.

const $ = (id) => document.getElementById(id);

let snapshot = null;
let tabId = null;
let steps = [];
let next = 0;
let lastClick = null; // {before, tabId} for the user's "check again"

async function server() {
  const local = await chrome.storage.local.get(["apiBase", "token"]);
  const session = await chrome.storage.session.get(["token"]);
  return { apiBase: validApiBase(local.apiBase) ?? DEFAULT_API_BASE, token: session.token || local.token || "" };
}

function reset(message = "") {
  snapshot = null;
  tabId = null;
  steps = [];
  next = 0;
  lastClick = null;
  $("goalLabel").hidden = true;
  $("planBtn").hidden = true;
  $("resetBtn").hidden = true;
  $("stepsCard").hidden = true;
  $("steps").replaceChildren();
  $("recheckBtn").hidden = true;
  $("recheckState").textContent = "";
  $("planState").textContent = message;
}

const NO_ACCESS =
  "Bu tabni o'qishga ruxsat yo'q. Shu tabda brauzer panelidagi Optimus belgisini bosing va «Yon panelda ochish»ni tanlang. " +
  "(chrome://, Web Store va shunga o'xshash sahifalar o'qilmaydi.)";

$("readBtn").addEventListener("click", async () => {
  reset();
  $("readState").textContent = "";
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab || tab.id === undefined) throw new Error("no_tab");
    // Works only where the user granted activeTab by invoking Optimus on this tab.
    const [injection] = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: snapshotPage });
    const page = injection?.result;
    if (!page?.ok) throw new Error("no_result");
    snapshot = page;
    tabId = tab.id;
    $("readState").textContent = describeActionPreview(
      buildActionRequest(page, "-")?.preview ?? { origin: page.origin, elements: 0, chars: 0, skipped: 0 },
    );
    $("goalLabel").hidden = false;
    $("planBtn").hidden = false;
    $("resetBtn").hidden = false;
  } catch {
    $("readState").textContent = NO_ACCESS;
  }
});

$("resetBtn").addEventListener("click", () => reset("Bekor qilindi. Sahifada hech narsa qilinmadi."));

$("planBtn").addEventListener("click", async () => {
  const request = buildActionRequest(snapshot, $("goal").value);
  if (!request) {
    $("planState").textContent = "Avval nima qilish kerakligini yozing.";
    return;
  }
  $("planBtn").hidden = true;
  $("planState").textContent = "Optimus reja tuzmoqda…";
  try {
    const { apiBase, token } = await server();
    const granted = await chrome.permissions.request({ origins: [originPattern(apiBase)] });
    if (!granted) throw new Error("Optimus serveriga ruxsat berilmadi.");
    const res = await fetch(`${apiBase}${CHAT_PATH}`, {
      method: "POST",
      credentials: "omit",
      cache: "no-store",
      headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: JSON.stringify({ message: request.message }),
    });
    const body = await res.json().catch(() => null);
    if (!res.ok) throw new Error(body?.error?.message ?? `HTTP ${res.status}`);
    const plan = parseActionPlan(body?.message?.content ?? "", snapshot);
    const rejected = plan.rejected.length
      ? ` ${plan.rejected.length} ta qadam rad etildi: ${plan.rejected.map((r) => `${r.n}) ${r.reason}`).join("; ")}.`
      : "";
    $("planState").textContent = plan.ok ? `Reja tayyor: ${plan.steps.length} qadam.${rejected}` : `${plan.reason}${rejected}`;
    if (!plan.ok) {
      $("planBtn").hidden = false;
      return;
    }
    steps = plan.steps;
    next = 0;
    renderSteps();
  } catch (error) {
    $("planState").textContent = `Xatolik: ${error?.message ?? error}`;
    $("planBtn").hidden = false;
  }
});

function renderSteps() {
  const items = steps.map((step, i) => {
    const li = document.createElement("li");
    const what = document.createElement("div");
    what.textContent = describeStep(step); // text, never HTML
    li.append(what);
    if (step.why) {
      const why = document.createElement("div");
      why.className = "why";
      why.textContent = step.why;
      li.append(why);
    }
    if (step.risky) {
      const label = document.createElement("label");
      label.className = "risky";
      const box = document.createElement("input");
      box.type = "checkbox";
      box.id = `confirm${i}`;
      label.append(box, " Bu amal pul sarflashi, nimanidir yuborishi yoki o'chirishi mumkin. Tushundim, bajarilsin.");
      li.append(label);
    }
    const button = document.createElement("button");
    button.className = "btn";
    button.type = "button";
    button.textContent = "Bajarish";
    button.disabled = i !== next;
    button.addEventListener("click", () => void runStep(i, button));
    const result = document.createElement("div");
    result.className = "result muted";
    result.id = `result${i}`;
    li.append(button, result);
    return li;
  });
  $("steps").replaceChildren(...items);
  $("stepsCard").hidden = false;
}

function stopRemaining(from, reason) {
  for (let j = from; j < steps.length; j += 1) {
    const out = $(`result${j}`);
    if (out && !out.textContent) out.textContent = reason;
  }
  next = steps.length;
  for (const b of $("steps").querySelectorAll("button")) b.disabled = true;
}

async function runStep(i, button) {
  if (i !== next) return;
  const step = steps[i];
  const out = $(`result${i}`);
  if (step.risky && !$(`confirm${i}`)?.checked) {
    out.dataset.status = "unknown";
    out.textContent = "Avval yuqoridagi tasdiq belgisini qo'ying.";
    return;
  }
  const [active] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!active || active.id !== tabId) {
    out.dataset.status = "not_verified";
    out.textContent = "Boshqa tab tanlangan. O'qilgan tabga qayting.";
    return;
  }
  button.disabled = true;
  let result = null;
  try {
    const [injection] = await chrome.scripting.executeScript({ target: { tabId }, func: performStep, args: [step] });
    result = injection?.result ?? null;
  } catch {
    result = null;
  }
  const view = describeVerification(step, result);
  out.dataset.status = view.status;
  out.textContent = view.text;
  if (!result?.ok) {
    stopRemaining(i + 1, "To'xtatildi: oldingi qadam bajarilmadi. Sahifani qayta o'qing.");
    return;
  }
  lastClick = step.action === "click" ? { before: result.before } : null;
  $("recheckBtn").hidden = !lastClick;
  $("recheckState").textContent = "";
  if (result.after && result.after.url !== step.url) {
    stopRemaining(i + 1, "To'xtatildi: sahifa manzili o'zgardi. Davom etish uchun sahifani qayta o'qing.");
    return;
  }
  next = i + 1;
  const nextButton = $("steps").querySelectorAll("button")[next];
  if (nextButton) nextButton.disabled = false;
  else $("planState").textContent = "Reja tugadi. Natijani sahifada o'zingiz ham ko'rib chiqing.";
}

$("recheckBtn").addEventListener("click", async () => {
  if (!lastClick || tabId === null) return;
  let now = null;
  try {
    const [injection] = await chrome.scripting.executeScript({ target: { tabId }, func: observePage });
    now = injection?.result ?? null;
  } catch {
    now = null;
  }
  const view = describeRecheck(lastClick.before, now);
  $("recheckState").dataset.status = view.status;
  $("recheckState").textContent = view.text;
});
