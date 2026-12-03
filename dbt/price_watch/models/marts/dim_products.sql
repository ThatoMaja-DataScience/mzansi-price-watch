-- One row per product with its latest attributes and observation window.
with daily as (
    select * from {{ ref('int_product_daily') }}
),

latest as (
    select distinct on (product_key)
        product_key, source, plid, title, brand, product_url, category, primary_search_term
    from daily
    order by product_key, snapshot_date desc
),

span as (
    select
        product_key,
        min(snapshot_date)            as first_seen_date,
        max(snapshot_date)            as last_seen_date,
        count(*)                      as days_observed,
        min(selling_price)            as lowest_price_seen,
        max(selling_price)            as highest_price_seen
    from daily
    group by 1
),

overall as (
    select max(snapshot_date) as latest_snapshot_date from daily
)

select
    latest.*,
    span.first_seen_date,
    span.last_seen_date,
    span.days_observed,
    span.lowest_price_seen,
    span.highest_price_seen,
    span.last_seen_date = overall.latest_snapshot_date as is_active
from latest
inner join span using (product_key)
cross join overall
