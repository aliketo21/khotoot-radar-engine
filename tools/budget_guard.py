"""Trial safeguard v2, run as the first step of every trial job (engine, PUBLIC repo: minutes are free; same logic as core).

Rules (founder, 15 Dec 2026):
- Exactly 30 days, counted in Baghdad time (UTC+3): day 1 = START, last day = START + 29 days.
  On the first run after the last day it disables its own workflow.
- Minute cap with timeout headroom: it reserves this job's full timeout before starting, so a run can
  never push the total past the cap. Runs still in progress, and runs with missing timing data, are
  counted at their full timeout (worst case).
- Fail closed: if usage cannot be read completely (API error, missing data, page mismatch), the job does
  NOT run (proceed=false). It does not disable the workflow for that, because the cause may be transient.
Uses only the repo's GITHUB_TOKEN (permissions: actions write, to disable its own workflow).

Usage: python tools/budget_guard.py <owner/repo> <workflow_file> <start YYYY-MM-DD> <days> <cap_minutes> <job_timeout_minutes>
"""
import datetime as dt, json, math, os, sys, urllib.request

BAGHDAD = dt.timezone(dt.timedelta(hours=3))


def main(argv, now=None, api=None):
    repo, wf, start, days, cap, timeout = argv[0], argv[1], argv[2], int(argv[3]), float(argv[4]), float(argv[5])
    now = now or dt.datetime.now(dt.timezone.utc)
    tok = os.environ.get("GH_TOKEN", "")
    this_run = os.environ.get("GITHUB_RUN_ID", "")

    def _api(path, method="GET"):
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}/{path}", method=method,
                                     headers={"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read() or b"{}")
    api = api or _api

    def result(proceed, reason, used=None, disable=False):
        info = {"proceed": proceed, "reason": reason, "trial_minutes_used": used, "reserved_for_this_run": timeout,
                "cap": cap, "first_day": start, "last_day": str(last_day), "today_baghdad": str(today)}
        print(json.dumps(info))
        if disable:
            try:
                api(f"actions/workflows/{wf}/disable", "PUT")
                print(f"TRIAL STOP: workflow {wf} disabled ({reason})")
            except Exception as e:  # still fail closed for this run
                print(f"TRIAL STOP: disable call failed: {type(e).__name__}: {e}")
        with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a") as f:
            f.write(f"proceed={'true' if proceed else 'false'}\n")
        return info

    first_day = dt.date.fromisoformat(start)
    last_day = first_day + dt.timedelta(days=days - 1)          # 15 Dec + 29 = 13 Jan (30 days inclusive)
    today = now.astimezone(BAGHDAD).date()
    if today < first_day:
        return result(False, "trial has not started")
    if today > last_day:
        return result(False, f"trial ended after {last_day} (30 days)", disable=True)

    # Usage since day 1 00:00 Baghdad, all trial-* workflows of this repo.
    since = dt.datetime.combine(first_day, dt.time(0), BAGHDAD).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    used, seen, page, total = 0.0, 0, 1, None
    try:
        while True:
            data = api(f"actions/runs?created=%3E%3D{since}&per_page=100&page={page}")
            runs = data["workflow_runs"]
            total = data["total_count"] if total is None else total
            seen += len(runs)
            for r in runs:
                if not r["path"].startswith(".github/workflows/trial-"):
                    continue
                if str(r["id"]) == this_run:
                    continue                                    # reserved separately below
                s, e = r.get("run_started_at"), r.get("updated_at")
                if r.get("status") == "completed" and s and e:
                    secs = (dt.datetime.fromisoformat(e.replace("Z", "+00:00")) -
                            dt.datetime.fromisoformat(s.replace("Z", "+00:00"))).total_seconds()
                    used += math.ceil(max(1.0, secs) / 60)      # GitHub rounds each job up to a minute
                else:
                    used += timeout                             # in progress or missing data: worst case
            if len(runs) < 100:
                break
            page += 1
        if seen != total:
            raise ValueError(f"read {seen} runs but API reports {total}")
    except Exception as e:
        return result(False, f"FAIL CLOSED: usage unreadable ({type(e).__name__}: {e})")

    if used + timeout > cap:
        return result(False, f"minute cap: {used} used + {timeout} reserved > {cap}", used, disable=True)
    return result(True, "ok", used)


if __name__ == "__main__":
    main(sys.argv[1:])
