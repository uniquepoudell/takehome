"""Australian take-home pay engine. Mirrors static/calc.js exactly; tests check both agree."""
from __future__ import annotations

import json
from pathlib import Path

RATES = json.loads((Path(__file__).parent / "rates.json").read_text(encoding="utf-8"))

KINDS = {
    "resident": "Australian resident",
    "whm": "Working holiday maker (417/462)",
    "foreign": "Foreign resident",
}


def bracket_tax(income: float, brackets) -> float:
    tax, lower = 0.0, 0.0
    for upper, rate in brackets:
        top = income if upper is None else min(income, upper)
        if top > lower:
            tax += (top - lower) * rate
        if upper is None or income <= upper:
            break
        lower = upper
    return tax


def lito(income: float, R=None) -> float:
    p = (R or RATES)["lito"]
    if income <= p["full_to"]:
        return p["max"]
    if income <= p["mid_to"]:
        return p["max"] - (income - p["full_to"]) * 0.05
    if income <= p["zero_at"]:
        return max(0.0, p["mid_value"] - (income - p["mid_to"]) * 0.015)
    return 0.0


def medicare(income: float, R=None) -> float:
    m = (R or RATES)["medicare"]
    if income <= m["low"]:
        return 0.0
    return min(income * m["rate"], (income - m["low"]) * 0.10)


def medicare_family(taxable: float, R=None, spouse_taxable: float = 0.0, children: int = 0) -> float:
    """Medicare levy for someone with a spouse or dependent children (Medicare Levy Act 1986 s8).
    Family income = own + spouse's taxable income. At or under the family threshold (plus an amount per child) no levy;
    above it the levy is reduced by 2% of the threshold less 8% of the excess, shared between spouses by taxable income
    when the spouse also pays levy.
    Only applies when own taxable income is over the single phase-in limit (below that the single reduction applies).
    Ignores the seniors (SAPTO) thresholds and any unused reduction passed to the spouse (s8(4))."""
    R = R or RATES
    m = R["medicare"]
    single = medicare(taxable, R)
    if taxable <= m["high"] or "family" not in m:
        return single
    fam = taxable + max(0.0, spouse_taxable)
    thr = m["family"] + m["family_child"] * max(0, children)
    if fam <= thr:
        return 0.0
    red = max(0.0, m["rate"] * thr - 0.08 * (fam - thr))
    if medicare(spouse_taxable, R) > 0:  # s8(3): shared only when the spouse also pays levy
        red *= taxable / fam
    return max(0.0, single - red)


def help_repayment(income: float, R=None) -> float:
    h = (R or RATES)["help"]
    if income <= h["threshold"]:
        return 0.0
    if income <= h["band2"]:
        return (income - h["threshold"]) * h["rate1"]
    if income < h["top"]:
        return h["band2_base"] + (income - h["band2"]) * h["rate2"]
    return income * h["top_rate"]


def calculate(income: float, kind: str = "resident", has_help: bool = False) -> dict:
    """Yearly figures for a taxable income. Super is paid on top by the employer."""
    income = max(0.0, float(income))
    gross_tax = bracket_tax(income, RATES[kind])
    offset = lito(income) if kind == "resident" else 0.0
    income_tax = max(0.0, gross_tax - offset)
    levy = medicare(income) if kind == "resident" else 0.0
    loan = help_repayment(income) if has_help else 0.0
    total = income_tax + levy + loan
    return {
        "income": income,
        "income_tax": round(income_tax, 2),
        "medicare": round(levy, 2),
        "help": round(loan, 2),
        "total_tax": round(total, 2),
        "net": round(income - total, 2),
        "super": round(income * RATES["super_rate"], 2),
        "avg_rate": (total / income) if income else 0.0,
        "marginal": marginal_rate(income, kind),
    }


def marginal_rate(income: float, kind: str) -> float:
    for upper, rate in RATES[kind]:
        if upper is None or income <= upper:
            return rate
    return RATES[kind][-1][1]


def year_rates(year: str) -> dict:
    """Rates for an income year: the current year in RATES, or one in RATES['prior_years']."""
    if year == RATES["year"]:
        return RATES
    return {**RATES, **RATES["prior_years"][year], "year": year}


