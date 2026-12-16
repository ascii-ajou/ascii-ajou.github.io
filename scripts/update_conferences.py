#!/usr/bin/env python3
"""Refresh the conference deadline table on conferences.html.

Deadlines, dates and venues come from the community-maintained ccfddl dataset
(https://github.com/ccfddl/ccf-deadlines). Edit CONFS below to add or drop a venue;
put a corrected/extra edition in OVERRIDES when ccfddl is missing or wrong.

The table lives between <!-- CONF:START --> and <!-- CONF:END --> in conferences.html.
If a venue can't be fetched, its last data in scripts/conferences-cache.json is reused.
Countdowns (D-n) and the KST column are computed in the browser by assets/js/main.js.

Run from anywhere:  python3 scripts/update_conferences.py
scripts/daily_stats.sh runs this once a day from cron and pushes when the table changes.
"""
import datetime as dt
import html
import json
import os
import re
import urllib.request

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "conferences.html")
CACHE = os.path.join(ROOT, "scripts", "conferences-cache.json")
START, END = "<!-- CONF:START -->", "<!-- CONF:END -->"
BASE = "https://raw.githubusercontent.com/ccfddl/ccf-deadlines/main/conference/"

# (display name, ccfddl path, area)
CONFS = [
    ("ASPLOS", "DS/asplos", "Architecture"),
    ("ISCA", "DS/isca", "Architecture"),
    ("MICRO", "DS/micro", "Architecture"),
    ("HPCA", "DS/hpca", "Architecture"),
    ("SOSP", "SE/sosp", "Systems"),
    ("OSDI", "SE/osdi", "Systems"),
    ("MLSys", "MX/mlsys", "Systems"),
    ("NeurIPS", "AI/nips", "AI/ML"),
    ("ICLR", "AI/iclr", "AI/ML"),
    ("RSS", "AI/rss", "Robotics"),
    ("ICRA", "AI/icra", "Robotics"),
    ("IROS", "AI/iros", "Robotics"),
    ("CoRL", "AI/corl", "Robotics"),
    ("DAC", "DS/dac", "EDA"),
    ("DATE", "DS/date", "EDA"),
]

# Manual editions keyed by display name, same shape as a ccfddl "confs" entry.
# They replace a ccfddl edition of the same year, or are added if it's missing.
OVERRIDES = {}


def tz_offset(tz):
    tz = (tz or "").strip()
    if tz.upper() == "AOE":
        return dt.timedelta(hours=-12)
    m = re.fullmatch(r"(?:UTC|GMT)\s*([+-]\d{1,2})?(?::?(\d\d))?", tz, re.I)
    if not m:
        return None
    h = int(m.group(1) or 0)
    mins = int(m.group(2) or 0)
    return dt.timedelta(hours=h, minutes=mins if h >= 0 else -mins)


def to_utc(s, tz):
    """'2026-11-16 23:59:59' in tz -> aware UTC datetime, or None if TBD/unparseable."""
    off = tz_offset(tz)
    try:
        local = dt.datetime.strptime(str(s).strip(), "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
    if off is None:
        return None
    return (local - off).replace(tzinfo=dt.timezone.utc)


def fetch(path):
    req = urllib.request.Request(BASE + path + ".yml", headers={"User-Agent": "lab-homepage-deadlines"})
    data = yaml.safe_load(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))
    return data[0] if isinstance(data, list) else data


def load_all():
    cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    for name, path, _ in CONFS:
        try:
            cache[name] = fetch(path)
        except Exception as e:  # keep yesterday's data
            print(f"{name}: fetch failed ({e}); using cache" if name in cache else f"{name}: fetch failed ({e})")
    with open(CACHE, "w") as f:
        json.dump(cache, f, indent=1, ensure_ascii=False, sort_keys=True, default=str)
        f.write("\n")
    return cache


def editions(name, info):
    eds = {int(c["year"]): c for c in info.get("confs", []) if c.get("year")}
    for c in OVERRIDES.get(name, []):
        eds[int(c["year"])] = c
    return [eds[y] for y in sorted(eds)]


