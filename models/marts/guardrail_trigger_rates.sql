-- How often each guardrail fires, per day, feature and model, as a share of requests.
-- Every (day, feature, model) with traffic gets a row per guardrail, so a rate of 0 is explicit.
with requests as (
    select request_id, request_date, feature, model
    from {{ ref('fct_llm_requests') }}
),

traffic as (
    select request_date, feature, model, count(*) as requests
    from requests
    group by 1, 2, 3
),

guardrails as (
    select distinct guardrail, stage from {{ ref('stg_guardrail_events') }}
),

events as (
    select
        requests.request_date,
        requests.feature,
        requests.model,
        events.guardrail,
        count(*) as events,
        count(distinct events.request_id) as triggered_requests,
        count(distinct case when events.stopped_request then events.request_id end) as stopped_requests
    from {{ ref('stg_guardrail_events') }} as events
    inner join requests
        on events.request_id = requests.request_id
    group by 1, 2, 3, 4
)

select
    traffic.request_date,
    traffic.feature,
    traffic.model,
    guardrails.guardrail,
    guardrails.stage,
    traffic.requests,
    coalesce(events.events, 0) as events,
    coalesce(events.triggered_requests, 0) as triggered_requests,
    coalesce(events.stopped_requests, 0) as stopped_requests,
    coalesce(events.triggered_requests, 0) * 1.0 / traffic.requests as trigger_rate
from traffic
cross join guardrails
left join events
    on traffic.request_date = events.request_date
    and traffic.feature = events.feature
    and traffic.model = events.model
    and guardrails.guardrail = events.guardrail
