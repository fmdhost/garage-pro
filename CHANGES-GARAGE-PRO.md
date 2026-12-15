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

- `engine/app.py` went from 11,567 to 5,216 lines. Eleven sections moved, word for word, to their own files:
  `app_signin.py` (GarlicSaves sign-in), `app_otheraccount.py` (sending to another account on the same PS5),
  `app_detail.py` (detail data for the editor), `app_decrypt.py` (decrypt on demand), `app_removed.py` (saves taken
  out of a send-back), `app_statecache.py` (folder scans kept for /api/state), `app_encfirst.py` (the save ready before
  the delete step), `app_xboxsaves.py` (Xbox-format saves), `app_platforms.py` (saves from other platforms),
  `app_vodka.py` (VODKA saves) and `app_encsaves.py` (encrypted PS5 saves).
- They are not separate modules with their own globals. In each section's place app.py calls `_include('<name>')`,
  which runs that file's code in app's own namespace at that point of the start-up. So every name is still
  `app.<name>`, the code sees app's globals and every test patch of them, and module-level code runs in the same order
  as before: only where the text lives changed. `_include` takes the code through the import system's loader, so a
  packaged build runs its compiled copy, and each build script names the sections with `--hidden-import`.
- The HTTP handler (`class H`), `main()` and the start-up stay in app.py.
- `scripts/split_app_block.py FIRST LAST app_<name> "Title"` moves a section this way and updates the build scripts.
  `tests/test_garagepro_split.py` checks that every section is run exactly once, is in all three builds, and that its
  functions use app's globals.
- 37 tests read app.py as text to check that a line is there. They now read app.py plus the sections
  (`tests/appsource.py`, `app_source()`), and the tests that check each engine file for a rule (child processes get
  stdin, no curl line turns certificate checks off) check the sections too.
- Checked with a packaged Linux build (`scripts/build_linux.sh`): it starts, and `/api/state` and
  `/api/platform/status` answer from the moved sections.
- The browser tests job also installs Playwright for Node, which `tests/test_appearance.py` needs
  (`tests/appearance_browser.mjs`); before, it skipped there.

## 2026-12-15 (feature: Compare saves)

- New page, Compare saves (`ui/compare.html`, `ui/compare.js`, `ui/compare.css`), linked in the footer. Pick two saves
  of the open download and see what differs: each money row (bank, BuckMe pending, Family Savings, bed stash, each
  character's cash) with both amounts and the difference, the sections that differ, and every value that differs,
  with a filter. Read only: nothing is written or sent.
- `engine/savecompare.py` does the comparison; `GET /api/compare?a=…&b=…` (`engine/app_compare.py`, documented in
  `docs/API.md`) answers it for two open saves.
- Tests: `tests/test_savecompare.py` (the comparison and the endpoint, synthetic saves) and
  `tests/test_compare_page.py` (the page in Chromium against a stand-in engine; runs in the browser tests job).

## 2026-12-16 (Garage Pro's own logo; the macOS app)

- Garage Pro has its own logo (NOTICE term 4): a roof line over the letters GP on a deep-blue tile, drawn by
  `scripts/make_logo.py` (letters: Archivo, SIL Open Font License, as outlines). It makes `assets/garagepro-icon.svg`,
  its PNG sizes, `assets/garagepro.icns` (macOS) and `assets/garagepro.ico` (Windows), and
  `ui/art/garagepro-icon.svg` and `ui/art/garagepro-wordmark.svg` for the page. The page's tab icon and the header
  wordmark use them; Save Garage's own artwork stays in the repository unused by them.
- The macOS build (`scripts/build_macos.sh`) makes `GaragePro.app`: name "Garage Pro", bundle identifier
  `io.github.fmdhost.garagepro`, the Garage Pro icon, with NOTICE and this file inside, zipped as
  `GaragePro-macos-<arch>.zip`. The Windows build uses the Garage Pro icon.
- A packaged Garage Pro keeps its data in its own folder (`GaragePro` in Application Support or LOCALAPPDATA), so it
  never shares sign-ins, downloads or settings with an installed Save Garage.
- CI builds the macOS app on Apple silicon (macos-15) and Intel (macos-15-intel), starts it once to check that `/api/state`
  answers, and keeps each zip as an artifact of the run.
