select
    request_id,
    cast(requested_at as timestamp) as requested_at,
    cast(requested_at as date) as request_date,
    cast(workspace_id as integer) as workspace_id,
    user_id,
    feature,
    model,
    cast(input_tokens as integer) as input_tokens,          -- includes cache_read_tokens
    cast(output_tokens as integer) as output_tokens,
    cast(cache_read_tokens as integer) as cache_read_tokens,
    cast(latency_ms as integer) as latency_ms,
    status,
    status = 'ok' as is_success,
    prompt_text
from {{ ref('raw_llm_requests') }}
