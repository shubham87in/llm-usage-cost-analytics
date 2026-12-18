# Changelog

Changes merged to `main`, newest first. Dates are merge dates (UTC). Each entry links to its pull request; earlier work was committed directly before pull requests were used.

## Unreleased

- **Snowflake semantic view and Streamlit app** ([#2](https://github.com/shubham87in/llm-usage-cost-analytics/pull/2), 2026-12-15): `snowflake/semantic_view.sql` defines cost and AI-quality metrics over four marts, checked in CI against the DuckDB build. A Streamlit app reads the marts from DuckDB, or optionally from Snowflake.
- **AI-quality marts** ([#1](https://github.com/shubham87in/llm-usage-cost-analytics/pull/1), 2026-12-15): synthetic eval-result and guardrail-event seeds (documented as synthetic), staging models, and marts for guardrail trigger rate by type and feature, eval score trend by model, and cost per correct answer.

## Initial version (2026-12-08)

- Synthetic LLM telemetry generator and seeds.
- dbt project config, profiles and a Cortex-aware intent macro.
- Staging and intermediate models with effective-dated pricing.
- Marts, a unit test, data tests and the semantic layer.
- Snowflake setup, Makefile, CI and README.
