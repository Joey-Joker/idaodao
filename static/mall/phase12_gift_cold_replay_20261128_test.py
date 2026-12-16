"""步步/极乐花的已提交 journal：只在系统临时目录比较热重放和冷恢复。"""
from base64 import b64decode
import copy
from functools import partial
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import achievement_duel_store as journal
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_purchase_store import PurchaseStore
from native_timed_appearance import TimedAppearance
import static.mall.phase10_gifts_20261127_test as previous

NONCE = 'phase12-gift-cold-replay'
WALLETS = dict(points=123456, bound_points=234567, score=345678,
               silver=456789, bound_silver=567890)


class GiftJournalColdReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mall_catalog = previous.MallCatalog()
        cls.gift_catalog = {'items': {}, 'unsupported': {}}
        previous.footprint_rules(cls.gift_catalog)
        previous.flower_rules(cls.gift_catalog)

    def attach(self, root, source, clocks, *, initial_wallets=None):
        item = NormalItem(source, 5, 2, 7, flags=1)
        effect = SimpleNamespace(powers={0: (100, 280), 1: (100, 500)},
                                 ready_at={}, clock=lambda: clocks[1])
        owner = SimpleNamespace(actor=previous.ACTOR, save_path=root/'role.json',
            bag=SimpleNamespace(items={(2, 7): item}, effect_handler=effect),
            transfers=SimpleNamespace(stack_limits={}))
        # Mall has no wall-clock argument; retain the real store with its clock injected.
        with patch('native_mall.PurchaseStore', partial(PurchaseStore, wall_clock=lambda: clocks[0])):
            mall = Mall(owner, NONCE, lambda *a, **kw: None,
                        catalog=self.mall_catalog, wallets=initial_wallets)
        entry = SimpleNamespace(state=None, serial=10)
        session = SimpleNamespace(scene_ready=True,
            active=(SimpleNamespace(entry_skills=entry), None, mall))
        appearance = TimedAppearance(session)
        gifts = Gifts(mall, dict(actor_id=previous.ACTOR, career=5, level=150),
                      NONCE, lambda *a, **kw: None,
                      catalog=self.gift_catalog, timed_appearance=appearance)
        return SimpleNamespace(mall=mall, store=mall.store, gifts=gifts,
                               appearance=appearance, clocks=clocks)

    def assert_reply_projection(self, fixture, packets, source, expected_deadlines):
        result, = [p for p in packets if previous.opcode(p) == 0x3e81]
        self.assertEqual(struct.unpack_from('>BiIi', result, 12), (3, 0, source, 607))
        expected = NormalItem(source, 5, 1, 7, flags=1)
        self.assertEqual(fixture.store.state.items, [expected])
        self.assertEqual(fixture.mall.items.bag.items, {(2, 7): expected})
        self.assertEqual(fixture.store.state.wallets, WALLETS)
        bag_packets = fixture.mall.snapshot_packets()
        self.assertEqual(packets[:len(bag_packets)], bag_packets)
        self.assertEqual({buff: due for buff, (due, _) in fixture.appearance.published.items()},
                         expected_deadlines)
        # These two actual rules grant no money; no fabricated wallet reward or packet.
        self.assertNotIn(previous.opcode(fixture.mall.money()),
                         [previous.opcode(p) for p in packets])
        self.assertEqual(len(fixture.store.state.receipts), 1)
        return (bag_packets, fixture.mall.money(), fixture.mall.account())

    def replay(self, fixture, raw, entry, *, recovered_bytes=None):
        state_before = copy.deepcopy(fixture.store.state)
        bytes_before = fixture.store.path.read_bytes()
        with patch.object(fixture.store, '_commit',
                          side_effect=AssertionError('Committed gift replay must not commit again')):
            packets = (fixture.gifts.replay_request(raw) if entry == 'replay_request'
                       else fixture.gifts.handle_request(0x3e80, raw))
        self.assertEqual(fixture.store.state, state_before)
        self.assertEqual(fixture.store.path.read_bytes(),
                         bytes_before if recovered_bytes is None else recovered_bytes)
        return packets

    def check_committed_journal(self, source, entry):
        with tempfile.TemporaryDirectory(prefix='phase12_gift_cold_replay_') as temporary:
            root = Path(temporary)
            clocks = [1795740000, 100.]
            hot = self.attach(root, source, clocks, initial_wallets=WALLETS)
            hot.store._commit(copy.deepcopy(hot.store.state))
            hot.store.recover_duel_victories()
            before = hot.store.path.read_bytes()
            # A valid test-only pending event makes the real gift commit use its real journal.
            outbox_path = root/journal.OUTBOX_FILE
            outbox_path.write_text(json.dumps([
                ['12'*16, previous.ACTOR, 30, hot.store.path.name]
            ]), encoding='ascii')
            raw = previous.request()
            with patch.object(journal, 'finish', side_effect=OSError('phase12 journal durable, files pending')):
                first = hot.gifts.handle_request(0x3e80, raw)
            self.assertEqual(hot.store.path.read_bytes(), before)
            journal_path = root/journal.JOURNAL_FILE
            pending = journal_path.read_bytes()
            rows = json.loads(pending)
            saved_after = b64decode(rows[0][3], validate=True)
            self.assertEqual(hashlib.sha256(saved_after).hexdigest(), hot.store.persisted_sha256)
            self.assertNotEqual(saved_after, before)
            original_deadlines = ({400496: clocks[0]+previous.DURATION} if source == previous.FOOTPRINT
                                  else {previous.OPENING: clocks[0]+10, previous.LINGERING: clocks[0]+86400})
            original_projection = self.assert_reply_projection(hot, first, source, original_deadlines)
            receipt = copy.deepcopy(hot.store.state.receipts)
            timing = (copy.deepcopy(hot.store.state.footprints), hot.store.state.bliss_flower_started_at)

            # Fork precisely the pre-materialization files, not a post-recovery main save.
            cold_root = root/'cold'
            cold_root.mkdir()
            for name in (hot.store.path.name, journal.OUTBOX_FILE, journal.JOURNAL_FILE):
                (cold_root/name).write_bytes((root/name).read_bytes())
            self.assertEqual((cold_root/hot.store.path.name).read_bytes(), before)
            self.assertEqual((cold_root/journal.JOURNAL_FILE).read_bytes(), pending)

            clocks[0] += 13
            clocks[1] += 13
            active = {buff: due for buff, due in original_deadlines.items() if due > clocks[0]}
            # assert_current_save restores the committed journal before the receipt reply.
            # Snapshot bytes may change here solely through journal materialization.
            warm_reply = self.replay(hot, raw, entry, recovered_bytes=saved_after)
            self.assertFalse(journal_path.exists())
            self.assertEqual(hot.store.path.read_bytes(), saved_after)
            self.assertEqual(self.assert_reply_projection(hot, warm_reply, source, active), original_projection)
            self.assertFalse(any(previous.opcode(p) == 0x161 for p in warm_reply))
            removed = [struct.unpack_from('>I', p, 28)[0] for p in warm_reply
                       if previous.opcode(p) == 0x162]
            self.assertEqual(removed, [] if source == previous.FOOTPRINT else [previous.OPENING])

            # Real cold Mall construction reads and restores the still-pending fork.
            # Default initial wallets differ from WALLETS, detecting a fallback to defaults.
            cold = self.attach(cold_root, source, list(clocks))
            self.assertFalse((cold_root/journal.JOURNAL_FILE).exists())
            self.assertEqual(json.loads((cold_root/journal.OUTBOX_FILE).read_bytes()), [])
            self.assertEqual(cold.store.path.read_bytes(), saved_after)
            cold_reply = self.replay(cold, raw, entry)
            self.assertEqual(self.assert_reply_projection(cold, cold_reply, source, active), original_projection)
            added = {struct.unpack_from('>I', p, 24)[0]: clocks[0]+struct.unpack_from('>I', p, 41)[0]//1000
                     for p in cold_reply if previous.opcode(p) == 0x161}
            self.assertEqual(added, active)
            for fixture in (hot, cold):
                self.assertEqual(fixture.store.state.receipts, receipt)
                self.assertEqual((fixture.store.state.footprints, fixture.store.state.bliss_flower_started_at), timing)
                self.assertEqual(fixture.store.persisted_sha256, hashlib.sha256(saved_after).hexdigest())
            print('EVIDENCE_JSON='+json.dumps(dict(source=source, entry=entry,
                initial_main_save_unchanged_until_recovery=True, journal_was_durable=True,
                journal_sha256=hashlib.sha256(pending).hexdigest(),
                cold_and_hot_main_save_sha256=hashlib.sha256(saved_after).hexdigest(),
                first_hot_cold_bag_and_wallet_projection_equal=True,
                receipt_count=1, remaining_source_count=1, stored_deadlines_unchanged=True,
                cold_active_deadlines=active, warm_removed_buffs=removed,
                replay_commit_calls=0, temp_only=True), ensure_ascii=False), flush=True)

    def test_footprint_committed_journal_cold_replay(self):
        for entry in ('handle_request', 'replay_request'):
            with self.subTest(entry=entry):
                self.check_committed_journal(previous.FOOTPRINT, entry)

    def test_bliss_flower_committed_journal_cold_replay(self):
        for entry in ('handle_request', 'replay_request'):
            with self.subTest(entry=entry):
                self.check_committed_journal(previous.FLOWER, entry)


if __name__ == '__main__':
    sys.addaudithook(previous.temp_writes_only)
    unittest.main(verbosity=2)
