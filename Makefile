.PHONY: install data build snowflake docs semantic-view-check app app-test

install:
	pip install -r requirements.txt

data:
	python scripts/generate_data.py

build:
	dbt seed --profiles-dir . && dbt build --profiles-dir .

snowflake:
	pip install dbt-snowflake
	dbt seed --profiles-dir . --target snowflake && dbt build --profiles-dir . --target snowflake

docs:
	dbt docs generate --profiles-dir . && dbt docs serve --profiles-dir .

# Evaluate every expression in snowflake/semantic_view.sql against the DuckDB build (after make build).
semantic-view-check:
	python scripts/check_semantic_view.py --markdown

app:
	pip install -r streamlit/requirements.txt
	streamlit run streamlit/app.py

app-test:
	pip install -r streamlit/requirements.txt pytest
	pytest -q streamlit
