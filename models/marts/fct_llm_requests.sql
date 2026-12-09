{{ config(
    materialized='incremental',
    unique_key='request_id',
    incremental_strategy='merge' if target.type == 'snowflake' else 'delete+insert',
    on_schema_change='append_new_columns'
) }}

select
    priced.request_id,
    priced.requested_at,
    priced.request_date,
    priced.workspace_id,
    workspaces.plan,
    priced.user_id,
    priced.feature,
    priced.model,
    intents.intent,
    priced.input_tokens,
    priced.output_tokens,
    priced.cache_read_tokens,
    priced.input_tokens + priced.output_tokens as total_tokens,
    priced.latency_ms,
    priced.status,
    priced.is_success,
    priced.cost_usd
from {{ ref('int_requests_priced') }} as priced
left join {{ ref('int_prompt_intents') }} as intents
    on priced.request_id = intents.request_id
left join {{ ref('stg_workspaces') }} as workspaces
    on priced.workspace_id = workspaces.workspace_id
{% if is_incremental() %}
-- reprocess a lookback window so late-arriving telemetry is merged, not dropped
where priced.requested_at > (
    select {{ dbt.dateadd('day', -1 * var('lookback_days'), 'max(requested_at)') }} from {{ this }}
)
{% endif %}
