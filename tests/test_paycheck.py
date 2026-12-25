"""Offline tests for the TakeHome pay calculator. Run: python paycheck/tests/test_paycheck.py"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from tax import calculate, help_repayment  # noqa: E402
import build  # noqa: E402
import tax  # noqa: E402
import tools  # noqa: E402
import awards  # noqa: E402


def close(a, b, tol=1.0):
    assert abs(a - b) <= tol, (a, b)


def test_resident():
    assert calculate(18200)["total_tax"] == 0
    # $45,000: 4,020 tax - 325 LITO = 3,695; Medicare 900
    r = calculate(45000)
    close(r["income_tax"], 3695); close(r["medicare"], 900)
    # $100,000: 4,020 + 16,500 = 20,520; no LITO; Medicare 2,000
    r = calculate(100000)
    close(r["income_tax"], 20520); close(r["medicare"], 2000); close(r["net"], 77480)
    close(calculate(200000)["income_tax"], 51370 + 4500)


def test_whm_foreign():
    close(calculate(45000, "whm")["total_tax"], 6750)
    close(calculate(60000, "whm")["total_tax"], 6750 + 4500)
    close(calculate(100000, "foreign")["total_tax"], 30000)


def test_help():
    close(help_repayment(86380), 2527.80, 0.05)  # ATO worked example 2026-27
    assert help_repayment(69528) == 0
    close(help_repayment(200000), 20000)


def test_js_matches_python():
    node = shutil.which("node")
    if not node:
        print("skip: node not installed"); return
    rates = json.loads((HERE / "rates.json").read_text())
    incomes = [0, 15000, 22866, 30000, 37500, 45000, 60000, 66667, 70000, 129717, 150000, 186051, 250000]
    script = (f"global.window=undefined;const P=require({json.dumps(str(HERE / 'static' / 'calc.js'))});const R={json.dumps(rates)};"
              f"const out=[];for(const k of ['resident','whm','foreign'])for(const h of [false,true])for(const x of {incomes})out.push(P.calculate(R,x,k,h).net);"
              "console.log(JSON.stringify(out));")
    js = json.loads(subprocess.check_output([node, "-e", script], text=True))
    py = [calculate(x, k, h)["net"] for k in ["resident", "whm", "foreign"] for h in [False, True] for x in incomes]
    for a, b in zip(js, py):
        close(a, b, 0.02)


def test_awards_data():
    data = json.loads((HERE / "awards.json").read_text())
    assert len(data["awards"]) >= 15
    work = json.loads((HERE / "work.json").read_text())
    floor = work["minimum_wage"]["entry_hourly"] - 1.0  # a few awards have junior-ish adult entry rows
    for a in data["awards"]:
        assert a["tables"] and a["min_hourly"] >= floor, (a["code"], a["min_hourly"])
        for t in a["tables"]:
            for r in t["rows"]:
                assert 500 <= r["weekly"] <= 5000 and r["hourly"] > 0


def test_awardparse_sample():
    from awardparse import rate_tables
    html = ("<p>Table 4—Minimum rates</p><table><tr><td>Employee classification</td><td>Minimum weekly rate</td><td>Minimum hourly rate</td></tr>"
            "<tr><td></td><td>$</td><td>$</td></tr><tr><td>Level 1</td><td>1056.80</td><td>27.81</td></tr><tr><td>Level 2</td><td>1081.00</td><td>28.45</td></tr></table>")
    t = rate_tables(html)
    assert t[0]["caption"] == "Minimum rates" and t[0]["rows"][1]["hourly"] == 28.45


def test_build():
    with tempfile.TemporaryDirectory() as d:
        n = build.build(Path(d) / "pay")
        assert n > 390, n
        page = (Path(d) / "pay" / "salary" / "100000.html").read_text()
        assert "$77,480" in page and "application/ld+json" in page



def test_level_pages():
    import awards
    from tax import calculate as calc
    data = json.loads((HERE / "awards.json").read_text())["awards"]
    retail = next(a for a in data if a["slug"] == "retail")
    rows = awards.level_rows(retail)
    assert len(rows) == len(retail["tables"][0]["rows"])
    assert all(not p.endswith("-.html") for _, _, p in rows)
    nurses = next(a for a in data if a["slug"] == "nurses")
    nrows = awards.level_rows(nurses)
    nlabels = {lab: r for r, lab, _ in nrows}
    assert len(nrows) > 60 and len({p for _, _, p in nrows}) == len(nrows)
    assert nlabels["Registered nurse level 1 pay point 1"]["hourly"] == nurses["tables"][3]["rows"][0]["hourly"]
    assert "Registered nurse level 5 grade 6" in nlabels and "Enrolled nurse pay point 5" in nlabels
    assert "Nursing assistant experienced (Certificate III)" in nlabels and "Senior occupational health clinical nurse" in nlabels
    assert nlabels["Aged care registered nurse level 3"]["hourly"] > nlabels["Aged care registered nurse level 2 over 3 years"]["hourly"]
    assert "Aged care registered nurse level 1 over 1 year up to 4 years" in nlabels
    assert awards.table_caption(nurses, 2).startswith("Enrolled nurse")
    lvl3 = next(r for r in nurses["tables"][8]["rows"] if r["name"] == "Registered nurse—level 3")
    assert awards.row_group(lvl3) == ""
    _, npage = awards.award_page(nurses, lambda p, t, d, b, u: b, lambda: "", lambda u: "")
    assert '<tr class="grp"><th colspan="5">Registered nurse—level 2</th></tr>' in npage
    assert npage.count('class="grp"') == 10  # RN levels 1-5, OHN levels 1-3, aged care RN levels 1-2
    schads = next(a for a in data if a["slug"] == "schads")
    srows = awards.level_rows(schads)
    labels = [lab for _, lab, _ in srows]
    assert len(srows) > 50 and len({p for _, _, p in srows}) == len(srows)
    assert "SCHADS Social and community services level 2 pay point 3" in labels
    assert "SCHADS Home care disability level 3 pay point 1" in labels
    assert "SCHADS Home care aged care level 1" in labels
    aged = next(a for a in data if a["slug"] == "aged-care")
    alabels = [lab for _, lab, _ in awards.level_rows(aged)]
    assert "Aged care general level 4" in alabels and "Aged care direct care level 3 Qualified" in alabels
    assert len(alabels) == len(aged["tables"][0]["rows"]) + len(aged["tables"][2]["rows"])
    g4 = next(r for r in aged["tables"][0]["rows"] if r["name"].endswith("level 4"))
    assert "different rate" in awards.alt_rates_html(aged, g4)
    assert awards.alt_rates_html(aged, aged["tables"][0]["rows"][0]) == ""
    assert awards.table_caption(aged, 2).startswith("Direct care")
    assert len(awards.level_rows(next(a for a in data if a["slug"] == "childcare"))) == 8
    assert awards.level_label({"slug": "hospitality", "short": "Hospitality"}, "Level 2") == "Hospitality Level 2"
    assert awards.level_label({"slug": "security", "short": "Security"}, "Security Officer Level 4") == "Security Officer Level 4"
    with tempfile.TemporaryDirectory() as d:
        build.build(Path(d) / "pay")
        row, label, path = rows[0]
        page = (Path(d) / "pay" / path).read_text()
        assert f"${row['hourly']:.2f} an hour" in page and label in page
        net_week = calc(row["hourly"] * 38 * 52, "whm")["net"] / 52
        assert f"${net_week:,.0f}" in page
        award = (Path(d) / "pay" / "pay-rates" / "retail.html").read_text()
        assert path.split("/", 1)[1] in award
        assert len(list((Path(d) / "pay" / "pay-rates").glob("*/*.html"))) > 100


def tr(cells):
    return "<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"


RETAIL_JUNIOR = ("<p>Table 5—Junior rates (retail employee levels 1, 2 and 3 only)</p><table>" + tr(["Column 1", "Column 2"])
                 + tr(["Age", "% of minimum rate from"])
                 + tr(["", "1 December2026 to 30 June2027", "1 July 2027 to 30 November2027", "1 December2027 to 30 June 2028"])
                 + tr(["Under 16 years of age", "45", "45", "45"])
                 + tr(["18 years of age and employed by the employer for more than 6 months<sup>1</sup>", "75", "80", "85"]) + "</table>"
                 # schedule B pay guide (dollars) must be ignored
                 + "<p>B.3.2 Full-time and part-time junior employees—ordinary and penalty rates</p><table>"
                 + tr(["", "Ordinary"]) + tr(["", "% of junior hourly rate"]) + tr(["Under 16 years of age", "12.51"]) + tr(["16 years", "13.91"]) + "</table>")


def test_junior_parse():
    from awardparse import junior_pct, junior_tables
    js = junior_tables(RETAIL_JUNIOR)
    assert len(js) == 1, js
    j = js[0]
    assert j["per_level"] and j["levels"] == [1, 2, 3] and j["starts"][0] == "2026-12-01"
    assert j["rows"][1]["age"].endswith("more than 6 months")
    assert junior_pct(j, j["rows"][1], "2026-11-28") == {"pct": 75, "starts": "2026-12-01", "next": "2027-07-01", "next_pct": 80}
    assert junior_pct(j, j["rows"][1], "2027-08-01")["pct"] == 80
    office = junior_tables("<p>Table 6—Junior office employees</p><table>" + tr(["Column 1 Age", "Column 2 % of minimum rate"])
                           + tr(["Under 16 years of age", "45%"]) + tr(["20 years of age", "100%"]) + "</table>")
    assert office and not office[0]["per_level"]
    store = junior_tables("<p>15.2 Junior rates</p><table>" + tr(["Age", "Percentage of weekly rate for Storeworker grade 1"])
                          + tr(["Under 16 years of age", "40"]) + tr(["19 years of age and over", "The appropriate adult rate"]) + "</table>")
    assert store[0]["rows"][1]["pcts"] == [100] and not store[0]["per_level"]


def test_junior_pages():
    import awards
    # pay guide figures: Retail Level 1 under 16 = $12.51, Hospitality introductory under 17 = $12.87 (x1.5 = $19.31)
    assert awards.junior_rate(1056.80, 45) == 12.51 and awards.junior_rate(978.10, 50) == 12.87
    data = {a["slug"]: a for a in json.loads((HERE / "awards.json").read_text())["awards"]}
    assert sum(1 for a in data.values() if a.get("juniors")) >= 10
    with tempfile.TemporaryDirectory() as d:
        build.build(Path(d) / "pay")
        base = Path(d) / "pay" / "pay-rates"
        retail = (base / "retail.html").read_text()
        assert 'id="junior"' in retail and "$12.51" in retail
        assert 'id="junior"' in (base / "retail" / "retail-employee-level-1.html").read_text()
        assert 'id="junior"' not in (base / "retail" / "retail-employee-level-6.html").read_text()  # levels 1-3 only
        assert 'id="junior"' not in (base / "security.html").read_text()
        hub = (base / "junior.html").read_text()
        assert "$12.51" in hub and "retail.html#junior" in hub
        assert "pay-rates/junior.html" in (base / "index.html").read_text()


def _tbl(cap, rows):
    return f"<p>{cap}</p><table>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table>"


def test_apprentice_parse():
    from awardparse import apprentice_tables
    html = _tbl("Table 6—4 year apprentice minimum rates (pre-January 2014 start)",
                [["Column 1 Year of apprenticeship", "Column 2 % of the standard weekly rate"], ["1st year", "50%"], ["2nd year", "60%"]])
    html += _tbl("Table 7—4 year apprentice minimum rates (start January 2014 or later)",
                 [["Column 1 Year of apprenticeship", "Column 2 % of the standard weekly rate if apprentice has not completed year 12",
                   "Column 3 % of the standard weekly rate if apprentice has completed year 12"], ["1st year", "50%", "55%"], ["2nd year", "60%", "65%"]])
    html += _tbl("Table 7—Minimum rates for junior apprentices—other than waiting apprenticeship",
                 [["Column 1 Year of apprenticeship", "Column 2 % of standard weekly rate", "Column 3 Minimum weekly rate (full-time employee)", "Column 4 Minimum hourly rate"],
                  ["", "", "$", "$"], ["1st year", "55%", "615.51", "16.20"], ["2nd year", "65%", "727.42", "19.14"]])
    html += _tbl("An apprentice in the waiting trade will be paid the standard rate , or the rate as otherwise prescribed, as follows:",
                 [["Stage of apprenticeship", "Rate prescribed"], ["1st 6 months", "70% of the standard rate"], ["2nd 6 months", "85% of the standard rate"]])
    html += _tbl("B.6.1 Cooking apprentices—ordinary and penalty rates", [["", "Ordinary hours"], ["1st year", "16.20"], ["2nd year", "19.14"]])
    html += _tbl("An employee apprenticed in the cooking trade will be paid the percentage of Level 4 set out in the following table:",
                 [["Year of apprenticeship", "% of Level 4 rate"], ["1st year", "55"], ["2nd year", "65"]])
    t = apprentice_tables(html)
    assert len(t) == 3, [x["title"] for x in t]  # pre-2014 table, text-only table and pay-guide table skipped
    assert t[0]["columns"] == ["Not completed Year 12", "Completed Year 12"] and t[0]["rows"][1]["pcts"] == [60, 65]
    assert t[1]["rows"][0]["hourly"] == 16.20 and t[1]["rows"][0]["weekly"] == 615.51 and t[1]["rows"][0]["pcts"] == [55]
    assert t[2]["title"] == "Cooking trade apprentices" and t[2]["base"] == "Level 4"


def test_apprentice_pages():
    data = {a["slug"]: a for a in json.loads((HERE / "awards.json").read_text())["awards"]}
    assert sum(1 for a in data.values() if a.get("apprentices")) >= 8
    with tempfile.TemporaryDirectory() as d:
        build.build(Path(d) / "pay")
        base = Path(d) / "pay" / "pay-rates"
        hosp = (base / "hospitality.html").read_text()
        assert 'id="apprentice"' in hosp and "$16.20" in hosp
        assert 'id="apprentice"' not in (base / "security.html").read_text()
        hub = (base / "apprentice.html").read_text()
        assert "hair-beauty.html#apprentice" in hub and "electrical.html#apprentice" in hub
        assert "pay-rates/apprentice.html" in (base / "index.html").read_text()



def test_standard_rate_and_adult_rule_parse():
    from awardparse import adult_apprentice_rule, standard_rate_def
    defs = ("<p><b>standard hourly rate</b> means the minimum hourly rate for a Retail Employee Level 4 in Table 4.</p>"
            "<p><b>standard weekly rate</b> means the minimum weekly rate for a Retail Employee Level 4 in <a>Table 4</a>\u2014Minimum rates.</p>")
    assert standard_rate_def(defs) == "Retail Employee Level 4"
    assert standard_rate_def("<p>standard rate means either the weekly or hourly minimum rate as stated for a Level 3 (CW/ECW 3) employee in clause 19.1.</p>") == "Level 3 (CW/ECW 3)"
    assert standard_rate_def("<p>nothing here</p>") == ""
    rule = ("<h3>17.4 Adult apprentices</h3><p>(a) An employer must pay an adult apprentice who commenced on or after 1 January 2014 and is in the first year of their "
            "apprenticeship at not less than whichever of the following is the greater:</p><p>(i) 80% of the standard weekly rate; or</p><p>(ii) the rate in Table 7.</p>"
            "<p>(b) An employer must pay an adult apprentice who is in the second or a subsequent year of the apprenticeship at not less than the greater of:</p>"
            "<p>(i) the lowest rate in Table 4; or</p>")
    assert adult_apprentice_rule(rule) == {"clause": "17.4", "first_pct": 80, "first_base": "standard weekly rate"}
    assert adult_apprentice_rule(rule.replace("the lowest rate in Table 4", "90% of it")) is None  # different rule: no guessing


def test_stage_dollar_table():
    from awardparse import apprentice_tables
    html = _tbl("The minimum rates for apprentices who commenced an apprenticeship on and from 1 January, 2014 are as set out below:",
                [["", "Column 1", "Column 2", "Column 3"], ["Stage", "Has not completed Year 12", "Has completed Year 12", "Adult apprentice"],
                 ["", "% of C10/ V5", "Min weekly rate", "Hourly rate", "% of C10/V5", "Min weekly rate", "Hourly rate", "% of C10/ V5", "Min weekly rate", "Hourly rate"],
                 ["1", "50", "559.55", "14.73", "55%", "615.51", "16.20", "80%", "895.28", "23.56"],
                 ["4", "88", "984.81", "25.92", "C12/V3", "1029.10", "27.08", "C12/V3", "1029.10", "27.08"]])
    t = apprentice_tables(html)
    assert len(t) == 3 and [bool(x.get("adult")) for x in t] == [False, False, True]
    assert t[0]["base"] == "C10/V5 rate" and t[0]["rows"][1]["hourly"] == 25.92
    assert t[1]["rows"][1]["pcts"] == [] and t[1]["rows"][1]["detail"] == "C12/V3 rate" and t[1]["rows"][1]["weekly"] == 1029.10


def test_adult_apprentices():
    import awards
    tables = [{"rows": [{"name": "Level 1", "weekly": 900.0}, {"name": "Level 4", "weekly": 1000.0}]}, {"rows": [{"name": "Level 4", "weekly": 1100.0}]}]
    app = {"title": "Trade", "base": "standard rate", "columns": ["Not completed Year 12", "Completed Year 12"],
           "rows": [{"stage": st, "pcts": p, "hourly": None, "weekly": None, "detail": ""} for st, p in
                    (("1st year", [50.0, 55.0]), ("2nd year", [60.0, 65.0]), ("3rd year", [95.0, 95.0]))]}
    a = {"slug": "x", "tables": tables, "apprentices": [app], "std_def": "Level 4", "adult_app": {"clause": "1.1", "first_pct": 80, "first_base": "standard rate"}}
    assert awards.apprentice_base(a, "standard rate") == 1000.0  # main table, not the later one
    assert [r[1] for r in awards.adult_apprentices(a)[0]["rows"]] == [800.0, 900.0, 950.0]
    assert awards.adult_apprentices({**a, "std_def": ""}) == []
    # an older table replaced by one for later starters is dropped
    newer = {**app, "title": "Trade (started on or after 1 January 2015)"}
    assert awards.current_apprentices({**a, "apprentices": [app, newer]}) == [newer]
    data = {d["slug"]: d for d in json.loads((HERE / "awards.json").read_text())["awards"]}
    for slug in ("retail", "hospitality", "restaurant", "aged-care", "childcare", "health-professionals", "manufacturing", "construction", "electrical", "hair-beauty", "clubs"):
        d = data[slug]
        low = min(r["weekly"] for r in d["tables"][0]["rows"])
        groups = awards.adult_apprentices(d)
        assert groups, slug
        for g in groups:
            assert all(w >= low for _, w, _ in g["rows"][2:]) and all(x[2] <= y[2] for x, y in zip(g["rows"], g["rows"][1:])), slug
        # every apprentice row has dollars, and adults never get less than the normal rate
        for t in awards.current_apprentices(d):
            assert all(awards.apprentice_rate(d, t, r) for r in t["rows"]), (slug, t["title"])
        assert any(lab.startswith("Adult apprentice (21+") for lab, _ in awards.payslip_apprentices(d)), slug
    # the definition agrees with the standard rate worked back from printed dollars
    for slug in ("hospitality", "restaurant", "hair-beauty"):
        assert awards._std_rate(data[slug]) == awards._main_table_base(data[slug], data[slug]["std_def"])
    with tempfile.TemporaryDirectory() as d:
        build.build(Path(d) / "pay")
        base = Path(d) / "pay" / "pay-rates"
        assert 'id="adult-apprentice"' in (base / "retail.html").read_text()
        assert "industry allowances on top" in (base / "construction.html").read_text()
        hub = (base / "apprentice.html").read_text()
        assert 'id="adult"' in hub and "manufacturing.html#apprentice" in hub and "don't show yet" not in hub


def test_penalty_multipliers():
    import awards
    data = {a["slug"]: a for a in json.loads((HERE / "awards.json").read_text())["awards"]}
    r = awards.penalty_multipliers(data["retail"])
    assert r["sat"] == {"perm": 125.0, "casual": 150.0} and r["sun"]["perm"] == 150.0 and r["ph"]["casual"] == 250.0
    assert "sun" not in awards.penalty_multipliers(data["fast-food"])  # Sunday differs by level: left for the user
    assert awards.penalty_multipliers(data["restaurant"])["sun"]["casual"] is None  # two casual columns
    assert awards.penalty_multipliers(data["clerks"]) == {"ot1": {"perm": 150.0, "casual": 175.0, "hrs": 2}, "ot2": {"perm": 200.0, "casual": 225.0},
                                                          "otsun": {"perm": 200.0, "casual": 225.0}, "otph": {"perm": 250.0, "casual": 275.0}}
    # Sunday and public holiday overtime
    assert r["otsun"] == {"perm": 200.0, "casual": 225.0} and r["otph"] == {"perm": 250.0, "casual": 275.0}
    assert awards.penalty_multipliers(data["security"])["otph"] == {"perm": 250.0, "casual": None}
    assert awards.penalty_multipliers(data["hospitality"])["otsun"] == {"perm": 200.0, "casual": None}  # "Midnight Friday to midnight Sunday"
    # Cleaning: separate full-time, part-time (incl. 15% allowance) and casual columns; whole-shift loadings
    cl = awards.penalty_multipliers(data["cleaning"])
    assert cl["sat"] == {"perm": 150.0, "casual": 175.0, "pt": 165.0} and cl["sun"]["pt"] == 215.0 and cl["pt_add"] == 15.0
    assert cl["bands"][0]["perm"] == 115.0 and cl["bands"][0]["pt"] == 130.0 and cl["bands"][0]["casual"] == 140.0
    assert cl["bands"][1]["lab"].startswith("Non-rotating night shift") and cl["bands"][1]["casual"] == 155.0
    # Security: 121.7% Mon-Fri night (permanent night work noted in the label)
    sb = awards.penalty_multipliers(data["security"])["bands"]
    assert sb == [{"lab": "Mon-Fri 6pm to 6am (permanent night work: 130%, casual 155%)", "perm": 121.7, "add": 0.0, "casual": 146.7}]
    assert "pt_add" not in r
    assert r["ot1"] == {"perm": 150.0, "casual": 175.0, "hrs": 3} and r["bands"] == [{"lab": "Mon-Fri after 6pm", "perm": 125.0, "add": 0.0, "casual": 150.0}]
    # level-specific rows and columns
    ff = data["fast-food"]
    assert awards.penalty_multipliers(ff, 1)["sun"] == {"perm": 125.0, "casual": 150.0}
    assert awards.penalty_multipliers(ff, 3)["sun"] == {"perm": 150.0, "casual": 175.0}
    assert [b["lab"] for b in awards.penalty_multipliers(ff)["bands"]] == ["Mon-Fri 10pm to midnight", "Mon-Fri midnight to 6am"]
    rs = data["restaurant"]
    assert awards.penalty_multipliers(rs, 0)["sun"]["casual"] == 150.0 and awards.penalty_multipliers(rs, 4)["sun"]["casual"] == 175.0
    assert awards.penalty_multipliers(rs, 2)["ot1"]["casual"] is None  # one overtime column: casuals type their own
    hosp = awards.penalty_multipliers(data["hospitality"])["bands"]
    assert hosp[0] == {"lab": "Mon-Fri 7pm to midnight", "perm": 100.0, "add": 2.95, "casual": 125.0} and hosp[1]["add"] == 4.42
    mf = awards.penalty_multipliers(data["manufacturing"])
    assert mf["sat"] == {"perm": 150.0, "casual": None} and mf["ot1"]["hrs"] == 3 and mf["ph"]["perm"] == 250.0
    assert "sat" not in awards.penalty_multipliers(data["hair-beauty"])  # Saturday only between set hours
    assert awards.level_no("Introductory Level") == 0 and awards.level_no("Fast food employee level 3—in charge of 2 or more people") == 3
    assert awards.level_no("Clerical") is None
    fake = {"penalties": [[["Overtime worked on", "Rate"], ["Saturday", "150%"]], [["Period", "Full-time", "Casual"], ["Saturday—between 7 am and 6 pm", "133", "150"], ["Sunday", "100% plus $2.95", "125%"]]]}
    assert awards.penalty_multipliers(fake) == {"otsat": {"perm": 150.0, "casual": None}}  # overtime, never the ordinary Saturday rate


def test_payslip_page():
    with tempfile.TemporaryDirectory() as d:
        build.build(Path(d) / "pay")
        html = (Path(d) / "pay" / "tools" / "payslip-checker.html").read_text()
        assert 'data-tool="payslip"' in html and "window.PAYSLIP=" in html
        data = json.loads(html.split("window.PAYSLIP=", 1)[1].split(";</script>", 1)[0])
        assert len(data) == 20 and data[0]["levels"][0][1] > 20
        assert "href=\"payslip-checker.html\"" in (Path(d) / "pay" / "tools" / "index.html").read_text()
        assert "payslip-checker.html?award=retail" in (Path(d) / "pay" / "pay-rates" / "retail.html").read_text()


def test_payslip_js():
    """Run the payslip tool in node with a stub form: retail L1 casual, 10 weekday + 5 Saturday hours."""
    if not shutil.which("node"):
        print("skip test_payslip_js (no node)"); return
    js = r"""
