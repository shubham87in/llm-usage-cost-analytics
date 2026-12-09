-- Cache reads are a subset of input tokens; more would mean double counting cost.
select request_id, input_tokens, cache_read_tokens
from {{ ref('stg_llm_requests') }}
where cache_read_tokens > input_tokens
