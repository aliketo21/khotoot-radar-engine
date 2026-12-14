import io
import pandas as pd
from ..core import Collector, SourceMeta

# Ember's bulk URL returned an error page and its API needs a key (Phase 04 finding).
# Free alternative: Our World in Data energy dataset (CC BY 4.0), whose electricity-mix series come from
# Ember and the Energy Institute; served from GitHub, so it is reachable from Actions and agent sessions.
URL = "https://raw.githubusercontent.com/owid/energy-data/master/owid-energy-data.csv"
COLS = ["country", "year", "iso_code", "electricity_generation", "per_capita_electricity", "gas_share_elec",
        "oil_share_elec", "coal_share_elec", "hydro_share_elec", "nuclear_share_elec", "solar_share_elec",
        "wind_share_elec", "renewables_share_elec", "fossil_share_elec", "oil_production", "gas_production"]

class EmberYearly(Collector):
    meta = SourceMeta("owid-energy", "Our World in Data energy dataset (electricity mix from Ember / Energy Institute)",
                      URL, "CC-BY-4.0", "attribution-required", "pending",
                      "Our World in Data energy dataset (CC BY 4.0), based on Ember and the Energy Institute Statistical Review of World Energy",
                      min_interval_s=1)
    key = ["iso3", "year"]

    def fetch(self):
        df = pd.read_csv(io.StringIO(self.get_if_changed(URL, timeout=300).text), low_memory=False)
        df = df[[c for c in COLS if c in df]].rename(columns={"iso_code": "iso3"})
        df = df[df["iso3"].notna() & ~df["iso3"].astype(str).str.startswith("OWID")]
        df["year"] = df["year"].astype(int)
        return df[df["year"] >= 1965]
