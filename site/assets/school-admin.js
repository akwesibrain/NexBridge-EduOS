const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];
const views = { overview: "Overview", learners: "Learners", attendance: "Attendance", fees: "Finance" };
const statuses = ["present", "late", "absent"];
const numberFormat = new Intl.NumberFormat("en-GH", { maximumFractionDigits: 2 });
const longDay = new Intl.DateTimeFormat("en-GH", { weekday: "long", month: "long", day: "numeric", timeZone: "UTC" });
const shortDay = new Intl.DateTimeFormat("en-GH", { month: "short", day: "numeric", timeZone: "UTC" });
const weekday = new Intl.DateTimeFormat("en-GH", { weekday: "short", timeZone: "UTC" });
let dashboard;
let activeRequest = 0;
let toastTimer;

const timestamp = (day) => new Date(`${day}T00:00:00Z`);
const amount = (pesewas) => `GH₵${numberFormat.format(pesewas / 100)}`;
const learnerCode = (id) => `SR-${String(id).padStart(4, "0")}`;
const balance = (learner) => Math.max(0, learner.term_fee - learner.paid);
const capitalise = (word) => word[0].toUpperCase() + word.slice(1);
const escapeHTML = (value) => String(value).replace(/[&<>"']/g, (character) => (
  { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[character]
));

async function request(path, payload) {
  const response = await fetch(path, payload === undefined ? undefined : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (response.status === 401) {
    location.assign("/login");
    throw new Error("Your session has expired.");
  }
  if (!(response.headers.get("Content-Type") || "").includes("application/json")) {
    throw new Error("The workspace could not read the server response.");
  }
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "The request could not be completed.");
  return data;
}

const schoolNav = $("#school-nav");
const syncSchoolNav = window.eduosSchoolShell.syncNav;
let motionView;
let chartMotionTimer;

function startChartMotion() {
  const chart = $("#attendance-chart");
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  clearTimeout(chartMotionTimer);
  chart.classList.add("chart-motion-on");
  chartMotionTimer = setTimeout(() => chart.classList.remove("chart-motion-on"), 600);
}

function renderView() {
  const key = location.hash.slice(1);
  if (key === "admin-main") return;
  const view = Object.hasOwn(views, key) ? key : "overview";
  for (const section of $$(".admin-view")) section.hidden = section.id !== view;
  for (const link of $$("[data-nav]")) {
    if (link.dataset.nav === view) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  syncSchoolNav();
  if (view !== motionView && view === "overview" && $("#attendance-chart").childElementCount) startChartMotion();
  motionView = view;
  $("#current-view").textContent = views[view];
  document.title = `${views[view]} | NexBridge EduOs School Admin`;
}

function updateOptions(select, options, blankLabel) {
  const current = select.value;
  const nodes = options.map(([value, label]) => new Option(label, value));
  if (blankLabel) nodes.unshift(new Option(blankLabel, ""));
  select.replaceChildren(...nodes);
  if (nodes.some((option) => option.value === current)) select.value = current;
}

function showToast(text, error = false) {
  const toast = $("#admin-toast");
  clearTimeout(toastTimer);
  toast.hidden = false;
  toast.classList.toggle("error", error);
  toast.textContent = text;
  toastTimer = setTimeout(() => { toast.hidden = true; }, 4600);
}

function learnerCell(learner) {
  const initials = learner.name.split(/\s+/).slice(0, 2).map((word) => word[0]).join("").toUpperCase();
  return `<span class="learner-cell"><span class="learner-avatar" aria-hidden="true">${escapeHTML(initials)}</span><span><b>${escapeHTML(learner.name)}</b><small>${learnerCode(learner.id)}</small></span></span>`;
}

function emptyRow(columns, message) {
  return `<tr><td class="empty-state" colspan="${columns}">${escapeHTML(message)}</td></tr>`;
}

function renderSchoolWeek(day, latestDay) {
  const anchor = new Date(day + "T12:00:00Z");
  const monday = new Date(anchor);
  monday.setUTCDate(anchor.getUTCDate() - (anchor.getUTCDay() + 6) % 7);
  const title = new Intl.DateTimeFormat("en-GH", { month: "long", year: "numeric", timeZone: "UTC" });
  const shortWeekday = new Intl.DateTimeFormat("en-GH", { weekday: "short", timeZone: "UTC" });
  $("#week-month").textContent = title.format(anchor);
  const buttons = Array.from({ length: 7 }, (_, index) => {
    const date = new Date(monday);
    date.setUTCDate(monday.getUTCDate() + index);
    const key = date.toISOString().slice(0, 10);
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.day = key;
    button.disabled = key > latestDay;
    button.setAttribute("aria-label", longDay.format(timestamp(key)));
    button.setAttribute("aria-pressed", String(key === day));
    const label = document.createElement("small");
    label.textContent = shortWeekday.format(date);
    const number = document.createElement("b");
    number.textContent = String(date.getUTCDate());
    button.append(label, number);
    button.addEventListener("click", async () => {
      if (key === dashboard?.day) return;
      await refresh(key, true);
      $("#week-days button[aria-pressed='true']")?.focus({ preventScroll: true });
    });
    return button;
  });
  $("#week-days").replaceChildren(...buttons);
}

function renderOverview() {
  const { students, trend, day, collected, payments } = dashboard;
  const checkedIn = students.filter((learner) => ["present", "late"].includes(learner.status)).length;
  const marked = students.filter((learner) => learner.status).length;
  const owing = students.filter((learner) => balance(learner) > 0);
  renderFollowups(students, owing);
  const prefs = dashboard.settings;
  $("#overview-date").textContent = [prefs?.display_name || "Sunbird Ridge Academy", prefs?.overview_term,
    longDay.format(timestamp(day))].filter(Boolean).join(" · ");
  renderSchoolWeek(day, dashboard.today);
  $("#metric-learners").textContent = String(students.length);
  $("#metric-classes").textContent = `Across ${new Set(students.map((student) => student.class_name)).size} class groups`;
  $("#metric-attendance").textContent = marked ? `${Math.round(checkedIn * 100 / marked)}%` : "—";
  $("#metric-attendance-detail").textContent = `${marked} of ${students.length} marked`;
  $("#metric-collected").textContent = amount(collected);
  $("#metric-outstanding").textContent = amount(owing.reduce((total, learner) => total + balance(learner), 0));
  $("#metric-debtors").textContent = `${owing.length} open ${owing.length === 1 ? "balance" : "balances"}`;
  const scale = Math.max(1, ...trend.map((item) => item.count), students.length);
  const chartIsEmpty = !$("#attendance-chart").childElementCount;
  $("#attendance-chart").innerHTML = trend.map((column) => `
    <button type="button" class="chart-column" data-chart-day="${escapeHTML(column.day)}" aria-pressed="${column.day === day}" aria-label="${longDay.format(timestamp(column.day))}: ${column.count} checked in">
      <span class="chart-track" aria-hidden="true"><span class="chart-value">${column.count}</span>
        <span class="chart-bar" style="--bar-height:${Math.round(column.count * 108 / scale)}px"></span>
      </span>
      <span class="chart-label">${weekday.format(timestamp(column.day))}</span>
    </button>`).join("");
  if (chartIsEmpty && motionView === "overview") startChartMotion();
  $("#recent-payments").innerHTML = payments.length ? payments.slice(0, 4).map((payment) => `
    <li><div>${escapeHTML(payment.name)}<small>${escapeHTML(payment.method)} · ${shortDay.format(timestamp(payment.day))}</small></div><strong>${amount(payment.amount)}</strong></li>`).join("")
    : '<li class="empty-state">No payments have been recorded.</li>';
}

const learnerSort = {key:"", direction:1};
const learnerCollator = new Intl.Collator("en-GH", {numeric:true, sensitivity:"base"});
function renderLearners() {
  if (!dashboard) return;
  const query = $("#learner-search").value.trim().toLowerCase();
  const chosenClass = $("#learner-class").value;
  const fees = $("#learner-fees").value;
  const matches = dashboard.students.filter((learner) => (!chosenClass || learner.class_name === chosenClass) &&
    (!fees || (fees === "owing" ? balance(learner) > 0 : balance(learner) === 0)) &&
    (!query || (learner.name + " " + learnerCode(learner.id) + " " + learner.guardian).toLowerCase().includes(query)));
  if (learnerSort.key) {
    matches.sort((a,b) => learnerSort.direction * (learnerSort.key === "balance"
      ? balance(a) - balance(b)
      : learnerCollator.compare(a[learnerSort.key === "class" ? "class_name" : "name"], b[learnerSort.key === "class" ? "class_name" : "name"])));
  }
  $("#learner-clear").hidden = !(query || chosenClass || fees);
  $("#learner-rows").innerHTML = matches.map((learner) => `
    <tr><th scope="row"><a class="learner-profile-link" href="/school-admin/learner?id=${learner.id}">${learnerCell(learner)}</a></th><td>${escapeHTML(learner.class_name)}</td>
    <td>${escapeHTML(learner.guardian)}</td><td>${amount(balance(learner))}</td></tr>`).join("") ||
    emptyRow(4, "No learners match these filters.");
  $("#learner-count").textContent = `Showing ${matches.length} of ${dashboard.students.length} learners`;
}

function renderAttendance() {
  if (!dashboard) return;
  const chosenClass = $("#attendance-class").value;
  const matches = dashboard.students.filter((learner) => !chosenClass || learner.class_name === chosenClass);
  const counts = statuses.map((status) => matches.filter((learner) => learner.status === status).length);
  $("#attendance-count").textContent = `${counts[0]} present · ${counts[1]} late · ${counts[2]} absent · ${matches.length - counts.reduce((a, b) => a + b, 0)} unmarked`;
  $("#attendance-rows").innerHTML = matches.map((learner) => `
    <tr><th scope="row">${learnerCell(learner)}</th><td>${escapeHTML(learner.class_name)}</td><td>
      <div class="status-options" role="group" aria-label="Attendance for ${escapeHTML(learner.name)}">
      ${statuses.map((status) => `<button type="button" class="status-button" data-learner="${learner.id}" data-value="${status}"
        aria-pressed="${learner.status === status}">${capitalise(status)}</button>`).join("")}
      </div></td></tr>`).join("") || emptyRow(3, "There are no learners in this class.");
}

function renderFees() {
  const owing = dashboard.students.filter((learner) => balance(learner) > 0);
  $("#balance-total").textContent = `${amount(owing.reduce((total, learner) => total + balance(learner), 0))} across ${owing.length} learner accounts`;
  $("#balance-rows").innerHTML = owing.map((learner) => `
    <tr><th scope="row">${learnerCell(learner)}</th><td>${amount(learner.term_fee)}</td>
    <td>${amount(learner.paid)}</td><td class="balance-due">${amount(balance(learner))}</td>
    <td><button type="button" class="button subtle" data-record-payment="${learner.id}" aria-label="Record payment for ${escapeHTML(learner.name)}">Record payment</button></td></tr>`).join("") ||
    emptyRow(5, "All term fees are settled.");
  $("#payment-rows").innerHTML = dashboard.payments.map((payment) => `
    <tr><th scope="row"><a class="text-action" href="/school-admin/receipt?id=${payment.id}">SR-P${String(payment.id).padStart(4, "0")}</a></th><td>${escapeHTML(payment.name)}</td>
    <td>${shortDay.format(timestamp(payment.day))}</td><td>${escapeHTML(payment.method)}</td><td>${amount(payment.amount)}</td></tr>`).join("") ||
    emptyRow(5, "No payments have been recorded.");
}

function renderDashboard() {
  const classOptions = dashboard.classes.map((item) => [item, item]);
  updateOptions($("#learner-class"), classOptions, "All classes");
  updateOptions($("#attendance-class"), classOptions, "All classes");
  $("#attendance-date").max = dashboard.today;
  $("#attendance-date").value = dashboard.day;
  renderOverview();
  renderLearners();
  renderAttendance();
  renderFees();
}

async function refresh(day = dashboard?.day, changingDate = false) {
  const requestNumber = ++activeRequest;
  if (changingDate) $("#attendance-date").disabled = true;
  try {
    const query = day ? `?${new URLSearchParams({ day })}` : "";
    const snapshot = await request(`/api/admin/dashboard${query}`);
    if (requestNumber !== activeRequest) return;
    dashboard = snapshot;
    $("#load-error").hidden = true;
    renderDashboard();
  } catch (error) {
    if (requestNumber !== activeRequest) return;
    $("#load-error-message").textContent = error.message;
    $("#load-error").hidden = false;
    if (dashboard) $("#attendance-date").value = dashboard.day;
  } finally {
    if (requestNumber === activeRequest) $("#attendance-date").disabled = false;
  }
}

const learnerDialog = $("#learner-dialog");
const paymentDialog = $("#payment-dialog");
const learnerForm = $("#learner-form");
const paymentForm = $("#payment-form");

function openLearnerForm() {
  if (!dashboard) return;
  learnerForm.reset();
  learnerForm.querySelector(".form-error").hidden = true;
  updateOptions(learnerForm.elements.class_name, dashboard.classes.map((item) => [item, item]), "Choose a class");
  learnerForm.elements.class_name.value = "";
  learnerDialog.showModal();
}

function setPaymentLimit() {
  const selected = dashboard.students.find((item) => item.id === Number(paymentForm.elements.student_id.value));
  if (selected) paymentForm.elements.amount.max = String(balance(selected) / 100);
  else paymentForm.elements.amount.removeAttribute("max");
}

function openPaymentForm(id) {
  if (!dashboard) return;
  const owing = dashboard.students.filter((item) => balance(item) > 0);
  if (!owing.length) {
    showToast("All term fees are settled.");
    return;
  }
  paymentForm.reset();
  paymentForm.querySelector(".form-error").hidden = true;
  paymentForm.dataset.reference = crypto.randomUUID();
  updateOptions(paymentForm.elements.student_id, owing.map((item) => [item.id, `${item.name} · ${amount(balance(item))} due`]), "Choose a learner");
  paymentForm.elements.student_id.value = id || "";
  updateOptions(paymentForm.elements.method, dashboard.payment_methods.map((item) => [item, item]));
  paymentForm.elements.day.max = dashboard.today;
  paymentForm.elements.day.value = dashboard.day;
  setPaymentLimit();
  paymentDialog.showModal();
}

async function submitDialog(event, dialog, path, success, prepare) {
  event.preventDefault();
  const form = event.currentTarget;
  const submit = form.querySelector('[type="submit"]');
  const error = form.querySelector(".form-error");
  submit.disabled = true;
  error.hidden = true;
  try {
    const payload = Object.fromEntries(new FormData(form));
    if (prepare) prepare(payload);
    await request(path, payload);
    dialog.close();
    showToast(success);
    await refresh();
  } catch (problem) {
    error.textContent = problem.message;
    error.hidden = false;
  } finally {
    submit.disabled = false;
  }
}

function renderFollowups(students, owing) {
  const pending = new Map();
  students.forEach((learner) => {
    if (!learner.status) pending.set(learner.class_name, (pending.get(learner.class_name) || 0) + 1);
  });
  const total = [...pending.values()].reduce((sum, value) => sum + value, 0);
  const progress = $("#register-progress");
  progress.max = Math.max(1, students.length);
  progress.value = students.length - total;
  progress.hidden = students.length === 0;
  progress.setAttribute("aria-valuetext", progress.value + " of " + students.length + " learner records marked");
  $("#followups-attendance").textContent = total ? total + " unmarked across " + pending.size + (pending.size === 1 ? " class" : " classes") : "All learner attendance marked";
  $("#followups-fees").textContent = owing.length ? owing.length + (owing.length === 1 ? " learner has an open balance" : " learners have open balances") : "No outstanding learner fees";
  const queue = dashboard.office_queue || {};
  const queueItems = [
    ["#queue-admissions", queue.admissions, "application waiting", "applications waiting"],
    ["#queue-results", queue.results, "result sheet not published", "result sheets not published"],
    ["#queue-payments", queue.checkouts, "checkout awaiting verification", "checkouts awaiting verification"],
  ];
  for (const [selector, count, singular, plural] of queueItems) {
    $(selector).textContent = Number.isInteger(count) ? (count === 0 ? "Nothing pending" : count + " " + (count === 1 ? singular : plural)) : "Status unavailable";
  }
  const hasOpenWork = total || owing.length || queueItems.some(([, count]) => count > 0);
  $("#bell-dot").hidden = !hasOpenWork;
  $("#followups-summary").textContent = hasOpenWork ? "Review the school office work queue." : "No open items in the school office queue.";
  const controls = [...pending.entries()].slice(0, 4).map(([name, count]) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = name + " · " + count;
    button.addEventListener("click", () => {
      $("#attendance-class").value = name;
      renderAttendance();
      location.hash = "attendance";
    });
    return button;
  });
  $("#followups-classes").replaceChildren(...controls);
}

window.addEventListener("hashchange", renderView);
$("#quick-search").addEventListener("click", () => {
  location.hash = "learners";
  renderView();
  $("#learner-search").focus();
});
$("#retry-load").addEventListener("click", () => refresh());
$("#learner-search").addEventListener("input", renderLearners);
$("#learner-class").addEventListener("change", renderLearners);
$("#learner-fees").addEventListener("change", renderLearners);
$("#learner-clear").addEventListener("click", () => {
  for (const id of ["learner-search","learner-class","learner-fees"]) document.getElementById(id).value = "";
  renderLearners();
  $("#learner-search").focus();
});
for (const button of $$("[data-learner-sort]")) button.addEventListener("click", () => {
  const key = button.dataset.learnerSort;
  learnerSort.direction = learnerSort.key === key ? -learnerSort.direction : key === "balance" ? -1 : 1;
  learnerSort.key = key;
  for (const other of $$("[data-learner-sort]")) {
    const header = other.closest("th");
    other.querySelector("span").textContent = other !== button ? "↕" : learnerSort.direction === 1 ? "↑" : "↓";
    if (other === button) header.setAttribute("aria-sort", learnerSort.direction === 1 ? "ascending" : "descending");
    else header.removeAttribute("aria-sort");
  }
  renderLearners();
});

$("#attendance-class").addEventListener("change", renderAttendance);
$("#attendance-chart").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-chart-day]");
  const day = button?.dataset.chartDay;
  if (!day || day === dashboard?.day) return;
  const restoreFocus = document.activeElement === button;
  await refresh(day, true);
  if (restoreFocus && document.activeElement === document.body) $("#attendance-chart [aria-pressed='true']")?.focus({preventScroll: true});
});
$("#attendance-date").addEventListener("change", (event) => refresh(event.target.value || undefined, true));
for (const button of $$("[data-add-learner]")) button.addEventListener("click", openLearnerForm);
for (const button of $$("[data-close-dialog]")) button.addEventListener("click", () => button.closest("dialog").close());
$("#fees").addEventListener("click", (event) => {
  const button = event.target.closest("[data-record-payment]");
  if (button) openPaymentForm(button.dataset.recordPayment);
});
paymentForm.elements.student_id.addEventListener("change", setPaymentLimit);
learnerForm.addEventListener("submit", (event) => submitDialog(event, learnerDialog, "/api/admin/students", "Learner added."));
paymentForm.addEventListener("submit", (event) => submitDialog(event, paymentDialog, "/api/admin/payments", "Payment recorded.", (payload) => {
  payload.student_id = Number(payload.student_id);
  payload.reference = paymentForm.dataset.reference;
}));
$("#attendance-rows").addEventListener("click", async (event) => {
  const button = event.target.closest(".status-button");
  if (!button || button.getAttribute("aria-pressed") === "true") return;
  const { learner, value } = button.dataset;
  const day = dashboard.day;
  for (const option of button.parentElement.children) option.disabled = true;
  try {
    await request("/api/admin/attendance", { day, student_id: Number(learner), status: value });
    showToast(`Attendance saved as ${value}.`);
    if (dashboard.day === day && !$("#attendance-date").disabled) {
      await refresh(day);
      $(`[data-learner="${learner}"][data-value="${value}"]`)?.focus({ preventScroll: true });
    }
  } catch (error) {
    showToast(error.message, true);
  } finally {
    if (button.isConnected) for (const option of button.parentElement.children) option.disabled = false;
  }
});

renderView();
if (new URLSearchParams(location.search).get("focus") === "learner" && location.hash === "#learners") window.addEventListener("load", () => requestAnimationFrame(() => $("#learner-search").focus()), {once:true});
refresh(undefined, true);
document.querySelector('form[action="/demo/end"]').addEventListener("submit", () => {
  sessionStorage.removeItem("nexbridge-offline");
});
