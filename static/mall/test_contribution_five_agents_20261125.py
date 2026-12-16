"""帮贡与文心专项：仅用临时存档回放真实道具和养成入口。"""
from copy import deepcopy
from pathlib import Path
import struct
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import family_contribution_item as contribution
import fusion_protocol
import native_inventory_store
from native_cultivation import Cultivation
from native_fitting_lottery import (
    BOUND_WENXIN_WEIGHTS, POINT_WENXIN_WEIGHTS, FittingLottery, market_draw_catalog,
)
from native_fusion import adapter
from native_item_effects import ItemEffects
from native_items import Inventory, NormalItem, build_used
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from static.test_native_mall import request as buy_request
from wenxin_item import attribute_sources, catalog, fixed_identification_rules, item_rows

ACTOR = 0x10000034FA033
FAMILY = 0x100000000001
KEY = f'{FAMILY:016x}'
OBSERVATIONS = {}
WRITE_DESTINATIONS = set()


def request(mid, body, sequence=1, actor=ACTOR):
    return struct.pack('>IIQQI', 28 + len(body), mid, sequence, actor, mid) + body


class ContributionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='mall_contribution_20261125_')
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.now = [1795579200., 100.]
        original = native_inventory_store.atomic_replace

        def replace_in_temp(source, target):
            for path in (source, target):
                self.assertTrue(Path(path).resolve().is_relative_to(self.root), str(path))
            WRITE_DESTINATIONS.add(str(Path(target).resolve()))
            return original(source, target)

        guard = patch.object(native_inventory_store, 'atomic_replace', side_effect=replace_in_temp)
        guard.start()
        self.addCleanup(guard.stop)

    def fixture(self, items=(), name='role', nonce='contribution-test'):
        effect = ItemEffects(ACTOR, powers={0: (100, 280), 1: (100, 500)}, clock=lambda: self.now[1])
        shell = SimpleNamespace(actor=ACTOR, save_path=self.root / f'{name}.json',
                                bag=Inventory(items, (), effect),
                                transfers=SimpleNamespace(stack_limits={}))
        role = dict(actor_id=ACTOR, career=5, level=200)
        with patch('native_mall.PurchaseStore', side_effect=lambda *a, **k: PurchaseStore(
                *a, **k, wall_clock=lambda: self.now[0])):
            mall = Mall(shell, nonce, lambda *a, **k: None, catalog=self.catalog, role=role,
                        wallets=dict(points=10_000_000, bound_points=10_000_000,
                                     score=0, silver=1_000_000_000, bound_silver=40))
        owner = SimpleNamespace(
            social=SimpleNamespace(mall=mall, lock=threading.RLock(),
                                   family_for=lambda actor: dict(id=FAMILY)),
            session_nonce=nonce, player_combat=None,
            active=[SimpleNamespace(entry_skills=None)])
        system = Cultivation(mall, role, nonce, lambda *a, **k: None, adapters={
            'fusion': adapter(role, profile_provider=lambda: dict(id=5, level=200))})
        return mall, owner, system

    def use(self, owner, count=0, sequence=1, action=3, reward=0):
        body = struct.pack('>BBHBIHHHi', action, 2, 0, 0, 0, count, reward, 0, sequence)
        packets = contribution.handle(owner, 0x3e80, request(0x3e80, body, sequence))
        code = struct.unpack_from('>i', packets[-1], 13)[0]
        return code, packets

    def identify(self, system, realm=1, count=1, sequence=1):
        raw = request(0x1b3d, struct.pack('>4i', 1, 0, realm, count), sequence)
        packets = system.handle_request(0x1b3d, raw)
        result, = [p for p in packets if p[4:8] == bytes.fromhex('00001b3e')]
        error, number = struct.unpack_from('>ii', result, 12)
        return error, struct.unpack_from(f'>{number}Q', result, 20)

    def test_all_nine_catalog_products_deliver_and_credit_original_amount(self):
        products = [p for p in self.catalog.products.values()
                    if any(i['template_id'] == contribution.ITEM for i in p['items'])]
        self.assertEqual(len(products), 9)
        observed = []
        for product in products:
            with self.subTest(product=product['id']):
                mall, owner, _ = self.fixture(name=f'product-{product["id"]}')
                count = product['items'][0]['count']
                raw = buy_request([(product['id'], 1, product['effective_base_price'],
                                    product['currency_id'])])
                reply = mall.handle_request(0x3a6b, raw)
                ack, = [p for p in reply if p[4:8] == bytes.fromhex('00003a6c')]
                self.assertEqual(struct.unpack_from('>i', ack, 12)[0], 0)
                self.assertEqual([(i.count, i.flags) for i in mall.store.state.items], [(count, 1)])
                wallet = 10_000_000 - product['effective_base_price']
                self.assertEqual(mall.store.state.wallets['bound_points'], wallet)
                self.assertEqual(self.use(owner, count)[0], 0)
                self.assertEqual(mall.store.state.items, [])
                self.assertEqual(mall.store.state.social['item_contributions'], {KEY: 50 * count})
                reloaded, _, _ = self.fixture(name=f'product-{product["id"]}', nonce='relogin')
                self.assertEqual(reloaded.store.state.social['item_contributions'], {KEY: 50 * count})
                observed.append(dict(product=product['id'], count=count, contribution=50 * count,
                                     visible=bool(product['show_in_store'])))
        OBSERVATIONS['guild_catalog_sources'] = observed

    def test_guild_binding_single_default_and_maximum_batch(self):
        for bound in (0, 1):
            for quantity in (0, 1, 3, 999):
                with self.subTest(bound=bound, quantity=quantity):
                    mall, owner, _ = self.fixture([NormalItem(3000008, 100, 999, 0, flags=bound)],
                                                   name=f'batch-{bound}-{quantity}')
                    before = deepcopy(mall.store.state.social)
                    error, packets = self.use(owner, quantity)
                    used = quantity or 1
                    self.assertEqual(error, 0)
                    self.assertIn(build_used(3000008, used, bound), packets)
                    self.assertEqual(sum(i.count for i in mall.store.state.items), 999 - used)
                    self.assertTrue(all(i.flags == bound for i in mall.store.state.items))
                    after = deepcopy(mall.store.state.social)
                    self.assertEqual(after.pop('item_contributions'), {KEY: 50 * used})
                    before.pop('item_contributions')
                    self.assertEqual(after, before)

    def test_guild_invalid_quantity_action_and_membership_preserve_save(self):
        mall, owner, _ = self.fixture([NormalItem(3000008, 100, 2, 0)])
        mall.persist()
        saved = mall.store.path.read_bytes()
        for options in (dict(count=3), dict(count=1000), dict(action=7),
                        dict(action=8), dict(reward=1)):
            self.assertEqual(self.use(owner, **options)[0], -120008)
            self.assertEqual(mall.store.path.read_bytes(), saved)
        owner.social.family_for = lambda actor: None
        self.assertEqual(self.use(owner)[0], -120008)
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_guild_signed_limit_is_atomic(self):
        mall, owner, _ = self.fixture([NormalItem(3000008, 100, 2, 0)])
        proposed = deepcopy(mall.store.state)
        proposed.social['item_contributions'][KEY] = 2**31 - 51
        mall.store._commit(proposed)
        mall._restore()
        self.assertEqual(self.use(owner, 1)[0], 0)
        self.assertEqual(mall.store.state.social['item_contributions'][KEY], 2**31 - 1)
        self.now[0] += 1
        self.now[1] += 1
        saved = mall.store.path.read_bytes()
        self.assertEqual(self.use(owner, 1, sequence=2)[0], -120008)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(mall.store.state.items[0].count, 1)
        OBSERVATIONS['guild_limit'] = dict(maximum=2**31 - 1, overflow_consumed=0)

    def test_guild_replay_and_cooldown_survive_store_reload(self):
        mall, owner, _ = self.fixture([NormalItem(3000008, 100, 3, 0, flags=1)])
        self.assertEqual(self.use(owner, 1)[0], 0)
        saved = mall.store.path.read_bytes()
        self.assertEqual(self.use(owner, 1)[0], 0)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        loaded, cold, _ = self.fixture(nonce='relogin')
        self.assertAlmostEqual(loaded.store.state.gift_ready_at[3000008], self.now[1] + .05)
        self.assertEqual(self.use(cold, 1, sequence=2)[0], -120008)
        self.assertEqual(loaded.store.path.read_bytes(), saved)
        self.now[0] += .051
        self.now[1] += .051
        self.assertEqual(self.use(cold, 1, sequence=2)[0], 0)
        self.assertEqual(loaded.store.state.social['item_contributions'], {KEY: 100})

    def test_guild_write_failure_and_stale_store_do_not_consume(self):
        mall, owner, _ = self.fixture([NormalItem(3000008, 100, 2, 0)])
        mall.persist()
        stale, other, _ = self.fixture(nonce='stale')
        saved = mall.store.path.read_bytes()
        state = deepcopy(mall.store.state)
        with patch.object(native_inventory_store, 'atomic_replace', side_effect=OSError('contribution disk failure')):
            with self.assertRaisesRegex(OSError, 'contribution disk failure'):
                self.use(owner, 1)
        self.assertEqual(mall.store.state, state)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(self.use(owner, 1)[0], 0)
        latest = mall.store.path.read_bytes()
        self.assertEqual(self.use(other, 1)[0], -120008)
        self.assertEqual(stale.store.path.read_bytes(), latest)

    def test_fixed_wenxin_all_sources_preserve_binding_cost_attributes_and_reload(self):
        rules, _ = fixed_identification_rules()
        self.assertEqual(len(rules), 27)
        for tid, (realm, template, rate, bonus, fee) in rules.items():
            for bound in (0, 1):
                with self.subTest(source=tid, bound=bound):
                    name = f'fixed-{tid}-{bound}'
                    mall, _, system = self.fixture([NormalItem(tid, 100, 3, 0, flags=bound)], name=name)
                    error, guids = self.identify(system, realm, count=2)
                    self.assertEqual((error, len(guids)), (0, 2))
                    self.assertEqual(mall.store.state.wallets['silver'], 1_000_000_000 - 2 * fee)
                    self.assertEqual(mall.store.state.wallets['bound_silver'], 40)
                    outputs = [i for i in mall.store.state.items if i.guid in guids]
                    self.assertEqual([(i.template_id, i.flags) for i in outputs], [(template, bound)] * 2)
                    self.assertEqual(next(i.count for i in mall.store.state.items if i.template_id == tid), 1)
                    for item in outputs:
                        ext = item.wenxin
                        target_realm, target, factor = catalog()[3][ext['teji_id']]
                        self.assertEqual((ext['attr_rate'], target_realm, factor), (rate, realm, bonus))
                        self.assertEqual(ext['attr_ids'].count(target), 2)
                        loadout = dict(active=0, pages=[dict(name='专项', guids=[0] * (realm - 1) + [item.guid])])
                        sources = attribute_sources(loadout, outputs, level=200)
                        self.assertEqual(len(sources), 4)
                        self.assertTrue(any(any(s['primary']) or any(s['fight']) for s in sources))
                        self.assertEqual(attribute_sources(loadout, outputs, level=91), [])
                    saved = mall.store.path.read_bytes()
                    self.assertEqual(self.identify(system, realm, count=2), (0, guids))
                    self.assertEqual(mall.store.path.read_bytes(), saved)
                    loaded, _, _ = self.fixture(name=name, nonce='relogin')
                    self.assertEqual(loaded.store.state.items, mall.store.state.items)
                    self.assertEqual(loaded.store.state.cultivation, mall.store.state.cultivation)
        OBSERVATIONS['fixed_wenxin'] = dict(sources=27, binding_variants=2,
                                           transactions=54, consumed_per_transaction=2,
                                           silver_per_item=3_000_000, reload_verified=True)

    def test_wenxin_identification_limit_thirty_and_overflow(self):
        mall, _, system = self.fixture([NormalItem(33350116, 100, 31, 0, flags=1)])
        mall.persist()
        saved = mall.store.path.read_bytes()
        self.assertEqual(self.identify(system, count=31), (-7822711, ()))
        self.assertEqual(mall.store.path.read_bytes(), saved)
        error, guids = self.identify(system, count=30, sequence=2)
        self.assertEqual((error, len(guids)), (0, 30))
        self.assertEqual(next(i.count for i in mall.store.state.items if i.template_id == 33350116), 1)

    def test_wenxin_write_failures_return_errors_and_allow_retry(self):
        mall, _, system = self.fixture([NormalItem(33350116, 100, 1, 0, flags=1)])
        mall.persist()
        saved = mall.store.path.read_bytes()
        state = deepcopy(mall.store.state)
        with patch.object(mall.store, '_commit', side_effect=OSError('wenxin disk failure')):
            self.assertEqual(self.identify(system), (-7822708, ()))
        self.assertEqual(mall.store.state, state)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        error, guids = self.identify(system)
        self.assertEqual(error, 0)
        output = next(i for i in mall.store.state.items if i.guid == guids[0])
        saved = mall.store.path.read_bytes()
        state = deepcopy(mall.store.state)
        raw = request(0x1b3f, struct.pack('>3i', 2, 1, output.position))
        with patch.object(native_inventory_store, 'atomic_replace', side_effect=OSError('wenxin disk failure')):
            self.assertEqual(system.handle_request(0x1b3f, raw), [fusion_protocol.decompose_result(-7822708)])
        self.assertEqual(mall.store.state, state)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        packets = system.handle_request(0x1b3f, raw)
        self.assertIn(fusion_protocol.decompose_result(), packets)
        self.assertEqual([(i.template_id, i.count, i.flags) for i in mall.store.state.items], [(33350032, 100, 1)])

    def test_wenxin_collection_loadout_effect_relogin_and_decomposition(self):
        for bound in (0, 1):
            with self.subTest(bound=bound):
                name = f'loadout-{bound}'
                mall, _, system = self.fixture([NormalItem(33350136, 100, 1, 0, flags=bound)], name=name)
                error, guids = self.identify(system)
                self.assertEqual(error, 0)
                item = next(i for i in mall.store.state.items if i.guid == guids[0])
                move = b'\x01' + struct.pack('>BHBHHi', 2, item.position, 54, 0, 0, 71)
                reply = system.handle_request(0x3e80, request(0x3e80, move))
                ack, = [p for p in reply if p[4:8] == bytes.fromhex('00003e81')]
                self.assertEqual(struct.unpack_from('>i', ack, 13)[0], 0)
                loadout = dict(active=0, pages=[dict(name='起式', guids=list(guids))])
                raw = request(0x1b41, fusion_protocol.encode_loadout(loadout))
                saved = mall.store.path.read_bytes()
                state = deepcopy(mall.store.state)
                with patch.object(mall.store, '_commit', side_effect=OSError('loadout disk failure')):
                    self.assertEqual(system.handle_request(0x1b41, raw), [fusion_protocol.loadout_result(-7822708)])
                self.assertEqual(mall.store.path.read_bytes(), saved)
                self.assertEqual(mall.store.state, state)
                self.assertIn(fusion_protocol.loadout_result(), system.handle_request(0x1b41, raw))
                sources = attribute_sources(loadout, mall.store.state.wenxin_collection, level=200)
                self.assertEqual(len(sources), 4)
                loaded, _, cold = self.fixture(name=name, nonce='relogin')
                reloaded_plan = loaded.store.state.cultivation['fusion']['loadout']
                self.assertEqual(reloaded_plan, loadout)
                self.assertEqual(attribute_sources(reloaded_plan, loaded.store.state.wenxin_collection, level=200), sources)
                raw = request(0x1b3f, struct.pack('>3i', 54, 1, 0))
                self.assertIn(fusion_protocol.decompose_result(), cold.handle_request(0x1b3f, raw))
                self.assertEqual(loaded.store.state.wenxin_collection, [])
                self.assertEqual(loaded.store.state.cultivation['fusion']['loadout']['pages'][0]['guids'], [0])
                self.assertEqual([(i.template_id, i.count, i.flags) for i in loaded.store.state.items],
                                 [(33350032 if bound else 33350031, 100, bound)])
        OBSERVATIONS['collection_effect_lifecycle'] = dict(binding_variants=2,
            identify_collect_equip_reload_decompose=True, attribute_sources_per_equipment=4,
            decomposition_yield=100, removed_plan_references=0, write_failure_rollback=True)

    def test_mall_brushes_produce_ordinary_materials_that_current_entry_rejects(self):
        source = market_draw_catalog()
        results = []
        for product, brush, activity, config, weights in (
            (24002, 33350022, 21, 41, BOUND_WENXIN_WEIGHTS),
            (24001, 33350021, 20, 39, POINT_WENXIN_WEIGHTS),
        ):
            with self.subTest(product=product):
                mall, _, system = self.fixture(name=f'brush-{product}')
                raw = buy_request([(product, 1, 980, self.catalog.products[product]['currency_id'])])
                bought = mall.handle_request(0x3a6b, raw)
                ack, = [p for p in bought if p[4:8] == bytes.fromhex('00003a6c')]
                self.assertEqual(struct.unpack_from('>i', ack, 12)[0], 0)
                self.assertEqual(next(i.count for i in mall.store.state.items if i.template_id == brush), 1)
                index = 2 if product == 24002 else 4
                group = source['configs'][str(config)]['nOutputGroupArray'][index]
                reward = source['rewards'][str(source['groups'][str(group)]['nRewardId'])]
                tid, = reward['nRewardParam1Array']
                service = FittingLottery(mall, 'contribution-test', lambda *a, **k: None,
                                         clock=lambda: self.now[0], randbelow=lambda limit: sum(weights[:index]))
                drawn = service.handle_request(0x68b2, request(0x68b2, struct.pack('>3i', activity, config, 0)))
                ack, = [p for p in drawn if p[4:8] == bytes.fromhex('000068b3')]
                self.assertEqual(struct.unpack_from('>i', ack, 12)[0], 0)
                material = next(i for i in mall.store.state.items if i.template_id == tid)
                self.assertEqual(material.flags, int(product == 24002))
                self.assertIn(tid, {int(row['cost_item_id']) for row in item_rows()})
                self.assertNotIn(tid, fixed_identification_rules()[0])
                saved = mall.store.path.read_bytes()
                raw = request(0x1b3d, struct.pack('>4i', 1, material.position, 1, 1))
                self.assertEqual(system.handle_request(0x1b3d, raw), [fusion_protocol.identify_result(-7822714)])
                self.assertEqual(mall.store.path.read_bytes(), saved)
                loaded, _, _ = self.fixture(name=f'brush-{product}', nonce='relogin')
                self.assertIn(material, loaded.store.state.items)
                results.append(dict(product=product, brush=brush, drawn_material=tid,
                                    bound=material.flags, identify_error=-7822714, consumed=0))
        OBSERVATIONS['ordinary_identification_blocker'] = results


if __name__ == '__main__':
    unittest.main()