global.window = global; global.location = {search: ""};
var R = JSON.parse(process.argv[2]); window.RATES = R; window.PAYSLIP = JSON.parse(process.argv[3]);
window.PayCalc = require(process.argv[4]);
var vals = {award: "0", emp: "casual", weeks: "1", base: "27.81", h_ord: "10", m_ord: "125", h_sat: "5", m_sat: "150",
  h_sun: "0", m_sun: "", h_ph: "0", m_ph: "", h_ot1: "2", m_ot1: "175", h_ot2: "0", m_ot2: "", h_oth: "0", m_oth: "",
  h_b0: "4", m_b0: "125", h_b1: "0", m_b1: "", gross: "300", tax: "", super: "", kind: "resident"};
var adds = {m_b0: "2.95"};
var form = {getAttribute: function () { return "payslip"; }, addEventListener: function () {},
  querySelector: function (s) { if (s === ".tool-out") return out; var id = s.slice(1);
    return {value: vals[id], getAttribute: function (a) { return a === "data-add" ? (adds[id] || "0") : id + " hours"; }}; }};
var out = {};
global.document = {querySelectorAll: function (s) { return s.indexOf("payslip") > -1 ? [] : [form]; }, getElementById: function () { return null; }};
require(process.argv[5]);
console.log(out.innerHTML);
"""
    with tempfile.TemporaryDirectory() as d:
        build.build(Path(d) / "pay")
        html = (Path(d) / "pay" / "tools" / "payslip-checker.html").read_text()
        data = html.split("window.PAYSLIP=", 1)[1].split(";</script>", 1)[0]
        rates = html.split("window.RATES=", 1)[1].split(";</script>", 1)[0]
        f = Path(d) / "t.js"; f.write_text(js)
        res = subprocess.run(["node", str(f), rates, data, str(HERE / "static" / "calc.js"), str(HERE / "static" / "tools.js")], capture_output=True, text=True)
        assert res.returncode == 0, res.stderr
        o = res.stdout
        # 10 x 27.81 x 1.25 + 5 x 27.81 x 1.5 = 347.625 + 208.575 = 556.20
        # evening: 4 x (27.81 x 1.25 + 2.95) = 4 x 37.7125 = 150.85; overtime 2 x 27.81 x 1.75 = 97.335
        # total 804.385 -> payslip 300 is 504.39 short; super 12% of ordinary + evening (707.05) = 84.85, overtime excluded
        assert "$504.39 short" in o, o
        assert "$84.85" in o, o


def test_payslip_sunday_overtime_js():
    """Sunday/public holiday overtime rows count in the total but not for super; Other (shift loading) counts for super."""
    if not shutil.which("node"):
        print("skip test_payslip_sunday_overtime_js (no node)"); return
    js = r"""
