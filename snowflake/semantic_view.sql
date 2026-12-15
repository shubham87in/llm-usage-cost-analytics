-- Snowflake semantic view over the cost and AI-quality marts.
--
-- One governed definition of the main metrics for Cortex Analyst, BI tools and plain SQL
-- (SELECT ... FROM SEMANTIC_VIEW(...)). Run after `make snowflake` has built the marts into
-- analytics.llm_usage (see setup.sql); change the database/schema here if you build elsewhere.
--
-- The four logical tables have different grains and no shared key, so there are no relationships:
-- query each table's metrics with that table's dimensions (examples in semantic_view_queries.sql).
-- Every expression below is also evaluated against the DuckDB build by
-- scripts/check_semantic_view.py, which CI runs, so a renamed mart column fails the build.

create or replace semantic view analytics.llm_usage.llm_cost_quality

  tables (
    requests as analytics.llm_usage.fct_llm_requests
      primary key (request_id)
      with synonyms = ('llm requests', 'ai requests', 'llm calls')
      comment = 'One row per LLM request from the AI features, priced at the model price in force that day.',
    guardrails as analytics.llm_usage.guardrail_trigger_rates
      primary key (request_date, feature, model, guardrail)
      with synonyms = ('guardrail events', 'safety checks')
      comment = 'Per day, feature, model and guardrail: requests, requests the guardrail fired on, and requests it stopped. Synthetic data.',
    evals as analytics.llm_usage.eval_score_trend
      primary key (run_id, model, feature)
      with synonyms = ('eval runs', 'offline evals')
      comment = 'Offline eval results per run, model and feature. Synthetic data.',
    quality_cost as analytics.llm_usage.cost_per_correct_answer
      primary key (usage_week, model, feature)
      comment = 'Weekly production cost next to estimated correct answers (successful requests x that week''s eval pass rate).'
  )

  facts (
    requests.cost_usd as cost_usd
      comment = 'Uncached input + cache reads + output tokens at the effective price, USD.',
    requests.total_tokens as total_tokens,
    requests.latency_ms as latency_ms,
    requests.failed_flag as case when is_success then 0 else 1 end,
    guardrails.traffic as requests
      comment = 'Requests on that day, feature and model (repeated on each guardrail row).',
    guardrails.triggered_requests as triggered_requests,
    guardrails.stopped_requests as stopped_requests,
    evals.cases as cases,
    evals.passed_cases as passed_cases,
    evals.judge_score_x_cases as avg_judge_score * cases,
    evals.eval_cost_usd as eval_cost_usd,
    quality_cost.production_cost_usd as cost_usd,
    quality_cost.estimated_correct_answers as estimated_correct_answers,
    quality_cost.estimated_cost_usd as case when estimated_correct_answers is not null then cost_usd end
      comment = 'Cost of the weeks that have a correctness estimate, so the ratio compares like with like.'
  )

  dimensions (
    requests.request_date as request_date
      with synonyms = ('day', 'date')
      comment = 'Date of the request (UTC).',
    requests.request_month as date_trunc('month', request_date)
      comment = 'First day of the request month.',
    requests.feature as feature
      with synonyms = ('product feature', 'surface')
      comment = 'chat, sql_assistant, summarizer, autocomplete or agent.',
    requests.model as model
      with synonyms = ('llm', 'model name'),
    requests.intent as intent
      comment = 'Prompt intent: Cortex AI_CLASSIFY on Snowflake, keyword baseline elsewhere.',
    requests.plan as plan
      with synonyms = ('pricing plan', 'tier'),
    requests.status as status
      comment = 'ok, error or timeout.',
    guardrails.request_date as request_date,
    guardrails.feature as feature,
    guardrails.model as model,
    guardrails.guardrail as guardrail
      with synonyms = ('guardrail type', 'check')
      comment = 'prompt_injection, topic_scope, pii, groundedness or sql_policy.',
    guardrails.stage as stage
      comment = 'Where the guardrail runs: input, tool or output.',
    evals.run_id as run_id,
    evals.run_date as run_date,
    evals.prompt_version as prompt_version,
    evals.model as model,
    evals.feature as feature,
    quality_cost.usage_week as usage_week
      comment = 'Week of the production traffic (week start).',
    quality_cost.model as model,
    quality_cost.feature as feature
  )

  metrics (
    requests.ai_cost_usd as sum(requests.cost_usd)
      with synonyms = ('ai spend', 'llm cost', 'cost')
      comment = 'Total LLM cost in USD.',
    requests.llm_requests as count(requests.request_id)
      with synonyms = ('request count', 'calls'),
    requests.llm_tokens as sum(requests.total_tokens),
    requests.cost_per_request_usd as sum(requests.cost_usd) / nullif(count(requests.request_id), 0),
    requests.failure_rate as sum(requests.failed_flag) / nullif(count(requests.request_id), 0)
      comment = 'Share of requests that ended in error or timeout.',
    requests.avg_latency_ms as avg(requests.latency_ms),
    guardrails.guardrail_trigger_rate as sum(guardrails.triggered_requests) / nullif(sum(guardrails.traffic), 0)
      with synonyms = ('guardrail rate', 'trigger rate')
      comment = 'Share of requests a guardrail fired on. Group by guardrail: without it this is the mean rate across guardrails.',
    guardrails.guardrail_stop_rate as sum(guardrails.stopped_requests) / nullif(sum(guardrails.traffic), 0)
      comment = 'Share of requests a guardrail blocked or refused (vs redacted or flagged and still answered).',
    evals.eval_pass_rate as sum(evals.passed_cases) / nullif(sum(evals.cases), 0)
      with synonyms = ('eval accuracy', 'pass rate'),
    evals.avg_judge_score as sum(evals.judge_score_x_cases) / nullif(sum(evals.cases), 0)
      comment = 'Case-weighted mean LLM-judge score (0-1).',
    evals.total_eval_cost_usd as sum(evals.eval_cost_usd),
    quality_cost.cost_per_correct_answer_usd as
      sum(quality_cost.estimated_cost_usd) / nullif(sum(quality_cost.estimated_correct_answers), 0)
      with synonyms = ('cost per correct answer', 'cost per good answer')
      comment = 'Production cost / estimated correct answers, over weeks and features that have an eval estimate.'
  )

  comment = 'AI cost and AI quality (guardrails, evals, cost per correct answer) for the Nimbus AI features. Built by dbt project llm-usage-cost-analytics.';
