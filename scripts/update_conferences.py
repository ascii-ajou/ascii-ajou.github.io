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
import zoneinfo

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "conferences.html")
CACHE = os.path.join(ROOT, "scripts", "conferences-cache.json")
KEYWORDS = os.path.join(ROOT, "scripts", "keywords-section.html")  # written by update_keywords.py
START, END = "<!-- CONF:START -->", "<!-- CONF:END -->"
BASE = "https://raw.githubusercontent.com/ccfddl/ccf-deadlines/main/conference/"

# (display name, ccfddl path, area). Path None = not in ccfddl, editions come
# from OVERRIDES only.
CONFS = [
    ("ASPLOS", "DS/asplos", "Arch"),
    ("ISCA", "DS/isca", "Arch"),
    ("MICRO", "DS/micro", "Arch"),
    ("HPCA", "DS/hpca", "Arch"),
    ("PACT", "DS/pact", "Arch"),
    ("ICCD", "DS/iccd", "Arch"),
    ("SC", "DS/sc", "Arch"),
    ("PPoPP", "DS/ppopp", "Arch"),
    ("IPDPS", "DS/ipdps", "Arch"),
    ("IISWC", "DS/iiswc", "Arch"),
    ("ISPASS", "SE/ispass", "Arch"),
    ("SOSP", "SE/sosp", "Sys/RT"),
    ("OSDI", "SE/osdi", "Sys/RT"),
    ("ATC", "DS/atc", "Sys/RT"),
    ("MLSys", "MX/mlsys", "Sys/RT"),
    ("EuroSys", "DS/eurosys", "Sys/RT"),
    ("MobiSys", "NW/mobisys", "Sys/RT"),
    ("RTSS", "MX/rtss", "Sys/RT"),
    ("RTAS", "DS/rtas", "Sys/RT"),
    ("EMSOFT", "MX/emsoft", "Sys/RT"),
    ("CODES+ISSS", "DS/codesisss", "Sys/RT"),
    ("NSDI", "NW/nsdi", "Sys/RT"),
    ("NeurIPS", "AI/nips", "AI/ML"),
    ("ICLR", "AI/iclr", "AI/ML"),
    ("ICML", "AI/icml", "AI/ML"),
    ("AAAI", "AI/aaai", "AI/ML"),
    ("IJCAI", "AI/ijcai", "AI/ML"),
    ("CVPR", "AI/cvpr", "AI/ML"),
    ("ICCV", "AI/iccv", "AI/ML"),
    ("ECCV", "AI/eccv", "AI/ML"),
    ("RSS", "AI/rss", "Robotics"),
    ("ICRA", "AI/icra", "Robotics"),
    ("IROS", "AI/iros", "Robotics"),
    ("CoRL", "AI/corl", "Robotics"),
    ("DAC", "DS/dac", "EDA"),
    ("ICCAD", "DS/iccad", "EDA"),
    ("DATE", "DS/date", "EDA"),
    ("ISLPED", None, "EDA"),
    ("SIGMOD", "DB/sigmod", "DB"),
    ("VLDB", "DB/vldb", "DB"),
]

# Korean ratings (not in ccfddl; update by hand when a new list comes out).
# BK21: 4단계 BK21 Computer Science 분야 우수 국제학술대회 목록, 인정 IF for regular papers (None = not listed).
# KIISE: 한국정보과학회 2026 우수학술대회 목록, SS (최고) > S > A > B.
RATINGS = {
    "ASPLOS": (4, "SS"), "ISCA": (4, "SS"), "MICRO": (4, "SS"), "HPCA": (4, "SS"),
    "PPoPP": (3, "SS"), "IPDPS": (2, "A"),
    "SC": (3, "SS"), "PACT": (3, "S"), "ICCD": (1, "B"), "IISWC": (1, "B"), "ISPASS": (1, "B"),
    "SOSP": (4, "SS"), "OSDI": (4, "SS"), "RTSS": (4, "SS"), "EuroSys": (2, "S"), "ATC": (3, "S"),
    "RTAS": (2, "S"), "MobiSys": (3, "S"), "MLSys": (None, "A"), "EMSOFT": (2, "A"),
    "CODES+ISSS": (2, "A"), "NSDI": (4, "SS"), "SIGMOD": (4, "SS"), "VLDB": (4, "SS"), "IJCAI": (4, "A"),
    "NeurIPS": (4, "SS"), "ICLR": (None, "SS"), "ICML": (4, "SS"), "AAAI": (4, "SS"), "CVPR": (4, "SS"),
    "ICCV": (4, "SS"), "ECCV": (2, "SS"),
    "RSS": (2, "A"), "ICRA": (1, "A"), "IROS": (None, "A"), "CoRL": (None, "A"),
    "DAC": (3, "S"), "ICCAD": (3, "A"), "DATE": (2, "A"), "ISLPED": (1, "B"),
}
AREA_KO = {"Arch": "Arch", "Sys/RT": "Sys/RT", "AI/ML": "AI/ML", "Robotics": "로보틱스", "EDA": "EDA", "DB": "DB"}
MON_KO = lambda d: f"{d.year}년 {d.month}월"


