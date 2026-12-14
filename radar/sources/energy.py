import pandas as pd
from ..core import Collector, SourceMeta

URL = "https://storage.googleapis.com/emb-prod-bkt-publicdata/public-downloads/yearly_full_release_long_format.csv"

class EmberYearly(Collector):
    """Ember yearly electricity data (bulk CSV, CC BY 4.0). API needs a key, so the bulk file is used."""
    meta = SourceMeta("ember-yearly", "Ember Yearly Electricity Data (bulk CSV)", URL, "CC-BY-4.0",
                      "attribution-required", "pending", "Ember, Yearly Electricity Data (CC BY 4.0), https://ember-energy.org/",
                      min_interval_s=1)
    key = ["iso3", "year", "category", "subcategory", "variable", "unit"]

    def fetch(self):
        r = self.get(URL, timeout=300)
        from io import StringIO
        df = pd.read_csv(StringIO(r.text), low_memory=False)
        df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]
        df = df.rename(columns={"iso_3_code": "iso3", "area": "area"})
        df = df[df["area_type"].str.contains("Country", na=False)]
        df = df[df["category"].isin(["Electricity generation", "Electricity demand", "Power sector emissions"])]
        keep = ["area", "iso3", "year", "continent", "category", "subcategory", "variable", "unit", "value"]
        df = df[[c for c in keep if c in df]].copy()
        df["year"] = df["year"].astype(int)
        df["iso3"] = df["iso3"].fillna("UNK")
        return df
