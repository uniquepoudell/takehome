"""Work tools and pay-rate pages: minimum wage, penalty rates, casual vs permanent,
leave, notice and redundancy, salary packaging, pay converter. Facts come from work.json."""
from __future__ import annotations

import json
from html import escape as esc
from pathlib import Path

from awards import casual

HERE = Path(__file__).resolve().parent
WORK = json.loads((HERE / "work.json").read_text(encoding="utf-8"))
MW = WORK["minimum_wage"]
RATES = json.loads((HERE / "rates.json").read_text(encoding="utf-8"))
SC = RATES["super_caps"]
GS = RATES["govt_super"]
PY = RATES["prior_years"]["2025-26"]
SW = WORK["student_work"]
WR = WORK["whm_regional"]


def _horti_l1() -> float:
    """Horticulture Award Level 1 hourly rate from awards.json (falls back to the entry minimum wage)."""
    try:
        a = json.loads((HERE / "awards.json").read_text(encoding="utf-8"))["awards"]
        h = next(x for x in a if x["slug"] == "horticulture")
        return float(h["tables"][0]["rows"][0]["hourly"])
    except (OSError, KeyError, StopIteration, IndexError, ValueError):
        return float(MW["entry_hourly"])
MLS = RATES["mls"]
NOV = RATES["novated"]
AB = RATES["abn"]
FP = RATES["final_pay"]
GT = RATES["gst"]


def money2(v: float) -> str:
    return f"${v:,.2f}"


def sources(items) -> str:
    return '<p class="small muted">Sources: ' + " · ".join(f'<a href="{esc(u)}">{esc(t)}</a>' for t, u in items) + "</p>"


def field(id_, label, value, suffix="", kind="number", step="any"):
    return (f'<label class="field"><span>{label}</span><input id="{id_}" type="{kind}" inputmode="decimal" step="{step}" value="{value}">'
            f'{f"<small>{suffix}</small>" if suffix else ""}</label>')


def _tier_range(b, t: int) -> str:
    if t == 0:
        return f"${b[0]:,} or less"
    if t == 3:
        return f"${b[2] + 1:,} or more"
    return f"${b[t - 1] + 1:,} to ${b[t]:,}"


def tool_box(tool: str, inner: str) -> str:
    return f'<form class="calc tool" data-tool="{tool}" onsubmit="return false">{inner}<div class="tool-out" aria-live="polite"></div></form>'


TOOLS = [
    ("payslip-checker", "Payslip checker: am I being underpaid?", "Check your payslip against your award's minimum pay, penalty rates, tax withheld and 12% super."),
    ("penalty-rates", "Penalty rates and overtime calculator", "Work out a shift's pay with weekend, public holiday, night and overtime rates, plus casual loading."),
    ("casual-vs-permanent", "Casual vs permanent: which pays more?", "Compare a casual rate with a permanent job once paid leave and public holidays are counted."),
    ("leave", "Annual leave and sick leave calculator", "How much annual leave and personal (sick) leave you build up, and what leave loading adds."),
    ("notice-redundancy", "Notice period and redundancy pay calculator", "Minimum notice and redundancy pay under the National Employment Standards, by years of service."),
    ("final-pay", "Final pay and redundancy tax calculator", "Leaving a job? See your final pay: unused annual leave, leave loading, notice and redundancy pay, the tax-free redundancy amount and the tax on each part."),
    ("salary-packaging", "Salary packaging calculator (hospitals and charities)", "How much more you take home by salary packaging at a hospital, ambulance service or charity."),
    ("super-calculator", "Super, salary sacrifice and co-contribution calculator", "Project your super to retirement, check the concessional cap with carry-forward, compare salary sacrifice with a deductible personal contribution, and check LISTO and the government co-contribution."),
    ("tax-refund", "Tax refund estimator (2025-26 and 2026-27)", "Estimate your tax refund or tax bill: tax on your taxable income vs tax withheld, with deductions, HELP and the new $1,000 standard deduction."),
    ("abn-tax", "ABN and sole trader tax calculator: how much to put aside", "Working on an ABN? See your tax, the small business offset, how much to set aside each week, GST and PAYG instalments, and the ABN rate that matches an employee job."),
    ("gst-calculator", "GST calculator Australia: add or remove GST, and estimate your BAS", "Add 10% GST to a price or find the GST in a total, then estimate the GST and PAYG to pay on your quarterly BAS, with 2026-27 due dates."),
    ("medicare-levy-surcharge", "Medicare levy surcharge and private health rebate calculator", "Will you pay the Medicare levy surcharge? See your MLS tier, the surcharge, your private health insurance rebate, and whether hospital cover costs less than the surcharge."),
    ("novated-lease", "Novated lease calculator (electric car FBT exemption)", "See what a novated lease saves you: pre-tax and after-tax deductions, FBT, the electric car exemption and the 2027 changes, and a comparison with a car loan."),
    ("student-work-hours", "Student visa work hours and pay planner (48 hours a fortnight)", "Check your roster against the 48-hours-a-fortnight student visa limit and see what you earn and take home in a year, with unlimited hours in course breaks."),
    ("working-holiday-regional-work", "Working holiday regional work planner: 88 or 120 days (2027 changes)", "Second or third working holiday visa? See if you can still use the 88-day rule before 28 February 2027, when you would finish 120 days, and what farm work pays after backpacker tax."),
    ("pay-rise", "Pay rise calculator: how much more will I take home?", "See what a pay rise adds to your take-home pay each week after tax, Medicare and HELP, how much of it you keep, and whether it beats inflation."),
    ("pay-converter", "Hourly, weekly, fortnightly and yearly pay converter", "Convert an hourly rate to weekly, fortnightly, monthly and yearly pay, and back."),
]


