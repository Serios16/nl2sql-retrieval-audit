# Wine & Spirits NL2SQL — task runner.
#
# Ordering matters and is encoded here rather than left to the caller:
#   * `build` must precede everything — the checks read warehouse/wine.duckdb.
#   * `test-portability` REBUILDS the database at four shifted anchors. It restores the
#     reference anchor on the way out (including on failure), but while it runs the
#     database is not at the reference anchor, so nothing else may run concurrently and
#     it goes LAST in `all`.
#
# The reference anchor is fixed so the content fingerprint in warehouse/README.md is
# reproducible; see requirements.txt for the versions that fingerprint is valid at.

PYTHON       ?= python3
ANCHOR       ?= 2026-07-24

.PHONY: all build verify test test-fast test-portability deps clean help

help:
	@echo "make deps              install pinned dependencies"
	@echo "make build             build warehouse/wine.duckdb at the reference anchor ($(ANCHOR))"
	@echo "make verify            data assertions + schema/doc match (needs build)"
	@echo "make test              harness validation + trap firing (needs build)"
	@echo "make test-portability  REBUILDS at 4 shifted anchors, restores $(ANCHOR)"
	@echo "make all               build, verify, test, then portability last"

deps:
	$(PYTHON) -m pip install -r requirements.txt

build:
	$(PYTHON) warehouse/build.py --as-of $(ANCHOR)

# Data-level checks: assertions, null guard, fingerprint, and schema-vs-docs.
verify:
	$(PYTHON) warehouse/verify.py
	$(PYTHON) warehouse/check_schema_docs.py

# Eval-level checks: the harness grades itself, and every trap must still fire.
test:
	$(PYTHON) tests/grader_checks.py
	$(PYTHON) grading/check_traps_fire.py

# Everything except the slow rebuild sweep.
test-fast: verify test

# Rebuilds the database four times; always restores the reference anchor.
test-portability:
	$(PYTHON) tests/date_portability.py

all: build verify test test-portability
	@echo ""
	@echo "all green — database is back at the reference anchor $(ANCHOR)"

clean:
	rm -f warehouse/wine.duckdb warehouse/build_meta.json
	rm -rf runs
