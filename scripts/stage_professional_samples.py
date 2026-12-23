"""Stage only the hash-pinned 2026-11-30 review samples. Offline; no activation."""
import argparse
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
FILES={
 "daily-en.html":(66160,"aae9a749801c0b397b8f820809a8f596edffa74be71eecfecd3c69e1a1062aed"),
 "daily-ja.html":(60457,"b4f0cb35d3e0cdc8261afa6c629cd6c313f49e2410c3fb147493804e86146f5d"),
 "daily-zh-Hans.html":(45609,"62e6f71557638a2bad43a1fd9fcf4c141169fccd84aba14c8fe9f976420fb399"),
 "jlrw-2026-10-all-action-register.xlsx":(503804,"df1032f72dc53a1e1c0d6d1cde1613a9804ee90be2ca44824f1f3b2b615d5bae"),
 "jlrw-2026-10-all-briefing.pdf":(20121,"99f264eadae78ca964307ca9bfeec2af0be71e2a88e450491afd715350957d6d"),
}
def verify(source):
    source=source.resolve(strict=True)
    payload={}
    for name,(size,digest) in FILES.items():
        path=source/name
        if path.is_symlink() or not path.is_file():
            raise ValueError("missing/unsafe sample")
        value=path.read_bytes()
        if len(value)!=size or hashlib.sha256(value).hexdigest()!=digest:
            raise ValueError("sample hash mismatch: "+name)
        payload[name]=value
    return payload
def stage(source,destination,apply=False):
    payload=verify(source)
    index={"schema_version":1,"snapshot":"2026-11-30","report_month":"2026-10",
           "review_commit":"f37182fc538af6fa1d93c2396dcff4a9b233f5dc","files":list(FILES),
           "sha256":{name:digest for name,(_,digest) in FILES.items()}}
    if not apply:
        return index
    if destination.exists() or destination.is_symlink():
        raise ValueError("destination exists; never overwrite reviewed samples")
    if not destination.parent.is_dir():
        raise ValueError("destination parent missing")
    tmp=Path(tempfile.mkdtemp(prefix=".sample-stage-",dir=destination.parent))
    try:
        for name,data in payload.items():
            (tmp/name).write_bytes(data)
        (tmp/"sample-index.json").write_text(json.dumps(index,indent=2)+"\n",encoding="utf-8")
        os.rename(tmp,destination)
    finally:
        if tmp.exists(): shutil.rmtree(tmp)
    return index
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--stage",action="store_true",help="Copy to candidate docs only; does not enable or publish")
    args=parser.parse_args()
    config=(ROOT/"docs/alerts-config.js").read_text(encoding="utf-8")
    if "professionalEnabled: false" not in config:
        parser.error("staging requires disabled storefront")
    index=stage(args.source,ROOT/"docs/professional/samples",args.stage)
    print(json.dumps({"mode":"staged" if args.stage else "verified-only",**index}))
if __name__=="__main__":main()
