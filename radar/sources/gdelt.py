import datetime as dt
import pandas as pd
from ..core import Collector, SourceMeta

# Aggregate media-attention signals only (counts of matching articles), no article text.
QUERIES = {
    "iraq_water": '(Iraq OR العراق) (drought OR "water crisis" OR جفاف OR "أزمة المياه")',
    "iraq_elections": '(Iraq OR العراق) (election OR انتخابات)',
    "iraq_oil": '(Iraq OR العراق) (oil OR نفط) (export OR صادرات)',
}

class GdeltTimeline(Collector):
    meta = SourceMeta("gdelt-doc-timeline", "GDELT DOC 2.0 timeline volume (aggregate media attention)",
                      "https://api.gdeltproject.org/api/v2/doc/doc", "GDELT terms (unrestricted with citation)",
                      "attribution-required", "pending", "The GDELT Project, https://www.gdeltproject.org/",
                      min_interval_s=12.0)  # GDELT asks for ~1 request / 5 s
    key = ["query_id", "date"]
    merge_existing = True   # incremental: only recent days are re-fetched and merged into stored history

    def fetch(self):
        rows, failed = [], {}
        end = dt.datetime.utcnow().strftime("%Y%m%d%H%M%S")
        last = self.state.get("last_date", {})
        for qid, q in QUERIES.items():
            # first run: full history since 2017; later runs: last stored date minus 7 days (late corrections)
            start = (dt.datetime.strptime(last[qid], "%Y%m%d") - dt.timedelta(days=7)).strftime("%Y%m%d000000") \
                if qid in last else "20170101000000"
            try:
                r = self.get(self.meta.url, params={"query": q, "mode": "timelinevolraw", "format": "json",
                                                    "startdatetime": start, "enddatetime": end,
                                                    "timelinesmooth": 0}, tries=3, timeout=120).json()
            except Exception as e:           # GDELT throttles shared cloud IPs: skip this query, keep its history
                failed[qid] = f"{type(e).__name__}: {e}"[:120]; continue
            for series in r.get("timeline", []):
                for p in series.get("data", []):
                    rows.append({"query_id": qid, "query": q, "series": series.get("series"),
                                 "date": p["date"][:8], "value": p.get("value"), "norm": p.get("norm")})
        self.state["failed_queries"] = failed
        if not rows:
            raise RuntimeError(f"all GDELT queries failed: {failed}")
        df = pd.DataFrame(rows)
        for qid, g in df.groupby("query_id"):
            last[qid] = g["date"].max()
        self.state["last_date"] = last
        df["year"] = df["date"].str[:4].astype(int)
        return df
