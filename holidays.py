"""Public holiday pages: a hub with the Christmas/New Year table and a public holiday pay calculator,
plus one page per state/territory listing the rest of this year and next year.

Dates come from holidays.json (copied from the Fair Work Ombudsman's yearly lists). Penalty
percentages come from awards.json via awards.penalty_multipliers (awards with a plain table or clause)."""
from __future__ import annotations

import json
from datetime import date
from html import escape as esc
from pathlib import Path

import awards
import tools

HERE = Path(__file__).resolve().parent
HOL = json.loads((HERE / "holidays.json").read_text(encoding="utf-8"))
STATES = HOL["states"]  # code -> [name, slug]


def fmt_day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.strftime('%a')} {d.day} {d.strftime('%b %Y')}"


def holidays_from(code: str, today: date) -> list[tuple[str, str, str]]:
    """Every listed holiday for a state on or after today, oldest first."""
    rows = []
    for y in sorted(HOL["years"]):
        for iso, name, note in HOL["years"][y].get(code, []):
            if date.fromisoformat(iso) >= today:
                rows.append((iso, name, note))
    return rows


def next_holiday(code: str, today: date):
    rows = holidays_from(code, today)
    return rows[0] if rows else None


def ph_awards() -> list[dict]:
    """Awards whose public holiday % is read safely from the award table, with their lowest adult hourly rate."""
    p = HERE / "awards.json"
    if not p.exists():
        return []
    res = []
    for a in awards.payslip_data(json.loads(p.read_text(encoding="utf-8"))["awards"]):
        ph = a["pen"].get("ph")
        if ph and a["levels"]:
            low = min(a["levels"], key=lambda x: x[1]) if a["slug"] == "construction" else a["levels"][0]  # listed highest first
            res.append({"slug": a["slug"], "short": a["short"], "name": a["name"], "source": a["source"],
                        "level": low[0], "base": low[1], "perm": ph["perm"], "casual": ph["casual"]})
    return res


def examples_table(rows: list[dict], up: str) -> str:
    if not rows:
        return ""
    body = ""
    for a in rows:
        perm = a["base"] * a["perm"] / 100
        cas = a["base"] * a["casual"] / 100 if a["casual"] else None
        body += (f'<tr><th><a href="{up}pay-rates/{a["slug"]}.html">{esc(a["short"])}</a><br><span class="small muted">{esc(a["level"])}</span></th>'
                 f'<td>{a["perm"]:g}%<br>{tools.money2(perm)}/hr</td><td>{(f"{a["casual"]:g}%<br>{tools.money2(cas)}/hr") if cas else "check award"}</td>'
                 f'<td>{tools.money2(perm * 8)}</td></tr>')
    return ('<div class="tablewrap"><table><thead><tr><th>Award (lowest adult level)</th><th>Full or part time</th><th>Casual</th><th>8-hour shift, full time</th></tr></thead>'
            f'<tbody>{body}</tbody></table></div>'
            '<p class="small muted">Percentages are of the base hourly rate, read from each award\'s penalty rates for ordinary hours. '
            'Higher levels earn more. Some awards set different rates for overtime, nights or certain roles: check your award page.</p>')


def calculator(rows: list[dict]) -> str:
    opts = "".join(f'<option value="{i}">{esc(a["short"])}</option>' for i, a in enumerate(rows))
    data = json.dumps([[a["short"], a["base"], a["perm"], a["casual"]] for a in rows]).replace("</", "<\\/")
    return (f"<script>window.PH_AWARDS={data};</script>"
            + tools.tool_box("phpay", '<div class="row">'
                             + f'<label class="field"><span>Award</span><select id="award">{opts}<option value="-1">Other award or agreement</option></select></label>'
                             + '<label class="field"><span>Employment</span><select id="emp"><option value="perm">Full or part time</option><option value="casual">Casual</option></select></label>'
                             + tools.field("base", "Base hourly rate ($)", f"{rows[0]['base']:.2f}" if rows else f"{tools.MW['hourly']:.2f}", "Your permanent rate, without casual loading")
                             + tools.field("hours", "Hours you work on the day", 8)
                             + tools.field("pct", "Public holiday rate (% of base)", f"{rows[0]['perm']:g}" if rows else 250, "Filled in from the award where we can")
                             + '</div>'))