global.window = global; global.location = {search: ""};
var R = JSON.parse(process.argv[2]); window.RATES = R; window.PAYSLIP = JSON.parse(process.argv[3]);
window.PayCalc = require(process.argv[4]);
var vals = {award: "0", emp: "perm", weeks: "1", base: "30", h_ord: "10", m_ord: "100", h_otsun: "2", m_otsun: "200",
  h_otph: "1", m_otph: "250", h_oth: "4", m_oth: "115", gross: "", tax: "", super: "", kind: "resident"};
var form = {getAttribute: function () { return "payslip"; }, addEventListener: function () {},
  querySelector: function (s) { if (s === ".tool-out") return out; var id = s.slice(1);
    return {value: vals[id] === undefined ? "0" : vals[id], getAttribute: function (a) { return a === "data-add" ? "0" : id + " hours"; }}; }};
var out = {};
global.document = {querySelectorAll: function (s) { return s.indexOf("payslip") > -1 ? [] : [form]; }, getElementById: function () { return null; }};
require(process.argv[5]);
console.log(out.innerHTML);
"""
    with tempfile.TemporaryDirectory() as d:
        build.build(Path(d) / "pay")
        html = (Path(d) / "pay" / "tools" / "payslip-checker.html").read_text()
        assert 'id="r_otsun"' in html and 'id="r_otph"' in html and '<option value="pt">Part time</option>' in html
        assert "part-time rates for Cleaning" in html and "Sunday and public holiday overtime for Retail" in html
        data = html.split("window.PAYSLIP=", 1)[1].split(";</script>", 1)[0]
        rates = html.split("window.RATES=", 1)[1].split(";</script>", 1)[0]
        f = Path(d) / "t.js"; f.write_text(js)
        res = subprocess.run(["node", str(f), rates, data, str(HERE / "static" / "calc.js"), str(HERE / "static" / "tools.js")], capture_output=True, text=True)
        assert res.returncode == 0, res.stderr
        o = res.stdout
        # 10 x 30 + 2 x 60 + 1 x 75 + 4 x 34.5 = 300 + 120 + 75 + 138 = 633; super 12% of (300 + 138) = 52.56
        assert "$633.00" in o and "$52.56" in o, o


def test_payslip_juniors_and_levels():
    import awards
    with tempfile.TemporaryDirectory() as d:
        build.build(Path(d) / "pay")
        html = (Path(d) / "pay" / "tools" / "payslip-checker.html").read_text()
    data = {a["slug"]: a for a in json.loads(html.split("window.PAYSLIP=", 1)[1].split(";</script>", 1)[0])}
    retail = data["retail"]
    assert retail["jlv"] == [1, 2, 3] and retail["jun"][0][0].startswith("Under 16")
    l1 = retail["levels"][0]
    assert l1[4] == 1 and retail["pens"][l1[3]]["sun"]["perm"] == 150.0
    ff = data["fast-food"]
    assert ff["pens"][ff["levels"][0][3]]["sun"]["perm"] == 125.0 and ff["pens"][ff["levels"][1][3]]["sun"]["perm"] == 150.0
    assert data["schads"]["jun"] == [] and data["clerks"]["pens"][0]["ot1"]["hrs"] == 2
    # junior rate the Fair Work way: weekly x % rounded to cents, then / 38
    pct = retail["jun"][2][1]
    assert awards.junior_rate(l1[2], pct) == round(round(l1[2] * pct / 100, 2) / 38, 2)
    assert 'id="age"' in html and 'id="r_b1"' in html and "junior rates by age for Retail" in html


def test_super_page():
    with tempfile.TemporaryDirectory() as d:
        build.build(Path(d) / "pay")
        html = (Path(d) / "pay" / "tools" / "super-calculator.html").read_text()
        assert "$32,500" in html and "contributions-caps" in html and "division-293" in html
        assert "low-income-super-tax-offset" in html and "government-contributions" in html and "$49,293" in html and "$64,293" in html
        assert 'id="personal"' in html and 'id="tempvisa"' in html
        assert 'data-tool="super"' in html
        assert "tools/super-calculator.html" in (Path(d) / "pay" / "index.html").read_text()
        assert "super-calculator.html" in (Path(d) / "pay" / "tools" / "index.html").read_text()


def test_super_js():
    """$85k salary, $5k sacrifice, $40k balance, age 30 to 31, 0% return: one year of contributions."""
    if not shutil.which("node"):
        print("skip test_super_js (no node)"); return
    js = r"""
global.window = global; global.location = {search: ""};
window.RATES = JSON.parse(process.argv[2]); window.PayCalc = require(process.argv[3]);
var vals = {salary: "85000", sacrifice: "5000", balance: "40000", age: "30", retire: "31", ret: "0", wage: "0", infl: "0", help: "0"};
var out = {};
var form = {getAttribute: function () { return "super"; }, addEventListener: function (e, cb) { form.cb = cb; },
  querySelector: function (s) { if (s === ".tool-out") return out; return {value: vals[s.slice(1)]}; }};
global.document = {querySelectorAll: function (s) { return s.indexOf("payslip") > -1 ? [] : [form]; }, getElementById: function () { return null; }};
require(process.argv[4]);
console.log(out.innerHTML);
vals.salary = "260000"; vals.sacrifice = "0"; form.cb();
console.log("|||" + out.innerHTML);
vals.salary = "30000"; vals.personal = "1000"; vals.balance = "0"; form.cb();
console.log("|||" + out.innerHTML);
vals.tempvisa = "1"; form.cb();
console.log("|||" + out.innerHTML);
vals.tempvisa = "0"; vals.salary = "56793"; form.cb();
console.log("|||" + out.innerHTML);
vals.salary = "55000"; vals.personal = "0"; form.cb();
console.log("|||" + out.innerHTML);
"""
    with tempfile.TemporaryDirectory() as d:
        build.build(Path(d) / "pay")
        html = (Path(d) / "pay" / "tools" / "super-calculator.html").read_text()
        rates = html.split("window.RATES=", 1)[1].split(";</script>", 1)[0]
        f = Path(d) / "t.js"; f.write_text(js)
        res = subprocess.run(["node", str(f), rates, str(HERE / "static" / "calc.js"), str(HERE / "static" / "tools.js")], capture_output=True, text=True)
        assert res.returncode == 0, res.stderr
        o, hi, low, tmp, mid, nudge = res.stdout.split("|||")
        # $260k: SG 31,200; Div 293 income 291,200 is 41,200 over $250k -> 15% of lesser (31,200) = 4,680
        assert "Division 293 tax" in hi and "$4,680" in hi, hi
        # SG 10,200 + 5,000 = 15,200 concessional; 15% tax 2,280; net 12,920; 40,000 + 12,920 = 52,920
        assert "$52,920 at age 31" in o, o
        assert "$10,200" in o and "$2,280" in o and "$17,300 of the $32,500 cap unused" in o
        # taxable 85k -> 80k at 30% marginal + 2% Medicare: take-home falls by 5,000 x 0.32 = 3,400
        assert "costs you $3,400" in o, o
        assert "Division 293" not in o
        assert "LISTO" not in o and "co-contribution of up to" not in o
        # $30k, $1k after tax: SG 3,600, tax 540, LISTO 15% x 3,600 = 540 -> capped 500; co-contribution 50% x 1,000 = 500
        # into super 3,600 - 540 + 500 + 1,000 + 500 = 5,060
        assert "LISTO" in low and "+$500" in low and "Government co-contribution" in low and "$5,060 at age 31" in low, low
        # temporary visa: no LISTO, no co-contribution: 3,060 + 1,000 = 4,060
        assert "$4,060 at age 31" in tmp and "temporary visa" in tmp and "Government co-contribution" not in tmp, tmp
        # $56,793 is $7,500 over the $49,293 lower threshold: half of $500 -> $250
        assert "co-contribution of about $250" in mid and "LISTO" not in mid, mid
        # $55,000: 500 x (64,293 - 55,000) / 15,000 = 309.77 -> up to $310 for $620
        assert "co-contribution of up to $310 by putting $620" in nudge, nudge




def test_super_v3_js():
    """Personal deductible contributions, carry-forward cap and indexed co-contribution thresholds."""
    if not shutil.which("node"):
        print("skip test_super_v3_js (no node)"); return
    js = r"""
global.window = global; global.location = {search: ""};
window.RATES = JSON.parse(process.argv[2]); window.PayCalc = require(process.argv[3]);
var vals = {salary: "85000", sacrifice: "0", deduct: "5000", personal: "0", carry: "0", balance: "40000", age: "30", retire: "31", ret: "0", wage: "0", infl: "0", help: "0", tempvisa: "0"};
var out = {};
var form = {getAttribute: function () { return "super"; }, addEventListener: function (e, cb) { form.cb = cb; },
  querySelector: function (s) { if (s === ".tool-out") return out; return {value: vals[s.slice(1)]}; }};
