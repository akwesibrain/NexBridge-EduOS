// Shared School Admin loading states. No requests are delayed or intercepted.
(() => {
  const content = document.querySelector(".admin-content");
  if (!content) return;
  const line = (size = "medium") => '<span class="sk-line sk-' + size + '"></span>';
  const card = (body) => '<div class="sk-card">' + body + '</div>';
  const table = () => card('<div class="sk-table-head">' + line("short") + line("medium") + '</div>' +
    Array.from({length:7}, () => '<div class="sk-row"><span class="sk-avatar"></span>' + line() + line("short") + line() + line("small") + '</div>').join(""));
  const chart = () => card(line("short") + '<div class="sk-chart">' +
    [46,68,55,86,72,96,64].map(height => '<i style="--sk-height:' + height + '%"></i>').join("") + '</div>');
  const metrics = () => '<div class="sk-metrics">' + Array.from({length:4}, () => card(line("short") + line("value") + line("small"))).join("") + '</div>';
  function category(target = location.href) {
    const url = new URL(target,location.href);
    const path = url.pathname;
    if (path === "/workspace" || path === "/school-admin" || path === "/school-admin/") {
      return ["#learners","#attendance","#fees"].includes(url.hash) ? "table" : "dashboard";
    }
    if (path.includes("/settings")) return "settings";
    if (["accounts","finance-summary","payroll","payroll-summary","canteen","petty-cash","stock","books","bus","pickup"].some(key => path.includes("/school-admin/"+key))) return "operations";
    return "table";
  }
  function layout(kind) {
    const heading = '<div class="sk-heading"><div>' + line("title") + line("long") + '</div>' + line("button") + '</div>';
    if (kind === "dashboard") {
      return heading + metrics() + card(line("short") + line("title") + line("long") + line("button")) +
        '<div class="sk-columns">' + chart() + chart() + '</div>' + table();
    }
    if (kind === "settings") {
      return heading + '<div class="sk-settings">' +
        card(Array.from({length:9},()=>line()).join("")) +
        card(line("title") + '<div class="sk-form">' + Array.from({length:6},() => '<div>' + line("short") + line("field") + '</div>').join("") + '</div>' + line("button")) + '</div>';
    }
    if (kind === "operations") {
      return heading + metrics() + chart() + table();
    }
    return heading + table() + table();
  }
  const skeleton = document.createElement("div");
  skeleton.className = "school-skeleton";
  skeleton.setAttribute("aria-hidden","true");
  skeleton.hidden = true;
  content.prepend(skeleton);
  const live = document.createElement("span");
  live.className = "sr-only";
  live.setAttribute("role","status");
  live.setAttribute("aria-live","polite");
  content.before(live);
  let current = null;
  let serial = 0;
  let timer;
  let watchdog;
  function render(token) {
    if (current !== token || skeleton.hidden === false) return;
    skeleton.innerHTML = layout(token.kind);
    skeleton.hidden = false;
    content.dataset.skeletonBusy = "yes";
    live.textContent = "Loading school information";
  }
  function begin(kind = category(), delay = 0, navigation = false) {
    // A pending navigation takes priority over stale in-page fetch completion.
    if (current?.navigation && !navigation) return null;
    clearTimeout(timer);
    clearTimeout(watchdog);
    const token = {id:++serial,kind,navigation};
    current = token;
    content.setAttribute("aria-busy","true");
    if (!skeleton.hidden) {
      skeleton.innerHTML=layout(kind);
    } else if (delay > 0) {
      timer=setTimeout(()=>render(token),delay);
    } else render(token);
    if (navigation) watchdog=setTimeout(()=>finish(token),20000);
    return token;
  }
  function finish(token) {
    if (!token || token !== current) return;
    clearTimeout(timer);
    clearTimeout(watchdog);
    current=null;
    skeleton.hidden=true;
    delete content.dataset.skeletonBusy;
    content.removeAttribute("aria-busy");
    live.textContent="";
  }
  function navigationTo(url, isSubmit = false) {
    const target = new URL(url,location.href);
    return target.origin === location.origin &&
      (target.pathname === "/workspace" || target.pathname === "/school-admin" || target.pathname.startsWith("/school-admin/") || target.pathname === "/offline-tools.html" || target.pathname === "/portal-login") &&
      (isSubmit || !(target.pathname === location.pathname && target.search === location.search && (target.hash || location.hash || target.href === location.href)));
  }
  document.addEventListener("click", event => {
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const anchor = event.target.closest("a[href]");
    if (!anchor || anchor.download || (anchor.target && anchor.target !== "_self")) return;
    if (navigationTo(anchor.href)) begin(category(anchor.href), 100, true);
  });
  document.addEventListener("submit", event => {
    if (event.defaultPrevented || !event.target.matches("form") || event.target.target === "_blank") return;
    const url=event.target.action || location.href;
    if (navigationTo(url, true)) begin(category(url),100,true);
  });
  window.addEventListener("pageshow", event => { if (event.persisted && current) finish(current); });
  window.addEventListener("hashchange", () => {
    if (current && !current.navigation) {
      current.kind=category();
      if(!skeleton.hidden)skeleton.innerHTML=layout(current.kind);
    }
  });
  window.eduosLoading={begin,finish,category};
})();
