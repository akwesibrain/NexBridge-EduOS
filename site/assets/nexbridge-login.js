const tabs = [...document.querySelectorAll(".sign-in-tabs [role=tab]")];
const method = document.querySelector("#sign-in-method");
const identifier = document.querySelector("#identifier");
const identifierLabel = document.querySelector("#identifier-label");
const accountHelp = document.querySelector("#account-help");
const panel = document.querySelector("#sign-in-panel");
const schoolUsername = document.querySelector("#school-username");
const username = document.querySelector("#username");
const identifiers = { account: "", school: "" };

function selectTab(index) {
  const schoolCode = index === 1;
  const label = schoolCode ? "School Code" : "Email or Phone Number";
  method.value = schoolCode ? "school" : "account";
  identifierLabel.textContent = label;
  identifier.placeholder = schoolCode ? "e.g. CEDAR-DEMO" : "name@school.edu.gh or 0244123456";
  identifier.autocomplete = schoolCode ? "off" : "username";
  identifier.setAttribute("autocapitalize", schoolCode ? "characters" : "none");
  accountHelp.hidden = schoolCode;
  if (schoolCode) identifier.removeAttribute("aria-describedby");
  else identifier.setAttribute("aria-describedby", accountHelp.id);
  schoolUsername.hidden = !schoolCode;
  username.disabled = !schoolCode;
  username.required = schoolCode;
  panel.setAttribute("aria-labelledby", tabs[index].id);
  for (const [position, tab] of tabs.entries()) {
    tab.setAttribute("aria-selected", String(position === index));
    tab.tabIndex = position === index ? 0 : -1;
  }
}

for (const [index, tab] of tabs.entries()) {
  tab.addEventListener("click", () => {
    if (tab.getAttribute("aria-selected") === "true") return;
    identifiers[method.value] = identifier.value;
    selectTab(index);
    identifier.value = identifiers[method.value];
  });
  tab.addEventListener("keydown", (event) => {
    const next = { ArrowLeft: 1 - index, ArrowRight: 1 - index, Home: 0, End: 1 }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    tabs[next].click();
    tabs[next].focus();
  });
}

const query = new URLSearchParams(location.search);
selectTab(query.get("method") === "school" ? 1 : 0);

const password = document.querySelector("#password");
const toggle = document.querySelector("#password-toggle");
toggle.addEventListener("click", () => {
  const reveal = password.type === "password";
  password.type = reveal ? "text" : "password";
  toggle.setAttribute("aria-label", reveal ? "Hide password" : "Show password");
  toggle.classList.toggle("password-visible", reveal);
});