KIISE_URL = "https://www.kiise.or.kr/academy/main/getContent.fa?content_no=86&amp;MENU_ID=130400"


def L2(en, ko):
    """English/Korean pair; the page shows one of them (see the language toggle in main.js)."""
    return f'<span class="en">{en}</span><span class="ko">{ko}</span>'

# Paper list of each venue's most recent edition: (year, [pages]). Update by hand after a new edition; link only pages
# that were opened and do show the papers. Shown as a button in the calendar panel. No entry: no such page could be confirmed (IROS, DATE on 2026-12-28).
PAPERS = {
    "ASPLOS": (2026, ["https://www.asplos-conference.org/asplos2026/program/"]),
    "ISCA": (2026, ["https://iscaconf.org/isca2026/program/"]),
    "MICRO": (2026, ["https://microarch.org/micro59/program/"]),
    "HPCA": (2026, ["https://2026.hpca-conf.org/program/program-hpca-2026/"]),
    "PACT": (2026, ["https://pact2026.github.io/program/"]),
    "ICCD": (2026, ["https://www.iccd-conf.com/2026/fullprogram.html"]),
    "SC": (2026, ["https://sc26.conference-program.com/"]),  # titles open under each "Paper" session
    "PPoPP": (2026, ["https://ppopp26.sigplan.org/track/PPoPP-2026-papers"]),
    "IPDPS": (2026, ["https://ssl.linklings.net/conferences/ipdps/ipdps2026_program/views/at_a_glance.html"]),
    "IISWC": (2026, ["https://iiswc.org/iiswc2026/program.html"]),
    "ISPASS": (2026, ["https://ispass.org/ispass2026/program.php"]),
    "SOSP": (2026, ["https://sigops.org/s/conferences/sosp/2026/accepted.html"]),
    "OSDI": (2026, ["https://www.usenix.org/conference/osdi26/technical-sessions"]),
    "ATC": (2026, ["https://atc.sigops.org/2026/accepted.html"]),
    "MLSys": (2026, ["https://mlsys.org/2026/papers"]),
    "EuroSys": (2026, ["https://2026.eurosys.org/papers.html"]),
    "MobiSys": (2026, ["https://www.sigmobile.org/mobisys/2026/program/"]),
    "RTSS": (2026, ["https://2026.rtss.org/program/program/"]),
    "RTAS": (2026, ["https://2026.rtas.org/program/"]),
    "EMSOFT": (2026, ["https://esweek.org/wp-content/uploads/2026/10/ESWEEK_2026_program_11.pdf"]),
    "CODES+ISSS": (2026, ["https://esweek.org/wp-content/uploads/2026/10/ESWEEK_2026_program_11.pdf"]),
    "NSDI": (2026, ["https://www.usenix.org/conference/nsdi26/technical-sessions"]),
    "SIGMOD": (2026, ["https://2026.sigmod.org/sigmod_papers.shtml"]),
    "VLDB": (2026, ["https://www.vldb.org/pvldb/volumes/19/"]),
    "IJCAI": (2026, ["https://www.ijcai.org/proceedings/2026/"]),
    "NeurIPS": (2026, ["https://neurips.cc/virtual/2026/papers.html"]),
    "ICLR": (2026, ["https://iclr.cc/virtual/2026/papers.html"]),
    "ICML": (2026, ["https://icml.cc/virtual/2026/papers.html"]),
    "AAAI": (2026, ["https://papers.cool/venue/AAAI.2026"]),  # third-party list; the proceedings site blocks checks
    "CVPR": (2026, ["https://cvpr.thecvf.com/virtual/2026/papers.html"]),
    "ICCV": (2025, ["https://iccv.thecvf.com/virtual/2025/papers.html"]),
    "ECCV": (2026, ["https://eccv.ecva.net/virtual/2026/papers.html"]),
    "RSS": (2026, ["https://www.roboticsproceedings.org/rss22/index.html"]),
    "ICRA": (2026, [f"https://ras.papercept.net/conferences/conferences/ICRA26/program/ICRA26_ContentListWeb_{i}.html"
                    for i in (3, 4, 5)]),  # one page per conference day
    "CoRL": (2026, ["https://2026.corl.org/program/accepted-papers"]),
    "DAC": (2026, ["https://confcats-siteplex.s3.amazonaws.com/dac/images/dac-2026_program_july-22.pdf"]),
    "ICCAD": (2026, ["https://confcats-event-sessions.s3.us-east-1.amazonaws.com/iccad26/uploads/ICCAD_2026_Program_v19.pdf"]),
    "ISLPED": (2026, ["https://www.islped.org/2026/final-program/"]),
}