def refund(year: str, kind: str, gross: float, withheld: float, other_income: float = 0.0,
           work_expenses: float = 0.0, other_deductions: float = 0.0, has_help: bool = False,
           personal_super: float = 0.0, rfb: float = 0.0, resc: float = 0.0, cover: str = "all", days_uncovered: int = 0,
           family: bool = False, spouse_income: float = 0.0, children: int = 0, inv_losses: float = 0.0,
           phi_premium: float = 0.0, phi_rebate_received: float = 0.0, age: str = "u65") -> dict:
    """Tax return estimate: tax on taxable income vs tax withheld. Positive 'refund' is money back.
    From 2026-27 the ATO standard deduction (up to $1,000) is used when it beats itemised work expenses.
    Personal super contributions (with an acknowledged notice of intent) are a deduction. HELP is charged on
    repayment income (taxable + reportable fringe benefits + reportable super contributions); residents without
    private hospital cover may pay the Medicare levy surcharge (see mls).
    v3: families get the Medicare levy family reduction (spouse_income is the spouse's taxable income); a net
    investment loss lowers taxable income but is added back for HELP and MLS; the private health insurance rebate
    the person is entitled to (tier from income for MLS purposes) is squared up against the rebate already taken as
    a premium reduction; employer super in the cap check stops at the maximum super contribution base."""
    R = year_rates(year)
    income = max(0.0, gross) + max(0.0, other_income)
    std = min(R.get("standard_deduction", 0), income)
    work = max(max(0.0, work_expenses), std)
    psc = max(0.0, personal_super)
    inv = max(0.0, inv_losses)
    taxable = max(0.0, income - work - max(0.0, other_deductions) - psc - inv)
    gross_tax = bracket_tax(taxable, R[kind])
    offset = lito(taxable, R) if kind == "resident" else 0.0
    income_tax = max(0.0, gross_tax - offset)
    if kind != "resident":
        levy = 0.0
    elif family:
        levy = medicare_family(taxable, R, spouse_income, children)
    else:
        levy = medicare(taxable, R)
    rsc = max(0.0, resc) + psc
    repay_income = taxable + max(0.0, rfb) + rsc + inv
    loan = help_repayment(repay_income, R) if has_help else 0.0
    days = 365 if cover == "none" else (min(365, max(0, int(days_uncovered))) if cover == "part" else 0)
    m = mls(year, family, taxable, rfb, rsc, inv, spouse_income, children, days, age, phi_premium) if kind == "resident" else None
    surcharge = m["surcharge"] if m else 0.0
    phi_adjust = round(m["rebate"] - max(0.0, phi_rebate_received), 2) if m and phi_premium > 0 else 0.0
    total = income_tax + levy + loan + surcharge - phi_adjust
    cap = R.get("concessional_cap") or R["super_caps"]["concessional"]
    mcb = R.get("max_contribution_base") or R["super_caps"]["max_contribution_base"]
    cc = round(min(max(0.0, gross), mcb) * R["super_rate"] + rsc, 2)
    return {"taxable": round(taxable, 2), "work_deduction": round(work, 2), "used_standard": std > max(0.0, work_expenses),
            "income_tax": round(income_tax, 2), "medicare": round(levy, 2), "help": round(loan, 2),
            "repayment_income": round(repay_income, 2), "mls": surcharge, "mls_tier": m["tier"] if m else 0,
            "concessional": cc, "cap": cap, "over_cap": cc > cap,
            "phi_entitled": m["rebate"] if m and phi_premium > 0 else 0.0, "phi_adjust": phi_adjust,
            "total": round(total, 2), "refund": round(withheld - total, 2)}


def mls(year: str, family: bool, taxable: float, rfb: float = 0.0, super_contrib: float = 0.0, inv_losses: float = 0.0,
        spouse_income: float = 0.0, children: int = 0, days_uncovered: int = 365, age: str = "u65", premium: float = 0.0) -> dict:
    """Medicare levy surcharge and private health insurance rebate tier (ATO MLS + rebate pages).
    Income for MLS purposes = taxable income + reportable fringe benefits + reportable super + net investment losses
    (plus spouse's for families). MLS % applies to taxable income + reportable fringe benefits, for the days without
    appropriate hospital cover. A family member whose own MLS income is at or under the Medicare levy low-income
    threshold pays no MLS. The rebate % for the year blends July-March (9 months) and April-June (3 months)."""
    M = RATES["mls"]
    Y = M["years"][year]
    own = max(0.0, taxable) + max(0.0, rfb) + max(0.0, super_contrib) + max(0.0, inv_losses)
    test = own + (max(0.0, spouse_income) if family else 0.0)
    add = M["child_add"] * max(0, children - 1) if family else 0
    bounds = [b + add for b in (Y["family"] if family else Y["single"])]
    tier = sum(1 for b in bounds if test > b)
    low = year_rates(year)["medicare"]["low"]
    exempt_low = family and own <= low
    rate = 0.0 if exempt_low else M["rates"][tier]
    days = min(365, max(0, days_uncovered))
    surcharge = round((max(0.0, taxable) + max(0.0, rfb)) * rate * days / 365, 2)
    full_year = round((max(0.0, taxable) + max(0.0, rfb)) * rate, 2)
    r1 = Y["rebate_jul_mar"][age][tier]
    r2 = (Y["rebate_apr_jun"] or Y["rebate_jul_mar"])[age][tier]
    rebate_pct = 0.75 * r1 + 0.25 * r2
    rebate = round(max(0.0, premium) * rebate_pct / 100, 2)
    return {"income": own, "test_income": test, "bounds": bounds, "tier": tier, "rate": rate, "exempt_low": exempt_low,
            "surcharge": surcharge, "full_year": full_year, "rebate_pct": rebate_pct, "rebate": rebate,
            "net_premium": round(max(0.0, premium) - rebate, 2)}


