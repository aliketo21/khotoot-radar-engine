"""Phase 05 expansion collectors (public, keyless, redistributable with attribution or public domain).
Each one was chosen for institutional usefulness, licence, technical reliability and zero cost."""
import io, re, zipfile
import requests
import pandas as pd
from ..core import Collector, SourceMeta


class UCDPPrioACD(Collector):
    """Security / strategic-historical: every state-based armed conflict-year since 1946 (aggregate, not tactical)."""
    meta = SourceMeta("ucdp-prio-acd", "UCDP/PRIO Armed Conflict Dataset 26.1",
                      "https://ucdp.uu.se/downloads/ucdpprio/ucdp-prio-acd-261-csv.zip", "CC-BY-4.0",
                      "attribution-required", "pending",
                      "UCDP/PRIO Armed Conflict Dataset 26.1 (CC BY 4.0); Gleditsch et al. (2002); Davies, Pettersson & Öberg (2026)",
                      min_interval_s=2)
    key = ["conflict_id", "year"]

    def fetch(self):
        z = zipfile.ZipFile(io.BytesIO(self.get_if_changed(self.meta.url, timeout=300).content))
        df = pd.read_csv(z.open([n for n in z.namelist() if n.endswith(".csv")][0]), low_memory=False)
        df.columns = [c.lower() for c in df.columns]
        df["year"] = df["year"].astype(int)
        for c in df.columns:
            if df[c].dtype == object: df[c] = df[c].astype(str)
        return df


class OWIDCO2(Collector):
    """Environment and climate: CO2 and greenhouse-gas emissions by country-year."""
    URL = "https://raw.githubusercontent.com/owid/co2-data/master/owid-co2-data.csv"
    meta = SourceMeta("owid-co2", "Our World in Data CO2 and greenhouse gas emissions", URL, "CC-BY-4.0",
                      "attribution-required", "pending",
                      "Our World in Data, CO2 and Greenhouse Gas Emissions dataset (CC BY 4.0), based on the Global Carbon Project and others")
    key = ["iso3", "year"]
    COLS = ["country", "year", "iso_code", "population", "gdp", "co2", "co2_per_capita", "co2_per_gdp", "coal_co2",
            "oil_co2", "gas_co2", "flaring_co2", "methane", "total_ghg", "share_global_co2", "cumulative_co2"]

    def fetch(self):
        df = pd.read_csv(io.BytesIO(self.get_if_changed(self.URL, timeout=300).content), low_memory=False)
        df = df[[c for c in self.COLS if c in df]].rename(columns={"iso_code": "iso3"})
        df = df[df["iso3"].notna() & ~df["iso3"].astype(str).str.startswith("OWID")]
        df["year"] = df["year"].astype(int)
        return df[df["year"] >= 1900]


