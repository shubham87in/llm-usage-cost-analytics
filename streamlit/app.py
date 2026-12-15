"""AI cost and quality: a small Streamlit app over the dbt marts.

    make build && streamlit run streamlit/app.py                     # local DuckDB build
    LLM_USAGE_BACKEND=snowflake streamlit run streamlit/app.py       # marts on Snowflake (SNOWFLAKE_* env)
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))

import data  # noqa: E402

st.set_page_config(page_title="AI cost and quality", layout="wide")


@st.cache_data(ttl=600)
def load_frames(backend: str | None = None) -> tuple[str, dict]:
    name, run = data.make_runner(backend)
    return name, data.load(run)


def fmt(value: float | None, pattern: str) -> str:
    return "n/a" if value is None else pattern.format(value)


try:
    backend, frames = load_frames()
except Exception as exc:  # missing build, missing Snowflake config: say what to do instead of a traceback
    st.error(f"Could not load the marts: {exc}")
    st.stop()

st.title("AI cost and quality")
st.caption(
    f"Nimbus AI features, from the dbt marts ({backend}). Request and price data is synthetic; eval and "
    "guardrail data is synthetic and not from a real model."
)

daily = frames["daily_cost"]
all_features = sorted(daily["feature"].unique())
all_models = sorted(daily["model"].unique())
with st.sidebar:
    st.header("Filters")
    features = st.multiselect("Feature", all_features, default=all_features)
    models = st.multiselect("Model", all_models, default=all_models)

k = data.kpis(frames, features, models)
c1, c2, c3, c4 = st.columns(4)
c1.metric("AI cost", fmt(k["ai_cost_usd"], "${:,.2f}"), help="Sum of request cost at the price in force that day")
c2.metric("Requests", f"{k['requests']:,}")
c3.metric("Cost per request", fmt(k["cost_per_request_usd"], "${:.4f}"))
c4.metric("Failure rate", fmt(k["failure_rate"], "{:.1%}"))
c5, c6, c7, c8 = st.columns(4)
c5.metric("Eval pass rate", fmt(k["eval_pass_rate"], "{:.1%}"), help="Passed / total eval cases, all runs")
c6.metric(
    "Cost per correct answer",
    fmt(k["cost_per_correct_answer_usd"], "${:.4f}"),
    help="Production cost / (successful requests x that week's eval pass rate), weeks with an eval run only",
)
c7.metric("Guardrail firings per request", fmt(k["guardrail_firings_per_request"], "{:.2%}"))
c8.metric("Guardrail stops per request", fmt(k["guardrail_stops_per_request"], "{:.2%}"))

st.subheader("Daily AI cost by feature")
cost = data.filtered(daily, features, models)
st.bar_chart(cost.pivot_table(index="request_date", columns="feature", values="cost_usd", aggfunc="sum"))

left, right = st.columns(2)
with left:
    st.subheader("Guardrail trigger rate")
    rates = data.guardrail_rates(frames, features, models)
    st.bar_chart(rates.set_index("guardrail")[["trigger_rate", "stop_rate"]], stack=False)
    st.dataframe(
        rates[["guardrail", "stage", "triggered_requests", "trigger_rate", "stop_rate"]],
        hide_index=True,
        column_config={
            "trigger_rate": st.column_config.NumberColumn(format="percent"),
            "stop_rate": st.column_config.NumberColumn(format="percent"),
        },
    )
with right:
    st.subheader("Eval pass rate by run")
    st.line_chart(data.eval_trend(frames, features, models))

st.subheader("Cost per correct answer")
st.dataframe(
    data.cost_per_correct(frames, features, models),
    hide_index=True,
    column_config={
        "cost_usd": st.column_config.NumberColumn(format="$%.2f"),
        "estimated_correct_answers": st.column_config.NumberColumn(format="%.0f"),
        "cost_per_correct_answer_usd": st.column_config.NumberColumn(format="$%.4f"),
        "cost_per_request_usd": st.column_config.NumberColumn(format="$%.4f"),
    },
)
