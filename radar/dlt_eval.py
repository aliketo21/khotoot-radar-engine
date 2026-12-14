"""dlt evaluation on one source (World Bank, 2 indicators) into a throwaway DuckDB file.
Measures what dlt adds (schema inference, incremental state, load packages) vs our base collector."""
import json, resource, time
import dlt, requests
from . import USER_AGENT

@dlt.resource(name="wdi", write_disposition="merge", primary_key=["indicator", "iso3", "year"])
def wdi(indicators=("NY.GDP.PCAP.CD", "MS.MIL.XPND.GD.ZS")):
    s = requests.Session(); s.headers["User-Agent"] = USER_AGENT
    for ind in indicators:
        page, pages = 1, 1
        while page <= pages:
            r = s.get(f"https://api.worldbank.org/v2/country/all/indicator/{ind}",
                      params={"format": "json", "per_page": 1000, "page": page, "date": "1960:2025"}, timeout=60)
            r.raise_for_status(); j = r.json(); pages = j[0].get("pages", 1); page += 1
            for x in j[1] or []:
                if x.get("countryiso3code"):
                    yield {"indicator": ind, "iso3": x["countryiso3code"], "year": int(x["date"]), "value": x["value"]}

if __name__ == "__main__":
    t, c = time.time(), time.process_time()
    p = dlt.pipeline(pipeline_name="radar_eval", destination=dlt.destinations.duckdb("/tmp/dlt_eval.duckdb"),
                     dataset_name="eval")
    info = p.run(wdi())
    print(json.dumps({"tool": "dlt", "wall_s": round(time.time() - t, 2), "cpu_s": round(time.process_time() - c, 2),
                      "max_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1),
                      "loads": len(info.loads_ids), "has_failed_jobs": info.has_failed_jobs}))
