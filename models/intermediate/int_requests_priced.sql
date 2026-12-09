with requests as (
    select * from {{ ref('stg_llm_requests') }}
),

prices as (
    select * from {{ ref('stg_model_prices') }}
)

select
    requests.*,
    prices.input_usd_per_mtok,
    prices.output_usd_per_mtok,
    prices.cache_read_usd_per_mtok,
    (
        (requests.input_tokens - requests.cache_read_tokens) * prices.input_usd_per_mtok
        + requests.cache_read_tokens * prices.cache_read_usd_per_mtok
        + requests.output_tokens * prices.output_usd_per_mtok
    ) / 1000000.0 as cost_usd
from requests
left join prices
    on requests.model = prices.model
    and requests.request_date between prices.effective_from and prices.effective_to
