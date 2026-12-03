# OASIS dataset terms

The website shows the terms in `terms.json`. The table is empty until terms are added.

When your Excel file is ready, put it in the project folder (the folder containing `OASIS.csv`) and tell your assistant its name. The assistant can then convert the spreadsheet into `docs/terms.json`. The spreadsheet itself is not automatically read by the website.

To publish the website, upload the `docs` folder to a GitHub repository. In **Settings → Pages**, choose **Deploy from a branch** and select the branch and `/docs` folder.

To preview it locally, run `python -m http.server 8000` inside `docs`, then open `http://localhost:8000`. Opening the HTML file directly may prevent the data file from loading.
