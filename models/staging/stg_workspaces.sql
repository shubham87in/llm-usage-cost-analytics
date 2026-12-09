select
    cast(workspace_id as integer) as workspace_id,
    plan,
    cast(mrr_usd as {{ dbt.type_float() }}) as mrr_usd,
    region
from {{ ref('raw_workspaces') }}
