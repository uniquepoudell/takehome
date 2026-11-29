#!/usr/bin/env python3
"""Turn downloaded award pages into awards.json, and render one pay-rate page per award.

  python awards.py parse RAW_DIR   # writes awards.json (keeps the old entry for any award that fails)
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date
from html import escape as esc
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from awardparse import apprentice_tables, junior_pct, junior_tables, penalty_tables, rate_tables, title  # noqa: E402
from tax import KINDS, calculate  # noqa: E402

# Awards whose first table mixes streams or lacks labels; their level pages wait for clearer labels (see ROADMAP).
LEVEL_SKIP = {"schads", "nurses", "aged-care", "childcare"}

AWARDS = {
    "MA000004": ("retail", "Retail", "Shops and supermarkets: sales assistants, checkout operators, shelf stackers, store managers."),
    "MA000009": ("hospitality", "Hospitality", "Hotels, pubs, motels, casinos and resorts: bar, kitchen, housekeeping and front office staff."),
    "MA000003": ("fast-food", "Fast food", "Takeaway and fast food shops: counter staff, cooks and delivery drivers."),
    "MA000119": ("restaurant", "Restaurants and cafes", "Restaurants, cafes and catering: waiters, baristas, cooks and kitchen hands."),
    "MA000002": ("clerks", "Office and admin (clerks)", "Office workers in private businesses: receptionists, admin assistants, data entry, accounts clerks."),
    "MA000022": ("cleaning", "Cleaning", "Commercial cleaners working for cleaning contractors."),
    "MA000018": ("aged-care", "Aged care", "Residential aged care: personal care workers, cooks, cleaners, laundry and admin staff."),
    "MA000100": ("schads", "Social, community, home care and disability (SCHADS)", "Community services, disability support, home care and crisis accommodation workers."),
    "MA000120": ("childcare", "Childcare", "Early childhood educators and staff in long day care, preschools and OSHC."),
    "MA000034": ("nurses", "Nurses", "Registered nurses, enrolled nurses and nursing assistants."),
    "MA000027": ("health-professionals", "Health professionals and support", "Allied health, dental assistants, pathology collectors and health support staff."),
    "MA000016": ("security", "Security", "Security officers, crowd controllers and patrol staff."),
    "MA000028": ("horticulture", "Farm work (horticulture)", "Fruit, vegetable, flower and nursery farm work, including picking and packing."),
    "MA000010": ("manufacturing", "Manufacturing", "Factory, production, engineering and process workers."),
    "MA000020": ("construction", "Building and construction", "On-site construction labourers, tradespeople and plant operators."),
    "MA000025": ("electrical", "Electrical contracting", "Electricians, electrical apprentices and communications workers."),
    "MA000038": ("transport", "Truck driving and warehousing (road transport)", "Truck drivers, couriers and distribution centre workers."),
    "MA000084": ("storage", "Warehouse and wholesale (storage services)", "Storeworkers and wholesale employees."),
    "MA000005": ("hair-beauty", "Hair and beauty", "Hairdressers, barbers, beauty therapists and salon staff."),
    "MA000058": ("clubs", "Clubs", "Registered and licensed clubs: RSLs, sports and leagues clubs."),
}


def parse(raw_dir: Path) -> dict:
    out_path = HERE / "awards.json"
    old = {a["code"]: a for a in json.loads(out_path.read_text())["awards"]} if out_path.exists() else {}
    result, ok = [], 0
    for code, (slug, short, blurb) in AWARDS.items():
        f = raw_dir / f"{code}.html"
        entry = None
        if f.exists():
            html = f.read_text(encoding="utf-8", errors="replace")
            tables = rate_tables(html)
            if tables:
                hourly = [r["hourly"] for t in tables for r in t["rows"]]
                entry = {"code": code, "slug": slug, "short": short, "blurb": blurb,
                         "name": re.sub(r"\s*\[MA\d+\]", "", title(html)),
                         "min_hourly": min(hourly), "tables": tables, "penalties": penalty_tables(html),
                         "juniors": junior_tables(html), "apprentices": apprentice_tables(html),
                         "source": f"https://awards.fairwork.gov.au/{code}.html", "fetched": date.today().isoformat()}
                ok += 1
        if entry is None and code in old:
            entry = old[code]
        if entry:
            result.append(entry)
    out_path.write_text(json.dumps({"awards": result}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"awards: parsed {ok} of {len(AWARDS)}, wrote {len(result)}")
    return {"awards": result}


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def clean_name(n: str) -> str:
    return re.sub(r"(?<=[a-z])\d$", "", n.strip())  # drop footnote markers like "Educator1"


LEVEL_PREFIX = {"clerks": "Clerk", "restaurant": "Restaurant", "construction": "Construction",
                "health-professionals": "Health professional", "horticulture": "Horticulture"}


def level_label(a: dict, name: str) -> str:
    """Names like "Level 2" or "C10 / V5" need the award in front; "Security Officer Level 4" does not."""
    n = clean_name(name)
    if re.match(r"(level|introductory|grade|[a-z]\d)", n, re.I):
        return f"{LEVEL_PREFIX.get(a['slug'], a['short'])} {n[0].lower() + n[1:] if n.startswith('Introductory') else n}"
    return n


TODAY = date.today().isoformat()


def nice_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {d:%B %Y}"


def junior_rate(weekly: float, pct: float) -> float:
    """Fair Work works junior rates out from the adult weekly rate, then divides by 38."""
    return round(round(weekly * pct / 100, 2) / 38, 2)


def short_age(age: str) -> str:
    """"18 years of age and employed by the employer for 6 months or less" -> "18, employed 6 months or less"."""
    a = re.sub(r"^at\s+", "", age, flags=re.I)
    a = re.sub(r"\s*years?( of age)?", "", a, count=1)
    a = re.sub(r"\s*and employed by the employer for\s*", ", employed ", a)
    return a[0].upper() + a[1:]


def junior_note(info: dict) -> str:
    return f'<br><small class="muted">rises to {info["next_pct"]:g}% from {nice_date(info["next"])}</small>' if info["next"] else ""


def junior_table_html(a: dict, jt: dict, row: dict | None, label: str, today: str = "") -> str:
    """One junior table. With a classification row, show dollar rates for it; otherwise only the percentages."""
    today = today or TODAY
    trs, starts = [], None
    for jr in jt["rows"]:
        info = junior_pct(jt, jr, today)
        starts = starts or info["starts"]
        pct = info["pct"]
        cells = f"<td>{pct:g}%{junior_note(info)}</td>"
        if row:
            h = junior_rate(row["weekly"], pct)
            cells += f"<td>${h:.2f}</td><td>${h * 1.25:.2f}</td><td>${row['weekly'] * pct / 100:,.2f}</td>"
        trs.append(f"<tr><td>{esc(short_age(jr['age']))}</td>{cells}</tr>")
    heads = "<th>Age</th><th>% of adult rate</th>" + ("<th>Hourly</th><th>Casual hourly</th><th>Weekly (38 hrs)</th>" if row else "")
    cap = jt["caption"] if jt["caption"] and "junior" in jt["caption"].lower() else "Junior rates"
    base = f' <span class="muted small">({esc(jt["base"])})</span>' if jt.get("base") and not jt["per_level"] else ""
    for_ = f" for {esc(label)}" if row else ""
    return (f'<h3>{esc(cap)}{for_}{base}</h3><div class="tablewrap"><table class="result award junior"><thead><tr>{heads}</tr></thead>'
            f'<tbody>{"".join(trs)}</tbody></table></div>'
            + (f'<p class="small muted">These percentages apply from {nice_date(starts)}.</p>' if starts else ""))


def junior_section(a: dict, row: dict | None, label: str, up: str, level_page: bool = False) -> str:
    js = a.get("juniors") or []
    if not js:
        return ""
    parts = []
    for i, jt in enumerate(js):
        use_row = row if (jt["per_level"] and (i == 0 or not level_page)) else None
        if use_row and jt.get("levels"):
            m = re.search(r"level (\d+)", row["name"], re.I)
            if not m or int(m.group(1)) not in jt["levels"]:
                use_row = None
        if level_page and not use_row:
            continue
        parts.append(junior_table_html(a, jt, use_row, label))
    if not parts:
        return ""
    who = esc(label) if level_page else f"the first level in the table ({esc(label)})"
    return (f'<section id="junior"><h2>Junior pay rates (under 21)</h2>'
            f'<p>Under the {esc(a["name"])} workers under 21 can be paid a percentage of the adult rate. Dollar amounts below are for {who}; '
            f'other levels get the same percentage of their own adult rate. Some awards set different junior rules for particular jobs, so check the award.</p>'
            f'{"".join(parts)}<p class="small muted">Worked out from the adult weekly rate times the junior percentage, divided by 38, as in the award pay guides. '
            f'Casual rates add the 25% casual loading. <a href="{up}pay-rates/junior.html">Compare junior rates across awards</a>. Source: <a href="{esc(a["source"])}">{esc(a["name"])}</a>, junior rates clause (checked {esc(a["fetched"])}).</p></section>')


def apprentice_table_html(t: dict) -> str:
    """Hourly first (what people look for), then the award's percentages, weekly and any wording."""
    has_h = any(r["hourly"] for r in t["rows"])
    has_w = any(r["weekly"] for r in t["rows"])
    has_d = any(r["detail"] for r in t["rows"])
    cols = t["columns"] or (["%"] if any(r["pcts"] for r in t["rows"]) and not has_d else [])
    heads = "<th>Stage</th>" + ("<th>Hourly</th><th>Casual hourly</th>" if has_h else "")
    heads += "".join(f"<th>{esc(c)}</th>" for c in cols) + ("<th>Weekly (38 hrs)</th>" if has_w else "")
    heads += "<th>How it is worked out</th>" if has_d else ""
    trs = []
    for r in t["rows"]:
        cells = f"<td>{esc(r['stage'])}</td>"
        if has_h:
            cells += f"<td>${r['hourly']:.2f}</td><td>${r['hourly'] * 1.25:.2f}</td>" if r["hourly"] else "<td>—</td><td>—</td>"
        if cols:
            cells += "".join(f"<td>{p:g}%</td>" for p in r["pcts"]) or "<td>—</td>" * len(cols)
        if has_w:
            cells += f"<td>${r['weekly']:,.2f}</td>" if r["weekly"] else "<td>—</td>"
        if has_d:
            cells += f"<td>{esc(r['detail'])}</td>"
        trs.append(f"<tr>{cells}</tr>")
    base = f' <span class="muted small">(% of the {esc(t["base"])})</span>' if cols else ""
    return (f'<h3>{esc(t["title"])}{base}</h3><div class="tablewrap"><table class="result award apprentice"><thead><tr>{heads}</tr></thead>'
            f'<tbody>{"".join(trs)}</tbody></table></div>')


