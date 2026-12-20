#!/usr/bin/env python3
"""Pay by job: one page per common job title, gathering every award classification that names that job.

Rows come only from awards.json: either the classification's own name (e.g. "Security Officer Level 2",
"Registered nurse level 1 pay point 3") or a job listed in the award table beside a level (Hospitality,
Restaurants and Clubs list "Cook grade 2", "Kitchen attendant grade 1" and so on against each level).
No job is mapped to a level from anywhere else.
"""
from __future__ import annotations

import json
import re
from html import escape as esc
from pathlib import Path

import awards
from tax import calculate

HERE = Path(__file__).resolve().parent
FIND_AWARD = "https://services.fairwork.gov.au/find-my-award"

# Selector: (award slug, table indices or None for all, kind, regex). kind "item" matches one job in the row's
# detail list; kind "label" matches the classification's own page label (awards.row_label).
JOBS = [
    dict(slug="chef-cook", title="Chef and cook", plural="chefs and cooks",
         note="The awards call this job \"cook\". Grades marked tradesperson are for trade-qualified cooks (chefs).",
         sel=[("hospitality", (0,), "item", r"^Cook\b"), ("restaurant", (0,), "item", r"^Cook\b"), ("clubs", (0,), "item", r"^Cook\b")]),
    dict(slug="kitchen-hand", title="Kitchen hand", plural="kitchen hands",
         note="The awards call this job \"kitchen attendant\".",
         sel=[("hospitality", (0,), "item", r"^Kitchen attendant"), ("restaurant", (0,), "item", r"^Kitchen attendant"),
              ("clubs", (0,), "item", r"^Kitchen attendant")]),
    dict(slug="waiter-bar-staff", title="Waiter, bar and cafe staff", plural="waiters, bar staff and baristas",
         note="The awards call this job \"food and beverage attendant\" (in clubs, \"food and beverage and gaming attendant\" at some grades).",
         sel=[("hospitality", (0,), "item", r"^Food and beverage"), ("restaurant", (0,), "item", r"^Food and beverage"),
              ("clubs", (0,), "item", r"^Food and beverage")]),
    dict(slug="hotel-front-office", title="Hotel front office and reception", plural="hotel and club front office staff",
         note="The awards call this job \"front office\".",
         sel=[("hospitality", (0,), "item", r"^Front office"), ("clubs", (0,), "item", r"^Front office")]),
    dict(slug="receptionist-admin", title="Receptionist and office admin", plural="receptionists, admin and clerical staff",
         note="Office workers in most private businesses are covered by the Clerks award. Hotels, restaurants and clubs list their own \"clerical\" grades.",
         sel=[("clerks", None, "label", r"."), ("hospitality", (0,), "item", r"^Clerical"), ("restaurant", (0,), "item", r"^Clerical"),
              ("clubs", (0,), "item", r"^Clerical")]),
    dict(slug="security-officer", title="Security officer", plural="security officers",
         note="Security firms use the Security award. Hotels, restaurants and clubs that employ their own door staff list security grades in their awards.",
         sel=[("security", None, "label", r"."), ("hospitality", (0,), "item", r"security officer"),
              ("restaurant", (0,), "item", r"security officer"), ("clubs", (0,), "item", r"security officer")]),
    dict(slug="cleaner", title="Cleaner", plural="cleaners",
         note="The Cleaning award covers cleaners employed by cleaning contractors.",
         sel=[("cleaning", None, "label", r".")]),
    dict(slug="storeperson-warehouse", title="Storeperson and warehouse worker", plural="storepersons and warehouse workers",
         note="Which award applies depends on the business: storage and wholesale, road transport distribution centres, or a hotel, restaurant or club's own store.",
         sel=[("storage", None, "label", r"^Storeworker"), ("transport", (1,), "label", r"."),
              ("hospitality", (0,), "item", r"^Storeperson"), ("restaurant", (0,), "item", r"^Storeperson"), ("clubs", (0,), "item", r"^Storeperson")]),
    dict(slug="forklift-driver", title="Forklift driver", plural="forklift drivers",
         note="Only awards that name forklift drivers in their pay table are shown. In other industries a forklift driver's level comes from the award's classification definitions.",
         sel=[("hospitality", (0,), "item", r"^Fork-?lift driver"), ("clubs", (0,), "item", r"^Fork-?lift driver")]),
    dict(slug="registered-nurse", title="Registered nurse", plural="registered nurses",
         note="Aged care registered nurses have their own, higher rates in the Nurses award.",
         sel=[("nurses", None, "label", r"^(Aged care )?registered nurse")]),
    dict(slug="enrolled-nurse", title="Enrolled nurse", plural="enrolled nurses",
         note="Student enrolled nurse rates are included.",
         sel=[("nurses", None, "label", r"enrolled nurse")]),
    dict(slug="nurse-practitioner", title="Nurse practitioner", plural="nurse practitioners",
         note="", sel=[("nurses", None, "label", r"nurse practitioner")]),
    dict(slug="nursing-assistant", title="Nursing assistant", plural="nursing assistants",
         note="", sel=[("nurses", None, "label", r"^Nursing assistant")]),
    dict(slug="aged-care-worker", title="Aged care worker and personal carer", plural="aged care workers and personal care workers",
         note="Residential aged care uses the Aged care award (direct care stream, which includes personal care workers). Aged care in people's homes uses the SCHADS award.",
         sel=[("aged-care", (2,), "label", r"."), ("schads", None, "label", r"Home care aged care")]),
    dict(slug="home-care-disability-worker", title="Home care disability worker", plural="home care disability workers",
         note="These are the SCHADS award's home care disability rates. Disability work outside people's homes is usually in the award's social and community services stream.",
         sel=[("schads", None, "label", r"Home care disability")]),
    dict(slug="childcare-educator", title="Early childhood educator", plural="early childhood educators",
         note="Long day care, preschools and OSHC use the Childcare award. Clubs that run a creche list child care worker grades in the Clubs award.",
         sel=[("childcare", (0,), "label", r"."), ("clubs", (0,), "item", r"^Child care worker")]),
    dict(slug="pathology-collector", title="Pathology collector", plural="pathology collectors",
         note="", sel=[("health-professionals", (2,), "label", r".")]),
    dict(slug="gardener", title="Gardener", plural="gardeners at hotels and resorts",
         note="Only the Hospitality award names gardeners in its pay table.",
         sel=[("hospitality", (0,), "item", r"^Gardener")]),
    dict(slug="handyperson", title="Handyperson", plural="handypersons",
         note="", sel=[("hospitality", (0,), "item", r"^Handyperson"), ("restaurant", (0,), "item", r"^Handyperson"),
                       ("clubs", (0,), "item", r"^Handyperson")]),
]


