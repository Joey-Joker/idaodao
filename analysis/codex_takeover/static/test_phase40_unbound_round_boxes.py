"""两款30级非绑金色圆石盒：精确来源、事务及原生入库。"""
from copy import deepcopy
from functools import partial
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static')]

from cultivation_adapters import adapters
from cultivation_state import migrate_progress
import gift_cached_random_rules as cached
from gift_catalog import load_catalog
from native_cultivation import Cultivation
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer, PurchaseStore, VERSION
from static import test_native_gifts as wire
from static import test_phase32_cached_session as sessions

SOURCES = {1001054: (9767, 130803, 32401), 1001055: (9768, 130903, 32701)}
AUDIT = ROOT / 'static/mall/phase39_candidate_audit_20261130.json'


class UnboundRoundBoxTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.runtime = load_catalog()
        cls.originals = {entry['source_id']: entry
            for entry in json.loads(AUDIT.read_bytes())['entries'][:2]}
        cls.adapter = adapters()['jingmai']

    def setUp(self):
        temporary = TemporaryDirectory(prefix='phase40-unbound-round-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.case = wire.GiftTests()
        self.case.now, self.case.events = [100.], []
        self.case.catalog, self.case.gifts = self.catalog, self.runtime
        self.role = dict(wire.ROLE, level=150)
        self.enterContext(patch('native_mall.PurchaseStore',
            partial(PurchaseStore, wall_clock=lambda: 1800000000.)))

    def prepare(self, source, label, count=1, flags=0, fillers=()):
        self.case.root = self.root / f'{source}-{label}'
        self.case.root.mkdir()
        mall = self.case.attach([*fillers, NormalItem(source, 5, count, 7, flags=flags)])
        mall.store._commit(deepcopy(mall.store.state))
        return mall, self.case.handler_for(mall, self.role)

    def snapshot(self, mall):
        return (deepcopy(mall.store.state), deepcopy(mall.items.bag.items),
                mall.store.path.read_bytes(), mall.store.persisted_sha256)

    def open(self, gifts, tick=1):
        raw = wire.request(tick=tick, batch=1)
        with patch.object(gifts, 'randbelow', return_value=0) as draw:
            self.assertEqual(wire.error(gifts.handle_request(0x3e80, raw)), 0, self.case.events)
        draw.assert_called_once_with(1)
        return raw

    def test_original_two_rules_and_nonbinding_are_exact(self):
        audit = json.loads(AUDIT.read_bytes())
        for name, digest in audit['resource_sha256'].items():
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), digest)
        for source, (pool, reward, group) in SOURCES.items():
            rule = self.runtime['items'][str(source)]
            self.assertEqual(rule, self.originals[source]['rule'])
            self.assertEqual((rule['min_level'], rule['max_level'], rule['binding'],
                              rule['batch_max'], rule['cooldown_ms'], rule['script']),
                             (30, 0, 0, 1, 200, f'LuaActorUseRandomBox({pool})'))
            planned, outcomes = cached.draw_cached(rule, Mock(return_value=0))
            self.assertEqual(planned, [(dict(template_id=reward, count=1, bound=False, binding=0), 1)])
            self.assertEqual(outcomes, [dict(pool_id=pool, parcel_index=0, group_index=0, item_index=0)])
            self.assertEqual(self.originals[source]['gem_consumer']['item_type_param'], group)

    def test_nonbinding_exception_rejects_reward_drift_and_does_not_reach_old_boxes(self):
        original = cached.compile_cached
        cases = [(source, field, value) for source in SOURCES
                 for field, value in (('template_id', 120703), ('count', 2), ('bound', True), ('binding', 2))]
        cases.append((1000723, 'bound', False))
        for source, field, value in cases:
            def changed(row, *args, **kwargs):
                rule = original(row, *args, **kwargs)
                if row['id'] == source:
                    rule['cached_pools'][0]['groups'][0]['choices'][0]['grants'][0][field] = value
                return rule
            with self.subTest(source=source, field=field), patch.object(cached, 'compile_cached', changed):
                message = (f'Original round Bianshi box unbound reward changed: {source}'
                           if source in SOURCES else f'Original client box rewards changed: {source}')
                with self.assertRaisesRegex(ValueError, message):
                    cached.apply_cached_rules(dict(items={}, unsupported={}))

    def test_level29_rejects_level30_opens_batch_and_cooldown_remain(self):
        for source in SOURCES:
            mall, gifts = self.prepare(source, 'limits', count=3)
            gifts.role = dict(self.role, level=29)
            before = self.snapshot(mall)
            with patch.object(gifts, 'randbelow', side_effect=AssertionError('等级拒绝不得随机')):
                self.assertEqual(wire.error(gifts.handle_request(0x3e80, wire.request(batch=1))), -120008)
            self.assertEqual(self.snapshot(mall), before)
            gifts.role = dict(self.role, level=30)
            self.open(gifts)
            before = self.snapshot(mall)
            ready = mall.store.state.gift_ready_at[source]
            with patch.object(gifts, 'randbelow', side_effect=AssertionError('前置拒绝不得随机')):
                self.assertEqual(wire.error(gifts.handle_request(0x3e80, wire.request(tick=2, batch=2))), -120008)
                self.case.now[0] = ready - .000001
                self.assertEqual(wire.error(gifts.handle_request(0x3e80, wire.request(tick=2, batch=1))), -120008)
            self.assertEqual(self.snapshot(mall), before)
            self.case.now[0] = ready
            self.open(gifts, tick=2)

    def test_full_bag_preserves_source_and_last_box_releases_reward_slot(self):
        fillers = [NormalItem(2002018, 100 + i, 9999, i) for i in range(32) if i != 7]
        for source, (_, reward, _) in SOURCES.items():
            mall, gifts = self.prepare(source, 'full', count=2, fillers=fillers)
            before = self.snapshot(mall)
            with patch.object(gifts, 'randbelow', return_value=0):
                self.assertEqual(wire.error(gifts.handle_request(0x3e80, wire.request(batch=1))), -120008)
            self.assertEqual(self.snapshot(mall), before)
            mall, gifts = self.prepare(source, 'released', fillers=fillers)
            self.open(gifts)
            stone, = [item for item in mall.store.state.items if item.template_id == reward]
            self.assertEqual((stone.count, stone.flags), (1, 0))
            self.assertEqual(len(mall.store.state.items), 32)

    def test_failed_save_preserves_everything_then_same_bytes_retry_once(self):
        for source in SOURCES:
            mall, gifts = self.prepare(source, 'rollback', flags=1)
            before = self.snapshot(mall)
            raw = wire.request(batch=1)
            with patch.object(gifts, 'randbelow', return_value=0), patch(
                    'native_purchase_store._replace_purchase_bytes', side_effect=OSError('phase40 disk full')) as write:
                self.assertEqual(wire.error(gifts.handle_request(0x3e80, raw)), -120008)
                write.assert_called_once()
            self.assertEqual(self.snapshot(mall), before)
            self.assertIsNone(gifts.replay_request(raw))
            self.assertEqual(self.open(gifts), raw)
            self.assertEqual(len(mall.store.state.receipts), 1)
            saved = self.snapshot(mall)
            with patch.object(gifts, 'randbelow', side_effect=AssertionError('不得重抽')):
                self.assertEqual(wire.error(gifts.handle_request(0x3e80, raw)), 0)
            self.assertEqual(self.snapshot(mall), saved)

    def test_both_source_flags_keep_reward_unbound_through_native_import_and_cold_replay(self):
        for source, (_, reward, group) in SOURCES.items():
            for flags in (0, 1):
                mall, gifts = self.prepare(source, f'consumer-{flags}', flags=flags)
                opened = self.open(gifts)
                stone, = mall.store.state.items
                self.assertEqual((stone.template_id, stone.flags), (reward, 0))
                engine = Cultivation(mall, self.role, 'phase40', lambda *args, **kwargs: None,
                    adapters={'jingmai': self.adapter}, clock=lambda: 1800000000.)
                imported = wire.request(tick=2, slot=stone.position)
                self.assertEqual(wire.error(engine.handle_request(0x3e80, imported)), 0)
                self.assertEqual(mall.store.state.items, [])
                gem, = mall.store.state.cultivation['jingmai']['gems']
                self.assertEqual((gem['group'], gem['level'], gem['exp'], gem.get('bound', False)),
                                 (group, 1, 12000, False))
                before = self.snapshot(mall)
                with patch.object(gifts, 'randbelow', side_effect=AssertionError('不得重抽')), patch(
                        'jingmai_gems.import_item_quote', side_effect=AssertionError('不得重复入库')):
                    self.assertEqual(wire.error(gifts.handle_request(0x3e80, opened)), 0)
                    self.assertEqual(wire.error(engine.handle_request(0x3e80, imported)), 0)
                self.assertEqual(self.snapshot(mall), before)
                loaded = self.case.attach()
                expected = deepcopy(before[0])
                expected.cultivation = migrate_progress(expected.cultivation, VERSION)
                self.assertEqual(loaded.store.state, expected)
                self.assertEqual(loaded.store.path.read_bytes(), before[2])
                cold = Cultivation(loaded, self.role, 'phase40', lambda *args, **kwargs: None,
                    adapters={'jingmai': self.adapter}, clock=lambda: 1800000000.)
                cold_before = self.snapshot(loaded)
                with patch('jingmai_gems.import_item_quote', side_effect=AssertionError('冷重放不得重新入库')):
                    self.assertEqual(wire.error(self.case.handler_for(loaded, self.role).handle_request(
                        0x3e80, opened)), 0)
                    self.assertEqual(wire.error(cold.handle_request(0x3e80, imported)), 0)
                self.assertEqual(self.snapshot(loaded), cold_before)


