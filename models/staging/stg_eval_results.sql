-- One row per eval case per offline eval run. SYNTHETIC data (scripts/generate_data.py).
select
    eval_result_id,
    run_id,
    cast(run_at as timestamp) as run_at,
    cast(run_at as date) as run_date,
    prompt_version,
    model,
    feature,
    case_id,
    cast(passed as boolean) as passed,
    cast(judge_score as double) as judge_score,
    cast(input_tokens as integer) as input_tokens,
    cast(output_tokens as integer) as output_tokens
from {{ ref('raw_eval_results') }}
