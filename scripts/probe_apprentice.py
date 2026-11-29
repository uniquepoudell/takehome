"""Dev helper: print apprentice tables from downloaded award pages."""
import sys
from pathlib import Path
sys.path.insert(0, ".")
import awards, awardparse
raw = Path(sys.argv[1])
for code, (slug, *_r) in awards.AWARDS.items():
    f = raw / f"{code}.html"
    if not f.exists():
        print("##", slug, "MISSING"); continue
    n = 0
    for t, cap in awardparse.tables(f.read_text(encoding="utf-8", errors="replace"), captions=True):
        txt = (cap + " " + " ".join(t[0] if t else [])).lower()
        if "apprentic" not in txt or len(t) < 2:
            continue
        n += 1
        print(f"## {slug} | CAP: {cap[-160:]}")
        for r in t[:9]:
            print("   ", " | ".join(c[:45] for c in r)[:230])
        if n >= 4:
            break
    if not n:
        print("##", slug, "no apprentice tables")
