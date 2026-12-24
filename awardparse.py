"""Parse minimum pay rate tables out of Fair Work award viewer pages (awards.fairwork.gov.au/MAxxxxxx.html)."""
from __future__ import annotations

import html as htmllib
import re
from html.parser import HTMLParser


class _Tables(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables, self._stack = [], []
        self.captions, self._recent = [], ""
        self.wide = []

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            if not self._stack:
                ch = getattr(self, "_chunks", [])
                self._cap = " ".join(ch[-3:])
                self._wide = " ".join(ch)
            self._stack.append([])
        elif tag == "tr" and self._stack:
            self._stack[-1].append([])
        elif tag in ("td", "th") and self._stack and self._stack[-1]:
            self._stack[-1][-1].append("")

    def handle_endtag(self, tag):
        if tag == "table" and self._stack:
            t = self._stack.pop()
            self.tables.append([[re.sub(r"\s+", " ", c).strip() for c in r] for r in t if r])
            self.captions.append(self._cap if not self._stack else "")
            self.wide.append(self._wide if not self._stack else "")
            if not self._stack:
                self._chunks = []

    def handle_data(self, data):
        if not self._stack:
            d = re.sub(r"\s+", " ", data).strip()
            if d and not re.search(r"varied by|ppc|inserted by|corrected by|substituted by|^\[|^\]$|^[,;.]$|^PR\d+", d, re.I):
                self._chunks = (getattr(self, "_chunks", []) + [d])[-6:]
        if self._stack and self._stack[-1] and self._stack[-1][-1]:
            self._stack[-1][-1][-1] += data


def tables(html: str, captions: bool = False, wide: bool = False):
    """Tables as lists of rows. captions=True pairs each with the last bits of text before it (wide: up to 6 bits)."""
    p = _Tables()
    p.feed(html)
    if wide:
        return list(zip(p.tables, p.wide))
    return list(zip(p.tables, p.captions)) if captions else p.tables


def title(html: str) -> str:
    m = re.search(r"<title>(.*?)</title>", html, re.S)
    t = htmllib.unescape(m.group(1)) if m else ""
    return re.sub(r"\s*-\s*Fair Work Ombudsman.*", "", t).strip()


NUM = re.compile(r"^\$?\s*([0-9]{1,3}(?:,?[0-9]{3})*(?:\.[0-9]{2})?)$")


def _num(cell: str):
    m = NUM.match(cell.replace(" ", " ").strip())
    return float(m.group(1).replace(",", "")) if m else None


def _is_rate_header(head: str) -> bool:
    h = head.lower()
    bad = ("apprentic", "allowance", "% of", "age", "in charge", "trainee", "junior", "percentage")
    return ("weekly" in h or "per week" in h) and not any(b in h for b in bad)


def rate_tables(html: str):
    """Return list of tables, each a list of {name, detail, weekly, hourly}."""
    found = []
    for t, cap in tables(html, captions=True):
        if len(t) < 2:
            continue
        head = " ".join(t[0])
        if found and any(b in head.lower() for b in ("apprentic", "allowance")):
            break
        if not _is_rate_header(head):
            continue
        cols = [c.lower() for c in t[0]]
        wi = next((i for i, c in enumerate(cols) if "weekly" in c or "per week" in c), None)
        hi = next((i for i, c in enumerate(cols) if "hourly" in c), None)
        rows, group = [], ""
        for r in t[1:]:
            if wi is None or wi >= len(r):
                continue
            weekly = _num(r[wi])
            hourly = _num(r[hi]) if hi is not None and hi < len(r) else None
            if weekly is None:
                if r and r[0] and not any(_num(c) for c in r):
                    group = r[0]
                continue
            if not 500 <= weekly <= 5000:
                continue
            name = r[0] or group
            detail = " ".join(c for i, c in enumerate(r[1:wi], 1) if c and _num(c) is None)
            rows.append({"name": name, "group": group, "detail": detail.replace(";", "; ")[:400],
                         "weekly": weekly, "hourly": hourly if hourly else round(weekly / 38, 2)})
        if len(rows) >= 2:
            found.append({"caption": _clean_caption(cap), "rows": rows})
    return found


def _clean_caption(cap: str) -> str:
    cap = re.sub(r"\b\d{2}[A-Z][a-z]{2}\d{2}\]?", "", cap)
    cap = re.sub(r"\s+", " ", cap).strip(" :—-],")
    m = list(re.finditer(r"Table \d+\s*—\s*", cap))
    if m:
        cap = cap[m[-1].end():]
    elif ". " in cap:
        cap = cap.rsplit(". ", 1)[-1]
    cap = re.sub(r"^(\([a-z0-9]+\)|[A-Z]?\d+(\.\d+)+)\s*", "", cap).strip(" ,.")
    if len(cap) < 6 or cap.endswith(" by") or cap.lower() in ("as follows",) or cap.startswith(","):
        return ""
    return cap[:150]


def penalty_tables(html: str, limit: int = 2):
    out = []
    for t in tables(html):
        if len(t) < 3:
            continue
        head = " ".join(t[0]).lower()
        body = " ".join(" ".join(r) for r in t[1:]).lower()
        if ("time of ordinary hours" in head or "overtime" in head or ("saturday" in body and "%" in body)) and "allowance" not in head:
            if all(len(c) < 200 for r in t for c in r):
                out.append(t)
        if len(out) >= limit:
            break
    return out


AGE = re.compile(r"^(?:at\s+)?(under\s+\d{2}|\d{2})\s*years?(?:\s+of\s+age)?", re.I)
MONTHS = {m: i for i, m in enumerate(("january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"), 1)}
_SKIP_JUNIOR = ("deduct", "trainee", "tracer", "foundry", "cadet", "apprentic", "supported wage")


def _pct(cell: str):
    c = cell.strip().rstrip("%").strip()
    if re.match(r"^(the\s+)?(appropriate\s+|applicable\s+)?adult rate$", c, re.I):
        return 100.0
    try:
        v = float(c)
    except ValueError:
        return None
    return v if 10 <= v <= 100 else None


def _first_date(text: str):
    m = re.search(r"(\d{1,2})\s*([A-Za-z]+)\s*(\d{4})", text)
    if not m or m.group(2).lower() not in MONTHS:
        return None
    return f"{int(m.group(3)):04d}-{MONTHS[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"


def junior_tables(html: str, limit: int = 3):
    """Junior rate tables: [{caption, base, per_level, starts, rows: [{age, pcts}]}].

    Only tables in the body of the award (before the pay-guide schedules) whose rows are ages with a % of the
    adult rate. `starts` lists the date each % column takes effect (empty when there is one column).
    """
    out = []
    for t, cap in tables(html, captions=True):
        if len(t) < 3:
            continue
        if re.match(r"^\s*(?:B\.1\.2\s+)?B\.\d", cap):  # schedule B pay guides repeat the same rates in dollars
            continue
        low_cap = cap.lower()
        if any(k in low_cap for k in _SKIP_JUNIOR):
            continue
        head_rows, rows, starts = [], [], []
        for r in t:
            m = AGE.match(r[0]) if r else None
            if not m:
                if rows:
                    break
                head_rows.append(r)
                if any(_first_date(c) for c in r[1:]):
                    starts = [_first_date(c) for c in r[1:] if c]
                continue
            pcts = [_pct(c) for c in r[1:] if c.strip()]
            if not pcts or any(p is None for p in pcts):
                rows = []
                break
            rows.append({"age": re.sub(r"(?<=[a-z])\d$", "", r[0]).strip(), "pcts": pcts})
        head = " ".join(" ".join(r) for r in head_rows)
        if len(rows) < 2 or ("%" not in head and "percentage" not in head.lower()) or "$" in head:
            continue
        if starts and any(len(r["pcts"]) != len(starts) for r in rows):
            starts = []
        if not starts and any(len(r["pcts"]) != 1 for r in rows):
            continue
        base = re.sub(r"^(column \d+\s*)?", "", next((c for r in head_rows for c in r if "%" in c or "ercentage" in c), ""), flags=re.I).strip()
        caption, per_level, levels = junior_meta(_clean_caption(cap), base)
        out.append({"caption": caption, "base": base[:120], "per_level": per_level, "levels": levels,
                    "starts": starts, "rows": rows})
        if len(out) >= limit:
            break
    return out


def junior_meta(full: str, base: str):
    """(heading, per_level, levels) for a junior table. per_level means the % applies to every classification
    (or to the listed levels), so dollar rates can be shown; tables for one job stream only show percentages."""
    caption = _junior_caption(full)
    generic = re.sub(r"\(other than[^)]*\)", "", full, flags=re.I)
    levels = None
    m = re.search(r"levels? ([\d, and]+) only", generic, re.I)
    if m:
        levels = [int(n) for n in re.findall(r"\d+", m.group(1))]
    specific = re.search(r"support services|trolley|office|children|engaged on|level|stream", generic, re.I)
    per_level = not re.search(r"\b(grade \d|level \d|[CV]\d+)", base, re.I) and (levels is not None or not specific)
    if specific and levels is None and not re.search(specific.group(0), caption, re.I):
        caption = re.sub(r"\s+(will|must) be paid.*$", "", full[0].upper() + full[1:])
    return caption, per_level, levels


def _junior_caption(cap: str) -> str:
    """Short heading for a junior table: keep "Junior rates (...)" style captions, cut clause sentences."""
    m = re.search(r"\bjuniors?\b.*", cap, re.I)
    if not m:
        return "Junior rates"
    c = m.group(0)
    c = re.split(r"\s(?:A|An|The|will|must|is|are|as follows)\b|\s\([a-z]\)", c)[0].strip(" ,.:")
    c = c[0].upper() + c[1:]
    return c if len(c) <= 90 else "Junior rates"


def junior_pct(table: dict, row: dict, today: str) -> dict:
    """{pct, starts (set when that % only starts later), next, next_pct} for one junior row on a given date."""
    pcts, starts = row["pcts"], table.get("starts") or []
    if not starts:
        return {"pct": pcts[0], "starts": None, "next": None, "next_pct": None}
    future = today < starts[0]
    i = max([k for k, s in enumerate(starts) if s <= today] or [0])
    nxt = next(((starts[k], pcts[k]) for k in range(i + 1, len(starts)) if pcts[k] != pcts[i]), (None, None))
    return {"pct": pcts[i], "starts": starts[0] if future else None, "next": nxt[0], "next_pct": nxt[1]}


STAGE = re.compile(r"^(?:(?:\d+(?:st|nd|rd|th)|first|second|third|fourth)\b(?:\s+(?:year|6 months|and subsequent years?))?|stage \d+)", re.I)
_OLD_START = re.compile(r"(pre-January 201\d|before 1 January 20\d\d|commenced[^.]{0,80}before)", re.I)
_DETAIL_HEAD = ("requirement", "how minimum", "calculated", "prescribed")


def _money(cell: str):
    c = cell.replace("$", "").replace(",", "").strip()
    return float(c) if re.match(r"^\d+\.\d{2}$", c) else None


def _apprentice_pct(cell: str):
    c = cell.strip()
    m = re.match(r"^(\d{1,3}(?:\.\d+)?)\s*%?(?:\s+of the\b.*)?$", c, re.I)
    if not m:
        return None
    v = float(m.group(1))
    return v if 20 <= v <= 100 else None


def _year12_label(head: str) -> str:
    h = head.lower()
    if re.search(r"not completed\s*year 12|have no", h):
        return "Not completed Year 12"
    if re.search(r"completed\s*year 12|have co", h):
        return "Completed Year 12"
    t = re.sub(r"column \d+\s*", "", head, flags=re.I).strip()
    return t[:80]


def _apprentice_base(cap: str, heads: list[str]) -> str:
    m = re.search(r"(?:percentages?|%) of (?:the )?(.+?)(?: classification)?(?: in clause [\d.]+| set out| as follows|\s*:|$)", cap, re.I)
    from_cap = m.group(1).strip(" ,.") if m and len(m.group(1)) < 90 and "following" not in m.group(1) else ""
    if from_cap and from_cap.lower() != "standard rate":
        return from_cap
    for h in heads:
        m = re.search(r"% of (?:the )?(.+?)(?: if app.*| for apprentices.*)?$", h, re.I)
        if m:
            return re.sub(r"\s*%$", "", m.group(1)).strip(" ,.")
    return from_cap or "standard rate"


def _apprentice_title(cap: str) -> str:
    m = re.search(r"apprentic\w*\s+in the ([a-z ,]+?) trades?", cap, re.I)
    if m:
        return f"{m.group(1).strip().capitalize()} trade apprentices"
    m = list(re.finditer(r"Table \d+\s*—\s*", cap))
    if m:
        return cap[m[-1].end():].strip(" :.")[:110]
    m = re.search(r"((?:four|three|two)[- ]year apprenticeship[^:.;]*)", cap, re.I)
    if m:
        return m.group(1).strip()[0].upper() + m.group(1).strip()[1:110]
    if re.search(r"other than adult apprentices", cap, re.I):
        return "Apprentices (other than adult apprentices)"
    if re.search(r"covered by the Electrotechnology", cap) and not re.search(r"excluding apprentices covered", cap):
        return "Electrotechnology apprentices (electrical trades)"
    return "Apprentice rates"


def _text(html: str) -> str:
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?s)<(script|style).*?</\1>", " ", html)))).strip()


