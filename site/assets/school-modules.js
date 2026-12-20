for (const button of document.querySelectorAll("[data-print]")) {
  button.addEventListener("click", () => window.print());
}
for (const logout of document.querySelectorAll('form[action="/portal/logout"],form[action="/demo/end"]')) {
  logout.addEventListener("submit", () => sessionStorage.removeItem("nexbridge-offline"));
}
