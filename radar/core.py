"""Shared collector machinery: HTTP with rate limits and retries, validation, dedup,
Parquet partitions, provenance, incremental state and resource reporting."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import pathlib
import resource
import time
from dataclasses import dataclass, field

import pandas as pd
import pandera as pa
import requests

from . import USER_AGENT, __version__

UTC = dt.timezone.utc


def now() -> str:
    return dt.datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class SourceMeta:
    source_id: str              # registry id
    name: str
    url: str
    licence: str                # SPDX or terms name
    redistribution: str         # allowed | attribution-required | internal-only | ...
    publication: str            # public-approved | pending | internal-only
    citation: str
    classification: str = "public"   # public | internal | restricted
    min_interval_s: float = 1.0      # polite rate limit between requests


class NotModified(Exception):
    """The source has not changed since the last successful run; nothing to do."""


@dataclass
class RunStats:
    requests: int = 0
    bytes_in: int = 0
    errors: int = 0
    started: float = field(default_factory=time.time)
    cpu0: float = field(default_factory=time.process_time)

    def report(self) -> dict:
        ru = resource.getrusage(resource.RUSAGE_SELF)
        return {"wall_s": round(time.time() - self.started, 2),
                "cpu_s": round(time.process_time() - self.cpu0, 2),
                "max_rss_mb": round(ru.ru_maxrss / 1024, 1),
                "requests": self.requests, "bytes_in": self.bytes_in, "errors": self.errors}


class Collector:
    meta: SourceMeta
    schema: pa.DataFrameSchema | None = None
    key: list[str] = []         # dedup key
    partition_col: str | None = "year"
    # Phase 05 guard: a partition is never replaced by one that lost more than this share of its rows,
    # so a partial or failed retrieval cannot overwrite valid history. Override per run with allow_shrink.
    max_shrink: float = 0.10
    allow_shrink: bool = False
    # Incremental sources fetch only recent rows: merge them into the stored partition (new rows win on key).
    merge_existing: bool = False

    def __init__(self, out: pathlib.Path):
        self.out = pathlib.Path(out)
        self.stats = RunStats()
        self.http = requests.Session()
        self.http.headers["User-Agent"] = USER_AGENT
        self._last = 0.0
        self.state_path = self.out / "state" / f"{self.meta.source_id}.json"
        self.state = json.loads(self.state_path.read_text()) if self.state_path.exists() else {}
        self.guarded: list[str] = []

    # ---- HTTP -----------------------------------------------------------
    def get(self, url: str, params: dict | None = None, *, stream=False, tries=4, timeout=60,
            headers: dict | None = None) -> requests.Response:
        for attempt in range(tries):
            wait = self.meta.min_interval_s - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()
            self.stats.requests += 1
            try:
                r = self.http.get(url, params=params, timeout=timeout, stream=stream, headers=headers)
                if r.status_code in (429, 500, 502, 503, 504):
                    raise requests.HTTPError(f"{r.status_code}", response=r)
                r.raise_for_status()
                if not stream:
                    self.stats.bytes_in += len(r.content)
                return r
            except requests.RequestException as e:
                self.stats.errors += 1
                retry_after = getattr(getattr(e, "response", None), "headers", {}).get("Retry-After")
                if attempt == tries - 1 or (getattr(e, "response", None) is not None
                                             and e.response.status_code in (400, 401, 403, 404)):
                    raise
                status = getattr(getattr(e, "response", None), "status_code", None)
                base = 15 if status == 429 else 2          # rate-limited: back off much harder
                time.sleep(float(retry_after) if retry_after and retry_after.isdigit() else base * 2 ** attempt)
        raise RuntimeError("unreachable")

    def get_if_changed(self, url: str, **kw) -> requests.Response:
        """Bulk files: send ETag / Last-Modified from the last run (HTTP 304 -> NotModified) and, when the
        server has no validators, compare the SHA-256 of the body. Avoids re-processing unchanged datasets."""
        val = self.state.setdefault("validators", {}).get(url, {})
        hdr = {}
        if val.get("etag"): hdr["If-None-Match"] = val["etag"]
        if val.get("last_modified"): hdr["If-Modified-Since"] = val["last_modified"]
        r = self.http.get(url, headers=hdr, timeout=kw.get("timeout", 120)) if hdr else None
        self.stats.requests += 1 if r is not None else 0
        if r is not None and r.status_code == 304:
            raise NotModified(f"HTTP 304 for {url}")
        if r is None or r.status_code != 200:
            r = self.get(url, **kw)
        else:
            self.stats.bytes_in += len(r.content)
        digest = hashlib.sha256(r.content).hexdigest()
        if val.get("sha256") == digest:
            raise NotModified(f"identical content for {url}")
        self._pending_validators = getattr(self, "_pending_validators", {})
        self._pending_validators[url] = {"etag": r.headers.get("ETag"), "last_modified": r.headers.get("Last-Modified"),
                                         "sha256": digest}
        return r

    def download(self, url: str, dest: pathlib.Path) -> pathlib.Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        r = self.get(url, stream=True, timeout=300)
        with open(dest, "wb") as fh:
            for chunk in r.iter_content(1 << 20):
                fh.write(chunk)
                self.stats.bytes_in += len(chunk)
        return dest

    # ---- pipeline -------------------------------------------------------
    def fetch(self) -> pd.DataFrame:  # implemented per source
        raise NotImplementedError

    def run(self) -> dict:
        retrieved = now()
        status, err, rows, files = "ok", None, 0, []
        try:
            df = self.fetch()
            if df is None or len(df) == 0:
                raise ValueError("empty result refused (nothing written)")
            missing = [c for c in self.key if c not in df.columns]
            if missing:
                raise ValueError(f"key columns missing: {missing}")
            if self.key and df[self.key].isna().any().any():
                bad = int(df[self.key].isna().any(axis=1).sum())
                raise ValueError(f"{bad} rows with null key values refused")
            df["_source_id"] = self.meta.source_id
            df["_retrieved_at"] = retrieved
            before = len(df)
            if self.key:
                df = df.drop_duplicates(subset=self.key, keep="last")
            dupes = before - len(df)
            if self.schema is not None:
                df = self.schema.validate(df, lazy=True)
            files = self.write(df)
            rows = len(df)
            if self.guarded:
                status = "partial"
                err = f"{len(self.guarded)} partition(s) kept: new data had too few rows"
            if self.state.get("stopped_early"):
                status = "partial"
                err = ((err or "") + f" stopped early, resumes next run: {self.state['stopped_early']}")[:2000]
            self.state["last_success"] = retrieved
            self.state.setdefault("validators", {}).update(getattr(self, "_pending_validators", {}))
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            self.state_path.write_text(json.dumps(self.state, indent=1))
        except NotModified as e:
            status, err, dupes = "unchanged", str(e)[:300], 0
            self.state["last_checked"] = retrieved
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            self.state_path.write_text(json.dumps(self.state, indent=1))
        except Exception as e:  # recorded, not hidden
            status, err, dupes = "error", f"{type(e).__name__}: {e}"[:2000], 0
            self.state["last_error"] = retrieved          # keep resumable caches; last_success untouched
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            self.state_path.write_text(json.dumps(self.state, indent=1))
        rep = {"source_id": self.meta.source_id, "engine_version": __version__, "status": status,
               "error": err, "rows": rows, "duplicates_removed": dupes, "files": files,
               "guarded_partitions": self.guarded,
               "retrieved_at": retrieved, "meta": self.meta.__dict__, **self.stats.report()}
        rp = self.out / "runs" / f"{self.meta.source_id}-{retrieved.replace(':', '')}.json"
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(rep, indent=1, ensure_ascii=False, default=str))
        return rep

    def write(self, df: pd.DataFrame) -> list[str]:
        """Immutable-ish partitions: data/<source>/<partition>=<v>/part.parquet, rewritten only
        when content changes (sha256 compared), plus a provenance sidecar per file."""
        base = self.out / "data" / self.meta.source_id
        groups = df.groupby(self.partition_col) if self.partition_col and self.partition_col in df else [("all", df)]
        written = []
        for val, g in groups:
            d = base / (f"{self.partition_col}={val}" if self.partition_col and self.partition_col in df else "all")
            d.mkdir(parents=True, exist_ok=True)
            p = d / "part.parquet"
            tmp = d / ".tmp.parquet"
            if self.merge_existing and p.exists():
                import pyarrow.parquet as pq
                old_df = pq.ParquetFile(p).read().to_pandas()
                g = pd.concat([old_df.assign(_retrieved_at=g["_retrieved_at"].iloc[0]), g], ignore_index=True)
                g = g.drop_duplicates(subset=self.key or None, keep="last")
            g.drop(columns=["_retrieved_at"]).sort_values(self.key or list(g.columns[:1])).to_parquet(
                tmp, index=False, compression="zstd")
            new_hash = hashlib.sha256(tmp.read_bytes()).hexdigest()
            old = d / "provenance.json"
            prev = json.loads(old.read_text()) if old.exists() else {}
            if p.exists() and prev.get("sha256") == new_hash:
                tmp.unlink()
                continue
            if p.exists() and not self.allow_shrink and len(g) < prev.get("rows", 0) * (1 - self.max_shrink):
                tmp.unlink()                      # keep the valid historical partition
                self.guarded.append(f"{d.relative_to(self.out)}: {prev.get('rows')} -> {len(g)} rows")
                continue
            os.replace(tmp, p)
            old.write_text(json.dumps({
                "file": "part.parquet", "sha256": new_hash, "rows": len(g),
                "source_id": self.meta.source_id, "source_url": self.meta.url,
                "licence": self.meta.licence, "redistribution": self.meta.redistribution,
                "publication": self.meta.publication, "classification": self.meta.classification,
                "citation": self.meta.citation, "retrieved_at": g["_retrieved_at"].iloc[0],
                "engine_version": __version__}, indent=1, ensure_ascii=False))
            written.append(str(p.relative_to(self.out)))
        return written
