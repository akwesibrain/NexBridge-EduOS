for (const button of document.querySelectorAll("[data-print]")) {
  button.addEventListener("click", () => window.print());
}
for (const logout of document.querySelectorAll('form[action="/portal/logout"]')) {
  logout.addEventListener("submit", () => sessionStorage.removeItem("nexbridge-offline-teacher"));
}

const rosterFile = document.getElementById("bulk-csv-file");
if (rosterFile) {
  const roster = rosterFile.form.elements.roster;
  const submit = rosterFile.form.querySelector('[type="submit"]');
  const feedback = document.getElementById("bulk-csv-error");
  let fileRead = 0;
  let reading = false;
  roster.addEventListener("input", () => {
    feedback.hidden = true;
    if (!reading) submit.disabled = false;
  });
  rosterFile.addEventListener("change", async () => {
    const current = ++fileRead;
    const file = rosterFile.files[0];
    reading = submit.disabled = Boolean(file);
    feedback.hidden = true;
    if (!file) return;
    try {
      if (file.size > 192000) throw new Error("Choose a smaller CSV file.");
      const contents = await file.text();
      if (contents.length > roster.maxLength) throw new Error("Choose a CSV with fewer characters.");
      if (current === fileRead) roster.value = contents;
    } catch (error) {
      if (current !== fileRead) return;
      feedback.textContent = error.message;
      feedback.hidden = false;
      rosterFile.value = "";
    } finally {
      if (current === fileRead) {
        reading = false;
        submit.disabled = !feedback.hidden;
      }
    }
  });
}
