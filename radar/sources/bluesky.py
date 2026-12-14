import pandas as pd
from ..core import Collector, SourceMeta

class BlueskyProbe(Collector):
    """Access probe only: does unauthenticated public search work? Stores counts, never post text or handles."""
    meta = SourceMeta("bluesky-public-probe", "Bluesky public AppView probe", "https://public.api.bsky.app/xrpc/",
                      "Bluesky terms + per-post author rights", "internal-only", "internal-only",
                      "Bluesky public API", classification="internal", min_interval_s=1)
    key = ["endpoint"]
    partition_col = None

    def fetch(self):
        rows = []
        for ep, params in [("app.bsky.feed.searchPosts", {"q": "العراق", "limit": 25}),
                           ("app.bsky.actor.getProfile", {"actor": "bsky.app"})]:
            try:
                r = self.get(self.meta.url + ep, params=params, tries=1)
                n = len(r.json().get("posts", [])) if "posts" in r.json() else 1
                rows.append({"endpoint": ep, "http_status": r.status_code, "items": n, "note": "ok"})
            except Exception as e:
                code = getattr(getattr(e, "response", None), "status_code", None)
                rows.append({"endpoint": ep, "http_status": code, "items": 0, "note": str(e)[:200]})
        return pd.DataFrame(rows)
