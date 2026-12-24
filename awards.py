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
from awardparse import (clause_penalties, ordinary_allowances, adult_apprentice_rule, apprentice_tables, junior_pct, junior_tables, penalty_tables,  # noqa: E402
                        rate_tables, standard_rate_def, title)  # noqa: E402
from tax import KINDS, calculate  # noqa: E402

# Awards whose first table mixes streams or lacks labels; their level pages wait for clearer labels (see ROADMAP).
LEVEL_SKIP: set[str] = set()
# Which rate tables get level pages (default: the first). Aged care table 1 is a conditional higher rate.
LEVEL_TABLES = {"schads": None, "aged-care": (0, 2), "nurses": None}  # None = every table
# Clearer headings where the award viewer's caption is a clause fragment.
CAPTION_FIX = {
    ("aged-care", 0): "General aged care employees (Schedule B.1)",
    ("aged-care", 1): "General levels 4 to 7: higher rates for the single most senior food services employee at the facility or site (clause 14.2)",
    ("aged-care", 2): "Direct care employees (Schedule B.2), including personal care workers",
    ("childcare", 0): "Children's services employees",
    ("childcare", 1): "Rates for employees covered by clause 14.1(a)(ii) of the award",
    ("schads", 17): "Home care employees: aged care",
    # Nurses Award clause 15 headings, read from the award viewer on 18 Dec 2026.
    ("nurses", 0): "Nursing assistant (clause 15.1(a))",
    ("nurses", 1): "Student enrolled nurse, other than aged care (clause 15.1(b)(i))",
    ("nurses", 2): "Enrolled nurse, other than aged care (clause 15.1(b)(ii))",
    ("nurses", 3): "Registered nurse levels 1 to 5, other than aged care (clause 15.1(c)(i))",
    ("nurses", 4): "Registered nurse minimum entry rate by degree (clause 15.1(c)(ii)); these graduates move to level 1 pay point 4 or 5",
    ("nurses", 5): "Nurse practitioner, other than aged care (clause 15.1(d))",
    ("nurses", 6): "Occupational health nurses (clause 15.1(e))",
    ("nurses", 7): "Student enrolled nurse, aged care employees (clause 15.2)",
    ("nurses", 8): "Registered nurses, aged care employees (clause 15.2)",
    ("nurses", 9): "Nurse practitioner, aged care employees (clause 15.2)",
}
# Short page names for Nurses Award rows (table index -> prefix); rows are named from the clause 15 headings.
NURSE_PREFIX = {0: "Nursing assistant", 1: "Student enrolled nurse", 2: "Enrolled nurse", 4: "Registered nurse entry rate",
                5: "Nurse practitioner", 7: "Aged care student enrolled nurse", 9: "Aged care nurse practitioner"}
NURSE_YEARS = [(r"^First year of employment", "first year"), (r"^In excess of 1 year and up to 4 years", "over 1 year up to 4 years"),
               (r"^In excess of 4 years", "over 4 years"), (r"^First 3 years", "first 3 years"), (r"^In excess of 3 years", "over 3 years")]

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



