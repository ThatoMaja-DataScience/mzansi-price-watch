{{
    config(
        materialized='incremental',
        unique_key=['product_key', 'snapshot_date'],
        incremental_strategy='delete+insert',
        on_schema_change='append_new_columns',
        pre_hook="{% if is_incremental() and not var('include_synthetic') %}
                  delete from {{ this }} where source = 'takealot_synthetic'
                  {% endif %}"
    )
}}
-- Grain: one row per product per day. Incremental: each run re-processes the last 3 days so a
-- re-loaded or late-arriving day is corrected without a full rebuild.
-- The pre-hook purges synthetic demo rows when building real data only.
select
    product_key,
    source,
    snapshot_date,
    category,
    selling_price,
    listing_price,
    claimed_discount_pct,
    prev_selling_price,
    price_change_abs,
    price_change_pct,
    is_price_change,
    days_since_prev_obs,
    is_in_stock,
    best_search_position,
    star_rating,
    review_count
from {{ ref('int_product_daily_changes') }}
{% if is_incremental() %}
-- last 3 days, plus full history for any source not yet in the table (new retailer, or
-- synthetic demo data switched back on)
where snapshot_date >= coalesce((select max(snapshot_date) from {{ this }}) - 3, date '1900-01-01')
   or source not in (select distinct source from {{ this }})
{% endif %}
