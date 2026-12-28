"""Prepare small, version-specific Work reading packets, independently of publication."""
from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import work_editions as w

FOLDER = w.DATA / "work_research"


def save(path, value):
    text = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def prepare(queue, cache, today, folder=FOLDER):
    import official_source_evidence as source
    rows = w.index(queue)
    if not all(w.ID.fullmatch(i) for i in rows):
        raise ValueError("invalid queue id")
    folder.mkdir(parents=True, exist_ok=True)
    for path in folder.glob("raw-*.json"):
        if w.ID.fullmatch(path.stem) and path.stem not in rows:
            path.unlink()
    laws, web = [], []
    for i, row in rows.items():
        path = folder / (i + ".json")
        packet = w.read(path) if path.exists() else {}
        if packet.get("record") != row:
            packet = {"record": row}
        if row["source_type"] == "law_api":
            if (packet.get("law", {}).get("status") != "ready"
                    and packet.get("attempt") != today):
                laws.append(i)
        elif source.safe_official_url(row["source_url"]):
            if source.eligible_cached(row, cache.get(i)):
                packet["documents"] = cache[i]["documents"]
            elif not packet.get("documents") and packet.get("attempt") != today:
                web.append(i)
        save(path, packet)
    return laws, web


def main():
    import official_source_evidence as source
    if not w.QUEUE.exists():
        return
    rows = w.read(w.QUEUE)["items"]
    today = datetime.now(w.JST).date().isoformat()
    laws, web = prepare(rows, w.read(source.CACHE_PATH), today)
    print(f"Work reading packets {len(rows)}, law requests {len(laws)}, web requests {len(web)}")
    if laws:
        with tempfile.TemporaryDirectory() as tmp:
            try:
                subprocess.run([sys.executable, "scripts/explainer_evidence.py", "--dir", tmp,
                                "build", "--seeds", ",".join(laws[:45]), "--max-api-calls", "160"],
                               check=True, timeout=240)
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                print("::warning::Partial law evidence, retain completed work only")
            for path in Path(tmp).glob("raw-*.json"):
                if path.stem in laws:
                    dest = FOLDER / path.name
                    packet = w.read(dest)
                    packet.update(law=w.read(path), attempt=today)
                    save(dest, packet)
    for i in web[:60]:
        dest = FOLDER / (i + ".json")
        packet = w.read(dest)
        row = packet["record"]
        try:
            docs = source.gather(row["source_url"])
            if docs and source.related_to_title(row["title_ja"], docs):
                packet["documents"] = docs
        except (source.requests.RequestException, ValueError, OSError) as exc:
            print(f"{i}: {type(exc).__name__}")
        packet["attempt"] = today
        save(dest, packet)


if __name__ == "__main__":
    main()
