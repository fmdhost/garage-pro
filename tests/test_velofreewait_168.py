# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.68.0 (velofreewait-168): a FREE (non-Priority) account whose GarlicSaves free queue is closed under load must not
sit on the closed queue. The save-crypto fallback behind GarlicSaves is an ordered poolrouting.CryptChain (Velocity,
then the Save Garage backup), so the free wait must cycle through its members in order and loop back to the start,
completing on whichever frees first, while a Priority account still stays on GarlicSaves and never touches the chain.

This is the case the earlier free-wait tests (test_freewait_1594) did not cover: they used a single bare backup, so the
chain's ordered cycling (Velocity -> backup -> Velocity) was never exercised. Here the fallback is a real CryptChain of
fakes, every wait scaled down the same way.

  * free account, GarlicSaves' free queue closed and GarlicSaves busy: the job cycles through Velocity and the backup
    (both are tried, repeatedly), does NOT sit only on GarlicSaves, and completes via whichever frees first;
  * Priority account: stays on GarlicSaves, the chain (Velocity and the backup) is never used;
  * Velocity busy, then the backup busy, then Velocity free: the job completes on Velocity;
  * SAVEGARAGE_VELOCITY=off: the fallback is the bare backup, not a chain, so routing is exactly as before.

The free-wait words name the services and the cycle (never "priority"), and the progress carries the ordered service
names so the page's GarlicSaves -> Velocity -> Save Garage rail and the words can follow the hand-off."""
import math
import sys
import time
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine')]
import test_garlicdone_1591 as gd  # noqa: E402
import test_freewait_1594 as fw  # noqa: E402
import app  # noqa: E402
import garlic  # noqa: E402
import poolrouting  # noqa: E402
import velocity  # noqa: E402

V_IMAGE = b'\0' * 8 + b'\x0b\x2a\x33\x01' + b'V' * (0x10000 - 12)   # distinct from gd.IMAGE (GarlicSaves) / gd.B_IMAGE (backup)


class FakeVelocity:
    """A Velocity-like crypt-chain member: it has no status() and no BUSY_TRIES, exactly like velocity.VelocityCrypt, so
    the chain treats it as Velocity does. While busy it raises garlic.Unavailable (what _VelocityChainMember turns a
    Velocity failure into, which the chain's PASS_ON catches to move on); once `frees` seconds have passed it does the
    job and writes V_IMAGE. Records each try."""
    SERVICE = velocity.VelocityCrypt.SERVICE        # 'the Velocity service'
    STOPPABLE = True

    def __init__(self, frees=math.inf):
        self.frees, self.t0, self.calls = frees, time.monotonic(), []

    def encrypt(self, ws, account, out, on_status=None, *, stop=None, **_ignored):
        self.calls.append(time.monotonic() - self.t0)
        if on_status:
            on_status('the Velocity service: submitting the encrypt job')
        if time.monotonic() - self.t0 >= self.frees:
            Path(out).write_bytes(V_IMAGE)
            return out
        raise garlic.Unavailable(503)


