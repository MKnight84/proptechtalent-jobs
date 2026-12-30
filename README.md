# proptechtalent.org job board

A static job board for the proptechtalent.org roster. `index.html`, `style.css` and `app.js` load `data/jobs.json` and filter it in the browser by keyword, workplace, location, job function, seniority, company and property type.

## Data

`data/sources.json` is the owned source of truth for each company's name, domain, logo, profile source URLs and ATS feeds. Company about text, size, founded year and logos come from the company website or ATS board, never from a third-party job-board scrape.

- `scripts/scrape.py` reads `data/sources.json`, calls each company's public ATS feed (Greenhouse, Ashby, Lever, Workday, Eightfold, Rippling, Gem, Workable, Breezy, BambooHR, Teamtailor, Personio, Freshteam, Comeet) and writes `data/jobs.json`. Full posting details (description, pay, department, offices) are written to `data/jobs/<company>__<id>.json` and loaded when a job drawer opens. Python 3 standard library only. `python3 scripts/scrape.py <slug>...` runs a subset without touching `jobs.json`.
- `scripts/refresh_companies.py` reads each company website (and Greenhouse board text when the site has no description) and updates logos plus `data/companies.json`.
- `scripts/build_site.py` writes static job pages, company pages, `data/search.json`, `sitemap.xml` and `robots.txt`.
- `scripts/counts.py` writes `data/counts.csv` from the latest scrape.
- `scripts/send_alerts.py` can assemble alert digests, but it refuses to send unless `ALERTS_SEND=1`. The alerts workflow schedule stays commented out.

Companies whose jobs live only on LinkedIn, iCIMS, Paylocity, ADP or a custom careers page without structured data are listed as `other` in `sources.json` and are not scraped.

## Daily refresh

`.github/workflows/scrape.yml` runs the scraper and commits `data/jobs.json` only when it changed. It runs on demand from the Actions tab. To run it daily, uncomment the `schedule` block.

## Deploy

GitHub Pages, deployed from the root of the default branch (Settings → Pages → Deploy from a branch → `main` / root). No build step.

At go-live, proptechtalent.org stays registered at Squarespace. Add the domain under Settings → Pages → Custom domain, which commits a `CNAME` file, then in Squarespace DNS point `www` at `<user>.github.io` with a CNAME and the apex at GitHub's Pages A records (185.199.108.153, .109.153, .110.153, .111.153).
