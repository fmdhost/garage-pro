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
- `tests/test_mac_launcher_157.py::test_network_error_says_check_your_internet` passes on GitHub's Ubuntu runners but
  failed in one Linux sandbox, on upstream main as well; not changed.
- `requirements-dev.txt` adds numpy and Pillow, which several tests and `tools/` generators import. Playwright stays
  optional: the browser tests skip without it.
- `scripts/run_tests.py` runs a failed file once more on its own. A pass then counts, but the file is listed as flaky
  in the summary and the JSON report. `tests/test_prioroute_160.py::test_priority_goes_back_while_the_free_queue_is_closed`
  is one: on a busy machine GarlicSaves' fake can finish before the race reports that it went back, so the progress
  event it checks for never comes. That is a timing question in the test, not a wrong result (the routing event is there).

## 2026-12-15 (phase 2: fork safety)

- The official updater is off in Garage Pro (`engine/updater.py`, `FORK`). Save Garage's signed releases are builds of
  the official app, so installing one would replace this fork's code. Every layout now reads as a source checkout and
  the check thread never starts; upstream changes come in through git (`git fetch upstream`).
  `GARAGE_PRO_OFFICIAL_UPDATES=1` restores the upstream behaviour, and the test suite sets it so the upstream updater
  tests still run the real update code.
- `tests/test_garagepro_fork.py` checks that, and that the README, the page footer and the Credits view keep the
  "Based on Save Garage by NotHGM" line and say this is a modified version.
- CI has a second job, "browser tests", that installs Playwright and Chromium and runs the tests that drive the page
  in a real browser (the four shards skip them).

## 2026-12-15 (phase 2: splitting engine/app.py)

- The "Saves from other platforms" and "VODKA saves" sections (502 lines: `platform_*`, `vodka_*`, `PLATFORM_*`) moved
  from `engine/app.py` to `engine/app_platforms.py`. The code is unchanged except that each name it uses from app is
  read as `A.<name>` (A = the app module), so app's state and any test patch of it stay what that code sees, and
  `app.py` imports every moved name back, so `app.platform_store(...)` and the rest work as before.
- `scripts/split_app_block.py` does such a move: it finds the block's top-level names, rewrites references to app's
  other globals as `A.<name>` (leaving locals and parameters alone), refuses a block that assigns an app global, and
  leaves a two-line import in app.py. Before moving a block, check that no test patches one of its own names
  (`patch.object(app, '<name>')`): moved code calls its neighbours directly, so such a patch would no longer reach it.
