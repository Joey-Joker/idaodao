import copy
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import native_partner_catalog as catalog
import native_partner_growth as growth
import partner_protocol as protocol
import partner_state
from native_items import NormalItem
from native_partners import NativePartners
from native_purchase_store import ItemPolicy, PurchaseStore


ACTOR = 0x100000010001
POLICIES = {tid: ItemPolicy('normal', 9999, allowed_flags=(0, 1))
            for tid in range(3330200, 3330204)}


class PartnerGrowthRegressionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'partner-growth.json'
        self.store, self.service = self.load(
            [NormalItem(tid, index + 1, 4, index)
             for index, tid in enumerate(POLICIES)])
        proposed = copy.deepcopy(self.store.state)
        proposed.partners['owned']['1'] = partner_state.new_partner()
        self.store._commit(proposed)

    def load(self, items=()):
        store = PurchaseStore(self.path, ACTOR, POLICIES, initial_items=items,
                              wall_clock=lambda: 1795130000, mono_clock=lambda: 100)
        mall = SimpleNamespace(store=store, nonce='growth-regression',
                               _restore=lambda: None, snapshot_packets=lambda: [])
        service = NativePartners(mall, dict(actor_id=ACTOR, level=110), lambda *a, **kw: None)
        return store, service

    def request(self, increment, chips, sequence):
        body = struct.pack('>3i', 1, increment, len(chips))
        body += b''.join(struct.pack('>2i', tid, count) for tid, count in chips)
        return struct.pack('>IIQQI', 28 + len(body), protocol.TRAINING_REQ,
                           sequence, ACTOR, protocol.TRAINING_REQ) + body

    def train(self, service, request):
        packets = service.handle_request(protocol.TRAINING_REQ, request)
        reply = next(packet for packet in packets
                     if int.from_bytes(packet[4:8], 'big') == protocol.TRAINING_RSP)
        return struct.unpack_from('>i', reply, 12)[0]

    def count(self, store, template_id):
        return sum(item.count for item in store.state.items if item.template_id == template_id)

    def test_small_books_accumulate_across_reload_without_replay_charge(self):
        first = self.request(1, [(3330200, 1)], 1)
        self.assertEqual(self.train(self.service, first), 0)
        progression = self.store.state.partners['owned']['1']
        self.assertEqual((progression['level'], progression['exp']), (1, 500))
        self.assertEqual(self.count(self.store, 3330200), 3)
        saved = self.path.read_bytes()

        self.assertEqual(self.train(self.service, first), 0)
        self.assertEqual(self.path.read_bytes(), saved)
        reloaded, service = self.load()
        service.mall.nonce = 'growth-reconnected'
        self.assertEqual(self.train(service, first), 0)
        self.assertEqual(self.path.read_bytes(), saved)

        self.assertEqual(self.train(service, self.request(1, [(3330200, 1)], 2)), 0)
        progression = reloaded.state.partners['owned']['1']
        self.assertEqual((progression['level'], progression['exp']), (2, 0))
        self.assertEqual(self.count(reloaded, 3330200), 2)
        cold, _ = self.load()
        self.assertEqual(cold.state.partners, reloaded.state.partners)
        self.assertEqual(self.count(cold, 3330200), 2)

    def test_five_level_training_keeps_partial_experience_for_next_level(self):
        self.assertEqual(self.train(self.service, self.request(5, [(3330201, 1)], 1)), 0)
        progression = self.store.state.partners['owned']['1']
        self.assertEqual((progression['level'], progression['exp']), (2, 1500))
        self.assertEqual(self.count(self.store, 3330201), 3)
        self.assertEqual(self.count(self.store, 3330200), 4)

        self.assertEqual(self.train(self.service, self.request(5, [(3330200, 1)], 2)), 0)
        progression = self.store.state.partners['owned']['1']
        self.assertEqual((progression['level'], progression['exp']), (3, 0))
        self.assertEqual(self.count(self.store, 3330200), 3)

    def test_reaching_target_still_returns_only_unused_material_experience(self):
        for template_id, returned in ((3330201, 3), (3330202, 23), (3330203, 98)):
            with self.subTest(template_id=template_id):
                updated, refund = growth.train(partner_state.new_partner(), 1, 1,
                                                [(template_id, 1)], 110)
                self.assertEqual((updated['level'], updated['exp'], refund), (2, 0, returned))
        progression = dict(partner_state.new_partner(), exp=1500)
        updated, refund = growth.train(progression, 1, 1, [(3330201, 1)], 110)
        self.assertEqual((updated['level'], updated['exp'], refund), (2, 500, 5))
        progression = dict(partner_state.new_partner(), level=100)
        updated, refund = growth.train(progression, 1, 5, [(3330203, 3)], 101)
        exp_id = int(catalog.partners()[1]['exp_id'])
        expected_refund = (150000 - catalog.experience_levels()[exp_id, 100]) // 500
        self.assertEqual((updated['level'], updated['exp'], refund), (101, 0, expected_refund))

    def test_save_failure_preserves_materials_and_experience_then_retries(self):
        request = self.request(1, [(3330200, 1)], 1)
        before = copy.deepcopy(self.store.state)
        saved = self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(self.train(self.service, request), -120008)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.train(self.service, request), 0)
        self.assertEqual(self.store.state.partners['owned']['1']['exp'], 500)
        self.assertEqual(self.count(self.store, 3330200), 3)

    def test_insufficient_second_material_preserves_first_material_and_state(self):
        before = copy.deepcopy(self.store.state)
        saved = self.path.read_bytes()
        request = self.request(5, [(3330200, 1), (3330201, 5)], 1)
        self.assertEqual(self.train(self.service, request), -120008)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()
