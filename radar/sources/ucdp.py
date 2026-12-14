import io, zipfile
import pandas as pd
from ..core import Collector, SourceMeta

CITE = ("UCDP (CC BY 4.0). Davies, Pettersson & Öberg (2026) Organized violence 1989-2025, Journal of Peace Research; "
        "Sundberg & Melander (2013). Data from UCDP / DEMSCORE.")

class UCDPBattleDeaths(Collector):
    meta = SourceMeta("ucdp-brd-conflict", "UCDP Battle-Related Deaths 26.1 (conflict level)",
                      "https://ucdp.uu.se/downloads/brd/ucdp-brd-conf-261-csv.zip", "CC-BY-4.0",
                      "attribution-required", "pending", CITE, min_interval_s=2)
    key = ["conflict_id", "year"]

    def fetch(self):
        z = zipfile.ZipFile(io.BytesIO(self.get_if_changed(self.meta.url, timeout=300).content))
        name = [n for n in z.namelist() if n.endswith(".csv")][0]
        df = pd.read_csv(z.open(name), low_memory=False)
        df.columns = [c.lower() for c in df.columns]
        df["year"] = df["year"].astype(int)
        return df


class UCDPGedCountryYear(Collector):
    """GED 26.1 aggregated to country-year x violence type (no event-level detail kept)."""
    meta = SourceMeta("ucdp-ged-country-year", "UCDP GED 26.1 aggregated to country-year",
                      "https://ucdp.uu.se/downloads/ged/ged261-csv.zip", "CC-BY-4.0",
                      "attribution-required", "pending", CITE, min_interval_s=2)
    key = ["country_id", "year", "type_of_violence"]

    def fetch(self):
        z = zipfile.ZipFile(io.BytesIO(self.get_if_changed(self.meta.url, timeout=600).content))
        name = [n for n in z.namelist() if n.endswith(".csv")][0]
        cols = ["country", "country_id", "year", "type_of_violence", "best", "low", "high"]
        df = pd.read_csv(z.open(name), usecols=cols, low_memory=False)
        g = (df.groupby(["country", "country_id", "year", "type_of_violence"], as_index=False)
               .agg(events=("best", "size"), deaths_best=("best", "sum"), deaths_low=("low", "sum"),
                    deaths_high=("high", "sum")))
        g["year"] = g["year"].astype(int)
        return g