global.document = {querySelectorAll: function (s) { return s.indexOf("payslip") > -1 ? [] : [form]; }, getElementById: function () { return null; }};
require(process.argv[4]);
var res = [out.innerHTML];
function run(ch) { Object.assign(vals, ch); form.cb(); res.push(out.innerHTML); }
run({salary: "150000", deduct: "20000", carry: "10000"});
run({carry: "3000"});
run({salary: "85000", deduct: "5000", carry: "0", age: "68", retire: "69"});
run({salary: "55000", deduct: "0", personal: "620", age: "30", retire: "32", wage: "10", balance: "0"});
console.log(res.join("|||"));
"""
    with tempfile.TemporaryDirectory() as d:
        build.build(Path(d) / "pay")
        html = (Path(d) / "pay" / "tools" / "super-calculator.html").read_text()
        assert 'id="deduct"' in html and 'id="carry"' in html and "personal-deductible-contributions" in html and "notice of intent" in html
        assert "how-to-save-more-in-your-super/personal-super-contributions" in html
        rates = html.split("window.RATES=", 1)[1].split(";</script>", 1)[0]
        f = Path(d) / "t.js"; f.write_text(js)
        res = subprocess.run(["node", str(f), rates, str(HERE / "static" / "calc.js"), str(HERE / "static" / "tools.js")], capture_output=True, text=True)
        assert res.returncode == 0, res.stderr
        ded, cf_ok, cf_over, old, idx = res.stdout.split("|||")
        # same super result as a $5,000 salary sacrifice: 10,200 + 5,000 = 15,200 less 15% -> 12,920 + 40,000
        assert "$52,920 at age 31" in ded and "Personal contributions claimed as a deduction" in ded, ded
        # cost = 5,000 paid in less 5,000 x 32% tax back = 3,400; refund part 1,600
        assert "costs you $3,400" in ded and "deductible part ($1,600)" in ded and "notice of intent" in ded, ded
        assert "work test" not in ded
        # $150k: 18,000 SG + 20,000 = 38,000; 5,500 over 32,500; 10,000 carried forward leaves 4,500
        assert "$5,500 over" in cf_ok and "covers it" in cf_ok and "leaving $4,500" in cf_ok, cf_ok
        assert "$2,500 over the $32,500 cap plus your $3,000 carried forward" in cf_over, cf_over
        assert "work test" in old, old
        # year 1: 6,600 - 990 + 620 + 309.77 = 6,539.77; year 2 (pay +10%, thresholds +10%): 7,260 - 1,089 + 620 + 309.77 = 7,100.77
        assert "$13,641 at age 32" in idx, idx


def test_refund_py():
    # 2025-26 resident $85k: 4,288 + 30% x 40,000 = 16,288; Medicare 1,700; withheld 17,000 -> 988 to pay
    r = tax.refund("2025-26", "resident", 85000, 17000)
    assert r["income_tax"] == 16288 and r["medicare"] == 1700 and r["refund"] == -988, r
    # 2026-27: $300 receipts lose to the $1,000 standard deduction; 84,000 -> 4,020 + 30% x 39,000 = 15,720
    r = tax.refund("2026-27", "resident", 85000, 17000, work_expenses=300)
    assert r["used_standard"] and r["taxable"] == 84000 and r["income_tax"] == 15720, r
    # no standard deduction in 2025-26
    assert not tax.refund("2025-26", "resident", 85000, 0, work_expenses=300)["used_standard"]
    # 2025-26 HELP is marginal: 15% of income over $67,000
    assert tax.refund("2025-26", "resident", 77000, 0, has_help=True)["help"] == 1500
    # WHM: 15% from the first dollar
    assert tax.refund("2025-26", "whm", 20000, 3500)["refund"] == 500
    # v2: personal super deduction lowers taxable income but not HELP repayment income
    r = tax.refund("2026-27", "resident", 120000, 30000, personal_super=5000, rfb=3000, has_help=True)
    assert r["taxable"] == 114000 and r["repayment_income"] == 122000, r
    assert r["help"] == round(tax.help_repayment(122000), 2) and r["mls"] == 0, r
    # no hospital cover: MLS tier 1 (2026-27 single $105,001-$123,000) at 1% of taxable + RFB
    r = tax.refund("2026-27", "resident", 120000, 30000, personal_super=5000, rfb=3000, cover="none")
    assert r["mls_tier"] == 1 and r["mls"] == 1170, r
    assert tax.refund("2026-27", "resident", 120000, 30000, personal_super=5000, rfb=3000, cover="part", days_uncovered=73)["mls"] == 234
    assert tax.refund("2026-27", "whm", 120000, 30000, cover="none")["mls"] == 0
    # family thresholds: same income, spouse earns little, no surcharge
    assert tax.refund("2026-27", "resident", 120000, 30000, cover="none", family=True, spouse_income=20000)["mls"] == 0
    # concessional cap: 2025-26 is $30,000, 2026-27 $32,500
    assert tax.refund("2025-26", "resident", 150000, 40000, personal_super=13000)["over_cap"]
    assert not tax.refund("2026-27", "resident", 150000, 40000, personal_super=13000)["over_cap"]
    # v3: family Medicare levy (2025-26 thresholds $47,238 + $4,338 a child; reduction 2% x threshold - 8% x excess)
    assert tax.refund("2025-26", "resident", 52000, 0, family=True, children=2)["medicare"] == 0
    assert tax.refund("2025-26", "resident", 52000, 0)["medicare"] == 1040
    # spouse pays no levy: whole reduction is yours. 2026-27 uses 2025-26 thresholds; 41,000 - 1,000 standard deduction
    # family 50,000: reduction 944.76 - 0.08 x 2,762 = 723.80; levy 800 - 723.80 = 76.20
    assert tax.refund("2026-27", "resident", 41000, 0, family=True, spouse_income=10000)["medicare"] == 76.2
    # spouse also pays levy: shared by taxable income. threshold 55,914 (2 kids), family 66,000:
    # reduction 1,118.28 - 806.88 = 311.40 x 37/66 = 174.57; levy 740 - 174.57 = 565.43
    assert tax.refund("2025-26", "resident", 37000, 0, family=True, spouse_income=29000, children=2)["medicare"] == 565.43
    assert tax.medicare_family(60000) == 1200  # over 1.25 x threshold: full levy
    # net investment loss: off taxable income, back on for HELP (15% of 90,000 - 67,000)
    r = tax.refund("2025-26", "resident", 90000, 0, inv_losses=10000, has_help=True)
    assert r["taxable"] == 80000 and r["repayment_income"] == 90000 and r["help"] == 3450, r
    # private health rebate squared up: tier 0 under 65 is 24.118% in 2026-27 -> 482.36 back
    r = tax.refund("2026-27", "resident", 86000, 20000, phi_premium=2000)
    assert r["phi_entitled"] == 482.36 and r["phi_adjust"] == 482.36 and r["refund"] == round(20000 - r["income_tax"] - r["medicare"] + 482.36, 2), r
    # $131k is tier 2 (8.038%): took 482.36 as a premium cut, entitled to 160.76, pays back 321.60
    r = tax.refund("2026-27", "resident", 131000, 0, phi_premium=2000, phi_rebate_received=482.36)
    assert r["phi_entitled"] == 160.76 and r["phi_adjust"] == -321.6, r
    assert tax.refund("2026-27", "whm", 60000, 0, phi_premium=2000)["phi_adjust"] == 0
    # employer super stops at the maximum contribution base: 2025-26 $62,500 a quarter -> 250,000 x 12% = 30,000
    r = tax.refund("2025-26", "resident", 300000, 0)
    assert r["concessional"] == 30000 and not r["over_cap"], r
    assert tax.refund("2026-27", "resident", 300000, 0)["concessional"] == 32499.6  # 270,830 x 12%


def test_refund_page_and_js():
    if not shutil.which("node"):
        print("skip test_refund_page_and_js (no node)"); return
    js = r"""
global.window = global; global.location = {search: ""};
window.RATES = JSON.parse(process.argv[2]); window.PayCalc = require(process.argv[3]);
var vals = JSON.parse(process.argv[5]);
var out = {};
var form = {getAttribute: function () { return "refund"; }, addEventListener: function () {},
  querySelector: function (s) { if (s === ".tool-out") return out; return {value: vals[s.slice(1)]}; }};
global.document = {querySelectorAll: function (s) { return s.indexOf("payslip") > -1 ? [] : [form]; }, getElementById: function () { return null; }};
require(process.argv[4]);
console.log(out.innerHTML);
"""
    with tempfile.TemporaryDirectory() as d:
        build.build(Path(d) / "pay")
        html = (Path(d) / "pay" / "tools" / "tax-refund.html").read_text()
        assert 'data-tool="refund"' in html and "claiming-deductions" in html and "medicare-levy-reduction" in html
        assert '<option value="2025-26">' in html and "$1,000" in html
        assert "tools/tax-refund.html" in (Path(d) / "pay" / "index.html").read_text()
        rates = html.split("window.RATES=", 1)[1].split(";</script>", 1)[0]
        f = Path(d) / "t.js"; f.write_text(js)
        for year, kind, gross, wh, work, help_ in [("2025-26", "resident", 85000, 17000, 0, 0), ("2026-27", "resident", 85000, 17000, 300, 0),
                                                    ("2025-26", "resident", 150000, 42000, 2500, 1), ("2026-27", "whm", 30000, 5000, 0, 0),
                                                    ("2025-26", "resident", 30000, 1500, 0, 0)]:
            vals = {"year": year, "kind": kind, "gross": str(gross), "withheld": str(wh), "other": "0", "work": str(work), "deductions": "0", "help": str(help_)}
            res = subprocess.run(["node", str(f), rates, str(HERE / "static" / "calc.js"), str(HERE / "static" / "tools.js"), json.dumps(vals)], capture_output=True, text=True)
            assert res.returncode == 0, res.stderr
            r = tax.refund(year, kind, gross, wh, work_expenses=work, has_help=bool(help_))
            want = f"${abs(r['refund']):,.0f} " + ("refund" if r["refund"] >= 0 else "to pay")
            assert want in res.stdout, (year, kind, want, res.stdout[:300])
        assert 'id="psc"' in html and 'id="cover"' in html and "income-tests" in html
        for year, kind, gross, wh, psc, resc, rfb, cover, days, fam, sp, help_ in [
                ("2026-27", "resident", 120000, 30000, 5000, 0, 3000, "none", 0, "single", 0, 1),
                ("2025-26", "resident", 150000, 40000, 13000, 2000, 0, "part", 100, "single", 0, 0),
                ("2026-27", "resident", 230000, 70000, 0, 10000, 0, "none", 0, "family", 30000, 1),
                ("2026-27", "whm", 60000, 9000, 2000, 0, 0, "none", 0, "single", 0, 0)]:
            vals = {"year": year, "kind": kind, "gross": str(gross), "withheld": str(wh), "other": "0", "work": "0", "deductions": "0", "help": str(help_),
                    "psc": str(psc), "resc": str(resc), "rfb": str(rfb), "cover": cover, "days": str(days), "status": fam, "spouse": str(sp), "kids": "0"}
            res = subprocess.run(["node", str(f), rates, str(HERE / "static" / "calc.js"), str(HERE / "static" / "tools.js"), json.dumps(vals)], capture_output=True, text=True)
            assert res.returncode == 0, res.stderr
            r = tax.refund(year, kind, gross, wh, has_help=bool(help_), personal_super=psc, resc=resc, rfb=rfb, cover=cover, days_uncovered=days,
                           family=fam == "family", spouse_income=sp)
            want = f"${int(abs(r['refund']) + 0.5):,} " + ("refund" if r["refund"] >= 0 else "to pay")  # Intl rounds half up
            assert want in res.stdout, (year, kind, want, res.stdout[:400])
            if r["mls"]:
                assert "Medicare levy surcharge (Tier" in res.stdout
            if r["over_cap"] and psc:
                assert "over the" in res.stdout
        assert 'id="invloss"' in html and 'id="premium"' in html and "medicare-levy-reduction-family-income" in html and "maximum-contributions-base" in html
        for year, gross, wh, sp, kids, inv, prem, got, help_ in [
                ("2025-26", 37000, 3000, 29000, 2, 0, 0, 0, 0), ("2026-27", 41000, 3000, 10000, 0, 0, 0, 0, 0),
                ("2025-26", 52000, 6000, 0, 2, 0, 0, 0, 0), ("2025-26", 90000, 20000, 0, 0, 10000, 0, 0, 1),
                ("2026-27", 131000, 30000, 0, 0, 0, 2000, 482.36, 0), ("2026-27", 86000, 20000, 0, 0, 0, 2000, 0, 0)]:
            fam = "family" if sp or kids else "single"
            vals = {"year": year, "kind": "resident", "gross": str(gross), "withheld": str(wh), "help": str(help_), "status": fam, "spouse": str(sp),
                    "kids": str(kids), "invloss": str(inv), "premium": str(prem), "rebategot": str(got), "age": "u65", "cover": "all"}
            res = subprocess.run(["node", str(f), rates, str(HERE / "static" / "calc.js"), str(HERE / "static" / "tools.js"), json.dumps(vals)], capture_output=True, text=True)
            assert res.returncode == 0, res.stderr
            r = tax.refund(year, "resident", gross, wh, has_help=bool(help_), family=fam == "family", spouse_income=sp, children=kids,
                           inv_losses=inv, phi_premium=prem, phi_rebate_received=got)
            want = f"${int(abs(r['refund']) + 0.5):,} " + ("refund" if r["refund"] >= 0 else "to pay")
            assert want in res.stdout, (year, gross, want, res.stdout[:400])
            if fam == "family" and r["medicare"] < gross * 0.02:
                assert "Family Medicare levy reduction" in res.stdout and "(family reduction)" in res.stdout, res.stdout
            if prem:
                assert "Private health insurance rebate:" in res.stdout and ("pay back" in res.stdout or "owed to you" in res.stdout)


def test_student_hours_page_and_js():
    if not shutil.which("node"):
        print("skip test_student_hours_page_and_js (no node)"); return
    js = r"""
global.window = global; global.location = {search: ""};
window.RATES = JSON.parse(process.argv[2]); window.PayCalc = require(process.argv[3]);
window.STUDENT_LIMIT = 48; window.NMW_CASUAL = 33.05;
var vals = JSON.parse(process.argv[5]);
var out = {};
var form = {getAttribute: function () { return "student"; }, addEventListener: function () {},
  querySelector: function (s) { if (s === ".tool-out") return out; return {value: vals[s.slice(1)]}; }};
