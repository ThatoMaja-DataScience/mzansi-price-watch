.PHONY: help install pipeline run dbt demo dashboard download docs test lint pull-data up down logs clean

DBT := cd dbt/price_watch && dbt

help:            ## Show this help
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*## "}{printf "  %-12s %s\n",$$1,$$2}'

## ---- Default: no Docker (DuckDB file warehouse) ------------------------------------------

install:         ## Install the package, dbt and dev tools into the active virtualenv
	pip install -e ".[dev,dbt,dashboard]"

pipeline: run dbt ## Scrape today, load, and build the warehouse

run:             ## Scrape today's prices into the local lake and load them into DuckDB
	price-watch run

dbt:             ## Build all dbt models and run every data test (real data only)
	$(DBT) build --profiles-dir .

demo:            ## Load 35 days of synthetic history and build the marts with it
	price-watch demo --days 35
	$(DBT) build --profiles-dir . --vars '{include_synthetic: true}'

dashboard:       ## Run the Streamlit dashboard locally
	streamlit run dashboard/app.py

download:        ## Download the warehouse the daily GitHub Action published
	mkdir -p data && curl -L -o data/warehouse.duckdb \
	  https://github.com/ThatoMaja-DataScience/mzansi-price-watch/releases/download/data-latest/warehouse.duckdb

pull-data:       ## Copy all curated history from the data branch into the local lake and load it
	git fetch origin data
	mkdir -p data/lake && git --work-tree=data/lake checkout origin/data -- curated && git reset -q
	price-watch reload-all

docs:            ## Generate and serve dbt docs with the lineage graph
	$(DBT) docs generate --profiles-dir . && $(DBT) docs serve --profiles-dir . --port 8081

test:            ## Run unit + integration tests
	pytest -q

lint:            ## Lint with ruff
	ruff check .

## ---- Optional: full stack in Docker (Postgres, MinIO, Airflow) --------------------------

up:              ## Start Postgres, MinIO, Airflow and the dashboard in Docker
	docker compose up -d --build

down:            ## Stop the Docker stack (data volumes are kept)
	docker compose down

logs:            ## Follow Airflow logs
	docker compose logs -f airflow

clean:           ## Remove local lake, warehouse and dbt artefacts
	rm -rf data/lake data/warehouse.duckdb dbt/price_watch/target dbt/price_watch/logs