class UnboundRoundSessionTests(unittest.TestCase):
    setUp = sessions.CachedGiftSessionTests.setUp
    assert_use_success = sessions.CachedGiftSessionTests.assert_use_success

    def test_both_owned_boxes_open_import_hot_replay_and_cold_login(self):
        proposed = deepcopy(self.store.state)
        proposed.items = [item for item in proposed.items if item.container != 2]
        for source in SOURCES:
            offer = Offer(f'fixture.phase40.owned.{source}', source, 1, 'points', 0, 1)
            self.store._offer(offer)
            self.store._deliver(proposed, offer, 1)
        self.store._commit(proposed)
        self.mall._restore()
        for source, (_, reward, group) in SOURCES.items():
            owned, = [item for item in self.store.state.items if item.template_id == source]
            self.tick += 1
            opened = wire.request(tick=self.tick, slot=owned.position, actor=self.role['actor_id'])
            with patch.object(self.session.gifts, 'randbelow', return_value=0) as draw:
                self.assert_use_success(self.session.handle_request(0x3e80, opened))
            draw.assert_called_once_with(1)
            stone, = [item for item in self.store.state.items if item.template_id == reward]
            self.assertEqual(stone.flags, 0)
            self.tick += 1
            imported = wire.request(tick=self.tick, slot=stone.position, actor=self.role['actor_id'])
            self.assert_use_success(self.session.handle_request(0x3e80, imported))
            gem, = [gem for gem in self.store.state.cultivation['jingmai']['gems'] if gem['group'] == group]
            self.assertEqual((gem['level'], gem['exp'], gem.get('bound', False)), (1, 12000, False))
            saved = self.store.path.read_bytes()
            with patch.object(self.session.gifts, 'randbelow', side_effect=AssertionError('旧包不得重抽')), patch(
                    'jingmai_gems.import_item_quote', side_effect=AssertionError('旧包不得重新入库')):
                self.assert_use_success(self.session.handle_request(0x3e80, opened))
                self.assert_use_success(self.session.handle_request(0x3e80, imported))
            self.assertEqual(self.store.path.read_bytes(), saved)
        expected = deepcopy(self.store.state)
        self.session.close()
        self.session = self.base.fresh()
        self.base.login(self.session)
        self.base.select(self.session, self.role)
        self.mall = self.session.active[2]
        self.store = self.mall.store
        self.assertEqual(self.store.state.items, expected.items)
        self.assertEqual(self.store.state.cultivation['jingmai']['gems'], expected.cultivation['jingmai']['gems'])
        self.assertEqual(self.store.state.receipts, expected.receipts)
        self.assertEqual(self.store.state.cultivation_history, expected.cultivation_history)


if __name__ == '__main__':
    unittest.main()
