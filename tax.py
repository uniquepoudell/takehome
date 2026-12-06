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
           work_expenses: float = 0.0, other_deductions: float = 0.0, has_help: bool = False) -> dict:
    """Tax return estimate: tax on taxable income vs tax withheld. Positive 'refund' is money back.
    From 2026-27 the ATO standard deduction (up to $1,000) is used when it beats itemised work expenses."""
    R = year_rates(year)
    income = max(0.0, gross) + max(0.0, other_income)
    std = min(R.get("standard_deduction", 0), income)
    work = max(max(0.0, work_expenses), std)
    taxable = max(0.0, income - work - max(0.0, other_deductions))
    gross_tax = bracket_tax(taxable, R[kind])
    offset = lito(taxable, R) if kind == "resident" else 0.0
    income_tax = max(0.0, gross_tax - offset)
    levy = medicare(taxable, R) if kind == "resident" else 0.0
    loan = help_repayment(taxable, R) if has_help else 0.0
    total = income_tax + levy + loan
    return {"taxable": round(taxable, 2), "work_deduction": round(work, 2), "used_standard": std > max(0.0, work_expenses),
            "income_tax": round(income_tax, 2), "medicare": round(levy, 2), "help": round(loan, 2),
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
