"""批量验证馥郁50种原生礼包的条件、开箱事务和本地会话入口。"""
from copy import deepcopy
from pathlib import Path
import json
import struct
import sys
import tempfile
import unittest
from dataclasses import dataclass
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from native_fybattle_backend import (
    Backend, CAPACITIES, DAY_SECONDS, LiveBackend, POLICY_SHA256, pools, resources,
)
from native_fybattle_use import Use
from native_purchase_store import PurchaseStore

ACTOR = 281475032260659
NONCE = 'fybattle-scope50-runtime'
NOW = 1_700_000_000
ROLE = dict(actor_id=ACTOR, level=130, sex=1, career=5)
EVIDENCE = ROOT / 'static/gifts/fybattle_scope50_20261207/original_sources_and_pools.json'
POLICY = ROOT / 'static/gifts/fybattle_scope50_20261207/offline_runtime_policy.json'


def request(tick, position, actor=ACTOR):
    body = struct.pack('>BBHBIHHH', 3, 42, position, 0, 0, 1, 0, 0)
    body += struct.pack('>i', 900 + tick)
    return struct.pack('>IIIIQI', 28 + len(body), 0x3e80, 0, tick, actor, 0x3e80) + body


def result_code(packets):
    return struct.unpack_from('>i', packets[-1], 13)[0]


def original_state(source_ids, *, now=NOW, phase='running', buff=0, live=True):
    data = resources()
    rows = []
    for slot, source_id in enumerate(source_ids):
        item = data['item_catalog'][str(source_id)]
        rows.append(dict(guid=91000000000000 + slot, template_id=source_id, count=1,
                         bound=True, expire_time=0, kind=item['kind'], slot=slot))
    instance_id = 720000000000000001
    state = dict(version=2, policy_sha256=POLICY_SHA256, instance_id=instance_id,
        map_id=260009, plane_id=501418, started_at=now - DAY_SECONDS, phase=phase,
        buff_layers={'301371': buff},
        containers={name: ([] if name != 'bag' else deepcopy(rows)) for name in CAPACITIES},
        wallets={}, last_bell_cycle=-1, cooldowns={}, receipts={})
    context = dict(id=instance_id, map_id=260009, plane_id=501418, phase='active', session=NONCE) if live else None
    return state, context


@dataclass
class StoreState:
    identity: dict
    travel: dict


class MemoryStore:
    def __init__(self, source_ids, *, now=NOW, phase='running', buff=0, live=True):
        state, context = original_state(source_ids, now=now, phase=phase, buff=buff, live=live)
        self.actor = ACTOR
        self.now = now
        self.state = StoreState(identity={'activities': {'fybattle': state}},
                                travel={'instance': context, 'pending': None})
        self.fail_next_commit = False

    def wall_clock(self):
        return self.now

    def assert_current_save(self):
        return None

    def inventory_guids(self, proposed):
        return set()

    def allocate_guid(self, proposed, used):
        candidate = 1
        while candidate in used:
            candidate += 1
        return candidate

    def _commit(self, proposed):
        if self.fail_next_commit:
            self.fail_next_commit = False
            raise OSError('injected durable commit failure')
        self.state = proposed


def use_for(store, *, live=True):
    backend_type = LiveBackend if live else Backend
    backend = backend_type(store, lambda upper: 0, expiry_by_template={}, **({'nonce': NONCE} if live else {}))
    if not live:
        backend.nonce = NONCE
    return backend, Use(backend, ROLE, NONCE, lambda *args, **kwargs: None)


class NativeFybattleGiftBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = json.loads(EVIDENCE.read_bytes())
        cls.policy = json.loads(POLICY.read_bytes())
        cls.data = resources()
        cls.compiled = pools()

    def test_frozen_scope_and_all_50_sources_execute_through_native_use(self):
        self.assertEqual(set(self.data['sources']), set(self.policy['source_ids']))
        self.assertEqual(len(self.data['sources']), 50)
        self.assertEqual(len(self.data['pools']), 43)
        self.assertEqual(len(self.compiled), 43)
        for tick, (source_id, entry) in enumerate(self.data['sources'].items(), 1):
            with self.subTest(source_id=source_id):
                store = MemoryStore([int(source_id)])
                backend, use = use_for(store)
                packets = use.handle_request(0x3e80, request(tick, 0))
                self.assertEqual(result_code(packets), 0)
                state = store.state.identity['activities']['fybattle']
                receipt = next(iter(state['receipts'].values()))['response']
                expected_groups = self.compiled[entry['reward_pool']]
                expected_grants = [deepcopy(group['choices'][0]['grant']) for group in expected_groups]
                expected_outcomes = [dict(pool_id=entry['reward_pool'], parcel=group['parcel'],
                                          group=group['group'], index=0) for group in expected_groups]
                self.assertEqual(receipt['source_id'], int(source_id))
                self.assertEqual(receipt['grants'], expected_grants)
                self.assertEqual(receipt['outcomes'], expected_outcomes)
                self.assertFalse(any(row['guid'] == 91000000000000 for row in state['containers']['bag']))
                self.assertEqual(len(state['receipts']), 1)
                self.assertEqual(backend.nonce, NONCE)
        self.assertEqual(self.data['sources']['10510731']['check_pool'], 8334)
        self.assertEqual(self.data['sources']['10510731']['reward_pool'], 8479)

    def test_all_43_runtime_pools_preserve_every_original_weight_and_reward_node(self):
        for pool_id, groups in self.compiled.items():
            original = self.data['pools'][str(pool_id)]['original']
            raw_groups = [group for parcel in original['m_vecNpcDropParcels']
                          for group in parcel['m_vecNpcDropItemGroups']]
            with self.subTest(pool_id=pool_id):
                self.assertEqual(len(groups), len(raw_groups))
                for group, raw_group in zip(groups, raw_groups, strict=True):
                    nodes = raw_group['m_vecNpcDropItems']
                    self.assertEqual(len(group['choices']), len(nodes))
                    for index, (choice, node) in enumerate(zip(group['choices'], nodes, strict=True)):
                        self.assertEqual(choice['weight'], node['m_nWeight'])
                        self.assertEqual(choice['index'], index)
                        expected = (dict(currency=15, count=node['m_nCount'])
                                    if node['m_enType'] == 2 else
                                    dict(template_id=node['m_nItemId'], count=node['m_nCount'],
                                         bound=True, expire_time=0,
                                         kind={0: 'normal', 1: 'equipment'}[node['m_enType']]))
                        self.assertEqual(choice['grant'], expected)

    def test_all_18_original_buff_prepare_gates_reject_without_consumption(self):
        guarded = [(key, row) for key, row in self.data['sources'].items()
                   if row['condition_family'] == 'can_buff_prepare']
        self.assertEqual(len(guarded), 18)
        for tick, (source_id, _) in enumerate(guarded, 1):
            for phase, buff in (('running', 1), ('prepare', 0)):
                with self.subTest(source_id=source_id, phase=phase, buff=buff):
                    store = MemoryStore([int(source_id)], phase=phase, buff=buff)
                    _, use = use_for(store)
                    before = deepcopy(store.state)
                    packets = use.handle_request(0x3e80, request(tick, 0))
                    self.assertLess(result_code(packets), 0)
                    self.assertEqual(store.state, before)
        store = MemoryStore([10510301], phase='prepare', buff=1)
        _, use = use_for(store)
        self.assertEqual(result_code(use.handle_request(0x3e80, request(999, 0))), 0)

    def test_bell_sources_share_the_600_second_instance_cycle(self):
        store = MemoryStore([10510301, 10510302])
        _, use = use_for(store)
        self.assertEqual(result_code(use.handle_request(0x3e80, request(1, 0))), 0)
        before = deepcopy(store.state)
        self.assertLess(result_code(use.handle_request(0x3e80, request(2, 1))), 0)
        self.assertEqual(store.state, before)
        store.now += DAY_SECONDS - 1
        self.assertLess(result_code(use.handle_request(0x3e80, request(3, 1))), 0)
        store.now += 1
        self.assertEqual(result_code(use.handle_request(0x3e80, request(4, 1))), 0)
        self.assertEqual(store.state.identity['activities']['fybattle']['last_bell_cycle'], 2)

    def test_live_use_rejects_missing_instance_context(self):
        store = MemoryStore([10510301], live=False)
        _, use = use_for(store)
        before = deepcopy(store.state)
        self.assertLess(result_code(use.handle_request(0x3e80, request(1, 0))), 0)
        self.assertEqual(store.state, before)

    def test_real_store_replace_failure_rolls_back_then_same_request_and_cold_replay_succeed(self):
        from native_mall_catalog import MallCatalog
        import native_purchase_store

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'role.mall.json'
            catalog = MallCatalog()
            store = PurchaseStore(path, ACTOR, catalog.policies, wall_clock=lambda: NOW)
            state, _ = original_state([10510301], live=False)
            store.state.identity['activities']['fybattle'] = state
            backend, use = use_for(store, live=False)
            packet = request(1, 0)
            before_state = deepcopy(store.state)
            with patch.object(native_purchase_store.legacy, 'atomic_replace', side_effect=OSError('injected replace failure')):
                failed = use.handle_request(0x3e80, packet)
            self.assertLess(result_code(failed), 0)
            self.assertEqual(store.state, before_state)
            self.assertFalse(path.exists())
            self.assertEqual(result_code(use.handle_request(0x3e80, packet)), 0)
            committed = deepcopy(store.state)
            saved = path.read_bytes()
            self.assertEqual(result_code(use.handle_request(0x3e80, packet)), 0)
            self.assertEqual(store.state, committed)
            self.assertEqual(path.read_bytes(), saved)
            cold = PurchaseStore(path, ACTOR, catalog.policies, wall_clock=lambda: NOW)
            _, cold_use = use_for(cold, live=False)
            self.assertEqual(result_code(cold_use.handle_request(0x3e80, packet)), 0)
            self.assertEqual(cold.state, committed)
            self.assertEqual(path.read_bytes(), saved)
            self.assertEqual(backend.store, store)

    def test_shop_equipment_counts_once_across_moves_and_legacy_reload(self):
        from achievement_catalog import catalog
        from achievement_progress import Conditions
        from native_fybattle_service import Service
        from native_mall_catalog import MallCatalog

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'role.mall.json'
            policies = MallCatalog().policies
            store = PurchaseStore(path, ACTOR, policies, wall_clock=lambda: NOW)
            activity, context = original_state([])
            activity['wallets']['31'] = 5000
            origin = dict(map_id=10012, x=1, y=2, z=3, layer=0, direction=0)
            location = dict(origin, map_id=context['map_id'])
            context.update(origin=origin, location=location, created=activity['started_at'],
                           hp={}, dead=[], casts=[])
            draft = deepcopy(store.state)
            draft.identity['activities']['fybattle'] = activity
            draft.travel.update(location=location, instance=context)
            store._commit(draft)
            mall = SimpleNamespace(actor=ACTOR, store=store, money=lambda: b'', _restore=lambda: None)
            service = Service(SimpleNamespace(active=(None, None, mall), session_nonce=NONCE, role=ROLE),
                              lambda *args, **kwargs: None)
            purchase = dict(operation='fy_buy', command_id='a' * 32, offer_id=15326, quantity=1)
            service.portal_command(purchase)
            self.assertEqual(store.state.achievements['counters']['6545'], 1)
            bag = store.state.identity['activities']['fybattle']['containers']['bag']
            item, = bag
            self.assertEqual(item['template_id'], 9201766)
            saved = path.read_bytes()
            service.portal_command(purchase)
            self.assertEqual(path.read_bytes(), saved)

            packets = service.portal_command(dict(operation='move', command_id='b' * 32,
                                                   source=42, source_slot=item['slot'],
                                                   destination=41, destination_slot=0, count=1))
            self.assertEqual(result_code(packets), 0)
            self.assertEqual(store.state.achievements['counters']['6545'], 1)

            legacy = deepcopy(store.state)
            del legacy.achievements['counters']['6545']
            legacy.identity['activities']['fybattle']['containers']['warehouse'].clear()
            path.write_bytes(store._serialize(legacy))
            cold = PurchaseStore(path, ACTOR, policies, wall_clock=lambda: NOW)
            req = catalog()['requirements']['6545']
            self.assertEqual(Conditions(cold.state, ROLE).value(req), 1)
            archived = deepcopy(cold.state)
            receipts = archived.identity['activities']['fybattle']['receipts']
            previous_receipts = deepcopy(receipts)
            receipts.clear()
            cold._commit(archived)
            self.assertEqual(cold.state.achievements['counters']['6545'], 1)
            restored = deepcopy(cold.state)
            restored.identity['activities']['fybattle']['receipts'] = previous_receipts
            cold._commit(restored)
            self.assertEqual(cold.state.achievements['counters']['6545'], 1)


if __name__ == '__main__':
    unittest.main()