global.document = {querySelectorAll: function (s) { return s.indexOf("payslip") > -1 ? [] : [form]; }, getElementById: function () { return null; }};
require(process.argv[4]);
console.log(out.innerHTML);
"""
    with tempfile.TemporaryDirectory() as d:
        build.build(Path(d) / "pay")
        html = (Path(d) / "pay" / "tools" / "student-work-hours.html").read_text()
        assert 'data-tool="student"' in html and "studyaustralia.gov.au" in html and "immi.homeaffairs.gov.au" in html
        assert "window.STUDENT_LIMIT=48" in html and "\\'" not in html
        assert "tools/student-work-hours.html" in (Path(d) / "pay" / "index.html").read_text()
        assert "student-work-hours.html" in (Path(d) / "pay" / "guides" / "student-visa-tax.html").read_text()
        rates = html.split("window.RATES=", 1)[1].split(";</script>", 1)[0]
        f = Path(d) / "t.js"; f.write_text(js)
        def run(**v):
            vals = {"rate": "30", "w1": "22", "w2": "24", "course": "cw", "studyweeks": "40", "breakhrs": "38", "kind": "resident"}
            vals.update({k: str(x) for k, x in v.items()})
            res = subprocess.run(["node", str(f), rates, str(HERE / "static" / "calc.js"), str(HERE / "static" / "tools.js"), json.dumps(vals)], capture_output=True, text=True)
            assert res.returncode == 0, res.stderr
            return res.stdout
        o = run()
        gross = 23 * 30 * 40 + 38 * 30 * 12
        assert "46 of 48 hrs" in o and "2 hours spare" in o and f"${gross:,}" in o, o[:400]
        assert f"${calculate(gross, 'resident')['net']:,.0f}" in o
        o = run(w1=30, w2=26)
        assert "8 hours over" in o and "headline warn" in o
        o = run(w1=30, w2=26, course="research")
        assert "no hours limit" in o and "warn" not in o
        o = run(rate=20, studyweeks=52, w1=10, w2=10)
        assert "below the adult casual minimum" in o and "tax-free threshold" in o


def test_public_holidays_data_and_pages():
    from datetime import date
    import holidays
    for y, states in holidays.HOL["years"].items():
        assert set(states) == set(holidays.STATES), y
        for code, rows in states.items():
            isos = [r[0] for r in rows]
            assert isos == sorted(isos) and all(i.startswith(y) for i in isos), (y, code)
            names = [r[1] for r in rows]
            assert "Christmas Day" in names and "Good Friday" in names and "Australia Day" in names, (y, code)
            for iso, name, _ in rows:
                if name == "Good Friday":
                    assert date.fromisoformat(iso).weekday() == 4
    # next holiday and filtering
    assert holidays.next_holiday("NSW", date(2026, 12, 5))[:2] == ("2026-12-25", "Christmas Day")
    assert holidays.next_holiday("NT", date(2026, 12, 5))[1] == "Christmas Eve"
    assert holidays.next_holiday("TAS", date(2026, 12, 26))[:2] == ("2026-12-28", "Boxing Day")
    pages = holidays.holiday_pages(build.page, build.ad_slot, build.cross_sell, date(2026, 12, 5))
    assert len(pages) == 9
    hub = pages["public-holidays/index.html"]
    assert "Christmas and New Year 2026-27" in hub and "fairwork.gov.au" in hub and 'data-tool="phpay"' in hub
    assert "Retail" in hub and "225%" in hub and "window.PH_AWARDS=" in hub
    nsw = pages["public-holidays/nsw.html"]
    assert "Rest of 2026" in nsw and "Fri 25 Dec 2026" in nsw and "Sun 25 Apr 2027" in nsw and "Additional Anzac Day holiday" in nsw
    assert "New South Wales public holidays 2027" in nsw and "Fri 3 Apr 2026" not in nsw
    vic = pages["public-holidays/vic.html"]
    assert "To be confirmed" in vic and "AFL Grand Final" in vic
    # after New Year the Christmas table goes
    assert "Christmas and New Year" not in holidays.holiday_pages(build.page, build.ad_slot, build.cross_sell, date(2027, 1, 5))["public-holidays/index.html"]


def test_public_holiday_pay_js():
    if not shutil.which("node"):
        print("skip test_public_holiday_pay_js (no node)"); return
    js = r"""
global.window = global; global.location = {search: ""};
window.RATES = {}; window.PayCalc = {};
var vals = JSON.parse(process.argv[3]);
var out = {};
var form = {getAttribute: function () { return "phpay"; }, addEventListener: function () {},
  querySelector: function (s) { if (s === ".tool-out") return out; return {value: vals[s.slice(1)]}; }};
global.document = {querySelectorAll: function (s) { return s.indexOf("payslip") > -1 || s.indexOf("phpay") > -1 ? [] : [form]; }, getElementById: function () { return null; }};
require(process.argv[2]);
console.log(out.innerHTML);
"""
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "t.js"; f.write_text(js)
        def run(**v):
            vals = {"base": "30", "hours": "8", "pct": "225", "emp": "perm"}
            vals.update({k: str(x) for k, x in v.items()})
            return subprocess.run(["node", str(f), str(HERE / "static" / "tools.js"), json.dumps(vals)], capture_output=True, text=True, check=True).stdout
        o = run()
        assert "$540.00" in o and "$67.50" in o and "$300.00" in o and "$240.00" in o, o  # 8*30*2.25, extra 540-240
        o = run(emp="casual", pct=250)
        assert "$600.00" in o and "$300.00" in o and "don" in o, o  # ordinary casual 8*30*1.25 = 300
        o = run(pct="")
        assert "Type the public holiday rate" in o


def test_mls_py():
    # ATO M2 2026 worked examples: Michelle $102,000 x 1% x 262/365 = $732.16; Alice $142,000 x 1.25% x 200/365 = $972.60
    assert tax.mls("2025-26", False, 102000, days_uncovered=262)["surcharge"] == 732.16
    assert tax.mls("2025-26", False, 142000, days_uncovered=200)["surcharge"] == 972.60
    assert tax.mls("2026-27", False, 105000)["tier"] == 0 and tax.mls("2026-27", False, 105001)["tier"] == 1
    assert tax.mls("2026-27", False, 164001)["rate"] == 0.015
    # reportable super pushes into a tier but the % applies to taxable income + RFB only
    r = tax.mls("2026-27", False, 100000, super_contrib=10000)
    assert r["tier"] == 1 and r["surcharge"] == 1000.0
    # family: $1,500 per child after the first, low-income spouse exempt
    assert tax.mls("2026-27", True, 150000, spouse_income=63000, children=3)["tier"] == 0  # 213,000 <= 213,000
    assert tax.mls("2026-27", True, 150000, spouse_income=63001, children=3)["tier"] == 1
    lo = tax.mls("2026-27", True, 20000, spouse_income=240000)
    assert lo["tier"] == 2 and lo["exempt_low"] and lo["surcharge"] == 0
    # rebate blends Jul-Mar and Apr-Jun rates for 2025-26: 0.75*24.288 + 0.25*24.118
    assert abs(tax.mls("2025-26", False, 50000, premium=2000)["rebate"] - round(2000 * (0.75 * 24.288 + 0.25 * 24.118) / 100, 2)) < 0.005
    assert tax.mls("2026-27", False, 200000, premium=2000)["rebate"] == 0


def test_mls_page_and_js():
    if not shutil.which("node"):
        print("skip test_mls_page_and_js (no node)"); return
    js = r"""
global.window = global; global.location = {search: ""};
window.RATES = JSON.parse(process.argv[2]); window.PayCalc = {};
var vals = JSON.parse(process.argv[4]);
var out = {};
var form = {getAttribute: function () { return "mls"; }, addEventListener: function () {},
  querySelector: function (s) { if (s === ".tool-out") return out; return {value: vals[s.slice(1)]}; }};
global.document = {querySelectorAll: function (s) { return s.indexOf("payslip") > -1 || s.indexOf("phpay") > -1 ? [] : [form]; }, getElementById: function () { return null; }};
require(process.argv[3]);
console.log(out.innerHTML);
"""
    with tempfile.TemporaryDirectory() as d:
        build.build(Path(d) / "pay")
        html = (Path(d) / "pay" / "tools" / "medicare-levy-surcharge.html").read_text()
        assert 'data-tool="mls"' in html and "medicare-levy-surcharge-income-thresholds-and-rates" in html and "income-thresholds-and-rates-for-the-private-health-insurance-rebate" in html
        assert "$105,000 or less" in html and "$164,001 or more" in html and "$210,001 to $246,000" in html and "24.118%" in html
        assert "tools/medicare-levy-surcharge.html" in (Path(d) / "pay" / "index.html").read_text()
        assert "medicare-levy-surcharge.html" in (Path(d) / "pay" / "tools" / "tax-refund.html").read_text()
        rates = html.split("window.RATES=", 1)[1].split(";</script>", 1)[0]
        assert "mls_sources" not in rates
        f = Path(d) / "t.js"; f.write_text(js)
        cases = [dict(year="2025-26", status="single", taxable=102000, days=262, premium=0),
                 dict(year="2026-27", status="single", taxable=140000, rfb=5000, premium=1800, age="65"),
                 dict(year="2026-27", status="family", kids=3, taxable=150000, spouse=70000, premium=4000),
                 dict(year="2026-27", status="family", taxable=20000, spouse=240000, premium=0),
                 dict(year="2026-27", status="single", taxable=90000, premium=1500)]
        for c in cases:
            vals = {"year": "2026-27", "status": "single", "kids": "0", "taxable": "0", "rfb": "0", "rsc": "0", "invloss": "0", "spouse": "0", "days": "365", "age": "u65", "premium": "0"}
            vals.update({k: str(v) for k, v in c.items()})
            res = subprocess.run(["node", str(f), rates, str(HERE / "static" / "tools.js"), json.dumps(vals)], capture_output=True, text=True)
            assert res.returncode == 0, res.stderr
            r = tax.mls(c["year"], c["status"] == "family", c["taxable"], rfb=c.get("rfb", 0), spouse_income=c.get("spouse", 0), children=c.get("kids", 0),
                        days_uncovered=c.get("days", 365), age=c.get("age", "u65"), premium=c["premium"])
            assert f"${r['surcharge']:,.2f}" in res.stdout, (c, r, res.stdout[:300])
            if c["premium"]:
                assert f"${r['rebate']:,.2f}" in res.stdout, (c, r, res.stdout[:400])
            assert "Check your numbers" not in res.stdout


def test_novated_py():
    near = lambda a, b, tol=0.01: abs(a - b) <= tol
    ev = tax.novated(100000, 60000, ev=True, years=3, rate=0.08, running_gst=3000, rego=900)
    assert ev["statutory_rate"] == 0 and ev["post"] == 0 and near(ev["pre"], ev["cost"])
    assert near(ev["gst_credit"], 60000 / 11) and near(ev["residual"], (60000 - 60000 / 11) * 0.4688)
    assert near(ev["rfb"], 60000 * 0.2 * 1.8868)
    ice = tax.novated(100000, 60000, ev=False, years=3, rate=0.08, running_gst=3000, rego=900)
    assert ice["taxable_value"] == 12000 and ice["post"] == 12000 and ice["rfb"] == 0
    assert near(ice["pre"], ice["cost"] - 12000 / 1.1) and ev["saving"] > ice["saving"]
    assert near(tax.novated(100000, 100000, ev=True)["gst_credit"], 69883 / 11)  # GST credit capped at car limit
    assert tax.novated(150000, 95000, ev=True)["statutory_rate"] == 0.2  # over LCT fuel-efficient threshold
    assert tax.novated(150000, 85000, ev=True, after_2027=True)["statutory_rate"] == 0.15
    assert tax.novated(150000, 70000, ev=True, after_2027=True)["statutory_rate"] == 0
    # zero interest: payments just repay the financed amount down to the residual
    z = tax.novated(80000, 44000, years=4, rate=0)
    assert near(z["monthly"] * 48, z["financed"] - z["residual"], 0.5)


def test_novated_page_and_js():
    if not shutil.which("node"):
        print("skip test_novated_page_and_js (no node)"); return
    js = r"""
global.window = global; global.location = {search: ""};
window.RATES = JSON.parse(process.argv[2]);
window.PayCalc = require(process.argv[5]);
var vals = JSON.parse(process.argv[4]);
var out = {};
var form = {getAttribute: function () { return "novated"; }, addEventListener: function () {},
  querySelector: function (s) { if (s === ".tool-out") return out; return {value: vals[s.slice(1)]}; }};
global.document = {querySelectorAll: function (s) { return s.indexOf("payslip") > -1 || s.indexOf("phpay") > -1 ? [] : [form]; }, getElementById: function () { return null; }};
require(process.argv[3]);
console.log(out.innerHTML);
"""
    with tempfile.TemporaryDirectory() as d:
        build.build(Path(d) / "pay")
        html = (Path(d) / "pay" / "tools" / "novated-lease.html").read_text()
        assert 'data-tool="novated"' in html and "electric-cars-exemption" in html and "not yet law" in html and "$91,661" in html
        assert "46.88%" in html and "$69,883" in html
        assert "tools/novated-lease.html" in (Path(d) / "pay" / "index.html").read_text()
        assert "novated-lease.html" in (Path(d) / "pay" / "tools" / "salary-packaging.html").read_text()
        rates = html.split("window.RATES=", 1)[1].split(";</script>", 1)[0]
        assert "novated_sources" not in rates
        f = Path(d) / "t.js"; f.write_text(js)
        cases = [dict(salary=100000, price=60000, car="ev"),
                 dict(salary=100000, price=60000, car="ice", years=5, rate=7.5),
                 dict(salary=150000, price=85000, car="ev", start="after", fees=400),
                 dict(salary=90000, price=50000, car="ev", help="yes", years=2),
                 dict(salary=180000, price=98000, car="ev", kind="foreign")]
        for c in cases:
            vals = {"salary": "0", "price": "0", "car": "ev", "start": "before", "years": "3", "rate": "8", "running": "3000", "rego": "900", "fees": "0", "kind": "resident", "help": "no"}
            vals.update({k: str(v) for k, v in c.items()})
            res = subprocess.run(["node", str(f), rates, str(HERE / "static" / "tools.js"), json.dumps(vals), str(HERE / "static" / "calc.js")], capture_output=True, text=True)
            assert res.returncode == 0, res.stderr
            r = tax.novated(c["salary"], c["price"], ev=c["car"] == "ev", after_2027=c.get("start") == "after", years=c.get("years", 3), rate=c.get("rate", 8) / 100,
                            running_gst=3000, rego=900, fees=c.get("fees", 0), kind=c.get("kind", "resident"), has_help=c.get("help") == "yes")
            for k in ("monthly", "pre", "lease_cost", "loan_cost"):
                assert f"${r[k]:,.2f}" in res.stdout, (c, k, r[k], res.stdout[:600])
            assert "Check your numbers" not in res.stdout


def test_whm_regional_work_page_and_js():
    if not shutil.which("node"):
        print("skip test_whm_regional_work_page_and_js (no node)"); return
    import datetime as dt
    js = r"""
