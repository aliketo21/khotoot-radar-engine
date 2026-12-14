"""Offline tests for tools/budget_guard.py (no network; GitHub API mocked). Run: python trial/tests/test_budget_guard.py"""
import datetime as dt, json, os, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))
import budget_guard as g

UTC = dt.timezone.utc
def at(baghdad):  # "2026-12-15 06:07" Baghdad -> aware UTC datetime
    return dt.datetime.fromisoformat(baghdad).replace(tzinfo=g.BAGHDAD).astimezone(UTC)
def run(i, mins=None, status="completed", path=".github/workflows/trial-collect.yml"):
    r = {"id": i, "path": path, "status": status, "run_started_at": "2026-12-15T03:07:00Z", "updated_at": None}
    if mins is not None:
        r["updated_at"] = (dt.datetime(2026, 12, 15, 3, 7, tzinfo=UTC) + dt.timedelta(seconds=mins)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return r
def fake(runs, fail=False, lie_total=None):
    calls = []
    def api(path, method="GET"):
        calls.append((method, path))
        if fail: raise OSError("HTTP 502")
        if path.endswith("/disable"): return {}
        page = int(path.split("page=")[-1])
        return {"total_count": lie_total if lie_total is not None else len(runs), "workflow_runs": runs[(page-1)*100: page*100]}
    return api, calls
ARGS = ["o/r", "trial-collect.yml", "2026-12-15", "30", "900", "40"]
def case(name, now, runs, want_proceed, want_disable, **kw):
    api, calls = fake(runs, **kw)
    os.environ["GITHUB_RUN_ID"] = "999"
    info = g.main(ARGS, now=now, api=api)
    disabled = any(m == "PUT" for m, _ in calls)
    ok = info["proceed"] == want_proceed and disabled == want_disable
    print(json.dumps({"case": name, "pass": ok, "reason": info["reason"], "used": info["trial_minutes_used"], "disable_called": disabled}, ensure_ascii=False))
    return ok
if __name__ == "__main__":
    S = 60
    res = [
      case("day 1, first run: own run is reserved, not counted", at("2026-12-15 06:07"), [run(999, status="in_progress")], True, False),
      case("day 30 (13 Jan 18:07) still runs", at("2027-01-13 18:07"), [run(1, 4*S)], True, False),
      case("14 Jan 00:01 Baghdad = day 31 -> stop + disable", at("2027-01-14 00:01"), [], False, True),
      case("13 Jan 23:59 Baghdad still day 30 (UTC already... no: 20:59 UTC same day)", at("2027-01-13 23:59"), [], True, False),
      case("before start: no run, no disable", at("2026-12-14 23:59"), [], False, False),
      case("861 used + 40 reserved > 900 -> stop", at("2026-12-30 06:07"), [run(i, 41*S) for i in range(21)], False, True),
      case("860 used + 40 reserved = 900 -> still runs", at("2026-12-30 06:07"), [run(i, 43*S) for i in range(20)], True, False),
      case("another run in progress counted at full timeout", at("2026-12-30 06:07"), [run(i, 43*S) for i in range(20)] + [run(50, status="in_progress")], False, True),
      case("missing timestamps counted at full timeout", at("2026-12-30 06:07"), [run(1)], True, False),
      case("API error -> fail closed, no disable", at("2026-12-20 06:07"), [], False, False, fail=True),
      case("page count mismatch -> fail closed", at("2026-12-20 06:07"), [run(1, 3*S)], False, False, lie_total=250),
      case("pagination >100 runs summed", at("2026-12-20 06:07"), [run(i, 6*S) for i in range(150)], False, True),
      case("non-trial workflows ignored", at("2026-12-20 06:07"), [run(i, 50*S, path=".github/workflows/pilot-collect.yml") for i in range(20)], True, False),
      case("1-second run rounds up to 1 min", at("2026-12-20 06:07"), [run(i, 1) for i in range(861)], False, True),
    ]
    print(json.dumps({"summary": f"{sum(res)}/{len(res)} passed"}))
    sys.exit(0 if all(res) else 1)
