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

    def fetch(self):
        rows = []
        end = dt.datetime.utcnow().strftime("%Y%m%d%H%M%S")
        for qid, q in QUERIES.items():
            r = self.get(self.meta.url, params={"query": q, "mode": "timelinevolraw", "format": "json",
                                                "startdatetime": "20170101000000", "enddatetime": end,
                                                "timelinesmooth": 0}, tries=6, timeout=120).json()
            for series in r.get("timeline", []):
                for p in series.get("data", []):
                    rows.append({"query_id": qid, "query": q, "series": series.get("series"),
                                 "date": p["date"][:8], "value": p.get("value"), "norm": p.get("norm")})
        df = pd.DataFrame(rows)
        df["year"] = df["date"].str[:4].astype(int)
        return df
