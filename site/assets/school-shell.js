// Shared behavior for the School Admin sidebar and top bar.
(() => {
const $ = (selector) => document.querySelector(selector);
const schoolNav = $("#school-nav");
const navMarker = document.createElement("span");
navMarker.className = "nav-marker";
navMarker.setAttribute("aria-hidden", "true");
navMarker.hidden = true;
schoolNav.prepend(navMarker);
let markerFrame;
function syncSchoolNav() {
  cancelAnimationFrame(markerFrame);
  markerFrame = requestAnimationFrame(() => {
    const link = schoolNav.querySelector('[aria-current="page"]');
    const group = link?.closest(".school-group");
    for (const summary of schoolNav.querySelectorAll(".school-group summary")) {
      summary.dataset.current = String(summary.parentElement === group);
    }
    const target = group?.querySelector("summary") || link;
    if (!target || !target.offsetHeight) { navMarker.hidden = true; return; }
    navMarker.style.setProperty("--nav-marker-y", (target.getBoundingClientRect().top - schoolNav.getBoundingClientRect().top) + "px");
    navMarker.style.setProperty("--nav-marker-h", target.offsetHeight + "px");
    navMarker.hidden = false;
    schoolNav.classList.add("has-marker");
  });
}
if ("ResizeObserver" in window) new ResizeObserver(syncSchoolNav).observe(schoolNav);
else window.addEventListener("resize", syncSchoolNav);
for (const link of schoolNav.querySelectorAll("a")) {
  const name = link.textContent.trim();
  if (name) { link.setAttribute("aria-label", name); link.title = name; }
}
// Presentation only: the existing dashboard API and write paths remain unchanged.
const collapseSidebar = $("#collapse-sidebar");
const followupsButton = $("#followups-bell");
for (const summary of schoolNav.querySelectorAll(".school-group summary")) {
  summary.addEventListener("click", () => {
    if (document.body.classList.contains("nav-compact") && matchMedia("(min-width: 781px)").matches) setCompactNav(false);
  });
}
for (const group of schoolNav.querySelectorAll(".school-group")) group.addEventListener("toggle", syncSchoolNav);

const followupsPanel = $("#followups-panel");
function setCompactNav(compact) {
  document.body.classList.toggle("nav-compact", compact);
  if (compact) for (const group of schoolNav.querySelectorAll(".school-group[open]")) group.open = false;
  collapseSidebar.setAttribute("aria-expanded", String(!compact));
  collapseSidebar.setAttribute("aria-label", compact ? "Expand sidebar" : "Collapse sidebar");
  collapseSidebar.title = collapseSidebar.getAttribute("aria-label");
}
try { setCompactNav(localStorage.getItem("eduos-v18-nav-compact") !== "no"); } catch { setCompactNav(true); }
collapseSidebar.addEventListener("click", () => {
  const compact = !document.body.classList.contains("nav-compact");
  setCompactNav(compact);
  try { localStorage.setItem("eduos-v18-nav-compact", compact ? "yes" : "no"); } catch {}
});
function setFollowups(open, pointer = false) {
  followupsPanel.classList.toggle("is-pointer-open", open && pointer);
  followupsPanel.hidden = !open;
  followupsButton.setAttribute("aria-expanded", String(open));
}
followupsButton.addEventListener("click", (event) => setFollowups(followupsPanel.hidden, event.detail > 0));
document.addEventListener("click", (event) => {
  if (!followupsPanel.hidden && !followupsPanel.contains(event.target) && !followupsButton.contains(event.target)) setFollowups(false);
});
followupsPanel.addEventListener("click", (event) => { if (event.target.closest("a")) setFollowups(false); });
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !followupsPanel.hidden) { setFollowups(false); followupsButton.focus(); }
});

const active = schoolNav.querySelector('[aria-current="page"]')?.closest(".school-group");
if (active && (!document.body.classList.contains("nav-compact") || matchMedia("(max-width: 780px)").matches)) active.open = true;
syncSchoolNav();
window.eduosSchoolShell = { syncNav: syncSchoolNav };

if (document.body.classList.contains("school-feature")) {
  followupsButton.addEventListener("click", async () => {
    if (followupsPanel.hidden || !navigator.onLine) return;
    try {
      const response = await fetch("/api/admin/dashboard");
      if (!response.ok) return;
      const { students } = await response.json();
      const unmarked = students.filter((item) => !item.status).length;
      const owing = students.filter((item) => item.term_fee > item.paid).length;
      $("#followups-summary").textContent = unmarked || owing
        ? unmarked + " unmarked attendance records and " + owing + " learners with outstanding fees today."
        : "No attendance or fee follow-ups right now.";
      $("#bell-dot").hidden = !unmarked && !owing;
    } catch { /* The overview link remains available. */ }
  });
}
})();
