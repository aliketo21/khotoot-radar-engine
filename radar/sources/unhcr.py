import pandas as pd
import pandera as pa
from ..core import Collector, SourceMeta

class UNHCRPopulation(Collector):
    meta = SourceMeta("unhcr-population", "UNHCR Refugee Population Statistics (by country of origin)",
                      "https://api.unhcr.org/population/v1/population/", "CC-BY-4.0", "attribution-required",
                      "pending", "UNHCR Refugee Population Statistics Database (CC BY 4.0), https://www.unhcr.org/terms-use-datasets",
                      min_interval_s=0.5)
    key = ["year", "coo_iso"]
    schema = pa.DataFrameSchema({"year": pa.Column(int, pa.Check.in_range(1951, 2100)),
                                 "coo_iso": pa.Column(str)}, strict=False)

    def fetch(self):
        items, page, maxp = [], 1, 1
        while page <= maxp:
            r = self.get(self.meta.url, params={"limit": 10000, "page": page, "yearFrom": 1951,
                                                "yearTo": 2025, "coo_all": "true"}).json()
            maxp = int(r.get("maxPages", 1))
            items += r.get("items", [])
            page += 1
        df = pd.DataFrame(items)
        keep = [c for c in ["year", "coo_iso", "coo_name", "refugees", "asylum_seekers", "idps", "oip",
                            "stateless", "ooc", "hst", "returned_refugees", "returned_idps"] if c in df]
        df = df[keep].copy()
        df["year"] = df["year"].astype(int)
        for c in keep[3:]:
            df[c] = pd.to_numeric(df[c].replace("-", None), errors="coerce")
        return df