def _pmt(principal: float, balloon: float, annual_rate: float, months: int) -> float:
    """Monthly repayment (in arrears) that pays principal down to a balloon after `months`."""
    r = annual_rate / 12
    if r <= 0:
        return (principal - balloon) / months
    return (principal - balloon / (1 + r) ** months) * r / (1 - (1 + r) ** -months)


def novated(salary: float, price: float, ev: bool = True, after_2027: bool = False, years: int = 3, rate: float = 0.08,
            running_gst: float = 0.0, rego: float = 0.0, fees: float = 0.0, kind: str = "resident", has_help: bool = False) -> dict:
    """Novated lease estimate (general model, ATO facts in RATES['novated']).
    - Car: financier claims GST credit on the price up to the car limit; lease finances the rest.
      Residual = ATO minimum % of the financed amount; buying it out at the end costs residual + GST.
    - Yearly package cost ex-GST = 12 monthly lease payments + running costs / 1.1 + rego (no GST) + fees / 1.1.
    - FBT: statutory formula taxable value = price x rate (20%; 0% for an exempt EV; announced: 0% for EVs <= $75k
      and 15% above from 1 Apr 2027, not yet law). Employee contribution method: a post-tax contribution equal to the
      taxable value (GST-inclusive) cancels the FBT; the rest of the cost comes out of pre-tax salary.
    - Exempt EV: reportable fringe benefit = notional 20% taxable value x type 2 gross-up (when over $2,000);
      it counts for HELP repayment income."""
    N = RATES["novated"]
    price = max(0.0, price)
    years = min(5, max(1, int(years)))
    gst_credit = min(price, N["car_limit"]) / 11
    financed = price - gst_credit
    residual = financed * N["residual_pct"][str(years)] / 100
    monthly = _pmt(financed, residual, rate, years * 12)
    lease = monthly * 12
    running = max(0.0, running_gst) / 1.1 + max(0.0, rego) + max(0.0, fees) / 1.1
    cost = lease + running
    eligible_ev = ev and price <= N["lct_fuel_efficient"]
    P = N["ev_proposal"]
    if not eligible_ev:
        srate = N["statutory"]
    elif not after_2027:
        srate = 0.0
    else:
        srate = 0.0 if price <= P["full_cap"] else P["rate_over"]
    taxable_value = price * srate
    post = min(taxable_value, cost * 1.1)
    pre = cost - post / 1.1
    rfb = 0.0
    if eligible_ev and srate == 0.0:
        notional = price * N["statutory"]
        rfb = round(notional * N["gross_up_2"], 2) if notional > N["rfb_threshold"] else 0.0
    base = calculate(salary, kind, has_help)
    new_taxable = max(0.0, salary - pre)
    c = calculate(new_taxable, kind, False)
    help_ = help_repayment(new_taxable + rfb) if has_help else 0.0
    net = c["net"] - help_ - post
    lease_cost = base["net"] - net  # drop in yearly take-home pay
    tax_saved = base["total_tax"] - (c["total_tax"] + help_)
    loan = _pmt(price, residual * 1.1, rate, years * 12) * 12
    loan_cost = loan + max(0.0, running_gst) + max(0.0, rego)
    return {"gst_credit": round(gst_credit, 2), "financed": round(financed, 2), "residual": round(residual, 2),
            "residual_gst": round(residual * 1.1, 2), "monthly": round(monthly, 2), "cost": round(cost, 2),
            "eligible_ev": eligible_ev, "statutory_rate": srate, "taxable_value": round(taxable_value, 2),
            "fbt_without_ecm": round(taxable_value * N["gross_up_1"] * N["fbt_rate"], 2),
            "pre": round(pre, 2), "post": round(post, 2), "rfb": rfb, "net_before": base["net"], "net_after": round(net, 2),
            "lease_cost": round(lease_cost, 2), "tax_saved": round(tax_saved, 2), "loan_cost": round(loan_cost, 2),
            "saving": round(loan_cost - lease_cost, 2), "term_saving": round((loan_cost - lease_cost) * years, 2)}


