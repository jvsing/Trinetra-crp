.PHONY: install app backend story test lint clean

install:
	pip install -e ".[dev]"

app:
	streamlit run streamlit_app.py

backend:
	uvicorn trinetra.api.main:app --reload

story:
	python -m http.server 5173 --bind 127.0.0.1 --directory web

test:
	pytest

lint:
	ruff check src tests streamlit_app.py scripts training --select F,E9

clean:
	rm -rf .pytest_cache .ruff_cache
	find src tests scripts -name __pycache__ -type d -prune -exec rm -rf {} +
