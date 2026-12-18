# LLM Usage & Cost Analytics (dbt + Snowflake)

[![ci](https://github.com/shubham87in/llm-usage-cost-analytics/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/shubham87in/llm-usage-cost-analytics/actions/workflows/ci.yml)

**A dbt project that turns raw LLM request telemetry into AI unit economics: what each feature, model and customer costs, who is still profitable after AI spend, and where model routing would save money.**

Every SaaS company that ships AI features now has the same question from finance: *what does the AI actually cost us, per customer?* This project answers it for a fictional company, Nimbus, from request-level telemetry. It uses the fields the OpenTelemetry GenAI conventions standardize: model, input/output/cache tokens, latency, status.

It runs on **DuckDB locally with zero setup** and on **Snowflake** with one flag. On Snowflake, prompts are classified in-warehouse with **Cortex `AI_CLASSIFY`**, incrementally, so each prompt is paid for once.

## What it finds (synthetic data, Sep–Oct 2026)

| Question | Answer from the marts |
|---|---|
| Where does the money go? | Agent runs are **11% of requests but ~86% of AI cost** (`agg_daily_feature_cost`) |
| Did October's changes work? | Cost per request for non-agent features fell **0.0115 → 0.0092 USD (−20%)** after the price change and partial routing to the small model |
| Which customers are a margin risk? | Two power workspaces moved to `watch` / `at_risk`: one Pro workspace spent **22% of its MRR** on AI in October (`workspace_unit_economics`) |
| What would routing save? | Serving `product_help` and `writing` prompts on the small model cuts their cost by **~68–73%** (`model_routing_opportunities`) |

Prices in `seeds/model_prices.csv` are **illustrative**, not any provider's list price.

## AI quality next to cost

Cost alone rewards the cheapest model, even when it gives wrong answers. Three marts put guardrail and eval data beside the spend:

| Mart | Grain | Answers |
|---|---|---|
| `guardrail_trigger_rates` | day × feature × model × guardrail | How often each guardrail fires (prompt injection, topic scope, SQL policy, PII, groundedness), as a share of requests, and how many requests it stopped |
| `eval_score_trend` | eval run × model × feature | Offline eval pass rate, mean LLM-judge score and eval cost per run, with the change since the last run |
| `cost_per_correct_answer` | week × model × feature | Production cost divided by *estimated* correct answers (successful requests × that week's eval pass rate for the same model and feature) |

**The eval and guardrail data is synthetic.** `scripts/generate_data.py` generates 2,560 eval results (8 weekly runs × 2 models × 4 features × 40 cases) and 754 guardrail events on the existing requests, with a separate random seed so the cost data is unchanged. It plants three stories: new prompts from 2026-10-12 help `sql_assistant`, a bad summarizer prompt hurts the large model in one run, and the small model trips the groundedness check more often. These are not results from a real model or from the guardrails in the other repos.

What the marts show on that data (from `make build` on DuckDB):

| Question | Answer from the marts |
|---|---|
| Which guardrail fires most? | Groundedness on **1.75%** of requests (flag only). SQL policy fires on 1.21% and blocks every one (161 requests). Prompt injection fires on 0.44% (`guardrail_trigger_rates`) |
| Where? | Agent runs: groundedness **5.9%**, SQL policy **4.2%**. Summarizer: groundedness 3.7%, PII 2.7% |
| Did routing chat to the small model cost quality? | Since 2026-10-15, chat on the small model trips groundedness on **2.6%** of requests vs **1.3%** on the large model |
| Did the v2 prompts work? | `sql_assistant` pass rate **0.82 → 0.94** (large) and 0.62 → 0.72 (small), mean of runs before vs after (`eval_score_trend`) |
| Would CI have caught the bad summarizer prompt? | The 2026-09-28 run shows the large model at **0.63, −0.18** vs the previous run, recovering to 0.90 a week later |
| Is the small model still cheaper once accuracy counts? | For chat, yes: **$0.0035** per estimated correct answer vs **$0.0102** on the large model. The small model's lower pass rate (0.80 vs 0.92) cuts its cost advantage from 3.5× to 2.9× (`cost_per_correct_answer`) |

Weeks without an eval run, and `autocomplete` (no evals), get no estimate (13 of 48 rows). Two tests guard the marts: one checks that every guardrail event lands in exactly one row, the other checks each mart's grain. A unit test pins the cost-per-correct-answer arithmetic.

## Snowflake semantic view and Streamlit app

**Semantic view.** [`snowflake/semantic_view.sql`](snowflake/semantic_view.sql) defines `llm_cost_quality`, a Snowflake [semantic view](https://docs.snowflake.com/en/user-guide/views-semantic/overview) over four marts: requests (`fct_llm_requests`), guardrails (`guardrail_trigger_rates`), evals (`eval_score_trend`) and cost per correct answer. It carries 12 metrics with synonyms and comments, so Cortex Analyst, BI tools and plain SQL (`SELECT ... FROM SEMANTIC_VIEW(...)`, examples in [`semantic_view_queries.sql`](snowflake/semantic_view_queries.sql)) share one definition of AI cost per request, failure rate, guardrail trigger and stop rate, eval pass rate, judge score and cost per correct answer. The tables have different grains and no shared key, so each metric is queried with its own table's dimensions.

It has **not been created on a Snowflake account yet** (no credentials in the session that built it). What is checked: `make semantic-view-check` (run in CI) parses the definition and, on the DuckDB build, confirms each logical table's primary key is unique, evaluates every fact and dimension, evaluates every metric overall and grouped by each dimension, and reconciles total cost and requests with `agg_daily_feature_cost`. A renamed mart column fails the build. Its output on the synthetic data:

| Metric | Value (all data) |
|---|---:|
| `requests.ai_cost_usd` | 847.6678 |
| `requests.llm_requests` | 13,293 |
| `requests.cost_per_request_usd` | 0.0638 |
| `requests.failure_rate` | 0.0384 |
| `guardrails.guardrail_trigger_rate` (mean across the 5 guardrails) | 0.0113 |
| `guardrails.guardrail_stop_rate` (mean across the 5 guardrails) | 0.0055 |
| `evals.eval_pass_rate` | 0.7562 |
| `evals.avg_judge_score` | 0.7301 |
| `quality_cost.cost_per_correct_answer_usd` | 0.0823 |

**Streamlit app.** [`streamlit/app.py`](streamlit/app.py) reads the same marts: headline cost and quality numbers, daily cost by feature, guardrail trigger and stop rate, eval pass rate by run and model, and cost per correct answer, all filterable by feature and model. It reads the local DuckDB build by default, or Snowflake with `LLM_USAGE_BACKEND=snowflake` and the `SNOWFLAKE_*` variables from `profiles.yml` (needs `snowflake-connector-python`; not run against Snowflake yet). Queries are fixed SQL; filters apply in pandas. Its headline numbers use the same formulas as the semantic view, except the guardrail tiles, which show firings per request across all guardrails. `make app-test` (run in CI) checks the numbers against the semantic view check and renders the app headless.

```bash
make build && make app     # http://localhost:8501
```

![Streamlit app on the DuckDB build (synthetic data)](docs/streamlit-app.png)

## Lineage

```mermaid
flowchart LR
    R[(raw_llm_requests)] --> S1[stg_llm_requests]
    P[(model_prices<br/>effective-dated)] --> S2[stg_model_prices]
    W[(raw_workspaces)] --> S3[stg_workspaces]
    S1 & S2 --> I1[int_requests_priced]
    S1 --> I2[int_prompt_intents<br/>incremental · Cortex AI_CLASSIFY]
    I1 & I2 & S3 --> F[fct_llm_requests<br/>incremental merge + lookback]
    F --> A1[agg_daily_feature_cost]
    F & S3 --> A2[workspace_unit_economics]
    F & S2 --> A3[model_routing_opportunities]
    F --> SL{{Semantic layer<br/>ai_cost_usd · cost_per_request · failure_rate}}
    E[(raw_eval_results<br/>synthetic)] --> S4[stg_eval_results]
    G[(raw_guardrail_events<br/>synthetic)] --> S5[stg_guardrail_events]
    S4 & S2 --> I3[int_eval_results_priced]
    I3 --> Q1[eval_score_trend]
    F & S5 --> Q2[guardrail_trigger_rates]
    F & Q1 --> Q3[cost_per_correct_answer]
```

## Engineering choices worth a look

- **Effective-dated pricing.** Cost is computed at the price in force on the request date (`between effective_from and effective_to`), so a price change never rewrites history. A dbt **unit test** pins the boundary day and the cache-read discount.
- **AI in the warehouse, paid once.** `classify_intent` is an adapter-dispatched macro: Cortex `AI_CLASSIFY` on Snowflake, a transparent keyword baseline everywhere else. The model is **incremental** so history is never re-classified, the most expensive mistake an AI-in-SQL pipeline can make. Turn it off with `--vars '{use_cortex_classification: false}'`.
- **Late telemetry.** `fct_llm_requests` merges on `request_id` and reprocesses a configurable lookback window (`lookback_days`), so late events are updated, not dropped or duplicated.
- **Tests that guard money.** Primary keys, relationships and accepted values, plus a `non_negative` generic test on cost, a singular test that cache reads never exceed input tokens (that would double-count cost), and a reconciliation test that the daily aggregate matches the request fact to the cent.
- **Semantic layer.** `ai_cost_usd`, `llm_requests`, `cost_per_request` (ratio) and `failure_rate` are defined once in MetricFlow YAML for BI tools and AI agents to query, and as a Snowflake semantic view (with the AI-quality metrics) for Cortex Analyst.

## Run it

```bash
git clone https://github.com/shubham87in/llm-usage-cost-analytics && cd llm-usage-cost-analytics
python -m venv .venv && source .venv/bin/activate
make install
make build          # dbt seed + dbt build on DuckDB: models, unit tests, data tests
```

On Snowflake: run `snowflake/setup.sql` once, export the `SNOWFLAKE_*` variables from `profiles.yml`, then `make snowflake`. `snowflake/cortex_cost_check.sql` shows what the classification step itself cost.

Regenerate the data with `make data` (seeded, so CI checks it is reproducible).

## Layout

```
models/staging        typed sources: requests, effective-dated prices, workspaces, eval results, guardrail events
models/intermediate   pricing join, incremental prompt classification, eval pricing
models/marts          request fact, daily cost, unit economics, routing savings, AI-quality marts,
                      time spine + semantic layer
macros/               classify_intent (Cortex / baseline), non_negative and between_zero_and_one tests
tests/                cost reconciliation, cache-read sanity, guardrail reconciliation, mart grains
snowflake/            account setup with resource monitor, Cortex cost query, semantic view + example queries
streamlit/            Streamlit app over the marts (DuckDB or Snowflake) and its tests
scripts/              seeded data generator, semantic view check
```

## License

MIT
