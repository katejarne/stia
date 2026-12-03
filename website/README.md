# STIA dataset terms

The website displays the terms in `terms.json`, sourced from
`standardized_terms.xlsx`. Each term has a stable, unique code of at most five
letters or digits, and its URL is `https://nikolaholodkov.github.io/stia/CODE/`.
Keep existing codes unchanged so published links continue to work.

The spreadsheet is not read automatically. When adding or updating terms,
update `terms.json` with the ID, title, description, code, and URL. Codes are
case-insensitively unique; Windows reserved device names are not allowed.
Then run `node generate-term-pages.js` in this folder and publish the generated
code folders along with the other website files. Pages for removed codes must
be removed separately.

The GitHub Pages site is deployed from the repository's `main` branch and
`docs` folder. To preview locally, run `python -m http.server 8000` in this
folder and open `http://localhost:8000`. Opening the HTML file directly may
prevent the data file from loading.
