"""dlt evaluation on one source (UNHCR population API; the World Bank API kept returning 502 to Actions)
into a throwaway DuckDB file. Measures what dlt adds (schema inference, incremental state, load packages)
compared with our base collector."""
import json, resource, time
import dlt, requests
from . import USER_AGENT

@dlt.resource(name="unhcr", write_disposition="merge", primary_key=["year", "coo_iso"])
def unhcr():
    s = requests.Session(); s.headers["User-Agent"] = USER_AGENT
    page, maxp = 1, 1
    while page <= maxp:
        r = s.get("https://api.unhcr.org/population/v1/population/",
                  params={"limit": 10000, "page": page, "yearFrom": 1951, "yearTo": 2025, "coo_all": "true"},
                  timeout=120)
        r.raise_for_status(); j = r.json(); maxp = int(j.get("maxPages", 1)); page += 1
        for x in j.get("items", []):
            yield {k: x.get(k) for k in ("year", "coo_iso", "coo_name", "refugees", "asylum_seekers", "idps")}

if __name__ == "__main__":
    t, c = time.time(), time.process_time()
    p = dlt.pipeline(pipeline_name="radar_eval", destination=dlt.destinations.duckdb("/tmp/dlt_eval.duckdb"),
                     dataset_name="eval")
    info = p.run(unhcr())
    with p.sql_client() as client:
        rows = client.execute_sql("SELECT COUNT(*) FROM unhcr")[0][0]
    print(json.dumps({"tool": "dlt", "source": "unhcr", "rows": rows, "wall_s": round(time.time() - t, 2),
                      "cpu_s": round(time.process_time() - c, 2),
                      "max_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1),
                      "loads": len(info.loads_ids), "has_failed_jobs": info.has_failed_jobs}))
