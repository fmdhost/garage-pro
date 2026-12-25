# NPC / non-shop garment thumbnails: deploy to assets3d

These are the rendered per-piece pictures for the NPC and non-shop garments shown
in the wardrobe picker. The picker reads one combined list,
`<assets>/thumbs/manifest.json` (format `save-garage-thumbs/1`, produced by
`tools/thumbs3d/render.mjs`), and draws a garment's picture when its 8 hex id is
listed. Most NPC pieces currently show the grey "no 3D" cube because their ids are
not yet in the shipped manifest.

This bundle adds them beside the existing shop thumbs. It does not replace the shop
thumbs.

## The bundle

The rendered bundle lives at `/home/helm/sandbox/npc_thumbs_bundle/` (outside the
repo; assets are never committed to the app). It holds:

```
thumbs/
  manifest.json      save-garage-thumbs/1, size 256, the 5267 NPC/non-shop ids
  lucia/<id>.webp    2737 files
  jason/<id>.webp    2530 files
```

256 px WebP, 27 MB total. `thumbs/manifest.json` lists ONLY the NPC ids; it is
meant to be merged into the live manifest, not to overwrite it. Run the steps below
from inside that bundle folder (so `thumbs/...` resolves).

## Target

Assets are served from `savegarage.dev/assets3d`, from the host folder mounted
read only at `/srv/assets3d` (savegarage-site `docker/nginx.conf`,
`${ASSETS3D_DIR:-/srv/savegarage/assets3d}`). The thumbs live at
`/srv/assets3d/thumbs/`. Run these on the core1 host that holds that folder.

## Steps

Let `$A3D` be the assets3d root (the folder that contains `thumbs/`).

1. Back up the current manifest:

   ```
   cp "$A3D/thumbs/manifest.json" "$A3D/thumbs/manifest.json.bak-$(date -u +%Y%m%dT%H%M%SZ)"
   ```

2. Copy the pictures in beside the shop ones (no shop file is touched; ids do not
   collide):

   ```
   rsync -a thumbs/lucia/ "$A3D/thumbs/lucia/"
   rsync -a thumbs/jason/ "$A3D/thumbs/jason/"
   ```

3. Merge the new ids into the live manifest (union, keeps every shop id). This
   bundle's `thumbs/manifest.json` is the NPC id source:

   ```
   python3 - "$A3D/thumbs/manifest.json" thumbs/manifest.json <<'PY'
   import json, sys
   live_p, npc_p = sys.argv[1], sys.argv[2]
   live = json.load(open(live_p)); npc = json.load(open(npc_p))
   assert live['format'] == npc['format'] == 'save-garage-thumbs/1'
   assert live['size'] == npc['size']
   for w in ('lucia', 'jason'):
       live['items'][w] = sorted(set(live['items'].get(w, [])) | set(npc['items'][w]))
       print(w, 'total ids', len(live['items'][w]))
   json.dump(live, open(live_p, 'w'), separators=(',', ':'))
   PY
   ```

4. Purge the CDN / browser cache for `thumbs/manifest.json`. nginx serves it with
   `max-age=3600, stale-while-revalidate=86400` (see the `$sg_assets3d_cache` map),
   so until it expires or is purged, clients keep the old list and the new pieces
   stay grey.

## Verify

```
curl -s https://savegarage.dev/assets3d/thumbs/manifest.json | python3 -c \
  "import json,sys; m=json.load(sys.stdin); print('lucia', len(m['items']['lucia']), 'jason', len(m['items']['jason']))"
# a known NPC id should now be served:
curl -sI https://savegarage.dev/assets3d/thumbs/lucia/003f0af1.webp | head -1
```

In the app, open the wardrobe NPC-clothes panel: the pieces that showed the grey
cube now show their rendered picture.

## Local preview

The local assets mirror used by the dev preview, `/home/helm/srv/assets3d`
(`ASSETS3D_DIR`), already contains all 5267 ids and their webps, and its
`thumbs/manifest.json` already lists them, so the local preview already shows the
NPC pieces. Only the production `savegarage.dev/assets3d` host still needs this
bundle.
