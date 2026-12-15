"""Generate synthetic LLM request telemetry for the fictional SaaS company Nimbus.

Shape follows the OpenTelemetry GenAI semantic conventions (model, input/output tokens, latency).
Prices in seeds/model_prices.csv are ILLUSTRATIVE, not any provider's real price list.

Also generates SYNTHETIC AI-quality telemetry next to the cost data (``generate_quality``):
weekly offline eval runs (seeds/raw_eval_results.csv) and guardrail events on production
requests (seeds/raw_guardrail_events.csv). These are made-up numbers with planted stories,
not results from any real model or the guardrails in the other repos. They use their own random
generator, so the request telemetry above is unchanged.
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
    generate_quality(requests)


# --- synthetic AI-quality telemetry -------------------------------------------------------------------

EVAL_FEATURES = {  # feature: (pass probability large, small, input tokens mean, output tokens mean)
    "chat": (0.92, 0.86, 1800, 450),
    "sql_assistant": (0.85, 0.62, 3500, 300),
    "summarizer": (0.90, 0.80, 6000, 250),
    "agent": (0.70, 0.35, 40000, 3000),
}
CASES_PER_FEATURE = 40
# guardrail: (stage, action, rate by feature); a request can trigger several guardrails
GUARDRAILS = {
    "prompt_injection": ("input", "blocked",
                         {"chat": 0.004, "sql_assistant": 0.004, "summarizer": 0.006, "autocomplete": 0.0, "agent": 0.01}),
    "topic_scope": ("input", "refused",
                    {"chat": 0.02, "sql_assistant": 0.005, "summarizer": 0.003, "autocomplete": 0.0, "agent": 0.008}),
    "sql_policy": ("tool", "blocked",
                   {"chat": 0.0, "sql_assistant": 0.03, "summarizer": 0.0, "autocomplete": 0.0, "agent": 0.05}),
    "pii": ("output", "redacted",
            {"chat": 0.01, "sql_assistant": 0.005, "summarizer": 0.03, "autocomplete": 0.0, "agent": 0.02}),
    "groundedness": ("output", "flagged",
                     {"chat": 0.01, "sql_assistant": 0.0, "summarizer": 0.04, "autocomplete": 0.0, "agent": 0.06}),
}


def generate_quality(requests: list[dict]) -> None:
    """Planted stories: v2 prompts (from 2026-10-12) lift sql_assistant on both models; a bad summarizer
    prompt regresses the large model in the 2026-09-28 run only; the small model trips the groundedness
    check about twice as often as the large one."""
    q = random.Random(23)
    evals = []
    run_day = START + timedelta(days=(7 - START.weekday()) % 7)  # first Monday
    run = 0
    while run_day < START + timedelta(days=DAYS):
        run += 1
        version = "v2" if run_day >= datetime(2026, 10, 12) else "v1"
        for model in ("nimbus-large", "nimbus-small"):
            for feature, (p_large, p_small, tin, tout) in EVAL_FEATURES.items():
                p = p_large if model == "nimbus-large" else p_small
                if feature == "sql_assistant" and version == "v2":
                    p += 0.10
                if feature == "summarizer" and model == "nimbus-large" and run_day == datetime(2026, 9, 28):
                    p -= 0.30
                for case in range(1, CASES_PER_FEATURE + 1):
                    passed = q.random() < p
                    evals.append({
                        "eval_result_id": f"ev_{run:02d}_{model}_{feature}_{case:02d}",
                        "run_id": f"run_{run:02d}",
                        "run_at": (run_day + timedelta(hours=3)).isoformat(sep=" "),
                        "prompt_version": version,
                        "model": model,
                        "feature": feature,
                        "case_id": f"{feature}-{case:02d}",
                        "passed": str(passed).lower(),
                        "judge_score": round(q.uniform(0.7, 1.0) if passed else q.uniform(0.1, 0.6), 3),
                        "input_tokens": max(10, int(q.gauss(tin, tin * 0.2))),
                        "output_tokens": max(5, int(q.gauss(tout, tout * 0.3))),
                    })
        run_day += timedelta(days=7)

    events = []
    for r in requests:
        for guardrail, (stage, action, rates) in GUARDRAILS.items():
            rate = rates[r["feature"]] * (2 if guardrail == "groundedness" and r["model"] == "nimbus-small" else 1)
            if q.random() < rate:
                at = datetime.fromisoformat(r["requested_at"]) + timedelta(milliseconds=q.randint(5, 2000))
                events.append({
                    "event_id": f"gr_{len(events) + 1:06d}",
                    "request_id": r["request_id"],
                    "occurred_at": at.isoformat(sep=" ", timespec="seconds"),
                    "guardrail": guardrail,
                    "stage": stage,
                    "action": action,
                })
    for name, rows in [("raw_eval_results", evals), ("raw_guardrail_events", events)]:
        with open(OUT / f"{name}.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    print(f"{len(evals)} eval results, {len(events)} guardrail events (synthetic)")


if __name__ == "__main__":
    main()
