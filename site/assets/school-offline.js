const prepare = document.querySelector("#prepare");
const sync = document.querySelector("#sync");
const clear = document.querySelector("#clear");
const status = document.querySelector("#offline-status");
const tool = document.querySelector("#offline-tool");
const form = document.querySelector("#offline-form");
const fromPortal = new URLSearchParams(location.search).get("from") === "portal";
const storageKey = fromPortal ? "nexbridge-offline-teacher" : "nexbridge-offline";
const endpoint = "/api/school/offline" + (fromPortal ? "?from=portal" : "");
let state = null;
try {
  const saved = JSON.parse(sessionStorage.getItem(storageKey) || "null");
  if (Array.isArray(saved?.learners) && Array.isArray(saved.timetable) && Array.isArray(saved.queue)) state = saved;
} catch { /* An unreadable cache can be prepared again. */ }
let flushing = false;
let preparing = false;

function tell(message) { status.textContent = message; }
function persist() { sessionStorage.setItem(storageKey, JSON.stringify(state)); }
function localDate() {
  const day = new Date();
  return [day.getFullYear(), day.getMonth() + 1, day.getDate()].map((n) => String(n).padStart(2, "0")).join("-");
}
function toggleFields() {
  for (const label of form.querySelectorAll("[data-kind]")) {
    label.hidden = !label.dataset.kind.split(" ").includes(tool.value);
    for (const input of label.querySelectorAll("input,select,textarea")) input.disabled = label.hidden;
  }
}
function render() {
  document.querySelector("#offline-work").hidden = !state;
  document.querySelector("#offline-timetable").hidden = !state;
  sync.disabled = !state?.queue.length || flushing || preparing;
  clear.disabled = !state || flushing || preparing;
  if (!state) return;
  const learner = form.elements.student_id.value;
  const group = form.elements.class_name.value;
  form.elements.student_id.replaceChildren(...state.learners.map((learner) => new Option(learner.name, learner.id)));
  form.elements.class_name.replaceChildren(...Array.from(new Set(state.learners.map((learner) => learner.class_name)), (name) => new Option(name)));
  if ([...form.elements.student_id.options].some((option) => option.value === learner)) form.elements.student_id.value = learner;
  if ([...form.elements.class_name.options].some((option) => option.value === group)) form.elements.class_name.value = group;
  form.elements.day.value ||= localDate();
  form.elements.day.max = localDate();
  const schedule = state.timetable.map((item) => {
    const row = document.createElement("li");
    row.textContent = item.weekday + ", " + item.begins + "–" + item.ends + " · " + item.class_name + " · " + item.subject;
    return row;
  });
  document.querySelector("#schedule-list").replaceChildren(...schedule);
  toggleFields();
}

async function flush() {
  if (flushing || preparing || !state?.queue.length) return;
  flushing = true;
  sync.disabled = clear.disabled = true;
  try {
    while (state.queue.length) {
      const response = await fetch(endpoint, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(state.queue[0]),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "This entry is still queued.");
      state.queue.shift();
      persist();
    }
    tell("All saved work has synced.");
  } catch (error) {
    tell(state.queue.length + " queued. " + (error instanceof TypeError ? "Waiting for a connection." : error.message));
  } finally {
    flushing = false;
    render();
  }
}

prepare.addEventListener("click", async () => {
  if (flushing || preparing) return;
  preparing = prepare.disabled = true;
  sync.disabled = clear.disabled = true;
  try {
    const response = await fetch(endpoint, { cache: "no-store" });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error);
    if (!("serviceWorker" in navigator)) throw new Error("This browser does not support the offline tools.");
    await navigator.serviceWorker.register("/school-offline-worker.js");
    await navigator.serviceWorker.ready;
    state = { learners: data.learners, timetable: data.timetable, queue: state?.queue || [] };
    persist();
    render();
    tell("Ready offline in this tab.");
  } catch (error) {
    tell(error.message || "Could not prepare the class.");
  } finally {
    preparing = prepare.disabled = false;
    render();
  }
  await flush();
});
tool.addEventListener("change", toggleFields);
sync.addEventListener("click", flush);
clear.addEventListener("click", () => {
  if (state?.queue.length && !window.confirm("Discard unsynced entries from this tab?")) return;
  state = null;
  sessionStorage.removeItem(storageKey);
  render();
  tell("Offline data cleared from this tab.");
});
form.addEventListener("submit", (event) => {
  event.preventDefault();
  if (!state) return;
  const entry = Object.fromEntries(new FormData(form));
  entry.kind = tool.value;
  if (entry.student_id) entry.student_id = Number(entry.student_id);
  if (entry.kind === "lesson") entry.draft_key = crypto.randomUUID();
  state.queue.push(entry);
  try {
    persist();
  } catch {
    state.queue.pop();
    tell("This tab could not save the entry. Free up browser storage and try again.");
    return;
  }
  tell(state.queue.length + " entry saved for sync.");
  flush();
});
window.addEventListener("online", flush);
if (fromPortal) {
  const back = document.querySelector("#offline-back");
  if (back) {
    back.href = "/portal";
    back.textContent = "Teacher portal";
  }
}
render();
if (state) {
  tell(state.queue.length + " saved entries waiting to sync.");
  flush();
}