def tool_pages(page, ad_slot, cross_sell, calc_link_salary) -> dict[str, str]:
    up = "../"
    out = {}
    nmw = MW["hourly"]
    HL1 = _horti_l1()

    bodies = {
        "penalty-rates": f"""<h1>Penalty rates and overtime calculator</h1>
<p class="small">Working Christmas or another public holiday? See <a href="{up}public-holidays/index.html">public holiday dates by state and holiday pay</a>.</p>
<p class="lead">Enter your base hourly rate from your award or agreement and the hours you worked at each rate. The multipliers below are common in awards (for example retail and hospitality), but they differ by award and by casual or permanent status, so check yours and change them.</p>
{tool_box("penalty", '<div class="row">' + field("base", "Base hourly rate ($)", f"{nmw:.2f}") + '<label class="field"><span>Employment</span><select id="emp"><option value="perm">Full or part time</option><option value="casual">Casual (+25%)</option></select></label></div>'
  + '<div class="grid-hours">' + "".join(f'<div class="hr-row"><span>{lab}</span><input id="h_{k}" type="number" inputmode="decimal" step="any" value="{h}" aria-label="{lab} hours"><span>hrs at</span><input id="m_{k}" type="number" inputmode="decimal" step="any" value="{m}" aria-label="{lab} multiplier"><span>×</span></div>'
    for k, lab, h, m in [("ord", "Ordinary (weekday)", 30, 1), ("eve", "Weekday evening", 0, 1.25), ("sat", "Saturday", 6, 1.25), ("sun", "Sunday", 0, 1.5), ("ph", "Public holiday", 0, 2.25), ("ot1", "Overtime, first 2-3 hrs", 0, 1.5), ("ot2", "Overtime after that", 0, 2)]) + '</div>')}
<p class="small muted">Casual multipliers in many awards already include the casual loading (for example 150% on Saturday for retail casuals). When you pick Casual, we add 25% to the ordinary hours only and use your multipliers as written for the rest.</p>""",
        "casual-vs-permanent": f"""<h1>Casual vs permanent: which pays more?</h1>
<p class="lead">Casuals get a 25% loading instead of paid leave. Permanent staff get {WORK["annual_leave_weeks"]} weeks' paid annual leave, {WORK["personal_leave_days"]} days' paid personal leave, and paid public holidays. This compares the two over a year.</p>
{tool_box("casual", '<div class="row">' + field("base", "Permanent base hourly rate ($)", f"{nmw:.2f}") + field("hours", "Hours a week", 38) + field("phdays", "Public holidays that fall on your work days", 8) + field("sick", "Sick days you'd actually take", 5) + '</div>')}
<p class="small muted">Not counted: leave loading, job security, notice and redundancy pay (casuals usually get none), and casual conversion rights.</p>""",
        "leave": f"""<h1>Annual leave and personal leave calculator</h1>
<p class="lead">Full-time and part-time employees build up {WORK["annual_leave_weeks"]} weeks of annual leave ({WORK["shiftworker_leave_weeks"]} for some shift workers) and {WORK["personal_leave_days"]} days of paid personal (sick and carer's) leave a year, pro rata for part time. Leave builds up as you work, including while you're on paid leave. Casuals don't get paid leave.</p>
{tool_box("leave", '<div class="row">' + field("hours", "Ordinary hours a week", 38) + field("weeks", "Weeks worked", 52) + field("rate", "Hourly rate ($)", f"{nmw:.2f}") + '<label class="field"><span>Shift worker?</span><select id="shift"><option value="0">No (4 weeks)</option><option value="1">Yes (5 weeks)</option></select></label><label class="field"><span>Leave loading</span><select id="loading"><option value="0.175">17.5% (many awards)</option><option value="0">None</option></select></label></div>')}
<p>Also under the National Employment Standards: {WORK["compassionate_leave_days"]} days' compassionate leave per occasion, {WORK["family_violence_leave_days"]} days' paid family and domestic violence leave a year (casuals too), community service leave, unpaid parental leave and long service leave (set by state laws).</p>
<p>Leaving your job? Unused annual leave is paid out: see what it comes to after tax with the <a href="final-pay.html">final pay calculator</a>.</p>
{sources(WORK["nes_sources"])}""",
        "notice-redundancy": f"""<h1>Notice period and redundancy pay calculator</h1>
<p class="lead">Minimum notice and redundancy pay under the National Employment Standards. Your award, agreement or contract can give you more, never less.</p>
{tool_box("redundancy", '<div class="row">' + field("years", "Years of continuous service", 3) + field("weekly", "Weekly base pay ($)", f"{MW['weekly']:.2f}") + field("age", "Your age", 35) + '<label class="field"><span>Employer size</span><select id="small"><option value="0">15 or more employees</option><option value="1">Small business (under 15)</option></select></label></div>')}
<h2>The NES tables</h2>
<div class="tablewrap"><table class="result"><thead><tr><th>Service</th><th>Notice</th></tr></thead><tbody>
<tr><td>Up to 1 year</td><td>1 week</td></tr><tr><td>1 to 3 years</td><td>2 weeks</td></tr><tr><td>3 to 5 years</td><td>3 weeks</td></tr><tr><td>Over 5 years</td><td>4 weeks</td></tr></tbody></table></div>
<p>Add one week if you are over 45 and have at least 2 years' service. Employers can pay instead of notice.</p>
<div class="tablewrap"><table class="result"><thead><tr><th>Service</th><th>Redundancy pay</th></tr></thead><tbody>
{"".join(f"<tr><td>{lab}</td><td>{w} weeks</td></tr>" for lab, w in [("At least 1, less than 2 years", 4), ("2 to 3 years", 6), ("3 to 4 years", 7), ("4 to 5 years", 8), ("5 to 6 years", 10), ("6 to 7 years", 11), ("7 to 8 years", 13), ("8 to 9 years", 14), ("9 to 10 years", 16), ("10 years or more", 12)])}
</tbody></table></div>
<p class="small muted">Small businesses (under 15 employees) don't have to pay NES redundancy pay. Casuals and some fixed-term employees are excluded. Genuine redundancy payments are tax-free up to an ATO limit that rises each July: see the tax on each part with the <a href="final-pay.html">final pay and redundancy tax calculator</a>.</p>
{sources(WORK["nes_sources"])}""",
        "final-pay": f"""<h1>Final pay and redundancy tax calculator</h1>
<p class="lead">Resigning, being let go or made redundant? Your final pay can include unused annual leave and leave loading, unused long service leave, pay instead of notice and redundancy pay, and each part is taxed differently. Enter your details to see what you get before and after tax for payments made {RATES["year_long"]}.</p>
{tool_box("finalpay", '<div class="row"><label class="field"><span>Why is the job ending?</span><select id="reason"><option value="redundancy">Made redundant (the job no longer exists)</option><option value="dismissal">Dismissed by the employer (not for serious misconduct)</option><option value="resign">I resigned</option></select></label>'
  + field("age", "Your age when paid", 40) + field("years", "Years of continuous service", 6, "Decimals ok, e.g. 6.5")
  + field("weekly", "Weekly base pay ($)", 1500, "Ordinary hours, before tax") + field("hours", "Ordinary hours a week", 38)
  + field("alhours", "Unused annual leave (hours)", 76, "On your last payslip") + '<label class="field"><span>Leave loading on payout?</span><select id="loading"><option value="yes">Yes, 17.5% (my award or contract pays it)</option><option value="no">No</option></select></label>'
  + field("lslhours", "Unused long service leave (hours)", 0, "Rules are set by your state")
  + '<label class="field"><span>Paid instead of working the notice?</span><select id="inlieu"><option value="yes">Yes</option><option value="no">No, I work it out</option></select></label>'
  + '<label class="field"><span>Employer size</span><select id="small"><option value="0">15 or more employees</option><option value="1">Small business (under 15)</option></select></label>'
  + field("offered", "Redundancy amount offered ($)", 0, "0 = use the NES minimum") + field("other", "Other taxable income this financial year ($)", 60000, "Wages so far, plus any new job, before tax") + '</div>')}
<h2>How each part of your final pay is taxed</h2>
<div class="tablewrap"><table class="result"><thead><tr><th>Payment</th><th>Genuine redundancy</th><th>Resigned or dismissed</th></tr></thead><tbody>
<tr><th>Redundancy pay and pay instead of notice</th><td>Tax-free up to ${FP["gr_base"]:,} + ${FP["gr_per_year"]:,} per completed year of service. The rest is an ETP.</td><td>Notice pay is an ETP (no tax-free part).</td></tr>
<tr><th>ETP rate up to the cap</th><td colspan="2">{FP["etp_rate_over"] * 100:.0f}% if you are {FP["preservation_age"]} or older, {FP["etp_rate_under"] * 100:.0f}% if under {FP["preservation_age"]}; {FP["etp_rate_top"] * 100:.0f}% above the cap. Rates include the Medicare levy.</td></tr>
<tr><th>Cap</th><td>ETP cap ${FP["etp_cap"]:,}</td><td>The smaller of the ETP cap and the whole-of-income cap: ${FP["woi_cap"]:,} less your other taxable income for the year</td></tr>
<tr><th>Unused annual leave, leave loading, long service leave</th><td>{FP["leave_gr_rate"] * 100:.0f}% at most</td><td>Added to your income and taxed at your normal rates</td></tr>
<tr><th>Super</th><td colspan="2">{RATES["super_rate"] * 100:.0f}% on pay instead of notice. No super on unused leave or redundancy pay.</td></tr>
</tbody></table></div>
<h2>Good to know</h2>
<ul><li><strong>What a genuine redundancy is.</strong> Your employer decides your job is no longer needed and ends your employment. It is not genuine if you leave voluntarily, are dismissed for misconduct or poor performance, or are {FP["pension_age"]} (age pension age) or older. A redundancy can still be genuine if your employer asked for volunteers.</li>
<li><strong>Notice.</strong> Under the National Employment Standards the minimum notice is 1 to 4 weeks depending on service, plus one week if you are over 45 with at least 2 years' service. Your employer can pay you instead of having you work it. See the <a href="notice-redundancy.html">notice and redundancy pay calculator</a> for the NES tables.</li>
<li><strong>Redundancy pay</strong> under the NES is 4 to 16 weeks' pay depending on service. Small businesses (under 15 employees), casuals and some fixed-term employees don't get it. Your award, enterprise agreement or contract can give you more.</li>
<li><strong>Unused annual leave</strong> must be paid out when you leave. Whether leave loading is paid on top depends on your award or contract. Unused personal (sick) leave is not paid out under the NES.</li>
<li><strong>Your final pay is due</strong> by the time set in your award or agreement, or usually within 7 days of your last day. If it doesn't arrive, Fair Work can help.</li>
<li><strong>Not included:</strong> leave accrued before 18 August 1993 (taxed differently), foreign residents and working holiday makers, invalidity and death payments, HELP repayments, and the ETP tax offset when your marginal rate is below the ETP rate (the ATO works out the exact tax when you lodge).</li></ul>
<p>See what your next job pays after tax with the <a href="{up}index.html">take-home pay calculator</a>, or your whole tax year with the <a href="tax-refund.html">tax refund estimator</a>.</p>
<p class="small muted">General information, not tax advice. ATO figures checked on {FP["checked"]}; the ETP cap and redundancy amounts change each July. For your situation, ask a registered tax agent, the ATO or the Fair Work Ombudsman.</p>
{sources(RATES["final_pay_sources"])}""",
        "salary-packaging": f"""<h1>Salary packaging calculator</h1>
<p class="lead">If you work for a public or not-for-profit hospital, a public ambulance service, or a charity (PBI), you can pay some everyday bills from your pre-tax salary. This shows how much more you take home in {WORK["salary_packaging"]["fbt_year"]} limits.</p>
{tool_box("packaging", '<div class="row">' + field("salary", "Yearly salary ($)", 85000) + '<label class="field"><span>Employer</span><select id="emp">' + "".join(f'<option value="{k}">{esc(v["label"])}</option>' for k, v in WORK["salary_packaging"]["caps"].items()) + '</select></label>' + field("amount", "Amount to package ($/year)", 9010) + field("fee", "Packaging admin fee ($/year)", 0) + '<label class="field"><span>HELP debt?</span><select id="help"><option value="0">No</option><option value="1">Yes</option></select></label></div>')}
<h2>How it works</h2>
<ul><li>Hospitals and ambulance services: up to ${WORK["salary_packaging"]["caps"]["hospital"]["taxable"]:,} a year tax-free (a ${WORK["salary_packaging"]["caps"]["hospital"]["grossed"]:,} grossed-up cap).</li>
<li>Charities (PBIs) and health promotion charities: up to ${WORK["salary_packaging"]["caps"]["pbi"]["taxable"]:,} a year (${WORK["salary_packaging"]["caps"]["pbi"]["grossed"]:,} grossed-up).</li>
<li>Packaging a car? See the <a href="novated-lease.html">novated lease calculator</a> (electric cars can be FBT-free).</li>
<li>Meal entertainment and holiday accommodation can be packaged on top, up to a separate ${WORK["salary_packaging"]["meal_entertainment_grossed"]:,} grossed-up cap.</li>
<li>The packaged amount appears on your income statement as a reportable fringe benefit. It doesn't change your income tax, but it counts for HELP repayments, some government payments and the Medicare levy surcharge.</li></ul>
{sources(WORK["salary_packaging"]["sources"])}""",
        "super-calculator": f"""<h1>Super, salary sacrifice and co-contribution calculator ({RATES["year"]})</h1>
<p class="lead">See how much super your employer pays, what salary sacrificing or a tax-deductible personal contribution costs you in take-home pay, whether you stay under the {RATES["year"]} concessional cap of ${SC["concessional"]:,}, roughly what your balance could be at retirement, and whether you qualify for the low income super tax offset or the government co-contribution.</p>
{tool_box("super", '<div class="row">' + field("salary", "Yearly salary before super ($)", 85000) + field("sacrifice", "Salary sacrifice ($/year)", 0, "Extra pre-tax contributions") + field("deduct", "Personal contributions you'll claim as a tax deduction ($/year)", 0, "Paid from your bank account, with a notice of intent") + field("personal", "Personal after-tax contributions ($/year)", 0, "Not claimed as a tax deduction") + field("carry", "Unused cap from earlier years ($)", 0, f"Only if your total super balance was under ${SC['carry_forward_tsb']:,} on 30 June last year") + field("balance", "Super balance now ($)", 40000) + field("age", "Your age", 30) + field("retire", "Retirement age", 67) + field("ret", "Investment return after fees (%/yr)", 6, "Your assumption") + field("wage", "Pay rise a year (%)", 3) + field("infl", "Inflation (%/yr)", 2.5, "For today's dollars") + '<label class="field"><span>HELP debt?</span><select id="help"><option value="0">No</option><option value="1">Yes</option></select></label>' + '<label class="field"><span>Temporary visa this year?</span><select id="tempvisa"><option value="0">No (citizen, PR or NZ citizen)</option><option value="1">Yes (student, working holiday, 482 etc.)</option></select></label></div>')}
<h2>The {RATES["year"]} rules in brief</h2>
<ul><li>Your employer must pay super guarantee of {RATES["super_rate"] * 100:.0f}% of your ordinary time earnings, on top of your pay.</li>
<li>Employer super, salary sacrifice and personal contributions you claim as a tax deduction are <strong>concessional contributions</strong>. Your fund takes {SC["contributions_tax"] * 100:.0f}% contributions tax from them, which is usually less than your marginal tax rate.</li>
<li>The concessional cap is ${SC["concessional"]:,} a year from 1 July 2026 (it was $30,000 in 2024-25 and 2025-26). Amounts over it are taxed at your marginal rate less a 15% offset.</li>
<li>If your total super balance was under ${SC["carry_forward_tsb"]:,} on 30 June last year, you can use unused cap amounts from up to 5 previous years. The ATO shows yours in ATO online services.</li>
<li>If your income plus concessional contributions is over ${SC["div293_threshold"]:,}, Division 293 tax adds another {SC["div293_rate"] * 100:.0f}% on the contributions above that line.</li>
<li>The non-concessional (after-tax) cap is ${SC["non_concessional"]:,} a year.</li></ul>
<h2 id="personal-deductible-contributions">Salary sacrifice or a personal contribution you claim as a deduction?</h2>
<p>Both are concessional contributions taxed at {SC["contributions_tax"] * 100:.0f}% in your fund, and both count toward the same ${SC["concessional"]:,} cap with your employer's super, so the tax saving is about the same. The difference is how and when you get it.</p>
<ul><li><strong>Salary sacrifice</strong> comes out of each pay before tax, so you get the saving straight away. Your employer has to agree to it.</li>
<li><strong>A personal deductible contribution</strong> is money you pay into super yourself, for example a lump sum in June. You get the tax back when you lodge your return. Anyone under 67 can do it, and you don't need your employer.</li>
<li>Before you lodge, give your fund a <strong>notice of intent to claim a deduction</strong> and wait for its acknowledgement. The ATO says the notice must be given by the earlier of the day you lodge your return or the end of the next income year, and it isn't valid if you have already rolled over or withdrawn the money.</li>
<li>From age 67 you need to meet the work test (or an exemption) to claim the deduction. A contribution you claim as a deduction can't also earn the government co-contribution.</li>
<li><strong>Catch-up (carry-forward) contributions:</strong> if your total super balance was under ${SC["carry_forward_tsb"]:,} on 30 June last year, you can use unused concessional cap amounts from up to 5 earlier years (from 2018-19 on), oldest first. They expire after 5 years. Your unused amounts are in ATO online services through myGov. A big personal deductible contribution in a high-income year is the usual way people use them.</li></ul>
<h2 id="government-contributions">Free money from the government: LISTO and the co-contribution</h2>
<ul><li><strong>Low income super tax offset (LISTO):</strong> if your adjusted taxable income is ${GS["listo_income"]:,} or less, the ATO pays {GS["listo_rate"] * 100:.0f}% of your concessional contributions back into your super, up to ${GS["listo_max"]} a year (minimum ${GS["listo_min"]}). It refunds the contributions tax your fund took. At least 10% of your income must come from work or a business.</li>
<li><strong>Super co-contribution:</strong> if you make personal after-tax contributions and don't claim them as a deduction, the government adds {GS["cocon_rate"] * 100:.0f} cents for each dollar, up to ${GS["cocon_max"]}. You get the full ${GS["cocon_max"]} (for a ${GS["cocon_max"] / GS["cocon_rate"]:,.0f} contribution) if your total income is ${GS["cocon_lower"]:,} or less in {RATES["year"]}; it phases out to nothing at ${GS["cocon_higher"]:,}. You must be under {GS["cocon_age"]} at 30 June, lodge a tax return, earn at least 10% of your income from work or a business, and have a total super balance under the general transfer balance cap.</li>
<li><strong>Temporary visa holders can't get either one.</strong> If you held a temporary visa at any time in the year (students, working holiday makers, sponsored workers), you aren't eligible. New Zealand citizens living in Australia are.</li>
<li>You don't apply. The ATO works both out from your tax return and your fund's reports and pays them into your super, usually after you lodge. Your fund needs your tax file number.</li></ul>
<p class="small muted">The projection is an illustration, not a forecast or financial advice: returns go up and down, fees and insurance vary by fund, and caps and super guarantee rules change. It assumes contributions go in at the end of each year, the same contributions (rising with your pay) go in every year, the co-contribution thresholds rise with your pay, and you work full time until retirement. It doesn't add the extra tax on contributions over the cap, so treat a one-off catch-up contribution as one year only. Talk to your fund or a licensed adviser before making changes.</p>
{sources([s for s in RATES["sources"] if "super" in s[1] or "contributions" in s[1] or "division-293" in s[1] or "government-contributions" in s[1]])}""",
        "tax-refund": f"""<h1>Tax refund estimator: 2025-26 and 2026-27</h1>
<p class="lead">Your employer takes tax out of each pay. At tax time the ATO works out the tax on your whole year's taxable income. If more was withheld than you owe, you get a refund; if less, you get a bill. Enter the figures from your income statement in myGov to see roughly which way it goes, including personal super deductions, HELP, the family Medicare levy reduction, the Medicare levy surcharge and the private health insurance rebate.</p>
{tool_box("refund", '<div class="row"><label class="field"><span>Income year</span><select id="year">' + "".join(f'<option value="{y}">{y} ({esc(RATES["prior_years"][y]["year_long"])})</option>' for y in RATES["prior_years"]) + f'<option value="{RATES["year"]}">{RATES["year"]} ({esc(RATES["year_long"])})</option></select></label>'
  + '<label class="field"><span>Residency for tax</span><select id="kind"><option value="resident">Australian resident (incl. most students)</option><option value="whm">Working holiday maker (417/462)</option><option value="foreign">Foreign resident</option></select></label>'
  + field("gross", "Salary and wages for the year ($)", 65000, "Gross, from your income statement") + field("withheld", "Tax withheld ($)", 12000, "From your income statement") + field("other", "Other income ($)", 0, "Bank interest, side jobs, etc.")
  + field("work", "Work-related expenses ($)", 0, "Itemised: uniforms, tools, car, home office") + field("deductions", "Other deductions ($)", 0, "Donations, tax agent fee, income protection")
  + field("invloss", "Net rental or investment loss ($)", 0, "Loss after expenses (negative gearing)")
  + '<label class="field"><span>HELP or other study loan?</span><select id="help"><option value="0">No</option><option value="1">Yes</option></select></label></div>'
  + '<h3>Super, fringe benefits and health cover</h3><div class="row">'
  + field("psc", "Personal super contributions to claim ($)", 0, "After-tax money you paid into super yourself, with a notice of intent")
  + field("resc", "Reportable employer super contributions ($)", 0, "Salary sacrifice, on your income statement")
  + field("rfb", "Reportable fringe benefits ($)", 0, "On your income statement")
  + '<label class="field"><span>Private hospital cover</span><select id="cover"><option value="none">No hospital cover</option><option value="all">Covered all year</option><option value="part">Part of the year</option></select><small>Extras-only cover doesn\'t count</small></label>'
  + field("days", "Days without hospital cover", 0, "Only if covered part of the year")
  + '<label class="field"><span>Family status</span><select id="status"><option value="single">Single</option><option value="family">Spouse or dependent children</option></select></label>'
  + field("spouse", "Spouse's taxable income ($)", 0, "Families only: for the Medicare levy and MLS") + field("kids", "Dependent children", 0, "Families only")
  + field("premium", "Private health premiums paid ($)", 0, "Hospital or extras, from your private health statement")
  + field("rebategot", "Rebate already taken off premiums ($)", 0, "Also on the statement; 0 if you claim it at tax time")
  + '<label class="field"><span>Oldest person on the policy</span><select id="age"><option value="u65">Under 65</option><option value="65">65 to 69</option><option value="70">70 or over</option></select></label></div>')}
<h2>What changes between the two years</h2>
<div class="tablewrap"><table class="result"><thead><tr><th></th><th>2025-26 return</th><th>{RATES["year"]} return</th></tr></thead><tbody>
<tr><th>Tax on $18,201 to $45,000 (residents)</th><td>{PY["resident"][1][1] * 100:.0f}%</td><td>{RATES["resident"][1][1] * 100:.0f}%</td></tr>
<tr><th>Standard deduction for work expenses</th><td>None: claim actual expenses with records</td><td>Up to ${RATES["standard_deduction"]:,}, no receipts needed</td></tr>
<tr><th>No Medicare levy at or below</th><td>${PY["medicare"]["low"]:,}</td><td>${RATES["medicare"]["low"]:,} (2026-27 figure not yet published)</td></tr>
<tr><th>No Medicare levy for families at or below</th><td>${PY["medicare"]["family"]:,} + ${PY["medicare"]["family_child"]:,} per child</td><td>${RATES["medicare"]["family"]:,} + ${RATES["medicare"]["family_child"]:,} per child (2026-27 figure not yet published)</td></tr>
<tr><th>Employer super stops above (maximum contribution base)</th><td>${PY["max_contribution_base"] // 4:,} a quarter</td><td>${RATES["super_caps"]["max_contribution_base"]:,} a year (Payday Super)</td></tr>
<tr><th>HELP repayments start above</th><td>${PY["help"]["threshold"]:,}</td><td>${RATES["help"]["threshold"]:,}</td></tr>
<tr><th>Low income tax offset</th><td colspan="2">Up to ${RATES["lito"]["max"]}, phasing out by ${RATES["lito"]["zero_at"]:,}</td></tr>
</tbody></table></div>
<h2>Good to know</h2>
<ul><li><strong>The $1,000 standard deduction:</strong> the ATO says the standard deduction for work-related expenses of up to ${RATES["standard_deduction"]:,} (also called the $1,000 instant tax deduction) does not apply to 2025-26 returns and first applies in the 2026-27 return you lodge from July 2027. We use it when it is more than the work expenses you type in. Check the ATO for who can use it.</li>
<li><strong>Work expenses:</strong> you must have spent the money yourself and not been reimbursed, it must relate directly to earning your income, and you need a record to prove it.</li>
<li><strong>Why people get a bill:</strong> two jobs both claiming the tax-free threshold, side income with no tax taken out (see the <a href="abn-tax.html">ABN tax calculator</a>), or a HELP debt you didn't tell your employer about.</li>
<li><strong>Personal super contributions:</strong> if you paid money into super from your after-tax pay, you can usually claim it as a deduction. You must give your fund a notice of intent and get its acknowledgement before you lodge (or claim it later by amending). The fund then takes 15% contributions tax, and the amount counts toward the concessional cap (${RATES["prior_years"]["2025-26"]["concessional_cap"]:,} for 2025-26, ${RATES["super_caps"]["concessional"]:,} for {RATES["year"]}) with your employer's super and salary sacrifice. From age 67 you need to meet the work test or an exemption. Some funds, such as untaxed and Commonwealth defined benefit funds, are excluded. See how it changes your super with the <a href="super-calculator.html">super calculator</a>.</li>
<li><strong>HELP repayment income</strong> is your taxable income plus reportable fringe benefits, reportable super contributions (salary sacrifice and personal deductible contributions), net investment losses and exempt foreign employment income. So claiming a super deduction lowers your income tax but not your HELP repayment.</li>
<li><strong>Medicare levy for families:</strong> if you had a spouse on 30 June or sole care of dependent children, you pay no Medicare levy when your family taxable income is ${PY["medicare"]["family"]:,} or less, plus ${PY["medicare"]["family_child"]:,} for each dependent child (2025-26). Just above that the levy is phased in: it is cut by 2% of the family threshold less 8% of the family income over it, and shared between you and your spouse by taxable income if your spouse pays levy too. This only applies when your own taxable income is over ${PY["medicare"]["high"]:,}; below that the single reduction already applies. The ATO hasn't published the 2026-27 thresholds yet (they usually rise after the May Budget), so we use the 2025-26 figures for both years.</li>
<li><strong>Medicare levy surcharge:</strong> Australian residents earning over ${MLS["years"][RATES["year"]]["single"][0]:,} (single, {RATES["year"]}) without private hospital cover pay an extra 1% to 1.5%. Families have higher thresholds and we use your spouse's income and children for the tier. Compare cover with the surcharge using the <a href="medicare-levy-surcharge.html">MLS and rebate calculator</a>.</li>
<li><strong>Private health insurance rebate at tax time:</strong> most people take the rebate as a lower premium, at a tier they pick with their insurer. When you lodge, the ATO works out the rebate you were really entitled to from your income for MLS purposes (and your age). If your insurer gave you too much, the difference is added to your tax bill; if too little, or you paid full premiums, you get it back in your refund. Your private health statement shows the premiums and the rebate received.</li>
<li><strong>Rental and investment losses:</strong> a net rental or share investment loss is deducted from your other income, but it is added back when the ATO works out HELP repayments, the Medicare levy surcharge and the private health rebate tier.</li>
<li><strong>Employer super and the cap:</strong> employers only have to pay super guarantee on earnings up to the maximum contribution base (${PY["max_contribution_base"] // 4:,} a quarter in 2025-26, ${RATES["super_caps"]["max_contribution_base"]:,} a year from 1 July 2026 under Payday Super), so we stop counting employer super there when checking the concessional cap.</li>
<li><strong>Not included:</strong> seniors and pensioners thresholds (SAPTO), Medicare levy reduction passed to a spouse when yours is used up, capital gains, exempt foreign employment income, and part-year residency.</li></ul>
<p class="small muted">General information, not tax advice. Your actual result comes from the ATO when you lodge. Lodge free through myTax in myGov, or use a registered tax agent.</p>
{sources(RATES["refund_sources"])}""",
        "abn-tax": f"""<h1>ABN tax calculator for sole traders and contractors</h1>
<p class="lead">On an ABN nobody takes tax out of your pay, so you have to put it aside yourself. Enter what you invoice and spend in {RATES["year"]} to see your tax with the small business income tax offset, how much to set aside each week, whether you need GST, and the hourly ABN rate that matches an employee job.</p>
{tool_box("abn", '<div class="row">' + field("invoiced", "ABN income for the year, without GST ($)", 70000, "What you invoice or get paid") + field("expenses", "Business expenses ($)", 5000, "Tools, phone, car, insurance, fees")
  + field("wages", "Wages from a job (if any) ($)", 0, "Before tax") + field("withheld", "Tax withheld from those wages ($)", 0, "From your payslips or income statement")
  + field("super", "Personal super contributions you'll claim ($)", 0, "Needs a notice of intent to your fund")
  + '<label class="field"><span>Residency for tax</span><select id="kind"><option value="resident">Australian resident</option><option value="whm">Working holiday maker</option><option value="foreign">Foreign resident</option></select></label>'
  + '<label class="field"><span>HELP or student loan?</span><select id="help"><option value="no">No</option><option value="yes">Yes</option></select></label>'
  + '<label class="field"><span>Rideshare or taxi driving?</span><select id="ride"><option value="no">No</option><option value="yes">Yes (Uber, DiDi, Ola, taxi)</option></select></label>'
  + field("emprate", "Compare with an employee rate ($ an hour)", 35, "Base rate without casual loading; 0 to hide") + field("phdays", "Public holidays a year", 10, "Weekday public holidays in your state") + '</div>')}
<h2>How tax works on an ABN</h2>
<ul><li><strong>Same tax rates as everyone else.</strong> A sole trader pays tax on all their income, business income included, at their individual tax rate, and reports it in their own tax return: there is no separate business return. Residents keep the ${RATES["resident"][0][0]:,} tax-free threshold across all their income, and pay the 2% Medicare levy.</li>
<li><strong>Small business income tax offset.</strong> If your business turnover is under ${AB["sbito_turnover"]:,}, the ATO reduces your tax by {AB["sbito_rate"] * 100:.0f}% of the tax on your net small business income, up to ${AB["sbito_max"]:,} a year. It is worked out when you lodge; you don't need to apply. We count the tax at normal rates before other offsets and without the Medicare levy, and share it by how much of your taxable income is business profit.</li>
<li><strong>Put money aside.</strong> No tax is withheld from ABN payments. Moving the "set aside" amount to a separate account each week avoids a big bill at tax time.</li>
<li><strong>PAYG instalments.</strong> Once your latest return shows ${AB["payg_income"]:,} or more of business and investment income, ${AB["payg_tax"]:,} or more of tax payable and estimated tax of ${AB["payg_notional"]:,} or more, the ATO puts you on PAYG instalments: you pay next year's tax quarterly as you earn it. You can also join voluntarily, which the ATO suggests for new businesses.</li></ul>
<h2>GST on an ABN</h2>
<ul><li>You must register for GST within {AB["gst_register_days"]} days once your GST turnover reaches ${AB["gst_threshold"]:,} a year (${150000:,} for non-profits). Then you add 10% to your prices and lodge activity statements.</li>
<li><strong>Rideshare and taxi drivers</strong> must register for GST from the start, whatever their turnover.</li>
<li>Type your income without GST above: GST you collect belongs to the ATO, not you. Use the <a href="gst-calculator.html">GST calculator</a> to take GST out of a total and estimate your BAS.</li></ul>
<h2>Super and leave on an ABN</h2>
<ul><li><strong>No super is paid for you.</strong> Sole traders don't have to pay super guarantee for themselves, but can make personal super contributions and usually claim them as a tax deduction (see the <a href="super-calculator.html">super calculator</a>).</li>
<li><strong>Contractors paid mainly for their labour may still get super.</strong> The ATO says a business generally must pay {RATES["super_rate"] * 100:.0f}% super to a contractor whose contract is mainly (more than half) for their personal labour and skills, not for a result, and who can't delegate the work. It doesn't matter if the contractor has an ABN.</li>
<li><strong>No paid leave.</strong> Employees get {AB["annual_leave_weeks"]} weeks of paid annual leave, {AB["personal_leave_days"]} days of paid personal (sick and carer's) leave and paid public holidays under the National Employment Standards. On an ABN you aren't paid for those weeks, which is why the comparison above spreads an employee's yearly pay and super over fewer billable weeks.</li>
<li><strong>Employee or contractor?</strong> An ABN doesn't make you a contractor. If you work set hours, under direction, with the business's tools, you may legally be an employee with a right to award pay, super and leave. Check with the <a href="https://www.ato.gov.au/individuals-and-families/jobs-and-employment-types/employee-or-independent-contractor-what-s-the-difference">ATO employee or contractor guidance</a> and the <a href="payslip-checker.html">payslip checker</a>.</li></ul>
<p>Compare with a normal job using the <a href="{up}index.html">take-home pay calculator</a>, or check your whole return with the <a href="tax-refund.html">tax refund estimator</a>.</p>
<p class="small muted">General information, not tax advice. Not included: business losses and the non-commercial loss rules, personal services income rules, depreciation, other offsets, and the Medicare levy surcharge. Figures checked on the ATO pages below on {AB["checked"]}. For your situation, ask a registered tax agent or the ATO.</p>
{sources(RATES["abn_sources"])}""",
        "gst-calculator": f"""<h1>GST calculator: add or remove GST</h1>
<p class="lead">GST in Australia is {GT["rate"] * 100:.0f}% on most goods and services. Type a price to add GST, or to find the GST already inside a total. Below it, estimate what you'd pay or get back on your next quarterly BAS.</p>
{tool_box("gst", '<div class="row">' + field("amount", "Price ($)", 100) + '<label class="field"><span>This price is</span><select id="mode"><option value="add">Without GST (add it)</option><option value="inc">With GST included (take it out)</option></select></label></div>')}
<p class="small"><strong>By hand:</strong> to add GST, multiply by 1.1. To find the GST in a total, divide by 11. The GST in $110 is $10, not $11, because 10% was added to $100. The ATO's rule for a single sale is to round the GST to the nearest cent, with half a cent rounded up.</p>
<h2 id="bas">Quarterly BAS estimate</h2>
<p>For sole traders and small businesses registered for GST. Use the totals from your records for one quarter.</p>
{tool_box("bas", '<div class="row">' + field("sales", "Sales with GST, including the GST ($)", 22000, "The full amount customers paid") + field("free", "GST-free and input-taxed sales ($)", 0, "Sales with no GST in the price")
  + field("purchases", "Business purchases with GST, including the GST ($)", 3300, "Only the business share. Leave out wages and anything with no GST")
  + field("instalment", "PAYG instalment ($)", 0, "Your own income tax instalment, if the ATO has set one") + field("withheld", "Tax withheld from employees' pay ($)", 0, "Only if you have staff") + '</div>')}
<h2>BAS due dates {RATES["year"]}</h2>
<div class="tablewrap"><table class="result fit"><thead><tr><th>Quarter</th><th>Lodge and pay by</th></tr></thead><tbody>{"".join(f"<tr><th>{q}</th><td>{d}</td></tr>" for q, d in GT["bas_quarters"])}</tbody></table></div>
<p>If the due date is on a weekend or public holiday, you have until the next business day. 28 February 2027 is a Sunday and Monday 1 March 2027 is a public holiday in Western Australia, so check the date on your own BAS. If you lodge online you may get 2 extra weeks. Businesses with GST turnover of ${GT["monthly_turnover"]:,} or more lodge monthly, by the 21st of the next month.</p>
<h2>What goes on the BAS</h2>
<ul><li><strong>G1, total sales:</strong> all sales, including GST-free and input-taxed ones. You choose whether to show it with or without GST, and say which.</li>
<li><strong>1A, GST on sales:</strong> the GST you collected.</li>
<li><strong>1B, GST on purchases:</strong> the GST credits you can claim. If this is more than 1A, the difference is a refund.</li>
<li>These are the only GST labels under Simpler BAS, which is for businesses with GST turnover under ${GT["simpler_bas_turnover"]:,}.</li></ul>
<h2>When you can claim GST back</h2>
<ul><li>You must be registered for GST, the price must have included GST, and the purchase must be at least partly for your business. If it's partly private, claim only the business share.</li>
<li>For purchases over ${GT["tax_invoice_over"]:.2f} (including GST) you need a tax invoice. A receipt is enough below that.</li>
<li>There is a {GT["credit_years"]}-year time limit on claiming credits.</li>
<li>You generally can't claim GST on costs of making input-taxed sales, such as renting out a home.</li></ul>
<h2>Sales with no GST</h2>
<ul><li><strong>GST-free:</strong> most basic food, some education, medical, health and care services, eligible childcare, and exports. You don't charge GST but can still claim credits on your costs.</li>
<li><strong>Input-taxed:</strong> residential rent and financial supplies, such as lending money. No GST is charged and you generally can't claim credits.</li></ul>
<h2>Do you need to charge GST?</h2>
<ul><li>You must register within {AB["gst_register_days"]} days once your GST turnover reaches ${AB["gst_threshold"]:,} a year. Rideshare and taxi drivers must register whatever they earn.</li>
<li>If you're registered and a customer asks for a tax invoice, give them one within {GT["invoice_days"]} days, unless the sale is ${GT["tax_invoice_over"]:.2f} or less.</li>
<li>If you're not registered, don't put the words "tax invoice" on your invoices.</li></ul>
<p>GST isn't your only bill on an ABN: see how much income tax to set aside with the <a href="abn-tax.html">ABN tax calculator</a>.</p>
<p class="small muted">General information, not tax advice. The BAS estimate assumes GST is exactly 1/11 of the amounts you enter. It leaves out GST adjustments, imports, fuel tax credits, the margin scheme and other taxes on the form. Figures checked on the ATO pages below on {GT["checked"]}. For your situation, ask a registered tax or BAS agent.</p>
{sources(RATES["gst_sources"])}""",
        "medicare-levy-surcharge": f"""<h1>Medicare levy surcharge calculator: should you get private hospital cover?</h1>
<p class="lead">If you earn over ${MLS["years"][RATES["year"]]["single"][0]:,} (single) or ${MLS["years"][RATES["year"]]["family"][0]:,} (family) in {RATES["year"]} and don't hold private hospital cover, the ATO adds a Medicare levy surcharge (MLS) of 1% to 1.5% at tax time. Enter your figures to see your tier, the surcharge, your private health insurance rebate, and whether a basic hospital policy would cost you less.</p>
{tool_box("mls", '<div class="row"><label class="field"><span>Income year</span><select id="year">' + "".join(f'<option value="{y}"{" selected" if y == RATES["year"] else ""}>{y}</option>' for y in MLS["years"]) + '</select></label>'
  + '<label class="field"><span>Family status</span><select id="status"><option value="single">Single (no spouse or dependent children)</option><option value="family">Family (spouse or dependent children)</option></select></label>'
  + field("kids", "Dependent children", 0, "Under 21, or 21-24 and a full-time student") + field("taxable", "Your taxable income ($)", 110000)
  + field("rfb", "Reportable fringe benefits ($)", 0, "On your income statement") + field("rsc", "Reportable super contributions ($)", 0, "Salary sacrifice + personal deductible")
  + field("invloss", "Net investment losses ($)", 0, "Rental and share losses") + field("spouse", "Spouse's income for MLS purposes ($)", 0, "Families only")
  + field("days", "Days without hospital cover", 365, "365 = the whole year") + '<label class="field"><span>Oldest person on the policy</span><select id="age"><option value="u65">Under 65</option><option value="65">65 to 69</option><option value="70">70 or over</option></select></label>'
  + field("premium", "Hospital cover premium for a year ($)", 1500, "Before the rebate: use a real quote") + '</div>')}
<h2>Medicare levy surcharge thresholds and rates</h2>
<div class="tablewrap"><table class="result"><thead><tr><th>Tier</th><th>MLS rate</th>""" + "".join(f'<th>Single {y}</th><th>Family {y}</th>' for y in MLS["years"]) + f"""</tr></thead><tbody>
""" + "".join(f'<tr><th>{"Base tier" if t == 0 else f"Tier {t}"}</th><td>{MLS["rates"][t] * 100:g}%</td>' + "".join(
    f'<td>{_tier_range(Y["single"], t)}</td><td>{_tier_range(Y["family"], t)}</td>' for Y in MLS["years"].values()) + "</tr>" for t in range(4)) + f"""
</tbody></table></div>
<p class="small">Family thresholds go up by ${MLS["child_add"]:,} for each dependent child after the first. The same tiers set your private health insurance rebate.</p>
<h2>Private health insurance rebate from 1 April 2026</h2>
<div class="tablewrap"><table class="result"><thead><tr><th>Oldest person covered</th><th>Base tier</th><th>Tier 1</th><th>Tier 2</th><th>Tier 3</th></tr></thead><tbody>
""" + "".join(f'<tr><th>{lab}</th>' + "".join(f"<td>{v:.3f}%</td>" for v in MLS["years"][RATES["year"]]["rebate_jul_mar"][k]) + "</tr>" for k, lab in (("u65", "Under 65"), ("65", "65 to 69"), ("70", "70 or over"))) + f"""
</tbody></table></div>
<p class="small">These rates apply from 1 April 2026 to 31 March 2027. The ATO publishes the rates from 1 April 2027 in March 2027; until then we use the same rates for April to June 2027. The rebate usually comes off your premium, or you claim it in your tax return.</p>
<h2>Good to know</h2>
<ul><li><strong>Income for MLS purposes</strong> is your taxable income plus reportable fringe benefits, reportable super contributions (salary sacrifice and personal deductible contributions) and net investment losses. Families add the spouse's income too. So salary sacrificing or negative gearing doesn't get you under the threshold.</li>
<li><strong>The surcharge itself</strong> is charged on your taxable income plus reportable fringe benefits, only for the days you (and your spouse and dependants) had no appropriate hospital cover.</li>
<li><strong>Appropriate cover</strong> means private patient hospital cover with an excess of ${MLS["excess"][0]:,} or less for a one-person policy, or ${MLS["excess"][1]:,} or less for other policies. Extras (general) cover alone doesn't count.</li>
<li><strong>Low-income spouse:</strong> in a family, you don't pay the surcharge if your own income for MLS purposes is at or under the Medicare levy low-income threshold (${RATES["prior_years"]["2025-26"]["medicare"]["low"]:,} for 2025-26), even when the family total is over the threshold.</li>
<li><strong>Visa holders:</strong> if you aren't entitled to Medicare (for example many temporary visa holders) and you get a Medicare levy exemption, you are also exempt from the surcharge for those days. Many student and work visas require overseas student or visitor health cover instead. Check the ATO's Medicare levy exemption categories (M1) for your situation.</li>
<li><strong>Not included:</strong> changes in family status during the year, family trust distribution amounts, exempt foreign employment income, Lifetime Health Cover loading and the age-based discount on premiums.</li></ul>
<p>See your whole tax position with the <a href="tax-refund.html">tax refund estimator</a>, or what you take home each pay with the <a href="{up}index.html">take-home pay calculator</a>.</p>
<p class="small muted">General information, not tax or financial advice. Figures checked on the ATO pages below on {MLS["checked"]}. The ATO works out your surcharge from your tax return. Compare hospital policies on the government's privatehealth.gov.au site.</p>
{sources(RATES["mls_sources"])}""",
        "novated-lease": f"""<h1>Novated lease calculator: electric car FBT exemption and 2027 changes</h1>
<p class="lead">A novated lease lets your employer pay for a car and its running costs out of your pre-tax salary. For an eligible electric car there is no fringe benefits tax (FBT), so the whole cost comes out before tax. Enter your salary and the car to see your pre-tax and after-tax deductions, the tax you save, and how it compares with paying for the same car with a loan.</p>
{tool_box("novated", '<div class="row">' + field("salary", "Your yearly salary before tax ($)", 100000)
  + '<label class="field"><span>Car</span><select id="car"><option value="ev">Electric (battery or hydrogen fuel cell)</option><option value="ice">Petrol, diesel, hybrid or plug-in hybrid</option></select></label>'
  + field("price", "Car price incl. GST ($)", 60000, "Excluding rego and stamp duty")
  + '<label class="field"><span>Lease starts</span><select id="start"><option value="before">Before 1 April 2027</option><option value="after">From 1 April 2027 (announced rules)</option></select></label>'
  + '<label class="field"><span>Lease term</span><select id="years">' + "".join(f'<option value="{y}"{" selected" if y == 3 else ""}>{y} year{"s" if y > 1 else ""} (residual {NOV["residual_pct"][str(y)]:.2f}%)</option>' for y in range(1, 6)) + '</select></label>'
  + field("rate", "Interest rate (% a year)", 8, "From your quote") + field("running", "Running costs a year with GST ($)", 3000, "Charging or fuel, servicing, tyres, insurance")
  + field("rego", "Registration a year ($)", 900, "Treated as GST-free") + field("fees", "Provider fees a year ($)", 0, "Management or admin fees")
  + '<label class="field"><span>Residency for tax</span><select id="kind"><option value="resident">Resident</option><option value="whm">Working holiday maker</option><option value="foreign">Foreign resident</option></select></label>'
  + '<label class="field"><span>HELP or student loan?</span><select id="help"><option value="no">No</option><option value="yes">Yes</option></select></label></div>')}
<h2>Electric car FBT exemption: who gets it</h2>
<p>Under the ATO's electric cars exemption your employer pays no FBT on a car (and its running costs) when all of these are true:</p>
<ul><li>it is a zero or low emissions vehicle (battery electric or hydrogen fuel cell);</li>
<li>it was first held and used on or after 1 July 2022;</li>
<li>it is used by a current employee or their family; and</li>
<li>luxury car tax has never been payable on it: the value must be under the LCT threshold for fuel-efficient vehicles, ${NOV["lct_fuel_efficient"]:,} in 2026-27.</li></ul>
<p>Plug-in hybrids stopped qualifying from 1 April 2025, except under arrangements already in place, which can keep the exemption in some conditions (see the ATO page).</p>
<h2>The 2027 changes (announced, not yet law)</h2>
<div class="tablewrap"><table class="result"><thead><tr><th>Lease starts</th><th>Electric car costing ${NOV["ev_proposal"]["full_cap"]:,} or less</th><th>Over ${NOV["ev_proposal"]["full_cap"]:,}, under the LCT threshold</th></tr></thead><tbody>
<tr><th>Before 1 April 2027</th><td>No FBT</td><td>No FBT</td></tr>
<tr><th>1 April 2027 to 31 March 2029</th><td>No FBT (0% rate)</td><td>25% less FBT (15% statutory rate)</td></tr>
<tr><th>From 1 April 2029</th><td colspan="2">25% less FBT for all electric cars under the LCT threshold</td></tr>
</tbody></table></div>
<p class="small">From the 2026-27 Budget (5 May 2026). The ATO says this measure is not yet law and that existing leases won't be affected. We will update this page when it passes.</p>
<h2>How the numbers work</h2>
<ul><li><strong>GST:</strong> the car is bought without GST (the credit is capped at one-eleventh of the ${NOV["car_limit"]:,} car limit for 2026-27), and lease payments and running costs come out of your pay without GST. Registration has little or no GST, so we treat it as GST-free.</li>
<li><strong>Residual (balloon):</strong> the ATO sets a minimum residual value by lease term (for example {NOV["residual_pct"]["3"]:.2f}% for 3 years). You pay it, plus GST, at the end to keep the car, or refinance it or trade the car in.</li>
<li><strong>Petrol, diesel and hybrid cars:</strong> FBT uses the statutory formula: {NOV["statutory"] * 100:.0f}% of the car's base value (price including GST, excluding rego and stamp duty) each year. Most leases use the employee contribution method: you pay that amount from after-tax pay, which brings the FBT to $0, and the rest comes from pre-tax pay. The FBT rate is {NOV["fbt_rate"] * 100:.0f}% with a {NOV["gross_up_1"]} gross-up ({NOV["fbt_year"]}).</li>
<li><strong>Reportable fringe benefits:</strong> an exempt electric car still appears on your income statement (taxable value times {NOV["gross_up_2"]}). You pay no tax on it, but it counts toward HELP repayments, the <a href="medicare-levy-surcharge.html">Medicare levy surcharge</a>, and some family and super tests.</li>
<li><strong>The comparison:</strong> a car loan at the same interest rate and term with the same balloon, plus running costs including GST, all paid from after-tax pay.</li>
<li><strong>Not included:</strong> stamp duty and on-road costs, days the car isn't available, Division 293, how a lower taxable income changes government payments, and tax on any car allowance you give up.</li></ul>
<p>Compare packaging everyday bills with the <a href="salary-packaging.html">salary packaging calculator</a>, or see your pay after tax with the <a href="{up}index.html">take-home pay calculator</a>.</p>
<p class="small muted">General information, not financial or tax advice. Lease quotes differ: check yours, and read the provider's fees. Figures checked on the ATO pages below on {NOV["checked"]}.</p>
{sources(RATES["novated_sources"])}""",
        "student-work-hours": f"""<h1>Student visa work hours and pay planner</h1>
<p class="lead">On a student visa (subclass 500) you can work up to {SW["limit_fortnight"]} hours a fortnight while your course is in session, and unlimited hours in scheduled course breaks. Enter your roster to check it against the limit and see what a year of part-time work pays after tax.</p>
<script>window.STUDENT_LIMIT={SW["limit_fortnight"]};window.NMW_CASUAL={MW["casual_hourly"]};</script>
{tool_box("student", '<div class="row">' + field("rate", "Hourly pay ($)", f"{MW['casual_hourly']:.2f}", "Adult casual minimum wage shown; use your award rate") + field("w1", "Hours in week 1 of a fortnight", 22) + field("w2", "Hours in week 2", 24)
  + '<label class="field"><span>Course</span><select id="course"><option value="cw">Coursework (bachelor, diploma, ELICOS, master&#39;s by coursework)</option><option value="research">Master&#39;s by research or doctorate (course started)</option></select></label>'
  + field("studyweeks", "Weeks your course is in session a year", 40, "Include exam weeks") + field("breakhrs", "Hours a week in course breaks", 38, "No limit in scheduled breaks")
  + '<label class="field"><span>Residency for tax</span><select id="kind"><option value="resident">Resident (studying 6+ months, usual for students)</option><option value="foreign">Foreign resident</option></select></label></div>')}
<h2>The work rules in plain words</h2>
<ul><li><strong>During your course:</strong> up to {SW["limit_fortnight"]} hours per fortnight during study terms and semesters, including exam periods, while your course is in session.</li>
<li><strong>Unlimited hours:</strong> during scheduled course breaks; after you finish the course on your CoE while your visa is still valid; if your course is deferred or suspended under the National Code; and from the start of a master's by research or doctorate.</li>
<li><strong>Watch out:</strong> a term break still counts toward the {SW["limit_fortnight"]}-hour limit if you are taking another course in it that counts toward your main course (unless it is a mandatory requirement listed on CRICOS).</li>
<li><strong>Every job counts:</strong> add up hours from all your jobs. Keep every two-week stretch at or under {SW["limit_fortnight"]} hours to stay safe, and check your exact visa conditions in VEVO.</li>
<li><strong>Your pay rights are the same as everyone's:</strong> at least the minimum wage or your award rate (adult casual minimum ${MW["casual_hourly"]:.2f} an hour from {MW["from"]}), penalty rates, and {RATES["super_rate"] * 100:.0f}% super, whatever your visa. Check a payslip with the <a href="payslip-checker.html">payslip checker</a>.</li></ul>
<h2>Tax for students</h2>
<p>If you study in Australia for more than six months, the ATO usually treats you as a resident for tax: the ${RATES["resident"][0][0]:,} tax-free threshold applies. Give your employer your tax file number and claim the tax-free threshold on one job only. Employers pay super on top; you can claim it back when you leave Australia. More in our <a href="{up}guides/student-visa-tax.html">international student tax guide</a>.</p>
<p class="small muted">General information only, not immigration or tax advice. Visa rules change: we checked the official pages on {SW["checked"]}. Breaking a visa condition can lead to visa cancellation, so check your own conditions in VEVO or with Home Affairs, or ask a registered migration agent.</p>
{sources(SW["sources"] + MW["sources"][:1])}""",
        "working-holiday-regional-work": f"""<h1>Working holiday regional work planner (88 or 120 days)</h1>
<p class="lead">The rules for a second or third working holiday visa (subclass 417 or 462) change on 1 March 2027. A second visa will need {WR["days_second_new"]} days of specified work instead of {WR["days_second_now"]}, and everyone except UK passport holders will need an invitation before applying. Enter your dates to see which rules you can use and what the work pays after tax.</p>
<script>window.WHM={json.dumps({k: WR[k] for k in ("days_second_now", "days_second_new", "days_third", "transition_ends", "new_rules_from")})};window.HORTI_CASUAL={casual(HL1)};</script>
{tool_box("whm", '<div class="row">'
  + '<label class="field"><span>Passport</span><select id="passport"><option value="other">Any other passport</option><option value="uk">United Kingdom</option></select></label>'
  + '<label class="field"><span>Visa you want next</span><select id="next"><option value="second">Second working holiday visa</option><option value="third">Third working holiday visa</option></select></label>'
  + field("start", "Specified work start date", "2026-12-15", "First day of farm, regional or other specified work", kind="date")
  + field("done", "Days of specified work already done", 0)
  + field("rate", "Hourly pay ($)", f"{casual(HL1):.2f}", f"Horticulture Award Level 1 casual rate shown (${HL1:.2f} + 25%)")
  + field("hours", "Hours a week", 38) + '</div>')}
<h2>What changes and when</h2>
<div class="tablewrap"><table class="result"><thead><tr><th>Date</th><th>What happens</th></tr></thead><tbody>
<tr><th>{WR["registration_opens"]}</th><td>Registration opens for second and third visas. You can register before you finish your specified work.</td></tr>
<tr><th>{WR["first_round"]}</th><td>First selection and invitation round, then rounds each month.</td></tr>
<tr><th>28 February 2027</th><td>Last day to apply the old way: finish your specified work ({WR["days_second_now"]} days for a second visa) and lodge a valid application by this date. No invitation needed.</td></tr>
<tr><th>1 March 2027</th><td>You need an invitation to apply (unless you hold a UK passport). A second visa needs {WR["days_second_new"]} days of specified work. A third visa still needs {WR["days_third"]} days.</td></tr>
</tbody></table></div>
<h2>The new rules in plain words</h2>
<ul><li><strong>Days you've already done still count.</strong> Work done before 1 March 2027 counts toward the {WR["days_second_new"]} days.</li>
<li><strong>Calendar days, not shifts.</strong> Home Affairs says the {WR["days_second_new"]} days are counted as eligible calendar days, not shifts, so part-time or irregular work may take longer. The planner above shows the earliest possible finish; check how your own days count on the Home Affairs specified work pages.</li>
<li><strong>Registering is not a visa.</strong> Being selected gives you a "Next Year Regional Work Guarantee": an invitation to apply within {WR["invitation_valid_months"]} months once you meet all the requirements. It does not guarantee a visa, and it does not extend your current visa. If you are not invited, you must leave before your visa ends; you can still be invited in a later round from overseas.</li>
<li><strong>Registration lasts until 30 June.</strong> To stay in later rounds, register again from 1 July.</li>
<li><strong>Invited in January or February 2027?</strong> You must wait until 1 March 2027 to lodge, and you must be in the same place (in Australia or overseas) when you lodge and when the visa is granted.</li>
<li><strong>UK passport holders</strong> have not needed specified work for second and third Working Holiday visas since {WR["uk_no_specified_work_from"]}, and don't need to register.</li></ul>
<h2>Your pay on a farm</h2>
<ul><li><strong>Award pay applies to you.</strong> Under the <a href="{up}pay-rates/horticulture.html">Horticulture Award</a> the Level 1 rate is ${HL1:.2f} an hour, or ${casual(HL1):.2f} for casuals with the 25% loading.</li>
<li><strong>Piece rates have a floor.</strong> A pieceworker must be paid at least the hourly rate for the hours worked each day, or their piece earnings if higher. Piece rates must let an average competent worker earn at least 15% above the hourly rate, and you must get a signed piecework record before piecework starts.</li>
<li><strong>Tax:</strong> {RATES["whm"][0][1] * 100:.0f}% from your first dollar up to ${RATES["whm"][0][0]:,} if your employer is registered to employ working holiday makers. See the <a href="{up}guides/backpacker-tax.html">backpacker tax guide</a>.</li>
<li><strong>Super:</strong> your employer adds {RATES["super_rate"] * 100:.0f}% on top. You can claim it when you leave Australia.</li>
<li><strong>Keep every payslip.</strong> They are your record of the days you worked. Check them with the <a href="payslip-checker.html">payslip checker</a>.</li></ul>
<h2>The 6-month limit with one employer</h2>
<p>Working holiday visas have condition 8547: usually no more than 6 months with the same employer. You can work longer without asking in plant and animal cultivation anywhere in Australia, natural disaster recovery, and the critical sectors (agriculture, health, aged and disability care, childcare, tourism and hospitality), and in some northern Australia industries. Home Affairs says these exemptions apply until the Government decides otherwise.</p>
<p class="small muted">General information only, not immigration or tax advice. We checked the Home Affairs pages on {WR["checked"]}; the rules for specified work types, eligible postcodes and how days count are on the Home Affairs specified work pages. Check them, or ask a registered migration agent, before you rely on a date.</p>
{sources(WR["sources"])}""",
        "pay-rise": f"""<h1>Pay rise calculator: what you take home after tax</h1>
<p class="lead">Got a pay rise, a new job offer or a promotion? Enter your pay now and the rise (as a % or your new pay) to see the extra you take home each week after tax, Medicare levy and HELP, using {RATES["year_long"]} tax rates. It also compares your rise with inflation and with the award rise.</p>
{tool_box("payrise", '<div class="row">' + field("pay", "Your pay now ($)", 70000) + '<label class="field"><span>per</span><select id="per"><option value="year">year</option><option value="month">month</option><option value="fortnight">fortnight</option><option value="week">week</option><option value="hour">hour</option></select></label>' + field("hours", "Hours a week", 38, "Used for hourly pay")
  + '<label class="field"><span>Rise given as</span><select id="how"><option value="pct">% rise</option><option value="new">New pay (same period)</option></select></label>' + field("rise", "Rise % or new pay", MW["increase_pct"])
  + '<label class="field"><span>Tax status</span><select id="kind"><option value="resident">Australian resident for tax</option><option value="whm">Working holiday maker</option><option value="foreign">Foreign resident</option></select></label>'
  + '<label class="field"><span>HELP or student loan?</span><select id="help"><option value="0">No</option><option value="1">Yes</option></select></label>'
  + field("cpi", "Inflation (% a year)", WORK["cpi"]["annual_pct"], "ABS CPI, " + WORK["cpi"]["period"]) + '</div>')}
<h2>Does a pay rise push me into a higher tax bracket?</h2>
<p>Only the part of your income above each threshold is taxed at the higher rate, so a rise never lowers your income tax take-home by itself. What you keep from each extra dollar depends on your marginal rate: tax, plus the 2% Medicare levy for residents, plus any HELP repayment. The table shows this as "share of the rise you keep".</p>
<ul><li><strong>Medicare levy surcharge.</strong> If you don't have private hospital cover, a rise that takes your income past ${RATES["mls"]["years"][RATES["year"]]["single"][0]:,} (singles) can add a surcharge of 1% or more on your whole income. Check with the <a href="medicare-levy-surcharge.html">Medicare levy surcharge calculator</a>.</li>
<li><strong>Award workers.</strong> The Fair Work Commission raised the national minimum wage and modern award minimum rates by {MW["increase_pct"]}% from {MW["from"]}. If you are paid the award minimum, your rate must have gone up at least that much. Check your rate on the <a href="{up}pay-rates/index.html">pay rates pages</a> or with the <a href="payslip-checker.html">payslip checker</a>.</li>
<li><strong>Super.</strong> Your employer pays {RATES["super_rate"] * 100:.0f}% super on top of your ordinary pay, so a rise lifts your super too. Super isn't included in take-home.</li>
<li><strong>Inflation.</strong> The ABS consumer price index rose {WORK["cpi"]["annual_pct"]}% in the {WORK["cpi"]["period"]} (released {WORK["cpi"]["released"]}). A rise smaller than inflation means your pay buys less than it did a year ago, even though the dollar amount went up.</li>
<li><strong>Back pay.</strong> If a rise is paid late for earlier pay periods, the ATO treats it as a back payment: your employer works out the tax to withhold from it with ATO Schedule 5 (Schedule 15 for working holiday makers). Your actual tax for the year is settled when you lodge your tax return.</li></ul>
<p class="small muted">General information only, not tax advice. Tax includes the low income tax offset for residents. It leaves out other offsets, deductions, the Medicare levy surcharge and fringe benefits.</p>
{sources(RATES["sources"][:3] + MW["sources"] + WORK["cpi"]["sources"] + [["ATO: Schedule 5, tax table for back payments, commissions and bonuses (payments from 1 July 2026)", "https://www.ato.gov.au/tax-rates-and-codes/schedule-5-tax-table-for-back-payments-commissions-bonuses-and-similar-payments/about-this-schedule"]])}""",
        "pay-converter": f"""<h1>Pay converter: hourly to yearly and back</h1>
<p class="lead">Convert any pay amount between hourly, daily, weekly, fortnightly, monthly and yearly, before tax.</p>
{tool_box("convert", '<div class="row">' + field("amount", "Pay ($)", f"{nmw:.2f}") + '<label class="field"><span>per</span><select id="per"><option value="hour">hour</option><option value="day">day</option><option value="week">week</option><option value="fortnight">fortnight</option><option value="month">month</option><option value="year">year</option></select></label>' + field("hours", "Hours a week", 38) + field("days", "Days a week", 5) + '</div>')}
<p>See what that is after tax with the <a href="{up}index.html">take-home pay calculator</a>.</p>""",
    }
    for slug, title, desc in TOOLS:
        if slug not in bodies:  # built elsewhere (payslip checker lives in awards.py, it needs awards.json)
            continue
        body = (f'<p class="crumbs"><a href="{up}index.html">Calculator</a> › <a href="{up}tools/index.html">Work tools</a> › {esc(title)}</p>'
                f'<article>{bodies[slug]}</article>{ad_slot()}{more_tools(up, slug)}{cross_sell(up)}')
        out[f"tools/{slug}.html"] = page(f"tools/{slug}.html", f"{title} ({WORK['minimum_wage']['from'][-4:]})", desc, body, up)

    cards = "".join(f'<a class="card" href="{slug}.html"><strong>{esc(t)}</strong><span>{esc(d)}</span><em>Open →</em></a>' for slug, t, d in TOOLS)
    cards += f'<a class="card" href="{up}public-holidays/index.html"><strong>Public holidays and holiday pay calculator</strong><span>Public holiday dates for every state, and what you earn working one.</span><em>Open →</em></a>'
    out["tools/index.html"] = page("tools/index.html", "Free Australian work and pay tools", "Payslip checker, penalty rates, casual vs permanent, leave, notice and redundancy, salary packaging and pay conversion tools for Australian workers.",
                                   f'<h1>Work and pay tools</h1><p class="lead">Free tools for everyone working in Australia. Nothing you type leaves your device.</p><div class="cards">{cards}</div>{cross_sell(up)}', up)
    out["pay-rates/index.html"] = minimum_wage_page(page, ad_slot, cross_sell)
    return out