def standard_rate_def(html: str) -> str:
    """What the award's definitions clause says its weekly "standard rate" is a rate for, e.g. "Retail Employee
    Level 4 in Table 4" ("" when not defined)."""
    m = re.search(r"\bstandard (?:weekly )?rate means (?:either )?(?:the )?[^.;]{0,60}?\brate (?:as stated )?for (?:an? |the )?([^.;]{4,90})", _text(html))
    return re.split(r"\s+(?:in|employee in) (?:clause|Table)\b", m.group(1))[0].strip() if m else ""


def adult_apprentice_rule(html: str):
    """The award's rule for apprentices aged 21 or over who started from 2014:
    {clause, first_pct, first_base}. First year: the higher of first_pct% of first_base and the normal apprentice
    rate. Later years: the higher of the award's lowest adult rate and the normal rate. first_pct is None when the
    lowest adult rate applies in every year (Construction). None when the award's wording doesn't match."""
    t = _text(html)
    low = (r"lowest (?:rate in (?:Table \d+|clause [\d.]+)|adult classification in clause [\d.]+)")
    m = re.search(r"adult apprentice who[^%]{0,330}?first year of their apprenticeship[^%]{0,130}?(\d+)% of the (?:minimum (?:rate|wage) for (?:an? |the )?)?"
                  r"(.{4,70}?)(?: in clause [\d.()a-z]+)?(?:;? or\b|,)(?=.{0,1100}?(?:second|2nd) (?:and|or a?) ?subsequent years? .{0,170}?" + low + ")", t)
    if m:
        pct, base = int(m.group(1)), m.group(2)
    else:
        m = re.search(r"adult apprentices commencing their apprenticeship on or after 1 January 2014 will be paid as set out in the following table"
                      r".{0,80}?1st year (\d+)% of the minimum rate for (Electrical Worker Grade 5) 2nd year EW1 3rd year EW1 4th year EW1", t)
        if m:
            pct, base = int(m.group(1)), m.group(2)
        else:
            m = re.search(r"rate of pay of an adult apprentice will be the ordinary hourly rate prescribed for the lowest paid classification in clause", t)
            if not m:
                return None
            pct, base = None, ""
    heads = re.findall(r"\b(\d{2}\.\d) (?:Minimum rates for )?[Aa]dult apprentice", t[:m.end()])
    c = heads[-1] if heads else (re.findall(r"\b(\d{2}\.\d) [A-Z]", t[:m.start()]) or [""])[-1]
    return {"clause": c, "first_pct": pct, "first_base": re.sub(r" in clause [\d.()a-z]+$", "", base.strip(" ,;"))}


