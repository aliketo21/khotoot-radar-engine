"""Phase 05 offline reliability tests (no network). Each test prints PASS/FAIL and a short reason;
results go to stdout as JSON lines so the workflow can archive them as evidence.
Covers: same-day idempotence, timestamps not rewriting history, rate-limit handling (429 + Retry-After),
5xx retry then give-up without overwriting, malformed payloads, missing columns, null keys,
schema violations, partial retrievals (shrink guard), empty results, provenance."""
import json, pathlib, sys, tempfile, time
import pandas as pd, pandera as pa, requests
from requests.adapters import BaseAdapter
from radar.core import Collector, SourceMeta

class Scripted(BaseAdapter):
    """Returns pre-scripted responses: list of (status, body, headers)."""
    def __init__(self, script):
        super().__init__(); self.script = list(script); self.calls = 0
    def send(self, request, **kw):
        status, body, headers = self.script[min(self.calls, len(self.script) - 1)]
        self.calls += 1
        r = requests.Response(); r.status_code = status; r._content = body.encode(); r.url = request.url
        r.headers.update(headers or {}); r.request = request
        return r
    def close(self): pass

GOOD = [{"k": "a", "year": y, "v": float(y)} for y in range(2000, 2010)] + \
       [{"k": "b", "year": y, "v": float(y) * 2} for y in range(2000, 2010)]

class Api(Collector):
    meta = SourceMeta("rel-test", "Reliability test", "https://example.test/api", "CC0-1.0", "allowed", "pending", "test",
                      min_interval_s=0)
    key = ["k", "year"]
    schema = pa.DataFrameSchema({"year": pa.Column(int, pa.Check.in_range(1900, 2100)),
                                 "v": pa.Column(float, nullable=True)}, strict=False)
    def fetch(self):
        return pd.DataFrame(self.get(self.meta.url, tries=3, timeout=5).json())

def make(out, script):
    c = Api(out); ad = Scripted(script); c.http.mount("https://", ad); return c, ad

def hashes(out):
    return {str(p.relative_to(out)): (p.read_bytes(), p.stat().st_mtime_ns)
            for p in (out / "data").rglob("part.parquet")}

results = []
def check(name, cond, detail):
    results.append({"test": name, "pass": bool(cond), "detail": detail}); print(json.dumps(results[-1]))

with tempfile.TemporaryDirectory() as d:
    out = pathlib.Path(d)
    ok = (200, json.dumps(GOOD), {})
    c, _ = make(out, [ok]); r1 = c.run()
    check("baseline write", r1["status"] == "ok" and len(r1["files"]) == 10, f"{r1['status']} files={len(r1['files'])}")
    prov = json.loads((out / "data/rel-test/year=2005/provenance.json").read_text())
    check("provenance sidecar", all(k in prov for k in ("sha256", "rows", "licence", "citation", "retrieved_at", "source_url")),
          sorted(prov))
    before = hashes(out); time.sleep(1.1)
    c, _ = make(out, [ok]); r2 = c.run()          # same day, new retrieval timestamp
    after = hashes(out)
    check("same-day idempotence (no partition rewritten)", r2["files"] == [] and before == after,
          f"rewritten={r2['files']}")
    prov2 = json.loads((out / "data/rel-test/year=2005/provenance.json").read_text())
    check("retrieval timestamp does not rewrite history", prov2 == prov, "provenance unchanged on identical data")

    changed = [dict(x) for x in GOOD]; changed[-1]["v"] = 999.0
    c, _ = make(out, [(200, json.dumps(changed), {})]); r3 = c.run()
    check("incremental update touches only changed partition", r3["files"] == ["data/rel-test/year=2009/part.parquet"],
          r3["files"])

    snap = hashes(out)
    c, ad = make(out, [(429, "slow down", {"Retry-After": "1"}), (200, json.dumps(changed), {})])
    t = time.time(); r = c.run(); waited = time.time() - t
    check("rate limit: 429 honoured with Retry-After then success", r["status"] == "ok" and ad.calls == 2 and waited >= 1,
          f"calls={ad.calls} waited={waited:.1f}s errors={r['errors']}")

    c, ad = make(out, [(503, "down", {"Retry-After": "0"})] * 3); r = c.run()
    check("5xx: retries then fails, history intact", r["status"] == "error" and ad.calls == 3 and hashes(out) == snap,
          f"calls={ad.calls} err={r['error'][:60]}")

    c, _ = make(out, [(404, "nope", {})]); r = c.run()
    check("4xx fails fast without retry, history intact", r["status"] == "error" and hashes(out) == snap, r["error"][:60])

    c, _ = make(out, [(200, "<html>maintenance</html>", {})]); r = c.run()
    check("malformed payload refused", r["status"] == "error" and hashes(out) == snap, r["error"][:60])

    c, _ = make(out, [(200, "[]", {})]); r = c.run()
    check("empty result refused", r["status"] == "error" and "empty" in r["error"] and hashes(out) == snap, r["error"][:60])

    nokey = [{"year": 2001, "v": 1.0}]
    c, _ = make(out, [(200, json.dumps(nokey), {})]); r = c.run()
    check("missing key column refused", r["status"] == "error" and hashes(out) == snap, r["error"][:60])

    nullkey = [dict(x) for x in changed]; nullkey[0]["k"] = None
    c, _ = make(out, [(200, json.dumps(nullkey), {})]); r = c.run()
    check("null key values refused", r["status"] == "error" and hashes(out) == snap, r["error"][:60])

    bad = [dict(x) for x in changed]; bad[0]["year"] = 1700
    c, _ = make(out, [(200, json.dumps(bad), {})]); r = c.run()
    check("schema violation refused", r["status"] == "error" and "SchemaError" in r["error"] and hashes(out) == snap,
          r["error"][:60])

    partial = [x for x in changed if x["k"] == "a"]          # half the rows missing in every partition
    c, _ = make(out, [(200, json.dumps(partial), {})]); r = c.run()
    check("partial retrieval cannot overwrite history (shrink guard)",
          r["status"] == "partial" and len(r["guarded_partitions"]) == 10 and hashes(out) == snap,
          f"status={r['status']} guarded={len(r['guarded_partitions'])}")

    c, _ = make(out, [(200, json.dumps(partial), {})]); c.allow_shrink = True; r = c.run()
    check("deliberate correction possible with allow_shrink", r["status"] == "ok" and len(r["files"]) == 10, len(r["files"]))

