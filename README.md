# ASCII Lab Homepage

ASCII Lab (Architectures, Systems, and Computing for Intelligence Innovations), Ajou University.

Plain HTML/CSS static site — no build step. Works directly on GitHub Pages.

## Structure
- `index.html` — Home (intro, recruiting, news, research interests, selected publications)
- `professor.html`, `members.html`, `research.html`, `publications.html`, `conferences.html`, `contact.html`
- `assets/css/style.css` — all styles (colors at the top, `:root`)
- `assets/img/` — logo, photos, research figures

## Local preview
```
python3 -m http.server 8000
```
Open http://localhost:8000

## Deploy (GitHub Pages)
1. Push to `ascii-ajou/ascii-ajou.github.io` → served at https://ascii-ajou.github.io/
2. Settings → Pages → Source: `main` branch, `/ (root)`.

## Type and colors
`:root` in `style.css` holds the font sizes (`--fs-page`, `--fs-section`, `--fs-title`, `--fs-body`, `--fs-small`,
`--fs-label`, `--fs-badge`), the two fonts and the palette. Same role, same step: use these variables, don't write new sizes.
Pretendard (`--sans`) is used for all text; JetBrains Mono (`--mono`) only for the home terminal and the `##`, `>` and `$` marks.

## Updating CSS/JS
Browsers cache assets for ~10 min. After changing `style.css` or `main.js`, bump the `?v=N` query in every HTML page.

## Research Impact statistics (Home)
`index.html` has a generated block between `<!-- STATS:START -->` and `<!-- STATS:END -->`.
- `scripts/update_stats.py --fetch` pulls total citations and citations-per-year from
  Google Scholar (Hongju Kal); without `--fetch` it uses the cached values. Either way it counts papers, top-tier conferences, SCIE journals and patents
  from `publications.html`, plus research-keyword counts over paper titles (edit `KEYWORDS` in the script
  to add a topic). If Scholar blocks the request, the last values in
  `scripts/scholar-cache.json` are reused.
- `scripts/daily_stats.sh` runs it daily from cron on the lab server (with `--fetch` only on the 1st of each
  month) and pushes only when values change:
  `0 6 * * * /home2/hongju/CLAUDE/HOME_PAGE/scripts/daily_stats.sh >> /home2/hongju/CLAUDE/HOME_PAGE/scripts/daily_stats.log 2>&1`
- Don't edit the block by hand; run `python3 scripts/update_stats.py` after changing publications.

## Conference deadlines (Conferences tab)
`conferences.html` has a generated table between `<!-- CONF:START -->` and `<!-- CONF:END -->`.
- `scripts/update_conferences.py` pulls deadlines, dates and venues from
  [ccfddl/ccf-deadlines](https://github.com/ccfddl/ccf-deadlines) for the venues in `CONFS`
  (add/remove a row there). Use `OVERRIDES` for an edition ccfddl lacks or gets wrong.
  Failed fetches fall back to `scripts/conferences-cache.json`.
- Rows are sorted by the nearest upcoming deadline; venues whose next call isn't out yet show the last
  deadline and an expected month. D-day countdowns, KST times and the 13-month calendar (last month → +12,
  drawn from the JSON in `#conf-data`) are computed in the browser (`main.js`).
- Names are shown without a year. The calendar has a KIISE column (from `RATINGS`). `TARGETS` lists the venues behind the "ASCII Target" button, which is on when the page opens.
- With several rounds a year (SIGMOD, VLDB) the row shows the edition that still takes papers and all its remaining rounds.
- The same daily cron (`scripts/daily_stats.sh`) runs it and pushes when the table changes.
- Don't edit the block by hand; run `python3 scripts/update_conferences.py`.

## Calendar buttons, paper lists and keyword graphs (Conferences tab)
- In the calendar, every venue with an announced deadline is a button (worked out in the browser on each visit). Pressing it
  (magnifier: filled = has a keyword graph, outlined = details only) opens a panel under the row, filled from the venue's row in the details table, plus its keyword graph if it has one.
- `PAPERS` in `update_conferences.py` holds the link to each venue's latest paper list, shown as a button in
  the calendar panel (not in the details table). Update it by hand after a new
  edition, and only with pages that were opened and do show the papers.
- The keyword section is `scripts/keywords-section.html`, written by `scripts/update_keywords.py` and inserted by
  `update_conferences.py` after the calendar. It covers one venue per area (`VENUES`): the nearest one.
  `python3 -B scripts/update_keywords.py --check` tells whether that changed; the steps to swap a venue are in the
  script's header. Nothing runs this automatically yet. Until it is done, the old venue's graph stays under its own name,
  in its own panel. Paper titles live in `../HOME_PAGE_data/titles.json`.
  Graph only: the written summaries were removed on purpose.

## English / Korean mode
The header button (EN / 한) switches language. English is always the default: first visits and page reloads show English; the Korean choice only carries over while clicking between pages in the same tab (`sessionStorage`, cleared on reload).
- Every translatable text is a pair: `<span class="en">…</span><span class="ko">…</span>`.
  CSS hides one of them depending on the `ko` class on `<html>`, which a small inline script in `<head>`
  sets before the page paints. Each page also has `<meta name="title-ko">` for the Korean tab title.
- When adding content, add both spans. Leave proper nouns, paper titles, author names and venue names in
  English in both modes (no forced translation). Korean-only items (e.g. domestic papers) get an English
  rendering in the `en` span and keep the original in the `ko` span.
- The generated blocks (`update_stats.py`, `update_conferences.py`) emit the same pairs.
