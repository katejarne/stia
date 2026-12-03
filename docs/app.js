"use strict";

async function loadTerms() {
  const status = document.getElementById("status");
  try {
    const response = await fetch("terms.json");
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const terms = await response.json();
    if (!Array.isArray(terms)) throw new Error("The data must be a list of terms.");

    const rows = document.createDocumentFragment();
    for (const [index, term] of terms.entries()) {
      if (!term || typeof term !== "object" || Array.isArray(term) ||
          !["id", "title", "description"].every(field => typeof term[field] === "string" && term[field].trim()) ||
          (term.url != null && typeof term.url !== "string")) {
        throw new Error(`Invalid term at row ${index + 1}.`);
      }
      const row = document.createElement("tr");
      for (const field of ["id", "title", "description"]) {
        const cell = document.createElement("td");
        cell.textContent = term[field];
        if (field === "description") cell.className = "description";
        row.append(cell);
      }
      const urlCell = document.createElement("td");
      if (term.url && term.url.trim()) {
        const url = new URL(term.url);
        if (url.protocol !== "http:" && url.protocol !== "https:") {
          throw new Error(`Invalid URL at row ${index + 1}: use http or https.`);
        }
        const link = document.createElement("a");
        link.href = url.href;
        link.textContent = term.url;
        urlCell.append(link);
      }
      row.append(urlCell);
      rows.append(row);
    }
    document.getElementById("terms").replaceChildren(rows);
    status.textContent = terms.length ? "" : "No terms have been added yet.";
  } catch (error) {
    status.classList.add("error");
    status.textContent = `Could not load the terms: ${error.message}`;
  }
}

loadTerms();