class Bulk(Api):
    meta = SourceMeta("rel-bulk", "Bulk test", "https://example.test/bulk.json", "CC0-1.0", "allowed", "pending", "t",
                      min_interval_s=0)
    def fetch(self):
        return pd.DataFrame(self.get_if_changed(self.meta.url, timeout=5).json())

with tempfile.TemporaryDirectory() as d:
    out = pathlib.Path(d)
    def mk(script):
        c = Bulk(out); ad = Scripted(script); c.http.mount("https://", ad); return c, ad
    c, _ = mk([(200, json.dumps(GOOD), {"ETag": '"v1"'})]); r = c.run()
    c, ad = mk([(304, "", {})]); r2 = c.run()
    check("unchanged bulk file not re-downloaded (ETag -> 304)", r2["status"] == "unchanged" and ad.calls == 1, r2["error"])
    c, _ = mk([(200, json.dumps(GOOD), {})]); c.state["validators"] = {}; c.state.pop("validators")
    c, ad = mk([(200, json.dumps(GOOD), {})]); r3 = c.run()
    check("unchanged content without validators detected by hash", r3["status"] == "unchanged", r3["error"])

class Incr(Api):
    meta = SourceMeta("rel-incr", "Incremental test", "https://example.test/recent.json", "CC0-1.0", "allowed", "pending",
                      "t", min_interval_s=0)
    merge_existing = True

with tempfile.TemporaryDirectory() as d:
    out = pathlib.Path(d)
    def mk(rows):
        c = Incr(out); c.http.mount("https://", Scripted([(200, json.dumps(rows), {})])); return c
    mk(GOOD).run()
    recent = [{"k": "a", "year": 2009, "v": 2009.0}, {"k": "c", "year": 2009, "v": 1.0}]   # only last period + one new row
    r = mk(recent).run()
    import pyarrow.parquet as pq
    n2009 = pq.ParquetFile(out / "data/rel-incr/year=2009/part.parquet").read().num_rows
    n2000 = pq.ParquetFile(out / "data/rel-incr/year=2000/part.parquet").read().num_rows
    check("incremental fetch merges into history (no loss)", r["status"] == "ok" and n2009 == 3 and n2000 == 2,
          f"2009 rows={n2009} (was 2, +1 new), 2000 rows={n2000} untouched")

passed = sum(x["pass"] for x in results)
print(json.dumps({"summary": f"{passed}/{len(results)} passed"}))
sys.exit(0 if passed == len(results) else 1)
