# 1.67.0 per-page declutter recipe (read this fully before editing)

Goal (owner): every Edit page PERFECT MINIMAL - clean, aligned, scannable, far less vertical stacking and scrolling,
nothing cluttered, flat near-black, plus obvious QoL. Keep the Save Garage identity (wordmark, warm coral accent,
fonts, tokens). This is a STRUCTURAL declutter, not a reskin or a recolour. If your page already looks tight and
aligned, say so and make only small polish - do not pad it.

## The proven pattern (from the Wardrobe page, commit 981c655b - look at that diff in ui/styles.css, the
"1.67.0 wardrobe declutter" block near the end, and copy the technique):
1. Big stacked "cards" that are really navigation or a picker -> turn into a COMPACT horizontal chip/tab row or a
   small segmented toggle. (Wardrobe: six 4.9rem sub-task cards became a pill row; two hero character cards became a
   small avatar+name+count toggle.) Shrink min-heights, drop the per-card subtitle, use radius-pill, flex-wrap.
2. Collapse stacked intro blocks so the real content starts sooner. One sentence, not a paragraph wall. Fold the
   long help under "Show details"/"How it works" that already exist.
3. Align everything to the token grid: spacing from --sg-space-*, type from the --sg-text-* ladder, radii from
   --sg-radius-*, surfaces from --sg-surface-1/2/3 + --sg-line-1/2. REMOVE one-off px margins/font-sizes/radii and
   any decorative gradients (flat near-black + the one coral accent only).
4. Dense lists/grids -> more columns, strip each tile/row to the essentials, secondary detail to hover/title or a
   "Show details" fold.
5. QoL while you are in the page: clearer empty/error states in the interface voice, visible focus
   (outline 2px var(--sg-focus) offset 2px), remember a panel's open/closed state if trivial, fewer clicks to the
   common action, snappier (token durations, respect prefers-reduced-motion).

## HARD rules
- CSS FIRST. Put ALL your CSS in your assigned file ui/redesign/<page>.css (already wired after styles.css, so your
  rules win). Do NOT edit styles.css or any other page's file. Only touch ui/app.js markup if a declutter is
  impossible in CSS alone, and then edit ONLY your page's render function and keep every id, class hook, data-act,
  keep-key, engine/API call and i18n key. Prefer scoping your CSS to your page's existing container class.
- New user-facing string -> add to all 15 ui/i18n/*.json and keep parity via
  `python3 -I /home/helm/sandbox/scripts/merge_i18n3.py .`. No em dashes or en dashes. No Claude/AI co-author line
  (author stays NotHGM). Keep the test subset green:
  `python3 -m pytest tests/test_redesign_153.py tests/test_wardrobe_redesign_153.py tests/test_i18n_audit.py -q`
  and `node --check ui/app.js`.

## Your isolated workspace + MANDATORY screenshot loop
You were told your PAGE and a PORT. Do this:
1. `git worktree add -b rd167-<page> /home/helm/sandbox/rd167-<page> redesign-167` then `cd` there. Work ONLY here.
2. Stand up your own preview (no docker needed):
   `cp -r /home/helm/sandbox/redesign-167-demo /home/helm/sandbox/rd167-<page>-demo`
   then after each edit: copy your changed files in -
   `D=/home/helm/sandbox/rd167-<page>-demo; W=/home/helm/sandbox/rd167-<page>/ui; cp "$W/app.js" "$D/"; cp "$W/styles.css" "$D/"; mkdir -p "$D/redesign"; cp "$W"/redesign/*.css "$D/redesign/"; rm -f "$D/app.js.gz" "$D/styles.css.gz"`   (do NOT copy index.html: the demo's own index.html already links redesign/*.css AND the demo-only shim.js that serves the /api fixtures; overwriting it with the app index.html breaks the demo with "Editor service not answering")
   serve once in the background: `cd "$D" && python3 -m http.server <PORT> >/tmp/rd-<page>.log 2>&1 &`
3. Screenshot your page: adapt /home/helm/sandbox/shot.py or write a playwright script using
   `p.chromium.launch(executable_path="/usr/bin/chromium")`, goto `http://127.0.0.1:<PORT>/`, navigate to your page
   (click the Edit step, then the task card / section chip for your page), full_page screenshot to a PNG, then READ
   the PNG and self-critique against this recipe (is it clearly tighter, aligned, flat, not slop?). Iterate until the
   screenshot genuinely looks right. 3D garment/vehicle images may be blank in this preview (no model proxy) - that is
   expected, judge layout not the 3D thumbnails. Also screenshot at 390px width for mobile.
4. Commit to your branch rd167-<page> with a plain message. Report back the SHA, the file(s) you changed, and the
   PATH of the AFTER screenshot(s) you verified, plus anything you could not do in CSS alone.

The main thread merges every rd167-<page> branch into redesign-167 (your per-page CSS file means no conflicts) and
QAs each page. Nothing merges to main.
