"""Generate synthetic LLM request telemetry for the fictional SaaS company Nimbus.

Shape follows the OpenTelemetry GenAI semantic conventions (model, input/output tokens, latency).
Prices in seeds/model_prices.csv are ILLUSTRATIVE, not any provider's real price list.
"""

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "seeds"
rng = random.Random(11)
START = datetime(2026, 9, 1)
DAYS = 61

FEATURES = {  # feature: (weight, default model, input tokens mean, output tokens mean)
    "chat": (0.45, "nimbus-large", 1800, 450),
    "sql_assistant": (0.25, "nimbus-large", 3500, 300),
    "summarizer": (0.2, "nimbus-large", 6000, 250),
    "autocomplete": (0.1, "nimbus-small", 400, 40),
    "agent": (0.03, "nimbus-large", 150000, 6000),  # one row per agent run: many steps, long contexts
}
PROMPTS = {
    "chat": ["How do I share a dashboard with my team?", "Explain why my chart is empty",
             "What's new in the latest release?", "Help me write a status update"],
    "sql_assistant": ["Write SQL for weekly active users by plan", "Fix this query: select * form orders",
                      "Join orders to customers and sum revenue", "Why is my SQL slow on the events table?"],
    "summarizer": ["Summarize this meeting transcript", "Summarize the Q3 board deck",
                   "Give me the key points from this support thread"],
    "autocomplete": ["select count(*) from", "revenue by"],
    "agent": ["Investigate why signups dropped last week and draft a summary",
              "Build a churn report for enterprise accounts and email it to me"],
}


def main() -> None:
    OUT.mkdir(exist_ok=True)
    workspaces = []
    for w in range(1, 61):
        plan = rng.choices(["free", "pro", "enterprise"], [0.4, 0.45, 0.15])[0]
        mrr = {"free": 0, "pro": rng.choice([49, 99, 199]), "enterprise": rng.choice([1500, 3000, 6000])}[plan]
        workspaces.append({"workspace_id": w, "plan": plan, "mrr_usd": mrr,
                           "region": rng.choice(["NA", "EMEA", "APAC"])})
    activity = {w["workspace_id"]: {"free": 1, "pro": 3, "enterprise": 12}[w["plan"]] for w in workspaces}
    # A few heavy "power" workspaces make unit economics interesting.
    power = {7, 23}
    for w in power:
        activity[w] *= 4

    requests = []
    rid = 0
    for d in range(DAYS):
        day = START + timedelta(days=d)
        for ws in workspaces:
            n = max(0, int(rng.gauss(activity[ws["workspace_id"]], activity[ws["workspace_id"]] * 0.3)))
            for _ in range(n):
                weights = [f[0] for f in FEATURES.values()]
                if ws["workspace_id"] in power:
                    weights[-1] = 0.5  # power users lean on the agent
                feature = rng.choices(list(FEATURES), weights)[0]
                _, model, tin, tout = FEATURES[feature]
                # Mid-October the team routed autocomplete and simple chat to the small model.
                if day >= datetime(2026, 10, 15) and feature == "chat" and rng.random() < 0.3:
                    model = "nimbus-small"
                status = rng.choices(["ok", "error", "timeout"], [0.96, 0.03, 0.01])[0]
                input_tokens = max(10, int(rng.gauss(tin, tin * 0.35)))
                cached = int(input_tokens * rng.uniform(0.2, 0.6)) if feature in {"chat", "sql_assistant"} else 0
                rid += 1
                requests.append({
                    "request_id": f"req_{rid:07d}",
                    "requested_at": (day + timedelta(seconds=rng.randint(0, 86399))).isoformat(sep=" "),
                    "workspace_id": ws["workspace_id"],
                    "user_id": f"u{ws['workspace_id']:03d}_{rng.randint(1, 8)}",
                    "feature": feature,
                    "model": model,
                    "input_tokens": input_tokens,
                    "output_tokens": 0 if status != "ok" else max(5, int(rng.gauss(tout, tout * 0.4))),
                    "cache_read_tokens": cached,
                    "latency_ms": int(rng.lognormvariate(6.8 if model == "nimbus-large" else 5.6, 0.4)),
                    "status": status,
                    "prompt_text": rng.choice(PROMPTS[feature]),
                })
    prices = [
        {"model": "nimbus-large", "effective_from": "2026-01-01", "effective_to": "2026-09-30",
         "input_usd_per_mtok": 3.0, "output_usd_per_mtok": 15.0, "cache_read_usd_per_mtok": 0.3},
        {"model": "nimbus-large", "effective_from": "2026-10-01", "effective_to": "2099-12-31",
         "input_usd_per_mtok": 2.5, "output_usd_per_mtok": 12.5, "cache_read_usd_per_mtok": 0.25},
        {"model": "nimbus-small", "effective_from": "2026-01-01", "effective_to": "2099-12-31",
         "input_usd_per_mtok": 0.8, "output_usd_per_mtok": 4.0, "cache_read_usd_per_mtok": 0.08},
    ]
    for name, rows in [("raw_llm_requests", requests), ("raw_workspaces", workspaces), ("model_prices", prices)]:
        with open(OUT / f"{name}.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    print(f"{len(requests)} requests, {len(workspaces)} workspaces")


if __name__ == "__main__":
    main()
