BACKEND_DIR := backend
FRONTEND_DIR := frontend
VENV_PY := $(BACKEND_DIR)/venv/bin/python
VENV_UVICORN := $(BACKEND_DIR)/venv/bin/uvicorn

.PHONY: api ui ingest test check-routes

api:
	cd $(BACKEND_DIR) && unset DATABASE_URL && ../$(VENV_UVICORN) app.main:app --reload --host 127.0.0.1 --port 8000

ui:
	python3 -m http.server 5173 --directory $(FRONTEND_DIR)

ingest:
	cd $(BACKEND_DIR) && unset DATABASE_URL && ../$(VENV_PY) -m app.services.ingest_cms

test:
	cd $(BACKEND_DIR) && PYTHONPATH=. ../$(VENV_PY) -m unittest discover -s tests -v

check-routes:
	cd $(BACKEND_DIR) && PYTHONPATH=. ../$(VENV_PY) -c "from app.main import app; print(sorted(r.path for r in app.routes if hasattr(r, 'path')))"
