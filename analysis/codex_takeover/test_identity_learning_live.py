"""Regression tests for live-mode (TD_FAST_MOVEMENT=1) identity skill learning across all identities."""
import copy
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from identity_catalog import IdentityCatalog
from identity_effects import compose_sources
from identity_protocol import decode_snapshot
from native_identity import Identity
from native_items import build_update, response
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from native_weekly_calendar import WeeklyCalendar

ACTOR = 281475032260660


def _req(mid, body, flow=1, actor=ACTOR):
    return struct.pack('>IIQQI', 28 + len(body), mid, flow, actor, mid) + body


class TestIdentityLearningLive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies = MallCatalog().policies
        cls.catalog = IdentityCatalog()

    def setUp(self):
        self._old_fast = os.environ.get('TD_FAST_MOVEMENT')
        os.environ['TD_FAST_MOVEMENT'] = '1'
        self._flow = 5000

    def tearDown(self):
        if self._old_fast is None:
            os.environ.pop('TD_FAST_MOVEMENT', None)
        else:
            os.environ['TD_FAST_MOVEMENT'] = self._old_fast

    def _make_host(self, *, gender_hex='00000000', level=170):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / 'role.json'
        store = PurchaseStore(path, ACTOR, self.policies, wall_clock=lambda: 100000, mono_clock=lambda: 1000)
        mall = SimpleNamespace(
            actor=ACTOR,
            store=store,
            _restore=lambda: None,
            money=lambda: response(99, bytes(4)),
            snapshot=lambda: build_update(store.state.items),
        )
        mall.snapshot_packets = lambda: [mall.snapshot()]
        prepared_log = []

        def prepare_identity_profile(proposed):
            mods = compose_sources(proposed.identity['core'], strict=True)
            prepared_log.append(mods)
            return mods, copy.deepcopy(proposed.powers)

        c = SimpleNamespace(
            active=[None, None, mall],
            role={'career': 1, 'level': level, 'model': gender_hex},
            session_nonce='live-identity-session',
            scene_ready=True,
            prepare_identity_profile=prepare_identity_profile,
            sync_shenbing_profile=lambda prepared: [],
        )
        c.calendar = SimpleNamespace(
            weekly=WeeklyCalendar(mall, c.role, 'a' * 32, lambda *a, **k: None, clock=lambda: 100000)
        )
        events = []
        host = Identity(c, lambda *a, **k: events.append((a, k)), clock=lambda: 100000)
        p = copy.deepcopy(store.state)
        p.identity['core']['talent_exp']['exp'] = 100_000_000
        p.wallets.update(silver=100_000_000, bound_silver=100_000_000, xiuwei=100_000_000)
        store._commit(p)
        return host, store, path, events, prepared_log

    def _send(self, host, mid, body):
        self._flow += 1
        return host.handle_request(mid, _req(mid, body, self._flow))

    def test_01_live_assassin_jifeng_and_all_three_stages_plus_reset(self):
        host, store, path, events, prepared_log = self._make_host()
        # Select Assassin (10) in slot 1 and pre-learn Longlinci (T49 L1), matching user's live save
        out_sel = self._send(host, 0xC27, bytes((10, 1)))
        self.assertEqual(next(p for p in out_sel if int.from_bytes(p[4:8], 'big') == 0xC28)[12:], bytes(4))
        out_49 = self._send(host, 0xC4F, bytes((10, 49, 1)))
        self.assertEqual(next(p for p in out_49 if int.from_bytes(p[4:8], 'big') == 0xC50)[-4:], bytes(4))

        # Exact request that previously failed with ITAE_TARGET_SEARCH_RANGE: T9 L1 (疾风)
        out_9 = self._send(host, 0xC4F, bytes((10, 9, 1)))
        ack_9 = next(p for p in out_9 if int.from_bytes(p[4:8], 'big') == 0xC50)
        self.assertEqual(ack_9[-4:], bytes(4), f'T9 L1 rejected: {events}')
        c63_9 = next(p for p in out_9 if int.from_bytes(p[4:8], 'big') == 0xC63)
        idx_range = self.catalog.attribute_indices['ITAE_TARGET_SEARCH_RANGE']
        self.assertEqual(decode_snapshot(c63_9)['attributes'][idx_range], 2500)

        # One-click upgrade page 0 (杀手) -> page 1 (刺客) -> page 2 (杀神)
        for page in (0, 1, 2):
            out = self._send(host, 0xC51, bytes((10, page)))
            ack = next(p for p in out if int.from_bytes(p[4:8], 'big') == 0xC52)
            self.assertEqual(ack[-4:], bytes(4), f'Assassin page {page} failed: {events}')
            if page == 0:
                # Title 106 (影修罗) acquired packet 0xC1D emitted and persisted
                self.assertTrue(any(int.from_bytes(p[4:8], 'big') == 0xC1D for p in out))
                self.assertIn('106', store.state.achievements['titles'])

        rec = host.state['core']['identities'][0]
        self.assertEqual(rec['level'], 2)
        learned_ids = {t['talent_id'] for t in rec['talents']}
        # Includes ITAE_*, ITDE_BUFF, ITUC_ACHV_REQUEST, and non-Add skills (夜行/伏击/影刃/诡诈/复仇)
        for must_have in (9, 10, 11, 15, 17, 28, 32, 42, 43, 45, 46, 47, 51, 53):
            self.assertIn(must_have, learned_ids)
        # Flat passive stat sources are still composed and positive
        self.assertTrue(prepared_log[-1]['sources'])
        self.assertEqual(prepared_log[-1]['unresolved'], [])
        # Reload persisted save and verify initial() cleanly encodes
        reloaded = PurchaseStore(path, ACTOR, self.policies, wall_clock=lambda: 100000, mono_clock=lambda: 1000)
        self.assertEqual(reloaded.state.identity, host.state)
        self.assertTrue(host.initial())

        # Identity reset (0xC29) refunds paid talent exp cleanly
        exp_before_reset = host.state['core']['talent_exp']['exp']
        paid_exp = rec['consume_exp']
        self.assertGreater(paid_exp, 0)
        out_reset = self._send(host, 0xC29, bytes((10,)))
        self.assertEqual(next(p for p in out_reset if int.from_bytes(p[4:8], 'big') == 0xC2A)[-4:], bytes(4))
        self.assertEqual(host.state['core']['talent_exp']['exp'], exp_before_reset + paid_exp)

    def test_02_every_valid_identity_learns_all_stages_cleanly(self):
        # All 10 valid identities (1=乐伶 needs female, 2=文士 needs male, others any)
        valid_ids = [iid for iid, row in sorted(self.catalog.identities.items()) if row.get('bValid') == 'TRUE']
        self.assertEqual(valid_ids, [1, 2, 4, 5, 6, 7, 8, 9, 10, 11])
        for iid in valid_ids:
            with self.subTest(identity_id=iid):
                gender_hex = '00000001' if iid == 1 else '00000000'
                host, store, path, events, prepared_log = self._make_host(gender_hex=gender_hex, level=170)
                out_sel = self._send(host, 0xC27, bytes((iid, 1)))
                self.assertEqual(
                    next(p for p in out_sel if int.from_bytes(p[4:8], 'big') == 0xC28)[12:],
                    bytes(4),
                    f'Select identity {iid} failed: {events}',
                )
                for page in (0, 1, 2):
                    rec = host.state['core']['identities'][0]
                    preview = self.catalog.one_click_preview(rec, page)
                    if not preview['candidates']:
                        continue
                    out = self._send(host, 0xC51, bytes((iid, page)))
                    ack = next(p for p in out if int.from_bytes(p[4:8], 'big') == 0xC52)
                    self.assertEqual(ack[-4:], bytes(4), f'Identity {iid} page {page} failed: {events}')
                    # Ensure no remaining reachable nodes (excluding legacy 《铸神新篇》 whose prereq 天工 is m_bAutoLearn=TRUE)
                    after_rec = host.state['core']['identities'][0]
                    leftover = self.catalog.one_click_preview(after_rec, page)['candidates']
                    reachable_leftover = []
                    for c in leftover:
                        row = self.catalog.talent(c['identity_id'], c['talent_id'], c['talent_level'])
                        pres = [(int(row.get(f'iPreTalentID{i}', 0)), int(row.get(f'iPreTalentLevel{i}', 0))) for i in range(1, 5) if int(row.get(f'iPreTalentID{i}', 0))]
                        if not pres or any(self.catalog.talent(c['identity_id'], pt, pl).get('m_bAutoLearn') not in ('1', 'TRUE') for pt, pl in pres):
                            reachable_leftover.append(c)
                    self.assertEqual(reachable_leftover, [], f'Identity {iid} page {page} left reachable unlearned: {reachable_leftover}')

                # Verify full save reload + initial() + C63 attribute encoding (including 商贾 fractional attr)
                reloaded = PurchaseStore(path, ACTOR, self.policies, wall_clock=lambda: 100000, mono_clock=lambda: 1000)
                self.assertEqual(reloaded.state.identity, host.state)
                init_pkts = host.initial()
                c63 = next(p for p in init_pkts if int.from_bytes(p[4:8], 'big') == 0xC63)
                self.assertEqual(len(decode_snapshot(c63)['attributes']), 97)

    def test_03_multi_identity_unlock_and_linked_talents(self):
        host, store, path, events, _ = self._make_host()
        # Slot 1: 镖师 (8), learn page 0 to unlock medium stage -> unlock slot 2 -> 猎户 (7)
        self.assertEqual(next(p for p in self._send(host, 0xC27, bytes((8, 1))) if int.from_bytes(p[4:8], 'big') == 0xC28)[12:], bytes(4))
        self.assertEqual(next(p for p in self._send(host, 0xC51, bytes((8, 0))) if int.from_bytes(p[4:8], 'big') == 0xC52)[-4:], bytes(4))
        self.assertGreaterEqual(host.state['core']['identities'][0]['level'], 1)
        out_u2 = self._send(host, 0xC2B, bytes((2,)))
        self.assertEqual(next(p for p in out_u2 if int.from_bytes(p[4:8], 'big') == 0xC2C)[12:16], bytes(4))
        out_s2 = self._send(host, 0xC27, bytes((7, 2)))
        self.assertEqual(next(p for p in out_s2 if int.from_bytes(p[4:8], 'big') == 0xC28)[12:], bytes(4))
        out_p0 = self._send(host, 0xC51, bytes((7, 0)))
        self.assertEqual(next(p for p in out_p0 if int.from_bytes(p[4:8], 'big') == 0xC52)[-4:], bytes(4))
        self.assertIn('116', store.state.achievements['titles'])


if __name__ == '__main__':
    unittest.main()
