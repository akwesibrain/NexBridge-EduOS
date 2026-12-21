const jarvisExamples = [
  ["Attendance", "Review this morning’s register", "The sample register shows 26 of 28 present. Two learner absences are awaiting confirmation."],
  ["Fees", "Check unpaid fees", "Two learner accounts have a balance due. Follow up on GHS 810 in outstanding fees."],
  ["Lesson plans", "Plan a lesson on perimeter", "Trace the outline of a classroom object, add the side lengths together, then ask learners to compare two shapes with the same perimeter."],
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
          <b>Explore an example</b>
          <p>Pick a school task to preview how Jarvis responds.</p>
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