def apprentice_section(a: dict, up: str) -> str:
    ts = a.get("apprentices") or []
    if not ts:
        return ""
    any_dollars = any(r["hourly"] for t in ts for r in t["rows"])
    how = ("Where the award prints dollar amounts they are shown; otherwise the award sets a percentage of a base rate, "
           "and the base (usually the award's \"standard rate\") is defined in the award's definitions clause.") if any_dollars else (
           "The award sets each rate as a percentage of a base rate, usually the award's \"standard rate\", which is defined in the award's definitions clause. "
           "Multiply that weekly rate by the percentage, then divide by 38 for the hourly rate.")
    return (f'<section id="apprentice"><h2>Apprentice pay rates</h2>'
            f'<p>Apprentices under the {esc(a["name"])} are paid by year or stage of their apprenticeship. {how} '
            f'Adult apprentices (21 and over) and school-based apprentices can have different rates, so check the award.</p>'
            f'{"".join(apprentice_table_html(t) for t in ts)}'
            f'<p class="small muted">Casual hourly adds the 25% casual loading. <a href="{up}pay-rates/apprentice.html">Compare apprentice rates across awards</a>. '
            f'Source: <a href="{esc(a["source"])}">{esc(a["name"])}</a>, apprentice rates clause (checked {esc(a["fetched"])}). '
            f'Tables for apprentices who started before 2014 or 2015 are left out.</p></section>')