# Manual editions keyed by display name, same shape as a ccfddl "confs" entry.
# They replace a ccfddl edition of the same year, or are added if it's missing.
OVERRIDES = {
    # From https://esweek.org/emsoft/ (checked 2026-12-28); drop once ccfddl lists EMSOFT 2027.
    "EMSOFT": [{
        "year": 2027, "id": "emsoft27", "link": "https://esweek.org/emsoft/", "timezone": "AoE",
        "date": "October 10-15, 2027", "place": "Long Beach, CA, USA",
        "timeline": [{"abstract_deadline": "2027-03-22 23:59:59", "deadline": "2027-03-29 23:59:59"}],
    }],
    # From https://www.islped.org/2027/ (checked 2026-12-28); update by hand every year.
    "ISLPED": [{
        "year": 2027, "id": "islped27", "link": "https://www.islped.org/2027/", "timezone": "AoE",
        "date": "July 26-28, 2027", "place": "Seoul, Korea",
        "timeline": [{"abstract_deadline": "2027-03-08 23:59:59", "deadline": "2027-03-15 23:59:59"}],
    }],
}
# Years between editions, for the estimated next call (default 1)
PERIOD = {"ICCV": 2, "ECCV": 2}
# Full names for venues ccfddl doesn't describe
FULL = {
    "ISLPED": "International Symposium on Low Power Electronics and Design",
}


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
    pacific = (tz or "").strip().upper() == "PT"  # follows daylight saving, so no fixed offset
    off = tz_offset(tz)
    try:
        local = dt.datetime.strptime(str(s).strip(), "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
    if pacific:
        return local.replace(tzinfo=zoneinfo.ZoneInfo("America/Los_Angeles")).astimezone(dt.timezone.utc)
    if off is None:
        return None
    return (local - off).replace(tzinfo=dt.timezone.utc)


MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def date_range(text, year):
    """'September 27 - October 1, 2027' -> (date(2027,9,27), date(2027,10,1)); None if unparseable."""
    text = re.sub(r"\([^)]*\)", " ", str(text or ""))
    years = [int(y) for y in re.findall(r"\b(20\d\d)\b", text)]
    text = re.sub(r"\b20\d\d\b", " ", text)
    y = years[-1] if years else int(year)
    days, mon = [], None
    for word, num in re.findall(r"([A-Za-z]+)?\.?\s*(\d{1,2})\b", text):
        if word and word[:3].lower() in MONTHS:
            mon = MONTHS[word[:3].lower()]
        if mon:
            days.append((mon, int(num)))
    if not days:
        return None
    try:
        start = dt.date(y, *days[0])
        end = dt.date(y, *days[-1])
        if end < start:  # e.g. December 30 - January 2
            end = end.replace(year=y + 1)
        lo = min(dt.date(y, *d) for d in days)
        return (min(start, lo), max(end, max(dt.date(y, *d) for d in days)))
    except ValueError:
        return None


def calendar_entry(name, area, info, eds, latest_row):
    """Events for the month calendar: deadlines and conference dates of the last two editions,
    plus an estimate (+1 year, or PERIOD) when the next call or conference isn't known yet."""
    today = dt.date.today()
    step = PERIOD.get(name, 1)
    ev = {"name": name, "area": area, "kiise": RATINGS.get(name, (None, None))[1], "link": latest_row["link"], "deadlines": [], "confs": []}
    for ed in eds[-2:]:
        tz = ed.get("timezone", "")
        for t in ed.get("timeline", []) or []:
            d = to_utc(t.get("deadline"), tz)
            if d:
                a = to_utc(t.get("abstract_deadline"), tz) if t.get("abstract_deadline") else None
                ev["deadlines"].append({"utc": iso(d), "abs": iso(a) if a else None,
                                        "label": f'{name} {ed.get("year")}' + (f' ({t["comment"][:40]})' if t.get("comment") else "")})
        r = date_range(ed.get("date"), ed.get("year"))
        if r:
            ev["confs"].append({"start": r[0].isoformat(), "end": r[1].isoformat(),
                                "label": f'{name} {ed.get("year")}', "place": ed.get("place", "")})
    if latest_row["expected"]:
        ev["expected"] = iso(latest_row["expected"])
    r = date_range(eds[-1].get("date"), eds[-1].get("year"))
    # The next edition still ahead (kept in the data; names on the page carry no year)
    ev["year"] = int(latest_row["year"]) if latest_row["next"] else int(eds[-1]["year"]) + (step if r and r[1] < today and not latest_row["next"] else 0)
    if r and r[1] < today:
        try:
            ev["confs"].append({"start": r[0].replace(year=r[0].year + step).isoformat(),
                                "end": r[1].replace(year=r[1].year + step).isoformat(),
                                "label": f'{name} {int(eds[-1]["year"]) + step} (expected)', "expected": True})
        except ValueError:
            pass
    return ev


def fetch(path):
    req = urllib.request.Request(BASE + path + ".yml", headers={"User-Agent": "lab-homepage-deadlines"})
    data = yaml.safe_load(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))
    return data[0] if isinstance(data, list) else data


