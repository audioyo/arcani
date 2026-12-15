"""pytest setup: the assertion library and the pytest row usage file.

Puts tests/ on sys.path so tests import the assertion library as
`assertions`, and writes the ids every assertion read through
`assertions.row` at session end, for tools/check_row_coverage.py. The file is
$ARCANI_PYTEST_ROW_USAGE, or build/row-usage/pytest.txt when that is unset.

With pytest-xdist workers (`-n`), each worker hands its ids to the controller
through `workeroutput` and only the controller writes the file, the union of
every worker's ids, so it is the same file a serial run writes
(spec-ci-parallel-pytest.md). Each worker also runs numpy's BLAS with one
thread.
"""

import os
import sys
from pathlib import Path

# An xdist worker gets one BLAS and OpenMP thread, set before numpy loads, so
# N workers on N cores do not oversubscribe (design log (yy)). xdist sets
# PYTEST_XDIST_WORKER in the worker's environment before conftest loads.
if os.environ.get("PYTEST_XDIST_WORKER"):
    for _var in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[_var] = "1"

REPO_ROOT = Path(__file__).resolve().parents[2]
_TESTS = str(REPO_ROOT / "tests")
if _TESTS not in sys.path:
    sys.path.insert(0, _TESTS)

import assertions  # noqa: E402

_WORKER_KEY = "arcani_row_usage"


class _MergeWorkerUsage:
    """Controller side: adds each finished worker's ids to this process's set."""

    def pytest_testnodedown(self, node, error):
        for row_id in getattr(node, "workeroutput", {}).get(_WORKER_KEY, []):
            assertions.mark_used(row_id)


def pytest_addoption(parser):
    # Story 5.2 (docs/signal-spec.md, Render scans, Tiers): the fast tier scans
    # the first 60.05 s of every recipe; the full tier scans full length.
    parser.addoption("--scan-tier", choices=("fast", "full"), default="fast",
                     help="render scan tier of tests/python/test_render_scan.py (default fast)")


def pytest_configure(config):
    if config.pluginmanager.hasplugin("xdist") and not hasattr(config, "workerinput"):
        config.pluginmanager.register(_MergeWorkerUsage(), "arcani-merge-worker-usage")


def pytest_sessionfinish(session, exitstatus):
    if hasattr(session.config, "workerinput"):
        session.config.workeroutput[_WORKER_KEY] = sorted(assertions.used_ids())
        return
    target = os.environ.get("ARCANI_PYTEST_ROW_USAGE")
    path = Path(target) if target else REPO_ROOT / "build" / "row-usage" / "pytest.txt"
    assertions.write_usage(path)
