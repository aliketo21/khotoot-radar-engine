"""Trial safeguard, run as the first step of every scheduled trial job.
Stops (and disables the workflow) when: the trial end date has passed, or the private Actions minutes used
by trial workflows since the trial started reach the cap. Uses only the repo's GITHUB_TOKEN.
Usage: python trial/budget_guard.py <owner/repo> <workflow_file> <trial_start YYYY-MM-DD> <trial_end YYYY-MM-DD> <cap_minutes>"""
import datetime as dt, json, math, os, sys, urllib.request

repo, wf, start, end, cap = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], float(sys.argv[5])
tok = os.environ["GH_TOKEN"]
def api(path, method="GET"):
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/{path}", method=method,
                                 headers={"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"{}")
def stop(reason):
    print(f"TRIAL STOP: {reason}")
    api(f"actions/workflows/{wf}/disable", "PUT")          # self-disable: needs permissions.actions: write
    with open(os.environ.get("GITHUB_OUTPUT", "/dev/null"), "a") as f: f.write("proceed=false\n")
    sys.exit(0)

today = dt.date.today()
if today > dt.date.fromisoformat(end):
    stop(f"trial ended {end}")
used, page = 0.0, 1
while True:
    runs = api(f"actions/runs?created=>={start}&per_page=100&page={page}").get("workflow_runs", [])
    for r in runs:
        if not r["path"].startswith(".github/workflows/trial-"): continue
        if r.get("run_started_at") and r.get("updated_at") and r["status"] == "completed":
            s = dt.datetime.fromisoformat(r["run_started_at"].replace("Z", "+00:00"))
            e = dt.datetime.fromisoformat(r["updated_at"].replace("Z", "+00:00"))
            used += math.ceil(max(1, (e - s).total_seconds()) / 60)      # GitHub rounds each job up to a minute
    if len(runs) < 100: break
    page += 1
print(json.dumps({"trial_minutes_used": used, "cap": cap, "end": end}))
if used >= cap:
    stop(f"minute cap reached: {used} >= {cap}")
with open(os.environ.get("GITHUB_OUTPUT", "/dev/null"), "a") as f: f.write("proceed=true\n")