def load_all():
    cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    for name in set(cache) - {c[0] for c in CONFS}:
        del cache[name]
    for name, path, _ in CONFS:
        if path is None:
            cache[name] = {"confs": []}
            continue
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
    for c in eds.values():  # notes about the venue, not about a submission round
        for t in c.get("timeline", []) or []:
            if "satellite event" in (t.get("comment") or ""):
                del t["comment"]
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
        # The edition still taking papers (VLDB lists the next one while this one is open), else the newest
        latest = next((ed for ed in eds if any(
            (to_utc(t.get("deadline"), ed.get("timezone", "")) or now) > now for t in ed.get("timeline", []) or [])), eds[-1])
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
            # Call not out yet: estimate from the latest known deadline + 1 year (or PERIOD)
            # (venues with several cycles, e.g. ASPLOS/EuroSys: the earliest cycle still ahead)
            for ed in reversed(eds):
                ts = [to_utc(t.get("deadline"), ed.get("timezone", "")) for t in ed.get("timeline", []) or []]
                ts = [t for t in ts if t]
                if ts:
                    last = max(ts)
                    break
            if last:
                shifted, step = [], PERIOD.get(name, 1)
                for t in ts:
                    t = t.replace(year=t.year + step, day=min(t.day, 28) if t.month == 2 else t.day)
                    while t < now:
                        t = t.replace(year=t.year + step)
                    shifted.append(t)
                expected = min(shifted)
        out.append({
            "name": name, "full": FULL.get(name) or info.get("description", ""), "area": area,
            "year": latest.get("year"), "link": latest.get("link", ""), "tz": tz,
            "date": latest.get("date", ""), "place": latest.get("place", ""),
            "deadlines": upcoming or deadlines[-1:], "next": nxt, "expected": expected, "last": last,
        })
        out[-1]["cal"] = calendar_entry(name, area, info, eds, out[-1])
        if name in PAPERS:
            out[-1]["cal"]["papers"] = PAPERS[name]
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
    cal = json.dumps([r["cal"] for r in rs], ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    L = [START, '<p class="conf-updated">' + L2(f'Updated {today.isoformat()}', f'갱신 {today.isoformat()}') + '</p>',
         '<div class="conf-cal" aria-label="Deadline calendar"></div>',
         f'<script type="application/json" id="conf-data">{cal}</script>',
         open(KEYWORDS, encoding="utf-8").read().rstrip(), '</div>', '</section>', '', '<section class="alt">', '<div class="container">',
         '<h2 class="section-title">' + L2('Details', '상세 정보') + '</h2>',
         '<div class="conf-table-wrap"><table class="conf-table">',
         f'<thead><tr><th>{L2("Conference", "학회")}</th><th class="conf-rate">BK21 IF</th><th class="conf-rate">KIISE</th>'
         f'<th>{L2("Submission deadline", "제출 마감")}</th><th></th><th>{L2("Conference date", "학회 일정")}</th><th>{L2("Venue", "장소")}</th></tr></thead>',
         '<tbody>']
    for r in rs:
        title = e(r["name"])
        full = f' title="{e(r["full"])}"' if r["full"] else ""
        name = f'<a href="{e(r["link"])}" target="_blank" rel="noopener"{full}>{title}</a>' if r["link"] else title
        conf = (f'<td class="conf-name"><span class="conf-area">{L2(e(r["area"]), AREA_KO.get(r["area"], e(r["area"])))}</span>{name}</td>')
        if r["next"]:
            dl = []
            for x in r["deadlines"]:
                line = ""
                c = x["comment"]
                if c:
                    short = c if len(c) <= 48 else c[:46].rsplit(" ", 1)[0] + "…"
                    line += f'<span class="conf-track" title="{e(c)}">{e(short)}</span>'
                if x["abstract"] and x["abstract"] > dt.datetime.now(dt.timezone.utc):
                    line += (f'<span class="conf-abs">{L2("Abstract", "초록")}: {fmt_local(x["raw_abs"])}</span>')
                line += (f'<span class="conf-dl" data-utc="{iso(x["deadline"])}">{fmt_local(x["raw"])}'
                         f' <span class="conf-tz">{e(r["tz"])}</span>'
                         f' <span class="kst" data-utc="{iso(x["deadline"])}"></span></span>')
                dl.append(f'<div class="conf-dl-item">{line}</div>')
            dlcell = f'<td class="conf-dls">{"".join(dl)}</td>'
            dday = f'<td class="conf-dday" data-utc="{iso(r["next"])}"></td>'
        else:
            exp = L2(f'Expected ~{r["expected"].strftime("%b %Y")}', f'{MON_KO(r["expected"])}쯤 예상') if r["expected"] else "&ndash;"
            dlcell = f'<td class="conf-dls conf-tba">{exp}</td>'
            dday = '<td class="conf-dday tba">TBA</td>'
        bk, ki = RATINGS.get(r["name"], (None, None))
        rate = (f'<td class="conf-rate" data-label="BK21 IF">{bk if bk else "&ndash;"}</td>'
                f'<td class="conf-rate kiise-{(ki or "none").lower()}" data-label="KIISE">{ki or "&ndash;"}</td>')
        L.append(f'<tr data-area="{e(r["area"])}" data-name="{e(r["name"])}">{conf}{rate}{dlcell}{dday}'
                 f'<td class="conf-date">{e(r["date"])}</td><td class="conf-place">{e(r["place"])}</td></tr>')
    L += ['</tbody></table></div>',
          '<p class="conf-source">' + L2(
              'Data: <a href="https://github.com/ccfddl/ccf-deadlines" target="_blank" rel="noopener">ccfddl</a>, BK21 FOUR, '
              f'<a href="{KIISE_URL}" target="_blank" rel="noopener">KIISE 2026</a>. Always check the official call.',
              '데이터: <a href="https://github.com/ccfddl/ccf-deadlines" target="_blank" rel="noopener">ccfddl</a>, 4단계 BK21, '
              f'<a href="{KIISE_URL}" target="_blank" rel="noopener">KIISE 2026</a>. 제출 전 공식 공고를 확인하세요.') + '</p>',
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
