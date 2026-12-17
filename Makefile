# Run "make" to see what you can do.

PY := .venv/bin/python
APP := PYTHONPATH=src $(PY) -m spending_analyser
# DEMO_DIR is wiped by "make demo", so it must never be a real data folder.
DEMO_DIR := .demo
MONTH_FLAG = $(if $(MONTH),--month $(MONTH))

.DEFAULT_GOAL := help
.PHONY: help start icon demo save report email update test check samples

help:
	@echo ""
	@echo "  make start    Open the app (sets everything up the first time)"
	@echo "  make icon     Add an icon, so you can open the app without the terminal"
	@echo "  make demo     Try the app with made-up data"
	@echo "  make save     Save your data to your own private GitHub repository"
	@echo "  make update   Get the newest version of the app"
	@echo ""
	@echo "  make report   Print the latest month   (MONTH=2026-01 for another)"
	@echo "  make email    Email the latest report  (MONTH=2026-01 for another)"
	@echo "  make test     Run the tests (for developers)"
	@echo ""

.venv/.ready: requirements.txt scripts/setup.sh
	@sh scripts/setup.sh

start: .venv/.ready
	@$(APP) start

icon: .venv/.ready
	@sh scripts/icon.sh

demo: .venv/.ready
	@rm -rf $(DEMO_DIR)
	@mkdir -p $(DEMO_DIR)/config
	@printf '{"data_folder": "%s/data", "watch_folder": "", "set_up": true}' "$(CURDIR)/$(DEMO_DIR)" > $(DEMO_DIR)/config/computer.json
	@echo "Preparing the demo..."
	@SPENDING_CONFIG=$(DEMO_DIR)/config $(APP) add samples/*.pdf > /dev/null
	@SPENDING_CONFIG=$(DEMO_DIR)/config $(APP) start --port 8799

save: .venv/.ready
	@$(APP) save

report: .venv/.ready
	@$(APP) report $(MONTH_FLAG)

email: .venv/.ready
	@$(APP) email $(MONTH_FLAG)

update:
	@git pull --ff-only
	@$(MAKE) --no-print-directory .venv/.ready
	@echo "Up to date."

.venv/.ready-dev: .venv/.ready requirements-dev.txt
	@$(PY) -m pip install --quiet --disable-pip-version-check -r requirements-dev.txt
	@touch $@

test: .venv/.ready-dev
	@$(PY) -m pytest -q

check: .venv/.ready-dev
	@$(PY) -m black --check --quiet src tests scripts
	@$(PY) -m flake8 src tests scripts
	@$(PY) -m mypy src

samples: .venv/.ready-dev
	@PYTHONPATH=src $(PY) scripts/make_samples.py samples