def detail_items(detail: str) -> list[str]:
    """'Cook grade 1; Clerical grade 1' or the run-together 'Cook grade 1Clerical grade 1' -> list of jobs."""
    if not detail:
        return []
    parts = detail.split(";") if ";" in detail else re.split(r"(?<=[a-z0-9)])(?=[A-Z])", detail)
    return [p.strip() for p in parts if p.strip()]


def load() -> list[dict]:
    p = HERE / "awards.json"
    return json.loads(p.read_text(encoding="utf-8"))["awards"] if p.exists() else []


def job_rows(job: dict, data: list[dict]) -> list[dict]:
    """[{award, label, level, row, path}] in selector order."""
    by = {a["slug"]: a for a in data}
    out = []
    for slug, tables, kind, pat in job["sel"]:
        a = by.get(slug)
        if not a:
            continue
        links = {id(r): (lab, p) for r, lab, p in awards.level_rows(a)}
        for i, t in enumerate(a["tables"]):
            if tables is not None and i not in tables:
                continue
            for r in t["rows"]:
                lab = re.sub(r"\s+", " ", links.get(id(r), (awards.row_label(a, t, r), None))[0]).strip()
                path = links.get(id(r), (None, None))[1]
                if kind == "label":
                    if re.search(pat, lab, re.I):
                        out.append(dict(award=a, label=lab, level="", row=r, path=path))
                else:
                    for item in detail_items(r.get("detail", "")):
                        if re.search(pat, item, re.I):
                            out.append(dict(award=a, label=item, level=awards.level_label(a, r["name"]), row=r, path=path))
    return out


