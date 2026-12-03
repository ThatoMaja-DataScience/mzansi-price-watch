# Data dictionary

All money is in South African rand (ZAR). Dates are snapshot dates in SAST.

## raw.listings
Landed by the Python loader. Grain: source × snapshot_date × search_term × plid.

| Column | Description |
|---|---|
| source | `takealot` (real) or `takealot_synthetic` (demo) |
| snapshot_date | Day the price was observed |
| fetched_at | Exact UTC time of the API request |
| search_term / page / position | Which search found it and where it ranked (0-based) |
| plid | Takealot product-line id, the `PLID…` in the product URL |
| product_id, tsin | Offer-level ids of the buy-box winner |
| title, subtitle, brand, product_url | Descriptive attributes |
| selling_price | Price shown to the shopper (lowest price for variant ranges) |
| selling_price_max | Top of a "From R x" variant range |
| listing_price | Crossed-out "was" price. Nulled if not above selling_price |
| claimed_saving_pct | Saving % Takealot displays |
| promotion_id | Promotion badge id, if any |
| is_in_stock, stock_status, distribution_centres, is_preorder | Availability |
| star_rating, review_count | Social proof at the time |
| load_id, loaded_at | Lineage back to `raw.load_audit` |

## marts.fct_daily_prices
Grain: product × day. `prev_selling_price`, `price_change_abs`, `price_change_pct`,
`is_price_change` and `days_since_prev_obs` compare with the product's previous observation.
`claimed_discount_pct` is recomputed from listing and selling price.

## marts.dim_products
Grain: product. Latest title, brand, URL and category; `first_seen_date`,
`last_seen_date`, `days_observed`, `lowest_price_seen`, `highest_price_seen`, `is_active`.

## marts.dim_price_history (SCD type 2)
Grain: product × price era. `selling_price`, `valid_from`, `valid_to` (null = current),
`last_observed`, `days_observed`, `is_current`.

## marts.mart_discount_integrity
Grain: product × day, only days with a "was" price. Includes `history_days`,
`min_/median_/max_price_window` over the previous 30 days, `effective_discount_pct`
(saving vs the 30-day median), and `verdict`.

## marts.mart_category_daily
Grain: category × day. `products_tracked`, `avg_selling_price`, `pct_in_stock`,
`pct_claiming_discount`, `avg_claimed_discount_pct`, `n_price_changes`, and verdict counts.
