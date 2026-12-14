import datetime as dt
import urllib.parse
import pandas as pd
from ..core import Collector, SourceMeta

ARTICLES = [("ar.wikipedia", "العراق"), ("en.wikipedia", "Iraq"),
            ("ar.wikipedia", "نهر_دجلة"), ("en.wikipedia", "Water_scarcity_in_Iraq"),
            ("ar.wikipedia", "مجلس_النواب_العراقي"), ("en.wikipedia", "Council_of_Representatives_of_Iraq")]

class WikipediaPageviews(Collector):
    meta = SourceMeta("wikimedia-pageviews", "Wikimedia Pageviews (monthly, user agents)",
                      "https://wikimedia.org/api/rest_v1/metrics/pageviews/", "CC0-1.0", "allowed", "pending",
                      "Wikimedia Foundation pageviews (CC0)", min_interval_s=0.5)
    key = ["project", "article", "month"]

    def fetch(self):
        end = dt.date.today().replace(day=1).strftime("%Y%m%d")
        rows = []
        for proj, art in ARTICLES:
            url = (f"{self.meta.url}per-article/{proj}/all-access/user/"
                   f"{urllib.parse.quote(art, safe='')}/monthly/20160101/{end}")
            for it in self.get(url).json().get("items", []):
                rows.append({"project": proj, "article": art, "month": it["timestamp"][:6],
                             "views": int(it["views"])})
        df = pd.DataFrame(rows)
        df["year"] = df["month"].str[:4].astype(int)
        return df
