import copy
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import partner_state
from actor_experience_rewards import recovery_policies
from build_create_role_probe import cs, records_from_file
from career_session import create_career_handlers
from native_dungeon_runtime import expanded_enabled
from native_purchase_store import PurchaseError, PurchaseStore, VERSION
from native_role_protocol import decode_login_response


def legacy_partner_state():
    return dict(owned={}, battle_array=[0] * 7, infight=0, skills={}, equipment=[],
                dispatches={}, operations={})


class PartnerLoginInteractionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = ROOT / 'role_inventory_281475032260660.mall.json'
        paths = [ROOT / 'offline_roles.json', *sorted(ROOT.glob('*.mall.json'))]
        cls.originals = {path: path.read_bytes() for path in paths}
        cls.hashes = {path: hashlib.sha256(raw).hexdigest()
                      for path, raw in cls.originals.items()}
        cls.policies = recovery_policies(expanded_enabled(ROOT))

    @classmethod
    def tearDownClass(cls):
        current = {path: hashlib.sha256(path.read_bytes()).hexdigest()
                   for path in cls.originals}
        if current != cls.hashes:
            raise AssertionError('真实角色存档内容发生变化')

    def document(self):
        return json.loads(self.originals[self.source])

    def temporary_copy(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        for path, raw in self.originals.items():
            (root / path.name).write_bytes(raw)
        return root

    def test_known_v253_structure_adds_only_empty_promotion_quests(self):
        state = legacy_partner_state()
        before = copy.deepcopy(state)

        result = partner_state.migrate(state, 253)

        self.assertEqual(result, dict(before, promotion_quests={}))
        self.assertEqual(state, before)
        self.assertIsNot(result, state)
        partner_state.validate(result)

    def test_unknown_missing_extra_and_future_structures_remain_rejected(self):
        legacy = legacy_partner_state()
        cases = [dict(legacy, unknown={}), None, [],
                 {key: value for key, value in legacy.items() if key != 'owned'}]
        for field in partner_state.initial():
            current = partner_state.initial()
            if field != 'promotion_quests':
                del current[field]
                cases.append(current)
        for state in cases:
            with self.subTest(state=state):
                with self.assertRaisesRegex(ValueError, 'partner state structure'):
                    partner_state.migrate(state, 253)
        with self.assertRaisesRegex(ValueError, 'partner state structure'):
            partner_state.migrate(legacy, 254)

    def test_recognized_shape_still_validates_owned_progress_and_formation(self):
        state = legacy_partner_state()
        state['battle_array'][0] = 1
        with self.assertRaisesRegex(ValueError, 'locked partner'):
            partner_state.migrate(state, 253)
        state = legacy_partner_state()
        state['owned']['1'] = dict(partner_state.new_partner(), level=-1)
        with self.assertRaisesRegex(ValueError, 'level'):
            partner_state.migrate(state, 253)

    def test_existing_promotion_progress_and_forge_guarantees_are_preserved(self):
        import native_partner_catalog
        state = partner_state.initial()
        state['owned']['1'] = partner_state.new_partner()
        state['promotion_quests']['1'] = dict(accepted_at=1, video_watched=0, reward_mask=1)
        group = next(iter(native_partner_catalog.equipment_guarantees()))
        state['forge_guarantees'] = {str(group): [0, 0]}
        before = copy.deepcopy(state)

        self.assertIs(partner_state.migrate(state, 253), state)
        self.assertEqual(state, before)
        self.assertIs(partner_state.migrate(state, 254), state)
        state['promotion_quests']['1']['reward_mask'] = 2
        with self.assertRaisesRegex(ValueError, 'reward order'):
            partner_state.migrate(state, 253)

    def test_pre253_scalar_migration_remains_unchanged(self):
        for version in (52, 57, 245, 252):
            with self.subTest(version=version):
                state = legacy_partner_state()
                before = copy.deepcopy(state)
                result = partner_state.migrate(state, version)
                self.assertEqual(result, dict(before, promotion_quests={}))
                self.assertEqual(state, before)

    def test_full_purchase_store_reads_all_actual_copies_without_writes(self):
        root = self.temporary_copy()
        for path, raw in self.originals.items():
            if not path.name.endswith('.mall.json'):
                continue
            with self.subTest(save=path.name):
                doc = json.loads(raw)
                store = PurchaseStore(root / path.name, doc['actor_id'], self.policies)
                self.assertEqual(store.state.partners['promotion_quests'], {})
                self.assertEqual((root / path.name).read_bytes(), raw)
                self.assertEqual(store.persisted_sha256, hashlib.sha256(raw).hexdigest())

    def test_temporary_store_commit_and_reopen_preserve_migrated_partner_state(self):
        root = self.temporary_copy()
        path = root / self.source.name
        doc = self.document()
        store = PurchaseStore(path, doc['actor_id'], self.policies)
        draft = copy.deepcopy(store.state)
        draft.partners['owned']['1'] = partner_state.new_partner()
        draft.partners['promotion_quests']['1'] = dict(accepted_at=1, video_watched=0, reward_mask=1)
        store._commit(draft)
        persisted = json.loads(path.read_bytes())
        self.assertEqual(persisted['version'], VERSION)
        self.assertEqual(persisted['partners'], draft.partners)
        fresh = PurchaseStore(path, doc['actor_id'], self.policies)
        self.assertEqual(fresh.state.partners, draft.partners)

    def test_full_purchase_store_rejects_unknown_partner_structure(self):
        root = self.temporary_copy()
        doc = self.document()
        doc['partners']['unexpected'] = {}
        path = root / self.source.name
        path.write_text(json.dumps(doc), encoding='utf-8')
        with self.assertRaisesRegex(PurchaseError, 'partner state structure'):
            PurchaseStore(path, doc['actor_id'], self.policies)

    def test_actual_login_role_list_recovers_all_temporary_saves(self):
        root = self.temporary_copy()
        candidate = ROOT / 'player_speed_candidate.dat'
        request = next(packet for mid, direction, packet in records_from_file(candidate)
                       if mid == 0x2e4 and direction == 1)
        events = []
        with patch('native_gameplay.HERE', root):
            session = create_career_handlers(
                candidate, lambda kind, **fields: events.append((kind, fields)))[0]
            replies = session.handle_request(0x2e4, request)
        self.assertEqual(len(replies), 1)
        self.assertEqual(int.from_bytes(replies[0][4:8], 'big'), 0x2ef)
        decoded = decode_login_response(replies[0])
        self.assertEqual({row['actor_id'] for row in decoded['roles']},
                         {row['actor_id'] for row in session.roles.roles})
        self.assertTrue(any(kind == 'local_role_list' for kind, _ in events))
        for path, raw in self.originals.items():
            self.assertEqual((root / path.name).read_bytes(), raw)

    def test_actual_role_selection_activates_migrated_temporary_store(self):
        from npc_terrain import TerrainBridge

        root = self.temporary_copy()
        for name in ('skills_candidate.187.bin', 'skills_bar_candidate.343.bin',
                     'static/feature_resources/runtime_20261029_103807/skills.json',
                     'offline_dungeon_rules.json'):
            source = ROOT / name
            if name == 'offline_dungeon_rules.json' and not source.exists():
                continue
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.read_bytes())
        candidate = ROOT / 'player_speed_candidate.dat'
        login = next(packet for mid, direction, packet in records_from_file(candidate)
                     if mid == 0x2e4 and direction == 1)
        actor = self.document()['actor_id']
        with patch('native_gameplay.HERE', root):
            session = create_career_handlers(
                candidate, lambda *args, **fields: None, terrain=TerrainBridge())[0]
            session.handle_request(0x2e4, login)
            body = struct.pack('>IQ', session.roles.uid, actor) + cs(b'') + bytes(8)
            request = (struct.pack('>II', 28 + len(body), 0x320) + bytes(16)
                       + struct.pack('>I', 0x320) + body)
            replies = session.handle_request(0x320, request)
        self.assertEqual(session.role['actor_id'], actor)
        store = session.active[2].store
        self.assertEqual(store.path.resolve(), (root / self.source.name).resolve())
        self.assertEqual(store.state.partners['promotion_quests'], {})
        self.assertIn(0x32b, [int.from_bytes(packet[4:8], 'big') for packet in replies])


if __name__ == '__main__':
    unittest.main()
