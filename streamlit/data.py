"""Read the cost and AI-quality marts for the Streamlit app, from DuckDB (default) or Snowflake.

Kept free of Streamlit so it can be tested on its own. Every query is fixed SQL over the marts and
runs unchanged on both engines; filtering by feature and model happens in pandas, so no user input
is ever put into SQL.

    LLM_USAGE_BACKEND=duckdb     (default) reads LLM_USAGE_DUCKDB, or llm_usage.duckdb at the repo root
    LLM_USAGE_BACKEND=snowflake  reads the marts with the SNOWFLAKE_* variables from profiles.yml
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DUCKDB = ROOT / "llm_usage.duckdb"

Runner = Callable[[str], pd.DataFrame]

QUERIES: dict[str, str] = {
    "daily_cost": """
        select request_date, feature, model, requests, failed_requests, cost_usd, p95_latency_ms
        from agg_daily_feature_cost
        order by request_date, feature, model
    """,
    "guardrails": """
        select request_date, feature, model, guardrail, stage, requests, triggered_requests, stopped_requests
        from guardrail_trigger_rates
        order by request_date, feature, model, guardrail
    """,
    "evals": """
        select run_id, run_date, prompt_version, model, feature, cases, passed_cases, avg_judge_score, eval_cost_usd
        from eval_score_trend
        order by run_date, model, feature
    """,
    "cost_per_correct": """
        select usage_week, model, feature, requests, successful_requests, cost_usd, estimated_correct_answers
        from cost_per_correct_answer
        order by usage_week, model, feature
    """,
}


def duckdb_runner(path: Path | str | None = None) -> Runner:
    import duckdb

    db = Path(path or os.environ.get("LLM_USAGE_DUCKDB") or DEFAULT_DUCKDB)
    if not db.exists():
        raise FileNotFoundError(f"{db} not found: run `make build` first")

    def run(sql: str) -> pd.DataFrame:
        with duckdb.connect(str(db), read_only=True) as con:
            return con.execute(sql).df()

    return run


def snowflake_runner() -> Runner:
    import snowflake.connector  # optional: pip install snowflake-connector-python

    con = snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        authenticator=os.environ.get("SNOWFLAKE_AUTHENTICATOR", "externalbrowser"),
        password=os.environ.get("SNOWFLAKE_PASSWORD"),
        role=os.environ.get("SNOWFLAKE_ROLE", "TRANSFORMER"),
        warehouse=os.environ.get("SNOWFLAKE_WAREHOUSE", "TRANSFORMING"),
        database=os.environ.get("SNOWFLAKE_DATABASE", "ANALYTICS"),
        schema=os.environ.get("SNOWFLAKE_SCHEMA", "LLM_USAGE"),
    )

    def run(sql: str) -> pd.DataFrame:
        cur = con.cursor()
        try:
            cur.execute(sql)
            cols = [c[0].lower() for c in cur.description]
            return pd.DataFrame(cur.fetchall(), columns=cols)
        finally:
            cur.close()

    return run


def make_runner(backend: str | None = None) -> tuple[str, Runner]:
    backend = (backend or os.environ.get("LLM_USAGE_BACKEND") or "duckdb").lower()
    if backend == "snowflake":
        return backend, snowflake_runner()
    if backend == "duckdb":
        return backend, duckdb_runner()
    raise ValueError(f"LLM_USAGE_BACKEND must be duckdb or snowflake, not {backend!r}")


def load(run: Runner) -> dict[str, pd.DataFrame]:
    frames = {name: run(sql) for name, sql in QUERIES.items()}
    for df in frames.values():
        for col in ("request_date", "run_date", "usage_week"):
            if col in df:
                df[col] = pd.to_datetime(df[col])
        for col in df.columns:  # Snowflake returns NUMBER as Decimal
            if df[col].dtype == object and len(df) and not isinstance(df[col].iloc[0], str):
                try:
                    df[col] = pd.to_numeric(df[col])
                except (TypeError, ValueError):
                    pass
    return frames


def filtered(df: pd.DataFrame, features: list[str], models: list[str]) -> pd.DataFrame:
    return df[df["feature"].isin(features) & df["model"].isin(models)]


def ratio(num: float, den: float) -> float | None:
    return float(num) / float(den) if den else None


def kpis(frames: dict[str, pd.DataFrame], features: list[str], models: list[str]) -> dict[str, Any]:
    """Headline numbers. Cost, failure rate, eval pass rate and cost per correct answer use the same formulas
    as the semantic view's metrics; the guardrail numbers are firings per request (see below)."""
    cost = filtered(frames["daily_cost"], features, models)
    guard = filtered(frames["guardrails"], features, models)
    ev = filtered(frames["evals"], features, models)
    cpc = filtered(frames["cost_per_correct"], features, models)
    estimated = cpc[cpc["estimated_correct_answers"].notna()]
    traffic = guard.drop_duplicates(["request_date", "feature", "model"])["requests"].sum()
    return {
        "ai_cost_usd": float(cost["cost_usd"].sum()),
        "requests": int(cost["requests"].sum()),
        "cost_per_request_usd": ratio(cost["cost_usd"].sum(), cost["requests"].sum()),
        "failure_rate": ratio(cost["failed_requests"].sum(), cost["requests"].sum()),
        # Requests with at least one guardrail firing can't be recovered from the per-guardrail mart, so the
        # headline is guardrail firings per request; the per-guardrail chart has the exact rates.
        "guardrail_firings_per_request": ratio(guard["triggered_requests"].sum(), traffic),
        "guardrail_stops_per_request": ratio(guard["stopped_requests"].sum(), traffic),
        "eval_pass_rate": ratio(ev["passed_cases"].sum(), ev["cases"].sum()),
        "cost_per_correct_answer_usd": ratio(
            estimated["cost_usd"].sum(), estimated["estimated_correct_answers"].sum()
        ),
    }


def guardrail_rates(frames: dict[str, pd.DataFrame], features: list[str], models: list[str]) -> pd.DataFrame:
    g = filtered(frames["guardrails"], features, models)
    out = g.groupby(["guardrail", "stage"], as_index=False)[["requests", "triggered_requests", "stopped_requests"]].sum()
    out["trigger_rate"] = out["triggered_requests"] / out["requests"]
    out["stop_rate"] = out["stopped_requests"] / out["requests"]
    return out.sort_values("trigger_rate", ascending=False).reset_index(drop=True)


def eval_trend(frames: dict[str, pd.DataFrame], features: list[str], models: list[str]) -> pd.DataFrame:
    e = filtered(frames["evals"], features, models)
    out = e.groupby(["run_date", "model"], as_index=False)[["cases", "passed_cases"]].sum()
    out["pass_rate"] = out["passed_cases"] / out["cases"]
    return out.pivot(index="run_date", columns="model", values="pass_rate")


def cost_per_correct(frames: dict[str, pd.DataFrame], features: list[str], models: list[str]) -> pd.DataFrame:
    c = filtered(frames["cost_per_correct"], features, models)
    c = c[c["estimated_correct_answers"].notna()]
    out = c.groupby(["feature", "model"], as_index=False)[["cost_usd", "estimated_correct_answers", "requests"]].sum()
    out["cost_per_correct_answer_usd"] = out["cost_usd"] / out["estimated_correct_answers"]
    out["cost_per_request_usd"] = out["cost_usd"] / out["requests"]
    return out.sort_values(["feature", "model"]).reset_index(drop=True)
