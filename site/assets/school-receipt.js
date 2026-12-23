(() => {
  const printer = document.querySelector("[data-receipt-printer]");
  if (!printer) return;
  const paper = printer.querySelector(".receipt-paper");
  const replay = printer.querySelector("[data-receipt-replay]");
  const copy = printer.querySelector("[data-receipt-copy]");
  const feedback = printer.querySelector(".receipt-feedback");
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  let timer;
  function finish() {
    window.clearTimeout(timer);
    printer.classList.remove("is-printing");
    replay.disabled = false;
  }
  function play() {
    finish();
    if (reducedMotion.matches) return;
    // Force a fresh animation timeline without changing receipt data or issuing a payment.
    void paper.offsetWidth;
    printer.classList.add("is-printing");
    replay.disabled = true;
    timer = window.setTimeout(finish, 2600);
  }
  paper.addEventListener("animationend", (event) => {
    if (event.animationName === "receipt-feed") finish();
  });
  replay.addEventListener("click", play);
  if (reducedMotion.addEventListener) reducedMotion.addEventListener("change", finish);
  copy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(copy.dataset.receiptCopy);
      feedback.textContent = "Receipt number copied.";
    } catch {
      feedback.textContent = "Receipt number: " + copy.dataset.receiptCopy;
    }
  });
  play();
})();