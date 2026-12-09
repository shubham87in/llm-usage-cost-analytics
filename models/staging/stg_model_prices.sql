-- Price list with effective dating, so historical cost is computed at the price in force that day.
select
    model,
    cast(effective_from as date) as effective_from,
    cast(effective_to as date) as effective_to,
    cast(input_usd_per_mtok as {{ dbt.type_float() }}) as input_usd_per_mtok,
    cast(output_usd_per_mtok as {{ dbt.type_float() }}) as output_usd_per_mtok,
    cast(cache_read_usd_per_mtok as {{ dbt.type_float() }}) as cache_read_usd_per_mtok
from {{ ref('model_prices') }}