def abn(invoiced: float, expenses: float = 0.0, wages: float = 0.0, withheld: float = 0.0, super_ded: float = 0.0,
        kind: str = "resident", has_help: bool = False, rideshare: bool = False,
        emp_rate: float = 0.0, ph_days: float = 10.0) -> dict:
    """Sole trader (ABN) tax estimate for the current income year. Facts in RATES['abn'].
    - Net business income = invoiced (ex-GST) - expenses, floored at 0 (losses: non-commercial loss rules, not modelled).
    - Taxable income = wages + net business income - personal super deduction (floored at 0).
    - Small business income tax offset = 16% x basic income tax liability (tax at ordinary rates before offsets,
      no Medicare levy) x min(1, net business income / taxable income), capped at $1,000; it can't take income tax below 0.
    - HELP uses repayment income = taxable income + personal deductible super (reportable super).
    - Set aside = total tax with the ABN income minus total tax on the wages alone.
    - Employee comparison: an employee on emp_rate gets paid for 52 weeks + super; an ABN worker bills only the weeks
      left after 4 weeks annual leave, 10 days personal leave and ph_days public holidays."""
    A = RATES["abn"]
    invoiced, expenses, wages = max(0.0, invoiced), max(0.0, expenses), max(0.0, wages)
    net_biz = max(0.0, invoiced - expenses)
    taxable = max(0.0, wages + net_biz - max(0.0, super_ded))
    c = calculate(taxable, kind, False)
    basic = bracket_tax(taxable, RATES[kind])
    share = 1.0 if taxable <= 0 or net_biz >= taxable else net_biz / taxable
    sbito = min(A["sbito_max"], A["sbito_rate"] * basic * share, c["income_tax"])
    hl = help_repayment(taxable + max(0.0, super_ded)) if has_help else 0.0
    total = c["income_tax"] - sbito + c["medicare"] + hl
    w = calculate(wages, kind, False)
    w_total = w["total_tax"] + (help_repayment(wages) if has_help else 0.0)
    aside = max(0.0, total - w_total)
    weeks = 52 - A["annual_leave_weeks"] - (A["personal_leave_days"] + ph_days) / 5
    need = emp_rate * 52 * (1 + RATES["super_rate"]) / weeks if emp_rate else 0.0
    return {"net_biz": round(net_biz, 2), "taxable": round(taxable, 2), "basic": round(basic, 2), "sbito": round(sbito, 2),
            "income_tax": round(c["income_tax"] - sbito, 2), "medicare": c["medicare"], "help": round(hl, 2),
            "total": round(total, 2), "owing": round(total - max(0.0, withheld), 2), "aside": round(aside, 2),
            "aside_pct": aside / net_biz if net_biz else 0.0,
            "take_home": round(wages + net_biz - total - max(0.0, super_ded), 2),
            "gst_must": rideshare or invoiced >= A["gst_threshold"],
            "payg_likely": net_biz >= A["payg_income"] and total >= A["payg_tax"],
            "work_weeks": weeks, "need_rate": round(need, 2)}


def _nes_lookup(tbl, x: float, strict: bool) -> float:
    for upper, v in tbl:
        if upper is None or (x < upper if strict else x <= upper):
            return v
    return 0


