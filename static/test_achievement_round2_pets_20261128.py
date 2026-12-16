"""宠物独立查询与根入口归属回归；仅使用临时双 Store 和本地静态资源。"""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static'), str(ROOT / 'static' / 'identity')]

from achievement_state import ensure
from identity_core import initial_core
import identity_hunting_pet_catalog as catalog
import identity_hunting_pet_protocol as wire
from identity_practice import initial_practice
from identity_transaction import IdentityTransaction
from identity_ui_predicate_bridge import IdentityPredicateBridge
from native_identity import Identity
from native_identity_pets import NativePets, adoption_record, initial_state, _follow_terms
from native_items import NormalItem
from native_purchase_store import ItemPolicy, PurchaseError, PurchaseStore
from npc_terrain import TerrainBridge


class PetRound2OwnerTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix='achievement-round2-pets-')
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'temporary-role.json'
        self.actor, self.now = 123, 1700000100
        self.policies = {30101001: ItemPolicy('normal', 99, allowed_flags=(0, 1))}
        self.store = self.load_store()
        proposed = deepcopy(self.store.state)
        proposed.items = [NormalItem(30101001, 50001, 2, 0, flags=1)]
        proposed.identity['core'] = initial_core(130, 'SEX_MALE', self.now)
        proposed.identity['activities'].update(practice=initial_practice(self.now), music=[])
        pet = adoption_record(catalog.row(30101001), 3, 'round2-owned-pet', self.now)
        self.rid, self.key = pet['rid'], str(pet['rid'])
        pets = initial_state()
        pets['owned'][self.key] = pet
        pets['origins'][self.key] = dict(test=True)
        proposed.identity['activities']['pets'] = pets
        ensure(proposed)['counters']['786'] = 3
        self.store._commit(proposed)
        self.terrain = TerrainBridge()
        self.sent = []
        self.terrain.bind(self.sent.append)
        self.terrain.activate('round2-pet-scene', self.actor, 10011)
        self.sent.clear()
        self.host = self.make_host(self.store, 'old-or-current')

    def load_store(self):
        return PurchaseStore(self.path, self.actor, self.policies, wall_clock=lambda: self.now)

    def make_host(self, store, nonce):
        host = Identity.__new__(Identity)
        host.mall = SimpleNamespace(actor=self.actor, store=store, _restore=Mock(),
                                    snapshot_packets=lambda: [], money=lambda: b'wallet')
        host.role = dict(actor_id=self.actor, career=5, level=130)
        host.clock = lambda: self.now
        host.catalog = SimpleNamespace(attributes=lambda _: [0] * 97)
        host.c = SimpleNamespace(scene_ready=True,
            travel=SimpleNamespace(location=dict(map_id=10011)),
            npcs=SimpleNamespace(scene='round2-pet-scene'))
        host.tx = IdentityTransaction(host.mall, nonce, schedule=())
        host.emit = Mock()
        # 保留真实就绪检查、宠物适配器、归属校验及事务；省略其他领域的发布。
        host._commit = lambda operation, command, inner, plan: host.tx.commit(
            operation, command, inner, plan, self.now)[0]
        for name in ('fishing', 'atlas', 'contracts', 'treasure', 'assassination', 'hunting',
                     'capture', 'cook_boxes', 'supplies', 'city', 'city_scenery', 'merchant', 'music'):
            setattr(host, name, SimpleNamespace(initial=Mock(return_value=[]),
                poll_replies=Mock(return_value=[]), handle_request=Mock(return_value=None), pending={}))
        host.contracts.state = dict(arrest=dict(active={}), escort=dict(active={}))
        host.treasure.state = host.assassination.state = dict(active={})
        host._recover = Mock(return_value=[])
        host._music_reconcile = Mock(return_value=[])
        host.vitality_packet = Mock(return_value=b'vitality')
        host.core_packets = host.craft_packets = Mock(return_value=[])
        host.cooking_packet = Mock(return_value=b'cooking')
        host.attribute_packets = Mock(return_value=[])
        host.atlas_context, host._next_poll = None, 0
        host.predicates = IdentityPredicateBridge(self.terrain, clock=host.clock)
        host.pets = NativePets(host)
        return host

    def request(self, body, sequence=1):
        return struct.pack('>IIQQI', 28 + len(body), 0x48db, sequence, self.actor, 0x48db) + body

    def bag_query(self, host=None, reserved=0):
        host = self.host if host is None else host
        return host.handle_request(0x48db, self.request(b'\x01' + struct.pack('>i', reserved)))

    def follow(self, host=None):
        host = self.host if host is None else host
        raw = self.request(b'\x04' + struct.pack('>iQiiiQ', 1, self.rid, 0, 90011, 0, self.actor), 2)
        packets = host.handle_request(0x48db, raw)
        self.assertIn(wire.skill_reply(self.rid, 90011, self.actor), packets)
        return packets

    def external_update(self):
        owner = self.load_store()
        proposed = deepcopy(owner.state)
        proposed.identity['activities']['pets']['owned'][self.key]['name'] = '新会话宠物'
        proposed.items[0] = replace(proposed.items[0], count=1)
        ensure(proposed)['counters']['786'] = 4
        owner._commit(proposed)
        return owner, self.make_host(owner, 'new-owner')

    def snapshot(self, owner=None):
        return (self.path.read_bytes(), deepcopy(self.store.state),
                None if owner is None else deepcopy(owner.state))

    def test_stale_bag_query_through_root_does_not_return_old_owned_success(self):
        self.assertEqual(self.bag_query(), [wire.pet_bag_reply(self.host.pets.state['owned'].values())])
        owner, _ = self.external_update()
        before = self.snapshot(owner)
        with (patch.object(self.store, '_commit', side_effect=AssertionError('旧查询不得提交')),
              patch.object(owner, '_commit', side_effect=AssertionError('查询不得改变新 owner'))):
            self.assertEqual(self.bag_query(), [])
        self.assertEqual(self.snapshot(owner), before)
        self.host.emit.assert_called_once_with('identity_pet_rejected', action='get_pet_bag',
            reason='角色存档已在其他会话更新，请重新登录。')
        self.assertEqual(self.sent, [])

    def test_current_and_cold_bag_queries_keep_reserved_field_and_readonly_replay(self):
        expected = [wire.pet_bag_reply(self.host.pets.state['owned'].values())]
        before = self.snapshot()
        for store in (self.store, self.load_store()):
            host = self.make_host(store, 'readonly-query')
            with patch.object(store, '_commit', side_effect=AssertionError('只读查询不得提交')):
                for reserved in (0, 1, -1):
                    self.assertEqual(self.bag_query(host, reserved), expected)
            self.assertEqual(store.state, before[1])
        self.assertEqual(self.snapshot(), before)

    def test_bag_query_preserves_oserror_and_unexpected_exception_contract(self):
        before = self.snapshot()
        for error in (OSError('pet query disk read'), RuntimeError('pet query bug')):
            with self.subTest(error=type(error).__name__):
                with patch('native_purchase_store.read_purchase_save', side_effect=error):
                    with self.assertRaisesRegex(type(error), str(error)):
                        self.bag_query()
        self.assertEqual(self.snapshot(), before)

    def test_stale_initial_stops_before_pet_cleanup_or_owned_snapshot(self):
        owner, fresh = self.external_update()
        self.follow(fresh)
        before = self.snapshot(owner)
        with patch.object(self.host.pets, 'initial', side_effect=AssertionError('旧登录不得清理宠物')):
            with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
                self.host.initial()
        self.host._recover.assert_not_called()
        self.assertEqual(self.snapshot(owner), before)
        self.assertTrue(fresh.pets.state['following'])

    def test_stale_due_and_throttled_polls_keep_new_owner_follow_and_predicates(self):
        self.host._publish_predicates()
        owner, fresh = self.external_update()
        self.follow(fresh)
        fresh._publish_predicates()
        before, sent = self.snapshot(owner), deepcopy(self.sent)
        for throttle in (0, self.now + 1):
            self.host._next_poll = throttle
            with patch.object(self.host.pets, 'poll_replies',
                              side_effect=AssertionError('旧轮询不得进入宠物')):
                with self.assertRaisesRegex(PurchaseError, '其他会话更新'):
                    self.host.poll_replies()
            self.assertEqual(self.host._next_poll, throttle)
            self.assertEqual(self.snapshot(owner), before)
            self.assertEqual(self.sent, sent)
        self.assertTrue(fresh.pets.state['following'])
        self.assertIsNotNone(self.sent[-1]['payload'])
        self.assertEqual(self.sent[-1]['payload']['cage_guids'], ['50001'])

    def test_current_initial_and_poll_publish_owned_capacity_without_writes(self):
        before = self.snapshot()
        with patch('native_identity.performance.owned_music', return_value=dict(packets=[])):
            with patch.object(self.store, '_commit', side_effect=AssertionError('静止初始化不得提交')):
                self.assertIn(wire.pet_bag(self.host.pets.state['owned'].values()), self.host.initial())
                self.assertEqual(self.host.poll_replies(), [])
                self.assertEqual(self.host.poll_replies(), [])
        value = self.sent[-1]['payload']
        self.assertTrue(value['can_add_pet'])
        self.assertEqual(value['owned_count'], 1)
        self.assertEqual(value['cage_guids'], ['50001'])
        self.assertEqual(self.snapshot(), before)

    def test_current_follow_tick_then_cold_initial_cleanup_preserves_achievement_once(self):
        self.follow()
        vitality = self.host.pets.state['owned'][self.key]['vitality']['current']
        self.now += _follow_terms()[0]
        self.assertTrue(self.host.poll_replies())
        self.assertLess(self.host.pets.state['owned'][self.key]['vitality']['current'], vitality)
        after_tick = self.snapshot()
        self.assertEqual(self.host.poll_replies(), [])
        self.assertEqual(self.snapshot(), after_tick)
        cold = self.load_store()
        host = self.make_host(cold, 'cold-initial')
        before_vitality = deepcopy(host.pets.state['owned'][self.key]['vitality'])
        with patch('native_identity.performance.owned_music', return_value=dict(packets=[])):
            packets = host.initial()
        self.assertIn(wire.pet_bag(host.pets.state['owned'].values()), packets)
        self.assertFalse(host.pets.state['following'])
        self.assertEqual(host.pets.state['owned'][self.key]['vitality'], before_vitality)
        self.assertEqual(cold.state.achievements, self.store.state.achievements)
        self.assertEqual(cold.state.achievements['counters']['786'], 3)

    def test_follow_tick_write_failure_propagates_without_packets_or_predicate_clear(self):
        self.follow()
        self.host._publish_predicates()
        self.now += _follow_terms()[0]
        before, sent = self.snapshot(), deepcopy(self.sent)
        with patch('native_purchase_store.os.replace', side_effect=OSError('pet tick write')):
            with self.assertRaisesRegex(OSError, 'pet tick write'):
                self.host.poll_replies()
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.sent, sent)
        self.now += 1
        self.assertTrue(self.host.poll_replies())
        self.assertEqual(self.store.state.achievements, before[1].achievements)

    def test_initial_follow_cleanup_write_failure_preserves_follow_and_achievements(self):
        self.follow()
        before = self.snapshot()
        with patch('native_purchase_store.os.replace', side_effect=OSError('pet initial write')):
            with self.assertRaisesRegex(OSError, 'pet initial write'):
                self.host.initial()
        self.assertEqual(self.snapshot(), before)
        self.assertTrue(self.host.pets.state['following'])
        with patch('native_identity.performance.owned_music', return_value=dict(packets=[])):
            self.assertTrue(self.host.initial())
        self.assertFalse(self.host.pets.state['following'])
        self.assertEqual(self.store.state.achievements, before[1].achievements)


if __name__ == '__main__':
    unittest.main(verbosity=2)
