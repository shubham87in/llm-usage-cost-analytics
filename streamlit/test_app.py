"""Tests for the Streamlit app against the DuckDB build (run `make build` first).

    pytest streamlit
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DB = ROOT / "llm_usage.duckdb"
sys.path.insert(0, str(HERE))

import data  # noqa: E402

pytestmark = pytest.mark.skipif(not DB.exists(), reason="run `make build` first")


@pytest.fixture(scope="module")
def frames():
    return data.load(data.duckdb_runner(DB))


@pytest.fixture(scope="module")
def everything(frames):
    d = frames["daily_cost"]
    return sorted(d["feature"].unique()), sorted(d["model"].unique())


def _semantic_view_checker():
    spec = importlib.util.spec_from_file_location("check_semantic_view", ROOT / "scripts" / "check_semantic_view.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod  # dataclasses look the module up while the class is built
    spec.loader.exec_module(mod)
    return mod


def test_every_query_returns_rows(frames):
    for name, df in frames.items():
        assert len(df) > 0, name


def test_kpis_match_the_semantic_view_metrics(frames, everything):
    failures, overall = _semantic_view_checker().check(DB)
    assert failures == []
    metrics = dict(overall)
    k = data.kpis(frames, *everything)
    assert k["ai_cost_usd"] == pytest.approx(metrics["requests.ai_cost_usd"])
    assert k["requests"] == metrics["requests.llm_requests"]
    assert k["cost_per_request_usd"] == pytest.approx(metrics["requests.cost_per_request_usd"])
    assert k["failure_rate"] == pytest.approx(metrics["requests.failure_rate"])
    assert k["eval_pass_rate"] == pytest.approx(metrics["evals.eval_pass_rate"])
    assert k["cost_per_correct_answer_usd"] == pytest.approx(metrics["quality_cost.cost_per_correct_answer_usd"])


def test_guardrail_rates_match_the_mart(frames, everything):
    rates = data.guardrail_rates(frames, *everything).set_index("guardrail")
    g = frames["guardrails"]
    for guardrail, rows in g.groupby("guardrail"):
        assert rates.loc[guardrail, "trigger_rate"] == pytest.approx(
            rows["triggered_requests"].sum() / rows["requests"].sum()
        )
    assert (rates["stop_rate"] <= rates["trigger_rate"]).all()


def test_filters_narrow_every_number(frames, everything):
    features, models = everything
    full = data.kpis(frames, features, models)
    chat_small = data.kpis(frames, ["chat"], ["nimbus-small"])
    assert 0 < chat_small["ai_cost_usd"] < full["ai_cost_usd"]
    assert 0 < chat_small["requests"] < full["requests"]
    empty = data.kpis(frames, [], [])
    assert empty["requests"] == 0 and empty["cost_per_request_usd"] is None and empty["eval_pass_rate"] is None


def test_cost_per_correct_skips_weeks_without_an_estimate(frames, everything):
    out = data.cost_per_correct(frames, *everything)
    assert "autocomplete" not in set(out["feature"])  # no evals for autocomplete
    assert out["cost_per_correct_answer_usd"].notna().all()
    assert (out["cost_per_correct_answer_usd"] >= out["cost_per_request_usd"]).all()


def test_unknown_backend_is_rejected():
    with pytest.raises(ValueError):
        data.make_runner("bigquery")


def test_load_coerces_snowflake_decimals():
    from decimal import Decimal

    def fake(sql: str) -> pd.DataFrame:
        return pd.DataFrame({"request_date": ["2026-10-01"], "feature": ["chat"], "model": ["m"], "cost_usd": [Decimal("1.5")]})

    frames = data.load(fake)
    df = frames["daily_cost"]
    assert df["cost_usd"].dtype.kind == "f" and str(df["request_date"].dtype).startswith("datetime64")


def test_app_renders_headless():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(HERE / "app.py"), default_timeout=60).run()
    assert not at.exception, at.exception
    assert not at.error
    labels = [m.label for m in at.metric]
    assert "AI cost" in labels and "Cost per correct answer" in labels and "Eval pass rate" in labels
    at.sidebar.multiselect[0].set_value(["chat"]).run()
    assert not at.exception
    requests = next(m for m in at.metric if m.label == "Requests")
    assert int(requests.value.replace(",", "")) < 13293
