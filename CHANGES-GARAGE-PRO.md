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

## 2026-12-16 (its own window, the GTA VI theme, Save health check, What's new; by Fahad)

- The macOS app opens Garage Pro in its own window (WebKit through pywebview, `engine/nativewindow.py`) with a Dock
  icon instead of a browser tab. Closing the window quits Garage Pro and asks first while a job is running.
  `GARAGE_PRO_WINDOW=0` brings back the browser tab. CI starts the app both ways on both Mac architectures.
- A GTA VI night theme (`ui/garagepro.css`, `ui/garagepro.js`): fuchsia `#ff2d8a`, sunset orange `#ff8a3d` and teal
  `#22d3c5` on night navy `#0d0a1f`. The wordmark lights up like a neon sign, views rise in, primary buttons catch a
  light sweep, and a short splash says "by Fahad" once per session. Everything moving stops under the system's Reduce
  motion setting. The logo was redrawn in the same colours.
- Credit: "Garage Pro by Fahad" in the footer, the Credits view, the new pages and the Mac app's copyright line.
- Save health check (`engine/savehealth.py`, `GET /api/health`, `ui/health.html`): structure, sections, end of file,
  size against the Autosave slot, inventories and money, each ok, a note, worth a look, or a problem.
- What's new in Garage Pro (`ui/whatsnew.html`): what this fork added, in English and Arabic; the footer link carries
  a "New" badge until it is opened.
- Garage Pro's own pages (Compare saves, Save health check, What's new) share `ui/gp-page.css` and `ui/gp-page.js`,
  follow the page's language (Arabic right to left) and link back to the main page.
- Fixes: the packaged app uses port 7284, so it no longer clashes with an installed Save Garage on 7283; the footer
  and masthead no longer offer Save Garage's updates, which Garage Pro never installs (the updater says `fork`);
  CI actions moved to their current major versions.

## 2026-12-16 (a cleaner design, the Garage Pro name everywhere, Save search, the check before Send back)

- The app is called Garage Pro wherever people see it: every text and tooltip on the page in all 15 languages,
  dialogs (confirm, alert), the tab title, the page shown after quitting, and the engine's messages in the terminal.
  It is done where the page draws its text (`brand` in `ui/i18n.js`), so Save Garage's English and its translations
  stay as they are and upstream changes still merge. Kept as they are: NotHGM's credit and copyright (NOTICE), and
  Save Garage's own Discord, VIP, support and 3D asset server, which are NotHGM's.
- A calmer, more professional design (`ui/garagepro.css`): the header on one line (the three status pills as one
  capsule with their full text as tooltips; Colours, Display, Help, Discord, Support and VIP as icon buttons), numbered
  steps, glass cards with one radius, soft depth and smooth timing, visible keyboard focus, quieter footer.
- A Tools bar under the steps on every screen: Search a save, Compare saves, Health check, What's new.
- Search a save (`engine/savesearch.py`, `GET /api/search`, `ui/search.html`): every place a number, a name or a key
  appears in a save.
- The check before Send back: on the Send back step, Garage Pro runs the health check on each open save and says if
  one has a problem, with a link to its full report.
- The health check page downloads a plain-text report to share when asking for help.
- Keyboard shortcuts: Alt+1 to Alt+6 go to the steps, Alt+K moves to the Tools bar.
- Fixes: each save is named once in the pickers of Garage Pro's pages; the What's new badge comes back for new entries.

## 2026-12-16 (automatic updates, Garage Pro's version, packs and kits)

- Garage Pro has its own version: <VERSION>.<CI run number> (VERSION holds 1.0), in the Mac app's Info.plist and
  garagepro-build.json, shown in the Tools bar (`engine/gpversion.py`).