def _stage_dollar_tables(html: str):
    """Manufacturing prints one table with % / weekly / hourly for each of three groups (not completed Year 12,
    completed Year 12, adult). Split it into one table per group."""
    for t, cap in tables(html, wide=True):
        if len(t) < 5 or "adult apprentice" not in " ".join(t[1]).lower() or not re.search(r"on and from 1 January,? 2014", cap):
            continue
        if len(t[1]) != 4 or any(len(r) != 10 for r in t[2:]):
            return []
        m = re.search(r"% of (.+)", t[2][1])
        base = re.sub(r"\s*/\s*", "/", m.group(1)).strip() if m else ""
        out = []
        for g, who in enumerate(t[1][1:]):
            rows = []
            for r in t[3:]:
                p, w, h = r[1 + g * 3], _money(r[2 + g * 3]), _money(r[3 + g * 3])
                if w is None or h is None or not r[0].strip().isdigit():
                    return []
                pct = _apprentice_pct(p)
                rows.append({"stage": f"Stage {r[0].strip()}", "pcts": [pct] if pct else [], "hourly": h, "weekly": w,
                             "detail": f"{pct:g}% of the {base} rate" if pct else f"{p} rate"})
            adult = "adult" in who.lower()
            title_ = "Adult apprentices" if adult else f"Apprentices: {who[0].lower() + who[1:]}"
            out.append({"title": f"{title_} (started on or after 1 January 2014)", "base": f"{base} rate", "columns": [],
                        "rows": rows, **({"adult": True} if adult else {})})
        return out
    return []