global.window = global; global.location = {search: ""};
window.RATES = JSON.parse(process.argv[2]); window.PayCalc = require(process.argv[3]);
window.WHM = JSON.parse(process.argv[6]); window.HORTI_CASUAL = 32.18;
var vals = JSON.parse(process.argv[5]);
var out = {};
var form = {getAttribute: function () { return "whm"; }, addEventListener: function () {},
  querySelector: function (s) { if (s === ".tool-out") return out; return {value: vals[s.slice(1)]}; }};
global.document = {querySelectorAll: function (s) { return s.indexOf("payslip") > -1 ? [] : [form]; }, getElementById: function () { return null; }};
require(process.argv[4]);
console.log(out.innerHTML);
"""
    wr = tools.WR
    assert (wr["days_second_now"], wr["days_second_new"], wr["days_third"]) == (88, 120, 179)
    with tempfile.TemporaryDirectory() as d:
        build.build(Path(d) / "pay")
        root = Path(d) / "pay"
        html = (root / "tools" / "working-holiday-regional-work.html").read_text()
        assert 'data-tool="whm"' in html and "changes-to-whm-visa-application-rules" in html and "horticulture.fairwork.gov.au" in html
        assert "window.WHM=" in html and "\\'" not in html and "120 days" in html and "28 February 2027" in html
        hl1 = tools._horti_l1()
        assert f"${tools.casual(hl1):.2f}" in html
        assert awards.casual(25.74) == 32.18 and awards.casual(26.44) == 33.05  # half-up like FWO's published casual rates
        assert "tools/working-holiday-regional-work.html" in (root / "index.html").read_text()
        assert "working-holiday-regional-work.html" in (root / "guides" / "backpacker-tax.html").read_text()
        assert "working-holiday-regional-work.html" in (root / "pay-rates" / "horticulture.html").read_text()
        assert "working-holiday-regional-work.html" not in (root / "pay-rates" / "retail.html").read_text()
        assert "working-holiday-regional-work.html" in (root / "tools" / "index.html").read_text()
        rates = html.split("window.RATES=", 1)[1].split(";</script>", 1)[0]
        whm = html.split("window.WHM=", 1)[1].split(";", 1)[0]
        f = Path(d) / "t.js"; f.write_text(js)
        def run(**v):
            vals = {"passport": "other", "next": "second", "start": "2026-12-15", "done": "0", "rate": "32.18", "hours": "38"}
            vals.update({k: str(x) for k, x in v.items()})
            res = subprocess.run(["node", str(f), rates, str(HERE / "static" / "calc.js"), str(HERE / "static" / "tools.js"), json.dumps(vals), whm], capture_output=True, text=True)
            assert res.returncode == 0, res.stderr
            return res.stdout
        def au(day):
            return f"{day.day} {day.strftime('%b')} {day.year}"
        start = dt.date(2026, 12, 15)
        o = run()  # 88 days from 15 Dec ends after 28 Feb: new rules
        assert 'headline warn' in o and au(start + dt.timedelta(days=119)) in o and au(start + dt.timedelta(days=87)) in o
        gross = 32.18 * 38 * 120 / 7
        assert f"${round(gross):,}" in o, o
        assert f"${round(gross * 0.15):,}" in o
        assert "Latest start for the old rules" in o and au(dt.date(2027, 2, 28) - dt.timedelta(days=87)) in o
        o = run(done=30)  # 58 left: finishes 10 Feb 2027
        assert "headline warn" not in o and "Finish by " + au(start + dt.timedelta(days=57)) in o and "no invitation needed" in o
        o = run(done=88)
        assert "Specified work done" in o
        o = run(passport="uk")
        assert "No specified work needed" in o
        o = run(next="third", start="2026-06-01")
        assert "Finish by " + au(dt.date(2026, 6, 1) + dt.timedelta(days=178)) in o
        o = run(next="third", start="2027-01-01")
        assert "headline warn" in o and "179 days" in o and "not 88" not in o
        o = run(rate="25")
        assert "below the Horticulture Award" in o
        o = run(start="")
        assert "Enter a start date" in o


def test_payslip_apprentices_and_saturday_overtime():
    import awards
    data = {a["slug"]: a for a in json.loads((HERE / "awards.json").read_text())["awards"]}
    # standard rate worked back from printed apprentice dollars reproduces every printed weekly rate
    std = awards._std_rate(data["hospitality"])
    assert std and all(abs(awards._app_weekly(std, r["pcts"][0]) - r["weekly"]) < 0.005
                       for t in data["hospitality"]["apprentices"] for r in t["rows"] if r.get("weekly") and len(r["pcts"]) == 1)
    assert awards._std_rate(data["retail"]) is None  # retail prints no dollars: no guessing
    assert awards.payslip_apprentices({**data["retail"], "std_def": ""}) == []  # nor without the definition
    # electrical: % of the Electrical worker grade 5 weekly rate, half-up to the cent, / 38
    g5 = next(r["weekly"] for r in data["electrical"]["tables"][0]["rows"] if r["name"].endswith("grade 5"))
    el = dict(awards.payslip_apprentices(data["electrical"]))
    lab = next(k for k in el if "1st year (completed Year 12)" in k)
    assert el[lab] == awards._half_up(awards._app_weekly(g5, 55) / 38)
    # printed dollars are used as printed
    hb = dict(awards.payslip_apprentices(data["hair-beauty"]))
    assert hb["Hairdressing apprentice—has completed Year 12: 1st year"] == 16.2
    # an ambiguous named base is skipped
    fake = {"tables": [{"rows": [{"name": "Level 4", "weekly": 1000.0}]}, {"rows": [{"name": "Level 4", "weekly": 1100.0}]}]}
    assert awards._named_base(fake, "Level 4") is None
    assert awards._named_base({"tables": fake["tables"][:1]}, "standard rate (Level 4)") == 1000.0
    # Saturday overtime
    ho = awards.penalty_multipliers(data["hospitality"])
    assert ho["otsat"]["perm"] == 200 and ho["otsun"]["perm"] == 200 and "otsat2" not in ho
    re_ = awards.penalty_multipliers(data["restaurant"])
    assert re_["otsat"] == {"perm": 175.0, "casual": None, "hrs": 2} and re_["otsat2"]["perm"] == 200
    assert "otsat" not in awards.penalty_multipliers(data["retail"])  # Monday to Saturday overtime stays in ot1/ot2
    with tempfile.TemporaryDirectory() as d:
        build.build(Path(d) / "pay")
        html = (Path(d) / "pay" / "tools" / "payslip-checker.html").read_text()
    assert 'id="r_otsat"' in html and 'id="app"' in html
    assert "Saturday overtime for Hospitality, Restaurants and cafes, Aged care, Building and construction, Clubs;" in html
    assert "apprentice rates for Retail, Hospitality, Restaurants and cafes, Aged care, Childcare" in html


def test_payslip_saturday_overtime_js():
    """Saturday overtime rows count in the total but not for super."""
    if not shutil.which("node"):
        print("skip test_payslip_saturday_overtime_js (no node)"); return
    js = r"""
global.window = global; global.location = {search: ""};
var R = JSON.parse(process.argv[2]); window.RATES = R; window.PAYSLIP = JSON.parse(process.argv[3]);
window.PayCalc = require(process.argv[4]);
var vals = {award: "0", emp: "perm", weeks: "1", base: "16.20", app: "0", h_ord: "38", m_ord: "100", h_otsat: "2", m_otsat: "175",
  h_otsat2: "1", m_otsat2: "200", gross: "", tax: "", super: "", kind: "resident"};
var form = {getAttribute: function () { return "payslip"; }, addEventListener: function () {},
  querySelector: function (s) { if (s === ".tool-out") return out; var id = s.slice(1);
    return {value: vals[id] === undefined ? "0" : vals[id], getAttribute: function (a) { return a === "data-add" ? "0" : id + " hours"; }}; }};
var out = {};
global.document = {querySelectorAll: function (s) { return s.indexOf("payslip") > -1 ? [] : [form]; }, getElementById: function () { return null; }};
require(process.argv[5]);
console.log(out.innerHTML);
"""
    with tempfile.TemporaryDirectory() as d:
        build.build(Path(d) / "pay")
        html = (Path(d) / "pay" / "tools" / "payslip-checker.html").read_text()
        data = html.split("window.PAYSLIP=", 1)[1].split(";</script>", 1)[0]
        rates = html.split("window.RATES=", 1)[1].split(";</script>", 1)[0]
        f = Path(d) / "t.js"; f.write_text(js)
        res = subprocess.run(["node", str(f), rates, data, str(HERE / "static" / "calc.js"), str(HERE / "static" / "tools.js")], capture_output=True, text=True)
        assert res.returncode == 0, res.stderr
        o = res.stdout
        # 38 x 16.20 = 615.60; 2 x 28.35 = 56.70; 1 x 32.40 = 32.40; total 704.70; super 12% of 615.60 = 73.87
        assert "$704.70" in o and "$73.87" in o and "apprentice rate" in o, o


def test_abn_py():
    r = tax.abn(80000, 5000)
    # $75,000 taxable: 4,020 + 30,000 x 30% = 13,020 basic; offset capped at $1,000; Medicare 1,500
    assert r["basic"] == 13020 and r["sbito"] == 1000 and r["total"] == 13520 and r["gst_must"] and r["payg_likely"]
    r = tax.abn(30000, 2000, wages=50000, withheld=8000, emp_rate=35)
    # 16% x 13,920 x 28,000/78,000 = 799.51
    assert abs(r["sbito"] - 799.51) < 0.01 and not r["gst_must"] and abs(r["need_rate"] - 35 * 52 * 1.12 / 44) < 0.01
    assert r["owing"] == round(r["total"] - 8000, 2)
    assert tax.abn(20000, rideshare=True)["gst_must"] and tax.abn(15000)["sbito"] == 0  # under tax-free threshold
    assert tax.abn(1000, 5000)["net_biz"] == 0
    w = tax.abn(40000, kind="whm")
    assert w["medicare"] == 0 and abs(w["sbito"] - 960) < 0.01  # 15% x 40,000 = 6,000; 16% = 960


def test_abn_page_and_js():
    if not shutil.which("node"):
        print("skip test_abn_page_and_js (no node)"); return
    js = r"""
global.window = global; global.location = {search: ""};
window.RATES = JSON.parse(process.argv[2]);
window.PayCalc = require(process.argv[5]);
var vals = JSON.parse(process.argv[4]);
var out = {};
var form = {getAttribute: function () { return "abn"; }, addEventListener: function () {},
  querySelector: function (s) { if (s === ".tool-out") return out; return {value: vals[s.slice(1)]}; }};
