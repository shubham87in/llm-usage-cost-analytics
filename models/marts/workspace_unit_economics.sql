-- Monthly AI cost against subscription revenue per workspace: who is profitable after AI spend?
with monthly as (
    select
        {{ dbt.date_trunc('month', 'request_date') }} as usage_month,
        workspace_id,
        count(*) as requests,
        count(distinct user_id) as active_users,
        sum(cost_usd) as ai_cost_usd
    from {{ ref('fct_llm_requests') }}
    group by 1, 2
)

select
    monthly.usage_month,
    monthly.workspace_id,
    workspaces.plan,
    workspaces.region,
    workspaces.mrr_usd,
    monthly.requests,
    monthly.active_users,
    monthly.ai_cost_usd,
    monthly.ai_cost_usd / nullif(monthly.active_users, 0) as ai_cost_per_active_user,
    monthly.ai_cost_usd / nullif(workspaces.mrr_usd, 0) as ai_cost_share_of_mrr,
    workspaces.mrr_usd - monthly.ai_cost_usd as margin_after_ai_usd,
    case
        when workspaces.mrr_usd = 0 then 'free_tier_cost'
        when monthly.ai_cost_usd > 0.3 * workspaces.mrr_usd then 'at_risk'
        when monthly.ai_cost_usd > 0.15 * workspaces.mrr_usd then 'watch'
        else 'healthy'
    end as margin_status
from monthly
inner join {{ ref('stg_workspaces') }} as workspaces
    on monthly.workspace_id = workspaces.workspace_id