- Automatic updates for the Mac app (`engine/gpupdate.py`): every change to main that passes CI is published to the
  public repository fmdhost/garage-pro-releases (the two Mac zips, the source, and latest.json signed with Ed25519).
  The app checks every 3 hours, downloads a newer version for its CPU, checks the signature, the SHA-256 and the
  bundle's version, and installs it when Garage Pro quits, or at once with Restart to update in the Tools bar. Updates
  can be turned off; an app run from Downloads (App Translocation) or a folder it can't write to only says one is out.
- Packs (`engine/gppacks.py`, `ui/packs.html`): Full arsenal, Supplies, Full wallet, Edition cars, and an Experimental
  pack (experimental and standout guns, edition cars only added with Experimental), built only of edits the Guns, Ammo,
  Money and Garage tabs make, matched to the save with copyedits.translate.
- My kits: keep what one save has (guns, ammo, supplies, money, cars) and apply it to others.
- Packs and kits are sent together with the edits a save has already, since /api/patch replaces a save's whole set
  of edits, and the combination is checked on a copy first.

## 2026-12-16 (a download page; Windows and Linux builds)

- A public download page, https://fmdhost.github.io/garage-pro-releases/ (GitHub Pages of the releases repository;
  `scripts/site`, copied in by `scripts/publish_release.py`): the download for the visitor's computer first (Mac Apple
  silicon or Intel, Windows, Linux), every download with its size and SHA-256, the source, the install steps and
  what's new, in English and Arabic.
- CI builds Garage Pro for Windows (windows-latest) and Linux, starts each once to check it answers with its version,
  and publishes them with each release, under "downloads" (the Mac updater reads "files" only).
- The Windows and Linux builds carry Garage Pro's own name (GaragePro.exe, GaragePro; NOTICE term 4), its version and
  CHANGES-GARAGE-PRO.md. On those systems the Tools bar says when a newer version is out, with the download page.
- What's new lives in `ui/whatsnew.json`, read by the app's What's new page and by the release notes (English and
  Arabic).
- Fix: the Windows build now bundles engine/bodysliders.json (the Body sliders card was missing there, as it was on
  Linux before Save Garage 1.60.0).

## 2026-12-17 (ready-made saves)

- Ready-made saves (`engine/gpstarter.py`, `assets/starter-saves`, `GET /api/gp/starters`, `POST /api/gp/starter`, the
  Packs and kits page): story saves shipped with the app, opened in the editor like Open a save file (memory.dat), to
  send to a PS5 or an Xbox in place of a save. The first: a 100% save with the whole story done (all 101 missions,
  chapter 5, last mission End of the Road), from LibertyCity.net, "100% Completion Save - After the "End of the Road"
  Mission [VIctory]" (7 Dec 2026), shared by its author and included with his permission; slot SARC0001 of its Xbox
  Series save, decrypted, gzip'd and checked by SHA-256. Its bank of $999,000,000 is its author's edit. On a PS5 it is
  experimental (a save from an Xbox, Save Garage's "saves from other platforms").
- Fix: the Tools bar's language followed the language menu before i18n.js had filled it in, so it came up in English
  when the app started in another language.
- Fix: the support banner and its dialog ("Save Garage is made and run by HGM ...") keep the name Save Garage: they
  ask for donations to NotHGM.

## 2026-12-17 (check for updates)

- A Check for updates button next to the version in the Tools bar (POST /api/gp/update {"action": "check"}), with
  its answer (up to date, no connection, failed) for a minute.
- The app checks every hour (was 3 hours), and the page checks when it opens or comes back into focus with the last
  check over 30 minutes old, so a release made while Garage Pro was open shows up.

## 2026-12-17 (a copy left running)

- Fix: on Windows (and Linux), closing the page leaves Garage Pro running for up to 10 minutes; opening a new version
  then found the old copy on the port and opened its page, which answered {"error": "not_found"} once its folder had
  been replaced. A new start now asks a running Garage Pro of another version, or one whose page is gone, to quit
  and starts in its place (`stale_copy_closed` in engine/app.py); a Save Garage, or the same version in good shape,
  is opened as before.
- The Windows zip is written with Python's zipfile (paths with /), not PowerShell 5's Compress-Archive (paths with \).
- CI checks that each desktop build serves its page, not only the engine, and that the Windows zip holds the page.

## 2026-12-17 (the ready-made save on an Xbox)

- The Xbox steps' Open a save from this computer has Use the 100% save (ui/xbox-download.js starterRow): it takes the
  ready-made save from `GET /api/gp/starter-file` and opens it as a chosen file would (placeOpen), so the next steps
  are the usual slot and Send to Xbox.
- The ready-made save's card on the Packs page says how to put it on an Xbox, and when saves are open already (a busy
  engine) it says so and points there, instead of "Garage Pro is busy".

