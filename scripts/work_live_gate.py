"""Read-only check of the actual deployed dashboard before enabling delivery."""
import hashlib
import time
from pathlib import Path

import requests

BASE = "https://updates.legal-gpt.com/"
FILES = ("data/legal_updates_manifest.json", "data/archive/preview.json", "data/legal_updates.json")


def matches(path, get=requests.get):
    expected = hashlib.sha256((Path("docs") / path).read_bytes()).hexdigest()
    with get(BASE + path, params={"v": expected[:16]}, timeout=(8, 50),
             stream=True, allow_redirects=False) as response:
        if response.status_code != 200:
            return False
        actual = hashlib.sha256()
        for chunk in response.iter_content(131072):
            actual.update(chunk)
        return actual.hexdigest() == expected


def main():
    for attempt in range(25):
        try:
            if all(matches(f) for f in FILES):
                print("Live manifest, preview and canonical public data match this release")
                return
        except requests.RequestException as exc:
            print("Live data unavailable:", type(exc).__name__)
        if attempt < 24:
            time.sleep(25)
    raise SystemExit("Public data not confirmed. No digest sent. Check Pages and pending delivery.")


if __name__ == "__main__":
    main()
