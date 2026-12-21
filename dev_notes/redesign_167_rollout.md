# 1.67.0 clean redesign rollout (read fully before editing)

The owner APPROVED the Money page as the look. Your job: make your assigned page match that same clean,
calm, professional look, using the SAME rules. The Money page is the reference. Study these first:
- `ui/redesign/money.css` (the approved stylesheet)
- `ui/redesign/system.css` (the `.mx-page` column + shared top task-rail)
- the `panelMoney` function in `ui/app.js` (around line 5543) for how the markup was wrapped

## The look (what "approved" means)
- A page column (`.mx-page`): a centred max-width column, comfortable padding, NOT a big bordered sheet.
- A head: a small sentence-case status line (e.g. the tested chip), a display-font **sentence-case** title,
  one short description line. (On Money: `.mx-head` > `.mx-eyebrow` + `.mx-title` + `.mx-lead`.)
- ONE elevated surface for the page's focal element (surface-1 + `--sg-elev-1` + `--sg-radius-lg`, comfortable
  padding `--sg-space-5`). The focal thing only. NOT every section in its own card.
- Peers (a list of similar items) = tidy cards OR a hairline list with COMFORTABLE inner padding
  (`--sg-space-5`), a small gap between them, name/value on the left and the control on the right.
- Secondary / advanced / long help = quiet disclosure rows (hairline top border, a summary row with a chevron),
  not heavy boxes. Reuse the existing `<details>`/folds the page already has.
- Big numbers undecorated, `font-variant-numeric: tabular-nums`.
- Sentence case everywhere (no uppercase shouting; a 11-13px tracked label is the only exception).
- One accent (coral) used sparingly: a count badge, focus ring, the active state. 3-5 placements max per screen.
- Comfortable padding so text never touches an edge. Vary radius (inputs `--sg-radius-sm`, cards `--sg-radius-lg`).

## HARD RULES (these are why earlier attempts were rejected - do not break them)
1. TOKENS ONLY for every colour, space, radius, type. Use `--sg-*` from `ui/tokens.css`
   (surface-1/2/3, surface-sunken, text-1/2/3, line-1/2, accent-solid/coral, radius-sm/md/lg/pill,
   space-1..8, text-label/small/body/lead/h2/h3/num, font-display/text, elev-1, focus, input-*).
   NEVER hardcode a hex/rgb colour. This is non-negotiable: the app has LIGHT mode, dark mode and
   colour-vision palettes, and only tokens adapt. A hardcoded colour breaks them.
2. NO gradients on text or surfaces, NO film grain/texture, NO oversized gamey display numbers,
   NO Vice-City theming, NO "every section wrapped in a rounded card" (that is slop).
3. CSS-FIRST: put ALL your CSS in your assigned `ui/redesign/<page>.css`, scoped to your page's existing
   container (so it cannot leak). Only touch `ui/app.js` if the clean look is impossible in CSS alone, and
   then edit ONLY your page's render function, keeping every id, class, data-act, keep-key, i18n key and
   engine/API call. Prefer styling the page's EXISTING markup (section-head, fields, details) into the look.
4. Keep the test subset green: `python3 -m pytest tests/test_redesign_153.py tests/test_wardrobe_redesign_153.py tests/test_i18n_audit.py -q` and `node --check ui/app.js`.
   No new user-facing strings unless necessary; if so add to all 15 `ui/i18n/*.json` + run
   `python3 -I /home/helm/sandbox/scripts/merge_i18n3.py .`. No em/en dashes. Author stays NotHGM,
   NO Claude/AI co-author line.

## Your isolated workspace + MANDATORY light-AND-dark screenshot loop
1. `git worktree add -b rd167b-<page> /home/helm/sandbox/rd167b-<page> redesign-167` then `cd` there.
2. Stand up a preview:
   `cp -r /home/helm/sandbox/redesign-167-demo /home/helm/sandbox/rd167b-<page>-demo`
   then after each edit copy your changed files in (do NOT copy index.html, it has the demo shim):
   `D=/home/helm/sandbox/rd167b-<page>-demo; W=/home/helm/sandbox/rd167b-<page>/ui; cp "$W/app.js" "$D/"; cp "$W/styles.css" "$D/"; mkdir -p "$D/redesign"; cp "$W"/redesign/*.css "$D/redesign/"; rm -f "$D/app.js.gz" "$D/styles.css.gz"`
   serve: `cd "$D" && python3 -m http.server <PORT> >/tmp/rdb-<page>.log 2>&1 &`
3. Screenshot with playwright (`p.chromium.launch(executable_path="/usr/bin/chromium")`), goto
   `http://127.0.0.1:<PORT>/?step=edit`, click into your page. Screenshot DARK, then run
   `document.documentElement.setAttribute('data-theme','light')` and screenshot LIGHT. READ both PNGs and
   self-critique against the Money reference and these rules. Iterate until BOTH themes look clean, aligned,
   padded, and match the Money look. Also screenshot at 390px width. 3D thumbnails may be blank, that is fine.
4. Commit to `rd167b-<page>` with a plain message. Report the SHA, the file(s) changed, and the PATHS of your
   AFTER screenshots (dark + light), plus anything you could not do in CSS alone.

The main thread merges each `rd167b-<page>` branch and re-QAs in light + dark. Nothing merges to main.
