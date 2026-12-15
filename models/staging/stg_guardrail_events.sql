-- One row per guardrail that triggered on a production request. SYNTHETIC data (scripts/generate_data.py).
select
    event_id,
    request_id,
    cast(occurred_at as timestamp) as occurred_at,
    guardrail,
    stage,
    action,
    action in ('blocked', 'refused') as stopped_request
from {{ ref('raw_guardrail_events') }}
