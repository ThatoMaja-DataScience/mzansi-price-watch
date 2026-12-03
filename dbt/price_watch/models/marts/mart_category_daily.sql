-- Daily KPIs per category, ready for the dashboard.
with prices as (
    select * from {{ ref('fct_daily_prices') }}
),

verdicts as (
    select
        category,
        snapshot_date,
        count(*) filter (where verdict = 'reference_never_charged') as n_reference_never_charged,
        count(*) filter (where verdict = 'genuine_saving')          as n_genuine_saving,
        count(*) filter (where verdict = 'no_real_saving')          as n_no_real_saving,
        count(*) filter (where verdict <> 'insufficient_history')   as n_judged_claims
    from {{ ref('mart_discount_integrity') }}
    group by 1, 2
)

select
    p.category,
    p.snapshot_date,
    count(*)                                                        as products_tracked,
    round(avg(p.selling_price), 2)                                  as avg_selling_price,
    round(100.0 * avg(case when p.is_in_stock then 1 else 0 end), 1) as pct_in_stock,
    round(100.0 * avg(case when p.listing_price is not null then 1 else 0 end), 1)
                                                                    as pct_claiming_discount,
    round(avg(p.claimed_discount_pct), 1)                           as avg_claimed_discount_pct,
    count(*) filter (where p.is_price_change)                       as n_price_changes,
    coalesce(v.n_judged_claims, 0)                                  as n_judged_claims,
    coalesce(v.n_genuine_saving, 0)                                 as n_genuine_saving,
    coalesce(v.n_no_real_saving, 0)                                 as n_no_real_saving,
    coalesce(v.n_reference_never_charged, 0)                        as n_reference_never_charged
from prices as p
left join verdicts as v
    on v.category = p.category and v.snapshot_date = p.snapshot_date
group by p.category, p.snapshot_date, v.n_judged_claims, v.n_genuine_saving,
         v.n_no_real_saving, v.n_reference_never_charged
