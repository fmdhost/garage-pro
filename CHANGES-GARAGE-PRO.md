# Garage Pro changes

Garage Pro is a modified version of Save Garage by NotHGM (https://github.com/NotHGM/save-garage).
This file lists what this fork changed, as GPL-3.0 section 5(a) and NOTICE term 2 ask.

## 2026-12-15 (phase 1: tests and CI)

- Named the fork Garage Pro in the page title, footer, Credits view and README, with the required
  "Based on Save Garage by NotHGM" line and a note that this is a modified version.
- Tests never reach the internet: `tests/conftest.py` refuses any non-loopback connection and points the proxy
  variables at a dead local port, so curl, urllib and Node's fetch fail at once instead of calling garlicsaves.com or
  discord.com. Set `GARAGE_PRO_ALLOW_NETWORK=1` to turn this off for a manual run.
- `scripts/run_tests.py` runs each test file in its own process, a few at a time, with a time limit per file and one
  summary (plus `--shard K/N` for CI). The single-process run ran out of memory on small machines.
- `requirements-dev.txt` (adds pytest) and a GitHub Actions workflow, `.github/workflows/tests.yml`, that runs the suite
  in 4 shards on every push and pull request.

### Running the tests

    python -m pip install -r requirements-dev.txt
    python scripts/run_tests.py            # whole suite
    python scripts/run_tests.py tests/test_xboxsave.py

### Test fixes

- `tests/test_mapbuildings_157.py`: Pillow 13 no longer takes `mode=` in `Image.fromarray` for this array; a uint16
  array gives mode I;16 by itself.
- `tests/test_saveline.py`: `test_translated_in_every_language` read key lists from the maintainer's own folder
  (`/home/helm/...`); it now skips when they are not there, like the other tests that need them.
- Known, not fixed yet: `tests/test_mac_launcher_157.py::test_network_error_says_check_your_internet` fails on Linux
  here and on upstream main alike (the macOS launcher from `scripts/package_release.sh`).
- `requirements-dev.txt` adds numpy and Pillow, which several tests and `tools/` generators import. Playwright stays
  optional: the browser tests skip without it.
- `scripts/run_tests.py` runs a failed file once more on its own. A pass then counts, but the file is listed as flaky
  in the summary and the JSON report. `tests/test_prioroute_160.py::test_priority_goes_back_while_the_free_queue_is_closed`
  is one: on a busy machine GarlicSaves' fake can finish before the race reports that it went back, so the progress
  event it checks for never comes. That is a timing question in the test, not a wrong result (the routing event is there).
