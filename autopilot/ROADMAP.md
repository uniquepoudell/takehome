# Roadmap (top = next)

- [ ] Payslip checker v2: fill evening/night and overtime rates from award tables, Sunday by level for Fast food, casual columns for Restaurants, junior/apprentice base rate by age
- [ ] Junior rates on the hub for job-specific tables (childcare L1-2, health support services, trolley collectors, storage % of grade 1)
- [ ] SCHADS, Nurses, Aged care, Childcare: clearer labels for pay point tables, then turn on their level pages (remove from LEVEL_SKIP in awards.py)
- [ ] Super: personal deductible contributions (notice of intent) in the super calculator; index co-contribution thresholds in the projection
- [ ] Tax refund v2: add MLS and rebate (logic now in tax.mls / tools.js mls) into the refund estimate, spouse/family Medicare thresholds, reportable fringe benefits and super for HELP
- [ ] Novated lease v2: watch the EV FBT bill (Treasury Laws Amendment (Tax Reform No. 4) Bill 2026), then update rates.json `novated.ev_proposal`; add Medicare levy surcharge impact of the reportable benefit
- [ ] Pay rise calculator and "pay increase from 1 July" pages per award
- [ ] Manufacturing apprentice rates (clause 21: $ per stage by school year completed, 4 column pairs; parser skips it today) and adult apprentice rates (21+) for all awards
- [ ] Apprentice dollar rates where the award gives only % (needs each award's "standard rate" definition, e.g. Retail Level 4, Electrical grade 5)
- [ ] Occupation pages (nurse, chef, electrician, truck driver...) linking award + salary pages
- [ ] Working holiday 88-day regional work guide
- [ ] Nepali, Hindi, Chinese, Vietnamese translations of the main calculator
- [ ] Email "pay rate change" alerts (needs owner to pick a newsletter tool)

## Done
- 2026-12-07: novated lease calculator (/tools/novated-lease.html): EV FBT exemption (LCT fuel-efficient threshold check), announced 1 April 2027 changes as an option ($75k cap, 15% rate above; NOT yet law, switch to law when the bill passes), employee contribution method for petrol/hybrid cars, GST credit capped at the car limit, ATO minimum residuals, reportable fringe benefit counted for HELP, comparison with a car loan; figures in rates.json `novated` (car limit and LCT threshold roll forward each July, FBT rates each April)
- 2026-12-06: Medicare levy surcharge and private health rebate calculator (/tools/medicare-levy-surcharge.html): MLS tier from income for MLS purposes (taxable + RFB + reportable super + net investment losses, + spouse for families, +$1,500 per child after the first), surcharge prorated by days without cover, low-income spouse exemption, rebate % by age blended Jul-Mar/Apr-Jun, cover-vs-surcharge comparison; 2025-26 and 2026-27 figures in rates.json `mls` (add next year each July; 1 April 2027 rebate rates due March 2027)
- 2026-12-05: public holidays hub (/public-holidays/) + 8 state pages: rest of 2026 and all of 2027 from the FWO national lists (holidays.json; add 2028 when FWO publishes it, fill VIC AFL Grand Final Friday 2027 when announced), Christmas/New Year table by state, public holiday pay calculator (award % prefilled for 6 awards), award holiday rate examples, NES rights (FWO "not working on public holidays")
- 2026-12-04: student visa work hours planner (/tools/student-work-hours.html): roster check against 48 hours a fortnight (warning when over; no limit for master's by research/doctorate), yearly pay with unlimited hours in breaks, resident/foreign tax, super; rules from Study Australia + Home Affairs in work.json `student_work` (recheck when Home Affairs changes student rules); linked from home and student tax guide
- 2026-12-03: super calculator v2: low income super tax offset (LISTO) and government co-contribution (2026-27 thresholds $49,293/$64,293 in rates.json `govt_super`, roll forward each July), personal after-tax contributions, temporary visa rule, "put in $X to get $Y" nudge, non-concessional cap check; included in the retirement projection
- 2026-12-02: tax refund estimator (/tools/tax-refund.html): 2025-26 and 2026-27 income years (2025-26 figures in rates.json `prior_years`, roll forward each July), resident/WHM/foreign, deductions, HELP, $1,000 standard deduction from 2026-27 (used when it beats itemised work expenses); linked from home and tools index
- 2026-12-01: super and salary sacrifice calculator (/tools/super-calculator.html): employer SG, 15% contributions tax, Division 293, 2026-27 concessional cap ($32,500) check with carry-forward note, take-home cost of salary sacrifice, balance projection at retirement (nominal and today's dollars); caps in rates.json `super_caps`
- 2026-11-30: payslip checker (/tools/payslip-checker.html): pick award and level, enter hours, gross, tax and super; compares with award minimum (weekend and public holiday rates read from award tables for 7 awards), estimated tax withheld and 12% super on ordinary time earnings; linked from every award page, tools index and home
- 2026-11-29: apprentice pay rates parsed from 10 awards (year/stage %, Year 12 columns, printed $ where the award has them; pre-2014/2015 tables skipped), shown on award pages, new hub /pay-rates/apprentice.html; build log now writes the awards parse count to the job summary
- 2026-11-28: junior pay rates (under 21) parsed from 15 awards; shown on award pages, level pages (respecting "levels 1-3 only"), and a new hub /pay-rates/junior.html with hourly pay by age; Retail and Fast Food phase-in to 2029 shown
- 2026-11-27: 144 per-level award pay pages (16 awards) with weekly take-home by visa, linked from each award table
- 2026-11-26: take-home calculator for every visa, 362 salary/hourly pages, visa guides
- 2026-11-26: minimum wage page, 20 award pay-rate pages (auto-refreshed hourly from Fair Work), penalty rates, casual vs permanent, leave, notice and redundancy, salary packaging, pay converter
