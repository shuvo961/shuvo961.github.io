# sashuvo.com

Personal website of Sabbir Alom Shuvo, served by GitHub Pages.

- `data/` holds papers, news and citation numbers. `index.html` is rebuilt from it by `scripts/build.py`.
- `.github/workflows/update.yml` refreshes papers, citations and peer reviews every night from Google Scholar, ORCID and OpenAlex, and rebuilds the page whenever `data/` changes.
- `admin/` is a private editing page (sashuvo.com/admin) for news, papers and citation numbers. It uses a fine-grained GitHub token stored only in the browser.