def casual(h: float) -> float:
    """Hourly rate plus the 25% casual loading, rounded half-up to the cent like Fair Work's published casual rates."""
    from decimal import Decimal, ROUND_HALF_UP
    return float((Decimal(str(h)) * Decimal("1.25")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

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
                         "min_hourly": min(hourly), "tables": tables, "penalties": penalty_tables(html), "clause_pen": clause_penalties(slug, html),
                         "ord_allow": ordinary_allowances(slug, html),
                         "juniors": junior_tables(html), "apprentices": apprentice_tables(html),
                         "std_def": standard_rate_def(html), "adult_app": adult_apprentice_rule(html),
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
            cells += f"<td>${h:.2f}</td><td>${casual(h):.2f}</td><td>${row['weekly'] * pct / 100:,.2f}</td>"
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


def _worked_table_html(a: dict, t: dict) -> str:
    """Two or more % columns, or no printed dollars: show hourly dollars worked out from the base rate, with the %."""
    cols = t["columns"] or ["Hourly"]
    trs = "".join(f"<tr><td>{esc(r['stage'])}</td>" + "".join(
        f"<td>${apprentice_rate(a, t, r, i)[1]:.2f}<br><small class=\"muted\">{p:g}%<br>${apprentice_rate(a, t, r, i)[0]:,.2f}/week</small></td>"
        for i, p in enumerate(r["pcts"])) + "</tr>" for r in t["rows"])
    return (f'<h3>{esc(t["title"])} <span class="muted small">(hourly, worked out from the {esc(t["base"])}: '
            f'${apprentice_base(a, t["base"]):,.2f} a week)</span></h3><div class="tablewrap"><table class="result award apprentice"><thead><tr><th>Stage</th>'
            f'{"".join(f"<th>{esc(c)}</th>" for c in cols)}</tr></thead><tbody>{trs}</tbody></table></div>')


def apprentice_table_html(a: dict, t: dict) -> str:
    """Hourly first (what people look for), then the award's percentages, weekly and any wording."""
    if not any(r["hourly"] or r["detail"] for r in t["rows"]) and all(apprentice_rate(a, t, r) for r in t["rows"]):
        return _worked_table_html(a, t)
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
            cells += f"<td>${r['hourly']:.2f}</td><td>${casual(r['hourly']):.2f}</td>" if r["hourly"] else "<td>—</td><td>—</td>"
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


APP_ALLOWANCES = {  # all-purpose allowances the award adds to apprentice rates (clauses 16.4 and 19.7(c))
    "electrical": "Electrical apprentices also get the tool allowance and a share of the industry and electrician's licence allowances on top of these minimums, so the full hourly rate is higher.",
    "construction": "Construction apprentices also get tool and industry allowances on top of these minimums, so the full hourly rate is higher.",
}


def adult_apprentice_html(a: dict) -> str:
    groups = adult_apprentices(a)
    if not groups:
        return ""
    rule = a.get("adult_app") or {}
    low = min(r["weekly"] for r in a["tables"][0]["rows"])
    later = f"the award's lowest adult rate (${low:,.2f} a week) or the normal apprentice rate for that year, whichever is higher"
    if any(t.get("adult") for t in a["apprentices"]):
        how = "The award prints these rates."
    elif rule.get("first_pct"):
        how = f"First year: {rule['first_pct']}% of the {esc(rule['first_base'])} or the normal first-year rate, whichever is higher. After that: {later}."
    else:
        how = f"Every stage: {later}."
    clause = f" (clause {esc(rule['clause'])})" if rule.get("clause") else ""
    tabs = "".join((f'<h4>{esc(g["title"])}</h4>' if g["title"] else "")
                   + '<div class="tablewrap"><table class="result award apprentice"><thead><tr><th>Stage</th><th>Hourly</th><th>Weekly (38 hrs)</th></tr></thead><tbody>'
                   + "".join(f"<tr><td>{esc(st)}</td><td>${h:.2f}</td><td>${w:,.2f}</td></tr>" for st, w, h in g["rows"]) + "</tbody></table></div>" for g in groups)
    return (f'<h3 id="adult-apprentice">Adult apprentices: 21 or older at the start</h3><p>For apprenticeships started on or after 1 January 2014{clause}. {how}</p>{tabs}'
            f'<p class="small muted">Already worked for the same employer before the apprenticeship? You may keep your old minimum rate if it is higher. '
            f'The award sets how long you must have worked there.</p>')


def apprentice_section(a: dict, up: str) -> str:
    ts = [t for t in current_apprentices(a) if not t.get("adult")]
    if not ts:
        return ""
    worked = all(apprentice_rate(a, t, r) for t in ts for r in t["rows"])
    how = ("Dollar amounts are the ones the award prints, or the award's percentage of its base rate (weekly rate times the percentage, divided by 38)." if worked else
           "Where the award prints dollar amounts they are shown; otherwise the award sets a percentage of a base rate, "
           "and the base (usually the award's \"standard rate\") is defined in the award's definitions clause.")
    allow = f' {APP_ALLOWANCES[a["slug"]]}' if a["slug"] in APP_ALLOWANCES else ""
    adult = adult_apprentice_html(a)
    other = "School-based apprentices" if adult else "Adult apprentices (21 and over) and school-based apprentices"
    return (f'<section id="apprentice"><h2>Apprentice pay rates</h2>'
            f'<p>Apprentices under the {esc(a["name"])} are paid by year or stage of their apprenticeship. {how}{allow} '
            f'{other} can have different rates, so check the award.</p>'
            f'{"".join(apprentice_table_html(a, t) for t in ts)}{adult}'
            f'<p class="small muted">Casual hourly, where shown, adds the 25% casual loading. <a href="{up}pay-rates/apprentice.html">Compare apprentice rates across awards</a>. '
            f'Source: <a href="{esc(a["source"])}">{esc(a["name"])}</a>, apprentice rates clause (checked {esc(a["fetched"])}). '
            f'Tables for apprentices who started before 2014 or 2015 are left out.</p></section>')


def table_caption(a: dict, i: int) -> str:
    t = a["tables"][i]
    return CAPTION_FIX.get((a["slug"], i)) or t["caption"] or ("Minimum rates" if i == 0 else "More classifications")


def schads_group(caption: str) -> str:
    """'Social and community services employee level 3 Crisis accommodation employee level 1' -> 'Social and community services level 3'."""
    c = re.sub(r"\s+Crisis accommodation.*", "", caption)
    c = re.sub(r"\s+employees?\b", "", c)
    m = re.match(r"Home care level (\d+)—disability care", c)
    return f"Home care disability level {m.group(1)}" if m else c


def row_group(r: dict) -> str:
    """The row's sub-heading. A row named like a heading ("Registered nurse—level 3") is its own classification."""
    if re.match(r"^(Registered|Occupational health) nurse—level \d$", r["name"]):
        return ""
    return r.get("group", "")


def nurse_label(i: int, r: dict) -> str:
    n = clean_name(r["name"])
    g = row_group(r).replace("—", " ")
    if i in (3, 6, 8) and not g:
        n = n.replace("—", " ")
        if not n.lower().startswith(("registered", "occupational")):  # "Senior occupational health clinical nurse"
            return n
        return ("Aged care " + n[0].lower() + n[1:]) if i == 8 else n
    if i == 8:
        for pat, short in NURSE_YEARS:
            if re.match(pat, n):
                return f"Aged care {g[0].lower() + g[1:]} {short}"
    if g and not n.startswith("Senior"):
        return f"{g} {n[0].lower() + n[1:]}"
    if n.startswith("Senior"):
        return n
    n = (n.replace("Less than 21 years of age", "under 21").replace("21 years of age and over", "21 and over")
          .replace("Experienced (the holder of a relevant certificate III qualification)", "experienced (Certificate III)")
          .replace("4 year degree", "(4-year degree)").replace("Masters degree", "(Masters degree)"))
    return f"{NURSE_PREFIX.get(i, 'Nurse')} {n[0].lower() + n[1:] if n[:1].isupper() and not n.startswith('(') else n}"


def row_label(a: dict, t: dict, r: dict) -> str:
    n = clean_name(r["name"])
    if a["slug"] == "nurses":
        return nurse_label(next(i for i, x in enumerate(a["tables"]) if x is t), r)
    if a["slug"] == "schads":
        m = re.match(r"Pay point (\d+)", n)
        if m:
            return f"SCHADS {schads_group(t['caption'])} pay point {m.group(1)}"
        m = re.match(r"Home care employee level (\d+)—aged care", n)
        return f"SCHADS Home care aged care level {m.group(1)}" if m else f"SCHADS {n}"
    if a["slug"] == "aged-care":
        return n.replace("—", " ").replace("employee ", "")
    return level_label(a, r["name"])


def level_rows(a: dict) -> list[tuple[dict, str, str]]:
    """(row, label, path) for each classification that gets its own page, with unique names."""
    if a["slug"] in LEVEL_SKIP or not a["tables"]:
        return []
    which = LEVEL_TABLES.get(a["slug"], (0,))
    tables = [t for i, t in enumerate(a["tables"]) if which is None or i in which]
    multi = len(tables) > 1
    out, seen = [], set()
    for t in tables:
        names = [(row_group(r), r["name"]) for r in t["rows"]]
        for r in t["rows"]:
            if names.count((row_group(r), r["name"])) > 1 or (len(r["name"]) > 60 and a["slug"] != "nurses"):
                continue
            label = row_label(a, t, r)
            stem = label if multi else clean_name(r["name"])
            if a["slug"] == "schads":
                stem = stem.removeprefix("SCHADS ")
            path = f"pay-rates/{a['slug']}/{slugify(stem)}.html"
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
    body = f"""<p class="crumbs"><a href="{up}index.html">Calculator</a> › <a href="{up}pay-rates/index.html">Pay rates</a> › <a href="{up}pay-rates/{a["slug"]}.html">{esc(a["short"])}</a> › {esc(label)}</p>
<h1>{esc(label)} pay rate 2026-27</h1>
<p class="lead">The minimum pay for {"an" if label[:1].lower() in "aeiou" else "a"} {esc(label)} under the {esc(a["name"])} is <strong>${h:.2f} an hour</strong> (${wk:,.2f} for a 38-hour week, about {m0(yearly)} a year). Casuals get at least ${casual(h):.2f} an hour with the 25% casual loading. Full time, an Australian resident takes home about <strong>{m0(r_ft["net"] / 52)} a week</strong>.</p>
{detail_html(row) and f'<p class="small muted">{esc(row["detail"])}</p>'}
{alt_rates_html(a, row)}
{ordinary_note(a, row)}
<div class="stats">
  <div><span>Hourly</span><strong>${h:.2f}</strong></div>
  <div><span>Casual hourly</span><strong>${casual(h):.2f}</strong></div>
  <div><span>Weekly (38 hrs)</span><strong>${wk:,.0f}</strong></div>
  <div><span>Yearly</span><strong>{m0(yearly)}</strong></div>
</div>
{ad_slot()}
<section><h2>Take-home pay each week by visa</h2>
<p>Working holiday makers (417/462) and foreign residents have no tax-free threshold and pay no Medicare levy. International students in Australia for more than six months are usually taxed as residents.</p>
{table}
<p class="small muted">Casual rows include the 25% casual loading. Backpacker means working holiday maker (417/462). Weekly take-home after income tax and the Medicare levy, worked out on a full year at the same hours. Super of 12% is paid on top. Weekend, night, public holiday and overtime rates are extra: see the <a href="{up}tools/penalty-rates.html">penalty rates calculator</a>.</p></section>
{level_pen_section(a, row, label, up)}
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
    desc = (f"{label} minimum pay from 1 July 2026: ${h:.2f}/hour, ${casual(h):.2f} casual, ${wk:,.2f} a week. "
            f"Take-home pay for residents, backpackers and foreign residents.")
    return page(path, title_, desc, body, up)


def alt_rates_html(a: dict, row: dict) -> str:
    """Same classification printed again in another table (e.g. Aged care general levels 4-7 higher rate)."""
    alts = [(table_caption(a, i), r) for i, t in enumerate(a["tables"]) for r in t["rows"]
            if r is not row and r["name"] == row["name"] and r["hourly"] != row["hourly"]]
    if not alts:
        return ""
    items = "".join(f"<li>${r['hourly']:.2f} an hour (${r['weekly']:,.2f} a week): {esc(cap)}</li>" for cap, r in alts)
    return f'<div class="card"><p>The award also sets a different rate for this classification:</p><ul class="list">{items}</ul></div>'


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


def job_links(slug: str, up: str) -> str:
    import jobs  # jobs imports this module
    js = jobs.award_jobs(slug)
    if not js:
        return ""
    links = ", ".join(f'<a href="{up}jobs/{j["slug"]}.html">{esc(j["title"].lower())}</a>' for j in js)
    return f'<li>Pay by job across awards: {links}</li>'


def award_page(a: dict, page, ad_slot, cross_sell) -> tuple[str, str]:
    up = "../"
    parts = []
    links = {id(r): p for r, _, p in level_rows(a)}
    for i, t in enumerate(a["tables"]):
        cap = table_caption(a, i)
        rows, grp = "", ""
        for r in t["rows"]:
            if row_group(r) and row_group(r) != grp:
                rows += f'<tr class="grp"><th colspan="5">{esc(row_group(r))}</th></tr>'
            grp = row_group(r)
            rows += (f'<tr><td>{name_cell(r, links, up)}{detail_html(r)}</td>'
                     f'<td>${r["hourly"]:.2f}</td><td>${casual(r["hourly"]):.2f}</td><td>${r["weekly"]:,.2f}</td><td>{salary_link(up, r["weekly"])}</td></tr>')
        parts.append(f'<h3>{esc(cap)}</h3><div class="tablewrap"><table class="result award"><thead><tr><th>Classification</th><th>Hourly</th><th>Casual hourly</th><th>Weekly (38 hrs)</th><th>Take-home</th></tr></thead><tbody>{rows}</tbody></table></div>')
    pens = ""
    for t in a.get("penalties", []):
        head = "".join(f"<th>{esc(re.sub(r'^Column \d+\s*', '', c))}</th>" for c in t[0])
        body = "".join("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in r) + "</tr>" for r in t[1:])
        pens += f'<div class="tablewrap"><table class="result award raw"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'
    clause = pen_table_html(penalty_multipliers(a)) if (a.get("clause_pen") or {}).get("all") else ""
    if clause:
        note = f'<p class="small muted">{esc(PEN_NOTES[a["slug"]])}</p>' if a["slug"] in PEN_NOTES else ""
        pens = clause + note + f'<p class="small muted">Percentages of the {"ordinary hourly rate (minimum plus the allowances above)" if a.get("ord_allow") else "minimum hourly rate"}, read from the award\'s overtime, weekend, shift and public holiday clauses. Casual rates include the 25% loading.</p>'
    pen_section = f'<section><h2>Penalty and overtime rates (from the award)</h2>{pens}<p>Use these percentages in the <a href="{up}tools/penalty-rates.html">penalty rates calculator</a>.</p></section>' if pens else ""
    first = a["tables"][0]["rows"][0]
    body = f"""<p class="crumbs"><a href="{up}index.html">Calculator</a> › <a href="{up}pay-rates/index.html">Pay rates</a> › {esc(a["short"])}</p>
<h1>{esc(a["short"])} award pay rates 2026-27</h1>
<p class="lead">{esc(a["blurb"])} Under the {esc(a["name"])} the lowest adult rate is <strong>${a["min_hourly"]:.2f} an hour</strong> (${casual(a["min_hourly"]):.2f} for casuals, including the 25% casual loading).</p>
<p class="small muted">Rates copied automatically from the official award on the Fair Work website (checked {esc(a["fetched"])}). {extras_note(a)} <a href="{esc(a["source"])}">Read the full award</a>.</p>
{ad_slot()}
<section><h2>Minimum pay by classification</h2>{"".join(parts)}</section>
{ordinary_section(a)}
{junior_section(a, first, level_label(a, first["name"]), up)}
{apprentice_section(a, up)}
{pen_section}
<section><h2>Check your pay</h2><ul class="list">
<li>Find your take-home pay: <a href="{up}index.html">tax calculator for every visa</a></li>
<li>Check your payslip against this award: <a href="{up}tools/payslip-checker.html?award={a["slug"]}">payslip checker</a></li>
<li>Weekend, night and public holiday pay: <a href="{up}tools/penalty-rates.html">penalty rates calculator</a></li>
<li>Casual or permanent? <a href="{up}tools/casual-vs-permanent.html">Compare</a></li>
{job_links(a["slug"], up)}
{f'<li>On a working holiday visa? <a href="{up}tools/working-holiday-regional-work.html">Plan your 88 or 120 days of regional work</a> before the 1 March 2027 changes</li>' if a["slug"] == "horticulture" else ""}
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
        for t in current_apprentices(a):
            if t.get("adult"):
                continue
            r1 = t["rows"][0]
            pct = " / ".join(f"{p:g}%" for p in r1["pcts"]) or esc(r1["detail"]) or "—"
            last = t["rows"][-1]
            pct_last = " / ".join(f"{p:g}%" for p in last["pcts"]) or (esc(last["detail"]) if len(last["detail"]) < 30 else "see award")
            hourly, hourly_last = (" / ".join(f"${x[1]:.2f}" for x in (apprentice_rate(a, t, r, i) for i in range(len(t["columns"]) or 1)) if x) or "—"
                                   for r in (r1, last))
            cols = f'<br><small class="muted">{esc(" / ".join(t["columns"]))}</small>' if t["columns"] else ""
            trs.append(f'<tr><td><a href="{up}pay-rates/{a["slug"]}.html#apprentice">{esc(a["short"])}</a><br><small class="muted">{esc(t["title"])}</small></td>'
                       f'<td>{hourly}</td><td>{pct}{cols}</td><td>{hourly_last}<br><small class="muted">{esc(last["stage"])}: {pct_last}</small></td><td><small>{esc(t["base"])}</small></td></tr>')
    none_ = ", ".join(f'<a href="{up}pay-rates/{a["slug"]}.html">{esc(a["short"])}</a>' for a in awards_ if not a.get("apprentices"))
    ad = []
    for a in awards_:
        for g in adult_apprentices(a):
            rs = g["rows"]
            title_ = f'<br><small class="muted">{esc(g["title"])}</small>' if g["title"] else ""
            ad.append(f'<tr><td><a href="{up}pay-rates/{a["slug"]}.html#adult-apprentice">{esc(a["short"])}</a>{title_}</td>'
                      f'<td>${rs[0][2]:.2f}</td><td>${rs[1][2]:.2f}</td><td>${rs[-1][2]:.2f}<br><small class="muted">{esc(rs[-1][0])}</small></td></tr>')
    body = f"""<p class="crumbs"><a href="{up}index.html">Calculator</a> › <a href="{up}pay-rates/index.html">Pay rates</a> › Apprentice rates</p>
<h1>Apprentice pay rates in Australia 2026-27</h1>
<p class="lead">Apprentices are paid a percentage of a trade rate that rises each year (or stage) of the apprenticeship. Here are the apprentice rates in each major award, copied from the awards on the Fair Work website.</p>
{ad_slot()}
<section><h2>Apprentice rates by award</h2>
<div class="tablewrap"><table class="result award apprentice-hub"><thead><tr><th>Award and apprenticeship</th><th>First-year hourly</th><th>First year or stage</th><th>Final year or stage</th><th>Percentage of</th></tr></thead><tbody>{"".join(trs)}</tbody></table></div>
<p class="small muted">Hourly rates are the dollars the award prints, or its percentage of the base rate (weekly rate times the percentage, divided by 38). Electrical and construction apprentices get all-purpose allowances on top. Where there are two percentages, the first is for apprentices who have not completed Year 12 and the second for those who have. The base rate (often called the "standard rate") is defined in each award. Rates for apprentices who started before 2014 or 2015 are different and are not shown.</p></section>
<section id="adult"><h2>Adult apprentice rates (21 or older at the start)</h2>
<p>If you were 21 or older when you started, most awards pay you more: usually 80% of the trade rate in first year, then at least the award's lowest adult rate. These are for apprenticeships started on or after 1 January 2014.</p>
<div class="tablewrap"><table class="result award"><thead><tr><th>Award</th><th>First year or stage</th><th>Second</th><th>Final</th></tr></thead><tbody>{"".join(ad)}</tbody></table></div>
<p class="small muted">Hourly minimums. If you already worked for the same employer you may keep your old minimum rate if it is higher: see the award.</p></section>
<section><h2>Awards with no apprentice rate table</h2><p>We found no apprentice rate table in these awards: {none_}. Apprentices in these industries may be covered by a trade award instead.  If unsure, ask the Fair Work Ombudsman.</p></section>
<section><h2>Check your pay</h2><ul class="list">
<li>Take-home pay after tax: <a href="{up}index.html">tax calculator</a>. Many first-year apprentices earn under the $18,200 tax-free threshold for part of the year.</li>
<li>Under 21 and not an apprentice? See <a href="{up}pay-rates/junior.html">junior pay rates</a>.</li>
<li>Think you're underpaid? The <a href="https://www.fairwork.gov.au/contact-us">Fair Work Ombudsman</a> (13 13 94) helps for free.</li></ul>
<p class="small muted">Sources: apprentice rate clauses of each award on the <a href="https://awards.fairwork.gov.au/">Fair Work award viewer</a>, checked automatically. General information only.</p></section>
{cross_sell(up)}"""
    return page("pay-rates/apprentice.html", "Apprentice pay rates 2026-27: every award, by year of apprenticeship",
                "Apprentice pay rates by year under the Retail, Hospitality, Hair and Beauty, Construction, Electrical, Manufacturing and other awards, plus adult apprentice rates, from the Fair Work award viewer.", body, up)


_PEN_KEYS = (("sat", "saturday"), ("sun", "sunday"), ("ph", "public holiday"))
_DASH = r"\s*[—–-]\s*"


def _pct_cell(c: str) -> float | None:
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*%?", (c or "").strip())
    return float(m.group(1)) if m else None


_CELL_TAILS = r"\s+(?:for (?:the )?entire shift(?: \(other than overtime\))?|for all hours worked|or, for an employee on permanent night work, \d+(?:\.\d+)?%)$"


def _pct_plus(c: str) -> tuple[float, float] | None:
    """"100% plus $2.95 per hour or part of an hour" -> (100.0, 2.95); a plain "125%" -> (125.0, 0.0).
    Trailing words that don't change the rate ("115% for entire shift", Security's "121.7% or, for an employee on
    permanent night work, 130%") are dropped: the row label says when the other rate applies."""
    c = re.sub(_CELL_TAILS, "", (c or "").strip(), flags=re.I)
    p = _pct_cell(c)
    if p is not None:
        return p, 0.0
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*%?\s*plus \$(\d+\.\d{2}) per hour(?: or part of an hour)?", (c or "").strip())
    return (float(m.group(1)), float(m.group(2))) if m else None


def level_no(name: str) -> int | None:
    """Classification number from a level name: "Level 3" -> 3, "Introductory Level" -> 0, other names -> None."""
    n = name.lower()
    if n.startswith("introductory"):
        return 0
    m = re.search(r"\blevel\s*(\d+)\b", n)
    return int(m.group(1)) if m else None


def _level_range(text: str) -> tuple[int, int] | None:
    """"Casual employees – Introductory to Level 2" -> (0, 2); "(Level 2 and 3 employees)" -> (2, 3); none -> None."""
    t = text.lower()
    nums = [int(x) for x in re.findall(r"level\s*(\d+)", t)] + [int(x) for x in re.findall(r"\b(?:and|to)\s+(\d+)\b", t)]
    if "introductory" in t:
        nums.append(0)
    return (min(nums), max(nums)) if nums else None


def _in(rng, lv) -> bool:
    return rng is None or (lv is not None and rng[0] <= lv <= rng[1])


def _columns(t: list[list[str]], lv):
    """(heads, perm column, casual column, part-time column) for a penalty table; a column is None where it can't be
    read safely for this level. A separate part-time column (Cleaning: "inclusive of part-time allowance") is returned
    as the part-time column; the full-time column next to it is the perm column."""
    width = len(t[0])
    heads = [" ".join(r[i] if i < len(r) else "" for r in t[:2]).lower() for i in range(width)]
    pts = [i for i in range(1, width) if "part-time" in heads[i] and "full-time" not in heads[i] and "casual" not in heads[i]]
    if len(pts) > 1:
        return heads, None, None, None
    pt = pts[0] if pts else None
    if width == 2:  # one rate column covers everyone (casuals get it on their casual rate): use it for permanent staff only
        return heads, 1, None, None
    perm = 1 if width > 1 and "casual" not in heads[1] and 1 != pt else None
    if pt is not None and (perm is None or "full-time" not in heads[1]):
        return heads, None, None, None
    cas = [i for i in range(2, width) if "casual" in heads[i]]
    ranged = [(i, _level_range(heads[i].split("casual", 1)[1])) for i in cas]
    if len(cas) == 1 and ranged[0][1] is None:
        return heads, perm, cas[0], pt
    hit = [i for i, rng in ranged if rng and _in(rng, lv)]
    return heads, perm, (hit[0] if len(hit) == 1 else None), pt


# Row labels worded differently from "Saturday" or "Monday to Friday—...": what they mean, and a short label for bands.
_ROW_ALIASES = [
    (r"^all hours from midnight friday to midnight saturday$", "saturday"),
    (r"^all hours from midnight saturday to midnight sunday$", "sunday"),
    (r"^all hours on an? public holiday$", "public holiday"),
    (r"^midnight to 6\.00 ?am and 6\.00 ?pm to midnight\s*[—–-]\s*monday to friday\b.*$",
     "monday to friday—6pm to 6am (permanent night work: 130%, casual 155%)"),
    (r"^monday to friday shift that starts before 6\.00 ?am or finishes after 6\.00 ?pm\b.*$",
     "monday to friday—shift before 6am or past 6pm (whole shift)"),
    (r"^any shift that finishes after midnight but no later than 8\.00 ?am and does not rotate\b.*$",
     "any day—non-rotating night shift past midnight (whole shift)"),
]


def penalty_multipliers(a: dict, level: int | None = None, stream: str = "") -> dict:
    """Rates read from the award's penalty and overtime tables, only where a row is plain enough to read safely.
    sat/sun/ph: {"perm": 125.0, "casual": 150.0 or None} for ordinary hours; "pt" is added where the award has a
    separate part-time column, and pt_add is the part-time allowance % those columns include (Cleaning: 15).
    otsun/otph: {"perm", "casual"} for overtime on a Sunday or public holiday; otsat where Saturday overtime has its own
    rate (Hospitality's "Midnight Friday to midnight Sunday" 200%, which also fills otsun; Restaurants' "Saturday—first 2
    hours" 175% gives otsat {"hrs": 2, ...} and otsat2 for the hours after).
    ot1: {"hrs": 3, "perm", "casual"} and ot2: {"perm", "casual"} for weekday overtime (first N hours, then after).
    bands: weekday evening/night ordinary hours [{"lab", "perm", "casual", "add" ($ per hour on top)}].
    Rows or columns for particular levels (e.g. "Sunday (Level 1 employees)", "Casual – Level 3 to Level 6") are used
    only when `level` (from level_no) falls in their range. Anything else is left for the user to type.
    Awards that set the rates in clauses instead (awardparse.clause_penalties) use those, with the overrides for
    `stream` (from pen_stream): SCHADS social and community services overtime, Registered nurse levels 4 and 5."""
    cp = a.get("clause_pen") or {}
    if cp.get("all"):
        merged = {**cp["all"], **cp.get("streams", {}).get(stream, {})}
        return {k: v for k, v in merged.items() if v}
    out: dict = {}
    for t in a.get("penalties") or []:
        if not t or len(t) < 2:
            continue
        heads, perm_col, casual_col, pt_col = _columns(t, level)
        ot_table = "overtime" in heads[0] or any("overtime" in h for h in heads[1:])
        mixed = any(re.match(r"^overtime\b", (r[0] or "").strip(), re.I) for r in t)  # e.g. Manufacturing's one big table

        def cells(row, plus=False):
            get = _pct_plus if plus else _pct_cell
            p = get(row[perm_col]) if perm_col is not None and perm_col < len(row) else None
            c = get(row[casual_col]) if casual_col is not None and casual_col < len(row) else None
            return p, c

        def part(row):
            return _pct_plus(row[pt_col]) if pt_col is not None and pt_col < len(row) else None

        for row in t:
            raw = (row[0] or "").strip()
            qual = re.search(r"\((levels? [^)]*?)\s*employees\)", raw, re.I)
            if qual and not _in(_level_range(qual.group(1)), level):
                continue
            lab = re.sub(r"\s*\(levels? [^)]*employees\)", "", raw, flags=re.I).lower()
            for pat, to in _ROW_ALIASES:
                if re.match(pat, lab):
                    lab = to
                    break
            ot_lab = re.sub(r"^overtime(?:" + _DASH + r"| on an? )", "", lab) if mixed else lab
            if ot_table or (mixed and lab.startswith("overtime")):
                ot_lab = re.sub(r"\s*\(clauses?\b.*$", "", ot_lab)
                if re.match(r"^(?:all hours )?(?:from )?midnight friday to midnight sunday$", ot_lab):  # Hospitality: the whole weekend
                    p, c = cells(row)
                    if p and p >= 100:
                        for key in ("otsat", "otsun"):
                            out.setdefault(key, {"perm": p, "casual": c if c and c >= 100 else None})
                    continue
                m = re.match(rf"^saturday(?:{_DASH}(first|after) (\d+) hours?|(?:{_DASH}|\s+)(?:all day|all overtime hours|all time worked))?$", ot_lab)
                if m:
                    p, c = cells(row)
                    key = "otsat2" if m.group(1) == "after" else "otsat"
                    if p and p >= 100 and key not in out:
                        out[key] = {"perm": p, "casual": c if c and c >= 100 else None}
                        if m.group(1) == "first":
                            out[key]["hrs"] = int(m.group(2))
                    continue
                m = re.match(rf"^(sunday|public holiday)(?:(?:{_DASH}|\s+)(?:all day|all overtime hours|all time worked))?$", ot_lab)
                if m:
                    key = "otsun" if m.group(1) == "sunday" else "otph"
                    p, c = cells(row)
                    if p and p >= 100 and key not in out:
                        out[key] = {"perm": p, "casual": c if c and c >= 100 else None}
                    continue
                m = (re.match(rf"^monday to (?:saturday|friday){_DASH}(first|after) (\d+) hours?$", ot_lab)
                     or re.match(r"^(first|after) (\d+) hours? per day monday to saturday\b", ot_lab))
                if m:
                    p, c = cells(row)
                    key = "ot1" if m.group(1) == "first" else "ot2"
                    if p and p >= 100 and key not in out:
                        out[key] = {"perm": p, "casual": c if c and c >= 100 else None}
                        if key == "ot1":
                            out[key]["hrs"] = int(m.group(2))
                continue
            m = re.match(rf"^(?:monday to friday|(any day)){_DASH}(.+)$", lab)
            if m:
                p, c = cells(row, plus=True)
                if p and (p[0] > 100 or p[1]) and len(out.setdefault("bands", [])) < 2:
                    when = re.sub(r"\b(\d{1,2})\.00\s*([ap]m)", r"\1\2", m.group(2))
                    when = re.sub(r"^between (.+?) and ", r"\1 to ", when)
                    band = {"lab": (when[:1].upper() + when[1:]) if m.group(1) else "Mon-Fri " + when, "perm": p[0], "add": p[1],
                            "casual": c[0] if c and c[0] >= 100 and c[1] == p[1] else None}
                    q = part(row)
                    if q and q[0] >= 100 and q[1] == p[1]:
                        band["pt"] = q[0]
                    out["bands"].append(band)
                continue
            if mixed:
                lab = re.sub(r"^ordinary hours on an? |^work on an? ", "", lab)
                lab = re.sub(r"\s*\(clauses?\b.*$", "", lab)
            for key, word in _PEN_KEYS:
                m = re.match(rf"^{word}s?\b(.*)$", lab)
                if not m or key in out:
                    continue
                rest = m.group(1).strip()
                if rest and not re.fullmatch(r"[—–-]\s*(all ordinary hours|any time of day)", rest):
                    continue
                p, c = cells(row)
                if p and p >= 100:
                    out[key] = {"perm": p, "casual": c if c and c >= 100 else None}
                    q = part(row)
                    if q and q[0] >= 100 and not q[1]:
                        out[key]["pt"] = q[0]
    adds = {out[k]["pt"] - out[k]["perm"] for k in ("sat", "sun", "ph") if k in out and "pt" in out[k]}
    if len(adds) == 1 and 0 < next(iter(adds)) <= 50:  # the same allowance on every day: the ordinary part-time rate
        out["pt_add"] = next(iter(adds))
    if not out.get("bands"):
        out.pop("bands", None)
    return out


def ordinary_rates(a: dict, row: dict) -> list[tuple[str, float, float]]:
    """(label, hourly, weekly) "ordinary hourly rate" for awards where every worker gets an all-purpose allowance that
    counts before penalties (awardparse.ordinary_allowances); [] for the others. Electrical has one rate per grade,
    construction one per sector."""
    allow = a.get("ord_allow") or []
    if not allow or not row.get("weekly"):
        return []
    if a["slug"] == "construction":
        opts = [(x["lab"], x["weekly"]) for x in allow]
    else:
        grade = re.search(r"\bgrade (\d+)", row["name"], re.I)
        if not grade:
            return []
        mine = [x for x in allow if x["from"] <= int(grade[1])]
        opts = [(" and ".join(x["lab"] for x in mine), sum(x["weekly"] for x in mine))]
    return [(lab, _half_up(round((row["weekly"] + extra) / 38, 6)), round(row["weekly"] + extra, 2)) for lab, extra in opts]


def ordinary_note(a: dict, row: dict) -> str:
    """Level page line: the rate once the allowance everyone gets is added."""
    ords = ordinary_rates(a, row)
    if not ords:
        return ""
    if a["slug"] == "construction":
        rates = ", or ".join(f"<strong>${h:.2f} an hour</strong> (${casual(h):.2f} casual) in {lab}" for lab, h, _ in ords)
        return f"<p>Everyone also gets an industry allowance on top. With it, this level is at least {rates}.</p>"
    lab, h, _ = ords[0]
    return f"<p>Everyone at this grade also gets the {lab}. With that, the rate is at least <strong>${h:.2f} an hour</strong> (${casual(h):.2f} casual).</p>"


def ordinary_section(a: dict) -> str:
    """Table of ordinary hourly rates (minimum + the allowances everyone gets) for the award page."""
    rows = [(r, ordinary_rates(a, r)) for r in a["tables"][0]["rows"]]
    if not rows or not all(o for _, o in rows):
        return ""
    allow = a["ord_allow"]
    if a["slug"] == "construction":
        why = f'${allow[0]["weekly"]:.2f} a week in general building, civil and engineering construction, or ${allow[1]["weekly"]:.2f} in residential building (clause 22)'
        heads = "<th>General, civil, engineering</th><th>Residential</th>"
    else:
        why = f'${allow[0]["weekly"]:.2f} a week, plus a ${allow[1]["weekly"]:.2f} a week tool allowance from grade {allow[1]["from"]} (clause 18.3)'
        heads = "<th>Hourly</th>"
    body = "".join(f'<tr><td>{esc(clean_name(r["name"]))}</td>' + "".join(f"<td><strong>${h:.2f}</strong><br><small class='muted'>${casual(h):.2f} casual</small></td>" for _, h, _ in o) + "</tr>" for r, o in rows)
    return (f'<section id="ordinary"><h2>Hourly rate with the industry allowance</h2><p>Everyone under this award also gets an industry allowance: {why}. '
            f'It is part of the "ordinary hourly rate", so overtime, weekend and casual pay are worked out on these higher rates. Some workers get more allowances on top, such as leading hands.</p>'
            f'<div class="tablewrap"><table class="result award pen"><thead><tr><th>Classification</th>{heads}</tr></thead><tbody>{body}</tbody></table></div></section>')


def pen_stream(a: dict, label: str) -> str:
    """Which clause_pen override a classification falls under ("" for none), from its full label."""
    low = label.lower()
    if a["slug"] == "schads":
        return "sacs" if "social and community services" in low else ""
    if a["slug"] == "nurses":
        return "rn45" if re.search(r"registered nurse level [45]\b", low) else ""
    return ""


PEN_NOTES = {
    "schads": "Overtime moves to double time after 3 hours for full-time social and community services and crisis accommodation staff, and after 2 hours for disability services, home care, day care and all part-time staff. "
              "The award doesn't say how the casual loading applies to overtime, so we leave casual overtime blank. Sleepovers, broken shifts and 24-hour care have their own rules (clause 25).",
    "nurses": "Registered nurse levels 4 and 5 don't get the shift loadings or overtime rates.",
    "aged-care": "On a public holiday, full-time and part-time staff can choose extra annual leave instead of the extra 150%. Saturday overtime is 200% for full-time staff. "
                 "For part-time and casual staff it depends on why the hours are overtime (clause 25.1), so we leave it blank.",
    "childcare": "The Saturday rate is for shiftworkers rostered to work ordinary hours. For other staff, Saturday work is overtime. "
                 "The award doesn't print casual rates for weekends and public holidays, so we leave them blank.",
    "clubs": "Maintenance and horticultural staff have different Saturday and Sunday rates (clause 24.2). The award doesn't say how the casual loading applies to overtime, so we leave casual overtime blank.",
    "electrical": "Day workers' ordinary hours are Monday to Friday, so Saturday work is overtime for them; the Saturday rate is for shiftworkers. "
                  "Continuous shiftworkers get 200% for all overtime and for public holiday shifts (250% if casual). Special allowances, such as multistorey, are extra.",
    "construction": "Saturday overtime is double time for all work after 12 noon, and 250% on the Saturday after Good Friday. "
                    "Building and engineering shift rates are for 5 shifts Monday to Friday: 150% if the shift starts from 1pm to before 4.30am, 125% if it starts from 4.30am to before 6am or 11am to before 1pm. "
                    "The award doesn't say how the casual loading applies to shift rates, so we leave them blank. Daily hire workers have a higher hourly rate, and civil shifts that don't run 5 in a row pay 150%.",
    "horticulture": "For full-time and part-time staff, Saturday and Sunday work is usually overtime. In harvest period, up to 5 hours of Sunday overtime within the first 8 overtime hours of the week is paid at 150%, not 200%. "
                    "Casuals get 175% after 12 hours in a day or engagement, or 304 ordinary hours over 8 weeks. Piece rates have their own rules (clause 15.2).",
    "storage": "Shift rates are for shiftworkers. The award doesn't print casual overtime rates for Sundays and public holidays, so we leave them blank.",
}


def pen_rows(pen: dict) -> list[tuple[str, float | None, float | None, float]]:
    """(label, full/part-time % (None: casual only), casual % or None, $ an hour on top) for each rate in a penalty_multipliers result."""
    out = [(b["lab"], b["perm"], b["casual"], b["add"]) for b in pen.get("bands", [])]
    o1, s1 = pen.get("ot1") or {}, pen.get("otsat") or {}
    hrs = f'{o1.get("hrs")} hours'
    ot1 = f"Overtime, first {hrs}" if o1.get("hrs") else "Overtime, Monday to Saturday"  # Horticulture: one rate, no tiers
    if o1.get("alt"):
        hrs += f' ({o1["alt"]})'
    for k, lab in (("sat", "Saturday"), ("sun", "Sunday"), ("ph", "Public holiday"), ("ot1", ot1), ("ot2", f"Overtime, after {hrs}"),
                   ("otsat", f'Saturday overtime, first {s1["hrs"]} hours' if s1.get("hrs") else "Saturday overtime (full time)" if "pt" in s1 else "Saturday overtime"),
                   ("otsat2", f'Saturday overtime, after {s1.get("hrs")} hours'), ("otsun", "Sunday overtime"), ("otph", "Public holiday overtime")):
        if pen.get(k):
            out.append((lab, pen[k]["perm"], pen[k]["casual"], 0.0))
    return out


def pen_table_html(pen: dict, hourly: float | None = None, on_casual_rate: bool = False) -> str:
    """Penalty rates as a table: the award's %, plus dollars an hour when a base rate is given. on_casual_rate: the
    award applies its weekend, holiday and overtime % to the (rounded) casual hourly rate, as in the Nurses Award."""
    def cell(pct, add, on_cas=False, casual_only=False):
        if casual_only:
            return "–"
        if pct is None:
            return "check award"
        txt = f"{pct:g}%" + (f" + ${add:.2f}" if add else "")
        if not hourly:
            return txt
        rate = casual(hourly) * pct / 125 if on_cas else hourly * pct / 100
        return f"<strong>${_half_up(round(rate + add, 6)):.2f}</strong><br><small class='muted'>{txt}</small>"
    shifts = len(pen.get("bands", []))  # shift loadings come first and are worked out on the minimum rate
    rows = "".join(f"<tr><th>{esc(lab)}</th><td>{cell(p, add, casual_only=p is None)}</td><td>{cell(c, add, on_casual_rate and i >= shifts)}</td></tr>"
                   for i, (lab, p, c, add) in enumerate(pen_rows(pen)))
    return ('<div class="tablewrap"><table class="result award pen"><thead><tr><th>When</th><th>Full or part time</th><th>Casual</th></tr></thead>'
            f"<tbody>{rows}</tbody></table></div>") if rows else ""


def level_pen_section(a: dict, row: dict, label: str, up: str) -> str:
    pen = penalty_multipliers(a, level_no(row["name"]), pen_stream(a, label))
    ords = ordinary_rates(a, row)
    base = ords[0][1] if ords else row["hourly"]
    table = pen_table_html(pen, base, on_casual_rate=a["slug"] == "nurses")
    if not table:
        return ""
    pt = f' Part-time staff get a {pen["pt_add"]:g}% allowance on top.' if pen.get("pt_add") else ""
    note = f' {esc(PEN_NOTES[a["slug"]])}' if a["slug"] in PEN_NOTES else ""
    how = f"Worked out from the ${row['hourly']:.2f} minimum rate and the award's percentages."
    if ords:
        how = (f"Worked out from the ${base:.2f} ordinary hourly rate: the ${row['hourly']:.2f} minimum plus the "
               + (f"industry allowance for {ords[0][0]} construction. Residential building has a smaller allowance, so the base there is ${ords[1][1]:.2f}."
                  if a["slug"] == "construction" else f"{ords[0][0]} everyone at this grade gets."))
    return (f'<section id="penalty"><h2>Weekend, public holiday and overtime pay an hour</h2>{table}'
            f'<p class="small muted">{how} Casual rates include the 25% loading where the award sets them. '
            f'{"Other all-purpose" if ords else "All-purpose"} allowances, if you get any, are added first.{pt}{note} Got a payslip? <a href="{up}tools/payslip-checker.html?award={a["slug"]}">Check it</a>.</p></section>')


def payslip_rows(a: dict) -> list[tuple[dict, str, int | None]]:
    """(row, name, level number) offered in the payslip checker. Awards whose classifications are spread over several
    tables (SCHADS, Nurses, Aged care) list them all by full name; the others list their main table."""
    if a["slug"] in LEVEL_TABLES:
        out = [(r, lab.removeprefix("SCHADS "), level_no(lab)) for r, lab, _ in level_rows(a)]
        if a["slug"] == "aged-care":  # general levels 4-7 have a second, higher rate
            at = next((i for i, x in enumerate(out) if "direct care" in x[1]), len(out))
            out[at:at] = [(r, row_label(a, a["tables"][1], r) + " (most senior food services employee)", level_no(r["name"])) for r in a["tables"][1]["rows"]]
        return out
    return [(r, clean_name(r["name"])[:80], level_no(r["name"])) for t in a["tables"][:1] for r in t["rows"]]


def payslip_juniors(a: dict) -> tuple[list, list | None]:
    """Junior % by age for the payslip checker: the first junior table that applies to the award's own levels.
    Returns ([[age label, pct today], ...], allowed level numbers or None for every level)."""
    for jt in a.get("juniors") or []:
        if jt.get("per_level"):
            return [[short_age(jr["age"]), junior_pct(jt, jr, TODAY)["pct"]] for jr in jt["rows"]], jt.get("levels")
    return [], None


def _half_up(v: float) -> float:
    from decimal import Decimal, ROUND_HALF_UP
    return float(Decimal(str(v)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _app_weekly(base_weekly: float, pct: float) -> float:
    """Apprentice weekly rate as the award pay guides print it: base weekly x %, rounded half-up to the cent."""
    return _half_up(round(base_weekly * pct / 100, 6))


def _std_rate(a: dict) -> float | None:
    """The award's "standard rate" (weekly), worked back from the apprentice rows the award prints in dollars.
    Only returned when one value reproduces every printed weekly rate to the cent."""
    printed = [(r["weekly"], r["pcts"][0]) for t in a.get("apprentices") or [] if "standard" in t["base"].lower()
               for r in t["rows"] if r.get("weekly") and len(r["pcts"]) == 1]
    if not printed:
        return None
    cands = sorted({round(w / p * 100, d) for w, p in printed for d in (1, 2)})
    for c in cands:
        if all(abs(_app_weekly(c, p) - w) < 0.005 for w, p in printed):
            return c
    return None


def _named_base(a: dict, base: str) -> float | None:
    """Weekly rate of the classification an apprentice table is a % of ("minimum rate for the Electrical worker
    grade 5", "standard rate (Level 4)"), when exactly one weekly rate in the award's tables matches that name."""
    m = re.search(r"\b(level|grade)\s*(\d+)\b(?:\s*[—–-]\s*([a-z’' ]+))?", base.lower())
    if not m:
        return None
    pat = re.compile(rf"\b{m.group(1)}\s*{m.group(2)}\b(?![.\d])", re.I)
    desc = (m.group(3) or "").strip()
    hits = {r["weekly"] for t in a["tables"] for r in t["rows"] if r.get("weekly") and pat.search(r["name"])
            and (not desc or desc in r["name"].lower())}
    return hits.pop() if len(hits) == 1 else None


def _main_table_base(a: dict, name: str) -> float | None:
    """Weekly rate for a classification the award defines by pointing at its main minimum rates table ("Retail
    Employee Level 4 in Table 4", "aged care employee—general—level 4 in clause 14.1"): looked up in that table only,
    because later tables reuse the same level names."""
    m = re.search(r"\b(level|grade)\s*(\d+)\b", name.lower())
    if not m or not a.get("tables"):
        return None
    pat = re.compile(rf"\b{m.group(1)}\s*{m.group(2)}\b(?![.\d])", re.I)
    hits = {r["weekly"] for r in a["tables"][0]["rows"] if r.get("weekly") and pat.search(r["name"])}
    return hits.pop() if len(hits) == 1 else None


def apprentice_base(a: dict, base: str) -> float | None:
    """Weekly dollars behind an apprentice table's base: a named classification, or the award's "standard rate"
    (worked back from printed dollars, else from the definitions clause). None when we can't tell."""
    named = _named_base(a, base)
    if named:
        return named
    b = base.lower()
    if "standard" in b:
        std, defined = _std_rate(a), _main_table_base(a, a.get("std_def") or "")
        return None if std and defined and abs(std - defined) > 0.005 else std or defined
    # Aged care: "level 4 in clause 14.1", the first table; the second is only for the senior food services employee
    if a.get("slug") == "aged-care" and "general" in b:
        return _main_table_base(a, base)
    return None


def apprentice_rate(a: dict, t: dict, r: dict, i: int = 0) -> tuple[float, float] | None:
    """(weekly, hourly) for one apprentice row and % column: as printed, or % of the base rate."""
    if r.get("hourly") and len(t["columns"]) < 2:
        return r.get("weekly") or round(r["hourly"] * 38, 2), r["hourly"]
    bw = apprentice_base(a, t["base"])
    if not bw or i >= len(r["pcts"]):
        return None
    w = _app_weekly(bw, r["pcts"][i])
    return w, _half_up(w / 38)


_FIRST_YEAR = ("1st year", "first", "1st 6 months", "2nd 6 months")


def adult_apprentices(a: dict) -> list[dict]:
    """Adult apprentice rates (21+ at the start): [{title, clause, first, low, rows: [[stage, weekly, hourly]]}].

    Applies the award's own "whichever is the greater" rule (see awardparse.adult_apprentice_rule). Apprenticeships
    with the same rates are merged. Tables by competency stage are left out where the rule depends on the year.
    """
    printed = [t for t in current_apprentices(a) if t.get("adult")]
    if printed:
        return [{"title": "", "rows": [[r["stage"], r["weekly"], r["hourly"]] for r in t["rows"]]} for t in printed]
    rule = a.get("adult_app")
    if not rule or not a.get("tables"):
        return []
    low = min(r["weekly"] for r in a["tables"][0]["rows"])
    first = None
    if rule["first_pct"]:
        bw = apprentice_base(a, rule["first_base"])
        if not bw:
            return []
        first = _app_weekly(bw, rule["first_pct"])
    out: list[dict] = []
    for t in current_apprentices(a):
        rows = []
        for r in t["rows"]:
            if first and r["stage"].lower().startswith("stage"):
                break
            floor = first if first and r["stage"].lower().startswith(_FIRST_YEAR) else low
            normal = [apprentice_rate(a, t, r, i) for i in range(len(t["columns"]) or 1)]
            if any(n is None for n in normal) or len({max(floor, n[0]) for n in normal}) != 1:
                break  # no dollar figure, or it depends on Year 12: don't guess
            w = max(floor, normal[0][0])
            rows.append([r["stage"], w, _half_up(w / 38)])
        if len(rows) != len(t["rows"]):
            continue
        title_ = re.sub(r"^(?:Minimum rates for )?junior apprentices?\s*—\s*", "", _app_title(t), flags=re.I)
        title_ = title_[:1].upper() + title_[1:]
        same = next((o for o in out if all(x[1:] == y[1:] and x[0] == y[0] for x, y in zip(o["rows"], rows))), None)
        if same:
            if len(rows) > len(same["rows"]):
                same["rows"] = rows
            if title_ not in same["titles"]:
                same["titles"].append(title_)
        else:
            out.append({"titles": [title_], "rows": rows})
    return [{"title": "" if len(out) == 1 else " / ".join(o["titles"]), "rows": o["rows"]} for o in out]


def current_apprentices(a: dict) -> list[dict]:
    """Apprentice tables without ones a later table replaces for newer starters (Aged care gardening: 2014 starters,
    then "on or after 1 January 2015"), so nobody is shown an old percentage."""
    ts = a.get("apprentices") or []
    return [t for i, t in enumerate(ts)
            if not any(_app_title(t) == _app_title(n) and "started on or after" in n["title"] and "started on or after" not in t["title"]
                       for n in ts[i + 1:])]


def _app_title(t: dict) -> str:
    title_ = re.sub(r"\s*\((?:nominal term|started on or after[^)]*|start january[^)]*)\)", "", t["title"], flags=re.I).strip()
    return re.sub(r"\s+minimum rates\b", "", title_)


def payslip_apprentices(a: dict) -> list:
    """Apprentice base rates for the payslip checker: [[label, hourly], ...]. Uses the dollars the award prints, or
    the award's % of a base rate where that base can be found in the award itself (its printed standard rate, or a
    uniquely named classification). Tables we can't put a dollar figure on are left out."""
    out = []

    def add(lab: str, h: float) -> None:
        if not any(o[0] == lab[:110] for o in out):
            out.append([lab[:110], h])

    for t in current_apprentices(a):
        if t.get("adult"):
            continue
        for r in t["rows"]:
            for i, col in enumerate(t["columns"] or [""]):
                rate = apprentice_rate(a, t, r, i)
                if rate:
                    add(f"{_app_title(t)}: {r['stage']}" + (f" ({col[:1].lower() + col[1:]})" if col else ""), rate[1])
    for g in adult_apprentices(a):
        for stage, _, h in g["rows"]:
            add("Adult apprentice (21+ at start)" + (f", {g['title']}" if g["title"] else "") + f": {stage}", h)
    return out


def payslip_data(data: list[dict]) -> list[dict]:
    """Compact award data for the payslip checker (embedded in the page).
    levels: [name, hourly, weekly, index into pens, level number]; pens: penalty rates per distinct level group."""
    res = []
    for a in data:
        rows = [x for x in payslip_rows(a) if x[0].get("hourly")]
        if not rows:
            continue
        pens: list[dict] = []
        levels = []
        for r, name, lv in rows:
            p = penalty_multipliers(a, lv, pen_stream(a, name))
            if p not in pens:
                pens.append(p)
            ords = ordinary_rates(a, r)
            if ords:  # the award's pay floor includes these allowances, so check against it
                levels += [[name + (f", {lab}" if len(ords) > 1 else ""), h, w, pens.index(p), lv] for lab, h, w in ords]
            else:
                levels.append([name, r["hourly"], r.get("weekly") or round(r["hourly"] * 38, 2), pens.index(p), lv])
        jun, jlv = payslip_juniors(a)
        res.append({"slug": a["slug"], "short": a["short"], "name": a["name"], "source": a["source"], "fetched": a["fetched"],
                    "levels": levels, "pen": penalty_multipliers(a), "pens": pens, "jun": jun, "jlv": jlv,
                    "app": payslip_apprentices(a), "note": PEN_NOTES.get(a["slug"], ""),
                    "allow": bool(a.get("ord_allow"))})
    return res


def payslip_page(data: list[dict], page, ad_slot, cross_sell) -> str:
    up = "../"
    pd = payslip_data(data)
    opts = "".join(f'<option value="{i}">{esc(a["short"])}</option>' for i, a in enumerate(pd))
    hr = "".join(f'<div class="hr-row" id="r_{k}"><span id="l_{k}">{lab}</span><input id="h_{k}" type="number" inputmode="decimal" step="any" min="0" value="{h}" aria-label="{lab} hours"><span>hrs at</span><input id="m_{k}" type="number" inputmode="decimal" step="any" value="{m}" data-add="0" aria-label="{lab} rate %"><span>%</span></div>'
                 for k, lab, h, m in [("ord", "Weekday ordinary", 30, 100), ("b0", "Weekday evening", 0, ""), ("b1", "Weekday night", 0, ""), ("b2", "Other shift", 0, ""), ("b3", "Other shift", 0, ""),
                                      ("sat", "Saturday", 0, ""), ("sun", "Sunday", 0, ""), ("ph", "Public holiday", 0, ""),
                                      ("ot1", "Overtime (first hours)", 0, ""), ("ot2", "Overtime (after that)", 0, ""),
                                      ("otsat", "Saturday overtime", 0, ""), ("otsat2", "Saturday overtime (after that)", 0, ""),
                                      ("otsun", "Sunday overtime", 0, ""), ("otph", "Public holiday overtime", 0, ""), ("oth", "Other (shift loading)", 0, "")])
    with_pen = ", ".join(a["short"] for a in pd if any(p.get(k) for p in a["pens"] for k in ("sat", "sun", "ph")))
    with_ot = ", ".join(a["short"] for a in pd if any(p.get("ot1") for p in a["pens"]))
    with_otsun = ", ".join(a["short"] for a in pd if any(p.get("otsun") or p.get("otph") for p in a["pens"]))
    with_pt = ", ".join(a["short"] for a in pd if any(p.get("pt_add") for p in a["pens"]))
    with_band = ", ".join(a["short"] for a in pd if any(p.get("bands") for p in a["pens"]))
    with_jun = ", ".join(a["short"] for a in pd if a["jun"])
    with_app = ", ".join(a["short"] for a in pd if a["app"])
    with_otsat = ", ".join(a["short"] for a in pd if any(p.get("otsat") for p in a["pens"]))
    body = f"""<p class="crumbs"><a href="{up}index.html">Calculator</a> › <a href="{up}tools/index.html">Work tools</a> › Payslip checker</p>
<article><h1>Payslip checker: am I being underpaid?</h1>
<p class="lead">Pick your award and level, enter the hours on your payslip, then the gross pay, tax withheld and super it shows. We compare it with the award minimum, an estimate of tax withheld and the 12% super guarantee. Nothing you type leaves your device.</p>
<form class="calc tool" data-tool="payslip" onsubmit="return false">
<div class="row"><label class="field"><span>Award</span><select id="award">{opts}</select></label>
<label class="field"><span>Level</span><select id="level"></select></label>
<label class="field"><span>Employment</span><select id="emp"><option value="perm">Full time</option><option value="pt">Part time</option><option value="casual">Casual</option></select></label>
<label class="field"><span>Pay period</span><select id="weeks"><option value="1">Weekly</option><option value="2">Fortnightly</option></select></label></div>
<div class="row"><label class="field" id="age-field"><span>Age</span><select id="age"><option value="">21 or older</option></select><small id="age-note"></small></label>
<label class="field" id="app-field"><span>Apprentice</span><select id="app"><option value="">Not an apprentice</option></select><small id="app-note"></small></label>
<label class="field"><span>Base hourly rate ($)</span><input id="base" type="number" inputmode="decimal" step="any" value=""><small>Award minimum for the level, age or apprentice year. You can type your own.</small></label></div>
<h3>Hours on the payslip</h3>
<p class="small muted">Rates are % of the base rate. Casual rates include the 25% loading. We fill in evening, shift, weekend, public holiday and overtime rates where the award is clear; a blank rate means check your award and type it in. Some evening rates add a fixed amount per hour, shown in the row name.</p>
<div class="grid-hours">{hr}</div>
<h3>What the payslip says</h3>
<div class="row"><label class="field"><span>Gross pay ($)</span><input id="gross" type="number" inputmode="decimal" step="any" value=""></label>
<label class="field"><span>Tax withheld ($)</span><input id="tax" type="number" inputmode="decimal" step="any" value=""></label>
<label class="field"><span>Super ($)</span><input id="super" type="number" inputmode="decimal" step="any" value=""></label>
<label class="field"><span>Tax status</span><select id="kind"><option value="resident">Resident, claiming tax-free threshold</option><option value="whm">Working holiday maker</option><option value="foreign">Foreign resident</option></select></label></div>
<div class="tool-out" aria-live="polite"></div>
</form>
<p class="small muted" id="ps-source"></p>
<h2>How the check works</h2>
<ul><li><strong>Award minimum:</strong> hours times the award's minimum hourly rate for your level, times the rate % for each kind of hour. Casual ordinary hours get the 25% casual loading. Junior rates are the award's % of the adult rate for your age, worked out the way Fair Work does it (from the weekly rate). Apprentice rates are the award's dollar rate for your year or stage (see below). For Electrical and Construction the base includes the industry allowance every worker gets (and the tool allowance from electrical grade 5). Other allowances and your actual roster rules are not included, so treat a small gap as a reason to check, not proof.</li>
<li><strong>Overtime:</strong> enter weekday overtime split into the first hours and the rest (the award says how many hours count as "first", usually 2 or 3 a day). Overtime on a Sunday or public holiday has its own rows, because it usually pays 200% and 250%. A few awards also set their own Saturday overtime rate (Hospitality: 200% for all weekend overtime; Restaurants: 175% for the first 2 hours on a Saturday, then 200%), and those awards show a Saturday overtime row.</li>
<li><strong>Apprentices:</strong> pick your apprenticeship and year to use the award's apprentice rate as the base. Penalty and overtime percentages then apply to that rate. We list a stage only where the award prints the dollar rate, or where its percentage is of a rate the award itself names (for example "the minimum rate for the Electrical worker grade 5"); or of the "standard rate" it defines; worked out as that weekly rate times the %, rounded to the cent, divided by 38. If you were 21 or older when you started, pick the "Adult apprentice" option. Electrical and construction apprentices get allowances on top. School-based apprentices can have different rates, so check the award.</li>
<li><strong>Part time:</strong> most awards pay part-time staff the full-time rates. A few, like Cleaning, give part-time staff an allowance on top (15% in the Cleaning award's table): pick "Part time" there and we use the award's part-time column.</li>
<li><strong>Tax withheld:</strong> a rough estimate from yearly tax on this pay repeated all year. Your employer uses the ATO withholding schedules, which round differently, so a gap of a few dollars is normal. For the exact figure use the <a href="https://www.ato.gov.au/calculators-and-tools/tax-withheld-calculator">ATO tax withheld calculator</a>.</li>
<li><strong>Super:</strong> 12% of ordinary time earnings. Penalty rates for ordinary hours count; overtime doesn't (ATO list of <a href="https://www.ato.gov.au/businesses-and-organisations/super-for-employers/paying-super-contributions/how-much-super-to-pay/list-of-payments-that-are-ordinary-time-earnings">payments that are ordinary time earnings</a>).</li></ul>
<p>Filled in automatically from the award's tables and clauses: weekend and public holiday rates for {esc(with_pen) or "none yet"}; evening and night rates for {esc(with_band) or "none yet"}; weekday overtime for {esc(with_ot) or "none yet"}; Sunday and public holiday overtime for {esc(with_otsun) or "none yet"}; Saturday overtime for {esc(with_otsat) or "none yet"}; apprentice rates for {esc(with_app) or "none yet"}; part-time rates for {esc(with_pt) or "none yet"}; junior rates by age for {esc(with_jun) or "none yet"}. For other awards, find the rates on your <a href="{up}pay-rates/index.html">award page</a> or use the <a href="https://calculate.fairwork.gov.au/">Fair Work pay calculator</a>.</p>
<h2>If your pay looks short</h2>
<p>Check your award level and hours first, then raise it with your employer in writing. The <a href="https://www.fairwork.gov.au/pay-and-wages/paying-wages/pay-slips">Fair Work Ombudsman</a> explains what a payslip must show and can help for free, whatever your visa. This page is general information, not legal or tax advice.</p>
</article>
<script>window.PAYSLIP={json.dumps(pd, separators=(",", ":"))};</script>
{ad_slot()}{cross_sell(up)}"""
    return page("tools/payslip-checker.html", "Payslip checker: am I being paid the award rate?",
                "Check your Australian payslip against your award's minimum pay, penalty rates, tax withheld and 12% super. Free, private, covers 20 awards.", body, up)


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
    out["tools/payslip-checker.html"] = payslip_page(data, page, ad_slot, cross_sell)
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