def m0(v: float) -> str:
    return f"${v:,.0f}"


def week_net(weekly: float) -> float:
    return calculate(weekly * 52, "resident")["net"] / 52


def job_page(job: dict, rows: list[dict], page, ad_slot, cross_sell) -> str:
    up = "../"
    lo = min(rows, key=lambda x: x["row"]["hourly"])["row"]
    hi = max(rows, key=lambda x: x["row"]["hourly"])["row"]
    sections, seen = [], []
    for x in rows:
        if x["award"]["slug"] not in seen:
            seen.append(x["award"]["slug"])
    for slug in seen:
        a = next(x["award"] for x in rows if x["award"]["slug"] == slug)
        trs = ""
        for x in (x for x in rows if x["award"]["slug"] == slug):
            r = x["row"]
            name = f'<a href="{up}{x["path"]}">{esc(x["label"])}</a>' if x["path"] else esc(x["label"])
            lvl = f'<br><small class="muted">{esc(x["level"])}</small>' if x["level"] else ""
            trs += (f'<tr><td>{name}{lvl}</td><td>${r["hourly"]:.2f}</td><td>${awards.casual(r["hourly"]):.2f}</td>'
                    f'<td>${r["weekly"]:,.2f}</td><td>{m0(week_net(r["weekly"]))}</td></tr>')
        sections.append(f'<h3><a href="{up}pay-rates/{a["slug"]}.html">{esc(a["name"])}</a></h3>'
                        f'<div class="tablewrap"><table class="result award"><thead><tr><th>Classification</th><th>Hourly</th>'
                        f'<th>Casual hourly</th><th>Weekly (38 hrs)</th><th>Take-home a week</th></tr></thead><tbody>{trs}</tbody></table></div>')
    award_list = [next(x["award"] for x in rows if x["award"]["slug"] == s) for s in seen]
    srcs = "; ".join(f'<a href="{esc(a["source"])}">{esc(a["name"])}</a> (checked {esc(a["fetched"])})' for a in award_list)
    first = award_list[0]
    rng = (f"<strong>${lo['hourly']:.2f}</strong> to <strong>${hi['hourly']:.2f} an hour</strong>" if hi["hourly"] != lo["hourly"]
           else f"<strong>${lo['hourly']:.2f} an hour</strong>")
    others = "".join(f'<li><a href="{j["slug"]}.html">{esc(j["title"])}</a></li>' for j in JOBS if j["slug"] != job["slug"])
    body = f"""<p class="crumbs"><a href="{up}index.html">Calculator</a> › <a href="{up}jobs/index.html">Pay by job</a> › {esc(job["title"])}</p>
<h1>{esc(job["title"])} pay rates in Australia 2026-27</h1>
<p class="lead">Award minimum pay for {esc(job["plural"])} is {rng} from 1 July 2026, depending on the award and grade. Casuals get at least ${awards.casual(lo["hourly"]):.2f} an hour with the 25% casual loading. Full time on the lowest rate, an Australian resident takes home about <strong>{m0(week_net(lo["weekly"]))} a week</strong>.</p>
{f'<p>{esc(job["note"])}</p>' if job["note"] else ""}
<div class="stats">
  <div><span>Lowest hourly</span><strong>${lo["hourly"]:.2f}</strong></div>
  <div><span>Highest hourly</span><strong>${hi["hourly"]:.2f}</strong></div>
  <div><span>Lowest casual</span><strong>${awards.casual(lo["hourly"]):.2f}</strong></div>
  <div><span>Awards</span><strong>{len(award_list)}</strong></div>
</div>
{ad_slot()}
<section><h2>Minimum pay by award and grade</h2>{"".join(sections)}
<p class="small muted">Take-home is for a full-time (38-hour) week for an Australian resident, after income tax and the Medicare levy. Working holiday makers and foreign residents pay more tax: open a classification for their figures. Super of 12% is paid on top. Weekend, night, public holiday and overtime rates are extra.</p></section>
<section><h2>Which award covers you?</h2>
<p>Your award depends on the business you work for, not only your job title, and your grade depends on your duties, skills and qualifications as defined in the award. The Fair Work Ombudsman's <a href="{FIND_AWARD}">find my award tool</a> helps you check. Enterprise agreements and contracts can pay more, never less.</p></section>
<section><h2>Check your pay</h2><ul class="list">
<li>Check a payslip against the award: <a href="{up}tools/payslip-checker.html?award={first["slug"]}">payslip checker</a></li>
<li>Weekend, night and public holiday pay: <a href="{up}tools/penalty-rates.html">penalty rates calculator</a></li>
<li>Under 21 or an apprentice? See <a href="{up}pay-rates/junior.html">junior rates</a> and <a href="{up}pay-rates/apprentice.html">apprentice rates</a></li>
<li>Your exact take-home: <a href="{up}index.html">tax calculator for every visa</a></li>
<li>Think you're underpaid? The <a href="https://www.fairwork.gov.au/contact-us">Fair Work Ombudsman</a> (13 13 94) helps for free, including visa holders.</li></ul></section>
<section><h2>Other jobs</h2><ul class="list">{others}</ul></section>
<p class="small muted">Sources: minimum rates and the job names beside each level from the {srcs}, on the Fair Work Commission award viewer; tax from <a href="https://www.ato.gov.au/tax-rates-and-codes">ATO tax rates</a>. General information only, not legal advice.</p>
{cross_sell(up)}"""
    title_ = f"{job['title']} pay rate Australia 2026-27: from ${lo['hourly']:.2f} an hour"
    desc = (f"Award minimum pay for {job['plural']} from 1 July 2026: ${lo['hourly']:.2f} to ${hi['hourly']:.2f} an hour, "
            f"casual rates and weekly take-home, by award and grade.")
    return page(f"jobs/{job['slug']}.html", title_, desc, body, up)


