const jarvisExamples = [
  ["Attendance", "Check today’s register", "In this sample class, 28 of 30 learners are present. Two absences are awaiting confirmation."],
  ["Fees", "Review outstanding balances", "Three accounts have a balance due. The example includes GHS 450 to follow up this week."],
  ["Lesson plans", "Draft a fractions lesson", "Start with paper halves and quarters, practise matching equivalent fractions, then close with a short exit question."],
];

class JarvisPreview extends HTMLElement {
  connectedCallback() {
    if (this.shadowRoot) return;

    const view = this.attachShadow({ mode: "open" });
    view.innerHTML = `
      <link rel="stylesheet" href="/assets/jarvis-preview.css">
      <section class="console" aria-label="Interactive Jarvis demo">
        <div class="visual" aria-hidden="true">
          <span class="ring outer"></span>
          <span class="ring middle"></span>
          <span class="ring inner"></span>
          <span class="core"></span>
        </div>
        <strong>Jarvis</strong>
        <div class="examples" role="group" aria-label="Example tasks"></div>
        <div class="response" aria-live="polite">
          <b>Try an example</b>
          <p>Choose a task to see a sample response.</p>
        </div>
      </section>`;

    const consolePanel = view.querySelector(".console");
    const examples = view.querySelector(".examples");
    const heading = view.querySelector(".response b");
    const response = view.querySelector(".response p");
    jarvisExamples.forEach(([label, title, detail]) => {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = label;
      button.setAttribute("aria-pressed", "false");
      button.addEventListener("click", () => {
        for (const example of examples.children) {
          example.setAttribute("aria-pressed", String(example === button));
        }
        heading.textContent = title;
        response.textContent = detail;
        consolePanel.classList.remove("responding");
        requestAnimationFrame(() => requestAnimationFrame(() => consolePanel.classList.add("responding")));
      });
      examples.append(button);
    });
  }
}

customElements.define("jarvis-preview", JarvisPreview);
