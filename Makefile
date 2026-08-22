.PHONY: up down logs test lint dev-api dev-web
up:
	docker compose up -d --build
down:
	docker compose down
logs:
	docker compose logs -f --tail=200
test:
	cd apps/api && pytest -q
	cd apps/web && npm run build
dev-api:
	cd apps/api && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
dev-web:
	cd apps/web && npm run dev
