-- What did the AI_CLASSIFY step itself cost? Run after a Snowflake build.
select
    function_name,
    model_name,
    sum(tokens) as tokens,
    sum(token_credits) as credits
from snowflake.account_usage.cortex_functions_usage_history
where start_time >= dateadd('day', -7, current_timestamp())
group by 1, 2
order by credits desc;
