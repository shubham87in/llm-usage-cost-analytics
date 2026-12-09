{#- Incremental on purpose: each prompt is classified once. On Snowflake that is a Cortex call per
    row, so re-classifying history on every run would be the most expensive line in the project. -#}
{{ config(materialized='incremental', unique_key='request_id') }}

select
    request_id,
    requested_at,
    {{ classify_intent('prompt_text') }} as intent
from {{ ref('stg_llm_requests') }}
{% if is_incremental() %}
where requested_at > (select max(requested_at) from {{ this }})
{% endif %}
