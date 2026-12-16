"""真实PurchaseStore临时存档：返场扣钥匙、保底、奖励、重送与失败回滚。"""
from pathlib import Path
import copy
import json
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from native_fashion_encore import FashionEncore
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from native_items import NormalItem
from fashion_encore_protocol import EXPLORE_REQ, WISH_REQ, INFO_REQ, CLAIM_REQ

ACTOR = 281475032260659
NONCE = 'a' * 32


def request(mid, values, sequence=1, actor=ACTOR):
    if mid == WISH_REQ:
        body = struct.pack('>i', len(values)) + struct.pack('>' + 'i' * len(values), *values)
    elif mid == CLAIM_REQ:
        body = struct.pack('>iiq', *values)
    else:
        body = struct.pack('>iii', *values)
    return struct.pack('>IIIIQI', 28 + len(body), mid, 0, sequence, actor, mid) + body


class Mall:
    def __init__(self, store):
        self.store = store
        self.actor = store.actor

    def snapshot_packets(self):
        return []

    def _restore(self):
        pass


class Transactions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies = MallCatalog().policies

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'role.json'
        self.store = PurchaseStore(self.path, ACTOR, self.policies,
            initial_items=[NormalItem(3000779, 100, 1000, 0, flags=1)],
            initial_wallets=dict(points=1000000, bound_points=1000000, score=0))
        self.service = FashionEncore(Mall(self.store), NONCE, lambda *a, **kw: None,
            randbelow=lambda n: 99 if n == 100 else 0)

    def tearDown(self):
        self.temp.cleanup()

    def amount(self, item_id):
        return sum(row.count if isinstance(row, NormalItem) else 1 for row in self.store.state.items if row.template_id == item_id)

    def test_single_ten_replay_reload_and_role_isolation(self):
        query = request(EXPLORE_REQ, (11, 0, 1))
        response = self.service.handle_request(EXPLORE_REQ, query)
        self.assertEqual(self.amount(3000779), 999)
        self.assertEqual(self.amount(3000780), 1)
        self.assertEqual(self.amount(3000781), 0)  # 碎片保存在原生拼图位图中。
        self.assertEqual(self.store.state.fashion_encore['garments']['11']['bitmap'], 1)
        saved = self.path.read_bytes()
        self.assertEqual(response, self.service.handle_request(EXPLORE_REQ, query))
        self.assertEqual(saved, self.path.read_bytes())
        self.service.handle_request(EXPLORE_REQ, request(EXPLORE_REQ, (11, 0, 10), 2))
        self.assertEqual(self.amount(3000779), 989)
        self.assertEqual(self.amount(3000780), 11)
        self.assertEqual(self.store.state.fashion_encore['total'], 11)
        self.assertEqual(self.store.state.fashion_encore['garments']['11']['guarantee'], 10)
        reloaded = PurchaseStore(self.path, ACTOR, self.policies)
        self.assertEqual(reloaded.state.fashion_encore, self.store.state.fashion_encore)
        self.assertEqual(PurchaseStore(self.path.with_name('other.json'), ACTOR+1, self.policies).state.fashion_encore['garments'], {})

    def test_all_three_original_guarantees(self):
        for config_id in (11, 12, 13):
            with self.subTest(config_id=config_id):
                cfg = self.service.catalog['main'][str(config_id)]
                self.store.state.fashion_encore['garments'][str(config_id)] = dict(bitmap=1, guarantee=cfg['sBreakEven']-1, completed=0)
                self.service.handle_request(EXPLORE_REQ, request(EXPLORE_REQ, (config_id, 0, 1), config_id))
                row = self.store.state.fashion_encore['garments'][str(config_id)]
                self.assertEqual(row['bitmap'].bit_count(), 2)
                self.assertEqual(row['guarantee'], 0)
        self.assertEqual({self.service.catalog['main'][str(i)]['sBreakEven'] for i in (11, 12, 13)}, {10, 20, 40})

    def test_completion_grants_once_and_stops_unused_ten_draws(self):
        cfg = self.service.catalog['main']['11']
        full = (1 << cfg['m_PuzzleCount']**2) - 1
        self.store.state.fashion_encore['garments']['11'] = dict(bitmap=full & ~(1 << 24), guarantee=39, completed=0)
        result = self.service.handle_request(EXPLORE_REQ, request(EXPLORE_REQ, (11, 0, 10)))
        self.assertEqual(self.amount(3000779), 999)
        self.assertEqual(self.amount(cfg['nGarmentItem']), 1)
        self.assertEqual(self.store.state.fashion_encore['garments']['11']['completed'], 1)
        self.assertEqual(struct.unpack_from('>i', result[0], 24)[0], 1)
        saved = self.path.read_bytes()
        result = self.service.handle_request(EXPLORE_REQ, request(EXPLORE_REQ, (11, 0, 1), 2))
        self.assertNotEqual(struct.unpack_from('>i', result[0], 12)[0], 0)
        self.assertEqual(saved, self.path.read_bytes())

    def test_wish_is_durable_and_does_not_unlock_current_phase(self):
        choices = tuple(sorted(self.service.candidates)[:3])
        main_ids = [self.service.candidates[row_id] for row_id in choices]
        self.assertNotIn(main_ids[0], self.service.fixed)
        self.service.handle_request(WISH_REQ, request(WISH_REQ, choices))
        self.assertEqual(self.store.state.fashion_encore['wishes'], main_ids)
        saved = self.path.read_bytes()
        self.service.handle_request(EXPLORE_REQ, request(EXPLORE_REQ, (main_ids[0], 0, 1), 2))
        self.assertEqual(saved, self.path.read_bytes())
        reloaded = PurchaseStore(self.path, ACTOR, self.policies)
        self.assertEqual(reloaded.state.fashion_encore['wishes'], main_ids)
        self.service.handle_request(WISH_REQ, request(WISH_REQ, (choices[0], choices[0]), 3))
        self.assertEqual(saved, self.path.read_bytes())

    def test_native_initial_list_and_captured_wish_ids(self):
        packet = self.service.initial()
        self.assertEqual(struct.unpack_from('>i', packet, 24)[0], 10)
        self.assertEqual({struct.unpack_from('>i', packet, 28+i*16)[0] for i in range(10)}, self.service.fixed)
        captured = bytes.fromhex('0000002c0000115d0000000000000de900010000034fa0330000115d00000003000003f3000003f200000412')
        response = self.service.handle_request(WISH_REQ, captured)
        self.assertEqual(struct.unpack_from('>i', response[0], 12)[0], 0)
        self.assertEqual(self.store.state.fashion_encore['wishes'], [self.service.candidates[i] for i in (1011,1010,1042)])
        packet = self.service.initial()
        self.assertEqual(struct.unpack_from('>4i', packet, 192), (3,1011,1010,1042))

    def test_original_new_phase_activates_previous_wishes(self):
        self.store.state.fashion_encore.update(phase=32, wishes=[1])
        self.service.handle_request(EXPLORE_REQ, request(EXPLORE_REQ, (1, 0, 1)))
        self.assertEqual(self.store.state.fashion_encore['phase'], 33)
        self.assertEqual(self.store.state.fashion_encore['last_wishes'], [1])
        self.assertEqual(self.store.state.fashion_encore['wishes'], [])

    def test_insufficient_keys_and_save_failure_roll_back(self):
        self.store._commit(self.store.state)
        before = copy.deepcopy(self.store.state)
        saved = self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('test disk error')):
            result = self.service.handle_request(EXPLORE_REQ, request(EXPLORE_REQ, (11, 0, 10)))
        self.assertNotEqual(struct.unpack_from('>i', result[0], 12)[0], 0)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.store.state, before)
        self.store.state.items = []
        self.store._commit(self.store.state)
        saved = self.path.read_bytes()
        self.service.handle_request(EXPLORE_REQ, request(EXPLORE_REQ, (11, 0, 1), 2))
        self.assertEqual(self.path.read_bytes(), saved)

    def test_all_six_milestones_once_with_original_binding(self):
        self.store.state.fashion_encore['total'] = 350
        original_keys = self.amount(3000779)
        for stage in range(1, 7):
            query = request(CLAIM_REQ, (10, stage, 0), stage)
            self.service.handle_request(CLAIM_REQ, query)
            saved = self.path.read_bytes()
            self.service.handle_request(CLAIM_REQ, query)
            self.assertEqual(saved, self.path.read_bytes())
            self.service.handle_request(CLAIM_REQ, request(CLAIM_REQ, (10, stage, 0), stage+10))
            self.assertEqual(saved, self.path.read_bytes())
        self.assertEqual(self.store.state.fashion_encore['claimed'], [1, 2, 3, 4, 5, 6])
        self.assertEqual(self.amount(3000780), 95)
        self.assertEqual(self.amount(3000779), original_keys+30)
        self.assertTrue(all(item.flags == 1 for item in self.store.state.items))

    def test_schema26_migration_keeps_original_state_and_file(self):
        self.store._commit(self.store.state)
        current = json.loads(self.path.read_text(encoding='utf8'))
        fields=('schema','version','actor_id','bag_slots','saved_at','items','powers','cooldowns','wallets',
                'receipts','next_guid','equipped','fashion_owned','fashion_sets','fashion_active','gm_history',
                'shenbing','shenbing_history','cultivation','cultivation_history','travel','identity','installed_bags',
                'bag_expansion_history','skill_books','shenbing_runtime','xinfa_fragments','fitting_lottery')
        document = {key:current[key] for key in fields}
        document['version'] = 26
        del document['cultivation']['affix']
        self.path.write_text(json.dumps(document), encoding='utf8')
        saved = self.path.read_bytes()
        reloaded = PurchaseStore(self.path, ACTOR, self.policies)
        self.assertEqual(reloaded.state.fashion_encore['total'], 0)
        self.assertEqual(reloaded.state.fitting_lottery, self.store.state.fitting_lottery)
        self.assertEqual(saved, self.path.read_bytes())

    def test_login_account_query_is_rejected_without_disconnect_or_mutation(self):
        before = copy.deepcopy(self.store.state)
        # de5fb6真实登录阶段会用账号UID发1159，尚非已入场角色RID。
        inner = struct.pack('>IIIIQI', 29, INFO_REQ, 0, 199, 0x5cf9e178, INFO_REQ) + b'\0'
        self.assertEqual(self.service.handle_request(INFO_REQ, inner), [])
        self.assertEqual(self.store.state, before)
        valid = struct.pack('>IIIIQI', 29, INFO_REQ, 0, 200, ACTOR, INFO_REQ) + b'\0'
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in self.service.handle_request(INFO_REQ, valid)],
                         [0x3fa, 0x115a])

    def test_all_ten_current_prizes_and_repeatable_material_boxes(self):
        original = copy.deepcopy(self.store.state)
        for config_id in sorted(self.service.fixed):
            with self.subTest(config_id=config_id):
                self.store.state = copy.deepcopy(original)
                cfg = self.service.catalog['main'][str(config_id)]
                full = (1 << cfg['m_PuzzleCount']**2)-1
                self.store.state.fashion_encore['garments'][str(config_id)] = dict(
                    bitmap=full & ~(1 << (cfg['m_PuzzleCount']**2-1)),
                    guarantee=cfg['sBreakEven']-1, completed=0)
                self.service.handle_request(EXPLORE_REQ, request(EXPLORE_REQ, (config_id, 0, 1), config_id))
                self.assertEqual(self.amount(cfg['nGarmentItem']), 1)
                self.assertEqual(self.store.state.fashion_encore['garments'][str(config_id)]['completed'], 1)
        self.store.state = copy.deepcopy(original)
        cell = iter(range(1000))
        self.service.randbelow = lambda n: 99 if n == 100 else next(cell) % n
        self.service.handle_request(EXPLORE_REQ, request(EXPLORE_REQ, (54, 1, 100), 200))
        self.assertGreaterEqual(self.amount(self.service.catalog['main']['54']['nGarmentItem']), 2)
        self.assertEqual(self.amount(3000779), 900)


if __name__ == '__main__':
    unittest.main()
