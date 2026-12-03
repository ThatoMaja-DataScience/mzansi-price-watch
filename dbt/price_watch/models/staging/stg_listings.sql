-- One row per (source, snapshot_date, search_term, plid). Light renaming and typing only.
with source as (
    select * from {{ source('raw', 'listings') }}
    where source = 'takealot'
    {% if var('include_synthetic') %} or source = 'takealot_synthetic' {% endif %}
)

select
    source || '-' || plid::text                       as product_key,
    source,
    plid,
    snapshot_date,
    fetched_at,
    search_term,
    position                                          as search_position,
    title,
    brand,
    product_url,
    selling_price::numeric(12, 2)                     as selling_price,
    listing_price::numeric(12, 2)                     as listing_price,
    case
        when listing_price is not null
            then round((1 - selling_price / listing_price) * 100, 1)
    end                                               as claimed_discount_pct,
    coalesce(is_in_stock, false)                      as is_in_stock,
    stock_status,
    star_rating,
    review_count,
    load_id,
    loaded_at
from source