def apprentice_tables(html: str, limit: int = 4):
    """Apprentice rate tables: [{title, base, columns, rows: [{stage, pcts, hourly, weekly, detail}]}].

    Only tables in the body of the award (not the schedule B pay guides, which repeat penalty rates), and only for
    apprentices who can still be in training (tables for those who started before 2014/2015 are skipped).
    `pcts` line up with `columns` (e.g. not completed / completed Year 12); hourly/weekly are the dollar amounts
    printed in the award, when it prints them.
    """
    out, seen = _stage_dollar_tables(html), set()
    if out:
        return out
    for t, cap in tables(html, wide=True):
        if len(t) < 3:
            continue
        head_txt = " ".join(t[0]).lower()
        if "apprentic" not in cap.lower() and "apprentic" not in head_txt:
            continue
        if re.search(r"\bB\.\d", cap) or re.search(r"penalty|overtime|allowance|other than an apprentice", cap, re.I) or _OLD_START.search(cap):
            continue
        head_rows, body = [], []
        for r in t:
            if r and STAGE.match(r[0].strip()):
                body.append(r)
            elif body:
                break
            else:
                head_rows.append(r)
        if len(body) < 2:
            continue
        width = max(len(r) for r in body)
        heads = [" ".join(r[i] for r in head_rows if i < len(r) and r[i]).strip() for i in range(width)]
        kinds = []
        for i, h in enumerate(heads):
            hl = h.lower()
            if i == 0:
                kinds.append("stage")
            elif any(k in hl for k in _DETAIL_HEAD):
                kinds.append("detail")
            elif "hourly" in hl:
                kinds.append("hourly")
            elif "weekly" in hl and "%" not in hl:
                kinds.append("weekly")
            else:
                kinds.append("pct")
        if kinds.count("hourly") > 1 or kinds.count("weekly") > 1 or kinds.count("detail") > 1:
            continue
        pct_cols = [i for i, k in enumerate(kinds) if k == "pct"]
        if not pct_cols and "hourly" not in kinds:
            continue
        rows, bad = [], False
        for r in body:
            r = r + [""] * (width - len(r))
            row = {"stage": re.sub(r"(?<=[a-z])\d$", "", r[0]).strip(), "pcts": [], "hourly": None, "weekly": None, "detail": ""}
            for i, k in enumerate(kinds):
                if k == "pct":
                    p = _apprentice_pct(r[i])
                    if p is None:
                        bad = True
                    row["pcts"].append(p)
                elif k in ("hourly", "weekly"):
                    row[k] = _money(r[i])
                elif k == "detail" and kinds.count("pct") == 0:
                    p = _apprentice_pct(r[i])
                    row["detail"] = r[i][:120]
                    if p is not None:
                        row["pcts"] = [p]
            if bad or (not row["pcts"] and row["hourly"] is None):
                bad = True
                break
            rows.append(row)
        if bad:
            continue
        columns = [_year12_label(heads[i]) for i in pct_cols] if len(pct_cols) > 1 else []
        title_ = _apprentice_title(cap)
        since = re.search(r"on or after 1 January (20\d\d)", cap)
        if since and since.group(1) not in title_:
            title_ += f" (started on or after 1 January {since.group(1)})"
        key = (title_, json_key(rows))
        if key in seen:
            continue
        seen.add(key)
        out.append({"title": title_, "base": _apprentice_base(cap, [heads[i] for i in pct_cols] or heads[1:])[:100],
                    "columns": columns, "rows": rows})
        if len(out) >= limit:
            break
    return out


def json_key(rows) -> str:
    return "|".join(f"{r['stage']}:{r['pcts']}:{r['hourly']}" for r in rows)


# Penalty and overtime rates some awards set in clauses instead of a table.
_WORD_PCT = {"time and a half": 150.0, "time and three quarters": 175.0, "double time and a half": 250.0, "double time": 200.0}
_P = r"(\d+(?:\.\d+)?)%"


def _pct_words(s: str) -> float:
    s = s.strip().lower()
    return _WORD_PCT[s] if s in _WORD_PCT else float(s.rstrip("%"))


def _rate(perm, casual=None, **extra) -> dict:
    return {"perm": perm, "casual": casual, **extra}


def _band(lab, perm, casual=None, add=0.0) -> dict:
    # perm None: the rate is for casuals only
    return {"lab": lab, "perm": perm, "add": add, "casual": casual}


def _cl_schads(t, find):
    out, streams = {}, {}
    m = find(r"midnight on Friday and midnight on Saturday at " + _P + r" of the ordinary rate of pay, and for ordinary hours worked between midnight on Saturday and midnight on Sunday at " + _P)
    c = find(r"midnight Friday and midnight Saturday . " + _P + r" of the ordinary rate of pay \(inclusive of the casual loading\); and \(b\) between midnight Saturday and midnight Sunday . " + _P)
    if m:
        out["sat"], out["sun"] = (_rate(m[i], c[i] if c else None) for i in (0, 1))
    m = find(r"required to work on a public holiday will be paid (double time and a half|double time) of their ordinary rate")
    c = find(r"casual employee will be paid " + _P + r" of the ordinary rate of pay for hours worked on public holidays \(inclusive")
    if m:
        out["ph"] = _rate(m[0], c[0] if c else None)
    ld = find(r"addition, a loading of (\d+)% of that rate will be paid")
    m = find(r"works an afternoon shift will be paid a loading of " + _P + r" of their ordinary rate of pay for the whole of such shift\. \(b\) An employee who works a night shift will be paid a loading of " + _P)
    if m and "finishes after 8.00 pm and at or before 12 midnight Monday to Friday" in t and "finishes after 12 midnight or commences before 6.00 am Monday to Friday" in t:
        out["bands"] = [_band(lab, 100 + v, 100 + ld[0] + v if ld else None) for lab, v in
                        (("Afternoon shift, Mon-Fri, ends after 8pm, by midnight (whole shift)", m[0]), ("Night shift, Mon-Fri, ends after midnight or starts before 6am (whole shift)", m[1]))]
    # full-time staff: the first 2 hours at time and a half (disability, home care, day care) or 3 (social and
    # community services, crisis accommodation); part-time staff: always 2. The clause doesn't say how the casual
    # loading applies to overtime, so casual overtime is left out.
    pt = find(r"part-time or casual employees in excess of 38 hours per week or 76 hours per fortnight will be paid for at the rate of (time and a half) for the first (\d+) hours and (double time) thereafter")
    s = find(r"on a Sunday, payment will be made at the rate of (double time);")
    p = find(r"overtime on a public holiday, payment will be made at the rate of (double time and a half)")
    if s:
        out["otsun"] = _rate(s[0])
    if p:
        out["otph"] = _rate(p[0])
    for key, words in (("", "disability services, home care and day care employees"), ("sacs", "social and community services and crisis accommodation employees")):
        m = find(words + r".for all authorised overtime on Monday to Saturday, payment will be made at the rate of (time and a half) for the first (\d+) hours and (double time) thereafter")
        if m and pt and (pt[0], pt[2]) == (m[0], m[2]):
            o = {"ot1": _rate(m[0], hrs=int(m[1])), "ot2": _rate(m[2])}
            if key:  # disability support workers are usually classified here too, but keep the 2-hour rule
                o["ot1"]["alt"] = f"{int(pt[1])} if part time or in disability services"
                streams[key] = o
            else:
                out.update(o)
    return out, streams


