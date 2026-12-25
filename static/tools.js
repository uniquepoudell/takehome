/* Interactive work tools. Each form has data-tool; results go in .tool-out. */
(function () {
  "use strict";
  if (typeof document === "undefined") return;
  var W = window.WORK || {}, R = window.RATES, P = window.PayCalc;
  var $ = function (f, id) { var el = f.querySelector("#" + id); return el ? el.value : ""; };
  var n = function (f, id) { return parseFloat(String($(f, id)).replace(/[^0-9.\-]/g, "")) || 0; };
  var fmt = new Intl.NumberFormat("en-AU", { style: "currency", currency: "AUD", minimumFractionDigits: 2, maximumFractionDigits: 2 });
  var fmt0 = new Intl.NumberFormat("en-AU", { style: "currency", currency: "AUD", maximumFractionDigits: 0 });
  function table(rows, head) {
    var h = head ? "<thead><tr>" + head.map(function (c) { return "<th>" + c + "</th>"; }).join("") + "</tr></thead>" : "";
    return '<div class="tablewrap"><table class="result">' + h + "<tbody>" + rows.map(function (r) {
      return "<tr" + (r.cls ? ' class="' + r.cls + '"' : "") + "><th>" + r[0] + "</th>" + r.slice(1).map(function (c) { return "<td>" + c + "</td>"; }).join("") + "</tr>";
    }).join("") + "</tbody></table></div>";
  }
  function big(v, sub) { return '<div class="headline"><strong>' + v + "</strong><span>" + sub + "</span></div>"; }
  function lookup(tbl, x) { for (var i = 0; i < tbl.length; i++) if (tbl[i][0] === null || x <= tbl[i][0]) return tbl[i][1]; return 0; }
  function lookupBelow(tbl, x) { for (var i = 0; i < tbl.length; i++) if (tbl[i][0] === null || x < tbl[i][0]) return tbl[i][1]; return 0; }

  function mlsCalc(yr, fam, taxable, rfb, rsc, inv, spouse, kids, days) {
    var M = R.mls, Y = M.years[yr];
    var own = taxable + rfb + rsc + inv, test = own + (fam ? spouse : 0);
    var add = fam ? M.child_add * Math.max(0, kids - 1) : 0, bounds = (fam ? Y.family : Y.single).map(function (b) { return b + add; });
    var tier = bounds.filter(function (b) { return test > b; }).length;
    var low = (yr === R.year ? R : R.prior_years[yr]).medicare.low, exemptLow = fam && own <= low;
    var rate = exemptLow ? 0 : M.rates[tier];
    days = Math.min(365, Math.max(0, Math.round(days)));
    return { own: own, test: test, add: add, bounds: bounds, tier: tier, low: low, exemptLow: exemptLow, rate: rate, days: days,
      fullYear: Math.round((taxable + rfb) * rate * 100) / 100, surcharge: Math.round((taxable + rfb) * rate * days / 365 * 100) / 100 };
  }

  function medSingle(Y, x) { var m = Y.medicare; return x <= m.low ? 0 : Math.min(x * m.rate, (x - m.low) * 0.10); }
  // Medicare levy family reduction (Medicare Levy Act 1986 s8): mirrors tax.medicare_family
  function medFamily(Y, taxable, spouse, kids) {
    var m = Y.medicare, single = medSingle(Y, taxable);
    if (taxable <= m.high || !m.family) return { levy: single, thr: 0, fam: taxable, reduced: false };
    var fam = taxable + spouse, thr = m.family + m.family_child * kids;
    if (fam <= thr) return { levy: 0, thr: thr, fam: fam, reduced: single > 0 };
    var red = Math.max(0, m.rate * thr - 0.08 * (fam - thr));
    if (medSingle(Y, spouse) > 0) red *= taxable / fam;
    var levy = Math.max(0, single - red);
    return { levy: Math.round(levy * 100) / 100, thr: thr, fam: fam, reduced: levy < single };
  }

  var tools = {
    penalty: function (f) {
      var base = n(f, "base"), casual = $(f, "emp") === "casual", total = 0, hours = 0, rows = [];
      ["ord", "eve", "sat", "sun", "ph", "ot1", "ot2"].forEach(function (k) {
        var h = n(f, "h_" + k), m = n(f, "m_" + k);
        if (k === "ord" && casual) m = m * 1.25;
        if (!h) return;
        var pay = h * base * m; total += pay; hours += h;
        rows.push([f.querySelector("#h_" + k).getAttribute("aria-label").replace(" hours", ""), h + " hrs", fmt.format(base * m) + "/hr", fmt.format(pay)]);
      });
      var out = big(fmt.format(total), "before tax for " + hours + " hours (" + fmt.format(hours ? total / hours : 0) + " an hour on average)");
      out += table(rows, ["", "Hours", "Rate", "Pay"]);
      out += '<p class="small">About ' + fmt0.format(total * 52) + " a year if every week is like this. <a href=\"../index.html\">See it after tax →</a></p>";
      return out;
    },
    phpay: function (f) {
      var base = n(f, "base"), hrs = n(f, "hours"), pct = n(f, "pct"), casual = $(f, "emp") === "casual";
      if (!pct) return '<p class="small"><strong>Type the public holiday rate (%) from your award or agreement.</strong> We can only fill it in where the award table is clear.</p>';
      var rate = base * pct / 100, pay = rate * hrs, ord = base * (casual ? 1.25 : 1) * hrs;
      var out = big(fmt.format(pay), "before tax for " + hrs + " hours on the public holiday (" + fmt.format(rate) + " an hour)");
      out += table([["Same hours on a normal weekday", fmt.format(ord)], ["Extra for working the public holiday", fmt.format(pay - ord)]]);
      out += casual ? '<p class="small">Casuals aren\u2019t paid for a public holiday they don\u2019t work.</p>'
        : '<p class="small">If you take the day off instead and would normally work it, you\u2019re paid your base rate for your ordinary hours: ' + fmt.format(base * hrs) + ".</p>";
      return out;
    },
    casual: function (f) {
      var base = n(f, "base"), hrs = n(f, "hours"), ph = n(f, "phdays"), sick = n(f, "sick");
      var day = hrs / 5;
      var casualYear = base * 1.25 * hrs * (52 - 4) - base * 1.25 * day * (ph + sick);
      var permYear = base * hrs * 52;
      var diff = casualYear - permYear;
      var out = big((diff >= 0 ? "Casual earns " : "Permanent earns ") + fmt0.format(Math.abs(diff)) + " more",
        "a year, assuming the casual takes the same 4 weeks off unpaid and isn't paid for " + (ph + sick) + " public holidays and sick days.");
      out += table([["Casual (" + fmt.format(base * 1.25) + "/hr)", fmt0.format(casualYear)], ["Permanent (" + fmt.format(base) + "/hr)", fmt0.format(permYear)]], ["", "Pay a year"]);
      return out;
    },
    leave: function (f) {
      var hrs = n(f, "hours"), wks = n(f, "weeks"), rate = n(f, "rate"), shift = $(f, "shift") === "1", loading = parseFloat($(f, "loading")) || 0;
      var ordinary = hrs * wks;
      var alHours = ordinary * (shift ? 5 : 4) / 52, plHours = ordinary * 10 / 260;
      var alPay = alHours * rate, load = alPay * loading;
      var out = big(alHours.toFixed(1) + " hours of annual leave", "and " + plHours.toFixed(1) + " hours of personal leave for " + wks + " weeks at " + hrs + " hours a week.");
      out += table([["Annual leave pay", fmt.format(alPay)], ["Leave loading", fmt.format(load)], ["Total when you take it", fmt.format(alPay + load)]]);
      return out;
    },
    redundancy: function (f) {
      var yrs = n(f, "years"), wk = n(f, "weekly"), age = n(f, "age"), small = $(f, "small") === "1";
      var notice = yrs <= 0 ? 0 : lookup(W.notice_weeks, yrs);
      if (age > 45 && yrs >= 2) notice += W.notice_over45_extra;
      var red = small ? 0 : lookupBelow(W.redundancy_weeks, yrs);
      var out = big(fmt.format((notice + red) * wk), "minimum notice plus redundancy pay before tax");
      out += table([["Notice (or pay instead)", notice + " weeks", fmt.format(notice * wk)], ["Redundancy pay", red + " weeks", fmt.format(red * wk)]], ["", "Weeks", "Amount"]);
      if (small) out += '<p class="small">Small business employers don\'t have to pay NES redundancy pay.</p>';
      out += '<p class="small">Also paid on leaving: unused annual leave (with loading if your award says so). Unused sick leave is not paid out.</p>';
      return out;
    },
    packaging: function (f) {
      var sal = n(f, "salary"), cap = W.salary_packaging.caps[$(f, "emp")], amt = Math.min(n(f, "amount"), cap.taxable), fee = n(f, "fee"), help = $(f, "help") === "1";
      var before = P.calculate(R, sal, "resident", help);
      var after = P.calculate(R, sal - amt - fee, "resident", false);
      var helpAmt = help ? P.helpRepay(R, sal - amt - fee + amt * W.salary_packaging.gross_up) : 0;
      var netAfter = after.net - helpAmt + amt;
      var gain = netAfter - before.net;
      var out = big(fmt0.format(gain) + " more a year", "about " + fmt0.format(gain / 26) + " a fortnight, by packaging " + fmt0.format(amt) + (n(f, "amount") > cap.taxable ? " (capped at your employer's limit)" : ""));
      out += table([["Taxable income", fmt0.format(sal), fmt0.format(sal - amt - fee)], ["Tax, Medicare" + (help ? " and HELP" : ""), fmt0.format(before.total_tax), fmt0.format(after.total_tax + helpAmt)], ["Packaged benefits", "$0", fmt0.format(amt)], ["Spendable income", fmt0.format(before.net), fmt0.format(netAfter)]], ["", "Without", "With packaging"]);
      return out;
    },
    payslip: function (f) {
      var D = window.PAYSLIP || [], a = D[+$(f, "award")] || {}, casual = $(f, "emp") === "casual", wk = +$(f, "weeks") || 1;
      var base = n(f, "base"), total = 0, ote = 0, rows = [], missing = [];
      ["ord", "b0", "b1", "b2", "b3", "sat", "sun", "ph", "ot1", "ot2", "otsat", "otsat2", "otsun", "otph", "oth"].forEach(function (k) {
        var h = n(f, "h_" + k), m = n(f, "m_" + k);
        if (!h) return;
        var mi = f.querySelector("#m_" + k), add = parseFloat(mi.getAttribute("data-add")) || 0;
        var lab = f.querySelector("#h_" + k).getAttribute("aria-label").replace(" hours", "");
        if (!m) { missing.push(lab); return; }
        var rate = base * m / 100 + add, pay = h * rate; total += pay; if (!/^ot(1|2|sat2?|sun|ph)$/.test(k)) ote += pay;
        rows.push([lab, h + " hrs", fmt.format(rate) + "/hr", fmt.format(pay)]);
      });
      var gross = n(f, "gross"), taxPaid = $(f, "tax") === "" ? null : n(f, "tax"), supPaid = $(f, "super") === "" ? null : n(f, "super");
      var out = "";
      if (missing.length) out += '<p class="small"><strong>Add a rate % for: ' + missing.join(", ") + ".</strong> Find it in the penalty rates table on your award page.</p>";
      if (gross) {
        var diff = gross - total;
        out += diff >= -0.5 ? big(fmt.format(gross), "gross pay is at or above the award minimum of " + fmt.format(total) + " for these hours")
          : big(fmt.format(-diff) + " short", "the award minimum for these hours is " + fmt.format(total) + ", your payslip shows " + fmt.format(gross));
      } else out += big(fmt.format(total), "award minimum before tax for these hours. Enter your payslip's gross pay to compare.");
      out += table(rows, ["", "Hours", "Minimum rate", "Minimum pay"]);
      var useGross = gross || total, est = P.calculate(R, useGross * 52 / wk, $(f, "kind"), false).total_tax * wk / 52;
      var sup = ote * R.super_rate;
      var cmp = [["Gross pay", fmt.format(total), gross ? fmt.format(gross) : "–"],
        ["Tax withheld (estimate)", fmt.format(est), taxPaid === null ? "–" : fmt.format(taxPaid)],
        ["Super (" + Math.round(R.super_rate * 100) + "% of ordinary hours pay)", fmt.format(sup), supPaid === null ? "–" : fmt.format(supPaid)]];
      out += table(cmp, ["", "Expected", "Your payslip"]);
      var notes = [];
      if (taxPaid !== null && Math.abs(taxPaid - est) > Math.max(10, est * 0.1)) notes.push("Tax withheld differs from our estimate by " + fmt.format(Math.abs(taxPaid - est)) + ". Check your tax file number declaration (tax-free threshold, HELP debt, visa) and the ATO tax withheld calculator.");
      if (supPaid !== null && supPaid + 0.5 < sup) notes.push("Super looks " + fmt.format(sup - supPaid) + " lower than 12% of ordinary hours pay. Check your super fund account or ask your employer.");
      if (notes.length) out += '<ul class="small">' + notes.map(function (x) { return "<li>" + x + "</li>"; }).join("") + "</ul>";
      out += '<p class="small muted">Estimates only. HELP repayments, allowances and salary sacrifice are not included.' + ($(f, "app") ? " Base rate is the award's apprentice rate for the stage you picked." : "") + "</p>";
      return out;
    },
    super: function (f) {
      var C = R.super_caps, sal = n(f, "salary"), sac = Math.min(Math.max(0, n(f, "sacrifice")), sal), help = $(f, "help") === "1";
      var bal0 = n(f, "balance"), age = n(f, "age"), retire = n(f, "retire"), ret = n(f, "ret") / 100, wage = n(f, "wage") / 100, infl = n(f, "infl") / 100;
      var G = R.govt_super, ncc = Math.max(0, n(f, "personal")), temp = $(f, "tempvisa") === "1";
      var ded = Math.min(Math.max(0, n(f, "deduct")), sal - sac), carry = Math.max(0, n(f, "carry"));
      // Co-contribution: full amount up to the lower threshold, tapering to nil at the higher one.
      // The thresholds are indexed each year; the projection grows them with the pay-rise rate (idx).
      function coconMax(s, idx) {
        var lo = G.cocon_lower * (idx || 1), hi = G.cocon_higher * (idx || 1);
        return s <= lo ? G.cocon_max : Math.max(0, G.cocon_max * (hi - s) / (hi - lo));
      }
      function year(s, x, a, idx, d) {
        if (d === undefined) d = ded;
        var sg = s * R.super_rate, cc = sg + x + d, tax = cc * C.contributions_tax;
        var d293 = 0, base = s - x - d + cc;
        if (base > C.div293_threshold) d293 = Math.min(cc, base - C.div293_threshold) * C.div293_rate;
        // Salary sacrifice and deductible personal contributions are added back in both income tests
        // (reportable super contributions), so test on gross salary s.
        var listo = !temp && s <= G.listo_income && cc > 0 ? Math.min(G.listo_max, Math.max(G.listo_min, cc * G.listo_rate)) : 0;
        var cocon = 0;
        if (!temp && ncc > 0 && (a === undefined ? age : a) < G.cocon_age) {
          cocon = Math.min(ncc * G.cocon_rate, coconMax(s, idx));
          if (cocon > 0 && cocon < G.cocon_min) cocon = G.cocon_min;
        }
        return { sg: sg, cc: cc, tax: tax, d293: d293, listo: listo, cocon: cocon, net: cc - tax - d293 + listo + ncc + cocon };
      }
      function project(x, d) {
        var b = bal0, yrs = Math.max(0, Math.round(retire - age));
        for (var y = 0; y < yrs; y++) {
          var g = Math.pow(1 + wage, y);
          b = b * (1 + ret) + year(sal * g, x * g, age + y, g, (d === undefined ? ded : d) * g).net;
        }
        return { bal: b, yrs: yrs, today: b / Math.pow(1 + infl, yrs) };
      }
      var extra = sac + ded, now = year(sal, sac), p = project(sac), p0 = project(0, 0);
      var before = P.calculate(R, sal, "resident", false), after = P.calculate(R, sal - extra, "resident", false);
      var helpAmt = help ? P.helpRepay(R, sal) : 0;
      // Deductible contributions are paid from take-home pay and the tax comes back at lodgement,
      // so over the year they cost the same as salary sacrifice: net(salary - contributions).
      var cost = before.net - after.net;
      var out = big(fmt0.format(p.bal) + " at age " + retire, "about " + fmt0.format(p.today) + " in today's dollars, after " + p.yrs + " years at " + (ret * 100).toFixed(1) + "% a year");
      var rows = [["Employer super (" + Math.round(R.super_rate * 100) + "%)", fmt0.format(now.sg)], ["Salary sacrifice", fmt0.format(sac)]];
      if (ded) rows.push(["Personal contributions claimed as a deduction", fmt0.format(ded)]);
      rows.push(["Contributions tax (" + Math.round(C.contributions_tax * 100) + "%)", "−" + fmt0.format(now.tax)]);
      if (now.d293) rows.push(["Division 293 tax", "−" + fmt0.format(now.d293)]);
      if (now.listo) rows.push(["Low income super tax offset (LISTO)", "+" + fmt0.format(now.listo)]);
      if (ncc) rows.push(["Personal after-tax contributions", fmt0.format(ncc)]);
      if (now.cocon) rows.push(["Government co-contribution", "+" + fmt0.format(now.cocon)]);
      rows.push(["Into your super this year", fmt0.format(now.net)]);
      out += table(rows, ["This year", ""]);
      var gov = [], cm = coconMax(sal);
      if (temp) {
        if (sal <= G.listo_income || (ncc && sal < G.cocon_higher)) gov.push("Holding a temporary visa at any time in the year rules out the low income super tax offset and the government co-contribution (New Zealand citizens are not affected).");
      } else {
        if (now.listo) gov.push("Because your income is " + fmt0.format(G.listo_income) + " or less, the ATO should pay about " + fmt0.format(now.listo) + " back into your super as the low income super tax offset.");
        if (now.cocon) gov.push("Your " + fmt0.format(ncc) + " after-tax contribution should earn a government co-contribution of about " + fmt0.format(now.cocon) + (now.cocon + 0.5 < cm ? "" : " (the most you can get at this income)") + ", if you lodge a tax return and meet the other conditions.");
        else if (!ncc && cm > 0 && age < G.cocon_age) gov.push("At this income you could get a government co-contribution of up to " + fmt0.format(cm) + " by putting " + fmt0.format(Math.ceil(cm / G.cocon_rate)) + " into super after tax (and not claiming a deduction for it)." + (ded ? " Your deductible contribution doesn't count for it." : ""));
      }
      if (ded && age >= 75) gov.push("<strong>From age 75 you generally can't claim a deduction for personal contributions</strong> (only for contributions made by the 28th of the month after you turn 75).");
      else if (ded && age >= 67) gov.push("From age 67 you need to meet the work test or an exemption to claim a deduction for personal contributions.");
      if (ded) gov.push("Give your fund a notice of intent to claim a deduction for " + fmt0.format(ded) + " and get its acknowledgement before you lodge your tax return.");
      if (ncc > C.non_concessional) gov.push("<strong>" + fmt0.format(ncc) + " is over the " + fmt0.format(C.non_concessional) + " non-concessional cap.</strong>");
      if (gov.length) out += '<ul class="small">' + gov.map(function (x) { return "<li>" + x + "</li>"; }).join("") + "</ul>";
      var over = now.cc - C.concessional, room = C.concessional + carry - now.cc, msg;
      if (over <= 0) msg = "Concessional contributions of " + fmt0.format(now.cc) + " leave " + fmt0.format(-over) + " of the " + fmt0.format(C.concessional) + " cap unused this year" + (carry ? ", plus " + fmt0.format(carry) + " carried forward from earlier years" : "") + ".";
      else if (carry && room >= 0) msg = "Concessional contributions of " + fmt0.format(now.cc) + " are " + fmt0.format(over) + " over the " + fmt0.format(C.concessional) + " cap, but your " + fmt0.format(carry) + " of unused cap from earlier years covers it (oldest years are used first), leaving " + fmt0.format(room) + ". Check your total super balance was under " + fmt0.format(C.carry_forward_tsb) + " on 30 June last year.";
      else msg = "<strong>Concessional contributions of " + fmt0.format(now.cc) + " are " + fmt0.format(-room) + " over the " + (carry ? fmt0.format(C.concessional) + " cap plus your " + fmt0.format(carry) + " carried forward" : fmt0.format(C.concessional) + " cap") + ".</strong> The excess is taxed at your marginal rate less a 15% offset" + (carry ? "." : ", unless you can use unused cap amounts from earlier years (total super balance under " + fmt0.format(C.carry_forward_tsb) + ").");
      out += '<p class="small">' + msg + "</p>";
      if (extra > 0) {
        var label = sac && ded ? "Your contributions" : sac ? "Sacrifice " + fmt0.format(sac) : "Deduct " + fmt0.format(ded);
        out += table([["Take-home pay a year" + (ded ? " (after paying in " + fmt0.format(ded) + " and the tax refund)" : ""), fmt0.format(before.net - helpAmt), fmt0.format(before.net - helpAmt - cost)],
          ["Super at " + retire, fmt0.format(p0.bal), fmt0.format(p.bal)],
          ["In today's dollars", fmt0.format(p0.today), fmt0.format(p.today)]], ["", "No extra", label]);
        var what = sac && ded ? "Salary sacrificing " + fmt0.format(sac) + " and claiming " + fmt0.format(ded) + " of personal contributions" : sac ? "Salary sacrificing " + fmt0.format(sac) : "Paying in " + fmt0.format(ded) + " and claiming it as a deduction";
        var added = now.net - year(sal, 0, undefined, 1, 0).net;
        out += '<p class="small">' + what + " costs you " + fmt0.format(cost) + " in take-home pay (" + fmt0.format(cost / 26) + " a fortnight) and adds " + fmt0.format(added) + " to your super this year after contributions tax. Net tax saving: " + fmt0.format(added - cost) + " a year." + (ded ? " The tax saving on the deductible part (" + fmt0.format(P.calculate(R, sal - sac, "resident", false).total_tax - after.total_tax) + ") comes back as part of your tax refund, not in each pay." : "") + (help ? " Salary sacrifice and deductible contributions still count as income for HELP repayments." : "") + "</p>";
      }
      return out;
    },
    refund: function (f) {
      var yr = $(f, "year"), Y = yr === R.year ? R : Object.assign({}, R, R.prior_years[yr]);
      var kind = $(f, "kind"), help = $(f, "help") === "1";
      var gross = Math.max(0, n(f, "gross")), income = gross + Math.max(0, n(f, "other")), withheld = n(f, "withheld");
      var work = Math.max(0, n(f, "work")), otherDed = Math.max(0, n(f, "deductions")), psc = Math.max(0, n(f, "psc"));
      var rfb = Math.max(0, n(f, "rfb")), resc = Math.max(0, n(f, "resc")), rsc = resc + psc, inv = Math.max(0, n(f, "invloss"));
      var std = Math.min(Y.standard_deduction || 0, income), useStd = std > work, wd = Math.max(work, std);
      var taxable = Math.max(0, income - wd - otherDed - psc - inv);
      var c = P.calculate(Y, taxable, kind, false), repay = taxable + rfb + rsc + inv, loan = help ? Math.round(P.helpRepay(Y, repay) * 100) / 100 : 0;
      var cover = $(f, "cover"), fam = $(f, "status") === "family";
      var spouse = Math.max(0, n(f, "spouse")), kids = Math.max(0, Math.floor(n(f, "kids")));
      var levy = c.medicare, mf = null;
      if (kind === "resident" && fam) { mf = medFamily(Y, taxable, spouse, kids); levy = mf.levy; }
      var days = cover === "none" ? 365 : cover === "part" ? n(f, "days") : 0;
      var m = kind === "resident" ? mlsCalc(yr, fam, taxable, rfb, rsc, inv, spouse, kids, days) : null;
      var surcharge = m ? m.surcharge : 0;
      var prem = Math.max(0, n(f, "premium")), got = Math.max(0, n(f, "rebategot")), phi = null;
      if (m && prem > 0) {
        var MY = R.mls.years[yr], age = $(f, "age"), r1 = MY.rebate_jul_mar[age][m.tier], r2 = (MY.rebate_apr_jun || MY.rebate_jul_mar)[age][m.tier];
        var pct = 0.75 * r1 + 0.25 * r2, ent = Math.round(prem * pct) / 100;
        phi = { pct: pct, entitled: ent, adjust: Math.round((ent - got) * 100) / 100 };
      }
      var adj = phi ? phi.adjust : 0;
      var owed = c.income_tax + levy + loan + surcharge - adj, diff = withheld - owed;
      var out = big(diff >= 0 ? fmt0.format(diff) + " refund" : fmt0.format(-diff) + " to pay",
        diff >= 0 ? "estimated money back for " + yr : "estimated tax bill for " + yr + " (more tax owed than was withheld)");
      var rows = [["Income", fmt0.format(income)], [useStd ? "Standard deduction for work expenses" : "Work-related deductions", "−" + fmt0.format(wd)]];
      if (otherDed) rows.push(["Other deductions", "−" + fmt0.format(otherDed)]);
      if (psc) rows.push(["Personal super contributions", "−" + fmt0.format(psc)]);
      if (inv) rows.push(["Net rental or investment loss", "−" + fmt0.format(inv)]);
      rows.push(["Taxable income", fmt0.format(taxable)], ["Income tax (after offsets)", fmt0.format(c.income_tax)]);
      if (kind === "resident") rows.push(["Medicare levy" + (mf && mf.reduced ? " (family reduction)" : ""), fmt0.format(levy)]);
      if (surcharge) rows.push(["Medicare levy surcharge (Tier " + m.tier + ", " + (m.rate * 100) + "%" + (m.days < 365 ? ", " + m.days + " days" : "") + ")", fmt0.format(surcharge)]);
      if (help) rows.push(["Study loan (HELP) repayment" + (repay !== taxable ? " on " + fmt0.format(repay) + " repayment income" : ""), fmt0.format(loan)]);
      if (phi && adj) rows.push([adj > 0 ? "Extra private health rebate owed to you" : "Private health rebate to pay back", (adj > 0 ? "−" : "") + fmt0.format(Math.abs(adj))]);
      rows.push(["Total tax for the year", fmt0.format(owed)], ["Tax withheld by employers", fmt0.format(withheld)]);
      out += table(rows, [yr + " estimate", ""]);
      var notes = [];
      if (useStd) notes.push("Your itemised work expenses (" + fmt0.format(work) + ") are less than the " + fmt0.format(Y.standard_deduction) + " standard deduction, so we used the standard deduction. It first applies in 2026-27 returns.");
      if (yr !== R.year && work > 300) notes.push("For " + yr + " you need written evidence (receipts) when your work expenses total more than $300.");
      if (psc) {
        var cap = Y.concessional_cap || Y.super_caps.concessional, mcb = Y.max_contribution_base || Y.super_caps.max_contribution_base;
        var cc = Math.min(gross, mcb) * Y.super_rate + rsc;
        notes.push("You can only claim the " + fmt0.format(psc) + " personal super deduction after your fund acknowledges your notice of intent. Your fund takes 15% contributions tax, so the tax saving is your marginal rate less 15%.");
        if (cc > cap) notes.push("<strong>Your concessional contributions look like about " + fmt0.format(cc) + " (12% employer super on your salary" + (gross > mcb ? " up to the " + fmt0.format(mcb) + " maximum contribution base" : "") + " plus salary sacrifice and this deduction), over the " + fmt0.format(cap) + " cap for " + yr + ".</strong> The excess is added to your taxable income and taxed at your marginal rate less a 15% offset, unless you can carry forward unused cap amounts.");
      }
      if (mf && mf.thr && kind === "resident") {
        if (mf.reduced) notes.push("Family Medicare levy reduction: your family taxable income (" + fmt0.format(mf.fam) + ") is close to the " + fmt0.format(mf.thr) + " family threshold" + (kids ? " (including " + kids + (kids === 1 ? " child" : " children") + ")" : "") + ", so your levy is " + (levy ? "reduced" : "nil") + ". You need a spouse on 30 June or sole care of dependent children." + (spouse && medSingle(Y, spouse) > 0 ? " The reduction is shared with your spouse by taxable income." : ""));
      }
      if (inv) notes.push("A net rental or investment loss lowers your taxable income, but it is added back for HELP repayments and the Medicare levy surcharge" + (prem ? " and the private health rebate tier" : "") + ".");
      if (help && repay !== taxable) notes.push("HELP repayments are worked out on repayment income: taxable income plus reportable fringe benefits, reportable super contributions and net investment losses, so salary sacrifice, personal super deductions and investment losses don't lower them.");
      if (help && loan) notes.push("HELP repayments go to your study loan, not to the ATO as tax, but they come out of your refund.");
      if (phi) notes.push("Private health insurance rebate: at your income (Tier " + m.tier + (m.tier === 3 ? ", no rebate" : "") + ") you are entitled to about " + phi.pct.toFixed(3) + "% of your premiums, or " + fmt0.format(phi.entitled) + ". " + (adj > 0 ? "You took " + fmt0.format(got) + " as a premium reduction, so the ATO pays the " + fmt0.format(adj) + " difference in your refund." : adj < 0 ? "You took " + fmt0.format(got) + " as a premium reduction, which is more than your income allows, so " + fmt0.format(-adj) + " is added to your tax bill. Pick a lower rebate tier with your insurer to avoid this next year." : "That matches what you took as a premium reduction.") + " Your private health statement splits premiums by period; we assume three quarters were paid July to March." + (R.mls.years[yr].rebate_apr_jun ? "" : " April to June " + yr.slice(-2) + " rebate rates are not out yet, so we use the current rates."));
      if (m && !surcharge && cover !== "all" && cover && !m.exemptLow && m.tier === 0) notes.push("Your income for MLS purposes (" + fmt0.format(m.test) + ") is under the " + fmt0.format(m.bounds[0]) + " threshold, so no Medicare levy surcharge applies.");
      if (m && m.exemptLow && cover !== "all") notes.push("Your own income is at or under the Medicare levy low-income threshold, so you don't pay the surcharge.");
      if (surcharge) notes.push("Private hospital cover would remove the surcharge. Compare the cost with the <a href=\"medicare-levy-surcharge.html\">MLS and rebate calculator</a>.");
      if (kind !== "resident") notes.push(kind === "whm" ? "Working holiday makers pay 15% from the first dollar up to $45,000, with no tax-free threshold and no Medicare levy." : "Foreign residents pay no Medicare levy and have no tax-free threshold.");
      if (taxable > 0 && kind === "resident" && c.medicare && taxable < Y.medicare.high) notes.push("Your Medicare levy is reduced because your income is under " + fmt0.format(Y.medicare.high) + ".");
      if (notes.length) out += '<ul class="small">' + notes.map(function (x) { return "<li>" + x + "</li>"; }).join("") + "</ul>";
      return out;
    },
    mls: function (f) {
      var M = R.mls, yr = $(f, "year"), Y = M.years[yr], fam = $(f, "status") === "family";
      var kids = Math.max(0, Math.floor(n(f, "kids"))), taxable = Math.max(0, n(f, "taxable")), rfb = Math.max(0, n(f, "rfb"));
      var c = mlsCalc(yr, fam, taxable, rfb, Math.max(0, n(f, "rsc")), Math.max(0, n(f, "invloss")), Math.max(0, n(f, "spouse")), kids, n(f, "days"));
      var own = c.own, test = c.test, add = c.add, bounds = c.bounds, tier = c.tier, low = c.low, exemptLow = c.exemptLow, rate = c.rate, days = c.days;
      var fullYear = c.fullYear, mls = c.surcharge;
      var age = $(f, "age"), r1 = Y.rebate_jul_mar[age][tier], r2 = (Y.rebate_apr_jun || Y.rebate_jul_mar)[age][tier], pct = 0.75 * r1 + 0.25 * r2;
      var prem = Math.max(0, n(f, "premium")), rebate = Math.round(prem * pct) / 100, net = prem - rebate;
      var tierName = tier ? "Tier " + tier : "Base tier";
      var out = big(fmt.format(mls), mls ? "estimated Medicare levy surcharge for " + yr + " (" + (rate * 100) + "% of " + fmt0.format(taxable + rfb) + (days < 365 ? ", " + days + " days" : "") + ")" : "no Medicare levy surcharge for " + yr);
      var rows = [["Income for MLS purposes" + (fam ? " (family total)" : ""), fmt0.format(test)],
        [(fam ? "Family" : "Single") + " threshold" + (add ? " (with " + kids + " children)" : ""), fmt0.format(bounds[0])],
        ["Your tier", tierName + " (" + (M.rates[tier] * 100) + "% surcharge, " + pct.toFixed(3).replace(/\.?0+$/, "") + "% rebate)"],
        ["Surcharge for a full year without cover", fmt.format(fullYear)]];
      if (prem) rows.push(["Hospital cover premium", fmt.format(prem)], ["Private health insurance rebate", "−" + fmt.format(rebate)], ["Cover cost after rebate", fmt.format(net)]);
      out += table(rows, [yr + " estimate", ""]);
      var notes = [];
      if (exemptLow) notes.push("Your own income (" + fmt0.format(own) + ") is at or under the Medicare levy low-income threshold (" + fmt0.format(low) + "), so you don't pay the surcharge even though your family is in " + tierName + ".");
      if (prem && fullYear) notes.push(net < fullYear ? "Hospital cover at this price costs " + fmt0.format(fullYear - net) + " less a year than the surcharge, and you get the cover." : "Hospital cover at this price costs " + fmt0.format(net - fullYear) + " more a year than the surcharge. Weigh that against what the cover gives you.");
      if (!fullYear && !exemptLow) notes.push("You are under the " + fmt0.format(bounds[0]) + " threshold, so there is no surcharge whether or not you have hospital cover.");
      if (tier === 3) notes.push("In Tier 3 there is no private health insurance rebate.");
      if (yr === R.year && !Y.rebate_apr_jun) notes.push("Rebate rates from 1 April 2027 are not out yet (due March 2027), so we use the current rates for April to June.");
      if (own !== taxable + rfb) notes.push("Reportable super and investment losses count toward your tier, but the surcharge % is charged only on taxable income plus fringe benefits.");
      if (notes.length) out += '<ul class="small">' + notes.map(function (x) { return "<li>" + x + "</li>"; }).join("") + "</ul>";
      return out;
    },
    novated: function (f) {
      var N = R.novated, PR = N.ev_proposal, salary = Math.max(0, n(f, "salary")), price = Math.max(0, n(f, "price"));
      var ev = $(f, "car") === "ev", after = $(f, "start") === "after", years = Math.min(5, Math.max(1, Math.round(n(f, "years")) || 3));
      var rate = Math.max(0, n(f, "rate")) / 100, rgst = Math.max(0, n(f, "running")), rego = Math.max(0, n(f, "rego")), fees = Math.max(0, n(f, "fees"));
      var kind = $(f, "kind") || "resident", help = $(f, "help") === "yes", m = years * 12;
      function pmt(pv, fv, r, k) { r = r / 12; return r <= 0 ? (pv - fv) / k : (pv - fv / Math.pow(1 + r, k)) * r / (1 - Math.pow(1 + r, -k)); }
      var gstCredit = Math.min(price, N.car_limit) / 11, financed = price - gstCredit, residual = financed * N.residual_pct[String(years)] / 100;
      var monthly = pmt(financed, residual, rate, m), lease = monthly * 12, running = rgst / 1.1 + rego + fees / 1.1, cost = lease + running;
      var eligible = ev && price <= N.lct_fuel_efficient, srate = !eligible ? N.statutory : (!after ? 0 : (price <= PR.full_cap ? 0 : PR.rate_over));
      var tv = price * srate, post = Math.min(tv, cost * 1.1), pre = cost - post / 1.1, rfb = 0;
      if (eligible && srate === 0) { var nv = price * N.statutory; rfb = nv > N.rfb_threshold ? Math.round(nv * N.gross_up_2 * 100) / 100 : 0; }
      var b = P.calculate(R, salary, kind, help), nt = Math.max(0, salary - pre), c = P.calculate(R, nt, kind, false);
      var hl = help ? P.helpRepay(R, nt + rfb) : 0, net = c.net - hl - post, leaseCost = b.net - net, saved = b.total_tax - (c.total_tax + hl);
      var loanCost = pmt(price, residual * 1.1, rate, m) * 12 + rgst + rego, saving = loanCost - leaseCost;
      var out = big(fmt.format(saving), saving >= 0 ? "a year better off than buying the same car with a loan from after-tax pay (" + fmt0.format(saving * years) + " over " + years + " years)" : "a year worse off than a loan from after-tax pay");
      var rows = [["Monthly lease finance payment (ex-GST)", fmt.format(monthly)],
        ["Yearly lease + running costs (ex-GST)", fmt.format(cost)],
        ["Taken from pre-tax pay", fmt.format(pre)]];
      if (post) rows.push(["Taken from after-tax pay (employee contribution, cancels FBT)", fmt.format(post)]);
      rows.push(["Tax" + (help ? ", Medicare and HELP" : " and Medicare") + " saved a year", fmt.format(saved)],
        ["Take-home pay a year: before → with lease", fmt0.format(b.net) + " → " + fmt0.format(net)],
        ["Real yearly cost of the car to you", fmt.format(leaseCost)],
        ["Same car with a loan + running costs from after-tax pay", fmt.format(loanCost)],
        ["Residual (balloon) at the end, incl. GST", fmt.format(residual * 1.1)]);
      if (rfb) rows.push(["Reportable fringe benefit on your income statement", fmt.format(rfb)]);
      out += table(rows, ["Yearly estimate", ""]);
      var notes = [];
      if (ev && !eligible) notes.push("At " + fmt0.format(price) + " the car is over the " + fmt0.format(N.lct_fuel_efficient) + " luxury car tax threshold for fuel-efficient vehicles, so the electric car exemption can't apply. We used the normal 20% FBT rate.");
      if (eligible && !after) notes.push("This electric car is exempt from FBT, so the whole cost comes out of pre-tax pay. The exempt benefit still shows on your income statement as a reportable fringe benefit: it counts for HELP repayments, the Medicare levy surcharge, and some government payments and tests, but you pay no income tax on it.");
      if (eligible && after) notes.push("For leases from " + PR.from + " we use the announced rules (" + PR.status + "): no FBT for electric cars costing " + fmt0.format(PR.full_cap) + " or less, a 15% FBT rate above that. Existing leases won't be affected. Check the law before you sign.");
      if (srate > 0) notes.push("Without your after-tax contribution your employer would owe about " + fmt0.format(tv * N.gross_up_1 * N.fbt_rate) + " in FBT a year. Paying " + fmt0.format(post) + " from after-tax pay (the employee contribution method) brings the FBT to $0; most providers set it up this way.");
      if (fees) notes.push("The loan comparison has no provider fees, so fees count against the lease.");
      notes.push("At the end you can pay the " + fmt0.format(residual * 1.1) + " residual from your own money, refinance it, or trade the car in. The saving above doesn't include it because the loan has the same balloon.");
      if (kind !== "resident") notes.push("On a temporary visa, ask your employer and the provider if you can get a novated lease, and what happens to it if your job or visa ends before the lease does.");
      out += '<ul class="small">' + notes.map(function (x) { return "<li>" + x + "</li>"; }).join("") + "</ul>";
      return out;
    },
    finalpay: function (f) {
      var F = R.final_pay, reason = $(f, "reason") || "resign", age = n(f, "age"), years = Math.max(0, n(f, "years"));
      var weekly = Math.max(0, n(f, "weekly")), hours = Math.max(1, n(f, "hours")), hourly = weekly / hours;
      var inLieu = $(f, "inlieu") === "yes", small = $(f, "small") === "1", loading = $(f, "loading") === "yes";
      var other = Math.max(0, n(f, "other")), offered = Math.max(0, n(f, "offered"));
      var nw = years > 0 ? lookup(W.notice_weeks, years) : 0;
      if (age > 45 && years >= 2) nw += W.notice_over45_extra;
      var notice = inLieu ? nw * weekly : 0;
      var redWeeks = reason !== "redundancy" || small ? 0 : lookupBelow(W.redundancy_weeks, years);
      var red = reason === "redundancy" && offered > 0 ? offered : redWeeks * weekly;
      var al = Math.max(0, n(f, "alhours")) * hourly, load = loading ? al * W.leave_loading : 0, lsl = Math.max(0, n(f, "lslhours")) * hourly;
      var leave = al + load + lsl, genuine = reason === "redundancy" && age < F.pension_age;
      var rate = age >= F.preservation_age ? F.etp_rate_over : F.etp_rate_under;
      var limit = 0, taxFree = 0, etp1 = 0, etp2 = 0, leaveTax;
      if (genuine) {
        limit = F.gr_base + F.gr_per_year * Math.floor(years);
        taxFree = Math.min(red + notice, limit); etp1 = red + notice - taxFree; leaveTax = leave * F.leave_gr_rate;
      } else {
        etp2 = notice + red;
        var b = P.calculate(R, other, "resident", false), t = P.calculate(R, other + leave, "resident", false);
        leaveTax = (t.income_tax + t.medicare) - (b.income_tax + b.medicare);
      }
      var in1 = Math.min(etp1, F.etp_cap), cap2 = Math.max(0, Math.min(F.etp_cap - etp1, F.woi_cap - other - leave - etp1)), in2 = Math.min(etp2, cap2);
      var over = etp1 - in1 + etp2 - in2, etpTax = (in1 + in2) * rate + over * F.etp_rate_top;
      var gross = red + notice + leave, tax = leaveTax + etpTax, r2 = function (v) { return Math.round(v * 100) / 100; };
      var pct = function (v) { return Math.round(v * 100) + "%"; };
      var out = big(fmt.format(r2(gross - tax)), "estimated final payout after tax, from " + fmt.format(r2(gross)) + " before tax (plus your last normal pay)");
      var rows = [];
      if (reason === "redundancy") rows.push(["Redundancy pay" + (offered > 0 ? " (amount offered)" : " (" + redWeeks + " weeks, NES minimum)"), fmt.format(r2(red))]);
      if (notice) rows.push(["Pay instead of notice (" + nw + " weeks)", fmt.format(r2(notice))]);
      if (al) rows.push(["Unused annual leave", fmt.format(r2(al))]);
      if (load) rows.push(["Leave loading (" + +(W.leave_loading * 100).toFixed(1) + "%)", fmt.format(r2(load))]);
      if (lsl) rows.push(["Unused long service leave", fmt.format(r2(lsl))]);
      rows.push(["Total before tax", fmt.format(r2(gross))]);
      if (genuine) rows.push(["Tax-free genuine redundancy amount (limit " + fmt0.format(limit) + ")", fmt.format(r2(taxFree))]);
      if (etp1 + etp2) rows.push(["Taxed as an employment termination payment (ETP)", fmt.format(r2(etp1 + etp2))]);
      if (leave) rows.push(["Tax on unused leave" + (genuine ? " (" + pct(F.leave_gr_rate) + ")" : " (at your marginal rate)"), "−" + fmt.format(r2(leaveTax))]);
      if (etp1 + etp2) rows.push(["Tax on the ETP (" + pct(rate) + (over ? ", " + pct(F.etp_rate_top) + " above the cap" : "") + ")", "−" + fmt.format(r2(etpTax))]);
      rows.push(["Final payout after tax", fmt.format(r2(gross - tax))]);
      if (notice) rows.push(["Super on top (" + pct(R.super_rate) + " of notice pay)", fmt.format(r2(notice * R.super_rate))]);
      out += table(rows, ["Your final pay", ""]);
      var notes = [];
      if (reason === "redundancy" && !genuine) notes.push("At " + F.pension_age + " or older (age pension age) a redundancy payment isn't a genuine redundancy payment for tax, so there is no tax-free part: it is taxed as an ETP and unused leave at your marginal rate.");
      if (reason === "redundancy" && small && !offered) notes.push("Small businesses (under 15 employees) don't have to pay NES redundancy pay. If yours offers some anyway, type it in.");
      if (genuine && red + notice > limit) notes.push("Your redundancy and notice pay are over the tax-free limit of " + fmt0.format(F.gr_base) + " + " + fmt0.format(F.gr_per_year) + " for each of your " + Math.floor(years) + " completed years.");
      if (!genuine && etp2 > cap2) notes.push("Part of your ETP is over the whole-of-income cap (" + fmt0.format(F.woi_cap) + " less your other taxable income), so that part is taxed at " + pct(F.etp_rate_top) + ".");
      if (reason === "resign" && !inLieu) notes.push("When you resign you give the notice. If your employer lets you go early, they generally have to pay out the rest of your notice period: choose “Yes” above.");
      if (!genuine && leave && leave < 300) notes.push("Unused leave under $300 is withheld at a flat 32%; the real tax is worked out when you lodge your return.");
      if (age < F.preservation_age && (etp1 + etp2)) notes.push("Under " + F.preservation_age + " the ETP rate is " + pct(F.etp_rate_under) + " up to the cap; from " + F.preservation_age + " it is " + pct(F.etp_rate_over) + ". These are maximum rates and include the Medicare levy.");
      if (notes.length) out += '<ul class="small">' + notes.map(function (x) { return "<li>" + x + "</li>"; }).join("") + "</ul>";
      return out;
    },
    abn: function (f) {
      var A = R.abn, kind = $(f, "kind") || "resident", help = $(f, "help") === "yes", ride = $(f, "ride") === "yes";
      var inv = Math.max(0, n(f, "invoiced")), exp = Math.max(0, n(f, "expenses")), wages = Math.max(0, n(f, "wages"));
      var withheld = Math.max(0, n(f, "withheld")), sup = Math.max(0, n(f, "super")), emp = Math.max(0, n(f, "emprate")), ph = Math.max(0, n(f, "phdays"));
      var netBiz = Math.max(0, inv - exp), taxable = Math.max(0, wages + netBiz - sup);
      var c = P.calculate(R, taxable, kind, false), basic = P.bracketTax(taxable, R[kind]);
      var share = taxable <= 0 || netBiz >= taxable ? 1 : netBiz / taxable;
      var sbito = Math.min(A.sbito_max, A.sbito_rate * basic * share, c.income_tax);
      var hl = help ? P.helpRepay(R, taxable + sup) : 0, total = c.income_tax - sbito + c.medicare + hl;
      var w = P.calculate(R, wages, kind, false), wTotal = w.total_tax + (help ? P.helpRepay(R, wages) : 0);
      var aside = Math.max(0, total - wTotal), owing = total - withheld, take = wages + netBiz - total - sup;
      var r2 = function (v) { return Math.round(v * 100) / 100; };
      var out = big(fmt.format(r2(aside)), "to set aside from your ABN income for tax this year" + (netBiz ? " (" + Math.round(aside / netBiz * 100) + "% of your profit, about " + fmt0.format(aside / 52) + " a week)" : ""));
      var rows = [["ABN income (ex-GST) less business expenses", fmt.format(netBiz)]];
      if (wages) rows.push(["Plus wages from a job", fmt.format(wages)]);
      if (sup) rows.push(["Less personal super contributions you claim", "\u2212" + fmt.format(sup)]);
      rows.push(["Taxable income", fmt.format(taxable)],
        ["Income tax before the small business offset", fmt.format(c.income_tax)],
        ["Small business income tax offset", "\u2212" + fmt.format(r2(sbito))]);
      if (c.medicare) rows.push(["Medicare levy", fmt.format(c.medicare)]);
      if (hl) rows.push(["HELP / student loan repayment", fmt.format(r2(hl))]);
      rows.push(["Total tax for the year", fmt.format(r2(total))]);
      if (wages) rows.push(["Less tax already withheld from your wages", "\u2212" + fmt.format(withheld)],
        [owing >= 0 ? "Left to pay when you lodge" : "Refund when you lodge", fmt.format(r2(Math.abs(owing)))]);
      rows.push(["Take-home after tax" + (sup ? " and super contributions" : ""), fmt.format(r2(take))]);
      out += table(rows, ["Yearly estimate", ""]);
      var notes = [];
      if (ride) notes.push("Rideshare and taxi drivers must register for GST from the first dollar, whatever their turnover, and add 10% GST to fares (the platform usually does this). Register within " + A.gst_register_days + " days of starting.");
      else if (inv >= A.gst_threshold) notes.push("Your ABN turnover is " + fmt0.format(A.gst_threshold) + " or more, so you must register for GST within " + A.gst_register_days + " days and add 10% GST to your invoices. The figures above are without GST.");
      else notes.push("Under " + fmt0.format(A.gst_threshold) + " a year you don't have to register for GST (rideshare and taxi drivers must). If you choose to, add 10% to your invoices and pay it to the ATO.");
      if (netBiz >= A.payg_income && total >= A.payg_tax) notes.push("After you lodge a return with " + fmt0.format(A.payg_income) + " or more of business income and " + fmt0.format(A.payg_tax) + " or more of tax payable, the ATO usually puts you on quarterly PAYG instalments, so you pay this year's tax as you go. You can also start them yourself.");
      if (sbito >= A.sbito_max) notes.push("The small business income tax offset is capped at " + fmt0.format(A.sbito_max) + " a year.");
      if (kind !== "resident") notes.push("Check you can work on an ABN under your visa conditions. " + (kind === "whm" ? "Working holiday makers pay 15% from the first dollar on all their income, ABN income included." : "Foreign residents pay 30% from the first dollar, have no tax-free threshold and don't pay the Medicare levy."));
      if (inv - exp < 0) notes.push("Your expenses are more than your ABN income. A business loss may not reduce your other income this year: the non-commercial loss rules can defer it. We show it as $0.");
      out += '<ul class="small">' + notes.map(function (x) { return "<li>" + x + "</li>"; }).join("") + "</ul>";
      if (emp) {
        var weeks = 52 - A.annual_leave_weeks - (A.personal_leave_days + ph) / 5, need = emp * 52 * (1 + R.super_rate) / weeks;
        out += "<h3>ABN rate vs an employee job</h3>" + table([["Employee base rate", fmt.format(emp) + "/hr"],
          ["Weeks you can bill (after " + A.annual_leave_weeks + " weeks leave, " + A.personal_leave_days + " sick days, " + ph + " public holidays)", weeks.toFixed(1)],
          ["ABN rate needed to match pay, paid leave and " + Math.round(R.super_rate * 100) + "% super", fmt.format(r2(need)) + "/hr"]]);
      }
      return out;
    },
    gst: function (f) {
      // Whole cents, so half-cent GST rounds up exactly (mirrors tax.gst)
      var c = Math.round(Math.max(0, n(f, "amount")) * 100 + 1e-7), inc = $(f, "mode") === "inc";
      var g = Math.round(inc ? c / 11 : c / 10), ex = inc ? c - g : c, d = function (v) { return fmt.format(v / 100); };
      return big(inc ? d(g) : d(ex + g), inc ? "is the GST inside " + d(c) : "with GST added") +
        table([["Price without GST", d(ex)], ["GST (10%)", d(g)], ["Price with GST", d(ex + g)]]);
    },
    bas: function (f) {
      var v = function (id) { return Math.round(Math.max(0, n(f, id)) * 100 + 1e-7); }, d = function (x) { return fmt.format(x / 100); };
      var sales = v("sales"), free = v("free"), buy = v("purchases"), inst = v("instalment"), wh = v("withheld");
      var a = Math.round(sales / 11), b = Math.round(buy / 11), net = a - b, total = net + inst + wh;
      var out = big(d(Math.abs(total)), total < 0 ? "estimated refund for the quarter" : "estimated to pay for the quarter");
      var rows = [["G1 Total sales (including GST)", d(sales + free)], ["1A GST on sales", d(a)], ["1B GST on purchases (credits)", "\u2212" + d(b)],
        [net < 0 ? "GST refund" : "GST to pay", d(Math.abs(net))]];
      if (inst) rows.push(["PAYG instalment", d(inst)]);
      if (wh) rows.push(["Tax withheld from employees", d(wh)]);
      if (inst || wh) rows.push([total < 0 ? "Total refund" : "Total to pay", d(Math.abs(total))]);
      out += table(rows, ["BAS label", ""]);
      if (total > 0) out += '<p class="small">Putting aside about ' + d(Math.round(total / 13)) + " a week over the 13-week quarter would cover it.</p>";
      return out;
    },
    payrise: function (f) {
      var per = $(f, "per"), hrs = Math.max(0, n(f, "hours")), pay = Math.max(0, n(f, "pay")), rise = n(f, "rise");
      var mult = { year: 1, month: 12, fortnight: 26, week: 52, hour: 52 * hrs }[per] || 1;
      var kind = $(f, "kind") || "resident", help = $(f, "help") === "1", cpi = n(f, "cpi");
      var oldY = pay * mult, newY = $(f, "how") === "new" ? Math.max(0, rise) * mult : oldY * (1 + rise / 100);
      var pct = oldY ? (newY / oldY - 1) * 100 : 0;
      var a = P.calculate(R, oldY, kind, help), b = P.calculate(R, newY, kind, help);
      var dNet = b.net - a.net, dGross = newY - oldY, keep = dGross ? dNet / dGross * 100 : 0;
      var sign = function (v, f0) { return (v < 0 ? "−" : "+") + (f0 || fmt).format(Math.abs(v)); };
      var out = big(sign(dNet / 52) + " a week", "extra take-home after tax (" + sign(dNet, fmt0) + " a year), a " + pct.toFixed(2) + "% rise");
      out += table([
        ["Pay before tax (year)", fmt0.format(oldY), fmt0.format(newY), sign(dGross, fmt0)],
        ["Tax" + (kind === "resident" ? " and Medicare levy" : "") + (help ? " and HELP" : ""), fmt0.format(a.total_tax), fmt0.format(b.total_tax), sign(b.total_tax - a.total_tax, fmt0)],
        ["Take-home a year", fmt0.format(a.net), fmt0.format(b.net), sign(dNet, fmt0)],
        ["Take-home a fortnight", fmt.format(a.net / 26), fmt.format(b.net / 26), sign(dNet / 26)],
        ["Take-home a week", fmt.format(a.net / 52), fmt.format(b.net / 52), sign(dNet / 52)],
        ["Super your employer adds (year)", fmt0.format(a.super), fmt0.format(b.super), sign(b.super - a.super, fmt0)]], ["", "Now", "After the rise", "Change"]);
      var notes = [];
      if (dGross > 0) {
        var to = ["tax"].concat(kind === "resident" ? ["Medicare levy"] : [], help ? ["HELP"] : []);
        notes.push("You keep " + keep.toFixed(0) + "% of the rise: " + (100 - keep).toFixed(0) + " cents in each extra dollar goes to " + (to.length > 1 ? to.slice(0, -1).join(", ") + " and " + to[to.length - 1] : to[0]) + ".");
      }
      if (cpi) {
        var real = ((1 + pct / 100) / (1 + cpi / 100) - 1) * 100;
        notes.push(real >= 0 ? "After " + cpi + "% inflation, your pay rises about " + real.toFixed(1) + "% in real terms: it buys more than before."
          : "After " + cpi + "% inflation, your pay falls about " + Math.abs(real).toFixed(1) + "% in real terms: it buys less than before. A rise of at least " + cpi + "% would keep up.");
      }
      var aw = (W.minimum_wage || {}).increase_pct;
      if (aw && dGross > 0 && pct < aw) notes.push("Award minimum rates rose " + aw + "% from " + W.minimum_wage.from + ". If you're on the award minimum, your rise should be at least that.");
      if (R.mls && kind === "resident") {
        var t = R.mls.years[R.year].single[0];
        if (oldY <= t && newY > t) notes.push("Your new pay is over " + fmt0.format(t) + ": without private hospital cover you may pay the Medicare levy surcharge (single).");
      }
      if (notes.length) out += '<ul class="small">' + notes.map(function (x) { return "<li>" + x + "</li>"; }).join("") + "</ul>";
      return out;
    },
    student: function (f) {
      var lim = (window.STUDENT_LIMIT || 48), rate = Math.max(0, n(f, "rate")), w1 = Math.max(0, n(f, "w1")), w2 = Math.max(0, n(f, "w2"));
      var research = $(f, "course") === "research", kind = $(f, "kind") || "resident";
      var sw = Math.min(52, Math.max(0, n(f, "studyweeks"))), bh = Math.max(0, n(f, "breakhrs")), bw = 52 - sw;
      var fn = w1 + w2, over = !research && fn > lim;
      var termWeekly = fn / 2, termPay = termWeekly * rate * sw, breakPay = bh * rate * bw, gross = termPay + breakPay;
      var c = P.calculate(R, gross, kind, false);
      var out = research ? big(fn + " hrs", "this fortnight: no hours limit for a master's by research or doctorate once your course has started")
        : big(fn + " of " + lim + " hrs", over ? "this fortnight is " + (fn - lim) + " hours over the student visa limit" : "this fortnight is within the limit (" + (lim - fn) + " hours spare)");
      if (over) out = out.replace('class="headline"', 'class="headline warn"');
      out += table([["Fortnight pay (before tax)", fmt.format(fn * rate)],
        ["Term weeks: " + sw + " × " + termWeekly.toFixed(1) + " hrs", fmt0.format(termPay)],
        ["Break weeks: " + bw + " × " + bh + " hrs", fmt0.format(breakPay)],
        ["Pay for the year (before tax)", fmt0.format(gross)],
        ["Tax" + (kind === "resident" ? " and Medicare levy" : ""), "−" + fmt0.format(c.total_tax)],
        ["Take-home for the year", fmt0.format(c.net)],
        ["Average take-home a week", fmt.format(c.net / 52)],
        ["Super your employer adds", fmt0.format(c.super)]], ["Your year", ""]);
      var notes = [];
      if (over) notes.push("To stay within " + lim + " hours, keep the two weeks to " + lim + " hours combined, for example " + lim / 2 + " + " + lim / 2 + ".");
      if (!research && !over) notes.push("At the limit you could earn about " + fmt.format(lim * rate) + " a fortnight before tax at this rate.");
      if (rate && window.NMW_CASUAL && rate < window.NMW_CASUAL) notes.push("This is below the adult casual minimum wage (" + fmt.format(window.NMW_CASUAL) + " an hour). Juniors, apprentices and permanent staff can have lower rates; check your award.");
      if (kind === "resident" && gross <= R.resident[0][0]) notes.push("Under the tax-free threshold: if tax was taken out, you should get it back when you lodge a tax return.");
      if (notes.length) out += '<ul class="small">' + notes.map(function (x) { return "<li>" + x + "</li>"; }).join("") + "</ul>";
      return out;
    },
    whm: function (f) {
      var W = window.WHM || {}, uk = $(f, "passport") === "uk", third = $(f, "next") === "third";
      var rate = Math.max(0, n(f, "rate")), hrs = Math.max(0, n(f, "hours")), done = Math.max(0, Math.floor(n(f, "done")));
      var DAY = 86400000, start = Date.parse(($(f, "start") || "") + "T00:00:00Z");
      var cut = Date.parse(W.transition_ends + "T00:00:00Z"), from = Date.parse(W.new_rules_from + "T00:00:00Z");
      var dfmt = function (t) { return new Date(t).toLocaleDateString("en-AU", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }); };
      var finish = function (need) { var left = Math.max(0, need - done); return { left: left, at: left ? start + (left - 1) * DAY : 0 }; };
      var when = function (x) { return x.left ? x.left + " left, finish " + dfmt(x.at) : "done"; };
      var pay = function (days) {
        var gross = rate * hrs * days / 7, c = P.calculate(R, gross, "whm", false);
        return [["Before tax (" + days + " days, " + hrs + " hrs a week)", fmt0.format(gross)],
          ["Backpacker tax (" + (R.whm[0][1] * 100) + "% up to " + fmt0.format(R.whm[0][0]) + ")", "−" + fmt0.format(c.total_tax)],
          ["Take-home", fmt0.format(c.net)], ["Super your employer adds", fmt0.format(c.super)]];
      };
      if (uk) return big("No specified work needed", "UK passport holders can get a second and third Working Holiday visa without specified work and don't need to register") +
        table(pay(W.days_second_new), ["If you still work " + W.days_second_new + " days in the regions", ""]);
      if (isNaN(start) && done < (third ? W.days_third : W.days_second_now)) return big("Enter a start date", "the first day of your specified work");
      var oldNeed = third ? W.days_third : W.days_second_now, newNeed = third ? W.days_third : W.days_second_new;
      var o = finish(oldNeed), nw = finish(newNeed), canOld = o.at <= cut, out, rows = [];
      if (canOld && !o.left) out = big("Specified work done", "lodge a valid application by " + dfmt(cut) + " to use the old rules, no invitation needed");
      else if (canOld) out = big("Finish by " + dfmt(o.at), "you can still use the old rules: finish " + oldNeed + " days and lodge by " + dfmt(cut) + ", no invitation needed");
      else out = big(newNeed + " days, finish " + dfmt(nw.at) + " at the earliest", "you need an invitation to apply from " + dfmt(from) + (third ? "" : " and " + newNeed + " days of specified work, not " + oldNeed));
      if (!canOld) out = out.replace('class="headline"', 'class="headline warn"');
      rows.push(["Old rules: " + oldNeed + " days", when(o)]);
      if (!third) rows.push(["From " + dfmt(from) + ": " + newNeed + " days", when(nw)]);
      rows.push(["Latest start for the old rules", o.left ? dfmt(cut - (o.left - 1) * DAY) : "done already"]);
      out += table(rows, ["Your dates", "Earliest"]) + table(pay(canOld ? o.left : nw.left), ["What the remaining days pay", ""]);
      var notes = ["Earliest finish assumes every calendar day from your start date counts. Home Affairs counts eligible calendar days, not shifts, so part-time or irregular work can take longer."];
      if (canOld) notes.push("Cutting it close? If you miss " + dfmt(cut) + ", you will need an invitation and " + newNeed + " days. You can register now as a backup: registration opened 1 December 2026.");
      else notes.push("Register for a second or third visa now (registration opened 1 December 2026). The days you work before " + dfmt(from) + " still count.");
      if (rate && window.HORTI_CASUAL && rate < window.HORTI_CASUAL) notes.push("This is below the Horticulture Award Level 1 casual rate (" + fmt.format(window.HORTI_CASUAL) + " an hour). Permanent staff get less loading; piece workers must get at least the hourly rate for their hours.");
      out += '<ul class="small">' + notes.map(function (x) { return "<li>" + x + "</li>"; }).join("") + "</ul>";
      return out;
    },
    convert: function (f) {
      var amt = n(f, "amount"), per = $(f, "per"), hrs = n(f, "hours") || 38, days = n(f, "days") || 5;
      var yearly = amt * { hour: hrs * 52, day: days * 52, week: 52, fortnight: 26, month: 12, year: 1 }[per];
      return table([["Hourly", fmt.format(yearly / 52 / hrs)], ["Daily", fmt.format(yearly / 52 / days)], ["Weekly", fmt.format(yearly / 52)], ["Fortnightly", fmt.format(yearly / 26)], ["Monthly", fmt.format(yearly / 12)], ["Yearly", fmt0.format(yearly)]], ["Before tax", ""]);
    }
  };
  Array.prototype.forEach.call(document.querySelectorAll('form[data-tool="payslip"]'), function (f) {
    var D = window.PAYSLIP || [], q = function (id) { return f.querySelector("#" + id); };
    var esc = function (x) { return String(x).replace(/&/g, "&amp;").replace(/</g, "&lt;"); };
    function cur() { var a = D[+q("award").value] || { levels: [], pens: [{}] }; return { a: a, l: a.levels[+q("level").value] }; }
    function setRow(k, lab, pct, add, show) {
      var r = q("r_" + k), h = q("h_" + k), m = q("m_" + k);
      if (lab) { q("l_" + k).textContent = lab; h.setAttribute("aria-label", lab + " hours"); m.setAttribute("aria-label", lab + " rate %"); }
      m.value = pct || ""; m.setAttribute("data-add", add || 0);
      if (show === false) { r.hidden = true; h.value = 0; } else if (show) r.hidden = false;
    }
    function rates() {
      var c = cur(), a = c.a, l = c.l, emp = q("emp").value, cas = emp === "casual", pen = (a.pens || [])[l ? l[3] : 0] || {};
      var pt = emp === "pt" && pen.pt_add;
      var pick = function (p) { return p ? (cas ? p.casual : emp === "pt" && p.pt === null ? "" : pt && p.pt ? p.pt : p.perm) : ""; };
      setRow("ord", null, cas ? 125 : pt ? 100 + pen.pt_add : 100);
      ["sat", "sun", "ph"].forEach(function (k) { setRow(k, null, pick(pen[k])); });
      var bands = pen.bands || [];
      [0, 1, 2, 3].forEach(function (i) {
        var b = bands[i], lab = b ? b.lab + (b.add ? " (+$" + b.add.toFixed(2) + "/hr)" : "") : (i ? "Weekday night" : "Weekday evening");
        setRow("b" + i, lab, b ? pick(b) : "", b ? b.add : 0, !!b || !bands.length && i === 0);
      });
      var o1 = pen.ot1, o2 = pen.ot2, oh = o1 ? o1.hrs : 0, alt = o1 && o1.alt ? "; " + o1.alt : "";
      setRow("ot1", o1 && !oh ? "Overtime (Mon to Sat)" : o1 ? "Overtime (first " + oh + " hrs a day" + alt + ")" : "Overtime (first hours)", pick(o1));
      setRow("ot2", o1 ? "Overtime (after " + oh + " hrs" + alt + ")" : "Overtime (after that)", pick(o2), 0, !(o1 && !oh));  // one overtime rate (Horticulture): hide the second row
      var s1 = pen.otsat, s2 = pen.otsat2;
      setRow("otsat", s1 ? (s1.hrs ? "Saturday overtime (first " + s1.hrs + " hrs)" : pen.otsun && pen.otsun.perm === s1.perm && s1.pt !== null ? "Saturday overtime (all weekend overtime " + s1.perm + "%)" : "Saturday overtime") : null, pick(s1), 0, !!s1);
      setRow("otsat2", s1 && s1.hrs ? "Saturday overtime (after " + s1.hrs + " hrs)" : null, pick(s2), 0, !!s2);
      setRow("otsun", null, pick(pen.otsun));
      setRow("otph", null, pick(pen.otph));
      var src = document.getElementById("ps-source");
      if (src && a.source) {
        var got = ["sat", "sun", "ph", "ot1", "otsun"].filter(function (k) { return pen[k]; }).length + bands.length;
        src.innerHTML = 'Rates from the <a href="' + a.source + '">' + esc(a.name) + "</a> (checked " + a.fetched + "). " +
          (a.allow ? "The base rate includes the industry allowance everyone under this award gets (and the tool allowance for electrical workers from grade 5). " : "") +
          (got ? "Penalty and overtime rates were read from the award; for blank ones, check the award and type them in." + (a.note ? " " + esc(a.note) : "") : "Penalty and overtime rates for this award aren't in a simple table, so type them in from your award.");
      }
    }
    function ages() {
      var c = cur(), a = c.a, l = c.l, ok = a.jun && a.jun.length && l && (!a.jlv || a.jlv.indexOf(l[4]) > -1), sel = q("age"), was = sel.value;
      sel.innerHTML = '<option value="">21 or older</option>' + (ok ? a.jun.map(function (j, i) { return '<option value="' + i + '">' + esc(j[0]) + " (" + j[1] + "%)</option>"; }).join("") : "");
      if (ok && was !== "" && +was < a.jun.length) sel.value = was;
      q("age-note").textContent = a.jun && a.jun.length ? (ok ? "Junior % of the adult rate, from the award." : "No junior rate for this level.") : "This award has no junior rates we can read.";
    }
    function base() {
      var c = cur(), a = c.a, l = c.l, j = q("age").value;
      if (!l) return;
      var rate = l[1];
      if (j !== "" && a.jun[+j]) rate = Math.round(Math.round(l[2] * a.jun[+j][1]) / 38) / 100;
      var p = q("app").value;
      if (p !== "" && a.app && a.app[+p]) rate = a.app[+p][1];
      q("age").disabled = p !== "";
      q("base").value = rate.toFixed(2);
    }
    function apps() {
      var a = cur().a, sel = q("app"), has = a.app && a.app.length;
      sel.innerHTML = '<option value="">Not an apprentice</option>' + (has ? a.app.map(function (p, i) { return '<option value="' + i + '">' + esc(p[0]) + " ($" + p[1].toFixed(2) + ")</option>"; }).join("") : "");
      sel.disabled = !has;
      q("app-note").textContent = has ? "Award apprentice rate for your year or stage." : "No apprentice rate we can work out for this award.";
    }
    function levels() {
      var a = cur().a;
      q("level").innerHTML = a.levels.map(function (l, i) { return '<option value="' + i + '">' + esc(l[0]) + "</option>"; }).join("");
      q("age").value = ""; ages(); apps(); base(); rates();
    }
    f.addEventListener("input", function (e) {
      var id = e.target.id;
      if (id === "award") levels(); else if (id === "level") { ages(); base(); rates(); } else if (id === "age" || id === "app") base(); else if (id === "emp") rates();
    });
    var want = (location.search.match(/[?&]award=([a-z0-9-]+)/) || [])[1];
    D.forEach(function (a, i) { if (a.slug === want) q("award").value = i; });
    levels();
  });
  Array.prototype.forEach.call(document.querySelectorAll('form[data-tool="phpay"]'), function (f) {
    var D = window.PH_AWARDS || [], q = function (id) { return f.querySelector("#" + id); };
    function fill() {
      var a = D[+q("award").value], casual = q("emp").value === "casual";
      if (!a) return;
      q("base").value = a[1].toFixed(2);
      q("pct").value = casual ? (a[3] || "") : a[2];
    }
    f.addEventListener("input", function (e) { if (e.target.id === "award" || e.target.id === "emp") fill(); });
    fill();
  });
  Array.prototype.forEach.call(document.querySelectorAll("form[data-tool]"), function (f) {
    var fn = tools[f.getAttribute("data-tool")], out = f.querySelector(".tool-out");
    if (!fn) return;
    var run = function () { try { out.innerHTML = fn(f); } catch (e) { out.textContent = "Check your numbers."; } };
    f.addEventListener("input", run); run();
  });
})();
