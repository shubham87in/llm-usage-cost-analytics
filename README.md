# LLM Usage & Cost Analytics (dbt + Snowflake)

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
```

## Engineering choices worth a look

- **Effective-dated pricing.** Cost is computed at the price in force on the request date (`between effective_from and effective_to`), so a price change never rewrites history. A dbt **unit test** pins the boundary day and the cache-read discount.
- **AI in the warehouse, paid once.** `classify_intent` is an adapter-dispatched macro: Cortex `AI_CLASSIFY` on Snowflake, a transparent keyword baseline everywhere else. The model is **incremental** so history is never re-classified, the most expensive mistake an AI-in-SQL pipeline can make. Turn it off with `--vars '{use_cortex_classification: false}'`.
- **Late telemetry.** `fct_llm_requests` merges on `request_id` and reprocesses a configurable lookback window (`lookback_days`), so late events are updated, not dropped or duplicated.
- **Tests that guard money.** Primary keys, relationships and accepted values, plus a `non_negative` generic test on cost, a singular test that cache reads never exceed input tokens (that would double-count cost), and a reconciliation test that the daily aggregate matches the request fact to the cent.
- **Semantic layer.** `ai_cost_usd`, `llm_requests`, `cost_per_request` (ratio) and `failure_rate` are defined once in MetricFlow YAML for BI tools and AI agents to query.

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
models/staging        typed sources: requests, effective-dated prices, workspaces
models/intermediate   pricing join, incremental prompt classification
models/marts          request fact, daily cost, unit economics, routing savings, time spine + semantic layer
macros/               classify_intent (Cortex / baseline), non_negative test
tests/                cost reconciliation, cache-read sanity
snowflake/            account setup with resource monitor, Cortex cost query
```

## License

MIT
