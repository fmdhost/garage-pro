# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Run the test suite one file per pytest process, a few at a time, and print one summary.

Why: in a single process the suite keeps every imported engine module, server and fake alive and runs out of memory on
small machines (2 cores, a few GB). One process per file frees all of that after each file, and a file that hangs is
stopped by its own timeout instead of stalling the whole run.

    python scripts/run_tests.py                      # every tests/test_*.py, 2 at a time
    python scripts/run_tests.py -j 4 --timeout 600   # more workers, longer limit per file
    python scripts/run_tests.py --shard 1/4          # the first of 4 equal shards (for CI)
    python scripts/run_tests.py tests/test_money_cash.py tests/test_xboxsave.py

Exit status 0 only when every file passed (skips are fine). A file that fails is run once more on its own (--retries);
if it passes then, it counts as passed and is listed as flaky in the summary and the report. A JSON report goes to --report (default
build_out/test-report.json) with each file's outcome, counts and time.
"""
import argparse
import concurrent.futures as cf
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COUNTS = re.compile(r'(\d+) (passed|failed|skipped|errors?|xfailed|xpassed|deselected)')


def files_for(args):
    if args.files:
        return [str(Path(f)) for f in args.files]
    found = sorted(str(p.relative_to(ROOT)) for p in (ROOT / 'tests').glob('test_*.py'))
    if args.shard:
        k, n = (int(x) for x in args.shard.split('/'))
        if not 1 <= k <= n:
            raise SystemExit(f'--shard {args.shard}: want K/N with 1 <= K <= N')
        found = found[k - 1::n]                     # interleaved, so slow neighbours spread over the shards
    return found


def run_one(path, timeout):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    cmd = [sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', path]
    start = time.monotonic()
    try:
        proc = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, timeout=timeout)
        out, code, outcome = proc.stdout + proc.stderr, proc.returncode, None
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b'').decode('utf-8', 'replace') if isinstance(e.stdout, bytes) else (e.stdout or '')
        code, outcome = None, 'timeout'
    took = time.monotonic() - start
    counts = {}
    tail = out.strip().splitlines()[-1:] or ['']
    for n, kind in COUNTS.findall(tail[0]):
        counts['errors' if kind.startswith('error') else kind] = int(n)
    if outcome is None:
        # pytest: 0 all passed, 5 nothing collected (a file of skips only still exits 0)
        outcome = 'passed' if code in (0, 5) else 'failed'
    return {'file': path, 'outcome': outcome, 'code': code, 'seconds': round(took, 1), 'counts': counts,
            'output': out[-6000:] if outcome != 'passed' else ''}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('files', nargs='*', help='test files (default: all of tests/test_*.py)')
    ap.add_argument('-j', '--jobs', type=int, default=2, help='files run at the same time (default 2)')
    ap.add_argument('--timeout', type=int, default=600, help='seconds allowed per file (default 600)')
    ap.add_argument('--shard', help='K/N: run only the K-th of N interleaved shards')
    ap.add_argument('--report', default=str(ROOT / 'build_out' / 'test-report.json'))
    ap.add_argument('--retries', type=int, default=1,
                    help='run a failed file again, alone, this many times (default 1); one that then passes is "flaky"')
    args = ap.parse_args()

    files = files_for(args)
    print(f'{len(files)} test files, {args.jobs} at a time, {args.timeout} s each', flush=True)
    results, start = [], time.monotonic()
    with cf.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        futures = {pool.submit(run_one, f, args.timeout): f for f in files}
        for i, fut in enumerate(cf.as_completed(futures), 1):
            r = fut.result()
            results.append(r)
            mark = {'passed': '.', 'failed': 'F', 'timeout': 'T'}[r['outcome']]
            print(f'[{i}/{len(files)}] {mark} {r["file"]} ({r["seconds"]} s)', flush=True)

    # a file that failed while others ran beside it gets another go, alone: a pass then means it is timing-sensitive
    # (reported as flaky, not hidden), a second failure stands
    for _ in range(max(0, args.retries)):
        again = [r for r in results if r['outcome'] != 'passed']
        for r in again:
            r2 = run_one(r['file'], args.timeout)
            print(f'[retry] {"." if r2["outcome"] == "passed" else "F"} {r["file"]} ({r2["seconds"]} s)', flush=True)
            if r2['outcome'] == 'passed':
                r2.update(outcome='passed', flaky=True, first_try=r['output'])
            results[results.index(r)] = r2

    results.sort(key=lambda r: r['file'])
    total = {}
    for r in results:
        for k, v in r['counts'].items():
            total[k] = total.get(k, 0) + v
    bad = [r for r in results if r['outcome'] != 'passed']
    for r in bad:
        print(f'\n===== {r["outcome"].upper()}: {r["file"]} =====\n{r["output"]}')
    print('\nSummary: ' + ', '.join(f'{v} {k}' for k, v in sorted(total.items())) +
          f'; {len(results) - len(bad)}/{len(results)} files ok; {round(time.monotonic() - start)} s')
    for r in bad:
        print(f'  {r["outcome"]:7} {r["file"]}')
    for r in results:
        if r.get('flaky'):
            print(f'  flaky   {r["file"]} (failed beside other files, passed alone)')

    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    Path(args.report).write_text(json.dumps({'total': total, 'files': results}, indent=1), encoding='utf-8')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
