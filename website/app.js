"use strict";

function validateTerms(terms) {
  if (!Array.isArray(terms)) throw new Error("The data must be a list of terms.");
  const codes = new Set();
  for (const [index, term] of terms.entries()) {
    if (!term || typeof term !== "object" || Array.isArray(term) ||
        !["code", "id", "title", "description"].every(field => typeof term[field] === "string" && term[field].trim()) ||
        !/^[A-Za-z0-9]{1,5}$/.test(term.code) ||
        /^(con|prn|aux|nul|com[1-9]|lpt[1-9])$/i.test(term.code) ||
        (term.url != null && typeof term.url !== "string")) {
      throw new Error(`Invalid term at row ${index + 1}.`);
    }
    const key = term.code.toLowerCase();
    if (codes.has(key)) throw new Error(`Duplicate code at row ${index + 1}.`);
    codes.add(key);
    if (term.url && term.url.trim()) {
      const url = new URL(term.url);
      if (url.protocol !== "http:" && url.protocol !== "https:") {
        throw new Error(`Invalid URL at row ${index + 1}: use http or https.`);
      }
    }
  }
}

function referenceLink(url) {
  const link = document.createElement("a");
  link.href = url;
  link.textContent = url;
  return link;
}

function showTable(terms) {
  const rows = document.createDocumentFragment();
  for (const term of terms) {
    const row = document.createElement("tr");
    const id = document.createElement("td");
    id.textContent = term.id;
    const title = document.createElement("td");
    const titleLink = document.createElement("a");
    titleLink.href = `${encodeURIComponent(term.code)}/`;
    titleLink.textContent = term.title;
    title.append(titleLink);
    const description = document.createElement("td");
    description.className = "description";
    description.textContent = term.description;
    const url = document.createElement("td");
    if (term.url && term.url.trim()) url.append(referenceLink(term.url));
    row.append(id, title, description, url);
    rows.append(row);
  }
  document.getElementById("terms").replaceChildren(rows);
  return terms.length ? "" : "No terms have been added yet.";
}

function showTerm(terms) {
  const parts = window.location.pathname.split("/").filter(Boolean);
  const code = decodeURIComponent(parts[parts.length - 1]);
  const term = terms.find(item => item.code === code);
  if (!term) throw new Error("Term not found.");
  document.title = `${term.title} - STIA dataset terms`;
  document.getElementById("term-title").textContent = term.title;
  document.getElementById("term-id").textContent = term.id;
  document.getElementById("term-description").textContent = term.description;
  if (term.url && term.url.trim()) {
    document.getElementById("term-url").append(referenceLink(term.url));
  }
  document.getElementById("term-details").hidden = false;
  return "";
}

async function loadTerms() {
  const status = document.getElementById("status");
  const isTermPage = document.body.hasAttribute("data-term-page");
  try {
    const response = await fetch(isTermPage ? "../terms.json" : "terms.json");
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const terms = await response.json();
    validateTerms(terms);
    status.textContent = isTermPage ? showTerm(terms) : showTable(terms);
  } catch (error) {
    status.classList.add("error");
    status.textContent = `Could not load the terms: ${error.message}`;
  }
}

loadTerms();
