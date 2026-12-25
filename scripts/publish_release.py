#!/usr/bin/env python3
# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Lays out one Garage Pro release for fmdhost/garage-pro-releases (engine/gpupdate.py reads it):

    python3 scripts/publish_release.py --version 1.0.57 --zips <dir with GaragePro-macos-<arch>.zip> --out <dir>

writes into <out>: GaragePro-<version>-macos-<arch>.zip for each zip found, and the Windows and Linux builds when
present (GaragePro-windows-x64.zip, GaragePro-linux-x64.tar.gz, under "downloads": the Mac updater reads "files" only),
GaragePro-<version>-source.tar.gz
(git archive of HEAD: the GPL's corresponding source), latest.json and latest.json.sig (Ed25519 over latest.json's
exact bytes, with the 32-byte seed in hex from the environment variable GP_SIGNING_KEY), README.md, and the download
page (scripts/site: index.html, its script and art, served by GitHub Pages from the releases repository).
The notes are the newest entry of ui/whatsnew.json (English in "notes", Arabic in "notesAr"), or else the bullets of
the newest section of CHANGES-GARAGE-PRO.md."""
import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'engine'))
import ed25519      # noqa: E402
import gpupdate     # noqa: E402


def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def friendly_notes(path):
    """(English, Arabic) items of the newest entry of ui/whatsnew.json: what the app's What's new page says."""
    try:
        news = json.loads(Path(path).read_text('utf-8'))
        items = news[0]['items']
        return [i['en'][:300] for i in items][:12], [i['ar'][:300] for i in items][:12]
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None, None


def notes(changes):
    text = Path(changes).read_text('utf-8')
    sections = re.split(r'^## ', text, flags=re.M)
    last = sections[-1] if len(sections) > 1 else ''
    out = []
    for line in last.splitlines()[1:]:
        if line.startswith('- '):
            out.append(line[2:].strip())
        elif line.startswith('  ') and out:
            out[-1] += ' ' + line.strip()
    return [re.sub(r'`([^`]*)`', r'\1', n)[:300] for n in out[:12]]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--version', required=True)
    ap.add_argument('--zips', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--commit', default='')
    a = ap.parse_args(argv)
    if not re.fullmatch(r'\d{1,6}\.\d{1,6}\.\d{1,9}', a.version):
        sys.exit('bad version: %s' % a.version)
    seed = bytes.fromhex(os.environ.get('GP_SIGNING_KEY', '').strip() or '00')
    if len(seed) != 32:
        sys.exit('GP_SIGNING_KEY must be 32 bytes in hex')
    if ed25519.public_key(seed) != gpupdate.PUBLIC_KEY:
        sys.exit('GP_SIGNING_KEY does not match gpupdate.PUBLIC_KEY')
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    files = {}
    for arch in ('arm64', 'x86_64'):
        src = Path(a.zips) / ('GaragePro-macos-%s.zip' % arch)
        if not src.is_file():
            continue
        name = 'GaragePro-%s-macos-%s.zip' % (a.version, arch)
        shutil.copyfile(src, out / name)
        files['macos-' + arch] = {'name': name, 'sha256': sha256(out / name), 'size': (out / name).stat().st_size}
    if not files:
        sys.exit('no app zips in %s' % a.zips)
    downloads = {}
    for key, src_name, ext in (('windows-x64', 'GaragePro-windows-x64.zip', 'zip'), ('linux-x64', 'GaragePro-linux-x64.tar.gz', 'tar.gz'),
                               ('windows-x64-setup', 'GaragePro-windows-x64-setup.exe', 'exe')):   # the Windows setup
        src = Path(a.zips) / src_name
        if src.is_file():
            name = 'GaragePro-%s-%s.%s' % (a.version, key, ext)
            shutil.copyfile(src, out / name)
            downloads[key] = {'name': name, 'sha256': sha256(out / name), 'size': (out / name).stat().st_size}
    site = ROOT / 'scripts' / 'site'
    for f in site.iterdir() if site.is_dir() else []:
        if f.is_file():
            shutil.copyfile(f, out / f.name)
    for art in ('garagepro-icon.svg', 'garagepro-wordmark.svg'):
        shutil.copyfile(ROOT / 'ui' / 'art' / art, out / art)
    (out / '.nojekyll').write_text('', 'ascii')
    source = 'GaragePro-%s-source.tar.gz' % a.version
    subprocess.run(['git', '-C', str(ROOT), 'archive', '--format=tar.gz', '--prefix=garage-pro-%s/' % a.version,
                    '-o', str((out / source).resolve()), 'HEAD'], check=True)
    en_notes, ar_notes = friendly_notes(ROOT / 'ui' / 'whatsnew.json')
    manifest = {'version': a.version, 'date': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                'commit': a.commit, 'notes': en_notes or notes(ROOT / 'CHANGES-GARAGE-PRO.md'), 'notesAr': ar_notes or [],
                'files': files, 'downloads': downloads,
                'source': {'name': source, 'sha256': sha256(out / source)}}
    data = (json.dumps(manifest, indent=1, ensure_ascii=False) + '\n').encode('utf-8')
    gpupdate.parse_manifest(data, ed25519.sign(seed, data))        # the app must accept what is published
    (out / 'latest.json').write_bytes(data)
    (out / 'latest.json.sig').write_text(ed25519.sign(seed, data).hex() + '\n', 'ascii')
    (out / 'README.md').write_text(
        '# Garage Pro releases\n\nGarage Pro by Fahad, a modified version of Save Garage, not the official release. '
        'Based on Save Garage by NotHGM (https://github.com/NotHGM/save-garage).\n\n'
        'Version %s. Garage Pro updates itself from here. To install by hand, download the zip for your Mac '
        '(arm64: Apple silicon, x86_64: Intel), unzip it and move GaragePro.app to Applications.\n\n'
        'The source of this version is %s (GNU GPL v3 with the additional terms in NOTICE).\n' % (a.version, source),
        'utf-8')
    print(json.dumps(manifest, indent=1))


if __name__ == '__main__':
    main()