## 2026-12-17 (Save Garage 1.64.0 merged; merged by itself from now on)

- Merged Save Garage 1.63.0, 1.63.1 and 1.64.0 (184 commits) from NotHGM/save-garage.
- engine/app.py is Save Garage's own file again, with Garage Pro's small changes in it: the eleven sections split out
  of it on 15 December (app_signin.py ... app_encsaves.py) are back in place, so its updates merge as plain git merges.
  Garage Pro's own engine sections stay in engine/app_compare.py, run by `_include`; scripts/split_app_block.py is gone.
- `.github/workflows/upstream-sync.yml` merges Save Garage's main every 6 hours into the branch upstream-sync, with a
  What's new entry (`scripts/upstream_sync.py`), and starts the tests there; `upstream-promote.yml` moves main on when
  they pass, and the tests on main publish the update. A merge that needs a hand, or failed tests, opens an issue.
  Save Garage's .github changes stay out: Garage Pro keeps its own CI.
- Save Garage 1.64.0's own failing tests fixed in Garage Pro instead of skipped: test stubs gain gtCount (consumables,
  remove other character), the Vicki hair and whole-look hashes follow d21325b2 (her bun at tint 0), and the platform
  check knows the Outfit Editor's noshow flag (noshow-164). tests/upstream_known_failures.txt stays for the future, empty.
- The save header wraps on a phone in every language (Vietnamese at 200% text was 450px wide on a 390px screen).
- Display, Colour theme: the first choice (no data-palette) is named Garage Pro, with Garage Pro's colours in its preview
  and its own description in English and Arabic; garagepro.css leaves any other theme the player picks alone.
- Player model swap (Character glitches, NPC swap Advanced): Niko Bellic (cs_hitman) in the list, untested like the others.
- Bank: with stacks, a bank that has BuckMe's top box (0xdb44180c) takes the rest in rows of up to 1,500,000 under it,
  up to $999,000,000, the way the 100% save holds its money (money.py BIG STACKS); the 85,000 stacks stay for other banks.
