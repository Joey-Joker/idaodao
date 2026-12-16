"""VIP购买状态源边界：真实临时商城/会话及loopback Routes。

native_status全部为显式接收边界夹具，不是原生observer或实服VIP接收记录。
只在内存中解除原VIP商品下架；不改原149条、原条件或正式角色档。
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mall_protocol import decode_buy_request
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from static import test_native_mall as mall_fixtures
from static import test_native_terrain_routes as route_fixtures
from static.mall.test_mall_gender_change_supported_session_20261127 import SupportedGenderSessionFixture

VIP_PRODUCTS = (11581, 10972)
FIXTURE_ENDPOINT = dict(pid=4711, sequence=1, socket='0x123',
                        host='127.0.0.1', port=43210, server_port=43211)


def open_vip_products(catalog):
    return patch.dict(catalog.products, {
        sku: dict(catalog.products[sku], off_sell=0) for sku in VIP_PRODUCTS})


def order(catalog, actor, *, skus=VIP_PRODUCTS[:1], tick=901):
    return mall_fixtures.request([
        (sku, 1, catalog.products[sku]['price'], catalog.products[sku]['currency_id'])
        for sku in skus], tick=tick, actor=actor)


def vip_status(actor, value, endpoint=FIXTURE_ENDPOINT, valid_until_host=2_000_000_000):
    status = dict(known=value is not None, value=value, actor=str(actor),
                  bytes=310 if value is not None else 0,
                  reason='explicit receive-boundary fixture; not live capture',
                  endpoint=deepcopy(endpoint))
    if value is True:
        status['valid_until_host'] = valid_until_host
    return status


class VipPurchaseProviderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()

    setUp = mall_fixtures.MallTests.setUp
    tearDown = mall_fixtures.MallTests.tearDown
    attach = mall_fixtures.MallTests.attach
    error = mall_fixtures.MallTests.error

    def test_zero_argument_provider_is_read_once_for_whole_multirow_order(self):
        mall = self.attach()
        mall.role = dict(level=41)
        provider = Mock(side_effect=[{'native_vip_0': True},
                                     AssertionError('provider读取超过一次')])
        mall.purchase_context = provider
        packet = order(self.catalog, mall.actor, skus=VIP_PRODUCTS)
        with open_vip_products(self.catalog):
            self.assertEqual(self.error(mall.handle_request(0x3a6b, packet)), 0)
        provider.assert_called_once_with()
        self.assertEqual(mall.store.state.wallets['bound_points'], 999800)
        self.assertEqual(sum(item.count for item in mall.store.state.items
                             if item.template_id == 2490147), 2)
        loaded = PurchaseStore(mall.store.path, mall.actor, mall.store.policies)
        self.assertEqual(loaded.state.wallets, mall.store.state.wallets)
        self.assertEqual(loaded.state.receipts, mall.store.state.receipts)

    def test_each_new_order_reads_current_provider_true_false_or_missing(self):
        mall = self.attach()
        mall.role = dict(level=160)
        provider = Mock(side_effect=[{'native_vip_0': True},
                                     {'native_vip_0': False}, {}])
        mall.purchase_context = provider
        with open_vip_products(self.catalog):
            self.assertEqual(self.error(mall.handle_request(0x3a6b,
                order(self.catalog, mall.actor))), 0)
            saved = mall.store.path.read_bytes()
            for tick, reason in ((902, 'native_vip_0_not_active'),
                                 (903, 'native_vip_0_required')):
                self.assertLess(self.error(mall.handle_request(0x3a6b,
                    order(self.catalog, mall.actor, skus=VIP_PRODUCTS[1:], tick=tick))), 0)
                self.assertEqual(self.events[-1][1]['reason'], reason)
                self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(provider.call_count, 3)
        self.assertTrue(all(call.args == () and call.kwargs == {}
                            for call in provider.call_args_list))

    def test_existing_dictionary_context_still_purchases(self):
        mall = self.attach()
        mall.role = dict(level=41)
        context = {'native_vip_0': True}
        mall.purchase_context = context
        with open_vip_products(self.catalog):
            self.assertEqual(self.error(mall.handle_request(0x3a6b,
                order(self.catalog, mall.actor))), 0)
        self.assertEqual(context, {'native_vip_0': True})
        self.assertEqual(mall.store.state.wallets['bound_points'], 999900)

    def test_paid_exact_replay_never_calls_provider_or_rechecks_level_and_delisting(self):
        mall = self.attach()
        mall.role = dict(level=41)
        mall.purchase_context = lambda: {'native_vip_0': True}
        packet = order(self.catalog, mall.actor)
        with open_vip_products(self.catalog):
            self.assertEqual(self.error(mall.handle_request(0x3a6b, packet)), 0)
        saved = mall.store.path.read_bytes()
        before = deepcopy(mall.store.state)
        mall.role['level'] = 1
        provider = Mock(side_effect=AssertionError('已付重放不得重新读取资格'))
        mall.purchase_context = provider
        self.assertEqual(self.catalog.products[VIP_PRODUCTS[0]]['off_sell'], 1)
        self.assertEqual(self.error(mall.handle_request(0x3a6b, packet)), 0)
        provider.assert_not_called()
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_original_vip_short_circuit_and_level_41_boundary(self):
        mall = self.attach()
        mall.role = dict(level=40)
        mall.persist()
        saved = mall.store.path.read_bytes()
        cases = (({}, 'native_vip_0_required'),
                 ({'native_vip_0': False}, 'native_vip_0_not_active'),
                 ({'native_vip_0': True}, 'actor_level_too_low'),
                 ({'native_vip_0': 1}, 'native_vip_0_invalid'))
        with open_vip_products(self.catalog):
            for tick, (context, reason) in enumerate(cases, 910):
                with self.subTest(context=context):
                    provider = Mock(return_value=context)
                    mall.purchase_context = provider
                    self.assertLess(self.error(mall.handle_request(0x3a6b,
                        order(self.catalog, mall.actor, tick=tick))), 0)
                    provider.assert_called_once_with()
                    self.assertEqual(self.events[-1][1]['reason'], reason)
                    self.assertEqual(mall.store.path.read_bytes(), saved)
            mall.role['level'] = 41
            mall.purchase_context = lambda: {'native_vip_0': True}
            self.assertEqual(self.error(mall.handle_request(0x3a6b,
                order(self.catalog, mall.actor, tick=920))), 0)

    def test_real_purchase_wire_fields_cannot_supply_native_vip_qualification(self):
        mall = self.attach()
        mall.role = dict(level=200)
        mall.purchase_context = lambda: {}
        mall.persist()
        saved = mall.store.path.read_bytes()
        with open_vip_products(self.catalog):
            for tick, detail in enumerate((b'VIP1', bytes([1]) * 4, bytes([255]) * 4), 930):
                packet = bytearray(order(self.catalog, mall.actor, tick=tick))
                packet[28] = 1  # 原cart字段，不是会员资格。
                packet[47:51] = detail  # entry_detail的原4字节。
                struct.pack_into('>i', packet, 51, 2147483647)
                decoded = decode_buy_request(bytes(packet), mall.actor)
                self.assertEqual(decoded['entry_detail'], detail)
                self.assertNotIn('native_vip_0', decoded)
                self.assertLess(self.error(mall.handle_request(0x3a6b, bytes(packet))), 0)
                self.assertEqual(self.events[-1][1]['reason'], 'native_vip_0_required')
                self.assertEqual(mall.store.path.read_bytes(), saved)
            forged = bytearray(order(self.catalog, mall.actor, tick=939))
            forged.extend(b'{"native_vip_0":true}')
            struct.pack_into('>I', forged, 0, len(forged))
            with self.assertRaisesRegex(ValueError, 'buy trailing length'):
                mall.handle_request(0x3a6b, bytes(forged))
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_original_149_products_remain_delisted_and_catalog_bytes_unchanged(self):
        path = ROOT / 'static/mall/catalog.json'
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        baseline = json.loads((ROOT /
            'static/mall/purchase_audit_six_agents_store255_final_20261126.json').read_bytes())
        rows = [row for row in baseline['product_details']
                if row.get('reason') == 'scripted_or_unknown_condition']
        self.assertEqual(len(rows), 149)
        self.assertTrue(set(VIP_PRODUCTS) <= {row['id'] for row in rows})
        self.assertTrue(all(self.catalog.products[row['id']]['off_sell'] == 1 for row in rows))
        with open_vip_products(self.catalog):
            self.assertTrue(all(self.catalog.products[sku]['off_sell'] == 0 for sku in VIP_PRODUCTS))
        self.assertTrue(all(self.catalog.products[row['id']]['off_sell'] == 1 for row in rows))
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), before)


class VipSessionSourceTests(unittest.TestCase):
    def setUp(self):
        self.fixture = SupportedGenderSessionFixture(self)

    def accept_vip(self, value, valid_until_host=2_000_000_000):
        fixture = self.fixture
        status = fixture.native_status()
        status['vip'] = vip_status(fixture.actor, value, valid_until_host=valid_until_host)
        return fixture.accept(status)

    def test_context_projects_current_accepted_known_values_without_writes(self):
        fixture = self.fixture
        session = fixture.session
        self.assertEqual(session.mall_purchase_context(), {})
        before = deepcopy(fixture.store.state)
        saved = fixture.store.path.read_bytes() if fixture.store.path.exists() else None
        role_saved = fixture.roles_path.read_bytes()
        for value in (True, False, None):
            with self.subTest(value=value):
                self.accept_vip(value)
                sample = deepcopy(fixture.terrain.latest_player)
                expected = {} if value is None else {'native_vip_0': value}
                if value is True:
                    expected['native_vip_0_valid_until_host'] = 2_000_000_000
                self.assertEqual(session.mall_purchase_context(), expected)
                self.assertEqual(fixture.terrain.latest_player, sample)
        fixture.accept(fixture.native_status())
        self.assertEqual(session.mall_purchase_context(), {})
        self.assertEqual(fixture.store.state, before)
        self.assertEqual(fixture.store.path.read_bytes() if fixture.store.path.exists() else None, saved)
        self.assertEqual(fixture.roles_path.read_bytes(), role_saved)

    def test_full_actor_mismatch_and_non_string_identity_never_project(self):
        fixture = self.fixture
        self.assertGreater(fixture.actor, 2**32)
        for actor in (str(fixture.actor & 0xffffffff), str(fixture.actor + (1 << 32)),
                      float(fixture.actor), fixture.actor):
            with self.subTest(actor=actor):
                status = fixture.native_status()
                status['vip'] = vip_status(fixture.actor, True)
                status['vip']['actor'] = actor
                self.assertFalse(fixture.terrain.receive(fixture.sample(status)))
                self.assertEqual(fixture.session.mall_purchase_context(), {})
        self.accept_vip(True)
        self.assertEqual(fixture.session.mall_purchase_context(),
                         {'native_vip_0': True, 'native_vip_0_valid_until_host': 2_000_000_000})
        scene, actor, map_id = fixture.scope()
        fixture.terrain.activate(scene, actor + (1 << 32), map_id)
        self.assertEqual(fixture.session.mall_purchase_context(), {})

    def test_context_requires_current_fresh_sample_not_historical_or_future(self):
        fixture = self.fixture
        self.accept_vip(True)
        self.assertEqual(fixture.session.mall_purchase_context(),
                         {'native_vip_0': True, 'native_vip_0_valid_until_host': 2_000_000_000})
        received = fixture.bridge_time[0]
        fixture.bridge_time[0] = received + 1.001
        self.assertIsNotNone(fixture.terrain.player_sample(*fixture.scope(), fresh=False))
        self.assertEqual(fixture.session.mall_purchase_context(), {})
        fixture.bridge_time[0] = received - 0.001
        self.assertEqual(fixture.session.mall_purchase_context(), {})
        fixture.bridge_time[0] = received + 2
        self.accept_vip(False)
        self.assertEqual(fixture.session.mall_purchase_context(), {'native_vip_0': False})

    def test_real_session_mall_provider_tracks_samples_and_paid_replay_is_exempt(self):
        fixture = self.fixture
        session, mall = fixture.session, fixture.mall
        self.assertIs(mall.purchase_context.__self__, session)
        self.assertEqual(mall.purchase_context.__name__, 'mall_purchase_context')
        packet = order(mall.catalog, fixture.actor, tick=950)
        self.accept_vip(True)
        with open_vip_products(mall.catalog):
            self.assertEqual(mall_fixtures.MallTests.error(self,
                session.handle_request(0x3a6b, packet)), 0)
            saved = fixture.store.path.read_bytes()
            for tick, value, reason in ((951, False, 'native_vip_0_not_active'),
                                        (952, None, 'native_vip_0_required')):
                self.accept_vip(value)
                replies = session.handle_request(0x3a6b,
                    order(mall.catalog, fixture.actor, skus=VIP_PRODUCTS[1:], tick=tick))
                self.assertLess(mall_fixtures.MallTests.error(self, replies), 0)
                self.assertEqual(fixture.events[-1][1]['reason'], reason)
                self.assertEqual(fixture.store.path.read_bytes(), saved)
            fixture.bridge_time[0] += 2
            self.assertEqual(session.mall_purchase_context(), {})
            self.assertEqual(mall_fixtures.MallTests.error(self,
                session.handle_request(0x3a6b, packet)), 0)
            self.assertEqual(fixture.store.path.read_bytes(), saved)

    def test_fresh_true_sample_is_rejected_after_its_vip_deadline(self):
        fixture = self.fixture
        session, mall = fixture.session, fixture.mall
        session.role['level'] = 160
        last_saved_period = max(session.ranking.doc['tracking'].values(), default=0)
        deadline = max(int(fixture.store.wall_clock()), last_saved_period) + 2
        self.accept_vip(True, valid_until_host=deadline)
        before_expiry = order(mall.catalog, fixture.actor, tick=971)
        after_expiry = order(mall.catalog, fixture.actor, skus=VIP_PRODUCTS[1:], tick=972)

        with open_vip_products(mall.catalog):
            fixture.store.wall_clock = lambda: deadline - 0.1
            self.assertEqual(mall_fixtures.MallTests.error(self,
                session.handle_request(0x3a6b, before_expiry)), 0)
            saved = fixture.store.path.read_bytes()

            fixture.store.wall_clock = lambda: deadline + 0.1
            self.assertLess(mall_fixtures.MallTests.error(self,
                session.handle_request(0x3a6b, after_expiry)), 0)

        self.assertEqual(fixture.events[-1][1]['reason'], 'native_vip_0_not_active')
        self.assertEqual(fixture.store.path.read_bytes(), saved)
        self.assertIsNotNone(fixture.terrain.player_sample(*fixture.scope()))

    def test_missing_role_or_scene_owner_does_not_reuse_previously_known_vip(self):
        fixture = self.fixture
        self.accept_vip(True)
        for name, value in (('role', None), ('scene_ready', False),
                            ('npcs', None), ('travel', None)):
            with self.subTest(field=name), patch.object(fixture.session, name, value):
                self.assertEqual(fixture.session.mall_purchase_context(), {})
        self.assertEqual(fixture.session.mall_purchase_context(),
                         {'native_vip_0': True, 'native_vip_0_valid_until_host': 2_000_000_000})


class VipEndpointReceiveTests(unittest.TestCase):
    setUp = route_fixtures.TerrainRoutesTests.setUp
    pair = route_fixtures.TerrainRoutesTests.pair
    proof = route_fixtures.TerrainRoutesTests.proof
    confirm = route_fixtures.TerrainRoutesTests.confirm
    connected = route_fixtures.TerrainRoutesTests.connected

    def sample(self, client, value, *, sequence=1):
        endpoint = self.proof(client, sequence=sequence)['payload']
        endpoint = {key: val for key, val in endpoint.items() if key != 'kind'}
        return dict(kind='npc_player_sample', scene='s1', actor=str((1 << 60) + 123),
                    map_id=10001, position=[12, 20, 30, 0],
                    physical_position=[12, 20, 60], z_factor=2,
                    native_status=dict(
                        water=dict(known=True, value=False, status_enum=24,
                                   nodes=0, bytes=0, reason='explicit water fixture'),
                        vip=vip_status((1 << 60) + 123, value, endpoint)))

    def test_known_vip_requires_complete_exact_current_bound_endpoint(self):
        client, _, bridge = self.connected(actor=(1 << 60) + 123)
        accepted = self.sample(client, False)
        self.assertTrue(self.routes.receive('a', dict(type='send', payload=accepted)))
        previous = deepcopy(bridge.latest_player)
        endpoint = accepted['native_status']['vip']['endpoint']
        changes = ({'sequence': 2}, {'socket': '0x124'}, {'port': endpoint['port'] + 1},
                   {'pid': 202}, {'server_port': self.routes.port + 1}, {'host': '0.0.0.0'})
        for change in changes:
            with self.subTest(change=change):
                bad = self.sample(client, True)
                bad['native_status']['vip']['endpoint'].update(change)
                self.assertFalse(self.routes.receive('a', dict(type='send', payload=bad)))
                self.assertEqual(bridge.latest_player, previous)
        for missing in endpoint:
            with self.subTest(missing=missing):
                bad = self.sample(client, True)
                del bad['native_status']['vip']['endpoint'][missing]
                self.assertFalse(self.routes.receive('a', dict(type='send', payload=bad)))
        bad = self.sample(client, True)
        del bad['native_status']['vip']['endpoint']
        self.assertFalse(self.routes.receive('a', dict(type='send', payload=bad)))
        self.assertEqual(bridge.latest_player, previous)
        self.assertTrue(self.routes.receive('a', dict(type='send', payload=self.sample(client, True))))
        current = bridge.player_sample('s1', (1 << 60) + 123, 10001)
        self.assertIs(current['native_status']['vip']['value'], True)

    def test_old_endpoint_generation_cannot_repopulate_after_native_close_and_rebind(self):
        client, _, bridge = self.connected(actor=(1 << 60) + 123)
        old = self.sample(client, True)
        self.assertTrue(self.routes.receive('a', dict(type='send', payload=old)))
        self.assertTrue(self.routes.receive('a', self.proof(client, kind='native_connection_closed')))
        self.assertIsNone(bridge.player_sample('s1', (1 << 60) + 123, 10001))
        current_client, current_server = self.pair()
        current = self.routes.new_bridge()
        current.activate('s1', (1 << 60) + 123, 10001)
        current.bind_connection(current_server)
        self.addCleanup(current.close_connection, current_server)
        self.assertTrue(self.routes.receive('a', self.proof(current_client, sequence=2)))
        self.assertTrue(self.confirm())
        self.assertFalse(self.routes.receive('a', dict(type='send', payload=old)))
        self.assertIsNone(current.latest_player)
        self.assertTrue(self.routes.receive('a', dict(type='send',
            payload=self.sample(current_client, True, sequence=2))))

    def test_unknown_vip_without_endpoint_remains_unknown_at_receive_boundary(self):
        client, _, bridge = self.connected(actor=(1 << 60) + 123)
        sample = self.sample(client, None)
        del sample['native_status']['vip']['endpoint']
        self.assertTrue(self.routes.receive('a', dict(type='send', payload=sample)))
        status = bridge.player_sample('s1', (1 << 60) + 123, 10001)['native_status']['vip']
        self.assertIs(status['known'], False)
        self.assertIsNone(status['value'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
