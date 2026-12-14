import io, zipfile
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
    # Phase 05 expansion: trade, finance, governance-adjacent, technology, social and demographic indicators
    "NE.EXP.GNFS.ZS": "Exports of goods and services (% of GDP)",
    "NE.IMP.GNFS.ZS": "Imports of goods and services (% of GDP)",
    "BX.KLT.DINV.WD.GD.ZS": "Foreign direct investment, net inflows (% of GDP)",
    "BX.TRF.PWKR.DT.GD.ZS": "Personal remittances, received (% of GDP)",
    "GC.DOD.TOTL.GD.ZS": "Central government debt, total (% of GDP)",
    "SL.UEM.TOTL.ZS": "Unemployment, total (% of labour force, ILO estimate)",
    "SL.UEM.1524.ZS": "Youth unemployment (% of labour force 15-24, ILO estimate)",
    "SP.DYN.LE00.IN": "Life expectancy at birth (years)",
    "SP.URB.TOTL.IN.ZS": "Urban population (% of total)",
    "SP.POP.0014.TO.ZS": "Population ages 0-14 (% of total)",
    "IT.NET.USER.ZS": "Individuals using the Internet (% of population)",
    "GB.XPD.RSDV.GD.ZS": "Research and development expenditure (% of GDP)",
    "EG.ELC.ACCS.ZS": "Access to electricity (% of population)",
    "ER.H2O.FWST.ZS": "Level of water stress (freshwater withdrawal as % of available resources)",
    "SE.SEC.ENRR": "School enrolment, secondary (% gross)",
}

class WorldBankWDI(Collector):
    meta = SourceMeta("worldbank-wdi", "World Bank World Development Indicators",
                      "https://api.worldbank.org/v2/", "CC-BY-4.0", "attribution-required", "pending",
                      "The World Bank, World Development Indicators (CC BY 4.0). Military expenditure series originate from SIPRI.",
                      min_interval_s=1.0)
    key = ["indicator", "iso3", "year"]
    schema = pa.DataFrameSchema({
        "indicator": pa.Column(str), "iso3": pa.Column(str, pa.Check.str_length(3, 3)),
        "country": pa.Column(str), "year": pa.Column(int, pa.Check.in_range(1960, 2100)),
        "value": pa.Column(float, nullable=True)}, strict=False)

    def fetch(self):
        # Primary: the WDI bulk CSV per indicator (one request each). The paged JSON API returned HTTP 502
        # to GitHub Actions in two pilot runs (per_page 20000 and 1000), so it is kept only as a fallback.
        frames = []
        for ind in INDICATORS:
            try:
                frames.append(self._bulk(ind))
            except Exception as e:
                print(f"worldbank bulk failed for {ind}: {type(e).__name__}; trying JSON API")
                frames.append(self._api(ind))
        df = pd.concat(frames, ignore_index=True)
        df["value"] = df["value"].astype(float)
        return df

    def _bulk(self, ind):
        r = self.get(f"https://api.worldbank.org/v2/en/indicator/{ind}", params={"downloadformat": "csv"}, timeout=120)
        z = zipfile.ZipFile(io.BytesIO(r.content))
        name = next(n for n in z.namelist() if n.startswith("API_"))
        w = pd.read_csv(z.open(name), skiprows=4)
        years = [c for c in w.columns if str(c).isdigit()]
        d = w.melt(id_vars=["Country Name", "Country Code"], value_vars=years, var_name="year", value_name="value")
        d = d.rename(columns={"Country Name": "country", "Country Code": "iso3"})
        d["indicator"] = ind; d["year"] = d["year"].astype(int)
        return d[d["year"] <= 2025][["indicator", "iso3", "country", "year", "value"]]

    def _api(self, ind):
        rows, page, pages = [], 1, 1
        while page <= pages:
            r = self.get(f"https://api.worldbank.org/v2/country/all/indicator/{ind}",
                         params={"format": "json", "per_page": 1000, "page": page, "date": "1960:2025"}).json()
            pages = r[0].get("pages", 1)
            for x in r[1] or []:
                if x.get("countryiso3code"):
                    rows.append({"indicator": ind, "iso3": x["countryiso3code"], "country": x["country"]["value"],
                                 "year": int(x["date"]), "value": x["value"]})
            page += 1
        return pd.DataFrame(rows)