class ChainFreeWait(gd.Folder):
    """The scaled-down free-wait harness (as in test_freewait_1594), but the fallback is a real poolrouting.CryptChain
    (Velocity, then the Save Garage backup) rather than a single bare backup. It does not inherit FreeWaitRace's own
    tests; it only reuses its small helpers, copied here, so those single-backup tests are not run twice."""

    def setUp(self):
        super().setUp()
        self.events, self.seen = [], []
        p = patch.object(garlic, 'RATE_WINDOW', 0.3)
        p.start()
        self.addCleanup(p.stop)

    def garlic(self, gs, wait=5.0):
        g = gd.fast(gs)
        g.SAVE_JOB_TIMEOUT = 5
        g.queue_wait = wait
        return g

    def run_encrypt(self, r):
        out = self.dir / 'out.img'
        return Path(r.encrypt(str(self.ws), 'aa' * 8, str(out), on_status=self.notes.append,
                              on_progress=self.seen.append)).read_bytes()

    def phases(self):
        return [p for p, e in self.events]

    def chain(self, velo, backup):
        ms = [poolrouting.Member(velo, lambda: True), poolrouting.Member(backup, lambda: True)]
        return poolrouting.CryptChain(ms, default_service=velo.SERVICE)

    def chain_router(self, g, chain, stats, priority=lambda: False):
        r = garlic.FailoverGarlic(g, chain, allowed=chain.any_allowed,
                                  notify=lambda op, phase, e: self.events.append((phase, e)),
                                  garlic_up=lambda: None, priority=priority, garlic_stats=stats)
        for name in fw.SCALED:
            setattr(r, name, getattr(garlic.FailoverGarlic, name) / fw.K)
        r.TICK = 0.002
        return r

    # ---- (1) free account: it cycles Velocity and the backup and does not sit only on GarlicSaves --------------
    def test_free_account_cycles_velocity_and_backup_completing_on_velocity(self):
        gs = fw.FreeQueue(opens=math.inf, answer=503)           # GarlicSaves' free queue closed for good, each job 503
        velo = FakeVelocity(frees=0.6)                          # Velocity frees first
        backup = fw.BusyBackup(frees=math.inf)                  # the backup stays busy
        r = self.chain_router(self.garlic(gs, wait=5.0), self.chain(velo, backup), gs.stats)
        self.assertEqual(self.run_encrypt(r), V_IMAGE)          # completed via Velocity, not GarlicSaves
        self.assertIn('wait', self.phases())
        self.assertNotIn('waitover', self.phases())
        self.assertGreaterEqual(len(velo.calls), 2)             # Velocity tried repeatedly (cycled, not idle)
        self.assertGreaterEqual(len(backup.calls), 1)           # the backup tried too (the chain reached it while Velocity was busy)

    def test_free_account_completes_on_the_backup_when_it_frees_first(self):
        gs = fw.FreeQueue(opens=math.inf, answer=503)
        velo = FakeVelocity(frees=math.inf)                     # Velocity stays busy
        backup = fw.BusyBackup(frees=0.6)                       # the backup frees first
        r = self.chain_router(self.garlic(gs, wait=5.0), self.chain(velo, backup), gs.stats)
        self.assertEqual(self.run_encrypt(r), gd.B_IMAGE)       # completed via the backup
        self.assertGreaterEqual(len(velo.calls), 1)             # Velocity was still tried first each cycle
        self.assertGreaterEqual(len(backup.calls), 1)

    def test_the_free_wait_names_both_services_and_the_cycle(self):
        gs = fw.FreeQueue(opens=0.8, answer=503)
        velo = FakeVelocity(frees=math.inf)
        backup = fw.BusyBackup()                                # both busy, then GarlicSaves reopens and takes it
        r = self.chain_router(self.garlic(gs), self.chain(velo, backup), gs.stats)
        self.assertEqual(self.run_encrypt(r), fw.IMAGE)
        wait = next(str(e) for p, e in self.events if p == 'wait')
        self.assertIn("other save services", wait)
        self.assertIn('the Velocity service', wait)
        self.assertIn("Save Garage's backup service", wait)
        self.assertIn('cycling back to the first', wait)
        self.assertNotRegex(wait, r'(?i)priority')
        # the progress carries the ordered service names so the page's rail and words can name them
        svc = [x['wait']['services'] for x in self.seen
               if isinstance(x.get('wait'), dict) and x['wait'].get('services')]
        self.assertTrue(svc, 'no progress carried the fallback service names')
        self.assertEqual(list(svc[0]), ['the Velocity service', "Save Garage's backup service"])

    # ---- (2) a Priority account stays on GarlicSaves and never touches the chain --------------------------------
    def test_priority_account_stays_on_garlicsaves_and_never_uses_the_chain(self):
        gs = fw.FreeQueue(opens=0)                              # GarlicSaves open (Priority is served without the free queue)
        velo = FakeVelocity(frees=0.0)
        backup = fw.BusyBackup(frees=0.0)
        g = self.garlic(gs)
        g.set_queue_busy(True)                                  # the backup would otherwise go first for a free account
        r = self.chain_router(g, self.chain(velo, backup), gs.stats, priority=lambda: True)
        self.assertEqual(self.run_encrypt(r), fw.IMAGE)         # done by GarlicSaves
        self.assertEqual(velo.calls, [])                        # Velocity never used
        self.assertEqual(backup.calls, [])                      # the backup never used
        self.assertNotIn('wait', self.phases())

    # ---- (3) Velocity busy, then the backup busy, then Velocity free: completes on Velocity --------------------
    def test_velocity_busy_then_backup_busy_then_velocity_free(self):
        gs = fw.FreeQueue(opens=math.inf, answer=503)
        velo = FakeVelocity(frees=0.7)                          # Velocity frees after a few cycles
        backup = fw.BusyBackup(frees=math.inf)                  # the backup never frees
        r = self.chain_router(self.garlic(gs, wait=5.0), self.chain(velo, backup), gs.stats)
        self.assertEqual(self.run_encrypt(r), V_IMAGE)
        self.assertGreaterEqual(len(velo.calls), 2)
        self.assertGreaterEqual(len(backup.calls), 1)           # the backup was tried while Velocity was busy


class OffSwitch(gd.Folder):
    """SAVEGARAGE_VELOCITY=off: _crypt_fallback must leave the fallback as the bare backup (not a chain), so the
    GarlicSaves + single-backup routing is exactly today's. With Velocity on it is a CryptChain of Velocity then the
    backup, in that order."""

    def test_velocity_off_leaves_the_bare_backup(self):
        backup = fw.BusyBackup()
        with patch.object(app, 'VELOCITY_CRYPT', None), patch.object(app, 'POOL_CRYPT', None):
            fb = app._crypt_fallback(backup, backup)
        self.assertIs(fb, backup)                               # not a CryptChain: byte-for-byte the old routing
        self.assertFalse(hasattr(fb, 'SERVICES'))

    def test_velocity_on_is_a_chain_of_velocity_then_backup(self):
        velo = FakeVelocity()
        backup = fw.BusyBackup()
        with patch.object(app, 'VELOCITY_CRYPT', velo), patch.object(app, 'POOL_CRYPT', None), \
                patch.object(app, 'velocity_allowed', lambda: True), patch.object(app, 'backup_on', lambda: True):
            fb = app._crypt_fallback(backup, backup)
        self.assertIsInstance(fb, poolrouting.CryptChain)
        self.assertEqual([m.service for m in fb.members], [velo, backup])
        self.assertEqual(list(fb.SERVICES), ['the Velocity service', "Save Garage's backup service"])

    def test_the_off_switch_env(self):
        self.assertTrue(velocity.failover_on({}))                       # default on
        self.assertFalse(velocity.failover_on({'SAVEGARAGE_VELOCITY': 'off'}))
        self.assertFalse(velocity.failover_on({'SAVEGARAGE_VELOCITY': 'false'}))
        self.assertTrue(velocity.failover_on({'SAVEGARAGE_VELOCITY': 'on'}))


if __name__ == '__main__':
    import unittest
    unittest.main()