def more_tools(up: str, skip: str) -> str:
    links = "".join(f'<li><a href="{up}tools/{s}.html">{esc(t)}</a></li>' for s, t, _ in TOOLS if s != skip)
    return f'<section><h2>More work tools</h2><ul class="list">{links}</ul></section>'


def minimum_wage_page(page, ad_slot, cross_sell) -> str:
    up = "../"
    weekly, hourly = MW["weekly"], MW["hourly"]
    junior = "".join(f"<tr><td>{a}</td><td>{p}%</td><td>{money2(hourly * p / 100)}</td><td>{money2(hourly * p / 100 * 1.25)}</td></tr>" for a, p in MW["junior_pct"])
    awards_list = award_index_html(up)
    body = f"""<p class="crumbs"><a href="{up}index.html">Calculator</a> › Pay rates</p>
<h1>Minimum wage and award pay rates in Australia</h1>
<p class="lead">From {MW["from"]} the national minimum wage is <strong>{money2(hourly)} an hour</strong> or {money2(weekly)} for a 38-hour week, after a {MW["increase_pct"]}% rise. Casuals on the minimum wage get at least {money2(MW["casual_hourly"])} an hour, including the 25% casual loading.</p>
<div class="stats">
  <div><span>Minimum hourly</span><strong>{money2(hourly)}</strong></div>
  <div><span>Minimum weekly (38 hrs)</span><strong>{money2(weekly)}</strong></div>
  <div><span>Casual minimum</span><strong>{money2(MW["casual_hourly"])}</strong></div>
  <div><span>Full-time yearly</span><strong>${weekly * 52:,.0f}</strong></div>
</div>
<p>A new entry-level rate of {money2(MW["entry_hourly"])} an hour ({money2(MW["entry_weekly"])} a week) can apply only for the first six months of employment. Most workers are covered by an award, which sets a higher minimum for their industry and level.</p>
{ad_slot()}
<section><h2>Find your award</h2><p>Know your job but not your award? See <a href="{up}jobs/index.html">pay rates by job</a>.</p>{awards_list}</section>
<section><h2>Junior minimum rates (award-free)</h2>
<p>Workers under 21 who aren't covered by an award get a percentage of the adult minimum. Awards can set their own junior rates: see <a href="{up}pay-rates/junior.html">junior pay rates by award</a>. Apprentices have their own rates: see <a href="{up}pay-rates/apprentice.html">apprentice pay rates by award</a>.</p>
<div class="tablewrap"><table class="result"><thead><tr><th>Age</th><th>% of adult</th><th>Hourly</th><th>Casual hourly</th></tr></thead><tbody>{junior}</tbody></table></div></section>
<section><h2>What full-time minimum wage takes home</h2><p>${weekly * 52:,.0f} a year is <a href="{up}tools/pay-converter.html">{money2(weekly)} a week before tax</a>. Use the <a href="{up}index.html">take-home calculator</a> to see it after tax for your visa.</p></section>
{sources(MW["sources"])}
{cross_sell(up)}"""
    return page("pay-rates/index.html", f"Minimum wage Australia {MW['from'][-4:]}: {money2(hourly)} an hour, and award pay rates",
                f"Australia's minimum wage from {MW['from']} is {money2(hourly)} an hour ({money2(weekly)} a week). Casual, junior and award pay rates by industry.", body, up)


def award_index_html(up: str) -> str:
    p = HERE / "awards.json"
    if not p.exists():
        return '<p>Award-by-award pay rates are coming soon. Until then, use the <a href="https://www.fairwork.gov.au/pay-and-wages/minimum-wages/pay-guides">Fair Work pay guides</a>.</p>'
    data = json.loads(p.read_text(encoding="utf-8"))
    return '<ul class="cards">' + "".join(
        f'<li><a class="card" href="{up}pay-rates/{a["slug"]}.html"><strong>{esc(a["short"])}</strong><span>From {money2(a["min_hourly"])} an hour. {esc(a["blurb"])}</span><em>See all levels →</em></a></li>'
        for a in data["awards"]) + "</ul>"
