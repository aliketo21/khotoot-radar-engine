"""Live repeated-execution test: run each collector twice in a row against the same store and record
whether the second run rewrote anything. Usage: python -m radar.reliability_live --out DIR SOURCE_ID ... | all"""
import argparse, hashlib, json, pathlib, time
from .sources import REGISTRY, PUBLIC_OK

def snapshot(out, sid):
    return {str(p.relative_to(out)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (out / "data" / sid).rglob("part.parquet")}

ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("sources", nargs="+")
a = ap.parse_args(); out = pathlib.Path(a.out)
ids = sorted(PUBLIC_OK) if a.sources == ["all"] else a.sources
report = []
for sid in ids:
    if sid not in PUBLIC_OK:
        print(f"SKIP {sid}: not public"); continue
    before = snapshot(out, sid)
    r1 = REGISTRY[sid](out).run(); mid = snapshot(out, sid)
    time.sleep(2)
    r2 = REGISTRY[sid](out).run(); after = snapshot(out, sid)
    row = {"source_id": sid,
           "run1": {k: r1[k] for k in ("status", "rows", "wall_s", "requests", "bytes_in", "error")},
           "run1_partitions_changed": len([k for k in mid if before.get(k) != mid[k]]),
           "run2": {k: r2[k] for k in ("status", "rows", "wall_s", "requests", "bytes_in", "error")},
           "run2_partitions_changed": len([k for k in after if mid.get(k) != after[k]]),
           "partitions_total": len(after),
           "idempotent": mid == after and r2["status"] in ("ok", "unchanged")}
    report.append(row); print(json.dumps(row, ensure_ascii=False))
p = out / "runs" / f"reliability-live-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}.json"
p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(report, indent=1, ensure_ascii=False))
print(json.dumps({"summary": f"{sum(r['idempotent'] for r in report)}/{len(report)} idempotent"}))
