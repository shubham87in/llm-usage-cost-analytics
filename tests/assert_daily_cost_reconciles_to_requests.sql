-- The daily aggregate must add up to the request-level fact, to the cent.
with fact as (select sum(cost_usd) as cost from {{ ref('fct_llm_requests') }}),
     agg as (select sum(cost_usd) as cost from {{ ref('agg_daily_feature_cost') }})
select fact.cost as fact_cost, agg.cost as agg_cost
from fact cross join agg
where abs(fact.cost - agg.cost) > 0.01