def rights_section(up: str) -> str:
    return f"""<h2>Your rights on a public holiday</h2>
<ul><li><strong>You can take the day off.</strong> All employees have a right to be absent from work on a public holiday.</li>
<li><strong>Paid if you'd normally work that day.</strong> Full-time and part-time employees who normally work on the day are paid their base rate for the ordinary hours they would have worked. Loadings, penalty rates, overtime and bonuses aren't included. A part-timer isn't paid for a holiday that falls on a day they don't usually work.</li>
<li><strong>Casuals</strong> aren't paid for a public holiday they don't work. If they work it, they get the award's casual public holiday rate.</li>
<li><strong>On annual or sick leave?</strong> You're paid for the public holiday and it isn't taken off your leave balance. On unpaid leave, you aren't paid for it.</li>
<li><strong>Asked to work?</strong> Your employer can ask, but the request has to be reasonable, and you can refuse if it isn't or if you have reasonable grounds. Things that count include your caring responsibilities, whether you're full time, part time or casual, how much notice you got, whether you expected to be asked, and the penalty pay offered.</li>
<li><strong>Working it pays more.</strong> Most awards pay 225% to 275% of the base rate on public holidays. Check yours on your <a href="{up}pay-rates/index.html">award page</a>, or check a payslip with the <a href="{up}tools/payslip-checker.html">payslip checker</a>.</li></ul>"""


def hub(page, ad_slot, cross_sell, today: date) -> str:
    up = "../"
    rows = ph_awards()
    xmas_from = date(today.year if today.month >= 7 else today.year - 1, 12, 24)
    xmas_to = date(xmas_from.year + 1, 1, 1)
    xhead, xbody = "", ""
    for code, (name, slug) in STATES.items():
        hs = [h for y in HOL["years"].values() for h in y.get(code, []) if xmas_from <= date.fromisoformat(h[0]) <= xmas_to]
        hs.sort()
        xbody += (f'<tr><th><a href="{slug}.html">{esc(code)}</a></th><td>' + "<br>".join(
            f'{fmt_day(i)[:-5]}: {esc(n)}{f" <span class=small>({esc(t)})</span>" if t else ""}' for i, n, t in hs) + "</td></tr>")
    xmas = (f'<h2>Christmas and New Year {xmas_from.year}-{str(xmas_to.year)[2:]} public holidays</h2>'
            '<div class="tablewrap"><table><thead><tr><th>State</th><th>Public holidays</th></tr></thead>'
            f'<tbody>{xbody}</tbody></table></div>') if today <= xmas_to and "Christmas" in xbody else ""
    cards = ""
    for code, (name, slug) in STATES.items():
        nh = next_holiday(code, today)
        nxt = f"Next: {esc(nh[1])}, {fmt_day(nh[0])}" if nh else "See the full list"
        cards += f'<a class="card" href="{slug}.html"><strong>{esc(name)} public holidays</strong><span>{nxt}</span><em>All dates →</em></a>'
    years = "-".join(sorted(HOL["years"]))
    body = f"""<p class="crumbs"><a href="{up}index.html">Calculator</a> › Public holidays</p>
<article><h1>Public holidays {years} in every state, and what you get paid</h1>
<p class="lead">Every Australian public holiday by state and territory for {years}, what you're paid if you work or take the day off, and a calculator for public holiday pay.</p>
{xmas}
<h2>Public holidays by state</h2><div class="cards">{cards}</div>
<h2>Public holiday pay calculator</h2>
<p>Pick your award to fill in the public holiday rate, or type the rate from your award or agreement.</p>
{calculator(rows)}
<h2>What a public holiday pays under common awards</h2>
{examples_table(rows, up)}
{rights_section(up)}
<p class="small muted">General information only. Dates are the state and territory lists published by the Fair Work Ombudsman (checked {esc(HOL["checked"])}); regional and local holidays may also apply. Your award, enterprise agreement or contract may give more.</p>
{tools.sources(HOL["sources"])}</article>
{ad_slot()}{cross_sell(up)}"""
    return page("public-holidays/index.html", f"Public holidays {years} by state, and public holiday pay",
                f"Every public holiday in NSW, VIC, QLD, WA, SA, TAS, ACT and NT for {years}, plus a public holiday pay calculator and award penalty rates.", body, up)


