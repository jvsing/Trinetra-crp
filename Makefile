.PHONY: install app backend legacy-frontend test lint clean

install:
	pip install -e ".[dev]"

app:
	streamlit run streamlit_app.py

backend:
	cd backend && uvicorn app.main:app --reload

legacy-frontend:
	cd frontend && python -m http.server 5173

test:
	pytest

lint:
	ruff check backend tests streamlit_app.py ui app_pages scripts --select F,E9

clean:
	rm -rf .pytest_cache backend/app/__pycache__ backend/app/*/__pycache__ tests/__pycache__
