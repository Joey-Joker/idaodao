"""现行 uint32 名望银行与成就投影的隔离回归，不证明原客户端高位兼容性。

名望等级高值仅检验持久化/投影契约，不代表已证明可达到的业务等级。
运行：python -B -m unittest static.test_achievement_renown_high_values -v
"""
from copy import deepcopy
import hashlib
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))

import achievement_protocol as wire
from achievement_catalog import catalog
from achievement_progress import Conditions, completed
from native_achievements import Achievements, handle_completion, initial_packets
from native_force_quick import ForceQuick
from native_items import NormalItem, response
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from native_renown import Renown
from renown_state import UNSYNCED

ACTOR = 281475032260659
NOW = 1794189700  # 固定分配日，任务7对应44008。
NONCE = 'a' * 32


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


def request(mid, body, sequence=1):
    return struct.pack('>IIIIQI', 28 + len(body), mid, 0, sequence, ACTOR, mid) + body


class AchievementRenownHighValuesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies = MallCatalog().policies

    def setUp(self):
        temporary = TemporaryDirectory(prefix='achievement-renown-high-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.role = dict(actor_id=ACTOR, name='临时高值回归', model=bytes(264).hex(),
                         level=150, career=5)
        self.mall = SimpleNamespace(actor=ACTOR, _restore=lambda: None,
            snapshot_packets=lambda: [], money=lambda: response(0x6cd, bytes(8)))
        self.new_store('main')
        self.c = SimpleNamespace(scene_ready=True,
            travel=SimpleNamespace(location={'map_id': 10009}),
            active=[None, None, self.mall], role=self.role,
            cultivation=SimpleNamespace(_condition_state_sent=True),
            profile={'_ratings': dict(gongli=0, zhanli=0), 'fight': [0] * 169},
            social=SimpleNamespace(achievement_family_context=lambda: (0, (False, False))),
            fitting_lottery=SimpleNamespace(
                shop=SimpleNamespace(completed_achievements=lambda: {})))

    def new_store(self, name):
        directory = self.root / name
        directory.mkdir()
        self.mall.store = PurchaseStore(directory / 'role.json', ACTOR, self.policies,
            initial_items=[NormalItem(9554049, 10001, 10, 0, flags=1)],
            initial_wallets={'silver': 123}, wall_clock=lambda: NOW)

    def save_renown(self, **values):
        draft = deepcopy(self.mall.store.state)
        draft.renown.update(values)
        self.mall.store._commit(draft)

    def cold_load(self):
        self.mall.store = PurchaseStore(self.mall.store.path, ACTOR, self.policies,
                                        wall_clock=lambda: NOW)

    def initial_values(self):
        cache = {}
        packets = initial_packets(self.mall.store.state, self.role, condition_values=cache)
        body = next(p for p in packets if opcode(p) == 0x1d6b)[12:]
        count, = struct.unpack_from('>I', body, 8)
        offset = 12 + 8 * count
        levels, = struct.unpack_from('>i', body, offset)
        offset += 4 + 12 * levels
        count, = struct.unpack_from('>I', body, offset)
        offset += 4
        values = {}
        for _ in range(count):
            rid, wide = struct.unpack_from('>Ii', body, offset)
            self.assertIn(wide, (0, 1))
            values[rid], = struct.unpack_from('>Q' if wide else '>I', body, offset + 8)
            offset += 16 if wide else 12
        self.assertEqual(offset, len(body))
        self.assertEqual(values, cache)
        return values

    def claim(self, aid, error=0):
        packets = handle_completion(self.mall, self.role, lambda *a, **k: None,
            wire.COMPLETE_REQ, request(wire.COMPLETE_REQ, struct.pack('>I', aid)))
        result = next(p for p in packets if opcode(p) == 0x1d6e)
        self.assertEqual(struct.unpack_from('>IiI', result, 12),
                         (aid, error, NOW if error == 0 else 0))

    def test_requirement_wire_uses_unsigned32_and_unsigned64(self):
        for value in (0, 0x7fffffff, 0x80000000, 0xfffffffe, 0xffffffff,
                      0x100000000, 0x7fffffffffffffff, 0x8000000000000000,
                      0xffffffffffffffff):
            with self.subTest(value=hex(value)):
                packet = wire.build_requirement_value(215, value)
                rid, wide = struct.unpack_from('>Ii', packet, 12)
                self.assertEqual((rid, wide), (215, int(value > 0xffffffff)))
                self.assertEqual(len(packet), 28 if wide else 24)
                self.assertEqual(int.from_bytes(packet[20:], 'big'), value)
                initial = wire.build_initial({}, requirements=[(215, value)])
                self.assertEqual(initial[32:], packet[12:])
        for value in (-1, 2**64):
            with self.subTest(rejected=value):
                with self.assertRaises(ValueError):
                    wire.build_requirement_value(215, value)
                with self.assertRaises(ValueError):
                    wire.build_initial({}, requirements=[(215, value)])

    def test_type58_and_59_boundaries_cold_initial_sync_and_claim(self):
        for rid, field, aid in ((215, 'dwFame_cur_value', 21212),
                                (265, 'dwFame_level', 2280)):
            self.assertEqual(catalog()['requirements'][str(rid)]['eAchvReqType'],
                             58 if rid == 215 else 59)
            for value in (0x7fffffff, 0x80000000, 0xfffffffe, 0xffffffff):
                with self.subTest(requirement=rid, value=hex(value)):
                    self.new_store(f'{rid}-{value}')
                    sync = Achievements(self.c, lambda *a, **k: None)
                    sync.sync(force=True)
                    self.save_renown(**{field: value})
                    conditions = Conditions(self.mall.store.state, self.role)
                    expected = None if value == UNSYNCED else value
                    self.assertEqual(conditions.value(catalog()['requirements'][str(rid)]),
                                     expected)
                    delta = sync.sync(force=True)
                    if expected is None:
                        self.assertNotIn(rid, sync.values)
                        self.assertFalse(any(opcode(p) == 0x1d6c and
                            int.from_bytes(p[12:16], 'big') == rid for p in delta))
                    else:
                        self.assertEqual(sync.values[rid], value)
                        self.assertIn(wire.build_requirement_value(rid, value), delta)
                    self.cold_load()
                    self.assertEqual(self.mall.store.state.renown[field], value)
                    initial = self.initial_values()
                    if expected is None:
                        self.assertNotIn(rid, initial)
                    else:
                        self.assertEqual(initial[rid], value)
                    self.claim(aid, -120008 if expected is None else 0)
                    saved = self.mall.store.path.read_bytes()
                    self.claim(aid, -120008 if expected is None else 0)
                    self.assertEqual(self.mall.store.path.read_bytes(), saved)
                    self.cold_load()
                    self.assertEqual(aid in completed(self.mall.store.state),
                                     expected is not None)

    def test_unsynced_clears_previously_sent_values_and_rejects_claims(self):
        self.save_renown(dwFame_cur_value=0xfffffffe, dwFame_level=0xfffffffe)
        sync = Achievements(self.c, lambda *a, **k: None)
        sync.sync(force=True)
        self.save_renown(dwFame_cur_value=UNSYNCED, dwFame_level=UNSYNCED)
        packets = sync.sync(force=True)
        for rid, aid in ((215, 21212), (265, 2280)):
            self.assertIn(wire.build_requirement_value(rid, 0), packets)
            self.assertNotIn(rid, sync.values)
            self.assertNotIn(rid, self.initial_values())
            self.claim(aid, -120008)

    def test_real_44008_crosses_int32_with_receipt_cold_initial_sync_and_claim(self):
        quick = ForceQuick(self.c, self.mall, self.role, NONCE,
                           lambda *a, **k: None, clock=lambda: NOW)
        quick.initial()
        self.assertIn('7', self.mall.store.state.force_calendar['tasks'])
        self.assertEqual(quick.catalog['tasks']['7']['quest_id'], 44008)
        self.assertEqual(quick.catalog['tasks']['7']['rewards']['jianghu_fame'], 400)
        self.save_renown(dwFame_cur_value=0x7fffffff, dwFame_level=1)
        before = dict(self.mall.store.state.renown)
        sync = Achievements(self.c, lambda *a, **k: None)
        sync.sync(force=True)
        self.assertEqual(self.initial_values()[215], 0x7fffffff)
        renown = Renown(self.mall)
        renown.initial()
        body = struct.pack('>BBHBIHHHi', 3, 2, 0, 0, 0, 1, 0, 0, 77)
        inner = request(0x3e80, body, sequence=5)
        token = NONCE + '.' + hashlib.sha256(inner).hexdigest()
        packets = quick.handle_request(0x3e80, inner)
        result = next(p for p in packets if opcode(p) == 0x3e81)
        self.assertEqual(struct.unpack_from('>BiIi', result, 12), (3, 0, 9554049, 77))
        state = self.mall.store.state
        receipt = state.force_completion['history'][token]
        self.assertEqual([row['id'] for row in receipt['tasks']], [7, 214])
        self.assertEqual(state.force_completion['finished']['7']['quest_id'], 44008)
        self.assertEqual(state.force_completion['finished']['7']['token'], token)
        self.assertEqual(state.renown, dict(before, dwFame_cur_value=2147484047))
        self.assertEqual(sum(item.count for item in state.items
                             if item.template_id == 9554049), 9)
        bank = next(p for p in packets if opcode(p) == 0x48a9)
        self.assertEqual(struct.unpack_from('>I', bank, 28)[0], 2147484047)
        self.assertEqual(renown.poll_replies(), [bank])
        self.assertEqual(renown.poll_replies(), [])
        self.assertIn(wire.build_requirement_value(215, 2147484047), sync.sync(force=True))
        saved = self.mall.store.path.read_bytes()
        quick.handle_request(0x3e80, inner)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.cold_load()
        self.assertEqual(self.mall.store.state.renown, dict(before, dwFame_cur_value=2147484047))
        self.assertEqual(self.mall.store.state.force_completion['history'][token], receipt)
        initial = self.initial_values()
        self.assertEqual((initial[215], initial[265]), (2147484047, 1))
        bank = Renown(self.mall).initial()[0]
        self.assertEqual(struct.unpack_from('>I', bank, 28)[0], 2147484047)
        self.claim(21212)
        wallets = dict(self.mall.store.state.wallets)
        self.claim(2280)
        self.assertEqual(self.mall.store.state.wallets.get('bound_silver', 0) -
                         wallets.get('bound_silver', 0), 1500000)
        self.assertEqual(self.mall.store.state.wallets.get('martial_tokens', 0) -
                         wallets.get('martial_tokens', 0), 250)
        saved = self.mall.store.path.read_bytes()
        self.cold_load()
        self.claim(21212)
        self.claim(2280)
        quick.handle_request(0x3e80, inner)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main(verbosity=2)
