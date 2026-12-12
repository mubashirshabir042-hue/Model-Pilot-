"""End-to-end API smoke test against a running server and a seeded database.

    cd backend
    ..\\.venv\\Scripts\\python.exe tests\\smoke_api.py
"""
import sys

import httpx

BASE = "http://127.0.0.1:8000/api"
c = httpx.Client(base_url=BASE, timeout=60)
failures = 0


def check(name, resp, expect=200, show=None):
    global failures
    ok = resp.status_code == expect
    failures += not ok
    extra = ""
    if not ok:
        extra = f" -> {resp.text[:200]}"
    elif show:
        extra = f" | {show(resp.json())}"
    print(f"{'PASS' if ok else 'FAIL'} {resp.status_code} {name}{extra}")
    return resp.json() if resp.content else None


check("health", c.get("/health"), show=lambda j: f"{j['tables']} tables")
check("users", c.get("/users"), show=len)
check("tasks", c.get("/tasks"), show=len)
check("projects", c.get("/projects"), show=len)
check("agents", c.get("/agents"), show=lambda j: f"{len(j['agents'])} versions, llm={j['llm_available']}")
check("stats", c.get("/stats"), show=lambda j: j["latest_recommendation"]["recommended_agent"])
check("benchmarks", c.get("/benchmarks"), show=len)
b = check("benchmark 1 detail", c.get("/benchmarks/1"),
          show=lambda j: f"{len(j['test_cases'])} cases, {len(j['criteria'])} criteria, {len(j['participants'])} agents")
check("runs list", c.get("/runs"), show=len)

for r in c.get("/reports").json():
    check(f"report {r['key']}", c.get(f"/reports/{r['key']}"), show=lambda j: f"{len(j['rows'])} rows")

# --- write paths -------------------------------------------------------------
run = check("POST run (transaction)", c.post("/runs", json={"benchmark_id": 1, "user_id": 2, "notes": "smoke test"}),
            201, show=lambda j: f"run {j['run_id']}: {j['result_count']} results, rec={j['comparisons'][0]['recommended_agent']}")
rid = run["run_id"]
check("run results", c.get(f"/runs/{rid}/results"), show=len)
check("preview speed weights", c.post(f"/runs/{rid}/preview", json={"user_id": 2, "weights":
      {"quality": 0.1, "cost": 0.1, "latency": 0.7, "success": 0.1}}), show=lambda j: j["rankings"][0]["display_name"])
cmp_ = check("save comparison", c.post(f"/runs/{rid}/compare", json={"user_id": 2, "weights":
             {"quality": 1, "cost": 0, "latency": 0, "success": 0}}), 201, show=lambda j: j["recommended_agent"])
check("comparison detail", c.get(f"/comparisons/{cmp_['comparison_id']}"), show=lambda j: len(j["rankings"]))

res = next(r for r in c.get(f"/runs/{rid}/results").json() if r["status"] == "success")
crit = res["scores"][0]["criterion_id"]
check("human score upsert", c.put(f"/results/{res['result_id']}/scores",
      json={"criterion_id": crit, "score": 9.5, "scorer_user_id": 3, "comment": "smoke"}), show=lambda j: j["scored_by"])

# --- rules that must be rejected -------------------------------------------
check("viewer cannot run (403)", c.post("/runs", json={"benchmark_id": 1, "user_id": 4}), 403)
check("draft benchmark run rejected (400)", c.post("/runs", json={"benchmark_id": 2, "user_id": 1}), 400)
check("score out of range (400)", c.put(f"/results/{res['result_id']}/scores",
      json={"criterion_id": crit, "score": 42, "scorer_user_id": 3}), 400)
other_task = next(a["version_id"] for a in c.get("/agents").json()["agents"]
                  if a["display_name"] == "BriefBot v0.9")  # a summarization agent
check("cross-task participant (400)", c.post("/benchmarks/1/participants?user_id=1",
      json={"version_id": other_task}), 400)
check("duplicate agent name (409)", c.post("/agents", json={"task_id": 1, "created_by": 1, "name": "SwiftMail",
      "provider": "x", "version": {"version_label": "v1", "adapter_type": "simulated"}}), 409)
check("http agent without URL (422)", c.post("/agents", json={"task_id": 1, "created_by": 1, "name": "NoUrl",
      "provider": "x", "version": {"version_label": "v1", "adapter_type": "http"}}), 422)
check("all-zero weights (422)", c.post(f"/runs/{rid}/compare", json={"user_id": 1, "weights":
      {"quality": 0, "cost": 0, "latency": 0, "success": 0}}), 422)
check("unknown run (404)", c.get("/runs/99999"), 404)

print(f"\n{'ALL PASSED' if not failures else f'{failures} FAILED'}")
sys.exit(1 if failures else 0)