global.document = {querySelectorAll: function (s) { return s.indexOf("payslip") > -1 || s.indexOf("phpay") > -1 ? [] : [form]; }, getElementById: function () { return null; }};
require(process.argv[3]);
console.log(out.innerHTML);
"""
    with tempfile.TemporaryDirectory() as d:
        build.build(Path(d) / "pay")
        html = (Path(d) / "pay" / "tools" / "abn-tax.html").read_text()
        assert 'data-tool="abn"' in html and "$75,000" in html and "16%" in html and "small-business-income-tax-offset" in html
        assert "tools/abn-tax.html" in (Path(d) / "pay" / "index.html").read_text()
        assert "abn-tax.html" in (Path(d) / "pay" / "tools" / "tax-refund.html").read_text()
        rates = html.split("window.RATES=", 1)[1].split(";</script>", 1)[0]
        assert "abn_sources" not in rates
        f = Path(d) / "t.js"; f.write_text(js)
        cases = [dict(invoiced=80000, expenses=5000), dict(invoiced=30000, expenses=2000, wages=50000, withheld=8000),
                 dict(invoiced=60000, help="yes", super=5000), dict(invoiced=40000, kind="whm", ride="yes"),
                 dict(invoiced=120000, expenses=10000, kind="foreign", emprate=0)]
        for c in cases:
            vals = {"invoiced": "0", "expenses": "0", "wages": "0", "withheld": "0", "super": "0", "kind": "resident", "help": "no", "ride": "no", "emprate": "35", "phdays": "10"}
            vals.update({k: str(v) for k, v in c.items()})
            res = subprocess.run(["node", str(f), rates, str(HERE / "static" / "tools.js"), json.dumps(vals), str(HERE / "static" / "calc.js")], capture_output=True, text=True)
            assert res.returncode == 0, res.stderr
            r = tax.abn(c["invoiced"], c.get("expenses", 0), c.get("wages", 0), c.get("withheld", 0), c.get("super", 0), c.get("kind", "resident"),
                        c.get("help") == "yes", c.get("ride") == "yes", c.get("emprate", 35))
            for k in ("aside", "total", "take_home", "sbito"):
                assert f"${r[k]:,.2f}" in res.stdout, (c, k, r[k], res.stdout[:800])
            if c.get("emprate", 35):
                assert f"${r['need_rate']:,.2f}/hr" in res.stdout
            assert ("must register for GST" in res.stdout) == r["gst_must"], c
            assert "Check your numbers" not in res.stdout


def test_final_pay_py():
    # Genuine redundancy, 40, 6 years, $1,500/wk: notice 4 wks $6,000 + NES 11 wks $16,500 = $22,500 under the
    # tax-free limit 13,598 + 6 x 6,801 = 54,404. 76 hrs leave at $39.47 = $3,000 + 17.5% = $3,525 at 32% = $1,128.
    r = tax.final_pay("redundancy", 40, 6, 1500, 38, 76, True, 0, True, False, 60000)
    assert r["limit"] == 54404 and r["tax_free"] == 22500 and r["etp"] == 0 and r["leave_tax"] == 1128 and r["net"] == 24897 and r["super"] == 720
    # Over the limit: $100,000 offered, 2 years: limit 13,598 + 13,602 = 27,200; notice 2 + 1 (over 45) wks; ETP 75,800 at 32%
    r = tax.final_pay("redundancy", 50, 2.5, 1000, 38, 0, False, 0, True, False, 50000, offered=100000)
    assert r["notice_weeks"] == 3 and r["limit"] == 27200 and r["etp"] == 75800 and abs(r["etp_tax"] - 75800 * 0.32) < 0.01
    # Age 60+: 17%; age 67: not genuine, no tax-free part
    assert tax.final_pay("redundancy", 61, 2.5, 1000, offered=100000, in_lieu=False)["etp_rate"] == 0.17
    r = tax.final_pay("redundancy", 67, 5, 1000, in_lieu=False, other_income=50000)
    assert not r["genuine"] and r["tax_free"] == 0 and r["etp"] == 10000 and r["redundancy"] == 10000
    # Dismissal, whole-of-income cap: $170,000 other income leaves $10,000 at 17%; $15,000 notice -> $5,000 at 47%
    r = tax.final_pay("dismissal", 62, 10, 3000, 38, 0, False, 0, True, False, 170000)
    assert r["notice"] == 15000 and r["cap2"] == 10000 and r["over_cap"] == 5000 and abs(r["etp_tax"] - (1700 + 2350)) < 0.01
    # Resigning: leave at marginal rates (30% + 2% Medicare at $100k), no notice pay, small business ignored
    r = tax.final_pay("resign", 30, 2, 1200, 38, 100, False, 0, False, True, 100000)
    assert r["notice"] == 0 and r["redundancy"] == 0 and abs(r["leave_tax"] - r["leave"] * 0.32) < 0.02
    assert tax.final_pay("redundancy", 30, 5, 1000, small_biz=True, in_lieu=False)["redundancy"] == 0


def test_final_pay_page_and_js():
    if not shutil.which("node"):
        print("skip test_final_pay_page_and_js (no node)"); return
    js = r"""
global.window = global; global.location = {search: ""};
window.RATES = JSON.parse(process.argv[2]); window.WORK = JSON.parse(process.argv[6]);
window.PayCalc = require(process.argv[5]);
var vals = JSON.parse(process.argv[4]);
var out = {};
var form = {getAttribute: function () { return "finalpay"; }, addEventListener: function () {},
  querySelector: function (s) { if (s === ".tool-out") return out; return {value: vals[s.slice(1)]}; }};
global.document = {querySelectorAll: function (s) { return s.indexOf("payslip") > -1 || s.indexOf("phpay") > -1 ? [] : [form]; }, getElementById: function () { return null; }};
require(process.argv[3]);
console.log(out.innerHTML);
"""
    with tempfile.TemporaryDirectory() as d:
        build.build(Path(d) / "pay")
        html = (Path(d) / "pay" / "tools" / "final-pay.html").read_text()
        assert 'data-tool="finalpay"' in html and "$13,598" in html and "$6,801" in html and "$270,000" in html and "$180,000" in html
        assert "tools/final-pay.html" in (Path(d) / "pay" / "index.html").read_text()
        for page in ("notice-redundancy", "leave", "index"):
            assert "final-pay.html" in (Path(d) / "pay" / "tools" / f"{page}.html").read_text(), page
        rates = html.split("window.RATES=", 1)[1].split(";</script>", 1)[0]
        work = html.split("window.WORK=", 1)[1].split(";</script>", 1)[0]
        assert "final_pay_sources" not in rates
        f = Path(d) / "t.js"; f.write_text(js)
        cases = [dict(reason="redundancy", age=40, years=6, weekly=1500, alhours=76),
                 dict(reason="redundancy", age=50, years=2.5, weekly=1000, alhours=0, offered=100000, other=50000),
                 dict(reason="redundancy", age=67, years=5, weekly=1000, inlieu="no", other=50000),
                 dict(reason="dismissal", age=62, years=10, weekly=3000, alhours=0, other=170000),
                 dict(reason="resign", age=30, years=2, weekly=1200, alhours=100, loading="no", inlieu="no", other=100000, lslhours=40)]
        for c in cases:
            vals = {"reason": "resign", "age": "40", "years": "6", "weekly": "1500", "hours": "38", "alhours": "76", "loading": "yes",
                    "lslhours": "0", "inlieu": "yes", "small": "0", "offered": "0", "other": "60000"}
            vals.update({k: str(v) for k, v in c.items()})
            res = subprocess.run(["node", str(f), rates, str(HERE / "static" / "tools.js"), json.dumps(vals), str(HERE / "static" / "calc.js"), work],
                                 capture_output=True, text=True)
            assert res.returncode == 0, res.stderr
            r = tax.final_pay(vals["reason"], float(vals["age"]), float(vals["years"]), float(vals["weekly"]), float(vals["hours"]),
                              float(vals["alhours"]), vals["loading"] == "yes", float(vals["lslhours"]), vals["inlieu"] == "yes",
                              vals["small"] == "1", float(vals["other"]), float(vals["offered"]))
            for k in ("gross", "net"):
                assert f"${r[k]:,.2f}" in res.stdout, (c, k, r[k], res.stdout[:900])
            if r["tax_free"]:
                assert f"${r['tax_free']:,.2f}" in res.stdout
            if r["etp_tax"]:
                assert f"${r['etp_tax']:,.2f}" in res.stdout, (c, r, res.stdout[:900])


def test_jobs():
    import jobs
    assert jobs.detail_items("Cook grade 1; Clerical grade 1") == ["Cook grade 1", "Clerical grade 1"]
    assert jobs.detail_items("Food and beverage attendant grade 1Kitchen attendant grade 1PGA Associate year 1") == [
        "Food and beverage attendant grade 1", "Kitchen attendant grade 1", "PGA Associate year 1"]
    assert jobs.detail_items("Door person/security officer grade 1") == ["Door person/security officer grade 1"]
    data = jobs.load()
    by = {a["slug"]: a for a in data}
    chef = next(j for j in jobs.JOBS if j["slug"] == "chef-cook")
    rows = jobs.job_rows(chef, data)
    assert {x["award"]["slug"] for x in rows} == {"hospitality", "restaurant", "clubs"}
    # every row's rate is the level's rate in awards.json, and the job name is printed beside that level
    for x in rows:
        assert x["label"] in x["row"]["detail"] and x["row"] in by[x["award"]["slug"]]["tables"][0]["rows"]
    rn = jobs.job_rows(next(j for j in jobs.JOBS if j["slug"] == "registered-nurse"), data)
    assert rn and all("registered nurse" in x["label"].lower() for x in rn)
    for j in jobs.JOBS:
        assert jobs.job_rows(j, data), j["slug"]
    with tempfile.TemporaryDirectory() as d:
        build.build(Path(d))
        html = (Path(d) / "jobs" / "chef-cook.html").read_text()
        lo = min(x["row"]["hourly"] for x in rows)
        assert f"${lo:.2f}" in html and "find-my-award" in html and "Cook (tradesperson) grade 3" in html
        assert 'href="../pay-rates/hospitality/level-4.html"' in html
        idx = (Path(d) / "jobs" / "index.html").read_text()
        assert all(f'href="{j["slug"]}.html"' in idx for j in jobs.JOBS)
        assert "jobs/chef-cook.html" in (Path(d) / "pay-rates" / "hospitality.html").read_text()
        assert "jobs/index.html" in (Path(d) / "index.html").read_text()
        assert "jobs/index.html" in (Path(d) / "pay-rates" / "index.html").read_text()



def test_pay_rise():
    if not shutil.which("node"):
        print("skip test_pay_rise (no node)"); return
    js = r"""
global.window = global; global.location = {search: ""};
window.RATES = JSON.parse(process.argv[2]); window.WORK = JSON.parse(process.argv[6]);
window.PayCalc = require(process.argv[5]);
var vals = JSON.parse(process.argv[4]);
var out = {};
var form = {getAttribute: function () { return "payrise"; }, addEventListener: function () {},
  querySelector: function (s) { if (s === ".tool-out") return out; return {value: vals[s.slice(1)]}; }};
