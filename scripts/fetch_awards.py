#!/usr/bin/env python3
"""Download modern award pages from the Fair Work award viewer (run in GitHub Actions).

Codes that fail get one more try after a pause (the viewer sometimes answers 403 for a
whole run); anything still missing falls back to the committed awards.json."""
import sys, time, urllib.request
from pathlib import Path

CODES = sys.argv[2:] or []
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)


def fetch(code: str) -> bool:
    url = f"https://awards.fairwork.gov.au/{code}.html"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; TakeHomeBot/1.0)"})
        data = urllib.request.urlopen(req, timeout=60).read()
        (out / f"{code}.html").write_bytes(data)
        print(code, len(data))
        return True
    except Exception as e:  # keep going
        print(code, "ERROR", e)
        return False
    finally:
        time.sleep(1)


failed = [c for c in CODES if not fetch(c)]
if failed and len(sys.argv) > 2:
    print(f"retrying {len(failed)} after a pause")
    time.sleep(90)
    failed = [c for c in failed if not fetch(c)]
print(f"fetch: {len(CODES) - len(failed)} of {len(CODES)} downloaded")
