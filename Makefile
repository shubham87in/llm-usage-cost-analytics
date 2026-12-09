.PHONY: install data build snowflake docs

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
