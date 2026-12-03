{#
  Tracks changes to product metadata (title / brand / URL) over time.
  Prices are tracked separately in dim_price_history, which is replayable; this snapshot
  captures slowly changing descriptive attributes as each run sees them.
#}
{% snapshot snap_products %}
{{
    config(
        unique_key='product_key',
        strategy='check',
        check_cols=['title', 'brand', 'product_url', 'category'],
    )
}}
select distinct on (product_key)
    product_key, plid, source, title, brand, product_url, category
from {{ ref('int_product_daily') }}
order by product_key, snapshot_date desc
{% endsnapshot %}