class NASAGistemp(Collector):
    """Environment and climate: global surface temperature anomaly (GISTEMP v4), monthly since 1880."""
    URL = "https://data.giss.nasa.gov/gistemp/tabledata_v4/GLB.Ts+dSST.csv"
    meta = SourceMeta("nasa-gistemp", "NASA GISTEMP v4 global temperature anomaly", URL, "US-Government-Public-Domain",
                      "allowed", "pending", "GISTEMP Team (2026): GISS Surface Temperature Analysis (GISTEMP), version 4. NASA GISS.")
    key = ["year", "month"]

    def fetch(self):
        w = pd.read_csv(io.BytesIO(self.get_if_changed(self.URL, timeout=120).content), skiprows=1, na_values=["***", "****"])
        months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        d = w.melt(id_vars=["Year"], value_vars=months, var_name="m", value_name="anomaly_c").dropna()
        d["month"] = d["m"].map({m: i + 1 for i, m in enumerate(months)})
        d = d.rename(columns={"Year": "year"})[["year", "month", "anomaly_c"]]
        d["year"] = d["year"].astype(int); d["anomaly_c"] = d["anomaly_c"].astype(float)
        d["decade"] = (d["year"] // 10) * 10
        return d
    partition_col = "decade"


class EpochAIModels(Collector):
    """Technology and AI: AI models with training compute, parameters, organisation and country."""
    URL = "https://epoch.ai/data/all_ai_models.csv"
    meta = SourceMeta("epoch-ai-models", "Epoch AI, Data on AI Models", URL, "CC-BY-4.0", "attribution-required", "pending",
                      "Epoch AI, 'Data on AI Models' (CC BY). https://epoch.ai/data/ai-models")
    key = ["model"]
    KEEP = {"Model": "model", "Organization": "organization", "Publication date": "publication_date",
            "Domain": "domain", "Country (of organization)": "country", "Organization categorization": "org_type",
            "Parameters": "parameters", "Training compute (FLOP)": "training_compute_flop",
            "Training compute cost (2023 USD)": "training_cost_usd_2023", "Notability criteria": "notability",
            "Frontier model": "frontier_model", "Model accessibility": "accessibility"}

    def fetch(self):
        df = pd.read_csv(io.BytesIO(self.get_if_changed(self.URL, timeout=120).content), low_memory=False)
        df = df[[c for c in self.KEEP if c in df]].rename(columns=self.KEEP)
        df["year"] = pd.to_datetime(df["publication_date"], errors="coerce").dt.year
        df = df[df["year"].notna() & df["model"].notna()].copy(); df["year"] = df["year"].astype(int)
        for c in df.columns:
            if df[c].dtype == object: df[c] = df[c].astype(str)
        return df


class WBCommodityPrices(Collector):
    """Economics, energy, finance: World Bank 'Pink Sheet' monthly commodity prices since 1960 (oil, gas, food, metals)."""
    URL = "https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Historical-Data-Monthly.xlsx"
    PAGE = "https://www.worldbank.org/en/research/commodity-markets"
    meta = SourceMeta("wb-commodity-prices", "World Bank Commodity Price Data (Pink Sheet), monthly", URL, "CC-BY-4.0",
                      "attribution-required", "pending",
                      "World Bank, Commodity Price Data (The Pink Sheet), CC BY 4.0 under the World Bank data access policy")
    key = ["commodity", "month"]

    def fetch(self):
        try:
            content = self.get_if_changed(self.URL, timeout=180).content
        except Exception as e:
            if type(e).__name__ == "NotModified": raise
            html = self.get(self.PAGE, timeout=60).text      # the file moves each year: rediscover it
            url = re.search(r'https://thedocs\.worldbank\.org/[^"\']+CMO-Historical-Data-Monthly\.xlsx', html).group(0)
            content = self.get_if_changed(url, timeout=180).content
        raw = pd.read_excel(io.BytesIO(content), sheet_name="Monthly Prices", header=None)
        hdr = raw.index[raw.apply(lambda r: r.astype(str).str.contains("Crude oil, average").any(), axis=1)][0]
        unit_row = raw.iloc[hdr + 1]
        names = raw.iloc[hdr]
        data = raw[raw[0].astype(str).str.match(r"^\d{4}M\d{2}$")]
        rows = []
        for col in range(1, raw.shape[1]):
            if pd.isna(names[col]): continue
            vals = pd.to_numeric(data[col].replace("..", None), errors="coerce")
            for m, v in zip(data[0], vals):
                if pd.notna(v):
                    rows.append({"commodity": str(names[col]).strip(), "unit": str(unit_row[col]).strip(),
                                 "month": f"{m[:4]}-{m[5:]}", "value": float(v)})
        df = pd.DataFrame(rows); df["year"] = df["month"].str[:4].astype(int)
        return df


class ECBExchangeRates(Collector):
    """Finance: ECB euro foreign exchange reference rates, daily since 1999."""
    URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip"
    meta = SourceMeta("ecb-fx", "ECB euro foreign exchange reference rates", URL, "ECB reuse terms (free, source must be cited)",
                      "attribution-required", "pending", "Source: European Central Bank, euro foreign exchange reference rates")
    key = ["date", "currency"]

    def fetch(self):
        z = zipfile.ZipFile(io.BytesIO(self.get_if_changed(self.URL, timeout=120).content))
        w = pd.read_csv(z.open(z.namelist()[0]))
        w = w.loc[:, ~w.columns.str.startswith("Unnamed")]
        d = w.melt(id_vars=["Date"], var_name="currency", value_name="per_eur")
        d["per_eur"] = pd.to_numeric(d["per_eur"], errors="coerce"); d = d.dropna()
        d = d.rename(columns={"Date": "date"}); d["currency"] = d["currency"].str.strip()
        d["year"] = d["date"].str[:4].astype(int)
        return d


class ArxivAICounts(Collector):
    """Science and AI: yearly counts of new arXiv submissions in AI-related categories (metadata only)."""
    API = "https://export.arxiv.org/api/query"
    CATS = ["cs.AI", "cs.LG", "cs.CL", "cs.CV", "cs.RO", "cs.CR"]
    meta = SourceMeta("arxiv-ai-counts", "arXiv yearly submission counts, AI-related categories", API, "CC0-1.0 (metadata)",
                      "allowed", "pending", "arXiv API (metadata CC0). Thank you to arXiv for use of its open access interoperability.",
                      min_interval_s=6.0)
    key = ["category", "year"]

    def fetch(self):
        import datetime as dt
        rows, last = [], dt.date.today().year
        done = self.state.get("closed_years", {})          # finished years never change: do not re-query them
        stopped = None
        for cat in self.CATS:
            for y in range(2010, last + 1):
                if str(y) in done.get(cat, {}) and y < last:
                    rows.append({"category": cat, "year": y, "submissions": done[cat][str(y)]}); continue
                if stopped:
                    continue
                q = f"cat:{cat} AND submittedDate:[{y}01010000 TO {y}12312359]"
                try:
                    t = self.get(self.API, params={"search_query": q, "start": 0, "max_results": 1}, timeout=60, tries=3).text
                except requests.HTTPError as e:              # rate limited: keep what we have, resume next run
                    stopped = str(e); continue
                n = int(re.search(r"<opensearch:totalResults[^>]*>(\d+)<", t).group(1))
                rows.append({"category": cat, "year": y, "submissions": n})
                if y < last: done.setdefault(cat, {})[str(y)] = n
        self.state["closed_years"] = done
        self.state["stopped_early"] = stopped
        if stopped:
            # only complete categories are written; the rest resume from the cache next run
            full = {c for c in self.CATS if all(str(y) in done.get(c, {}) for y in range(2010, last))}
            rows = [r for r in rows if r["category"] in full]
            if not rows:
                raise RuntimeError(f"arXiv rate limited before any category completed ({stopped}); cache kept")
        df = pd.DataFrame(rows); df["partial_year"] = df["year"] == last
        return df
