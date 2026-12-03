-- Is the advertised discount real?
-- For every day a product shows a crossed-out "was" price, compare the claim with what the
-- product actually sold for over the previous N days (var: reference_window_days).
--
--   reference_never_charged  the "was" price is higher than any price seen in the window
--   genuine_saving           today's price is at least 5% below the window's median price
--   no_real_saving           a discount is advertised, but today's price is about normal
--   insufficient_history     fewer than var(min_history_days) days observed in the window
with obs as (
    select product_key, snapshot_date, category, selling_price, listing_price,
           claimed_discount_pct
    from {{ ref('fct_daily_prices') }}
),

claims as (
    select * from obs where listing_price is not null
),

window_stats as (
    select
        c.product_key,
        c.snapshot_date,
        count(h.snapshot_date)                                         as history_days,
        max(h.selling_price)                                           as max_price_window,
        min(h.selling_price)                                           as min_price_window,
        percentile_cont(0.5) within group (order by h.selling_price)   as median_price_window
    from claims as c
    left join obs as h
        on h.product_key = c.product_key
        and h.snapshot_date >= c.snapshot_date - {{ var('reference_window_days') }}
        and h.snapshot_date < c.snapshot_date
    group by 1, 2
)

select
    c.product_key,
    c.snapshot_date,
    c.category,
    c.selling_price,
    c.listing_price,
    c.claimed_discount_pct,
    w.history_days,
    w.min_price_window,
    w.max_price_window,
    round(w.median_price_window::numeric, 2)                           as median_price_window,
    round((1 - c.selling_price / nullif(w.median_price_window, 0)::numeric) * 100, 1)
                                                                       as effective_discount_pct,
    case
        when w.history_days < {{ var('min_history_days') }} then 'insufficient_history'
        when c.listing_price > w.max_price_window * 1.02    then 'reference_never_charged'
        when c.selling_price <= w.median_price_window * 0.95 then 'genuine_saving'
        else 'no_real_saving'
    end                                                                as verdict
from claims as c
inner join window_stats as w
    on w.product_key = c.product_key and w.snapshot_date = c.snapshot_date
