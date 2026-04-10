up:
	docker compose up --build -d

logs:
	docker compose logs -f --tail=200

down:
	docker compose down -v

run-spike:
	@echo "run-spike uses PowerShell by default; use 'make run-spike-ps' on Windows/PowerShell or 'make run-spike-sh' on Linux/macOS."
	@$(MAKE) run-spike-ps

run-spike-ps:
	powershell -ExecutionPolicy Bypass -File ./scripts/run_spike.ps1

run-spike-sh:
	sh ./scripts/run_spike.sh

export-report:
	python ./scripts/export_report.py
