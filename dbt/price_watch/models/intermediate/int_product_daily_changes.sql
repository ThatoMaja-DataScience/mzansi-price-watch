-- Adds day-over-day price movement. Kept as a view over full history so window functions
-- always see the previous observation, even when the downstream fact loads incrementally.
with daily as (
    select * from {{ ref('int_product_daily') }}
),

with_prev as (
    select
        daily.*,
        lag(selling_price) over w  as prev_selling_price,
        lag(snapshot_date) over w  as prev_snapshot_date
    from daily
    window w as (partition by product_key order by snapshot_date)
)

select
    *,
    selling_price - prev_selling_price                                    as price_change_abs,
    case
        when prev_selling_price > 0
            then round((selling_price / prev_selling_price - 1) * 100, 2)
    end                                                                   as price_change_pct,
    coalesce(selling_price <> prev_selling_price, false)                  as is_price_change,
    snapshot_date - prev_snapshot_date                                    as days_since_prev_obs
from with_prev