def level_rows(a: dict) -> list[tuple[dict, str, str]]:
    """(row, label, path) for each classification that gets its own page: first table, unique short names."""
    if a["slug"] in LEVEL_SKIP or not a["tables"]:
        return []
    rows = a["tables"][0]["rows"]
    names = [r["name"] for r in rows]
    out, seen = [], set()
    for r in rows:
        if names.count(r["name"]) > 1 or len(r["name"]) > 60:
            continue
        label = level_label(a, r["name"])
        path = f"pay-rates/{a['slug']}/{slugify(clean_name(r['name']))}.html"
        if path in seen:
            continue
        seen.add(path)
        out.append((r, label, path))
    return out


def m0(v: float) -> str:
    return f"${v:,.0f}"


def level_page(a: dict, row: dict, label: str, path: str, siblings, page, ad_slot, cross_sell) -> str:
    up = "../../"
    h, wk = row["hourly"], row["weekly"]
    yearly = wk * 52
    scen = [("Full time 38h", h, 38), ("Casual 38h", h * 1.25, 38), ("Part time 25h", h, 25), ("Casual 15h", h * 1.25, 15)]
    trs = []
    for name, rate, hrs in scen:
        gross_w = rate * hrs
        cells = "".join(f"<td>{m0(calculate(gross_w * 52, k)['net'] / 52)}</td>" for k in KINDS)
        trs.append(f"<tr><th>{name}</th><td class='gross'>{m0(gross_w)}</td>{cells}</tr>")
    heads = "<th>Resident</th><th>Backpacker</th><th>Foreign</th>"
    table = (f'<div class="tablewrap"><table class="result compact"><thead><tr><th>Week</th><th class="gross">Gross</th>{heads}</tr></thead>'
             f'<tbody>{"".join(trs)}</tbody></table></div>')
    r_ft = calculate(yearly, "resident")
    sib = "".join(f'<li><a href="{up}{p}">{esc(lab)}: ${r["hourly"]:.2f}</a></li>' for r, lab, p in siblings if p != path)
    body = f"""<p class="crumbs"><a href="{up}index.html">Calculator</a> › <a href="{up}pay-rates/index.html">Pay rates</a> › <a href="{up}pay-rates/{a["slug"]}.html">{esc(a["short"])}</a> › {esc(clean_name(row["name"]))}</p>
<h1>{esc(label)} pay rate 2026-27</h1>
<p class="lead">The minimum pay for a {esc(label)} under the {esc(a["name"])} is <strong>${h:.2f} an hour</strong> (${wk:,.2f} for a 38-hour week, about {m0(yearly)} a year). Casuals get at least ${h * 1.25:.2f} an hour with the 25% casual loading. Full time, an Australian resident takes home about <strong>{m0(r_ft["net"] / 52)} a week</strong>.</p>
{detail_html(row) and f'<p class="small muted">{esc(row["detail"])}</p>'}
<div class="stats">
  <div><span>Hourly</span><strong>${h:.2f}</strong></div>
  <div><span>Casual hourly</span><strong>${h * 1.25:.2f}</strong></div>
  <div><span>Weekly (38 hrs)</span><strong>${wk:,.0f}</strong></div>
  <div><span>Yearly</span><strong>{m0(yearly)}</strong></div>
</div>
{ad_slot()}
<section><h2>Take-home pay each week by visa</h2>
<p>Working holiday makers (417/462) and foreign residents have no tax-free threshold and pay no Medicare levy. International students in Australia for more than six months are usually taxed as residents.</p>
{table}
<p class="small muted">Casual rows include the 25% casual loading. Backpacker means working holiday maker (417/462). Weekly take-home after income tax and the Medicare levy, worked out on a full year at the same hours. Super of 12% is paid on top. Weekend, night, public holiday and overtime rates are extra: see the <a href="{up}tools/penalty-rates.html">penalty rates calculator</a>.</p></section>
{junior_section(a, row, label, up, level_page=True)}
<section><h2>Other {esc(a["short"])} levels</h2><ul class="list">{sib}</ul>
<p><a href="{up}pay-rates/{a["slug"]}.html">All {esc(a["short"])} award rates, penalty rates and overtime</a></p></section>
<section><h2>Check your pay</h2><ul class="list">
<li>Your exact take-home: <a href="{up}index.html">tax calculator for every visa</a></li>
<li>Not sure of your level? The classification definitions are in the award itself: <a href="{esc(a["source"])}">read the {esc(a["short"])} award</a>.</li>
<li>Think you're underpaid? The <a href="https://www.fairwork.gov.au/contact-us">Fair Work Ombudsman</a> (13 13 94) helps for free, including visa holders.</li></ul>
<p class="small muted">Sources: adult minimum rate from the <a href="{esc(a["source"])}">{esc(a["name"])}</a> on the Fair Work Commission award viewer (checked {esc(a["fetched"])}); tax from <a href="https://www.ato.gov.au/tax-rates-and-codes">ATO tax rates</a>. {f'<a href="{up}pay-rates/{a["slug"]}.html#apprentice">Apprentice rates</a> and allowances differ' if a.get("apprentices") else "Apprentice and allowance rates differ"}. General information only.</p></section>
{cross_sell(up)}"""
    title_ = f"{label} pay rate 2026-27: ${h:.2f} an hour, {m0(r_ft['net'] / 52)} a week take-home"
    desc = (f"{label} minimum pay from 1 July 2026: ${h:.2f}/hour, ${h * 1.25:.2f} casual, ${wk:,.2f} a week. "
            f"Take-home pay for residents, backpackers and foreign residents.")
    return page(path, title_, desc, body, up)


