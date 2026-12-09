select
    request_date,
    feature,
    model,
    count(*) as requests,
    sum(case when is_success then 0 else 1 end) as failed_requests,
    sum(total_tokens) as total_tokens,
    sum(cost_usd) as cost_usd,
    sum(cost_usd) / count(*) * 1000 as cost_per_1k_requests,
    avg(latency_ms) as avg_latency_ms,
    percentile_cont(0.95) within group (order by latency_ms) as p95_latency_ms
from {{ ref('fct_llm_requests') }}
group by 1, 2, 3