def _cl_nurses(t, find):
    out, streams = {}, {}
    ld = find(r"a loading of (\d+)% of the minimum hourly rate applicable to their classification and pay point\. This is the casual hourly rate")
    if not ld:
        return out, streams
    cas = lambda v: round(v * (100 + ld[0]) / 100, 4)  # "% of the casual hourly rate" as a % of the minimum hourly rate
    pp = r" of the minimum hourly rate applicable to their classification and pay point"
    for key, a, b in (("sat", "Friday", "Saturday"), ("sun", "Saturday", "Sunday")):
        m = find(rf"midnight {a} and midnight {b}, the employee will be paid " + _P + pp + r" \(" + _P + r" of the casual hourly rate")
        if m:
            out[key] = _rate(m[0], cas(m[1]))
    m = find(r"For a full-time and part-time employee, " + _P + pp + r"\. \(ii\) For a casual employee, " + _P + r" of the casual hourly rate")
    if m:
        out["ph"] = _rate(m[0], cas(m[1]))
    m = find(r"rostered afternoon shift between Monday and Friday, the employee will be paid a loading of " + _P + pp + r"\. \(b\) Where an employee works a rostered night shift between Monday and Friday, the employee will be paid a loading of " + _P)
    if m and "commencing not earlier than 12.00 noon and finishing after 6.00 pm on the same day" in t and "commencing on or after 6.00 pm and finishing before 7.30 am" in t \
            and "(i.e. excluding the casual loading) with the casual loading prescribed in clause 11.1(b) then added" in t:
        out["bands"] = [_band("Afternoon shift, Mon-Fri, starts from noon, ends after 6pm (whole shift)", 100 + m[0], 100 + ld[0] + m[0]),
                        _band("Night shift, Mon-Fri, starts from 6pm, ends before 7.30am (whole shift)", 100 + m[1], 100 + ld[0] + m[1])]
    m = find(r"Monday to Saturday \(inclusive\).(\d+)%" + pp + r" for the first (\d+) hours and " + _P + r" after \d+ hours; \(ii\) Sunday." + _P + pp + r"; and \(iii\) Public holidays." + _P)
    c = find(r"Monday to Saturday \(inclusive\).(\d+)% of the casual hourly rate for the first (\d+) hours and " + _P + r" after \d+ hours; \(ii\) Sunday." + _P + r" of the casual hourly rate; and \(iii\) Public holidays." + _P)
    if m and c and m[1] == c[1]:
        out.update(ot1=_rate(m[0], cas(c[0]), hrs=int(m[1])), ot2=_rate(m[2], cas(c[2])), otsun=_rate(m[3], cas(c[3])), otph=_rate(m[4], cas(c[4])))
    if "do not apply to Registered nurse levels 4 and 5" in t:
        streams["rn45"] = {k: None for k in ("ot1", "ot2", "otsun", "otph", "bands")}
    return out, streams


def _cl_aged(t, find):
    out = {}
    m = find(r"midnight on Friday and midnight on Saturday at the rate of (time and a half), and for ordinary hours worked between midnight on Saturday and midnight on Sunday at the rate of (time and three quarters|double time)")
    c = find(r"midnight Friday and midnight Saturday . " + _P + r" of the ordinary hourly rate; and \(b\) between midnight Saturday and midnight Sunday . " + _P)
    if m:
        out["sat"], out["sun"] = (_rate(m[i], c[i] if c else None) for i in (0, 1))
    m = find(r"full-time employee who will, in addition to their ordinary pay for work performed on a public holiday, elect to receive one of the following: \(i\) payment of an additional sum equal to " + _P)
    p = find(r"part-time employee will, in addition to their ordinary pay for work performed on a public holiday, elect to receive one of the following: \W*payment of an additional sum equal to " + _P)
    c = find(r"public holidays they work at " + _P + r" of the ordinary hourly rate")
    if m and p and m[0] == p[0]:
        out["ph"] = _rate(100 + m[0], c[0] if c else None)
    al = r" of the hourly rate \(plus any all-purpose allowance payable\)"
    m = find(r"overtime on Monday to Friday, payment will be made at the rate of " + _P + al + r" for the first (two) hours and " + _P
             + r" after two hours; \(B\) for all authorised overtime on a Saturday or Sunday, payment will be made at the rate of " + _P + al
             + r"; and \(C\) for all authorised overtime on a public holiday, payment will be made at the rate of " + _P)
    c = find(r"A casual employee will be paid for all time worked in excess of 38 hours per week or 76 hours per fortnight at the following rates: \(A\) Monday to Friday." + _P + al
             + r" for the first (two) hours and " + _P + al + r" after two hours; \(B\) Saturday and Sunday." + _P + al + r"; and \(C\) Public holidays." + _P)
    if m:
        c = c or [None] * 5
        # Saturday overtime: 200% for full-time staff and for weekly excess hours, but 150% then 200% for hours over 10
        # in a day for part-time and casual staff, so their Saturday rate is left for the user.
        out.update(ot1=_rate(m[0], c[0], hrs=2), ot2=_rate(m[2], c[2]), otsat=_rate(m[3], None, pt=None), otsun=_rate(m[3], c[3]), otph=_rate(m[4], c[4]))
    m = find(r"Afternoon shift commencing at 10\.00 am and before 1\.00 pm." + _P + r" of the ordinary hourly rate \(b\) Afternoon shift commencing at 1\.00 pm and before 4\.00 pm." + _P
             + r" of the ordinary hourly rate \(c\) Night shift commencing at 4\.00 pm and before 4\.00 am." + _P)
    if m:
        out["bands"] = [_band(f"Shift starting {w} (whole shift)", 100 + v) for w, v in zip(("10am to before 1pm", "1pm to before 4pm", "4pm to before 4am"), m)]
    return out, {}