def detail_html(r: dict) -> str:
    return f'<br><small class="muted">{esc(r["detail"])}</small>' if r.get("detail") else ""


def name_cell(r: dict, links: dict, up: str) -> str:
    p = links.get(id(r))
    return f'<a href="{up}{p}">{esc(r["name"])}</a>' if p else esc(r["name"])


def salary_link(up: str, weekly: float) -> str:
    yearly = int(round(weekly * 52 / 1000.0)) * 1000
    yearly = min(max(yearly, 20000), 300000)
    return f'<a href="{up}salary/{yearly}.html">${yearly // 1000}k salary after tax</a>'


def extras_note(a: dict) -> str:
    have = [n for n, k in (("Junior", "juniors"), ("apprentice", "apprentices")) if a.get(k)]
    miss = [n for n, k in (("Junior", "juniors"), ("apprentice", "apprentices")) if not a.get(k)]
    out = (" and ".join(have) + " rates are below. ") if have else ""
    miss.append("allowance")
    rest = ", ".join(miss[:-1]) + " and " + miss[-1] if len(miss) > 1 else miss[0]
    return out + rest[0].upper() + rest[1:] + " rates are in the award itself."


def award_page(a: dict, page, ad_slot, cross_sell) -> tuple[str, str]:
    up = "../"
    parts = []
    links = {id(r): p for r, _, p in level_rows(a)}
    for i, t in enumerate(a["tables"]):
        cap = t["caption"] or ("Minimum rates" if i == 0 else "More classifications")
        rows = "".join(
            f'<tr><td>{name_cell(r, links, up)}{detail_html(r)}</td>'
            f'<td>${r["hourly"]:.2f}</td><td>${r["hourly"] * 1.25:.2f}</td><td>${r["weekly"]:,.2f}</td><td>{salary_link(up, r["weekly"])}</td></tr>'
            for r in t["rows"])
        parts.append(f'<h3>{esc(cap)}</h3><div class="tablewrap"><table class="result award"><thead><tr><th>Classification</th><th>Hourly</th><th>Casual hourly</th><th>Weekly (38 hrs)</th><th>Take-home</th></tr></thead><tbody>{rows}</tbody></table></div>')
    pens = ""
    for t in a.get("penalties", []):
        head = "".join(f"<th>{esc(re.sub(r'^Column \d+\s*', '', c))}</th>" for c in t[0])
        body = "".join("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in r) + "</tr>" for r in t[1:])
        pens += f'<div class="tablewrap"><table class="result award raw"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'
    pen_section = f'<section><h2>Penalty and overtime rates (from the award)</h2>{pens}<p>Use these percentages in the <a href="{up}tools/penalty-rates.html">penalty rates calculator</a>.</p></section>' if pens else ""
    first = a["tables"][0]["rows"][0]
    body = f"""<p class="crumbs"><a href="{up}index.html">Calculator</a> › <a href="{up}pay-rates/index.html">Pay rates</a> › {esc(a["short"])}</p>
<h1>{esc(a["short"])} award pay rates 2026-27</h1>
<p class="lead">{esc(a["blurb"])} Under the {esc(a["name"])} the lowest adult rate is <strong>${a["min_hourly"]:.2f} an hour</strong> (${a["min_hourly"] * 1.25:.2f} for casuals, including the 25% casual loading).</p>
<p class="small muted">Rates copied automatically from the official award on the Fair Work website (checked {esc(a["fetched"])}). {extras_note(a)} <a href="{esc(a["source"])}">Read the full award</a>.</p>
{ad_slot()}
<section><h2>Minimum pay by classification</h2>{"".join(parts)}</section>
{junior_section(a, first, level_label(a, first["name"]), up)}
{apprentice_section(a, up)}
{pen_section}
<section><h2>Check your pay</h2><ul class="list">
<li>Find your take-home pay: <a href="{up}index.html">tax calculator for every visa</a></li>
<li>Weekend, night and public holiday pay: <a href="{up}tools/penalty-rates.html">penalty rates calculator</a></li>
<li>Casual or permanent? <a href="{up}tools/casual-vs-permanent.html">Compare</a></li>
<li>Think you're underpaid? Talk to the <a href="https://www.fairwork.gov.au/contact-us">Fair Work Ombudsman</a> on 13 13 94. It's free and available to visa holders.</li></ul></section>
{cross_sell(up)}"""
    title_ = f"{a['short']} award pay rates 2026-27: from ${a['min_hourly']:.2f} an hour"
    desc = f"Minimum pay rates under the {a['name']} from 1 July 2026: hourly, casual and weekly rates for every level, penalty rates and take-home pay."
    return f"pay-rates/{a['slug']}.html", page(f"pay-rates/{a['slug']}.html", title_, desc, body, up)


def junior_for_age(jt: dict, age: int, today: str = "") -> float | None:
    """% for a junior of a given age (first matching row; for retail-style tables that is the lower, newer-employee rate)."""
    today = today or TODAY
    rows = jt["rows"]
    for jr in rows:
        m = re.match(r"(?:at\s+)?(\d{2})\s*years?", jr["age"], re.I)
        if m and int(m.group(1)) == age:
            return junior_pct(jt, jr, today)["pct"]
    unders = [(int(m.group(1)), jr) for jr in rows if (m := re.match(r"under\s+(\d{2})", jr["age"], re.I))]
    for n, jr in sorted(unders, key=lambda x: x[0]):
        if age < n:
            return junior_pct(jt, jr, today)["pct"]
    for jr in rows:
        m = re.match(r"(\d{2})\s*years?.*(and over|or over|and older)", jr["age"], re.I)
        if m and age >= int(m.group(1)):
            return junior_pct(jt, jr, today)["pct"]
    last = junior_pct(jt, rows[-1], today)["pct"]
    return 100.0 if last == 100 else None


def junior_hub(awards_: list[dict], page, ad_slot, cross_sell) -> str:
    up = "../"
    ages = list(range(15, 21))
    trs = []
    for a in awards_:
        jt = next((j for j in a.get("juniors") or [] if j["per_level"]), None)
        if not jt:
            continue
        row = a["tables"][0]["rows"][0]
        cells = []
        for age in ages:
            p = junior_for_age(jt, age)
            cells.append(f"<td>${junior_rate(row['weekly'], p):.2f}<br><small class='muted'>{p:g}%</small></td>" if p else "<td>—</td>")
        name = esc(level_label(a, row["name"]))
        trs.append(f'<tr><td><a href="{up}pay-rates/{a["slug"]}.html#junior">{esc(a["short"])}</a><br><small class="muted">{name}</small></td>{"".join(cells)}</tr>')
    pct_only = [a for a in awards_ if a.get("juniors") and not any(j["per_level"] for j in a["juniors"])]
    other = "".join(f'<li><a href="{up}pay-rates/{a["slug"]}.html#junior">{esc(a["short"])}</a>: {esc(a["juniors"][0]["caption"])} <span class="muted">({esc(a["juniors"][0]["base"])})</span></li>' for a in pct_only)
    none_ = ", ".join(f'<a href="{up}pay-rates/{a["slug"]}.html">{esc(a["short"])}</a>' for a in awards_ if not a.get("juniors"))
    head = "".join(f"<th>{'Under 16' if a == 15 else a}</th>" for a in ages)
    future = sorted({j["starts"][0] for a in awards_ for j in a.get("juniors") or [] if j.get("starts") and j["starts"][0] > TODAY})
    starts_note = f"Retail and Fast Food percentages apply from {nice_date(future[0])}." if future else ""
    body = f"""<p class="crumbs"><a href="{up}index.html">Calculator</a> › <a href="{up}pay-rates/index.html">Pay rates</a> › Junior rates</p>
<h1>Junior pay rates in Australia 2026-27</h1>
<p class="lead">Workers under 21 can be paid a set percentage of the adult award rate. Here is the minimum hourly rate by age for the first level of each major award, copied from the awards on the Fair Work website.</p>
{ad_slot()}
<section><h2>Minimum hourly pay by age and award</h2>
<div class="tablewrap"><table class="result award junior-hub"><thead><tr><th>Award (first level)</th>{head}</tr></thead><tbody>{"".join(trs)}</tbody></table></div>
<p class="small muted">"Under 16" is the rate for 15-year-olds and younger. Casuals get 25% more. Under the Retail and Fast Food awards, 18 to 20 year olds employed for more than 6 months by the same employer get a higher rate that rises each year until 2029; the table shows the rate for those employed 6 months or less, and the award pages show both. {starts_note} Higher levels get the same percentage of their own adult rate. A dash means the award has no junior rate for that age.</p></section>
{f'<section><h2>Awards with junior rates for some jobs only</h2><ul class="list">{other}</ul></section>' if other else ""}
<section><h2>Awards with no junior rate table</h2><p>We found no general junior rate table in these awards: {none_}. Where an award has no junior rates, workers under 21 get the adult rate. Check the award to be sure.</p>
<p>Not covered by an award? The <a href="{up}pay-rates/index.html">national minimum wage page</a> has the award-free junior rates.</p></section>
<section><h2>Check your pay</h2><ul class="list">
<li>Take-home pay after tax: <a href="{up}index.html">tax calculator</a>. Most teenagers earn under the $18,200 tax-free threshold, so they can claim it on their TFN declaration.</li>
<li>Think you're underpaid? The <a href="https://www.fairwork.gov.au/contact-us">Fair Work Ombudsman</a> (13 13 94) helps for free.</li></ul>
<p class="small muted">Sources: junior rate clauses of each award on the <a href="https://awards.fairwork.gov.au/">Fair Work award viewer</a>, checked automatically; dollar amounts worked out as adult weekly rate times the junior percentage, divided by 38. General information only.</p></section>
{cross_sell(up)}"""
    return page("pay-rates/junior.html", "Junior pay rates 2026-27: hourly pay by age for every award",
                "Minimum pay for 15, 16, 17, 18, 19 and 20 year olds under the Retail, Fast Food, Hospitality, Restaurant, Clerks and other awards.", body, up)


def apprentice_hub(awards_: list[dict], page, ad_slot, cross_sell) -> str:
    up = "../"
    trs = []
    for a in awards_:
        for t in a.get("apprentices") or []:
            r1 = t["rows"][0]
            pct = " / ".join(f"{p:g}%" for p in r1["pcts"]) or esc(r1["detail"]) or "—"
            last = t["rows"][-1]
            pct_last = " / ".join(f"{p:g}%" for p in last["pcts"]) or "—"
            hourly = f"${r1['hourly']:.2f}" if r1["hourly"] else "—"
            cols = f'<br><small class="muted">{esc(" / ".join(t["columns"]))}</small>' if t["columns"] else ""
            trs.append(f'<tr><td><a href="{up}pay-rates/{a["slug"]}.html#apprentice">{esc(a["short"])}</a><br><small class="muted">{esc(t["title"])}</small></td>'
                       f'<td>{hourly}</td><td>{pct}{cols}</td><td>{esc(last["stage"])}: {pct_last}</td><td><small>{esc(t["base"])}</small></td></tr>')
    none_ = ", ".join(f'<a href="{up}pay-rates/{a["slug"]}.html">{esc(a["short"])}</a>' for a in awards_ if not a.get("apprentices"))
    body = f"""<p class="crumbs"><a href="{up}index.html">Calculator</a> › <a href="{up}pay-rates/index.html">Pay rates</a> › Apprentice rates</p>
<h1>Apprentice pay rates in Australia 2026-27</h1>
<p class="lead">Apprentices are paid a percentage of a trade rate that rises each year (or stage) of the apprenticeship. Here are the apprentice rates in each major award, copied from the awards on the Fair Work website.</p>
{ad_slot()}
<section><h2>Apprentice rates by award</h2>
<div class="tablewrap"><table class="result award apprentice-hub"><thead><tr><th>Award and apprenticeship</th><th>First-year hourly</th><th>First year or stage</th><th>Final year or stage</th><th>Percentage of</th></tr></thead><tbody>{"".join(trs)}</tbody></table></div>
<p class="small muted">First-year hourly is shown where the award prints it. Where there are two percentages, the first is for apprentices who have not completed Year 12 and the second for those who have. The base rate (often called the "standard rate") is defined in each award. Casuals get 25% more. Rates for adult apprentices and for apprentices who started before 2014 or 2015 are different and are not shown.</p></section>
<section><h2>Awards with no apprentice rate table</h2><p>We found no apprentice rate table in these awards: {none_}. Apprentices in these industries may be covered by a trade award instead. The Manufacturing award sets apprentice rates by stage and by school year completed, which we don't show yet: see the award itself. If unsure, ask the Fair Work Ombudsman.</p></section>
<section><h2>Check your pay</h2><ul class="list">
<li>Take-home pay after tax: <a href="{up}index.html">tax calculator</a>. Many first-year apprentices earn under the $18,200 tax-free threshold for part of the year.</li>
<li>Under 21 and not an apprentice? See <a href="{up}pay-rates/junior.html">junior pay rates</a>.</li>
<li>Think you're underpaid? The <a href="https://www.fairwork.gov.au/contact-us">Fair Work Ombudsman</a> (13 13 94) helps for free.</li></ul>
<p class="small muted">Sources: apprentice rate clauses of each award on the <a href="https://awards.fairwork.gov.au/">Fair Work award viewer</a>, checked automatically. General information only.</p></section>
{cross_sell(up)}"""
    return page("pay-rates/apprentice.html", "Apprentice pay rates 2026-27: every award, by year of apprenticeship",
                "Apprentice pay rates by year under the Retail, Hospitality, Hair and Beauty, Construction, Electrical and other awards, from the Fair Work award viewer.", body, up)


def award_pages(page, ad_slot, cross_sell) -> dict[str, str]:
    p = HERE / "awards.json"
    if not p.exists():
        return {}
    out = {}
    data = json.loads(p.read_text(encoding="utf-8"))["awards"]
    if any(a.get("juniors") for a in data):
        out["pay-rates/junior.html"] = junior_hub(data, page, ad_slot, cross_sell)
    if any(a.get("apprentices") for a in data):
        out["pay-rates/apprentice.html"] = apprentice_hub(data, page, ad_slot, cross_sell)
    for a in data:
        path, html = award_page(a, page, ad_slot, cross_sell)
        out[path] = html
        levels = level_rows(a)
        for row, label, lp in levels:
            out[lp] = level_page(a, row, label, lp, levels, page, ad_slot, cross_sell)
    return out


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "parse":
        parse(Path(sys.argv[2]))
    else:
        print(__doc__)
