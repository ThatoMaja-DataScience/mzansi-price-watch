# Extending the pipeline

## Add a second retailer (e.g. Bash)

The pipeline doesn't care where data comes from, as long as a connector yields `RawPage`
objects. Adding Bash is a good follow-up exercise that shows you can work with an unfamiliar API:

1. **Find the data.** Open bash.com, search for a product, and look in your browser's
   DevTools → Network tab (filter by `Fetch/XHR`) for the JSON request that returns the
   product grid. Note the URL, query parameters, how paging works, and where prices live.
   Check the site's terms and robots.txt first.
2. **Write the connector:** `src/price_watch/extract/bash.py` with a `BashClient` class that
   has `name = "bash"` and a `search_pages(term, max_pages)` method, like `TakealotClient`.
3. **Write a flattener** that maps Bash's fields onto `ListingRecord`. Use `plid` for the
   retailer's product id.
4. **Save a trimmed real response** as `tests/fixtures/bash_search_page.json` and add unit tests.
5. **Allow the source in dbt:** add `or source = 'bash'` in `stg_listings.sql`. `product_key`
   already includes the source, so ids can't collide.
6. **Cross-retailer insight:** add a seed mapping matching products (e.g. by brand + model
   number) and a mart comparing the same item's price at both retailers.

## Move to the cloud

| Local | AWS | Azure (common in SA banks) |
|---|---|---|
| MinIO | S3 (`af-south-1` Cape Town) | ADLS Gen2 |
| Postgres | RDS Postgres / Redshift | Azure Database for PostgreSQL / Synapse |
| Airflow in Docker | MWAA | Azure Data Factory or Managed Airflow |
| Streamlit | ECS / App Runner | Azure Container Apps |

Only `PW_LAKE_BACKEND`, `PW_S3_ENDPOINT_URL`, `PW_PG_DSN` and the dbt profile change.
Writing Terraform for one of these columns is a strong next step.