def state_page(code: str, page, ad_slot, cross_sell, today: date) -> tuple[str, str]:
    up = "../"
    name, slug = STATES[code]
    sections = ""
    for y in sorted(HOL["years"]):
        hs = [h for h in HOL["years"][y].get(code, []) if date.fromisoformat(h[0]) >= today]
        tbc = HOL.get("tbc", {}).get(y, {}).get(code)
        if not hs and not tbc:
            continue
        trs = "".join(f'<tr><td>{fmt_day(i)}</td><td>{esc(n)}</td><td class="small">{esc(t)}</td></tr>' for i, n, t in hs)
        if tbc:
            trs += f'<tr><td>To be confirmed</td><td>{esc(tbc)}</td><td></td></tr>'
        head = f"Rest of {y}" if int(y) == today.year and any(date.fromisoformat(h[0]).year == int(y) for h in HOL["years"][y].get(code, []) if date.fromisoformat(h[0]) < today) else y
        sections += (f'<h2>{esc(name)} public holidays {esc(head)}</h2><div class="tablewrap"><table><thead><tr><th>Date</th><th>Holiday</th><th>Notes</th></tr></thead>'
                     f'<tbody>{trs}</tbody></table></div>')
    nh = next_holiday(code, today)
    lead = f"The next public holiday in {esc(name)} is {esc(nh[1])} on {fmt_day(nh[0])}." if nh else ""
    years = "-".join(sorted(HOL["years"]))
    rows = ph_awards()
    others = " · ".join(f'<a href="{s}.html">{esc(c)}</a>' for c, (_, s) in STATES.items() if c != code)
    body = f"""<p class="crumbs"><a href="{up}index.html">Calculator</a> › <a href="index.html">Public holidays</a> › {esc(name)}</p>
<article><h1>{esc(name)} public holidays {years}</h1>
<p class="lead">{lead} Here is every public holiday in {esc(name)} ({esc(code)}), and what you get paid if you work one.</p>
{sections}
<h2>Public holiday pay calculator</h2>
{calculator(rows)}
<h2>Public holiday rates under common awards</h2>
{examples_table(rows, up)}
{rights_section(up)}
<p>Other states: {others}</p>
<p class="small muted">General information only. Dates from the Fair Work Ombudsman's national list (checked {esc(HOL["checked"])}); regional and local holidays may also apply, so check the {esc(name)} government for your area.</p>
{tools.sources(HOL["sources"][:2])}</article>
{ad_slot()}{cross_sell(up)}"""
    return (f"public-holidays/{slug}.html",
            page(f"public-holidays/{slug}.html", f"{name} ({code}) public holidays {years}: dates and holiday pay",
                 f"All {code} public holidays for {years} with dates, part-day holidays and what you're paid to work them.", body, up))


def holiday_pages(page, ad_slot, cross_sell, today: date | None = None) -> dict[str, str]:
    today = today or date.today()
    out = {"public-holidays/index.html": hub(page, ad_slot, cross_sell, today)}
    for code in STATES:
        p, html = state_page(code, page, ad_slot, cross_sell, today)
        out[p] = html
    return out
