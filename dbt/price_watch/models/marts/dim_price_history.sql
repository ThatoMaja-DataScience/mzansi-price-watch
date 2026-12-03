-- Type-2 slowly changing dimension of selling price: one row per price "era" per product.
-- Built with gaps-and-islands from the daily snapshots instead of a dbt snapshot, so it is
-- fully replayable: re-loading or backfilling any past day rebuilds history correctly.
with daily as (
    select product_key, snapshot_date, selling_price, is_price_change
    from {{ ref('int_product_daily_changes') }}
),

islands as (
    select
        *,
        sum(case when is_price_change then 1 else 0 end)
            over (partition by product_key order by snapshot_date) as price_era
    from daily
),

eras as (
    select
        product_key,
        price_era,
        min(selling_price)   as selling_price,
        min(snapshot_date)   as valid_from,
        max(snapshot_date)   as last_observed,
        count(*)             as days_observed
    from islands
    group by 1, 2
)

select
    product_key || '-' || price_era::text                                    as price_history_key,
    product_key,
    price_era,
    selling_price,
    valid_from,
    lead(valid_from) over (partition by product_key order by valid_from) - 1 as valid_to,
    last_observed,
    days_observed,
    lead(valid_from) over (partition by product_key order by valid_from) is null as is_current
from eras
