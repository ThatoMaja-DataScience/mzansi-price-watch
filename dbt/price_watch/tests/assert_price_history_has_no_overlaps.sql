-- SCD2 sanity: per product, eras must not overlap and exactly one era is current.
with eras as (
    select
        product_key,
        valid_from,
        valid_to,
        is_current,
        lead(valid_from) over (partition by product_key order by valid_from) as next_from
    from {{ ref('dim_price_history') }}
),

overlapping as (
    select product_key, 'overlap' as problem
    from eras
    where next_from is not null and valid_to >= next_from
),

current_counts as (
    select product_key, 'current_count_not_1' as problem
    from eras
    group by product_key
    having sum(case when is_current then 1 else 0 end) <> 1
)

select * from overlapping
union all
select * from current_counts
