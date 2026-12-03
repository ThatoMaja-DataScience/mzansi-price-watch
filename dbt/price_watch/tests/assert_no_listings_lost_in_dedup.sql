-- Every product-day in staging must survive de-duplication into the daily model.
select s.product_key, s.snapshot_date
from (select distinct product_key, snapshot_date from {{ ref('stg_listings') }}) as s
left join {{ ref('int_product_daily') }} as d
    on d.product_key = s.product_key and d.snapshot_date = s.snapshot_date
where d.product_key is null
