"""师妹乙级补给包：原四分支、事务、重放及原生心法消费。"""
from copy import deepcopy
from functools import partial
import hashlib
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static')]

import child_care
import child_protocol
import gift_cached_random_rules as cached
from gift_catalog import load_catalog
from native_children import NativeChildren
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer, PurchaseStore
from static import test_native_gifts as wire
from static import test_phase32_cached_session as previous
from static.companions.test_child_protocol import child

SOURCE = 1002154
TICKETS = ((0, 1084403, 1), (42, 1084403, 2), (50, 1084405, 1), (92, 1084405, 2))
AUDIT = ROOT / 'static/mall/phase38_candidate_audit_20261129.json'


class ChildSupplyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.rule = load_catalog()['items'][str(SOURCE)]
        cls.original = json.loads(AUDIT.read_bytes())['entries'][1]

    def setUp(self):
        temporary = TemporaryDirectory(prefix='phase39-child-supply-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.case = wire.GiftTests()
        self.case.now, self.case.events = [100.], []
        self.case.catalog = self.catalog
        self.case.gifts = dict(items={str(SOURCE): self.rule}, unsupported={})
        self.role = dict(wire.ROLE, level=160)
        self.enterContext(patch('native_mall.PurchaseStore',
            partial(PurchaseStore, wall_clock=lambda: 1800000000.)))

    def prepare(self, name, count=1, flags=0, fillers=()):
        self.case.root = self.root / name
        self.case.root.mkdir()
        mall = self.case.attach([*fillers, NormalItem(SOURCE, 5, count, 7, flags=flags)])
        mall.store._commit(deepcopy(mall.store.state))
        return mall, self.case.handler_for(mall, self.role)

    def snapshot(self, mall):
        return (deepcopy(mall.store.state), deepcopy(mall.items.bag.items),
                mall.store.path.read_bytes(), mall.store.persisted_sha256)

    def open(self, gifts, ticket, tick=1, batch=1):
        raw = wire.request(tick=tick, batch=batch)
        gifts.randbelow = Mock(return_value=ticket)
        packets = gifts.handle_request(0x3e80, raw)
        self.assertEqual(wire.error(packets), 0, self.case.events)
        gifts.randbelow.assert_called_once_with(100)
        return raw

    def replay(self, mall, gifts, raw):
        before = self.snapshot(mall)
        with patch.object(mall.store, '_commit', side_effect=AssertionError('不得重写')):
            gifts.randbelow = Mock(side_effect=AssertionError('不得重抽'))
            self.assertEqual(wire.error(gifts.handle_request(0x3e80, raw)), 0)
        self.assertEqual(self.snapshot(mall), before)

    def test_original_rule_all_100_tickets_and_bound_counts(self):
        self.assertEqual(self.rule, self.original['rule'])
        self.assertEqual((self.rule['script'], self.rule['cooldown_ms'], self.rule['min_level'],
                          self.rule['batch_max'], self.rule['binding']),
                         ('LuaActorUseRandomBox(10204);', 200, 1, 1, 2))
        evidence = json.loads(AUDIT.read_bytes())
        for name, digest in evidence['resource_sha256'].items():
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), digest)
        for ticket in range(100):
            expected = (1084403, 1) if ticket < 42 else (1084403, 2) if ticket < 50 else (
                1084405, 1) if ticket < 92 else (1084405, 2)
            planned, outcomes = cached.draw_cached(self.rule, Mock(return_value=ticket))
            self.assertEqual(planned, [(dict(template_id=expected[0], count=expected[1],
                                            bound=True, binding=0), 1)])
            self.assertEqual(outcomes[0]['pool_id'], 10204)

    def test_real_registration_limits_and_blocked_sibling_stay_exact(self):
        rows_path = ROOT / 'static/gifts/item_gift_rows.json'
        rows = json.loads(rows_path.read_bytes())
        read_bytes = Path.read_bytes
        for field, value in (('other_effect', 'LuaActorUseRandomBox(10204)'),
                             ('min_level', 0), ('batch_max', 2), ('cooldown', 0)):
            changed = deepcopy(rows)
            changed['items'][str(SOURCE)][field] = value
            def read(path):
                return json.dumps(changed).encode() if path == rows_path else read_bytes(path)
            with self.subTest(field=field), patch.object(Path, 'read_bytes', read):
                with self.assertRaisesRegex(ValueError, 'Original client box use limits changed: 1002154'):
                    cached.apply_cached_rules(dict(items={}, unsupported={}))
        document = dict(items={}, unsupported={'1002153': dict(reason='pending')})
        cached.apply_cached_rules(document)
        self.assertEqual(document['items'][str(SOURCE)], self.rule)
        self.assertNotIn('1002153', document['items'])
        self.assertEqual(document['unsupported']['1002153'], dict(reason='pending'))

    def test_four_branches_both_source_flags_persist_hot_and_cold_replay(self):
        for ticket, material, count in TICKETS:
            for flags in (0, 1):
                with self.subTest(ticket=ticket, flags=flags):
                    mall, gifts = self.prepare(f'branch-{ticket}-{flags}', flags=flags)
                    raw = self.open(gifts, ticket)
                    reward, = mall.store.state.items
                    self.assertEqual((reward.template_id, reward.count, reward.flags), (material, count, 1))
                    self.replay(mall, gifts, raw)
                    expected = deepcopy(mall.store.state)
                    saved = mall.store.path.read_bytes()
                    loaded = self.case.attach()
                    self.assertEqual(loaded.store.state, expected)
                    self.assertEqual(loaded.store.path.read_bytes(), saved)
                    self.replay(loaded, self.case.handler_for(loaded, self.role), raw)

    def test_full_bag_rejects_and_last_source_frees_slot_for_two_pages(self):
        fillers = [NormalItem(2002018, 100 + i, 9999, i) for i in range(32) if i != 7]
        for ticket in (42, 92):
            mall, gifts = self.prepare(f'full-{ticket}', count=2, fillers=fillers)
            before = self.snapshot(mall)
            gifts.randbelow = Mock(return_value=ticket)
            self.assertEqual(wire.error(gifts.handle_request(0x3e80, wire.request())), -120008)
            self.assertEqual(self.snapshot(mall), before)
            mall, gifts = self.prepare(f'released-{ticket}', fillers=fillers)
            self.open(gifts, ticket)
            reward, = [item for item in mall.store.state.items if item.template_id != 2002018]
            self.assertEqual((reward.count, reward.flags), (2, 1))
            self.assertEqual(len(mall.store.state.items), 32)

    def test_save_failure_discards_source_reward_receipt_then_exact_request_retries(self):
        for ticket, _, _ in TICKETS:
            mall, gifts = self.prepare(f'rollback-{ticket}')
            before = self.snapshot(mall)
            raw = wire.request(batch=1)
            gifts.randbelow = Mock(return_value=ticket)
            with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('phase39 disk full')) as write:
                self.assertEqual(wire.error(gifts.handle_request(0x3e80, raw)), -120008)
                write.assert_called_once()
            self.assertEqual(self.snapshot(mall), before)
            self.assertIsNone(gifts.replay_request(raw))
            self.assertEqual(self.open(gifts, ticket), raw)
            self.assertEqual(len(mall.store.state.receipts), 1)
            self.replay(mall, gifts, raw)

    def test_level_batch_cooldown_boundary_and_same_tick_conflict(self):
        mall, gifts = self.prepare('limits', count=4)
        gifts.role = dict(self.role, level=0)
        before = self.snapshot(mall)
        gifts.randbelow = Mock(side_effect=AssertionError('前置拒绝不得随机'))
        self.assertEqual(wire.error(gifts.handle_request(0x3e80, wire.request())), -120008)
        self.assertEqual(self.snapshot(mall), before)
        gifts.role = dict(self.role, level=1)
        first = self.open(gifts, 0)
        before = self.snapshot(mall)
        gifts.randbelow = Mock(side_effect=AssertionError('拒绝不得随机'))
        self.assertEqual(wire.error(gifts.handle_request(0x3e80, wire.request(batch=2))), -120008)
        self.assertEqual(self.snapshot(mall), before)
        ready = mall.store.state.gift_ready_at[SOURCE]
        self.case.now[0] = ready - 0.000001
        self.assertEqual(wire.error(gifts.handle_request(0x3e80, wire.request(tick=2))), -120008)
        self.assertEqual(self.snapshot(mall), before)
        self.case.now[0] = ready
        self.open(gifts, 92, tick=2)
        self.replay(mall, gifts, first)

    def test_both_two_page_rewards_feed_original_skills_and_cold_persist(self):
        for ticket, page, skill in ((42, 1084403, 40301), (92, 1084405, 40501)):
            mall, gifts = self.prepare(f'consumer-{page}')
            proposed = deepcopy(mall.store.state)
            proposed.children['children'] = [child()]
            child_care.settle(proposed.children, int(mall.store.wall_clock()))
            proposed.children['skills'].update(entries=[[skill, 0, 0]], collect_value=39)
            proposed.wallets['silver'] = 1200000
            mall.store._commit(proposed)
            mall._restore()
            opened = self.open(gifts, ticket)
            handler = NativeChildren(mall, self.role, lambda *args, **kwargs: None)
            trained = []
            for tick in (10, 11):
                body = struct.pack('>2i', skill, 1)
                raw = struct.pack('>IIQQI', 28 + len(body), child_protocol.SKILL_UPGRADE_REQ,
                                  tick, wire.ACTOR, child_protocol.SKILL_UPGRADE_REQ) + body
                trained.append(raw)
                with patch('native_children.randbelow', return_value=0) as draw:
                    packets = handler.handle_request(child_protocol.SKILL_UPGRADE_REQ, raw)
                draw.assert_called_once_with(10000)
                response, = [p for p in packets if wire.op(p) == child_protocol.SKILL_UPGRADE_RSP]
                self.assertEqual(struct.unpack_from('>2i', response, 12), (0, 1))
            self.assertEqual(mall.store.state.wallets['silver'], 0)
            self.assertEqual(mall.store.state.items, [])
            self.assertEqual(mall.store.state.children['skills']['entries'], [[skill, 2, 0]])
            self.replay(mall, gifts, opened)
            expected = deepcopy(mall.store.state)
            loaded = self.case.attach()
            self.assertEqual(loaded.store.state, expected)
            child_handler = NativeChildren(loaded, self.role, lambda *args, **kwargs: None)
            before = self.snapshot(loaded)
            with patch('native_children.randbelow', side_effect=AssertionError('冷重放不得重修炼')):
                for raw in trained:
                    child_handler.handle_request(child_protocol.SKILL_UPGRADE_REQ, raw)
            self.assertEqual(self.snapshot(loaded), before)


