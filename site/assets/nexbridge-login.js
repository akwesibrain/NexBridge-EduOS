const password = document.querySelector("#password");
const toggle = document.querySelector("#password-toggle");

toggle.addEventListener("click", () => {
  const reveal = password.type === "password";
  password.type = reveal ? "text" : "password";
  toggle.setAttribute("aria-label", reveal ? "Hide password" : "Show password");
  toggle.classList.toggle("password-visible", reveal);
});
