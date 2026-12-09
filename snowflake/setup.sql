-- One-time Snowflake setup for this project (run as an admin role).
use role securityadmin;
create role if not exists transformer;
grant role transformer to role sysadmin;

use role sysadmin;
create warehouse if not exists transforming
  warehouse_size = xsmall auto_suspend = 60 auto_resume = true initially_suspended = true;
create database if not exists analytics;
create schema if not exists analytics.llm_usage;

grant usage on warehouse transforming to role transformer;
grant usage, create schema on database analytics to role transformer;
grant all on schema analytics.llm_usage to role transformer;

-- Cortex AI functions (AI_CLASSIFY) need this database role.
use role accountadmin;
grant database role snowflake.cortex_user to role transformer;

-- Guardrail: cap spend on the transformation warehouse.
create resource monitor if not exists llm_usage_monitor with credit_quota = 50
  triggers on 80 percent do notify on 100 percent do suspend;
alter warehouse transforming set resource_monitor = llm_usage_monitor;