class ChildSupplySessionTests(unittest.TestCase):
    setUp = previous.CachedGiftSessionTests.setUp
    count = previous.CachedGiftSessionTests.count
    assert_use_success = previous.CachedGiftSessionTests.assert_use_success

    def test_four_owned_branches_real_session_hot_replay_and_cold_login(self):
        proposed = deepcopy(self.store.state)
        proposed.items = [item for item in proposed.items if item.container != 2]
        offer = Offer('fixture.phase39.owned.source', SOURCE, 1, 'points', 0, 1)
        self.store._offer(offer)
        self.store._deliver(proposed, offer, 4)
        self.store._commit(proposed)
        self.mall._restore()
        requests = []
        for ticket, _, _ in TICKETS:
            self.tick += 1
            source, = [item for item in self.store.state.items if item.template_id == SOURCE]
            raw = wire.request(tick=self.tick, slot=source.position, actor=self.role['actor_id'])
            with patch.object(self.session.gifts, 'randbelow', return_value=ticket) as draw:
                self.assert_use_success(self.session.handle_request(0x3e80, raw))
            draw.assert_called_once_with(100)
            requests.append(raw)
            self.clock[0] += .25
        self.assertEqual((self.count(SOURCE), self.count(1084403), self.count(1084405)), (0, 3, 3))
        expected = deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        with patch.object(self.session.gifts, 'randbelow', side_effect=AssertionError('旧包不得重抽')):
            for raw in requests:
                self.assert_use_success(self.session.handle_request(0x3e80, raw))
        self.assertEqual(self.store.state, expected)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.session.close()
        self.session = self.base.fresh()
        self.base.login(self.session)
        self.base.select(self.session, self.role)
        self.mall = self.session.active[2]
        self.store = self.mall.store
        self.assertEqual((self.count(SOURCE), self.count(1084403), self.count(1084405)), (0, 3, 3))
        self.assertEqual(self.store.state.receipts, expected.receipts)
        self.assertEqual(self.store.state.wallets, expected.wallets)
        self.assertEqual(sorted(self.store.state.items, key=lambda item: item.guid),
                         sorted(expected.items, key=lambda item: item.guid))


if __name__ == '__main__':
    unittest.main()
