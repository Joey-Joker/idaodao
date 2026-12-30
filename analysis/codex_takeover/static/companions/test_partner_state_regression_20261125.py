import copy
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import native_partner_catalog as catalog
import partner_gameplay
import partner_protocol as protocol
import partner_state
from native_partners import NativePartners
from native_purchase_store import ItemPolicy, PurchaseError, PurchaseStore

ACTOR = 0x100000010001
NOW = 1794900000


class PartnerDispatchStateRegressionTests(unittest.TestCase):
    def setUp(self):
        self.state = partner_state.initial()
        self.state['owned'] = {str(pid): partner_state.new_partner() for pid in (1, 2)}
        self.state['dispatches']['1001'] = dict(
            partner_ids=[1], started_at=NOW - 3600, ready_at=NOW, claimed=0)

    def test_unknown_dispatch_id_is_rejected_even_after_claim(self):
        row = self.state['dispatches'].pop('1001')
        self.state['dispatches']['999999'] = row
        for claimed in (0, 1):
            with self.subTest(claimed=claimed):
                row['claimed'] = claimed
                with self.assertRaisesRegex(ValueError, 'unknown partner dispatch id'):
                    partner_state.validate(self.state)

    def test_dispatch_rejects_multiple_partners_that_cannot_claim(self):
        row = self.state['dispatches']['1001']
        row['partner_ids'] = [1, 2]
        for claimed in (0, 1):
            with self.subTest(claimed=claimed):
                row['claimed'] = claimed
                with self.assertRaisesRegex(ValueError, 'dispatch partner ids'):
                    partner_state.validate(self.state)

    def test_dispatch_must_reference_an_owned_partner(self):
        self.state['dispatches']['1001']['partner_ids'] = [3]
        with self.assertRaisesRegex(ValueError, 'dispatch references locked partner'):
            partner_state.validate(self.state)

    def test_all_original_dispatch_ids_and_claim_states_remain_valid(self):
        row = self.state['dispatches'].pop('1001')
        for dispatch_id in catalog.dispatches():
            for claimed in (0, 1):
                with self.subTest(dispatch_id=dispatch_id, claimed=claimed):
                    row['claimed'] = claimed
                    self.state['dispatches'] = {str(dispatch_id): row}
                    self.assertIs(partner_state.validate(self.state), self.state)

    def test_unknown_dispatch_id_is_rejected_during_legacy_migration(self):
        self.state['dispatches']['999999'] = self.state['dispatches'].pop('1001')
        for version in (51, 52, 252, 253):
            with self.subTest(version=version):
                legacy = copy.deepcopy(self.state)
                legacy.pop('promotion_quests')
                if version == 51:
                    legacy['infight_array'] = [legacy.pop('infight')]
                    legacy['active_acupoints'] = {}
                    for row in legacy['owned'].values():
                        for field in ('friendly', 'advanced', 'last_dispatch'):
                            row.pop(field)
                        row['favor_exp'] = 0
                original = copy.deepcopy(legacy)
                with self.assertRaisesRegex(ValueError, 'unknown partner dispatch id'):
                    partner_state.migrate(legacy, version)
                self.assertEqual(legacy, original)

    def test_invalid_dispatch_commit_preserves_state_and_save_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'partner.json'
            store = PurchaseStore(path, ACTOR, {}, wall_clock=lambda: NOW)
            proposed = copy.deepcopy(store.state)
            proposed.partners = copy.deepcopy(self.state)
            store._commit(proposed)
            saved = path.read_bytes()
            previous = copy.deepcopy(store.state)
            for dispatch_id, partner_ids in ((999999, [1]), (1001, [1, 2]), (1001, [3])):
                with self.subTest(dispatch_id=dispatch_id, partner_ids=partner_ids):
                    invalid = copy.deepcopy(previous)
                    row = invalid.partners['dispatches'].pop('1001')
                    row['partner_ids'] = partner_ids
                    invalid.partners['dispatches'][str(dispatch_id)] = row
                    with self.assertRaises(PurchaseError):
                        store._commit(invalid)
                    self.assertEqual(store.state, previous)
                    self.assertEqual(path.read_bytes(), saved)

    def test_invalid_dispatch_on_disk_is_rejected_without_rewriting_save(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'partner.json'
            store = PurchaseStore(path, ACTOR, {}, wall_clock=lambda: NOW)
            proposed = copy.deepcopy(store.state)
            proposed.partners = copy.deepcopy(self.state)
            store._commit(proposed)
            original = json.loads(path.read_text(encoding='utf-8'))
            for dispatch_id, partner_ids in ((999999, [1]), (1001, [1, 2]), (1001, [3])):
                with self.subTest(dispatch_id=dispatch_id, partner_ids=partner_ids):
                    invalid = copy.deepcopy(original)
                    row = invalid['partners']['dispatches'].pop('1001')
                    row['partner_ids'] = partner_ids
                    invalid['partners']['dispatches'][str(dispatch_id)] = row
                    path.write_text(json.dumps(invalid), encoding='utf-8')
                    saved = path.read_bytes()
                    with self.assertRaises(PurchaseError):
                        PurchaseStore(path, ACTOR, {}, wall_clock=lambda: NOW)
                    self.assertEqual(path.read_bytes(), saved)

    def test_valid_dispatch_reload_projection_claim_and_replay(self):
        grants, _ = partner_gameplay.dispatch_rewards(catalog.dispatches()[1001])
        policies = {tid: ItemPolicy('normal', 9999, allowed_flags=(0, 1)) for tid, _ in grants}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'partner.json'
            store = PurchaseStore(path, ACTOR, policies, wall_clock=lambda: NOW)
            proposed = copy.deepcopy(store.state)
            proposed.partners = copy.deepcopy(self.state)
            store._commit(proposed)
            reloaded = PurchaseStore(path, ACTOR, policies, wall_clock=lambda: NOW)
            mall = SimpleNamespace(store=reloaded, _restore=lambda: None, snapshot_packets=lambda: [])
            service = NativePartners(mall, dict(actor_id=ACTOR, level=110), lambda *a, **k: None)
            self.assertIsNotNone(service.initial())
            self.assertEqual(partner_gameplay.dispatch_rows(reloaded.state.partners), [(1, 1001, NOW, 0)])
            mid = protocol.DISPATCH_INFO_REQ
            raw = struct.pack('>IIQQIi', 32, mid, 1, ACTOR, mid, 0)
            packet, = service.handle_request(mid, raw)
            self.assertEqual(struct.unpack_from('>5i', packet, 12), (1, 1, 1001, NOW, 0))
            mid = protocol.DISPATCH_REWARD_REQ
            raw = struct.pack('>IIQQIii', 36, mid, 2, ACTOR, mid, 1, 1001)
            for _ in range(2):
                packets = service.handle_request(mid, raw)
                reply = next(packet for packet in packets
                             if int.from_bytes(packet[4:8], 'big') == protocol.DISPATCH_REWARD_RSP)
                self.assertEqual(struct.unpack_from('>ii', reply, 12), (0, 1))
            self.assertEqual(reloaded.state.partners['dispatches']['1001']['claimed'], 1)
            for tid, count in grants:
                self.assertEqual(sum(item.count for item in reloaded.state.items if item.template_id == tid), count)
            self.assertEqual(PurchaseStore(path, ACTOR, policies, wall_clock=lambda: NOW).state.partners,
                             reloaded.state.partners)


if __name__ == '__main__':
    unittest.main()
