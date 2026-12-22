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
