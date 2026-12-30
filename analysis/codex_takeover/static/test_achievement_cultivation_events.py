"""通过真实冲穴事务生成临时旧档，验证会话内成就恢复与累计。"""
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
from achievement_progress import Conditions
from achievement_protocol import build_initial
from achievement_state import record_login
from cultivation_adapters import adapters
from native_cultivation import Cultivation
from native_item_effects import ItemEffects
from native_items import Inventory
from native_mall import Mall
from native_purchase_store import PurchaseStore


ACTOR = 281475032260659
ROLE = dict(actor_id=ACTOR, name='培养测试', career=5, level=130)


class MeridianAchievementRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='achievement-cultivation-')
        self.addCleanup(self.temp.cleanup)
        effect = ItemEffects(ACTOR, powers={0: (100, 280), 1: (100, 500)})
        items = SimpleNamespace(actor=ACTOR, bag=Inventory([], (), effect), equipment=(),
                                save_path=Path(self.temp.name) / 'role.json',
                                transfers=SimpleNamespace(stack_limits={}))
        self.mall = Mall(items, 'cultivation-test', lambda *a, **kw: None,
                         catalog=SimpleNamespace(policies={}, products={}),
                         wallets=dict(points=0, bound_points=0, score=0, xiuwei=100))
        self.engine = Cultivation(self.mall, ROLE, 'meridian-test', lambda *a, **kw: None,
                                  adapters={'jingmai': adapters()['jingmai']})
        # 全量成就初始化会加载其他玩法资源，此专项只检查原条件求值与培养提交。
        self.initial_packets = self.enterContext(patch('native_achievements.initial_packets',
                                                      return_value=[build_initial({})]))

    def request(self, mid, body, flow=1):
        return struct.pack('>IIQQI', 28 + len(body), mid, flow, ACTOR, mid) + body

    def upgrade(self, channel=3, flow=1, cost=1):
        before = copy.deepcopy(self.mall.store.state)
        raw = self.request(0x458c, struct.pack('>BBBBH', 0, channel, 0, 0, 0), flow)
        replies = self.engine.handle_request(0x458c, raw)
        ack = next(packet for packet in replies if int.from_bytes(packet[4:8], 'big') == 0x458d)
        self.assertEqual(struct.unpack_from('>i', ack, 12)[0], 0)
        self.assertEqual(self.mall.store.state.cultivation['jingmai']['nodes'],
                         sorted([*before.cultivation['jingmai'].get('nodes', []),
                                 dict(channel=channel, position=0, level=1)],
                                key=lambda row: (row['channel'], row['position'])))
        self.assertEqual(self.mall.store.state.wallets['xiuwei'], before.wallets['xiuwei'] - cost)
        return raw

    def requirement_value(self):
        return Conditions(self.mall.store.state, ROLE).value(catalog()['requirements']['21088'])

    def legacy_save(self, *, counter=None, login_today=True):
        draft = copy.deepcopy(self.mall.store.state)
        record_login(draft, int(self.mall.store.wall_clock()))
        self.mall.store._commit(draft)
        document = json.loads(self.mall.store.path.read_text(encoding='utf-8'))
        if counter is None:
            document['achievements']['counters'].pop('21088', None)
        else:
            document['achievements']['counters']['21088'] = counter
        if not login_today:
            document['achievements']['last_login_day'] = 0
            document['achievements']['login_days'] = 0
        self.mall.store.path.write_text(json.dumps(document, ensure_ascii=False), encoding='utf-8')
        self.mall.store = PurchaseStore(self.mall.store.path, ACTOR, {})
        self.mall._restore()
        self.engine.begin_client_login()

    def test_success_receipt_restores_same_day_login_once_and_survives_reload(self):
        raw = self.upgrade()
        self.legacy_save()
        before = copy.deepcopy(self.mall.store.state)
        self.assertEqual(before.achievements['counters'].get('21088', 0), 0)
        with self.subTest(stage='initial前即可查询成功凭据'):
            self.assertEqual(self.requirement_value(), 1)
        self.engine.initial()
        self.assertTrue(Conditions(self.mall.store.state, ROLE).term(21088, 1))
        self.assertEqual(self.mall.store.state.achievements['counters']['21088'], 1)
        self.assertTrue(Conditions(self.initial_packets.call_args.args[0], ROLE).term(21088, 1))
        self.assertEqual(self.mall.store.state.cultivation, before.cultivation)
        self.assertEqual(self.mall.store.state.cultivation_history, before.cultivation_history)
        self.assertEqual(self.mall.store.state.wallets, before.wallets)
        self.assertEqual(self.mall.store.state.achievements['login_days'], before.achievements['login_days'])
        self.assertEqual(self.mall.store.state.achievements['completed'], before.achievements['completed'])
        saved = self.mall.store.path.read_bytes()
        self.engine.handle_request(0x458c, raw)
        self.engine.initial()
        self.engine.begin_client_login()
        self.engine.initial()
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        loaded = PurchaseStore(self.mall.store.path, ACTOR, {})
        self.assertEqual(loaded.state.achievements['counters']['21088'], 1)
        self.assertEqual(Conditions(loaded.state, ROLE).value(catalog()['requirements']['21088']), 1)

    def test_two_legacy_receipts_then_new_upgrade_persist_three_before_initial(self):
        # 原拓扑连线为 3:0 -> 10:0 -> 1:0，第三次冲穴原修为成本为零。
        old = [self.upgrade(), self.upgrade(channel=10, flow=2)]
        self.legacy_save()
        before = copy.deepcopy(self.mall.store.state)
        self.assertEqual(len(before.cultivation_history), 2)
        self.assertEqual(before.achievements['counters'].get('21088', 0), 0)
        with self.subTest(stage='旧两次在initial前查询为2'):
            self.assertEqual(self.requirement_value(), 2)
        saved = self.mall.store.path.read_bytes()
        self.engine.handle_request(0x458c, old[0])
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        with self.subTest(stage='重放旧请求仍为2'):
            self.assertEqual(self.requirement_value(), 2)
        new = self.upgrade(channel=1, flow=3, cost=0)
        self.assertEqual(len(self.mall.store.state.cultivation_history), 3)
        self.assertEqual(self.mall.store.state.wallets, before.wallets)
        with self.subTest(stage='新事务落盘下限为3'):
            self.assertEqual(self.mall.store.state.achievements['counters']['21088'], 3)
        with self.subTest(stage='旧两次加新一次查询为3'):
            self.assertEqual(self.requirement_value(), 3)
        self.initial_packets.assert_not_called()
        saved = self.mall.store.path.read_bytes()
        for raw in [*old, new]:
            self.engine.handle_request(0x458c, raw)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        loaded = PurchaseStore(self.mall.store.path, ACTOR, {})
        with self.subTest(stage='重载保留3'):
            self.assertEqual(loaded.state.achievements['counters']['21088'], 3)
            self.assertEqual(Conditions(loaded.state, ROLE).value(catalog()['requirements']['21088']), 3)

    def test_higher_saved_counter_is_not_added_to_history_or_reduced(self):
        old = [self.upgrade(), self.upgrade(channel=10, flow=2)]
        self.legacy_save(counter=7)
        self.assertEqual(self.requirement_value(), 7)
        saved = self.mall.store.path.read_bytes()
        for raw in old:
            self.engine.handle_request(0x458c, raw)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.assertEqual(self.requirement_value(), 7)
        new = self.upgrade(channel=1, flow=3, cost=0)
        self.assertEqual(len(self.mall.store.state.cultivation_history), 3)
        self.assertEqual(self.mall.store.state.achievements['counters']['21088'], 8)
        self.assertEqual(self.requirement_value(), 8)
        saved = self.mall.store.path.read_bytes()
        for raw in [*old, new]:
            self.engine.handle_request(0x458c, raw)
        self.engine.initial()
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        loaded = PurchaseStore(self.mall.store.path, ACTOR, {})
        self.assertEqual(loaded.state.achievements['counters']['21088'], 8)

    def test_replays_before_initial_do_not_repeat_costs_or_create_receipts(self):
        old = [self.upgrade(), self.upgrade(channel=10, flow=2)]
        self.legacy_save()
        before = copy.deepcopy(self.mall.store.state)
        saved = self.mall.store.path.read_bytes()
        for raw in [old[0], old[1], old[0]]:
            self.engine.handle_request(0x458c, raw)
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.assertEqual(len(self.mall.store.state.cultivation_history), 2)
        self.initial_packets.assert_not_called()
        self.assertEqual(self.requirement_value(), 2)

    def test_meridian_adapter_rejects_nonzero_upgrade_types(self):
        self.mall.store._commit(copy.deepcopy(self.mall.store.state))
        before = copy.deepcopy(self.mall.store.state)
        saved = self.mall.store.path.read_bytes()
        for kind in (1, 2, 255):
            with self.subTest(kind=kind):
                raw = self.request(0x458c, struct.pack('>BBBBH', kind, 3, 0, 0, 0), kind)
                replies = self.engine.handle_request(0x458c, raw)
                ack = next(packet for packet in replies if int.from_bytes(packet[4:8], 'big') == 0x458d)
                self.assertNotEqual(struct.unpack_from('>i', ack, 12)[0], 0)
                self.assertEqual(self.mall.store.state, before)
                self.assertEqual(self.mall.store.path.read_bytes(), saved)

    def test_saved_node_and_successful_slot_unlock_do_not_prove_node_upgrade(self):
        draft = copy.deepcopy(self.mall.store.state)
        draft.cultivation['jingmai'] = dict(nodes=[dict(channel=3, position=0, level=1)])
        self.mall.store._commit(draft)
        raw = self.request(0x458a, struct.pack('>i', 245))
        replies = self.engine.handle_request(0x458a, raw)
        ack = next(packet for packet in replies if int.from_bytes(packet[4:8], 'big') == 0x458b)
        self.assertEqual(struct.unpack_from('>i', ack, 12)[0], 0)
        self.legacy_save()
        saved = self.mall.store.path.read_bytes()
        self.engine.initial()
        self.assertFalse(Conditions(self.mall.store.state, ROLE).term(21088, 1))
        self.assertEqual(self.mall.store.path.read_bytes(), saved)

    def test_failed_upgrade_cannot_be_recovered_as_success(self):
        draft = copy.deepcopy(self.mall.store.state)
        draft.wallets['xiuwei'] = 0
        self.mall.store._commit(draft)
        raw = self.request(0x458c, struct.pack('>BBBBH', 0, 3, 0, 0, 0))
        replies = self.engine.handle_request(0x458c, raw)
        ack = next(packet for packet in replies if int.from_bytes(packet[4:8], 'big') == 0x458d)
        self.assertNotEqual(struct.unpack_from('>i', ack, 12)[0], 0)
        self.assertEqual(self.mall.store.state.cultivation_history, {})
        self.legacy_save()
        self.engine.initial()
        self.assertFalse(Conditions(self.mall.store.state, ROLE).term(21088, 1))
        self.assertEqual(self.mall.store.state.wallets['xiuwei'], 0)

    def test_recovery_write_failure_keeps_live_and_saved_state_for_retry(self):
        self.upgrade()
        self.legacy_save(login_today=False)
        before = self.mall.store.state
        saved = self.mall.store.path.read_bytes()
        with patch.object(self.mall.store, '_commit', side_effect=OSError('recovery write blocked')):
            with self.assertRaisesRegex(OSError, 'recovery write blocked'):
                self.engine.initial()
        self.assertIs(self.mall.store.state, before)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        self.assertFalse(self.engine._condition_state_sent)
        self.initial_packets.assert_not_called()
        self.engine.initial()
        self.assertTrue(Conditions(self.mall.store.state, ROLE).term(21088, 1))


if __name__ == '__main__':
    unittest.main()
