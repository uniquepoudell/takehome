"""Dev helper: print parsed apprentice tables as JSON (one line per award), plus a readable check."""
import json, sys
from pathlib import Path
sys.path.insert(0, ".")
import awards, awardparse
raw = Path(sys.argv[1])
for code in awards.AWARDS:
    f = raw / f"{code}.html"
    if not f.exists():
        continue
    html = f.read_text(encoding="utf-8", errors="replace")
    for t, cap in awardparse.tables(html, wide=True):
        if "apprentic" in cap.lower() and len(t) >= 3:
            print("CAP", code, cap[-260:])
    ts = awardparse.apprentice_tables(html)
    for t in ts:
        print("CHK", code, t["title"], "|", t["base"], "|", t["columns"], "|", t["rows"][0]["pcts"], t["rows"][0]["hourly"])
    print("APPR", json.dumps({"code": code, "apprentices": ts}))
# rerun