def rows(cache, now):
    out = []
    for name, _, area in CONFS:
        info = cache.get(name)
        if not info:
            continue
        eds = editions(name, info)
        if not eds:
            continue
        latest = eds[-1]
        tz = latest.get("timezone", "")
        deadlines = []
        for t in latest.get("timeline", []) or []:
            d = to_utc(t.get("deadline"), tz)
            a = to_utc(t.get("abstract_deadline"), tz) if t.get("abstract_deadline") else None
            deadlines.append({"deadline": d, "abstract": a, "raw": t.get("deadline"),
                              "raw_abs": t.get("abstract_deadline"), "comment": t.get("comment", "")})
        upcoming = [x for x in deadlines if x["deadline"] and x["deadline"] > now]
        nxt = min((x["deadline"] for x in upcoming), default=None)
        expected = last = None
        if nxt is None:
            # Call not out yet: estimate from the latest known deadline + 1 year
            for ed in reversed(eds):
                ts = [to_utc(t.get("deadline"), ed.get("timezone", "")) for t in ed.get("timeline", []) or []]
                ts = [t for t in ts if t]
                if ts:
                    last = max(ts)
                    break
            if last:
                expected = last.replace(year=last.year + 1)
                while expected < now:
                    expected = expected.replace(year=expected.year + 1)
        out.append({
            "name": name, "full": info.get("description", ""), "area": area,
            "year": latest.get("year"), "link": latest.get("link", ""), "tz": tz,
            "date": latest.get("date", ""), "place": latest.get("place", ""),
            "deadlines": upcoming or deadlines[-1:], "next": nxt, "expected": expected, "last": last,
        })
    big = dt.datetime.max.replace(tzinfo=dt.timezone.utc)
    out.sort(key=lambda r: (r["next"] is None, r["next"] or r["expected"] or big, r["name"]))
    return out


def iso(d):
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def fmt_local(raw):
    try:
        d = dt.datetime.strptime(str(raw).strip(), "%Y-%m-%d %H:%M:%S")
        return d.strftime("%b %-d, %Y %H:%M")
    except ValueError:
        return html.escape(str(raw))


def render(rs, today):
    e = html.escape
    L = [START, f'<p class="conf-updated">Last updated {today.isoformat()} &middot; times in each venue\'s time zone, with KST in grey</p>',
         '<div class="conf-table-wrap"><table class="conf-table">',
         '<thead><tr><th>Conference</th><th>Submission deadline</th><th></th><th>Conference date</th><th>Venue</th></tr></thead>',
         '<tbody>']
    for r in rs:
        title = f'{e(r["name"])} {e(str(r["year"]))}'
        name = f'<a href="{e(r["link"])}" target="_blank" rel="noopener">{title}</a>' if r["link"] else title
        conf = (f'<td class="conf-name"><span class="conf-area">{e(r["area"])}</span>{name}'
                f'<span class="conf-full">{e(r["full"])}</span></td>')
        if r["next"]:
            dl = []
            for x in r["deadlines"]:
                line = ""
                c = x["comment"]
                if c:
                    short = c if len(c) <= 48 else c[:46].rsplit(" ", 1)[0] + "…"
                    line += f'<span class="conf-track" title="{e(c)}">{e(short)}</span>'
                if x["abstract"] and x["abstract"] > dt.datetime.now(dt.timezone.utc):
                    line += (f'<span class="conf-abs">Abstract: {fmt_local(x["raw_abs"])}'
                             f' <span class="kst" data-utc="{iso(x["abstract"])}"></span></span>')
                line += (f'<span class="conf-dl" data-utc="{iso(x["deadline"])}">{fmt_local(x["raw"])}'
                         f' <span class="conf-tz">{e(r["tz"])}</span>'
                         f' <span class="kst" data-utc="{iso(x["deadline"])}"></span></span>')
                dl.append(f'<div class="conf-dl-item">{line}</div>')
            dlcell = f'<td class="conf-dls">{"".join(dl)}</td>'
            dday = f'<td class="conf-dday" data-utc="{iso(r["next"])}"></td>'
        else:
            info = []
            if r["last"]:
                info.append(f'last deadline {r["last"].strftime("%b %-d, %Y")}')
            if r["expected"]:
                info.append(f'next expected ~{r["expected"].strftime("%b %Y")}')
            dlcell = (f'<td class="conf-dls conf-tba">Next call not out yet'
                      f'<span class="conf-exp">{" &middot; ".join(info)}</span></td>')
            dday = '<td class="conf-dday tba">TBA</td>'
        L.append(f'<tr data-area="{e(r["area"])}">{conf}{dlcell}{dday}'
                 f'<td class="conf-date">{e(r["date"])}</td><td class="conf-place">{e(r["place"])}</td></tr>')
    L += ['</tbody></table></div>',
          '<p class="conf-source">Data: <a href="https://github.com/ccfddl/ccf-deadlines" target="_blank" rel="noopener">ccfddl/ccf-deadlines</a>, refreshed daily. Always confirm on the official call for papers.</p>',
          END]
    return "\n".join(L)


def main():
    now = dt.datetime.now(dt.timezone.utc)
    rs = rows(load_all(), now)
    page = open(PAGE, encoding="utf-8").read()
    block = render(rs, dt.date.today())
    old = page[page.index(START):page.index(END) + len(END)]
    # Ignore the date line when deciding whether anything changed
    strip = lambda s: re.sub(r'<p class="conf-updated">.*?</p>', "", s)
    if strip(old) == strip(block):
        print("conferences: no change")
        return
    with open(PAGE, "w", encoding="utf-8") as f:
        f.write(page.replace(old, block))
    print(f"conferences: updated ({len(rs)} venues)")


if __name__ == "__main__":
    main()
