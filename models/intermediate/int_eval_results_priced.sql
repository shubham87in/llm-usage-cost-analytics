-- Eval cases priced like production traffic: the model's price in force on the run date.
-- Eval prompts are not cached, so every input token is billed at the input price.
with results as (
    select * from {{ ref('stg_eval_results') }}
),

prices as (
    select * from {{ ref('stg_model_prices') }}
)

select
    results.*,
    (
        results.input_tokens * prices.input_usd_per_mtok
        + results.output_tokens * prices.output_usd_per_mtok
    ) / 1000000.0 as eval_cost_usd
from results
left join prices
    on results.model = prices.model
    and results.run_date between prices.effective_from and prices.effective_to
