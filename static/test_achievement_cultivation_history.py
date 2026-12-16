"""精工、心法和化灵历史只采用真实 adapter 提交产生的临时回执。"""
from pathlib import Path
import copy
import json
import struct
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from achievement_catalog import catalog
from achievement_progress import Conditions, cultivation_achievement_counts
from achievement_protocol import build_initial
from achievement_state import record_login
from cultivation_adapters import adapters
from native_cultivation import Cultivation
from native_item_effects import ItemEffects
from native_items import EquipmentItem, Inventory, NormalItem
from native_longzhu import adapter as longzhu_adapter
from native_mall import Mall
from native_purchase_store import ItemPolicy, PurchaseStore
from test_achievement_cultivation_events import ACTOR, ROLE


class CultivationHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='cultivation-history-')
        self.addCleanup(self.temp.cleanup)
        self.policies = {tid: ItemPolicy('normal', 9999, allowed_flags=(0, 1))
                         for tid in (10701001, 6304)}
        items = SimpleNamespace(actor=ACTOR,
                                bag=Inventory([NormalItem(10701001, 88, 5, 0, flags=1),
                                               NormalItem(6304, 89, 1, 1, flags=1)], (),
                                              ItemEffects(ACTOR, powers={0: (100, 280), 1: (100, 500)})),
                                equipment=(), save_path=Path(self.temp.name) / 'role.json',
                                transfers=SimpleNamespace(stack_limits={}))
        self.mall = Mall(items, 'history-test', lambda *a, **kw: None,
                         catalog=SimpleNamespace(policies=self.policies, products={}),
                         wallets=dict(points=0, bound_points=0, score=0,
                                      xiuwei=100000, bound_silver=200000000, silver=1000))
        selected = adapters()
        self.engine = Cultivation(self.mall, ROLE, 'history-nonce', lambda *a, **kw: None,
                                  adapters=dict(jingmai=selected['jingmai'], xinfa=selected['xinfa'],
                                                longzhu=longzhu_adapter(ROLE)))
        self.enterContext(patch('native_achievements.initial_packets', return_value=[build_initial({})]))

    def transact(self, mid, body, flow):
        raw = struct.pack('>IIQQI', 28 + len(body), mid, flow, ACTOR, mid) + body
        return raw, self.engine.handle_request(mid, raw)

    def ack(self, replies, mid):
        packet = next(packet for packet in replies if int.from_bytes(packet[4:8], 'big') == mid)
        self.assertEqual(struct.unpack_from('>i', packet, 12)[0], 0)

    def legacy_save(self):
        draft = copy.deepcopy(self.mall.store.state)
        record_login(draft, int(self.mall.store.wall_clock()))
        self.mall.store._commit(draft)
        document = json.loads(self.mall.store.path.read_text(encoding='utf-8'))
        for key in ('21085', '21087', '21088'):
            document['achievements']['counters'].pop(key, None)
        self.mall.store.path.write_text(json.dumps(document, ensure_ascii=False), encoding='utf-8')
        self.mall.store = PurchaseStore(self.mall.store.path, ACTOR, self.policies)
        self.mall._restore()

    def test_real_jinggong_receipt_restores_but_zhuomo_does_not_count(self):
        before = copy.deepcopy(self.mall.store.state)
        raw, replies = self.transact(0x4330, struct.pack('>HBHH', 0, 2, 0, 1), 1)
        self.ack(replies, 0x4331)
        after = self.mall.store.state
        self.assertEqual(next(item.count for item in after.items if item.guid == 88), 4)
        self.assertLess(after.wallets['bound_silver'], before.wallets['bound_silver'])
        slot = after.cultivation['longzhu']['slots'][0]
        self.assertGreater((slot['jinggong_level'], slot['jinggong_exp']), (0, 0))
        _, replies = self.transact(0x4336, struct.pack('>HBHH', 0, 2, 0, 1), 2)
        self.ack(replies, 0x4337)
        self.assertEqual(len(self.mall.store.state.cultivation_history), 2)
        self.legacy_save()
        self.assertEqual(cultivation_achievement_counts(self.mall.store.state.cultivation_history),
                         {'21085': 1})
        self.assertTrue(Conditions(self.mall.store.state, ROLE).term(21085, 1))
        saved = self.mall.store.path.read_bytes()
        self.engine.handle_request(0x4330, raw)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.engine.initial()
        self.assertEqual(self.mall.store.state.achievements['counters']['21085'], 1)
        loaded = PurchaseStore(self.mall.store.path, ACTOR, self.policies)
        self.assertEqual(loaded.state.achievements['counters']['21085'], 1)

    def test_real_legacy_heart_breakthrough_excludes_book_exp_and_type1_nodes(self):
        body = b'\x03' + struct.pack('>BHB', 2, 1, 0) + bytes(4) + struct.pack('>HHHi', 0, 0, 0, 3)
        _, replies = self.transact(0x3e80, body, 10)
        self.assertTrue(any(int.from_bytes(packet[4:8], 'big') == 0x459a for packet in replies))
        self.assertEqual(self.mall.store.state.cultivation['xinfa']['bag']['0']['id'], 501)
        self.assertNotIn(89, {item.guid for item in self.mall.store.state.items})
        _, replies = self.transact(0x459d, struct.pack('>Hi', 0, 1), 11)
        self.ack(replies, 0x459e)
        for flow, node in enumerate((0, 2, 6, 4, 8), 12):
            _, replies = self.transact(0x458c, struct.pack('>BBBBH', 1, 0, node, 0, 0), flow)
            self.ack(replies, 0x458d)
        self.assertEqual(cultivation_achievement_counts(self.mall.store.state.cultivation_history), {})
        self.assertFalse(Conditions(self.mall.store.state, ROLE).term(21087, 1))
        self.assertFalse(Conditions(self.mall.store.state, ROLE).term(21088, 1))
        wallet = copy.deepcopy(self.mall.store.state.wallets)
        raw, replies = self.transact(0x45a1, struct.pack('>H', 0), 20)
        self.ack(replies, 0x45a2)
        self.assertEqual(self.mall.store.state.cultivation['xinfa']['bag']['0']['cycle'], 1)
        self.assertEqual(self.mall.store.state.wallets, wallet)
        self.legacy_save()
        self.assertEqual(cultivation_achievement_counts(self.mall.store.state.cultivation_history),
                         {'21087': 1})
        self.assertTrue(Conditions(self.mall.store.state, ROLE).term(21087, 1))
        saved = self.mall.store.path.read_bytes()
        self.engine.handle_request(0x45a1, raw)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.engine.initial()
        self.assertEqual(self.mall.store.state.achievements['counters']['21087'], 1)
        loaded = PurchaseStore(self.mall.store.path, ACTOR, self.policies)
        self.assertEqual(loaded.state.achievements['counters']['21087'], 1)

    def test_real_modern_heart_breakthrough_restores_only_committed_receipt(self):
        from xinfa_catalog import yanxi_rows

        draft = copy.deepcopy(self.mall.store.state)
        # 复用既有 test_cultivation_items 的研习完成 fixture；突破回执由真实事务生成。
        row = dict(id=1001, source_id=510, source_position=0, cw_ids=[501], cw_efficiency=[1],
                   nx_attrs=[3331], nx_qualities=[3], nx_candidates=[[]],
                   bitmap=[1] * (max(yanxi_rows(1001, 1)) + 1), cycle=1, instance_uid='123')
        draft.cultivation['xinfa'] = dict(bag={}, new_bag={'0': row}, pages={}, pages_new={}, page=0)
        self.mall.store._commit(draft)
        self.assertFalse(Conditions(self.mall.store.state, ROLE).term(21087, 1))
        raw, replies = self.transact(0x4574, struct.pack('>i', 0), 30)
        self.ack(replies, 0x4575)
        self.assertEqual(self.mall.store.state.cultivation['xinfa']['new_bag']['0']['cycle'], 2)
        self.legacy_save()
        self.assertEqual(cultivation_achievement_counts(self.mall.store.state.cultivation_history),
                         {'21087': 1})
        self.assertTrue(Conditions(self.mall.store.state, ROLE).term(21087, 1))
        saved = self.mall.store.path.read_bytes()
        self.engine.handle_request(0x4574, raw)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.engine.initial()
        self.assertEqual(self.mall.store.state.achievements['counters']['21087'], 1)
        loaded = PurchaseStore(self.mall.store.path, ACTOR, self.policies)
        self.assertEqual(Conditions(loaded.state, ROLE).value(catalog()['requirements']['21087']), 1)


class GreenForgeHistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from native_mall_catalog import MallCatalog
        cls.catalog = MallCatalog()

    def setUp(self):
        from career_profiles import load_profiles
        from native_growth_profile import lingshi_power

        self.temp = tempfile.TemporaryDirectory(prefix='green-forge-history-')
        self.addCleanup(self.temp.cleanup)
        items = SimpleNamespace(actor=ACTOR,
                                bag=Inventory([NormalItem(3333001, 88, 3, 0, flags=1)], (),
                                              ItemEffects(ACTOR, powers={0: (100, 280), 1: (100, 500)})),
                                equipment=(), save_path=Path(self.temp.name) / 'role.json',
                                transfers=SimpleNamespace(stack_limits={}))
        self.mall = Mall(items, 'green-forge-history', lambda *a, **kw: None,
                         catalog=self.catalog,
                         wallets=dict(points=0, bound_points=0, score=0, bound_silver=250000))
        self.engine = Cultivation(self.mall, ROLE, 'green-forge-nonce', lambda *a, **kw: None,
                                  adapters={'lingshi': adapters()['lingshi']},
                                  lingshi_power=lambda ids: lingshi_power(load_profiles(130)[5], ids))
        self.enterContext(patch('native_achievements.initial_packets', return_value=[build_initial({})]))
        draft = copy.deepcopy(self.mall.store.state)
        record_login(draft, int(self.mall.store.wall_clock()))
        self.mall.store._commit(draft)

    def forge(self):
        from native_lingshi_catalog import enum_quality, forge_id_for_enums, tables

        requirement = catalog()['requirements']['27301']
        self.assertEqual((requirement['eAchvReqType'], requirement['iAchvReqParam1']), (433, 1))
        self.assertEqual(forge_id_for_enums(1, 0), 111)
        forge = next(row for row in tables()['LingshiForgeTable'] if int(row['iId']) == 111)
        self.assertEqual(forge['eQualityType'], 'E_LINGSHI_QUALITY_TYPE_GREEN')
        self.assertEqual(enum_quality(forge['eQualityType']), requirement['iAchvReqParam1'])
        raw = struct.pack('>IIQQI', 35, 0x206c, 1, ACTOR, 0x206c) + struct.pack('>BBBi', 1, 1, 0, 1)
        replies = self.engine.handle_request(0x206c, raw)
        ack = next(packet for packet in replies if int.from_bytes(packet[4:8], 'big') == 0x206d)
        created, = [item for item in self.mall.store.state.items if isinstance(item, EquipmentItem)]
        self.assertEqual(struct.unpack_from('>iiQ', ack, 12), (0, 1, created.guid))
        self.assertEqual(self.mall.store.state.wallets['bound_silver'], 0)
        self.assertNotIn(88, {item.guid for item in self.mall.store.state.items})
        receipt, = self.mall.store.state.cultivation_history.values()
        self.assertEqual(receipt['system'], 'lingshi')
        self.assertEqual(receipt['command'], dict(mid=0x206c, action='forge', forge_id=111, count=1))
        self.assertEqual(receipt['response'], [ack.hex()])
        self.assertEqual(self.mall.store.state.achievements['counters']['27301'], 1)
        return raw

    def legacy_save(self, counter=None):
        history = copy.deepcopy(self.mall.store.state.cultivation_history)
        document = json.loads(self.mall.store.path.read_text(encoding='utf-8'))
        self.assertEqual(document['cultivation_history'], history)
        if counter is None:
            document['achievements']['counters'].pop('27301', None)
        else:
            document['achievements']['counters']['27301'] = counter
        self.mall.store.path.write_text(json.dumps(document, ensure_ascii=False), encoding='utf-8')
        self.mall.store = PurchaseStore(self.mall.store.path, ACTOR, self.catalog.policies)
        self.mall._restore()
        self.engine.begin_client_login()
        self.assertEqual(self.mall.store.state.cultivation_history, history)

    def test_real_green_forge_receipt_restores_progress_and_claim_after_cold_load(self):
        from achievement_protocol import COMPLETE_REQ
        from native_achievements import handle_completion
        from native_lingshi_catalog import enum_quality, tables

        self.engine.nonce = 'green-forge-blue-0'
        self.forge()
        self.assertIn(4020502, {item.template_id for item in self.mall.store.state.items})
        template = next(row for row in tables()['LingshiTable'] if int(row['iItemId']) == 4020502)
        self.assertEqual(enum_quality(template['eQualityType']), 2)
        for rid in ('27001', '27002'):
            self.assertEqual(Conditions(self.mall.store.state, ROLE).value(catalog()['requirements'][rid]), 0)
            self.assertNotIn(rid, self.mall.store.state.achievements['counters'])
        self.legacy_save()
        self.assertNotIn('27301', self.mall.store.state.achievements['counters'])
        conditions = Conditions(self.mall.store.state, ROLE)
        self.assertEqual(conditions.value(catalog()['requirements']['27301']), 1)
        self.assertTrue(conditions.eligible(catalog()['definitions']['273011'], 0))
        for rid in ('27001', '27002'):
            self.assertEqual(conditions.value(catalog()['requirements'][rid]), 0)
            self.assertNotIn(rid, self.mall.store.state.achievements['counters'])
        self.engine.initial()
        self.assertEqual(self.mall.store.state.achievements['counters']['27301'], 1)
        raw = struct.pack('>IIQQII', 32, COMPLETE_REQ, 2, ACTOR, COMPLETE_REQ, 273011)
        replies = handle_completion(self.mall, ROLE, lambda *a, **kw: None, COMPLETE_REQ, raw)
        ack = next(packet for packet in replies if int.from_bytes(packet[4:8], 'big') == 0x1d6e)
        self.assertEqual(struct.unpack_from('>Ii', ack, 12), (273011, 0))
        loaded = PurchaseStore(self.mall.store.path, ACTOR, self.catalog.policies)
        self.assertEqual(loaded.state.achievements['counters']['27301'], 1)
        self.assertIn('273011', loaded.state.achievements['completed'])
        for rid in ('27001', '27002'):
            self.assertEqual(Conditions(loaded.state, ROLE).value(catalog()['requirements'][rid]), 0)
            self.assertNotIn(rid, loaded.state.achievements['counters'])

    def test_real_green_forge_history_preserves_higher_counter(self):
        raw = self.forge()
        self.legacy_save(counter=7)
        self.assertEqual(Conditions(self.mall.store.state, ROLE).value(catalog()['requirements']['27301']), 7)
        self.engine.initial()
        saved = self.mall.store.path.read_bytes()
        for _ in range(3):
            self.engine.handle_request(0x206c, raw)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        loaded = PurchaseStore(self.mall.store.path, ACTOR, self.catalog.policies)
        self.assertEqual(loaded.state.achievements['counters']['27301'], 7)
        self.assertEqual(len(loaded.state.cultivation_history), 1)

    def test_real_green_forge_receipt_replay_does_not_increment_restored_progress(self):
        raw = self.forge()
        self.legacy_save()
        self.engine.initial()
        before = copy.deepcopy(self.mall.store.state)
        saved = self.mall.store.path.read_bytes()
        receipt, = before.cultivation_history.values()
        for _ in range(3):
            replies = self.engine.handle_request(0x206c, raw)
            ack = next(packet for packet in replies if int.from_bytes(packet[4:8], 'big') == 0x206d)
            self.assertEqual(ack.hex(), receipt['response'][0])
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.assertEqual(len(self.mall.store.state.cultivation_history), 1)
        self.assertEqual(Conditions(self.mall.store.state, ROLE).value(catalog()['requirements']['27301']), 1)
        loaded = PurchaseStore(self.mall.store.path, ACTOR, self.catalog.policies)
        self.assertEqual(loaded.state.achievements['counters']['27301'], 1)

    def test_real_green_forge_history_counts_receipts_instead_of_batch_quantity(self):
        draft = copy.deepcopy(self.mall.store.state)
        draft.items = [NormalItem(3333001, 88, 9, 0, flags=1)]
        draft.wallets['bound_silver'] = 750000
        self.mall.store._commit(draft)
        requests = []
        for flow, count in enumerate((2, 1), 1):
            raw = struct.pack('>IIQQI', 35, 0x206c, flow, ACTOR, 0x206c) + struct.pack('>BBBi', 1, 1, 0, count)
            requests.append(raw)
            replies = self.engine.handle_request(0x206c, raw)
            ack = next(packet for packet in replies if int.from_bytes(packet[4:8], 'big') == 0x206d)
            self.assertEqual(struct.unpack_from('>ii', ack, 12), (0, count))
            self.assertEqual(cultivation_achievement_counts(self.mall.store.state.cultivation_history),
                             {'27301': flow})
        self.assertEqual(len([item for item in self.mall.store.state.items if isinstance(item, EquipmentItem)]), 3)
        self.assertEqual(self.mall.store.state.wallets['bound_silver'], 0)
        self.legacy_save()
        self.assertEqual(Conditions(self.mall.store.state, ROLE).value(catalog()['requirements']['27301']), 2)
        self.engine.initial()
        saved = self.mall.store.path.read_bytes()
        for raw in requests:
            self.engine.handle_request(0x206c, raw)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        loaded = PurchaseStore(self.mall.store.path, ACTOR, self.catalog.policies)
        self.assertEqual(loaded.state.achievements['counters']['27301'], 2)
        self.assertEqual(len(loaded.state.cultivation_history), 2)

    def test_real_blue_and_purple_forge_receipts_do_not_restore_green_forge_progress(self):
        from native_lingshi_catalog import enum_quality, forge_id_for_enums, tables

        requests = []
        for quality, forge_id, material, money in ((2, 141, 3333002, 1250000), (3, 171, 3333003, 4500000)):
            with self.subTest(quality=quality):
                self.assertEqual(forge_id_for_enums(quality, 0), forge_id)
                forge = next(row for row in tables()['LingshiForgeTable'] if int(row['iId']) == forge_id)
                self.assertEqual(enum_quality(forge['eQualityType']), quality)
                draft = copy.deepcopy(self.mall.store.state)
                draft.items = [NormalItem(material, 88, 3, 0, flags=1)]
                draft.wallets['bound_silver'] = money
                self.mall.store._commit(draft)
                raw = struct.pack('>IIQQI', 35, 0x206c, quality, ACTOR, 0x206c) + struct.pack('>BBBi', 1, quality, 0, 1)
                requests.append(raw)
                replies = self.engine.handle_request(0x206c, raw)
                ack = next(packet for packet in replies if int.from_bytes(packet[4:8], 'big') == 0x206d)
                self.assertEqual(struct.unpack_from('>ii', ack, 12), (0, 1))
                self.assertEqual(self.mall.store.state.wallets['bound_silver'], 0)
                self.assertNotIn(88, {item.guid for item in self.mall.store.state.items})
                receipt = next(receipt for receipt in self.mall.store.state.cultivation_history.values()
                               if receipt['command']['forge_id'] == forge_id)
                self.assertEqual(receipt['system'], 'lingshi')
                self.assertEqual(receipt['command'], dict(mid=0x206c, action='forge', forge_id=forge_id, count=1))
                self.assertEqual(receipt['response'], [ack.hex()])
                self.assertNotIn('27301', self.mall.store.state.achievements['counters'])
        self.assertEqual(len(self.mall.store.state.cultivation_history), 2)
        self.legacy_save()
        self.engine.initial()
        saved = self.mall.store.path.read_bytes()
        for raw in requests:
            self.engine.handle_request(0x206c, raw)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.assertEqual(cultivation_achievement_counts(self.mall.store.state.cultivation_history), {})
        self.assertEqual(Conditions(self.mall.store.state, ROLE).value(catalog()['requirements']['27301']), 0)
        self.assertFalse(Conditions(self.mall.store.state, ROLE).eligible(catalog()['definitions']['273011'], 0))
        self.assertNotIn('27301', self.mall.store.state.achievements['counters'])
        loaded = PurchaseStore(self.mall.store.path, ACTOR, self.catalog.policies)
        self.assertEqual(loaded.state.cultivation_history, self.mall.store.state.cultivation_history)
        self.assertEqual(Conditions(loaded.state, ROLE).value(catalog()['requirements']['27301']), 0)
        self.assertNotIn('27301', loaded.state.achievements['counters'])

    def test_real_non_forge_lingshi_receipt_does_not_restore_green_forge_progress(self):
        draft = copy.deepcopy(self.mall.store.state)
        draft.items.append(NormalItem(3333031, 89, 1, 1, flags=1))
        draft.equipped.append(EquipmentItem(4020501, 90, 0, self.catalog.policies[4020501].durability,
            container=52, flags=1, lingshi=dict(main_attr=8102012, refine=0, identified=1,
                lingli=1300, refining=0, entries=[dict(id=1012, refine=0), dict(id=1022, refine=0)])))
        self.mall.store._commit(draft)
        raw = struct.pack('>IIQQI', 29, 0x207a, 2, ACTOR, 0x207a) + b'\0'
        replies = self.engine.handle_request(0x207a, raw)
        ack = next(packet for packet in replies if int.from_bytes(packet[4:8], 'big') == 0x207b)
        self.assertEqual(struct.unpack_from('>iBi', ack, 12), (0, 0, 1))
        self.assertNotIn(89, {item.guid for item in self.mall.store.state.items})
        receipt, = self.mall.store.state.cultivation_history.values()
        self.assertEqual(receipt['system'], 'lingshi')
        self.assertEqual(receipt['command']['action'], 'slot_upgrade')
        self.assertNotIn('27301', self.mall.store.state.achievements['counters'])
        self.legacy_save()
        self.engine.initial()
        saved = self.mall.store.path.read_bytes()
        self.engine.handle_request(0x207a, raw)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.assertEqual(len(self.mall.store.state.cultivation_history), 1)
        self.assertEqual(cultivation_achievement_counts(self.mall.store.state.cultivation_history), {})
        self.assertFalse(Conditions(self.mall.store.state, ROLE).term(27301, 1))
        self.assertFalse(Conditions(self.mall.store.state, ROLE).eligible(catalog()['definitions']['273011'], 0))
        self.assertNotIn('27301', self.mall.store.state.achievements['counters'])
        loaded = PurchaseStore(self.mall.store.path, ACTOR, self.catalog.policies)
        self.assertEqual(len(loaded.state.cultivation_history), 1)
        self.assertEqual(Conditions(loaded.state, ROLE).value(catalog()['requirements']['27301']), 0)
        self.assertNotIn('27301', loaded.state.achievements['counters'])

    def test_failed_green_forge_write_retries_after_cold_load_once(self):
        before = copy.deepcopy(self.mall.store.state)
        saved = self.mall.store.path.read_bytes()
        raw = struct.pack('>IIQQI', 35, 0x206c, 1, ACTOR, 0x206c) + struct.pack('>BBBi', 1, 1, 0, 1)
        self.engine.nonce = 'green-forge-failed-write-retry'
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('green forge write blocked')) as replace:
            replies = self.engine.handle_request(0x206c, raw)
        replace.assert_called_once()
        ack = next(packet for packet in replies if int.from_bytes(packet[4:8], 'big') == 0x206d)
        self.assertNotEqual(struct.unpack_from('>i', ack, 12)[0], 0)
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.legacy_save()
        self.engine.initial()
        self.assertEqual(self.mall.store.state.cultivation_history, {})
        self.assertEqual(cultivation_achievement_counts(self.mall.store.state.cultivation_history), {})
        self.assertNotIn('27301', self.mall.store.state.achievements['counters'])
        self.assertFalse(Conditions(self.mall.store.state, ROLE).eligible(catalog()['definitions']['273011'], 0))
        loaded = PurchaseStore(self.mall.store.path, ACTOR, self.catalog.policies)
        self.assertEqual(loaded.state.cultivation_history, {})
        self.assertNotIn('27301', loaded.state.achievements['counters'])
        self.assertEqual(Conditions(loaded.state, ROLE).value(catalog()['requirements']['27301']), 0)

        replies = self.engine.handle_request(0x206c, raw)
        ack = next(packet for packet in replies if int.from_bytes(packet[4:8], 'big') == 0x206d)
        self.assertEqual(struct.unpack_from('>ii', ack, 12), (0, 1))
        self.assertEqual(len(self.mall.store.state.cultivation_history), 1)
        receipt, = self.mall.store.state.cultivation_history.values()
        self.assertEqual(receipt['command'], dict(mid=0x206c, action='forge', forge_id=111, count=1))
        self.assertEqual(receipt['response'], [ack.hex()])
        self.assertEqual(cultivation_achievement_counts(self.mall.store.state.cultivation_history),
                         {'27301': 1})
        self.assertEqual(self.mall.store.state.achievements['counters']['27301'], 1)

        cold = PurchaseStore(self.mall.store.path, ACTOR, self.catalog.policies)
        self.assertEqual(len(cold.state.cultivation_history), 1)
        self.assertEqual(cultivation_achievement_counts(cold.state.cultivation_history),
                         {'27301': 1})
        self.assertEqual(cold.state.achievements['counters']['27301'], 1)


if __name__ == '__main__':
    unittest.main()