def _cl_childcare(t, find):
    out = {}
    m = find(r"ordinary hours on a Saturday will be paid at the rate of (time and a half) for all hours")
    if m:
        out["sat"] = _rate(m[0])
    m = find(r"All time worked on a Sunday will be paid at the rate of (double time)\b")
    if m:
        out["sun"], out["otsun"] = _rate(m[0]), _rate(m[0])
    m = find(r"All time worked on a public holiday will be paid at the rate of (double time and a half|double time)\b")
    if m:
        out["ph"], out["otph"] = _rate(m[0]), _rate(m[0])
    al = r" of the hourly rate \(plus any all-purpose allowance payable\)"
    r = r"at the rate of " + _P + al + r" for the first (\d+) hours and " + _P + al + r" after"
    m, c = find(r"Full-time and part-time employees will be paid overtime " + r), find(r"Casual employees will be paid overtime " + r)
    if m and c and m[1] == c[1]:
        out.update(ot1=_rate(m[0], c[0], hrs=int(m[1])), ot2=_rate(m[2], c[2]))
    m = find(r"Early morning (\d+(?:\.\d+)?) Afternoon (\d+(?:\.\d+)?) Night shift, rotating with day or afternoon (\d+(?:\.\d+)?) Night shift, non-rotating (\d+(?:\.\d+)?)")
    if m and "commencing at or after 5.00 am and before 6.00 am" in t and "finishing after 6.30 pm and at or before midnight" in t:
        out["bands"] = [_band(lab, 100 + v) for lab, v in zip(("Shiftworker, early morning (starts 5am to before 6am)", "Shiftworker, afternoon (ends after 6.30pm, by midnight)",
                                                                  "Shiftworker, night, rotating", "Shiftworker, night, non-rotating"), m)]
    return out, {}


def _cl_health(t, find):
    out = {}
    m = find(r"midnight Friday and midnight Sunday a full-time or part-time employee will be paid " + _P)
    c = find(r"casual employee who works on a Saturday or Sunday will be paid " + _P + r" of the minimum hourly rate")
    if m:
        out["sat"], out["sun"] = (_rate(m[0], c[0] if c else None) for _ in "ab")
    m = find(r"required to work on a public holiday will be paid " + _P + r" of the minimum hourly rate")
    c = find(r"Casual support service employees?.{0,400}?Ordinary hours Saturday or Sunday Public holiday Shiftwork ?1? % of minimum hourly rate 125% [\d.]+% " + _P)
    if m:
        out["ph"] = _rate(m[0], c[0] if c else None)
    r = (r"\(i\) Monday to Saturday." + _P + r" of the minimum hourly rate for the first (\d+) hours and " + _P
         + r" of the minimum hourly rate after \d+ hours; \(ii\) Sunday." + _P + r" of the minimum hourly rate; and \(iii\) Public Holidays." + _P)
    lead = r" \(a\) An employee who works overtime shall be paid the following rates for their employment classification: "
    m, c = find(r"Overtime rates.full-time and part-time employees" + lead + r), find(r"Overtime rates.casual employees" + lead + r)
    if m and c and m[1] == c[1]:
        out.update(ot1=_rate(m[0], c[0], hrs=int(m[1])), ot2=_rate(m[2], c[2]), otsun=_rate(m[3], c[3]), otph=_rate(m[4], c[4]))
    m = find(r"finish between 6\.00 pm and 8\.00 am or commence between 6\.00 pm and 6\.00 am, the employee will be paid " + _P)
    c = find(r"works shiftwork as defined in clause 26\.3\(a\) will be paid " + _P)
    if m:
        out["bands"] = [_band("Shiftworker, Mon-Fri, ends 6pm to 8am or starts 6pm to 6am (whole shift)", m[0], c[0] if c else None)]
    return out, {}


def _cl_storage(t, find):
    out = {}
    cas = find(r"Casual employees.day workers.ordinary and penalty rates Ordinary hours Saturday Sunday Public holiday % of minimum hourly rate " + r" ".join([_P] * 4)) or [None] * 4
    for i, (key, pat) in enumerate((("sat", r"All ordinary time worked on a Saturday must be paid for at "), ("sun", r"All time worked on a Sunday must be paid for at "),
                                    ("ph", r"All work performed on any of the holidays .{0,90}? must be paid for at the rate of ")), 1):
        m = find(pat + _P)
        if m:
            out[key] = _rate(m[0], cas[i])
    m = find(r"Overtime for full-time and part-time employees will be paid at the rate of " + _P + r" of the minimum hourly rate for the first (\d+) hours and " + _P)
    c = find(r"Overtime for casual employees will be paid at the rate of " + _P + r" of the minimum hourly rate for the first (\d+) hours and " + _P)
    if m and c and m[1] == c[1]:
        out.update(ot1=_rate(m[0], c[0], hrs=int(m[1])), ot2=_rate(m[2], c[2]))
    m = find(r"employees.overtime rates Monday to Saturday Sunday Public holiday First 2 hours After 2 hours % of minimum hourly rate " + r" ".join([_P] * 4))
    if m:
        out["otsun"], out["otph"] = _rate(m[2]), _rate(m[3])
    m = [find(rf"while on {s} shift will be paid for such shift at " + _P) for s in ("early morning", "afternoon", "night")]
    c = find(r"Casual employees.shiftworkers.penalty rates Early morning Afternoon Night Saturday Sunday Public holiday % of minimum hourly rate " + r" ".join([_P] * 6)) or [None] * 6
    if all(m) and "commencing between 2.00 am and 7.00 am" in t and "finishing after 6.00 pm and at or before midnight" in t and "finishing after midnight and at or before 8.30 am" in t:
        out["bands"] = [_band(lab, v[0], c[i]) for i, (lab, v) in enumerate(zip(("Shiftworker, starts 2am to 7am (whole shift)", "Shiftworker, ends after 6pm, by midnight (whole shift)",
                                                                                  "Shiftworker, ends after midnight, by 8.30am (whole shift)"), m))]
    return out, {}


