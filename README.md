# Life with Hunter

Travel blog for @whatever.sassy. Static site built by `build.py` (plain Python, no packages), with a writing desk at `/admin` (Decap CMS).

- Write posts: go to `https://<your-site>/admin`, sign in with GitHub, click **New Story** or **New Field note**, hit **Publish**. Netlify rebuilds the site in about a minute.
- Edit ticker, stats, routes, Instagram grid and About page: `/admin` → **Site settings**.
- Local preview: `python3 build.py && python3 -m http.server 8787 --directory dist`

Content lives in `content/` (Markdown + `site.json`); design lives in `static/css/styles.css`.
