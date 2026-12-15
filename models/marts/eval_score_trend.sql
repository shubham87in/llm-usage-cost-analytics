-- Offline eval results per run, model and feature, with the change since the previous run.
with by_run as (
    select
        run_id,
        run_date,
        prompt_version,
        model,
        feature,
        count(*) as cases,
        sum(case when passed then 1 else 0 end) as passed_cases,
        avg(judge_score) as avg_judge_score,
        sum(eval_cost_usd) as eval_cost_usd
    from {{ ref('int_eval_results_priced') }}
    group by 1, 2, 3, 4, 5
)

select
    run_id,
    run_date,
    prompt_version,
    model,
    feature,
    cases,
    passed_cases,
    passed_cases * 1.0 / cases as pass_rate,
    avg_judge_score,
    eval_cost_usd,
    passed_cases * 1.0 / cases
        - lag(passed_cases * 1.0 / cases) over (partition by model, feature order by run_date) as pass_rate_change
from by_run
