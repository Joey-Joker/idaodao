"""照性原请求与当前原表的输入约束；只写系统临时角色/背包。"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from build_create_role_probe import records_from_file
from native_items import NormalItem
from native_mall_catalog import MallCatalog
import native_role_face as face_module
from native_role_protocol import decode_create_request
from native_role_store import load_roles, save_roles
from role_appearance_store import store_path
from static import test_native_mall as mall_fixture


class GenderChangeInputGuards(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        captured = next(raw for mid, direction, raw in records_from_file(ROOT / 'player_speed_candidate.dat')
                        if mid == 0x2f8 and direction == 1)
        cls.captured_model = decode_create_request(captured)['model']
        cls.evidence = json.loads(Path(__file__).with_name('gender_change_commit_evidence_20261127.json').read_bytes())
        cls.original = json.loads(Path(__file__).with_name('gender_change_original_contract_20261120.json').read_bytes())['original']

    def setUp(self):
        self.start_case()

    def start_case(self, *, career=1, old_gender=0, stock=(2, 2), materials=1):
        case = mall_fixture.MallTests()
        case.catalog = self.catalog
        case.setUp()
        self.addCleanup(case.tearDown)
        self.root = Path(case.tmp.name)
        inventory_path = store_path(self.root, mall_fixture.ACTOR)
        case.path = inventory_path.with_name(inventory_path.name.removesuffix('.mall.json') + '.json')
        self.mall = case.attach(nonce='gender-input-guards')
        self.store = self.mall.store
        self.assertEqual(self.store.path, inventory_path)
        self.store.wall_clock = lambda: 1795700000.
        self.store.mono_clock = lambda: 5000.
        self.events = case.events
        model = bytearray(self.captured_model)
        struct.pack_into('>i', model, 0, old_gender)
        self.role = dict(actor_id=self.mall.actor, name='照性约束', model=bytes(model).hex(),
                         career=career, level=130, map_id=100, map_x=0, map_y=0, create_time=1795700000)
        self.role_path = self.root / 'offline_roles.json'
        save_roles(self.role_path, [self.role])
        self.mall.role = self.role
        draft = deepcopy(self.store.state)
        for position, (template, count) in enumerate(((2490231, stock[0]), (2490232, stock[1]),
                                                       (2491032, materials), (150300, 2))):
            if count:
                draft.items.append(NormalItem(template, 0x700000000000001 + position, count, position))
        draft.ready_at[2220250] = 5030.
        self.store._commit(draft)
        self.mall._restore()
        self.face = face_module.RoleFace(self.role_path, lambda event, **fields: self.events.append((event, fields)))

    def model(self, gender=1, *, skin=None):
        model = bytearray.fromhex(self.role['model'])
        struct.pack_into('>i', model, 0, gender)
        if skin is not None:
            struct.pack_into('>i', model, 44, skin)
        return bytes(model)

    def request(self, *, model=None, cost=2490231, unlocks=(), body=None):
        if model is None:
            model = self.model()
        if body is None:
            body = model + struct.pack('>ii', cost, len(unlocks)) + b''.join(struct.pack('>i', i) for i in unlocks)
        return struct.pack('>IIQQI', 28 + len(body), 0x6dc5, 901, self.role['actor_id'], 0x6dc5) + body

    def send(self, packet, **context):
        return self.face.handle_gender(packet, self.role, self.mall, **context)

    def count(self, template):
        return sum(item.count for item in self.store.state.items if item.template_id == template)

    def snapshot(self):
        return dict(files={p.relative_to(self.root).as_posix(): p.read_bytes()
                           for p in self.root.rglob('*') if p.is_file()},
                    role=deepcopy(self.role), state=deepcopy(self.store.state),
                    persisted=self.store.persisted_sha256, revision=self.store.social_revision,
                    bag=deepcopy(self.mall.items.bag.items),
                    powers=deepcopy(self.mall.items.bag.effect_handler.powers),
                    cooldowns=deepcopy(self.mall.items.bag.effect_handler.ready_at),
                    handler=deepcopy(self.face.__dict__))

    def assert_rejected_atomically(self, packet, *, silent=False, **context):
        before = self.snapshot()
        old_model = bytes.fromhex(self.role['model'])
        events_before = len(self.events)
        with patch.object(face_module, 'commit_role_edit', wraps=face_module.commit_role_edit) as commit, \
                patch.object(self.face, '_publish_gender', wraps=self.face._publish_gender) as publish:
            replies = self.send(packet, **context)
            commit.assert_not_called()
            publish.assert_not_called()
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(load_roles(self.role_path), [self.role])
        self.assertFalse(any(event == 'local_role_gender_change' for event, _ in self.events[events_before:]))
        results = [p for p in replies if int.from_bytes(p[4:8], 'big') == 0x6dc6]
        if silent:
            self.assertEqual(replies, [])
        else:
            self.assertEqual(len(results), 1)
            self.assertEqual(struct.unpack_from('>Qii', results[0], 12),
                             (self.role['actor_id'], struct.unpack_from('>i', old_model)[0], face_module.REJECTED))
            self.assertEqual(results[0][28:], old_model)
        for packet in replies:
            self.assertEqual(int.from_bytes(packet[:4], 'big'), len(packet))

    def assert_success(self, replies, model, old_gender):
        result, = [p for p in replies if int.from_bytes(p[4:8], 'big') == 0x6dc6]
        self.assertEqual(struct.unpack_from('>Qii', result, 12), (self.role['actor_id'], old_gender, 0))
        self.assertEqual(result[28:], model)
        self.assertEqual(bytes.fromhex(self.role['model']), model)
        self.assertEqual(load_roles(self.role_path), [self.role])
        self.assertTrue(any(event == 'local_role_gender_change' for event, _ in self.events))

    def test_original_costs_and_current_table_are_exact(self):
        cfg = self.evidence['tables']['current_sfc_config']
        self.assertEqual(hashlib.sha256(bytes.fromhex(cfg['decoded_hex'])).hexdigest(),
                         '8954a981c6f1011cf461692728a075b97d73ef652b28949952731c9912921dbf')
        self.assertEqual(face_module.GENDER_CHANGE_PILLS, frozenset(cfg['cost_templates']))
        self.assertEqual(cfg['cost_templates'], [2490231, 2490232])
        self.assertEqual({str(k): list(v) for k, v in face_module.GENDER_CHANGE_GENDERS.items()}, cfg['available_genders'])
        self.assertEqual(self.original['request_fields'], ['stNew_model', 'iCost_item',
                         'stUnlock_data.iUnlock_cnt', 'stUnlock_data.id[0..count)'])
        self.assertEqual(self.original['unlock_count_min_max'], [0, 10])

    def test_wrong_owner_selector_opcode_and_envelope_lengths_are_silent(self):
        original = self.request()
        for offset, fmt, value in ((0, '>I', 0), (0, '>I', len(original)-1),
                                   (0, '>I', len(original)+1), (4, '>I', 0x11db),
                                   (16, '>Q', 0), (16, '>Q', self.role['actor_id']+1),
                                   (24, '>I', 0x11db)):
            packet = bytearray(original)
            struct.pack_into(fmt, packet, offset, value)
            with self.subTest(offset=offset, value=value):
                self.assert_rejected_atomically(bytes(packet), silent=True)
        for cut in (0, 7, 27, len(original)-1):
            with self.subTest(cut=cut):
                self.assert_rejected_atomically(original[:cut], silent=True)

    def test_model_unlock_count_and_trailing_bytes_must_be_consumed_exactly(self):
        model = self.model()
        bodies = [model[:135], model + struct.pack('>ii', 2490231, -1),
                  model + struct.pack('>ii', 2490231, 11), model + struct.pack('>ii', 2490231, 1),
                  self.request()[28:] + bytes(1), self.request()[28:] + struct.pack('>i', -1)]
        for count in (-1, 31):
            broken = bytearray(model)
            struct.pack_into('>i', broken, 136, count)
            bodies.append(bytes(broken) + struct.pack('>ii', 2490231, 0))
        for index, body in enumerate(bodies):
            with self.subTest(case=index):
                self.assert_rejected_atomically(self.request(body=body), silent=True)

    def test_wrong_cost_cannot_spend_wash_pill_or_other_owned_items(self):
        for cost in (-1, 0, 150300, 2220250, 2490230, 2490233):
            with self.subTest(cost=cost):
                self.assert_rejected_atomically(self.request(cost=cost))

    def test_same_body_and_out_of_enum_body_are_rejected(self):
        for gender in (0, 1, 2):
            with self.subTest(same_body=gender):
                self.start_case(old_gender=gender)
                self.assert_rejected_atomically(self.request(model=self.model(gender)))
        for gender in (-1, 3):
            with self.subTest(out_of_enum=gender):
                self.assert_rejected_atomically(self.request(model=self.model(gender)))

    def test_current_career_whitelist_rejects_forbidden_or_unlisted_pairs(self):
        for career, old, target in ((7, 1, 0), (10, 0, 2), (6, 0, 1), (11, 0, 1), (31, 0, 1)):
            with self.subTest(career=career, target=target):
                self.start_case(career=career, old_gender=old)
                self.assert_rejected_atomically(self.request(model=self.model(target)))

    def test_session_restriction_rejects_before_commit_or_publish(self):
        self.assert_rejected_atomically(self.request(), unavailable_reason='输入守卫测试：会话限制未解除。')

    def test_missing_selected_cost_cannot_substitute_the_other_real_pill(self):
        for cost, stock in ((2490231, (0, 2)), (2490232, (2, 0))):
            with self.subTest(cost=cost):
                self.start_case(stock=stock)
                self.assert_rejected_atomically(self.request(cost=cost))

    def test_missing_unlock_material_rolls_back_the_already_drafted_pill(self):
        self.start_case(materials=0)
        self.assert_rejected_atomically(self.request(model=self.model(skin=409), unlocks=(1,)))

    def test_unknown_unlock_id_preserves_all_owned_materials(self):
        for record in (-1, 0, 0x7fffffff):
            with self.subTest(record=record):
                self.assert_rejected_atomically(self.request(unlocks=(record,)))

    def test_locked_skin_does_not_implicitly_spend_unrequested_material(self):
        self.assertNotEqual(struct.unpack_from('>i', bytes.fromhex(self.role['model']), 44)[0], 409)
        self.assertEqual(self.count(2491032), 1)
        self.assert_rejected_atomically(self.request(model=self.model(skin=409)))

    def test_valid_costs_and_allowed_body_pairs_commit_instead_of_blanket_rejection(self):
        for cost in (2490231, 2490232):
            for career, old, target in ((1, 0, 1), (7, 1, 2), (10, 0, 1)):
                with self.subTest(cost=cost, career=career, target=target):
                    self.start_case(career=career, old_gender=old)
                    before = deepcopy(self.store.state)
                    model = self.model(target)
                    with patch.object(face_module, 'commit_role_edit', wraps=face_module.commit_role_edit) as commit:
                        replies = self.send(self.request(cost=cost, model=model))
                        commit.assert_called_once()
                    self.assert_success(replies, model, old)
                    self.assertEqual(self.count(cost), 1)
                    self.assertEqual(self.count(2490232 if cost == 2490231 else 2490231), 2)
                    self.assertEqual((self.count(2491032), self.count(150300), self.count(2220250)), (1, 2, 4))
                    self.assertEqual(self.store.state.wallets, before.wallets)
                    self.assertEqual(self.store.state.equipped, before.equipped)
                    self.assertEqual(self.store.state.appearance_unlocks, before.appearance_unlocks)
                    self.assertEqual(set(self.store.state.ready_at), set(before.ready_at) | {cost})
                    self.assertEqual(self.store.state.ready_at[2220250], before.ready_at[2220250])
                    self.assertGreater(self.store.state.ready_at[cost], self.store.mono_clock())

    def test_explicit_skin_unlock_uses_the_owned_material_in_the_same_commit(self):
        model = self.model(skin=409)
        with patch.object(face_module, 'commit_role_edit', wraps=face_module.commit_role_edit) as commit:
            replies = self.send(self.request(model=model, unlocks=(1,)))
            commit.assert_called_once()
        self.assert_success(replies, model, 0)
        self.assertEqual((self.count(2490231), self.count(2490232), self.count(2491032)), (1, 2, 0))
        self.assertEqual(self.store.state.appearance_unlocks, [1])

    def test_native_unlock_count_zero_and_ten_decode_without_extra_fields(self):
        before = self.snapshot()
        for cost in (2490231, 2490232):
            for count in (0, 10):
                with self.subTest(cost=cost, count=count):
                    requested = (1,) * count
                    decoded = face_module.decode_gender_request(self.request(cost=cost, unlocks=requested), self.role['actor_id'])
                    self.assertEqual(decoded, (self.model(), cost, requested))
        self.assertEqual(self.snapshot(), before)


if __name__ == '__main__':
    from static.test_mall_gift_receipt_freshness_20261126 import temp_writes_only
    sys.addaudithook(temp_writes_only)
    unittest.main(verbosity=2)

