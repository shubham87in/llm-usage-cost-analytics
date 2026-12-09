{#-
  Classify a prompt into an intent label.
  Snowflake: Cortex AI_CLASSIFY runs inside the warehouse, so prompt text never leaves it.
  Elsewhere (and when use_cortex_classification is false): a transparent keyword baseline.
-#}
{% macro classify_intent(text_col) %}
    {{ return(adapter.dispatch('classify_intent', 'llm_usage_cost')(text_col)) }}
{% endmacro %}

{% macro default__classify_intent(text_col) %}
    case
        when lower({{ text_col }}) like '%sql%'
          or lower({{ text_col }}) like '%query%'
          or lower({{ text_col }}) like 'select%'
          or lower({{ text_col }}) like '%join%'
          or lower({{ text_col }}) like '%revenue by%' then 'data_query'
        when lower({{ text_col }}) like '%summar%'
          or lower({{ text_col }}) like '%key points%' then 'summarization'
        when lower({{ text_col }}) like 'how do i%'
          or lower({{ text_col }}) like '%explain%'
          or lower({{ text_col }}) like '%what''s new%' then 'product_help'
        else 'writing'
    end
{% endmacro %}

{% macro snowflake__classify_intent(text_col) %}
    {%- if var('use_cortex_classification') -%}
        ai_classify({{ text_col }}, {{ tojson(var('intent_labels')) | replace('"', "'") }}):labels[0]::string
    {%- else -%}
        {{ default__classify_intent(text_col) }}
    {%- endif -%}
{% endmacro %}
