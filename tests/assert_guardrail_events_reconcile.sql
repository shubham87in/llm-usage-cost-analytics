-- Every guardrail event lands in exactly one row of the trigger-rate mart.
with mart as (select sum(events) as n from {{ ref('guardrail_trigger_rates') }}),
     src as (select count(*) as n from {{ ref('stg_guardrail_events') }})
select mart.n as mart_events, src.n as source_events
from mart cross join src
where mart.n <> src.n
