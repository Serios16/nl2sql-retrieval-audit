# Wine & Spirits NL2SQL — task runner.
#
# Ordering matters and is encoded here rather than left to the caller:
#   * `build` must precede everything — the checks read warehouse/wine.duckdb.
#   * `test-portability` REBUILDS the database at four shifted anchors. It restores the
#     reference anchor on the way out (including on failure), but while it runs the
#     database is not at the reference anchor, so nothing else may run concurrently and
#     it goes LAST in `all`.
#
# The reference anchor is fixed so the content fingerprint in warehouse/reference_build.json
# is reproducible; see requirements.txt for the versions that fingerprint is valid at.

PYTHON       ?= python3
ANCHOR       ?= 2026-07-24

.PHONY: all build verify test test-fast test-portability test-additions deps clean help

help:
	@echo "make deps              install pinned dependencies"
	@echo "make build             build warehouse/wine.duckdb at the reference anchor ($(ANCHOR))"
	@echo "make verify            data assertions + schema/doc match (needs build)"
	@echo "make test              harness validation + trap firing (needs build)"
	@echo "make test-portability  REBUILDS at 4 shifted anchors, restores $(ANCHOR)"
	@echo "make test-additions    tests of what was added after the first run (needs build on ARM,"
	@echo "                       the retrieval packages and the dense model; about 10 minutes)"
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

# The tests of what was added after the first run's results were saved: the reference build
# file, the retrieval coverage report, the corrected grading, the documentation errors, the
# second run's code and the second run's result. None is a row of freeze/tools/commands.tsv,
# so the full check doesn't run them; this target runs all six and the CI job runs the
# first. They call no model and write nothing in the repository.
#   * tests/retrieval_recall.py needs no database and no retrieval package: it runs anywhere,
#     and it is the one the CI job runs.
#   * The other five need the database of the reference build, whose figures they compare
#     with: the build on ARM (aarch64). On x86-64 the data differs and they fail.
#   * documentation_errors and second_run_checks also need the packages of
#     requirements-stage5.txt, and second_run_checks the dense model on disk.
# Not part of `all`, which needs requirements.txt only.
test-additions:
	$(PYTHON) tests/retrieval_recall.py
	$(PYTHON) tests/reference_build.py
	$(PYTHON) tests/corrected_grading.py
	$(PYTHON) tests/documentation_errors.py
	$(PYTHON) tests/second_run_checks.py
	$(PYTHON) tests/second_run_result.py

# Rebuilds the database four times; always restores the reference anchor.
test-portability:
	$(PYTHON) tests/date_portability.py

all: build verify test test-portability
	@echo ""
	@echo "all green — database is back at the reference anchor $(ANCHOR)"

# Removes what the commands generate, and nothing git tracks: the database and its sidecar,
# an index folder left by an earlier version,
# and the result files written at the top of runs/. The logs under runs/generation/ are
# never touched: the tracked ones are the only evidence for the published numbers, and an
# untracked one is a paid run that has not been committed yet.
clean:
	rm -f warehouse/wine.duckdb warehouse/build_meta.json
	rm -rf chroma
	find runs -maxdepth 1 -type f -name '*.json' -delete
