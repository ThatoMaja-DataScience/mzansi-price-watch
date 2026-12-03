-- One row per product per day. A product can show up under several search terms on the same
-- day; we keep the row where it ranked highest and remember every term it matched.
with listings as (
    select * from {{ ref('stg_listings') }}
),

categories as (
    select * from {{ ref('search_term_categories') }}
),

ranked as (
    select
        listings.*,
        row_number() over (
            partition by product_key, snapshot_date
            order by search_position, search_term
        ) as rn
    from listings
),

terms as (
    select
        product_key,
        snapshot_date,
        string_agg(search_term, ', ' order by search_term) as matched_search_terms
    from listings
    group by 1, 2
)

select
    r.product_key,
    r.source,
    r.plid,
    r.snapshot_date,
    r.title,
    r.brand,
    r.product_url,
    r.search_term                                     as primary_search_term,
    coalesce(c.category, 'Uncategorised')             as category,
    t.matched_search_terms,
    r.search_position                                 as best_search_position,
    r.selling_price,
    r.listing_price,
    r.claimed_discount_pct,
    r.is_in_stock,
    r.stock_status,
    r.star_rating,
    r.review_count
from ranked as r
left join terms as t
    on t.product_key = r.product_key and t.snapshot_date = r.snapshot_date
left join categories as c
    on c.search_term = r.search_term
where r.rn = 1