def jobs_index(built: list[tuple[dict, list[dict]]], page, ad_slot, cross_sell) -> str:
    up = "../"
    cards = "".join(
        f'<li><a class="card" href="{j["slug"]}.html"><strong>{esc(j["title"])}</strong>'
        f'<span>From ${min(x["row"]["hourly"] for x in rows):.2f} an hour under {len({x["award"]["slug"] for x in rows})} '
        f'award{"s" if len({x["award"]["slug"] for x in rows}) > 1 else ""}.</span><em>See rates →</em></a></li>'
        for j, rows in built)
    body = f"""<p class="crumbs"><a href="{up}index.html">Calculator</a> › Pay by job</p>
<h1>Pay rates by job in Australia 2026-27</h1>
<p class="lead">Minimum award pay for common jobs, gathered from every award that names the job in its pay table, with casual rates and weekly take-home.</p>
{ad_slot()}
<ul class="cards">{cards}</ul>
<p>Don't see your job? Browse <a href="{up}pay-rates/index.html">award pay rates by industry</a>, or use the Fair Work Ombudsman's <a href="{FIND_AWARD}">find my award tool</a>.</p>
{cross_sell(up)}"""
    return page("jobs/index.html", "Pay rates by job in Australia 2026-27: chef, nurse, cleaner, security and more",
                "Award minimum pay for common Australian jobs from 1 July 2026: hourly, casual and weekly rates and take-home pay.", body, up)


def award_jobs(slug: str, data: list[dict] | None = None) -> list[dict]:
    """Jobs with at least one row from this award (for links from award pages)."""
    data = data if data is not None else load()
    return [j for j in JOBS if any(x["award"]["slug"] == slug for x in job_rows(j, data))]


def job_pages(page, ad_slot, cross_sell) -> dict[str, str]:
    data = load()
    if not data:
        return {}
    built = [(j, rows) for j in JOBS if (rows := job_rows(j, data))]
    out = {f"jobs/{j['slug']}.html": job_page(j, rows, page, ad_slot, cross_sell) for j, rows in built}
    out["jobs/index.html"] = jobs_index(built, page, ad_slot, cross_sell)
    return out
