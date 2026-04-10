up:
	docker compose up --build -d

logs:
	docker compose logs -f --tail=200

down:
	docker compose down -v

run-spike:
	powershell -ExecutionPolicy Bypass -File ./scripts/run_spike.ps1

export-report:
	python ./scripts/export_report.py