- Mac updates: gpupdate fetches through curl (Save Garage's updater.Fetcher), since the app's Python has no CA certificates and
  every check said "No connection"; CI's macOS job now checks the built app reaches the update file.
- Bank: a save with the fourth box but no room in the Items budget gets a note (money.py item['full']) instead of no option.
- Bank: no switch for big rows: a bank that takes them has its amount box go up to maxStacks, its changes always with stacks.
- Bank big rows: Items budget ITEM_MAX (5,492, game-written) instead of 3,795; a finished save at 4,372 items had no room.
- PS5: console.thisComputer (app.py route_ip) and a red warning above the steps when console.sameSubnet is False.
- PS5 check (ui/ps5.html, GET /api/gp/ps5check, engine/gpps5check.py): PS5 found, same network, VPN/proxy, Windows Firewall
  (Fix it: POST /api/firewall/allow), IPv6, and the reminder about the PS5's own save; linked from Tools and the red network warning.
- New look, phase 1 (garagepro.js applyLook/hero, garagepro.css under html.gp-look-new, ui/gp-look-early.js before the first
  paint): the Connect step opens on a Vice City hero with Lucia, Jason and a strip of standout cars (ui/art), and the console
  choice as large cards. Look: New / Classic in Tools ('gp-look' in localStorage, New by default); Classic is Save Garage's
  own look with every Garage Pro feature unchanged.
- New look, phase 2 (garagepro.css, under html.gp-look-new, 1360px wide and 620px high or more since 1.67.0; 1100px before): the steps (#route) and
  Tools (#gp-tools) stand fixed in a side bar; CSS only, nothing in the page moves. The masthead sits above the bar's
  background (z 26), the unsaved-changes bar starts after it. Narrow screens and big zoom keep the bar along the top.
- New look, phase 3 (garagepro.css, html.gp-look-new .hub-grid .task): each place to change on the Edit step has a picture
  band from ui/art above its words (Money, Clothes, Body, Weapons, Cars, 100%, Lucia and Jason, Fix); words stay on the card.
- New look, phase 4 (garagepro.css, html.gp-look-new #panel): the first heading of every place to change has a wide picture
  band above it (--gp-sec per tab: Money, Weapons, Cars, Clothes, Body, 100%, Lucia and Jason, Fix and the rest); not the overview.

## 2026-12-20 (Save Garage 1.66.0 merged)

- Merged Save Garage 1.66.0 from NotHGM/save-garage (1.64.0 before) by hand: the sync stopped on conflicts in ui/i18n/*.json,
  the build scripts (kept ours, plus engine/npcclothes.json), the footer (ours, plus the QR), and tests both sides had fixed.
- The upstream sync settles translation conflicts key by key itself (scripts/merge_i18n.py), and says plainly in the run
  when a hand merge is needed if it cannot open an issue.

## 2026-12-20 (fixes for Save Garage 1.66.0's failing tests)

- engine/charlooks.py: the players' own eye kits (1.66.0's EYE_COLOUR_KITS entries) are no longer in ALL_CACHE, so a
  look write does not treat the character's own eyes as a drawn piece and "put the own look back" is byte for byte again
  (test_looksfix_158 OddCache). eyecolour.py reads the full list, EYE_CACHE.
- ui/app.js ERR: words for save_no_active_outfit, save_no_cache_room, save_no_eye_kit and save_not_allowed (npcwear,
  eyecolour), in all 15 languages, so their problem cards say why (test_save_errors, test_problem_cards).
- ui/i18n/zh-TW.json: 「」 for the quote marks (test_zhtw_1591).
- tests/test_own_ps5_156.py: the 1.56.0 backend order is tested without Velocity and the pool (default on since 1.65.0,
  tested in test_velocityfail_165). tests/upstream_known_failures.txt is empty again.

## 2026-12-21 (Save Garage 1.67.0)

- Merged Save Garage 1.67.0 by hand: the sync settled the 15 translation files itself (scripts/merge_i18n.py) and stopped
  on ui/index.html, where 1.67.0 wraps main and the footer in .shell-main and moves version, QR and updates into the
  masthead; kept, with Garage Pro's credit and fork note.
- 1.67.0 fixed the same 1.66.0 problems we had (exact own-look restore, the refusal words, the backend-order test): its
  engine/charlooks.py, engine/eyecolour.py and tests are taken, and our duplicate ERR words and their translations dropped.
- The new look on 1.67.0: Tools above the footer (1.67.0's masthead is one sticky bar at its height limit; in the new
  look's side bar on wide screens), the hero above #main (not in the sticky bar), the
  side bar's steps as a column (.steps is flex now), and the picture band over each place's .mx-head too.
- Phone fix for Save Garage 1.67.0 (its own tests/test_appearance.py fails at 390px: side scroll, and find-pill over
  help-pill in Vietnamese): under 700px #route takes the full row and its steps wrap, and the masthead (a third of the screen there) scrolls
  away with the page instead of staying on top of it (garagepro.css). Both looks.
- The Tools bar on the page's own surface (Light and colour themes read); the side bar in the masthead's colour.
- Tests that fail in Save Garage 1.67.0 itself, fixed: test_themes custom_live (the Custom default surface is #131319 since
  the redesign), test_winannounce_160 (the Windows socket stand-in has no recvmsg, as on Windows, since pairing reads with
  recvmsg where it can, GitHub #549). test_autosavebig_157 opens the save list and picks the save in the page (the
  unsaved-changes bar, still rising, covers most of the window); themes_browser.mjs holds animations still for its pixel comparison.

## 2026-12-21 (Windows updates itself; the Send step's check; PS5 codes)

- engine/gpupdate.py: the Windows app (the GaragePro folder) updates itself. The signed latest.json's "downloads"
  windows-x64 entry (a bad one is dropped, never stopping the Mac's) is downloaded, its SHA-256 checked, unpacked with no
  path leaving the folder, staged in <data>/gp-update/staged/GaragePro, and installed by install.cmd once Garage Pro has
  ended (robocopy /MIR, the installed folder copied aside first and put back on failure). A folder it can't write to
  (Program Files) only says an update is out. CI runs install.cmd on Windows for real (tests.yml, "Its own update installs").
- ui/garagepro.js sendCheck: on the Send step, GET /api/gp/ps5check by itself; Windows Firewall (Fix it) and a VPN or
  proxy are named above the page before sending. Nothing shows when all is well.
- ui/ps5codes.js and the code box on ps5.html: the PS5 error codes Save Garage's own notes explain (NW-102248-7,
  NW-102264-5, NW-102265-6, NW-102254-4, CE-112025-1, CE-112069-9, CE-120064-3, CE-107174-0, CE-100028-1), typed any way,
  with what each means and what to do in English and Arabic, and the matching check marked. Unknown codes aren't guessed.

## 2026-12-21 (kits as codes; the edited save's health before sending)

- engine/gppacks.py to_code, from_code, clean_parts and POST /api/gp/kits export and import: a kit shared as a code
  (GPK1.<base64url zlib JSON>). A code is never trusted: at most 64 KB pasted and 512 KB unpacked, and only the shapes
  capture() makes (the two characters, ids, numbers in range) come through; its edits pass translate() like any kit's.
  packs.html: Share on each kit, Add a kit from a code.
- GET /api/health?edited=1: the save as it would be sent, with its edits (engine/app_compare.py health_view). The Send
  step's check (garagepro.js sendCheck) runs it for each edited save and names one that fails.

## 2026-12-22 (chaos mode, the save card, community kits)

- engine/gppacks.py pack 'chaos': a random mix (some guns each from those offered, full ammo, 3 to 6 cars the save can
  garage and call, no aircraft, military or crash-prone ones, money up to each row's most); a new one each preview.
- GET /api/gp/profile and ui/profile.html (Tools: Save card): a save's numbers as it is now (completion, story, bank,
  cash, cars, guns, 100% lines done) drawn on a 1200x630 canvas with ui/art; download or share. Nothing personal on it.
- GET /api/gp/gallery and the Community kits on packs.html: ui/gallery.json read fresh from the repo's main branch (an
  hour's cache; the bundled copy offline); only kits whose code passes from_code are listed; Add stores it as a code.
- Not added, already in Save Garage: every download is kept and can be opened again (the downloads list), and the
  Completion tab shows the 100% checklist line by line (checklist.py). A nightly download can't be automatic: the PS5
  has to be put in Data Transfer by hand.

## 2026-12-22 (the history of changes; phone notifications)

- engine/gphistory.py, GET /api/gp/history and ui/history.html (Tools: History): each save of edits (patch_finish and
  the local-save path) and each send back, with Save Garage's own summary of the changes, in
  <data>/garagepro-history.jsonl (400 records at most). POST {"action": "clear"} empties it. Never stops an edit or send.
- tests.yml: after publishing, the update is also a GitHub Release of fmdhost/garage-pro (What's new's newest entry in
  English and Arabic, the download page's link): watching Releases in the GitHub app gives a phone notification.
- The download page (scripts/site): Windows updates itself; unpack it in an ordinary folder, not Program Files.

## 2026-12-22 (Car Editor Studio: stuck off screen)

- The studio (app.js stEditor, position:fixed) was laid out inside its .panel, not the window: the panel's entry
  animation (gp-rise, fill-mode both, kept a transform) and its glass backdrop-filter both make an element the box of
  its fixed descendants. It ran past the bottom of the screen with body scroll locked (body.st-open), so the way out
  (st-exit, at its top) could not be reached. gp-enter now fills backwards only, .panel has no backdrop-filter, and
  while the studio is open nothing above it may have a transform, filter, backdrop-filter or contain (:has(.st)).
- Its lists keep the wheel (overscroll-behavior: contain) and scroll smoothly; the Tools bar and preflight hide under it.
- garagepro.js studioBack(): the top x reads Back (رجوع), each part list's Back button has the word too; Escape leaves
  the studio when no part list is open (the studio's own Escape closes the list first). App.js is not changed.
- Checked in a browser on every tab in both looks at 1920x1080: no fixed element is held by an ancestor any more.

## 2026-12-25 (Windows: choosing a PS5 failed with Bad file descriptor)

- Report (photo): typing the PS5's address answered "internal / POST /api/console: OSError in write_text
  (pathlib.py:1047): OSError(9, 'Bad file descriptor')". The write was last_console.json in app._select_console, which
  only offers the PS5 used last next time. app.remember_last_console() now writes it whole (write_private), tries
  again twice, and logs a write that still fails instead of failing the request.
- stdfds.repair() runs on Windows too: GaragePro.exe is a windowed build that starts with descriptors 0, 1 and 2
  closed, so files it opened could land on them (write_private's comment, GitHub #374) and reach whatever still used
  those numbers as standard streams. They are os.devnull from the start now.
- gpupdate INSTALL_CMD starts the new version with <nul >nul 2>nul, not with the update script's log as its output.
- tests/test_gpebadf.py.

## 2026-12-25 (Windows: its own window; Save Garage 1.69.1)

- Save Garage 1.69.1 merged (web-edit mode, hung-copy spare ports, the bank tier option, 1.69 translations). Garage
  Pro keeps its name and icon, its Mac window (nativewindow; upstream's macwindow only with GP_MACWINDOW=1) and the
  $999,000,000 bank. Tests updated for Garage Pro's pages: the POST callers check, the form-action check.
- Windows (Fahad: "a program, not a browser version"): nativewindow.py opens the page in its own window there too, on
  Edge WebView2 (pywebview, gui='edgechromium', never the Internet Explorer engine), with the app's icon. A PC without
  the WebView2 runtime (registry check), --no-browser / SAVEGARAGE_NO_BROWSER, GARAGE_PRO_WINDOW=0, or a window that
  fails to open keeps the browser. build_windows.bat bundles pywebview and pythonnet; CI checks the parts are in the
  zip and loads them in the frozen app (GaragePro.exe --mod gpwincheck <file>).

## 2026-12-25 (Windows setup)

- installer/GaragePro.nsi (NSIS, MUI2, English and Arabic): GaragePro-<version>-windows-x64-setup.exe installs the
  PyInstaller folder for this user in %LOCALAPPDATA%\Programs\Garage Pro (no administrator, as Save Garage's own setup;
  the app can still update itself there), with Start menu and desktop shortcuts, a run-now box, an Apps & features entry
  and an uninstaller that removes only what setup put there and keeps %LOCALAPPDATA%\GaragePro unless asked (a box, or
  /DELETEDATA when silent). It closes a running Garage Pro first (asking) and offers Microsoft's WebView2 page when
  the runtime is missing. Art: installer/side.bmp, header.bmp from the app icon.
- CI (desktop-app, Windows): makes the setup, installs it silently, checks files, the Apps & features entry and the Start
  menu shortcut, runs the installed app's window check, uninstalls silently and checks it's gone. publish_release.py
  publishes it as downloads.windows-x64-setup; the download page offers it first (the zip below it); the GitHub Release
  attaches it.
- gpupdate.sync_installed_version(): after an in-place update, Apps & features shows the new version.

## 2026-12-26 (What's next and the Library)

- Fahad, after thegtamap.com's progress tracker and database: "do the second and the third". ui/gpnext.js, two sheets
  over the main page, opened from the Tools bar (#gp-next, #gp-library); garagepro.css .gpx styles.
- What's next: the open save's 100% lines still open, ordered by the points each still gives (weight x what's left),
  with a Do it button where the program can do the line, and the trophies left that the program knows the state of
  (the others, which only the game knows, folded with how to get each). "Do everything the program can" picks all of
  them but the experiments. Arabic words for all 35 lines and 55 trophies.
- Library: the Garage catalogue's cars (class, whether the save has one, Open in the Garage) and Character looks' cast
  (on Lucia, Jason or both, Play as them), searchable, with the pictures the page already shows (savegarage.dev's car
  pictures and faces).
- app.js: one window.GPHooks block at its end, so the sheets pick through the same draft functions as the Completion
  and Trophies tabs (setLine, setStunts, setTrophy) and nothing is written until Save edits. tests/test_gpnext.py.

- 2026-12-27: Library pictures sit over their placeholder letter or icon (seen on the Mac: a letter on some faces).
- 2026-12-27: the Library grid is the sheet's width and its letters are centred: .people and .round were Save Garage's own classes (gpx-people, gpx-round now).

## 2026-12-27 (audit of every tab, tool and route)

- Swept: the 19 tabs in Arabic and English, both looks, at 1920, 1470, 1280 and phone widths (no script error, no
  page wider than the window; the rows that run past a phone's edge are its swipe rows); every tool page with its
  main action (packs: preview of every pack, apply, a bad share code, saving a kit; save card download; history);
  every POST route with a list, string or number body and every GET route with missing, wrong and odd values.
- Fixed: POST bodies that are not a JSON object are a bad request for every route (14 Save Garage routes and
  /api/gp/history answered 500). packs.html's inline onsubmit, which the CSP blocks, is a listener now, and a test
  keeps every page free of inline handlers. The health check's English detail lines keep their order on an Arabic
  page (dir=auto, aligned right).

- 2026-12-28 (photo from Windows): the setup's Arabic was garbled (makensis read the UTF-8 script as ANSI). installer/GaragePro.nsi has a UTF-8 BOM and CI passes -INPUTCHARSET UTF8.

## 2026-12-28 (the Windows setup's new look)

- Fahad: "an installer that looks out of the ordinary". installer/GaragePro.nsi: Garage Pro's night colours on every
  page (MUI_BGCOLOR/TEXTCOLOR, the frame and each inner page's controls via SetCtlColors; the finish page's check boxes
  without their visual theme so their labels are readable; the uninstaller's list through TVM_SETBKCOLOR/TEXTCOLOR), its
  own art drawn for it at twice the size (side.bmp: a Vice City skyline at sunset with palms and the logo; header.bmp), no
  licence click-through (LICENSE is installed and linked from the finish page).
- .github/workflows/installer-preview.yml: on a push to installer-preview, builds the setup on Windows and photographs
  its pages (Arabic and English, install and uninstall) into the log.
- 2026-12-28: .github/workflows/retry-mac.yml reruns a tests run whose only failures are Mac jobs that never got a machine (GitHub's Apple Silicon capacity), up to its fourth attempt.
