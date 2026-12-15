-- What a *correct* answer costs, per week, model and feature.
--
-- Production traffic has no ground truth, so correctness is estimated with that week's offline eval
-- pass rate for the same model and feature: estimated correct answers = successful requests x pass rate.
-- Weeks without an eval run, and features without evals (autocomplete), get no estimate.
-- eval_cost_per_passed_case is measured directly: what the eval run spent per case it passed.
with production as (
    select
        {{ dbt.date_trunc('week', 'request_date') }} as usage_week,
        model,
        feature,
        count(*) as requests,
        sum(case when is_success then 1 else 0 end) as successful_requests,
        sum(cost_usd) as cost_usd
    from {{ ref('fct_llm_requests') }}
    group by 1, 2, 3
),

evals as (
    select
        {{ dbt.date_trunc('week', 'run_date') }} as usage_week,
        model,
        feature,
        sum(cases) as eval_cases,
        sum(passed_cases) as eval_passed_cases,
        sum(eval_cost_usd) as eval_cost_usd
    from {{ ref('eval_score_trend') }}
    group by 1, 2, 3
)

select
    production.usage_week,
    production.model,
    production.feature,
    production.requests,
    production.successful_requests,
    production.cost_usd,
    evals.eval_passed_cases * 1.0 / nullif(evals.eval_cases, 0) as eval_pass_rate,
    production.successful_requests * evals.eval_passed_cases * 1.0 / nullif(evals.eval_cases, 0)
        as estimated_correct_answers,
    production.cost_usd / nullif(
        production.successful_requests * evals.eval_passed_cases * 1.0 / nullif(evals.eval_cases, 0), 0
    ) as cost_per_correct_answer_usd,
    production.cost_usd / nullif(production.requests, 0) as cost_per_request_usd,
    evals.eval_cost_usd / nullif(evals.eval_passed_cases, 0) as eval_cost_per_passed_case_usd
from production
left join evals
    on production.usage_week = evals.usage_week
    and production.model = evals.model
    and production.feature = evals.feature
