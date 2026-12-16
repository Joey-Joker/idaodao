"""明确外部Frida边界夹具；真实Routes/Bridge及回环socket，非实机观测。"""
import copy
from pathlib import Path
import socket
import sys
import unittest

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
from native_terrain_routes import TerrainRoutes
from npc_terrain import TerrainBridge, build_hook


class VipTerrainBoundaryPhase9Tests(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.scope = ('vip-boundary-scene', 281475032260658, 10001)
        self.listener = socket.socket()
        self.addCleanup(self.listener.close)
        self.listener.bind(('127.0.0.1', 0))
        self.listener.listen()
        self.listener.settimeout(2)
        self.routes = TerrainRoutes(self.listener.getsockname()[1])
        self.addCleanup(self.routes.close)
        self.pids = {'a': 41001, 'b': 41002}
        self.sent = {'a': [], 'b': []}
        for token in self.pids:
            self.routes.register_source(token, self.pids[token], self.sent[token].append)

    def connected(self, token='a', *, sequence=1, handle='0x7101'):
        client = socket.create_connection(self.listener.getsockname(), timeout=2)
        self.addCleanup(client.close)
        server, _ = self.listener.accept()
        self.addCleanup(server.close)
        bridge = self.routes.new_bridge()
        self.assertIsInstance(bridge, TerrainBridge)
        bridge.clock = lambda: self.now
        bridge.activate(*self.scope)
        bridge.bind_connection(server)
        self.addCleanup(bridge.close_connection, server)
        endpoint = dict(pid=self.pids[token], sequence=sequence, socket=handle,
                        host='127.0.0.1', port=client.getsockname()[1],
                        server_port=self.routes.port)
        self.assertTrue(self.routes.receive(token, dict(type='send', payload=dict(
            endpoint, kind='native_connection_endpoint'))))
        self.assertIsNone(bridge.sender)
        probe = next(row for row in reversed(self.sent[token])
                     if row['type'] == 'native_connection_probe')
        self.assertTrue(self.routes.receive(token, dict(type='send', payload=dict(
            probe['payload'], kind='native_connection_confirmed'))))
        self.assertIs(self.routes.sources[token].active, bridge)
        return server, bridge, endpoint

    def vip(self, endpoint, *, known=True, value=False):
        row = dict(known=known, value=value, reason='explicit external Frida boundary fixture',
                   bytes=16384 if known else 0, actor=str(self.scope[1]) if known else None,
                   endpoint=dict(endpoint) if known else None)
        if known and value is True:
            row['valid_until_host'] = 2_000_000_000
        return row

    def status(self):
        return dict(
            water=dict(known=True, value=False, status_enum=24, nodes=0, bytes=0,
                       reason='explicit dry boundary fixture'),
            battle=dict(known=True, value=False, actor_state=0, bytes=298,
                        reason='explicit nonbattle boundary fixture'),
            disguise=dict(known=True, value=False, encoded_byte=0xdb, bytes=1000,
                          reason='explicit disguise predicate boundary fixture'))

    def payload(self, endpoint, **changes):
        status = self.status()
        status['vip'] = self.vip(endpoint)
        payload = dict(kind='npc_player_sample', scene=self.scope[0],
                       actor=str(self.scope[1]), map_id=self.scope[2],
                       position=[10, 20, 30, 0], physical_position=[10, 20, 60],
                       z_factor=2, native_status=status)
        payload.update(changes)
        return payload

    def receive(self, payload, token='a'):
        return self.routes.receive(token, dict(type='send', payload=payload))

    def current(self, bridge, *, fresh=True):
        return bridge.player_sample(*self.scope, fresh=fresh)

    def reject_vip(self, bridge, endpoint, row, expected):
        payload = self.payload(endpoint)
        payload['native_status']['vip'] = row
        self.assertFalse(self.receive(payload), row)
        self.assertEqual(self.current(bridge, fresh=False), expected)

    def test_known_boolean_vip_accepts_existing_optional_status_combinations(self):
        _, bridge, endpoint = self.connected()
        for value in (False, True):
            for battle in (False, True):
                for disguise in (False, True):
                    with self.subTest(value=value, battle=battle, disguise=disguise):
                        payload = self.payload(endpoint)
                        payload['native_status']['vip']['value'] = value
                        if value:
                            payload['native_status']['vip']['valid_until_host'] = 2_000_000_000
                        if not battle:
                            del payload['native_status']['battle']
                        if not disguise:
                            del payload['native_status']['disguise']
                        self.assertTrue(self.receive(payload))
                        self.assertEqual(self.current(bridge), payload)

    def test_known_true_vip_requires_safe_integer_expiry(self):
        _, bridge, endpoint = self.connected()
        accepted = self.payload(endpoint)
        self.assertTrue(self.receive(accepted))
        previous = copy.deepcopy(bridge.latest_player)
        for invalid in (None, False, True, 1.0, '2000000000', -1, 2**53):
            bad = self.payload(endpoint)
            bad['native_status']['vip']['value'] = True
            bad['native_status']['vip']['valid_until_host'] = invalid
            with self.subTest(invalid=invalid):
                self.assertFalse(self.receive(bad))
                self.assertEqual(bridge.latest_player, previous)
        missing = self.payload(endpoint)
        missing['native_status']['vip'] = self.vip(endpoint, value=True)
        del missing['native_status']['vip']['valid_until_host']
        self.assertFalse(self.receive(missing))
        self.assertEqual(bridge.latest_player, previous)

    def test_legacy_samples_remain_valid_without_retaining_previous_vip(self):
        _, bridge, endpoint = self.connected()
        legacy = [{}, dict(native_status=None)]
        for battle in (False, True):
            for disguise in (False, True):
                status = self.status()
                if not battle:
                    del status['battle']
                if not disguise:
                    del status['disguise']
                legacy.append(dict(native_status=status))
        for changes in legacy:
            with self.subTest(changes=changes):
                self.assertTrue(self.receive(self.payload(endpoint)))
                payload = self.payload(endpoint)
                del payload['native_status']
                payload.update(changes)
                self.assertTrue(self.receive(payload))
                self.assertEqual(self.current(bridge), payload)

    def test_unknown_vip_replaces_known_without_preserving_permission(self):
        _, bridge, endpoint = self.connected()
        for with_identity in (False, True):
            payload = self.payload(endpoint)
            self.assertTrue(self.receive(payload))
            row = self.vip(endpoint, known=False, value=None)
            if with_identity:
                row.update(actor=str(self.scope[1]), endpoint=dict(endpoint))
            payload['native_status']['vip'] = row
            self.assertTrue(self.receive(payload))
            self.assertEqual(self.current(bridge)['native_status']['vip'], row)
            self.assertIsNone(self.current(bridge)['native_status']['vip']['value'])

    def test_vip_known_value_and_object_require_exact_types(self):
        _, bridge, endpoint = self.connected()
        good = self.payload(endpoint)
        self.assertTrue(self.receive(good))
        for known in (None, 0, 1, 'true'):
            self.reject_vip(bridge, endpoint, dict(self.vip(endpoint), known=known), good)
        for value in (None, 0, 1, 'false'):
            self.reject_vip(bridge, endpoint, dict(self.vip(endpoint), value=value), good)
        for value in (False, True, 0, 1, 'unknown'):
            self.reject_vip(bridge, endpoint, self.vip(endpoint, known=False, value=value), good)
        for row in (None, [], False, 'vip'):
            self.reject_vip(bridge, endpoint, row, good)

    def test_vip_actor_is_the_exact_full_sample_actor_string(self):
        _, bridge, endpoint = self.connected()
        good = self.payload(endpoint)
        self.assertTrue(self.receive(good))
        actor = self.scope[1]
        for value in (None, actor, str(actor & 0xffffffff), str(actor + 1),
                      '0' + str(actor), str(actor) + ' '):
            with self.subTest(actor=value):
                self.reject_vip(bridge, endpoint, dict(self.vip(endpoint), actor=value), good)

    def test_vip_byte_budget_and_reason_boundaries(self):
        _, bridge, endpoint = self.connected()
        for known in (False, True):
            for size in (0, 16384):
                payload = self.payload(endpoint)
                row = self.vip(endpoint, known=known, value=False if known else None)
                row.update(bytes=size, reason='边' * 128)
                payload['native_status']['vip'] = row
                self.assertTrue(self.receive(payload))
                self.assertEqual(self.current(bridge), payload)
        good = self.payload(endpoint)
        self.assertTrue(self.receive(good))
        for known in (False, True):
            for field, values in (('bytes', (-1, 16385, True, 1.0, None, '0')),
                                  ('reason', (None, False, 1, '边' * 129))):
                for value in values:
                    with self.subTest(known=known, field=field, value=value):
                        row = self.vip(endpoint, known=known, value=False if known else None)
                        row[field] = value
                        self.reject_vip(bridge, endpoint, row, good)

    def test_same_source_forged_endpoint_is_checked_on_every_known_sample(self):
        _, bridge, endpoint = self.connected()
        good = self.payload(endpoint)
        self.assertTrue(self.receive(good))
        changes = [dict(pid=self.pids['b']), dict(sequence=endpoint['sequence'] + 1),
                   dict(socket='0x7fff'), dict(host='127.0.0.2'),
                   dict(port=endpoint['port'] % 65535 + 1),
                   dict(server_port=endpoint['server_port'] % 65535 + 1)]
        for change in changes:
            for value in (False, True):
                with self.subTest(change=change, value=value):
                    row = self.vip(endpoint, value=value)
                    row['endpoint'].update(change)
                    self.reject_vip(bridge, endpoint, row, good)
        self.assertTrue(self.receive(good))

    def test_known_endpoint_requires_existing_endpoint_fields_types_and_ranges(self):
        _, bridge, endpoint = self.connected()
        good = self.payload(endpoint)
        self.assertTrue(self.receive(good))
        for key in endpoint:
            row = self.vip(endpoint)
            del row['endpoint'][key]
            with self.subTest(missing=key):
                self.reject_vip(bridge, endpoint, row, good)
        for field, values in (('pid', (True, '41001', 0)),
                              ('sequence', (True, 0, 2**53, 1.0)),
                              ('socket', (None, 0x7101, '7101', '0xno')),
                              ('host', (None, '0.0.0.0')),
                              ('port', (True, 0, 65536, '1234')),
                              ('server_port', (True, 0, 65536, '1234'))):
            for value in values:
                row = self.vip(endpoint)
                row['endpoint'][field] = value
                with self.subTest(field=field, value=value):
                    self.reject_vip(bridge, endpoint, row, good)
        for value in (None, [], False, 'endpoint'):
            self.reject_vip(bridge, endpoint, dict(self.vip(endpoint), endpoint=value), good)

    def test_owned_callback_cannot_borrow_another_matching_actor_source(self):
        _, a, endpoint_a = self.connected()
        _, b, endpoint_b = self.connected('b', handle='0x7201')
        good_a, good_b = self.payload(endpoint_a), self.payload(endpoint_b)
        self.assertTrue(self.receive(good_a))
        self.assertTrue(self.receive(good_b, 'b'))
        self.assertFalse(self.receive(dict(good_a, source='a'), 'b'))
        self.assertFalse(self.receive(good_b, 'a'))
        self.assertEqual(self.current(a), good_a)
        self.assertEqual(self.current(b), good_b)

    def assert_reconnect_rejects_old_endpoint(self, *, native_close):
        server, old, endpoint = self.connected()
        old_sample = self.payload(endpoint)
        self.assertTrue(self.receive(old_sample))
        closed = dict(type='send', payload=dict(endpoint, kind='native_connection_closed'))
        if native_close:
            self.assertTrue(self.routes.receive('a', closed))
        else:
            self.assertTrue(old.close_connection(server))
        self.assertIsNone(self.current(old, fresh=False))
        self.assertFalse(self.receive(old_sample))
        _, new, next_endpoint = self.connected(sequence=2, handle=endpoint['socket'])
        self.assertFalse(self.receive(old_sample))
        self.assertIsNone(self.current(new))
        fresh = self.payload(next_endpoint)
        self.assertTrue(self.receive(fresh))
        self.assertFalse(self.routes.receive('a', closed))
        self.assertFalse(self.receive(old_sample))
        self.assertEqual(self.current(new), fresh)

    def test_native_close_revokes_vip_and_old_sample_after_same_handle_reconnect(self):
        self.assert_reconnect_rejects_old_endpoint(native_close=True)

    def test_transport_close_revokes_vip_and_old_sample_after_reconnect(self):
        self.assert_reconnect_rejects_old_endpoint(native_close=False)

    def test_detach_revokes_old_callback_and_endpoint_with_replacement_source(self):
        _, old, endpoint = self.connected()
        old_sample = self.payload(endpoint)
        self.assertTrue(self.receive(old_sample))
        self.assertTrue(self.routes.unregister_source('a'))
        self.assertIsNone(self.current(old, fresh=False))
        self.assertFalse(self.receive(old_sample))
        with self.assertRaises(ValueError):
            self.routes.register_source('a', self.pids['a'], self.sent['a'].append)
        self.pids['replacement'] = self.pids['a']
        self.sent['replacement'] = []
        self.routes.register_source('replacement', self.pids['replacement'],
                                    self.sent['replacement'].append)
        _, new, next_endpoint = self.connected('replacement', handle=endpoint['socket'])
        self.assertFalse(self.receive(old_sample, 'replacement'))
        self.assertIsNone(self.current(new))
        fresh = self.payload(next_endpoint)
        self.assertTrue(self.receive(fresh, 'replacement'))
        self.assertFalse(self.receive(old_sample))
        self.assertEqual(self.current(new), fresh)

    def test_role_switch_clears_old_sample_and_checks_outer_and_vip_actor(self):
        server, bridge, endpoint = self.connected()
        old_sample = self.payload(endpoint)
        self.assertTrue(self.receive(old_sample))
        bridge.deactivate()
        self.assertFalse(self.receive(old_sample))
        self.scope = (self.scope[0], self.scope[1] + 1, self.scope[2])
        bridge.bind_connection(server)
        self.assertTrue(bridge.activate(*self.scope))
        self.assertIsNone(self.current(bridge))
        self.assertFalse(self.receive(old_sample))
        fresh = self.payload(endpoint)
        stale_identity = copy.deepcopy(fresh)
        stale_identity['native_status']['vip']['actor'] = old_sample['actor']
        self.assertFalse(self.receive(stale_identity))
        self.assertIsNone(self.current(bridge))
        self.assertTrue(self.receive(fresh))
        self.assertFalse(self.receive(old_sample))
        self.assertEqual(self.current(bridge), fresh)

    def test_invalid_endpoint_does_not_refresh_timestamp_or_sample_freshness(self):
        _, bridge, endpoint = self.connected()
        good = self.payload(endpoint)
        self.assertTrue(self.receive(good))
        record = bridge.player_sample_record(*self.scope)
        self.now += 0.75
        row = self.vip(endpoint)
        row['endpoint']['sequence'] += 1
        self.reject_vip(bridge, endpoint, row, good)
        self.assertEqual(bridge.player_sample_record(*self.scope), record)
        self.now = 101.0
        self.assertEqual(self.current(bridge), good)
        self.now += 0.001
        self.assertIsNone(self.current(bridge))
        self.assertEqual(self.current(bridge, fresh=False), good)

    def test_vip_endpoint_is_deep_copied_on_receive_and_read(self):
        _, bridge, endpoint = self.connected()
        payload = self.payload(endpoint)
        expected = copy.deepcopy(payload)
        self.assertTrue(self.receive(payload))
        payload['native_status']['vip']['value'] = True
        payload['native_status']['vip']['endpoint']['pid'] = self.pids['b']
        self.assertEqual(self.current(bridge), expected)
        returned = self.current(bridge)
        returned['native_status']['vip']['endpoint']['sequence'] += 1
        returned['native_status']['vip']['actor'] = '1'
        self.assertEqual(self.current(bridge), expected)

    def test_vip_does_not_relax_legacy_status_or_scene_actor_map_validation(self):
        _, bridge, endpoint = self.connected()
        good = self.payload(endpoint)
        self.assertTrue(self.receive(good))
        bad_payloads = []
        for name, field, value in (('water', 'value', None),
                                   ('battle', 'value', True),
                                   ('disguise', 'value', True)):
            bad = copy.deepcopy(good)
            bad['native_status'][name][field] = value
            bad_payloads.append(bad)
        for changes in (dict(scene='old-scene'), dict(actor=str(self.scope[1] + 1)),
                        dict(actor=self.scope[1]), dict(map_id=self.scope[2] + 1)):
            bad_payloads.append(dict(good, **changes))
        for status in ({}, [], dict(vip=self.vip(endpoint)),
                       dict(good['native_status'], extra={})):
            bad_payloads.append(dict(good, native_status=status))
        for bad in bad_payloads:
            with self.subTest(payload=bad):
                self.assertFalse(self.receive(bad))
                self.assertEqual(self.current(bridge), good)

    def test_bad_endpoint_and_nonce_do_not_consume_history_or_placement_sequence(self):
        _, bridge, endpoint = self.connected()
        history = bridge.enable_player_history(*self.scope)
        good = self.payload(endpoint, history_nonce=bridge.history_nonce,
                            source_sequence=1, placement_sequence=1)
        self.assertTrue(self.receive(good))
        before = tuple(history.rows)
        next_sample = dict(good, source_sequence=2, placement_sequence=2)
        forged = copy.deepcopy(next_sample)
        forged['native_status']['vip']['endpoint']['sequence'] += 1
        self.assertFalse(self.receive(forged))
        self.assertEqual(tuple(history.rows), before)
        self.assertEqual(self.current(bridge), good)
        self.assertTrue(self.receive(next_sample))
        self.assertFalse(self.receive(next_sample))
        before = tuple(history.rows)
        final = dict(good, source_sequence=3, placement_sequence=3)
        self.assertFalse(self.receive(dict(final, history_nonce='foreign')))
        self.assertEqual(tuple(history.rows), before)
        self.assertTrue(self.receive(final))
        self.assertEqual(self.current(bridge), final)

    def test_complete_build_hook_loads_vip_observer_once_before_terrain_consumer(self):
        hook = build_hook()
        components = [
            'static/learning/status_water_reader.js',
            'static/learning/status_battle_reader.js',
            'static/learning/status_disguise_reader.js',
            'static/learning/status_vip_observer_20261127.js',
            'static/learning/youyu_follow_mode_reader.js',
            'static/world_mobs/world_mob_name_bridge.js',
            'static/npc/terrain_bridge.js',
        ]
        offsets = []
        for name in components:
            source = (CORE / name).read_text(encoding='utf8')
            self.assertEqual(hook.count(source), 1, name)
            offsets.append(hook.index(source))
        self.assertTrue(all(a < b for a, b in zip(offsets, offsets[1:])))


if __name__ == '__main__':
    unittest.main(verbosity=2)
