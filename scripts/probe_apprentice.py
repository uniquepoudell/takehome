"""Dev helper: print parsed apprentice tables as JSON (one line per award)."""
import json, sys
from pathlib import Path
sys.path.insert(0, ".")
import awards, awardparse
raw = Path(sys.argv[1])
for code in awards.AWARDS:
    f = raw / f"{code}.html"
    if f.exists():
        print("APPR", json.dumps({"code": code, "apprentices": awardparse.apprentice_tables(f.read_text(encoding="utf-8", errors="replace"))}))
