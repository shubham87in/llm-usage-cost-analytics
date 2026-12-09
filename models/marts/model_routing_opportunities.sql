-- What would it cost to serve simple intents on the small model? Repriced with the small model's
-- price in force on the same day, so the comparison is like for like.
with candidates as (
    select *
    from {{ ref('fct_llm_requests') }}
    where model = 'nimbus-large'
      and intent in ('product_help', 'writing')
      and feature <> 'agent'  -- multi-step agent runs stay on the large model
      and is_success
),

small_prices as (
    select * from {{ ref('stg_model_prices') }} where model = 'nimbus-small'
)

select
    {{ dbt.date_trunc('month', 'candidates.request_date') }} as usage_month,
    candidates.feature,
    candidates.intent,
    count(*) as requests,
    sum(candidates.cost_usd) as current_cost_usd,
    sum(
        (
            (candidates.input_tokens - candidates.cache_read_tokens) * small_prices.input_usd_per_mtok
            + candidates.cache_read_tokens * small_prices.cache_read_usd_per_mtok
            + candidates.output_tokens * small_prices.output_usd_per_mtok
        ) / 1000000.0
    ) as routed_cost_usd
from candidates
inner join small_prices
    on candidates.request_date between small_prices.effective_from and small_prices.effective_to
group by 1, 2, 3
