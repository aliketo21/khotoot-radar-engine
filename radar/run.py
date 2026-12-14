"""Usage: python -m radar.run --out DIR [--public-only] SOURCE_ID ... | all"""
import argparse, json, pathlib, sys
from .sources import REGISTRY, PUBLIC_OK

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--public-only", action="store_true", help="refuse non-public / non-redistributable sources")
ap.add_argument("sources", nargs="+")
a = ap.parse_args()
ids = list(REGISTRY) if a.sources == ["all"] else a.sources
reports = []
for sid in ids:
    if a.public_only and sid not in PUBLIC_OK:
        print(f"SKIP {sid}: not allowed in public engine"); continue
    rep = REGISTRY[sid](pathlib.Path(a.out)).run()
    reports.append(rep)
    print(json.dumps({k: rep[k] for k in ("source_id", "status", "rows", "duplicates_removed", "wall_s", "cpu_s",
                                           "max_rss_mb", "requests", "bytes_in", "error")}, ensure_ascii=False))
sys.exit(0)
