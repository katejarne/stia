"use strict";

const fs = require("node:fs");
const path = require("node:path");

const site = __dirname;
try {
  const terms = JSON.parse(fs.readFileSync(path.join(site, "terms.json"), "utf8"));
  if (!Array.isArray(terms)) throw new Error("terms.json must contain a list.");
  const template = fs.readFileSync(path.join(site, "term-template.html"), "utf8");
  const seen = new Set();
  const destinations = terms.map((term, index) => {
    const code = term && term.code;
    if (typeof code !== "string" || !/^[A-Za-z0-9]{1,5}$/.test(code) ||
        /^(con|prn|aux|nul|com[1-9]|lpt[1-9])$/i.test(code)) {
      throw new Error(`Invalid code for term ${index + 1}.`);
    }
    const key = code.toLowerCase();
    if (seen.has(key)) throw new Error(`Duplicate code: ${code}.`);
    seen.add(key);
    const directory = path.join(site, code);
    const page = path.join(directory, "index.html");
    if (fs.existsSync(directory) && !fs.lstatSync(directory).isDirectory()) {
      throw new Error(`Cannot create a term page: ${directory} already exists and is not a directory.`);
    }
    if (fs.existsSync(page) && (!fs.lstatSync(page).isFile() || fs.readFileSync(page, "utf8") !== template)) {
      throw new Error(`Refusing to overwrite ${page}.`);
    }
    return { directory, page };
  });
  for (const { directory, page } of destinations) {
    fs.mkdirSync(directory, { recursive: true });
    fs.writeFileSync(page, template, "utf8");
  }
  console.log(`Generated ${destinations.length} term pages.`);
} catch (error) {
  console.error(`Could not generate term pages: ${error.message}`);
  process.exitCode = 1;
}
