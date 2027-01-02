"""End-to-end tests: each one is a person using the whole app. A test takes `user` (user.py), and runs in a process of its
own with a fresh app, throwaway settings and a copy of the bundled pets, without a display. Several run at the same time.

    python -m pytest tests/e2e                       all of them
    python -m pytest tests/e2e/test_x.py -k words    some
    E2E_WORKERS=1                                    how many at once
"""
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
INSIDE = "E2E_INSIDE"  # set in a test's own process
LIMIT = 120            # seconds for one test
pool, runs = None, {}

sys.path.insert(0, str(HERE))


def alone(nodeid, root):
    """Runs one test in its own process. What it printed if it failed, else None."""
    with tempfile.TemporaryDirectory(prefix="pets-e2e-", ignore_cleanup_errors=True) as work:
        env = {**os.environ, INSIDE: work, "QT_QPA_PLATFORM": "offscreen", "PYTHONUTF8": "1"}
        cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=short", nodeid]
        try:
            r = subprocess.run(cmd, cwd=root, env=env, capture_output=True, encoding="utf-8", errors="replace", timeout=LIMIT)
        except subprocess.TimeoutExpired as e:
            return f"took more than {LIMIT} s\n{e.stdout or ''}"
        return None if r.returncode == 0 else f"exit code {r.returncode}\n{r.stdout}\n{r.stderr}"


def pytest_collection_finish(session):
    global pool
    mine = [i for i in session.items if HERE in i.path.parents]
    if INSIDE in os.environ or session.config.option.collectonly or not mine:
        return
    pool = ThreadPoolExecutor(int(os.environ.get("E2E_WORKERS") or max(2, (os.cpu_count() or 2) // 3)))
    for item in mine:
        runs[item.nodeid] = pool.submit(alone, item.nodeid, session.config.rootpath)


def pytest_sessionfinish():
    if pool:
        pool.shutdown(cancel_futures=True)  # stopped early (-x, Ctrl+C): the rest needn't start


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem):
    if pyfuncitem.nodeid not in runs:
        return None  # in its own process: the usual way
    if said := runs[pyfuncitem.nodeid].result():
        pytest.fail(said, pytrace=False)
    return True


@pytest.fixture
def user():
    if INSIDE not in os.environ:
        yield None  # the test runs elsewhere
        return
    from user import User
    someone = User(Path(os.environ[INSIDE]))
    yield someone
    someone.leave()