global.document = {querySelectorAll: function (s) { return s.indexOf("payslip") > -1 || s.indexOf("phpay") > -1 ? [] : [form]; }, getElementById: function () { return null; }};
require(process.argv[3]);
console.log(out.innerHTML);
"""
    with tempfile.TemporaryDirectory() as d:
        build.build(Path(d) / "pay")
        html = (Path(d) / "pay" / "tools" / "pay-rise.html").read_text()
        assert 'data-tool="payrise"' in html and "abs.gov.au" in html and "Schedule 5" in html
        assert "tools/pay-rise.html" in (Path(d) / "pay" / "index.html").read_text()
        assert "pay-rise.html" in (Path(d) / "pay" / "tools" / "index.html").read_text()
        rates = html.split("window.RATES=", 1)[1].split(";</script>", 1)[0]
        work = html.split("window.WORK=", 1)[1].split(";</script>", 1)[0]
        f = Path(d) / "t.js"; f.write_text(js)
        R = json.loads(rates)
        cases = [(dict(pay="70000", per="year", how="pct", rise="5"), 70000, 73500, "resident", False),
                 (dict(pay="30", per="hour", hours="38", how="new", rise="33", help="1"), 30 * 38 * 52, 33 * 38 * 52, "resident", True),
                 (dict(pay="1000", per="week", how="pct", rise="3", kind="whm"), 52000, 52000 * 1.03, "whm", False)]
        for vals_in, old, new, kind, hlp in cases:
            vals = {"pay": "70000", "per": "year", "hours": "38", "how": "pct", "rise": "4.75", "kind": "resident", "help": "0", "cpi": "4.9"}
            vals.update(vals_in)
            res = subprocess.run(["node", str(f), rates, str(HERE / "static" / "tools.js"), json.dumps(vals), str(HERE / "static" / "calc.js"), work],
                                 capture_output=True, text=True)
            assert res.returncode == 0, res.stderr
            a, b = tax.calculate(old, kind, hlp), tax.calculate(new, kind, hlp)
            dn = b["net"] - a["net"]
            assert f"+${dn / 52:,.2f} a week" in res.stdout, (vals_in, dn, res.stdout[:600])
            assert f"${b['net'] / 26:,.2f}" in res.stdout
        assert "buys less" in res.stdout and "should be at least" in res.stdout

def test_clause_penalties_parse():
    """Rates written into clauses are read from the wording; changed wording is dropped, never guessed."""
    from awardparse import clause_penalties
    html = ("<p>26.1 Employees will be paid for ordinary hours worked between midnight on Friday and midnight on Saturday at <a>150%</a> of the ordinary rate of pay, "
            "and for ordinary hours worked between midnight on Saturday and midnight on Sunday at 200% of the ordinary rate of pay.</p>"
            "<p>(a) between midnight Friday and midnight Saturday \u2013 175% of the ordinary rate of pay (inclusive of the casual loading); and </p>"
            "<p>[26.4(b) varied by PR713525 ppc 01Jul20]</p><p>(b) between midnight Saturday and midnight Sunday \u2013 225% of the ordinary rate of pay (inclusive of the casual loading).</p>"
            "<p>(a) An employee required to work on a public holiday will be paid double time and a half of their ordinary rate of pay for all time worked.</p>")
    r = clause_penalties("schads", html)
    assert r["all"] == {"sat": {"perm": 150.0, "casual": 175.0}, "sun": {"perm": 200.0, "casual": 225.0}, "ph": {"perm": 250.0, "casual": None}}, r
    assert clause_penalties("schads", html.replace("double time and a half", "a special rate"))["all"].get("ph") is None
    assert clause_penalties("schads", html.replace("150%", "160%"))["all"]["sat"]["perm"] == 160.0  # follows the award
    assert clause_penalties("retail", html) == {} and clause_penalties("nurses", html) == {}


def test_clause_penalties_data():
    import awards
    data = {a["slug"]: a for a in json.loads((HERE / "awards.json").read_text())["awards"]}
    pm = awards.penalty_multipliers
    sc = pm(data["schads"])
    assert sc["sat"] == {"perm": 150.0, "casual": 175.0} and sc["ph"]["casual"] == 275.0 and sc["ot1"]["hrs"] == 2 and sc["ot1"]["casual"] is None
    assert pm(data["schads"], None, "sacs")["ot1"]["hrs"] == 3
    nu = pm(data["nurses"])
    assert nu["sun"] == {"perm": 175.0, "casual": 218.75} and nu["ph"] == {"perm": 200.0, "casual": 250.0} and nu["otph"]["casual"] == 312.5
    rn4 = pm(data["nurses"], None, awards.pen_stream(data["nurses"], "Registered nurse level 4 grade 1"))
    assert "ot1" not in rn4 and "bands" not in rn4 and rn4["sat"]["perm"] == 150.0
    ag = pm(data["aged-care"])
    assert ag["sun"] == {"perm": 175.0, "casual": 200.0} and ag["ot1"]["casual"] == 187.5 and ag["otsat"]["pt"] is None and len(ag["bands"]) == 3
    assert pm(data["childcare"])["sun"] == {"perm": 200.0, "casual": None} and len(pm(data["childcare"])["bands"]) == 4
    assert pm(data["health-professionals"])["sun"]["perm"] == 150.0 and pm(data["storage"])["bands"][2]["casual"] == 155.0
    assert pm(data["clubs"])["sun"] == {"perm": 175.0, "casual": 175.0} and pm(data["clubs"])["bands"][0]["add"] == 2.95
    # dollars as printed in the awards' own schedules (rates from 1 July 2026)
    nurse = awards.pen_table_html(nu, 28.09, on_casual_rate=True)
    for v in ("31.60", "32.30", "42.14", "49.16", "56.18", "38.62", "39.33", "52.67", "61.44", "70.22"):
        assert f"${v}<" in nurse, v
    store = awards.pen_table_html(pm(data["storage"]), 27.08)
    for v in ("40.62", "54.16", "67.70", "37.24", "37.91", "41.97", "47.39", "60.93", "74.47"):
        assert f"${v}<" in store, v


def test_payslip_all_levels():
    import awards
    data = {a["slug"]: a for a in awards.payslip_data(json.loads((HERE / "awards.json").read_text())["awards"])}
    assert len(data["schads"]["levels"]) > 50 and len(data["nurses"]["levels"]) > 50 and len(data["aged-care"]["levels"]) == 17
    for slug in ("schads", "nurses", "aged-care"):
        names = [x[0] for x in data[slug]["levels"]]
        assert len(set(names)) == len(names), slug
    sc = {x[0]: x for x in data["schads"]["levels"]}
    assert data["schads"]["pens"][sc["Home care disability level 2 pay point 1"][3]]["ot1"]["hrs"] == 2
    assert data["schads"]["pens"][sc["Social and community services level 2 pay point 1"][3]]["ot1"]["hrs"] == 3
    with tempfile.TemporaryDirectory() as d:
        build.build(Path(d) / "pay")
        base = Path(d) / "pay"
        page = (base / "pay-rates" / "schads" / "social-and-community-services-level-2-pay-point-1.html").read_text()
        assert 'id="penalty"' in page and "check award" in page and "disability services" in page
        award = (base / "pay-rates" / "schads.html").read_text()
        assert "Penalty and overtime rates (from the award)" in award and "clause 25" in award
        assert 'id="r_b3"' in (base / "tools" / "payslip-checker.html").read_text()


def test_industry_allowance_awards():
    """Electrical, construction and horticulture: clause rates, and dollars on the "ordinary hourly rate" that
    includes the allowances everyone gets. Figures as printed in the awards' schedules (rates from 1 July 2026)."""
    import awards
    from awardparse import clause_penalties, ordinary_allowances
    html = ("<p>(a) Industry allowance</p><p>An all-purpose allowance of $41.41 per week will be paid</p><p>a tool allowance of $22.31 per week must be paid for all-purposes "
            "of the award to: (i) Electrical workers at grade 5 and beyond;</p>")
    assert [x["weekly"] for x in ordinary_allowances("electrical", html)] == [41.41, 22.31]
    assert ordinary_allowances("electrical", html.replace("all-purposes", "some purposes")) == [] and ordinary_allowances("retail", html) == []
    ot = ("<p>For all work done outside ordinary hours by a full-time or part-time employee, except on Sundays and public holidays, the rates of pay will be 150% of the ordinary hourly rate for the first 2 hours and 200% of it</p>"
          "<p>For all work done outside ordinary hours by a casual employee, except on Sundays and public holidays, the rates of pay will be 187.5% of the ordinary hourly rate for the first 2 hours and 250% of it</p>")
    assert clause_penalties("electrical", ot)["all"] == {"ot1": {"perm": 150.0, "casual": 187.5, "hrs": 2}, "ot2": {"perm": 200.0, "casual": 250.0}}
    data = {a["slug"]: a for a in json.loads((HERE / "awards.json").read_text())["awards"]}
    el = data["electrical"]
    ords = [awards.ordinary_rates(el, r)[0][1] for r in el["tables"][0]["rows"]]
    assert ords == [27.53, 27.75, 28.64, 29.53, 31.13, 32.05, 33.81, 35.44, 36.14, 38.91], ords  # Schedule B.2.1
    pen = awards.penalty_multipliers(el)
    one = awards.pen_table_html(pen, ords[0])
    for v in ("68.83", "41.30", "55.06", "86.03", "31.66", "35.79", "38.54", "51.62", "42.67"):  # B.2 and B.3, grade 1
        assert f"${v}<" in one, v
    co = data["construction"]
    top = awards.ordinary_rates(co, co["tables"][0]["rows"][-1])
    assert [x[1] for x in top] == [28.44, 28.08]  # (1013.50 + 67.15 or 53.72) / 38
    pc = awards.penalty_multipliers(co)
    assert pc["otsat"] == {"perm": 150.0, "casual": 175.0, "hrs": 2} and pc["ph"] == {"perm": 250.0, "casual": 275.0} and pc["bands"][0]["casual"] is None
    ho = awards.penalty_multipliers(data["horticulture"])
    assert ho["sat"] == {"perm": None, "casual": 125.0} and "ot2" not in ho
    tab = awards.pen_table_html(ho, 25.74)
    for v in ("38.61", "51.48", "29.60", "32.18", "57.92", "45.05"):  # Schedule B.2 and B.3, level 1
        assert f"${v}<" in tab, v
    assert "Overtime, Monday to Saturday" in tab and "None" not in tab and "check award" not in tab.split("Casual, any day")[1].split("</tr>")[0]
    pay = {a["slug"]: a for a in awards.payslip_data(list(data.values()))}
    assert len(pay["construction"]["levels"]) == 24 and pay["electrical"]["levels"][0][1] == 27.53 and not pay["horticulture"]["allow"]
    holi = {a["slug"]: a for a in __import__("holidays").ph_awards()}
    assert holi["construction"]["base"] == 28.08 and holi["electrical"]["base"] == 27.53
    page = lambda path, title, desc, body, up: body
    award = awards.award_page(co, page, lambda: "", lambda up: "")[1]
    assert 'id="ordinary"' in award and "$67.15 a week" in award and "ordinary hourly rate (minimum plus" in award
    assert 'id="ordinary"' not in awards.award_page(data["horticulture"], page, lambda: "", lambda up: "")[1]
    lv = awards.level_rows(el)
    html = awards.level_page(el, *lv[4], lv, page, lambda: "", lambda up: "")
    assert "industry allowance and tool allowance" in html and "$31.13" in html and "$46.70<" in html


def test_fetch_backs_off():
    import importlib.util
    spec = importlib.util.spec_from_file_location("fetch_awards", HERE / "scripts" / "fetch_awards.py")
    fa = importlib.util.module_from_spec(spec); spec.loader.exec_module(fa)
    codes = [f"MA{i}" for i in range(20)]

    def run(answer):
        asked, slept = [], []
        def get(code, out):
            asked.append(code)
            return answer(code, asked.count(code))
        return fa.fetch_all(codes, None, get, slept.append), asked, slept
    left, asked, _ = run(lambda c, k: "refused")
    assert left == codes and len(asked) == 3  # stops at once, no second round
    left, asked, slept = run(lambda c, k: "failed" if c == "MA4" and k == 1 else "ok")
    assert left == [] and len(asked) == 21 and 90 in slept  # one timeout is retried
    left, asked, _ = run(lambda c, k: "refused" if c in ("MA1", "MA7") else "ok")
    assert left == ["MA1", "MA7"] and len(asked) == 22  # refusals that aren't in a row don't stop the run


def test_gst_py():
    assert tax.gst(100) == {"ex": 100.0, "gst": 10.0, "inc": 110.0}
    assert tax.gst(110, True) == {"ex": 100.0, "gst": 10.0, "inc": 110.0}
    assert tax.gst(0.05)["gst"] == 0.01 and tax.gst(1.15)["gst"] == 0.12  # half a cent rounds up
    assert tax.gst(82.50, True)["gst"] == 7.5 and tax.gst(99.95, True)["gst"] == 9.09 and tax.gst(-5)["inc"] == 0
    b = tax.bas(22000, 1000, 3300, 500, 800)
    assert b == {"g1": 23000, "1a": 2000, "1b": 300, "net_gst": 1700, "total": 3000}
    assert tax.bas(1100, 0, 5500)["total"] == -400


def test_gst_page_and_js():
    from datetime import datetime
    R = tax.RATES["gst"]
    assert [datetime.strptime(d, "%d %B %Y").strftime("%a") for _, d in R["bas_quarters"]] == ["Wed", "Sun", "Wed", "Wed"]
    hol = json.loads((HERE / "holidays.json").read_text())
    assert "2027-03-01" in json.dumps(hol)  # WA Labour Day, named on the page
    if not shutil.which("node"):
        print("skip test_gst_page_and_js (no node)"); return
    js = r"""
global.window = global; global.location = {search: ""};
window.RATES = {}; window.PayCalc = {};
var cases = JSON.parse(process.argv[3]), forms = cases.map(function (c) {
  var out = {};
  return {out: out, getAttribute: function () { return c.tool; }, addEventListener: function () {},
    querySelector: function (s) { return s === ".tool-out" ? out : {value: c[s.slice(1)] || ""}; }};
});
global.document = {querySelectorAll: function (s) { return s.indexOf("payslip") > -1 || s.indexOf("phpay") > -1 ? [] : forms; }, getElementById: function () { return null; }};
require(process.argv[2]);
console.log(JSON.stringify(forms.map(function (f) { return f.out.innerHTML || f.out.textContent; })));
"""
    prices = [100, 0.05, 1.15, 110, 82.5, 99.95, 1234.56, 8.35, 0.15, 19.95, 1000000]
    cases = [dict(tool="gst", amount=str(p), mode=m) for p in prices for m in ("add", "inc")]
    quarters = [(22000, 0, 3300, 0, 0), (22000, 1000, 3300, 500, 800), (1100, 0, 5500, 0, 0), (12345.67, 0, 890.12, 250, 0)]
    cases += [dict(zip(("tool", "sales", "free", "purchases", "instalment", "withheld"), ["bas"] + [str(x) for x in q])) for q in quarters]
    with tempfile.TemporaryDirectory() as d:
        build.build(Path(d) / "pay")
        html = (Path(d) / "pay" / "tools" / "gst-calculator.html").read_text()
        assert 'data-tool="gst"' in html and 'data-tool="bas"' in html and "28 April 2027" in html and "$82.50" in html and "gst-free-sales" in html
        assert "gst_sources" not in html
        for p in ("index.html", "tools/index.html", "tools/abn-tax.html"):
            assert "gst-calculator.html" in (Path(d) / "pay" / p).read_text(), p
        f = Path(d) / "t.js"; f.write_text(js)
        res = subprocess.run(["node", str(f), str(HERE / "static" / "tools.js"), json.dumps(cases)], capture_output=True, text=True)
        assert res.returncode == 0, res.stderr
    outs = json.loads(res.stdout)
    for c, o in zip(cases, outs):
        if c["tool"] == "gst":
            r = tax.gst(float(c["amount"]), c["mode"] == "inc")
            for k in ("ex", "gst", "inc"):
                assert f"<td>${r[k]:,.2f}</td>" in o, (c, k, r, o)
        else:
            r = tax.bas(*(float(c[k]) for k in ("sales", "free", "purchases", "instalment", "withheld")))
            assert f"<strong>${abs(r['total']):,.2f}</strong>" in o and f"${r['1a']:,.2f}" in o and f"${r['1b']:,.2f}" in o and f"${r['g1']:,.2f}" in o, (c, r, o)
            assert ("refund for the quarter" in o) == (r["total"] < 0)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("ok", name)
