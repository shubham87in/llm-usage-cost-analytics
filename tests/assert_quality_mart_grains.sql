-- The three AI-quality marts have one row per declared grain.
select 'guardrail_trigger_rates' as mart, count(*) as duplicates
from (
    select request_date, feature, model, guardrail
    from {{ ref('guardrail_trigger_rates') }}
    group by 1, 2, 3, 4 having count(*) > 1
) as d
having count(*) > 0
union all
select 'eval_score_trend', count(*)
from (
    select run_id, model, feature from {{ ref('eval_score_trend') }} group by 1, 2, 3 having count(*) > 1
) as d
having count(*) > 0
union all
select 'cost_per_correct_answer', count(*)
from (
    select usage_week, model, feature from {{ ref('cost_per_correct_answer') }} group by 1, 2, 3 having count(*) > 1
) as d
having count(*) > 0
