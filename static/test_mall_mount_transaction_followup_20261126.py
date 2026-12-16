"""坐骑礼包升级成功回执遇外部提交与真实pending；所有角色写入仅系统temp。"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fashion_protocol import UPGRADE, build_upgrade_result
import native_purchase_store as saves
from native_purchase_store import Offer, PurchaseStore
from static import test_campaign_coin_exchange as exchange
from static import test_native_gifts as gifts
from static import test_native_mall as checkout
from static import test_native_market as market
from static import test_sisi_niuyin_gifts as fixture
from static.test_career_session_integration import op
from static.test_mall_key_box_receipt_freshness_20261126 import temp_writes_only
from static.test_native_fashion_advance import collect, wardrobe_request


class MountTransactionFollowupTests(unittest.TestCase):
    enter = fixture.SisiNiuyinTests.enter

    @classmethod
    def setUpClass(cls):
        sys.addaudithook(temp_writes_only)

    def setUp(self):
        fixture.SisiNiuyinTests.setUp(self)
        self.store.wall_clock = lambda: 1795053600
        wallet = self.store.state.wallets['points']
        bought = self.session.handle_request(0x3a6b, checkout.request(
            [(8230, 1, 880, 0)], tick=9600, actor=self.actor))
        ack = next(p for p in bought if op(p) == 0x3a6c)
        self.assertEqual(struct.unpack_from('>i', ack, 12), (0,))
        self.assertEqual(self.store.state.wallets['points'], wallet-880)
        self.session.gifts.randbelow = lambda _: 0
        for tick, template in ((9601, 1001558), (9602, 1001554)):
            self.now += 1
            item = next(i for i in self.store.state.items if i.template_id == template)
            replies = self.session.handle_request(0x3e80, gifts.request(
                tick=tick, slot=item.position, actor=self.actor))
            self.assertEqual(gifts.error(replies), 0)
        mount = next(i for i in self.store.state.items if i.template_id == 4017403)
        self.assertEqual(collect(self.session.handle_request, self.actor, mount, 9603)[:3],
                         (0, 1, 3587))
        proposed = deepcopy(self.store.state)
        self.store._deliver(proposed, Offer(
            'fixture.mount-followup-feathers', 1801119, 80, 'points', 0, 1), 1)
        self.store._commit(proposed)
        self.session.active[2]._restore()
        self.session.handle_request(0x37de, exchange.request(self.actor, 1, 4215))
        bought = self.session.handle_request(0x37de, exchange.request(
            self.actor, 2, 4215, shelf=13108, count=2, sequence=9604))
        self.assertEqual(market.error(bought), 0)
        self.raw = wardrobe_request(self.actor, UPGRADE, struct.pack('>ii', 3587, 39605), 9605)
        self.success = build_upgrade_result(UPGRADE, 3587, 3588, 0, 39605)
        self.failure = build_upgrade_result(UPGRADE, 3587, 0, 0, 39605, error=-120008)

    def send(self):
        return self.session.handle_request(0x48a, self.raw)

    def stock(self, template):
        return sum(i.count for i in self.store.state.items if i.template_id == template)

    def snapshot(self):
        return (deepcopy(self.store.state), deepcopy(self.session.active[1].bag.items),
                self.store.persisted_sha256)

    def current_replay(self):
        self.assertEqual(self.store.state.fashion_owned.get(3588), 0)
        before = self.snapshot(), self.store.path.read_bytes()
        with patch('native_fashion_upgrade.randbelow', side_effect=AssertionError('replay must not roll')):
            with patch.object(self.store, '_commit', side_effect=AssertionError('replay must not commit')):
                replies = self.send()
        self.assertIn(self.success, replies)
        self.assertTrue(all(p in replies for p in self.session.active[2].snapshot_packets()))
        self.assertEqual((self.snapshot(), self.store.path.read_bytes()), before)
        self.assertEqual(self.stock(1083952), 1)
        self.assertEqual(self.store.state.fashion_upgrades[3587],
                         [[hashlib.sha256(self.raw).hexdigest(), True]])
        return [hex(op(p)) for p in replies]

    def test_paid_upgrade_exact_replay_external_commit_and_real_pending(self):
        with patch('native_fashion_upgrade.randbelow', return_value=0) as roll:
            self.assertIn(self.success, self.send())
        roll.assert_called_once()
        self.assertEqual(self.store.state.fashion_owned[3588], 0)
        observation = {'chain': '8230 -> 1001558 -> 1001554 -> 4017403 -> 3587 -> 3588',
                       'current_replay_packets': self.current_replay()}

        peer = PurchaseStore(self.store.path, self.actor, self.store.policies)
        proposed = deepcopy(peer.state)
        proposed.wallets['bound_points'] += 13
        peer._deliver(proposed, Offer('fixture.mount-peer', 1001305, 1, 'points', 0, 1), 1)
        peer._commit(proposed)
        saved, live = self.store.path.read_bytes(), self.snapshot()
        with patch.object(self.store, 'assert_current_save', wraps=self.store.assert_current_save) as guard:
            with patch('native_fashion_upgrade.randbelow', side_effect=AssertionError('stale replay must not roll')):
                self.assertEqual(self.send(), [self.failure])
        self.assertGreater(guard.call_count, 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.snapshot(), live)
        observation['external_commit'] = {'guard_calls': guard.call_count, 'packets': ['0x48b'],
                                          'error': -120008, 'old_snapshot_sent': False}
        self.enter()
        self.assertEqual(self.stock(1001305), 1)
        observation['external_cold_replay_packets'] = self.current_replay()

        script = ('import sys; from pathlib import Path; '
                  'from static import test_mall_key_box_receipt_freshness_20261126 as peer; '
                  'sys.addaudithook(peer.temp_writes_only); peer.ACTOR=int(sys.argv[2]); '
                  'peer.stage_pending(Path(sys.argv[1]))')
        before_pending = self.store.path.read_bytes()
        subprocess.run([sys.executable, '-B', '-c', script, str(self.store.path), str(self.actor)],
                       cwd=ROOT, check=True, capture_output=True, text=True)
        journal = self.store.path.parent/saves._FAMILY_JOURNAL
        self.assertTrue(journal.is_file())
        self.assertEqual(self.store.path.read_bytes(), before_pending)
        journal_sha = hashlib.sha256(journal.read_bytes()).hexdigest()
        live = self.snapshot()
        with patch('native_purchase_store._recover_family_save', wraps=saves._recover_family_save) as recover:
            with patch.object(self.store, 'assert_current_save', wraps=self.store.assert_current_save) as guard:
                with patch('native_fashion_upgrade.randbelow', side_effect=AssertionError('pending replay must not roll')):
                    self.assertEqual(self.send(), [self.failure])
        self.assertGreater(guard.call_count, 0)
        self.assertGreater(recover.call_count, 0)
        self.assertFalse(journal.exists())
        self.assertNotEqual(self.store.path.read_bytes(), before_pending)
        self.assertEqual(self.snapshot(), live)
        observation['real_pending'] = {'guard_calls': guard.call_count, 'recovery_calls': recover.call_count,
                                       'journal_sha256': journal_sha, 'journal_removed': True,
                                       'packets': ['0x48b'], 'error': -120008, 'old_snapshot_sent': False}
        self.enter()
        self.assertEqual(self.stock(1001305), 2)
        self.assertEqual(self.store.state.wallets['bound_points'],
                         proposed.wallets['bound_points']+13)
        observation['pending_cold_replay_packets'] = self.current_replay()
        observation['upgrade_material_remaining'] = self.stock(1083952)
        observation['success_receipt_count'] = len(self.store.state.fashion_upgrades[3587])
        observation['role_root'] = str(self.case.root)
        print('MOUNT_FOLLOWUP_OBSERVATION=' + json.dumps(observation, ensure_ascii=False))


if __name__ == '__main__':
    unittest.main(verbosity=2)
