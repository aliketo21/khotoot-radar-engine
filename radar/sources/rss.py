import hashlib
import feedparser
import pandas as pd
from ..core import Collector, SourceMeta

# Candidate Iraqi Arabic news feeds. Copyrighted: INTERNAL research only, never redistributed.
FEEDS = {
    "shafaq": "https://shafaq.com/ar/rss",
    "alsumaria": "https://www.alsumaria.tv/rss/ar",
    "rudaw_ar": "https://www.rudaw.net/arabic/rss",
    "ina": "https://ina.iq/rss.php",
    "964": "https://964media.com/feed/",
    "baghdadtoday": "https://baghdadtoday.news/rss.php",
    "almadapaper": "https://almadapaper.net/rss.php",
}

class IraqiNewsRSS(Collector):
    meta = SourceMeta("iraqi-news-rss", "Iraqi Arabic news RSS (headlines/summaries)", "multiple",
                      "publisher copyright", "internal-only", "internal-only",
                      "Each item: publisher name + link", classification="internal", min_interval_s=2)
    key = ["item_id"]
    partition_col = "feed"

    def fetch(self):
        rows, status = [], {}
        for fid, url in FEEDS.items():
            try:
                r = self.get(url, tries=2, timeout=30)
                f = feedparser.parse(r.content)
                status[fid] = f"ok:{len(f.entries)}"
                for e in f.entries:
                    link = e.get("link", "")
                    rows.append({"feed": fid, "item_id": hashlib.sha1(link.encode()).hexdigest(), "link": link,
                                 "title": e.get("title", ""), "summary": e.get("summary", "")[:2000],
                                 "published": e.get("published", "")})
            except Exception as ex:
                status[fid] = f"fail:{type(ex).__name__}:{str(ex)[:80]}"
        self.state["feed_status"] = status
        return pd.DataFrame(rows)