def final_pay(reason: str, age: float, years: float, weekly: float, hours: float = 38.0, al_hours: float = 0.0,
              loading: bool = False, lsl_hours: float = 0.0, in_lieu: bool = True, small_biz: bool = False,
              other_income: float = 0.0, offered: float = 0.0) -> dict:
    """Final pay on leaving a job and the tax on it, for an Australian resident paid in the current income year.
    reason: 'redundancy' (employer ends the job because it no longer exists), 'dismissal' (other employer-initiated
    ending, not serious misconduct) or 'resign'. Facts in RATES['final_pay'] (ATO Schedule 11 / 7) and work.json (NES).
    - Notice: NES weeks by service (+1 week if over 45 with 2+ years), paid only if in_lieu.
    - Redundancy pay: NES weeks by service (0 for small business), or `offered` if more than 0.
    - Genuine redundancy (redundancy and under age-pension age): redundancy + notice in lieu are tax-free up to
      base + per-year x completed years; the rest is an ETP under the ETP cap only. Unused leave taxed at 32% max.
    - Otherwise: notice in lieu (and non-genuine redundancy pay) is an ETP under the smaller of the ETP cap and the
      whole-of-income cap ($180,000 less other taxable income, unused leave and any ETP-cap-only amount).
      Unused leave (accrued after 17 Aug 1993) is taxed at marginal rates on top of other income.
    - ETP rate up to the cap: 17% at or over preservation age (60), else 32%; 47% above the cap (Medicare included).
    - Super: 12% on notice in lieu only (qualifying earnings); none on unused leave or redundancy pay."""
    F = RATES["final_pay"]
    work = json.loads((Path(__file__).resolve().parent / "work.json").read_text(encoding="utf-8"))
    weekly, hours, years = max(0.0, weekly), max(1.0, hours), max(0.0, years)
    hourly = weekly / hours
    nw = _nes_lookup(work["notice_weeks"], years, False) if years > 0 else 0
    if age > 45 and years >= 2:
        nw += work["notice_over45_extra"]
    notice = nw * weekly if in_lieu else 0.0
    red_weeks = 0 if (reason != "redundancy" or small_biz) else _nes_lookup(work["redundancy_weeks"], years, True)
    red = offered if (reason == "redundancy" and offered > 0) else red_weeks * weekly
    al = max(0.0, al_hours) * hourly
    load = al * work["leave_loading"] if loading else 0.0
    lsl = max(0.0, lsl_hours) * hourly
    leave = al + load + lsl
    genuine = reason == "redundancy" and age < F["pension_age"]
    rate = F["etp_rate_over"] if age >= F["preservation_age"] else F["etp_rate_under"]
    other = max(0.0, other_income)
    if genuine:
        limit = F["gr_base"] + F["gr_per_year"] * int(years)
        tax_free = min(red + notice, limit)
        etp1, etp2 = red + notice - tax_free, 0.0
        leave_tax = leave * F["leave_gr_rate"]
    else:
        limit, tax_free = 0.0, 0.0
        etp1, etp2 = 0.0, notice + red
        base = calculate(other)
        top = calculate(other + leave)
        leave_tax = (top["income_tax"] + top["medicare"]) - (base["income_tax"] + base["medicare"])
    cap1 = F["etp_cap"]
    in1 = min(etp1, cap1)
    cap2 = max(0.0, min(cap1 - etp1, F["woi_cap"] - other - leave - etp1))
    in2 = min(etp2, cap2)
    etp_tax = (in1 + in2) * rate + (etp1 - in1 + etp2 - in2) * F["etp_rate_top"]
    gross = red + notice + leave
    tax_total = leave_tax + etp_tax
    return {"hourly": hourly, "notice_weeks": nw, "notice": round(notice, 2), "red_weeks": red_weeks, "redundancy": round(red, 2),
            "annual_leave": round(al, 2), "loading": round(load, 2), "lsl": round(lsl, 2), "leave": round(leave, 2),
            "genuine": genuine, "limit": limit, "tax_free": round(tax_free, 2), "etp": round(etp1 + etp2, 2),
            "etp_rate": rate, "cap2": round(cap2, 2), "over_cap": round(etp1 - in1 + etp2 - in2, 2),
            "leave_tax": round(leave_tax, 2), "etp_tax": round(etp_tax, 2), "tax": round(tax_total, 2),
            "gross": round(gross, 2), "net": round(gross - tax_total, 2), "super": round(notice * RATES["super_rate"], 2)}


def _cents(v: float) -> int:
    return int(max(0.0, v) * 100 + 0.5 + 1e-7)


def gst(amount: float, included: bool = False) -> dict:
    """GST on one price: 10% on top, or 1/11 of a GST-inclusive price, rounded half-up to the cent (ATO single-sale rule)."""
    c = _cents(amount)
    g = (2 * c + 11) // 22 if included else (c + 5) // 10
    ex = c - g if included else c
    return {"ex": ex / 100, "gst": g / 100, "inc": (ex + g) / 100}


def bas(sales: float, free_sales: float = 0.0, purchases: float = 0.0, instalment: float = 0.0, withheld: float = 0.0) -> dict:
    """Quarterly BAS estimate. sales and purchases include GST; amounts at 1A and 1B are 1/11 of them."""
    a, b = gst(sales, True)["gst"], gst(purchases, True)["gst"]
    net = round(a - b, 2)
    return {"g1": round(sales + free_sales, 2), "1a": a, "1b": b, "net_gst": net, "total": round(net + instalment + withheld, 2)}
