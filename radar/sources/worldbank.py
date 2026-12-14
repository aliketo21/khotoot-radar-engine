import pandas as pd
import pandera as pa
from ..core import Collector, SourceMeta

INDICATORS = {
    "NY.GDP.MKTP.CD": "GDP (current US$)",
    "NY.GDP.PCAP.CD": "GDP per capita (current US$)",
    "NY.GDP.MKTP.KD.ZG": "GDP growth (annual %)",
    "FP.CPI.TOTL.ZG": "Inflation, consumer prices (annual %)",
    "NY.GDP.PETR.RT.ZS": "Oil rents (% of GDP)",
    "MS.MIL.XPND.GD.ZS": "Military expenditure (% of GDP) [origin: SIPRI]",
    "MS.MIL.XPND.CD": "Military expenditure (current USD) [origin: SIPRI]",
    "SP.POP.TOTL": "Population, total",
}

class WorldBankWDI(Collector):
    meta = SourceMeta("worldbank-wdi", "World Bank World Development Indicators",
                      "https://api.worldbank.org/v2/", "CC-BY-4.0", "attribution-required", "pending",
                      "The World Bank, World Development Indicators (CC BY 4.0). Military expenditure series originate from SIPRI.",
                      min_interval_s=0.5)
    key = ["indicator", "iso3", "year"]
    schema = pa.DataFrameSchema({
        "indicator": pa.Column(str), "iso3": pa.Column(str, pa.Check.str_length(3, 3)),
        "country": pa.Column(str), "year": pa.Column(int, pa.Check.in_range(1960, 2100)),
        "value": pa.Column(float, nullable=True)}, strict=False)

    def fetch(self):
        rows = []
        for ind in INDICATORS:
            page, pages = 1, 1
            while page <= pages:
                r = self.get(f"https://api.worldbank.org/v2/country/all/indicator/{ind}",
                             params={"format": "json", "per_page": 20000, "page": page, "date": "1960:2025"}).json()
                pages = r[0].get("pages", 1)
                for x in r[1] or []:
                    if x.get("countryiso3code"):
                        rows.append({"indicator": ind, "iso3": x["countryiso3code"], "country": x["country"]["value"],
                                     "year": int(x["date"]), "value": x["value"]})
                page += 1
        df = pd.DataFrame(rows)
        df["value"] = df["value"].astype(float)
        return df