def _cl_clubs(t, find):
    out = {}
    m = find(r"other than a maintenance and horticultural employee performing work on the following days .{0,120}?Monday to Friday Saturday Sunday Public holiday % of ordinary hourly rate "
             r"Full-time and part-time employees 100%? (\d+)%? (\d+)%? (\d+)%? Casual employees \(inclusive of the 25% casual loading\) (125)%? (\d+)%? (\d+)%? (\d+)%?")
    if m:
        out["sat"], out["sun"], out["ph"] = (_rate(m[i], m[i + 4]) for i in range(3))
    a = find(r"Monday to Friday, 7\.00 pm to midnight: \$(\d+\.\d\d) per hour")
    b = find(r"Monday to Friday, midnight to 7\.00 am: \$(\d+\.\d\d) per hour")
    if m and a and b and "Late and early work penalty applies to casual employees" in t:
        out["bands"] = [_band("Mon-Fri 7pm to midnight", 100.0, m[3], a[0]), _band("Mon-Fri midnight to 7am", 100.0, m[3], b[0])]
    # the clause doesn't say how the casual loading applies to overtime, so casual overtime is left out
    m = find(r"\(a\) Monday to Friday: " + _P + r" of the ordinary hourly rate of pay for the first (\d+) hours and " + _P + r" after \d+ hours; \(b\) between midnight Friday and midnight Saturday: "
             + _P + r" of the ordinary hourly rate of pay for the first (\d+) hours and " + _P + r" after \d+ hours; \(c\) between midnight Saturday and midnight Sunday: " + _P)
    p = find(r"\(d\) public holiday: " + _P + r" of the ordinary hourly rate of pay for all time worked")
    if m:
        out.update(ot1=_rate(m[0], hrs=int(m[1])), ot2=_rate(m[2]), otsat=_rate(m[3], hrs=int(m[4])), otsat2=_rate(m[5]), otsun=_rate(m[6]))
    if p:
        out["otph"] = _rate(p[0])
    return out, {}


def _cl_electrical(t, find):
    out = {}
    # the overtime clause covers everything outside ordinary hours except Sundays and public holidays, so Saturdays too
    r = r", except on Sundays and public holidays, the rates of pay will be " + _P + r" of the ordinary hourly rate for the first (\d+) hours and " + _P
    m, c = find(r"outside ordinary hours by a full-time or part-time employee" + r), find(r"outside ordinary hours by a casual employee" + r)
    if m and c and m[1] == c[1]:
        out.update(ot1=_rate(m[0], c[0], hrs=int(m[1])), ot2=_rate(m[2], c[2]))
    two = r"\(i\) for a full-time or part-time employee—" + _P + r" of the ordinary hourly rate; \(ii\) for a casual employee—" + _P
    for key, words in (("sun", r"Work done on Sundays must be paid at the following rates: "), ("ph", r"Work done on a public holiday must be paid at the following rates: ")):
        m = find(words + two)
        if m:
            out[key], out["ot" + key] = _rate(*m), _rate(*m)
    m = find(r"\(i\) for a full-time or part-time shiftworker, at " + _P + r" of the ordinary hourly rate; and \(ii\) for a casual shiftworker, at " + _P)
    if m:
        out["sat"] = _rate(*m)
    # casual shift rates: the award prints them in Schedule B.3.2, not in the shift clause
    c = find(r"Casual shiftworkers—ordinary and penalty rates .{0,330}? % of ordinary hourly rate \d " + r" ".join([_P] * 8)) or [None] * 8
    day = find(r"whilst on afternoon or night shift as defined in clause 2\.3 must be paid for such shift at " + _P)
    perm = find(r"employee on permanent night shift must, during such engagement, period or cycle, be paid " + _P)
    odd = find(r"does not continue for at least 5 successive afternoons or nights must be paid for such shift as follows: \(i\) for a full-time or part-time employee, at " + _P
               + r" of the ordinary hourly rate for the first (\d+) hours and " + _P)
    bands = []
    if day and "afternoon shift means any shift finishing after 6.00 pm and at or before midnight" in t and "night shift means any shift finishing after midnight and at or before 8.00 am" in t:
        bands.append(_band("Afternoon or night shift (ends after 6pm, by 8am)", day[0], c[0]))
    if perm:
        bands.append(_band("Permanent night shift", perm[0], c[3]))
    if odd:
        bands += [_band(f"Afternoon or night shift, fewer than 5 in a row, first {int(odd[1])} hours", odd[0], c[1]),
                  _band(f"Afternoon or night shift, fewer than 5 in a row, after {int(odd[1])} hours", odd[2], c[2])]
    if bands:
        out["bands"] = bands
    return out, {}


def _cl_construction(t, find):
    out = {}
    pairs = [find(r"where the relevant penalty rate is " + _P + r", the employee must be paid " + _P),
             find(r"must be paid " + _P + r" of the ordinary hourly rate prescribed for the employee’s classification; and \(b\) where the relevant penalty rate is " + _P
                  + r", the employee must be paid " + _P)]
    cas = {}
    if all(pairs):
        cas = {pairs[0][0]: pairs[0][1], pairs[1][1]: pairs[1][2]}
    m = find(r"Monday to Friday, must be paid for at the rate of " + _P + r" of the ordinary hourly rate for the first (\d+) hours and " + _P + r" thereafter")
    if m:
        out.update(ot1=_rate(m[0], cas.get(m[0]), hrs=int(m[1])), ot2=_rate(m[2], cas.get(m[2])))
    m = find(r"overtime worked on Saturday must be paid at " + _P + r" of the ordinary hourly rate for the first (\d+) hours and " + _P + r" thereafter")
    if m:
        out.update(otsat=_rate(m[0], cas.get(m[0]), hrs=int(m[1])), otsat2=_rate(m[2], cas.get(m[2])))
    m = find(r"All time worked on Sundays must be paid at " + _P)
    if m:
        out["sun"], out["otsun"] = (_rate(m[0], cas.get(m[0])) for _ in "ab")
    m = find(r"All work performed on public holidays, or substituted days or part-days, must be paid at " + _P)
    c = find(r"casual employee required to work on a public holiday prescribed by the NES must be paid " + _P)
    if m:
        out["ph"], out["otph"] = (_rate(m[0], c[0] if c else None) for _ in "ab")
    # the clauses don't say how the casual loading applies to shift rates, so casual shift rates are left out
    bands = []
    m = find(r"\(i\) afternoon, night and early morning shift—" + _P + r" of the ordinary hourly rate; \(ii\) morning and early afternoon shifts—" + _P)
    if m:
        bands += [_band("Building or engineering, 5 shifts Mon-Fri: afternoon, night or early (starts 1pm to 4.29am)", m[0]),
                  _band("Building or engineering, 5 shifts Mon-Fri: morning or early afternoon (starts 4.30am to 5.59am or 11am to 12.59pm)", m[1])]
        if not all(x in t for x in ("at or after 1.00 pm and before 3.00 pm", "at or after 3.00 pm and before 11.00 pm", "at or after 11.00 pm and before 4.30 am",
                                    "at or after 4.30 am and before 6.00 am", "on or after 11.00 am and before 1.00 pm")):
            bands = []
    m = find(r"whilst on afternoon or night shift other than on a Saturday, Sunday or holiday must be paid " + _P)
    if m:
        bands.append(_band("Civil construction: afternoon or night shift", m[0]))
    m = find(r"must, during such engagement, period or cycle be paid " + _P + r" of the ordinary hourly rate for all ordinary hours of work on night shift")
    if m:
        bands.append(_band("Civil construction: permanent night shift", m[0]))
    if bands:
        out["bands"] = bands
    return out, {}


