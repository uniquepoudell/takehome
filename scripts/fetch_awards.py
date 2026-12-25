#!/usr/bin/env python3
"""Download modern award pages from the Fair Work award viewer (run in GitHub Actions).

Codes that fail get one more try after a pause. If the viewer refuses us (HTTP 403 or 429)
REFUSALS times in a row, stop asking until the next scheduled run: repeating the request
only adds load to a site that has said no. Anything missing falls back to the committed
awards.json, which shows the date its rates were last checked."""
import sys, time, urllib.error, urllib.request
from pathlib import Path

REFUSALS = 3


def fetch(code: str, out: Path) -> str:
    """"ok", "refused" (403/429) or "failed"."""
    url = f"https://awards.fairwork.gov.au/{code}.html"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; TakeHomeBot/1.0)"})
        data = urllib.request.urlopen(req, timeout=60).read()
        (out / f"{code}.html").write_bytes(data)
        print(code, len(data))
        return "ok"
    except urllib.error.HTTPError as e:
        print(code, "ERROR", e)
        return "refused" if e.code in (403, 429) else "failed"
    except Exception as e:  # keep going
        print(code, "ERROR", e)
        return "failed"


def fetch_all(codes, out: Path, get=fetch, sleep=time.sleep) -> list:
    """Try every code, then the failed ones once more after a pause. Returns the codes still missing."""
    todo = list(codes)
    for attempt in range(2):
        if attempt:
            print(f"retrying {len(todo)} after a pause")
            sleep(90)
        missing, streak = [], 0
        for i, code in enumerate(todo):
            res = get(code, out)
            if res != "ok":
                missing.append(code)
            streak = streak + 1 if res == "refused" else 0
            if streak == REFUSALS:
                print(f"award viewer refused {REFUSALS} requests in a row: stopping until the next run")
                return missing + todo[i + 1:]
            sleep(1)
        todo = missing
        if not todo:
            break
    return todo


if __name__ == "__main__":
    folder, wanted = Path(sys.argv[1]), sys.argv[2:]
    folder.mkdir(parents=True, exist_ok=True)
    left = fetch_all(wanted, folder)
    print(f"fetch: {len(wanted) - len(left)} of {len(wanted)} downloaded")
