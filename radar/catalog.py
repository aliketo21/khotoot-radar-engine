"""Build a local DuckDB catalogue (views over Parquet). The .duckdb file is NEVER committed:
it is rebuilt on demand from the immutable Parquet partitions.
Usage: python -m radar.catalog DATA_ROOT [DB_PATH]"""
import pathlib, sys
import duckdb

def build(root: str, db: str = ":memory:") -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(db)
    base = pathlib.Path(root) / "data"
    for src in sorted(p for p in base.iterdir() if p.is_dir()):
        view = src.name.replace("-", "_")
        con.execute(f"CREATE OR REPLACE VIEW {view} AS SELECT * FROM read_parquet('{src}/**/*.parquet', "
                    f"hive_partitioning = true, union_by_name = true)")
    # cross-source helpers (entity = country by ISO3)
    views = {r[0] for r in con.execute("SELECT table_name FROM information_schema.tables").fetchall()}
    if "wikidata_countries" in views:
        con.execute("CREATE OR REPLACE VIEW countries AS SELECT DISTINCT iso3, name_en, name_ar, continent FROM wikidata_countries")
    con.execute("""CREATE OR REPLACE MACRO by_country(iso) AS TABLE
        SELECT 'worldbank' AS src, indicator AS metric, year, value FROM worldbank_wdi WHERE iso3 = iso""") \
        if "worldbank_wdi" in views else None
    return con

if __name__ == "__main__":
    con = build(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else ":memory:")
    for (t,) in con.execute("SELECT table_name FROM information_schema.tables ORDER BY 1").fetchall():
        n = con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
        print(f"{t}: {n} rows")
