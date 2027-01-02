"""Read-only check of the actual deployed dashboard before enabling delivery."""
import argparse
import hashlib
import json
import time
from pathlib import Path

import requests

from build_public_archives import PREVIEW_NAME, build_archive_payload, load_items

BASE = "https://updates.legal-gpt.com/"
MANIFEST = "data/legal_updates_manifest.json"
CANONICAL = "data/legal_updates.json"


def release_files(root=Path("docs")):
    """Check the dashboard's first load against the canonical release offline."""
    expected, shards = build_archive_payload(load_items(root / CANONICAL))
    if not expected["latest_period"] or json.loads((root / MANIFEST).read_text(encoding="utf-8")) != expected:
        raise ValueError("Empty or inconsistent archive manifest")

    # Small latest periods are served in full, without a preview.
    name = PREVIEW_NAME if "preview" in expected else expected["latest_period"]
    archive = f"data/archive/{name}.json"
    if load_items(root / archive) != shards[name]:
        raise ValueError(f"Archive mismatch: {archive}")
    return MANIFEST, archive, CANONICAL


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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-only", action="store_true", help="Validate build output offline")
    args = parser.parse_args(argv)
    files = release_files()
    if args.local_only:
        print("Verified local release:", *files)
        return

    for attempt in range(25):
        try:
            if all(matches(f) for f in files):
                print("Live data match this release:", *files)
                return
        except requests.RequestException as exc:
            print("Live data unavailable:", type(exc).__name__)
        if attempt < 24:
            time.sleep(25)
    raise SystemExit("Public data not confirmed. No digest sent. Check Pages and pending delivery.")


if __name__ == "__main__":
    main()
