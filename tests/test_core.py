"""Offline tests: dedup, validation, partitioned write, unchanged-partition skip, provenance."""
import json, pathlib, tempfile
import pandas as pd, pandera as pa
from radar.core import Collector, SourceMeta

class Fake(Collector):
    meta = SourceMeta("fake", "Fake", "https://example.org", "CC0-1.0", "allowed", "pending", "Fake")
    key = ["k", "year"]
    schema = pa.DataFrameSchema({"year": pa.Column(int, pa.Check.ge(1900))}, strict=False)
    rows = [{"k": "a", "year": 2020, "v": 1}, {"k": "a", "year": 2020, "v": 1}, {"k": "b", "year": 2021, "v": 2}]
    def fetch(self): return pd.DataFrame(self.rows)

def test_pipeline():
    with tempfile.TemporaryDirectory() as d:
        out = pathlib.Path(d)
        r1 = Fake(out).run()
        assert r1["status"] == "ok" and r1["rows"] == 2 and r1["duplicates_removed"] == 1, r1
        assert len(r1["files"]) == 2
        prov = json.loads((out / "data/fake/year=2020/provenance.json").read_text())
        assert prov["licence"] == "CC0-1.0" and len(prov["sha256"]) == 64
        r2 = Fake(out).run()                      # unchanged -> no rewrite
        assert r2["files"] == [], r2
        Fake.rows = Fake.rows + [{"k": "c", "year": 2021, "v": 3}]
        r3 = Fake(out).run()                      # only 2021 partition rewritten
        assert r3["files"] == ["data/fake/year=2021/part.parquet"], r3
        Fake.rows = [{"k": "z", "year": 1800, "v": 0}]
        r4 = Fake(out).run()                      # schema violation is reported, not hidden
        assert r4["status"] == "error" and "SchemaError" in r4["error"], r4
    print("ok")

if __name__ == "__main__":
    test_pipeline()
