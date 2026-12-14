import io
import pandas as pd
from ..core import Collector, SourceMeta

URL = "https://www.sipri.org/sites/default/files/SIPRI-Milex-data-1949-2025_v1.2.xlsx"

class SipriMilex(Collector):
    """INTERNAL ONLY. SIPRI terms: non-commercial fair use <10% of a dataset; charts/news use with credit
    allowed; commercial (incl. ad-revenue websites) needs a licence. Never run in the public engine."""
    meta = SourceMeta("sipri-milex", "SIPRI Military Expenditure Database 1949-2025 v1.2", URL,
                      "SIPRI terms and conditions", "internal-only", "internal-only",
                      "Information from the Stockholm International Peace Research Institute (SIPRI), https://www.sipri.org/databases/milex",
                      classification="internal", min_interval_s=1)
    key = ["sheet", "country", "year"]

    SHEETS = {"Constant (2024) US$": "usd_m_constant_2024", "Share of GDP": "share_gdp"}

    def fetch(self):
        raw = self.get_if_changed(URL, timeout=300).content
        xl = pd.ExcelFile(io.BytesIO(raw))
        out = []
        for sheet, tag in self.SHEETS.items():
            name = next((s for s in xl.sheet_names if s.lower().startswith(sheet.lower()[:12])), None)
            if not name:
                continue
            df = xl.parse(name, header=None)
            hdr = df.index[df.iloc[:, 0].astype(str).str.strip().eq("Country")][0]
            df.columns = df.iloc[hdr]; df = df.iloc[hdr + 1:]
            years = [c for c in df.columns if str(c).split(".")[0].isdigit()]
            long = df.melt(id_vars=["Country"], value_vars=years, var_name="year", value_name="value")
            long["value"] = pd.to_numeric(long["value"], errors="coerce")
            long = long.dropna(subset=["value"]).rename(columns={"Country": "country"})
            long["sheet"] = tag
            long["year"] = long["year"].astype(str).str[:4].astype(int)
            out.append(long)
        df = pd.concat(out)
        df["country"] = df["country"].astype(str).str.strip()
        return df