def _cl_horticulture(t, find):
    out = {}
    c = find(r"in excess of 12 hours per engagement, 12 hours? in a single day or 304 ordinary hours over an eight week period will be paid at a rate of " + _P
             + r" of the employee’s ordinary hourly rate for his or her classification \(inclusive of the casual loading\)")
    m = find(r"The rate of pay for overtime on Monday to Saturday will be " + _P)
    if m:
        out["ot1"] = _rate(m[0], c[0] if c else None)  # one rate for every hour: no "hrs", no ot2
    m = find(r"overtime worked on a Sunday, except during harvest period, will be " + _P)
    if m:
        out["otsun"] = _rate(m[0], c[0] if c else None)
    m = find(r"All work performed on public holidays will be paid for at the rate of " + _P + r" of the ordinary hourly rate")
    c = find(r"public holiday \(both ordinary hours and any overtime\) will be paid at a rate of " + _P)
    if m:
        out["ph"], out["otph"] = (_rate(m[0], c[0] if c else None) for _ in "ab")
    # casual ordinary hours can fall on any day; weekend work by full-time and part-time staff is usually overtime
    day = find(r"any day of the week \(excluding public holidays\) between 5\.00 am and 8\.30 pm will be paid at the employee’s ordinary hourly rate for his or her classification plus a casual loading of (\d+)%")
    if day:
        out["sat"], out["sun"] = (_rate(None, 100 + day[0]) for _ in "ab")
    bands = []
    m = find(r"Shiftworkers whilst on afternoon and night shifts will be paid " + _P)
    if m and "afternoon shift means any shift finishing after 6.00 pm and at or before midnight" in t and "night shift means any shift finishing after midnight and at or before 8.00 am" in t:
        bands.append(_band("Shiftworker, Mon-Fri, ends after 6pm, by 8am", m[0]))
    m = find(r"between 8\.31 pm and 4\.59 am .{0,80}?will attract a loading of (\d+)% of the employee’s ordinary hourly rate for his or her classification \(in addition to the casual loading of (\d+)%\)")
    if m:
        bands.append(_band("Casual, any day, 8.31pm to 4.59am", None, 100 + m[0] + m[1]))
    if bands:
        out["bands"] = bands
    return out, {}


_CLAUSE_READERS = {"electrical": _cl_electrical, "construction": _cl_construction, "horticulture": _cl_horticulture, "schads": _cl_schads, "nurses": _cl_nurses, "aged-care": _cl_aged, "childcare": _cl_childcare,
                   "health-professionals": _cl_health, "storage": _cl_storage, "clubs": _cl_clubs}


def clause_penalties(slug: str, html: str) -> dict:
    """Penalty and overtime rates written into clauses, for awards without a plain rates table. Same shape as
    awards.penalty_multipliers: {"all": {...}, "streams": {name: overrides}}. Every number comes from the award's
    wording on this refresh; a clause whose wording no longer matches is left out rather than guessed."""
    reader = _CLAUSE_READERS.get(slug)
    if not reader:
        return {}
    t = _clause_text(html)

    def find(pat):
        m = re.search(pat, t)
        return [_pct_words(g) if g.strip().lower() in _WORD_PCT or re.match(r"^[\d.]+%?$", g) else (2.0 if g == "two" else g) for g in m.groups()] if m else None

    out, streams = reader(t, find)
    return {"all": out, "streams": streams} if out else {}


def _clause_text(html: str) -> str:
    # drop variation notes ("[25.2 substituted by PR723909 ppc 20Nov20]") and the stray spaces links leave behind
    t = re.sub(r"\s*\[[^\]]{0,300}\b(?:PR\d{6}|ppc)\b[^\]]{0,300}\]", "", _text(html))
    return re.sub(r"\s+([,.;)])", r"\1", re.sub(r"([(—])\s+", r"\1", t))


def ordinary_allowances(slug: str, html: str) -> list[dict]:
    """All-purpose allowances every worker under the award gets, which its "ordinary hourly rate" includes before any
    penalty is worked out: [{"lab": who or what for, "weekly": $ a week, "from": lowest grade it applies to}].
    Electrical: the entries add up (industry allowance, plus tools from grade 5). Construction: one entry per sector,
    never both. Empty when the wording changes."""
    if slug not in ("electrical", "construction"):
        return []
    t, usd = _clause_text(html), r"\$(\d+\.\d\d) per week"
    if slug == "electrical":
        m = re.search(r"\(a\) Industry allowance An all-purpose allowance of " + usd, t)
        tool = re.search(r"a tool allowance of " + usd + r" must be paid for all-purposes of the award to: \(i\) Electrical workers at grade (\d+) and beyond", t)
        return [{"lab": "industry allowance", "weekly": float(m[1]), "from": 1}, {"lab": "tool allowance", "weekly": float(tool[1]), "from": int(tool[2])}] if m and tool else []
    m = re.search(r"General building and construction industry, civil construction industry and metal and engineering construction industry—an allowance of " + usd
                  + r"; \(b\) Residential building and construction industry—an allowance of " + usd, t)
    return [{"lab": "general building, civil or engineering", "weekly": float(m[1]), "from": 1}, {"lab": "residential building", "weekly": float(m[2]), "from": 1}] if m else []
