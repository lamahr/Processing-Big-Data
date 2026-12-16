{% macro extract_root_category(column_name) %}
    COALESCE(NULLIF(SPLIT_PART({{ column_name }}, '.', 1), ''), 'unknown')
{% endmacro %}
