import pandas as pd
from ..core import Collector, SourceMeta

Q = """SELECT ?c ?iso3 ?en ?ar ?capitalLabel ?continentLabel WHERE {
  ?c wdt:P31 wd:Q3624078; wdt:P298 ?iso3.
  FILTER NOT EXISTS { ?c wdt:P576 ?end }
  OPTIONAL { ?c rdfs:label ?en FILTER(lang(?en)='en') }
  OPTIONAL { ?c rdfs:label ?ar FILTER(lang(?ar)='ar') }
  OPTIONAL { ?c wdt:P36 ?capital }
  OPTIONAL { ?c wdt:P30 ?continent }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "ar,en". }
}"""

class WikidataCountries(Collector):
    """Entity reference table: sovereign states with ISO3 and Arabic/English labels (CC0)."""
    meta = SourceMeta("wikidata-countries", "Wikidata sovereign states reference", "https://query.wikidata.org/sparql",
                      "CC0-1.0", "allowed", "pending", "Wikidata (CC0)", min_interval_s=2)
    key = ["qid", "continent"]
    partition_col = None

    def fetch(self):
        r = self.get(self.meta.url, params={"query": Q, "format": "json"},
                     headers={"Accept": "application/sparql-results+json"}).json()
        rows = [{"qid": b["c"]["value"].rsplit("/", 1)[1], "iso3": b["iso3"]["value"],
                 "name_en": b.get("en", {}).get("value"), "name_ar": b.get("ar", {}).get("value"),
                 "capital": b.get("capitalLabel", {}).get("value"),
                 "continent": b.get("continentLabel", {}).get("value", "")} for b in r["results"]["bindings"]]
        return pd.DataFrame(rows)
