-- Example queries against the semantic view (Snowflake). Each one uses metrics and dimensions
-- from one logical table, since the tables have different grains and no relationships.

-- Monthly AI cost, requests and cost per request by feature.
select * from semantic_view(
    analytics.llm_usage.llm_cost_quality
    dimensions requests.request_month, requests.feature
    metrics requests.ai_cost_usd, requests.llm_requests, requests.cost_per_request_usd
)
order by request_month, ai_cost_usd desc;

-- Guardrail trigger and stop rate by guardrail and stage.
select * from semantic_view(
    analytics.llm_usage.llm_cost_quality
    dimensions guardrails.guardrail, guardrails.stage
    metrics guardrails.guardrail_trigger_rate, guardrails.guardrail_stop_rate
)
order by guardrail_trigger_rate desc;

-- Eval pass rate and judge score per run and model.
select * from semantic_view(
    analytics.llm_usage.llm_cost_quality
    dimensions evals.run_date, evals.model
    metrics evals.eval_pass_rate, evals.avg_judge_score
)
order by run_date, model;

-- Cost per correct answer by model and feature.
select * from semantic_view(
    analytics.llm_usage.llm_cost_quality
    dimensions quality_cost.model, quality_cost.feature
    metrics quality_cost.cost_per_correct_answer_usd
)
order by cost_per_correct_answer_usd;

-- Let analysts (and Cortex Analyst) query it.
-- grant select on semantic view analytics.llm_usage.llm_cost_quality to role analyst;
