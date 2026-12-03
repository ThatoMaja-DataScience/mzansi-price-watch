.PHONY: help install up down logs run demo dbt dbt-demo docs test lint dashboard pull-data clean

DBT := cd dbt/price_watch && dbt
export PW_PG_DSN ?= postgresql://warehouse:warehouse@localhost:5432/warehouse

help:            ## Show this help
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*## "}{printf "  %-12s %s\n",$$1,$$2}'

install:         ## Install the package, dev tools and dbt into the active virtualenv
	pip install -e ".[dev,dbt,dashboard]"

up:              ## Start Postgres, MinIO, Airflow and the dashboard
	docker compose up -d --build

down:            ## Stop everything (data volumes are kept)
	docker compose down

logs:            ## Follow Airflow logs
	docker compose logs -f airflow

run:             ## Scrape today's prices into the local lake and load them (no Docker needed)
	price-watch run

demo:            ## Load 35 days of synthetic history and build the marts with it
	price-watch demo --days 35
	$(DBT) build --profiles-dir . --vars '{include_synthetic: true}'

dbt:             ## Build all dbt models and run every data test (real data only)
	$(DBT) build --profiles-dir .

docs:            ## Generate and serve dbt docs with the lineage graph
	$(DBT) docs generate --profiles-dir . && $(DBT) docs serve --profiles-dir . --port 8081

test:            ## Run unit + integration tests
	pytest -q

lint:            ## Lint with ruff
	ruff check .

dashboard:       ## Run the Streamlit dashboard locally
	streamlit run dashboard/app.py

pull-data:       ## Copy curated files collected by GitHub Actions into the local lake and load them
	git fetch origin data
	mkdir -p data/lake && git --work-tree=data/lake checkout origin/data -- curated && git reset -q
	price-watch reload-all

clean:           ## Remove local lake and dbt artefacts
	rm -rf data/lake dbt/price_watch/target dbt/price_watch/logs
